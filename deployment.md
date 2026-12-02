# Basyss · Deploy

Cómo está publicada Basyss, cómo se deploya, cómo se opera y cómo se arregla cuando algo falla.

| | |
|---|---|
| **URL** | <https://basyss.phyros.net> (API en `/api/v1`, docs en `/docs`) |
| **Servidor** | El droplet de CharyssBackend: DigitalOcean NYC1, 1 vCPU, 1 GB de RAM, 2 GB de swap, 24 GB de disco, Ubuntu 24.04. IP `142.93.192.35`. |
| **Acceso** | `ssh basyss` (usuario `deploy`). Túnel a la base: `ssh -N basyss-db` → `localhost:5433`. |
| **Proxy y HTTPS** | El Nginx del host (el mismo de `api.charyss.com`) + Certbot. Cloudflare con proxy y SSL "Full (strict)". |
| **App** | Docker Compose en `~/basyss`: `backend` (FastAPI + frontend compilado) y `db` (Postgres 18). |
| **Imagen** | `ghcr.io/dreamteamrepository/basyss:sha-<commit>`, construida en GitHub Actions. El droplet no compila. |
| **Deploy** | Cada push a `main` (y a mano): `.github/workflows/deploy.yml` → SSH → `~/basyss/scripts/deploy.sh`. |
| **Secretos** | Infisical, proyecto "Claves Para Cada Proyecto", env `prod`, carpeta `/Basyss`. En el server, `~/basyss/.env.prod`. |
| **Archivos** | DigitalOcean Spaces, bucket `basyss-prod` (NYC3, CDN). |
| **Backups** | Diarios a las 03:30 UTC, en `~/basyss/backups/` y en `s3://basyss-prod/backups/`. |
| **Caída** | UptimeRobot sobre `/api/v1/utils/health-check/`. |
| **Ambientes** | Uno solo (prod). Es un prototipo. |

Las decisiones de fondo: ADR 0007 (droplet de DigitalOcean) y ADR 0010 (compartido con Charyss, detrás de su Nginx).
Cuándo y cómo pasar a un droplet propio: [docs/droplet-propio.md](./docs/droplet-propio.md).

---

## Índice

1. [Arquitectura](#1-arquitectura)
2. [Qué hay en el repo y qué hay en el servidor](#2-qué-hay-en-el-repo-y-qué-hay-en-el-servidor)
3. [Accesos](#3-accesos)
4. [Variables y secretos](#4-variables-y-secretos)
5. [Puesta en marcha (una sola vez)](#5-puesta-en-marcha-una-sola-vez)
6. [Deploys](#6-deploys)
7. [Volver atrás](#7-volver-atrás)
8. [Operación del día a día](#8-operación-del-día-a-día)
9. [Base de datos](#9-base-de-datos)
10. [Backups y restauración](#10-backups-y-restauración)
11. [Nginx después de Certbot](#11-nginx-después-de-certbot)
12. [Convivir con Charyss](#12-convivir-con-charyss)
13. [Cuando haya email](#13-cuando-haya-email)
14. [Problemas comunes](#14-problemas-comunes)

---

## 1. Arquitectura

```
Navegador ── HTTPS ──▶ Cloudflare (proxy, "Full (strict)")
                            │ HTTPS
                            ▼
┌──────────────────────── Droplet charyss-backend-prod (1 GB) ─────────────────────────┐
│                                                                                      │
│  Nginx del host :80/:443 (Certbot)                                                   │
│   ├── api.charyss.com   ──▶ 127.0.0.1:8080  CharyssBackend (Go)  ── Postgres 16 :5432 │
│   └── basyss.phyros.net ──▶ 127.0.0.1:8001  basyss-backend-1     ── basyss-db-1      │
│                                             (FastAPI, 1 worker,      Postgres 18     │
│                                              sirve el frontend)      127.0.0.1:5433  │
│                                                                                      │
│  ~/CharyssBackend  (no se toca)            ~/basyss  (compose.prod.yml, .env.prod)   │
│  Firewall (ufw): 22, 80, 443. Swap: 2 GB.                                            │
└──────────────────────────────────────────────────────────────────────────────────────┘
        │ fotos y escudos (CDN)                    │ backups
        ▼                                          ▼
   Spaces: basyss-prod (público por objeto)   Spaces: basyss-prod/backups (privado)
```

- **Un solo contenedor de app.** El Dockerfile compila el frontend y FastAPI lo sirve junto con la API, en el mismo
  dominio. No hay CORS entre frontend y API.
- **Nada escucha en internet salvo Nginx.** El backend está en `127.0.0.1:8001` y Postgres en `127.0.0.1:5433`.
- **Puertos elegidos para no chocar con Charyss**: Charyss usa `8080` (app) y `5432` (Postgres).

### Memoria (medida el 1/12/2026)

| Qué | RAM |
|---|---|
| Ubuntu + dockerd + containerd + journald | ~300 MB (dockerd solo, ~180 MB) |
| CharyssBackend (app + Postgres 16) | ~30 MB en reposo |
| Libre antes de Basyss | ~440 MB, con ~450 MB de swap en uso |
| Basyss `backend`, 1 worker de uvicorn | **111-121 MB** en producción (con boto3 para Spaces); tope `mem_limit: 384m` |
| Basyss `db` (`shared_buffers=64MB`) | **22-53 MB** en producción; tope `mem_limit: 256m` |
| Libre con Basyss andando | **~310 MB**, swap ~460 MB (casi igual que antes) |

Por eso hay **un solo worker** (`WEB_CONCURRENCY=1`): el `--workers 4` del template ocupaba ~500 MB y no entraba. Los
topes de memoria hacen que, si Basyss se pasa, el kernel mate a un contenedor de Basyss y no a Charyss. Los números
de producción son de `docker stats --no-stream` y `free -m` después de los primeros deploys (1/12/2026). La imagen
pesa 495 MB (sin el grupo `dev` de uv; con él eran 733 MB).

### Disco

El 1/12/2026 el disco estaba al 85 %: 12 GB de caché de build de Charyss y 2,4 GB de journal. Se limpió la caché y
el journal quedó con tope de 200 MB (CharyssBackend#53). Quedó al 27 %. Basyss no compila en el servidor, así que no
genera caché de build; el deploy borra las imágenes viejas y deja la actual y la anterior.

---

## 2. Qué hay en el repo y qué hay en el servidor

| En el repo | En el servidor | Para qué |
|---|---|---|
| `backend/Dockerfile` | (no) | La imagen: frontend compilado + backend. La construye GitHub Actions. |
| `deploy/compose.prod.yml` | `~/basyss/compose.prod.yml` | Los servicios `backend` y `db` de producción. |
| `deploy/scripts/compose.sh` | `~/basyss/scripts/compose.sh` | `docker compose` con el proyecto y los `.env` correctos. **Usá siempre este.** |
| `deploy/scripts/deploy.sh` | `~/basyss/scripts/deploy.sh` | Pull, backup, migraciones, levantar, health check. |
| `deploy/scripts/backup.sh` | `~/basyss/scripts/backup.sh` | Backup diario (cron) y antes de cada deploy. |
| `deploy/nginx/basyss.conf` | `/etc/nginx/sites-available/basyss` | El `server` de Nginx. **Solo se copia la primera vez** ([§11](#11-nginx-después-de-certbot)). |
| `deploy/.env.prod.example` | `~/basyss/.env.prod` (`chmod 600`) | Variables. El real se arma desde Infisical y nunca se commitea. |
| (no) | `~/basyss/.env.image` | `IMAGE_TAG=sha-...`: la imagen que corre. Lo escribe `deploy.sh`. |
| (no) | `~/basyss/.env.image.prev` | La imagen anterior, para volver atrás. |
| (no) | `~/basyss/backups/` | Backups locales y `backup.log`. |
| (no) | `~/.s3cfg-basyss` (`chmod 600`) | Config de `s3cmd` con la clave de `basyss-prod`. El `~/.s3cfg` es de Charyss. |
| `.github/workflows/deploy.yml` | (no) | Build → GHCR → copia `deploy/` → `deploy.sh`. |

El servidor **no tiene un clon del repo**: el workflow copia la carpeta `deploy/` en cada deploy (con `tar` por SSH).
Si cambiás algo en `deploy/`, llega con el próximo deploy. Lo que no se pisa: `.env.prod`, `.env.image*` y `backups/`.

---

## 3. Accesos

### SSH

`ssh basyss` es el mismo droplet y el mismo usuario que `ssh charyss` (`deploy`), con la clave `~/.ssh/charyss-deploy`.
La clave privada está en Infisical, en `/CharyssBackend/DROPLET-charyss-backend-prod/SSHKeys/CharyssBackendProdDroplet`
(`CHARYSS_DEPLOY_SSH_PRIVATE_KEY`). Cómo instalarla en Windows: `CharyssBackend/DEPLOYMENT.md` §2.1. En tu
`~/.ssh/config`:

```
# Basyss comparte el droplet de Charyss: mismo host y usuario, la app vive en ~/basyss
Host basyss
    HostName 142.93.192.35
    User deploy
    IdentityFile ~/.ssh/charyss-deploy

# Túnel a la base de Basyss: "ssh -N basyss-db" y conectar a localhost:5433
Host basyss-db
    HostName 142.93.192.35
    User deploy
    IdentityFile ~/.ssh/charyss-deploy
    LocalForward 5433 127.0.0.1:5433
```

`deploy` usa `sudo` con contraseña: `CHARYSS_DEPLOY_USER_PASSWORD`, en `/CharyssBackend/DROPLET-charyss-backend-prod/SSHKeys`
(env `prod`). No se duplica en `/Basyss`: ahí, en `/Basyss/Droplet`, hay solo punteros (`deploy` y `deploy__clave_ssh`)
que dicen dónde está cada cosa, así si se rota se cambia en un solo lugar. Lo de Basyss no necesita `sudo`, salvo
Nginx y Certbot.

### Paneles

| Panel | Qué hay de Basyss |
|---|---|
| Cloudflare (cuenta de Phyros), zona `phyros.net` | Registro `A basyss`. |
| DigitalOcean, proyecto Phyros | El droplet (compartido), el bucket `basyss-prod` y la clave `basyss-prod-key`. |
| GitHub, `DreamTeamRepository/Basyss` | Secrets del deploy, el workflow y el paquete `basyss` en GHCR. |
| Infisical, "Claves Para Cada Proyecto" | `/Basyss` (env `prod`). |
| UptimeRobot | El monitor de `basyss.phyros.net`. |

---

## 4. Variables y secretos

**Infisical es la fuente de verdad** (convención en PhyrosDocs, `Phyros/Infisical.md`): proyecto "Claves Para Cada
Proyecto", environment `prod`, carpeta **`/Basyss`**. El `~/basyss/.env.prod` del droplet es una copia que se arma
desde ahí. En GitHub solo están los secrets del deploy por SSH.

| Variable | Qué es | Secreta |
|---|---|---|
| `PROJECT_NAME` | `Basyss` | no |
| `DOMAIN` | `basyss.phyros.net` | no |
| `FRONTEND_HOST` | `https://basyss.phyros.net` (CORS y links) | no |
| `SECRET_KEY` | Firma de los tokens de sesión. Si cambia, se cierran todas las sesiones. | **sí** |
| `FIRST_SUPERUSER` | `phyros.team@gmail.com`: el administrador de la plataforma inicial | no |
| `FIRST_SUPERUSER_PASSWORD` | Su contraseña. Solo se usa al crearlo en el primer deploy. | **sí** |
| `POSTGRES_PASSWORD` | Contraseña de Postgres (hex: entra en `DATABASE_URL` sin escapar) | **sí** |
| `SPACES_ENDPOINT`, `SPACES_REGION`, `SPACES_BUCKET`, `SPACES_CDN_URL` | Bucket `basyss-prod` en NYC3 | no |
| `SPACES_ACCESS_KEY`, `SPACES_SECRET_KEY` | Clave *Limited Access* `basyss-prod-key`, solo para `basyss-prod` | **sí** |
| `STORAGE_BACKEND` | `spaces`: fotos y escudos en el bucket, no en el disco (#54) | no |
| `BACKUP_SPACES_PREFIX` | `backups` | no |

`DATABASE_URL`, `WEB_CONCURRENCY` y `FORWARDED_ALLOW_IPS` no van en `.env.prod`: los fija `compose.prod.yml`.

> **La raíz de `/Basyss` se exporta entera al `.env.prod`.** Ahí van solo variables de entorno de una línea. Todo lo
> demás (claves SSH, cuentas) va en una subcarpeta, que el export no incluye: hoy, `/Basyss/GitHub-Actions`
> (`DEPLOY_SSH_KEY`).

| Secret de GitHub (Settings → Secrets and variables → Actions) | Valor |
|---|---|
| `DEPLOY_HOST` | `142.93.192.35` |
| `DEPLOY_USER` | `deploy` |
| `DEPLOY_SSH_KEY` | Clave privada `~/.ssh/basyss-actions` del droplet ([§5.3](#53-clave-ssh-y-secrets-de-github)) |
| `DEPLOY_KNOWN_HOSTS` | La huella del droplet, para que el runner no confíe a ciegas ([§5.3](#53-clave-ssh-y-secrets-de-github)) |

El `GITHUB_TOKEN` del job alcanza para publicar y bajar la imagen: no hay un token personal guardado en ningún lado.

### Armar o actualizar `~/basyss/.env.prod`

Con la CLI de Infisical logueada en tu PC (`winget install --id infisical.infisical -e`, `infisical login`, US Cloud),
desde PowerShell:

```powershell
$P = (infisical secrets-manager projects get -o json | ConvertFrom-Json | Where-Object name -eq 'Claves Para Cada Proyecto').id
$f = "$env:TEMP\basyss.env.prod"
infisical secrets-manager secrets export --env prod --path /Basyss --projectId $P --format dotenv --silent --output-file $f
$t = [IO.File]::ReadAllText($f).Replace("`r`n", "`n"); [IO.File]::WriteAllText($f, $t)
scp $f basyss:basyss/.env.prod
ssh basyss 'chmod 600 ~/basyss/.env.prod'
Remove-Item $f
```

> **No lo pases con un pipe de PowerShell a `ssh`** (`... | ssh basyss 'cat > ...'`): PowerShell 5 agrega `\r` a
> cada línea y las comillas del comando remoto se rompen. Por eso va por archivo.

Después de cambiar una variable: `~/basyss/scripts/compose.sh up -d backend` (recrea el contenedor con el `.env` nuevo).

### Rotar un secreto

1. Generarlo de nuevo (`openssl rand -hex 32` para `POSTGRES_PASSWORD`, `openssl rand -base64 48` para `SECRET_KEY`) o
   rotarlo en la plataforma (Spaces).
2. Actualizarlo en Infisical (`/Basyss`, prod).
3. Volver a armar `.env.prod` (arriba) y recrear el backend.
4. **`POSTGRES_PASSWORD` es especial**: Postgres guarda la contraseña en su volumen la primera vez. Para cambiarla,
   primero `~/basyss/scripts/compose.sh exec db psql -U postgres -c "ALTER USER postgres PASSWORD '<nueva>'"` y después
   el `.env.prod`.
5. Registrar la rotación en PhyrosDocs (`Decisiones/` del proyecto).

---

## 5. Puesta en marcha (una sola vez)

Hecho el 1/12/2026 salvo lo que está sin tildar. Queda escrito para repetirlo en un droplet nuevo
(ver [docs/droplet-propio.md](./docs/droplet-propio.md)).

### 5.1 Spaces e Infisical

- [x] Bucket `basyss-prod` (NYC3, Standard, CDN activado, proyecto Phyros).
- [x] Clave *Limited Access* `basyss-prod-key` con Read/Write/Delete **solo** sobre `basyss-prod`. Nunca una
  *Full Access*: esa entra también al bucket de Charyss, que tiene sus backups.
- [x] Carpeta `/Basyss` en Infisical (env `prod`) con las variables de [§4](#4-variables-y-secretos). Los secretos
  se generaron con un generador criptográfico y se cargaron sin pasar por el chat.
- [x] `~/basyss/.env.prod` armado desde Infisical.
- [x] `~/.s3cfg-basyss` en el droplet (ver [§10.1](#101-configurar-s3cmd)), probado: sube, lista y borra en
  `basyss-prod` y no entra a `charyss-backend-prod`.

### 5.2 DNS en Cloudflare

1. Cloudflare → `phyros.net` → **SSL/TLS → Overview**: el modo. El 1/12/2026 estaba en **Full** y "Always Use HTTPS"
   apagado. Full alcanza para que ande (cifra hasta el origen); **Full (strict)** además valida el certificado de
   Certbot. Es de toda la zona: los demás subdominios (`phyros.net`, `www`, `sigma`, `caia`, `roentgen`,
   `clustersanfrancisco`) son CNAME a Cloudflare Pages, que tienen certificado válido, así que "strict" no los rompe.
   **Hoy está en Full (strict)** (cambiado el 1/12/2026, con los siete hostnames verificados antes y después).
   Nunca "Flexible": Nginx hace un loop de redirecciones (ver `CharyssBackend/DEPLOYMENT.md` §3.4).
2. **DNS → Records → Add record**: `A`, nombre `basyss`, IPv4 `142.93.192.35`, **Proxy status: DNS only (nube gris)**
   por ahora. Se pone gris para que Certbot valide directo contra el droplet; se pasa a naranja en [§5.5](#55-nginx-y-certificado).
3. Verificar: `nslookup basyss.phyros.net 1.1.1.1` → `142.93.192.35`.

Hecho el 1/12/2026 por la API de Cloudflare, con un token de la cuenta de Phyros que tiene DNS: Edit en `phyros.net`.

> **Mientras el registro esté en naranja y Nginx no tenga el `server` de Basyss con su certificado**, un pedido HTTPS a
> `basyss.phyros.net` cae en el `server` por defecto del 443, que es el de `api.charyss.com`. Por eso se deja en gris
> hasta terminar §5.5.

### 5.3 Clave SSH y secrets de GitHub

Una clave propia para que GitHub Actions entre al droplet (separada de la de Charyss, así se puede revocar sola):

```bash
ssh basyss
ssh-keygen -t ed25519 -C "basyss-github-actions" -f ~/.ssh/basyss-actions -N ""
cat ~/.ssh/basyss-actions.pub >> ~/.ssh/authorized_keys
```

Desde tu PC (con `gh` logueado), sin que la clave pase por la pantalla:

```bash
ssh basyss 'cat ~/.ssh/basyss-actions' | gh secret set DEPLOY_SSH_KEY --repo DreamTeamRepository/Basyss
gh secret set DEPLOY_HOST --repo DreamTeamRepository/Basyss --body 142.93.192.35
gh secret set DEPLOY_USER --repo DreamTeamRepository/Basyss --body deploy
ssh-keyscan -t ed25519 142.93.192.35 2>/dev/null | gh secret set DEPLOY_KNOWN_HOSTS --repo DreamTeamRepository/Basyss
```

Comparar la huella de `DEPLOY_KNOWN_HOSTS` con la de tu `~/.ssh/known_hosts` (`ssh-keygen -F 142.93.192.35 -l`): si
coinciden, el runner confía en el mismo servidor que vos.

Guardar la privada en Infisical, en **`/Basyss/GitHub-Actions`** (prod) como `DEPLOY_SSH_KEY`, por si se recrea el
server. **No en la raíz de `/Basyss`**: la raíz se exporta al `.env.prod` y una clave de varias líneas lo rompe.

Hecho el 1/12/2026: clave `basyss-github-actions` en `authorized_keys`, los cuatro secrets cargados y la huella de
`DEPLOY_KNOWN_HOSTS` verificada (`SHA256:bWEG7eRliA8jzWjzf2/hjcTW8/Od6dvOkEFBfQPMrGk`). La primera clave se rotó el
mismo día porque se imprimió por error en una sesión.

### 5.4 Primer deploy

GitHub → Actions → **Deploy** → **Run workflow** (o mergear a `main`). El primer deploy:

1. Construye y publica `ghcr.io/dreamteamrepository/basyss:sha-<commit>`. La primera vez, el paquete se crea
   **privado** y queda vinculado al repo (por la etiqueta `org.opencontainers.image.source`).
2. Copia `deploy/` a `~/basyss`.
3. `deploy.sh`: no hay base, así que saltea el backup; crea `db`, corre las migraciones y `initial_data.py` (crea
   `FIRST_SUPERUSER`), levanta el backend y prueba `http://127.0.0.1:8001/api/v1/utils/health-check/`.

Verificar en el droplet:

```bash
~/basyss/scripts/compose.sh ps                 # backend y db "healthy"
curl -s http://127.0.0.1:8001/api/v1/utils/health-check/   # true
curl -s -o /dev/null -w '%{http_code}\n' https://api.charyss.com/health   # 200: Charyss sigue bien
```

### 5.5 Nginx y certificado

```bash
ssh basyss
sudo cp ~/basyss/nginx/basyss.conf /etc/nginx/sites-available/basyss
sudo ln -s /etc/nginx/sites-available/basyss /etc/nginx/sites-enabled/basyss
sudo nginx -t                      # "syntax is ok" y "test is successful"; si no, no recargar
sudo systemctl reload nginx        # sin downtime para Charyss
sudo certbot --nginx -d basyss.phyros.net
sudo certbot renew --dry-run
```

Certbot agrega el `listen 443`, los certificados y la redirección de HTTP a HTTPS **en el archivo del servidor**.
Después:

1. Cloudflare → DNS → `basyss` → **Proxied (nube naranja)**.
2. `curl -sI https://basyss.phyros.net | head -1` → `HTTP/2 200`.
3. Abrir <https://basyss.phyros.net> y entrar con `FIRST_SUPERUSER` (contraseña en Infisical).

La renovación es automática (timer de Certbot, el mismo que renueva `api.charyss.com`), por HTTP-01, que Cloudflare
deja pasar al origen.

Hecho el 1/12/2026: certificado hasta el 1/3/2027, `renew --dry-run` bien para los dos dominios, registro en naranja.
Desde afuera responde `Server: cloudflare` y la app; `api.charyss.com` siguió en 200.

> Las rutas del frontend (`/login`, `/<organización>/sedes`) solo devuelven el `index.html` si el pedido acepta HTML
> (`Accept: text/html`, como un navegador). Con otro `Accept` (`curl` pelado) responden `404` en JSON. Los bots de vista
> previa (WhatsApp, Facebook, Telegram...) se reconocen por el User-Agent y reciben la página con su Open Graph
> (`app/services/previews.py`). Para probarlo: `curl -A "WhatsApp/2.23.20.0 A" https://basyss.phyros.net/x | grep og:`.

### 5.6 Backups

```bash
ssh basyss
~/basyss/scripts/backup.sh                 # el primero, a mano: tiene que terminar con "Backup completo."
s3cmd -c ~/.s3cfg-basyss ls s3://basyss-prod/backups/daily/
crontab -e
# agregar, debajo de la línea de Charyss (03:00):
# 30 3 * * * /home/deploy/basyss/scripts/backup.sh >> /home/deploy/basyss/backups/backup.log 2>&1
crontab -l
```

Después, probar una restauración ([§10.4](#104-probar-una-restauración-sin-tocar-producción)).

### 5.7 UptimeRobot

En UptimeRobot (cuenta de Phyros) → **New monitor**:

| Campo | Valor |
|---|---|
| Monitor type | HTTP(s) (o HTTP(s) - Keyword con `true`) |
| URL | `https://basyss.phyros.net/api/v1/utils/health-check/` |
| Interval | 5 minutos (el plan gratis) |
| Alert contacts | El email del equipo |

El health check responde `true` solo si el backend levantó; si se cae el contenedor, Nginx responde 502 y la alerta
salta. Si la cuenta de UptimeRobot no está en Infisical (`/PlatformAccounts`), cargala.

Hecho el 1/12/2026 (monitor HTTP(s) cada 5 minutos). El plan gratis consulta con **`HEAD`**, no con `GET`: el
health check acepta los dos (antes `HEAD` daba 405 y el monitor marcaba caída con la app andando).

### 5.8 Cierre

- [x] `docker stats --no-stream` anotado en [§1](#memoria-medida-el-1122026).
- [x] `api.charyss.com/health` en 200 después de cada deploy.
- [x] Borrada en DigitalOcean la primera clave de Spaces (*Full Access*), que quedó escrita en un chat.

---

## 6. Deploys

### Automático

Cada push a `main` dispara **Deploy** (`.github/workflows/deploy.yml`). GitHub no deja proteger `main` en este plan,
así que el propio Deploy corre primero los tests del backend y Playwright, y no construye nada si fallan (ADR 0011).
Corre uno a la vez (`concurrency: deploy`).

| Job | Qué hace |
|---|---|
| `test-backend`, `test-playwright` | Llaman a `test-backend.yml` y `playwright.yml`. Si alguno falla, no hay deploy. |
| `build` | `docker buildx build` de `backend/Dockerfile` (frontend + backend) y push a `ghcr.io/dreamteamrepository/basyss:sha-<7 caracteres del commit>`. Caché en el mismo registry (`:buildcache`), así los deploys sin cambios de dependencias tardan poco. |
| `deploy` | Copia `deploy/` a `~/basyss`, hace `docker login ghcr.io` en el droplet con el `GITHUB_TOKEN` del job (vence cuando termina), corre `deploy.sh sha-...` y hace `docker logout`. |

### Manual

- Desde GitHub: Actions → Deploy → **Run workflow** (deploya el último commit de la rama que elijas; usá `main`).
- Desde tu PC, una imagen que ya está en GHCR (es privada: el droplet necesita login para bajarla). Tu token de `gh`
  necesita el permiso `read:packages` (`gh auth refresh -s read:packages`, una vez):

  ```bash
  gh auth token | ssh basyss "docker login ghcr.io -u $(gh api user --jq .login) --password-stdin"
  ssh basyss '~/basyss/scripts/deploy.sh sha-1a2b3c4; docker logout ghcr.io'
  ```

### Qué hace `deploy.sh`

1. Guarda la imagen actual en `.env.image.prev` y escribe la nueva en `.env.image`.
2. `pull` de las imágenes.
3. **Backup** de la base (si ya existe).
4. Levanta `db` si no está, y corre `scripts/prestart.sh` **de la imagen nueva** en un contenedor que corre una vez:
   `alembic upgrade head` y `initial_data.py`.
5. Recrea `backend` y espera a que esté *healthy* (hasta 120 s) y a que el health check responda.
6. Borra las imágenes de Basyss que no son la actual ni la anterior, y las imágenes colgadas.

Si falla en los pasos 2 a 4, el contenedor viejo **no se tocó** y `.env.image` vuelve a apuntarle. Si falla en el 5,
el script imprime el comando para volver atrás.

---

## 7. Volver atrás

```bash
ssh basyss
cat ~/basyss/.env.image ~/basyss/.env.image.prev     # la actual y la anterior
~/basyss/scripts/deploy.sh sha-<anterior>             # la imagen anterior sigue en el droplet: no hace falta login
```

O re-ejecutar el workflow **Deploy** de un commit anterior (Actions → la corrida de ese commit → Re-run jobs).

**Migraciones**: volver a una imagen anterior no deshace las migraciones. Si la versión nueva agregó una migración
incompatible con la anterior:

1. Bajar la base al estado anterior: `~/basyss/scripts/compose.sh run --rm --no-deps backend alembic downgrade -1`
   (con la imagen **nueva**, que conoce la migración), o
2. Restaurar el backup que `deploy.sh` hizo justo antes de migrar ([§10.3](#103-restaurar-un-backup)).

---

## 8. Operación del día a día

Todo con `~/basyss/scripts/compose.sh` (nunca `docker compose` pelado: le faltarían el proyecto y los `.env`).

```bash
ssh basyss
cd ~/basyss
./scripts/compose.sh ps                               # estado y salud
./scripts/compose.sh logs -f --tail 100 backend       # logs de la app
./scripts/compose.sh logs --tail 100 db               # logs de Postgres
./scripts/compose.sh restart backend                  # reiniciar la app (la base no se toca)
./scripts/compose.sh up -d backend                    # recrear la app (por ejemplo, después de cambiar .env.prod)
./scripts/compose.sh exec backend bash                # shell dentro del contenedor
docker stats --no-stream                              # memoria y CPU de todo el droplet (Charyss incluido)
free -h; df -h /                                      # RAM, swap y disco
sudo tail -f /var/log/nginx/access.log | grep basyss  # tráfico (el log de Nginx es compartido)
```

Los logs de los contenedores rotan solos (10 MB × 3 por contenedor).

### Crear o arreglar usuarios sin email

No hay email ([§13](#13-cuando-haya-email)). El administrador de la plataforma (`FIRST_SUPERUSER`) crea usuarios y les
cambia la contraseña desde **Usuarios** en la app. Para invitar a alguien a una organización, el administrador copia el
link de la invitación y lo manda por WhatsApp (#100).

---

## 9. Base de datos

```bash
# psql dentro del contenedor
~/basyss/scripts/compose.sh exec db psql -U postgres -d app

# una consulta suelta
~/basyss/scripts/compose.sh exec -T db psql -U postgres -d app -c "select count(*) from organization;"

# versión de las migraciones
~/basyss/scripts/compose.sh run --rm --no-deps backend alembic current
```

### Desde tu PC (pgAdmin, DBeaver, psql)

```powershell
ssh -N basyss-db          # deja abierto el túnel; Ctrl+C para cerrarlo
```

Y conectar a `localhost:5433`, base `app`, usuario `postgres`, contraseña `POSTGRES_PASSWORD` de Infisical. El 5433
del droplet solo escucha en `127.0.0.1`: sin el túnel no se llega.

> Si en tu PC el 5433 está ocupado, cambiá el primer número de `LocalForward` en `~/.ssh/config`.

**No hay Adminer en producción** a propósito: sería otra puerta a internet y ~20 MB de RAM.

---

## 10. Backups y restauración

`deploy/scripts/backup.sh`, el mismo esquema que el de Charyss:

| | |
|---|---|
| Cuándo | Todos los días a las 03:30 UTC (cron de `deploy`) y antes de cada deploy |
| Qué | `pg_dump --clean --if-exists --no-owner --no-acl` de la base `app`, en gzip y verificado (`gunzip -t`) |
| Local | `~/basyss/backups/basyss_<fecha>.sql.gz` (7 días), `weekly/` (4 domingos), `monthly/` (6 meses) |
| Offsite | `s3://basyss-prod/backups/{daily,weekly,monthly}/`, privado, con la misma retención |
| Log | `~/basyss/backups/backup.log` (se recorta solo al pasar 1 MB) |

El offsite es "best effort": si Spaces falla, queda el backup local y el log dice `WARN`.

### 10.1 Configurar s3cmd

`s3cmd` ya está instalado (lo usa Charyss). Basyss usa su **propio archivo**, `~/.s3cfg-basyss`, porque `~/.s3cfg`
tiene la clave de Charyss:

```ini
[default]
access_key = <SPACES_ACCESS_KEY de Infisical>
secret_key = <SPACES_SECRET_KEY de Infisical>
host_base = nyc3.digitaloceanspaces.com
host_bucket = %(bucket)s.nyc3.digitaloceanspaces.com
bucket_location = nyc3
use_https = True
```

`chmod 600 ~/.s3cfg-basyss`. Probar con `s3cmd -c ~/.s3cfg-basyss ls s3://basyss-prod/`. Con una clave *Limited
Access*, `s3cmd ls` sin bucket da `403`: es normal, la clave no puede listar todos los buckets.

### 10.2 Verificar

```bash
tail -30 ~/basyss/backups/backup.log
ls -lh ~/basyss/backups/ | tail -3
s3cmd -c ~/.s3cfg-basyss ls s3://basyss-prod/backups/daily/ | tail -3
```

### 10.3 Restaurar un backup

> **Pisa la base de producción.** Antes, hacé un backup del estado actual (`~/basyss/scripts/backup.sh`).

```bash
ssh basyss
cd ~/basyss
# si viene de Spaces:
s3cmd -c ~/.s3cfg-basyss get s3://basyss-prod/backups/daily/basyss_<fecha>.sql.gz /tmp/

./scripts/compose.sh stop backend                     # que nadie escriba mientras tanto
gunzip -c backups/basyss_<fecha>.sql.gz | ./scripts/compose.sh exec -T db psql -U postgres -d app -v ON_ERROR_STOP=1
./scripts/compose.sh start backend
curl -s http://127.0.0.1:8001/api/v1/utils/health-check/
```

El dump tiene `--clean --if-exists`: borra y vuelve a crear cada tabla, así que se puede restaurar encima de la base.

### 10.4 Probar una restauración sin tocar producción

En una base aparte, dentro del mismo contenedor:

```bash
cd ~/basyss
./scripts/compose.sh exec -T db createdb -U postgres app_restore
gunzip -c "$(ls -t backups/basyss_*.sql.gz | head -1)" \
  | ./scripts/compose.sh exec -T db psql -U postgres -d app_restore -v ON_ERROR_STOP=1 -q
./scripts/compose.sh exec -T db psql -U postgres -d app_restore -c "select version_num from alembic_version;"
./scripts/compose.sh exec -T db psql -U postgres -d app_restore -c "select count(*) from \"user\";"
./scripts/compose.sh exec -T db dropdb -U postgres app_restore
```

Tiene que dar la misma versión de Alembic y la misma cantidad de usuarios que `app`. Registrar acá la fecha de la
última prueba: **1/12/2026** (`app` y `app_restore` con la misma versión de Alembic `d88fa9140403`, 1 usuario, 1 plan y
14 tablas).

---

## 11. Nginx después de Certbot

Igual que en Charyss: **nunca vuelvas a copiar `deploy/nginx/basyss.conf` encima de
`/etc/nginx/sites-available/basyss`** después de Certbot, porque se pierden el 443 y los certificados.

Para cambiar algo (un header, un `location`, el SSE de la etapa 9):

```bash
git diff HEAD~1 -- deploy/nginx/basyss.conf          # en tu PC: qué cambió
ssh basyss
sudo nano /etc/nginx/sites-available/basyss           # aplicar el cambio a mano
sudo nginx -t && sudo systemctl reload nginx          # si nginx -t falla, no se recarga y todo sigue igual
```

Y dejar el cambio también en `deploy/nginx/basyss.conf`, para que el repo describa lo que corre.

Si se rompe el archivo: copiar el del repo, `sudo nginx -t`, recargar y volver a correr
`sudo certbot --nginx -d basyss.phyros.net`.

**`nginx -t` revisa toda la config, la de Charyss incluida.** Un error en `basyss` impide recargar Nginx, pero no
lo tira: el Nginx que está corriendo sigue sirviendo los dos sitios.

---

## 12. Convivir con Charyss

Reglas para no afectar a CharyssBackend:

- **No tocar** `~/CharyssBackend`, `~/backups`, `~/.s3cfg`, el `crontab` de Charyss (03:00), el `server` de
  `api.charyss.com` ni la zona `login` de Nginx (Basyss usa `basyss_login`).
- **Nada de `docker system prune` ni `docker volume prune`** en este droplet: borran cosas de Charyss. Para Basyss,
  `deploy.sh` ya limpia sus imágenes.
- **Después de cada cambio de infraestructura**, `curl -s -o /dev/null -w '%{http_code}\n' https://api.charyss.com/health` → `200`.
- Los topes de memoria (`mem_limit`) son lo que protege a Charyss: no subirlos sin mirar `free -h`.

### Cuándo preocuparse

| Señal | Comando | Umbral |
|---|---|---|
| RAM libre | `free -m` (columna *available*) | menos de 150 MB de forma sostenida |
| Swap | `free -m` | más de 1 GB en uso |
| Disco | `df -h /` | más del 80 % |
| OOM | `dmesg -T \| grep -i -E "killed process\|out of memory"` | cualquier aparición |
| Basyss al tope | `docker stats --no-stream` | `basyss-backend-1` cerca de 384 MB |

Si pasa alguno, el paso siguiente está en [docs/droplet-propio.md](./docs/droplet-propio.md).

---

## 13. Cuando haya email

Hoy el prototipo **no manda emails** (decisión del 1/12/2026: nada de mensajería todavía). Sin `SMTP_HOST` ni
`EMAILS_FROM_EMAIL`, `settings.emails_enabled` es falso y la app se arregla así (#100):

- Las invitaciones (a la organización y a reclamar un perfil) devuelven el link en el campo `link` de la respuesta, y
  el diálogo muestra "Copiar link" para mandarlo por WhatsApp. Con email, `link` viene vacío.
- No se ofrece "¿Te olvidaste la contraseña?" y `POST /password-recovery/{email}` responde 503 con un mensaje: la
  contraseña la cambia el administrador de la plataforma desde **Usuarios**.
- El frontend sabe si hay email por `GET /api/v1/utils/settings/` (`{"emails_enabled": false}`).
- Al crear una organización con "email del primer administrador", la invitación se crea pero el link no se muestra:
  el administrador de la plataforma entra a **Miembros** de esa organización e invita de nuevo (reemplaza a la
  anterior) para obtener el link.

Para prender el email:

1. **Proveedor.** Lo natural es el relay SMTP de Brevo con la cuenta de Phyros (`/PlatformAccounts/Brevo` en
   Infisical): `smtp-relay.brevo.com:587`, usuario y clave SMTP de Brevo. Ojo: el plan gratis (300 emails por día)
   se comparte con Charyss.
2. **Dominio.** En Brevo → Senders & Domains, autenticar `phyros.net` y cargar en Cloudflare los registros que pide
   (DKIM, SPF y DMARC). Sin eso, los emails van a spam.
3. **Variables** en Infisical (`/Basyss`, prod): `SMTP_HOST`, `SMTP_PORT=587`, `SMTP_TLS=true`, `SMTP_USER`,
   `SMTP_PASSWORD`, `EMAILS_FROM_EMAIL` (por ejemplo `noreply@phyros.net`) y `EMAILS_FROM_NAME=Basyss`. Armar de nuevo
   `.env.prod` ([§4](#4-variables-y-secretos)) y recrear el backend.
4. **Probar**: `POST /api/v1/utils/test-email/` (como administrador de la plataforma) desde `/docs`.
5. **Código**: no hay que tocar nada. Con `SMTP_HOST` y `EMAILS_FROM_EMAIL`, `settings.emails_enabled` pasa a
   verdadero, el link deja de viajar en la respuesta y vuelve "¿Te olvidaste la contraseña?". Las pruebas de los dos
   casos están en `backend/tests/api/routes/test_no_email.py` y `frontend/tests/sin-email.spec.ts`.

---

## 14. Problemas comunes

| Síntoma | Causa probable | Qué hacer |
|---|---|---|
| `https://basyss.phyros.net` da **521/522** | El backend o Nginx no responden | `./scripts/compose.sh ps`; `curl http://127.0.0.1:8001/api/v1/utils/health-check/`; `sudo systemctl status nginx` |
| Da **502 Bad Gateway** | Nginx anda pero el backend no | `./scripts/compose.sh logs --tail 100 backend` |
| Da **526** | Cloudflare en "Full (strict)" sin certificado válido en el origen | `sudo certbot certificates`; volver a correr Certbot |
| **Loop de redirecciones** | Cloudflare en "Flexible" | Ponerlo en "Full (strict)" (ver §5.2) |
| El deploy falla en **pull** con `denied` | El login a GHCR no se hizo o venció | Re-ejecutar el workflow; a mano, `docker login` antes (§6) |
| El deploy falla en **migraciones** | Una migración rompe | La versión anterior sigue andando. Ver el error en el log del workflow; arreglar y deployar de nuevo |
| `backend` se reinicia solo | Se pasa de 384 MB (OOM) o falla al arrancar | `docker inspect basyss-backend-1 --format '{{.State.OOMKilled}}'`; `logs`. Ver §12 |
| `variable is not set: POSTGRES_PASSWORD` | Se corrió `docker compose` pelado | Usar `./scripts/compose.sh` |
| `Falta IMAGE_TAG en .env.image` | No hubo deploy todavía | Correr el workflow Deploy |
| Las fotos no cargan | Spaces o `SPACES_*` mal | `s3cmd -c ~/.s3cfg-basyss ls s3://basyss-prod/` y revisar `.env.prod` |
| `api.charyss.com` dejó de andar | Algo de Basyss tocó lo compartido | `sudo nginx -t`; `free -h`; `docker ps`. Ver §12 y `CharyssBackend/DEPLOYMENT.md` |
| El login devuelve **503** con muchos intentos | El límite de Nginx (5 por segundo por IP) | Esperar unos segundos; es a propósito |

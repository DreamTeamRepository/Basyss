# Pasar Basyss a un droplet propio

Hoy Basyss comparte el droplet de CharyssBackend (1 vCPU, 1 GB de RAM), detrás de su Nginx (ADR 0010). Alcanza para el
prototipo y una organización piloto. Este documento dice **cuándo** deja de alcanzar y **cómo** mudarse sin perder
datos ni tirar a Charyss. El deploy actual está en [deployment.md](../deployment.md).

## Cuándo

Cualquiera de estas señales, sostenida durante unos días (no un pico), alcanza para planificar la mudanza:

| Señal | Cómo se mide (`ssh basyss`) | Umbral |
|---|---|---|
| Poca RAM libre | `free -m`, columna *available* | menos de 150 MB |
| Mucho swap | `free -m` | más de 1 GB en uso, o `vmstat 5` con `si`/`so` distintos de 0 todo el tiempo |
| OOM | `dmesg -T \| grep -i "killed process"` o `docker inspect basyss-backend-1 --format '{{.State.OOMKilled}}'` | cualquier aparición |
| Basyss al tope | `docker stats --no-stream` | `basyss-backend-1` cerca de 384 MB, o `basyss-db-1` cerca de 256 MB |
| Lentitud | tiempo de `curl -w '%{time_total}' https://basyss.phyros.net/api/v1/utils/health-check/` | más de 1 s seguido |
| Disco | `df -h /` | más del 80 % |
| CPU | `uptime` (load average) con 1 vCPU | más de 1 sostenido |

Y estos hitos del plan, aunque las métricas todavía estén bien:

- **Etapa 7 (mesa en vivo)** con varios partidos a la vez: cada tablet manda jugadas seguido y un solo worker se
  vuelve el cuello de botella.
- **Etapa 9 (en vivo para el público, SSE)**: cada persona mirando un partido es una conexión abierta. Con un worker y
  1 GB compartido, esto es lo primero que no entra.
- **Una segunda organización real** o un cliente que paga: ahí también conviene separar las caídas de un producto de
  las del otro.
- **Un problema de Basyss que afecte a Charyss** (OOM, disco lleno, un `nginx -t` roto): es la razón de fondo para separar.

## Opciones

| Opción | Qué implica | Cuándo |
|---|---|---|
| **A. Droplet propio para Basyss** (recomendada) | Un droplet nuevo, solo de Basyss. Charyss no se toca. | La opción por defecto. |
| B. Agrandar el droplet compartido | *Resize* en DigitalOcean: apaga el droplet (Charyss incluido) unos minutos. Siguen compartiendo caídas. | Solo como parche rápido si hay apuro, avisando a Charyss. |
| C. Plataforma administrada (App Platform, base administrada) | Menos mantenimiento, más caro, y Postgres administrado complica LISTEN/NOTIFY (ADR 0007). | Si algún día no queremos operar servidores. |

### Tamaño

Precios de DigitalOcean a diciembre de 2026 (verificarlos al momento de crear el droplet):

| Droplet | RAM / vCPU | Para Basyss |
|---|---|---|
| Basic, US$ 6 | 1 GB / 1 | Igual que hoy pero sin Charyss: ~700 MB para Basyss. Alcanza hasta la etapa 8. |
| **Basic, US$ 12** | 2 GB / 1 | **Recomendado**: 2 workers, Postgres con más buffers, margen para SSE. |
| Basic, US$ 18 | 2 GB / 2 | Si el CPU es el límite (muchas proyecciones o muchos partidos en vivo). |
| Basic, US$ 24 | 4 GB / 2 | Varias organizaciones con partidos en vivo a la vez. |

Región **NYC1** o **NYC3** (la de Spaces), para que backups y fotos no crucen regiones.

## Cómo

El armado actual ya está pensado para esto: todo lo de Basyss vive en `~/basyss`, la imagen sale de GHCR, los
secretos de Infisical y los archivos de Spaces. Mudarse es levantar lo mismo en otro servidor, pasar la base con un
backup y cambiar el DNS. La caída para el público es la del paso 6: unos minutos.

### 1. Preparar el droplet nuevo

1. DigitalOcean → Create → Droplets: Ubuntu 24.04 LTS, el tamaño elegido, proyecto Phyros, hostname `basyss-prod`.
   Autenticación por clave SSH: una clave nueva `basyss-deploy` (`ssh-keygen -t ed25519 -C basyss-deploy -f ~/.ssh/basyss-deploy`).
2. Correr el setup de CharyssBackend, que es el mismo que necesitamos (usuario `deploy`, SSH sin root ni contraseña,
   ufw 22/80/443, 2 GB de swap, Docker, Nginx + Certbot, s3cmd, unattended-upgrades):

   ```bash
   scp ../CharyssBackend/scripts/setup-server.sh root@<IP>:~/
   ssh root@<IP> 'chmod +x ~/setup-server.sh && ~/setup-server.sh'
   ```

   No hace falta `golang-migrate` (es de Charyss). Sumar el tope del journal (CharyssBackend#53):
   `SystemMaxUse=200M` en `/etc/systemd/journald.conf.d/size.conf`.
3. Guardar en Infisical (`/Basyss`, prod) la clave privada `basyss-deploy` y la contraseña de `sudo` de `deploy`.
4. En tu `~/.ssh/config`, `Host basyss` pasa a apuntar al droplet nuevo (y `basyss-db` también):

   ```
   Host basyss
       HostName <IP nueva>
       User deploy
       IdentityFile ~/.ssh/basyss-deploy
   ```

   Dejá un alias temporal `basyss-viejo` al droplet de Charyss para los pasos 5 a 8.

### 2. Bajar el TTL del DNS

Con el proxy de Cloudflare activado, el cambio de IP es casi instantáneo (Cloudflare apunta al origen nuevo y los
navegadores siguen viendo las IP de Cloudflare). Igual, revisar que el registro `basyss` siga en *Proxied*.

### 3. Secretos y archivos de config

```bash
ssh basyss 'mkdir -p ~/basyss'
# .env.prod desde Infisical: deployment.md §4 ("Armar o actualizar ~/basyss/.env.prod")
# ~/.s3cfg-basyss: deployment.md §10.1
```

Los secretos son los mismos (misma base, mismo bucket, misma `SECRET_KEY`: así las sesiones siguen valiendo).

### 4. Ajustar `deploy/compose.prod.yml` al tamaño nuevo

En un PR, antes de mudarse. Con 2 GB, por ejemplo:

| Qué | Hoy (compartido, 1 GB) | Propio, 2 GB |
|---|---|---|
| `WEB_CONCURRENCY` | 1 | 2 |
| `backend.mem_limit` | 384m | 768m |
| `db.mem_limit` | 256m | 512m |
| `shared_buffers` | 64MB | 256MB |
| `effective_cache_size` | 192MB | 1GB |
| `max_connections` | 20 | 40 |
| Puertos | `127.0.0.1:8001`, `127.0.0.1:5433` | pueden quedar igual (no molestan) |

Si el droplet es solo de Basyss, se puede volver a **Traefik** (como el template) en lugar de Nginx. No lo recomendamos:
`deploy.sh`, `backup.sh`, el `server` de Nginx y este documento ya están probados así, y Nginx+Certbot es lo que el
equipo conoce. Traefik solo suma si se van a agregar más servicios con dominio propio en ese droplet. Si se cambia,
es un ADR nuevo que reemplaza al 0010.

### 5. Primer deploy en el droplet nuevo (sin datos todavía)

1. Clave para GitHub Actions en el droplet nuevo y secrets de GitHub (`DEPLOY_HOST`, `DEPLOY_SSH_KEY`,
   `DEPLOY_KNOWN_HOSTS`): [deployment.md §5.3](../deployment.md#53-clave-ssh-y-secrets-de-github). **Ojo**: desde que
   cambiás `DEPLOY_HOST`, los deploys van al droplet nuevo. No mergear a `main` hasta terminar la mudanza.
2. Correr el workflow **Deploy** a mano. Crea una base vacía con el superusuario: sirve para probar que todo levanta.
3. Nginx: copiar `deploy/nginx/basyss.conf` y probar por IP con el header `Host`:
   `curl -H 'Host: basyss.phyros.net' http://<IP nueva>/api/v1/utils/health-check/`.

### 6. Pasar la base (acá empieza la caída)

```bash
# en el droplet viejo: que nadie escriba y backup final
ssh basyss-viejo '~/basyss/scripts/compose.sh stop backend && ~/basyss/scripts/backup.sh'
scp basyss-viejo:basyss/backups/$(ssh basyss-viejo 'ls -t ~/basyss/backups/ | grep sql.gz | head -1') /tmp/basyss-final.sql.gz

# en el droplet nuevo: restaurar encima de la base vacía
scp /tmp/basyss-final.sql.gz basyss:/tmp/
ssh basyss 'cd ~/basyss && ./scripts/compose.sh stop backend \
  && gunzip -c /tmp/basyss-final.sql.gz | ./scripts/compose.sh exec -T db psql -U postgres -d app -v ON_ERROR_STOP=1 -q \
  && ./scripts/compose.sh start backend'
```

Verificar en el nuevo: la versión de Alembic y la cantidad de organizaciones, usuarios y partidos son las mismas que en
el viejo. Las fotos no se mueven: están en Spaces.

### 7. Certificado y DNS

1. Cloudflare → `basyss` → *DNS only* (gris) y cambiar la IP a la del droplet nuevo.
2. `sudo certbot --nginx -d basyss.phyros.net` en el nuevo.
3. Volver a *Proxied* (naranja). `curl -sI https://basyss.phyros.net` → 200.
4. Entrar a la app y revisar una organización con datos reales. Acá termina la caída.

### 8. Backups, monitoreo y limpieza

1. Cron del backup en el droplet nuevo ([deployment.md §5.6](../deployment.md#56-backups)) y un backup a mano.
2. UptimeRobot no cambia (mira el dominio).
3. En el droplet de Charyss, **una semana después** y con backups andando en el nuevo:

   ```bash
   ssh basyss-viejo
   crontab -e                                   # sacar la línea de Basyss (03:30)
   ~/basyss/scripts/compose.sh down             # sin -v: el volumen queda por si acaso
   sudo rm /etc/nginx/sites-enabled/basyss && sudo nginx -t && sudo systemctl reload nginx
   sudo certbot delete --cert-name basyss.phyros.net
   curl -s -o /dev/null -w '%{http_code}\n' https://api.charyss.com/health    # 200
   ```

   Un mes después, si no hizo falta volver: `docker volume rm basyss_db-data basyss_media`, `rm -rf ~/basyss
   ~/.s3cfg-basyss` y sacar `~/.ssh/basyss-actions.pub` de `authorized_keys`. Son borrados sin vuelta atrás: confirmarlos
   antes.
4. Docs: `deployment.md` (servidor, IP, accesos, memoria medida), ADR 0010 (marcarlo como reemplazado o actualizarlo)
   y PhyrosDocs (`Enlaces utiles.md`).

### Volver atrás durante la mudanza

Hasta el paso 8.3, el droplet viejo tiene todo: volver es apuntar el DNS a `142.93.192.35`, `DEPLOY_HOST` al viejo y
`~/basyss/scripts/compose.sh start backend` en el viejo. Si ya hubo escrituras en el nuevo, primero se hace un backup
en el nuevo y se restaura en el viejo (paso 6 al revés).

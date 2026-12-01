# Droplet compartido con CharyssBackend, detrás de su Nginx

Mientras sea un prototipo, Basyss corre en el Droplet de CharyssBackend (1 vCPU, 1 GB de RAM), con su propio Docker
Compose (`deploy/compose.prod.yml`) detrás del Nginx del host, que ya sirve `api.charyss.com` con Certbot. Traefik
(ADR 0007, `compose.deploy.yml` del template) quedó afuera: el 80 y el 443 son de ese Nginx, y moverlos a Traefik era
migrar el SSL de un sistema en producción para ganar nada. La imagen se construye en GitHub Actions y el Droplet solo
hace `pull`, porque compilar el frontend y el backend en 1 GB de RAM lo satura y llena el disco.

La consecuencia es que Basyss y Charyss compiten por la misma RAM. Por eso Basyss corre un solo worker de uvicorn,
cada contenedor tiene un tope de memoria y Postgres es un contenedor propio, chico y separado del de Charyss (que es
otra versión). Mudarse a un Droplet propio cuando haga falta está en `docs/droplet-propio.md`: con este armado es
copiar `deploy/`, restaurar un backup y cambiar el DNS.

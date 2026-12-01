# Deploy en un Droplet de DigitalOcean con Docker Compose

BasquetApp se deploya en un Droplet de DigitalOcean con Docker Compose y Traefik (`compose.yml` + `compose.deploy.yml`
del template), bajo un subdominio de phyros.net (ADR 0005). Postgres corre en el mismo Droplet.

Se eligió sobre FastAPI Cloud para controlar Postgres (LISTEN/NOTIFY para el tiempo real, backups) y tener todo en un
solo lugar. Las consecuencias: los backups, las actualizaciones del sistema y el monitoreo son nuestros. El workflow
de FastAPI Cloud del template se eliminó; el deploy es `deploy-docker-compose.yml`.

**Actualizado por el ADR 0010 (1/12/2026)**: el Droplet es el de CharyssBackend y el proxy es su Nginx, no Traefik.
Sigue en pie lo demás: Droplet de DigitalOcean, Docker Compose y Postgres en el mismo servidor.

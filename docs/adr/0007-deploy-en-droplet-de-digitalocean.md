# Deploy en un Droplet de DigitalOcean con Docker Compose

BasquetApp se deploya en un Droplet de DigitalOcean con Docker Compose y Traefik (`compose.yml` + `compose.deploy.yml`
del template), bajo un subdominio de phyros.net (ADR 0005). Postgres corre en el mismo Droplet.

Se eligió sobre FastAPI Cloud para controlar Postgres (LISTEN/NOTIFY para el tiempo real, backups) y tener todo en un
solo lugar. Las consecuencias: los backups, las actualizaciones del sistema y el monitoreo son nuestros. El workflow
`deploy.yml` (FastAPI Cloud) queda sin usar; el que corresponde es `deploy-docker-compose.yml`.

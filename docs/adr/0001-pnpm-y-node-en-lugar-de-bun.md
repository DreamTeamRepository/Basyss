# pnpm y Node en lugar de Bun

El template (full-stack-fastapi-template) usa Bun para instalar y correr el frontend. Lo cambiamos por Node 26 y pnpm
(workspace en `pnpm-workspace.yaml`) para usar el mismo stack que el resto de los proyectos de Phyros. Al traer cambios
del template, hay que traducir a pnpm todo lo que venga con `bun` o `bunx`: scripts, Dockerfiles y workflows.

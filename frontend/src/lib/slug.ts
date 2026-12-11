/** Mismas reglas que el backend: solo minúsculas, números y guiones (ADR 0005). */
export const SLUG_PATTERN = /^[a-z0-9]+(?:-[a-z0-9]+)*$/
export const SLUG_MAX_LENGTH = 63

/** Identificadores que chocan con rutas propias de la app. */
export const RESERVED_SLUGS = new Set([
  "admin",
  "api",
  "assets",
  "docs",
  "invitacion",
  "login",
  "mesa",
  "plataforma",
  "ranking",
  "recover-password",
  "reset-password",
  "settings",
  "static",
])

/** "Liga Villa María" → "liga-villa-maria". */
export const slugify = (text: string) =>
  text
    .normalize("NFD")
    .replace(/[̀-ͯ]/g, "")
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, "-")
    .replace(/^-+/, "")
    .slice(0, SLUG_MAX_LENGTH)
    .replace(/-+$/, "")

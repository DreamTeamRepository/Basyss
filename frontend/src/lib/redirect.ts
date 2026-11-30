/**
 * Devuelve el destino si es una ruta interna ("/algo"), o undefined.
 * Descarta "//otro-sitio" y "/\otro-sitio", que el navegador trata como externos.
 */
export const safeRedirect = (value: unknown): string | undefined => {
  if (typeof value !== "string") return undefined
  if (!value.startsWith("/") || value.startsWith("//")) return undefined
  if (value.startsWith("/\\")) return undefined
  return value
}

/** Los dos formatos de una placa (ADR 0012), en px de la imagen final.
 *
 * Cada formato reparte el alto en tres franjas fijas, para que todas las placas se vean
 * de la misma familia:
 * - `content`: donde va el protagonista de la placa (lo que arma cada placa). En la
 *   historia deja libres ~250 px arriba (el perfil) y ~250 px abajo (la barra de
 *   respuesta) de una historia común, y reparte el resto para que no quede un hueco.
 * - `band`: la banda del sponsor (o de Basyss).
 * - `footer`: el pie con el link y la marca chica.
 */
export const PLACA_FORMATS = {
  story: {
    label: "Historia",
    width: 1080,
    height: 1920,
    content: { top: 250, height: 1150 },
    band: { top: 1450 },
    footer: { top: 1610 },
  },
  post: {
    label: "Post",
    width: 1080,
    height: 1350,
    content: { top: 64, height: 950 },
    band: { top: 1050 },
    footer: { top: 1212 },
  },
} as const

export type PlacaFormat = keyof typeof PLACA_FORMATS

export const PLACA_FORMAT_KEYS = Object.keys(PLACA_FORMATS) as PlacaFormat[]

/** Margen a los costados, igual en los dos formatos. */
export const PLACA_PADDING_X = 72

/** El alto de la banda del sponsor y del pie. */
export const PLACA_BAND_HEIGHT = 120
export const PLACA_FOOTER_HEIGHT = 60

/** Colores fijos de las placas: no cambian con el modo oscuro de quien la genera. */
export const PLACA_COLORS = {
  ink: "oklch(0.205 0.045 266)",
  inkDeep: "oklch(0.16 0.04 266)",
  flare: "oklch(0.72 0.18 50)",
  white: "#FFFFFF",
  // Texto secundario sobre tinta o sobre los colores de los equipos ya oscurecidos.
  soft: "rgba(255, 255, 255, 0.78)",
  line: "rgba(255, 255, 255, 0.22)",
} as const

/** La familia de la interfaz (DESIGN.md): Archivo, condensada para marca y números. */
export const PLACA_FONT =
  '"Archivo Variable", ui-sans-serif, system-ui, sans-serif'

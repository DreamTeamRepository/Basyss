/** Colores del escudo de un equipo (E11.2). */

const HEX = /^#?([0-9a-f]{6})$/i

/** Si el texto es un color `#RRGGBB` (con o sin #). */
export const isHexColor = (value: string) => HEX.test(value.trim())

/** El color como lo guarda el backend: `#RRGGBB` en mayúsculas. */
export const normalizeHex = (value: string) => {
  const match = HEX.exec(value.trim())
  return match ? `#${match[1].toUpperCase()}` : value.trim()
}

/** Luminancia relativa de WCAG 2. */
const luminance = (hex: string) => {
  const value = normalizeHex(hex).slice(1)
  const [r, g, b] = [0, 2, 4].map((i) => {
    const c = Number.parseInt(value.slice(i, i + 2), 16) / 255
    return c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4
  })
  return 0.2126 * r + 0.7152 * g + 0.0722 * b
}

/** El contraste de WCAG entre dos colores, de 1 a 21. */
export const contrastRatio = (a: string, b: string) => {
  const [light, dark] = [luminance(a), luminance(b)].sort((x, y) => y - x)
  return (light + 0.05) / (dark + 0.05)
}

/** El texto sobre el color principal: blanco si llega a AA (4,5:1); si no, tinta. Los
 * pares por defecto siempre llevan blanco; un color claro cargado por el equipo, tinta. */
export const textOnColor = (hex: string): "light" | "dark" =>
  isHexColor(hex) && contrastRatio(hex, "#FFFFFF") < 4.5 ? "dark" : "light"

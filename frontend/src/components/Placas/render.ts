import { domToBlob } from "modern-screenshot"

import { PLACA_FORMATS, type PlacaFormat } from "./formats"

const nextFrame = () =>
  new Promise<void>((resolve) => requestAnimationFrame(() => resolve()))

/** Convierte el lienzo de una placa (ya en el DOM, a tamaño real) en un PNG. Espera a
 * que estén las fuentes y las imágenes, y a que los textos terminen de acomodarse. */
export async function placaToPng(node: HTMLElement, format: PlacaFormat) {
  const { width, height } = PLACA_FORMATS[format]
  await Promise.all([
    document.fonts.load('800 100px "Archivo Variable"'),
    document.fonts.load('600 100px "Archivo Variable"'),
  ]).catch(() => undefined)
  await document.fonts.ready
  await Promise.all(
    [...node.querySelectorAll("img")].map((img) =>
      img.decode().catch(() => undefined),
    ),
  )
  // Los textos que se achican para entrar (FitText) se vuelven a medir con las fuentes
  // cargadas: un par de cuadros alcanza para que React los acomode.
  await nextFrame()
  await nextFrame()
  const blob = await domToBlob(node, {
    width,
    height,
    scale: 1,
    type: "image/png",
    // Las imágenes ya vienen como data URL (`images.ts`); si alguna no, que no tarde.
    timeout: 10000,
  })
  if (!blob) throw new Error("No se pudo armar la placa")
  return blob
}

/** Si conviene compartir con la hoja del sistema: el navegador comparte archivos y es un
 * celular o una tablet. En la computadora se descarga, aunque el navegador sepa
 * compartir (Chrome en Windows o Safari en Mac abren una hoja que no sirve para subir a
 * Instagram). */
export const canSharePlaca = (file: File) => {
  if (typeof navigator === "undefined" || !navigator.canShare) return false
  const touch = window.matchMedia?.("(pointer: coarse)").matches ?? false
  if (!touch) return false
  try {
    return navigator.canShare({ files: [file] })
  } catch {
    return false
  }
}

/** Comparte la placa con la hoja del sistema. Sin title ni text: en iOS, con título,
 * Instagram no ofrece "Historias". Devuelve false si quien comparte la cerró. */
export async function sharePlaca(file: File) {
  try {
    await navigator.share({ files: [file] })
    return true
  } catch (error) {
    if (error instanceof DOMException && error.name === "AbortError")
      return false
    throw error
  }
}

export function downloadPlaca(blob: Blob, fileName: string) {
  const url = URL.createObjectURL(blob)
  const link = document.createElement("a")
  link.href = url
  link.download = fileName
  document.body.appendChild(link)
  link.click()
  link.remove()
  setTimeout(() => URL.revokeObjectURL(url), 10000)
}

/** Un nombre de archivo sin acentos ni espacios: "resultado-mkt-tyg-historia.png". */
export const placaFileName = (parts: string[], format: PlacaFormat) =>
  `${[...parts, PLACA_FORMATS[format].label]
    .join("-")
    .normalize("NFD")
    .replace(/[\u0300-\u036f]/g, "")
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, "-")
    .replace(/^-|-$/g, "")}.png`

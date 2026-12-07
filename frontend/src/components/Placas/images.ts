import { useEffect, useState } from "react"

import { photoSrc } from "@/lib/people"

/** Las imágenes de una placa (escudos, logo del sponsor) se pasan a data URL antes de
 * convertirla a PNG: en producción vienen del CDN de Spaces, que es otro origen, y una
 * imagen de otro origen sin CORS "ensucia" el lienzo y no se puede exportar. Se piden
 * con CORS; si fallan (el bucket no lo permite, no hay red), la placa sale igual sin esa
 * imagen: cada placa decide qué muestra en su lugar (la sigla, el nombre solo). */

const cache = new Map<string, Promise<string | null>>()

const readAsDataUrl = (blob: Blob) =>
  new Promise<string>((resolve, reject) => {
    const reader = new FileReader()
    reader.onload = () => resolve(reader.result as string)
    reader.onerror = () => reject(reader.error)
    reader.readAsDataURL(blob)
  })

/** La imagen como data URL, o null si no se pudo leer. Cada URL se pide una sola vez. */
export const imageToDataUrl = (url: string): Promise<string | null> => {
  const src = photoSrc(url) ?? url
  let pending = cache.get(src)
  if (!pending) {
    pending = (async () => {
      try {
        // Con otra URL que la del <img> de la página: si no, el navegador (o el CDN)
        // puede devolver la copia guardada de ese pedido, que vino sin los encabezados
        // de CORS, y la lectura falla.
        const corsSrc = `${src}${src.includes("?") ? "&" : "?"}placa=1`
        const response = await fetch(corsSrc, {
          mode: "cors",
          credentials: "omit",
        })
        if (!response.ok) return null
        const blob = await response.blob()
        if (!blob.type.startsWith("image/")) return null
        return await readAsDataUrl(blob)
      } catch {
        return null
      }
    })()
    cache.set(src, pending)
  }
  return pending
}

/** Una imagen ya lista para la placa: su data URL, o null si no hay o no se pudo leer. */
export type PlacaImage = (url: string | null | undefined) => string | null

/** Resuelve las imágenes de una placa. `ready` en false mientras se piden; `missing`,
 * las que no se pudieron leer. */
export const usePlacaImages = (urls: Array<string | null | undefined>) => {
  const wanted = [...new Set(urls.filter((u): u is string => Boolean(u)))]
  const key = wanted.join("\n")
  const [resolved, setResolved] = useState<{
    key: string
    images: Map<string, string | null>
  }>({ key: "", images: new Map() })
  // biome-ignore lint/correctness/useExhaustiveDependencies: depende de las URLs (key)
  useEffect(() => {
    let active = true
    Promise.all(
      wanted.map(async (u) => [u, await imageToDataUrl(u)] as const),
    ).then((entries) => {
      if (active) setResolved({ key, images: new Map(entries) })
    })
    return () => {
      active = false
    }
  }, [key])
  const ready = resolved.key === key
  const image: PlacaImage = (url) =>
    url && ready ? (resolved.images.get(url) ?? null) : null
  // Las que no se pudieron leer: la placa sale sin ellas.
  const missing = ready
    ? wanted.filter((url) => resolved.images.get(url) === null)
    : []
  return { ready, image, missing }
}

import {
  type CSSProperties,
  useEffect,
  useLayoutEffect,
  useRef,
  useState,
} from "react"

/** Un contador que sube cuando terminan de cargar fuentes: lo medido con la fuente de
 * reemplazo ya no vale. */
const useFontsLoaded = () => {
  const [tick, setTick] = useState(0)
  useEffect(() => {
    let active = true
    const bump = () => active && setTick((t) => t + 1)
    document.fonts?.ready.then(bump)
    document.fonts?.addEventListener("loadingdone", bump)
    return () => {
      active = false
      document.fonts?.removeEventListener("loadingdone", bump)
    }
  }, [])
  return tick
}

interface FitTextProps {
  text: string
  /** Lo que se muestra si el texto no entra ni con la letra más chica (la sigla). */
  fallback?: string | null
  /** Tamaño de la letra, en px de la placa. */
  size: number
  /** El más chico al que se puede achicar antes de pasar al `fallback`. */
  minSize?: number
  /** Cuántas líneas puede ocupar. */
  lines?: number
  lineHeight?: number
  style?: CSSProperties
}

/** Un texto de placa que nunca se corta: si no entra en su ancho y en sus líneas, se
 * achica de a poco hasta `minSize`; si tampoco, pasa al `fallback` (por ejemplo, la sigla
 * en vez del nombre del equipo). El ancho lo pone quien lo contiene. */
export function FitText({
  text,
  fallback,
  size,
  minSize = Math.round(size * 0.72),
  lines = 1,
  lineHeight = 1,
  style,
}: FitTextProps) {
  const ref = useRef<HTMLDivElement>(null)
  const fonts = useFontsLoaded()
  const candidates: Array<[string, number]> = []
  for (const value of fallback && fallback !== text
    ? [text, fallback]
    : [text]) {
    for (let s = size; s > minSize; s = Math.floor(s * 0.94)) {
      candidates.push([value, s])
    }
    candidates.push([value, minSize])
  }
  const signature = `${text}|${fallback}|${size}|${minSize}|${lines}|${fonts}`
  const [state, setState] = useState({ signature, index: 0 })
  const index = state.signature === signature ? state.index : 0
  const [value, fontSize] = candidates[Math.min(index, candidates.length - 1)]

  useLayoutEffect(() => {
    const el = ref.current
    if (!el) return
    // Media línea de tolerancia: el alto real de cada línea redondea hacia arriba y
    // una línea de más suma una entera.
    const maxHeight = fontSize * lineHeight * (lines + 0.5)
    const overflows =
      el.scrollWidth > el.clientWidth + 1 || el.scrollHeight > maxHeight
    if (overflows && index < candidates.length - 1) {
      setState({ signature, index: index + 1 })
    } else if (state.signature !== signature) {
      setState({ signature, index })
    }
  })

  return (
    <div
      ref={ref}
      style={{
        ...style,
        fontSize,
        lineHeight,
        overflowWrap: "normal",
        wordBreak: "normal",
        hyphens: "none",
        maxWidth: "100%",
      }}
    >
      {value}
    </div>
  )
}

export default FitText

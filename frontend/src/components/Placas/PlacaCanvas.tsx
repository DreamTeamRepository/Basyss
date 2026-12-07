import {
  type CSSProperties,
  forwardRef,
  type ReactNode,
  useLayoutEffect,
  useRef,
  useState,
} from "react"

import type { TeamBrand } from "@/client"
import { textOnColor } from "@/lib/brand"
import { FitText } from "./FitText"
import {
  PLACA_BAND_HEIGHT,
  PLACA_COLORS,
  PLACA_FONT,
  PLACA_FOOTER_HEIGHT,
  PLACA_FORMATS,
  PLACA_PADDING_X,
  type PlacaFormat,
} from "./formats"

/** Dónde se ven las páginas públicas: va escrito en el pie de cada placa. */
export const PLACA_HOST = "basyss.phyros.net"

/** El sponsor ya listo para la placa: el logo como data URL (o null si no tiene o no se
 * pudo leer). */
export interface PlacaSponsor {
  name: string
  logo: string | null
}

/** La pelota de Basyss, dibujada acá para no depender de otro archivo. */
const BasyssIcon = ({ size }: { size: number }) => (
  <svg
    xmlns="http://www.w3.org/2000/svg"
    viewBox="0 0 32 32"
    width={size}
    height={size}
    aria-hidden
    style={{ flexShrink: 0 }}
  >
    <circle
      cx="16"
      cy="16"
      r="14"
      fill="#F97316"
      stroke="#7C2D12"
      strokeWidth="1.5"
    />
    <path
      d="M2 16h28M16 2v28M6.1 6.1c5.5 5.5 5.5 14.3 0 19.8M25.9 6.1c-5.5 5.5-5.5 14.3 0 19.8"
      fill="none"
      stroke="#7C2D12"
      strokeWidth="1.5"
    />
  </svg>
)

/** "BASYSS" en la voz de marca, con "SYSS" en naranja vivo (sobre tinta). */
export const BasyssWordmark = ({ size }: { size: number }) => (
  <span
    style={{
      fontStretch: "68%",
      fontWeight: 800,
      fontSize: size,
      letterSpacing: "0.02em",
      lineHeight: 1,
      textTransform: "uppercase",
      color: PLACA_COLORS.white,
    }}
  >
    Ba<span style={{ color: PLACA_COLORS.flare }}>syss</span>
  </span>
)

/** La banda del sponsor: "Presentado por", el logo y el nombre. Sin sponsor, Basyss. */
export function PlacaSponsorBand({
  sponsor,
}: {
  sponsor: PlacaSponsor | null | undefined
}) {
  return (
    <div
      style={{
        height: PLACA_BAND_HEIGHT,
        borderRadius: 20,
        display: "flex",
        alignItems: "center",
        gap: 28,
        padding: "0 36px",
        background: "rgba(255, 255, 255, 0.08)",
        border: "2px solid rgba(255, 255, 255, 0.14)",
        color: PLACA_COLORS.white,
      }}
    >
      {sponsor ? (
        sponsor.logo && (
          <div
            style={{
              width: 84,
              height: 84,
              flexShrink: 0,
              borderRadius: 16,
              background: PLACA_COLORS.white,
              display: "flex",
              alignItems: "center",
              justifyContent: "center",
              padding: 8,
            }}
          >
            <img
              src={sponsor.logo}
              alt=""
              style={{
                maxWidth: "100%",
                maxHeight: "100%",
                objectFit: "contain",
              }}
            />
          </div>
        )
      ) : (
        <BasyssIcon size={72} />
      )}
      <div style={{ minWidth: 0, flex: 1 }}>
        <div
          style={{
            fontSize: 22,
            fontWeight: 700,
            letterSpacing: "0.14em",
            textTransform: "uppercase",
            color: PLACA_COLORS.soft,
            lineHeight: 1.2,
          }}
        >
          {sponsor ? "Presentado por" : "Estadísticas de la liga en"}
        </div>
        {sponsor ? (
          <FitText
            text={sponsor.name}
            size={38}
            minSize={26}
            lineHeight={1.2}
            style={{ fontWeight: 700 }}
          />
        ) : (
          <div style={{ marginTop: 6 }}>
            <BasyssWordmark size={44} />
          </div>
        )}
      </div>
    </div>
  )
}

/** El pie: el link donde seguir mirando y la marca chica. */
export function PlacaFooter({ link }: { link: string }) {
  return (
    <div
      style={{
        height: PLACA_FOOTER_HEIGHT,
        display: "flex",
        justifyContent: "space-between",
        alignItems: "center",
        gap: 24,
        color: PLACA_COLORS.soft,
        fontSize: 26,
        fontWeight: 600,
      }}
    >
      <span style={{ minWidth: 0 }}>{link}</span>
      <span
        style={{
          display: "flex",
          alignItems: "center",
          gap: 12,
          flexShrink: 0,
        }}
      >
        <BasyssIcon size={36} />
        <BasyssWordmark size={40} />
      </span>
    </div>
  )
}

/** El protagonista, centrado en su zona y achicado si no entra (por ejemplo, con dos
 * nombres largos y el MVP en el post): nunca se sale ni pisa la banda del sponsor. */
function FitZone({
  height,
  children,
}: {
  height: number
  children: ReactNode
}) {
  const inner = useRef<HTMLDivElement>(null)
  const [scale, setScale] = useState(1)
  useLayoutEffect(() => {
    const el = inner.current
    if (!el) return
    const measure = () => {
      // offsetHeight no cambia con el transform: es el alto natural.
      const natural = el.offsetHeight
      setScale(natural > height ? height / natural : 1)
    }
    measure()
    const observer = new ResizeObserver(measure)
    observer.observe(el)
    return () => observer.disconnect()
  }, [height])
  return (
    <div
      style={{
        height,
        display: "flex",
        alignItems: "center",
        justifyContent: "center",
      }}
    >
      <div
        ref={inner}
        style={{
          width: "100%",
          flexShrink: 0,
          transform: scale < 1 ? `scale(${scale})` : undefined,
          transformOrigin: "center",
        }}
      >
        {children}
      </div>
    </div>
  )
}

interface PlacaCanvasProps {
  format: PlacaFormat
  /** El fondo: un color o un degradé de CSS. Por defecto, la tinta. */
  background?: string
  /** Capas de fondo (por ejemplo, las dos mitades con los colores de los equipos). */
  backdrop?: ReactNode
  sponsor: PlacaSponsor | null | undefined
  /** El texto del pie, a la izquierda de la marca. */
  link: string
  /** El protagonista de la placa: va centrado en la zona de contenido (`formats.ts`)
   * y, si no entra, se achica entero. */
  children: ReactNode
}

/** El lienzo de una placa, a tamaño real (1080 de ancho): fondo, zona de contenido,
 * banda del sponsor y pie. Se dibuja fuera de la pantalla y se pasa a PNG con
 * `placaToPng` (lo hace `SharePlacaButton`). */
export const PlacaCanvas = forwardRef<HTMLDivElement, PlacaCanvasProps>(
  function PlacaCanvas(
    { format, background, backdrop, sponsor, link, children },
    ref,
  ) {
    const f = PLACA_FORMATS[format]
    const zone = (top: number, height?: number): CSSProperties => ({
      position: "absolute",
      left: PLACA_PADDING_X,
      right: PLACA_PADDING_X,
      top,
      height,
    })
    return (
      <div
        ref={ref}
        data-placa-format={format}
        style={{
          position: "relative",
          width: f.width,
          height: f.height,
          overflow: "hidden",
          background: background ?? PLACA_COLORS.ink,
          color: PLACA_COLORS.white,
          fontFamily: PLACA_FONT,
          fontSynthesis: "none",
          textAlign: "left",
          letterSpacing: "normal",
          WebkitFontSmoothing: "antialiased",
        }}
      >
        {backdrop}
        <div style={zone(f.content.top, f.content.height)}>
          <FitZone height={f.content.height}>{children}</FitZone>
        </div>
        <div style={zone(f.band.top)}>
          <PlacaSponsorBand sponsor={sponsor} />
        </div>
        <div style={zone(f.footer.top)}>
          <PlacaFooter link={link} />
        </div>
      </div>
    )
  },
)

/** El color de un equipo como fondo de una placa con texto blanco: si es claro (un
 * amarillo, un blanco), se oscurece hasta que el blanco se lea. */
export const placaTeamColor = (hex: string) =>
  textOnColor(hex) === "dark"
    ? `color-mix(in oklab, ${hex} 45%, ${PLACA_COLORS.inkDeep})`
    : hex

interface PlacaCrestProps {
  name: string
  shortName?: string | null
  brand: TeamBrand | null | undefined
  /** El escudo como data URL (`usePlacaImages`), o null: va la sigla sobre el color. */
  image: string | null
  size: number
}

/** El escudo del equipo en una placa o, si no tiene (o no se pudo leer), su sigla sobre
 * el color principal con el secundario de borde, como `TeamCrest`. */
export function PlacaCrest({
  name,
  shortName,
  brand,
  image,
  size,
}: PlacaCrestProps) {
  if (image) {
    return (
      <img
        src={image}
        alt=""
        width={size}
        height={size}
        style={{ width: size, height: size, objectFit: "contain" }}
      />
    )
  }
  const primary = brand?.primary_color ?? PLACA_COLORS.inkDeep
  const secondary = brand?.secondary_color ?? PLACA_COLORS.white
  const text = shortName || name.slice(0, 1)
  return (
    <div
      style={{
        width: size,
        height: size,
        borderRadius: "50%",
        background: primary,
        boxShadow: `inset 0 0 0 ${Math.round(size * 0.045)}px ${secondary}, 0 0 0 ${Math.round(size * 0.03)}px rgba(255, 255, 255, 0.85)`,
        color:
          textOnColor(primary) === "light"
            ? PLACA_COLORS.white
            : PLACA_COLORS.ink,
        display: "flex",
        alignItems: "center",
        justifyContent: "center",
        padding: `0 ${Math.round(size * 0.14)}px`,
        textAlign: "center",
      }}
    >
      <FitText
        text={text.toUpperCase()}
        size={Math.round(size * 0.38)}
        minSize={Math.round(size * 0.2)}
        style={{ fontStretch: "68%", fontWeight: 900, letterSpacing: "0.02em" }}
      />
    </div>
  )
}

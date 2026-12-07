import type { TeamBrand } from "@/client"
import { textOnColor } from "@/lib/brand"
import { photoSrc } from "@/lib/people"
import { cn } from "@/lib/utils"

const SIZES = {
  // El de las filas de partidos y de la tabla (DESIGN.md, 20 px).
  sm: "size-5 text-[0.625rem]",
  md: "size-9 text-[0.6875rem]",
  lg: "size-16 text-base",
} as const

interface TeamCrestProps {
  name: string
  /** La sigla, para cuando no hay escudo. Sin sigla, la inicial del nombre. */
  shortName?: string | null
  /** Sin escudo todavía (un cupo sin equipo): no se muestra nada. */
  brand: TeamBrand | null | undefined
  size?: keyof typeof SIZES
  className?: string
}

/** El escudo del equipo o, si no tiene, su sigla sobre el color principal, con el
 * secundario de borde. En chico (sm) solo entra la inicial. */
const TeamCrest = ({
  name,
  shortName,
  brand,
  size = "md",
  className,
}: TeamCrestProps) => {
  if (!brand) return null
  if (brand.crest_url) {
    return (
      <img
        src={photoSrc(brand.crest_url)}
        alt={name}
        className={cn(
          "inline-block shrink-0 object-contain",
          SIZES[size],
          className,
        )}
      />
    )
  }
  const text =
    size === "sm"
      ? (shortName || name).slice(0, 1)
      : shortName || name.slice(0, 1)
  // La sigla va en un ::before: así no se mezcla con el texto de la fila (ni con lo que
  // se copia), y el lector de pantalla lee el nombre.
  return (
    <span
      role="img"
      aria-label={name}
      data-text={text}
      className={cn(
        "inline-flex shrink-0 items-center justify-center rounded-full font-bold leading-none select-none before:content-[attr(data-text)]",
        textOnColor(brand.primary_color) === "light"
          ? "text-white"
          : "text-ink",
        SIZES[size],
        className,
      )}
      style={{
        backgroundColor: brand.primary_color,
        boxShadow: `inset 0 0 0 ${size === "lg" ? 3 : size === "md" ? 2 : 1.5}px ${brand.secondary_color}`,
      }}
    />
  )
}

export default TeamCrest

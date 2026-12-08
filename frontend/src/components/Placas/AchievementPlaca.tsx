import type { PublicAchievement } from "@/client"
import { localParts } from "@/lib/schedule"
import { FitText } from "./FitText"
import {
  PLACA_COLORS,
  PLACA_FORMATS,
  PLACA_PADDING_X,
  type PlacaFormat,
} from "./formats"
import type { PlacaImage } from "./images"
import { PLACA_HOST, PlacaCanvas } from "./PlacaCanvas"
import SharePlacaButton from "./SharePlacaButton"

/** Lo que dice la placa de cada tipo de logro. Lo arma `ACHIEVEMENT_KINDS`
 * (`components/Public/Achievements.tsx`), así un tipo nuevo sale en la placa con los
 * mismos textos que en su tarjeta. */
export interface AchievementPlacaText {
  /** Qué es, gigante y en mayúsculas: "Récord personal", "Primer doble-doble". */
  title: string
  /** Lo que va en el cuadrado de la tarjeta ("31", "DD", "MVP"): es el protagonista si
   * el logro no tiene un número ni estadísticas. */
  badge: string
  /** La línea del partido ("Récord personal de Lucas Ferreyra: 31 puntos"), para el
   * texto alternativo. */
  line: string
  /** El rótulo debajo del número, si no es el de su estadística ("Partidos seguidos
   * con 10+ puntos" en una racha, E12.2). */
  heroLabel?: string
  /** La línea de abajo, si no es "Su anterior: …" (`null`, ninguna). */
  footnote?: string | null
}

/** Un número protagonista y lo que cuenta. */
interface HeroStat {
  value: string
  label: string
}

/** Cómo se llama cada estadística debajo de su número. */
const STAT_LABELS: Record<string, string> = {
  points: "Puntos",
  rebounds: "Rebotes",
  assists: "Asistencias",
  steals: "Robos",
  blocks: "Tapas",
  efficiency: "Valoración",
  // Los del MVP del público (E12.6).
  votes: "Votos",
}

/** Los premios (E12.3): MVP del partido, de la fecha y equipo ideal de la fecha. */
const AWARD_KINDS = new Set<PublicAchievement["kind"]>([
  "game_mvp",
  "round_mvp",
  "round_ideal_team",
])

const lineValue = (a: PublicAchievement, stat: string) =>
  (a.line as unknown as Record<string, number>)[stat] ?? 0

/** El protagonista de la placa, el mismo para todos los tipos: las estadísticas que
 * cuenta el logro (las que llegaron a 10 en un doble-doble), si no su número (el récord,
 * un hito) y, si no tiene ninguno de los dos, su sigla ("MVP"). Los premios (E12.3), su
 * valoración: su número es cuántas veces van, y eso ya lo dice el título. */
export const achievementHero = (
  a: PublicAchievement,
  badge: string,
  heroLabel?: string,
): HeroStat[] => {
  if (AWARD_KINDS.has(a.kind))
    return [{ value: String(a.line.efficiency), label: STAT_LABELS.efficiency }]
  if (a.stats && a.stats.length > 0)
    return a.stats.map((stat) => ({
      value: String(lineValue(a, stat)),
      label: STAT_LABELS[stat] ?? stat,
    }))
  if (a.value !== null && a.value !== undefined)
    return [
      {
        value: a.value.toLocaleString("es-AR"),
        label: heroLabel ?? STAT_LABELS[a.stat ?? ""] ?? "",
      },
    ]
  return [{ value: badge, label: "" }]
}

/** "7/3/2027", en la hora de Argentina. */
const shortDate = (iso: string) => {
  const [year, month, day] = localParts(iso).day.split("-").map(Number)
  return `${day}/${month}/${year}`
}

/** "Fecha 6 · 7/3/2027". */
const whenText = (a: PublicAchievement) =>
  [a.round_name, a.played_at ? shortDate(a.played_at) : null]
    .filter(Boolean)
    .join(" · ")

/** "Maxikiosco Tato · vs. Tiro y Gimnasia". */
const teamText = (a: PublicAchievement) =>
  [a.team_name, a.opponent_name ? `vs. ${a.opponent_name}` : null]
    .filter(Boolean)
    .join(" · ")

/** Lo que cambia entre la historia y el post. El número y su rótulo dependen de cuántos
 * son (uno, dos o tres): con varios, cada uno tiene su columna del mismo ancho. */
const SIZES = {
  story: {
    title: 120,
    hero: [600, 400, 300],
    label: [44, 36, 30],
    name: 76,
    team: 36,
    gap: 40,
  },
  post: {
    title: 104,
    hero: [460, 340, 260],
    label: [38, 32, 26],
    name: 64,
    team: 32,
    gap: 28,
  },
} as const

/** Un título con guion ("Primer doble-doble") no se parte en el guion: si no entra en
 * una línea, se corta entre palabras. */
const noHyphenBreak = (text: string) => text.replace(/-/g, "-\u2060")

interface AchievementPlacaProps {
  format: PlacaFormat
  achievement: PublicAchievement
  text: AchievementPlacaText
  image: PlacaImage
}

/** La placa de un logro (E12.4), como la "3 · Hito o récord" del mockup: arriba el torneo
 * y la fecha, qué es ("RÉCORD PERSONAL"), el número gigante como protagonista (o las
 * estadísticas que llegaron a 10), quién lo hizo con su equipo y el rival, y el récord
 * anterior si es un récord. Sobre la tinta con un brillo naranja, igual para todos los
 * equipos: el protagonista es el logro. */
export function AchievementPlaca({
  format,
  achievement: a,
  text,
  image,
}: AchievementPlacaProps) {
  const s = SIZES[format]
  const width = PLACA_FORMATS[format].width - 2 * PLACA_PADDING_X
  const hero = achievementHero(a, text.badge, text.heroLabel)
  const columns = Math.min(hero.length, s.hero.length) - 1
  // Un número largo ("1.000", un hito de E12.2) no entra en el ancho de la historia
  // con el tamaño de uno o dos dígitos: se achica (en el post ya entra).
  const heroSize =
    hero.length === 1 && hero[0].value.length > 4
      ? Math.min(s.hero[columns], 480)
      : s.hero[columns]
  const labelSize = s.label[columns]
  const previous = footnote(a, text)

  return (
    <PlacaCanvas
      format={format}
      background={`radial-gradient(120% 70% at 50% 34%, oklch(0.35 0.09 41) 0%, ${PLACA_COLORS.ink} 70%)`}
      sponsor={
        a.sponsor
          ? { name: a.sponsor.name, logo: image(a.sponsor.logo_url) }
          : null
      }
      link={`Mirá sus logros en ${PLACA_HOST}`}
    >
      <div
        style={{
          width,
          display: "flex",
          flexDirection: "column",
          alignItems: "center",
          textAlign: "center",
          gap: s.gap,
        }}
      >
        <div style={{ width: "100%" }}>
          <FitText
            text={a.tournament_name}
            size={34}
            minSize={26}
            lines={2}
            lineHeight={1.2}
            style={{
              fontWeight: 800,
              letterSpacing: "0.18em",
              textTransform: "uppercase",
              color: PLACA_COLORS.flare,
            }}
          />
          <div
            style={{
              marginTop: 10,
              fontSize: 28,
              fontWeight: 600,
              lineHeight: 1.2,
              letterSpacing: "0.1em",
              textTransform: "uppercase",
              color: PLACA_COLORS.soft,
            }}
          >
            {whenText(a)}
          </div>
        </div>
        <div style={{ width: "100%" }}>
          <FitText
            text={noHyphenBreak(text.title)}
            size={s.title}
            minSize={Math.round(s.title * 0.6)}
            lines={2}
            lineHeight={0.92}
            style={{
              fontStretch: "66%",
              fontWeight: 900,
              letterSpacing: "0.01em",
              textTransform: "uppercase",
            }}
          />
        </div>
        <div style={{ width: "100%", display: "flex", gap: 24 }}>
          {hero.map((stat) => (
            <div
              key={stat.label || stat.value}
              style={{
                flex: 1,
                minWidth: 0,
                display: "flex",
                flexDirection: "column",
                alignItems: "center",
              }}
            >
              <div
                style={{
                  fontStretch: "62%",
                  fontWeight: 900,
                  fontSize: heroSize,
                  lineHeight: 0.9,
                  letterSpacing: "-0.01em",
                  fontVariantNumeric: "tabular-nums lining-nums",
                  whiteSpace: "nowrap",
                  textShadow: `0 0 80px color-mix(in oklab, ${PLACA_COLORS.flare} 45%, transparent)`,
                }}
              >
                {stat.value}
              </div>
              {stat.label && (
                <div style={{ marginTop: 16, width: "100%" }}>
                  <FitText
                    text={stat.label}
                    size={labelSize}
                    minSize={Math.round(labelSize * 0.7)}
                    lineHeight={1.1}
                    style={{
                      fontWeight: 800,
                      letterSpacing: hero.length > 1 ? "0.14em" : "0.26em",
                      // El espaciado suma a la derecha de la última letra: se
                      // compensa para que quede centrado debajo del número.
                      textIndent: hero.length > 1 ? "0.14em" : "0.26em",
                      textTransform: "uppercase",
                      whiteSpace: "nowrap",
                    }}
                  />
                </div>
              )}
            </div>
          ))}
        </div>
        <div style={{ width: "100%" }}>
          <FitText
            text={a.name}
            size={s.name}
            minSize={Math.round(s.name * 0.6)}
            lineHeight={1}
            style={{
              fontStretch: "68%",
              fontWeight: 800,
              letterSpacing: "0.02em",
              textTransform: "uppercase",
              whiteSpace: "nowrap",
            }}
          />
          <FitText
            text={teamText(a)}
            size={s.team}
            minSize={24}
            lines={2}
            lineHeight={1.2}
            style={{
              marginTop: 12,
              fontWeight: 600,
              color: PLACA_COLORS.soft,
            }}
          />
          {previous && (
            <div
              style={{
                marginTop: 20,
                fontSize: 32,
                fontWeight: 700,
                lineHeight: 1.2,
                color: PLACA_COLORS.soft,
                fontVariantNumeric: "tabular-nums lining-nums",
              }}
            >
              {previous}
            </div>
          )}
        </div>
      </div>
    </PlacaCanvas>
  )
}

/** La línea de abajo: la que da el tipo o, si no, el récord anterior. */
const footnote = (a: PublicAchievement, text: AchievementPlacaText) => {
  if (text.footnote !== undefined) return text.footnote
  return a.previous !== null && a.previous !== undefined
    ? `Su anterior: ${a.previous}`
    : null
}

/** El texto alternativo de la placa del logro. */
const achievementAlt = (
  a: PublicAchievement,
  text: AchievementPlacaText,
  format: PlacaFormat,
) =>
  [
    `Placa del logro de ${a.name} en formato ${format === "story" ? "historia" : "post"}`,
    text.line,
    [teamText(a), a.tournament_name, whenText(a)].filter(Boolean).join(", "),
    footnote(a, text),
  ]
    .filter(Boolean)
    .join(". ")

interface AchievementPlacaButtonProps {
  achievement: PublicAchievement
  text: AchievementPlacaText
  className?: string
}

/** El botón (solo el ícono) "Compartir placa: <logro>", en la tarjeta del logro en la
 * página del jugador y en su línea en la página del partido. Los menores no tienen
 * logros públicos (la API no los devuelve), así que nunca tienen placa. */
export function AchievementPlacaButton({
  achievement,
  text,
  className,
}: AchievementPlacaButtonProps) {
  return (
    <SharePlacaButton
      label={`Compartir placa: ${text.line}`}
      title={`Placa del logro de ${achievement.name}`}
      compact
      className={className}
      fileName={["logro", achievement.name, text.title]}
      alt={(format) => achievementAlt(achievement, text, format)}
      images={[achievement.sponsor?.logo_url]}
      render={(format, image) => (
        <AchievementPlaca
          format={format}
          achievement={achievement}
          text={text}
          image={image}
        />
      )}
    />
  )
}

export default AchievementPlaca

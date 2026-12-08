import type { CSSProperties, ReactNode } from "react"

import type {
  PublicAchievement,
  PublicSeasonSummary,
  SeasonTotals,
} from "@/client"
import { byImportance } from "@/lib/achievements"
import { localParts } from "@/lib/schedule"
import { FitText } from "./FitText"
import { PLACA_COLORS, type PlacaFormat } from "./formats"
import type { PlacaImage } from "./images"
import {
  PLACA_HOST,
  PlacaCanvas,
  PlacaCrest,
  placaTeamColor,
} from "./PlacaCanvas"
import SharePlacaButton from "./SharePlacaButton"

/** Resumen de temporada (E12.7): una serie de placas al terminar el torneo, como la
 * "5 · Tu temporada" del mockup. Cada una con un solo protagonista, sobre el color del
 * equipo: la portada (el nombre y sus números), su lugar en los líderes, su mejor
 * partido, la comparación con su torneo anterior y sus logros del torneo. Las que no
 * tienen de qué hablar (sin lugar en los líderes, sin torneo anterior, sin logros) no
 * salen. Los menores no tienen resumen (la API no lo devuelve). */

export type SeasonSlide = "cover" | "leaders" | "best" | "previous" | "awards"

/** Un logro ya escrito para la placa de logros: lo arma la página con los textos de
 * sus tarjetas (`seasonAchievementTexts`), así un tipo nuevo sale igual en los dos
 * lados. Uno por tipo (los récords personales, todos en uno). */
export interface SeasonAchievementText {
  key: string
  /** El tipo, para ordenarlos por importancia (`byImportance`). */
  kind: PublicAchievement["kind"]
  badge: string
  title: string
  detail: string
}

export const SEASON_SLIDE_TITLES: Record<SeasonSlide, string> = {
  cover: "Tu temporada",
  leaders: "Tu lugar en los líderes",
  best: "Tu mejor partido",
  previous: "Contra tu torneo anterior",
  awards: "Tus logros del torneo",
}

/** Cómo se llama el archivo de cada placa: "temporada-lucas-ferreyra-portada-historia.png". */
const SLIDE_FILES: Record<SeasonSlide, string> = {
  cover: "portada",
  leaders: "lideres",
  best: "mejor-partido",
  previous: "torneo-anterior",
  awards: "logros",
}

/** Los premios del torneo, con cuántas veces los ganó. */
const awardItems = (summary: PublicSeasonSummary): SeasonAchievementText[] => {
  const awards = summary.awards
  const items: Array<[number, PublicAchievement["kind"], string, string]> = [
    [awards?.game_mvp ?? 0, "game_mvp", "MVP", "MVP del partido"],
    [awards?.round_mvp ?? 0, "round_mvp", "MVP", "MVP de la fecha"],
    [
      awards?.round_ideal_team ?? 0,
      "round_ideal_team",
      "EI",
      "Equipo ideal de la fecha",
    ],
    [awards?.public_mvp ?? 0, "public_mvp", "MVP", "MVP del público"],
  ]
  return items
    .filter(([count]) => count > 0)
    .map(([count, kind, badge, title]) => ({
      key: `award:${title}`,
      kind,
      badge,
      title,
      detail: count === 1 ? "Una vez" : `${count} veces`,
    }))
}

/** Lo que va en la placa de logros: un renglón por tipo, del más importante al menos
 * (`ACHIEVEMENT_PRIORITY`: triple-doble, hito, MVP de la fecha, doble-doble, MVP del
 * partido, racha, equipo ideal, MVP del público y récords). Hasta cinco, para que se
 * lean (#263). */
export const seasonAchievements = (
  summary: PublicSeasonSummary,
  achievements: SeasonAchievementText[],
) => byImportance([...awardItems(summary), ...achievements]).slice(0, 5)

/** Las placas del resumen, en orden. */
export const seasonSlides = (
  summary: PublicSeasonSummary,
  achievements: SeasonAchievementText[],
): SeasonSlide[] => [
  "cover",
  ...((summary.leaders ?? []).length > 0 ? (["leaders"] as const) : []),
  "best",
  ...(summary.previous ? (["previous"] as const) : []),
  ...(seasonAchievements(summary, achievements).length > 0
    ? (["awards"] as const)
    : []),
]

/** "18,0": un decimal, con coma. */
const decimal = (n: number) =>
  n.toLocaleString("es-AR", {
    minimumFractionDigits: 1,
    maximumFractionDigits: 1,
  })

/** "+14%", "−3%", "=": la diferencia de dos porcentajes ya redondeados, en puntos. */
const percentDelta = (n: number) => {
  if (n === 0) return "="
  return `${n > 0 ? "+" : "−"}${Math.abs(n)}%`
}

/** "+8,5", "−2,0", "=". */
const delta = (n: number) => {
  const rounded = Math.round(n * 10) / 10
  if (rounded === 0) return "="
  return `${rounded > 0 ? "+" : "−"}${decimal(Math.abs(rounded))}`
}

/** "7/3/2027", en la hora de Argentina. */
const shortDate = (iso: string) => {
  const [year, month, day] = localParts(iso).day.split("-").map(Number)
  return `${day}/${month}/${year}`
}

/** "3°". */
const ordinal = (n: number) => `${n}°`

/** Cómo se dice el lugar en cada estadística: "2° goleador", "1° en rebotes". */
const LEADER_LABELS: Record<string, string> = {
  points: "goleador",
  rebounds: "en rebotes",
  assists: "en asistencias",
  steals: "en robos",
  blocks: "en tapas",
  efficiency: "en valoración",
}

const leaderText = (stat: string) => LEADER_LABELS[stat] ?? stat

/** Las filas de la comparación: el promedio de ahora, el de antes y la diferencia. */
interface CompareRow {
  label: string
  now: number
  before: number
  /** Porcentaje (sin decimales de más) o promedio. */
  percent?: boolean
}

const compareRows = (now: SeasonTotals, before: SeasonTotals) => {
  const rows: CompareRow[] = [
    {
      label: "Puntos por partido",
      now: now.points_average,
      before: before.points_average,
    },
    {
      label: "Rebotes por partido",
      now: now.rebounds_average,
      before: before.rebounds_average,
    },
    {
      label: "Asistencias por partido",
      now: now.assists_average,
      before: before.assists_average,
    },
    {
      label: "Valoración por partido",
      now: now.efficiency_average,
      before: before.efficiency_average,
    },
  ]
  if (
    now.three_percent !== null &&
    now.three_percent !== undefined &&
    before.three_percent !== null &&
    before.three_percent !== undefined
  )
    rows.push({
      label: "En triples",
      now: now.three_percent,
      before: before.three_percent,
      percent: true,
    })
  return rows
}

const value = (row: CompareRow, n: number) =>
  row.percent ? `${Math.round(n)}%` : decimal(n)

/** La columna "Dif.": "+8,5" o, en un porcentaje, "+14%" (la resta de los dos que se
 * ven, así cierra con la tabla). */
const difference = (row: CompareRow) =>
  row.percent
    ? percentDelta(Math.round(row.now) - Math.round(row.before))
    : delta(row.now - row.before)

/** Lo que cambia entre la historia y el post. */
const SIZES = {
  story: {
    kicker: 34,
    name: 150,
    hero: 560,
    heroLabel: 48,
    card: 170,
    cardLabel: 32,
    gap: 40,
    row: 40,
  },
  post: {
    kicker: 30,
    name: 120,
    hero: 400,
    heroLabel: 40,
    card: 112,
    cardLabel: 26,
    gap: 28,
    row: 34,
  },
} as const

const CARD: CSSProperties = {
  background: "rgba(255, 255, 255, 0.1)",
  borderRadius: 28,
  padding: "28px 32px",
  minWidth: 0,
}

const NUMBER: CSSProperties = {
  fontStretch: "62%",
  fontWeight: 900,
  lineHeight: 0.9,
  letterSpacing: "-0.01em",
  fontVariantNumeric: "tabular-nums lining-nums",
  whiteSpace: "nowrap",
}

/** El rótulo de arriba de cada placa: "TU APERTURA 2026", "TU MEJOR PARTIDO". */
function Kicker({
  text,
  size,
  lines = 1,
}: {
  text: string
  size: number
  /** Con un nombre de torneo largo, la portada usa dos. */
  lines?: number
}) {
  return (
    <FitText
      text={text}
      size={size}
      minSize={Math.round(size * 0.7)}
      lines={lines}
      lineHeight={1.15}
      style={{
        fontWeight: 800,
        letterSpacing: "0.2em",
        textTransform: "uppercase",
        color: "rgba(255, 255, 255, 0.82)",
        whiteSpace: lines > 1 ? "normal" : "nowrap",
      }}
    />
  )
}

/** El nombre del jugador y su equipo, chico, debajo del protagonista. */
function Who({
  summary,
  size,
  image,
}: {
  summary: PublicSeasonSummary
  size: number
  image: PlacaImage
}) {
  return (
    <div style={{ display: "flex", alignItems: "center", gap: 24 }}>
      <div style={{ flexShrink: 0 }}>
        <PlacaCrest
          name={summary.team_name}
          shortName={summary.team_short_name}
          brand={summary.team_brand}
          image={image(summary.team_brand?.crest_url)}
          size={Math.round(size * 1.6)}
        />
      </div>
      <div style={{ minWidth: 0, flex: 1 }}>
        <FitText
          text={summary.name}
          size={size}
          minSize={Math.round(size * 0.6)}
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
          text={summary.team_name}
          size={Math.round(size * 0.5)}
          minSize={22}
          lineHeight={1.2}
          style={{
            marginTop: 8,
            fontWeight: 600,
            color: PLACA_COLORS.soft,
            whiteSpace: "nowrap",
          }}
        />
      </div>
    </div>
  )
}

/** Un número gigante con su rótulo: el protagonista de la placa. */
function Hero({
  number,
  label,
  size,
  labelSize,
}: {
  number: string
  label: string
  size: number
  labelSize: number
}) {
  return (
    <div style={{ textAlign: "center" }}>
      <div
        style={{
          ...NUMBER,
          fontSize: number.length > 3 ? Math.round(size * 0.72) : size,
          // La coma de un decimal ("+12,0") baja más que las cifras: que no pise el
          // rótulo.
          lineHeight: number.includes(",") ? 1.05 : 0.9,
          textShadow: "0 0 80px rgba(0, 0, 0, 0.25)",
        }}
      >
        {number}
      </div>
      <FitText
        text={label}
        size={labelSize}
        minSize={Math.round(labelSize * 0.7)}
        lines={2}
        lineHeight={1.1}
        style={{
          marginTop: 12,
          fontWeight: 800,
          letterSpacing: "0.14em",
          textIndent: "0.14em",
          textTransform: "uppercase",
        }}
      />
    </div>
  )
}

function Card({
  number,
  label,
  size,
  labelSize,
}: {
  number: string
  label: string
  size: number
  labelSize: number
}) {
  return (
    <div style={CARD}>
      <div style={{ ...NUMBER, fontSize: size }}>{number}</div>
      <div
        style={{
          marginTop: 10,
          fontSize: labelSize,
          fontWeight: 700,
          lineHeight: 1.2,
          color: PLACA_COLORS.soft,
        }}
      >
        {label}
      </div>
    </div>
  )
}

interface SeasonSummaryPlacaProps {
  format: PlacaFormat
  slide: SeasonSlide
  summary: PublicSeasonSummary
  achievements: SeasonAchievementText[]
  image: PlacaImage
}

/** Una placa del resumen de temporada. */
export function SeasonSummaryPlaca({
  format,
  slide,
  summary,
  achievements,
  image,
}: SeasonSummaryPlacaProps) {
  const s = SIZES[format]
  const team = placaTeamColor(
    summary.team_brand?.primary_color ?? PLACA_COLORS.ink,
  )
  const background = `linear-gradient(160deg, ${team} 0%, color-mix(in oklab, ${team} 45%, ${PLACA_COLORS.inkDeep}) 60%, ${PLACA_COLORS.inkDeep} 100%)`
  const content: Record<SeasonSlide, () => ReactNode> = {
    cover: () => <Cover summary={summary} format={format} image={image} />,
    leaders: () => <Leaders summary={summary} format={format} image={image} />,
    best: () => <Best summary={summary} format={format} image={image} />,
    previous: () => (
      <Previous summary={summary} format={format} image={image} />
    ),
    awards: () => (
      <Awards
        summary={summary}
        format={format}
        image={image}
        items={seasonAchievements(summary, achievements)}
      />
    ),
  }
  return (
    <PlacaCanvas
      format={format}
      background={background}
      sponsor={
        summary.sponsor
          ? {
              name: summary.sponsor.name,
              logo: image(summary.sponsor.logo_url),
            }
          : null
      }
      link={`Mirá la temporada en ${PLACA_HOST}`}
    >
      <div style={{ display: "flex", flexDirection: "column", gap: s.gap }}>
        {content[slide]()}
      </div>
    </PlacaCanvas>
  )
}

interface SlideProps {
  summary: PublicSeasonSummary
  format: PlacaFormat
  image: PlacaImage
}

/** La portada: "TU APERTURA 2026", el nombre gigante y sus números del torneo. */
function Cover({ summary, format, image }: SlideProps) {
  const s = SIZES[format]
  const t = summary.totals
  return (
    <>
      <div>
        <Kicker
          text={`Tu ${summary.tournament_name}`}
          size={s.kicker}
          lines={2}
        />
        <div
          style={{
            marginTop: 8,
            fontSize: Math.round(s.kicker * 0.8),
            fontWeight: 600,
            color: PLACA_COLORS.soft,
          }}
        >
          {[summary.organization_name, summary.category_name]
            .filter(Boolean)
            .join(" · ")}
        </div>
      </div>
      <FitText
        text={summary.name}
        size={s.name}
        minSize={Math.round(s.name * 0.55)}
        lines={2}
        lineHeight={0.88}
        style={{
          fontStretch: "66%",
          fontWeight: 900,
          textTransform: "uppercase",
        }}
      />
      <div style={{ display: "flex", alignItems: "center", gap: 20 }}>
        <PlacaCrest
          name={summary.team_name}
          shortName={summary.team_short_name}
          brand={summary.team_brand}
          image={image(summary.team_brand?.crest_url)}
          size={72}
        />
        <div style={{ flex: 1, minWidth: 0 }}>
          <FitText
            text={summary.team_name}
            size={40}
            minSize={26}
            lineHeight={1.2}
            style={{ fontWeight: 700, whiteSpace: "nowrap" }}
          />
        </div>
      </div>
      <div
        style={{
          display: "grid",
          gridTemplateColumns: "1fr 1fr",
          gap: 24,
        }}
      >
        <Card
          number={String(t.games)}
          label={t.games === 1 ? "partido" : "partidos"}
          size={s.card}
          labelSize={s.cardLabel}
        />
        <Card
          number={t.points.toLocaleString("es-AR")}
          label="puntos"
          size={s.card}
          labelSize={s.cardLabel}
        />
        <Card
          number={String(t.rebounds)}
          label="rebotes"
          size={s.card}
          labelSize={s.cardLabel}
        />
        <Card
          number={String(t.assists)}
          label="asistencias"
          size={s.card}
          labelSize={s.cardLabel}
        />
      </div>
    </>
  )
}

/** Su mejor lugar entre los líderes, gigante, y los otros debajo. */
function Leaders({ summary, format, image }: SlideProps) {
  const s = SIZES[format]
  const [first, ...rest] = summary.leaders ?? []
  return (
    <>
      <Kicker text={SEASON_SLIDE_TITLES.leaders} size={s.kicker} />
      <Hero
        number={ordinal(first.position)}
        label={`${leaderText(first.stat)} del torneo`}
        size={s.hero}
        labelSize={s.heroLabel}
      />
      <div
        style={{
          textAlign: "center",
          fontSize: s.row,
          fontWeight: 700,
          color: PLACA_COLORS.soft,
          fontVariantNumeric: "tabular-nums lining-nums",
        }}
      >
        {decimal(first.average)} por partido · entre {first.ranked}{" "}
        {first.ranked === 1 ? "jugador" : "jugadores"}
      </div>
      {rest.length > 0 && (
        <div style={{ display: "flex", gap: 20 }}>
          {rest.slice(0, 3).map((place) => (
            <div key={place.stat} style={{ ...CARD, flex: 1 }}>
              <div style={{ ...NUMBER, fontSize: Math.round(s.card * 0.7) }}>
                {ordinal(place.position)}
              </div>
              <div
                style={{
                  marginTop: 8,
                  fontSize: s.cardLabel,
                  fontWeight: 700,
                  lineHeight: 1.2,
                  color: PLACA_COLORS.soft,
                }}
              >
                {leaderText(place.stat)}
              </div>
            </div>
          ))}
        </div>
      )}
      <Who summary={summary} size={Math.round(s.kicker * 1.5)} image={image} />
    </>
  )
}

/** Su mejor partido: los puntos gigantes y la línea. */
function Best({ summary, format, image }: SlideProps) {
  const s = SIZES[format]
  const g = summary.best_game
  const won =
    g.team_score !== null &&
    g.team_score !== undefined &&
    g.opponent_score !== null &&
    g.opponent_score !== undefined
      ? g.team_score > g.opponent_score
        ? "Ganaron"
        : g.team_score < g.opponent_score
          ? "Perdieron"
          : "Empataron"
      : null
  const where = [
    g.round_name,
    g.opponent_name ? `vs. ${g.opponent_name}` : null,
    g.played_at ? shortDate(g.played_at) : null,
  ]
    .filter(Boolean)
    .join(" · ")
  return (
    <>
      <div>
        <Kicker text={SEASON_SLIDE_TITLES.best} size={s.kicker} />
        <FitText
          text={where}
          fallback={
            g.opponent_short_name
              ? [g.round_name, `vs. ${g.opponent_short_name}`].join(" · ")
              : null
          }
          size={Math.round(s.kicker * 0.9)}
          minSize={22}
          lineHeight={1.2}
          style={{
            marginTop: 8,
            fontWeight: 600,
            color: PLACA_COLORS.soft,
            whiteSpace: "nowrap",
          }}
        />
      </div>
      <Hero
        number={String(g.line.points)}
        label="Puntos"
        size={s.hero}
        labelSize={s.heroLabel}
      />
      <div
        style={{
          display: "grid",
          gridTemplateColumns: "1fr 1fr 1fr",
          gap: 20,
        }}
      >
        <Card
          number={String(g.line.rebounds)}
          label="rebotes"
          size={Math.round(s.card * 0.8)}
          labelSize={s.cardLabel}
        />
        <Card
          number={String(g.line.assists)}
          label="asistencias"
          size={Math.round(s.card * 0.8)}
          labelSize={s.cardLabel}
        />
        <Card
          number={String(g.line.efficiency)}
          label="valoración"
          size={Math.round(s.card * 0.8)}
          labelSize={s.cardLabel}
        />
      </div>
      {won && (
        <div
          style={{
            textAlign: "center",
            fontSize: s.row,
            fontWeight: 700,
            color: PLACA_COLORS.soft,
            fontVariantNumeric: "tabular-nums lining-nums",
          }}
        >
          {won} {g.team_score}-{g.opponent_score}
        </div>
      )}
      <Who summary={summary} size={Math.round(s.kicker * 1.5)} image={image} />
    </>
  )
}

/** La comparación con su torneo anterior: la diferencia de puntos por partido
 * gigante y el resto en una tabla. */
function Previous({ summary, format, image }: SlideProps) {
  const s = SIZES[format]
  const previous = summary.previous
  if (!previous) return null
  const rows = compareRows(summary.totals, previous.totals)
  const [main] = rows
  const where = [
    previous.tournament_name,
    previous.organization_slug !== summary.organization_slug
      ? previous.organization_name
      : null,
  ]
    .filter(Boolean)
    .join(" · ")
  const cell: CSSProperties = {
    padding: "14px 0",
    borderTop: `2px solid ${PLACA_COLORS.line}`,
    fontVariantNumeric: "tabular-nums lining-nums",
    whiteSpace: "nowrap",
  }
  return (
    <>
      <div>
        <Kicker text={SEASON_SLIDE_TITLES.previous} size={s.kicker} />
        <FitText
          text={`vs. ${where}`}
          size={Math.round(s.kicker * 0.9)}
          minSize={22}
          lines={2}
          lineHeight={1.2}
          style={{ marginTop: 8, fontWeight: 600, color: PLACA_COLORS.soft }}
        />
      </div>
      <Hero
        number={delta(main.now - main.before)}
        label={main.label}
        size={Math.round(s.hero * 0.72)}
        labelSize={s.heroLabel}
      />
      <table
        style={{
          width: "100%",
          borderCollapse: "collapse",
          fontSize: s.row,
          fontWeight: 700,
        }}
      >
        <thead>
          <tr style={{ color: PLACA_COLORS.soft, fontSize: s.cardLabel }}>
            <th
              style={{ textAlign: "left", fontWeight: 700, paddingBottom: 8 }}
            >
              Por partido
            </th>
            <th style={{ textAlign: "right", fontWeight: 700 }}>Antes</th>
            <th style={{ textAlign: "right", fontWeight: 700 }}>Ahora</th>
            <th style={{ textAlign: "right", fontWeight: 700, width: "20%" }}>
              Dif.
            </th>
          </tr>
        </thead>
        <tbody>
          {rows.map((row) => (
            <tr key={row.label}>
              <td style={cell}>{row.label.replace(" por partido", "")}</td>
              <td
                style={{
                  ...cell,
                  textAlign: "right",
                  color: PLACA_COLORS.soft,
                }}
              >
                {value(row, row.before)}
              </td>
              <td style={{ ...cell, textAlign: "right" }}>
                {value(row, row.now)}
              </td>
              <td style={{ ...cell, textAlign: "right" }}>{difference(row)}</td>
            </tr>
          ))}
        </tbody>
      </table>
      <Who summary={summary} size={Math.round(s.kicker * 1.5)} image={image} />
    </>
  )
}

/** Sus logros y premios del torneo, uno por fila. */
function Awards({
  summary,
  format,
  image,
  items,
}: SlideProps & { items: SeasonAchievementText[] }) {
  const s = SIZES[format]
  return (
    <>
      <Kicker text={SEASON_SLIDE_TITLES.awards} size={s.kicker} />
      <div style={{ display: "flex", flexDirection: "column", gap: 18 }}>
        {items.map((item) => (
          <div
            key={item.key}
            style={{
              ...CARD,
              display: "flex",
              alignItems: "center",
              gap: 28,
              padding: "22px 28px",
            }}
          >
            <div
              style={{
                flexShrink: 0,
                // El mismo ancho para todos, así los títulos quedan alineados.
                width: Math.round(s.card * 0.95),
                height: Math.round(s.card * 0.75),
                padding: "0 12px",
                borderRadius: 18,
                background: PLACA_COLORS.inkDeep,
                color: PLACA_COLORS.flare,
                display: "flex",
                alignItems: "center",
                justifyContent: "center",
                textAlign: "center",
              }}
            >
              <FitText
                text={item.badge}
                size={Math.round(s.card * 0.38)}
                minSize={Math.round(s.card * 0.24)}
                style={{ ...NUMBER, width: "100%" }}
              />
            </div>
            <div style={{ flex: 1, minWidth: 0 }}>
              <FitText
                text={item.title}
                size={s.row + 4}
                minSize={26}
                lineHeight={1.15}
                style={{ fontWeight: 800, whiteSpace: "nowrap" }}
              />
              <FitText
                text={item.detail}
                size={s.cardLabel}
                minSize={20}
                lineHeight={1.2}
                style={{
                  marginTop: 4,
                  fontWeight: 600,
                  color: PLACA_COLORS.soft,
                  whiteSpace: "nowrap",
                }}
              />
            </div>
          </div>
        ))}
      </div>
      <Who summary={summary} size={Math.round(s.kicker * 1.5)} image={image} />
    </>
  )
}

/** El texto alternativo de cada placa del resumen. */
export const seasonSlideAlt = (
  summary: PublicSeasonSummary,
  slide: SeasonSlide,
  achievements: SeasonAchievementText[],
  format: PlacaFormat,
) => {
  const t = summary.totals
  const head = `Placa "${SEASON_SLIDE_TITLES[slide]}" del resumen de temporada de ${summary.name} en ${summary.tournament_name}, formato ${format === "story" ? "historia" : "post"}`
  const body: Record<SeasonSlide, () => string> = {
    cover: () =>
      `${summary.team_name}: ${t.games} partidos, ${t.points} puntos, ${t.rebounds} rebotes y ${t.assists} asistencias`,
    leaders: () =>
      (summary.leaders ?? [])
        .map(
          (p) =>
            `${ordinal(p.position)} ${leaderText(p.stat)} (${decimal(p.average)} por partido)`,
        )
        .join(", "),
    best: () => {
      const g = summary.best_game
      return `${g.round_name}${g.opponent_name ? ` vs. ${g.opponent_name}` : ""}: ${g.line.points} puntos, ${g.line.rebounds} rebotes, ${g.line.assists} asistencias y ${g.line.efficiency} de valoración`
    },
    previous: () => {
      const p = summary.previous
      if (!p) return ""
      return `Contra ${p.tournament_name}: ${compareRows(t, p.totals)
        .map(
          (row) =>
            `${row.label.toLowerCase()} ${value(row, row.now)} (antes ${value(row, row.before)}, ${difference(row)})`,
        )
        .join(", ")}`
    },
    awards: () =>
      seasonAchievements(summary, achievements)
        .map((item) => `${item.title}: ${item.detail}`)
        .join(", "),
  }
  return `${head}. ${body[slide]()}.`
}

interface SeasonSummaryPlacaButtonProps {
  summary: PublicSeasonSummary
  slide: SeasonSlide
  achievements: SeasonAchievementText[]
}

/** "Compartir placa: Tu mejor partido": arma una placa del resumen en los dos
 * formatos. */
export function SeasonSummaryPlacaButton({
  summary,
  slide,
  achievements,
}: SeasonSummaryPlacaButtonProps) {
  const title = SEASON_SLIDE_TITLES[slide]
  return (
    <SharePlacaButton
      label={`Compartir placa: ${title}`}
      title={`${title} · ${summary.name}`}
      fileName={["temporada", summary.name, SLIDE_FILES[slide]]}
      alt={(format) => seasonSlideAlt(summary, slide, achievements, format)}
      images={[summary.team_brand?.crest_url, summary.sponsor?.logo_url]}
      render={(format, image) => (
        <SeasonSummaryPlaca
          format={format}
          slide={slide}
          summary={summary}
          achievements={achievements}
          image={image}
        />
      )}
    />
  )
}

export default SeasonSummaryPlaca

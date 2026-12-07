import type {
  LeaderPublic,
  SponsorPublic,
  StatLeadersPublic,
  TournamentLeadersPublic,
} from "@/client"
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

/** Cómo se llama cada estadística en la placa: el título y la sigla del promedio. */
const STATS: Record<string, { title: string; short: string }> = {
  points: { title: "Puntos", short: "PTS" },
  rebounds: { title: "Rebotes", short: "REB" },
  assists: { title: "Asistencias", short: "AST" },
  steals: { title: "Robos", short: "ROB" },
  blocks: { title: "Tapas", short: "TAP" },
  efficiency: { title: "Valoración", short: "VAL" },
}

const statTitle = (stat: string) => STATS[stat]?.title ?? stat
const statShort = (stat: string) => STATS[stat]?.short ?? stat.toUpperCase()

/** "18,5": el promedio con un decimal y coma, como se escribe acá. */
const averageFormat = new Intl.NumberFormat("es-AR", {
  minimumFractionDigits: 1,
  maximumFractionDigits: 1,
})
const formatAverage = (value: number) => averageFormat.format(value)

/** Las estadísticas que tienen un líder con algo para mostrar: sin robos cargados (una
 * liga que solo carga puntos), la de robos no va con un 0,0. */
export const statsWithLeaders = (leaders: TournamentLeadersPublic) =>
  leaders.stats.filter((s) => (s.leaders[0]?.average ?? 0) > 0)

/** "L. Ferreyra" si el nombre completo no entra. */
const shortName = (name: string) => {
  const [first, ...rest] = name.split(" ")
  return rest.length > 0 ? `${first.slice(0, 1)}. ${rest.join(" ")}` : name
}

/** El mínimo de partidos del reglamento, que ya aplicó la API. */
const minGamesNote = (percent: number) =>
  percent > 0
    ? `Entre los que jugaron al menos el ${percent} % de los partidos de su equipo`
    : null

export type LeadersPlacaVariant =
  | { kind: "all" }
  | { kind: "stat"; stat: string }

interface LeadersPlacaProps {
  format: PlacaFormat
  variant: LeadersPlacaVariant
  tournamentName: string
  /** "Primera · 2026": la categoría y la temporada. */
  context: string
  leaders: TournamentLeadersPublic
  sponsor: SponsorPublic | null | undefined
  image: PlacaImage
}

const eyebrow = {
  fontSize: 26,
  fontWeight: 700,
  letterSpacing: "0.18em",
  lineHeight: 1.2,
  textTransform: "uppercase",
  color: PLACA_COLORS.flare,
} as const

const condensed = {
  fontStretch: "68%",
  fontWeight: 800,
  textTransform: "uppercase",
} as const

const numbers = {
  fontStretch: "62%",
  fontWeight: 900,
  fontVariantNumeric: "tabular-nums lining-nums",
  letterSpacing: "-0.01em",
} as const

/** El encabezado de las dos variantes: qué es, el torneo y la categoría. */
function Header({
  label,
  tournamentName,
  context,
  post,
  onTeamColor,
}: {
  label: string
  tournamentName: string
  context: string
  post: boolean
  /** Sobre el color de un equipo el naranja puede no leerse (un rojo): va en blanco. */
  onTeamColor: boolean
}) {
  return (
    <div style={{ width: "100%" }}>
      <div
        style={{
          ...eyebrow,
          color: onTeamColor ? PLACA_COLORS.white : eyebrow.color,
        }}
      >
        {label}
      </div>
      <div style={{ marginTop: 10 }}>
        <FitText
          text={tournamentName}
          size={post ? 46 : 54}
          minSize={34}
          lines={2}
          lineHeight={1.02}
          style={{ ...condensed, letterSpacing: "0.02em" }}
        />
      </div>
      {context && (
        <div style={{ marginTop: 8 }}>
          <FitText
            text={context}
            size={26}
            minSize={20}
            lineHeight={1.2}
            style={{
              fontWeight: 600,
              letterSpacing: "0.08em",
              textTransform: "uppercase",
              color: PLACA_COLORS.soft,
            }}
          />
        </div>
      )}
    </div>
  )
}

/** El nombre del jugador y, debajo, su equipo (la sigla si el nombre no entra). */
function Who({
  leader,
  size,
  teamSize,
  lines = 1,
}: {
  leader: LeaderPublic
  size: number
  teamSize: number
  lines?: number
}) {
  return (
    <div style={{ minWidth: 0 }}>
      <FitText
        text={leader.name}
        fallback={shortName(leader.name)}
        size={size}
        minSize={Math.round(size * 0.7)}
        lines={lines}
        lineHeight={1}
        style={condensed}
      />
      <div style={{ marginTop: 6 }}>
        <FitText
          text={leader.team_name}
          fallback={leader.team_short_name}
          size={teamSize}
          minSize={Math.round(teamSize * 0.92)}
          lineHeight={1.15}
          style={{ fontWeight: 600, color: PLACA_COLORS.soft }}
        />
      </div>
    </div>
  )
}

const crestOf = (leader: LeaderPublic, image: PlacaImage, size: number) => (
  <PlacaCrest
    name={leader.team_name}
    shortName={leader.team_short_name}
    brand={leader.team_brand}
    image={image(leader.team_brand?.crest_url)}
    size={size}
  />
)

/** Todos los líderes: una fila por estadística con el líder, su equipo y su promedio. */
function AllLeaders({
  stats,
  image,
  post,
}: {
  stats: StatLeadersPublic[]
  image: PlacaImage
  post: boolean
}) {
  const crest = post ? 84 : 100
  return (
    <div style={{ marginTop: post ? 28 : 44, width: "100%" }}>
      {stats.map((stat, index) => {
        const leader = stat.leaders[0]
        return (
          <div
            key={stat.stat}
            style={{
              display: "grid",
              gridTemplateColumns: `${crest}px minmax(0, 1fr) auto`,
              alignItems: "center",
              columnGap: 28,
              padding: post ? "14px 0" : "20px 0",
              borderTop:
                index === 0 ? "none" : `2px solid ${PLACA_COLORS.line}`,
            }}
          >
            {crestOf(leader, image, crest)}
            <div style={{ minWidth: 0 }}>
              <div style={{ ...eyebrow, fontSize: 22, marginBottom: 6 }}>
                {statTitle(stat.stat)}
              </div>
              <Who leader={leader} size={post ? 46 : 52} teamSize={24} />
            </div>
            <div style={{ textAlign: "right" }}>
              <div
                style={{
                  ...numbers,
                  fontSize: post ? 100 : 116,
                  lineHeight: 0.9,
                }}
              >
                {formatAverage(leader.average)}
              </div>
              <div
                style={{
                  marginTop: 6,
                  fontSize: 20,
                  fontWeight: 700,
                  letterSpacing: "0.14em",
                  color: PLACA_COLORS.soft,
                }}
              >
                {statShort(stat.stat)} POR PARTIDO
              </div>
            </div>
          </div>
        )
      })}
    </div>
  )
}

/** Una estadística: el primero con el número gigante y, debajo, del segundo al quinto. */
function OneStat({
  stat,
  image,
  post,
}: {
  stat: StatLeadersPublic
  image: PlacaImage
  post: boolean
}) {
  const [first, ...rest] = stat.leaders.slice(0, 5)
  return (
    <div style={{ width: "100%" }}>
      <div
        style={{
          marginTop: post ? 24 : 40,
          display: "grid",
          gridTemplateColumns: "auto minmax(0, 1fr)",
          alignItems: "center",
          columnGap: 40,
        }}
      >
        <div>
          <div
            data-leader-average
            style={{
              ...numbers,
              fontSize: post ? 230 : 330,
              lineHeight: 0.82,
            }}
          >
            {formatAverage(first.average)}
          </div>
          <div
            style={{
              marginTop: 14,
              fontSize: 26,
              fontWeight: 700,
              letterSpacing: "0.16em",
              color: PLACA_COLORS.soft,
            }}
          >
            {statShort(stat.stat)} POR PARTIDO
          </div>
        </div>
        <div style={{ minWidth: 0 }}>
          {crestOf(first, image, post ? 110 : 130)}
          <div style={{ marginTop: 20 }}>
            <Who leader={first} size={post ? 58 : 72} teamSize={28} lines={2} />
          </div>
        </div>
      </div>
      {rest.length > 0 && (
        <div
          style={{
            marginTop: post ? 24 : 52,
            borderTop: `3px solid ${PLACA_COLORS.line}`,
          }}
        >
          {rest.map((leader) => (
            <div
              key={leader.person_id}
              style={{
                display: "grid",
                gridTemplateColumns: "56px 64px minmax(0, 1fr) auto",
                alignItems: "center",
                columnGap: 24,
                padding: post ? "10px 0" : "16px 0",
                borderBottom: `2px solid ${PLACA_COLORS.line}`,
              }}
            >
              <div
                style={{
                  ...numbers,
                  fontSize: 44,
                  lineHeight: 1,
                  color: PLACA_COLORS.soft,
                }}
              >
                {leader.position}
              </div>
              {crestOf(leader, image, 64)}
              <Who leader={leader} size={40} teamSize={22} />
              <div style={{ ...numbers, fontSize: 64, lineHeight: 1 }}>
                {formatAverage(leader.average)}
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  )
}

/** La placa de líderes (E11.8). Dos variantes: todos los líderes (una fila por
 * estadística) o una sola estadística (el primero con el número gigante y del segundo
 * al quinto abajo). Solo entran los que alcanzan el mínimo de partidos del reglamento:
 * lo aplica la API, y la placa lo aclara abajo. Los menores ya vienen con nombre e
 * inicial del apellido. */
export function LeadersPlaca({
  format,
  variant,
  tournamentName,
  context,
  leaders,
  sponsor,
  image,
}: LeadersPlacaProps) {
  const post = format === "post"
  const stats = statsWithLeaders(leaders)
  const single =
    variant.kind === "stat"
      ? stats.find((s) => s.stat === variant.stat)
      : undefined
  const hero = single?.leaders[0]
  const note = minGamesNote(leaders.min_games_percent)
  // Una estadística: el color del equipo del primero arriba, que baja a la tinta.
  const background = hero
    ? `linear-gradient(180deg, ${placaTeamColor(hero.team_brand?.primary_color ?? PLACA_COLORS.ink)} 0%, ${PLACA_COLORS.ink} 62%)`
    : `linear-gradient(180deg, ${PLACA_COLORS.inkDeep} 0%, ${PLACA_COLORS.ink} 55%)`

  return (
    <PlacaCanvas
      format={format}
      background={background}
      sponsor={
        sponsor ? { name: sponsor.name, logo: image(sponsor.logo_url) } : null
      }
      link={`Mirá todos los líderes en ${PLACA_HOST}`}
    >
      <div style={{ textShadow: "0 2px 12px rgba(0, 0, 0, 0.2)" }}>
        <Header
          label={
            single
              ? `Líderes en ${statTitle(single.stat)}`
              : "Líderes del torneo"
          }
          tournamentName={tournamentName}
          context={context}
          post={post}
          onTeamColor={Boolean(hero)}
        />
        {single ? (
          <OneStat stat={single} image={image} post={post} />
        ) : (
          <AllLeaders stats={stats} image={image} post={post} />
        )}
        {note && (
          <div
            style={{
              marginTop: post ? 20 : 32,
              fontSize: 22,
              fontWeight: 600,
              lineHeight: 1.3,
              color: PLACA_COLORS.soft,
            }}
          >
            {note}
          </div>
        )}
      </div>
    </PlacaCanvas>
  )
}

/** El texto alternativo de la placa de líderes. */
const leadersAlt = (
  variant: LeadersPlacaVariant,
  tournamentName: string,
  leaders: TournamentLeadersPublic,
  format: PlacaFormat,
) => {
  const stats = statsWithLeaders(leaders)
  const kind = format === "story" ? "historia" : "post"
  const line = (l: LeaderPublic) =>
    `${l.name} (${l.team_name}), ${formatAverage(l.average)}`
  if (variant.kind === "stat") {
    const stat = stats.find((s) => s.stat === variant.stat)
    return [
      `Placa de líderes en ${statTitle(variant.stat)} en formato ${kind}`,
      tournamentName,
      ...(stat?.leaders.slice(0, 5).map((l) => `${l.position}. ${line(l)}`) ??
        []),
    ].join(". ")
  }
  return [
    `Placa de los líderes del torneo en formato ${kind}`,
    tournamentName,
    ...stats.map((s) => `${statTitle(s.stat)}: ${line(s.leaders[0])}`),
  ].join(". ")
}

interface LeadersPlacaButtonProps {
  variant: LeadersPlacaVariant
  tournamentName: string
  context: string
  leaders: TournamentLeadersPublic
  sponsor: SponsorPublic | null | undefined
  className?: string
}

/** Los botones de la pestaña "Líderes": "Compartir placa de los líderes" (todas las
 * estadísticas) y "Compartir placa de líderes en Puntos" (una sola). */
export function LeadersPlacaButton({
  variant,
  tournamentName,
  context,
  leaders,
  sponsor,
  className,
}: LeadersPlacaButtonProps) {
  const stats = statsWithLeaders(leaders)
  const shown =
    variant.kind === "stat"
      ? stats.filter((s) => s.stat === variant.stat).flatMap((s) => s.leaders)
      : stats.map((s) => s.leaders[0])
  const title =
    variant.kind === "stat"
      ? `Placa de líderes en ${statTitle(variant.stat)}`
      : "Placa de los líderes"
  return (
    <SharePlacaButton
      label={`Compartir ${title.toLowerCase()}`}
      title={title}
      fileName={[
        "lideres",
        ...(variant.kind === "stat" ? [statTitle(variant.stat)] : []),
      ]}
      className={className}
      alt={(format) => leadersAlt(variant, tournamentName, leaders, format)}
      images={[...shown.map((l) => l.team_brand?.crest_url), sponsor?.logo_url]}
      render={(format, image) => (
        <LeadersPlaca
          format={format}
          variant={variant}
          tournamentName={tournamentName}
          context={context}
          leaders={leaders}
          sponsor={sponsor}
          image={image}
        />
      )}
    />
  )
}

export default LeadersPlaca

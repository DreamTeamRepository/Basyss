import type { PublicGame, SponsorPublic } from "@/client"
import { localParts } from "@/lib/schedule"
import { FitText } from "./FitText"
import { PLACA_COLORS, type PlacaFormat } from "./formats"
import type { PlacaImage } from "./images"
import { PLACA_HOST, PlacaCanvas, PlacaCrest } from "./PlacaCanvas"
import SharePlacaButton from "./SharePlacaButton"

/** Hasta cuántos partidos entran en cada formato sin achicar la letra de más: con más,
 * los que sobran se cuentan al final ("Y 2 partidos más") y se ven en la página. */
const MAX_GAMES: Record<PlacaFormat, number> = { story: 8, post: 6 }

/** Con hasta cuatro partidos, cada uno con los equipos apilados (como la fila del
 * fixture); con más, los dos equipos en una línea. */
const ROOMY_GAMES = 4

const dayFormat = new Intl.DateTimeFormat("es-AR", {
  timeZone: "UTC",
  weekday: "long",
  day: "numeric",
  month: "long",
})

/** "sábado 7 de marzo", del día "2026-03-07" (la placa lo pasa a mayúsculas). */
const dayLabel = (day: string) => {
  const [year, month, date] = day.split("-").map(Number)
  return dayFormat
    .format(new Date(Date.UTC(year, month - 1, date, 12)))
    .replace(",", "")
}

/** "Fase regular" o "Fase regular · Zona A": el cuadro solo si no se llama como la fase. */
const groupContext = (game: PublicGame) =>
  game.group_name !== game.stage_name
    ? `${game.stage_name} · ${game.group_name}`
    : game.stage_name

/** Los partidos por día y hora; los que no tienen, al final (en el orden del fixture). */
const byTime = (games: PublicGame[]) =>
  [...games].sort((a, b) =>
    a.scheduled_at === b.scheduled_at
      ? 0
      : a.scheduled_at === null
        ? 1
        : b.scheduled_at === null
          ? -1
          : Date.parse(a.scheduled_at) - Date.parse(b.scheduled_at),
  )

/** Los partidos (ya ordenados por `byTime`) agrupados por día, en la hora de Argentina. */
const byDay = (games: PublicGame[]) => {
  const days: Array<{ day: string | null; games: PublicGame[] }> = []
  for (const game of games) {
    const day = game.scheduled_at ? localParts(game.scheduled_at).day : null
    const last = days.find((d) => d.day === day)
    if (last) last.games.push(game)
    else days.push({ day, games: [game] })
  }
  return days
}

const moreGames = (count: number) =>
  count === 1 ? "Y 1 partido más" : `Y ${count} partidos más`

interface Side {
  name: string
  short: string | null | undefined
  brand: PublicGame["home_brand"]
  crest: string | null | undefined
}

const sides = (game: PublicGame): [Side, Side] => [
  {
    name: game.home,
    short: game.home_short_name,
    brand: game.home_brand,
    crest: game.home_brand?.crest_url,
  },
  {
    name: game.away,
    short: game.away_short_name,
    brand: game.away_brand,
    crest: game.away_brand?.crest_url,
  },
]

/** Un lado del partido: el escudo (o la sigla sobre su color) y el nombre. Un cupo sin
 * equipo todavía ("1° de Fase regular", "Ganador del cruce 1") va como texto, sin
 * escudo: en su lugar, un círculo punteado. */
function TeamLine({
  side,
  image,
  crestSize,
  nameSize,
  align = "left",
}: {
  side: Side
  image: PlacaImage
  crestSize: number
  nameSize: number
  align?: "left" | "right"
}) {
  const team = Boolean(side.brand)
  const crest = team ? (
    <PlacaCrest
      name={side.name}
      shortName={side.short}
      brand={side.brand}
      image={image(side.crest)}
      size={crestSize}
    />
  ) : (
    <div
      style={{
        width: crestSize,
        height: crestSize,
        borderRadius: "50%",
        border: `3px dashed ${PLACA_COLORS.line}`,
      }}
    />
  )
  return (
    <div
      data-team={team}
      style={{
        display: "flex",
        flexDirection: align === "right" ? "row-reverse" : "row",
        alignItems: "center",
        gap: Math.round(crestSize * 0.3),
        minWidth: 0,
      }}
    >
      <div style={{ flexShrink: 0, display: "flex" }}>{crest}</div>
      <div
        style={{ minWidth: 0, flex: 1, textAlign: align, overflow: "hidden" }}
      >
        <FitText
          text={side.name}
          fallback={side.short}
          size={team ? nameSize : Math.round(nameSize * 0.8)}
          minSize={Math.round(nameSize * (team ? 0.72 : 0.45))}
          lineHeight={1.05}
          style={{
            fontStretch: team ? "68%" : "80%",
            fontWeight: team ? 800 : 700,
            letterSpacing: "0.02em",
            textTransform: "uppercase",
            whiteSpace: "nowrap",
            color: team ? PLACA_COLORS.white : PLACA_COLORS.soft,
          }}
        />
      </div>
    </div>
  )
}

/** La hora ("21:00") o "A confirmar" si el partido no tiene día y hora: en una sola
 * línea, achicada hasta que entre en el ancho de la columna. */
function GameTime({
  game,
  size,
  width,
}: {
  game: PublicGame
  size: number
  width: number
}) {
  const time = game.scheduled_at ? localParts(game.scheduled_at).time : null
  const style = {
    fontStretch: "72%",
    fontWeight: 800,
    whiteSpace: "nowrap",
    fontVariantNumeric: "tabular-nums lining-nums",
  } as const
  return (
    <div style={{ width, flexShrink: 0, overflow: "hidden" }}>
      {time ? (
        <div
          style={{
            ...style,
            fontSize: size,
            lineHeight: 1,
            color: PLACA_COLORS.white,
          }}
        >
          {time}
        </div>
      ) : (
        <FitText
          text="A confirmar"
          size={Math.round(size * 0.42)}
          minSize={Math.round(size * 0.3)}
          lineHeight={1.1}
          style={{
            ...style,
            letterSpacing: "0.04em",
            textTransform: "uppercase",
            color: PLACA_COLORS.flare,
          }}
        />
      )}
    </div>
  )
}

/** La sede, o "Sede a confirmar" si el partido tiene día pero no sede. */
const venueText = (game: PublicGame) =>
  game.venue_name ?? (game.scheduled_at ? "Sede a confirmar" : null)

function Venue({ game, size }: { game: PublicGame; size: number }) {
  const venue = venueText(game)
  if (!venue) return null
  return (
    <FitText
      text={venue}
      size={size}
      minSize={Math.round(size * 0.8)}
      lineHeight={1.2}
      style={{
        fontWeight: 600,
        color: game.venue_name ? PLACA_COLORS.soft : PLACA_COLORS.flare,
        whiteSpace: "nowrap",
      }}
    />
  )
}

const panel = {
  borderRadius: 20,
  background: "rgba(255, 255, 255, 0.07)",
  border: "2px solid rgba(255, 255, 255, 0.1)",
} as const

/** Pocos partidos: la hora a la izquierda y los dos equipos apilados, con la sede.
 * `scale` agranda todo cuando hay uno o dos partidos, para que no quede un hueco. */
function RoomyGame({
  game,
  image,
  post,
  scale,
}: {
  game: PublicGame
  image: PlacaImage
  post: boolean
  scale: number
}) {
  const [home, away] = sides(game)
  const px = (story: number, postSize: number) =>
    Math.round((post ? postSize : story) * scale)
  return (
    <div
      style={{
        ...panel,
        display: "flex",
        alignItems: "center",
        gap: px(28, 28),
        padding: `${px(26, 20)}px ${px(32, 28)}px`,
      }}
    >
      <GameTime game={game} size={px(76, 66)} width={px(180, 160)} />
      <div
        style={{
          flex: 1,
          minWidth: 0,
          display: "flex",
          flexDirection: "column",
          gap: px(14, 10),
        }}
      >
        <TeamLine
          side={home}
          image={image}
          crestSize={px(68, 60)}
          nameSize={px(50, 44)}
        />
        <TeamLine
          side={away}
          image={image}
          crestSize={px(68, 60)}
          nameSize={px(50, 44)}
        />
        <div style={{ paddingLeft: 2 }}>
          <Venue game={game} size={px(28, 26)} />
        </div>
      </div>
    </div>
  )
}

/** Muchos partidos: la hora y los dos equipos en una línea, la sede debajo. */
function CompactGame({ game, image }: { game: PublicGame; image: PlacaImage }) {
  const [home, away] = sides(game)
  return (
    <div style={{ ...panel, padding: "14px 24px" }}>
      <div
        style={{
          display: "grid",
          gridTemplateColumns: "118px minmax(0, 1fr) auto minmax(0, 1fr)",
          alignItems: "center",
          columnGap: 16,
        }}
      >
        <GameTime game={game} size={48} width={118} />
        <TeamLine side={home} image={image} crestSize={48} nameSize={34} />
        <div
          style={{
            fontSize: 22,
            fontWeight: 700,
            letterSpacing: "0.1em",
            color: PLACA_COLORS.soft,
          }}
        >
          VS
        </div>
        <TeamLine
          side={away}
          image={image}
          crestSize={48}
          nameSize={34}
          align="right"
        />
      </div>
      {venueText(game) && (
        <div style={{ marginTop: 6, paddingLeft: 134, textAlign: "left" }}>
          <Venue game={game} size={24} />
        </div>
      )}
    </div>
  )
}

function DayHeading({ text, size }: { text: string; size: number }) {
  return (
    <div
      style={{
        fontSize: size,
        fontWeight: 800,
        letterSpacing: "0.12em",
        lineHeight: 1.2,
        textTransform: "uppercase",
        color: PLACA_COLORS.flare,
      }}
    >
      {text}
    </div>
  )
}

interface RoundPreviewPlacaProps {
  format: PlacaFormat
  tournamentName: string
  /** "Fecha 3", "Semifinal". */
  roundName: string
  /** Los partidos que se vienen de esa fecha o ronda (programados), por día y hora. */
  games: PublicGame[]
  /** Los equipos (o cupos) con fecha libre. */
  byes: string[]
  sponsor: SponsorPublic | null | undefined
  image: PlacaImage
}

/** La placa de la previa de una fecha o ronda (E11.9): la lista de partidos es la
 * protagonista. Arriba el torneo, la fase y la fecha (con el día si es uno solo); cada
 * partido con la hora (o "A confirmar"), los dos equipos y la sede; agrupados por día si
 * se juegan en varios; la fecha libre al final, la banda del sponsor y el pie. */
export function RoundPreviewPlaca({
  format,
  tournamentName,
  roundName,
  games,
  byes,
  sponsor,
  image,
}: RoundPreviewPlacaProps) {
  const post = format === "post"
  const shown = byTime(games).slice(0, MAX_GAMES[format])
  const hidden = games.length - shown.length
  const roomy = shown.length <= ROOMY_GAMES
  // Con uno o dos partidos, todo más grande.
  const scale = shown.length === 1 ? 1.45 : shown.length === 2 ? 1.25 : 1
  const days = byDay(shown)
  // Un solo día: va en la cabecera. Varios: un título por día.
  const singleDay = days.length === 1 ? days[0].day : null
  const headingDays = days.length > 1
  const context = games[0] ? groupContext(games[0]) : ""

  return (
    <PlacaCanvas
      format={format}
      background={`radial-gradient(120% 60% at 50% 0%, color-mix(in oklab, ${PLACA_COLORS.flare} 30%, ${PLACA_COLORS.ink}) 0%, ${PLACA_COLORS.ink} 55%, ${PLACA_COLORS.inkDeep} 100%)`}
      sponsor={
        sponsor ? { name: sponsor.name, logo: image(sponsor.logo_url) } : null
      }
      link={`Mirá el fixture en ${PLACA_HOST}`}
    >
      <div style={{ display: "flex", flexDirection: "column" }}>
        <div style={{ textAlign: "center" }}>
          <FitText
            text={tournamentName}
            size={post ? 34 : 38}
            minSize={26}
            lines={2}
            lineHeight={1.05}
            style={{
              fontStretch: "72%",
              fontWeight: 800,
              letterSpacing: "0.06em",
              textTransform: "uppercase",
            }}
          />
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
          <div style={{ marginTop: post ? 10 : 16 }}>
            <FitText
              text={roundName}
              size={Math.round((post ? 112 : 136) * scale)}
              minSize={72}
              lineHeight={0.95}
              style={{
                fontStretch: "62%",
                fontWeight: 900,
                letterSpacing: "0.01em",
                textTransform: "uppercase",
                whiteSpace: "nowrap",
              }}
            />
          </div>
          {singleDay && (
            <div style={{ marginTop: post ? 8 : 12 }}>
              <DayHeading text={dayLabel(singleDay)} size={post ? 30 : 34} />
            </div>
          )}
        </div>
        <div
          style={{
            marginTop: post ? 28 : 40,
            display: "flex",
            flexDirection: "column",
            gap: roomy ? (post ? 16 : 22) : 12,
          }}
        >
          {days.map(({ day, games: dayGames }) => (
            <div
              key={day ?? "sin-dia"}
              style={{
                display: "flex",
                flexDirection: "column",
                gap: roomy ? (post ? 16 : 22) : 12,
              }}
            >
              {headingDays && (
                <div style={{ marginTop: 8 }}>
                  <DayHeading
                    text={day ? dayLabel(day) : "Día a confirmar"}
                    size={roomy ? 30 : 26}
                  />
                </div>
              )}
              {dayGames.map((game) =>
                roomy ? (
                  <RoomyGame
                    key={game.id}
                    game={game}
                    image={image}
                    post={post}
                    scale={scale}
                  />
                ) : (
                  <CompactGame key={game.id} game={game} image={image} />
                ),
              )}
            </div>
          ))}
        </div>
        {(hidden > 0 || byes.length > 0) && (
          <div
            style={{
              marginTop: roomy ? 28 : 20,
              display: "flex",
              justifyContent: "space-between",
              gap: 24,
              fontSize: 28,
              fontWeight: 600,
              lineHeight: 1.2,
              color: PLACA_COLORS.soft,
            }}
          >
            {byes.length > 0 ? (
              <div style={{ minWidth: 0 }}>
                Libre:{" "}
                <span style={{ color: PLACA_COLORS.white, fontWeight: 700 }}>
                  {byes.join(" · ")}
                </span>
              </div>
            ) : (
              <span />
            )}
            {hidden > 0 && (
              <div style={{ flexShrink: 0, color: PLACA_COLORS.white }}>
                {moreGames(hidden)}
              </div>
            )}
          </div>
        )}
      </div>
    </PlacaCanvas>
  )
}

/** Cuándo, quiénes y dónde de un partido, para el texto alternativo. */
const gameAlt = (game: PublicGame) => {
  const when = game.scheduled_at
    ? `${dayLabel(localParts(game.scheduled_at).day)}, ${localParts(game.scheduled_at).time}`
    : "A confirmar"
  return `${when}: ${game.home} vs. ${game.away}${game.venue_name ? ` en ${game.venue_name}` : ""}`
}

/** El texto alternativo de la placa de la previa. */
const previewAlt = (
  tournamentName: string,
  roundName: string,
  games: PublicGame[],
  byes: string[],
  format: PlacaFormat,
) => {
  const shown = games.slice(0, MAX_GAMES[format])
  const hidden = games.length - shown.length
  return [
    `Placa de la previa en formato ${format === "story" ? "historia" : "post"}`,
    `${tournamentName}, ${games[0] ? `${groupContext(games[0])} · ` : ""}${roundName}`,
    ...shown.map(gameAlt),
    hidden > 0 ? moreGames(hidden) : null,
    byes.length > 0 ? `Libre: ${byes.join(", ")}` : null,
  ]
    .filter(Boolean)
    .join(". ")
}

interface RoundPreviewPlacaButtonProps {
  tournamentName: string
  roundName: string
  games: PublicGame[]
  byes: string[]
  sponsor: SponsorPublic | null | undefined
}

/** El botón "Compartir placa de la previa" de cada fecha o ronda del fixture público. */
export function RoundPreviewPlacaButton({
  tournamentName,
  roundName,
  byes,
  sponsor,
  games: unordered,
}: RoundPreviewPlacaButtonProps) {
  const games = byTime(unordered)
  return (
    <SharePlacaButton
      label={`Compartir placa de la previa de ${roundName}`}
      title="Placa de la previa"
      fileName={["previa", roundName]}
      alt={(format) =>
        previewAlt(tournamentName, roundName, games, byes, format)
      }
      images={[
        ...games.flatMap((g) => [
          g.home_brand?.crest_url,
          g.away_brand?.crest_url,
        ]),
        sponsor?.logo_url,
      ]}
      render={(format, image) => (
        <RoundPreviewPlaca
          format={format}
          tournamentName={tournamentName}
          roundName={roundName}
          games={games}
          byes={byes}
          sponsor={sponsor}
          image={image}
        />
      )}
    />
  )
}

export default RoundPreviewPlaca

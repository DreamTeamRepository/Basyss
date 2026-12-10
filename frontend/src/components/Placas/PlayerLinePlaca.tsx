import type {
  BoxScoreLinePublic,
  GameBoxScorePublic,
  PublicGame,
  SponsorPublic,
} from "@/client"
import { textOnColor } from "@/lib/brand"
import { localParts } from "@/lib/schedule"
import { FitText } from "./FitText"
import { PLACA_COLORS, PLACA_FORMATS, type PlacaFormat } from "./formats"
import type { PlacaImage } from "./images"
import { PLACA_HOST, PlacaCanvas, placaTeamColor } from "./PlacaCanvas"
import SharePlacaButton from "./SharePlacaButton"

/** Un número de la línea: el valor ya escrito ("31", "4-7") y su rótulo. */
export interface LineStat {
  value: string
  label: string
}

/** El cuarto número de la placa: el que más se destaca entre triples convertidos,
 * robos y tapas (el más alto). En un empate gana el triple, después el robo y después la
 * tapa. Los triples se muestran convertidos-intentados ("4-7") y no compiten si no tiró
 * ninguno: así, una línea sin nada de eso muestra "0 robos" y no "0-0 triples". */
export const highlightStat = (line: BoxScoreLinePublic): LineStat => {
  const threeMade = line.three_made ?? 0
  const threeAttempted = line.three_attempted ?? 0
  const candidates: Array<[number, LineStat]> = [
    ...(threeAttempted > 0
      ? ([
          [
            threeMade,
            { value: `${threeMade}-${threeAttempted}`, label: "Triples" },
          ],
        ] as Array<[number, LineStat]>)
      : []),
    [line.steals ?? 0, { value: String(line.steals ?? 0), label: "Robos" }],
    [line.blocks ?? 0, { value: String(line.blocks ?? 0), label: "Tapas" }],
  ]
  // El primero con el máximo: el orden de la lista es el desempate.
  const best = Math.max(...candidates.map(([n]) => n))
  return (candidates.find(([n]) => n === best) as [number, LineStat])[1]
}

/** Los cuatro números de la placa: puntos, rebotes, asistencias y el destacado. */
export const lineStats = (line: BoxScoreLinePublic): LineStat[] => [
  { value: String(line.points), label: "Puntos" },
  { value: String(line.rebounds), label: "Rebotes" },
  { value: String(line.assists ?? 0), label: "Asistencias" },
  highlightStat(line),
]

/** El lado del partido en el que jugó la línea, o null si no está en la planilla. */
export const lineSide = (
  box: GameBoxScorePublic | null | undefined,
  personId: string,
): { side: "home" | "away"; line: BoxScoreLinePublic } | null => {
  for (const side of ["home", "away"] as const) {
    const line = box?.[side]?.lines.find((l) => l.person_id === personId)
    if (line) return { side, line }
  }
  return null
}

/** Si se puede armar la placa de la línea: un partido terminado, con planilla (la línea
 * está en ella) y de un mayor. Nunca de un menor (E11.6) ni de quien ocultó su perfil de
 * carrera (E13.4). */
export const canPlacaLine = (
  game: PublicGame | null | undefined,
  line: BoxScoreLinePublic | null | undefined,
) =>
  Boolean(
    game &&
      line &&
      !line.is_minor &&
      !line.profile_hidden &&
      (game.status === "final" || game.status === "closed") &&
      game.home_score !== null &&
      game.away_score !== null,
  )

/** Si el apellido no entra en la banda, el primero de un apellido compuesto
 * ("Fernández" de "Fernández Rodríguez"); nunca una partícula suelta ("de"). */
const firstSurname = (lastName: string) => {
  const [first, ...rest] = lastName.split(" ")
  return rest.length > 0 && first.length > 3 ? first : null
}

/** "7/3/2026", en la hora de Argentina. */
const shortDate = (iso: string) => {
  const [year, month, day] = localParts(iso).day.split("-").map(Number)
  return `${day}/${month}/${year}`
}

/** "Fecha 1 · 7/3/2026". */
const gameContext = (game: PublicGame) =>
  [game.round_name, game.scheduled_at ? shortDate(game.scheduled_at) : null]
    .filter(Boolean)
    .join(" · ")

/** Lo que cambia entre la historia y el post. */
const SIZES = {
  story: {
    header: 96,
    gap: 36,
    band: 150,
    name: 92,
    number: 196,
    label: 36,
    jersey: 1000,
  },
  post: {
    header: 96,
    gap: 28,
    band: 140,
    name: 84,
    number: 148,
    label: 30,
    jersey: 800,
  },
} as const

const LABEL_COLOR = "oklch(0.45 0.022 262)"
const RULE_COLOR = "oklch(0.9 0.01 262)"

interface PlayerLinePlacaProps {
  format: PlacaFormat
  tournamentName: string
  game: PublicGame
  side: "home" | "away"
  line: BoxScoreLinePublic
  sponsor: SponsorPublic | null | undefined
  image: PlacaImage
}

/** La placa de la línea del jugador (E11.6): cuatro números gigantes apilados (puntos,
 * rebotes, asistencias y el destacado), el nombre en una banda vertical y el dorsal
 * gigante de fondo en lugar de la foto, sobre el color principal de su equipo. Arriba, el
 * torneo, la fecha y el resultado; abajo, la banda del sponsor y el pie. */
export function PlayerLinePlaca({
  format,
  tournamentName,
  game,
  side,
  line,
  sponsor,
  image,
}: PlayerLinePlacaProps) {
  const s = SIZES[format]
  const height = PLACA_FORMATS[format].content.height
  const bandHeight = height - s.header - s.gap
  const home = side === "home"
  const brand = home ? game.home_brand : game.away_brand
  const primary = brand?.primary_color ?? PLACA_COLORS.ink
  const secondary = brand?.secondary_color ?? null
  const background = placaTeamColor(primary)
  // El secundario en la banda de tinta, si se lee; si no, el naranja vivo.
  const accent =
    secondary && textOnColor(secondary) === "dark"
      ? secondary
      : PLACA_COLORS.flare
  const rival = home ? game.away : game.home
  const rivalShort = home ? game.away_short_name : game.home_short_name
  const own = (home ? game.home_score : game.away_score) ?? 0
  const other = (home ? game.away_score : game.home_score) ?? 0
  const jersey =
    line.jersey_number !== null && line.jersey_number !== undefined
      ? String(line.jersey_number)
      : `${line.first_name.slice(0, 1)}${line.last_name.slice(0, 1)}`
  const stats = lineStats(line)

  return (
    <PlacaCanvas
      format={format}
      background={background}
      sponsor={
        sponsor ? { name: sponsor.name, logo: image(sponsor.logo_url) } : null
      }
      link={`Mirá la planilla en ${PLACA_HOST}`}
    >
      <div style={{ height, display: "flex", flexDirection: "column" }}>
        <div
          style={{
            height: s.header,
            display: "flex",
            alignItems: "center",
            gap: 32,
            textShadow: "0 2px 12px rgba(0, 0, 0, 0.25)",
          }}
        >
          <div style={{ flex: 1, minWidth: 0 }}>
            <FitText
              text={tournamentName}
              size={36}
              minSize={26}
              lineHeight={1.1}
              style={{
                fontStretch: "72%",
                fontWeight: 800,
                letterSpacing: "0.06em",
                textTransform: "uppercase",
                whiteSpace: "nowrap",
              }}
            />
            <div
              style={{
                marginTop: 8,
                fontSize: 26,
                fontWeight: 600,
                lineHeight: 1.2,
                letterSpacing: "0.08em",
                textTransform: "uppercase",
                color: PLACA_COLORS.soft,
              }}
            >
              {gameContext(game)}
            </div>
          </div>
          <div
            style={{
              flexShrink: 0,
              textAlign: "right",
              textTransform: "uppercase",
            }}
          >
            <div
              style={{
                fontSize: 24,
                fontWeight: 700,
                letterSpacing: "0.16em",
                lineHeight: 1.2,
                color: PLACA_COLORS.soft,
              }}
            >
              Final
            </div>
            <div
              style={{
                marginTop: 4,
                fontStretch: "68%",
                fontSize: 48,
                fontWeight: 800,
                lineHeight: 1,
                fontVariantNumeric: "tabular-nums lining-nums",
              }}
            >
              {own}-{other}
            </div>
          </div>
        </div>
        <div
          style={{
            marginTop: s.gap,
            height: bandHeight,
            display: "flex",
            gap: 40,
          }}
        >
          <div
            style={{
              position: "relative",
              width: s.band,
              height: bandHeight,
              flexShrink: 0,
              background: PLACA_COLORS.inkDeep,
            }}
          >
            {/* La banda se lee de abajo hacia arriba: una fila horizontal girada. */}
            <div
              style={{
                position: "absolute",
                width: bandHeight,
                height: s.band,
                left: (s.band - bandHeight) / 2,
                top: (bandHeight - s.band) / 2,
                transform: "rotate(-90deg)",
                display: "flex",
                alignItems: "center",
                gap: 32,
                padding: "0 44px",
                boxSizing: "border-box",
              }}
            >
              <div style={{ flex: 1, minWidth: 0 }}>
                <FitText
                  text={`vs. ${rival}`}
                  fallback={rivalShort ? `vs. ${rivalShort}` : null}
                  size={30}
                  minSize={24}
                  lineHeight={1.2}
                  style={{
                    fontWeight: 700,
                    letterSpacing: "0.12em",
                    textTransform: "uppercase",
                    color: accent,
                    whiteSpace: "nowrap",
                  }}
                />
              </div>
              <div
                style={{ flexShrink: 0, maxWidth: "64%", textAlign: "right" }}
              >
                <FitText
                  text={line.first_name}
                  size={30}
                  minSize={22}
                  lineHeight={1.15}
                  style={{
                    fontWeight: 700,
                    letterSpacing: "0.1em",
                    textTransform: "uppercase",
                    color: PLACA_COLORS.soft,
                    whiteSpace: "nowrap",
                  }}
                />
                <FitText
                  text={line.last_name}
                  fallback={firstSurname(line.last_name)}
                  size={s.name}
                  minSize={40}
                  lineHeight={0.95}
                  style={{
                    fontStretch: "68%",
                    fontWeight: 900,
                    letterSpacing: "0.02em",
                    textTransform: "uppercase",
                    whiteSpace: "nowrap",
                  }}
                />
              </div>
            </div>
          </div>
          <div
            style={{
              position: "relative",
              overflow: "hidden",
              flex: 1,
              minWidth: 0,
              background: PLACA_COLORS.white,
              color: PLACA_COLORS.ink,
              borderRadius: "0 28px 28px 0",
              padding: "20px 56px",
              display: "flex",
              flexDirection: "column",
            }}
          >
            {/* El dorsal gigante en lugar de la foto: una marca de agua del color del
                equipo, detrás de los números. */}
            <div
              aria-hidden
              style={{
                position: "absolute",
                right: -24,
                bottom: -Math.round(s.jersey * 0.08),
                fontStretch: "62%",
                fontWeight: 900,
                fontSize: s.jersey,
                lineHeight: 0.8,
                letterSpacing: "-0.03em",
                fontVariantNumeric: "tabular-nums lining-nums",
                color: `color-mix(in oklab, ${background} 12%, ${PLACA_COLORS.white})`,
                whiteSpace: "nowrap",
              }}
            >
              {jersey}
            </div>
            {stats.map((stat, index) => (
              <div
                key={stat.label}
                style={{
                  position: "relative",
                  flex: 1,
                  display: "flex",
                  flexDirection: "column",
                  justifyContent: "center",
                  borderBottom:
                    index < stats.length - 1
                      ? `3px solid ${RULE_COLOR}`
                      : undefined,
                }}
              >
                <div
                  style={{
                    fontStretch: "62%",
                    fontWeight: 900,
                    fontSize: s.number,
                    lineHeight: 0.86,
                    letterSpacing: "-0.01em",
                    fontVariantNumeric: "tabular-nums lining-nums",
                  }}
                >
                  {stat.value}
                </div>
                <div
                  style={{
                    marginTop: 10,
                    fontSize: s.label,
                    fontWeight: 700,
                    lineHeight: 1.1,
                    letterSpacing: "0.08em",
                    textTransform: "uppercase",
                    color: LABEL_COLOR,
                  }}
                >
                  {stat.label}
                </div>
              </div>
            ))}
          </div>
        </div>
      </div>
    </PlacaCanvas>
  )
}

/** El texto alternativo de la placa de la línea. */
const lineAlt = (
  tournamentName: string,
  game: PublicGame,
  side: "home" | "away",
  line: BoxScoreLinePublic,
  format: PlacaFormat,
) =>
  [
    `Placa de la línea de ${line.first_name} ${line.last_name} en formato ${format === "story" ? "historia" : "post"}`,
    `${tournamentName}, ${gameContext(game)}, vs. ${side === "home" ? game.away : game.home}`,
    lineStats(line)
      .map((stat) => `${stat.value} ${stat.label.toLowerCase()}`)
      .join(", "),
  ].join(". ")

interface PlayerLinePlacaButtonProps {
  tournamentName: string
  game: PublicGame
  side: "home" | "away"
  line: BoxScoreLinePublic
  sponsor: SponsorPublic | null | undefined
  /** Solo el ícono, para la fila de la planilla. */
  compact?: boolean
}

/** El botón "Compartir placa de <jugador>", en la planilla pública del partido y en la
 * página del jugador. No existe para menores ni para un partido sin terminar. */
export function PlayerLinePlacaButton({
  tournamentName,
  game,
  side,
  line,
  sponsor,
  compact,
}: PlayerLinePlacaButtonProps) {
  if (!canPlacaLine(game, line)) return null
  const name = `${line.first_name} ${line.last_name}`
  return (
    <SharePlacaButton
      label={`Compartir placa de ${name}`}
      title={`Placa de ${name}`}
      compact={compact}
      fileName={["linea", line.first_name, line.last_name]}
      alt={(format) => lineAlt(tournamentName, game, side, line, format)}
      images={[sponsor?.logo_url]}
      render={(format, image) => (
        <PlayerLinePlaca
          format={format}
          tournamentName={tournamentName}
          game={game}
          side={side}
          line={line}
          sponsor={sponsor}
          image={image}
        />
      )}
    />
  )
}

export default PlayerLinePlaca

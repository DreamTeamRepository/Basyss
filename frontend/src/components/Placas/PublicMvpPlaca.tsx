import type { PublicGame, PublicMvpPlayer, SponsorPublic } from "@/client"
import { localParts } from "@/lib/schedule"
import { FitText } from "./FitText"
import { PLACA_COLORS, type PlacaFormat } from "./formats"
import type { PlacaImage } from "./images"
import { PLACA_HOST, PlacaCanvas, placaTeamColor } from "./PlacaCanvas"
import SharePlacaButton from "./SharePlacaButton"

/** "7/3/2026", en la hora de Argentina. */
const shortDate = (iso: string) => {
  const [year, month, day] = localParts(iso).day.split("-").map(Number)
  return `${day}/${month}/${year}`
}

/** "Fecha 1 · 7/3/2026 · vs. Tiro Federal". */
const gameContext = (game: PublicGame, winner: PublicMvpPlayer) =>
  [
    game.round_name,
    game.scheduled_at ? shortDate(game.scheduled_at) : null,
    `vs. ${winner.side === "home" ? game.away : game.home}`,
  ]
    .filter(Boolean)
    .join(" · ")

/** El porcentaje de los votos, redondeado ("45 %"). */
const share = (votes: number, total: number) =>
  total > 0 ? `${Math.round((votes * 100) / total)} %` : "0 %"

const plural = (count: number, one: string, many: string) =>
  `${count} ${count === 1 ? one : many}`

/** Lo que cambia entre la historia y el post. */
const SIZES = {
  story: { gap: 72, kicker: 84, first: 64, last: 220, votes: 440, line: 48 },
  post: { gap: 36, kicker: 60, first: 46, last: 160, votes: 260, line: 36 },
} as const

interface PublicMvpPlacaProps {
  format: PlacaFormat
  tournamentName: string
  game: PublicGame
  winner: PublicMvpPlayer
  totalVotes: number
  sponsor: SponsorPublic | null | undefined
  image: PlacaImage
}

/** La placa del MVP del público (E12.6): el ganador de la votación sobre el color de su
 * equipo, con sus votos gigantes (el protagonista) y su línea del partido. Arriba, el
 * torneo y el partido; abajo, la banda del sponsor y el pie. Solo de un mayor. */
export function PublicMvpPlaca({
  format,
  tournamentName,
  game,
  winner,
  totalVotes,
  sponsor,
  image,
}: PublicMvpPlacaProps) {
  const s = SIZES[format]
  const brand = winner.side === "home" ? game.home_brand : game.away_brand
  const background = placaTeamColor(brand?.primary_color ?? PLACA_COLORS.ink)
  const votes = winner.votes ?? 0
  const line = [
    `${winner.points} pts`,
    `${winner.rebounds} reb`,
    `${winner.assists} ast`,
    `val ${winner.efficiency}`,
  ].join(" · ")
  const upper = {
    textTransform: "uppercase",
    whiteSpace: "nowrap",
  } as const

  return (
    <PlacaCanvas
      format={format}
      background={background}
      sponsor={
        sponsor ? { name: sponsor.name, logo: image(sponsor.logo_url) } : null
      }
      link={`Mirá el partido en ${PLACA_HOST}`}
    >
      <div
        style={{
          display: "flex",
          flexDirection: "column",
          gap: s.gap,
          textShadow: "0 2px 12px rgba(0, 0, 0, 0.25)",
        }}
      >
        <div>
          <FitText
            text={tournamentName}
            size={36}
            minSize={26}
            lineHeight={1.1}
            style={{
              ...upper,
              fontStretch: "72%",
              fontWeight: 800,
              letterSpacing: "0.06em",
            }}
          />
          <div
            style={{
              ...upper,
              marginTop: 8,
              fontSize: 26,
              fontWeight: 600,
              lineHeight: 1.2,
              letterSpacing: "0.08em",
              color: PLACA_COLORS.soft,
              overflow: "hidden",
              textOverflow: "ellipsis",
            }}
          >
            {gameContext(game, winner)}
          </div>
        </div>
        <div
          style={{
            alignSelf: "flex-start",
            padding: "14px 28px",
            background: PLACA_COLORS.inkDeep,
            borderRadius: 14,
            fontStretch: "68%",
            fontSize: s.kicker,
            fontWeight: 900,
            lineHeight: 1,
            letterSpacing: "0.04em",
            color: PLACA_COLORS.flare,
            textShadow: "none",
            ...upper,
          }}
        >
          MVP del público
        </div>
        <div>
          <FitText
            text={winner.first_name}
            size={s.first}
            minSize={30}
            lineHeight={1.1}
            style={{
              ...upper,
              fontWeight: 700,
              letterSpacing: "0.1em",
              color: PLACA_COLORS.soft,
            }}
          />
          <FitText
            text={winner.last_name}
            size={s.last}
            minSize={64}
            lineHeight={0.92}
            style={{
              ...upper,
              fontStretch: "62%",
              fontWeight: 900,
              letterSpacing: "0.01em",
            }}
          />
          <FitText
            text={winner.team_name}
            size={34}
            minSize={24}
            lineHeight={1.2}
            style={{
              ...upper,
              marginTop: 12,
              fontWeight: 700,
              letterSpacing: "0.12em",
              color: PLACA_COLORS.soft,
            }}
          />
        </div>
        <div
          style={{
            display: "flex",
            alignItems: "flex-end",
            gap: 36,
            borderTop: `3px solid ${PLACA_COLORS.line}`,
            paddingTop: s.gap / 2,
          }}
        >
          <div
            style={{
              fontStretch: "62%",
              fontSize: s.votes,
              fontWeight: 900,
              lineHeight: 0.8,
              letterSpacing: "-0.02em",
              fontVariantNumeric: "tabular-nums lining-nums",
            }}
          >
            {votes}
          </div>
          <div style={{ paddingBottom: 8 }}>
            <div
              style={{
                ...upper,
                fontSize: s.line,
                fontWeight: 800,
                lineHeight: 1.1,
                letterSpacing: "0.06em",
              }}
            >
              {votes === 1 ? "Voto" : "Votos"}
            </div>
            <div
              style={{
                ...upper,
                marginTop: 8,
                fontSize: s.line * 0.75,
                fontWeight: 600,
                lineHeight: 1.2,
                letterSpacing: "0.06em",
                color: PLACA_COLORS.soft,
              }}
            >
              {share(votes, totalVotes)} de{" "}
              {plural(totalVotes, "voto", "votos")}
            </div>
          </div>
        </div>
        <div
          style={{
            ...upper,
            fontStretch: "72%",
            fontSize: s.line,
            fontWeight: 800,
            lineHeight: 1.1,
            letterSpacing: "0.06em",
            fontVariantNumeric: "tabular-nums lining-nums",
          }}
        >
          {line}
        </div>
      </div>
    </PlacaCanvas>
  )
}

/** El texto alternativo de la placa. */
const placaAlt = (
  tournamentName: string,
  game: PublicGame,
  winner: PublicMvpPlayer,
  totalVotes: number,
  format: PlacaFormat,
) =>
  [
    `Placa del MVP del público, ${winner.first_name} ${winner.last_name}, en formato ${format === "story" ? "historia" : "post"}`,
    `${tournamentName}, ${gameContext(game, winner)}`,
    `${plural(winner.votes ?? 0, "voto", "votos")} de ${totalVotes}`,
  ].join(". ")

interface PublicMvpPlacaButtonProps {
  tournamentName: string
  game: PublicGame
  winner: PublicMvpPlayer
  totalVotes: number
  sponsor: SponsorPublic | null | undefined
}

/** El botón "Compartir placa del MVP del público", con la votación cerrada. Nunca de un
 * menor ni de quien ocultó su perfil de carrera (E13.4): no tienen placa individual. */
export function PublicMvpPlacaButton({
  tournamentName,
  game,
  winner,
  totalVotes,
  sponsor,
}: PublicMvpPlacaButtonProps) {
  if (winner.is_minor || winner.profile_hidden) return null
  return (
    <SharePlacaButton
      label="Compartir placa del MVP del público"
      title="Placa del MVP del público"
      fileName={["mvp-publico", winner.first_name, winner.last_name]}
      alt={(format) =>
        placaAlt(tournamentName, game, winner, totalVotes, format)
      }
      images={[sponsor?.logo_url]}
      render={(format, image) => (
        <PublicMvpPlaca
          format={format}
          tournamentName={tournamentName}
          game={game}
          winner={winner}
          totalVotes={totalVotes}
          sponsor={sponsor}
          image={image}
        />
      )}
    />
  )
}

export default PublicMvpPlaca

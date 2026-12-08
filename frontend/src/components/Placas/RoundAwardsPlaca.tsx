import type {
  PublicGame,
  PublicRoundAwardPlayer,
  PublicRoundAwards,
  SponsorPublic,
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

/** "de la fecha" en todos contra todos, "de la ronda" en eliminación (como el panel). */
const roundWord = (awards: Pick<PublicRoundAwards, "group_format">) =>
  awards.group_format === "knockout" ? "de la ronda" : "de la fecha"

/** "Fase regular · Fecha 3" o "Fase regular · Zona A · Fecha 3": el cuadro solo si no
 * se llama como la fase. */
const roundContext = (awards: PublicRoundAwards) =>
  [
    awards.stage_name,
    awards.group_name !== awards.stage_name ? awards.group_name : null,
    awards.round_name,
  ]
    .filter(Boolean)
    .join(" · ")

/** "L. Ferreyra" si el nombre completo no entra. Un menor ya viene con nombre e inicial
 * ("Tomás G."): no se achica más. */
const shortName = (player: PublicRoundAwardPlayer) => {
  if (player.is_minor) return null
  const [first, ...rest] = player.name.split(" ")
  return rest.length > 0 ? `${first.slice(0, 1)}. ${rest.join(" ")}` : null
}

const eyebrow = {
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

const crestOf = (
  player: PublicRoundAwardPlayer,
  image: PlacaImage,
  size: number,
) => (
  <PlacaCrest
    name={player.team_name}
    shortName={player.team_short_name}
    brand={player.team_brand}
    image={image(player.team_brand?.crest_url)}
    size={size}
  />
)

/** El nombre del jugador (la inicial del nombre si no entra) y, debajo, su equipo (la
 * sigla si el nombre del equipo no entra). */
function Who({
  player,
  size,
  teamSize,
  lines = 1,
  extra,
}: {
  player: PublicRoundAwardPlayer
  size: number
  teamSize: number
  lines?: number
  extra?: string
}) {
  return (
    <div style={{ minWidth: 0 }}>
      <FitText
        text={player.name}
        fallback={shortName(player)}
        size={size}
        minSize={Math.round(size * 0.7)}
        lines={lines}
        lineHeight={1}
        style={condensed}
      />
      <div style={{ marginTop: 6 }}>
        <FitText
          text={extra ? `${player.team_name} · ${extra}` : player.team_name}
          fallback={
            extra
              ? `${player.team_short_name ?? player.team_name} · ${extra}`
              : player.team_short_name
          }
          size={teamSize}
          minSize={Math.round(teamSize * 0.85)}
          lineHeight={1.15}
          style={{ fontWeight: 600, color: PLACA_COLORS.soft }}
        />
      </div>
    </div>
  )
}

/** "24 PTS · 8 REB · 5 AST": lo que hizo el MVP en su mejor partido de la fecha. */
const lineSummary = (player: PublicRoundAwardPlayer) =>
  [
    `${player.line.points} PTS`,
    `${player.line.rebounds} REB`,
    `${player.line.assists} AST`,
  ].join(" · ")

/** El MVP de la fecha: en una tarjeta con el color de su equipo, con la valoración
 * gigante. */
function MvpCard({
  player,
  word,
  image,
  post,
}: {
  player: PublicRoundAwardPlayer
  word: string
  image: PlacaImage
  post: boolean
}) {
  const color = placaTeamColor(
    player.team_brand?.primary_color ?? PLACA_COLORS.inkDeep,
  )
  const crest = post ? 104 : 124
  return (
    <div
      data-mvp
      style={{
        display: "grid",
        gridTemplateColumns: `${crest}px minmax(0, 1fr) auto`,
        alignItems: "center",
        columnGap: post ? 28 : 32,
        padding: post ? "14px 28px" : "24px 32px",
        borderRadius: 28,
        background: `linear-gradient(120deg, ${color} 0%, color-mix(in oklab, ${color} 55%, ${PLACA_COLORS.inkDeep}) 100%)`,
        boxShadow: `inset 0 0 0 2px rgba(255, 255, 255, 0.16)`,
      }}
    >
      {crestOf(player, image, crest)}
      <div style={{ minWidth: 0 }}>
        <div
          style={{
            display: "inline-block",
            marginBottom: post ? 8 : 10,
            padding: "6px 14px",
            borderRadius: 10,
            background: PLACA_COLORS.inkDeep,
            fontSize: post ? 20 : 22,
            fontWeight: 800,
            letterSpacing: "0.16em",
            lineHeight: 1.1,
            textTransform: "uppercase",
            color: PLACA_COLORS.flare,
          }}
        >
          MVP {word}
        </div>
        <Who
          player={player}
          size={post ? 52 : 62}
          teamSize={post ? 22 : 24}
          lines={2}
        />
        <div
          style={{
            marginTop: 8,
            fontSize: post ? 22 : 24,
            fontWeight: 700,
            letterSpacing: "0.08em",
            color: PLACA_COLORS.white,
            fontVariantNumeric: "tabular-nums",
          }}
        >
          {lineSummary(player)}
        </div>
      </div>
      <div style={{ textAlign: "right" }}>
        <div
          style={{
            ...numbers,
            fontSize: post ? 136 : 168,
            lineHeight: 0.86,
          }}
        >
          {player.line.efficiency}
        </div>
        <div
          style={{
            marginTop: 8,
            fontSize: post ? 20 : 22,
            fontWeight: 700,
            letterSpacing: "0.14em",
            color: PLACA_COLORS.soft,
          }}
        >
          VAL
        </div>
      </div>
    </div>
  )
}

/** Del segundo al quinto: el puesto, el escudo, el nombre y la valoración. */
function PlayerRow({
  player,
  image,
  post,
  first,
}: {
  player: PublicRoundAwardPlayer
  image: PlacaImage
  post: boolean
  first: boolean
}) {
  const crest = post ? 64 : 80
  return (
    <div
      style={{
        display: "grid",
        gridTemplateColumns: `44px ${crest}px minmax(0, 1fr) auto`,
        alignItems: "center",
        columnGap: post ? 22 : 26,
        padding: post ? "6px 8px" : "12px 8px",
        borderTop: first ? "none" : `2px solid ${PLACA_COLORS.line}`,
      }}
    >
      <div
        style={{
          ...numbers,
          fontSize: post ? 40 : 46,
          lineHeight: 1,
          color: PLACA_COLORS.soft,
          textAlign: "center",
        }}
      >
        {player.position}
      </div>
      {crestOf(player, image, crest)}
      <Who player={player} size={post ? 40 : 46} teamSize={post ? 20 : 22} />
      <div style={{ textAlign: "right" }}>
        <div style={{ ...numbers, fontSize: post ? 72 : 88, lineHeight: 0.9 }}>
          {player.line.efficiency}
        </div>
        <div
          style={{
            marginTop: 4,
            fontSize: 18,
            fontWeight: 700,
            letterSpacing: "0.14em",
            color: PLACA_COLORS.soft,
          }}
        >
          VAL
        </div>
      </div>
    </div>
  )
}

/** Un lado del partido más parejo: el escudo y el nombre (la sigla si no entra). */
function ClosestSide({
  name,
  short,
  brand,
  image,
  post,
  align,
}: {
  name: string
  short: string | null | undefined
  brand: PublicGame["home_brand"]
  image: PlacaImage
  post: boolean
  align: "left" | "right"
}) {
  const crest = post ? 56 : 64
  return (
    <div
      style={{
        display: "flex",
        flexDirection: align === "right" ? "row-reverse" : "row",
        alignItems: "center",
        gap: 18,
        minWidth: 0,
      }}
    >
      <div style={{ flexShrink: 0, display: "flex" }}>
        <PlacaCrest
          name={name}
          shortName={short}
          brand={brand}
          image={image(brand?.crest_url)}
          size={crest}
        />
      </div>
      <div style={{ minWidth: 0, flex: 1, textAlign: align }}>
        <FitText
          text={name}
          fallback={short}
          size={post ? 32 : 36}
          minSize={post ? 24 : 26}
          lines={2}
          lineHeight={1.02}
          style={{ ...condensed, letterSpacing: "0.02em" }}
        />
      </div>
    </div>
  )
}

/** El partido más parejo de la fecha: los dos equipos y el resultado. */
function ClosestGame({
  game,
  image,
  post,
}: {
  game: PublicGame
  image: PlacaImage
  post: boolean
}) {
  const home = game.home_score ?? 0
  const away = game.away_score ?? 0
  const score = (value: number, other: number) => (
    <span
      style={{
        color: value >= other ? PLACA_COLORS.white : PLACA_COLORS.soft,
      }}
    >
      {value}
    </span>
  )
  return (
    <div
      style={{
        padding: post ? "12px 24px" : "18px 28px",
        borderRadius: 24,
        background: "rgba(255, 255, 255, 0.06)",
        border: `2px solid ${PLACA_COLORS.line}`,
      }}
    >
      <div
        style={{
          ...eyebrow,
          fontSize: post ? 20 : 22,
          textAlign: "center",
          marginBottom: post ? 6 : 10,
        }}
      >
        El partido más parejo
      </div>
      <div
        style={{
          display: "grid",
          gridTemplateColumns: "minmax(0, 1fr) auto minmax(0, 1fr)",
          alignItems: "center",
          columnGap: 24,
        }}
      >
        <ClosestSide
          name={game.home}
          short={game.home_short_name}
          brand={game.home_brand}
          image={image}
          post={post}
          align="left"
        />
        <div
          style={{
            ...numbers,
            fontSize: post ? 68 : 80,
            lineHeight: 1,
            whiteSpace: "nowrap",
          }}
        >
          {score(home, away)}
          <span style={{ color: PLACA_COLORS.soft, margin: "0 10px" }}>-</span>
          {score(away, home)}
        </div>
        <ClosestSide
          name={game.away}
          short={game.away_short_name}
          brand={game.away_brand}
          image={image}
          post={post}
          align="right"
        />
      </div>
    </div>
  )
}

interface RoundAwardsPlacaProps {
  format: PlacaFormat
  tournamentName: string
  awards: PublicRoundAwards
  sponsor: SponsorPublic | null | undefined
  image: PlacaImage
}

/** La placa de la fecha (E12.5), para la cuenta de la liga: el equipo ideal es el
 * protagonista. Arriba el torneo y la fecha (o la ronda en eliminación); el MVP de la
 * fecha en una tarjeta con el color de su equipo y la valoración gigante; del segundo
 * al quinto en filas; abajo el partido más parejo, la banda del sponsor y el pie. Los
 * menores ya vienen con nombre e inicial del apellido. */
export function RoundAwardsPlaca({
  format,
  tournamentName,
  awards,
  sponsor,
  image,
}: RoundAwardsPlacaProps) {
  const post = format === "post"
  const word = roundWord(awards)
  const [mvp, ...rest] = awards.ideal_team
  return (
    <PlacaCanvas
      format={format}
      background={`radial-gradient(110% 50% at 50% 0%, color-mix(in oklab, ${PLACA_COLORS.flare} 24%, ${PLACA_COLORS.ink}) 0%, ${PLACA_COLORS.ink} 60%, ${PLACA_COLORS.inkDeep} 100%)`}
      sponsor={
        sponsor ? { name: sponsor.name, logo: image(sponsor.logo_url) } : null
      }
      link={`Mirá ${word.replace(/^de /, "")} en ${PLACA_HOST}`}
    >
      <div style={{ width: "100%" }}>
        <div style={{ textAlign: "center" }}>
          <FitText
            text={tournamentName}
            size={post ? 26 : 30}
            minSize={22}
            lines={2}
            lineHeight={1.15}
            style={eyebrow}
          />
          <div style={{ marginTop: 6 }}>
            <FitText
              text={roundContext(awards)}
              size={post ? 24 : 26}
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
          <div style={{ marginTop: post ? 6 : 16 }}>
            <FitText
              text={`El equipo ideal ${word}`}
              size={post ? 72 : 92}
              minSize={56}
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
        </div>
        {mvp && (
          <div style={{ marginTop: post ? 14 : 32 }}>
            <MvpCard player={mvp} word={word} image={image} post={post} />
          </div>
        )}
        {rest.length > 0 && (
          <div style={{ marginTop: post ? 4 : 8 }}>
            {rest.map((player, index) => (
              <PlayerRow
                key={player.person_id}
                player={player}
                image={image}
                post={post}
                first={index === 0}
              />
            ))}
          </div>
        )}
        {awards.closest_game && (
          <div style={{ marginTop: post ? 12 : 20 }}>
            <ClosestGame game={awards.closest_game} image={image} post={post} />
          </div>
        )}
      </div>
    </PlacaCanvas>
  )
}

/** El texto alternativo de la placa de la fecha. */
const roundAwardsAlt = (
  tournamentName: string,
  awards: PublicRoundAwards,
  format: PlacaFormat,
) => {
  const word = roundWord(awards)
  const game = awards.closest_game
  return [
    `Placa del equipo ideal ${word} en formato ${format === "story" ? "historia" : "post"}`,
    `${tournamentName}, ${roundContext(awards)}`,
    ...awards.ideal_team.map(
      (p) =>
        `${p.position}. ${p.name} (${p.team_name}), ${p.line.efficiency} de valoración${p.position === 1 ? `, MVP ${word}` : ""}`,
    ),
    game
      ? `El partido más parejo: ${game.home} ${game.home_score ?? 0}, ${game.away} ${game.away_score ?? 0}`
      : null,
  ]
    .filter(Boolean)
    .join(". ")
}

interface RoundAwardsPlacaButtonProps {
  tournamentName: string
  awards: PublicRoundAwards
  sponsor: SponsorPublic | null | undefined
  className?: string
}

/** El botón "Compartir placa del equipo ideal" de cada fecha completa del torneo. */
export function RoundAwardsPlacaButton({
  tournamentName,
  awards,
  sponsor,
  className,
}: RoundAwardsPlacaButtonProps) {
  const word = roundWord(awards)
  const game = awards.closest_game
  return (
    <SharePlacaButton
      label={`Compartir placa del equipo ideal de ${awards.round_name}`}
      title={`Placa ${word}`}
      fileName={["equipo-ideal", awards.round_name]}
      alt={(format) => roundAwardsAlt(tournamentName, awards, format)}
      images={[
        ...awards.ideal_team.map((p) => p.team_brand?.crest_url),
        game?.home_brand?.crest_url,
        game?.away_brand?.crest_url,
        sponsor?.logo_url,
      ]}
      className={className}
      render={(format, image) => (
        <RoundAwardsPlaca
          format={format}
          tournamentName={tournamentName}
          awards={awards}
          sponsor={sponsor}
          image={image}
        />
      )}
    />
  )
}

export default RoundAwardsPlaca

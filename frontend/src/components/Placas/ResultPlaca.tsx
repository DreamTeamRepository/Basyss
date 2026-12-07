import type {
  BoxScoreLinePublic,
  GameBoxScorePublic,
  PublicGame,
  SponsorPublic,
} from "@/client"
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

/** "7/3/2026", en la hora de Argentina. */
const shortDate = (iso: string) => {
  const [year, month, day] = localParts(iso).day.split("-").map(Number)
  return `${day}/${month}/${year}`
}

/** "Fase regular · Fecha 1 · 7/3/2026": el cuadro solo si no se llama como la fase. */
const gameContext = (game: PublicGame) =>
  [
    game.stage_name,
    game.group_name !== game.stage_name ? game.group_name : null,
    game.round_name,
    game.scheduled_at ? shortDate(game.scheduled_at) : null,
  ]
    .filter(Boolean)
    .join(" · ")

const mvpStats = (mvp: BoxScoreLinePublic) =>
  [
    `${mvp.points} PTS`,
    mvp.rebounds > 0 ? `${mvp.rebounds} REB` : null,
    (mvp.assists ?? 0) > 0 ? `${mvp.assists} AST` : null,
  ]
    .filter(Boolean)
    .join(" · ")

interface ResultPlacaProps {
  format: PlacaFormat
  tournamentName: string
  game: PublicGame
  box: GameBoxScorePublic | null | undefined
  sponsor: SponsorPublic | null | undefined
  image: PlacaImage
}

/** La placa del resultado (E11.5): el marcador es el protagonista. Arriba el torneo, la
 * fase y la fecha; los dos equipos con su escudo y su nombre (o la sigla si no entra);
 * el MVP en una línea si el partido tiene planilla; la banda del sponsor y el pie. */
export function ResultPlaca({
  format,
  tournamentName,
  game,
  box,
  sponsor,
  image,
}: ResultPlacaProps) {
  const home = game.home_score ?? 0
  const away = game.away_score ?? 0
  const homeWon = home > away
  const sides = [
    {
      name: game.home,
      short: game.home_short_name,
      brand: game.home_brand,
      score: home,
      won: homeWon,
    },
    {
      name: game.away,
      short: game.away_short_name,
      brand: game.away_brand,
      score: away,
      won: !homeWon,
    },
  ]
  const [winner, loser] = homeWon ? sides : [sides[1], sides[0]]
  const mvp = box?.mvp ?? null
  const mvpTeam =
    mvp &&
    box?.home?.lines.some((l) => l.roster_entry_id === mvp.roster_entry_id)
      ? game.home_short_name
      : mvp && box?.away
        ? game.away_short_name
        : null
  const note =
    game.outcome === "forfeit"
      ? `Ganó ${winner.name} por W.O.`
      : game.outcome === "default_loss"
        ? `Derrota por default de ${loser.name}`
        : null
  const chip = game.outcome === "forfeit" ? "Final · W.O." : "Final"
  // El post es más bajo: el escudo y el marcador, un poco más chicos.
  const post = format === "post"
  const half = (side: (typeof sides)[number], position: "left" | "right") => (
    <div
      style={{
        position: "absolute",
        top: 0,
        bottom: 0,
        [position]: 0,
        width: "50%",
        background: `linear-gradient(180deg, ${placaTeamColor(side.brand?.primary_color ?? PLACA_COLORS.ink)} 0%, ${PLACA_COLORS.ink} 72%)`,
      }}
    />
  )

  return (
    <PlacaCanvas
      format={format}
      backdrop={
        <>
          {half(sides[0], "left")}
          {half(sides[1], "right")}
        </>
      }
      sponsor={
        sponsor ? { name: sponsor.name, logo: image(sponsor.logo_url) } : null
      }
      link={`Mirá el partido en ${PLACA_HOST}`}
    >
      <div
        style={{
          display: "flex",
          flexDirection: "column",
          justifyContent: "center",
          alignItems: "center",
          textAlign: "center",
          textShadow: "0 2px 12px rgba(0, 0, 0, 0.25)",
        }}
      >
        <div style={{ width: "100%" }}>
          <FitText
            text={tournamentName}
            size={40}
            minSize={30}
            lines={2}
            lineHeight={1.05}
            style={{
              fontStretch: "72%",
              fontWeight: 800,
              letterSpacing: "0.06em",
              textTransform: "uppercase",
            }}
          />
          <div style={{ marginTop: 10 }}>
            <FitText
              text={gameContext(game)}
              size={28}
              minSize={22}
              lineHeight={1.2}
              style={{
                fontWeight: 600,
                letterSpacing: "0.08em",
                textTransform: "uppercase",
                color: PLACA_COLORS.soft,
              }}
            />
          </div>
        </div>
        <div
          style={{
            marginTop: 28,
            background: PLACA_COLORS.white,
            color: PLACA_COLORS.ink,
            fontWeight: 800,
            fontSize: 32,
            letterSpacing: "0.16em",
            textTransform: "uppercase",
            lineHeight: 1,
            padding: "12px 26px",
            borderRadius: 10,
            textShadow: "none",
          }}
        >
          {chip}
        </div>
        <div
          style={{
            marginTop: post ? 32 : 44,
            width: "100%",
            display: "grid",
            gridTemplateColumns: "1fr 1fr",
            columnGap: 48,
            rowGap: 20,
            justifyItems: "center",
            alignItems: "start",
          }}
        >
          {sides.map((side) => (
            <PlacaCrest
              key={`crest-${side.name}`}
              name={side.name}
              shortName={side.short}
              brand={side.brand}
              image={image(side.brand?.crest_url)}
              size={post ? 150 : 180}
            />
          ))}
          {sides.map((side) => (
            <div key={`name-${side.name}`} style={{ width: "100%" }}>
              <FitText
                text={side.name}
                fallback={side.short}
                size={58}
                minSize={42}
                lines={2}
                lineHeight={1}
                style={{
                  fontStretch: "68%",
                  fontWeight: 800,
                  letterSpacing: "0.02em",
                  textTransform: "uppercase",
                }}
              />
            </div>
          ))}
          {sides.map((side) => (
            <div
              key={`score-${side.name}`}
              data-winner={side.won}
              style={{
                fontStretch: "62%",
                fontWeight: 900,
                fontSize: post ? 300 : 340,
                lineHeight: 0.86,
                fontVariantNumeric: "tabular-nums lining-nums",
                letterSpacing: "-0.01em",
                marginTop: 8,
                color: side.won
                  ? PLACA_COLORS.white
                  : "rgba(255, 255, 255, 0.5)",
              }}
            >
              {side.score}
            </div>
          ))}
        </div>
        {note && (
          <div
            style={{
              marginTop: 36,
              fontSize: 34,
              fontWeight: 700,
              lineHeight: 1.2,
              color: PLACA_COLORS.white,
            }}
          >
            {note}
          </div>
        )}
        {mvp && (
          <div
            style={{
              marginTop: post ? 32 : 44,
              width: "100%",
              borderTop: `3px solid ${PLACA_COLORS.line}`,
              paddingTop: 28,
              display: "grid",
              gridTemplateColumns: "minmax(0, 1fr) auto",
              alignItems: "end",
              columnGap: 32,
              textAlign: "left",
            }}
          >
            <div style={{ minWidth: 0 }}>
              <div
                style={{
                  fontSize: 24,
                  fontWeight: 700,
                  letterSpacing: "0.16em",
                  lineHeight: 1.2,
                  textTransform: "uppercase",
                  color: PLACA_COLORS.flare,
                }}
              >
                MVP del partido{mvpTeam ? ` · ${mvpTeam}` : ""}
              </div>
              <FitText
                text={`${mvp.first_name} ${mvp.last_name}`}
                fallback={`${mvp.first_name.slice(0, 1)}. ${mvp.last_name}`}
                size={66}
                minSize={44}
                lineHeight={1.05}
                style={{
                  fontStretch: "68%",
                  fontWeight: 800,
                  textTransform: "uppercase",
                  marginTop: 6,
                  whiteSpace: "nowrap",
                }}
              />
            </div>
            <div
              style={{
                fontSize: 38,
                fontWeight: 700,
                lineHeight: 1.05,
                paddingBottom: 6,
                fontVariantNumeric: "tabular-nums lining-nums",
                color: PLACA_COLORS.soft,
                whiteSpace: "nowrap",
              }}
            >
              {mvpStats(mvp)}
            </div>
          </div>
        )}
      </div>
    </PlacaCanvas>
  )
}

/** El texto alternativo de la placa del resultado. */
const resultAlt = (
  tournamentName: string,
  game: PublicGame,
  box: GameBoxScorePublic | null | undefined,
  format: PlacaFormat,
) => {
  const mvp = box?.mvp
  return [
    `Placa del resultado en formato ${format === "story" ? "historia" : "post"}`,
    `${tournamentName}, ${gameContext(game)}`,
    `Final: ${game.home} ${game.home_score ?? 0}, ${game.away} ${game.away_score ?? 0}${game.outcome === "forfeit" ? " (W.O.)" : game.outcome === "default_loss" ? " (derrota por default)" : ""}`,
    mvp ? `MVP: ${mvp.first_name} ${mvp.last_name}, ${mvpStats(mvp)}` : null,
  ]
    .filter(Boolean)
    .join(". ")
}

interface ResultPlacaButtonProps {
  tournamentName: string
  game: PublicGame
  box: GameBoxScorePublic | null | undefined
  sponsor: SponsorPublic | null | undefined
}

/** El botón "Compartir placa del resultado" de la página pública del partido. */
export function ResultPlacaButton({
  tournamentName,
  game,
  box,
  sponsor,
}: ResultPlacaButtonProps) {
  return (
    <SharePlacaButton
      label="Compartir placa del resultado"
      title="Placa del resultado"
      fileName={[
        "resultado",
        game.home_short_name ?? game.home,
        game.away_short_name ?? game.away,
      ]}
      alt={(format) => resultAlt(tournamentName, game, box, format)}
      images={[
        game.home_brand?.crest_url,
        game.away_brand?.crest_url,
        sponsor?.logo_url,
      ]}
      render={(format, image) => (
        <ResultPlaca
          format={format}
          tournamentName={tournamentName}
          game={game}
          box={box}
          sponsor={sponsor}
          image={image}
        />
      )}
    />
  )
}

export default ResultPlaca

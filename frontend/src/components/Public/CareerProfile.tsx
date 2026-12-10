import { useQuery } from "@tanstack/react-query"
import { Link } from "@tanstack/react-router"
import { Share2 } from "lucide-react"
import { useState } from "react"

import type {
  ProfileGame,
  ProfileSeason,
  ProfileTournament,
  PublicProfile,
  SeasonLeaderPlace,
} from "@/client"
import { AchievementCards } from "@/components/Public/Achievements"
import { personRankingQueryOptions } from "@/components/Public/queries"
import TeamCrest from "@/components/Public/TeamCrest"
import { Button } from "@/components/ui/button"
import { useCopyToClipboard } from "@/hooks/useCopyToClipboard"
import { cn } from "@/lib/utils"

const decimal = new Intl.NumberFormat("es-AR", {
  minimumFractionDigits: 1,
  maximumFractionDigits: 1,
})

/** "19,4": un promedio por partido. */
const average = (value: number) => decimal.format(value)

const dayMonth = new Intl.DateTimeFormat("es-AR", {
  day: "2-digit",
  month: "2-digit",
})

const plural = (n: number, one: string, many: string) =>
  `${n} ${n === 1 ? one : many}`

/** El link propio entero, como se comparte (sin el protocolo). */
export const profileUrl = (link: string) =>
  `${window.location.origin}/j/${link}`

/** La franja de los datos de ejemplo (E11.1), como en las páginas de una demo. */
export function ProfileDemoNotice() {
  return (
    <aside
      aria-label="Datos de ejemplo"
      className="border-b bg-warning/18 text-[color-mix(in_oklch,var(--warning)_55%,var(--foreground))] dark:text-warning"
    >
      <p className="mx-auto max-w-3xl px-4 py-2 text-sm">
        <strong className="font-semibold">Datos de ejemplo.</strong> Este perfil
        sale de organizaciones de demo de Basyss: lo que muestra no es oficial.
      </p>
    </aside>
  )
}

/** Compartir el link propio: con Web Share en el celular; si no, se copia. */
function ShareLinkButton({ profile }: { profile: PublicProfile }) {
  const [copied, copy] = useCopyToClipboard()
  const url = profileUrl(profile.link)
  const share = async () => {
    if (navigator.share) {
      try {
        await navigator.share({ title: profile.name, url })
        return
      } catch {
        // Cancelado o sin permiso: se copia.
      }
    }
    await copy(url)
  }
  return (
    <Button type="button" onClick={share}>
      <Share2 aria-hidden />
      {copied ? "Link copiado" : "Compartir perfil"}
    </Button>
  )
}

/** La cabecera (banda de tinta): el dorsal y el nombre como protagonistas. */
function ProfileHero({ profile }: { profile: PublicProfile }) {
  const { current } = profile
  return (
    <section
      aria-label="Jugador"
      className="relative overflow-hidden bg-ink text-ink-foreground"
    >
      <div className="relative mx-auto flex max-w-3xl flex-col gap-3 px-4 pt-5 pb-6">
        {current.jersey_number != null && (
          <span
            aria-hidden="true"
            className="type-score pointer-events-none absolute -top-6 right-0 text-[10rem] leading-none text-flare/85 sm:-top-10 sm:text-[15rem]"
          >
            {current.jersey_number}
            <span className="absolute inset-0 bg-linear-to-r from-ink to-transparent to-60%" />
          </span>
        )}
        <p className="relative text-xs text-ink-muted">
          {window.location.host}/j/{profile.link}
        </p>
        <h1 className="relative type-display mt-4 text-[clamp(2.75rem,11vw,4.5rem)] uppercase">
          <span className="block">{profile.first_name}</span>
          <span className="block">{profile.last_name}</span>
        </h1>
        <p className="relative flex flex-wrap items-center gap-2 font-semibold">
          <TeamCrest
            name={current.team_name}
            shortName={current.team_short_name}
            brand={current.team_brand}
            size="sm"
          />
          <span>{current.team_name}</span>
          {current.jersey_number != null && (
            <span className="text-ink-muted">#{current.jersey_number}</span>
          )}
          <span className="text-ink-muted">
            · {plural(profile.organizations, "liga", "ligas")}
          </span>
        </p>
        <div className="relative mt-2">
          <ShareLinkButton profile={profile} />
        </div>
      </div>
    </section>
  )
}

const SEASON_STATS = [
  ["points", "PTS", "points_average"],
  ["rebounds", "REB", "rebounds_average"],
  ["assists", "AST", "assists_average"],
  ["efficiency", "VAL", "efficiency_average"],
] as const

/** Hasta qué lugar entre los líderes se muestra ("26° del torneo" no es contexto). */
const PLACES_SHOWN = 10

/** La temporada actual: sus promedios y, debajo de cada uno, su lugar entre los
 * líderes del torneo ("2° del torneo"), que es lo que le da contexto al número. El
 * podio, en verde (es un dato que se festeja); del 4° al 10°, en gris. */
function CurrentSeason({ season }: { season: ProfileSeason }) {
  const places = new Map<string, SeasonLeaderPlace>(
    (season.leaders ?? []).map((place) => [place.stat, place]),
  )
  return (
    <section aria-labelledby="temporada" className="flex flex-col gap-2">
      <h2
        id="temporada"
        className="flex flex-wrap items-baseline justify-between gap-x-3 font-semibold"
      >
        {season.tournament_name}
        <small className="text-xs font-medium text-muted-foreground">
          {season.organization_name} ·{" "}
          {plural(season.totals.games, "partido", "partidos")}
        </small>
      </h2>
      <dl className="grid grid-cols-4 divide-x rounded-xl border bg-card">
        {SEASON_STATS.map(([stat, label, key]) => {
          const place = places.get(stat)
          return (
            <div key={stat} className="flex flex-col p-3">
              <dt className="order-2 type-label text-muted-foreground">
                {label}
              </dt>
              <dd className="order-1 type-score text-2xl sm:text-3xl">
                {average(season.totals[key])}
              </dd>
              {place && place.position <= PLACES_SHOWN && (
                <dd
                  className={cn(
                    "order-3 mt-1 text-xs font-semibold",
                    place.position <= 3 ? "text-win" : "text-muted-foreground",
                  )}
                >
                  {place.position}° del torneo
                </dd>
              )}
            </div>
          )
        })}
      </dl>
    </section>
  )
}

/** Su lugar en el ranking de cada categoría de ranking donde llega al mínimo, en su
 * ciudad y en su provincia (E13.3): "2° en Villa María · Maxi +35 masculino". Cada
 * lugar lleva a ese ranking. Si no rankea en ninguno, no se muestra. */
function ProfileRanking({ profile }: { profile: PublicProfile }) {
  const { data } = useQuery(personRankingQueryOptions(profile.person_id))
  const places = data?.places ?? []
  if (places.length === 0) return null
  return (
    <section aria-labelledby="ranking" className="flex flex-col gap-2">
      <h2
        id="ranking"
        className="flex flex-wrap items-baseline justify-between gap-x-3 font-semibold"
      >
        Ranking
        <small className="text-xs font-medium text-muted-foreground">
          Valoración promedio · últimos 12 meses
        </small>
      </h2>
      <ul className="grid gap-2 sm:grid-cols-2">
        {places.map((place) => {
          const where =
            place.zone.kind === "city"
              ? { ciudad: place.zone.code }
              : { provincia: place.zone.code }
          return (
            <li
              key={`${place.ranking_category.id}-${place.zone.kind}`}
              className="rounded-xl border bg-card"
            >
              <Link
                to="/ranking"
                search={{ categoria: place.ranking_category.id, ...where }}
                className="flex items-center gap-3 rounded-xl p-3 hover:bg-muted/60"
              >
                <span
                  aria-hidden
                  className={cn(
                    "type-score w-14 shrink-0 text-right text-4xl",
                    place.position <= 3 && "text-win",
                  )}
                >
                  {place.position}°
                </span>
                <span className="flex min-w-0 flex-col">
                  <span className="font-semibold">
                    {place.position}° en {place.zone.name} ·{" "}
                    {place.ranking_category.label}
                  </span>
                  <span className="text-xs text-muted-foreground">
                    de {place.total} ·{" "}
                    {plural(place.games, "partido", "partidos")} ·{" "}
                    {average(place.efficiency_average)} de valoración
                  </span>
                </span>
              </Link>
            </li>
          )
        })}
      </ul>
    </section>
  )
}

/** Los puntos partido a partido, en una línea (el mejor partido, marcado). */
function PointsSparkline({ games }: { games: ProfileGame[] }) {
  if (games.length < 2) return null
  const points = games.map((g) => g.line.points)
  const max = Math.max(...points, 1)
  const width = 300
  const height = 70
  const x = (i: number) => (i / (games.length - 1)) * (width - 8) + 4
  const y = (p: number) => height - 6 - (p / max) * (height - 12)
  const best = points.indexOf(Math.max(...points))
  const mean = points.reduce((a, b) => a + b, 0) / points.length
  return (
    <svg
      viewBox={`0 0 ${width} ${height}`}
      className="h-18 w-full"
      role="img"
      aria-label={`Puntos por partido: ${points.join(", ")}`}
    >
      <line
        x1="0"
        x2={width}
        y1={y(mean)}
        y2={y(mean)}
        className="stroke-border"
        strokeDasharray="3 3"
      />
      <polyline
        fill="none"
        className="stroke-primary"
        strokeWidth="2.5"
        strokeLinejoin="round"
        points={points.map((p, i) => `${x(i)},${y(p)}`).join(" ")}
      />
      <circle
        cx={x(best)}
        cy={y(points[best])}
        r="4.5"
        className="fill-flare"
      />
    </svg>
  )
}

const GAMES_SHOWN = 8

/** El partido a partido: la línea de puntos y la tabla, del más nuevo al más viejo. */
function GameByGame({ games }: { games: ProfileGame[] }) {
  const [all, setAll] = useState(false)
  const newest = [...games].reverse()
  const shown = all ? newest : newest.slice(0, GAMES_SHOWN)
  return (
    <section aria-labelledby="partidos" className="flex flex-col gap-2">
      <h2 id="partidos" className="font-semibold">
        Partido a partido
      </h2>
      <div className="rounded-xl border bg-card">
        <div className="px-3 pt-2">
          <PointsSparkline games={games} />
        </div>
        <table className="w-full text-sm tabular">
          <thead>
            <tr className="type-label text-muted-foreground">
              <th className="p-2 text-left font-semibold">Partido</th>
              <th className="p-2 text-right font-semibold">PTS</th>
              <th className="p-2 text-right font-semibold">REB</th>
              <th className="p-2 text-right font-semibold">AST</th>
              <th className="p-2 text-right font-semibold">VAL</th>
            </tr>
          </thead>
          <tbody>
            {shown.map((g) => (
              <tr key={g.game_id} className="border-t">
                <td className="p-2">
                  <Link
                    to="/$orgSlug/torneos/$tournamentId/partidos/$gameId"
                    params={{
                      orgSlug: g.organization_slug,
                      tournamentId: g.tournament_id,
                      gameId: g.game_id,
                    }}
                    className="hover:underline"
                  >
                    {g.opponent_name ? `vs. ${g.opponent_name}` : g.round_name}
                    {g.team_score != null && g.opponent_score != null && (
                      <span className="text-muted-foreground">
                        {" "}
                        · {g.team_score}-{g.opponent_score}
                      </span>
                    )}
                  </Link>
                  <small className="block text-xs text-muted-foreground">
                    {g.played_at
                      ? `${dayMonth.format(new Date(g.played_at))} · `
                      : ""}
                    {g.round_name} · {g.tournament_name}
                  </small>
                </td>
                <td className="p-2 text-right font-semibold">
                  {g.line.points}
                </td>
                <td className="p-2 text-right">{g.line.rebounds}</td>
                <td className="p-2 text-right">{g.line.assists}</td>
                <td className="p-2 text-right">{g.line.efficiency}</td>
              </tr>
            ))}
          </tbody>
        </table>
        {newest.length > GAMES_SHOWN && (
          <div className="border-t p-2">
            <Button
              type="button"
              variant="ghost"
              size="sm"
              onClick={() => setAll(!all)}
            >
              {all ? "Ver menos partidos" : `Ver los ${newest.length} partidos`}
            </Button>
          </div>
        )}
      </div>
    </section>
  )
}

/** La carrera por torneo y organización, del más nuevo al más viejo. */
function CareerTable({
  profile,
  tournaments,
}: {
  profile: PublicProfile
  tournaments: ProfileTournament[]
}) {
  const { totals } = profile
  return (
    <section aria-labelledby="carrera" className="flex flex-col gap-2">
      <h2
        id="carrera"
        className="flex flex-wrap items-baseline justify-between gap-x-3 font-semibold"
      >
        Carrera
        <small className="text-xs font-medium text-muted-foreground">
          en todas las organizaciones
        </small>
      </h2>
      <div className="rounded-xl border bg-card">
        <table className="w-full text-sm tabular">
          <thead>
            <tr className="type-label text-muted-foreground">
              <th className="p-2 text-left font-semibold">Torneo</th>
              <th className="p-2 text-right font-semibold">PJ</th>
              <th className="p-2 text-right font-semibold">PTS</th>
              <th className="p-2 text-right font-semibold">VAL</th>
            </tr>
          </thead>
          <tbody>
            {tournaments.map((t) => (
              <tr key={t.tournament_id} className="border-t">
                <td className="p-2">
                  <Link
                    to="/$orgSlug/torneos/$tournamentId/jugadores/$personId"
                    params={{
                      orgSlug: t.organization_slug,
                      tournamentId: t.tournament_id,
                      personId: profile.person_id,
                    }}
                    className="hover:underline"
                  >
                    {t.tournament_name}
                  </Link>
                  <small className="block text-xs text-muted-foreground">
                    {t.organization_name} · {t.team_name}
                  </small>
                </td>
                <td className="p-2 text-right">{t.totals.games}</td>
                <td className="p-2 text-right">
                  {average(t.totals.points_average)}
                </td>
                <td className="p-2 text-right">
                  {average(t.totals.efficiency_average)}
                </td>
              </tr>
            ))}
          </tbody>
          {tournaments.length > 1 && (
            <tfoot>
              <tr className="border-t font-semibold">
                <td className="p-2">Total</td>
                <td className="p-2 text-right">{totals.games}</td>
                <td className="p-2 text-right">
                  {average(totals.points_average)}
                </td>
                <td className="p-2 text-right">
                  {average(totals.efficiency_average)}
                </td>
              </tr>
            </tfoot>
          )}
        </table>
      </div>
    </section>
  )
}

/** El perfil de carrera (E13.2), la página de `/j/<link>`: del mockup del 6/12. */
export function CareerProfile({ profile }: { profile: PublicProfile }) {
  return (
    <>
      <ProfileHero profile={profile} />
      <div className="mx-auto flex w-full max-w-3xl flex-col gap-6 px-4 py-6">
        <CurrentSeason season={profile.current} />
        <AchievementCards achievements={profile.achievements} orgSlug="" />
        <ProfileRanking profile={profile} />
        <GameByGame games={profile.games} />
        <CareerTable profile={profile} tournaments={profile.tournaments} />
        {!profile.claimed && (
          <aside
            aria-label="¿Sos vos?"
            className="rounded-xl border bg-card p-4 text-sm"
          >
            <strong className="font-semibold">¿Sos vos?</strong> Pedile a tu
            liga la invitación para reclamar tu perfil.
          </aside>
        )}
      </div>
    </>
  )
}

export default CareerProfile

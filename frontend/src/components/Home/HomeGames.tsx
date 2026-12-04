import { Link } from "@tanstack/react-router"
import { ChevronRight, Tablet } from "lucide-react"
import type { ReactNode } from "react"

import type { TournamentGamePublic } from "@/client"
import { Button } from "@/components/ui/button"
import {
  formatLongDay,
  formatShortDay,
  groupByDay,
  localParts,
} from "@/lib/schedule"
import { cn } from "@/lib/utils"

export const gameLabel = (game: Pick<TournamentGamePublic, "home" | "away">) =>
  `${game.home.label} vs. ${game.away.label}`

export const isFinished = (game: TournamentGamePublic) =>
  game.status === "final" || game.status === "closed"

/** Los dos equipos conocidos: se puede abrir la mesa o cargar el resultado. */
export const teamsKnown = (game: TournamentGamePublic) =>
  Boolean(game.home.registration_id && game.away.registration_id)

/** El día de hoy en la hora de Argentina ("2026-12-04"). */
export const today = () => localParts(new Date().toISOString()).day

export const Panel = ({
  title,
  titleId,
  aside,
  children,
  className,
}: {
  title: ReactNode
  titleId: string
  aside?: ReactNode
  children: ReactNode
  className?: string
}) => (
  <section
    aria-labelledby={titleId}
    className={cn("flex flex-col rounded-lg border bg-card", className)}
  >
    <div className="flex items-center justify-between gap-3 px-4 pt-3.5 pb-2.5">
      <h2
        id={titleId}
        className="flex items-center gap-2 text-base font-semibold"
      >
        {title}
      </h2>
      {aside}
    </div>
    {children}
  </section>
)

const panelLinkClass =
  "text-sm font-medium text-primary underline-offset-4 hover:underline"

/** Un partido en una lista: hora (o día y hora), equipos o resultado, dónde se juega y
 * una acción a la derecha. */
export const HomeGameRow = ({
  game,
  withDay = false,
  meta,
  children,
}: {
  game: TournamentGamePublic
  withDay?: boolean
  /** Lo que va debajo de los equipos; por defecto, torneo y fecha. */
  meta?: ReactNode
  children?: ReactNode
}) => {
  const parts = game.scheduled_at ? localParts(game.scheduled_at) : null
  const scored = game.home_score !== null && game.home_score !== undefined
  return (
    <li className="flex min-h-14 items-center gap-3 border-t px-4 py-2.5">
      <span className="flex w-16 shrink-0 flex-col text-sm leading-tight font-semibold tabular">
        {withDay && parts && (
          <span className="text-xs font-normal text-muted-foreground">
            {formatShortDay(parts.day)}
          </span>
        )}
        {parts?.time ?? <span className="text-muted-foreground">--:--</span>}
      </span>
      <span className="flex min-w-0 flex-1 flex-col gap-0.5">
        <span className="text-sm font-medium break-words">
          {scored ? (
            <>
              {game.home.label}{" "}
              <span className="tabular">
                {game.home_score} – {game.away_score}
              </span>{" "}
              {game.away.label}
            </>
          ) : (
            <>
              {game.home.label}{" "}
              <span className="font-normal text-muted-foreground">vs.</span>{" "}
              {game.away.label}
            </>
          )}
        </span>
        <span className="text-xs text-muted-foreground break-words">
          {meta ?? `${game.tournament_name} · ${game.round_name}`}
        </span>
      </span>
      {children && (
        <span className="flex shrink-0 items-center">{children}</span>
      )}
    </li>
  )
}

const PublicGameLink = ({
  orgSlug,
  game,
  children,
}: {
  orgSlug: string
  game: TournamentGamePublic
  children: ReactNode
}) => (
  <Link
    to="/$orgSlug/torneos/$tournamentId/partidos/$gameId"
    params={{ orgSlug, tournamentId: game.tournament_id, gameId: game.id }}
    aria-label={`Ver ${gameLabel(game)}`}
    className="flex items-center gap-1 rounded-md px-2 py-1 text-xs font-medium text-muted-foreground hover:bg-accent hover:text-foreground focus-visible:outline-none focus-visible:ring-[3px] focus-visible:ring-ring/50"
  >
    {children}
    <ChevronRight className="size-3.5" aria-hidden />
  </Link>
)

export const MesaLink = ({
  orgSlug,
  game,
  children = "Mesa",
  variant = "ghost",
  label,
}: {
  orgSlug: string
  game: TournamentGamePublic
  children?: ReactNode
  variant?: "ghost" | "default"
  /** El nombre accesible; tiene que empezar con el texto visible. */
  label?: string
}) => (
  <Button
    asChild
    variant={variant}
    size={variant === "ghost" ? "sm" : "default"}
  >
    <Link
      to="/mesa/$orgSlug/$tournamentId/$gameId"
      params={{ orgSlug, tournamentId: game.tournament_id, gameId: game.id }}
      aria-label={label ?? `Mesa de ${gameLabel(game)}`}
    >
      <Tablet aria-hidden />
      {children}
    </Link>
  </Button>
)

/** Los partidos en juego, con el marcador. Solo aparece si hay alguno. */
export const LiveGames = ({
  orgSlug,
  games,
  canScore,
}: {
  orgSlug: string
  games: TournamentGamePublic[]
  canScore: boolean
}) =>
  games.length === 0 ? null : (
    <Panel
      titleId="home-live"
      title={
        <>
          <span className="relative flex size-2.5" aria-hidden>
            <span className="absolute inline-flex size-full animate-ping rounded-full bg-live opacity-60 motion-reduce:animate-none" />
            <span className="relative inline-flex size-2.5 rounded-full bg-live" />
          </span>
          En vivo ahora
        </>
      }
    >
      <ul className="grid gap-3 px-4 pb-4 sm:grid-cols-2">
        {games.map((game) => (
          <li
            key={game.id}
            className="flex flex-col gap-2 rounded-lg border bg-muted/40 p-3"
          >
            {(["home", "away"] as const).map((side) => (
              <div
                key={side}
                className="flex items-baseline justify-between gap-3 font-semibold"
              >
                <span className="min-w-0 break-words">{game[side].label}</span>
                <span className="text-lg tabular">
                  {game[`${side}_score`] ?? 0}
                </span>
              </div>
            ))}
            <div className="flex items-center justify-between gap-2">
              <span className="text-xs text-muted-foreground">
                {game.tournament_name} · {game.round_name}
                {game.venue_name ? ` · ${game.venue_name}` : ""}
              </span>
              <span className="-mr-2 flex shrink-0">
                {canScore && <MesaLink orgSlug={orgSlug} game={game} />}
                <PublicGameLink orgSlug={orgSlug} game={game}>
                  Ver
                </PublicGameLink>
              </span>
            </div>
          </li>
        ))}
      </ul>
    </Panel>
  )

/** Los partidos de los próximos días, por día. */
export const UpcomingGames = ({
  orgSlug,
  games,
  action,
}: {
  orgSlug: string
  games: TournamentGamePublic[]
  /** Lo que va a la derecha de cada partido. */
  action: (game: TournamentGamePublic) => ReactNode
}) => {
  const { days } = groupByDay(games)
  return (
    <Panel
      titleId="home-upcoming"
      title="Próximos partidos"
      aside={
        <Link
          to="/$orgSlug/admin/torneos"
          params={{ orgSlug }}
          className={panelLinkClass}
        >
          Ver todos
        </Link>
      }
    >
      {days.length === 0 ? (
        <p className="border-t px-4 py-8 text-center text-sm text-muted-foreground">
          No hay partidos programados para los próximos 7 días.
        </p>
      ) : (
        days.map(([day, list]) => (
          <section key={day} aria-label={formatLongDay(day)}>
            <h3 className="border-t px-4 pt-3 pb-1 text-xs font-semibold tracking-wide text-muted-foreground uppercase">
              {day === today() ? "Hoy" : formatLongDay(day)}
            </h3>
            <ul>
              {list.map((game) => (
                <HomeGameRow
                  key={game.id}
                  game={game}
                  meta={
                    <>
                      {game.tournament_name} · {game.round_name} ·{" "}
                      {game.venue_name ?? (
                        <span className="text-warning">Sin sede</span>
                      )}
                    </>
                  }
                >
                  {action(game)}
                </HomeGameRow>
              ))}
            </ul>
          </section>
        ))
      )}
    </Panel>
  )
}

/** Los últimos partidos terminados. */
export const RecentResults = ({
  orgSlug,
  games,
}: {
  orgSlug: string
  games: TournamentGamePublic[]
}) => (
  <Panel titleId="home-recent" title="Últimos resultados">
    {games.length === 0 ? (
      <p className="border-t px-4 py-8 text-center text-sm text-muted-foreground">
        Todavía no hay partidos terminados.
      </p>
    ) : (
      <ul>
        {games.map((game) => (
          <HomeGameRow key={game.id} game={game} withDay>
            {isFinished(game) && (
              <PublicGameLink orgSlug={orgSlug} game={game}>
                Ver
              </PublicGameLink>
            )}
          </HomeGameRow>
        ))}
      </ul>
    )}
  </Panel>
)

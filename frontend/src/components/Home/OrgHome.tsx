import { useQuery } from "@tanstack/react-query"
import { CalendarClock } from "lucide-react"

import type {
  HomeTournament,
  MyOrganization,
  OrgHome as OrgHomeData,
  TournamentGamePublic,
} from "@/client"
import MyGames from "@/components/Games/MyGames"
import MyRosters from "@/components/Rosters/MyRosters"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { Skeleton } from "@/components/ui/skeleton"
import useAuth from "@/hooks/useAuth"
import { canManageOrganization, roleLabel } from "@/lib/roles"
import { localParts } from "@/lib/schedule"
import {
  gameLabel,
  LiveGames,
  MesaLink,
  RecentResults,
  teamsKnown,
  today,
  UpcomingGames,
} from "./HomeGames"
import { homeQueryOptions } from "./queries"
import { SetupSteps } from "./SetupSteps"
import { Shortcuts, useHomeScheduling } from "./Shortcuts"

const MAX_TOURNAMENTS = 3

/** Cómo van los torneos en marcha: "Primera A · 7 de 18 fechas". */
const Progress = ({ tournaments }: { tournaments: HomeTournament[] }) => {
  if (tournaments.length === 0) return null
  const shown = tournaments.slice(0, MAX_TOURNAMENTS)
  const rest = tournaments.length - shown.length
  return (
    <ul
      aria-label="Torneos en marcha"
      className="flex flex-wrap items-center gap-x-4 gap-y-1.5 text-sm text-muted-foreground"
    >
      {shown.map((t) => (
        <li key={t.id} className="flex items-center gap-2">
          <span>
            <span className="font-medium text-foreground">{t.name}</span> ·{" "}
            <span className="tabular">
              {t.rounds_played} de {t.rounds_total}
            </span>{" "}
            fechas
          </span>
          <span
            className="h-1.5 w-16 overflow-hidden rounded-full bg-muted"
            aria-hidden
          >
            <span
              className="block h-full rounded-full bg-primary"
              style={{ width: `${(t.rounds_played / t.rounds_total) * 100}%` }}
            />
          </span>
        </li>
      ))}
      {rest > 0 && <li>y {rest} más</li>}
    </ul>
  )
}

/** El partido de hoy para la mesa: uno en juego o el próximo del día. */
const gameForMesa = (home: OrgHomeData) => {
  const day = today()
  return (
    home.live.find(teamsKnown) ??
    home.upcoming.find(
      (game) =>
        game.scheduled_at &&
        localParts(game.scheduled_at).day === day &&
        teamsKnown(game),
    )
  )
}

export const OrgHome = ({ organization }: { organization: MyOrganization }) => {
  const orgSlug = organization.slug
  const { user } = useAuth()
  const isAdmin = canManageOrganization(organization.roles, user)
  const { data: home } = useQuery(homeQueryOptions(orgSlug))
  const { editGame, scheduleRound, dialogs } = useHomeScheduling(orgSlug)
  const roles = organization.roles
  const isNew = Boolean(home?.setup && !home.setup.has_fixture)

  const mesa = home && isAdmin ? gameForMesa(home) : undefined
  const round = home?.pending?.rounds_to_schedule[0]
  const primary = mesa ? (
    <MesaLink
      orgSlug={orgSlug}
      game={mesa}
      variant="default"
      label={`Abrir la mesa: ${gameLabel(mesa)}`}
    >
      Abrir la mesa
    </MesaLink>
  ) : round ? (
    <Button
      onClick={() => scheduleRound(round)}
      aria-label={`Programar ${round.round_name} de ${round.tournament_name}`}
    >
      <CalendarClock aria-hidden />
      Programar {round.round_name}
    </Button>
  ) : null

  const upcomingAction = (game: TournamentGamePublic) => {
    if (isAdmin && !game.scorekeeper_user_id) {
      return (
        <Button
          size="sm"
          variant="outline"
          onClick={() => editGame(game)}
          aria-label={`Asignar planillero a ${gameLabel(game)}`}
        >
          Asignar planillero
        </Button>
      )
    }
    if (isAdmin && !game.venue_id) {
      return (
        <Button
          size="sm"
          variant="outline"
          onClick={() => editGame(game)}
          aria-label={`Elegir sede para ${gameLabel(game)}`}
        >
          Elegir sede
        </Button>
      )
    }
    return game.scorekeeper_name ? (
      <Badge variant="secondary" title="Planillero">
        {game.scorekeeper_name}
      </Badge>
    ) : null
  }

  return (
    <div className="flex flex-col gap-5">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div className="flex min-w-0 flex-col gap-2">
          <h1 className="text-2xl font-bold tracking-tight">
            {organization.name}
          </h1>
          <div className="flex flex-wrap items-center gap-x-4 gap-y-2">
            <div className="flex flex-wrap items-center gap-1.5">
              <span className="text-sm text-muted-foreground">
                {roles.length > 1 ? "Tus roles:" : "Tu rol:"}
              </span>
              {roles.length ? (
                roles.map((role) => (
                  <Badge key={role} variant="secondary">
                    {roleLabel(role)}
                  </Badge>
                ))
              ) : (
                <Badge variant="outline">Administrador de la plataforma</Badge>
              )}
            </div>
            {home && <Progress tournaments={home.tournaments} />}
          </div>
        </div>
        {primary}
      </div>

      {!home ? (
        <div className="flex flex-col gap-4" aria-busy="true">
          <Skeleton className="h-16 w-full" />
          <Skeleton className="h-64 w-full" />
        </div>
      ) : isNew && home.setup ? (
        <SetupSteps orgSlug={orgSlug} setup={home.setup} />
      ) : (
        <>
          {home.pending && (
            <Shortcuts
              orgSlug={orgSlug}
              pending={home.pending}
              editGame={editGame}
              scheduleRound={scheduleRound}
            />
          )}
          {(roles.includes("referee") || roles.includes("scorekeeper")) && (
            <MyGames orgSlug={orgSlug} />
          )}
          {roles.includes("delegate") && <MyRosters orgSlug={orgSlug} />}
          <div className="grid items-start gap-5 lg:grid-cols-[minmax(0,1.7fr)_minmax(0,1fr)]">
            <div className="flex min-w-0 flex-col gap-5">
              <LiveGames
                orgSlug={orgSlug}
                games={home.live}
                canScore={isAdmin}
              />
              <UpcomingGames
                orgSlug={orgSlug}
                games={home.upcoming}
                action={upcomingAction}
              />
            </div>
            <RecentResults orgSlug={orgSlug} games={home.recent} />
          </div>
        </>
      )}
      {isAdmin && dialogs}
    </div>
  )
}

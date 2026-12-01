import { useQuery } from "@tanstack/react-query"
import { CalendarClock, CalendarDays } from "lucide-react"
import { useState } from "react"

import type { StagePublic, TournamentGamePublic } from "@/client"
import { GameWarnings, refereesLabel } from "@/components/Games/GameSchedule"
import { tournamentGamesQueryOptions } from "@/components/Games/queries"
import useScheduleDialogs from "@/components/Games/useScheduleDialogs"
import { PendingRows } from "@/components/People/PageStates"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select"
import {
  formatLongDay,
  gamesCount,
  groupByDay,
  isScheduled,
  localParts,
} from "@/lib/schedule"
import { gameShortLabel, type SlotsById } from "./labels"

const ALL = "all"

/** Dónde está el partido: "Copa de Oro · Fase final · Semifinal · Partido 2". */
const placeLabel = (game: TournamentGamePublic, groupsInStage: number) => {
  const parts = [game.group_name]
  if (groupsInStage > 1 && game.stage_name !== game.group_name) {
    parts.push(game.stage_name)
  }
  parts.push(game.round_name)
  if (game.matchup_id && (game.game_number > 1 || game.if_needed)) {
    parts.push(`Partido ${game.game_number}`)
  }
  return parts.join(" · ")
}

interface DayGameRowProps {
  game: TournamentGamePublic
  place: string
  onEdit?: (game: TournamentGamePublic) => void
}

const DayGameRow = ({ game, place, onEdit }: DayGameRowProps) => {
  const time = game.scheduled_at ? localParts(game.scheduled_at).time : null
  const referees = refereesLabel(game)
  return (
    <li className="flex gap-3 px-4 py-3">
      <span className="w-11 shrink-0 pt-px text-sm font-semibold tabular">
        {time ?? <span className="text-muted-foreground">--:--</span>}
      </span>
      <div className="flex min-w-0 flex-1 flex-col gap-1">
        <p className="text-sm font-medium break-words">
          {game.home.label}{" "}
          <span className="font-normal text-muted-foreground">vs.</span>{" "}
          {game.away.label}
        </p>
        <p className="text-xs text-muted-foreground break-words">
          {place} · {game.venue_name ?? "Sin sede"}
        </p>
        {(referees || game.scorekeeper_name) && (
          <p className="text-xs text-muted-foreground break-words">
            {referees && <>Árbitros: {referees}</>}
            {referees && game.scorekeeper_name && " · "}
            {game.scorekeeper_name && <>Planillero: {game.scorekeeper_name}</>}
          </p>
        )}
        <GameWarnings game={game} className="mt-0.5" />
      </div>
      {onEdit && (
        <Button
          variant="ghost"
          size="sm"
          className="-mr-2 shrink-0 text-xs"
          aria-label={`Programar ${game.home.label} vs. ${game.away.label}`}
          onClick={() => onEdit(game)}
        >
          <CalendarClock aria-hidden />
          <span className="hidden sm:inline">
            {isScheduled(game) ? "Editar" : "Programar"}
          </span>
        </Button>
      )}
    </li>
  )
}

const DaySection = ({
  title,
  games,
  place,
  onEdit,
}: {
  title: string
  games: TournamentGamePublic[]
  place: (game: TournamentGamePublic) => string
  onEdit?: (game: TournamentGamePublic) => void
}) => (
  <section aria-label={title} className="flex flex-col gap-2">
    <h3 className="flex items-baseline justify-between gap-2">
      <span className="font-semibold">{title}</span>
      <span className="text-xs font-normal text-muted-foreground tabular">
        {gamesCount(games.length)}
      </span>
    </h3>
    <ol className="divide-y rounded-lg border bg-card">
      {games.map((game) => (
        <DayGameRow
          key={game.id}
          game={game}
          place={place(game)}
          onEdit={onEdit}
        />
      ))}
    </ol>
  </section>
)

interface FixtureByDayProps {
  orgSlug: string
  tournamentId: string
  stages: StagePublic[]
  canManage: boolean
}

/** El fixture del torneo por fecha calendario: los partidos de todos los cuadros,
 * agrupados por día, y al final los que todavía no tienen día. */
const FixtureByDay = ({
  orgSlug,
  tournamentId,
  stages,
  canManage,
}: FixtureByDayProps) => {
  const [groupId, setGroupId] = useState(ALL)
  const [dateFrom, setDateFrom] = useState("")
  const [dateTo, setDateTo] = useState("")
  const { data, isPending } = useQuery(
    tournamentGamesQueryOptions(orgSlug, tournamentId, {
      groupId: groupId === ALL ? undefined : groupId,
      dateFrom,
      dateTo,
    }),
  )

  const groups = stages.flatMap((stage) =>
    stage.groups.map((group) => ({ stage, group })),
  )
  const slots: SlotsById = new Map(
    groups.flatMap(({ group }) => group.slots.map((slot) => [slot.id, slot])),
  )
  const groupsInStage = new Map(
    stages.map((stage) => [stage.id, stage.groups.length]),
  )
  const place = (game: TournamentGamePublic) =>
    placeLabel(game, groupsInStage.get(game.stage_id) ?? 1)
  const { editGame, dialogs } = useScheduleDialogs({
    orgSlug,
    tournamentId,
    gameLabel: (game) => gameShortLabel(game, slots),
  })
  const onEdit = canManage
    ? (game: TournamentGamePublic) => editGame(game, place(game))
    : undefined

  const { days, unscheduled } = groupByDay(data?.data ?? [])
  const filtered = groupId !== ALL || dateFrom || dateTo

  return (
    <div className="flex flex-col gap-4">
      <div className="flex flex-wrap items-end gap-3">
        <div className="flex w-full flex-col gap-1.5 sm:w-56">
          <Label htmlFor="by-day-group">Cuadro</Label>
          <Select value={groupId} onValueChange={setGroupId}>
            <SelectTrigger id="by-day-group" className="w-full">
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              <SelectItem value={ALL}>Todos los cuadros</SelectItem>
              {groups.map(({ stage, group }) => (
                <SelectItem key={group.id} value={group.id}>
                  {group.name === stage.name
                    ? group.name
                    : `${group.name} · ${stage.name}`}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
        </div>
        <div className="grid w-full grid-cols-2 gap-3 sm:w-auto">
          <div className="flex flex-col gap-1.5">
            <Label htmlFor="by-day-from">Desde</Label>
            <Input
              id="by-day-from"
              type="date"
              value={dateFrom}
              onChange={(event) => setDateFrom(event.target.value)}
              className="sm:w-40"
            />
          </div>
          <div className="flex flex-col gap-1.5">
            <Label htmlFor="by-day-to">Hasta</Label>
            <Input
              id="by-day-to"
              type="date"
              value={dateTo}
              onChange={(event) => setDateTo(event.target.value)}
              className="sm:w-40"
            />
          </div>
        </div>
      </div>

      {isPending ? (
        <PendingRows rows={4} />
      ) : days.length === 0 && unscheduled.length === 0 ? (
        <div className="flex flex-col items-center gap-3 rounded-lg border border-dashed px-4 py-12 text-center">
          <CalendarDays className="size-8 text-muted-foreground" aria-hidden />
          <p className="font-semibold">
            {filtered
              ? "No hay partidos con esos filtros"
              : "Todavía no hay partidos"}
          </p>
          <p className="max-w-sm text-sm text-muted-foreground">
            {filtered
              ? "Probá con otro cuadro o con otras fechas. Con un rango de días solo aparecen los partidos que ya tienen día."
              : "Los partidos aparecen cuando se genera el fixture de cada cuadro."}
          </p>
        </div>
      ) : (
        <>
          {days.map(([day, games]) => (
            <DaySection
              key={day}
              title={formatLongDay(day)}
              games={games}
              place={place}
              onEdit={onEdit}
            />
          ))}
          {unscheduled.length > 0 && (
            <DaySection
              title="Sin día"
              games={unscheduled}
              place={place}
              onEdit={onEdit}
            />
          )}
        </>
      )}
      {canManage && dialogs}
    </div>
  )
}

export default FixtureByDay

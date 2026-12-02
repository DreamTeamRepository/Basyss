import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import { useEffect, useState } from "react"

import { type GamePublic, GamesService } from "@/client"
import { stagesKey } from "@/components/Formats/queries"
import { rosterQueryOptions } from "@/components/Rosters/queries"
import { Button } from "@/components/ui/button"
import { Checkbox } from "@/components/ui/checkbox"
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog"
import { Input } from "@/components/ui/input"
import { LoadingButton } from "@/components/ui/loading-button"
import useCustomToast from "@/hooks/useCustomToast"
import { handleError } from "@/utils"

/** Las columnas de la planilla FIBA que se cargan al terminar (E6.2). */
const STATS = [
  ["two_made", "2 conv."],
  ["two_attempted", "2 int."],
  ["three_made", "3 conv."],
  ["three_attempted", "3 int."],
  ["free_made", "TL conv."],
  ["free_attempted", "TL int."],
  ["offensive_rebounds", "Reb. of."],
  ["defensive_rebounds", "Reb. def."],
  ["assists", "Asist."],
  ["steals", "Robos"],
  ["turnovers", "Pérd."],
  ["blocks", "Tapas"],
  ["fouls", "Faltas"],
  ["fouls_drawn", "F. rec."],
] as const

type Stat = (typeof STATS)[number][0]
type Pick = { starter: boolean; captain: boolean }
type Line = Record<Stat, string>

const emptyLine = (): Line =>
  Object.fromEntries(STATS.map(([key]) => [key, ""])) as Line

interface Props {
  orgSlug: string
  tournamentId: string
  game: GamePublic | null
  title: string
  onClose: () => void
}

/** Alineación y planilla de un equipo (E6.1 y E6.2): primero se eligen los jugadores del
 * plantel (cinco titulares y el capitán) y después se cargan sus totales. */
const GameSheetDialog = ({
  orgSlug,
  tournamentId,
  game,
  title,
  onClose,
}: Props) => {
  const open = game !== null
  const sides = game
    ? [game.home, game.away].filter((s) => s.registration_id)
    : []
  const [side, setSide] = useState(0)
  const registrationId = sides[side]?.registration_id ?? ""
  const path = {
    org_slug: orgSlug,
    tournament_id: tournamentId,
    game_id: game?.id ?? "",
  }
  const queryClient = useQueryClient()
  const { showSuccessToast, showErrorToast } = useCustomToast()
  const roster = useQuery({
    ...rosterQueryOptions(orgSlug, tournamentId, registrationId, false),
    enabled: open && Boolean(registrationId),
  })
  const lineups = useQuery({
    queryKey: [...stagesKey(orgSlug, tournamentId), "lineups", game?.id],
    queryFn: async () => (await GamesService.readGameLineups({ path })).data,
    enabled: open,
  })
  const box = useQuery({
    queryKey: [...stagesKey(orgSlug, tournamentId), "box", game?.id],
    queryFn: async () => (await GamesService.readGameBoxScore({ path })).data,
    enabled: open,
  })
  const team =
    lineups.data?.home?.registration_id === registrationId
      ? lineups.data?.home
      : lineups.data?.away
  const teamBox =
    box.data?.home?.registration_id === registrationId
      ? box.data?.home
      : box.data?.away

  const [picks, setPicks] = useState<Record<string, Pick>>({})
  const [lines, setLines] = useState<Record<string, Line>>({})
  useEffect(() => {
    setPicks(
      Object.fromEntries(
        (team?.players ?? []).map((p) => [
          p.roster_entry_id,
          { starter: p.starter, captain: p.captain },
        ]),
      ),
    )
  }, [team])
  // Lo que ya se tipeó tiene prioridad sobre lo que llega del servidor: guardar la
  // alineación recarga la planilla mientras se están cargando los totales.
  useEffect(() => {
    setLines((current) => ({
      ...Object.fromEntries(
        (teamBox?.lines ?? []).map((l) => [
          l.roster_entry_id,
          Object.fromEntries(
            STATS.map(([key]) => [key, String(l[key] ?? 0)]),
          ) as Line,
        ]),
      ),
      ...current,
    }))
  }, [teamBox])

  const refresh = () =>
    queryClient.invalidateQueries({
      queryKey: stagesKey(orgSlug, tournamentId),
    })
  const saveLineup = useMutation({
    mutationFn: async () =>
      GamesService.saveGameLineup({
        path: { ...path, registration_id: registrationId },
        body: {
          players: Object.entries(picks).map(([id, p]) => ({
            roster_entry_id: id,
            starter: p.starter,
            captain: p.captain,
          })),
        },
      }),
    onSuccess: () => showSuccessToast("Guardaste la alineación"),
    onError: handleError.bind(showErrorToast),
    onSettled: refresh,
  })
  const saveBox = useMutation({
    mutationFn: async () =>
      (
        await GamesService.saveGameBoxScore({
          path: { ...path, registration_id: registrationId },
          body: {
            lines: (team?.players ?? []).map((p) => {
              const line = lines[p.roster_entry_id] ?? emptyLine()
              return {
                roster_entry_id: p.roster_entry_id,
                ...Object.fromEntries(
                  STATS.map(([key]) => [key, Number(line[key] || 0)]),
                ),
              }
            }),
          },
        })
      ).data,
    onSuccess: (saved) => {
      const mine =
        saved.home?.registration_id === registrationId ? saved.home : saved.away
      showSuccessToast(
        mine?.warning ?? `Guardaste la planilla: ${mine?.points ?? 0} puntos`,
      )
    },
    onError: handleError.bind(showErrorToast),
    onSettled: refresh,
  })

  const toggle = (id: string, key: keyof Pick | "in", value: boolean) =>
    setPicks((current) => {
      const next = { ...current }
      if (key === "in") {
        if (value) next[id] = { starter: false, captain: false }
        else delete next[id]
      } else if (next[id]) {
        if (key === "captain" && value)
          for (const k of Object.keys(next))
            next[k] = { ...next[k], captain: false }
        next[id] = { ...next[id], [key]: value }
      }
      return next
    })

  const max = lineups.data?.max_players ?? 12
  const starters = Object.values(picks).filter((p) => p.starter).length

  return (
    <Dialog open={open} onOpenChange={(next) => !next && onClose()}>
      <DialogContent className="max-h-[90dvh] overflow-y-auto sm:max-w-5xl">
        <DialogHeader>
          <DialogTitle>Planilla</DialogTitle>
          <DialogDescription>{title}</DialogDescription>
        </DialogHeader>
        <div role="tablist" aria-label="Equipo" className="flex gap-2">
          {sides.map((s, index) => (
            <Button
              key={s.registration_id}
              role="tab"
              aria-selected={index === side}
              variant={index === side ? "default" : "outline"}
              size="sm"
              onClick={() => setSide(index)}
            >
              {s.label}
            </Button>
          ))}
        </div>

        <section aria-label="Alineación" className="flex flex-col gap-2">
          <h3 className="text-sm font-semibold">
            Alineación · {Object.keys(picks).length} de {max} · {starters} de 5
            titulares
          </h3>
          <ul className="grid gap-1 sm:grid-cols-2">
            {(roster.data?.data ?? []).map((entry) => {
              const pick = picks[entry.id]
              const name = `${entry.jersey_number ?? "–"} ${entry.first_name} ${entry.last_name}`
              return (
                <li key={entry.id} className="flex items-center gap-3 text-sm">
                  <Checkbox
                    aria-label={`En la alineación: ${name}`}
                    checked={Boolean(pick)}
                    onCheckedChange={(v) => toggle(entry.id, "in", v === true)}
                  />
                  <span className="min-w-0 flex-1 truncate">{name}</span>
                  <span className="flex items-center gap-1 text-xs">
                    <Checkbox
                      aria-label={`Titular: ${name}`}
                      disabled={!pick}
                      checked={Boolean(pick?.starter)}
                      onCheckedChange={(v) =>
                        toggle(entry.id, "starter", v === true)
                      }
                    />
                    Titular
                  </span>
                  <span className="flex items-center gap-1 text-xs">
                    <Checkbox
                      aria-label={`Capitán: ${name}`}
                      disabled={!pick}
                      checked={Boolean(pick?.captain)}
                      onCheckedChange={(v) =>
                        toggle(entry.id, "captain", v === true)
                      }
                    />
                    Capitán
                  </span>
                </li>
              )
            })}
          </ul>
          <LoadingButton
            className="self-start"
            loading={saveLineup.isPending}
            onClick={() => saveLineup.mutate()}
          >
            Guardar alineación
          </LoadingButton>
        </section>

        {game?.status === "scheduled" && (team?.players.length ?? 0) > 0 && (
          <p role="status" className="text-sm text-muted-foreground">
            Los totales se cargan cuando el partido está en juego o finalizado.
          </p>
        )}
        {game?.status !== "scheduled" && (team?.players.length ?? 0) > 0 && (
          <section aria-label="Totales" className="flex flex-col gap-2">
            <h3 className="text-sm font-semibold">
              Totales{teamBox ? ` · ${teamBox.points} puntos` : ""}
            </h3>
            {teamBox?.warning && (
              <p role="status" className="text-sm text-warning">
                {teamBox.warning}
              </p>
            )}
            <div className="overflow-x-auto">
              <table className="text-xs">
                <thead>
                  <tr>
                    <th className="px-1 text-left">Jugador</th>
                    {STATS.map(([key, label]) => (
                      <th key={key} className="px-1">
                        {label}
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {team?.players.map((p) => {
                    const name = `${p.jersey_number ?? "–"} ${p.last_name}`
                    const line = lines[p.roster_entry_id] ?? emptyLine()
                    return (
                      <tr key={p.roster_entry_id}>
                        <th
                          scope="row"
                          className="px-1 text-left font-medium whitespace-nowrap"
                        >
                          {name}
                        </th>
                        {STATS.map(([key, label]) => (
                          <td key={key} className="px-0.5">
                            <Input
                              className="h-8 w-12 px-1 text-center tabular"
                              inputMode="numeric"
                              aria-label={`${label}, ${name}`}
                              value={line[key]}
                              onChange={(e) =>
                                setLines((current) => ({
                                  ...current,
                                  [p.roster_entry_id]: {
                                    ...line,
                                    [key]: e.target.value.replace(/\D/g, ""),
                                  },
                                }))
                              }
                            />
                          </td>
                        ))}
                      </tr>
                    )
                  })}
                </tbody>
              </table>
            </div>
            <LoadingButton
              className="self-start"
              loading={saveBox.isPending}
              onClick={() => saveBox.mutate()}
            >
              Guardar planilla
            </LoadingButton>
          </section>
        )}
      </DialogContent>
    </Dialog>
  )
}

export default GameSheetDialog

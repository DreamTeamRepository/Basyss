import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import { AxiosError } from "axios"
import { useState } from "react"

import {
  type PublicGame,
  type PublicMvpPlayer,
  type PublicMvpPollPublic,
  PublicService,
  type SponsorPublic,
} from "@/client"
import { PublicMvpPlacaButton } from "@/components/Placas/PublicMvpPlaca"
import { Button } from "@/components/ui/button"
import { Label } from "@/components/ui/label"
import { RadioGroup, RadioGroupItem } from "@/components/ui/radio-group"
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select"
import { textOnColor } from "@/lib/brand"
import { formatShortDay, localParts } from "@/lib/schedule"
import { cn } from "@/lib/utils"
import { voterId } from "@/lib/voter"
import { extractErrorMessage } from "@/utils"
import { publicKey } from "./queries"

/** MVP del público (E12.6): en la página de un partido terminado con planilla, la
 * votación (los cinco de mayor valoración y "otro") y, cuando cierra, el resultado.
 * Un voto por celular, sin cuenta: la marca del celular es `voterId()`. */

const OTHER = "otro"

/** "Cierra mañana a las 12:00", "Cierra hoy a las 12:00" o "Cierra el Lun 8/12 a las
 * 12:00", en la hora de Argentina. */
export const closingText = (closesAt: string, now = new Date()) => {
  const { day, time } = localParts(closesAt)
  const today = localParts(now.toISOString()).day
  const tomorrow = localParts(
    new Date(now.getTime() + 86_400_000).toISOString(),
  ).day
  if (day === today) return `Cierra hoy a las ${time}`
  if (day === tomorrow) return `Cierra mañana a las ${time}`
  return `Cierra el ${formatShortDay(day)} a las ${time}`
}

export const votesText = (count: number) =>
  `${count} ${count === 1 ? "voto" : "votos"}`

const fullName = (p: PublicMvpPlayer) => `${p.first_name} ${p.last_name}`

const shortTeam = (player: PublicMvpPlayer, game: PublicGame) =>
  (player.side === "home" ? game.home_short_name : game.away_short_name) ||
  player.team_name

/** El dorsal en el color del equipo (o la tinta si el equipo no cargó colores). */
function Jersey({
  player,
  game,
}: {
  player: PublicMvpPlayer
  game: PublicGame
}) {
  const brand = player.side === "home" ? game.home_brand : game.away_brand
  const color = brand?.primary_color
  return (
    <span
      aria-hidden="true"
      className={cn(
        "grid size-8 shrink-0 place-items-center rounded-md type-score text-sm",
        !color && "bg-ink text-ink-foreground",
      )}
      style={
        color
          ? {
              background: color,
              color: textOnColor(color) === "light" ? "#FFFFFF" : "#0B1020",
            }
          : undefined
      }
    >
      {player.jersey_number ?? "–"}
    </span>
  )
}

function PlayerSummary({
  player,
  game,
}: {
  player: PublicMvpPlayer
  game: PublicGame
}) {
  return (
    <span className="flex min-w-0 flex-1 flex-col leading-tight">
      <span className="truncate font-medium">{fullName(player)}</span>
      <span className="truncate text-xs text-muted-foreground">
        {shortTeam(player, game)} · {player.points} pts · {player.rebounds} reb
        · {player.assists} ast
      </span>
    </span>
  )
}

function VoteForm({
  poll,
  game,
  onVote,
  pending,
  error,
}: {
  poll: PublicMvpPollPublic
  game: PublicGame
  onVote: (personId: string) => void
  pending: boolean
  error: string | null
}) {
  const [choice, setChoice] = useState("")
  const [other, setOther] = useState("")
  const personId = choice === OTHER ? other : choice
  return (
    <form
      className="flex flex-col gap-3"
      onSubmit={(event) => {
        event.preventDefault()
        if (personId) onVote(personId)
      }}
    >
      <p className="text-sm text-muted-foreground">
        Un voto por celular. El resultado se ve cuando cierra.
      </p>
      <RadioGroup
        aria-label="Votá el MVP del público"
        value={choice}
        onValueChange={setChoice}
        className="gap-1.5"
      >
        {poll.candidates.map((player) => {
          const id = `mvp-publico-${player.person_id}`
          return (
            <Label
              key={player.person_id}
              htmlFor={id}
              className={cn(
                "flex cursor-pointer items-center gap-3 rounded-lg border p-2 font-normal",
                choice === player.person_id && "border-primary bg-primary/5",
              )}
            >
              <RadioGroupItem
                id={id}
                value={player.person_id}
                aria-label={`${fullName(player)} (${player.team_name})`}
              />
              <Jersey player={player} game={game} />
              <PlayerSummary player={player} game={game} />
              <span className="shrink-0 text-xs text-muted-foreground tabular">
                VAL {player.efficiency}
              </span>
            </Label>
          )
        })}
        {poll.others.length > 0 && (
          <Label
            htmlFor="mvp-publico-otro"
            className={cn(
              "flex cursor-pointer items-center gap-3 rounded-lg border p-2 font-normal",
              choice === OTHER && "border-primary bg-primary/5",
            )}
          >
            <RadioGroupItem id="mvp-publico-otro" value={OTHER} />
            <span className="font-medium">Otro</span>
          </Label>
        )}
      </RadioGroup>
      {choice === OTHER && (
        <Select value={other} onValueChange={setOther}>
          <SelectTrigger className="w-full" aria-label="Otro jugador">
            <SelectValue placeholder="Elegí un jugador" />
          </SelectTrigger>
          <SelectContent>
            {poll.others.map((player) => (
              <SelectItem key={player.person_id} value={player.person_id}>
                {player.jersey_number ?? "–"} {fullName(player)} ·{" "}
                {shortTeam(player, game)}
              </SelectItem>
            ))}
          </SelectContent>
        </Select>
      )}
      {error && (
        <p role="alert" className="text-sm text-destructive">
          {error}
        </p>
      )}
      <Button
        type="submit"
        className="h-11 w-full"
        disabled={!personId || pending}
      >
        Votar
      </Button>
    </form>
  )
}

function Results({
  poll,
  game,
  tournamentName,
  sponsor,
}: {
  poll: PublicMvpPollPublic
  game: PublicGame
  tournamentName: string | undefined
  sponsor: SponsorPublic | null | undefined
}) {
  const winner = poll.winner
  const total = poll.total_votes ?? 0
  if (!winner)
    return (
      <p className="text-sm text-muted-foreground">
        La votación cerró sin votos.
      </p>
    )
  // De más a menos votos; empatados, en el orden de la valoración (el del desempate).
  const voted = [...poll.candidates, ...poll.others]
    .filter((p) => (p.votes ?? 0) > 0)
    .sort((a, b) => (b.votes ?? 0) - (a.votes ?? 0))
  return (
    <div className="flex flex-col gap-3">
      <div className="flex items-center gap-3 rounded-lg border border-primary bg-primary/5 p-3">
        <Jersey player={winner} game={game} />
        <span className="flex min-w-0 flex-1 flex-col leading-tight">
          <span className="type-label text-muted-foreground">Ganador</span>
          <strong className="truncate">{fullName(winner)}</strong>
          <span className="truncate text-xs text-muted-foreground">
            {winner.team_name}
          </span>
        </span>
        <span className="flex shrink-0 flex-col items-end leading-tight">
          <span className="type-score text-xl">{winner.votes}</span>
          <span className="text-xs text-muted-foreground">
            de {votesText(total)}
          </span>
        </span>
      </div>
      <ol
        aria-label="Votos del MVP del público"
        className="flex flex-col gap-1"
      >
        {voted.map((player) => (
          <li
            key={player.person_id}
            className="flex items-center justify-between gap-2 text-sm"
          >
            <span className="truncate">
              {fullName(player)}
              {player.person_id === poll.voted_person_id && (
                <span className="text-muted-foreground"> · tu voto</span>
              )}
            </span>
            <span className="shrink-0 tabular">
              {votesText(player.votes ?? 0)}
            </span>
          </li>
        ))}
      </ol>
      {tournamentName && (
        <PublicMvpPlacaButton
          tournamentName={tournamentName}
          game={game}
          winner={winner}
          totalVotes={total}
          sponsor={sponsor}
        />
      )}
    </div>
  )
}

export function PublicMvpPoll({
  orgSlug,
  tournamentId,
  game,
  tournamentName,
  sponsor,
}: {
  orgSlug: string
  tournamentId: string
  game: PublicGame
  tournamentName: string | undefined
  sponsor: SponsorPublic | null | undefined
}) {
  const queryClient = useQueryClient()
  const [device] = useState(voterId)
  const path = {
    org_slug: orgSlug,
    tournament_id: tournamentId,
    game_id: game.id,
  }
  const key = [...publicKey(orgSlug), tournamentId, "public-mvp", game.id]
  const { data: poll } = useQuery({
    queryKey: key,
    queryFn: async () =>
      (
        await PublicService.readPublicMvpPoll({
          path,
          query: { device_id: device },
        })
      ).data,
    // Sin votación (solo resultado, W.O., un partido viejo) la API da null: la sección
    // no aparece.
    retry: false,
  })
  const vote = useMutation({
    mutationFn: async (personId: string) =>
      (
        await PublicService.votePublicMvp({
          path,
          body: { person_id: personId, device_id: device },
        })
      ).data,
    onSuccess: (data) => queryClient.setQueryData(key, data),
    onError: (error) => {
      // Ya votó desde este celular, o cerró: se relee para mostrar cómo quedó.
      if (error instanceof AxiosError && error.response?.status === 409)
        queryClient.invalidateQueries({ queryKey: key })
    },
  })
  // Sin votación la API da null (el cliente lo puede dar como un objeto vacío).
  if (!poll?.game_id) return null
  const closed = poll.status === "closed"
  const voted = [...poll.candidates, ...poll.others].find(
    (p) => p.person_id === poll.voted_person_id,
  )
  return (
    <section
      aria-labelledby="mvp-publico"
      className="flex flex-col gap-3 rounded-xl border bg-card p-4"
    >
      <div className="flex flex-wrap items-baseline justify-between gap-x-3">
        <h2 id="mvp-publico" className="font-semibold">
          MVP del público
        </h2>
        <span className="text-xs text-muted-foreground">
          {closed ? "Votación cerrada" : closingText(poll.closes_at)}
        </span>
      </div>
      {closed ? (
        <Results
          poll={poll}
          game={game}
          tournamentName={tournamentName}
          sponsor={sponsor}
        />
      ) : voted ? (
        <p role="status" className="text-sm">
          Ya votaste a <strong>{fullName(voted)}</strong>. El resultado se ve
          cuando cierra.
        </p>
      ) : (
        <VoteForm
          poll={poll}
          game={game}
          onVote={(personId) => vote.mutate(personId)}
          pending={vote.isPending}
          error={vote.error ? extractErrorMessage(vote.error) : null}
        />
      )}
    </section>
  )
}

export default PublicMvpPoll

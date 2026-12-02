import { useEffect, useState } from "react"

import { PublicService } from "@/client"
import { Checkbox } from "@/components/ui/checkbox"
import { Label } from "@/components/ui/label"
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select"

/** Una jugada como la manda el servidor al público (sin datos de la carga). */
export interface LivePlay {
  id: string
  seq: number
  kind: string
  side: "home" | "away" | null
  roster_entry_id: string | null
  period: number
  clock_ms: number
  points?: number | null
  made?: boolean | null
  corrects_play_id?: string | null
  effective: boolean
}

interface Snapshot {
  plays: LivePlay[]
  cursor: number
  home_score: number
  away_score: number
}

const KIND_LABELS: Record<string, string> = {
  period_start: "Empieza el período",
  period_end: "Termina el período",
  shot: "Tiro",
  free_throw: "Libre",
  rebound: "Rebote",
  assist: "Asistencia",
  block: "Tapa",
  steal: "Robo",
  turnover: "Pérdida",
  foul: "Falta",
  foul_drawn: "Falta recibida",
  substitution: "Cambio",
  timeout: "Tiempo muerto",
  starters: "Titulares",
  void: "Anulación",
  jump_ball: "Salto",
}

const clock = (ms: number) => {
  const s = Math.ceil(ms / 1000)
  return `${Math.floor(s / 60)}:${(s % 60).toString().padStart(2, "0")}`
}

export const describePlay = (p: LivePlay, name: (id: string) => string) => {
  let text = KIND_LABELS[p.kind] ?? p.kind
  if (p.kind === "shot")
    text = `${p.points === 3 ? "Triple" : "Doble"} ${p.made ? "convertido" : "errado"}`
  if (p.kind === "free_throw")
    text = `Libre ${p.made ? "convertido" : "errado"}`
  return p.roster_entry_id ? `${text} · ${name(p.roster_entry_id)}` : text
}

const scores = (p: LivePlay) =>
  p.effective &&
  p.made === true &&
  (p.kind === "shot" || p.kind === "free_throw")

/** Las novedades del partido en vivo (E9.1 y E9.2): primero lo que hay y después cada
 * jugada que llega por SSE, desde el último cursor (al reconectar, lo que faltaba). */
export function useLivePlays(
  orgSlug: string,
  tournamentId: string,
  gameId: string,
  live: boolean,
) {
  const [snapshot, setSnapshot] = useState<Snapshot | null>(null)
  useEffect(() => {
    let cursor = 0
    let plays: LivePlay[] = []
    let source: EventSource | null = null
    let closed = false
    const apply = (data: Snapshot) => {
      const known = new Set(plays.map((p) => p.id))
      plays = [...plays, ...data.plays.filter((p) => !known.has(p.id))]
      // Una anulación o un reemplazo que llega deja sin efecto a la jugada corregida.
      const corrected = new Set(
        plays.map((p) => p.corrects_play_id).filter(Boolean),
      )
      plays = plays.map((p) =>
        corrected.has(p.id) ? { ...p, effective: false } : p,
      )
      cursor = data.cursor
      setSnapshot({ ...data, plays })
    }
    const path = {
      org_slug: orgSlug,
      tournament_id: tournamentId,
      game_id: gameId,
    }
    PublicService.readPublicPlays({ path, query: { after: 0 } }).then(
      ({ data }) => {
        if (closed) return
        apply(data as Snapshot)
        if (!live) return
        const base = import.meta.env.VITE_API_URL ?? ""
        const connect = () => {
          source = new EventSource(
            `${base}/api/v1/public/orgs/${orgSlug}/tournaments/${tournamentId}/games/${gameId}/live?after=${cursor}`,
          )
          source.addEventListener("plays", (event) =>
            apply(JSON.parse((event as MessageEvent).data) as Snapshot),
          )
          // EventSource reintenta solo, pero con la URL vieja: se reconecta con el cursor.
          source.onerror = () => {
            source?.close()
            if (!closed) setTimeout(connect, 2000)
          }
        }
        connect()
      },
    )
    return () => {
      closed = true
      source?.close()
    }
  }, [orgSlug, tournamentId, gameId, live])
  return snapshot
}

/** Jugada a jugada con filtros (E9.3): solo tantos y por cuarto. */
export function PlayByPlay({
  plays,
  home,
  away,
  name,
}: {
  plays: LivePlay[]
  home: string
  away: string
  name: (id: string) => string
}) {
  const [onlyPoints, setOnlyPoints] = useState(false)
  const [period, setPeriod] = useState("all")
  const periods = [...new Set(plays.map((p) => p.period))].sort((a, b) => a - b)
  const shown = [...plays]
    .filter((p) => p.kind !== "void" && p.kind !== "starters")
    .filter((p) => !onlyPoints || scores(p))
    .filter((p) => period === "all" || String(p.period) === period)
    .reverse()
  return (
    <section aria-label="Jugada a jugada" className="flex flex-col gap-3">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h2 className="text-lg font-semibold">Jugada a jugada</h2>
        <div className="flex items-center gap-4">
          <div className="flex items-center gap-2">
            <Checkbox
              id="solo-tantos"
              checked={onlyPoints}
              onCheckedChange={(v) => setOnlyPoints(v === true)}
            />
            <Label htmlFor="solo-tantos">Solo tantos</Label>
          </div>
          <Select value={period} onValueChange={setPeriod}>
            <SelectTrigger className="h-8 w-36" aria-label="Cuarto">
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              <SelectItem value="all">Todos los cuartos</SelectItem>
              {periods.map((n) => (
                <SelectItem key={n} value={String(n)}>
                  {n <= 4 ? `${n}.º cuarto` : `Suplementario ${n - 4}`}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
        </div>
      </div>
      {shown.length === 0 ? (
        <p className="text-sm text-muted-foreground">
          Sin jugadas para mostrar.
        </p>
      ) : (
        <ol
          aria-label="Jugadas"
          className="flex flex-col divide-y rounded-lg border bg-card text-sm"
        >
          {shown.map((p) => (
            <li
              key={p.id}
              className={`flex items-center gap-3 px-3 py-2 ${p.effective ? "" : "line-through opacity-60"}`}
            >
              <span className="w-20 shrink-0 tabular text-muted-foreground">
                {p.period}C · {clock(p.clock_ms)}
              </span>
              <span className="w-28 shrink-0 truncate font-medium">
                {p.side === "home" ? home : p.side === "away" ? away : ""}
              </span>
              <span className="min-w-0 flex-1">{describePlay(p, name)}</span>
            </li>
          ))}
        </ol>
      )}
    </section>
  )
}

import { useQuery, useQueryClient } from "@tanstack/react-query"
import { createFileRoute, Link, redirect } from "@tanstack/react-router"
import { ArrowLeft } from "lucide-react"
import { useCallback, useEffect, useMemo, useState } from "react"

import {
  GamesService,
  type PlayCreate,
  type PlayPublic,
  type RosterEntryPublic,
  RosterService,
} from "@/client"
import {
  formatClock,
  type MesaState,
  mesaState,
  other,
  type Side,
} from "@/components/Mesa/state"
import { Button } from "@/components/ui/button"
import {
  Dialog,
  DialogClose,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog"
import { isLoggedIn } from "@/hooks/useAuth"
import useCustomToast from "@/hooks/useCustomToast"
import {
  clockNow,
  type DeviceClock,
  discard,
  enqueue,
  flush,
  pendingFor,
  type Pending as Queued,
  readClock,
  saveClock,
} from "@/lib/outbox"
import { cn } from "@/lib/utils"
import { deviceId, uuidv7 } from "@/lib/uuidv7"
import { handleError } from "@/utils"

/** La mesa del partido para tablet (E7.5 y etapa 8): un gesto por jugada, con o sin
 * conexión. Sin el menú lateral, para que entre todo en la pantalla.
 *
 * Cada jugada va primero a la cola de salida del dispositivo (IndexedDB) y de ahí al
 * servidor en lotes idempotentes; sin red, la mesa sigue cargando con el reloj del
 * dispositivo y lo último que vio del partido, y manda todo cuando vuelve. */
export const Route = createFileRoute("/mesa/$orgSlug/$tournamentId/$gameId")({
  component: Mesa,
  beforeLoad: ({ location }) => {
    if (!isLoggedIn()) {
      throw redirect({ to: "/login", search: { redirect: location.href } })
    }
  },
  head: () => ({
    meta: [{ title: "Mesa · Basyss" }],
    links: [{ rel: "manifest", href: "/mesa.webmanifest" }],
  }),
})

const PERIOD_MS = 10 * 60 * 1000
const SYNC_MS = 2000

type Pending =
  | { kind: "assist"; shot: PlayPublic; side: Side }
  | { kind: "rebound"; missed: PlayPublic }
  | { kind: "sub"; side: Side; out: string }
  | null

/** Lo último que se leyó del servidor queda en el dispositivo, para abrir sin red. */
async function cached<T>(name: string, read: () => Promise<T>): Promise<T> {
  const key = `basyss-mesa:${name}`
  try {
    const value = await read()
    localStorage.setItem(key, JSON.stringify(value))
    return value
  } catch (error) {
    const saved = localStorage.getItem(key)
    if (saved) return JSON.parse(saved) as T
    throw error
  }
}

/** Una jugada de la cola, como la mostraría el servidor. */
const asPlay = (body: PlayCreate): PlayPublic =>
  ({
    starters: [],
    tags: [],
    ...body,
    seq: 0,
    order_key: "",
    conflict: false,
    stale_lease: false,
    effective: true,
    corrected_by: null,
    created_at: new Date().toISOString(),
  }) as PlayPublic

function Mesa() {
  const { orgSlug, tournamentId, gameId } = Route.useParams()
  const path = {
    org_slug: orgSlug,
    tournament_id: tournamentId,
    game_id: gameId,
  }
  const device = useMemo(() => deviceId(), [])
  const queryClient = useQueryClient()
  const { showErrorToast } = useCustomToast()
  const key = ["mesa", orgSlug, gameId]

  useEffect(() => {
    navigator.serviceWorker?.register("/sw.js").catch(() => {})
  }, [])

  const game = useQuery({
    queryKey: [...key, "game"],
    queryFn: () =>
      cached(
        `${gameId}:game`,
        async () =>
          (await GamesService.readGame({ path, throwOnError: true })).data,
      ),
  })
  const plays = useQuery({
    queryKey: [...key, "plays"],
    queryFn: () =>
      cached(
        `${gameId}:plays`,
        async () =>
          (await GamesService.readGamePlays({ path, throwOnError: true })).data,
      ),
  })
  const lease = useQuery({
    queryKey: [...key, "lease"],
    queryFn: () =>
      cached(
        `${gameId}:lease`,
        async () =>
          (await GamesService.readGameLease({ path, throwOnError: true })).data,
      ),
  })
  const sides: Record<Side, string | null | undefined> = {
    home: game.data?.home.registration_id,
    away: game.data?.away.registration_id,
  }
  const roster = (side: Side) => ({
    queryKey: [...key, "roster", side],
    queryFn: () =>
      cached(
        `${gameId}:roster:${side}`,
        async () =>
          (
            await RosterService.readRoster({
              path: {
                org_slug: orgSlug,
                tournament_id: tournamentId,
                registration_id: sides[side] as string,
              },
              query: { include_inactive: false },
              throwOnError: true,
            })
          ).data,
      ),
    enabled: Boolean(sides[side]),
  })
  const homeRoster = useQuery(roster("home"))
  const awayRoster = useQuery(roster("away"))
  const players: Record<Side, RosterEntryPublic[]> = {
    home: (homeRoster.data?.data ?? []).filter((e) => e.role === "player"),
    away: (awayRoster.data?.data ?? []).filter((e) => e.role === "player"),
  }
  const byId = new Map([...players.home, ...players.away].map((p) => [p.id, p]))
  const name = (id: string) => {
    const p = byId.get(id)
    return p ? `${p.jersey_number ?? "–"} ${p.last_name}` : "?"
  }

  const mine = lease.data?.lease?.device_id === device ? lease.data.lease : null

  // --- Cola de salida (E8.2) ---------------------------------------------------------
  const [queue, setQueue] = useState<Queued[]>([])
  const [online, setOnline] = useState(true)
  const reloadQueue = useCallback(
    async () => setQueue(await pendingFor(gameId)),
    [gameId],
  )
  const refresh = () => queryClient.invalidateQueries({ queryKey: key })
  // biome-ignore lint/correctness/useExhaustiveDependencies: el partido no cambia
  const sync = useCallback(async () => {
    try {
      const sent = await flush(gameId, async (bodies) => {
        const { data } = await GamesService.createGamePlaysBatch({
          path,
          body: { plays: bodies },
          throwOnError: true,
        })
        return data.results
      })
      setOnline(true)
      if (sent > 0) await queryClient.invalidateQueries({ queryKey: key })
    } catch {
      setOnline(false)
    }
    await reloadQueue()
  }, [gameId, reloadQueue])
  useEffect(() => {
    reloadQueue()
    const timer = setInterval(sync, SYNC_MS)
    window.addEventListener("online", sync)
    return () => {
      clearInterval(timer)
      window.removeEventListener("online", sync)
    }
  }, [sync, reloadQueue])
  const waiting = queue.filter((q) => !q.rejected)
  const rejected = queue.filter((q) => q.rejected)

  // Lo del servidor más lo que todavía está en la cola, en orden de carga.
  const merged = useMemo(() => {
    const local = waiting.map((q) => asPlay(q.body))
    const voided = new Set(
      local.filter((p) => p.kind === "void").map((p) => p.corrects_play_id),
    )
    const known = new Set((plays.data?.data ?? []).map((p) => p.id))
    return [
      ...(plays.data?.data ?? []),
      ...local.filter((p) => !known.has(p.id)),
    ].map((p) => (voided.has(p.id) ? { ...p, effective: false } : p))
  }, [plays.data, waiting])
  const state: MesaState = mesaState(merged)
  const score = { home: 0, away: 0 }
  for (const p of merged) {
    if (!p.effective || !p.side || !p.made) continue
    if (p.kind === "shot") score[p.side as Side] += p.points ?? 0
    if (p.kind === "free_throw") score[p.side as Side] += 1
  }

  // --- Reloj del dispositivo (E8.4) --------------------------------------------------
  const [deviceClock, setDeviceClock] = useState<DeviceClock>({
    game: gameId,
    period: 1,
    remainingMs: PERIOD_MS,
    running: false,
    at: Date.now(),
  })
  const [now, setNow] = useState(Date.now())
  useEffect(() => {
    readClock(gameId).then((saved) => saved && setDeviceClock(saved))
  }, [gameId])
  useEffect(() => {
    const timer = setInterval(() => setNow(Date.now()), 200)
    return () => clearInterval(timer)
  }, [])
  const clockMs = clockNow(deviceClock, now)
  const running = deviceClock.running && clockMs > 0
  const setClock = (remainingMs: number, run: boolean) => {
    const next = {
      game: gameId,
      period: state.period,
      remainingMs,
      running: run,
      at: Date.now(),
    }
    setDeviceClock(next)
    saveClock(next)
    // El servidor se entera si hay red; si no, el reloj sigue en el dispositivo.
    if (mine)
      GamesService.setGameClock({
        path,
        body: {
          device_id: device,
          lease_epoch: mine.epoch,
          period: state.period,
          remaining_ms: remainingMs,
          running: run,
        },
      }).catch(() => {})
  }
  const setClockMs = (ms: number) => setClock(ms, false)
  const setRunning = (run: boolean) => setClock(clockMs, run)
  const clock = { mutate: (run: boolean) => setClock(clockMs, run) }

  const take = async () => {
    try {
      await GamesService.acquireGameLease({
        path,
        body: { device_id: device },
      })
    } catch (error) {
      handleError.call(showErrorToast, error as never)
    }
    refresh()
  }
  // La mesa renueva la carga mientras está abierta.
  // biome-ignore lint/correctness/useExhaustiveDependencies: solo cuando cambia la carga
  useEffect(() => {
    if (!mine) return
    const timer = setInterval(() => take(), 4 * 60 * 1000)
    return () => clearInterval(timer)
  }, [mine?.epoch])

  const enqueueAll = async (bodies: PlayCreate[]) => {
    for (const body of bodies) await enqueue(gameId, body)
    await reloadQueue()
    sync()
    return bodies.map(asPlay)
  }
  const send = {
    isPending: false,
    mutate: (bodies: PlayCreate[]) => {
      enqueueAll(bodies)
    },
    mutateAsync: enqueueAll,
  }

  const base = (
    kind: PlayCreate["kind"],
    extra: Partial<PlayCreate> = {},
  ): PlayCreate => ({
    id: uuidv7(),
    kind,
    period: state.period,
    clock_ms: clockMs,
    device_id: device,
    lease_epoch: mine?.epoch,
    ...extra,
  })
  const play = async (
    kind: PlayCreate["kind"],
    extra: Partial<PlayCreate> = {},
  ) => (await send.mutateAsync([base(kind, extra)]))[0]

  const [pending, setPending] = useState<Pending>(null)
  const [picking, setPicking] = useState<Record<Side, string[]>>({
    home: [],
    away: [],
  })

  const shoot = async (
    side: Side,
    player: string,
    points: 2 | 3,
    made: boolean,
  ) => {
    const saved = await play("shot", {
      side,
      roster_entry_id: player,
      points,
      made,
    })
    setPending(
      made
        ? { kind: "assist", shot: saved, side }
        : { kind: "rebound", missed: saved },
    )
  }
  const freeThrow = async (side: Side, player: string, made: boolean) => {
    const foul = state.lastRivalFoul[side]
    if (!foul) {
      showErrorToast("Cargá primero la falta del rival que da los libres")
      return
    }
    const n = (state.freeThrowsOf[foul.id] ?? 0) + 1
    const saved = await play("free_throw", {
      side,
      roster_entry_id: player,
      made,
      free_throw_number: Math.min(n, 3),
      free_throw_of: Math.min(Math.max(2, n), 3),
      linked_play_id: foul.id,
    })
    if (!made) setPending({ kind: "rebound", missed: saved })
  }
  const steal = async (side: Side, player: string) => {
    const turnover = base("turnover", { side: other(side) })
    await send.mutateAsync([
      turnover,
      base("steal", {
        side,
        roster_entry_id: player,
        linked_play_id: turnover.id,
      }),
    ])
  }
  const block = async (side: Side, player: string) => {
    const missed = state.lastMissedShot[other(side)]
    if (missed?.kind !== "shot") {
      showErrorToast("La tapa va a un tiro errado del rival: cargalo primero")
      return
    }
    await play("block", {
      side,
      roster_entry_id: player,
      linked_play_id: missed.id,
    })
  }

  if (!game.data || !plays.data) {
    return <p className="p-6 text-muted-foreground">Cargando el partido…</p>
  }
  const label = (side: Side) =>
    side === "home" ? game.data.home.label : game.data.away.label
  const recent = [...merged].reverse().slice(0, 8)
  const needStarters = (side: Side) => state.onCourt[side].length === 0

  return (
    <div className="flex min-h-dvh flex-col gap-3 p-3 select-none">
      <header className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-2">
          <ExitMesa
            orgSlug={orgSlug}
            tournamentId={tournamentId}
            waiting={waiting.length}
          />
          <section
            aria-label="Marcador"
            className="flex items-baseline gap-4 text-2xl font-bold tabular"
          >
            <span>
              {label("home")} {score.home}
            </span>
            <span className="text-muted-foreground">·</span>
            <span>
              {score.away} {label("away")}
            </span>
          </section>
        </div>
        <div className="flex items-center gap-2">
          <span
            role="timer"
            aria-label="Reloj"
            className="font-mono text-3xl tabular"
          >
            {formatClock(clockMs)}
          </span>
          <span className="text-sm text-muted-foreground">
            Período {state.period}
          </span>
          {mine ? (
            <Button
              size="lg"
              variant={running ? "destructive" : "default"}
              onClick={() => clock.mutate(!running)}
            >
              {running ? "Frenar" : "Arrancar"}
            </Button>
          ) : (
            <Button size="lg" onClick={() => take()}>
              Tomar la carga
            </Button>
          )}
        </div>
      </header>
      {lease.data?.lease && !mine && (
        <p role="status" className="text-sm text-warning">
          La carga la tiene otro dispositivo (
          {lease.data.lease.holder_name ?? "sin nombre"}).
        </p>
      )}
      <p
        role="status"
        aria-label="Sincronización"
        className="text-sm text-muted-foreground"
      >
        {online ? "Con conexión" : "Sin conexión"}
        {waiting.length > 0
          ? ` · ${waiting.length} jugadas sin sincronizar`
          : " · todo sincronizado"}
      </p>
      {rejected.length > 0 && (
        <section
          aria-label="Jugadas que no entraron"
          className="rounded-lg border border-destructive p-3 text-sm"
        >
          <h2 className="mb-1 font-semibold">No entraron (revisalas)</h2>
          <ul className="flex flex-col gap-1">
            {rejected.map((q) => (
              <li
                key={q.local}
                className="flex items-center justify-between gap-2"
              >
                <span>
                  {formatClock(q.body.clock_ms)} · {q.body.kind}: {q.rejected}
                </span>
                <Button
                  size="sm"
                  variant="ghost"
                  onClick={async () => {
                    if (q.local !== undefined) await discard(q.local)
                    reloadQueue()
                  }}
                >
                  Descartar
                </Button>
              </li>
            ))}
          </ul>
        </section>
      )}
      {mine && (
        <div className="flex flex-wrap gap-2">
          {!state.started ? (
            <Button
              variant="outline"
              onClick={() => {
                const period =
                  state.period +
                  (merged.some(
                    (p) => p.kind === "period_end" && p.period === state.period,
                  )
                    ? 1
                    : 0)
                setClockMs(period <= 4 ? PERIOD_MS : PERIOD_MS / 2)
                send.mutate([
                  {
                    ...base("period_start"),
                    period,
                    clock_ms: period <= 4 ? PERIOD_MS : PERIOD_MS / 2,
                  },
                ])
              }}
            >
              Empezar período
            </Button>
          ) : (
            <Button
              variant="outline"
              onClick={() => {
                setRunning(false)
                play("period_end", { clock_ms: 0 })
                setClockMs(0)
              }}
            >
              Terminar período
            </Button>
          )}
        </div>
      )}

      {pending && (
        <section
          aria-label="Jugada vinculada"
          className="rounded-lg border bg-card p-3"
        >
          {pending.kind === "assist" && (
            <>
              <h2 className="mb-2 font-semibold">¿Asistencia?</h2>
              <div className="flex flex-wrap gap-2">
                {state.onCourt[pending.side]
                  .filter((id) => id !== pending.shot.roster_entry_id)
                  .map((id) => (
                    <Button
                      key={id}
                      size="lg"
                      variant="outline"
                      onClick={async () => {
                        await play("assist", {
                          side: pending.side,
                          roster_entry_id: id,
                          linked_play_id: pending.shot.id,
                        })
                        setPending(null)
                      }}
                    >
                      {name(id)}
                    </Button>
                  ))}
                <Button
                  size="lg"
                  variant="ghost"
                  onClick={() => setPending(null)}
                >
                  Sin asistencia
                </Button>
              </div>
            </>
          )}
          {pending.kind === "rebound" && (
            <>
              <h2 className="mb-2 font-semibold">¿Rebote?</h2>
              <div className="flex flex-wrap gap-2">
                {(["home", "away"] as Side[]).flatMap((side) =>
                  state.onCourt[side].map((id) => (
                    <Button
                      key={id}
                      size="lg"
                      variant="outline"
                      onClick={async () => {
                        await play("rebound", {
                          side,
                          roster_entry_id: id,
                          rebound:
                            side === pending.missed.side
                              ? "offensive"
                              : "defensive",
                          linked_play_id: pending.missed.id,
                        })
                        setPending(null)
                      }}
                    >
                      {name(id)}
                    </Button>
                  )),
                )}
                <Button
                  size="lg"
                  variant="ghost"
                  onClick={() => setPending(null)}
                >
                  Sin rebote
                </Button>
              </div>
            </>
          )}
          {pending.kind === "sub" && (
            <>
              <h2 className="mb-2 font-semibold">
                ¿Quién entra por {name(pending.out)}?
              </h2>
              <div className="flex flex-wrap gap-2">
                {players[pending.side]
                  .filter((p) => !state.onCourt[pending.side].includes(p.id))
                  .map((p) => (
                    <Button
                      key={p.id}
                      size="lg"
                      variant="outline"
                      onClick={async () => {
                        await play("substitution", {
                          side: pending.side,
                          roster_entry_id: pending.out,
                          player_in_id: p.id,
                        })
                        setPending(null)
                      }}
                    >
                      {name(p.id)}
                    </Button>
                  ))}
                <Button
                  size="lg"
                  variant="ghost"
                  onClick={() => setPending(null)}
                >
                  Cancelar
                </Button>
              </div>
            </>
          )}
        </section>
      )}

      <div className="grid flex-1 gap-3 md:grid-cols-2">
        {(["home", "away"] as Side[]).map((side) => (
          <section
            key={side}
            aria-label={label(side)}
            className="flex flex-col gap-2 rounded-lg border p-3"
          >
            <div className="flex items-center justify-between">
              <h2 className="text-lg font-semibold">{label(side)}</h2>
              <span className="text-sm text-muted-foreground">
                Faltas {state.teamFouls[side]} · Tiempos {state.timeouts[side]}
              </span>
            </div>
            {needStarters(side) ? (
              <div className="flex flex-col gap-2">
                <p className="text-sm">
                  Elegí los cinco titulares ({picking[side].length} de 5)
                </p>
                <div className="flex flex-wrap gap-2">
                  {players[side].map((p) => {
                    const on = picking[side].includes(p.id)
                    return (
                      <Button
                        key={p.id}
                        variant={on ? "default" : "outline"}
                        aria-pressed={on}
                        onClick={() =>
                          setPicking((cur) => ({
                            ...cur,
                            [side]: on
                              ? cur[side].filter((x) => x !== p.id)
                              : [...cur[side], p.id].slice(0, 5),
                          }))
                        }
                      >
                        {name(p.id)}
                      </Button>
                    )
                  })}
                </div>
                <Button
                  disabled={!mine || picking[side].length !== 5}
                  onClick={() =>
                    play("starters", { side, starters: picking[side] })
                  }
                >
                  Cargar titulares
                </Button>
              </div>
            ) : (
              <ul className="flex flex-col gap-2">
                {state.onCourt[side].map((id) => (
                  <li
                    key={id}
                    aria-label={name(id)}
                    className="flex flex-wrap items-center gap-1.5"
                  >
                    <span
                      className={cn(
                        "w-28 truncate font-medium",
                        (state.fouls[id] ?? 0) >= 5 && "text-destructive",
                      )}
                    >
                      {name(id)}{" "}
                      <span className="text-xs text-muted-foreground">
                        F{state.fouls[id] ?? 0}
                      </span>
                    </span>
                    {[
                      ["2 ✓", () => shoot(side, id, 2, true)],
                      ["2 ✗", () => shoot(side, id, 2, false)],
                      ["3 ✓", () => shoot(side, id, 3, true)],
                      ["3 ✗", () => shoot(side, id, 3, false)],
                      ["TL ✓", () => freeThrow(side, id, true)],
                      ["TL ✗", () => freeThrow(side, id, false)],
                      [
                        "Falta",
                        () =>
                          play("foul", {
                            side,
                            roster_entry_id: id,
                            foul: "personal",
                            foul_on: "player",
                          }),
                      ],
                      [
                        "Pérdida",
                        () => play("turnover", { side, roster_entry_id: id }),
                      ],
                      ["Robo", () => steal(side, id)],
                      ["Tapa", () => block(side, id)],
                      [
                        "Cambio",
                        () => setPending({ kind: "sub", side, out: id }),
                      ],
                    ].map(([text, action]) => (
                      <Button
                        key={text as string}
                        size="sm"
                        variant="secondary"
                        disabled={!mine || send.isPending}
                        aria-label={`${text} ${name(id)}`}
                        onClick={action as () => void}
                      >
                        {text as string}
                      </Button>
                    ))}
                  </li>
                ))}
              </ul>
            )}
            <Button
              variant="outline"
              disabled={!mine}
              onClick={() => {
                setRunning(false)
                play("timeout", { side })
              }}
            >
              Tiempo muerto
            </Button>
          </section>
        ))}
      </div>

      <section aria-label="Últimas jugadas" className="rounded-lg border p-3">
        <h2 className="mb-2 font-semibold">Últimas jugadas</h2>
        <ol className="flex flex-col gap-1 text-sm">
          {recent.map((p) => (
            <li
              key={p.id}
              className={cn(
                "flex items-center justify-between gap-2",
                !p.effective && "line-through opacity-60",
              )}
            >
              <span>
                {formatClock(p.clock_ms)} · {p.kind}
                {p.roster_entry_id ? ` · ${name(p.roster_entry_id)}` : ""}
                {p.stale_lease ? " · para revisar" : ""}
                {p.conflict ? " · conflicto" : ""}
              </span>
              {p.effective && p.kind !== "void" && mine && (
                <Button
                  size="sm"
                  variant="ghost"
                  onClick={() => play("void", { corrects_play_id: p.id })}
                >
                  Anular
                </Button>
              )}
            </li>
          ))}
        </ol>
      </section>
    </div>
  )
}

/** Vuelve al fixture del torneo. Si quedan jugadas en la cola, avisa antes: no se
 * pierden (quedan en el dispositivo), pero solo se suben con la mesa abierta. */
function ExitMesa({
  orgSlug,
  tournamentId,
  waiting,
}: {
  orgSlug: string
  tournamentId: string
  waiting: number
}) {
  const [confirm, setConfirm] = useState(false)
  const link = (text: string) => (
    <Link
      to="/$orgSlug/admin/torneos/$tournamentId/fixture"
      params={{ orgSlug, tournamentId }}
    >
      <ArrowLeft aria-hidden />
      {text}
    </Link>
  )
  return (
    <>
      <Button
        asChild
        variant="ghost"
        size="lg"
        className="-ml-2 px-3"
        onClickCapture={(event) => {
          if (waiting === 0) return
          event.preventDefault()
          setConfirm(true)
        }}
      >
        {link("Salir")}
      </Button>
      <Dialog open={confirm} onOpenChange={setConfirm}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>
              {waiting === 1
                ? "Queda 1 jugada sin subir"
                : `Quedan ${waiting} jugadas sin subir`}
            </DialogTitle>
            <DialogDescription>
              Quedan guardadas en este dispositivo y se suben la próxima vez que
              abras la mesa con conexión. Si salís ahora, la tribuna no las ve
              hasta entonces.
            </DialogDescription>
          </DialogHeader>
          <DialogFooter>
            <DialogClose asChild>
              <Button variant="outline">Quedarme en la mesa</Button>
            </DialogClose>
            <Button asChild variant="destructive">
              {link("Salir igual")}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </>
  )
}

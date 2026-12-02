import Dexie, { type EntityTable } from "dexie"

import type { PlayBatchResult, PlayCreate } from "@/client"

/** La cola de salida de la mesa (E8.2, ADR 0009): las jugadas cargadas que el servidor
 * todavía no confirmó, en IndexedDB, en orden de carga y sin vencimiento. No usa
 * Background Sync (no existe en Safari/iPad): la mesa la manda mientras está abierta. */
export interface Pending {
  local?: number
  game: string
  body: PlayCreate
  createdAt: number
  // Si el servidor no la aceptó: queda para que la revise el planillero.
  rejected?: string
}

/** El reloj de juego del dispositivo (E8.4): sigue andando sin red y al reabrir. */
export interface DeviceClock {
  game: string
  period: number
  remainingMs: number
  running: boolean
  // Date.now() cuando se guardó `remainingMs`.
  at: number
}

export const db = new Dexie("basyss-mesa") as Dexie & {
  outbox: EntityTable<Pending, "local">
  clocks: EntityTable<DeviceClock, "game">
}
db.version(1).stores({
  outbox: "++local, game, [game+local]",
  clocks: "game",
})

export const enqueue = (game: string, body: PlayCreate) =>
  db.outbox.add({ game, body, createdAt: Date.now() })

export const pendingFor = (game: string) =>
  db.outbox.where("game").equals(game).sortBy("local")

/** Manda lo pendiente en un lote. Lo que el servidor aceptó o ya tenía sale de la cola;
 * lo rechazado queda marcado; si no hay red, queda todo como estaba. */
export async function flush(
  game: string,
  send: (plays: PlayCreate[]) => Promise<PlayBatchResult[]>,
): Promise<number> {
  const pending = (await pendingFor(game)).filter((p) => !p.rejected)
  if (pending.length === 0) return 0
  const results = await send(pending.map((p) => p.body))
  const byId = new Map(results.map((r) => [r.id, r]))
  await db.transaction("rw", db.outbox, async () => {
    for (const p of pending) {
      const result = byId.get(p.body.id)
      if (!result || p.local === undefined) continue
      if (result.status === "rejected") {
        await db.outbox.update(p.local, {
          rejected: result.detail ?? "No entró",
        })
      } else {
        await db.outbox.delete(p.local)
      }
    }
  })
  return pending.length
}

export const discard = (local: number) => db.outbox.delete(local)

export function clockNow(clock: DeviceClock, now = Date.now()): number {
  return clock.running
    ? Math.max(0, clock.remainingMs - (now - clock.at))
    : clock.remainingMs
}

export const saveClock = (clock: DeviceClock) => db.clocks.put(clock)
export const readClock = (game: string) => db.clocks.get(game)

import type { GamePublic } from "@/client"

/**
 * La programación de los partidos va en la hora de Argentina (UTC−3, sin horario de
 * verano), sea cual sea la zona del navegador: el backend la guarda en UTC.
 */
export const ARGENTINA_TZ = "America/Argentina/Buenos_Aires"
const ARGENTINA_OFFSET = "-03:00"

const partsFormat = new Intl.DateTimeFormat("en-CA", {
  timeZone: ARGENTINA_TZ,
  year: "numeric",
  month: "2-digit",
  day: "2-digit",
  hour: "2-digit",
  minute: "2-digit",
  hourCycle: "h23",
})

/** Día ("2026-03-07") y hora ("19:00") de un instante, en la hora de Argentina. */
export const localParts = (iso: string) => {
  const parts = Object.fromEntries(
    partsFormat.formatToParts(new Date(iso)).map((p) => [p.type, p.value]),
  )
  return {
    day: `${parts.year}-${parts.month}-${parts.day}`,
    time: `${parts.hour}:${parts.minute}`,
  }
}

/** Lo que el backend entiende como hora de Argentina: "2026-03-07T19:00:00-03:00". */
export const toApiDateTime = (day: string, time: string) =>
  `${day}T${time}:00${ARGENTINA_OFFSET}`

const dayDate = (day: string) => {
  const [year, month, date] = day.split("-").map(Number)
  // Al mediodía UTC, para que ninguna zona lo corra de día.
  return new Date(Date.UTC(year, month - 1, date, 12))
}

const longDay = new Intl.DateTimeFormat("es-AR", {
  timeZone: "UTC",
  weekday: "long",
  day: "numeric",
  month: "long",
  year: "numeric",
})
const shortWeekday = new Intl.DateTimeFormat("es-AR", {
  timeZone: "UTC",
  weekday: "short",
})

const capitalize = (text: string) =>
  text.charAt(0).toUpperCase() + text.slice(1)

/** "Sábado, 7 de marzo de 2026". */
export const formatLongDay = (day: string) =>
  capitalize(longDay.format(dayDate(day)))

/** "Sáb 7/3". */
export const formatShortDay = (day: string) => {
  const [, month, date] = day.split("-").map(Number)
  const weekday = shortWeekday.format(dayDate(day)).replace(".", "")
  return `${capitalize(weekday)} ${date}/${month}`
}

/** "Sáb 7/3 · 19:00", o null si no tiene día. */
export const formatGameDate = (iso: string | null) => {
  if (!iso) return null
  const { day, time } = localParts(iso)
  return `${formatShortDay(day)} · ${time}`
}

/** Los horarios escalonados de un atajo, en minutos desde la medianoche. */
export const staggeredTimes = (
  start: string,
  interval: number,
  count: number,
) => {
  const [hour, minute] = start.split(":").map(Number)
  return Array.from({ length: count }, (_, index) => {
    const total = hour * 60 + minute + interval * index
    const wrapped = ((total % 1440) + 1440) % 1440
    const h = String(Math.floor(wrapped / 60)).padStart(2, "0")
    const m = String(wrapped % 60).padStart(2, "0")
    return `${h}:${m}`
  })
}

/** Un partido con algo programado (día, sede, árbitros o planillero). */
export const isScheduled = (game: GamePublic) =>
  game.scheduled_at != null ||
  game.venue_id != null ||
  game.scorekeeper_user_id != null ||
  game.referee_ids.length > 0

/** Los partidos agrupados por día (en la hora de Argentina), en el orden en que vienen. */
export const groupByDay = <T extends Pick<GamePublic, "scheduled_at">>(
  games: T[],
) => {
  const days = new Map<string, T[]>()
  const unscheduled: T[] = []
  for (const game of games) {
    if (!game.scheduled_at) {
      unscheduled.push(game)
      continue
    }
    const { day } = localParts(game.scheduled_at)
    const list = days.get(day) ?? []
    list.push(game)
    days.set(day, list)
  }
  return { days: [...days.entries()], unscheduled }
}

const plural = (count: number, one: string, many: string) =>
  `${count} ${count === 1 ? one : many}`

export const gamesCount = (count: number) =>
  plural(count, "partido", "partidos")

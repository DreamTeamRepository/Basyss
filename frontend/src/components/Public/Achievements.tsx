import { Link } from "@tanstack/react-router"
import { useId, useState } from "react"

import type { PublicAchievement } from "@/client"
import {
  AchievementPlacaButton,
  type AchievementPlacaText,
} from "@/components/Placas/AchievementPlaca"
import type { SeasonAchievementText } from "@/components/Placas/SeasonSummaryPlaca"
import { Button } from "@/components/ui/button"
import { byImportance } from "@/lib/achievements"
import { cn } from "@/lib/utils"

/** Logros (E12.1): las tarjetas de la página del jugador y las líneas de la página del
 * partido. Cada tipo nuevo (E12.2 en adelante) suma su caso en `ACHIEVEMENT_KINDS`. */

/** Cómo se dice cada estadística después del número ("31 puntos"). */
const STAT_UNITS: Record<string, string> = {
  points: "puntos",
  rebounds: "rebotes",
  assists: "asistencias",
  steals: "robos",
  blocks: "tapas",
  efficiency: "de valoración",
}

const STAT_NAMES: Record<string, string> = {
  points: "puntos",
  rebounds: "rebotes",
  assists: "asistencias",
  efficiency: "valoración",
}

const statValue = (a: PublicAchievement, stat: string) =>
  (a.line as unknown as Record<string, number>)[stat] ?? 0

/** "puntos, rebotes y asistencias". */
const joinList = (parts: string[]) =>
  parts.length > 1
    ? `${parts.slice(0, -1).join(", ")} y ${parts[parts.length - 1]}`
    : (parts[0] ?? "")

/** "12 puntos y 10 rebotes": las estadísticas del doble-doble o triple-doble. */
const doublesText = (a: PublicAchievement) =>
  joinList(
    (a.stats ?? []).map(
      (stat) => `${statValue(a, stat)} ${STAT_UNITS[stat] ?? stat}`,
    ),
  )

/** "12 votos": los del MVP del público (E12.6). */
const votesText = (count: number) =>
  `${count} ${count === 1 ? "voto" : "votos"}`

const recordText = (a: PublicAchievement) =>
  `${a.value} ${STAT_UNITS[a.stat ?? ""] ?? ""}`.trim()

/** "1.000": los números de los hitos, con el punto de los miles. */
const thousands = (n: number) => n.toLocaleString("es-AR")

/** Hito de puntos (E12.2): "112 en total · 18 en el partido". */
const milestoneDetail = (a: PublicAchievement) =>
  `${thousands((a.previous ?? 0) + a.line.points)} en total · ${a.line.points} en el partido`

/** Racha (E12.2): "4 partidos seguidos con 10 puntos o más". */
const streakText = (a: PublicAchievement) =>
  `${a.value} partidos seguidos con 10 puntos o más`

/** Premios (E12.3): `value` es cuántas veces lleva. "MVP del partido" la primera vez,
 * "3 veces MVP del partido" después. */
const awardTitle = (a: PublicAchievement, award: string) =>
  (a.value ?? 1) > 1 ? `${a.value} veces ${award}` : award

/** La línea del partido: "MVP del partido: Lucas Ferreyra (por 3.ª vez)". */
const awardLine = (a: PublicAchievement, award: string) =>
  `${award}: ${a.name}${(a.value ?? 1) > 1 ? ` (por ${a.value}.ª vez)` : ""}`

const efficiencyText = (a: PublicAchievement) =>
  `${a.line.efficiency} de valoración`

interface KindText {
  /** Lo que va en el cuadrado de la tarjeta (el número o la sigla). */
  badge: (a: PublicAchievement) => string
  /** El título de la tarjeta. */
  title: (a: PublicAchievement) => string
  /** La línea de la página del partido: "Récord personal de Lucas Ferreyra: 31 puntos". */
  line: (a: PublicAchievement) => string
  /** El detalle de la tarjeta. */
  detail: (a: PublicAchievement) => string
  /** El color del cuadrado (tokens de DESIGN.md, siempre con su texto). */
  tone: string
  /** Qué es, en la placa del logro (E12.4), si no es el título de la tarjeta. El
   * protagonista de la placa sale solo: las estadísticas del logro, su número o la
   * sigla del cuadrado (`achievementHero`). */
  placaTitle?: (a: PublicAchievement) => string
  /** El rótulo del número en la placa, si no es el de su estadística. */
  placaHeroLabel?: string
  /** La línea de abajo de la placa, si no es el récord anterior (`null`, ninguna). */
  placaFootnote?: (a: PublicAchievement) => string | null
}

const ACHIEVEMENT_KINDS: Record<PublicAchievement["kind"], KindText> = {
  personal_record: {
    badge: (a) => String(a.value ?? ""),
    title: (a) => `Récord personal de ${STAT_NAMES[a.stat ?? ""] ?? a.stat}`,
    line: (a) => `Récord personal de ${a.name}: ${recordText(a)}`,
    detail: (a) =>
      a.previous !== null && a.previous !== undefined
        ? `${recordText(a)} · antes, ${a.previous}`
        : recordText(a),
    tone: "bg-primary text-primary-foreground",
    // El número ya dice de qué es ("31 PUNTOS").
    placaTitle: () => "Récord personal",
  },
  first_double_double: {
    badge: () => "DD",
    title: () => "Primer doble-doble",
    line: (a) => `Primer doble-doble de ${a.name}: ${doublesText(a)}`,
    detail: doublesText,
    tone: "bg-ink text-ink-foreground",
  },
  first_triple_double: {
    badge: () => "TD",
    title: () => "Primer triple-doble",
    line: (a) => `Primer triple-doble de ${a.name}: ${doublesText(a)}`,
    detail: doublesText,
    tone: "bg-ink text-ink-foreground",
  },
  points_milestone: {
    badge: (a) => thousands(a.value ?? 0),
    title: (a) => `${thousands(a.value ?? 0)} puntos en Basyss`,
    line: (a) =>
      `${a.name} llegó a ${thousands(a.value ?? 0)} puntos en Basyss`,
    detail: milestoneDetail,
    tone: "bg-ink text-flare",
    // "HITO DE CARRERA · 100 PUNTOS EN BASYSS".
    placaTitle: () => "Hito de carrera",
    placaHeroLabel: "Puntos en Basyss",
    placaFootnote: milestoneDetail,
  },
  scoring_streak: {
    badge: (a) => String(a.value ?? ""),
    // En la página del jugador solo van la racha vigente y la mejor.
    title: (a) => (a.current ? "Racha vigente" : "Mejor racha"),
    line: (a) => `Racha de ${a.name}: ${streakText(a)}`,
    detail: (a) =>
      a.current && a.best ? `${streakText(a)} · su mejor racha` : streakText(a),
    tone: "bg-ink text-ink-foreground",
    // "RACHA · 4 PARTIDOS SEGUIDOS CON 10+ PUNTOS" (la versión larga no entra en la
    // historia).
    placaTitle: () => "Racha",
    placaHeroLabel: "Partidos seguidos con 10+ puntos",
    placaFootnote: (a) => (a.current ? "Sigue vigente" : null),
  },
  game_mvp: {
    badge: () => "MVP",
    title: (a) => awardTitle(a, "MVP del partido"),
    line: (a) => awardLine(a, "MVP del partido"),
    detail: efficiencyText,
    tone: "bg-primary text-primary-foreground",
  },
  round_mvp: {
    badge: () => "MVP",
    title: (a) => awardTitle(a, "MVP de la fecha"),
    line: (a) => awardLine(a, "MVP de la fecha"),
    detail: efficiencyText,
    tone: "bg-ink text-ink-foreground",
  },
  round_ideal_team: {
    badge: () => "EI",
    title: (a) => awardTitle(a, "Equipo ideal de la fecha"),
    line: (a) => awardLine(a, "Equipo ideal de la fecha"),
    detail: efficiencyText,
    tone: "bg-ink text-ink-foreground",
  },
  public_mvp: {
    badge: () => "MVP",
    title: () => "MVP del público",
    line: (a) => `MVP del público: ${a.name}, con ${votesText(a.value ?? 0)}`,
    detail: (a) => votesText(a.value ?? 0),
    tone: "bg-primary text-primary-foreground",
  },
}

/** De estos, la tarjeta del jugador muestra solo el vigente: el récord que sigue en pie
 * y la última vez de cada premio (con cuántas van). */
const ONLY_CURRENT = new Set<PublicAchievement["kind"]>([
  "personal_record",
  "game_mvp",
  "round_mvp",
  "round_ideal_team",
])

export const achievementLine = (a: PublicAchievement) =>
  ACHIEVEMENT_KINDS[a.kind].line(a)

/** Los textos de la placa del logro, desde su tipo. */
const placaText = (a: PublicAchievement): AchievementPlacaText => {
  const kind = ACHIEVEMENT_KINDS[a.kind]
  return {
    title: (kind.placaTitle ?? kind.title)(a),
    badge: kind.badge(a),
    line: kind.line(a),
    heroLabel: kind.placaHeroLabel,
    footnote: kind.placaFootnote?.(a),
  }
}

/** Dónde pasó: "Fecha 3 · vs. Tiro Federal · Apertura 2026" (y la organización si no
 * es la de la página). */
const whereText = (a: PublicAchievement, orgSlug: string) =>
  [
    a.round_name,
    a.opponent_name ? `vs. ${a.opponent_name}` : null,
    a.tournament_name,
    a.organization_slug !== orgSlug ? a.organization_name : null,
  ]
    .filter(Boolean)
    .join(" · ")

/** La sección "Logros" de la página del jugador: una tarjeta por logro, del más nuevo
 * al más viejo. De cada récord personal y de cada premio, solo el vigente; de las
 * rachas, la vigente y la mejor. */
export function AchievementCards({
  achievements,
  orgSlug,
}: {
  achievements: PublicAchievement[]
  orgSlug: string
}) {
  const shown = achievements.filter((a) =>
    a.kind === "scoring_streak"
      ? a.current || a.best
      : !ONLY_CURRENT.has(a.kind) || a.current,
  )
  if (shown.length === 0) return null
  return (
    <section aria-labelledby="logros" className="flex flex-col gap-2">
      <h2 id="logros" className="font-semibold">
        Logros
      </h2>
      <ul className="flex gap-2 overflow-x-auto pb-1">
        {shown.map((a) => {
          const kind = ACHIEVEMENT_KINDS[a.kind]
          return (
            <li key={a.key} className="relative w-40 shrink-0">
              <Link
                to="/$orgSlug/torneos/$tournamentId/partidos/$gameId"
                params={{
                  orgSlug: a.organization_slug,
                  tournamentId: a.tournament_id,
                  gameId: a.game_id,
                }}
                className="flex h-full flex-col gap-1 rounded-xl border bg-card p-3 hover:bg-muted"
              >
                <span
                  aria-hidden="true"
                  className={cn(
                    "grid h-9 min-w-9 w-fit place-items-center rounded-md px-1 type-score text-base",
                    kind.tone,
                  )}
                >
                  {kind.badge(a)}
                </span>
                <strong className="mt-1 text-sm leading-tight">
                  {kind.title(a)}
                </strong>
                <span className="text-xs">{kind.detail(a)}</span>
                <span className="text-xs text-muted-foreground">
                  {whereText(a, orgSlug)}
                </span>
              </Link>
              <AchievementPlacaButton
                achievement={a}
                text={placaText(a)}
                className="absolute top-2 right-2"
              />
            </li>
          )
        })}
      </ul>
    </section>
  )
}

/** Las estadísticas con récord personal, en el orden de siempre (el de la planilla). */
const RECORD_ORDER = Object.keys(STAT_NAMES)

const byStat = (records: PublicAchievement[]) =>
  [...records].sort(
    (a, b) =>
      RECORD_ORDER.indexOf(a.stat ?? "") - RECORD_ORDER.indexOf(b.stat ?? ""),
  )

/** Un renglón de "Logros del partido": un logro, o todos los récords personales de un
 * jugador en ese partido (#263). */
interface GameRow {
  key: string
  kind: PublicAchievement["kind"]
  achievements: PublicAchievement[]
}

/** Los renglones del partido, del más importante al menos (`byImportance`): los
 * récords de cada jugador juntos, en uno. */
const gameRows = (achievements: PublicAchievement[]): GameRow[] => {
  const rows: GameRow[] = []
  const records = new Map<string, GameRow>()
  for (const a of achievements) {
    if (a.kind !== "personal_record") {
      rows.push({ key: a.key, kind: a.kind, achievements: [a] })
      continue
    }
    const row = records.get(a.person_id)
    if (row) row.achievements.push(a)
    else {
      const created: GameRow = { key: a.key, kind: a.kind, achievements: [a] }
      records.set(a.person_id, created)
      rows.push(created)
    }
  }
  return byImportance(rows).map((row) => ({
    ...row,
    achievements: byStat(row.achievements),
  }))
}

/** "Récords personales de Lucas Ferreyra: 31 puntos y 12 rebotes" (con uno solo, la
 * línea de siempre). */
const rowLine = ({ achievements: [first, ...rest] }: GameRow) =>
  rest.length === 0
    ? ACHIEVEMENT_KINDS[first.kind].line(first)
    : `Récords personales de ${first.name}: ${joinList([first, ...rest].map(recordText))}`

/** El cuadrado de varios récords juntos (el de uno solo es su número). */
const RECORDS_BADGE = "RP"

/** Cuántos renglones se ven antes de "Ver los N logros". */
const GAME_ROWS_SHOWN = 6

/** Los logros que pasaron en el partido: un renglón por logro (los récords de cada
 * jugador, juntos), del más importante al menos. Se ven los primeros seis y el resto se
 * despliega. */
export function GameAchievements({
  achievements,
  orgSlug,
  tournamentId,
}: {
  achievements: PublicAchievement[]
  orgSlug: string
  tournamentId: string
}) {
  const [expanded, setExpanded] = useState(false)
  const listId = useId()
  if (achievements.length === 0) return null
  const rows = gameRows(achievements)
  const shown = expanded ? rows : rows.slice(0, GAME_ROWS_SHOWN)
  return (
    <section
      aria-labelledby="logros-partido"
      className="flex flex-col gap-2 rounded-xl border bg-card p-4"
    >
      <h2 id="logros-partido" className="font-semibold">
        Logros del partido
      </h2>
      <ul id={listId} className="flex flex-col gap-1.5">
        {shown.map((row) => {
          const [first, ...rest] = row.achievements
          const kind = ACHIEVEMENT_KINDS[row.kind]
          return (
            <li key={row.key} className="flex items-center gap-2 text-sm">
              <span
                aria-hidden="true"
                className={cn(
                  "grid h-6 min-w-6 place-items-center rounded-sm px-1 type-score text-xs",
                  kind.tone,
                )}
              >
                {rest.length > 0 ? RECORDS_BADGE : kind.badge(first)}
              </span>
              <Link
                to="/$orgSlug/torneos/$tournamentId/jugadores/$personId"
                params={{ orgSlug, tournamentId, personId: first.person_id }}
                className="hover:underline"
              >
                {rowLine(row)}
              </Link>
              {/* Una placa por logro: en un renglón con varios récords, un botón por
                  récord (cada uno con su nombre). */}
              <span className="-my-1 ml-auto flex shrink-0">
                {row.achievements.map((a) => (
                  <AchievementPlacaButton
                    key={a.key}
                    achievement={a}
                    text={placaText(a)}
                  />
                ))}
              </span>
            </li>
          )
        })}
      </ul>
      {rows.length > GAME_ROWS_SHOWN && (
        <Button
          type="button"
          variant="ghost"
          size="sm"
          className="-ml-3 self-start"
          aria-expanded={expanded}
          aria-controls={listId}
          onClick={() => setExpanded((value) => !value)}
        >
          {expanded ? "Ver menos logros" : `Ver los ${rows.length} logros`}
        </Button>
      )}
    </section>
  )
}

/** Un logro en una línea (E12.7), para la placa de logros del resumen de temporada: el
 * cuadrado, el título y el detalle de su tarjeta. La racha va como "Racha" (en el
 * resumen es la más larga del torneo, no necesariamente la vigente ni la mejor). */
const achievementSummary = (a: PublicAchievement): SeasonAchievementText => {
  const kind = ACHIEVEMENT_KINDS[a.kind]
  return {
    key: a.key,
    kind: a.kind,
    badge: kind.badge(a),
    title: a.kind === "scoring_streak" ? "Racha" : kind.title(a),
    detail: kind.detail(a),
  }
}

/** Los logros del torneo para la placa del resumen (#263): uno por tipo. De los hitos,
 * el más alto; los récords personales, todos en uno ("Récords personales de puntos y
 * rebotes"). Los premios los suma la placa, con cuántas veces los ganó. */
export const seasonAchievementTexts = (
  achievements: PublicAchievement[],
): SeasonAchievementText[] => {
  const records = byStat(
    achievements.filter((a) => a.kind === "personal_record"),
  )
  const byKind = new Map<PublicAchievement["kind"], PublicAchievement>()
  for (const a of achievements) {
    if (a.kind === "personal_record") continue
    const kept = byKind.get(a.kind)
    if (
      !kept ||
      (a.kind === "points_milestone" && (a.value ?? 0) > (kept.value ?? 0))
    )
      byKind.set(a.kind, a)
  }
  const texts = [...byKind.values()].map(achievementSummary)
  if (records.length === 1) texts.push(achievementSummary(records[0]))
  if (records.length > 1)
    texts.push({
      key: "records",
      kind: "personal_record",
      badge: RECORDS_BADGE,
      title: `Récords personales de ${joinList(records.map((a) => STAT_NAMES[a.stat ?? ""] ?? a.stat ?? ""))}`,
      detail: records.map(recordText).join(" · "),
    })
  return texts
}

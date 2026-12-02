import type { GroupPublic, StagePublic } from "@/client"

/** El formato de un cuadro, en el nombre que ve el administrador. */
export const FORMAT_LABELS = {
  round_robin: "Todos contra todos",
  knockout: "Eliminación",
} as const satisfies Record<GroupPublic["format"], string>

/** Cada cruce de eliminación: a 1 partido o al mejor de 3, 5 o 7 (toda la llave igual). */
export const BEST_OF_OPTIONS = [1, 3, 5, 7] as const

export const bestOfLabel = (bestOf: number) =>
  bestOf === 1 ? "A 1 partido" : `Al mejor de ${bestOf}`

/**
 * Quién es local en cada partido del cruce, como lo calcula el backend (`top_side_hosts`):
 * el mejor ubicado a 1 partido y, en las series, como en la NBA.
 */
export const homeCourtHint = (bestOf: number) => {
  switch (bestOf) {
    case 3:
      return "Localía 1-1-1: el mejor ubicado es local en el 1 y el 3."
    case 5:
      return "Localía 2-2-1: el mejor ubicado es local en el 1, el 2 y el 5."
    case 7:
      return "Localía 2-2-1-1-1: el mejor ubicado es local en el 1, el 2, el 5 y el 7."
    default:
      return "El mejor ubicado juega de local."
  }
}

/** El nombre corto de la ronda en la que caben `size` equipos (potencia de 2). */
const roundName = (size: number) => {
  switch (size) {
    case 2:
      return "final"
    case 4:
      return "semis"
    case 8:
      return "cuartos"
    case 16:
      return "octavos"
    default:
      return `${size / 2}avos`
  }
}

const joinList = (items: string[]) =>
  items.length <= 1
    ? (items[0] ?? "")
    : `${items.slice(0, -1).join(", ")} y ${items[items.length - 1]}`

type GroupShape = Pick<
  GroupPublic,
  "format" | "legs" | "best_of" | "reseeding" | "third_place"
>

/**
 * El formato del cuadro en lenguaje claro: "Todos contra todos, a una rueda" o
 * "Eliminación: semis, final y tercer puesto". Las rondas salen de la cantidad de cupos,
 * como en la llave (se completa hasta la potencia de 2 siguiente).
 */
export const formatSummary = (group: GroupShape, slotCount: number) => {
  if (group.format === "round_robin") {
    return group.legs === 2
      ? "Todos contra todos, a dos ruedas"
      : "Todos contra todos, a una rueda"
  }
  const rounds: string[] = []
  if (slotCount >= 2) {
    for (
      let size = 2 ** Math.ceil(Math.log2(slotCount));
      size >= 2;
      size /= 2
    ) {
      rounds.push(roundName(size))
    }
  }
  if (group.third_place) rounds.push("tercer puesto")
  return rounds.length ? `Eliminación: ${joinList(rounds)}` : "Eliminación"
}

/** Las opciones de eliminación que no son las de siempre (serie, reacomodo). */
export const formatDetails = (group: GroupShape) => {
  if (group.format !== "knockout") return []
  const details: string[] = []
  if (group.best_of > 1) details.push(`Cruces al mejor de ${group.best_of}`)
  if (group.reseeding === "best_vs_worst") {
    details.push("En cada ronda, el mejor contra el peor")
  }
  return details
}

/**
 * Cómo se nombra un cuadro como origen de posiciones ("1° de Fase regular"): el de su
 * fase si es el único de la fase, o el suyo. Es la misma regla que el backend.
 */
export const sourceName = (stage: StagePublic, group: GroupPublic) =>
  stage.groups.length === 1 ? stage.name : group.name

/** Los cuadros de las fases anteriores a `stage`, que pueden darle posiciones. */
export const earlierGroups = (stages: StagePublic[], stage: StagePublic) =>
  stages
    .filter((other) => other.order < stage.order)
    .flatMap((other) =>
      other.groups.map((group) => ({
        group,
        stage: other,
        name: sourceName(other, group),
      })),
    )

/** Las posiciones de un cuadro que ya alimentan algún cupo, en todo el torneo. */
export const usedPositions = (stages: StagePublic[], sourceGroupId: string) =>
  new Set(
    stages.flatMap((stage) =>
      stage.groups.flatMap((group) =>
        group.slots
          .filter((slot) => slot.source_group_id === sourceGroupId)
          .map((slot) => slot.source_position ?? 0),
      ),
    ),
  )

/** El primer rango libre de posiciones de un cuadro de origen, para proponerlo. */
export const freeRange = (
  stages: StagePublic[],
  source: GroupPublic,
): { from: number; to: number } | null => {
  const used = usedPositions(stages, source.id)
  let from = 0
  for (let position = 1; position <= source.slots.length; position++) {
    if (!used.has(position)) {
      from = position
      break
    }
  }
  if (!from) return null
  let to = from
  while (to < source.slots.length && !used.has(to + 1)) to++
  return { from, to }
}

export const slotsLabel = (count: number) =>
  count === 1 ? "1 cupo" : `${count} cupos`

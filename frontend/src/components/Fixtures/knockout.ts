import type { GroupPublic } from "@/client"

/**
 * Orden de los cupos en una llave de `size` (potencia de 2), como en el backend
 * (`bracket_order`): con 8, [1, 8, 4, 5, 2, 7, 3, 6]. El 1 y el 2 solo se cruzan en la final.
 */
export const bracketOrder = (size: number): number[] => {
  let order = [1]
  while (order.length < size) {
    const span = 2 * order.length + 1
    order = order.flatMap((top) => [top, span - top])
  }
  return order
}

/** La potencia de 2 en la que entra la llave de `n` cupos. */
export const bracketSize = (n: number) =>
  2 ** Math.ceil(Math.log2(Math.max(n, 2)))

/**
 * Los lugares de la primera ronda, de arriba hacia abajo: un cruce entre dos cupos o un
 * cupo que pasa directo (su rival sería un cupo que no existe).
 */
export const firstRoundSlots = (
  n: number,
): Array<
  { kind: "matchup"; seeds: [number, number] } | { kind: "bye"; seed: number }
> => {
  const order = bracketOrder(bracketSize(n))
  const slots: ReturnType<typeof firstRoundSlots> = []
  for (let i = 0; i < order.length; i += 2) {
    const [top, bottom] = [order[i], order[i + 1]]
    slots.push(
      bottom > n
        ? { kind: "bye", seed: top }
        : { kind: "matchup", seeds: [top, bottom] },
    )
  }
  return slots
}

const SHORT_ROUND_NAMES: Record<number, string> = {
  2: "final",
  4: "semis",
  8: "cuartos",
  16: "octavos",
}

const shortRoundName = (size: number) =>
  SHORT_ROUND_NAMES[size] ?? `${size / 2}avos`

const joinList = (items: string[]) =>
  items.length <= 1
    ? (items[0] ?? "")
    : `${items.slice(0, -1).join(", ")} y ${items[items.length - 1]}`

const capitalize = (text: string) =>
  text.charAt(0).toUpperCase() + text.slice(1)

type BracketShape = Pick<GroupPublic, "best_of" | "reseeding" | "third_place">

/**
 * Los cruces de la primera ronda por número de cupo: "1-4 y 2-3" o
 * "4-5 y 3-6 (el 1 y el 2 pasan directo)".
 */
export const firstRoundPairs = (n: number) => {
  const first = firstRoundSlots(n)
  const pairs = first.flatMap((slot) =>
    slot.kind === "matchup" ? [slot.seeds.join("-")] : [],
  )
  const byes = first
    .flatMap((slot) => (slot.kind === "bye" ? [slot.seed] : []))
    .sort((a, b) => a - b)
  let text = joinList(pairs)
  if (byes.length === 1) text += ` (el ${byes[0]} pasa directo)`
  if (byes.length > 1) {
    text += ` (${joinList(byes.map((seed) => `el ${seed}`))} pasan directo)`
  }
  return text
}

/**
 * Cómo va a quedar la llave, en una línea: "Semis 1-4 y 2-3, final y tercer puesto." o
 * "Cuartos 4-5 y 3-6 (el 1 y el 2 pasan directo), semis y final."
 */
export const bracketPreview = (group: BracketShape, n: number) => {
  if (n < 2) return ""
  const size = bracketSize(n)
  const opening = `${capitalize(shortRoundName(size))} ${firstRoundPairs(n)}`
  const rest: string[] = []
  for (let current = size / 2; current >= 2; current /= 2) {
    rest.push(shortRoundName(current))
  }
  if (group.third_place) rest.push("tercer puesto")
  const sentences = [`${joinList([opening, ...rest])}.`]
  if (group.best_of > 1) {
    sentences.push(`Cada cruce, al mejor de ${group.best_of}.`)
  }
  if (group.reseeding === "best_vs_worst" && size > 4) {
    sentences.push(
      "Después de la primera ronda, el mejor clasificado juega contra el peor.",
    )
  }
  return sentences.join(" ")
}

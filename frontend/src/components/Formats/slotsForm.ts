import { z } from "zod"

import type { SlotsCreate } from "@/client"

/** Cómo se suman cupos: equipos inscriptos, posiciones de otro cuadro, o después. */
export type SlotsMode = "teams" | "positions" | "later"

export const isWhole = (value: string) => /^\d+$/.test(value.trim())

export interface SlotsValues {
  mode: SlotsMode
  registration_ids: string[]
  source_group_id: string
  from_position: string
  to_position: string
}

export const slotsShape = {
  mode: z.enum(["teams", "positions", "later"]),
  registration_ids: z.array(z.string()),
  source_group_id: z.string(),
  from_position: z.string(),
  to_position: z.string(),
}

/** Las validaciones de los cupos que dependen del modo elegido. */
export const refineSlots = (data: SlotsValues, ctx: z.RefinementCtx) => {
  if (data.mode === "teams" && data.registration_ids.length === 0) {
    ctx.addIssue({
      code: "custom",
      path: ["registration_ids"],
      message: "Elegí al menos un equipo",
    })
  }
  if (data.mode !== "positions") return
  if (!data.source_group_id) {
    ctx.addIssue({
      code: "custom",
      path: ["source_group_id"],
      message: "Elegí el cuadro de origen",
    })
  }
  const from = data.from_position.trim()
  const to = data.to_position.trim()
  for (const [field, value] of [
    ["from_position", from],
    ["to_position", to],
  ] as const) {
    if (!isWhole(value) || Number(value) < 1) {
      ctx.addIssue({
        code: "custom",
        path: [field],
        message: "Escribí una posición, de 1 en adelante",
      })
    }
  }
  if (isWhole(from) && isWhole(to) && Number(to) < Number(from)) {
    ctx.addIssue({
      code: "custom",
      path: ["to_position"],
      message: "Tiene que ser igual o mayor que la primera",
    })
  }
}

/** El cuerpo para la API, o null si los cupos se suman después. */
export const slotsBody = (data: SlotsValues): SlotsCreate | null => {
  if (data.mode === "teams") return { registration_ids: data.registration_ids }
  if (data.mode === "positions") {
    return {
      source_group_id: data.source_group_id,
      from_position: Number(data.from_position),
      to_position: Number(data.to_position),
    }
  }
  return null
}

/** El campo de los cupos al que corresponde un error del backend, si es de uno. */
export const slotsErrorField = (
  message: string,
): keyof SlotsValues | undefined => {
  if (/no hay posición|ya es un cupo de/.test(message)) return "to_position"
  if (/fase anterior/.test(message)) return "source_group_id"
  if (/ya tiene un cupo|ya juega/.test(message)) return "registration_ids"
  return undefined
}

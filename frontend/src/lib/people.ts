import { z } from "zod"

import type {
  DocumentType,
  IdentityUpdate,
  OrgRole,
  PersonRole,
  UserPublic,
} from "@/client"

/** Los roles de una persona en la organización, en el orden en que se muestran. */
export const PERSON_ROLES = [
  "player",
  "coach",
  "delegate",
  "referee",
] as const satisfies readonly PersonRole[]

export const PERSON_ROLE_LABELS: Record<PersonRole, string> = {
  player: "Jugador",
  coach: "Entrenador",
  delegate: "Delegado",
  referee: "Árbitro",
}

export const PERSON_ROLE_PLURALS: Record<PersonRole, string> = {
  player: "Jugadores",
  coach: "Entrenadores",
  delegate: "Delegados",
  referee: "Árbitros",
}

export const isPersonRole = (value: unknown): value is PersonRole =>
  typeof value === "string" &&
  (PERSON_ROLES as readonly string[]).includes(value)

export const DOCUMENT_TYPES = [
  "dni",
  "passport",
  "other",
] as const satisfies readonly DocumentType[]

export const DOCUMENT_TYPE_LABELS: Record<DocumentType, string> = {
  dni: "DNI",
  passport: "Pasaporte",
  other: "Otro",
}

/** Gestionan personas (alta, edición, baja, consentimiento, foto y correcciones). */
export const canManagePeople = (
  roles: OrgRole[],
  user: UserPublic | null | undefined,
) =>
  roles.includes("org_admin") ||
  roles.includes("delegate") ||
  Boolean(user?.is_superuser)

/** Consultan las personas de la organización. Los jugadores no. */
export const canReadPeople = (
  roles: OrgRole[],
  user: UserPublic | null | undefined,
) => roles.some((role) => role !== "player") || Boolean(user?.is_superuser)

export const fullName = (person: { first_name: string; last_name: string }) =>
  `${person.first_name} ${person.last_name}`

/** "Pérez, Juan": para listas ordenadas por apellido. */
export const sortName = (person: { first_name: string; last_name: string }) =>
  `${person.last_name}, ${person.first_name}`

export const personInitials = (person: {
  first_name: string
  last_name: string
}) =>
  `${person.first_name.trim().charAt(0)}${person.last_name.trim().charAt(0)}`.toUpperCase()

/**
 * La dirección de la foto. En desarrollo el backend la sirve en /media, en su mismo
 * origen; en producción ya viene absoluta.
 */
export const photoSrc = (photoUrl: string | null | undefined) => {
  if (!photoUrl) return undefined
  if (/^https?:\/\//.test(photoUrl)) return photoUrl
  return `${import.meta.env.VITE_API_URL ?? ""}${photoUrl}`
}

/** Años cumplidos a hoy, a partir de una fecha "aaaa-mm-dd". */
export const ageFrom = (birthDate: string | null | undefined) => {
  if (!birthDate) return null
  const [year, month, day] = birthDate.split("-").map(Number)
  const today = new Date()
  let age = today.getFullYear() - year
  const monthNow = today.getMonth() + 1
  if (monthNow < month || (monthNow === month && today.getDate() < day)) {
    age -= 1
  }
  return age
}

/** Hoy como "aaaa-mm-dd", en la hora local. */
export const todayIso = () => {
  const today = new Date()
  const month = String(today.getMonth() + 1).padStart(2, "0")
  const day = String(today.getDate()).padStart(2, "0")
  return `${today.getFullYear()}-${month}-${day}`
}

/** El documento como lo guarda el backend: sin puntos, espacios ni guiones. */
export const normalizeDocument = (number: string) =>
  number.replace(/[\s.-]/g, "").toUpperCase()

/** "DNI 30.123.456" o "Pasaporte AB123456". */
export const formatDocument = (
  type: DocumentType | null | undefined,
  number: string | null | undefined,
) => {
  if (!type || !number) return null
  const shown =
    type === "dni" ? number.replace(/\B(?=(\d{3})+(?!\d))/g, ".") : number
  return `${DOCUMENT_TYPE_LABELS[type]} ${shown}`
}

/** El error del número de documento, o null si es válido para su tipo. */
export const documentError = (type: DocumentType, number: string) => {
  const normalized = normalizeDocument(number)
  if (type === "dni") {
    return /^\d{7,8}$/.test(normalized)
      ? null
      : "El DNI tiene que tener 7 u 8 números"
  }
  return /^[A-Z0-9]{3,30}$/.test(normalized)
    ? null
    : "El documento solo puede tener letras y números (de 3 a 30)"
}

// --- Formulario de identidad (alta, edición y pedido de corrección) -------------------

export const identityFormSchema = z.object({
  first_name: z
    .string()
    .trim()
    .min(1, { message: "Ingresá el nombre" })
    .max(100, { message: "El nombre es demasiado largo" }),
  last_name: z
    .string()
    .trim()
    .min(1, { message: "Ingresá el apellido" })
    .max(100, { message: "El apellido es demasiado largo" }),
  birth_date: z.string(),
  document_type: z.enum(DOCUMENT_TYPES),
  document_number: z.string().max(30, { message: "Es demasiado largo" }),
})

export type IdentityFormData = z.infer<typeof identityFormSchema>

/**
 * Las reglas que cruzan campos: fecha no futura, documento válido para su tipo y, con
 * `required`, fecha y documento obligatorios (lo son para toda persona). El pedido de
 * corrección no los exige: ahí un campo vacío es "no cambiar".
 */
export const checkIdentity = (
  data: IdentityFormData,
  ctx: z.RefinementCtx,
  { required }: { required: boolean },
) => {
  if (data.birth_date && data.birth_date > todayIso()) {
    ctx.addIssue({
      code: "custom",
      path: ["birth_date"],
      message: "La fecha no puede ser futura",
    })
  }
  if (!data.birth_date && required) {
    ctx.addIssue({
      code: "custom",
      path: ["birth_date"],
      message: "Ingresá la fecha de nacimiento",
    })
  }
  const number = data.document_number.trim()
  if (number) {
    const error = documentError(data.document_type, number)
    if (error) {
      ctx.addIssue({
        code: "custom",
        path: ["document_number"],
        message: error,
      })
    }
  } else if (required) {
    ctx.addIssue({
      code: "custom",
      path: ["document_number"],
      message: "Ingresá el número de documento",
    })
  }
}

/** La identidad del formulario como la espera la API (sin vacíos). */
export const identityPayload = (data: IdentityFormData): IdentityUpdate => {
  const number = data.document_number.trim()
  return {
    first_name: data.first_name.trim(),
    last_name: data.last_name.trim(),
    birth_date: data.birth_date || null,
    document_type: number ? data.document_type : null,
    document_number: number ? normalizeDocument(number) : null,
  }
}

/** Solo los datos de identidad que cambiaron respecto de los actuales. */
export const identityChanges = (
  current: IdentityUpdate,
  next: IdentityUpdate,
): IdentityUpdate => {
  const changes: IdentityUpdate = {}
  if (next.first_name && next.first_name !== current.first_name) {
    changes.first_name = next.first_name
  }
  if (next.last_name && next.last_name !== current.last_name) {
    changes.last_name = next.last_name
  }
  if (next.birth_date && next.birth_date !== current.birth_date) {
    changes.birth_date = next.birth_date
  }
  if (
    next.document_number &&
    (next.document_number !== current.document_number ||
      next.document_type !== current.document_type)
  ) {
    changes.document_type = next.document_type
    changes.document_number = next.document_number
  }
  return changes
}

export const IDENTITY_FIELD_LABELS: Record<keyof IdentityUpdate, string> = {
  first_name: "Nombre",
  last_name: "Apellido",
  birth_date: "Fecha de nacimiento",
  document_type: "Tipo de documento",
  document_number: "Número de documento",
}

/** "ninguna organización", "1 organización", "3 organizaciones". */
export const organizationCount = (count: number) => {
  if (count === 0) return "ninguna organización"
  return count === 1 ? "1 organización" : `${count} organizaciones`
}

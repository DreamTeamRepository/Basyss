import type { CategoryGender, CategoryPublic, SeasonPublic } from "@/client"
import { formatDateOnly } from "@/lib/dates"

/** La rama de una categoría, con los términos del glosario. */
export const CATEGORY_GENDER_LABELS: Record<CategoryGender, string> = {
  male: "Masculino",
  female: "Femenino",
  mixed: "Mixto",
}

export const CATEGORY_GENDERS = [
  "male",
  "female",
  "mixed",
] as const satisfies readonly CategoryGender[]

/** Las edades se cargan entre 1 y 99, como en el backend. */
export const MAX_AGE = 99

/** "Hasta 13 años", "Desde 35 años", "De 16 a 18 años" o null si no tiene límite. */
export const formatAgeRange = ({
  min_age,
  max_age,
}: Pick<CategoryPublic, "min_age" | "max_age">) => {
  if (min_age != null && max_age != null) {
    return min_age === max_age
      ? `${min_age} años`
      : `De ${min_age} a ${max_age} años`
  }
  if (max_age != null) return `Hasta ${max_age} años`
  if (min_age != null) return `Desde ${min_age} años`
  return null
}

/** "1 mar 2027 – 30 nov 2027", "Desde 1 mar 2027", "Hasta …" o null sin fechas. */
export const formatSeasonPeriod = ({
  starts_on,
  ends_on,
}: Pick<SeasonPublic, "starts_on" | "ends_on">) => {
  if (starts_on && ends_on) {
    return `${formatDateOnly(starts_on)} – ${formatDateOnly(ends_on)}`
  }
  if (starts_on) return `Desde ${formatDateOnly(starts_on)}`
  if (ends_on) return `Hasta ${formatDateOnly(ends_on)}`
  return null
}

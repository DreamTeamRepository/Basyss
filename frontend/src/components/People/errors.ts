import { AxiosError } from "axios"

export const httpStatus = (error: unknown) =>
  error instanceof AxiosError ? error.response?.status : undefined

/** El campo de un 422 del backend (el último elemento de `loc`), si es uno de `fields`. */
export const validationField = <T extends string>(
  error: unknown,
  fields: readonly T[],
): T | undefined => {
  if (!(error instanceof AxiosError) || error.response?.status !== 422) {
    return undefined
  }
  const data: unknown = error.response.data
  if (typeof data !== "object" || data === null || !("detail" in data)) {
    return undefined
  }
  const detail: unknown = data.detail
  if (!Array.isArray(detail)) return undefined
  const loc: unknown = detail[0]?.loc
  const field: unknown = Array.isArray(loc) ? loc[loc.length - 1] : undefined
  return fields.find((candidate) => candidate === field)
}

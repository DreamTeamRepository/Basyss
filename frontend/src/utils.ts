import { AxiosError } from "axios"

export function extractErrorMessage(err: Error): string {
  if (err instanceof AxiosError) {
    const errDetail = (err.response?.data as any)?.detail
    if (Array.isArray(errDetail) && errDetail.length > 0) {
      // Los validadores de Pydantic anteponen "Value error, " al mensaje.
      return String(errDetail[0].msg).replace(/^Value error, /, "")
    }
    if (typeof errDetail === "string") {
      return errDetail
    }
    return err.message
  }
  return "Algo salió mal."
}

export const handleError = function (this: (msg: string) => void, err: Error) {
  const errorMessage = extractErrorMessage(err)
  this(errorMessage)
}

export const getInitials = (name: string): string => {
  return name
    .split(" ")
    .slice(0, 2)
    .map((word) => word[0])
    .join("")
    .toUpperCase()
}

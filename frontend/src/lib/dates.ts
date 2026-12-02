const dateFormat = new Intl.DateTimeFormat("es-AR", {
  day: "numeric",
  month: "short",
  year: "numeric",
})

/** "12 nov 2026". */
export const formatDate = (iso: string) => dateFormat.format(new Date(iso))

/**
 * "1 mar 2027" para una fecha sola ("aaaa-mm-dd"), armada en la hora local para que no
 * se corra un día por la zona horaria.
 */
export const formatDateOnly = (value: string) => {
  const [year, month, day] = value.split("-").map(Number)
  return dateFormat.format(new Date(year, month - 1, day))
}

const dayFormat = new Intl.DateTimeFormat("es-AR", {
  day: "2-digit",
  month: "2-digit",
  year: "numeric",
})

/**
 * "03/05/2010". Una fecha sola ("aaaa-mm-dd") se arma sin pasar por la zona horaria,
 * para que no se corra un día.
 */
export const formatDay = (value: string) => {
  const dateOnly = /^(\d{4})-(\d{2})-(\d{2})$/.exec(value)
  if (dateOnly) return `${dateOnly[3]}/${dateOnly[2]}/${dateOnly[1]}`
  return dayFormat.format(new Date(value))
}

/** "07/03": el día y el mes de una fecha sola ("aaaa-mm-dd"). */
export const formatDayMonth = (value: string) => {
  const [, month, day] = value.split("-")
  return `${day}/${month}`
}

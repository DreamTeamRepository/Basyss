const dateFormat = new Intl.DateTimeFormat("es-AR", {
  day: "numeric",
  month: "short",
  year: "numeric",
})

/** "12 nov 2026". */
export const formatDate = (iso: string) => dateFormat.format(new Date(iso))

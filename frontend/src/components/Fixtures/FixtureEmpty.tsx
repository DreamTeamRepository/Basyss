import { CalendarDays } from "lucide-react"
import type { ReactNode } from "react"

interface FixtureEmptyProps {
  description: string
  /** La acción para generarlo (la suma cada formato). */
  children?: ReactNode
}

/** Un cuadro sin fixture generado. */
const FixtureEmpty = ({ description, children }: FixtureEmptyProps) => (
  <div className="flex flex-col items-center gap-3 rounded-lg border border-dashed px-4 py-12 text-center">
    <CalendarDays className="size-8 text-muted-foreground" aria-hidden />
    <p className="font-semibold">
      Todavía no se generó el fixture de este cuadro
    </p>
    <p className="max-w-sm text-sm text-muted-foreground">{description}</p>
    {children}
  </div>
)

export default FixtureEmpty

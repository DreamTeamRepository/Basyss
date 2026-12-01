import type { LucideIcon } from "lucide-react"

import { Badge } from "@/components/ui/badge"

interface ComingSoonProps {
  icon: LucideIcon
  title: string
  description: string
}

/** Lugar reservado para una pestaña del torneo que todavía no está. */
const ComingSoon = ({ icon: Icon, title, description }: ComingSoonProps) => (
  <section className="flex flex-col items-center gap-3 rounded-lg border border-dashed px-4 py-16 text-center">
    <Icon className="size-8 text-muted-foreground" aria-hidden />
    <h2 className="font-semibold">{title}</h2>
    <Badge variant="secondary">Próximamente</Badge>
    <p className="max-w-sm text-sm text-muted-foreground">{description}</p>
  </section>
)

export default ComingSoon

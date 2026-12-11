import { Star } from "lucide-react"

import { Button } from "@/components/ui/button"
import { cn } from "@/lib/utils"

/** "Seguir" / "Siguiendo" (E13.5): un botón que se aprieta y se suelta. El nombre
 * accesible no cambia ("Seguir a Carpinchos"); el estado lo dice `aria-pressed`. */
export function FollowButton({
  name,
  following,
  onToggle,
  className,
}: {
  name: string
  following: boolean
  onToggle: () => void
  className?: string
}) {
  return (
    <Button
      type="button"
      variant="outline"
      size="sm"
      aria-pressed={following}
      aria-label={`Seguir a ${name}`}
      title={
        following
          ? "Lo seguís en este dispositivo. Tocá para dejar de seguirlo."
          : "Seguilo en este dispositivo: lo vas a ver primero en el inicio."
      }
      onClick={onToggle}
      className={cn(
        "h-9 shrink-0",
        following && "text-primary hover:text-primary",
        className,
      )}
    >
      <Star className={cn(following && "fill-current")} aria-hidden="true" />
      {following ? "Siguiendo" : "Seguir"}
    </Button>
  )
}

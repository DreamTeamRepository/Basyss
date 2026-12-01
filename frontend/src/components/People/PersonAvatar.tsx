import { Avatar, AvatarFallback, AvatarImage } from "@/components/ui/avatar"
import { fullName, personInitials, photoSrc } from "@/lib/people"
import { cn } from "@/lib/utils"

interface PersonAvatarProps {
  person: { first_name: string; last_name: string; photo_url: string | null }
  className?: string
  /** Si la foto es decorativa (el nombre ya está al lado). */
  decorative?: boolean
}

/** La foto de la persona o, si no tiene, sus iniciales. */
export const PersonAvatar = ({
  person,
  className,
  decorative = true,
}: PersonAvatarProps) => (
  <Avatar className={cn("size-9", className)}>
    <AvatarImage
      src={photoSrc(person.photo_url)}
      alt={decorative ? "" : `Foto de ${fullName(person)}`}
      className="object-cover"
    />
    <AvatarFallback
      className="font-medium text-muted-foreground"
      aria-hidden={decorative || undefined}
    >
      {personInitials(person)}
    </AvatarFallback>
  </Avatar>
)

export default PersonAvatar

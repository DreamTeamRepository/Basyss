import { Link } from "@tanstack/react-router"

import { isLoggedIn } from "@/hooks/useAuth"
import { cn } from "@/lib/utils"
import icon from "/assets/images/basyss-icon.svg"

interface LogoProps {
  variant?: "full" | "icon" | "responsive"
  className?: string
  asLink?: boolean
}

/** Marca provisoria: la pelota y el nombre en la voz de marca (Archivo condensada). */
export function Logo({
  variant = "full",
  className,
  asLink = true,
}: LogoProps) {
  const content = (
    <span
      className={cn(
        "inline-flex items-center gap-2 text-current",
        variant === "full" && "h-6",
        className,
      )}
    >
      <img src={icon} alt="" aria-hidden className="size-6 shrink-0" />
      {variant !== "icon" && (
        <span
          aria-hidden
          className={cn(
            "type-display text-[1.375rem] leading-none tracking-[0.01em]",
            variant === "responsive" && "group-data-[collapsible=icon]:hidden",
          )}
        >
          Ba<span className="text-primary">syss</span>
        </span>
      )}
      <span className="sr-only">Basyss</span>
    </span>
  )

  if (!asLink) {
    return content
  }

  return (
    <Link to={isLoggedIn() ? "/inicio" : "/"} className="rounded-sm">
      {content}
    </Link>
  )
}

import type { SponsorPublic } from "@/client"
import { photoSrc } from "@/lib/people"
import { cn } from "@/lib/utils"

interface SponsorCreditProps {
  sponsor: SponsorPublic
  className?: string
}

/** El sponsor del torneo, discreto: "Presentado por", el logo chico y el nombre. */
export const SponsorCredit = ({ sponsor, className }: SponsorCreditProps) => (
  <p
    className={cn(
      "flex flex-wrap items-center gap-2 text-sm text-muted-foreground",
      className,
    )}
  >
    <span>Presentado por</span>{" "}
    {sponsor.logo_url && (
      <img
        src={photoSrc(sponsor.logo_url)}
        alt={`Logo de ${sponsor.name}`}
        className="h-6 w-auto max-w-24 object-contain"
      />
    )}{" "}
    <span className="font-medium text-foreground">{sponsor.name}</span>
  </p>
)

export default SponsorCredit

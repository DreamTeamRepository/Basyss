import type { InvitationStatus } from "@/client"

export const INVITATION_STATUS_LABELS: Record<InvitationStatus, string> = {
  pending: "Pendiente",
  accepted: "Aceptada",
  revoked: "Anulada",
  expired: "Vencida",
}

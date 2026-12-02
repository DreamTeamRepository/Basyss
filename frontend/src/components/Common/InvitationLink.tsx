import { Check, Copy } from "lucide-react"
import { useId } from "react"

import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import { useCopyToClipboard } from "@/hooks/useCopyToClipboard"
import useCustomToast from "@/hooks/useCustomToast"
import { formatDate } from "@/lib/dates"

/** El link de una invitación, para que el administrador lo copie y lo mande él (sin email). */
export function InvitationLink({
  link,
  email,
  expiresAt,
}: {
  link: string
  email: string
  expiresAt: string
}) {
  const id = useId()
  const [copied, copy] = useCopyToClipboard()
  const { showSuccessToast, showErrorToast } = useCustomToast()

  const onCopy = async () => {
    if (await copy(link)) {
      showSuccessToast("Link copiado")
    } else {
      showErrorToast("No se pudo copiar: seleccioná el link y copialo a mano")
    }
  }

  return (
    <div className="grid gap-2 py-4">
      <label htmlFor={id} className="text-sm font-medium">
        Link para {email}
      </label>
      <div className="flex gap-2">
        <Input
          id={id}
          readOnly
          value={link}
          onFocus={(event) => event.currentTarget.select()}
        />
        <Button type="button" onClick={onCopy}>
          {copied ? <Check aria-hidden /> : <Copy aria-hidden />}
          Copiar link
        </Button>
      </div>
      <p className="text-muted-foreground text-sm">
        Mandáselo por WhatsApp o como prefieras. Sirve una sola vez y vence el{" "}
        {formatDate(expiresAt)}.
      </p>
    </div>
  )
}

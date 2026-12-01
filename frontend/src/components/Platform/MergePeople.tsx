import { useMutation, useQueryClient } from "@tanstack/react-query"
import { Merge, TriangleAlert } from "lucide-react"
import { useId, useState } from "react"

import { type PersonPublic, PlatformService } from "@/client"
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert"
import { Button } from "@/components/ui/button"
import { Checkbox } from "@/components/ui/checkbox"
import {
  Dialog,
  DialogClose,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
  DialogTrigger,
} from "@/components/ui/dialog"
import { Label } from "@/components/ui/label"
import { LoadingButton } from "@/components/ui/loading-button"
import useCustomToast from "@/hooks/useCustomToast"
import { fullName } from "@/lib/people"
import { handleError } from "@/utils"
import { PersonPicker, PersonSummary } from "./PersonPicker"
import { correctionsKey, platformPeopleKey } from "./queries"

/** Une dos personas que resultaron ser el mismo ser humano. Queda la de destino. */
const MergePeople = () => {
  const [isOpen, setIsOpen] = useState(false)
  const [source, setSource] = useState<PersonPublic | null>(null)
  const [target, setTarget] = useState<PersonPublic | null>(null)
  const [reviewing, setReviewing] = useState(false)
  const [confirmed, setConfirmed] = useState(false)
  const confirmId = useId()
  const queryClient = useQueryClient()
  const { showSuccessToast, showErrorToast } = useCustomToast()

  const reset = () => {
    setSource(null)
    setTarget(null)
    setReviewing(false)
    setConfirmed(false)
  }

  const mutation = useMutation({
    mutationFn: (ids: { source: string; target: string }) =>
      PlatformService.mergePeople({
        body: { source_person_id: ids.source, target_person_id: ids.target },
      }),
    onSuccess: () => {
      showSuccessToast(
        source && target
          ? `${fullName(source)} quedó fusionada en ${fullName(target)}`
          : "Fusionaste las personas",
      )
      setIsOpen(false)
      reset()
    },
    // Por ejemplo, el 409 si las reclamaron dos cuentas distintas.
    onError: handleError.bind(showErrorToast),
    onSettled: () => {
      queryClient.invalidateQueries({ queryKey: platformPeopleKey })
      queryClient.invalidateQueries({ queryKey: correctionsKey })
      queryClient.invalidateQueries({ queryKey: ["organization"] })
    },
  })

  const bothClaimed = Boolean(source?.claimed && target?.claimed)

  return (
    <Dialog
      open={isOpen}
      onOpenChange={(open) => {
        setIsOpen(open)
        if (!open) reset()
      }}
    >
      <DialogTrigger asChild>
        <Button variant="outline">
          <Merge aria-hidden />
          Fusionar personas
        </Button>
      </DialogTrigger>
      <DialogContent className="max-h-[90vh] overflow-y-auto sm:max-w-2xl">
        <DialogHeader>
          <DialogTitle>Fusionar personas</DialogTitle>
          <DialogDescription>
            Para cuando la misma persona quedó cargada dos veces. Todo lo de la
            de origen pasa a la de destino y la de origen desaparece.
          </DialogDescription>
        </DialogHeader>

        {reviewing && source && target ? (
          <div className="flex flex-col gap-4">
            <div className="grid gap-3">
              <div className="rounded-lg border border-destructive/40 p-4">
                <p className="mb-2 text-sm font-semibold text-destructive">
                  Desaparece
                </p>
                <PersonSummary person={source} />
              </div>
              <div className="rounded-lg border p-4">
                <p className="mb-2 text-sm font-semibold">Queda</p>
                <PersonSummary person={target} />
              </div>
            </div>
            <Alert variant="destructive">
              <TriangleAlert aria-hidden />
              <AlertTitle>No se puede deshacer</AlertTitle>
              <AlertDescription>
                <p>
                  {fullName(source)} desaparece de la plataforma. Sus
                  organizaciones, roles, contactos, consentimientos,
                  invitaciones y pedidos de corrección pasan a{" "}
                  {fullName(target)}, que conserva su nombre, nacimiento,
                  documento y foto. Queda registrado que la fusionaste vos.
                </p>
              </AlertDescription>
            </Alert>
            <div className="flex items-start gap-2">
              <Checkbox
                id={confirmId}
                checked={confirmed}
                onCheckedChange={(value) => setConfirmed(value === true)}
              />
              <Label htmlFor={confirmId} className="leading-snug font-normal">
                Revisé que son la misma persona y entiendo que{" "}
                {fullName(source)} desaparece.
              </Label>
            </div>
          </div>
        ) : (
          <div className="flex flex-col gap-4">
            <PersonPicker
              legend="Origen"
              description="La persona duplicada: es la que desaparece."
              selected={source}
              onSelect={setSource}
              excludeId={target?.id}
            />
            <PersonPicker
              legend="Destino"
              description="La persona que queda, con sus datos de identidad."
              selected={target}
              onSelect={setTarget}
              excludeId={source?.id}
            />
            {bothClaimed && (
              <p className="text-sm text-muted-foreground" role="note">
                Las dos reclamaron su perfil: si son cuentas distintas, no se
                pueden fusionar.
              </p>
            )}
          </div>
        )}

        <DialogFooter>
          {reviewing ? (
            <Button
              variant="outline"
              onClick={() => {
                setReviewing(false)
                setConfirmed(false)
              }}
              disabled={mutation.isPending}
            >
              Volver
            </Button>
          ) : (
            <DialogClose asChild>
              <Button variant="outline">Cancelar</Button>
            </DialogClose>
          )}
          {reviewing && source && target ? (
            <LoadingButton
              variant="destructive"
              loading={mutation.isPending}
              disabled={!confirmed}
              onClick={() =>
                mutation.mutate({ source: source.id, target: target.id })
              }
            >
              Fusionar
            </LoadingButton>
          ) : (
            <Button
              disabled={!source || !target}
              onClick={() => setReviewing(true)}
            >
              Revisar fusión
            </Button>
          )}
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}

export default MergePeople

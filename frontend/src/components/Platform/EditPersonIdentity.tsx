import { zodResolver } from "@hookform/resolvers/zod"
import { useMutation, useQueryClient } from "@tanstack/react-query"
import { Pencil } from "lucide-react"
import { useState } from "react"
import { useForm } from "react-hook-form"
import type { z } from "zod"

import {
  type IdentityUpdate,
  type PersonPublic,
  PlatformService,
} from "@/client"
import { httpStatus, validationField } from "@/components/People/errors"
import IdentityFields from "@/components/People/IdentityFields"
import { Button } from "@/components/ui/button"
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
import { Form } from "@/components/ui/form"
import { LoadingButton } from "@/components/ui/loading-button"
import useCustomToast from "@/hooks/useCustomToast"
import {
  checkIdentity,
  fullName,
  identityChanges,
  identityFormSchema,
  identityPayload,
  organizationCount,
} from "@/lib/people"
import { extractErrorMessage, handleError } from "@/utils"
import { platformPeopleKey } from "./queries"

const formSchema = identityFormSchema.superRefine((data, ctx) =>
  checkIdentity(data, ctx, { required: true }),
)

type FormData = z.infer<typeof formSchema>

const FIELDS = [
  "first_name",
  "last_name",
  "birth_date",
  "document_number",
] as const satisfies readonly (keyof FormData)[]

const toFormData = (person: PersonPublic): FormData => ({
  first_name: person.first_name,
  last_name: person.last_name,
  birth_date: person.birth_date,
  document_type: person.document_type,
  document_number: person.document_number,
})

/** Edición directa de la identidad, en todas las organizaciones a la vez. */
const EditPersonIdentity = ({ person }: { person: PersonPublic }) => {
  const [isOpen, setIsOpen] = useState(false)
  const queryClient = useQueryClient()
  const { showSuccessToast, showErrorToast } = useCustomToast()

  const form = useForm<FormData>({
    resolver: zodResolver(formSchema),
    // Valida al enviar: si los errores aparecen al salir de un campo, el formulario se
    // reacomoda y se pierde el clic que el usuario estaba haciendo.
    mode: "onSubmit",
    criteriaMode: "all",
    values: toFormData(person),
  })

  const mutation = useMutation({
    mutationFn: (changes: IdentityUpdate) =>
      PlatformService.updateIdentity({
        path: { person_id: person.id },
        body: changes,
      }),
    onSuccess: () => {
      showSuccessToast("Datos actualizados")
      setIsOpen(false)
    },
    onError: (error) => {
      // 409: ese documento es de otra persona (si son la misma, hay que fusionarlas).
      const field =
        httpStatus(error) === 409
          ? "document_number"
          : validationField(error, FIELDS)
      if (field) {
        form.setError(field, { message: extractErrorMessage(error) })
        return
      }
      handleError.call(showErrorToast, error)
    },
    onSettled: () => {
      queryClient.invalidateQueries({ queryKey: platformPeopleKey })
      // La identidad se ve en todas las organizaciones.
      queryClient.invalidateQueries({ queryKey: ["organization"] })
    },
  })

  const onSubmit = (data: FormData) => {
    const changes = identityChanges(toFormData(person), identityPayload(data))
    if (Object.keys(changes).length === 0) {
      setIsOpen(false)
      return
    }
    mutation.mutate(changes)
  }

  return (
    <Dialog
      open={isOpen}
      onOpenChange={(open) => {
        setIsOpen(open)
        if (!open) form.reset(toFormData(person))
      }}
    >
      <DialogTrigger asChild>
        <Button
          variant="ghost"
          size="sm"
          aria-label={`Editar a ${fullName(person)}`}
        >
          <Pencil aria-hidden />
          Editar
        </Button>
      </DialogTrigger>
      <DialogContent className="max-h-[90vh] overflow-y-auto sm:max-w-xl">
        <DialogHeader>
          <DialogTitle>Editar identidad</DialogTitle>
          <DialogDescription>
            La identidad es una sola: cambia en todas las organizaciones donde
            está {fullName(person)} (
            {organizationCount(person.organization_count)}). No se puede usar el
            documento de otra persona: si son la misma, fusionalas.
          </DialogDescription>
        </DialogHeader>
        <Form {...form}>
          <form onSubmit={form.handleSubmit(onSubmit)} noValidate>
            <div className="grid gap-5 py-4">
              <IdentityFields />
            </div>
            <DialogFooter>
              <DialogClose asChild>
                <Button variant="outline" disabled={mutation.isPending}>
                  Cancelar
                </Button>
              </DialogClose>
              <LoadingButton type="submit" loading={mutation.isPending}>
                Guardar
              </LoadingButton>
            </DialogFooter>
          </form>
        </Form>
      </DialogContent>
    </Dialog>
  )
}

export default EditPersonIdentity

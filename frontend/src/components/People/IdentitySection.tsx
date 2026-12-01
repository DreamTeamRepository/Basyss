import { zodResolver } from "@hookform/resolvers/zod"
import { useMutation } from "@tanstack/react-query"
import { Info } from "lucide-react"
import { type ReactNode, useState } from "react"
import { useForm } from "react-hook-form"
import type { z } from "zod"

import {
  type IdentityUpdate,
  type OrgPersonPublic,
  PeopleService,
} from "@/client"
import { Alert, AlertDescription } from "@/components/ui/alert"
import { Button } from "@/components/ui/button"
import {
  Card,
  CardAction,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card"
import { Form } from "@/components/ui/form"
import { LoadingButton } from "@/components/ui/loading-button"
import useCustomToast from "@/hooks/useCustomToast"
import { formatDay } from "@/lib/dates"
import {
  ageFrom,
  checkIdentity,
  formatDocument,
  identityChanges,
  identityFormSchema,
  identityPayload,
} from "@/lib/people"
import { extractErrorMessage, handleError } from "@/utils"
import { httpStatus, validationField } from "./errors"
import IdentityFields from "./IdentityFields"
import RequestCorrection from "./RequestCorrection"
import usePersonUpdated from "./usePersonUpdated"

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

const currentIdentity = (person: OrgPersonPublic): IdentityUpdate => ({
  first_name: person.first_name,
  last_name: person.last_name,
  birth_date: person.birth_date,
  document_type: person.document_type,
  document_number: person.document_number,
})

const toFormData = (person: OrgPersonPublic): FormData => ({
  first_name: person.first_name,
  last_name: person.last_name,
  birth_date: person.birth_date ?? "",
  document_type: person.document_type ?? "dni",
  document_number: person.document_number ?? "",
})

/** Un dato de la ficha: etiqueta y valor (o "Sin cargar"). */
export const Field = ({
  label,
  children,
}: {
  label: string
  children: ReactNode
}) => (
  <div className="grid gap-0.5">
    <dt className="text-sm text-muted-foreground">{label}</dt>
    <dd>
      {children ?? <span className="text-muted-foreground">Sin cargar</span>}
    </dd>
  </div>
)

interface IdentitySectionProps {
  orgSlug: string
  person: OrgPersonPublic
  canManage: boolean
}

export const IdentitySection = ({
  orgSlug,
  person,
  canManage,
}: IdentitySectionProps) => {
  const [editing, setEditing] = useState(false)
  const { showSuccessToast, showErrorToast } = useCustomToast()
  const onUpdated = usePersonUpdated(orgSlug)

  const form = useForm<FormData>({
    resolver: zodResolver(formSchema),
    // Valida al enviar: si los errores aparecen al salir de un campo, el formulario se
    // reacomoda y se pierde el clic que el usuario estaba haciendo.
    mode: "onSubmit",
    criteriaMode: "all",
    values: toFormData(person),
  })

  const mutation = useMutation({
    mutationFn: async (changes: IdentityUpdate) =>
      (
        await PeopleService.updatePerson({
          path: { org_slug: orgSlug, person_id: person.person_id },
          body: changes,
        })
      ).data,
    onSuccess: (updated) => {
      onUpdated(updated)
      showSuccessToast("Datos actualizados")
      setEditing(false)
    },
    onError: (error) => {
      // 409: el documento es de otra persona. 422: un dato que el backend rechazó.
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
  })

  const onSubmit = (data: FormData) => {
    const changes = identityChanges(
      currentIdentity(person),
      identityPayload(data),
    )
    if (Object.keys(changes).length === 0) {
      setEditing(false)
      return
    }
    mutation.mutate(changes)
  }

  const onCancel = () => {
    form.reset(toFormData(person))
    setEditing(false)
  }

  const age = ageFrom(person.birth_date)
  const document = formatDocument(person.document_type, person.document_number)
  const canEdit = canManage && person.can_edit_identity

  return (
    <Card>
      <CardHeader>
        <CardTitle>
          <h2>Identidad</h2>
        </CardTitle>
        <CardDescription>Es una sola en toda la plataforma.</CardDescription>
        {canEdit && !editing && (
          <CardAction>
            <Button
              variant="outline"
              size="sm"
              onClick={() => setEditing(true)}
            >
              Editar
            </Button>
          </CardAction>
        )}
      </CardHeader>
      <CardContent className="flex flex-col gap-4">
        {editing ? (
          <Form {...form}>
            <form
              onSubmit={form.handleSubmit(onSubmit)}
              className="grid gap-4"
              noValidate
            >
              <IdentityFields />
              <div className="flex gap-3">
                <LoadingButton type="submit" loading={mutation.isPending}>
                  Guardar
                </LoadingButton>
                <Button
                  type="button"
                  variant="outline"
                  onClick={onCancel}
                  disabled={mutation.isPending}
                >
                  Cancelar
                </Button>
              </div>
            </form>
          </Form>
        ) : (
          <dl className="grid gap-4 sm:grid-cols-2">
            <Field label="Nombre">{person.first_name}</Field>
            <Field label="Apellido">{person.last_name}</Field>
            <Field label="Fecha de nacimiento">
              {person.birth_date
                ? `${formatDay(person.birth_date)} (${age} años)`
                : null}
            </Field>
            {canManage && <Field label="Documento">{document}</Field>}
          </dl>
        )}

        {canManage && !person.can_edit_identity && (
          <Alert role="note">
            <Info aria-hidden />
            <AlertDescription className="gap-3">
              <p>
                Esta persona está en más de una organización o reclamó su
                perfil: para cambiar estos datos, pedí una corrección.
              </p>
              <RequestCorrection orgSlug={orgSlug} person={person} />
            </AlertDescription>
          </Alert>
        )}
      </CardContent>
    </Card>
  )
}

export default IdentitySection

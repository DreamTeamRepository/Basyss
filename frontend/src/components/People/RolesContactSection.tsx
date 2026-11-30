import { zodResolver } from "@hookform/resolvers/zod"
import { useMutation } from "@tanstack/react-query"
import { useState } from "react"
import { useForm } from "react-hook-form"
import { z } from "zod"

import {
  type OrgPersonPublic,
  type OrgPersonUpdate,
  PeopleService,
} from "@/client"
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
import { PERSON_ROLES } from "@/lib/people"
import { extractErrorMessage, handleError } from "@/utils"
import ContactFields, { contactSchema } from "./ContactFields"
import { RoleBadges } from "./columns"
import { validationField } from "./errors"
import { Field } from "./IdentitySection"
import RolesField from "./RolesField"
import usePersonUpdated from "./usePersonUpdated"

const formSchema = z
  .object({
    roles: z
      .array(z.enum(PERSON_ROLES))
      .min(1, { message: "Elegí al menos un rol" }),
  })
  .extend(contactSchema.shape)

type FormData = z.infer<typeof formSchema>

const FIELDS = [
  "roles",
  "contact_email",
  "contact_phone",
] as const satisfies readonly (keyof FormData)[]

const toFormData = (person: OrgPersonPublic): FormData => ({
  roles: person.roles,
  contact_email: person.contact_email ?? "",
  contact_phone: person.contact_phone ?? "",
})

interface RolesContactSectionProps {
  orgSlug: string
  person: OrgPersonPublic
  canManage: boolean
}

/** Lo que la persona es en esta organización y cómo contactarla (datos de la organización). */
export const RolesContactSection = ({
  orgSlug,
  person,
  canManage,
}: RolesContactSectionProps) => {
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
    mutationFn: async (data: OrgPersonUpdate) =>
      (
        await PeopleService.updatePerson({
          path: { org_slug: orgSlug, person_id: person.person_id },
          body: data,
        })
      ).data,
    onSuccess: (updated) => {
      onUpdated(updated)
      showSuccessToast("Datos actualizados")
      setEditing(false)
    },
    onError: (error) => {
      const field = validationField(error, FIELDS)
      if (field) {
        form.setError(field, { message: extractErrorMessage(error) })
        return
      }
      // Por ejemplo, si le faltan la fecha de nacimiento o el documento.
      handleError.call(showErrorToast, error)
    },
  })

  const onSubmit = (data: FormData) =>
    mutation.mutate({
      roles: data.roles,
      contact_email: data.contact_email || null,
      contact_phone: data.contact_phone.trim() || null,
    })

  const onCancel = () => {
    form.reset(toFormData(person))
    setEditing(false)
  }

  return (
    <Card>
      <CardHeader>
        <CardTitle>
          <h2>En la organización</h2>
        </CardTitle>
        <CardDescription>
          {canManage
            ? "Roles y contacto. El contacto lo ven el administrador y los delegados."
            : "Sus roles."}
        </CardDescription>
        {canManage && !editing && (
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
      <CardContent>
        {editing ? (
          <Form {...form}>
            <form
              onSubmit={form.handleSubmit(onSubmit)}
              className="grid gap-5"
              noValidate
            >
              <RolesField idPrefix="edit-person" />
              <ContactFields />
              <div className="flex gap-3">
                <LoadingButton
                  type="submit"
                  loading={mutation.isPending}
                  disabled={!form.formState.isDirty}
                >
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
            <div className="grid gap-1 sm:col-span-2">
              <dt className="text-sm text-muted-foreground">Roles</dt>
              <dd>
                <RoleBadges roles={person.roles} />
              </dd>
            </div>
            {canManage && (
              <>
                <Field label="Email de contacto">
                  {person.contact_email && (
                    <a
                      href={`mailto:${person.contact_email}`}
                      className="underline-offset-4 hover:underline"
                    >
                      {person.contact_email}
                    </a>
                  )}
                </Field>
                <Field label="Teléfono de contacto">
                  {person.contact_phone && (
                    <a
                      href={`tel:${person.contact_phone}`}
                      className="underline-offset-4 hover:underline"
                    >
                      {person.contact_phone}
                    </a>
                  )}
                </Field>
              </>
            )}
          </dl>
        )}
      </CardContent>
    </Card>
  )
}

export default RolesContactSection

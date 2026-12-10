import { zodResolver } from "@hookform/resolvers/zod"
import {
  queryOptions,
  useMutation,
  useQueryClient,
  useSuspenseQuery,
} from "@tanstack/react-query"
import { useState } from "react"
import { useForm } from "react-hook-form"
import type { z } from "zod"

import { type IdentityUpdate, type PersonPublic, UsersService } from "@/client"
import { validationField } from "@/components/People/errors"
import IdentityFields from "@/components/People/IdentityFields"
import PersonAvatar from "@/components/People/PersonAvatar"
import CareerVisibility from "@/components/UserSettings/CareerVisibility"
import { Button } from "@/components/ui/button"
import { Form } from "@/components/ui/form"
import { LoadingButton } from "@/components/ui/loading-button"
import useCustomToast from "@/hooks/useCustomToast"
import { isNotFound } from "@/hooks/useOrganizations"
import { formatDay } from "@/lib/dates"
import {
  ageFrom,
  checkIdentity,
  formatDocument,
  fullName,
  identityChanges,
  identityFormSchema,
  identityPayload,
} from "@/lib/people"
import { extractErrorMessage, handleError } from "@/utils"

/** La persona vinculada a la cuenta, o null si no reclamó ninguna (404). */
export const myPersonQueryOptions = () =>
  queryOptions({
    queryKey: ["myPerson"],
    queryFn: async () => {
      try {
        return (await UsersService.readMyPerson()).data
      } catch (error) {
        if (isNotFound(error)) return null
        throw error
      }
    },
  })

const formSchema = identityFormSchema.superRefine((data, ctx) =>
  checkIdentity(data, ctx, { required: true }),
)

type FormData = z.infer<typeof formSchema>

const FIELDS = [
  "first_name",
  "last_name",
  "birth_date",
] as const satisfies readonly (keyof FormData)[]

const toFormData = (person: PersonPublic): FormData => ({
  first_name: person.first_name,
  last_name: person.last_name,
  birth_date: person.birth_date,
  document_type: person.document_type,
  document_number: person.document_number,
})

const Item = ({ label, value }: { label: string; value: string }) => (
  <div className="grid gap-0.5">
    <dt className="text-sm text-muted-foreground">{label}</dt>
    <dd>{value}</dd>
  </div>
)

/** Los datos de la persona que reclamó el usuario. El documento no lo puede cambiar. */
const MyPerson = () => {
  const { data: person } = useSuspenseQuery(myPersonQueryOptions())
  const [editing, setEditing] = useState(false)
  const queryClient = useQueryClient()
  const { showSuccessToast, showErrorToast } = useCustomToast()

  const form = useForm<FormData>({
    resolver: zodResolver(formSchema),
    // Valida al enviar: si los errores aparecen al salir de un campo, el formulario se
    // reacomoda y se pierde el clic que el usuario estaba haciendo.
    mode: "onSubmit",
    criteriaMode: "all",
    values: person ? toFormData(person) : undefined,
  })

  const mutation = useMutation({
    mutationFn: async (changes: IdentityUpdate) =>
      (await UsersService.updateMyPerson({ body: changes })).data,
    onSuccess: (updated) => {
      queryClient.setQueryData(myPersonQueryOptions().queryKey, updated)
      // Tu nombre se ve en todas tus organizaciones.
      queryClient.invalidateQueries({ queryKey: ["organization"] })
      showSuccessToast("Datos actualizados")
      setEditing(false)
    },
    onError: (error) => {
      const field = validationField(error, FIELDS)
      if (field) {
        form.setError(field, { message: extractErrorMessage(error) })
        return
      }
      handleError.call(showErrorToast, error)
    },
  })

  if (!person) return null

  const onSubmit = (data: FormData) => {
    // El documento no va: solo lo corrige el administrador de la plataforma.
    const {
      document_type: _type,
      document_number: _number,
      ...changes
    } = identityChanges(toFormData(person), identityPayload(data))
    if (Object.keys(changes).length === 0) {
      setEditing(false)
      return
    }
    mutation.mutate(changes)
  }

  return (
    <div className="flex max-w-xl flex-col gap-4">
      <div className="flex items-center gap-4 pt-4">
        <PersonAvatar
          person={person}
          decorative={false}
          className="size-16 text-lg"
        />
        <div>
          <h3 className="text-lg font-semibold">{fullName(person)}</h3>
          <p className="text-sm text-muted-foreground">
            Estos datos los ven todas las organizaciones donde estás.
          </p>
        </div>
      </div>

      {editing ? (
        <Form {...form}>
          <form
            onSubmit={form.handleSubmit(onSubmit)}
            className="grid gap-4"
            noValidate
          >
            <IdentityFields showDocument={false} />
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
                onClick={() => {
                  form.reset(toFormData(person))
                  setEditing(false)
                }}
                disabled={mutation.isPending}
              >
                Cancelar
              </Button>
            </div>
          </form>
        </Form>
      ) : (
        <>
          <dl className="grid gap-4 sm:grid-cols-2">
            <Item label="Nombre" value={person.first_name} />
            <Item label="Apellido" value={person.last_name} />
            <Item
              label="Fecha de nacimiento"
              value={`${formatDay(person.birth_date)} (${ageFrom(person.birth_date)} años)`}
            />
            <Item
              label="Documento"
              value={
                formatDocument(person.document_type, person.document_number) ??
                ""
              }
            />
          </dl>
          <p className="text-sm text-muted-foreground">
            El documento solo lo corrige el administrador de la plataforma.
          </p>
          <div>
            <Button type="button" onClick={() => setEditing(true)}>
              Editar
            </Button>
          </div>
        </>
      )}
      <CareerVisibility
        person={person}
        queryKey={myPersonQueryOptions().queryKey}
      />
    </div>
  )
}

export default MyPerson

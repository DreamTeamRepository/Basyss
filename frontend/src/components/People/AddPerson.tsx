import { zodResolver } from "@hookform/resolvers/zod"
import { useMutation, useQueryClient } from "@tanstack/react-query"
import { UserPlus } from "lucide-react"
import { useState } from "react"
import { useForm } from "react-hook-form"
import { toast } from "sonner"
import { z } from "zod"

import { type OrgPersonCreate, PeopleService } from "@/client"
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
  identityFormSchema,
  normalizeDocument,
  PERSON_ROLES,
} from "@/lib/people"
import { extractErrorMessage, handleError } from "@/utils"
import ContactFields, { contactSchema } from "./ContactFields"
import { httpStatus, validationField } from "./errors"
import IdentityFields from "./IdentityFields"
import { peopleKey } from "./queries"
import RolesField from "./RolesField"

const formSchema = identityFormSchema
  .extend({
    roles: z
      .array(z.enum(PERSON_ROLES))
      .min(1, { message: "Elegí al menos un rol" }),
  })
  .extend(contactSchema.shape)
  .superRefine((data, ctx) => checkIdentity(data, ctx, { required: true }))

type FormData = z.infer<typeof formSchema>

const FIELDS = [
  "first_name",
  "last_name",
  "birth_date",
  "document_number",
  "roles",
  "contact_email",
  "contact_phone",
] as const satisfies readonly (keyof FormData)[]

const defaultValues: FormData = {
  first_name: "",
  last_name: "",
  birth_date: "",
  document_type: "dni",
  document_number: "",
  roles: [],
  contact_email: "",
  contact_phone: "",
}

const AddPerson = ({ orgSlug }: { orgSlug: string }) => {
  const [isOpen, setIsOpen] = useState(false)
  const queryClient = useQueryClient()
  const { showSuccessToast, showErrorToast } = useCustomToast()

  const form = useForm<FormData>({
    resolver: zodResolver(formSchema),
    // Valida al enviar: si los errores aparecen al salir de un campo, el formulario se
    // reacomoda y se pierde el clic que el usuario estaba haciendo.
    mode: "onSubmit",
    criteriaMode: "all",
    defaultValues,
  })

  const mutation = useMutation({
    mutationFn: async (data: OrgPersonCreate) =>
      (
        await PeopleService.createPerson({
          path: { org_slug: orgSlug },
          body: data,
        })
      ).data,
    onSuccess: (person, data) => {
      // Si el documento ya existía en otra organización, queda la identidad que ya tenía.
      const linked =
        person.first_name !== data.first_name ||
        person.last_name !== data.last_name ||
        data.birth_date !== person.birth_date
      if (linked) {
        toast.info("Ya existía en la plataforma: se vinculó con sus datos", {
          description: `Con ese documento ya estaba ${fullName(person)}. Si sus datos están mal, pedí una corrección desde su ficha.`,
          duration: 10000,
        })
      } else {
        showSuccessToast(`Cargaste a ${fullName(person)}`)
      }
      form.reset(defaultValues)
      setIsOpen(false)
    },
    onError: (error) => {
      // 409: ya está en la organización. 422: un dato que el backend rechazó.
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
      queryClient.invalidateQueries({ queryKey: peopleKey(orgSlug) })
    },
  })

  const onSubmit = (data: FormData) => {
    // El esquema ya exige fecha y documento.
    mutation.mutate({
      first_name: data.first_name.trim(),
      last_name: data.last_name.trim(),
      birth_date: data.birth_date,
      document_type: data.document_type,
      document_number: normalizeDocument(data.document_number),
      roles: data.roles,
      contact_email: data.contact_email || null,
      contact_phone: data.contact_phone.trim() || null,
    })
  }

  const onOpenChange = (open: boolean) => {
    setIsOpen(open)
    if (!open) form.reset(defaultValues)
  }

  return (
    <Dialog open={isOpen} onOpenChange={onOpenChange}>
      <DialogTrigger asChild>
        <Button>
          <UserPlus />
          Cargar persona
        </Button>
      </DialogTrigger>
      <DialogContent className="max-h-[90vh] overflow-y-auto sm:max-w-xl">
        <DialogHeader>
          <DialogTitle>Cargar persona</DialogTitle>
          <DialogDescription>
            Un jugador, entrenador, delegado o árbitro de la organización. Si su
            documento ya está en la plataforma, se vincula con esa persona.
          </DialogDescription>
        </DialogHeader>
        <Form {...form}>
          <form onSubmit={form.handleSubmit(onSubmit)} noValidate>
            <div className="grid gap-5 py-4">
              <RolesField idPrefix="add-person" />
              <IdentityFields />
              <ContactFields />
            </div>

            <DialogFooter>
              <DialogClose asChild>
                <Button variant="outline" disabled={mutation.isPending}>
                  Cancelar
                </Button>
              </DialogClose>
              <LoadingButton type="submit" loading={mutation.isPending}>
                Cargar
              </LoadingButton>
            </DialogFooter>
          </form>
        </Form>
      </DialogContent>
    </Dialog>
  )
}

export default AddPerson

import { zodResolver } from "@hookform/resolvers/zod"
import { useMutation } from "@tanstack/react-query"
import { FilePen } from "lucide-react"
import { useState } from "react"
import { useForm } from "react-hook-form"
import { z } from "zod"

import {
  type CorrectionCreate,
  type OrgPersonPublic,
  PeopleService,
} from "@/client"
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
import {
  Form,
  FormControl,
  FormField,
  FormItem,
  FormLabel,
  FormMessage,
} from "@/components/ui/form"
import { LoadingButton } from "@/components/ui/loading-button"
import { Textarea } from "@/components/ui/textarea"
import useCustomToast from "@/hooks/useCustomToast"
import {
  checkIdentity,
  fullName,
  identityChanges,
  identityFormSchema,
  identityPayload,
} from "@/lib/people"
import { handleError } from "@/utils"
import IdentityFields from "./IdentityFields"

const formSchema = identityFormSchema
  .extend({
    note: z.string().trim().max(500, { message: "Hasta 500 caracteres" }),
  })
  .superRefine((data, ctx) =>
    // Un campo vacío es "no cambiar": la corrección solo lleva lo que cambia.
    checkIdentity(data, ctx, { required: false }),
  )

type FormData = z.infer<typeof formSchema>

const toFormData = (person: OrgPersonPublic): FormData => ({
  first_name: person.first_name,
  last_name: person.last_name,
  birth_date: person.birth_date ?? "",
  document_type: person.document_type ?? "dni",
  document_number: person.document_number ?? "",
  note: "",
})

interface RequestCorrectionProps {
  orgSlug: string
  person: OrgPersonPublic
}

/** Pide al administrador de la plataforma que corrija la identidad de la persona. */
const RequestCorrection = ({ orgSlug, person }: RequestCorrectionProps) => {
  const [isOpen, setIsOpen] = useState(false)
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
    mutationFn: (data: CorrectionCreate) =>
      PeopleService.createCorrection({
        path: { org_slug: orgSlug, person_id: person.person_id },
        body: data,
      }),
    onSuccess: () => {
      showSuccessToast(
        "Enviaste el pedido de corrección. Lo revisa el administrador de la plataforma.",
      )
      setIsOpen(false)
    },
    onError: handleError.bind(showErrorToast),
  })

  const onSubmit = (data: FormData) => {
    const changes = identityChanges(
      {
        first_name: person.first_name,
        last_name: person.last_name,
        birth_date: person.birth_date,
        document_type: person.document_type,
        document_number: person.document_number,
      },
      identityPayload(data),
    )
    if (Object.keys(changes).length === 0) {
      form.setError("root", {
        message: "Cambiá al menos un dato para pedir la corrección.",
      })
      return
    }
    mutation.mutate({ changes, note: data.note || null })
  }

  const onOpenChange = (open: boolean) => {
    setIsOpen(open)
    if (!open) form.reset(toFormData(person))
  }

  return (
    <Dialog open={isOpen} onOpenChange={onOpenChange}>
      <DialogTrigger asChild>
        <Button variant="outline" size="sm">
          <FilePen aria-hidden />
          Pedir corrección
        </Button>
      </DialogTrigger>
      <DialogContent className="max-h-[90vh] overflow-y-auto sm:max-w-xl">
        <DialogHeader>
          <DialogTitle>Pedir corrección</DialogTitle>
          <DialogDescription>
            Corregí los datos de {fullName(person)} que están mal. Lo revisa el
            administrador de la plataforma y, si lo aprueba, cambian en todas
            las organizaciones.
          </DialogDescription>
        </DialogHeader>
        <Form {...form}>
          <form onSubmit={form.handleSubmit(onSubmit)} noValidate>
            <div className="grid gap-5 py-4">
              <IdentityFields
                required={false}
                showDocument={person.document_number !== null}
              />
              <FormField
                control={form.control}
                name="note"
                render={({ field }) => (
                  <FormItem>
                    <FormLabel>Nota</FormLabel>
                    <FormControl>
                      <Textarea
                        placeholder="Por ejemplo: el apellido lleva tilde, como en su DNI."
                        {...field}
                      />
                    </FormControl>
                    <FormMessage />
                  </FormItem>
                )}
              />
              {form.formState.errors.root && (
                <p role="alert" className="text-sm text-destructive">
                  {form.formState.errors.root.message}
                </p>
              )}
            </div>

            <DialogFooter>
              <DialogClose asChild>
                <Button variant="outline" disabled={mutation.isPending}>
                  Cancelar
                </Button>
              </DialogClose>
              <LoadingButton type="submit" loading={mutation.isPending}>
                Enviar pedido
              </LoadingButton>
            </DialogFooter>
          </form>
        </Form>
      </DialogContent>
    </Dialog>
  )
}

export default RequestCorrection

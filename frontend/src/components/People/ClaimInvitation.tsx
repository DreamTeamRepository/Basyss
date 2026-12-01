import { zodResolver } from "@hookform/resolvers/zod"
import { useMutation, useQueryClient } from "@tanstack/react-query"
import { Mail } from "lucide-react"
import { useState } from "react"
import { useForm } from "react-hook-form"
import { z } from "zod"

import {
  type InvitationCreated,
  type OrgPersonPublic,
  PeopleService,
} from "@/client"
import { InvitationLink } from "@/components/Common/InvitationLink"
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
import { Input } from "@/components/ui/input"
import { LoadingButton } from "@/components/ui/loading-button"
import useCustomToast from "@/hooks/useCustomToast"
import { useEmailsEnabled } from "@/hooks/usePublicSettings"
import { fullName } from "@/lib/people"
import { extractErrorMessage, handleError } from "@/utils"
import { httpStatus, validationField } from "./errors"
import { Required } from "./IdentityFields"

const formSchema = z.object({
  email: z.email({ message: "El email no es válido" }).max(255),
})

type FormData = z.infer<typeof formSchema>

interface ClaimInvitationProps {
  orgSlug: string
  person: OrgPersonPublic
}

/** Invita a la persona a vincular su cuenta con su perfil (solo el administrador). */
const ClaimInvitation = ({ orgSlug, person }: ClaimInvitationProps) => {
  const [isOpen, setIsOpen] = useState(false)
  // Sin email, la invitación vuelve con el link y el diálogo lo muestra para copiarlo
  const [created, setCreated] = useState<InvitationCreated | null>(null)
  const emailsEnabled = useEmailsEnabled()
  const queryClient = useQueryClient()
  const { showSuccessToast, showErrorToast } = useCustomToast()
  const defaultValues = { email: person.contact_email ?? "" }

  const form = useForm<FormData>({
    resolver: zodResolver(formSchema),
    // Valida al enviar: si los errores aparecen al salir de un campo, el formulario se
    // reacomoda y se pierde el clic que el usuario estaba haciendo.
    mode: "onSubmit",
    defaultValues,
  })

  const mutation = useMutation({
    mutationFn: (data: FormData) =>
      PeopleService.createClaimInvitation({
        path: { org_slug: orgSlug, person_id: person.person_id },
        body: data,
      }),
    onSuccess: (response, data) => {
      if (response.data.link) {
        setCreated(response.data)
        return
      }
      showSuccessToast(`Le enviamos la invitación a ${data.email}`)
      setIsOpen(false)
    },
    onError: (error) => {
      // 409: ya la reclamó alguien. 422: el email no es válido.
      if (
        httpStatus(error) === 409 ||
        validationField(error, ["email"] as const)
      ) {
        form.setError("email", { message: extractErrorMessage(error) })
        return
      }
      handleError.call(showErrorToast, error)
    },
    onSettled: () => {
      queryClient.invalidateQueries({
        queryKey: ["organization", orgSlug, "invitations"],
      })
    },
  })

  return (
    <Dialog
      open={isOpen}
      onOpenChange={(open) => {
        setIsOpen(open)
        if (!open) {
          form.reset(defaultValues)
          setCreated(null)
        }
      }}
    >
      <DialogTrigger asChild>
        <Button variant="outline" size="sm">
          <Mail aria-hidden />
          Invitar a reclamar su perfil
        </Button>
      </DialogTrigger>
      <DialogContent className="sm:max-w-md">
        <DialogHeader>
          <DialogTitle>Invitar a reclamar su perfil</DialogTitle>
          <DialogDescription>
            {emailsEnabled === false
              ? `Se crea un link para que ${fullName(person)} vincule su cuenta con su perfil: lo copiás y se lo mandás.`
              : `A ${fullName(person)} le llega un email con un link para vincular su cuenta con su perfil.`}{" "}
            Desde ahí puede corregir su nombre y su fecha de nacimiento.
          </DialogDescription>
        </DialogHeader>
        {created?.link ? (
          <>
            <InvitationLink
              link={created.link}
              email={created.email}
              expiresAt={created.expires_at}
            />
            <DialogFooter>
              <DialogClose asChild>
                <Button>Listo</Button>
              </DialogClose>
            </DialogFooter>
          </>
        ) : (
          <Form {...form}>
            <form
              onSubmit={form.handleSubmit((data) => mutation.mutate(data))}
              noValidate
            >
              <div className="grid gap-4 py-4">
                <FormField
                  control={form.control}
                  name="email"
                  render={({ field }) => (
                    <FormItem>
                      <FormLabel>
                        Email <Required />
                      </FormLabel>
                      <FormControl>
                        <Input
                          type="email"
                          placeholder="nombre@ejemplo.com"
                          {...field}
                        />
                      </FormControl>
                      <FormMessage />
                    </FormItem>
                  )}
                />
              </div>
              <DialogFooter>
                <DialogClose asChild>
                  <Button variant="outline" disabled={mutation.isPending}>
                    Cancelar
                  </Button>
                </DialogClose>
                <LoadingButton type="submit" loading={mutation.isPending}>
                  {emailsEnabled === false ? "Crear link" : "Enviar invitación"}
                </LoadingButton>
              </DialogFooter>
            </form>
          </Form>
        )}
      </DialogContent>
    </Dialog>
  )
}

export default ClaimInvitation

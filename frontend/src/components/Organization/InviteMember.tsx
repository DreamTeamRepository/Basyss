import { zodResolver } from "@hookform/resolvers/zod"
import { useMutation, useQueryClient } from "@tanstack/react-query"
import { UserPlus } from "lucide-react"
import { useState } from "react"
import { useForm } from "react-hook-form"
import { z } from "zod"

import {
  type InvitationCreate,
  type InvitationCreated,
  OrgsService,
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
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select"
import useCustomToast from "@/hooks/useCustomToast"
import { useEmailsEnabled } from "@/hooks/usePublicSettings"
import { ORG_ROLES, roleLabel } from "@/lib/roles"
import { handleError } from "@/utils"

const formSchema = z.object({
  email: z.email({ message: "El email no es válido" }).max(255),
  role: z.enum(ORG_ROLES, { message: "Elegí un rol" }),
}) satisfies z.ZodType<InvitationCreate>

type FormData = z.infer<typeof formSchema>

const InviteMember = ({ orgSlug }: { orgSlug: string }) => {
  const [isOpen, setIsOpen] = useState(false)
  // Sin email, la invitación vuelve con el link y el diálogo lo muestra para copiarlo
  const [created, setCreated] = useState<InvitationCreated | null>(null)
  const emailsEnabled = useEmailsEnabled()
  const queryClient = useQueryClient()
  const { showSuccessToast, showErrorToast } = useCustomToast()

  const form = useForm<FormData>({
    resolver: zodResolver(formSchema),
    mode: "onSubmit",
    criteriaMode: "all",
    defaultValues: { email: "" },
  })

  const mutation = useMutation({
    mutationFn: (data: InvitationCreate) =>
      OrgsService.createInvitation({ path: { org_slug: orgSlug }, body: data }),
    onSuccess: (response, data) => {
      form.reset()
      if (response.data.link) {
        setCreated(response.data)
        return
      }
      showSuccessToast(`Le enviamos la invitación a ${data.email}`)
      setIsOpen(false)
    },
    // Por ejemplo, el 409 si ya tiene ese rol.
    onError: handleError.bind(showErrorToast),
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
        if (!open) setCreated(null)
      }}
    >
      <DialogTrigger asChild>
        <Button>
          <UserPlus />
          Invitar
        </Button>
      </DialogTrigger>
      <DialogContent className="sm:max-w-md">
        <DialogHeader>
          <DialogTitle>Invitar</DialogTitle>
          <DialogDescription>
            {emailsEnabled === false
              ? "Se crea un link para sumarse a la organización: lo copiás y se lo mandás."
              : "Le llega un email con un link para sumarse a la organización."}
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
              noValidate
              onSubmit={form.handleSubmit((data) => mutation.mutate(data))}
            >
              <div className="grid gap-4 py-4">
                <FormField
                  control={form.control}
                  name="email"
                  render={({ field }) => (
                    <FormItem>
                      <FormLabel>
                        Email <span className="text-destructive">*</span>
                      </FormLabel>
                      <FormControl>
                        <Input
                          placeholder="nombre@ejemplo.com"
                          type="email"
                          {...field}
                          required
                        />
                      </FormControl>
                      <FormMessage />
                    </FormItem>
                  )}
                />

                <FormField
                  control={form.control}
                  name="role"
                  render={({ field }) => (
                    <FormItem>
                      <FormLabel>
                        Rol <span className="text-destructive">*</span>
                      </FormLabel>
                      <Select
                        value={field.value ?? ""}
                        onValueChange={field.onChange}
                      >
                        <FormControl>
                          <SelectTrigger className="w-full">
                            <SelectValue placeholder="Elegí un rol" />
                          </SelectTrigger>
                        </FormControl>
                        <SelectContent>
                          {ORG_ROLES.map((role) => (
                            <SelectItem key={role} value={role}>
                              {roleLabel(role)}
                            </SelectItem>
                          ))}
                        </SelectContent>
                      </Select>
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

export default InviteMember

import { zodResolver } from "@hookform/resolvers/zod"
import { useMutation } from "@tanstack/react-query"
import { CircleCheck } from "lucide-react"
import { useState } from "react"
import { useForm } from "react-hook-form"
import { z } from "zod"

import { type OrgPersonPublic, PeopleService } from "@/client"
import { Button } from "@/components/ui/button"
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card"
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
import { formatDay } from "@/lib/dates"
import { fullName } from "@/lib/people"
import { handleError } from "@/utils"
import { ConsentAlert } from "./columns"
import { Required } from "./IdentityFields"
import usePersonUpdated from "./usePersonUpdated"

interface ConsentProps {
  orgSlug: string
  person: OrgPersonPublic
}

const formSchema = z.object({
  guardian_name: z
    .string()
    .trim()
    .min(1, { message: "Ingresá quién dio el consentimiento" })
    .max(200, { message: "Es demasiado largo" }),
})

type FormData = z.infer<typeof formSchema>

const RegisterConsent = ({ orgSlug, person }: ConsentProps) => {
  const [isOpen, setIsOpen] = useState(false)
  const { showSuccessToast, showErrorToast } = useCustomToast()
  const onUpdated = usePersonUpdated(orgSlug)

  const form = useForm<FormData>({
    resolver: zodResolver(formSchema),
    // Valida al enviar: si los errores aparecen al salir de un campo, el formulario se
    // reacomoda y se pierde el clic que el usuario estaba haciendo.
    mode: "onSubmit",
    defaultValues: { guardian_name: "" },
  })

  const mutation = useMutation({
    mutationFn: async (data: FormData) =>
      (
        await PeopleService.createConsent({
          path: { org_slug: orgSlug, person_id: person.person_id },
          body: data,
        })
      ).data,
    onSuccess: (updated) => {
      onUpdated(updated)
      showSuccessToast("Registraste el consentimiento")
      form.reset()
      setIsOpen(false)
    },
    onError: handleError.bind(showErrorToast),
  })

  return (
    <Dialog
      open={isOpen}
      onOpenChange={(open) => {
        setIsOpen(open)
        if (!open) form.reset()
      }}
    >
      <DialogTrigger asChild>
        <Button size="sm">Registrar consentimiento</Button>
      </DialogTrigger>
      <DialogContent className="sm:max-w-md">
        <DialogHeader>
          <DialogTitle>Registrar consentimiento</DialogTitle>
          <DialogDescription>
            Dejá constancia de que el padre, la madre o el tutor de{" "}
            {fullName(person)} autorizó su inscripción. Queda registrado con la
            fecha de hoy.
          </DialogDescription>
        </DialogHeader>
        <Form {...form}>
          <form
            onSubmit={form.handleSubmit((data) => mutation.mutate(data))}
            noValidate
          >
            <div className="grid gap-4 py-4">
              <FormField
                control={form.control}
                name="guardian_name"
                render={({ field }) => (
                  <FormItem>
                    <FormLabel>
                      Nombre del padre, madre o tutor <Required />
                    </FormLabel>
                    <FormControl>
                      <Input autoComplete="off" {...field} />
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
                Registrar
              </LoadingButton>
            </DialogFooter>
          </form>
        </Form>
      </DialogContent>
    </Dialog>
  )
}

const RemoveConsent = ({ orgSlug, person }: ConsentProps) => {
  const [isOpen, setIsOpen] = useState(false)
  const { showSuccessToast, showErrorToast } = useCustomToast()
  const onUpdated = usePersonUpdated(orgSlug)

  const mutation = useMutation({
    mutationFn: async () =>
      (
        await PeopleService.deleteConsent({
          path: { org_slug: orgSlug, person_id: person.person_id },
        })
      ).data,
    onSuccess: (updated) => {
      onUpdated(updated)
      showSuccessToast("Quitaste el consentimiento")
      setIsOpen(false)
    },
    onError: handleError.bind(showErrorToast),
  })

  return (
    <Dialog open={isOpen} onOpenChange={setIsOpen}>
      <DialogTrigger asChild>
        <Button variant="ghost" size="sm">
          Quitar
        </Button>
      </DialogTrigger>
      <DialogContent className="sm:max-w-md">
        <DialogHeader>
          <DialogTitle>Quitar consentimiento</DialogTitle>
          <DialogDescription>
            {fullName(person)} va a quedar sin consentimiento registrado. Si
            juega, hay que volver a registrarlo.
          </DialogDescription>
        </DialogHeader>
        <DialogFooter className="mt-4">
          <DialogClose asChild>
            <Button variant="outline" disabled={mutation.isPending}>
              Cancelar
            </Button>
          </DialogClose>
          <LoadingButton
            variant="destructive"
            loading={mutation.isPending}
            onClick={() => mutation.mutate()}
          >
            Quitar
          </LoadingButton>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}

interface ConsentSectionProps extends ConsentProps {
  canManage: boolean
}

/** El consentimiento de un menor, registrado por esta organización. */
export const ConsentSection = ({
  orgSlug,
  person,
  canManage,
}: ConsentSectionProps) => {
  const consentAt = person.guardian_consent_at

  return (
    <Card>
      <CardHeader>
        <CardTitle>
          <h2>Consentimiento</h2>
        </CardTitle>
        <CardDescription>
          Es menor: para inscribirlo como jugador, su padre, madre o tutor tiene
          que autorizarlo.
        </CardDescription>
      </CardHeader>
      <CardContent className="flex flex-wrap items-center justify-between gap-3">
        {consentAt ? (
          <p className="flex items-center gap-2">
            <CircleCheck className="size-4 text-primary" aria-hidden />
            <span>
              Registrado el {formatDay(consentAt)}
              {person.guardian_name && `. Lo dio ${person.guardian_name}`}.
            </span>
          </p>
        ) : person.needs_consent ? (
          <ConsentAlert />
        ) : (
          <p className="text-muted-foreground">
            Sin registrar. Hace falta si juega.
          </p>
        )}
        {canManage && (
          <div className="flex gap-2">
            {consentAt ? (
              <RemoveConsent orgSlug={orgSlug} person={person} />
            ) : (
              <RegisterConsent orgSlug={orgSlug} person={person} />
            )}
          </div>
        )}
      </CardContent>
    </Card>
  )
}

export default ConsentSection

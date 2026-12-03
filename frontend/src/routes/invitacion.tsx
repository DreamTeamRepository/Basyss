import { zodResolver } from "@hookform/resolvers/zod"
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import {
  createFileRoute,
  Link as RouterLink,
  useNavigate,
} from "@tanstack/react-router"
import { useForm } from "react-hook-form"
import { z } from "zod"

import {
  type InvitationAccept,
  type InvitationPreview,
  InvitationsService,
} from "@/client"
import { AuthLayout } from "@/components/Common/AuthLayout"
import { Alert, AlertDescription } from "@/components/ui/alert"
import { Button } from "@/components/ui/button"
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
import { PasswordInput } from "@/components/ui/password-input"
import { Skeleton } from "@/components/ui/skeleton"
import useAuth, { isLoggedIn } from "@/hooks/useAuth"
import { isNotFound } from "@/hooks/useOrganizations"
import { roleLabel } from "@/lib/roles"
import { extractErrorMessage } from "@/utils"

const searchSchema = z.object({
  token: z.string().catch(""),
})

export const Route = createFileRoute("/invitacion")({
  component: InvitationPage,
  validateSearch: searchSchema,
  head: () => ({
    meta: [
      {
        title: "Invitación · Basyss",
      },
    ],
  }),
})

const STATUS_MESSAGES = {
  accepted: "Esta invitación ya fue aceptada.",
  revoked: "Esta invitación fue anulada.",
  expired: "Esta invitación venció.",
} as const

function InvitationPage() {
  const { token } = Route.useSearch()

  const query = useQuery({
    queryKey: ["invitation", token],
    queryFn: async () =>
      (await InvitationsService.readInvitation({ path: { token } })).data,
    enabled: Boolean(token),
    retry: (failureCount, error) => !isNotFound(error) && failureCount < 3,
  })

  let content: React.ReactNode
  if (!token || isNotFound(query.error)) {
    content = (
      <Closed message="No encontramos esta invitación. Revisá el link del email o pedí una nueva." />
    )
  } else if (query.isPending) {
    content = (
      <div className="flex flex-col gap-4" aria-busy="true">
        <Skeleton className="h-8 w-full" />
        <Skeleton className="h-4 w-2/3" />
        <Skeleton className="h-9 w-full" />
      </div>
    )
  } else if (query.isError) {
    content = <Closed message={extractErrorMessage(query.error)} />
  } else {
    content = <InvitationContent token={token} invitation={query.data} />
  }

  return <AuthLayout>{content}</AuthLayout>
}

function Closed({ message }: { message: string }) {
  return (
    <div className="flex flex-col gap-6 text-center">
      <h1 className="text-2xl font-bold">Invitación</h1>
      <p className="text-muted-foreground">{message}</p>
      <Button asChild>
        <RouterLink to={isLoggedIn() ? "/inicio" : "/login"}>
          {isLoggedIn() ? "Ir al inicio" : "Ingresar"}
        </RouterLink>
      </Button>
    </div>
  )
}

interface InvitationContentProps {
  token: string
  invitation: InvitationPreview
}

function InvitationContent({ token, invitation }: InvitationContentProps) {
  const header = (
    <div className="flex flex-col gap-2 text-center">
      <h1 className="text-2xl font-bold">
        Te invitaron a {invitation.organization_name} como{" "}
        {roleLabel(invitation.role)}
        {invitation.team_name && ` de ${invitation.team_name}`}
      </h1>
      <p className="text-sm text-muted-foreground">
        Invitación para <strong>{invitation.email}</strong>
      </p>
    </div>
  )

  if (invitation.status !== "pending") {
    return (
      <div className="flex flex-col gap-6">
        {header}
        <Closed
          message={`${STATUS_MESSAGES[invitation.status]} Si la necesitás, pedile una nueva al administrador de ${invitation.organization_name}.`}
        />
      </div>
    )
  }

  return (
    <div className="flex flex-col gap-6">
      {header}
      {invitation.user_exists ? (
        <ExistingUser token={token} invitation={invitation} />
      ) : (
        <NewUser token={token} invitation={invitation} />
      )}
    </div>
  )
}

/** Acepta la invitación, deja la sesión iniciada y lleva a la organización. */
function useAcceptInvitation(token: string, invitation: InvitationPreview) {
  const queryClient = useQueryClient()
  const navigate = useNavigate()

  return useMutation({
    mutationFn: async (body: InvitationAccept) =>
      (await InvitationsService.acceptInvitation({ path: { token }, body }))
        .data,
    onSuccess: async (data) => {
      localStorage.setItem("access_token", data.access_token)
      await queryClient.invalidateQueries()
      navigate({
        to: "/$orgSlug/admin",
        params: { orgSlug: invitation.organization_slug },
      })
    },
  })
}

function ExistingUser({ token, invitation }: InvitationContentProps) {
  const { user, logout } = useAuth()
  const mutation = useAcceptInvitation(token, invitation)
  const here = `/invitacion?token=${encodeURIComponent(token)}`

  if (!isLoggedIn()) {
    return (
      <div className="flex flex-col gap-4">
        <p className="text-center text-sm text-muted-foreground">
          Ya tenés una cuenta. Ingresá para aceptar la invitación.
        </p>
        <Button asChild>
          <RouterLink
            to="/login"
            search={{ redirect: here, email: invitation.email }}
          >
            Ingresar con {invitation.email}
          </RouterLink>
        </Button>
      </div>
    )
  }

  const otherAccount =
    user && user.email.toLowerCase() !== invitation.email.toLowerCase()

  return (
    <div className="flex flex-col gap-4">
      {otherAccount && (
        <p className="text-center text-sm text-muted-foreground">
          Ahora estás con <strong>{user.email}</strong>.
        </p>
      )}
      {mutation.isError && (
        <Alert variant="destructive">
          <AlertDescription>
            {extractErrorMessage(mutation.error)}
          </AlertDescription>
        </Alert>
      )}
      <LoadingButton
        loading={mutation.isPending}
        onClick={() => mutation.mutate({})}
      >
        Aceptar invitación
      </LoadingButton>
      {otherAccount && (
        <Button
          variant="outline"
          onClick={() => logout({ redirect: here, email: invitation.email })}
        >
          Ingresar con {invitation.email}
        </Button>
      )}
    </div>
  )
}

const newUserSchema = z
  .object({
    full_name: z
      .string()
      .trim()
      .min(1, { message: "Ingresá tu nombre y apellido" })
      .max(255),
    password: z
      .string()
      .min(1, { message: "Ingresá una contraseña" })
      .min(8, {
        message: "La contraseña tiene que tener al menos 8 caracteres",
      })
      .max(128),
    confirm_password: z.string().min(1, { message: "Repetí la contraseña" }),
  })
  .refine((data) => data.password === data.confirm_password, {
    message: "Las contraseñas no coinciden",
    path: ["confirm_password"],
  })

type NewUserForm = z.infer<typeof newUserSchema>

function NewUser({ token, invitation }: InvitationContentProps) {
  const mutation = useAcceptInvitation(token, invitation)
  const form = useForm<NewUserForm>({
    resolver: zodResolver(newUserSchema),
    mode: "onSubmit",
    criteriaMode: "all",
    defaultValues: { full_name: "", password: "", confirm_password: "" },
  })

  const onSubmit = ({ full_name, password }: NewUserForm) => {
    mutation.mutate({ full_name, password })
  }

  return (
    <Form {...form}>
      <form
        noValidate
        onSubmit={form.handleSubmit(onSubmit)}
        className="grid gap-4"
        aria-label="Crear tu cuenta"
      >
        <p className="text-center text-sm text-muted-foreground">
          Creá tu cuenta para aceptar la invitación.
        </p>

        <FormField
          control={form.control}
          name="full_name"
          render={({ field }) => (
            <FormItem>
              <FormLabel>Nombre y apellido</FormLabel>
              <FormControl>
                <Input autoComplete="name" {...field} />
              </FormControl>
              <FormMessage className="text-xs" />
            </FormItem>
          )}
        />

        <FormField
          control={form.control}
          name="password"
          render={({ field }) => (
            <FormItem>
              <FormLabel>Contraseña</FormLabel>
              <FormControl>
                <PasswordInput
                  autoComplete="new-password"
                  placeholder="Al menos 8 caracteres"
                  {...field}
                />
              </FormControl>
              <FormMessage className="text-xs" />
            </FormItem>
          )}
        />

        <FormField
          control={form.control}
          name="confirm_password"
          render={({ field }) => (
            <FormItem>
              <FormLabel>Repetí la contraseña</FormLabel>
              <FormControl>
                <PasswordInput
                  autoComplete="new-password"
                  placeholder="Contraseña"
                  {...field}
                />
              </FormControl>
              <FormMessage className="text-xs" />
            </FormItem>
          )}
        />

        {mutation.isError && (
          <Alert variant="destructive">
            <AlertDescription>
              {extractErrorMessage(mutation.error)}
            </AlertDescription>
          </Alert>
        )}

        <LoadingButton type="submit" loading={mutation.isPending}>
          Aceptar invitación
        </LoadingButton>
      </form>
    </Form>
  )
}

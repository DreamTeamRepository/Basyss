import { zodResolver } from "@hookform/resolvers/zod"
import {
  createFileRoute,
  Link as RouterLink,
  redirect,
} from "@tanstack/react-router"
import { useForm } from "react-hook-form"
import { z } from "zod"

import type { Body_login_login_access_token as AccessToken } from "@/client"
import { AuthLayout } from "@/components/Common/AuthLayout"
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
import useAuth, { isLoggedIn } from "@/hooks/useAuth"
import { useEmailsEnabled } from "@/hooks/usePublicSettings"
import { safeRedirect } from "@/lib/redirect"

const formSchema = z.object({
  username: z.email({ message: "El email no es válido" }),
  password: z
    .string()
    .min(1, { message: "Ingresá tu contraseña" })
    .min(8, { message: "La contraseña tiene al menos 8 caracteres" }),
}) satisfies z.ZodType<AccessToken>

type FormData = z.infer<typeof formSchema>

const searchSchema = z.object({
  /** Ruta interna a la que volver después de ingresar. */
  redirect: z.string().optional().catch(undefined),
  /** Email con el que completar el formulario, por ejemplo desde una invitación. */
  email: z.string().optional().catch(undefined),
})

export const Route = createFileRoute("/login")({
  component: Login,
  validateSearch: searchSchema,
  beforeLoad: async ({ search }) => {
    if (isLoggedIn()) {
      throw redirect({
        href: safeRedirect(search.redirect) ?? "/inicio",
      })
    }
  },
  head: () => ({
    meta: [
      {
        title: "Ingresar · Basyss",
      },
    ],
  }),
})

function Login() {
  const { loginMutation } = useAuth()
  // Sin email no se ofrece recuperar la contraseña (la cambia el administrador)
  const emailsEnabled = useEmailsEnabled()
  const search = Route.useSearch()
  const form = useForm<FormData>({
    resolver: zodResolver(formSchema),
    mode: "onSubmit",
    criteriaMode: "all",
    defaultValues: {
      username: search.email ?? "",
      password: "",
    },
  })

  const onSubmit = (data: FormData) => {
    if (loginMutation.isPending) return
    loginMutation.mutate({
      ...data,
      redirectTo: safeRedirect(search.redirect),
    })
  }

  return (
    <AuthLayout>
      <Form {...form}>
        <form
          noValidate
          onSubmit={form.handleSubmit(onSubmit)}
          className="flex flex-col gap-6"
        >
          <div className="flex flex-col items-center gap-2 text-center">
            <h1 className="text-2xl font-bold">Ingresá a tu cuenta</h1>
          </div>

          <div className="grid gap-4">
            <FormField
              control={form.control}
              name="username"
              render={({ field }) => (
                <FormItem>
                  <FormLabel>Email</FormLabel>
                  <FormControl>
                    <Input
                      data-testid="email-input"
                      placeholder="nombre@ejemplo.com"
                      type="email"
                      {...field}
                    />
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
                  <div className="flex items-center">
                    <FormLabel>Contraseña</FormLabel>
                    {emailsEnabled && (
                      <RouterLink
                        to="/recover-password"
                        className="ml-auto text-sm underline-offset-4 hover:underline"
                      >
                        ¿Te olvidaste la contraseña?
                      </RouterLink>
                    )}
                  </div>
                  <FormControl>
                    <PasswordInput
                      data-testid="password-input"
                      placeholder="Contraseña"
                      {...field}
                    />
                  </FormControl>
                  <FormMessage className="text-xs" />
                </FormItem>
              )}
            />

            <LoadingButton type="submit" loading={loginMutation.isPending}>
              Ingresar
            </LoadingButton>
          </div>

          <p className="text-center text-sm text-muted-foreground">
            Para tener una cuenta, pedile una invitación al administrador de tu
            organización.
          </p>
        </form>
      </Form>
    </AuthLayout>
  )
}

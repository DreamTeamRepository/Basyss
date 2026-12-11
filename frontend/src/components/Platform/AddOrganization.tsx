import { zodResolver } from "@hookform/resolvers/zod"
import { useMutation, useQueryClient } from "@tanstack/react-query"
import { AxiosError } from "axios"
import { Plus } from "lucide-react"
import { useState } from "react"
import { useForm } from "react-hook-form"
import { z } from "zod"

import { type OrganizationCreate, OrganizationsService } from "@/client"
import {
  type CityValue,
  LocalityPicker,
  NO_CITY,
} from "@/components/Common/LocalityPicker"
import { Button } from "@/components/ui/button"
import { Checkbox } from "@/components/ui/checkbox"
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
  FormDescription,
  FormField,
  FormItem,
  FormLabel,
  FormMessage,
} from "@/components/ui/form"
import { Input } from "@/components/ui/input"
import { LoadingButton } from "@/components/ui/loading-button"
import useCustomToast from "@/hooks/useCustomToast"
import {
  RESERVED_SLUGS,
  SLUG_MAX_LENGTH,
  SLUG_PATTERN,
  slugify,
} from "@/lib/slug"
import { extractErrorMessage, handleError } from "@/utils"

const formSchema = z.object({
  name: z
    .string()
    .trim()
    .min(1, { message: "Ingresá el nombre" })
    .max(255, { message: "El nombre es demasiado largo" }),
  slug: z
    .string()
    .min(2, { message: "Tiene que tener al menos 2 caracteres" })
    .max(SLUG_MAX_LENGTH, {
      message: `Tiene que tener hasta ${SLUG_MAX_LENGTH} caracteres`,
    })
    .regex(SLUG_PATTERN, {
      message:
        "Solo minúsculas, números y guiones (sin guion al principio ni al final)",
    })
    .refine((slug) => !RESERVED_SLUGS.has(slug), {
      message: "Ese identificador está reservado. Elegí otro.",
    }),
  admin_email: z.union([
    z.literal(""),
    z.email({ message: "El email no es válido" }),
  ]),
  is_demo: z.boolean(),
})

type FormData = z.infer<typeof formSchema>

/**
 * El campo al que corresponde un error del backend: 409 es el identificador repetido
 * y 422 trae el campo en `loc` (identificador inválido o reservado, email inválido).
 */
const fieldWithError = (error: Error): keyof FormData | undefined => {
  if (!(error instanceof AxiosError)) return undefined
  if (error.response?.status === 409) return "slug"
  if (error.response?.status !== 422) return undefined
  const data: unknown = error.response.data
  if (typeof data !== "object" || data === null || !("detail" in data)) {
    return undefined
  }
  const detail: unknown = data.detail
  if (!Array.isArray(detail)) return undefined
  const loc: unknown = detail[0]?.loc
  const field = Array.isArray(loc) ? loc[loc.length - 1] : undefined
  return field === "name" || field === "slug" || field === "admin_email"
    ? field
    : undefined
}

const AddOrganization = () => {
  const [isOpen, setIsOpen] = useState(false)
  // Mientras no lo toque a mano, el identificador sigue al nombre.
  const [slugTouched, setSlugTouched] = useState(false)
  // La ciudad es opcional al crearla: la puede cargar después su administrador.
  const [city, setCity] = useState<CityValue>(NO_CITY)
  const [cityError, setCityError] = useState<string>()
  const queryClient = useQueryClient()
  const { showSuccessToast, showErrorToast } = useCustomToast()

  const form = useForm<FormData>({
    resolver: zodResolver(formSchema),
    mode: "onSubmit",
    criteriaMode: "all",
    defaultValues: { name: "", slug: "", admin_email: "", is_demo: false },
  })

  const mutation = useMutation({
    mutationFn: (data: OrganizationCreate) =>
      OrganizationsService.createOrganization({ body: data }),
    onSuccess: (_response, data) => {
      showSuccessToast(
        data.admin_email
          ? `Organización creada. Le enviamos la invitación a ${data.admin_email}`
          : "Organización creada",
      )
      form.reset()
      setSlugTouched(false)
      setCity(NO_CITY)
      setIsOpen(false)
    },
    onError: (error) => {
      // 422 con un texto (no de un campo): la ciudad que rechazó el servidor.
      if (
        error instanceof AxiosError &&
        error.response?.status === 422 &&
        typeof error.response.data?.detail === "string"
      ) {
        setCityError(extractErrorMessage(error))
        return
      }
      const field = fieldWithError(error)
      if (field) {
        form.setError(field, { message: extractErrorMessage(error) })
        return
      }
      handleError.call(showErrorToast, error)
    },
    onSettled: () => {
      queryClient.invalidateQueries({ queryKey: ["organizations"] })
      queryClient.invalidateQueries({ queryKey: ["myOrganizations"] })
    },
  })

  const onSubmit = ({ name, slug, admin_email, is_demo }: FormData) => {
    if (city.province_code && !city.city_code) {
      setCityError("Elegí la ciudad o quitá la provincia")
      return
    }
    mutation.mutate({
      name,
      slug,
      admin_email: admin_email || null,
      is_demo,
      ...city,
    })
  }

  const onOpenChange = (open: boolean) => {
    setIsOpen(open)
    if (!open) {
      form.reset()
      setSlugTouched(false)
      setCity(NO_CITY)
      setCityError(undefined)
    }
  }

  return (
    <Dialog open={isOpen} onOpenChange={onOpenChange}>
      <DialogTrigger asChild>
        <Button>
          <Plus />
          Nueva organización
        </Button>
      </DialogTrigger>
      <DialogContent className="sm:max-w-lg">
        <DialogHeader>
          <DialogTitle>Nueva organización</DialogTitle>
          <DialogDescription>
            Una liga, una asociación o un club que organiza torneos.
          </DialogDescription>
        </DialogHeader>
        <Form {...form}>
          <form noValidate onSubmit={form.handleSubmit(onSubmit)}>
            <div className="grid gap-4 py-4">
              <FormField
                control={form.control}
                name="name"
                render={({ field }) => (
                  <FormItem>
                    <FormLabel>
                      Nombre <span className="text-destructive">*</span>
                    </FormLabel>
                    <FormControl>
                      <Input
                        placeholder="Liga Regional de Básquet"
                        {...field}
                        onChange={(event) => {
                          field.onChange(event)
                          if (!slugTouched) {
                            form.setValue("slug", slugify(event.target.value), {
                              shouldValidate: form.formState.isSubmitted,
                            })
                          }
                        }}
                        required
                      />
                    </FormControl>
                    <FormMessage />
                  </FormItem>
                )}
              />

              <FormField
                control={form.control}
                name="slug"
                render={({ field }) => (
                  <FormItem>
                    <FormLabel>
                      Identificador <span className="text-destructive">*</span>
                    </FormLabel>
                    <FormControl>
                      <Input
                        placeholder="liga-regional"
                        autoCapitalize="none"
                        spellCheck={false}
                        {...field}
                        onChange={(event) => {
                          field.onChange(event)
                          // Si lo borra entero, vuelve a seguir al nombre.
                          setSlugTouched(event.target.value !== "")
                        }}
                        required
                      />
                    </FormControl>
                    <FormDescription>
                      Va en la dirección: /{field.value || "identificador"}.
                      Solo minúsculas, números y guiones.
                    </FormDescription>
                    <FormMessage />
                  </FormItem>
                )}
              />

              <LocalityPicker
                value={city}
                onChange={(value) => {
                  setCity(value)
                  setCityError(undefined)
                }}
                error={cityError}
              />

              <FormField
                control={form.control}
                name="admin_email"
                render={({ field }) => (
                  <FormItem>
                    <FormLabel>Email del primer administrador</FormLabel>
                    <FormControl>
                      <Input
                        placeholder="nombre@ejemplo.com"
                        type="email"
                        {...field}
                      />
                    </FormControl>
                    <FormDescription>
                      Opcional. Le llega una invitación como Administrador.
                    </FormDescription>
                    <FormMessage />
                  </FormItem>
                )}
              />

              <FormField
                control={form.control}
                name="is_demo"
                render={({ field }) => (
                  <FormItem className="flex items-start gap-3 space-y-0">
                    <FormControl>
                      <Checkbox
                        checked={field.value}
                        onCheckedChange={field.onChange}
                      />
                    </FormControl>
                    <div className="grid gap-1">
                      <FormLabel className="font-normal">
                        Organización de demo
                      </FormLabel>
                      <FormDescription>
                        Con datos de ejemplo: sus páginas públicas lo avisan y
                        no cuenta para la carrera de nadie fuera de ella.
                      </FormDescription>
                    </div>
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
                Crear
              </LoadingButton>
            </DialogFooter>
          </form>
        </Form>
      </DialogContent>
    </Dialog>
  )
}

export default AddOrganization

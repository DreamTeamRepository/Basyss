import { zodResolver } from "@hookform/resolvers/zod"
import { useMutation, useQueryClient } from "@tanstack/react-query"
import { Pencil, Plus } from "lucide-react"
import { useState } from "react"
import { useForm } from "react-hook-form"
import { z } from "zod"

import {
  CategoriesService,
  type CategoryCreate,
  type CategoryGender,
  type CategoryPublic,
} from "@/client"
import { httpStatus, validationField } from "@/components/People/errors"
import { Required } from "@/components/People/IdentityFields"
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
  FormDescription,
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
import {
  CATEGORY_GENDER_LABELS,
  CATEGORY_GENDERS,
  MAX_AGE,
} from "@/lib/competition"
import { extractErrorMessage, handleError } from "@/utils"
import { categoriesKey } from "./queries"

const isAge = (value: string) =>
  /^\d+$/.test(value) && Number(value) >= 1 && Number(value) <= MAX_AGE

const ageSchema = z
  .string()
  .trim()
  .refine((value) => value === "" || isAge(value), {
    message: `Escribí una edad entre 1 y ${MAX_AGE}, o dejalo vacío`,
  })

const formSchema = z
  .object({
    name: z
      .string()
      .trim()
      .min(1, { message: "Escribí un nombre, por ejemplo U13 femenino" })
      .max(100, { message: "Usá hasta 100 caracteres" }),
    gender: z
      .string()
      .refine((value) => value !== "", { message: "Elegí la rama" }),
    min_age: ageSchema,
    max_age: ageSchema,
  })
  .refine(
    ({ min_age, max_age }) =>
      !isAge(min_age) || !isAge(max_age) || Number(max_age) >= Number(min_age),
    {
      message: "La edad máxima no puede ser menor que la mínima",
      path: ["max_age"],
    },
  )

type FormData = z.infer<typeof formSchema>

const FIELDS = [
  "name",
  "gender",
  "min_age",
  "max_age",
] as const satisfies readonly (keyof FormData)[]

const toForm = (category?: CategoryPublic): FormData => ({
  name: category?.name ?? "",
  gender: category?.gender ?? "",
  min_age: category?.min_age?.toString() ?? "",
  max_age: category?.max_age?.toString() ?? "",
})

const toAge = (value: string) => (value ? Number(value) : null)

interface CategoryDialogProps {
  orgSlug: string
  /** Sin categoría, el diálogo crea una nueva. */
  category?: CategoryPublic
}

/** Alta o edición de una categoría, con su botón. */
const CategoryDialog = ({ orgSlug, category }: CategoryDialogProps) => {
  const [isOpen, setIsOpen] = useState(false)
  const queryClient = useQueryClient()
  const { showSuccessToast, showErrorToast } = useCustomToast()
  const editing = Boolean(category)

  const form = useForm<FormData>({
    resolver: zodResolver(formSchema),
    // Valida al enviar: si los errores aparecen al salir de un campo, el formulario se
    // reacomoda y se pierde el clic que el usuario estaba haciendo.
    mode: "onSubmit",
    criteriaMode: "all",
    defaultValues: toForm(category),
  })

  const mutation = useMutation({
    mutationFn: async (body: CategoryCreate) =>
      category
        ? (
            await CategoriesService.updateCategory({
              path: { org_slug: orgSlug, category_id: category.id },
              body,
            })
          ).data
        : (
            await CategoriesService.createCategory({
              path: { org_slug: orgSlug },
              body,
            })
          ).data,
    onSuccess: (saved) => {
      showSuccessToast(
        editing
          ? `Guardaste la categoría ${saved.name}`
          : `Creaste la categoría ${saved.name}`,
      )
      setIsOpen(false)
    },
    onError: (error) => {
      // 409: el nombre ya existe. 422 o 400: un dato que el backend rechazó.
      const field =
        httpStatus(error) === 409
          ? "name"
          : httpStatus(error) === 400
            ? "max_age"
            : validationField(error, FIELDS)
      if (field) {
        form.setError(field, { message: extractErrorMessage(error) })
        return
      }
      handleError.call(showErrorToast, error)
    },
    onSettled: () => {
      queryClient.invalidateQueries({ queryKey: categoriesKey(orgSlug) })
    },
  })

  const onSubmit = (data: FormData) => {
    mutation.mutate({
      name: data.name,
      // El esquema ya exige la rama.
      gender: data.gender as CategoryGender,
      min_age: toAge(data.min_age),
      max_age: toAge(data.max_age),
    })
  }

  const onOpenChange = (open: boolean) => {
    setIsOpen(open)
    // Al abrir arranca de cero o con los datos actuales, aunque hayan cambiado.
    if (open) form.reset(toForm(category))
  }

  return (
    <Dialog open={isOpen} onOpenChange={onOpenChange}>
      <DialogTrigger asChild>
        {category ? (
          <Button
            variant="ghost"
            size="sm"
            aria-label={`Editar la categoría ${category.name}`}
          >
            <Pencil aria-hidden />
            Editar
          </Button>
        ) : (
          <Button>
            <Plus aria-hidden />
            Nueva categoría
          </Button>
        )}
      </DialogTrigger>
      <DialogContent className="sm:max-w-md">
        <DialogHeader>
          <DialogTitle>
            {editing ? "Editar categoría" : "Nueva categoría"}
          </DialogTitle>
          <DialogDescription>
            La división de los torneos por edad, nivel y rama. El nivel
            (Primera, U13) va en el nombre; sin límite de edad, dejá las edades
            vacías.
          </DialogDescription>
        </DialogHeader>
        <Form {...form}>
          <form onSubmit={form.handleSubmit(onSubmit)} noValidate>
            <div className="grid gap-4 py-4">
              <FormField
                control={form.control}
                name="name"
                render={({ field }) => (
                  <FormItem>
                    <FormLabel>
                      Nombre <Required />
                    </FormLabel>
                    <FormControl>
                      <Input autoComplete="off" {...field} />
                    </FormControl>
                    <FormMessage />
                  </FormItem>
                )}
              />
              <FormField
                control={form.control}
                name="gender"
                render={({ field }) => (
                  <FormItem>
                    <FormLabel>
                      Rama <Required />
                    </FormLabel>
                    <Select value={field.value} onValueChange={field.onChange}>
                      <FormControl>
                        <SelectTrigger className="w-full sm:w-48">
                          <SelectValue placeholder="Elegí una" />
                        </SelectTrigger>
                      </FormControl>
                      <SelectContent>
                        {CATEGORY_GENDERS.map((gender) => (
                          <SelectItem key={gender} value={gender}>
                            {CATEGORY_GENDER_LABELS[gender]}
                          </SelectItem>
                        ))}
                      </SelectContent>
                    </Select>
                    <FormMessage />
                  </FormItem>
                )}
              />
              <div className="grid gap-4 sm:grid-cols-2">
                <FormField
                  control={form.control}
                  name="min_age"
                  render={({ field }) => (
                    <FormItem className="content-start">
                      <FormLabel>Edad mínima</FormLabel>
                      <FormControl>
                        <Input
                          inputMode="numeric"
                          autoComplete="off"
                          {...field}
                        />
                      </FormControl>
                      <FormDescription>
                        Por ejemplo, 35 para Maxi +35.
                      </FormDescription>
                      <FormMessage />
                    </FormItem>
                  )}
                />
                <FormField
                  control={form.control}
                  name="max_age"
                  render={({ field }) => (
                    <FormItem className="content-start">
                      <FormLabel>Edad máxima</FormLabel>
                      <FormControl>
                        <Input
                          inputMode="numeric"
                          autoComplete="off"
                          {...field}
                        />
                      </FormControl>
                      <FormDescription>
                        Por ejemplo, 13 para U13.
                      </FormDescription>
                      <FormMessage />
                    </FormItem>
                  )}
                />
              </div>
            </div>

            <DialogFooter>
              <DialogClose asChild>
                <Button variant="outline" disabled={mutation.isPending}>
                  Cancelar
                </Button>
              </DialogClose>
              <LoadingButton type="submit" loading={mutation.isPending}>
                {editing ? "Guardar" : "Crear"}
              </LoadingButton>
            </DialogFooter>
          </form>
        </Form>
      </DialogContent>
    </Dialog>
  )
}

export default CategoryDialog

import { zodResolver } from "@hookform/resolvers/zod"
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import { Link as RouterLink, useNavigate } from "@tanstack/react-router"
import { Pencil, Plus } from "lucide-react"
import { useState } from "react"
import { useForm } from "react-hook-form"
import { z } from "zod"

import {
  type TournamentCreate,
  type TournamentDetail,
  TournamentsService,
} from "@/client"
import {
  categoriesQueryOptions,
  seasonsQueryOptions,
} from "@/components/Competition/queries"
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
import { extractErrorMessage, handleError } from "@/utils"
import { tournamentKey, tournamentsKey } from "./queries"

const formSchema = z.object({
  name: z
    .string()
    .trim()
    .min(1, { message: "Escribí un nombre, por ejemplo Apertura 2027" })
    .max(100, { message: "Usá hasta 100 caracteres" }),
  season_id: z.string().min(1, { message: "Elegí la temporada" }),
  category_id: z.string().min(1, { message: "Elegí la categoría" }),
})

type FormData = z.infer<typeof formSchema>

const FIELDS = [
  "name",
  "season_id",
  "category_id",
] as const satisfies readonly (keyof FormData)[]

interface TournamentDialogProps {
  orgSlug: string
  /** Sin torneo, el diálogo crea uno nuevo. */
  tournament?: TournamentDetail
  /** La temporada que se propone al crear (la del filtro de la lista). */
  defaultSeasonId?: string
}

/** Alta de un torneo (o edición de su nombre, temporada y categoría), con su botón. */
const TournamentDialog = ({
  orgSlug,
  tournament,
  defaultSeasonId,
}: TournamentDialogProps) => {
  const [isOpen, setIsOpen] = useState(false)
  const queryClient = useQueryClient()
  const navigate = useNavigate()
  const { showSuccessToast, showErrorToast } = useCustomToast()
  const editing = Boolean(tournament)

  const seasons = useQuery({ ...seasonsQueryOptions(orgSlug), enabled: isOpen })
  const categories = useQuery({
    ...categoriesQueryOptions(orgSlug),
    enabled: isOpen,
  })
  const seasonList = seasons.data?.data ?? []
  const categoryList = categories.data?.data ?? []

  const toForm = (): FormData => ({
    name: tournament?.name ?? "",
    season_id: tournament?.season.id ?? defaultSeasonId ?? "",
    category_id: tournament?.category.id ?? "",
  })

  const form = useForm<FormData>({
    resolver: zodResolver(formSchema),
    // Valida al enviar: si los errores aparecen al salir de un campo, el formulario se
    // reacomoda y se pierde el clic que el usuario estaba haciendo.
    mode: "onSubmit",
    criteriaMode: "all",
    defaultValues: toForm(),
  })

  const mutation = useMutation({
    mutationFn: async (body: TournamentCreate) =>
      tournament
        ? (
            await TournamentsService.updateTournament({
              path: { org_slug: orgSlug, tournament_id: tournament.id },
              body,
            })
          ).data
        : (
            await TournamentsService.createTournament({
              path: { org_slug: orgSlug },
              body,
            })
          ).data,
    onSuccess: (saved) => {
      queryClient.setQueryData(tournamentKey(orgSlug, saved.id), saved)
      setIsOpen(false)
      if (editing) {
        showSuccessToast(`Guardaste el torneo ${saved.name}`)
        return
      }
      showSuccessToast(`Creaste el torneo ${saved.name}`)
      navigate({
        to: "/$orgSlug/admin/torneos/$tournamentId",
        params: { orgSlug, tournamentId: saved.id },
      })
    },
    onError: (error) => {
      // 409: ya hay un torneo con ese nombre en la temporada y categoría.
      const field =
        httpStatus(error) === 409 ? "name" : validationField(error, FIELDS)
      if (field) {
        form.setError(field, { message: extractErrorMessage(error) })
        return
      }
      handleError.call(showErrorToast, error)
    },
    onSettled: () => {
      queryClient.invalidateQueries({ queryKey: tournamentsKey(orgSlug) })
    },
  })

  const onOpenChange = (open: boolean) => {
    setIsOpen(open)
    if (open) form.reset(toForm())
  }

  const loaded = seasons.isSuccess && categories.isSuccess
  const missing = loaded
    ? seasonList.length === 0
      ? "season"
      : categoryList.length === 0
        ? "category"
        : null
    : null

  return (
    <Dialog open={isOpen} onOpenChange={onOpenChange}>
      <DialogTrigger asChild>
        {tournament ? (
          <Button variant="outline" size="sm">
            <Pencil aria-hidden />
            Editar
          </Button>
        ) : (
          <Button>
            <Plus aria-hidden />
            Nuevo torneo
          </Button>
        )}
      </DialogTrigger>
      <DialogContent className="max-h-[90vh] overflow-y-auto sm:max-w-lg">
        <DialogHeader>
          <DialogTitle>
            {editing ? "Editar torneo" : "Nuevo torneo"}
          </DialogTitle>
          <DialogDescription>
            {editing
              ? "El nombre, la temporada y la categoría. El reglamento se cambia en su pestaña."
              : "Arranca con el reglamento FIBA; después cambiás solo lo que tu liga hace distinto."}
          </DialogDescription>
        </DialogHeader>

        {missing ? (
          <div className="flex flex-col gap-3 py-4 text-sm">
            <p>
              {missing === "season"
                ? "Para crear un torneo, primero creá la temporada en la que se juega."
                : "Para crear un torneo, primero creá su categoría, por ejemplo Primera masculino."}
            </p>
            <Button variant="outline" className="w-fit" asChild>
              {missing === "season" ? (
                <RouterLink
                  to="/$orgSlug/admin/temporadas"
                  params={{ orgSlug }}
                >
                  Ir a Temporadas
                </RouterLink>
              ) : (
                <RouterLink
                  to="/$orgSlug/admin/categorias"
                  params={{ orgSlug }}
                >
                  Ir a Categorías
                </RouterLink>
              )}
            </Button>
          </div>
        ) : (
          <Form {...form}>
            <form
              noValidate
              onSubmit={form.handleSubmit((data) => mutation.mutate(data))}
            >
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
                <div className="grid gap-4 sm:grid-cols-2">
                  <FormField
                    control={form.control}
                    name="season_id"
                    render={({ field }) => (
                      <FormItem className="content-start">
                        <FormLabel>
                          Temporada <Required />
                        </FormLabel>
                        <Select
                          value={field.value}
                          onValueChange={field.onChange}
                          disabled={!loaded}
                        >
                          <FormControl>
                            <SelectTrigger className="w-full">
                              <SelectValue placeholder="Elegí una" />
                            </SelectTrigger>
                          </FormControl>
                          <SelectContent>
                            {seasonList.map((season) => (
                              <SelectItem key={season.id} value={season.id}>
                                {season.name}
                              </SelectItem>
                            ))}
                          </SelectContent>
                        </Select>
                        <FormMessage />
                      </FormItem>
                    )}
                  />
                  <FormField
                    control={form.control}
                    name="category_id"
                    render={({ field }) => (
                      <FormItem className="content-start">
                        <FormLabel>
                          Categoría <Required />
                        </FormLabel>
                        <Select
                          value={field.value}
                          onValueChange={field.onChange}
                          disabled={!loaded}
                        >
                          <FormControl>
                            <SelectTrigger className="w-full">
                              <SelectValue placeholder="Elegí una" />
                            </SelectTrigger>
                          </FormControl>
                          <SelectContent>
                            {categoryList.map((category) => (
                              <SelectItem key={category.id} value={category.id}>
                                {category.name}
                              </SelectItem>
                            ))}
                          </SelectContent>
                        </Select>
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
        )}
      </DialogContent>
    </Dialog>
  )
}

export default TournamentDialog

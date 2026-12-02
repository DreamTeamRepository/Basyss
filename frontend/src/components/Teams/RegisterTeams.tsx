import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import { Link as RouterLink } from "@tanstack/react-router"
import { Plus } from "lucide-react"
import { type FormEvent, useState } from "react"

import { RegistrationsService } from "@/client"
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
import { Label } from "@/components/ui/label"
import { LoadingButton } from "@/components/ui/loading-button"
import { Skeleton } from "@/components/ui/skeleton"
import useCustomToast from "@/hooks/useCustomToast"
import { handleError } from "@/utils"
import { teamsKey, teamsQueryOptions } from "./queries"

interface RegisterTeamsProps {
  orgSlug: string
  tournamentId: string
  tournamentName: string
  /** Los equipos que ya están inscriptos: no se ofrecen. */
  registeredTeamIds: Set<string>
}

const teamsLabel = (count: number) =>
  count === 1 ? "1 equipo" : `${count} equipos`

/** Inscribir uno o varios equipos de la organización en el torneo. */
const RegisterTeams = ({
  orgSlug,
  tournamentId,
  tournamentName,
  registeredTeamIds,
}: RegisterTeamsProps) => {
  const [isOpen, setIsOpen] = useState(false)
  const [selected, setSelected] = useState<string[]>([])
  const [showMissing, setShowMissing] = useState(false)
  const queryClient = useQueryClient()
  const { showSuccessToast, showErrorToast } = useCustomToast()
  const teams = useQuery({ ...teamsQueryOptions(orgSlug), enabled: isOpen })

  const available = (teams.data?.data ?? []).filter(
    (team) => !registeredTeamIds.has(team.id),
  )

  const mutation = useMutation({
    mutationFn: async (teamIds: string[]) =>
      (
        await RegistrationsService.createRegistrations({
          path: { org_slug: orgSlug, tournament_id: tournamentId },
          body: { team_ids: teamIds },
        })
      ).data,
    onSuccess: (created) => {
      showSuccessToast(
        created.count === 1
          ? `Inscribiste a ${created.data[0].team.name} en ${tournamentName}`
          : `Inscribiste ${teamsLabel(created.count)} en ${tournamentName}`,
      )
      setIsOpen(false)
    },
    onError: handleError.bind(showErrorToast),
    onSettled: () => {
      // Las inscripciones cuelgan de la clave de los equipos.
      queryClient.invalidateQueries({ queryKey: teamsKey(orgSlug) })
    },
  })

  const onOpenChange = (open: boolean) => {
    setIsOpen(open)
    if (open) {
      setSelected([])
      setShowMissing(false)
    }
  }

  const toggle = (teamId: string, checked: boolean) => {
    setShowMissing(false)
    setSelected((current) =>
      checked
        ? [...current, teamId]
        : current.filter((selectedId) => selectedId !== teamId),
    )
  }

  const allSelected =
    available.length > 0 && selected.length === available.length

  const onSubmit = (event: FormEvent) => {
    event.preventDefault()
    if (selected.length === 0) {
      setShowMissing(true)
      return
    }
    mutation.mutate(selected)
  }

  return (
    <Dialog open={isOpen} onOpenChange={onOpenChange}>
      <DialogTrigger asChild>
        <Button>
          <Plus aria-hidden />
          Inscribir equipos
        </Button>
      </DialogTrigger>
      <DialogContent className="flex max-h-[90vh] flex-col sm:max-w-md">
        <DialogHeader>
          <DialogTitle>Inscribir equipos</DialogTitle>
          <DialogDescription>
            Elegí los equipos de la organización que juegan {tournamentName}.
          </DialogDescription>
        </DialogHeader>

        {teams.isPending ? (
          <div className="flex flex-col gap-2 py-2" aria-busy="true">
            <span className="sr-only">Cargando…</span>
            <Skeleton className="h-8 w-full" />
            <Skeleton className="h-8 w-full" />
            <Skeleton className="h-8 w-full" />
          </div>
        ) : available.length === 0 ? (
          <div className="flex flex-col gap-4">
            <p className="text-sm text-muted-foreground">
              {teams.data?.count
                ? "Todos los equipos de la organización ya están inscriptos."
                : "La organización todavía no tiene equipos."}{" "}
              Para sumar uno, cargalo en{" "}
              <RouterLink
                to="/$orgSlug/admin/equipos"
                params={{ orgSlug }}
                className="font-medium text-foreground underline underline-offset-4"
              >
                Equipos
              </RouterLink>
              .
            </p>
            <DialogFooter>
              <DialogClose asChild>
                <Button variant="outline">Listo</Button>
              </DialogClose>
            </DialogFooter>
          </div>
        ) : (
          <form
            noValidate
            onSubmit={onSubmit}
            className="flex min-h-0 flex-col gap-3"
          >
            <div className="flex min-h-0 flex-col gap-2">
              <div className="flex items-center justify-between gap-2">
                {/* El nombre del grupo lo da la leyenda (oculta); este es el rótulo visible. */}
                <p className="text-sm font-medium" aria-hidden>
                  Equipos sin inscribir
                </p>
                <Button
                  type="button"
                  variant="ghost"
                  size="sm"
                  onClick={() => {
                    setShowMissing(false)
                    setSelected(
                      allSelected ? [] : available.map((team) => team.id),
                    )
                  }}
                >
                  {allSelected ? "Ninguno" : "Todos"}
                </Button>
              </div>
              <fieldset
                className="flex min-h-0 flex-col"
                aria-describedby={showMissing ? "register-missing" : undefined}
              >
                <legend className="sr-only">Equipos sin inscribir</legend>
                <ul className="min-h-0 divide-y overflow-y-auto rounded-lg border">
                  {available.map((team) => {
                    const id = `register-${team.id}`
                    return (
                      <li key={team.id}>
                        <Label
                          htmlFor={id}
                          className="flex min-h-11 cursor-pointer items-center gap-3 px-3 py-2 font-normal hover:bg-accent/50"
                        >
                          <Checkbox
                            id={id}
                            checked={selected.includes(team.id)}
                            onCheckedChange={(value) =>
                              toggle(team.id, value === true)
                            }
                          />
                          <span className="min-w-0 flex-1 truncate">
                            {team.name}
                          </span>
                          <span className="text-xs font-semibold text-muted-foreground tabular">
                            {team.short_name}
                          </span>
                        </Label>
                      </li>
                    )
                  })}
                </ul>
              </fieldset>
            </div>
            {showMissing && (
              <p
                id="register-missing"
                role="alert"
                className="text-sm text-destructive"
              >
                Elegí al menos un equipo
              </p>
            )}
            <DialogFooter>
              <DialogClose asChild>
                <Button variant="outline" disabled={mutation.isPending}>
                  Cancelar
                </Button>
              </DialogClose>
              <LoadingButton type="submit" loading={mutation.isPending}>
                {selected.length
                  ? `Inscribir ${teamsLabel(selected.length)}`
                  : "Inscribir"}
              </LoadingButton>
            </DialogFooter>
          </form>
        )}
      </DialogContent>
    </Dialog>
  )
}

export default RegisterTeams

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import { Link as RouterLink } from "@tanstack/react-router"
import { UserCog, X } from "lucide-react"
import { useId, useState } from "react"

import {
  type TeamDelegatePublic,
  type TeamPublic,
  TeamsService,
} from "@/client"
import { membersQueryOptions } from "@/components/Organization/queries"
import { Button } from "@/components/ui/button"
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
  DialogTrigger,
} from "@/components/ui/dialog"
import { Label } from "@/components/ui/label"
import { LoadingButton } from "@/components/ui/loading-button"
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select"
import { Skeleton } from "@/components/ui/skeleton"
import useCustomToast from "@/hooks/useCustomToast"
import { handleError } from "@/utils"
import { delegateName, teamsKey } from "./queries"

interface TeamDelegatesProps {
  orgSlug: string
  team: TeamPublic
}

/**
 * Los delegados de un equipo: el administrador los elige entre los usuarios con
 * membresía de delegado en la organización, y los quita.
 */
const TeamDelegates = ({ orgSlug, team }: TeamDelegatesProps) => {
  const [isOpen, setIsOpen] = useState(false)
  const [userId, setUserId] = useState("")
  const selectId = useId()
  const queryClient = useQueryClient()
  const { showSuccessToast, showErrorToast } = useCustomToast()
  const members = useQuery({ ...membersQueryOptions(orgSlug), enabled: isOpen })

  const assigned = new Set(team.delegates.map((delegate) => delegate.user_id))
  // Una fila por usuario con membresía de delegado que todavía no delega este equipo.
  const candidates = (members.data?.data ?? []).filter(
    (member) => member.role === "delegate" && !assigned.has(member.user_id),
  )
  const hasDelegates = (members.data?.data ?? []).some(
    (member) => member.role === "delegate",
  )

  const invalidate = () =>
    queryClient.invalidateQueries({ queryKey: teamsKey(orgSlug) })

  const add = useMutation({
    mutationFn: async (user_id: string) =>
      (
        await TeamsService.addTeamDelegate({
          path: { org_slug: orgSlug, team_id: team.id },
          body: { user_id },
        })
      ).data,
    onSuccess: (saved) => {
      const added = saved.delegates.find((d) => d.user_id === userId)
      showSuccessToast(
        added
          ? `Asignaste a ${delegateName(added)} como delegado de ${team.name}`
          : `Asignaste un delegado a ${team.name}`,
      )
      setUserId("")
    },
    onError: handleError.bind(showErrorToast),
    onSettled: invalidate,
  })

  const remove = useMutation({
    mutationFn: (delegate: TeamDelegatePublic) =>
      TeamsService.removeTeamDelegate({
        path: {
          org_slug: orgSlug,
          team_id: team.id,
          user_id: delegate.user_id,
        },
      }),
    onSuccess: (_, delegate) =>
      showSuccessToast(
        `Quitaste a ${delegateName(delegate)} de los delegados de ${team.name}`,
      ),
    onError: handleError.bind(showErrorToast),
    onSettled: invalidate,
  })

  const onOpenChange = (open: boolean) => {
    setIsOpen(open)
    if (open) setUserId("")
  }

  return (
    <Dialog open={isOpen} onOpenChange={onOpenChange}>
      <DialogTrigger asChild>
        <Button
          variant="ghost"
          size="sm"
          aria-label={`Delegados de ${team.name}`}
        >
          <UserCog aria-hidden />
          <span className="hidden lg:inline">Delegados</span>
        </Button>
      </DialogTrigger>
      <DialogContent className="max-h-[90vh] overflow-y-auto sm:max-w-md">
        <DialogHeader>
          <DialogTitle>Delegados de {team.name}</DialogTitle>
          <DialogDescription>
            Representan al equipo y cargan su plantel en cada torneo.
          </DialogDescription>
        </DialogHeader>

        <section aria-label="Delegados asignados" className="py-2">
          {team.delegates.length === 0 ? (
            <p className="rounded-lg border border-dashed px-3 py-4 text-center text-sm text-muted-foreground">
              Todavía no tiene delegados.
            </p>
          ) : (
            <ul className="divide-y rounded-lg border">
              {team.delegates.map((delegate) => (
                <li
                  key={delegate.user_id}
                  className="flex items-center gap-3 px-3 py-2"
                >
                  <div className="min-w-0 flex-1">
                    <p className="truncate text-sm font-medium">
                      {delegateName(delegate)}
                    </p>
                    {delegate.full_name && (
                      <p className="truncate text-xs text-muted-foreground">
                        {delegate.email}
                      </p>
                    )}
                  </div>
                  <Button
                    variant="ghost"
                    size="sm"
                    aria-label={`Quitar a ${delegateName(delegate)}`}
                    disabled={remove.isPending}
                    onClick={() => remove.mutate(delegate)}
                  >
                    <X aria-hidden />
                    Quitar
                  </Button>
                </li>
              ))}
            </ul>
          )}
        </section>

        {members.isPending ? (
          <Skeleton className="h-9 w-full" />
        ) : candidates.length > 0 ? (
          <form
            noValidate
            className="flex flex-col gap-2"
            onSubmit={(event) => {
              event.preventDefault()
              if (userId) add.mutate(userId)
            }}
          >
            <Label htmlFor={selectId}>Asignar un delegado</Label>
            <div className="flex flex-col gap-2 sm:flex-row">
              <Select value={userId} onValueChange={setUserId}>
                <SelectTrigger id={selectId} className="w-full sm:flex-1">
                  <SelectValue placeholder="Elegí un delegado" />
                </SelectTrigger>
                {/* Que un email largo no saque la lista de la pantalla del celular. */}
                <SelectContent className="max-w-[calc(100vw-2rem)]">
                  {candidates.map((member) => (
                    <SelectItem
                      key={member.user_id}
                      value={member.user_id}
                      className="*:[span]:last:min-w-0"
                    >
                      <span className="truncate">
                        {member.full_name
                          ? `${member.full_name} · ${member.email}`
                          : member.email}
                      </span>
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
              <LoadingButton
                type="submit"
                loading={add.isPending}
                disabled={!userId}
              >
                Asignar
              </LoadingButton>
            </div>
          </form>
        ) : (
          <p className="text-sm text-muted-foreground">
            {hasDelegates
              ? "Todos los delegados de la organización ya delegan este equipo."
              : "No hay delegados en la organización."}{" "}
            Para sumar uno,{" "}
            <RouterLink
              to="/$orgSlug/miembros"
              params={{ orgSlug }}
              className="font-medium text-foreground underline underline-offset-4"
            >
              invitalo desde Miembros
            </RouterLink>{" "}
            con el rol Delegado.
          </p>
        )}

        <DialogFooter className="mt-2">
          <Button variant="outline" onClick={() => setIsOpen(false)}>
            Listo
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}

export default TeamDelegates

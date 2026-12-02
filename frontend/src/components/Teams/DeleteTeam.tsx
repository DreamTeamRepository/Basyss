import { useMutation, useQueryClient } from "@tanstack/react-query"
import { Trash2 } from "lucide-react"
import { useState } from "react"

import { type TeamPublic, TeamsService } from "@/client"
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
import { LoadingButton } from "@/components/ui/loading-button"
import useCustomToast from "@/hooks/useCustomToast"
import { extractErrorMessage } from "@/utils"
import { teamsKey } from "./queries"

interface DeleteTeamProps {
  orgSlug: string
  team: TeamPublic
}

const DeleteTeam = ({ orgSlug, team }: DeleteTeamProps) => {
  const [isOpen, setIsOpen] = useState(false)
  const queryClient = useQueryClient()
  const { showSuccessToast } = useCustomToast()

  const mutation = useMutation({
    mutationFn: () =>
      TeamsService.deleteTeam({
        path: { org_slug: orgSlug, team_id: team.id },
      }),
    onSuccess: () => {
      showSuccessToast(`Borraste el equipo ${team.name}`)
      setIsOpen(false)
    },
    onSettled: () => {
      queryClient.invalidateQueries({ queryKey: teamsKey(orgSlug) })
    },
  })

  const onOpenChange = (open: boolean) => {
    setIsOpen(open)
    if (open) mutation.reset()
  }

  return (
    <Dialog open={isOpen} onOpenChange={onOpenChange}>
      <DialogTrigger asChild>
        <Button
          variant="ghost"
          size="sm"
          aria-label={`Borrar el equipo ${team.name}`}
        >
          <Trash2 aria-hidden />
          <span className="hidden lg:inline">Borrar</span>
        </Button>
      </DialogTrigger>
      <DialogContent className="sm:max-w-md">
        <DialogHeader>
          <DialogTitle>Borrar equipo</DialogTitle>
          <DialogDescription>
            ¿Borrar <strong>{team.name}</strong>? No se puede deshacer.
          </DialogDescription>
        </DialogHeader>
        {/* El 409 (está inscripto en algún torneo) se explica acá, no en un aviso que se va. */}
        {mutation.error && (
          <p role="alert" className="text-sm text-destructive">
            {extractErrorMessage(mutation.error)}
          </p>
        )}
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
            Borrar
          </LoadingButton>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}

export default DeleteTeam

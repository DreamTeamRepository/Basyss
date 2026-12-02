import { useMutation, useQueryClient } from "@tanstack/react-query"
import { useNavigate } from "@tanstack/react-router"
import { Trash2 } from "lucide-react"
import { useState } from "react"

import { type TournamentDetail, TournamentsService } from "@/client"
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
import { handleError } from "@/utils"
import { tournamentKey, tournamentsKey } from "./queries"

interface DeleteTournamentProps {
  orgSlug: string
  tournament: TournamentDetail
}

/** Borra el torneo y vuelve a la lista. */
const DeleteTournament = ({ orgSlug, tournament }: DeleteTournamentProps) => {
  const [isOpen, setIsOpen] = useState(false)
  const queryClient = useQueryClient()
  const navigate = useNavigate()
  const { showSuccessToast, showErrorToast } = useCustomToast()

  const mutation = useMutation({
    mutationFn: () =>
      TournamentsService.deleteTournament({
        path: { org_slug: orgSlug, tournament_id: tournament.id },
      }),
    onSuccess: () => {
      showSuccessToast(`Borraste el torneo ${tournament.name}`)
      setIsOpen(false)
      queryClient.removeQueries({
        queryKey: tournamentKey(orgSlug, tournament.id),
      })
      navigate({ to: "/$orgSlug/admin/torneos", params: { orgSlug } })
    },
    onError: handleError.bind(showErrorToast),
    onSettled: () => {
      queryClient.invalidateQueries({ queryKey: tournamentsKey(orgSlug) })
    },
  })

  return (
    <Dialog open={isOpen} onOpenChange={setIsOpen}>
      <DialogTrigger asChild>
        <Button variant="outline" size="sm">
          <Trash2 aria-hidden />
          Borrar
        </Button>
      </DialogTrigger>
      <DialogContent className="sm:max-w-md">
        <DialogHeader>
          <DialogTitle>Borrar torneo</DialogTitle>
          <DialogDescription>
            ¿Borrar el torneo <strong>{tournament.name}</strong> de{" "}
            {tournament.category.name} ({tournament.season.name})? Se pierde su
            reglamento. No se puede deshacer.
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
            Borrar
          </LoadingButton>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}

export default DeleteTournament

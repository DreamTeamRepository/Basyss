import { useMutation, useQueryClient } from "@tanstack/react-query"
import { Trash2 } from "lucide-react"
import { useState } from "react"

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

interface ConfirmDeleteProps {
  /** "temporada" o "categoría" (las dos son femeninas: "la temporada 2027"). */
  kind: string
  name: string
  queryKey: string[]
  onDelete: () => Promise<unknown>
}

/** Botón de fila que pide confirmación antes de borrar. */
const ConfirmDelete = ({
  kind,
  name,
  queryKey,
  onDelete,
}: ConfirmDeleteProps) => {
  const [isOpen, setIsOpen] = useState(false)
  const what = `la ${kind} ${name}`
  const queryClient = useQueryClient()
  const { showSuccessToast, showErrorToast } = useCustomToast()

  const mutation = useMutation({
    mutationFn: onDelete,
    onSuccess: () => {
      showSuccessToast(`Borraste ${what}`)
      setIsOpen(false)
    },
    onError: handleError.bind(showErrorToast),
    onSettled: () => {
      queryClient.invalidateQueries({ queryKey })
    },
  })

  return (
    <Dialog open={isOpen} onOpenChange={setIsOpen}>
      <DialogTrigger asChild>
        <Button variant="ghost" size="sm" aria-label={`Borrar ${name}`}>
          <Trash2 aria-hidden />
          Borrar
        </Button>
      </DialogTrigger>
      <DialogContent className="sm:max-w-md">
        <DialogHeader>
          <DialogTitle>Borrar {kind}</DialogTitle>
          <DialogDescription>
            ¿Borrar {what}? No se puede deshacer.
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

export default ConfirmDelete

import { useMutation } from "@tanstack/react-query"
import { ImageUp, Trash2 } from "lucide-react"
import { type ChangeEvent, useId, useRef } from "react"

import { type OrgPersonPublic, PeopleService } from "@/client"
import { LoadingButton } from "@/components/ui/loading-button"
import useCustomToast from "@/hooks/useCustomToast"
import { handleError } from "@/utils"
import usePersonUpdated from "./usePersonUpdated"

const MAX_BYTES = 5 * 1024 * 1024
const ACCEPTED = ["image/jpeg", "image/png", "image/webp"]

interface PersonPhotoProps {
  orgSlug: string
  person: OrgPersonPublic
}

/** Subir, cambiar o quitar la foto. Solo mientras la organización edita su identidad. */
export const PersonPhotoActions = ({ orgSlug, person }: PersonPhotoProps) => {
  const inputRef = useRef<HTMLInputElement>(null)
  const hintId = useId()
  const { showSuccessToast, showErrorToast } = useCustomToast()
  const onUpdated = usePersonUpdated(orgSlug)
  const path = { org_slug: orgSlug, person_id: person.person_id }
  const disabled = !person.can_edit_identity

  const upload = useMutation({
    mutationFn: async (file: File) =>
      (await PeopleService.uploadPhoto({ path, body: { file } })).data,
    onSuccess: (updated) => {
      onUpdated(updated)
      showSuccessToast("Foto actualizada")
    },
    onError: handleError.bind(showErrorToast),
  })

  const remove = useMutation({
    mutationFn: async () => (await PeopleService.deletePhoto({ path })).data,
    onSuccess: (updated) => {
      onUpdated(updated)
      showSuccessToast("Quitaste la foto")
    },
    onError: handleError.bind(showErrorToast),
  })

  const onFile = (event: ChangeEvent<HTMLInputElement>) => {
    const file = event.target.files?.[0]
    // Para poder elegir el mismo archivo otra vez.
    event.target.value = ""
    if (!file) return
    if (!ACCEPTED.includes(file.type)) {
      showErrorToast("La foto tiene que ser JPG, PNG o WebP")
      return
    }
    if (file.size > MAX_BYTES) {
      showErrorToast("La foto no puede pesar más de 5 MB")
      return
    }
    upload.mutate(file)
  }

  return (
    <div className="flex flex-col gap-2">
      <div className="flex flex-wrap gap-2">
        <input
          ref={inputRef}
          type="file"
          accept={ACCEPTED.join(",")}
          className="sr-only"
          tabIndex={-1}
          aria-hidden
          onChange={onFile}
        />
        <LoadingButton
          variant="outline"
          size="sm"
          loading={upload.isPending}
          disabled={disabled || remove.isPending}
          aria-describedby={hintId}
          onClick={() => inputRef.current?.click()}
        >
          {!upload.isPending && <ImageUp aria-hidden />}
          {person.photo_url ? "Cambiar foto" : "Subir foto"}
        </LoadingButton>
        {person.photo_url && (
          <LoadingButton
            variant="ghost"
            size="sm"
            loading={remove.isPending}
            disabled={disabled || upload.isPending}
            aria-describedby={hintId}
            onClick={() => remove.mutate()}
          >
            {!remove.isPending && <Trash2 aria-hidden />}
            Quitar foto
          </LoadingButton>
        )}
      </div>
      <p id={hintId} className="text-xs text-muted-foreground">
        {disabled
          ? "La foto es parte de su identidad: desde la organización ya no se puede cambiar."
          : "JPG, PNG o WebP, hasta 5 MB."}
      </p>
    </div>
  )
}

export default PersonPhotoActions

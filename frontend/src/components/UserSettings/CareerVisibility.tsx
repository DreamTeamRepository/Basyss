import { useMutation, useQueryClient } from "@tanstack/react-query"
import { Link } from "@tanstack/react-router"
import { EyeOff } from "lucide-react"

import { type PersonPublic, UsersService } from "@/client"
import { LoadingButton } from "@/components/ui/loading-button"
import useCustomToast from "@/hooks/useCustomToast"
import { ageFrom } from "@/lib/people"
import { handleError } from "@/utils"

/** "Perfil de carrera" en "Mi perfil de jugador" (E13.4): el link propio, si lo tiene, y
 * ocultar o volver a mostrar el perfil. Solo la cuenta que reclamó a la persona llega
 * acá (el servidor no deja a nadie más). */
const CareerVisibility = ({
  person,
  queryKey,
}: {
  person: PersonPublic
  queryKey: readonly unknown[]
}) => {
  const queryClient = useQueryClient()
  const { showSuccessToast, showErrorToast } = useCustomToast()
  const hidden = person.profile_hidden ?? false
  const link = person.profile_link
  const mutation = useMutation({
    mutationFn: async (hide: boolean) =>
      (
        await UsersService.updateMyProfileVisibility({
          body: { hidden: hide },
        })
      ).data,
    onSuccess: (updated) => {
      queryClient.setQueryData(queryKey, updated)
      // Las páginas públicas que ya se leyeron cambian (link, página del jugador).
      queryClient.invalidateQueries({ queryKey: ["public"] })
      showSuccessToast(
        updated.profile_hidden
          ? "Ocultaste tu perfil de carrera"
          : "Tu perfil de carrera se ve de nuevo",
      )
    },
    onError: handleError.bind(showErrorToast),
  })
  const minor = (ageFrom(person.birth_date) ?? 18) < 18
  const url = link ? `${window.location.origin}/j/${link}` : null

  return (
    <section
      aria-labelledby="career-visibility"
      className="flex flex-col gap-3 border-t pt-4"
    >
      <h3 id="career-visibility" className="text-lg font-semibold">
        Perfil de carrera
      </h3>
      {hidden ? (
        <p className="flex items-center gap-2 font-medium">
          <EyeOff aria-hidden className="size-4" />
          Tu perfil de carrera está oculto.
        </p>
      ) : minor ? (
        <p className="text-sm text-muted-foreground">
          Los menores no tienen perfil de carrera público.
        </p>
      ) : url && link ? (
        <p className="text-sm">
          Tu link propio:{" "}
          <Link
            to="/j/$link"
            params={{ link }}
            className="font-medium break-all underline underline-offset-4"
          >
            {url}
          </Link>
        </p>
      ) : (
        <p className="text-sm text-muted-foreground">
          Todavía no tenés link propio: aparece con tu primer partido con
          planilla.
        </p>
      )}
      {hidden && url && (
        <p className="text-sm text-muted-foreground">
          Tu link propio (<span className="break-all">{url}</span>) no muestra
          nada mientras esté oculto.
        </p>
      )}
      <p className="text-sm text-muted-foreground">
        {hidden ? "Mientras esté oculto, no" : "Si lo ocultás, no"} se ven tu
        link propio, tu lugar en el ranking, tu página en cada torneo, tus
        logros ni tus placas. Las planillas de los partidos, los líderes del
        torneo, el equipo ideal y los planteles siguen mostrando tu nombre y tus
        números.
      </p>
      <div>
        <LoadingButton
          type="button"
          variant={hidden ? "default" : "outline"}
          loading={mutation.isPending}
          onClick={() => mutation.mutate(!hidden)}
        >
          {hidden ? "Volver a mostrar" : "Ocultar mi perfil de carrera"}
        </LoadingButton>
      </div>
    </section>
  )
}

export default CareerVisibility

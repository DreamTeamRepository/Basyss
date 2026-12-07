import { useMutation, useQueryClient } from "@tanstack/react-query"

import { type OrganizationPublic, OrganizationsService } from "@/client"
import { publicKey } from "@/components/Public/queries"
import { Checkbox } from "@/components/ui/checkbox"
import useCustomToast from "@/hooks/useCustomToast"
import { handleError } from "@/utils"

/** Marca o desmarca una organización de demo (E11.1): sus páginas públicas muestran
 * "Datos de ejemplo" y sus partidos no cuentan para la carrera de nadie fuera de ella.
 * Solo el administrador de la plataforma. */
const DemoToggle = ({ organization }: { organization: OrganizationPublic }) => {
  const queryClient = useQueryClient()
  const { showSuccessToast, showErrorToast } = useCustomToast()
  const mutation = useMutation({
    mutationFn: (isDemo: boolean) =>
      OrganizationsService.updateOrganizationPlatform({
        path: { organization_id: organization.id },
        body: { is_demo: isDemo },
      }),
    onSuccess: (_response, isDemo) =>
      showSuccessToast(
        isDemo
          ? `${organization.name} quedó como organización de demo`
          : `${organization.name} ya no es una organización de demo`,
      ),
    onError: handleError.bind(showErrorToast),
    // Espera la lista nueva, así la casilla no vuelve atrás un instante.
    onSettled: () =>
      Promise.all([
        queryClient.invalidateQueries({ queryKey: ["organizations"] }),
        queryClient.invalidateQueries({ queryKey: ["myOrganizations"] }),
        queryClient.invalidateQueries({
          queryKey: ["organization", organization.slug],
        }),
        queryClient.invalidateQueries({
          queryKey: publicKey(organization.slug),
        }),
      ]),
  })
  return (
    <Checkbox
      // Mientras se guarda, ya muestra lo elegido.
      checked={mutation.isPending ? mutation.variables : organization.is_demo}
      onCheckedChange={(checked) => mutation.mutate(checked === true)}
      disabled={mutation.isPending}
      aria-label={`${organization.name}: organización de demo`}
    />
  )
}

export default DemoToggle

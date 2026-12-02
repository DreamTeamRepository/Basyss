import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"

import { type OrganizationPublic, OrganizationsService } from "@/client"
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select"
import useCustomToast from "@/hooks/useCustomToast"
import { handleError } from "@/utils"
import { plansQueryOptions } from "./queries"

/** Cambia el plan de una organización: sus funciones pasan a ser las del plan nuevo. */
const PlanSelect = ({ organization }: { organization: OrganizationPublic }) => {
  const queryClient = useQueryClient()
  const { showSuccessToast, showErrorToast } = useCustomToast()
  const { data } = useQuery(plansQueryOptions())
  const mutation = useMutation({
    mutationFn: (code: string) =>
      OrganizationsService.updateOrganizationPlatform({
        path: { organization_id: organization.id },
        body: { plan_code: code },
      }),
    onSuccess: ({ data: saved }) =>
      showSuccessToast(`${organization.name} pasó al plan ${saved?.plan.name}`),
    onError: handleError.bind(showErrorToast),
    onSettled: () => {
      queryClient.invalidateQueries({ queryKey: ["organizations"] })
      queryClient.invalidateQueries({
        queryKey: ["organization", organization.slug],
      })
    },
  })
  return (
    <Select
      value={organization.plan.code}
      onValueChange={(code) => mutation.mutate(code)}
      disabled={mutation.isPending}
    >
      <SelectTrigger
        className="h-8 w-40"
        aria-label={`Plan de ${organization.name}`}
      >
        <SelectValue placeholder={organization.plan.name} />
      </SelectTrigger>
      <SelectContent>
        {(data?.data ?? [organization.plan]).map((plan) => (
          <SelectItem key={plan.code} value={plan.code}>
            {plan.name}
          </SelectItem>
        ))}
      </SelectContent>
    </Select>
  )
}

export default PlanSelect

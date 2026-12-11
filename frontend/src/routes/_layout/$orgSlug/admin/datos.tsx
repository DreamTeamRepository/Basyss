import {
  useMutation,
  useQueryClient,
  useSuspenseQuery,
} from "@tanstack/react-query"
import { createFileRoute, Link as RouterLink } from "@tanstack/react-router"
import { ShieldAlert } from "lucide-react"
import { useState } from "react"

import { type MyOrganization, OrgsService } from "@/client"
import {
  type CityValue,
  LocalityPicker,
} from "@/components/Common/LocalityPicker"
import { httpStatus } from "@/components/People/errors"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { LoadingButton } from "@/components/ui/loading-button"
import { Skeleton } from "@/components/ui/skeleton"
import useAuth from "@/hooks/useAuth"
import useCustomToast from "@/hooks/useCustomToast"
import { organizationQueryOptions } from "@/hooks/useOrganizations"
import { canManageOrganization } from "@/lib/roles"
import { extractErrorMessage, handleError } from "@/utils"

export const Route = createFileRoute("/_layout/$orgSlug/admin/datos")({
  component: OrganizationData,
  head: () => ({ meta: [{ title: "Datos de la organización · Basyss" }] }),
})

function OrganizationData() {
  const { orgSlug } = Route.useParams()
  const { user } = useAuth()
  // El layout de la organización ya la cargó.
  const { data: organization } = useSuspenseQuery(
    organizationQueryOptions(orgSlug),
  )

  if (!canManageOrganization(organization.roles, user)) {
    // Sin el usuario todavía no se sabe si es administrador de la plataforma.
    if (!user) return <Skeleton className="h-40 w-full" />
    return <Forbidden orgSlug={orgSlug} />
  }

  return (
    <div className="flex max-w-2xl flex-col gap-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight">
          Datos de la organización
        </h1>
        <p className="text-muted-foreground">
          El nombre y la ciudad se ven en las páginas públicas. La ciudad arma
          el ranking de los jugadores por ciudad y provincia.
        </p>
      </div>
      {/* Con la key, el formulario arranca de nuevo con lo guardado. */}
      <OrganizationDataForm
        key={`${organization.name}-${organization.city_code}`}
        organization={organization}
      />
    </div>
  )
}

function OrganizationDataForm({
  organization,
}: {
  organization: MyOrganization
}) {
  const [name, setName] = useState(organization.name)
  const [city, setCity] = useState<CityValue>({
    province_code: organization.province_code ?? null,
    city_code: organization.city_code ?? null,
  })
  const [cityError, setCityError] = useState<string>()
  const queryClient = useQueryClient()
  const { showSuccessToast, showErrorToast } = useCustomToast()

  const mutation = useMutation({
    mutationFn: async () =>
      (
        await OrgsService.updateOrganization({
          path: { org_slug: organization.slug },
          body: { name: name.trim(), ...city },
        })
      ).data,
    onSuccess: () => {
      setCityError(undefined)
      showSuccessToast("Guardaste los datos de la organización")
    },
    onError: (error) => {
      // 422 con un texto: la ciudad que rechazó el servidor.
      if (httpStatus(error) === 422 && city.province_code) {
        setCityError(extractErrorMessage(error))
        return
      }
      handleError.call(showErrorToast, error)
    },
    onSettled: () => {
      queryClient.invalidateQueries({
        queryKey: ["organization", organization.slug],
      })
      queryClient.invalidateQueries({ queryKey: ["myOrganizations"] })
      queryClient.invalidateQueries({ queryKey: ["organizations"] })
      queryClient.invalidateQueries({ queryKey: ["public"] })
    },
  })

  const missingCity = Boolean(city.province_code) && !city.city_code
  return (
    <form
      className="flex flex-col gap-6"
      noValidate
      onSubmit={(event) => {
        event.preventDefault()
        if (missingCity) {
          setCityError("Elegí la ciudad o quitá la provincia")
          return
        }
        mutation.mutate()
      }}
    >
      <div className="flex flex-col gap-2">
        <Label htmlFor="organization-name">Nombre</Label>
        <Input
          id="organization-name"
          value={name}
          onChange={(event) => setName(event.target.value)}
          maxLength={255}
          required
        />
      </div>
      <LocalityPicker
        value={city}
        onChange={(value) => {
          setCity(value)
          setCityError(undefined)
        }}
        cityName={organization.city_name}
        error={cityError}
      />
      <LoadingButton
        type="submit"
        className="self-start"
        loading={mutation.isPending}
        disabled={!name.trim()}
      >
        Guardar
      </LoadingButton>
    </form>
  )
}

function Forbidden({ orgSlug }: { orgSlug: string }) {
  return (
    <div className="flex flex-col items-center gap-4 py-16 text-center">
      <ShieldAlert className="size-10 text-muted-foreground" aria-hidden />
      <h1 className="text-2xl font-bold">No tenés acceso a esta sección</h1>
      <p className="max-w-md text-muted-foreground">
        Los datos de la organización los cambia su administrador.
      </p>
      <Button asChild>
        <RouterLink to="/$orgSlug/admin" params={{ orgSlug }}>
          Volver a la organización
        </RouterLink>
      </Button>
    </div>
  )
}

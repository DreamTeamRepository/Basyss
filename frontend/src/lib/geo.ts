import { queryOptions } from "@tanstack/react-query"

import { GeoService, type LocalityPublic } from "@/client"

/** La atribución que pide la licencia de Georef (CC BY 4.0, ADR 0014). */
export const GEOREF_ATTRIBUTION = "Servicio Georef – argentina.gob.ar/georef"
export const GEOREF_URL = "https://www.argentina.gob.ar/georef"

/** Sin tildes ni mayúsculas, para buscar. */
export const fold = (text: string) =>
  text
    .normalize("NFD")
    .replace(/\p{Diacritic}/gu, "")
    .toLowerCase()

/** "Villa María · General San Martín": el departamento distingue los nombres repetidos. */
export const localityLabel = (locality: LocalityPublic) =>
  locality.department
    ? `${locality.name} · ${locality.department}`
    : locality.name

/** "Villa María, Córdoba", o null si la organización no cargó la ciudad. */
export const formatCity = ({
  city_name,
  province_name,
}: {
  city_name?: string | null
  province_name?: string | null
}) => (city_name && province_name ? `${city_name}, ${province_name}` : null)

// La copia de Georef cambia solo con un deploy: no hace falta volver a pedirla.
export const provincesQueryOptions = () =>
  queryOptions({
    queryKey: ["geo", "provinces"],
    queryFn: async () => (await GeoService.readProvinces()).data.data,
    staleTime: Number.POSITIVE_INFINITY,
  })

export const localitiesQueryOptions = (province: string) =>
  queryOptions({
    queryKey: ["geo", "localities", province],
    queryFn: async () =>
      (await GeoService.readLocalities({ query: { province } })).data.data,
    staleTime: Number.POSITIVE_INFINITY,
  })

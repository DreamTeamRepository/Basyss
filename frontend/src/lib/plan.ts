import type { Feature, PlanPublic } from "@/client"

/**
 * Si el plan de la organización incluye la función. Las pantallas preguntan esto y no
 * condiciones sueltas: qué incluye cada plan lo define el administrador de la plataforma.
 */
export const hasFeature = (
  organization: { plan: Pick<PlanPublic, "features"> },
  feature: Feature,
) => organization.plan.features.includes(feature)

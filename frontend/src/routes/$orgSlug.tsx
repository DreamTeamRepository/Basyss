import { useQuery } from "@tanstack/react-query"
import { createFileRoute, Link, Outlet } from "@tanstack/react-router"

import { Logo } from "@/components/Common/Logo"
import { publicOrganizationQueryOptions } from "@/components/Public/queries"
import { Skeleton } from "@/components/ui/skeleton"
import { formatCity } from "@/lib/geo"

/** Las páginas públicas de una organización (E4.6): sin iniciar sesión. La
 * administración está en /<organización>/admin. */
export const Route = createFileRoute("/$orgSlug")({
  component: PublicLayout,
})

function PublicLayout() {
  const { orgSlug } = Route.useParams()
  const { data, isPending, isError } = useQuery(
    publicOrganizationQueryOptions(orgSlug),
  )
  return (
    <div className="flex min-h-dvh flex-col">
      <header className="border-b">
        <div className="mx-auto flex max-w-5xl items-center justify-between gap-4 px-4 py-3">
          <div className="flex min-w-0 flex-col">
            <Link
              to="/$orgSlug"
              params={{ orgSlug }}
              className="text-lg font-semibold tracking-tight"
            >
              {isPending ? <Skeleton className="h-6 w-48" /> : data?.name}
            </Link>
            {/* La ciudad (E13.1), si la organización la cargó. */}
            {data && formatCity(data) && (
              <p className="text-sm text-muted-foreground">
                {formatCity(data)}
              </p>
            )}
          </div>
          <Logo variant="full" className="h-5 opacity-70" asLink={false} />
        </div>
      </header>
      {data?.is_demo && <DemoNotice />}
      <main className="mx-auto w-full max-w-5xl flex-1 px-4 py-6">
        {isError ? (
          <div className="py-16 text-center">
            <h1 className="text-xl font-semibold">
              No encontramos esta organización
            </h1>
            <p className="text-muted-foreground">
              Revisá el link o pedile uno nuevo a la liga.
            </p>
          </div>
        ) : (
          <Outlet />
        )}
      </main>
    </div>
  )
}

/** El aviso de una organización de demo (E11.1), en todas sus páginas públicas: es una
 * franja `warning` tintada (DESIGN.md), nunca naranja de marca. */
function DemoNotice() {
  return (
    <aside
      aria-label="Datos de ejemplo"
      className="border-b bg-warning/18 text-[color-mix(in_oklch,var(--warning)_55%,var(--foreground))] dark:text-warning"
    >
      <p className="mx-auto max-w-5xl px-4 py-2 text-sm">
        <strong className="font-semibold">Datos de ejemplo.</strong> Esta
        organización es una demo de Basyss: lo que muestra no es oficial.
      </p>
    </aside>
  )
}

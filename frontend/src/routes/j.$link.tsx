import { useQuery } from "@tanstack/react-query"
import { createFileRoute, Link, useNavigate } from "@tanstack/react-router"
import { useEffect } from "react"

import { Logo } from "@/components/Common/Logo"
import {
  CareerProfile,
  ProfileDemoNotice,
} from "@/components/Public/CareerProfile"
import { publicProfileQueryOptions } from "@/components/Public/queries"
import { Skeleton } from "@/components/ui/skeleton"

/** El perfil de carrera por el link propio (E13.2): `/j/<nombre-apellido>`. La `j`
 * no choca con una organización (sus slugs tienen al menos dos letras). */
export const Route = createFileRoute("/j/$link")({
  component: ProfilePage,
  head: () => ({ meta: [{ title: "Perfil de carrera · Basyss" }] }),
})

function ProfilePage() {
  const { link } = Route.useParams()
  const navigate = useNavigate()
  const { data, isPending, isError } = useQuery(publicProfileQueryOptions(link))
  // Un link viejo (otro nombre, una fusión, la demo): la página pasa al vigente.
  useEffect(() => {
    if (data?.link && data.link !== link) {
      navigate({ to: "/j/$link", params: { link: data.link }, replace: true })
    }
  }, [data?.link, link, navigate])
  return (
    <div className="flex min-h-dvh flex-col">
      <header className="border-b">
        <div className="mx-auto flex max-w-3xl items-center justify-between gap-4 px-4 py-3">
          <Logo variant="full" className="h-5" />
          <span className="text-sm text-muted-foreground">
            Perfil de carrera
          </span>
        </div>
      </header>
      {data?.is_demo && <ProfileDemoNotice />}
      <main className="flex-1">
        {isPending ? (
          <div className="mx-auto max-w-3xl px-4 py-6">
            <Skeleton className="h-48 w-full" />
          </div>
        ) : isError || !data ? (
          <div className="px-4 py-16 text-center">
            <h1 className="text-xl font-semibold">
              No encontramos este perfil
            </h1>
            <p className="text-muted-foreground">
              Revisá el link o buscá al jugador en la página de su liga.
            </p>
            <Link to="/" className="mt-4 inline-block text-sm underline">
              Ir a Basyss
            </Link>
          </div>
        ) : (
          <CareerProfile profile={data} />
        )}
      </main>
    </div>
  )
}

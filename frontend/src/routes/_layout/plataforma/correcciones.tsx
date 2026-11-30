import { useQuery } from "@tanstack/react-query"
import { createFileRoute } from "@tanstack/react-router"
import { useMemo, useState } from "react"

import { PendingRows } from "@/components/People/PageStates"
import CorrectionCard from "@/components/Platform/CorrectionCard"
import {
  allOrganizationsQueryOptions,
  allPeopleQueryOptions,
  correctionsQueryOptions,
} from "@/components/Platform/queries"
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs"

export const Route = createFileRoute("/_layout/plataforma/correcciones")({
  component: Corrections,
  head: () => ({
    meta: [
      {
        title: "Pedidos de corrección · BasquetApp",
      },
    ],
  }),
})

type View = "pending" | "resolved"

function CorrectionsList({ view }: { view: View }) {
  const corrections = useQuery(correctionsQueryOptions(view === "pending"))
  const people = useQuery(allPeopleQueryOptions())
  const organizations = useQuery(allOrganizationsQueryOptions())

  const peopleById = useMemo(
    () => new Map((people.data?.data ?? []).map((p) => [p.id, p])),
    [people.data],
  )
  const organizationNames = useMemo(
    () => new Map((organizations.data?.data ?? []).map((o) => [o.id, o.name])),
    [organizations.data],
  )

  if (corrections.isPending || people.isPending || organizations.isPending) {
    return <PendingRows />
  }

  const list = (corrections.data?.data ?? []).filter((correction) =>
    view === "pending" ? true : correction.resolved_at !== null,
  )
  if (view === "resolved") {
    // Lo último que se resolvió, primero.
    list.sort((a, b) =>
      (b.resolved_at ?? "").localeCompare(a.resolved_at ?? ""),
    )
  }

  if (list.length === 0) {
    return (
      <p className="py-12 text-center text-muted-foreground">
        {view === "pending"
          ? "No hay pedidos de corrección pendientes."
          : "Todavía no se resolvió ningún pedido."}
      </p>
    )
  }

  return (
    <div className="grid gap-4 lg:grid-cols-2">
      {list.map((correction) => (
        <CorrectionCard
          key={correction.id}
          correction={correction}
          person={peopleById.get(correction.person_id)}
          organizationName={organizationNames.get(correction.organization_id)}
        />
      ))}
    </div>
  )
}

function Corrections() {
  const [view, setView] = useState<View>("pending")
  const pending = useQuery(correctionsQueryOptions(true))
  const pendingCount = pending.data?.count

  return (
    <div className="flex flex-col gap-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight">
          Pedidos de corrección
        </h1>
        <p className="text-muted-foreground">
          Lo que piden cambiar las organizaciones en la identidad de personas
          que ya no pueden editar
        </p>
      </div>

      <Tabs
        value={view}
        onValueChange={(value) =>
          setView(value === "resolved" ? "resolved" : "pending")
        }
        className="gap-4"
      >
        <TabsList>
          <TabsTrigger value="pending">
            Pendientes{pendingCount ? ` (${pendingCount})` : ""}
          </TabsTrigger>
          <TabsTrigger value="resolved">Resueltos</TabsTrigger>
        </TabsList>
        <TabsContent value="pending">
          <CorrectionsList view="pending" />
        </TabsContent>
        <TabsContent value="resolved">
          <CorrectionsList view="resolved" />
        </TabsContent>
      </Tabs>
    </div>
  )
}

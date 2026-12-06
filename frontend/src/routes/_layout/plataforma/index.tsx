import { keepPreviousData, useQuery } from "@tanstack/react-query"
import { createFileRoute } from "@tanstack/react-router"
import { useState } from "react"

import { OrganizationsService } from "@/client"
import { DataTable } from "@/components/Common/DataTable"
import SearchInput from "@/components/Common/SearchInput"
import AddOrganization from "@/components/Platform/AddOrganization"
import { columns } from "@/components/Platform/columns"
import { Skeleton } from "@/components/ui/skeleton"
import useDebouncedValue from "@/hooks/useDebouncedValue"

export const Route = createFileRoute("/_layout/plataforma/")({
  component: Platform,
  head: () => ({
    meta: [
      {
        title: "Organizaciones · Basyss",
      },
    ],
  }),
})

function OrganizationsTable({ q }: { q: string }) {
  const { data, isPending } = useQuery({
    queryKey: ["organizations", { q }],
    queryFn: async () =>
      (
        await OrganizationsService.readOrganizations({
          query: { skip: 0, limit: 100, q: q || null },
        })
      ).data,
    placeholderData: keepPreviousData,
  })

  if (isPending) {
    return (
      <div className="flex flex-col gap-3" aria-busy="true">
        {Array.from({ length: 4 }).map((_, index) => (
          <Skeleton key={index} className="h-8 w-full" />
        ))}
      </div>
    )
  }

  return <DataTable columns={columns} data={data?.data ?? []} />
}

function Platform() {
  const [search, setSearch] = useState("")
  const q = useDebouncedValue(search.trim())
  return (
    <div className="flex flex-col gap-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">Organizaciones</h1>
          <p className="text-muted-foreground">
            Las ligas, asociaciones y clubes que usan Basyss
          </p>
        </div>
        <AddOrganization />
      </div>
      <div className="flex flex-col gap-2">
        <SearchInput
          label="Buscar por nombre o identificador"
          placeholder="Nombre o identificador"
          value={search}
          onChange={setSearch}
        />
        <OrganizationsTable q={q} />
      </div>
    </div>
  )
}

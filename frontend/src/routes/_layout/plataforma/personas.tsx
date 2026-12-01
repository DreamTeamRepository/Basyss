import { useQuery } from "@tanstack/react-query"
import { createFileRoute } from "@tanstack/react-router"
import { useState } from "react"

import { DataTable } from "@/components/Common/DataTable"
import SearchInput from "@/components/Common/SearchInput"
import { PendingRows } from "@/components/People/PageStates"
import MergePeople from "@/components/Platform/MergePeople"
import { platformPeopleColumns } from "@/components/Platform/peopleColumns"
import { platformPeopleQueryOptions } from "@/components/Platform/queries"
import useDebouncedValue from "@/hooks/useDebouncedValue"

export const Route = createFileRoute("/_layout/plataforma/personas")({
  component: PlatformPeople,
  head: () => ({
    meta: [
      {
        title: "Personas de la plataforma · BasquetApp",
      },
    ],
  }),
})

function PlatformPeople() {
  const [search, setSearch] = useState("")
  const q = useDebouncedValue(search.trim())
  const { data, isPending, isPlaceholderData } = useQuery(
    platformPeopleQueryOptions(q),
  )
  const people = data?.data ?? []
  const count = data?.count ?? 0

  return (
    <div className="flex flex-col gap-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">Personas</h1>
          <p className="text-muted-foreground">
            Cada persona existe una sola vez en toda la plataforma
          </p>
        </div>
        <MergePeople />
      </div>

      <div className="flex flex-col gap-2">
        <SearchInput
          label="Buscar por nombre, apellido o documento"
          placeholder="Nombre, apellido o documento"
          value={search}
          onChange={setSearch}
        />
        {isPending ? (
          <PendingRows />
        ) : (
          <div
            className="flex flex-col gap-2"
            aria-busy={isPlaceholderData || undefined}
          >
            <p className="text-sm text-muted-foreground" aria-live="polite">
              {count === 1 ? "1 persona" : `${count} personas`}
              {count > people.length &&
                `, se muestran las primeras ${people.length}. Afiná la búsqueda.`}
            </p>
            <DataTable columns={platformPeopleColumns} data={people} />
          </div>
        )}
      </div>
    </div>
  )
}

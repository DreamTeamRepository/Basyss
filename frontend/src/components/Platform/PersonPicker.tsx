import { useQuery } from "@tanstack/react-query"
import { useId, useState } from "react"

import type { PersonPublic } from "@/client"
import SearchInput from "@/components/Common/SearchInput"
import PersonAvatar from "@/components/People/PersonAvatar"
import { Button } from "@/components/ui/button"
import useDebouncedValue from "@/hooks/useDebouncedValue"
import { formatDay } from "@/lib/dates"
import { formatDocument, organizationCount, sortName } from "@/lib/people"
import { ClaimedBadge } from "./peopleColumns"
import { platformPeopleQueryOptions } from "./queries"

/** Nombre, documento, nacimiento y organizaciones: lo que hace falta para comparar. */
export const PersonSummary = ({ person }: { person: PersonPublic }) => (
  <div className="flex items-center gap-3">
    <PersonAvatar person={person} />
    <div className="flex min-w-0 flex-col">
      <span className="flex flex-wrap items-center gap-2 font-medium">
        {sortName(person)}
        {person.claimed && <ClaimedBadge />}
      </span>
      <span className="text-sm text-muted-foreground">
        {formatDocument(person.document_type, person.document_number)} · Nació
        el {formatDay(person.birth_date)} · En{" "}
        {organizationCount(person.organization_count)}
      </span>
    </div>
  </div>
)

interface PersonPickerProps {
  legend: string
  description: string
  selected: PersonPublic | null
  onSelect: (person: PersonPublic | null) => void
  /** La persona elegida en el otro lado, que no se puede volver a elegir. */
  excludeId?: string
}

/** Buscar y elegir una persona de la plataforma. */
export const PersonPicker = ({
  legend,
  description,
  selected,
  onSelect,
  excludeId,
}: PersonPickerProps) => {
  const [search, setSearch] = useState("")
  const q = useDebouncedValue(search.trim())
  const resultsId = useId()
  const { data, isFetching } = useQuery({
    ...platformPeopleQueryOptions(q, 8),
    enabled: q.length >= 2,
  })
  const results = (data?.data ?? []).filter((person) => person.id !== excludeId)

  return (
    <fieldset className="flex flex-col gap-2 rounded-lg border p-4">
      <legend className="px-1 text-sm font-semibold">{legend}</legend>
      <p className="text-sm text-muted-foreground">{description}</p>
      {selected ? (
        <div className="flex flex-wrap items-center justify-between gap-2">
          <PersonSummary person={selected} />
          <Button
            type="button"
            variant="ghost"
            size="sm"
            onClick={() => onSelect(null)}
          >
            Cambiar
          </Button>
        </div>
      ) : (
        <>
          <SearchInput
            label={`${legend}: buscar por nombre, apellido o documento`}
            placeholder="Nombre, apellido o documento"
            value={search}
            onChange={setSearch}
            className="sm:w-full"
          />
          <div id={resultsId} aria-live="polite" aria-busy={isFetching}>
            {q.length < 2 ? (
              <p className="text-sm text-muted-foreground">
                Escribí al menos 2 letras o números.
              </p>
            ) : results.length === 0 && !isFetching ? (
              <p className="text-sm text-muted-foreground">
                No hay personas con esa búsqueda.
              </p>
            ) : (
              <ul className="flex max-h-56 flex-col gap-1 overflow-y-auto">
                {results.map((person) => (
                  <li key={person.id}>
                    <button
                      type="button"
                      onClick={() => onSelect(person)}
                      className="w-full rounded-md p-2 text-left hover:bg-accent focus-visible:ring-[3px] focus-visible:ring-ring/50 focus-visible:outline-none"
                    >
                      <PersonSummary person={person} />
                    </button>
                  </li>
                ))}
              </ul>
            )}
          </div>
        </>
      )}
    </fieldset>
  )
}

export default PersonPicker

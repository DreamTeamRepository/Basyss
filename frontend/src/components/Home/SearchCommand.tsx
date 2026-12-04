import { useQuery } from "@tanstack/react-query"
import { useNavigate } from "@tanstack/react-router"
import {
  type LucideIcon,
  MapPin,
  Search,
  Shield,
  Trophy,
  UserRound,
} from "lucide-react"
import { type KeyboardEvent, useEffect, useId, useMemo, useState } from "react"

import type { MyOrganization, OrgSearch } from "@/client"
import { organizationItems } from "@/components/Sidebar/items"
import { Button } from "@/components/ui/button"
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogTitle,
} from "@/components/ui/dialog"
import useAuth from "@/hooks/useAuth"
import { useDebouncedValue } from "@/hooks/useDebouncedValue"
import { useCurrentOrganization } from "@/hooks/useOrganizations"
import { PERSON_ROLE_LABELS } from "@/lib/people"
import { cn } from "@/lib/utils"
import { searchQueryOptions } from "./queries"

type Option = {
  id: string
  group: string
  icon: LucideIcon
  label: string
  detail?: string
  go: () => void
}

/** Sin acentos ni mayúsculas, como busca el backend. */
const fold = (text: string) =>
  text
    .normalize("NFD")
    .replace(/\p{Diacritic}/gu, "")
    .toLowerCase()

const isMac = () =>
  typeof navigator !== "undefined" && /Mac|iPhone|iPad/.test(navigator.platform)

const useOptions = (
  organization: MyOrganization,
  q: string,
  results: OrgSearch | undefined,
): Option[] => {
  const navigate = useNavigate()
  const { user } = useAuth()
  const orgSlug = organization.slug
  return useMemo(() => {
    const term = fold(q.trim())
    const screens: Option[] = organizationItems(organization, user)
      .filter((item) => !term || fold(item.title).includes(term))
      .map((item) => ({
        id: `screen-${item.path}`,
        group: "Pantallas",
        icon: item.icon,
        label: item.title,
        go: () => navigate({ to: item.path }),
      }))
    if (!results || term.length < 2) return screens
    return [
      ...screens,
      ...results.tournaments.map((t) => ({
        id: `tournament-${t.id}`,
        group: "Torneos",
        icon: Trophy,
        label: t.name,
        detail: t.season_name,
        go: () =>
          navigate({
            to: "/$orgSlug/admin/torneos/$tournamentId",
            params: { orgSlug, tournamentId: t.id },
          }),
      })),
      ...results.teams.flatMap((team): Option[] =>
        team.registrations.length
          ? team.registrations.map((r) => ({
              id: `registration-${r.registration_id}`,
              group: "Equipos",
              icon: Shield,
              label: team.name,
              detail: r.tournament_name,
              go: () =>
                navigate({
                  to: "/$orgSlug/admin/torneos/$tournamentId/equipos/$registrationId",
                  params: {
                    orgSlug,
                    tournamentId: r.tournament_id,
                    registrationId: r.registration_id,
                  },
                }),
            }))
          : [
              {
                id: `team-${team.id}`,
                group: "Equipos",
                icon: Shield,
                label: team.name,
                detail: "Sin inscribir en un torneo",
                go: () =>
                  navigate({
                    to: "/$orgSlug/admin/equipos",
                    params: { orgSlug },
                  }),
              },
            ],
      ),
      ...results.people.map((p) => ({
        id: `person-${p.person_id}`,
        group: "Personas",
        icon: UserRound,
        label: p.name,
        detail: p.roles.map((role) => PERSON_ROLE_LABELS[role]).join(", "),
        go: () =>
          navigate({
            to: "/$orgSlug/admin/personas/$personId",
            params: { orgSlug, personId: p.person_id },
          }),
      })),
      ...results.venues.map((v) => ({
        id: `venue-${v.id}`,
        group: "Sedes",
        icon: MapPin,
        label: v.name,
        detail: v.city,
        go: () =>
          navigate({ to: "/$orgSlug/admin/sedes", params: { orgSlug } }),
      })),
    ]
  }, [organization, user, q, results, navigate, orgSlug])
}

const SearchDialog = ({
  organization,
  open,
  onOpenChange,
}: {
  organization: MyOrganization
  open: boolean
  onOpenChange: (open: boolean) => void
}) => {
  const listId = useId()
  const [q, setQ] = useState("")
  const [active, setActive] = useState(0)
  const term = useDebouncedValue(q.trim(), 200)
  const { data, isFetching } = useQuery({
    ...searchQueryOptions(organization.slug, term),
    enabled: open && term.length >= 2,
  })
  const options = useOptions(
    organization,
    q,
    term === q.trim() ? data : undefined,
  )
  const current = Math.min(active, Math.max(options.length - 1, 0))

  useEffect(() => {
    if (!open) {
      setQ("")
      setActive(0)
    }
  }, [open])

  const choose = (option: Option | undefined) => {
    if (!option) return
    onOpenChange(false)
    option.go()
  }

  const onKeyDown = (event: KeyboardEvent<HTMLInputElement>) => {
    if (event.key === "ArrowDown" || event.key === "ArrowUp") {
      event.preventDefault()
      const step = event.key === "ArrowDown" ? 1 : -1
      setActive((current + step + options.length) % Math.max(options.length, 1))
    } else if (event.key === "Enter") {
      event.preventDefault()
      choose(options[current])
    }
  }

  const searching = q.trim().length >= 2 && (isFetching || term !== q.trim())
  const groups = options.reduce<Array<[string, Array<[Option, number]>]>>(
    (acc, option, index) => {
      const last = acc[acc.length - 1]
      if (last && last[0] === option.group) last[1].push([option, index])
      else acc.push([option.group, [[option, index]]])
      return acc
    },
    [],
  )

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent
        className="top-[12vh] translate-y-0 gap-0 overflow-hidden p-0 sm:max-w-xl"
        showCloseButton={false}
      >
        <DialogTitle className="sr-only">
          Buscar en {organization.name}
        </DialogTitle>
        <DialogDescription className="sr-only">
          Torneos, equipos, personas, sedes y pantallas. Usá las flechas para
          moverte y Enter para ir.
        </DialogDescription>
        <div className="flex items-center gap-2 border-b px-4">
          <Search
            className="size-4 shrink-0 text-muted-foreground"
            aria-hidden
          />
          <input
            role="combobox"
            aria-expanded
            aria-controls={listId}
            aria-autocomplete="list"
            aria-activedescendant={
              options[current] ? `${listId}-${options[current].id}` : undefined
            }
            aria-label="Buscar"
            value={q}
            onChange={(event) => {
              setQ(event.target.value)
              setActive(0)
            }}
            onKeyDown={onKeyDown}
            placeholder="Buscar un torneo, un equipo, una persona o una sede…"
            className="h-12 w-full bg-transparent text-base outline-none placeholder:text-muted-foreground md:text-sm"
          />
        </div>
        <div
          id={listId}
          role="listbox"
          aria-label="Resultados"
          className="max-h-[min(60vh,420px)] overflow-y-auto p-1.5"
        >
          {groups.map(([group, items]) => (
            <div key={group}>
              <div
                className="px-2.5 pt-2 pb-1 text-xs font-semibold text-muted-foreground"
                aria-hidden
              >
                {group}
              </div>
              {items.map(([option, index]) => {
                const Icon = option.icon
                return (
                  <div
                    key={option.id}
                    id={`${listId}-${option.id}`}
                    role="option"
                    aria-selected={index === current}
                    tabIndex={-1}
                    onMouseMove={() => setActive(index)}
                    onClick={() => choose(option)}
                    onKeyDown={(event) =>
                      event.key === "Enter" && choose(option)
                    }
                    className={cn(
                      "flex cursor-pointer items-center gap-3 rounded-md px-2.5 py-2 text-sm",
                      index === current && "bg-accent text-accent-foreground",
                    )}
                  >
                    <Icon
                      className="size-4 shrink-0 text-muted-foreground"
                      aria-hidden
                    />
                    <span className="min-w-0 flex-1 truncate font-medium">
                      <span className="sr-only">{option.group}: </span>
                      {option.label}
                    </span>
                    {option.detail && (
                      <span className="max-w-[45%] shrink-0 truncate text-xs text-muted-foreground">
                        {option.detail}
                      </span>
                    )}
                  </div>
                )
              })}
            </div>
          ))}
          <p
            role="status"
            className={cn(
              "px-2.5 py-6 text-center text-sm text-muted-foreground",
              (searching || options.length > 0) && "sr-only py-0",
            )}
          >
            {searching
              ? "Buscando…"
              : options.length === 0
                ? `No encontramos nada con "${q.trim()}".`
                : `${options.length} resultados`}
          </p>
        </div>
      </DialogContent>
    </Dialog>
  )
}

/** El botón "Buscar" del encabezado y el atajo Ctrl K (⌘K en Mac), en las pantallas de
 * una organización. */
export const SearchCommand = () => {
  const { organization } = useCurrentOrganization()
  const [open, setOpen] = useState(false)

  useEffect(() => {
    if (!organization) return
    const onKeyDown = (event: globalThis.KeyboardEvent) => {
      if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === "k") {
        event.preventDefault()
        setOpen((current) => !current)
      }
    }
    window.addEventListener("keydown", onKeyDown)
    return () => window.removeEventListener("keydown", onKeyDown)
  }, [organization])

  if (!organization) return null
  const shortcut = isMac() ? "⌘K" : "Ctrl K"
  return (
    <>
      <Button
        variant="outline"
        size="sm"
        onClick={() => setOpen(true)}
        aria-keyshortcuts="Control+K Meta+K"
        className="ml-auto h-8 gap-2 px-2.5 text-muted-foreground sm:w-56 sm:justify-start"
      >
        <Search aria-hidden />
        <span className="hidden sm:inline">Buscar…</span>
        <span className="sr-only sm:hidden">Buscar</span>
        <kbd
          className="ml-auto hidden rounded border bg-muted px-1.5 font-sans text-[11px] font-medium sm:inline"
          aria-hidden
        >
          {shortcut}
        </kbd>
      </Button>
      <SearchDialog
        organization={organization}
        open={open}
        onOpenChange={setOpen}
      />
    </>
  )
}

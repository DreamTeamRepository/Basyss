import { useQuery } from "@tanstack/react-query"
import { Link as RouterLink } from "@tanstack/react-router"
import { CalendarDays, LayoutList } from "lucide-react"
import { useState } from "react"

import type { GroupPublic, StagePublic } from "@/client"
import {
  fixtureQueryOptions,
  stagesQueryOptions,
} from "@/components/Formats/queries"
import { PendingRows } from "@/components/People/PageStates"
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs"
import { formatSummary, slotsLabel } from "@/lib/formats"
import FixtureByDay from "./FixtureByDay"
import KnockoutFixture from "./KnockoutFixture"
import RoundRobinFixture from "./RoundRobinFixture"

interface GroupFixtureProps {
  orgSlug: string
  tournamentId: string
  stage: StagePublic
  group: GroupPublic
  canManage: boolean
}

/** El fixture de un cuadro: su encabezado y la vista de su formato. */
const GroupFixture = ({
  orgSlug,
  tournamentId,
  stage,
  group,
  canManage,
}: GroupFixtureProps) => {
  const { data: fixture, isPending } = useQuery(
    fixtureQueryOptions(orgSlug, tournamentId, group.id),
  )
  const View =
    group.format === "round_robin" ? RoundRobinFixture : KnockoutFixture

  return (
    <section
      aria-labelledby={`fixture-${group.id}`}
      className="flex flex-col gap-4"
    >
      <div>
        <h3 id={`fixture-${group.id}`} className="font-semibold">
          {group.name}
          {group.name !== stage.name && (
            <span className="font-normal text-muted-foreground">
              {" "}
              · {stage.name}
            </span>
          )}
        </h3>
        <p className="text-sm text-muted-foreground">
          {formatSummary(group, group.slots.length)} ·{" "}
          {slotsLabel(group.slots.length)}
        </p>
      </div>
      {isPending || !fixture ? (
        <PendingRows rows={3} />
      ) : (
        <View
          orgSlug={orgSlug}
          tournamentId={tournamentId}
          group={group}
          fixture={fixture}
          canManage={canManage}
        />
      )}
    </section>
  )
}

interface FixtureTabProps {
  orgSlug: string
  tournamentId: string
  canManage: boolean
}

type View = "group" | "day"

/**
 * La pestaña Fixture del torneo, en dos vistas: por cuadro (uno por vez, elegido de la
 * lista) o por día (los partidos de todos los cuadros, agrupados por fecha calendario).
 */
const FixtureTab = ({ orgSlug, tournamentId, canManage }: FixtureTabProps) => {
  const { data, isPending } = useQuery(
    stagesQueryOptions(orgSlug, tournamentId),
  )
  const [view, setView] = useState<View>("group")
  const groups = (data?.data ?? []).flatMap((stage) =>
    stage.groups.map((group) => ({ stage, group })),
  )
  const [selected, setSelected] = useState<string>()
  const current = groups.find(({ group }) => group.id === selected) ?? groups[0]

  if (isPending) return <PendingRows />

  if (!current) {
    return (
      <div className="flex flex-col items-center gap-3 rounded-lg border border-dashed px-4 py-16 text-center">
        <CalendarDays className="size-8 text-muted-foreground" aria-hidden />
        <p className="font-semibold">Todavía no hay cuadros</p>
        <p className="max-w-sm text-sm text-muted-foreground">
          El fixture se arma por cuadro. Primero armá las fases y sus cuadros en{" "}
          <RouterLink
            to="/$orgSlug/admin/torneos/$tournamentId/formato"
            params={{ orgSlug, tournamentId }}
            className="font-medium text-foreground underline underline-offset-4"
          >
            Formato
          </RouterLink>
          .
        </p>
      </div>
    )
  }

  const byGroup = (
    <Tabs
      value={current.group.id}
      onValueChange={setSelected}
      className="gap-6"
    >
      <div className="-mx-4 overflow-x-auto px-4 md:mx-0 md:px-0">
        <TabsList aria-label="Cuadros del torneo">
          {groups.map(({ stage, group }) => (
            <TabsTrigger
              key={group.id}
              value={group.id}
              title={`${group.name} · ${stage.name}`}
              className="px-3"
            >
              {group.name}
            </TabsTrigger>
          ))}
        </TabsList>
      </div>
      {groups.map(({ stage, group }) => (
        <TabsContent key={group.id} value={group.id}>
          <GroupFixture
            orgSlug={orgSlug}
            tournamentId={tournamentId}
            stage={stage}
            group={group}
            canManage={canManage}
          />
        </TabsContent>
      ))}
    </Tabs>
  )

  return (
    <div className="flex flex-col gap-4">
      <Tabs value={view} onValueChange={(value) => setView(value as View)}>
        <TabsList aria-label="Ver el fixture">
          <TabsTrigger value="group" className="px-3">
            <LayoutList aria-hidden />
            Por cuadro
          </TabsTrigger>
          <TabsTrigger value="day" className="px-3">
            <CalendarDays aria-hidden />
            Por día
          </TabsTrigger>
        </TabsList>
      </Tabs>
      {view === "day" ? (
        <FixtureByDay
          orgSlug={orgSlug}
          tournamentId={tournamentId}
          stages={data?.data ?? []}
          canManage={canManage}
        />
      ) : (
        byGroup
      )}
    </div>
  )
}

export default FixtureTab

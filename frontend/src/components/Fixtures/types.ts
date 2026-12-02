import type { FixturePublic, GroupPublic } from "@/client"

/** Lo que recibe la vista del fixture de cada formato. */
export interface FixtureViewProps {
  orgSlug: string
  tournamentId: string
  group: GroupPublic
  fixture: FixturePublic
  canManage: boolean
}

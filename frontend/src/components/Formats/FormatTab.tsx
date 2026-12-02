import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import {
  ArrowDown,
  ArrowUp,
  MoreHorizontal,
  Network,
  Pencil,
  Trash2,
} from "lucide-react"
import { useState } from "react"

import {
  type RegistrationPublic,
  type StagePublic,
  StagesService,
} from "@/client"
import { PendingRows } from "@/components/People/PageStates"
import { registrationsQueryOptions } from "@/components/Teams/queries"
import { Button } from "@/components/ui/button"
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu"
import useCustomToast from "@/hooks/useCustomToast"
import { handleError } from "@/utils"
import ConfirmDialog from "./ConfirmDialog"
import GroupCard from "./GroupCard"
import GroupDialog from "./GroupDialog"
import { stagesKey, stagesQueryOptions } from "./queries"
import StageDialog from "./StageDialog"

interface StageSectionProps {
  orgSlug: string
  tournamentId: string
  stage: StagePublic
  stages: StagePublic[]
  registrations: RegistrationPublic[]
  canManage: boolean
}

const groupsLabel = (count: number) =>
  count === 0
    ? "Sin cuadros"
    : count === 1
      ? "1 cuadro"
      : `${count} cuadros en paralelo`

/** Una fase con sus cuadros lado a lado (se juegan en paralelo). */
const StageSection = ({
  orgSlug,
  tournamentId,
  stage,
  stages,
  registrations,
  canManage,
}: StageSectionProps) => {
  const [renaming, setRenaming] = useState(false)
  const [deleting, setDeleting] = useState(false)
  const queryClient = useQueryClient()
  const { showSuccessToast, showErrorToast } = useCustomToast()
  const path = { org_slug: orgSlug, tournament_id: tournamentId }
  const invalidate = () =>
    queryClient.invalidateQueries({
      queryKey: stagesKey(orgSlug, tournamentId),
    })
  const index = stages.findIndex((other) => other.id === stage.id)

  const reorder = useMutation({
    mutationFn: (stageIds: string[]) =>
      StagesService.reorderStages({ path, body: { stage_ids: stageIds } }),
    onError: handleError.bind(showErrorToast),
    onSettled: invalidate,
  })

  const reorderGroups = useMutation({
    mutationFn: (groupIds: string[]) =>
      StagesService.reorderGroups({
        path: { ...path, stage_id: stage.id },
        body: { group_ids: groupIds },
      }),
    onError: handleError.bind(showErrorToast),
    onSettled: invalidate,
  })

  const moveGroup = (groupIndex: number, offset: -1 | 1) => {
    const ids = stage.groups.map((group) => group.id)
    const [moved] = ids.splice(groupIndex, 1)
    ids.splice(groupIndex + offset, 0, moved)
    reorderGroups.mutate(ids)
  }

  const remove = useMutation({
    mutationFn: () =>
      StagesService.deleteStage({ path: { ...path, stage_id: stage.id } }),
    onSuccess: () => {
      showSuccessToast(`Borraste la fase ${stage.name}`)
      setDeleting(false)
    },
    onError: handleError.bind(showErrorToast),
    onSettled: invalidate,
  })

  const move = (offset: number) => {
    const ids = stages.map((other) => other.id)
    const [moved] = ids.splice(index, 1)
    ids.splice(index + offset, 0, moved)
    reorder.mutate(ids)
  }

  return (
    <section
      aria-labelledby={`stage-${stage.id}`}
      className="flex flex-col gap-3"
    >
      <div className="flex flex-wrap items-center justify-between gap-x-4 gap-y-2">
        <div className="flex min-w-0 items-baseline gap-3">
          <h3
            id={`stage-${stage.id}`}
            className="text-base font-semibold break-words"
          >
            {stage.name}
          </h3>
          <span className="text-sm text-muted-foreground">
            {groupsLabel(stage.groups.length)}
          </span>
        </div>
        {canManage && (
          <div className="flex items-center gap-1">
            <GroupDialog
              orgSlug={orgSlug}
              tournamentId={tournamentId}
              stage={stage}
              stages={stages}
              registrations={registrations}
            />
            <DropdownMenu>
              <DropdownMenuTrigger asChild>
                <Button
                  variant="ghost"
                  size="icon-sm"
                  aria-label={`Acciones de la fase ${stage.name}`}
                >
                  <MoreHorizontal aria-hidden />
                </Button>
              </DropdownMenuTrigger>
              <DropdownMenuContent align="end">
                <DropdownMenuItem onSelect={() => setRenaming(true)}>
                  <Pencil aria-hidden />
                  Renombrar
                </DropdownMenuItem>
                <DropdownMenuItem
                  disabled={index === 0 || reorder.isPending}
                  onSelect={() => move(-1)}
                >
                  <ArrowUp aria-hidden />
                  Jugar antes
                </DropdownMenuItem>
                <DropdownMenuItem
                  disabled={index === stages.length - 1 || reorder.isPending}
                  onSelect={() => move(1)}
                >
                  <ArrowDown aria-hidden />
                  Jugar después
                </DropdownMenuItem>
                <DropdownMenuItem
                  variant="destructive"
                  onSelect={() => setDeleting(true)}
                >
                  <Trash2 aria-hidden />
                  Borrar
                </DropdownMenuItem>
              </DropdownMenuContent>
            </DropdownMenu>
            <StageDialog
              orgSlug={orgSlug}
              tournamentId={tournamentId}
              stage={stage}
              open={renaming}
              onOpenChange={setRenaming}
            />
            <ConfirmDialog
              open={deleting}
              onOpenChange={setDeleting}
              title="Borrar fase"
              description={
                <>
                  ¿Borrar la fase <strong>{stage.name}</strong> con sus cuadros
                  y sus cupos? No se puede deshacer.
                </>
              }
              confirmLabel="Borrar"
              loading={remove.isPending}
              onConfirm={() => remove.mutate()}
            />
          </div>
        )}
      </div>

      {stage.groups.length === 0 ? (
        <p className="rounded-lg border border-dashed px-4 py-6 text-center text-sm text-muted-foreground">
          {canManage
            ? "Esta fase todavía no tiene cuadros. Sumá uno: todos contra todos o eliminación."
            : "Esta fase todavía no tiene cuadros."}
        </p>
      ) : (
        <div className="grid gap-3 md:grid-cols-2 2xl:grid-cols-3">
          {stage.groups.map((group, groupIndex) => (
            <GroupCard
              key={group.id}
              orgSlug={orgSlug}
              tournamentId={tournamentId}
              stage={stage}
              stages={stages}
              group={group}
              registrations={registrations}
              canManage={canManage}
              onMove={(offset) => moveGroup(groupIndex, offset)}
              moving={reorderGroups.isPending}
            />
          ))}
        </div>
      )}
    </section>
  )
}

interface FormatTabProps {
  orgSlug: string
  tournamentId: string
  canManage: boolean
}

const EMPTY: RegistrationPublic[] = []

/** La pestaña Formato del torneo: las fases en orden, cada una con sus cuadros. */
const FormatTab = ({ orgSlug, tournamentId, canManage }: FormatTabProps) => {
  const { data, isPending } = useQuery(
    stagesQueryOptions(orgSlug, tournamentId),
  )
  const registrations = useQuery({
    ...registrationsQueryOptions(orgSlug, tournamentId),
    enabled: canManage,
  })
  const stages = data?.data ?? []

  return (
    <section aria-labelledby="format-title" className="flex flex-col gap-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div className="max-w-prose">
          <h2 id="format-title" className="text-base font-semibold">
            Formato
          </h2>
          <p className="text-sm text-muted-foreground">
            Las fases se juegan una después de otra; los cuadros de una misma
            fase, en paralelo.
          </p>
        </div>
        {canManage && (
          <StageDialog orgSlug={orgSlug} tournamentId={tournamentId} />
        )}
      </div>

      {isPending ? (
        <PendingRows />
      ) : stages.length === 0 ? (
        <div className="flex flex-col items-center gap-3 rounded-lg border border-dashed px-4 py-16 text-center">
          <Network className="size-8 text-muted-foreground" aria-hidden />
          <p className="font-semibold">Todavía no hay fases</p>
          <p className="max-w-sm text-sm text-muted-foreground">
            {canManage
              ? "Empezá por la primera, por ejemplo Fase regular, y sumale sus cuadros."
              : "El administrador de la organización todavía no armó el formato."}
          </p>
        </div>
      ) : (
        <ol className="flex flex-col gap-8">
          {stages.map((stage) => (
            <li key={stage.id}>
              <StageSection
                orgSlug={orgSlug}
                tournamentId={tournamentId}
                stage={stage}
                stages={stages}
                registrations={registrations.data?.data ?? EMPTY}
                canManage={canManage}
              />
            </li>
          ))}
        </ol>
      )}
    </section>
  )
}

export default FormatTab

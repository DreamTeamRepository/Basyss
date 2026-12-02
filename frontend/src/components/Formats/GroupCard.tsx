import { useMutation, useQueryClient } from "@tanstack/react-query"
import {
  ArrowDown,
  ArrowUp,
  MoreHorizontal,
  Pencil,
  Trash2,
  X,
} from "lucide-react"
import { useState } from "react"

import {
  type GroupPublic,
  type GroupSlotPublic,
  GroupsService,
  type RegistrationPublic,
  type StagePublic,
} from "@/client"
import { firstRoundPairs } from "@/components/Fixtures/knockout"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu"
import useCustomToast from "@/hooks/useCustomToast"
import { formatDetails, formatSummary, slotsLabel } from "@/lib/formats"
import { handleError } from "@/utils"
import AddSlotsDialog from "./AddSlotsDialog"
import ConfirmDialog from "./ConfirmDialog"
import GroupDialog from "./GroupDialog"
import { stagesKey } from "./queries"

interface GroupCardProps {
  orgSlug: string
  tournamentId: string
  stage: StagePublic
  stages: StagePublic[]
  group: GroupPublic
  registrations: RegistrationPublic[]
  canManage: boolean
  /** Mover el cuadro un lugar antes (-1) o después (1) en su fase; sin él, no se mueve. */
  onMove?: (offset: -1 | 1) => void
  /** Si se está guardando un orden nuevo de los cuadros de la fase. */
  moving?: boolean
}

const SlotLabel = ({ slot }: { slot: GroupSlotPublic }) =>
  slot.team ? (
    <>
      <span className="min-w-0 flex-1 truncate font-medium">
        {slot.team.name}
      </span>
      <span className="text-xs font-semibold text-muted-foreground tabular">
        {slot.team.short_name}
      </span>
    </>
  ) : (
    // Un cupo que se define cuando termina el cuadro de origen.
    <span className="min-w-0 flex-1 truncate text-muted-foreground">
      {slot.label}
    </span>
  )

/** Un cuadro de una fase: su formato en lenguaje claro y sus cupos en orden. */
const GroupCard = ({
  orgSlug,
  tournamentId,
  stage,
  stages,
  group,
  registrations,
  canManage,
  onMove,
  moving = false,
}: GroupCardProps) => {
  const [editing, setEditing] = useState(false)
  const [deleting, setDeleting] = useState(false)
  const queryClient = useQueryClient()
  const { showSuccessToast, showErrorToast } = useCustomToast()
  const path = {
    org_slug: orgSlug,
    tournament_id: tournamentId,
    group_id: group.id,
  }
  const invalidate = () =>
    queryClient.invalidateQueries({
      queryKey: stagesKey(orgSlug, tournamentId),
    })
  const editable = canManage && !group.has_fixture

  const reorder = useMutation({
    mutationFn: (slotIds: string[]) =>
      GroupsService.reorderSlots({ path, body: { slot_ids: slotIds } }),
    onError: handleError.bind(showErrorToast),
    onSettled: invalidate,
  })

  const removeSlot = useMutation({
    mutationFn: (slot: GroupSlotPublic) =>
      GroupsService.deleteSlot({ path: { ...path, slot_id: slot.id } }),
    onSuccess: (_, slot) =>
      showSuccessToast(`Sacaste ${slot.label} de ${group.name}`),
    onError: handleError.bind(showErrorToast),
    onSettled: invalidate,
  })

  const removeGroup = useMutation({
    mutationFn: () => GroupsService.deleteGroup({ path }),
    onSuccess: () => {
      showSuccessToast(`Borraste el cuadro ${group.name}`)
      setDeleting(false)
    },
    onError: handleError.bind(showErrorToast),
    onSettled: invalidate,
  })

  const move = (index: number, offset: number) => {
    const ids = group.slots.map((slot) => slot.id)
    const [moved] = ids.splice(index, 1)
    ids.splice(index + offset, 0, moved)
    reorder.mutate(ids)
  }

  const details = formatDetails(group)
  const busy = reorder.isPending || removeSlot.isPending
  const position = stage.groups.findIndex((other) => other.id === group.id)
  // En eliminación, el orden de los cupos es la siembra: define quién cruza con quién.
  const crossings =
    editable && group.format === "knockout" && group.slots.length >= 2
      ? firstRoundPairs(group.slots.length)
      : ""

  return (
    <article
      aria-labelledby={`group-${group.id}`}
      className="flex min-w-0 flex-col rounded-lg border bg-card"
    >
      <header className="flex items-start justify-between gap-2 border-b px-4 py-3">
        <div className="flex min-w-0 flex-col gap-1">
          <div className="flex flex-wrap items-center gap-2">
            <h4 id={`group-${group.id}`} className="font-semibold break-words">
              {group.name}
            </h4>
            {group.has_fixture && (
              <Badge variant="secondary">Fixture generado</Badge>
            )}
          </div>
          <p className="text-sm">{formatSummary(group, group.slots.length)}</p>
          {details.length > 0 && (
            <p className="text-xs text-muted-foreground">
              {details.join(" · ")}
            </p>
          )}
        </div>
        {canManage && (
          <DropdownMenu>
            <DropdownMenuTrigger asChild>
              <Button
                variant="ghost"
                size="icon-sm"
                aria-label={`Acciones de ${group.name}`}
              >
                <MoreHorizontal aria-hidden />
              </Button>
            </DropdownMenuTrigger>
            <DropdownMenuContent align="end">
              <DropdownMenuItem onSelect={() => setEditing(true)}>
                <Pencil aria-hidden />
                Editar
              </DropdownMenuItem>
              {onMove && stage.groups.length > 1 && (
                <>
                  <DropdownMenuItem
                    disabled={position === 0 || moving}
                    onSelect={() => onMove(-1)}
                  >
                    <ArrowUp aria-hidden />
                    Mover antes
                  </DropdownMenuItem>
                  <DropdownMenuItem
                    disabled={position === stage.groups.length - 1 || moving}
                    onSelect={() => onMove(1)}
                  >
                    <ArrowDown aria-hidden />
                    Mover después
                  </DropdownMenuItem>
                </>
              )}
              <DropdownMenuItem
                variant="destructive"
                onSelect={() => setDeleting(true)}
              >
                <Trash2 aria-hidden />
                Borrar
              </DropdownMenuItem>
            </DropdownMenuContent>
          </DropdownMenu>
        )}
      </header>

      <div className="flex flex-1 flex-col">
        <p className="sr-only">{slotsLabel(group.slots.length)}</p>
        {group.slots.length === 0 ? (
          <p className="px-4 py-6 text-center text-sm text-muted-foreground">
            Todavía no tiene cupos.
          </p>
        ) : (
          <ol
            aria-label={`Cupos de ${group.name}`}
            className="divide-y text-sm"
          >
            {group.slots.map((slot, index) => (
              <li
                key={slot.id}
                className="flex min-h-11 items-center gap-3 px-4 py-1.5"
              >
                <span
                  className="grid size-6 shrink-0 place-items-center rounded-sm bg-muted text-xs font-semibold tabular"
                  aria-hidden
                >
                  {slot.seed}
                </span>
                <SlotLabel slot={slot} />
                {editable && (
                  <div className="-mr-2 flex shrink-0">
                    <Button
                      variant="ghost"
                      size="icon-sm"
                      aria-label={`Subir ${slot.label}`}
                      disabled={busy || index === 0}
                      onClick={() => move(index, -1)}
                    >
                      <ArrowUp aria-hidden />
                    </Button>
                    <Button
                      variant="ghost"
                      size="icon-sm"
                      aria-label={`Bajar ${slot.label}`}
                      disabled={busy || index === group.slots.length - 1}
                      onClick={() => move(index, 1)}
                    >
                      <ArrowDown aria-hidden />
                    </Button>
                    <Button
                      variant="ghost"
                      size="icon-sm"
                      aria-label={`Sacar ${slot.label}`}
                      disabled={busy}
                      onClick={() => removeSlot.mutate(slot)}
                    >
                      <X aria-hidden />
                    </Button>
                  </div>
                )}
              </li>
            ))}
          </ol>
        )}
        {crossings && (
          <p className="border-t px-4 py-2 text-xs text-muted-foreground">
            El orden arma los cruces: {crossings}.
          </p>
        )}
        {canManage && (
          <div className="mt-auto border-t px-2 py-1.5">
            {group.has_fixture ? (
              <p className="px-2 py-1 text-xs text-muted-foreground">
                Para cambiar los cupos, primero borrá el fixture del cuadro.
              </p>
            ) : (
              <AddSlotsDialog
                orgSlug={orgSlug}
                tournamentId={tournamentId}
                stage={stage}
                stages={stages}
                group={group}
                registrations={registrations}
              />
            )}
          </div>
        )}
      </div>

      {canManage && (
        <>
          <GroupDialog
            orgSlug={orgSlug}
            tournamentId={tournamentId}
            stage={stage}
            stages={stages}
            registrations={registrations}
            group={group}
            open={editing}
            onOpenChange={setEditing}
          />
          <ConfirmDialog
            open={deleting}
            onOpenChange={setDeleting}
            title="Borrar cuadro"
            description={
              <>
                ¿Borrar <strong>{group.name}</strong> con sus cupos
                {group.has_fixture ? " y su fixture" : ""}? No se puede
                deshacer.
              </>
            }
            confirmLabel="Borrar"
            loading={removeGroup.isPending}
            onConfirm={() => removeGroup.mutate()}
          />
        </>
      )}
    </article>
  )
}

export default GroupCard

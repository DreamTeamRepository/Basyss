import { zodResolver } from "@hookform/resolvers/zod"
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import { Ban, UserCog, X } from "lucide-react"
import { useId, useState } from "react"
import { useForm } from "react-hook-form"
import { z } from "zod"

import {
  type InvitationCreated,
  type InvitationPublic,
  type MemberPublic,
  OrgsService,
  type TeamDelegateInvite,
  type TeamDelegatePublic,
  type TeamPublic,
  TeamsService,
} from "@/client"
import { InvitationLink } from "@/components/Common/InvitationLink"
import {
  invitationsQueryOptions,
  membersQueryOptions,
} from "@/components/Organization/queries"
import ResendInvitation from "@/components/Organization/ResendInvitation"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
  DialogTrigger,
} from "@/components/ui/dialog"
import {
  Form,
  FormControl,
  FormDescription,
  FormField,
  FormItem,
  FormLabel,
  FormMessage,
} from "@/components/ui/form"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { LoadingButton } from "@/components/ui/loading-button"
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select"
import { Skeleton } from "@/components/ui/skeleton"
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs"
import useCustomToast from "@/hooks/useCustomToast"
import { useEmailsEnabled } from "@/hooks/usePublicSettings"
import { formatDate } from "@/lib/dates"
import { handleError } from "@/utils"
import {
  delegateName,
  invitationsKey,
  pendingDelegateInvitations,
  teamsKey,
} from "./queries"

interface TeamDelegatesProps {
  orgSlug: string
  team: TeamPublic
}

type Tab = "pick" | "invite"

/**
 * Los delegados de un equipo: el administrador los elige entre los usuarios con
 * membresía de delegado en la organización o invita a uno por email (al aceptar, queda
 * asignado), y los quita. Las invitaciones pendientes del equipo se ven, se reenvían y se
 * anulan acá.
 */
const TeamDelegates = ({ orgSlug, team }: TeamDelegatesProps) => {
  const [isOpen, setIsOpen] = useState(false)
  // Sin elegir, la pestaña sale de si hay delegados para elegir.
  const [tab, setTab] = useState<Tab | null>(null)
  const queryClient = useQueryClient()
  const { showSuccessToast, showErrorToast } = useCustomToast()
  const members = useQuery({ ...membersQueryOptions(orgSlug), enabled: isOpen })
  const invitations = useQuery({
    ...invitationsQueryOptions(orgSlug),
    enabled: isOpen,
  })

  const assigned = new Set(team.delegates.map((delegate) => delegate.user_id))
  // Una fila por usuario con membresía de delegado que todavía no delega este equipo.
  const candidates = (members.data?.data ?? []).filter(
    (member) => member.role === "delegate" && !assigned.has(member.user_id),
  )
  const hasDelegates = (members.data?.data ?? []).some(
    (member) => member.role === "delegate",
  )
  const pending = pendingDelegateInvitations(invitations.data?.data, team.id)
  const activeTab: Tab = tab ?? (candidates.length > 0 ? "pick" : "invite")

  const remove = useMutation({
    mutationFn: (delegate: TeamDelegatePublic) =>
      TeamsService.removeTeamDelegate({
        path: {
          org_slug: orgSlug,
          team_id: team.id,
          user_id: delegate.user_id,
        },
      }),
    onSuccess: (_, delegate) =>
      showSuccessToast(
        `Quitaste a ${delegateName(delegate)} de los delegados de ${team.name}`,
      ),
    onError: handleError.bind(showErrorToast),
    onSettled: () =>
      queryClient.invalidateQueries({ queryKey: teamsKey(orgSlug) }),
  })

  const revoke = useMutation({
    mutationFn: (invitation: InvitationPublic) =>
      OrgsService.deleteInvitation({
        path: { org_slug: orgSlug, invitation_id: invitation.id },
      }),
    onSuccess: (_, invitation) =>
      showSuccessToast(`Anulaste la invitación a ${invitation.email}`),
    onError: handleError.bind(showErrorToast),
    onSettled: () =>
      queryClient.invalidateQueries({ queryKey: invitationsKey(orgSlug) }),
  })

  const onOpenChange = (open: boolean) => {
    setIsOpen(open)
    if (open) setTab(null)
  }

  return (
    <Dialog open={isOpen} onOpenChange={onOpenChange}>
      <DialogTrigger asChild>
        <Button
          variant="ghost"
          size="sm"
          aria-label={`Delegados de ${team.name}`}
        >
          <UserCog aria-hidden />
          <span className="hidden lg:inline">Delegados</span>
        </Button>
      </DialogTrigger>
      <DialogContent className="max-h-[90vh] overflow-y-auto sm:max-w-md">
        <DialogHeader>
          <DialogTitle>Delegados de {team.name}</DialogTitle>
          <DialogDescription>
            Representan al equipo y cargan su plantel en cada torneo.
          </DialogDescription>
        </DialogHeader>

        {/* min-w-0: que un email largo no ensanche el diálogo en el celular. */}
        <section aria-label="Delegados asignados" className="min-w-0 py-2">
          {team.delegates.length === 0 && pending.length === 0 ? (
            <p className="rounded-lg border border-dashed px-3 py-4 text-center text-sm text-muted-foreground">
              Todavía no tiene delegados.
            </p>
          ) : (
            <ul className="divide-y rounded-lg border">
              {team.delegates.map((delegate) => (
                <li
                  key={delegate.user_id}
                  className="flex items-center gap-3 px-3 py-2"
                >
                  <div className="min-w-0 flex-1">
                    <p className="truncate text-sm font-medium">
                      {delegateName(delegate)}
                    </p>
                    {delegate.full_name && (
                      <p className="truncate text-xs text-muted-foreground">
                        {delegate.email}
                      </p>
                    )}
                  </div>
                  <Button
                    variant="ghost"
                    size="sm"
                    aria-label={`Quitar a ${delegateName(delegate)}`}
                    disabled={remove.isPending}
                    onClick={() => remove.mutate(delegate)}
                  >
                    <X aria-hidden />
                    Quitar
                  </Button>
                </li>
              ))}
              {pending.map((invitation) => (
                <li
                  key={invitation.id}
                  className="flex items-center gap-3 px-3 py-2"
                >
                  <div className="min-w-0 flex-1">
                    <p className="text-sm font-medium break-words">
                      {invitation.email}
                    </p>
                    <p className="mt-0.5 flex flex-wrap items-center gap-x-2 gap-y-1 text-xs text-muted-foreground">
                      <Badge variant="warning">Invitación pendiente</Badge>
                      <span>Vence el {formatDate(invitation.expires_at)}</span>
                    </p>
                  </div>
                  <div className="flex shrink-0 flex-col items-end sm:flex-row">
                    <ResendInvitation
                      orgSlug={orgSlug}
                      invitation={invitation}
                    />
                    <Button
                      variant="ghost"
                      size="sm"
                      aria-label={`Anular la invitación a ${invitation.email}`}
                      disabled={revoke.isPending}
                      onClick={() => revoke.mutate(invitation)}
                    >
                      <Ban aria-hidden />
                      Anular
                    </Button>
                  </div>
                </li>
              ))}
            </ul>
          )}
        </section>

        <Tabs
          value={activeTab}
          onValueChange={(value) => setTab(value as Tab)}
          className="min-w-0 gap-3"
        >
          <TabsList className="w-full">
            <TabsTrigger value="pick">De la organización</TabsTrigger>
            <TabsTrigger value="invite">Invitar por email</TabsTrigger>
          </TabsList>
          <TabsContent value="pick">
            {members.isPending ? (
              <Skeleton className="h-9 w-full" />
            ) : candidates.length > 0 ? (
              <PickDelegate
                orgSlug={orgSlug}
                team={team}
                candidates={candidates}
                onAssigned={() => setTab("pick")}
              />
            ) : (
              <p className="text-sm text-muted-foreground">
                {hasDelegates
                  ? "Todos los delegados de la organización ya delegan este equipo."
                  : "No hay delegados en la organización."}{" "}
                Para sumar uno,{" "}
                <button
                  type="button"
                  className="font-medium text-foreground underline underline-offset-4"
                  onClick={() => setTab("invite")}
                >
                  invitalo por email
                </button>
                .
              </p>
            )}
          </TabsContent>
          <TabsContent value="invite">
            <InviteDelegate
              orgSlug={orgSlug}
              team={team}
              onAssigned={() => setTab("pick")}
            />
          </TabsContent>
        </Tabs>

        <DialogFooter className="mt-2">
          <Button variant="outline" onClick={() => setIsOpen(false)}>
            Listo
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}

/** Elegir entre los usuarios que ya son delegados de la organización. */
function PickDelegate({
  orgSlug,
  team,
  candidates,
  onAssigned,
}: {
  orgSlug: string
  team: TeamPublic
  candidates: MemberPublic[]
  /** Para quedarse en esta pestaña aunque ya no queden delegados para elegir. */
  onAssigned: () => void
}) {
  const [userId, setUserId] = useState("")
  const selectId = useId()
  const queryClient = useQueryClient()
  const { showSuccessToast, showErrorToast } = useCustomToast()

  const add = useMutation({
    mutationFn: async (user_id: string) =>
      (
        await TeamsService.addTeamDelegate({
          path: { org_slug: orgSlug, team_id: team.id },
          body: { user_id },
        })
      ).data,
    onSuccess: (saved, user_id) => {
      const added = saved.delegates.find((d) => d.user_id === user_id)
      showSuccessToast(
        added
          ? `Asignaste a ${delegateName(added)} como delegado de ${team.name}`
          : `Asignaste un delegado a ${team.name}`,
      )
      setUserId("")
      onAssigned()
    },
    onError: handleError.bind(showErrorToast),
    onSettled: () =>
      queryClient.invalidateQueries({ queryKey: teamsKey(orgSlug) }),
  })

  return (
    <form
      noValidate
      className="flex flex-col gap-2"
      onSubmit={(event) => {
        event.preventDefault()
        if (userId) add.mutate(userId)
      }}
    >
      <Label htmlFor={selectId}>Asignar un delegado</Label>
      <div className="flex flex-col gap-2 sm:flex-row">
        <Select value={userId} onValueChange={setUserId}>
          <SelectTrigger id={selectId} className="w-full sm:flex-1">
            <SelectValue placeholder="Elegí un delegado" />
          </SelectTrigger>
          {/* Que un email largo no saque la lista de la pantalla del celular. */}
          <SelectContent className="max-w-[calc(100vw-2rem)]">
            {candidates.map((member) => (
              <SelectItem
                key={member.user_id}
                value={member.user_id}
                className="*:[span]:last:min-w-0"
              >
                <span className="truncate">
                  {member.full_name
                    ? `${member.full_name} · ${member.email}`
                    : member.email}
                </span>
              </SelectItem>
            ))}
          </SelectContent>
        </Select>
        <LoadingButton type="submit" loading={add.isPending} disabled={!userId}>
          Asignar
        </LoadingButton>
      </div>
    </form>
  )
}

const inviteSchema = z.object({
  email: z.email({ message: "El email no es válido" }).max(255),
}) satisfies z.ZodType<TeamDelegateInvite>

/**
 * Invitar por email. Si ya es delegado de la organización, queda asignado en el acto; si
 * no, se le manda la invitación (o, sin email, se muestra el link para pasárselo).
 */
function InviteDelegate({
  orgSlug,
  team,
  onAssigned,
}: {
  orgSlug: string
  team: TeamPublic
  onAssigned: () => void
}) {
  const [created, setCreated] = useState<InvitationCreated | null>(null)
  const emailsEnabled = useEmailsEnabled()
  const queryClient = useQueryClient()
  const { showSuccessToast, showErrorToast } = useCustomToast()

  const form = useForm<TeamDelegateInvite>({
    resolver: zodResolver(inviteSchema),
    mode: "onSubmit",
    criteriaMode: "all",
    defaultValues: { email: "" },
  })

  const mutation = useMutation({
    mutationFn: async (data: TeamDelegateInvite) =>
      (
        await TeamsService.inviteTeamDelegate({
          path: { org_slug: orgSlug, team_id: team.id },
          body: data,
        })
      ).data,
    onSuccess: ({ team: saved, invitation }, data) => {
      form.reset()
      if (!invitation) {
        // Ya era delegado de la organización: quedó asignado.
        const added = saved.delegates.find(
          (d) => d.email.toLowerCase() === data.email.toLowerCase(),
        )
        showSuccessToast(
          `Asignaste a ${added ? delegateName(added) : data.email} como delegado de ${team.name}`,
        )
        onAssigned()
        return
      }
      if (invitation.link) {
        setCreated(invitation)
        return
      }
      showSuccessToast(`Le enviamos la invitación a ${invitation.email}`)
    },
    // Por ejemplo, el 404 si alguien borró el equipo mientras tanto.
    onError: handleError.bind(showErrorToast),
    onSettled: () => {
      queryClient.invalidateQueries({ queryKey: teamsKey(orgSlug) })
      queryClient.invalidateQueries({ queryKey: invitationsKey(orgSlug) })
    },
  })

  if (created?.link) {
    return (
      <div className="flex flex-col">
        <InvitationLink
          link={created.link}
          email={created.email}
          expiresAt={created.expires_at}
        />
        <Button
          variant="outline"
          className="self-start"
          onClick={() => setCreated(null)}
        >
          Invitar a otro
        </Button>
      </div>
    )
  }

  return (
    <Form {...form}>
      <form
        noValidate
        onSubmit={form.handleSubmit((data) => mutation.mutate(data))}
      >
        <FormField
          control={form.control}
          name="email"
          render={({ field }) => (
            <FormItem>
              <FormLabel>Email del delegado</FormLabel>
              <div className="flex flex-col gap-2 sm:flex-row sm:items-start">
                <FormControl>
                  <Input
                    placeholder="nombre@ejemplo.com"
                    type="email"
                    className="sm:flex-1"
                    {...field}
                    required
                  />
                </FormControl>
                <LoadingButton type="submit" loading={mutation.isPending}>
                  {emailsEnabled === false ? "Crear link" : "Invitar"}
                </LoadingButton>
              </div>
              <FormMessage />
              <FormDescription>
                {emailsEnabled === false
                  ? "Se crea un link para sumarse a la organización: lo copiás y se lo mandás."
                  : "Le llega un email con un link para sumarse a la organización."}{" "}
                Cuando acepta, queda como delegado de {team.name}. Si ya es
                delegado de la organización, queda asignado ahora.
              </FormDescription>
            </FormItem>
          )}
        />
      </form>
    </Form>
  )
}

export default TeamDelegates

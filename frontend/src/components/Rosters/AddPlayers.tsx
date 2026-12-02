import { zodResolver } from "@hookform/resolvers/zod"
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import { History, UserPlus } from "lucide-react"
import { type FormEvent, type ReactNode, useId, useState } from "react"
import { useForm } from "react-hook-form"
import { toast } from "sonner"
import { z } from "zod"

import {
  type RosterCandidate,
  type RosterEntryPublic,
  type RosterNewPlayer,
  RosterService,
} from "@/client"
import SearchInput from "@/components/Common/SearchInput"
import ContactFields, { contactSchema } from "@/components/People/ContactFields"
import { ConsentAlert, MinorBadge } from "@/components/People/columns"
import { httpStatus, validationField } from "@/components/People/errors"
import IdentityFields from "@/components/People/IdentityFields"
import { peopleKey } from "@/components/People/queries"
import { Button } from "@/components/ui/button"
import { Checkbox } from "@/components/ui/checkbox"
import {
  Dialog,
  DialogClose,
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
  FormField,
  FormItem,
  FormLabel,
  FormMessage,
} from "@/components/ui/form"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { LoadingButton } from "@/components/ui/loading-button"
import { RadioGroup, RadioGroupItem } from "@/components/ui/radio-group"
import { Skeleton } from "@/components/ui/skeleton"
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs"
import useCustomToast from "@/hooks/useCustomToast"
import useDebouncedValue from "@/hooks/useDebouncedValue"
import {
  checkIdentity,
  fullName,
  identityFormSchema,
  normalizeDocument,
  sortName,
  todayIso,
} from "@/lib/people"
import { extractErrorMessage, handleError } from "@/utils"
import {
  candidatesQueryOptions,
  isStaff,
  JERSEY_ERROR,
  parseJersey,
  playersLabel,
  type RosterRef,
  rosterPath,
  rostersKey,
  STAFF_ROLE_LABEL,
  type StaffRole,
} from "./queries"

interface AddProps {
  roster: RosterRef
  teamName: string
}

interface StepProps extends AddProps {
  onDone: () => void
}

/** El aviso del alta de una persona en el cuerpo técnico. */
export const staffAdded = (entry: RosterEntryPublic, teamName: string) =>
  `${fullName(entry)} es ${
    entry.role === "head_coach" ? "DT" : "asistente"
  } de ${teamName}`

/** La fecha de alta, con hoy por defecto. */
const JoinedOnField = ({
  value,
  onChange,
}: {
  value: string
  onChange: (value: string) => void
}) => {
  const id = useId()
  return (
    <div className="flex flex-col gap-2">
      <Label htmlFor={id}>Fecha de alta</Label>
      <Input
        id={id}
        type="date"
        className="w-fit"
        value={value}
        onChange={(event) => onChange(event.target.value)}
      />
    </div>
  )
}

// --- Elegir entre los que ya pasaron por la liga ----------------------------------------

/**
 * Las personas de la organización que se pueden sumar con ese rol: las de torneos
 * anteriores o cargadas por la organización. El backend ya saca a quien está en otro
 * equipo del torneo (sin pases) y a quien ya está activo en este plantel.
 */
const useCandidates = (roster: RosterRef, role: "player" | StaffRole) => {
  const [search, setSearch] = useState("")
  const q = useDebouncedValue(search.trim())
  const query = useQuery(candidatesQueryOptions(roster, role, q))
  // Nadie para elegir, sin buscar nada (la primera temporada): solo el estado vacío.
  const nobody =
    !query.isPending && (query.data?.count ?? 0) === 0 && !q && !search
  return { search, setSearch, q, query, nobody }
}

interface CandidatesProps {
  candidates: ReturnType<typeof useCandidates>
  /** Qué se busca, para el buscador: "jugadores" o "personas". */
  noun: string
  /** Sin nadie para elegir y sin búsqueda: lo que se dice. */
  emptyTitle: string
  /** Lleva a la pestaña "Persona nueva". */
  onNew: () => void
  children: (people: RosterCandidate[]) => ReactNode
}

/** El buscador, la carga, el estado vacío y la lista de los que ya pasaron por la liga. */
const Candidates = ({
  candidates,
  noun,
  emptyTitle,
  onNew,
  children,
}: CandidatesProps) => {
  const { search, setSearch, query, nobody } = candidates
  const people = query.data?.data ?? []
  if (nobody) {
    return (
      <div className="flex flex-col items-center gap-3 rounded-lg border border-dashed px-4 py-10 text-center">
        <History className="size-7 text-muted-foreground" aria-hidden />
        <p className="font-semibold">{emptyTitle}</p>
        <p className="max-w-sm text-sm text-muted-foreground">
          Quienes cargues como persona nueva quedan en la liga y aparecen acá en
          los próximos torneos.
        </p>
        <Button type="button" variant="outline" onClick={onNew}>
          <UserPlus aria-hidden />
          Cargar persona nueva
        </Button>
      </div>
    )
  }
  return (
    <div className="flex min-h-0 flex-col gap-4">
      <SearchInput
        label={`Buscar ${noun} que ya pasaron por la liga`}
        placeholder="Buscar por nombre o documento…"
        value={search}
        onChange={setSearch}
        className="sm:w-full"
      />
      {query.isPending ? (
        <div className="flex flex-col gap-2" aria-busy="true">
          <span className="sr-only">Cargando…</span>
          <Skeleton className="h-10 w-full" />
          <Skeleton className="h-10 w-full" />
          <Skeleton className="h-10 w-full" />
        </div>
      ) : people.length === 0 ? (
        <p className="rounded-lg border border-dashed px-3 py-6 text-center text-sm text-muted-foreground">
          Nadie coincide con la búsqueda.{" "}
          <button
            type="button"
            className="font-medium text-foreground underline underline-offset-4"
            onClick={onNew}
          >
            Cargalo como persona nueva
          </button>
        </p>
      ) : (
        children(people)
      )}
    </div>
  )
}

const PersonName = ({ person }: { person: RosterCandidate }) => (
  <>
    <span className="truncate">{sortName(person)}</span>
    {person.needs_consent ? (
      <ConsentAlert />
    ) : (
      person.is_minor && <MinorBadge />
    )}
  </>
)

interface PickProps extends StepProps {
  onNew: () => void
}

const PickPlayers = ({ roster, teamName, onDone, onNew }: PickProps) => {
  const candidates = useCandidates(roster, "player")
  // Camiseta elegida (texto del campo) por persona marcada.
  const [selected, setSelected] = useState<Map<string, string>>(new Map())
  const [joinedOn, setJoinedOn] = useState(todayIso())
  const [problem, setProblem] = useState<string | null>(null)
  const queryClient = useQueryClient()
  const { showSuccessToast, showErrorToast } = useCustomToast()
  const names = new Map(
    (candidates.query.data?.data ?? []).map((person) => [
      person.person_id,
      person,
    ]),
  )

  const mutation = useMutation({
    mutationFn: async (body: {
      players: { person_id: string; jersey_number: number | null }[]
      joined_on: string | null
    }) =>
      (
        await RosterService.createRosterEntries({
          path: rosterPath(roster),
          body,
        })
      ).data,
    onSuccess: (created) => {
      showSuccessToast(
        created.count === 1
          ? `Diste de alta a ${fullName(created.data[0])} en ${teamName}`
          : `Diste de alta ${playersLabel(created.count)} en ${teamName}`,
      )
      onDone()
    },
    onError: handleError.bind(showErrorToast),
    onSettled: () => {
      queryClient.invalidateQueries({ queryKey: rostersKey(roster.orgSlug) })
    },
  })

  const toggle = (personId: string, checked: boolean) => {
    setProblem(null)
    setSelected((current) => {
      const next = new Map(current)
      if (checked) next.set(personId, "")
      else next.delete(personId)
      return next
    })
  }

  const onSubmit = (event: FormEvent) => {
    event.preventDefault()
    if (selected.size === 0) {
      setProblem("Elegí al menos un jugador")
      return
    }
    const body = []
    for (const [personId, jersey] of selected) {
      const number = parseJersey(jersey)
      if (number === undefined) {
        const person = names.get(personId)
        setProblem(
          person ? `${JERSEY_ERROR} (${fullName(person)})` : JERSEY_ERROR,
        )
        return
      }
      body.push({ person_id: personId, jersey_number: number })
    }
    mutation.mutate({ players: body, joined_on: joinedOn || null })
  }

  return (
    <form
      noValidate
      onSubmit={onSubmit}
      className="flex min-h-0 flex-col gap-4"
    >
      <p className="text-sm text-muted-foreground">
        Jugadores de torneos anteriores o cargados por la organización. No
        aparecen los que juegan en otro equipo de este torneo.
      </p>
      <Candidates
        candidates={candidates}
        noun="jugadores"
        emptyTitle="Todavía no hay jugadores de otros torneos"
        onNew={onNew}
      >
        {(people) => (
          <fieldset
            className="flex min-h-0 flex-col"
            aria-describedby={problem ? "add-players-problem" : undefined}
          >
            <legend className="sr-only">
              Jugadores que ya jugaron en la liga
            </legend>
            <ul className="max-h-72 min-h-0 divide-y overflow-y-auto rounded-lg border">
              {people.map((person) => {
                const id = `pick-${person.person_id}`
                const checked = selected.has(person.person_id)
                return (
                  <li
                    key={person.person_id}
                    className="flex min-h-11 items-center gap-3 px-3 py-1.5 hover:bg-accent/50"
                  >
                    <Checkbox
                      id={id}
                      checked={checked}
                      onCheckedChange={(value) =>
                        toggle(person.person_id, value === true)
                      }
                    />
                    <Label
                      htmlFor={id}
                      className="flex min-w-0 flex-1 cursor-pointer flex-wrap items-center gap-x-2 gap-y-1 py-1 font-normal"
                    >
                      <PersonName person={person} />
                    </Label>
                    {checked && (
                      <Input
                        aria-label={`Camiseta de ${fullName(person)}`}
                        placeholder="N.º"
                        inputMode="numeric"
                        maxLength={2}
                        className="h-8 w-16 text-center tabular"
                        value={selected.get(person.person_id)}
                        onChange={(event) => {
                          setProblem(null)
                          setSelected((current) =>
                            new Map(current).set(
                              person.person_id,
                              event.target.value,
                            ),
                          )
                        }}
                      />
                    )}
                  </li>
                )
              })}
            </ul>
          </fieldset>
        )}
      </Candidates>
      {!candidates.nobody && (
        <>
          <JoinedOnField value={joinedOn} onChange={setJoinedOn} />
          {problem && (
            <p
              id="add-players-problem"
              role="alert"
              className="text-sm text-destructive"
            >
              {problem}
            </p>
          )}
          <DialogFooter>
            <DialogClose asChild>
              <Button variant="outline" disabled={mutation.isPending}>
                Cancelar
              </Button>
            </DialogClose>
            <LoadingButton type="submit" loading={mutation.isPending}>
              {selected.size
                ? `Dar de alta ${playersLabel(selected.size)}`
                : "Dar de alta"}
            </LoadingButton>
          </DialogFooter>
        </>
      )}
    </form>
  )
}

interface PickStaffProps extends PickProps {
  rosterRole: StaffRole
}

/** Una persona que ya pasó por la liga, para el cuerpo técnico (de a una). */
export const PickStaff = ({
  roster,
  teamName,
  rosterRole: role,
  onDone,
  onNew,
}: PickStaffProps) => {
  const candidates = useCandidates(roster, role)
  const [personId, setPersonId] = useState("")
  const [joinedOn, setJoinedOn] = useState(todayIso())
  const [problem, setProblem] = useState<string | null>(null)
  const queryClient = useQueryClient()
  const { showSuccessToast, showErrorToast } = useCustomToast()

  const mutation = useMutation({
    mutationFn: async (body: { person_id: string; joined_on: string | null }) =>
      (
        await RosterService.createRosterEntries({
          path: rosterPath(roster),
          body: {
            players: [{ person_id: body.person_id }],
            role,
            joined_on: body.joined_on,
          },
        })
      ).data,
    onSuccess: (created) => {
      showSuccessToast(staffAdded(created.data[0], teamName))
      onDone()
    },
    onError: handleError.bind(showErrorToast),
    onSettled: () => {
      queryClient.invalidateQueries({ queryKey: rostersKey(roster.orgSlug) })
      queryClient.invalidateQueries({ queryKey: peopleKey(roster.orgSlug) })
    },
  })

  const onSubmit = (event: FormEvent) => {
    event.preventDefault()
    if (!personId) {
      setProblem("Elegí a una persona")
      return
    }
    mutation.mutate({ person_id: personId, joined_on: joinedOn || null })
  }

  return (
    <form
      noValidate
      onSubmit={onSubmit}
      className="flex min-h-0 flex-col gap-4"
    >
      <p className="text-sm text-muted-foreground">
        Personas de torneos anteriores o cargadas por la organización. Quien no
        tenga el rol de entrenador, lo suma.
      </p>
      <Candidates
        candidates={candidates}
        noun="personas"
        emptyTitle="Todavía no hay nadie de otros torneos"
        onNew={onNew}
      >
        {(people) => (
          <RadioGroup
            aria-label="Personas que ya pasaron por la liga"
            aria-describedby={problem ? "add-staff-problem" : undefined}
            value={personId}
            onValueChange={(value) => {
              setProblem(null)
              setPersonId(value)
            }}
            className="max-h-72 min-h-0 gap-0 divide-y overflow-y-auto rounded-lg border"
          >
            {people.map((person) => {
              const id = `pick-staff-${person.person_id}`
              return (
                <div
                  key={person.person_id}
                  className="flex min-h-11 items-center gap-3 px-3 py-1.5 hover:bg-accent/50"
                >
                  <RadioGroupItem value={person.person_id} id={id} />
                  <Label
                    htmlFor={id}
                    className="flex min-w-0 flex-1 cursor-pointer flex-wrap items-center gap-x-2 gap-y-1 py-1 font-normal"
                  >
                    <PersonName person={person} />
                    {person.is_coach && (
                      <span className="text-xs text-muted-foreground">
                        Entrenador
                      </span>
                    )}
                  </Label>
                </div>
              )
            })}
          </RadioGroup>
        )}
      </Candidates>
      {!candidates.nobody && (
        <>
          <JoinedOnField value={joinedOn} onChange={setJoinedOn} />
          {problem && (
            <p
              id="add-staff-problem"
              role="alert"
              className="text-sm text-destructive"
            >
              {problem}
            </p>
          )}
          <DialogFooter>
            <DialogClose asChild>
              <Button variant="outline" disabled={mutation.isPending}>
                Cancelar
              </Button>
            </DialogClose>
            <LoadingButton type="submit" loading={mutation.isPending}>
              {`Sumar como ${STAFF_ROLE_LABEL[role]}`}
            </LoadingButton>
          </DialogFooter>
        </>
      )}
    </form>
  )
}

// --- Cargar una persona nueva ---------------------------------------------------------

const newPersonSchema = identityFormSchema
  .extend(contactSchema.shape)
  .extend({ jersey_number: z.string(), joined_on: z.string() })
  .superRefine((data, ctx) => {
    checkIdentity(data, ctx, { required: true })
    if (parseJersey(data.jersey_number) === undefined) {
      ctx.addIssue({
        code: "custom",
        path: ["jersey_number"],
        message: JERSEY_ERROR,
      })
    }
  })

type NewPersonForm = z.infer<typeof newPersonSchema>

const NEW_PERSON_FIELDS = [
  "first_name",
  "last_name",
  "birth_date",
  "document_number",
  "contact_email",
  "contact_phone",
  "jersey_number",
  "joined_on",
] as const satisfies readonly (keyof NewPersonForm)[]

const newPersonDefaults = (): NewPersonForm => ({
  first_name: "",
  last_name: "",
  birth_date: "",
  document_type: "dni",
  document_number: "",
  contact_email: "",
  contact_phone: "",
  jersey_number: "",
  joined_on: todayIso(),
})

interface NewPersonProps extends StepProps {
  /** Jugador (con camiseta) o del cuerpo técnico (sin camiseta). */
  rosterRole: "player" | StaffRole
}

/** Carga a alguien que todavía no está en la liga y lo da de alta en el plantel. */
export const NewPerson = ({
  roster,
  teamName,
  rosterRole: role,
  onDone,
}: NewPersonProps) => {
  const queryClient = useQueryClient()
  const { showSuccessToast, showErrorToast } = useCustomToast()
  const staff = isStaff(role)
  const form = useForm<NewPersonForm>({
    resolver: zodResolver(newPersonSchema),
    mode: "onSubmit",
    criteriaMode: "all",
    defaultValues: newPersonDefaults(),
  })

  const mutation = useMutation({
    mutationFn: async (body: RosterNewPlayer) =>
      (
        await RosterService.createRosterNewPlayer({
          path: rosterPath(roster),
          body,
        })
      ).data,
    onSuccess: (entry, body) => {
      const added = staff
        ? staffAdded(entry, teamName)
        : `Diste de alta a ${fullName(entry)} en ${teamName}`
      // Si el documento ya existía, queda la identidad que ya tenía.
      if (
        entry.first_name !== body.first_name ||
        entry.last_name !== body.last_name
      ) {
        toast.info(`Ya existía: ${added}`, {
          description:
            "Con ese documento ya había una persona en la plataforma; se usaron sus datos.",
          duration: 10000,
        })
      } else {
        showSuccessToast(added)
      }
      onDone()
    },
    onError: (error) => {
      const message = extractErrorMessage(error)
      const field = message.startsWith("La camiseta")
        ? "jersey_number"
        : httpStatus(error) === 422
          ? validationField(error, NEW_PERSON_FIELDS)
          : undefined
      if (field) {
        form.setError(field, { message })
        return
      }
      handleError.call(showErrorToast, error)
    },
    onSettled: () => {
      queryClient.invalidateQueries({ queryKey: rostersKey(roster.orgSlug) })
      queryClient.invalidateQueries({ queryKey: peopleKey(roster.orgSlug) })
    },
  })

  const onSubmit = (data: NewPersonForm) => {
    mutation.mutate({
      role,
      first_name: data.first_name.trim(),
      last_name: data.last_name.trim(),
      birth_date: data.birth_date,
      document_type: data.document_type,
      document_number: normalizeDocument(data.document_number),
      contact_email: data.contact_email || null,
      contact_phone: data.contact_phone.trim() || null,
      jersey_number: staff ? null : (parseJersey(data.jersey_number) ?? null),
      joined_on: data.joined_on || null,
    })
  }

  return (
    <Form {...form}>
      <form onSubmit={form.handleSubmit(onSubmit)} noValidate>
        <div className="grid gap-5 py-1">
          <IdentityFields />
          <div className="grid gap-4 sm:grid-cols-2">
            {!staff && (
              <FormField
                control={form.control}
                name="jersey_number"
                render={({ field }) => (
                  <FormItem className="content-start">
                    <FormLabel>Camiseta</FormLabel>
                    <FormControl>
                      <Input
                        inputMode="numeric"
                        maxLength={2}
                        placeholder="0 a 99"
                        className="w-24 tabular"
                        {...field}
                      />
                    </FormControl>
                    <FormMessage />
                  </FormItem>
                )}
              />
            )}
            <FormField
              control={form.control}
              name="joined_on"
              render={({ field }) => (
                <FormItem className="content-start">
                  <FormLabel>Fecha de alta</FormLabel>
                  <FormControl>
                    <Input type="date" className="w-fit" {...field} />
                  </FormControl>
                  <FormMessage />
                </FormItem>
              )}
            />
          </div>
          <ContactFields />
        </div>
        <DialogFooter className="mt-6">
          <DialogClose asChild>
            <Button variant="outline" disabled={mutation.isPending}>
              Cancelar
            </Button>
          </DialogClose>
          <LoadingButton type="submit" loading={mutation.isPending}>
            {staff
              ? `Cargar y sumar como ${STAFF_ROLE_LABEL[role]}`
              : "Cargar y dar de alta"}
          </LoadingButton>
        </DialogFooter>
      </form>
    </Form>
  )
}

// --- Las dos formas, en pestañas ------------------------------------------------------

interface WaysProps {
  /** La pestaña "Persona nueva". */
  newPerson: ReactNode
  /** La de los que ya pasaron por la liga; `onNew` lleva a "Persona nueva". */
  pick: (onNew: () => void) => ReactNode
  /** El nombre de la pestaña de los que ya pasaron por la liga. */
  pickLabel: string
}

/**
 * "Persona nueva" primero y abierta: el delegado arma su plantel cargando a cada uno.
 * La otra pestaña es para quienes ya pasaron por la liga.
 */
export const AddWays = ({ newPerson, pick, pickLabel }: WaysProps) => {
  const [tab, setTab] = useState("new")
  return (
    <Tabs value={tab} onValueChange={setTab} className="min-h-0 gap-4">
      <TabsList className="w-full sm:w-fit">
        <TabsTrigger value="new">Persona nueva</TabsTrigger>
        <TabsTrigger value="pick">{pickLabel}</TabsTrigger>
      </TabsList>
      <TabsContent value="new">{newPerson}</TabsContent>
      <TabsContent value="pick" className="flex min-h-0 flex-col">
        {pick(() => setTab("new"))}
      </TabsContent>
    </Tabs>
  )
}

interface AddPlayersButtonProps extends AddProps {
  /**
   * Con las altas cerradas (empezaron los playoffs), el id del aviso que lo explica: el
   * botón queda deshabilitado y lo nombra como su descripción.
   */
  closedNoteId?: string
}

/** Dar de alta jugadores en el plantel: cargando uno nuevo o de los que ya jugaron. */
const AddPlayers = ({ closedNoteId, ...props }: AddPlayersButtonProps) => {
  const [isOpen, setIsOpen] = useState(false)
  const close = () => setIsOpen(false)

  if (closedNoteId) {
    return (
      <Button disabled aria-describedby={closedNoteId}>
        <UserPlus aria-hidden />
        Dar de alta jugadores
      </Button>
    )
  }

  return (
    <Dialog open={isOpen} onOpenChange={setIsOpen}>
      <DialogTrigger asChild>
        <Button>
          <UserPlus aria-hidden />
          Dar de alta jugadores
        </Button>
      </DialogTrigger>
      <DialogContent className="flex max-h-[90vh] flex-col overflow-y-auto sm:max-w-xl">
        <DialogHeader>
          <DialogTitle>Dar de alta jugadores</DialogTitle>
          <DialogDescription>
            En el plantel de {props.teamName}. Cargá a cada jugador con sus
            datos, o elegilo entre los que ya jugaron en la liga.
          </DialogDescription>
        </DialogHeader>
        {/* Se arma de nuevo cada vez que se abre: arranca limpio. */}
        {isOpen && (
          <AddWays
            pickLabel="Ya jugó en la liga"
            newPerson={
              <NewPerson {...props} rosterRole="player" onDone={close} />
            }
            pick={(onNew) => (
              <PickPlayers {...props} onDone={close} onNew={onNew} />
            )}
          />
        )}
      </DialogContent>
    </Dialog>
  )
}

export default AddPlayers

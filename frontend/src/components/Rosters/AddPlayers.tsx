import { zodResolver } from "@hookform/resolvers/zod"
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import { UserPlus } from "lucide-react"
import { type FormEvent, useId, useState } from "react"
import { useForm } from "react-hook-form"
import { toast } from "sonner"
import { z } from "zod"

import { type RosterNewPlayer, RosterService } from "@/client"
import SearchInput from "@/components/Common/SearchInput"
import ContactFields, { contactSchema } from "@/components/People/ContactFields"
import { ConsentAlert, MinorBadge } from "@/components/People/columns"
import { httpStatus, validationField } from "@/components/People/errors"
import IdentityFields from "@/components/People/IdentityFields"
import { peopleKey, peopleQueryOptions } from "@/components/People/queries"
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
  JERSEY_ERROR,
  parseJersey,
  playersLabel,
  type RosterRef,
  rosterPath,
  rostersKey,
} from "./queries"

interface AddPlayersProps {
  roster: RosterRef
  teamName: string
  /** Las personas que ya están activas en el plantel: no se ofrecen. */
  activePersonIds: Set<string>
}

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

// --- Elegir personas de la organización ------------------------------------------------

interface PickPlayersProps extends AddPlayersProps {
  onDone: () => void
}

const PickPlayers = ({
  roster,
  teamName,
  activePersonIds,
  onDone,
}: PickPlayersProps) => {
  const [search, setSearch] = useState("")
  const q = useDebouncedValue(search.trim())
  // Camiseta elegida (texto del campo) por persona marcada.
  const [selected, setSelected] = useState<Map<string, string>>(new Map())
  const [joinedOn, setJoinedOn] = useState(todayIso())
  const [problem, setProblem] = useState<string | null>(null)
  const queryClient = useQueryClient()
  const { showSuccessToast, showErrorToast } = useCustomToast()
  const players = useQuery(
    peopleQueryOptions(roster.orgSlug, { role: "player", q }),
  )
  const available = (players.data?.data ?? []).filter(
    (person) => !activePersonIds.has(person.person_id),
  )
  const names = new Map(
    (players.data?.data ?? []).map((person) => [person.person_id, person]),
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
      <SearchInput
        label="Buscar jugadores de la organización"
        placeholder="Buscar por nombre o documento…"
        value={search}
        onChange={setSearch}
        className="sm:w-full"
      />
      {players.isPending ? (
        <div className="flex flex-col gap-2" aria-busy="true">
          <span className="sr-only">Cargando…</span>
          <Skeleton className="h-10 w-full" />
          <Skeleton className="h-10 w-full" />
          <Skeleton className="h-10 w-full" />
        </div>
      ) : available.length === 0 ? (
        <p className="rounded-lg border border-dashed px-3 py-6 text-center text-sm text-muted-foreground">
          {q
            ? "Ningún jugador de la organización coincide con la búsqueda."
            : "No quedan jugadores de la organización para sumar. Cargá uno nuevo."}
        </p>
      ) : (
        <fieldset
          className="flex min-h-0 flex-col"
          aria-describedby={problem ? "add-players-problem" : undefined}
        >
          <legend className="sr-only">Jugadores de la organización</legend>
          <ul className="max-h-72 min-h-0 divide-y overflow-y-auto rounded-lg border">
            {available.map((person) => {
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
                    <span className="truncate">{sortName(person)}</span>
                    {person.needs_consent ? (
                      <ConsentAlert />
                    ) : (
                      person.is_minor && <MinorBadge />
                    )}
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
    </form>
  )
}

// --- Cargar una persona nueva ---------------------------------------------------------

const newPlayerSchema = identityFormSchema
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

type NewPlayerForm = z.infer<typeof newPlayerSchema>

const NEW_PLAYER_FIELDS = [
  "first_name",
  "last_name",
  "birth_date",
  "document_number",
  "contact_email",
  "contact_phone",
  "jersey_number",
  "joined_on",
] as const satisfies readonly (keyof NewPlayerForm)[]

const newPlayerDefaults = (): NewPlayerForm => ({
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

const NewPlayer = ({ roster, teamName, onDone }: PickPlayersProps) => {
  const queryClient = useQueryClient()
  const { showSuccessToast, showErrorToast } = useCustomToast()
  const form = useForm<NewPlayerForm>({
    resolver: zodResolver(newPlayerSchema),
    mode: "onSubmit",
    criteriaMode: "all",
    defaultValues: newPlayerDefaults(),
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
      // Si el documento ya existía, queda la identidad que ya tenía.
      if (
        entry.first_name !== body.first_name ||
        entry.last_name !== body.last_name
      ) {
        toast.info(`Ya existía: diste de alta a ${fullName(entry)}`, {
          description:
            "Con ese documento ya había una persona en la plataforma; se usaron sus datos.",
          duration: 10000,
        })
      } else {
        showSuccessToast(`Diste de alta a ${fullName(entry)} en ${teamName}`)
      }
      onDone()
    },
    onError: (error) => {
      const message = extractErrorMessage(error)
      const field = message.startsWith("La camiseta")
        ? "jersey_number"
        : httpStatus(error) === 422
          ? validationField(error, NEW_PLAYER_FIELDS)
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

  const onSubmit = (data: NewPlayerForm) => {
    mutation.mutate({
      first_name: data.first_name.trim(),
      last_name: data.last_name.trim(),
      birth_date: data.birth_date,
      document_type: data.document_type,
      document_number: normalizeDocument(data.document_number),
      contact_email: data.contact_email || null,
      contact_phone: data.contact_phone.trim() || null,
      jersey_number: parseJersey(data.jersey_number) ?? null,
      joined_on: data.joined_on || null,
    })
  }

  return (
    <Form {...form}>
      <form onSubmit={form.handleSubmit(onSubmit)} noValidate>
        <div className="grid gap-5 py-1">
          <IdentityFields />
          <div className="grid gap-4 sm:grid-cols-2">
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
            Cargar y dar de alta
          </LoadingButton>
        </DialogFooter>
      </form>
    </Form>
  )
}

interface AddPlayersButtonProps extends AddPlayersProps {
  /**
   * Con las altas cerradas (empezaron los playoffs), el id del aviso que lo explica: el
   * botón queda deshabilitado y lo nombra como su descripción.
   */
  closedNoteId?: string
}

/** Dar de alta jugadores en el plantel: de la organización o cargando uno nuevo. */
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
            En el plantel de {props.teamName}. Elegí jugadores de la
            organización o cargá a alguien que todavía no está.
          </DialogDescription>
        </DialogHeader>
        {/* Se arma de nuevo cada vez que se abre: arranca limpio. */}
        {isOpen && (
          <Tabs defaultValue="pick" className="min-h-0 gap-4">
            <TabsList className="w-full sm:w-fit">
              <TabsTrigger value="pick">De la organización</TabsTrigger>
              <TabsTrigger value="new">Persona nueva</TabsTrigger>
            </TabsList>
            <TabsContent value="pick" className="flex min-h-0 flex-col">
              <PickPlayers {...props} onDone={close} />
            </TabsContent>
            <TabsContent value="new">
              <NewPlayer {...props} onDone={close} />
            </TabsContent>
          </Tabs>
        )}
      </DialogContent>
    </Dialog>
  )
}

export default AddPlayers

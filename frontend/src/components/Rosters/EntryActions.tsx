import { zodResolver } from "@hookform/resolvers/zod"
import { useMutation, useQueryClient } from "@tanstack/react-query"
import { Pencil, Trash2, UserMinus } from "lucide-react"
import { useState } from "react"
import { useForm } from "react-hook-form"
import { z } from "zod"

import { type RosterEntryPublic, RosterService } from "@/client"
import { Button } from "@/components/ui/button"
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
  FormDescription,
  FormField,
  FormItem,
  FormLabel,
  FormMessage,
} from "@/components/ui/form"
import { Input } from "@/components/ui/input"
import { LoadingButton } from "@/components/ui/loading-button"
import useCustomToast from "@/hooks/useCustomToast"
import { formatDateOnly } from "@/lib/dates"
import { fullName, todayIso } from "@/lib/people"
import { extractErrorMessage, handleError } from "@/utils"
import {
  isStaff,
  JERSEY_ERROR,
  parseJersey,
  type RosterRef,
  rosterPath,
  rostersKey,
} from "./queries"

interface EntryProps {
  roster: RosterRef
  entry: RosterEntryPublic
}

/**
 * Quién es en el plantel, para los botones: "Ramiro Zubeldía" o, en el cuerpo técnico,
 * "Ramiro Zubeldía como DT" (el jugador que dirige tiene dos filas).
 */
const who = (entry: RosterEntryPublic) =>
  entry.role === "head_coach"
    ? `${fullName(entry)} como DT`
    : entry.role === "assistant_coach"
      ? `${fullName(entry)} como asistente`
      : fullName(entry)

const useInvalidateRosters = (orgSlug: string) => {
  const queryClient = useQueryClient()
  return () => queryClient.invalidateQueries({ queryKey: rostersKey(orgSlug) })
}

// --- Editar camiseta y fechas -----------------------------------------------------------

const editSchema = z
  .object({
    jersey_number: z.string(),
    joined_on: z.string().min(1, { message: "Ingresá la fecha de alta" }),
    left_on: z.string(),
  })
  .superRefine((data, ctx) => {
    if (parseJersey(data.jersey_number) === undefined) {
      ctx.addIssue({
        code: "custom",
        path: ["jersey_number"],
        message: JERSEY_ERROR,
      })
    }
    if (data.left_on && data.left_on < data.joined_on) {
      ctx.addIssue({
        code: "custom",
        path: ["left_on"],
        message: "La fecha de baja no puede ser anterior a la de alta",
      })
    }
    if (data.left_on && data.left_on > todayIso()) {
      ctx.addIssue({
        code: "custom",
        path: ["left_on"],
        message: "La fecha de baja no puede ser posterior a hoy",
      })
    }
  })

type EditForm = z.infer<typeof editSchema>

export const EditEntry = ({ roster, entry }: EntryProps) => {
  const [isOpen, setIsOpen] = useState(false)
  const invalidate = useInvalidateRosters(roster.orgSlug)
  const { showSuccessToast, showErrorToast } = useCustomToast()
  const staff = isStaff(entry.role)
  const defaults = (): EditForm => ({
    jersey_number:
      entry.jersey_number === null ? "" : String(entry.jersey_number),
    joined_on: entry.joined_on,
    left_on: entry.left_on ?? "",
  })
  const form = useForm<EditForm>({
    resolver: zodResolver(editSchema),
    mode: "onSubmit",
    defaultValues: defaults(),
  })

  const mutation = useMutation({
    mutationFn: async (data: EditForm) =>
      (
        await RosterService.updateRosterEntry({
          path: { ...rosterPath(roster), entry_id: entry.id },
          body: {
            // El cuerpo técnico no lleva camiseta: no se manda.
            ...(staff
              ? {}
              : { jersey_number: parseJersey(data.jersey_number) ?? null }),
            joined_on: data.joined_on,
            left_on: data.left_on || null,
          },
        })
      ).data,
    onSuccess: () => {
      showSuccessToast(`Guardaste los cambios de ${fullName(entry)}`)
      setIsOpen(false)
    },
    onError: (error) => {
      const message = extractErrorMessage(error)
      if (message.startsWith("La camiseta")) {
        form.setError("jersey_number", { message })
        return
      }
      handleError.call(showErrorToast, error)
    },
    onSettled: invalidate,
  })

  const onOpenChange = (open: boolean) => {
    setIsOpen(open)
    if (open) form.reset(defaults())
  }

  return (
    <Dialog open={isOpen} onOpenChange={onOpenChange}>
      <DialogTrigger asChild>
        <Button variant="ghost" size="sm" aria-label={`Editar a ${who(entry)}`}>
          <Pencil aria-hidden />
          <span className="hidden xl:inline">Editar</span>
        </Button>
      </DialogTrigger>
      <DialogContent className="sm:max-w-md">
        <DialogHeader>
          <DialogTitle>{fullName(entry)}</DialogTitle>
          <DialogDescription>
            {staff
              ? `Fechas como ${entry.role === "head_coach" ? "DT" : "asistente"}.`
              : "Camiseta y fechas en el plantel."}
          </DialogDescription>
        </DialogHeader>
        <Form {...form}>
          <form
            noValidate
            onSubmit={form.handleSubmit((data) => mutation.mutate(data))}
          >
            <div className="grid gap-5 py-4">
              {!staff && (
                <FormField
                  control={form.control}
                  name="jersey_number"
                  render={({ field }) => (
                    <FormItem>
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
                      <FormDescription>Vacía, sin número.</FormDescription>
                      <FormMessage />
                    </FormItem>
                  )}
                />
              )}
              <div className="grid gap-4 sm:grid-cols-2">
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
                {!entry.active && (
                  <FormField
                    control={form.control}
                    name="left_on"
                    render={({ field }) => (
                      <FormItem className="content-start">
                        <FormLabel>Fecha de baja</FormLabel>
                        <FormControl>
                          <Input
                            type="date"
                            className="w-fit"
                            max={todayIso()}
                            {...field}
                          />
                        </FormControl>
                        <FormMessage />
                      </FormItem>
                    )}
                  />
                )}
              </div>
            </div>
            <DialogFooter>
              <DialogClose asChild>
                <Button variant="outline" disabled={mutation.isPending}>
                  Cancelar
                </Button>
              </DialogClose>
              <LoadingButton type="submit" loading={mutation.isPending}>
                Guardar
              </LoadingButton>
            </DialogFooter>
          </form>
        </Form>
      </DialogContent>
    </Dialog>
  )
}

// --- Dar de baja ------------------------------------------------------------------------

export const LeaveRoster = ({ roster, entry }: EntryProps) => {
  const [isOpen, setIsOpen] = useState(false)
  const [leftOn, setLeftOn] = useState(todayIso())
  const [problem, setProblem] = useState<string | null>(null)
  const invalidate = useInvalidateRosters(roster.orgSlug)
  const { showSuccessToast, showErrorToast } = useCustomToast()

  const mutation = useMutation({
    mutationFn: async (date: string) =>
      (
        await RosterService.leaveRoster({
          path: { ...rosterPath(roster), entry_id: entry.id },
          body: { left_on: date },
        })
      ).data,
    onSuccess: (left) => {
      showSuccessToast(
        `Diste de baja a ${fullName(entry)} desde el ${formatDateOnly(left.left_on ?? leftOn)}`,
      )
      setIsOpen(false)
    },
    onError: handleError.bind(showErrorToast),
    onSettled: invalidate,
  })

  const onOpenChange = (open: boolean) => {
    setIsOpen(open)
    if (open) {
      setLeftOn(todayIso())
      setProblem(null)
    }
  }

  const onConfirm = () => {
    if (!leftOn) {
      setProblem("Ingresá la fecha de baja")
    } else if (leftOn < entry.joined_on) {
      setProblem("La fecha de baja no puede ser anterior a la de alta")
    } else if (leftOn > todayIso()) {
      setProblem("La fecha de baja no puede ser posterior a hoy")
    } else {
      mutation.mutate(leftOn)
    }
  }

  const inputId = `leave-${entry.id}`
  return (
    <Dialog open={isOpen} onOpenChange={onOpenChange}>
      <DialogTrigger asChild>
        <Button
          variant="ghost"
          size="sm"
          aria-label={`Dar de baja a ${who(entry)}`}
        >
          <UserMinus aria-hidden />
          <span className="hidden xl:inline">Dar de baja</span>
        </Button>
      </DialogTrigger>
      <DialogContent className="sm:max-w-md">
        <DialogHeader>
          <DialogTitle>Dar de baja</DialogTitle>
          <DialogDescription>
            <strong>{fullName(entry)}</strong>{" "}
            {isStaff(entry.role)
              ? "deja el cuerpo técnico."
              : "deja el plantel."}{" "}
            Su paso por el equipo queda en el historial y se lo puede volver a
            dar de alta.
          </DialogDescription>
        </DialogHeader>
        <div className="flex flex-col gap-2 py-2">
          <label htmlFor={inputId} className="text-sm font-medium">
            Fecha de baja
          </label>
          <Input
            id={inputId}
            type="date"
            className="w-fit"
            min={entry.joined_on}
            max={todayIso()}
            value={leftOn}
            aria-invalid={Boolean(problem)}
            aria-describedby={problem ? `${inputId}-problem` : undefined}
            onChange={(event) => {
              setProblem(null)
              setLeftOn(event.target.value)
            }}
          />
          {problem && (
            <p
              id={`${inputId}-problem`}
              role="alert"
              className="text-sm text-destructive"
            >
              {problem}
            </p>
          )}
        </div>
        <DialogFooter className="mt-2">
          <DialogClose asChild>
            <Button variant="outline" disabled={mutation.isPending}>
              Cancelar
            </Button>
          </DialogClose>
          <LoadingButton
            variant="destructive"
            loading={mutation.isPending}
            onClick={onConfirm}
          >
            Dar de baja
          </LoadingButton>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}

// --- Borrar (cargado por error) --------------------------------------------------------

export const DeleteEntry = ({ roster, entry }: EntryProps) => {
  const [isOpen, setIsOpen] = useState(false)
  const invalidate = useInvalidateRosters(roster.orgSlug)
  const { showSuccessToast, showErrorToast } = useCustomToast()

  const mutation = useMutation({
    mutationFn: () =>
      RosterService.deleteRosterEntry({
        path: { ...rosterPath(roster), entry_id: entry.id },
      }),
    onSuccess: () => {
      showSuccessToast(`Borraste a ${fullName(entry)} del plantel`)
      setIsOpen(false)
    },
    onError: handleError.bind(showErrorToast),
    onSettled: invalidate,
  })

  return (
    <Dialog open={isOpen} onOpenChange={setIsOpen}>
      <DialogTrigger asChild>
        <Button
          variant="ghost"
          size="sm"
          aria-label={
            isStaff(entry.role)
              ? `Borrar a ${who(entry)}`
              : `Borrar a ${fullName(entry)} del plantel`
          }
        >
          <Trash2 aria-hidden />
        </Button>
      </DialogTrigger>
      <DialogContent className="sm:max-w-md">
        <DialogHeader>
          <DialogTitle>Borrar del plantel</DialogTitle>
          <DialogDescription>
            ¿Borrar a <strong>{fullName(entry)}</strong>? Es solo para una carga
            por error: no queda en el historial. Si dejó el equipo, dalo de
            baja.
          </DialogDescription>
        </DialogHeader>
        <DialogFooter className="mt-4">
          <DialogClose asChild>
            <Button variant="outline" disabled={mutation.isPending}>
              Cancelar
            </Button>
          </DialogClose>
          <LoadingButton
            variant="destructive"
            loading={mutation.isPending}
            onClick={() => mutation.mutate()}
          >
            Borrar
          </LoadingButton>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}

import { UserPlus } from "lucide-react"
import { useId, useState } from "react"

import { Button } from "@/components/ui/button"
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
  DialogTrigger,
} from "@/components/ui/dialog"
import { Label } from "@/components/ui/label"
import { RadioGroup, RadioGroupItem } from "@/components/ui/radio-group"
import { AddWays, NewPerson, PickStaff } from "./AddPlayers"
import {
  MAX_ASSISTANT_COACHES,
  type RosterRef,
  STAFF_ROLE_LABEL,
  type StaffRole,
} from "./queries"

interface AddStaffProps {
  roster: RosterRef
  teamName: string
  /** Si ya hay un DT activo: no se suma otro sin dar de baja al anterior. */
  hasHeadCoach: boolean
  /** Los asistentes activos. */
  assistants: number
}

const ROLE_HINT: Record<StaffRole, string> = {
  head_coach: "El entrenador principal. Uno por equipo.",
  assistant_coach: `Ayuda al DT. Hasta ${MAX_ASSISTANT_COACHES} por equipo.`,
}

/**
 * Sumar al cuerpo técnico: el DT o un asistente, como persona nueva o de los que ya
 * pasaron por la liga. Se puede siempre, también en los playoffs.
 */
const AddStaff = ({
  roster,
  teamName,
  hasHeadCoach,
  assistants,
}: AddStaffProps) => {
  const [isOpen, setIsOpen] = useState(false)
  const full = {
    head_coach: hasHeadCoach,
    assistant_coach: assistants >= MAX_ASSISTANT_COACHES,
  } satisfies Record<StaffRole, boolean>
  const firstFree: StaffRole = full.head_coach
    ? "assistant_coach"
    : "head_coach"
  const [role, setRole] = useState<StaffRole>(firstFree)
  const close = () => setIsOpen(false)
  const id = useId()

  const onOpenChange = (open: boolean) => {
    setIsOpen(open)
    if (open) setRole(firstFree)
  }

  if (full.head_coach && full.assistant_coach) {
    return (
      <Button variant="outline" disabled aria-describedby={`${id}-full`}>
        <UserPlus aria-hidden />
        Sumar al cuerpo técnico
        <span id={`${id}-full`} className="sr-only">
          El cuerpo técnico está completo: un DT y {MAX_ASSISTANT_COACHES}{" "}
          asistentes.
        </span>
      </Button>
    )
  }

  return (
    <Dialog open={isOpen} onOpenChange={onOpenChange}>
      <DialogTrigger asChild>
        <Button variant="outline">
          <UserPlus aria-hidden />
          Sumar al cuerpo técnico
        </Button>
      </DialogTrigger>
      <DialogContent className="flex max-h-[90vh] flex-col overflow-y-auto sm:max-w-xl">
        <DialogHeader>
          <DialogTitle>Sumar al cuerpo técnico</DialogTitle>
          <DialogDescription>
            De {teamName}. Elegí el rol y cargá a la persona, o elegila entre
            las que ya pasaron por la liga.
          </DialogDescription>
        </DialogHeader>
        {isOpen && (
          <div className="flex min-h-0 flex-col gap-5">
            <fieldset className="flex flex-col gap-2">
              <legend className="mb-2 text-sm font-medium">Rol</legend>
              <RadioGroup
                value={role}
                onValueChange={(value) => setRole(value as StaffRole)}
                className="grid gap-2 sm:grid-cols-2"
              >
                {(["head_coach", "assistant_coach"] as const).map((value) => (
                  <Label
                    key={value}
                    htmlFor={`${id}-${value}`}
                    className="flex cursor-pointer items-start gap-3 rounded-lg border p-3 font-normal has-[[data-state=checked]]:border-primary has-[:disabled]:cursor-not-allowed has-[:disabled]:opacity-60"
                  >
                    <RadioGroupItem
                      value={value}
                      id={`${id}-${value}`}
                      disabled={full[value]}
                      className="mt-0.5"
                    />
                    <span className="flex flex-col gap-0.5">
                      <span className="font-medium">
                        {STAFF_ROLE_LABEL[value]}
                      </span>
                      <span className="text-xs text-muted-foreground">
                        {full[value]
                          ? value === "head_coach"
                            ? "Ya hay DT: para cambiarlo, dalo de baja."
                            : `Ya hay ${MAX_ASSISTANT_COACHES} asistentes.`
                          : ROLE_HINT[value]}
                      </span>
                    </span>
                  </Label>
                ))}
              </RadioGroup>
            </fieldset>
            <AddWays
              pickLabel="Ya pasó por la liga"
              newPerson={
                <NewPerson
                  roster={roster}
                  teamName={teamName}
                  rosterRole={role}
                  onDone={close}
                />
              }
              pick={(onNew) => (
                <PickStaff
                  roster={roster}
                  teamName={teamName}
                  rosterRole={role}
                  onDone={close}
                  onNew={onNew}
                />
              )}
            />
          </div>
        )}
      </DialogContent>
    </Dialog>
  )
}

export default AddStaff

import type { ReactNode } from "react"
import type { Control, FieldValues, Path } from "react-hook-form"

import type { RegistrationPublic } from "@/client"
import { Checkbox } from "@/components/ui/checkbox"
import {
  FormControl,
  FormField,
  FormItem,
  FormLabel,
  FormMessage,
} from "@/components/ui/form"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { RadioGroupItem } from "@/components/ui/radio-group"
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select"
import type { earlierGroups } from "@/lib/formats"
import { slotsLabel } from "@/lib/formats"

interface ChoiceProps {
  id: string
  value: string
  label: string
  hint?: ReactNode
  disabled?: boolean
}

/** Una opción de un grupo de radios, con su explicación debajo. */
export const Choice = ({ id, value, label, hint, disabled }: ChoiceProps) => (
  <div className="flex items-start gap-3 rounded-md border px-3 py-2.5 has-[[data-state=checked]]:border-primary has-[[data-state=checked]]:bg-primary/5">
    <RadioGroupItem
      id={id}
      value={value}
      disabled={disabled}
      className="mt-0.5"
      aria-describedby={hint ? `${id}-hint` : undefined}
    />
    <div className="grid min-w-0 gap-0.5">
      <Label htmlFor={id} className="font-medium leading-snug">
        {label}
      </Label>
      {hint && (
        <p id={`${id}-hint`} className="text-xs text-muted-foreground">
          {hint}
        </p>
      )}
    </div>
  </div>
)

interface TeamPickerProps {
  id: string
  registrations: RegistrationPublic[]
  value: string[]
  onChange: (value: string[]) => void
  invalid?: boolean
}

/** Equipos inscriptos para elegir, en una lista con casillas. */
export const TeamPicker = ({
  id,
  registrations,
  value,
  onChange,
  invalid,
}: TeamPickerProps) => (
  <fieldset className="flex min-h-0 flex-col" aria-invalid={invalid}>
    <legend className="sr-only">Equipos inscriptos</legend>
    <ul className="max-h-60 min-h-0 divide-y overflow-y-auto rounded-lg border">
      {registrations.map((registration) => {
        const itemId = `${id}-${registration.id}`
        return (
          <li key={registration.id}>
            <Label
              htmlFor={itemId}
              className="flex min-h-11 cursor-pointer items-center gap-3 px-3 py-2 font-normal hover:bg-accent/50"
            >
              <Checkbox
                id={itemId}
                checked={value.includes(registration.id)}
                onCheckedChange={(checked) =>
                  onChange(
                    checked === true
                      ? [...value, registration.id]
                      : value.filter((other) => other !== registration.id),
                  )
                }
              />
              <span className="min-w-0 flex-1 truncate">
                {registration.team.name}
              </span>
              <span className="text-xs font-semibold text-muted-foreground tabular">
                {registration.team.short_name}
              </span>
            </Label>
          </li>
        )
      })}
    </ul>
  </fieldset>
)

type Source = ReturnType<typeof earlierGroups>[number]

interface SourceSelectProps {
  sources: Source[]
  value: string
  onChange: (value: string) => void
}

/** El cuadro de una fase anterior del que salen las posiciones (dentro de un FormField). */
export const SourceSelect = ({
  sources,
  value,
  onChange,
}: SourceSelectProps) => (
  <Select value={value} onValueChange={onChange}>
    <FormControl>
      <SelectTrigger className="w-full">
        <SelectValue placeholder="Elegí un cuadro" />
      </SelectTrigger>
    </FormControl>
    <SelectContent>
      {sources.map((source) => (
        <SelectItem key={source.group.id} value={source.group.id}>
          {source.name} ({slotsLabel(source.group.slots.length)})
        </SelectItem>
      ))}
    </SelectContent>
  </Select>
)

interface PositionsFieldsProps<T extends FieldValues> {
  control: Control<T>
  sources: Source[]
  /** Al elegir el cuadro, propone su primer rango libre. */
  onSourceChange: (groupId: string) => void
}

/** Cuadro de origen y rango de posiciones ("de la 1 a la 4"). */
export const PositionsFields = <T extends FieldValues>({
  control,
  sources,
  onSourceChange,
}: PositionsFieldsProps<T>) => (
  <div className="grid gap-4 rounded-md border bg-muted/40 p-3">
    <FormField
      control={control}
      name={"source_group_id" as Path<T>}
      render={({ field }) => (
        <FormItem>
          <FormLabel>Cuadro de origen</FormLabel>
          <SourceSelect
            sources={sources}
            value={field.value as string}
            onChange={(value) => {
              field.onChange(value)
              onSourceChange(value)
            }}
          />
          <FormMessage />
        </FormItem>
      )}
    />
    <div className="grid grid-cols-2 items-start gap-4">
      {(
        [
          ["from_position", "Desde la posición"],
          ["to_position", "Hasta la posición"],
        ] as const
      ).map(([name, label]) => (
        <FormField
          key={name}
          control={control}
          name={name as Path<T>}
          render={({ field }) => (
            <FormItem>
              <FormLabel>{label}</FormLabel>
              <FormControl>
                <Input
                  type="number"
                  inputMode="numeric"
                  min={1}
                  className="tabular"
                  {...field}
                  value={field.value as string}
                />
              </FormControl>
              <FormMessage />
            </FormItem>
          )}
        />
      ))}
    </div>
  </div>
)

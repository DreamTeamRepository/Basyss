import { CalendarDays } from "lucide-react"
import * as React from "react"

import { Calendar } from "@/components/ui/calendar"
import { Input } from "@/components/ui/input"
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover"
import { cn } from "@/lib/utils"

// El valor es siempre AAAA-MM-DD (o vacío), como el <input type="date"> que reemplaza.
const ISO = /^(\d{4})-(\d{2})-(\d{2})$/

function toDate(iso: string | undefined) {
  const match = iso ? ISO.exec(iso) : null
  if (!match) return undefined
  const date = new Date(Number(match[1]), Number(match[2]) - 1, Number(match[3]))
  return date.getMonth() === Number(match[2]) - 1 ? date : undefined
}

function toIso(date: Date) {
  const pad = (n: number) => String(n).padStart(2, "0")
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}`
}

function toText(iso: string | undefined) {
  const match = iso ? ISO.exec(iso) : null
  return match ? `${match[3]}/${match[2]}/${match[1]}` : ""
}

// Arma "dd/mm/aaaa" a medida que se escribe y acepta pegar "aaaa-mm-dd".
function mask(raw: string) {
  if (ISO.test(raw)) return toText(raw)
  const digits = raw.replace(/\D/g, "").slice(0, 8)
  return [digits.slice(0, 2), digits.slice(2, 4), digits.slice(4)]
    .filter(Boolean)
    .join("/")
}

function textToIso(text: string) {
  const match = /^(\d{2})\/(\d{2})\/(\d{4})$/.exec(text)
  if (!match) return ""
  const iso = `${match[3]}-${match[2]}-${match[1]}`
  return toDate(iso) ? iso : ""
}

type DateInputProps = Omit<
  React.ComponentProps<"input">,
  "value" | "onChange" | "type" | "min" | "max"
> & {
  value?: string
  onChange?: (value: string) => void
  min?: string
  max?: string
  // Para fechas lejanas, como la de nacimiento: el mes y el año van en listas.
  dropdowns?: boolean
}

function DateInput({
  value,
  onChange,
  min,
  max,
  dropdowns = false,
  className,
  disabled,
  ...props
}: DateInputProps) {
  const [text, setText] = React.useState(() => toText(value))
  const [open, setOpen] = React.useState(false)
  const selected = toDate(value)
  const minDate = toDate(min)
  const maxDate = toDate(max)

  React.useEffect(() => {
    setText((current) =>
      textToIso(current) === (value ?? "") ? current : toText(value),
    )
  }, [value])

  const disabledDays = [
    ...(minDate ? [{ before: minDate }] : []),
    ...(maxDate ? [{ after: maxDate }] : []),
  ]

  return (
    <div className={cn("relative w-full sm:w-44", className)}>
      <Input
        {...props}
        type="text"
        inputMode="numeric"
        autoComplete="off"
        placeholder="dd/mm/aaaa"
        maxLength={10}
        disabled={disabled}
        value={text}
        onChange={(event) => {
          const next = mask(event.target.value)
          setText(next)
          onChange?.(textToIso(next))
        }}
        className="pr-10 tabular-nums"
      />
      <Popover open={open} onOpenChange={setOpen}>
        <PopoverTrigger
          type="button"
          disabled={disabled}
          aria-label="Abrir el calendario"
          className="absolute inset-y-0 right-0 flex w-9 items-center justify-center rounded-r-md text-muted-foreground hover:text-foreground focus-visible:outline-none focus-visible:ring-[3px] focus-visible:ring-ring/50 disabled:opacity-50"
        >
          <CalendarDays className="size-4" />
        </PopoverTrigger>
        <PopoverContent className="w-auto p-0" align="end">
          <Calendar
            mode="single"
            selected={selected}
            defaultMonth={selected ?? maxDate}
            captionLayout={dropdowns ? "dropdown" : "label"}
            startMonth={minDate ?? (dropdowns ? new Date(1920, 0) : undefined)}
            endMonth={maxDate}
            disabled={disabledDays}
            autoFocus
            onSelect={(date) => {
              if (!date) return
              setText(toText(toIso(date)))
              onChange?.(toIso(date))
              setOpen(false)
            }}
          />
        </PopoverContent>
      </Popover>
    </div>
  )
}

export { DateInput }

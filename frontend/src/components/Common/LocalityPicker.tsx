import { useQuery } from "@tanstack/react-query"
import { Check, ChevronsUpDown } from "lucide-react"
import { useEffect, useId, useMemo, useRef, useState } from "react"

import type { LocalityPublic } from "@/client"
import { Button } from "@/components/ui/button"
import { Label } from "@/components/ui/label"
import {
  Popover,
  PopoverContent,
  PopoverTrigger,
} from "@/components/ui/popover"
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select"
import {
  fold,
  GEOREF_ATTRIBUTION,
  GEOREF_URL,
  localitiesQueryOptions,
  localityLabel,
  provincesQueryOptions,
} from "@/lib/geo"
import { cn } from "@/lib/utils"

/** La ciudad elegida: los códigos de Georef de la provincia y la localidad. */
export interface CityValue {
  province_code: string | null
  city_code: string | null
}

export const NO_CITY: CityValue = { province_code: null, city_code: null }

// Con más resultados, la lista se vuelve lenta y nadie la recorre: se pide escribir.
const MAX_OPTIONS = 100

interface LocalityPickerProps {
  value: CityValue
  onChange: (value: CityValue) => void
  /** El nombre guardado, para mostrarlo mientras carga la lista (o si Georef ya no
   * tiene el código). */
  cityName?: string | null
  disabled?: boolean
  /** El error de la ciudad, si el servidor la rechazó. */
  error?: string
}

/**
 * La ciudad de la organización (ADR 0014): primero la provincia y después la
 * localidad, con búsqueda sin tildes ni mayúsculas. Cada localidad va con su
 * departamento, porque en una provincia hay nombres repetidos.
 */
export function LocalityPicker({
  value,
  onChange,
  cityName,
  disabled,
  error,
}: LocalityPickerProps) {
  const id = useId()
  const provinceId = `${id}-province`
  const cityLabelId = `${id}-city-label`
  const listId = `${id}-list`
  const errorId = `${id}-error`
  const [open, setOpen] = useState(false)
  const [search, setSearch] = useState("")
  const [active, setActive] = useState(0)
  const listRef = useRef<HTMLDivElement>(null)

  const provinces = useQuery(provincesQueryOptions())
  const localities = useQuery({
    ...localitiesQueryOptions(value.province_code ?? ""),
    enabled: Boolean(value.province_code),
  })

  const selected = localities.data?.find((loc) => loc.id === value.city_code)
  const term = fold(search.trim())
  const matches = useMemo(() => {
    const all = localities.data ?? []
    if (!term) return all
    // Primero las que empiezan con lo buscado ("villa" trae Villa María antes que
    // Barrio Villa del Parque); el resto mantiene el orden por nombre.
    const starts: LocalityPublic[] = []
    const contains: LocalityPublic[] = []
    for (const loc of all) {
      const name = fold(loc.name)
      if (name.startsWith(term)) starts.push(loc)
      else if (name.includes(term) || fold(loc.department).includes(term)) {
        contains.push(loc)
      }
    }
    return [...starts, ...contains]
  }, [localities.data, term])
  const options = matches.slice(0, MAX_OPTIONS)

  // La opción marcada con el teclado siempre se ve.
  useEffect(() => {
    if (!open) return
    listRef.current
      ?.querySelector(`[data-index="${active}"]`)
      ?.scrollIntoView({ block: "nearest" })
  }, [active, open])

  const choose = (locality: LocalityPublic) => {
    onChange({ province_code: locality.province_id, city_code: locality.id })
    setOpen(false)
    setSearch("")
  }

  const onKeyDown = (event: React.KeyboardEvent<HTMLInputElement>) => {
    if (event.key === "ArrowDown") {
      event.preventDefault()
      setActive((current) => Math.min(current + 1, options.length - 1))
    } else if (event.key === "ArrowUp") {
      event.preventDefault()
      setActive((current) => Math.max(current - 1, 0))
    } else if (event.key === "Home") {
      event.preventDefault()
      setActive(0)
    } else if (event.key === "End") {
      event.preventDefault()
      setActive(Math.max(options.length - 1, 0))
    } else if (event.key === "Enter") {
      event.preventDefault()
      const locality = options[active]
      if (locality) choose(locality)
    }
  }

  const triggerText = selected
    ? localityLabel(selected)
    : value.city_code && cityName
      ? cityName
      : value.province_code
        ? "Elegí la ciudad"
        : "Primero elegí la provincia"

  return (
    <fieldset className="flex flex-col gap-3" disabled={disabled}>
      <legend className="sr-only">Ciudad y provincia</legend>
      <div className="grid gap-3 sm:grid-cols-2">
        <div className="flex flex-col gap-2">
          <Label htmlFor={provinceId}>Provincia</Label>
          <Select
            value={value.province_code ?? ""}
            onValueChange={(province) =>
              onChange({ province_code: province, city_code: null })
            }
            disabled={disabled}
          >
            <SelectTrigger id={provinceId} className="w-full">
              <SelectValue placeholder="Elegí la provincia" />
            </SelectTrigger>
            <SelectContent>
              {(provinces.data ?? []).map((province) => (
                <SelectItem key={province.id} value={province.id}>
                  {province.name}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
        </div>
        <div className="flex flex-col gap-2">
          <Label id={cityLabelId}>Ciudad</Label>
          <Popover
            modal
            open={open}
            onOpenChange={(next) => {
              setOpen(next)
              if (!next) setSearch("")
            }}
          >
            <PopoverTrigger asChild>
              <Button
                type="button"
                variant="outline"
                role="combobox"
                aria-expanded={open}
                aria-haspopup="dialog"
                aria-labelledby={cityLabelId}
                aria-describedby={error ? errorId : undefined}
                aria-invalid={Boolean(error)}
                disabled={disabled || !value.province_code}
                className={cn(
                  "w-full justify-between font-normal",
                  !selected && !cityName && "text-muted-foreground",
                )}
              >
                <span className="truncate">{triggerText}</span>
                <ChevronsUpDown className="opacity-50" aria-hidden />
              </Button>
            </PopoverTrigger>
            <PopoverContent
              align="start"
              aria-label="Elegir la ciudad"
              className="w-(--radix-popover-trigger-width) min-w-72 p-0"
            >
              <input
                // biome-ignore lint/a11y/noAutofocus: al abrir la lista se escribe enseguida
                autoFocus
                type="text"
                role="combobox"
                aria-label="Buscar la ciudad"
                aria-expanded="true"
                aria-controls={listId}
                aria-autocomplete="list"
                aria-activedescendant={
                  options[active]
                    ? `${listId}-${options[active].id}`
                    : undefined
                }
                value={search}
                onChange={(event) => {
                  setSearch(event.target.value)
                  // Al cambiar la búsqueda, la primera opción queda marcada.
                  setActive(0)
                }}
                onKeyDown={onKeyDown}
                placeholder="Buscar por nombre o departamento"
                autoComplete="off"
                className="w-full border-b bg-transparent px-3 py-2 text-sm outline-none placeholder:text-muted-foreground"
              />
              <div
                ref={listRef}
                id={listId}
                role="listbox"
                aria-label="Ciudades"
                className="max-h-64 overflow-y-auto p-1"
              >
                {localities.isPending ? (
                  <p className="px-2 py-1.5 text-sm text-muted-foreground">
                    Cargando las ciudades…
                  </p>
                ) : options.length === 0 ? (
                  <p className="px-2 py-1.5 text-sm text-muted-foreground">
                    No hay ciudades con esa búsqueda.
                  </p>
                ) : (
                  options.map((locality, index) => (
                    <div
                      key={locality.id}
                      id={`${listId}-${locality.id}`}
                      data-index={index}
                      role="option"
                      aria-selected={index === active}
                      tabIndex={-1}
                      onClick={() => choose(locality)}
                      onKeyDown={(event) =>
                        event.key === "Enter" && choose(locality)
                      }
                      onMouseMove={() => setActive(index)}
                      className={cn(
                        "flex cursor-pointer items-center justify-between gap-2 rounded-sm px-2 py-1.5 text-sm",
                        index === active && "bg-accent text-accent-foreground",
                      )}
                    >
                      <span>
                        {locality.name}
                        {locality.department && (
                          <span className="text-muted-foreground">
                            {" "}
                            · {locality.department}
                          </span>
                        )}
                      </span>
                      {locality.id === value.city_code && (
                        <Check className="size-4" aria-label="Elegida" />
                      )}
                    </div>
                  ))
                )}
              </div>
              {matches.length > MAX_OPTIONS && (
                <p className="border-t px-3 py-2 text-xs text-muted-foreground">
                  Se ven {MAX_OPTIONS} de {matches.length}: escribí para achicar
                  la lista.
                </p>
              )}
            </PopoverContent>
          </Popover>
        </div>
      </div>
      {error && (
        <p id={errorId} className="text-sm text-destructive">
          {error}
        </p>
      )}
      <div className="flex flex-wrap items-center justify-between gap-2">
        <p className="text-xs text-muted-foreground">
          Localidades:{" "}
          <a
            href={GEOREF_URL}
            target="_blank"
            rel="noreferrer"
            className="underline underline-offset-4 hover:text-foreground"
          >
            {GEOREF_ATTRIBUTION}
          </a>
        </p>
        {value.province_code && !disabled && (
          <Button
            type="button"
            variant="ghost"
            size="sm"
            onClick={() => onChange(NO_CITY)}
          >
            Quitar la ciudad
          </Button>
        )}
      </div>
    </fieldset>
  )
}

export default LocalityPicker

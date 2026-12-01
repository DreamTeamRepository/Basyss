import { Search } from "lucide-react"
import { useId } from "react"

import { Input } from "@/components/ui/input"
import { cn } from "@/lib/utils"

interface SearchInputProps {
  /** Lo que se busca, para lectores de pantalla (la etiqueta no se ve). */
  label: string
  value: string
  onChange: (value: string) => void
  placeholder?: string
  className?: string
}

export const SearchInput = ({
  label,
  value,
  onChange,
  placeholder = "Buscar…",
  className,
}: SearchInputProps) => {
  const id = useId()
  return (
    <div className={cn("relative w-full sm:w-72", className)}>
      <label htmlFor={id} className="sr-only">
        {label}
      </label>
      <Search
        className="pointer-events-none absolute top-1/2 left-2.5 size-4 -translate-y-1/2 text-muted-foreground"
        aria-hidden
      />
      <Input
        id={id}
        type="search"
        value={value}
        onChange={(event) => onChange(event.target.value)}
        placeholder={placeholder}
        className="pl-8"
        autoComplete="off"
      />
    </div>
  )
}

export default SearchInput

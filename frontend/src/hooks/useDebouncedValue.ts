import { useEffect, useState } from "react"

/** El valor, pero recién cuando deja de cambiar por `delay` milisegundos. */
export const useDebouncedValue = <T>(value: T, delay = 300) => {
  const [debounced, setDebounced] = useState(value)

  useEffect(() => {
    const timeout = setTimeout(() => setDebounced(value), delay)
    return () => clearTimeout(timeout)
  }, [value, delay])

  return debounced
}

export default useDebouncedValue

import { useFormContext } from "react-hook-form"

import {
  FormControl,
  FormDescription,
  FormField,
  FormItem,
  FormLabel,
  FormMessage,
} from "@/components/ui/form"
import { Input } from "@/components/ui/input"
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select"
import {
  DOCUMENT_TYPE_LABELS,
  DOCUMENT_TYPES,
  type IdentityFormData,
  todayIso,
} from "@/lib/people"

const Required = () => (
  <>
    <span className="text-destructive" aria-hidden>
      *
    </span>
    <span className="sr-only">(obligatorio)</span>
  </>
)

interface IdentityFieldsProps {
  /** Fecha y documento son obligatorios para toda persona, salvo en un pedido de corrección. */
  required?: boolean
  /** Sin el documento: la propia persona no lo puede cambiar. */
  showDocument?: boolean
}

/** Nombre, apellido, nacimiento y documento, dentro de un formulario que los incluya. */
export const IdentityFields = ({
  required = true,
  showDocument = true,
}: IdentityFieldsProps) => {
  const form = useFormContext<IdentityFormData>()

  return (
    <>
      <div className="grid gap-4 sm:grid-cols-2">
        <FormField
          control={form.control}
          name="first_name"
          render={({ field }) => (
            <FormItem className="content-start">
              <FormLabel>
                Nombre <Required />
              </FormLabel>
              <FormControl>
                <Input autoComplete="off" {...field} />
              </FormControl>
              <FormMessage />
            </FormItem>
          )}
        />
        <FormField
          control={form.control}
          name="last_name"
          render={({ field }) => (
            <FormItem className="content-start">
              <FormLabel>
                Apellido <Required />
              </FormLabel>
              <FormControl>
                <Input autoComplete="off" {...field} />
              </FormControl>
              <FormMessage />
            </FormItem>
          )}
        />
      </div>

      <FormField
        control={form.control}
        name="birth_date"
        render={({ field }) => (
          <FormItem>
            <FormLabel>
              Fecha de nacimiento {required && <Required />}
            </FormLabel>
            <FormControl>
              <Input
                type="date"
                max={todayIso()}
                className="w-fit"
                {...field}
              />
            </FormControl>
            <FormMessage />
          </FormItem>
        )}
      />

      {showDocument && (
        <div className="grid gap-4 sm:grid-cols-[10rem_1fr]">
          <FormField
            control={form.control}
            name="document_type"
            render={({ field }) => (
              <FormItem className="content-start">
                <FormLabel>Tipo de documento</FormLabel>
                <Select value={field.value} onValueChange={field.onChange}>
                  <FormControl>
                    <SelectTrigger className="w-full">
                      <SelectValue />
                    </SelectTrigger>
                  </FormControl>
                  <SelectContent>
                    {DOCUMENT_TYPES.map((type) => (
                      <SelectItem key={type} value={type}>
                        {DOCUMENT_TYPE_LABELS[type]}
                      </SelectItem>
                    ))}
                  </SelectContent>
                </Select>
                <FormMessage />
              </FormItem>
            )}
          />
          <FormField
            control={form.control}
            name="document_number"
            render={({ field }) => (
              <FormItem className="content-start">
                <FormLabel>
                  Número de documento {required && <Required />}
                </FormLabel>
                <FormControl>
                  <Input
                    autoComplete="off"
                    spellCheck={false}
                    inputMode={
                      form.watch("document_type") === "dni"
                        ? "numeric"
                        : undefined
                    }
                    placeholder={
                      form.watch("document_type") === "dni"
                        ? "30.123.456"
                        : undefined
                    }
                    {...field}
                  />
                </FormControl>
                <FormDescription>
                  Identifica a la persona en toda la plataforma. Nunca se
                  muestra en público.
                </FormDescription>
                <FormMessage />
              </FormItem>
            )}
          />
        </div>
      )}
    </>
  )
}

export { Required }
export default IdentityFields

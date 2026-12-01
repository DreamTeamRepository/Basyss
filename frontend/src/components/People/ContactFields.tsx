import { useFormContext } from "react-hook-form"
import { z } from "zod"

import {
  FormControl,
  FormField,
  FormItem,
  FormLabel,
  FormMessage,
} from "@/components/ui/form"
import { Input } from "@/components/ui/input"

export const contactSchema = z.object({
  contact_email: z.union([
    z.literal(""),
    z.email({ message: "El email no es válido" }).max(255),
  ]),
  contact_phone: z
    .string()
    .trim()
    .max(50, { message: "El teléfono es demasiado largo" }),
})

type ContactData = z.infer<typeof contactSchema>

/** Email y teléfono de contacto: datos privados de la organización. */
export const ContactFields = () => {
  const form = useFormContext<ContactData>()

  return (
    <div className="grid gap-4 sm:grid-cols-2">
      <FormField
        control={form.control}
        name="contact_email"
        render={({ field }) => (
          <FormItem>
            <FormLabel>Email de contacto</FormLabel>
            <FormControl>
              <Input
                type="email"
                placeholder="nombre@ejemplo.com"
                autoComplete="off"
                {...field}
              />
            </FormControl>
            <FormMessage />
          </FormItem>
        )}
      />
      <FormField
        control={form.control}
        name="contact_phone"
        render={({ field }) => (
          <FormItem>
            <FormLabel>Teléfono de contacto</FormLabel>
            <FormControl>
              <Input type="tel" autoComplete="off" {...field} />
            </FormControl>
            <FormMessage />
          </FormItem>
        )}
      />
      <p className="text-sm text-muted-foreground sm:col-span-2">
        El contacto solo lo ven el administrador y los delegados de la
        organización.
      </p>
    </div>
  )
}

export default ContactFields

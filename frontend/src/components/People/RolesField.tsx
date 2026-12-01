import { useFormContext } from "react-hook-form"

import type { PersonRole } from "@/client"
import { Checkbox } from "@/components/ui/checkbox"
import { FormField, FormItem, FormMessage } from "@/components/ui/form"
import { Label } from "@/components/ui/label"
import { PERSON_ROLE_LABELS, PERSON_ROLES } from "@/lib/people"
import { Required } from "./IdentityFields"

/** Los roles de la persona en la organización, como casillas (al menos uno). */
export const RolesField = ({ idPrefix }: { idPrefix: string }) => {
  const form = useFormContext<{ roles: PersonRole[] }>()

  return (
    <FormField
      control={form.control}
      name="roles"
      render={({ field, fieldState }) => (
        <FormItem>
          <fieldset
            className="grid gap-2"
            aria-invalid={Boolean(fieldState.error)}
            aria-describedby={
              fieldState.error ? `${idPrefix}-roles-error` : undefined
            }
          >
            <legend
              className={
                fieldState.error
                  ? "mb-2 text-sm font-medium text-destructive"
                  : "mb-2 text-sm font-medium"
              }
            >
              Roles <Required />
            </legend>
            <div className="flex flex-wrap gap-x-6 gap-y-3">
              {PERSON_ROLES.map((role) => {
                const id = `${idPrefix}-role-${role}`
                const checked = field.value.includes(role)
                return (
                  <div key={role} className="flex items-center gap-2">
                    <Checkbox
                      id={id}
                      checked={checked}
                      onCheckedChange={(value) => {
                        field.onChange(
                          value === true
                            ? PERSON_ROLES.filter(
                                (r) => r === role || field.value.includes(r),
                              )
                            : field.value.filter((r) => r !== role),
                        )
                      }}
                      onBlur={field.onBlur}
                    />
                    <Label htmlFor={id} className="font-normal">
                      {PERSON_ROLE_LABELS[role]}
                    </Label>
                  </div>
                )
              })}
            </div>
          </fieldset>
          <FormMessage id={`${idPrefix}-roles-error`} />
        </FormItem>
      )}
    />
  )
}

export default RolesField

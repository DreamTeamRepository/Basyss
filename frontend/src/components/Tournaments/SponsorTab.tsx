import { zodResolver } from "@hookform/resolvers/zod"
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import { ImageOff, ImageUp, Info, Trash2 } from "lucide-react"
import { type ChangeEvent, useId, useRef } from "react"
import { useForm } from "react-hook-form"
import { z } from "zod"

import { type SponsorPublic, TournamentsService } from "@/client"
import { httpStatus, validationField } from "@/components/People/errors"
import { PendingRows } from "@/components/People/PageStates"
import { publicKey } from "@/components/Public/queries"
import { SponsorCredit } from "@/components/Public/SponsorCredit"
import {
  Form,
  FormControl,
  FormField,
  FormItem,
  FormLabel,
  FormMessage,
} from "@/components/ui/form"
import { Input } from "@/components/ui/input"
import { LoadingButton } from "@/components/ui/loading-button"
import useCustomToast from "@/hooks/useCustomToast"
import { photoSrc } from "@/lib/people"
import { extractErrorMessage, handleError } from "@/utils"
import { sponsorKey, sponsorOrNull, sponsorQueryOptions } from "./queries"

const MAX_BYTES = 5 * 1024 * 1024
const ACCEPTED = ["image/jpeg", "image/png", "image/webp"]

const formSchema = z.object({
  name: z
    .string()
    .trim()
    .min(1, { message: "Escribí el nombre del sponsor" })
    .max(100, { message: "Usá hasta 100 caracteres" }),
})

type FormData = z.infer<typeof formSchema>

interface SectionProps {
  orgSlug: string
  tournamentId: string
  sponsor: SponsorPublic | null
}

/** Sin la función en el plan: se explica en vez de mostrar el formulario. */
const NotInPlan = () => (
  <div className="flex max-w-3xl items-start gap-3 rounded-lg border bg-card p-4">
    <Info
      className="mt-0.5 size-5 shrink-0 text-muted-foreground"
      aria-hidden
    />
    <div className="flex flex-col gap-1">
      <h2 className="font-semibold">
        El plan no incluye el sponsor del torneo
      </h2>
      <p className="text-sm text-muted-foreground">
        Con el sponsor, la marca que acompaña al torneo aparece en su página
        pública y en sus placas. Para sumarlo, pedile al administrador de la
        plataforma que lo agregue al plan de la organización.
      </p>
    </div>
  </div>
)

function useSponsorSaved(orgSlug: string, tournamentId: string) {
  const queryClient = useQueryClient()
  return (sponsor: SponsorPublic | null) => {
    queryClient.setQueryData(sponsorKey(orgSlug, tournamentId), sponsor)
    // La página pública del torneo también lo muestra.
    queryClient.invalidateQueries({ queryKey: publicKey(orgSlug) })
  }
}

function NameForm({ orgSlug, tournamentId, sponsor }: SectionProps) {
  const { showSuccessToast, showErrorToast } = useCustomToast()
  const onSaved = useSponsorSaved(orgSlug, tournamentId)
  const form = useForm<FormData>({
    resolver: zodResolver(formSchema),
    mode: "onSubmit",
    defaultValues: { name: sponsor?.name ?? "" },
  })
  const mutation = useMutation({
    mutationFn: async (body: FormData) =>
      (
        await TournamentsService.updateSponsor({
          path: { org_slug: orgSlug, tournament_id: tournamentId },
          body,
        })
      ).data,
    onSuccess: (saved) => {
      onSaved(saved)
      showSuccessToast(`Guardaste el sponsor ${saved.name}`)
    },
    onError: (error) => {
      if (validationField(error, ["name"] as const)) {
        form.setError("name", { message: extractErrorMessage(error) })
        return
      }
      handleError.call(showErrorToast, error)
    },
  })

  return (
    <Form {...form}>
      <form
        noValidate
        onSubmit={form.handleSubmit((data) => mutation.mutate(data))}
        className="flex flex-col gap-3 sm:flex-row sm:items-start"
      >
        <FormField
          control={form.control}
          name="name"
          render={({ field }) => (
            <FormItem className="flex-1">
              <FormLabel>Nombre del sponsor</FormLabel>
              <FormControl>
                <Input
                  placeholder="Por ejemplo, Panadería La Espiga"
                  autoComplete="off"
                  maxLength={100}
                  {...field}
                />
              </FormControl>
              <FormMessage />
            </FormItem>
          )}
        />
        <LoadingButton
          type="submit"
          className="sm:mt-[1.375rem]"
          loading={mutation.isPending}
        >
          {sponsor ? "Guardar nombre" : "Cargar sponsor"}
        </LoadingButton>
      </form>
    </Form>
  )
}

function LogoSection({ orgSlug, tournamentId, sponsor }: SectionProps) {
  const inputRef = useRef<HTMLInputElement>(null)
  const hintId = useId()
  const { showSuccessToast, showErrorToast } = useCustomToast()
  const onSaved = useSponsorSaved(orgSlug, tournamentId)
  const path = { org_slug: orgSlug, tournament_id: tournamentId }

  const upload = useMutation({
    mutationFn: async (file: File) =>
      (await TournamentsService.uploadSponsorLogo({ path, body: { file } }))
        .data,
    onSuccess: (saved) => {
      onSaved(saved)
      showSuccessToast("Logo actualizado")
    },
    onError: handleError.bind(showErrorToast),
  })

  const remove = useMutation({
    mutationFn: async () =>
      (await TournamentsService.deleteSponsorLogo({ path })).data,
    onSuccess: (saved) => {
      onSaved(sponsorOrNull(saved))
      showSuccessToast("Quitaste el logo")
    },
    onError: handleError.bind(showErrorToast),
  })

  const onFile = (event: ChangeEvent<HTMLInputElement>) => {
    const file = event.target.files?.[0]
    // Para poder elegir el mismo archivo otra vez.
    event.target.value = ""
    if (!file) return
    if (!ACCEPTED.includes(file.type)) {
      showErrorToast("El logo tiene que ser JPG, PNG o WebP")
      return
    }
    if (file.size > MAX_BYTES) {
      showErrorToast("El logo no puede pesar más de 5 MB")
      return
    }
    upload.mutate(file)
  }

  return (
    <div className="flex flex-col gap-3 sm:flex-row sm:items-center">
      <div className="flex size-24 shrink-0 items-center justify-center overflow-hidden rounded-md border bg-muted">
        {sponsor?.logo_url ? (
          <img
            src={photoSrc(sponsor.logo_url)}
            alt={`Logo de ${sponsor.name}`}
            className="size-full object-contain p-2"
          />
        ) : (
          <ImageOff className="size-6 text-muted-foreground" aria-hidden />
        )}
      </div>
      <div className="flex flex-col gap-2">
        <div className="flex flex-wrap gap-2">
          <input
            ref={inputRef}
            type="file"
            accept={ACCEPTED.join(",")}
            className="sr-only"
            tabIndex={-1}
            aria-hidden
            onChange={onFile}
          />
          <LoadingButton
            variant="outline"
            size="sm"
            loading={upload.isPending}
            disabled={!sponsor || remove.isPending}
            aria-describedby={hintId}
            onClick={() => inputRef.current?.click()}
          >
            {!upload.isPending && <ImageUp aria-hidden />}
            {sponsor?.logo_url ? "Cambiar logo" : "Subir logo"}
          </LoadingButton>
          {sponsor?.logo_url && (
            <LoadingButton
              variant="ghost"
              size="sm"
              loading={remove.isPending}
              disabled={upload.isPending}
              onClick={() => remove.mutate()}
            >
              {!remove.isPending && <Trash2 aria-hidden />}
              Quitar logo
            </LoadingButton>
          )}
        </div>
        <p id={hintId} className="text-xs text-muted-foreground">
          {sponsor
            ? "JPG, PNG o WebP, hasta 5 MB. Mejor con fondo transparente."
            : "Primero cargá el nombre del sponsor."}
        </p>
      </div>
    </div>
  )
}

function RemoveSponsor({
  orgSlug,
  tournamentId,
  sponsor,
}: SectionProps & { sponsor: SponsorPublic }) {
  const { showSuccessToast, showErrorToast } = useCustomToast()
  const onSaved = useSponsorSaved(orgSlug, tournamentId)
  const mutation = useMutation({
    mutationFn: async () =>
      TournamentsService.deleteSponsor({
        path: { org_slug: orgSlug, tournament_id: tournamentId },
      }),
    onSuccess: () => {
      onSaved(null)
      showSuccessToast(`Sacaste el sponsor ${sponsor.name}`)
    },
    onError: handleError.bind(showErrorToast),
  })
  return (
    <LoadingButton
      variant="ghost"
      size="sm"
      className="self-start text-destructive hover:text-destructive"
      loading={mutation.isPending}
      onClick={() => mutation.mutate()}
    >
      {!mutation.isPending && <Trash2 aria-hidden />}
      Sacar sponsor
    </LoadingButton>
  )
}

interface SponsorTabProps {
  orgSlug: string
  tournamentId: string
  /** Si el plan de la organización incluye el sponsor del torneo. */
  enabled: boolean
}

/** El sponsor del torneo (E11.3): nombre, logo y cómo se ve en la página pública. */
const SponsorTab = ({ orgSlug, tournamentId, enabled }: SponsorTabProps) => {
  const {
    data: sponsor,
    isPending,
    error,
  } = useQuery({
    ...sponsorQueryOptions(orgSlug, tournamentId),
    enabled,
  })

  // 403: el plan cambió mientras tanto.
  if (!enabled || httpStatus(error) === 403) return <NotInPlan />
  if (error) {
    return (
      <p className="text-sm text-destructive">
        No pudimos cargar el sponsor. Probá de nuevo en un rato.
      </p>
    )
  }
  if (isPending) return <PendingRows rows={3} />
  const current = sponsorOrNull(sponsor)
  const props = { orgSlug, tournamentId, sponsor: current }

  return (
    <div className="flex max-w-3xl flex-col gap-6">
      <p className="max-w-prose text-sm text-muted-foreground">
        La marca que acompaña al torneo. Aparece en su página pública y en sus
        placas. Hay un sponsor por torneo.
      </p>
      <section
        aria-label="Sponsor"
        className="flex flex-col gap-4 rounded-lg border bg-card p-4"
      >
        <h2 className="font-semibold">Sponsor</h2>
        {/* Al cargar o sacar el sponsor, el formulario arranca de nuevo. */}
        <NameForm key={current?.name ?? ""} {...props} />
        <LogoSection {...props} />
      </section>
      {current && (
        <section
          aria-label="Vista previa"
          className="flex flex-col gap-3 rounded-lg border bg-card p-4"
        >
          <h2 className="font-semibold">Vista previa</h2>
          <p className="text-xs text-muted-foreground">
            Así aparece en la página pública del torneo.
          </p>
          <SponsorCredit sponsor={current} />
        </section>
      )}
      {current && <RemoveSponsor {...props} sponsor={current} />}
    </div>
  )
}

export default SponsorTab

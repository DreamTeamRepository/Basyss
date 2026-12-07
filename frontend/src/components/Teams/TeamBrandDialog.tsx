import { useMutation, useQueryClient } from "@tanstack/react-query"
import { ImageUp, Palette, Trash2 } from "lucide-react"
import {
  type ChangeEvent,
  type FormEvent,
  useId,
  useRef,
  useState,
} from "react"

import { type TeamPublic, TeamsService } from "@/client"
import TeamCrest from "@/components/Public/TeamCrest"
import { Button } from "@/components/ui/button"
import {
  Dialog,
  DialogClose,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
  DialogTrigger,
} from "@/components/ui/dialog"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { LoadingButton } from "@/components/ui/loading-button"
import useCustomToast from "@/hooks/useCustomToast"
import { isHexColor, normalizeHex } from "@/lib/brand"
import { handleError } from "@/utils"
import { teamsKey } from "./queries"

const MAX_BYTES = 5 * 1024 * 1024
const ACCEPTED = ["image/jpeg", "image/png", "image/webp"]
const COLOR_ERROR = "Escribí el color como #1D4ED8 (# y seis dígitos)"

/** Un color: el selector del navegador y el texto hex, con el mismo valor. */
const ColorField = ({
  label,
  value,
  fallback,
  error,
  onChange,
}: {
  label: string
  value: string
  /** El color que se ve si el campo está vacío (el par por defecto). */
  fallback: string
  error: string | null
  onChange: (value: string) => void
}) => {
  const id = useId()
  const hintId = useId()
  const pickerValue = isHexColor(value) ? normalizeHex(value) : fallback
  return (
    <div className="flex flex-col gap-1.5">
      <Label htmlFor={id}>{label}</Label>
      <div className="flex items-center gap-2">
        <input
          type="color"
          aria-label={`Elegir el ${label.toLowerCase()}`}
          value={pickerValue.toLowerCase()}
          onChange={(event) => onChange(event.target.value.toUpperCase())}
          className="h-9 w-12 shrink-0 cursor-pointer rounded-md border border-input bg-card p-1"
        />
        <Input
          id={id}
          value={value}
          placeholder={fallback}
          autoComplete="off"
          spellCheck={false}
          maxLength={7}
          className="max-w-32 font-mono uppercase"
          aria-invalid={Boolean(error)}
          aria-describedby={hintId}
          onChange={(event) => onChange(event.target.value)}
        />
      </div>
      <p
        id={hintId}
        className={
          error ? "text-sm text-destructive" : "text-xs text-muted-foreground"
        }
      >
        {error ?? (value ? "" : "Vacío: se usa el color por defecto.")}
      </p>
    </div>
  )
}

/** Subir, cambiar o sacar la imagen del escudo. */
const CrestActions = ({
  orgSlug,
  team,
  onUpdated,
}: {
  orgSlug: string
  team: TeamPublic
  onUpdated: () => void
}) => {
  const inputRef = useRef<HTMLInputElement>(null)
  const hintId = useId()
  const { showSuccessToast, showErrorToast } = useCustomToast()
  const path = { org_slug: orgSlug, team_id: team.id }

  const upload = useMutation({
    mutationFn: async (file: File) =>
      (await TeamsService.uploadTeamCrest({ path, body: { file } })).data,
    onSuccess: () => {
      onUpdated()
      showSuccessToast(`Cargaste el escudo de ${team.name}`)
    },
    onError: handleError.bind(showErrorToast),
  })

  const remove = useMutation({
    mutationFn: async () => (await TeamsService.deleteTeamCrest({ path })).data,
    onSuccess: () => {
      onUpdated()
      showSuccessToast(`Sacaste el escudo de ${team.name}`)
    },
    onError: handleError.bind(showErrorToast),
  })

  const onFile = (event: ChangeEvent<HTMLInputElement>) => {
    const file = event.target.files?.[0]
    // Para poder elegir el mismo archivo otra vez.
    event.target.value = ""
    if (!file) return
    if (!ACCEPTED.includes(file.type)) {
      showErrorToast("El escudo tiene que ser JPG, PNG o WebP")
      return
    }
    if (file.size > MAX_BYTES) {
      showErrorToast("El escudo no puede pesar más de 5 MB")
      return
    }
    upload.mutate(file)
  }

  const hasCrest = Boolean(team.brand.crest_url)
  return (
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
          type="button"
          variant="outline"
          size="sm"
          loading={upload.isPending}
          disabled={remove.isPending}
          aria-describedby={hintId}
          onClick={() => inputRef.current?.click()}
        >
          {!upload.isPending && <ImageUp aria-hidden />}
          {hasCrest ? "Cambiar escudo" : "Subir escudo"}
        </LoadingButton>
        {hasCrest && (
          <LoadingButton
            type="button"
            variant="ghost"
            size="sm"
            loading={remove.isPending}
            disabled={upload.isPending}
            onClick={() => remove.mutate()}
          >
            {!remove.isPending && <Trash2 aria-hidden />}
            Sacar escudo
          </LoadingButton>
        )}
      </div>
      <p id={hintId} className="text-xs text-muted-foreground">
        JPG, PNG o WebP, hasta 5 MB. Sin escudo se muestra la sigla sobre el
        color principal.
      </p>
    </div>
  )
}

interface TeamBrandDialogProps {
  orgSlug: string
  team: TeamPublic
}

/** El escudo y los colores de un equipo. Lo usan el administrador y los delegados del
 * equipo (E11.2). */
const TeamBrandDialog = ({ orgSlug, team }: TeamBrandDialogProps) => {
  const [isOpen, setIsOpen] = useState(false)
  const [primary, setPrimary] = useState(team.primary_color ?? "")
  const [secondary, setSecondary] = useState(team.secondary_color ?? "")
  const [submitted, setSubmitted] = useState(false)
  const queryClient = useQueryClient()
  const { showSuccessToast, showErrorToast } = useCustomToast()

  const refresh = () =>
    queryClient.invalidateQueries({ queryKey: teamsKey(orgSlug) })

  const mutation = useMutation({
    mutationFn: async () =>
      (
        await TeamsService.updateTeamBrand({
          path: { org_slug: orgSlug, team_id: team.id },
          body: {
            primary_color: primary.trim() ? normalizeHex(primary) : null,
            secondary_color: secondary.trim() ? normalizeHex(secondary) : null,
          },
        })
      ).data,
    onSuccess: (saved) => {
      showSuccessToast(`Guardaste los colores de ${saved.name}`)
      setIsOpen(false)
    },
    onError: handleError.bind(showErrorToast),
    onSettled: refresh,
  })

  const errorOf = (value: string) =>
    submitted && value.trim() && !isHexColor(value) ? COLOR_ERROR : null

  const onSubmit = (event: FormEvent) => {
    event.preventDefault()
    setSubmitted(true)
    if ([primary, secondary].some((v) => v.trim() && !isHexColor(v))) return
    mutation.mutate()
  }

  const onOpenChange = (open: boolean) => {
    setIsOpen(open)
    if (open) {
      setPrimary(team.primary_color ?? "")
      setSecondary(team.secondary_color ?? "")
      setSubmitted(false)
    }
  }

  // La vista previa, con lo que está escrito. Un campo vacío muestra el color de hoy si es
  // el por defecto; si el equipo tenía uno propio, el por defecto se ve al guardar.
  const preview = {
    primary_color: isHexColor(primary)
      ? normalizeHex(primary)
      : team.brand.primary_color,
    secondary_color: isHexColor(secondary)
      ? normalizeHex(secondary)
      : team.brand.secondary_color,
    crest_url: team.brand.crest_url,
  }

  return (
    <Dialog open={isOpen} onOpenChange={onOpenChange}>
      <DialogTrigger asChild>
        <Button
          variant="ghost"
          size="sm"
          aria-label={`Escudo y colores de ${team.name}`}
        >
          <Palette aria-hidden />
          <span className="hidden lg:inline">Escudo</span>
        </Button>
      </DialogTrigger>
      <DialogContent className="max-h-[90vh] overflow-y-auto sm:max-w-lg">
        <DialogHeader>
          <DialogTitle>Escudo y colores</DialogTitle>
          <DialogDescription>
            Cómo se ve {team.name} en el fixture, la tabla y las páginas
            públicas.
          </DialogDescription>
        </DialogHeader>
        <section aria-label="Vista previa" className="flex items-center gap-3">
          <TeamCrest
            name={team.name}
            shortName={team.short_name}
            brand={preview}
            size="lg"
          />
          <div className="min-w-0">
            <p className="truncate font-semibold">{team.name}</p>
            <p className="text-sm text-muted-foreground tabular">
              {team.short_name}
            </p>
          </div>
        </section>
        <section aria-label="Escudo" className="flex flex-col gap-2">
          <h3 className="text-sm font-semibold">Escudo</h3>
          <CrestActions orgSlug={orgSlug} team={team} onUpdated={refresh} />
        </section>
        <form noValidate onSubmit={onSubmit} className="flex flex-col gap-4">
          <div className="grid gap-4 sm:grid-cols-2">
            <ColorField
              label="Color principal"
              value={primary}
              fallback={team.brand.primary_color}
              error={errorOf(primary)}
              onChange={setPrimary}
            />
            <ColorField
              label="Color secundario"
              value={secondary}
              fallback={team.brand.secondary_color}
              error={errorOf(secondary)}
              onChange={setSecondary}
            />
          </div>
          <DialogFooter className="flex-col gap-2 sm:flex-row sm:flex-wrap sm:justify-between">
            <Button
              type="button"
              variant="ghost"
              disabled={mutation.isPending || (!primary && !secondary)}
              onClick={() => {
                setPrimary("")
                setSecondary("")
              }}
            >
              Usar los colores por defecto
            </Button>
            <div className="flex flex-wrap justify-end gap-2">
              <DialogClose asChild>
                <Button variant="outline" disabled={mutation.isPending}>
                  Cancelar
                </Button>
              </DialogClose>
              <LoadingButton type="submit" loading={mutation.isPending}>
                Guardar colores
              </LoadingButton>
            </div>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  )
}

export default TeamBrandDialog

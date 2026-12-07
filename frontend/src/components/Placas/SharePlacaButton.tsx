import { Download, Loader2, Share2 } from "lucide-react"
import { type ReactNode, useEffect, useRef, useState } from "react"
import { createPortal } from "react-dom"

import { Button } from "@/components/ui/button"
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog"
import { Label } from "@/components/ui/label"
import { RadioGroup, RadioGroupItem } from "@/components/ui/radio-group"
import { PLACA_FORMAT_KEYS, PLACA_FORMATS, type PlacaFormat } from "./formats"
import { type PlacaImage, usePlacaImages } from "./images"
import {
  canSharePlaca,
  downloadPlaca,
  placaFileName,
  placaToPng,
  sharePlaca,
} from "./render"

interface SharePlacaButtonProps {
  /** El nombre accesible del botón: "Compartir placa del resultado". */
  label: string
  /** El título del diálogo: "Placa del resultado". */
  title: string
  /** Las partes del nombre del archivo: ["resultado", "MKT", "TyG"] →
   * "resultado-mkt-tyg-historia.png". */
  fileName: string[]
  /** El texto alternativo de la vista previa, para cada formato. */
  alt: (format: PlacaFormat) => string
  /** Las imágenes que usa la placa (escudos, logo del sponsor): se pasan a data URL
   * antes de dibujarla (ver `images.ts`). */
  images?: Array<string | null | undefined>
  /** Dibuja la placa en un formato: un `PlacaCanvas`. `image(url)` devuelve la imagen
   * ya lista, o null si no hay o no se pudo leer. */
  render: (format: PlacaFormat, image: PlacaImage) => ReactNode
  className?: string
  /** Solo el ícono (con `label` como nombre accesible): para una fila de tabla. */
  compact?: boolean
}

type Generated = { blob: Blob; url: string; file: File; share: boolean }

/** El botón "Compartir placa" y su diálogo: se elige el formato (historia o post), se ve
 * la vista previa y se comparte con la hoja del celular o, si el navegador no puede
 * compartir archivos (la computadora), se descarga el PNG. */
export function SharePlacaButton({
  label,
  title,
  fileName,
  alt,
  images = [],
  render,
  className,
  compact = false,
}: SharePlacaButtonProps) {
  const [open, setOpen] = useState(false)
  const [format, setFormat] = useState<PlacaFormat>("story")
  const [generated, setGenerated] = useState<
    Partial<Record<PlacaFormat, Generated>>
  >({})
  const [failed, setFailed] = useState(false)
  const [attempt, setAttempt] = useState(0)
  const canvas = useRef<HTMLDivElement>(null)
  const { ready, image, missing } = usePlacaImages(open ? images : [])
  const current = generated[format]

  // Cada vez que se abre se arma de nuevo (el partido pudo cambiar).
  const onOpenChange = (value: boolean) => {
    setOpen(value)
    if (!value) {
      for (const g of Object.values(generated)) URL.revokeObjectURL(g.url)
      setGenerated({})
      setFailed(false)
    }
  }

  // biome-ignore lint/correctness/useExhaustiveDependencies: se arma al abrir, al cambiar de formato o al reintentar
  useEffect(() => {
    if (!open || !ready || current) return
    let active = true
    setFailed(false)
    const node = canvas.current?.firstElementChild
    if (!(node instanceof HTMLElement)) return
    placaToPng(node, format)
      .then((blob) => {
        if (!active) return
        const file = new File([blob], placaFileName(fileName, format), {
          type: "image/png",
        })
        setGenerated((all) => ({
          ...all,
          [format]: {
            blob,
            file,
            url: URL.createObjectURL(blob),
            share: canSharePlaca(file),
          },
        }))
      })
      .catch(() => active && setFailed(true))
    return () => {
      active = false
    }
  }, [open, ready, format, current, attempt])

  const download = () => {
    if (current) downloadPlaca(current.blob, current.file.name)
  }
  const share = async () => {
    if (!current) return
    try {
      await sharePlaca(current.file)
    } catch {
      // Si el navegador no la deja compartir (por ejemplo, se venció el permiso del
      // toque), se descarga.
      download()
    }
  }
  const { width, height } = PLACA_FORMATS[format]

  return (
    <>
      <Button
        type="button"
        variant={compact ? "ghost" : "outline"}
        size={compact ? "icon-sm" : undefined}
        className={className}
        aria-label={label}
        title={compact ? label : undefined}
        onClick={() => onOpenChange(true)}
      >
        <Share2 aria-hidden />
        {!compact && "Compartir placa"}
      </Button>
      <Dialog open={open} onOpenChange={onOpenChange}>
        <DialogContent className="max-h-[calc(100dvh-2rem)] overflow-y-auto sm:max-w-md">
          <DialogHeader>
            <DialogTitle>{title}</DialogTitle>
            <DialogDescription>
              Elegí el formato. Desde el celular la compartís en Instagram o
              WhatsApp; en la computadora se descarga.
            </DialogDescription>
          </DialogHeader>
          <RadioGroup
            aria-label="Formato"
            value={format}
            onValueChange={(value) => setFormat(value as PlacaFormat)}
            className="grid-cols-2"
          >
            {PLACA_FORMAT_KEYS.map((key) => (
              <Label
                key={key}
                htmlFor={`placa-${key}`}
                className="flex cursor-pointer items-center gap-2 rounded-md border px-3 py-2 has-[[data-state=checked]]:border-primary"
              >
                <RadioGroupItem value={key} id={`placa-${key}`} />
                <span>
                  {PLACA_FORMATS[key].label}{" "}
                  <span className="tabular text-muted-foreground">
                    {PLACA_FORMATS[key].width} × {PLACA_FORMATS[key].height}
                  </span>
                </span>
              </Label>
            ))}
          </RadioGroup>
          <div className="flex justify-center">
            {current ? (
              <img
                src={current.url}
                alt={alt(format)}
                className="h-auto max-h-[45dvh] w-auto max-w-full rounded-lg border shadow-sm"
                style={{ aspectRatio: `${width} / ${height}` }}
              />
            ) : (
              <div
                role="status"
                className="flex max-h-[45dvh] w-full max-w-60 flex-col items-center justify-center gap-2 rounded-lg border bg-muted p-4 text-center text-sm text-muted-foreground"
                style={{ aspectRatio: `${width} / ${height}` }}
              >
                {failed ? (
                  <>
                    <span>No pudimos armar la placa.</span>
                    <Button
                      type="button"
                      variant="outline"
                      size="sm"
                      onClick={() => setAttempt((a) => a + 1)}
                    >
                      Probar de nuevo
                    </Button>
                  </>
                ) : (
                  <>
                    <Loader2
                      aria-hidden
                      className="size-5 animate-spin motion-reduce:animate-none"
                    />
                    <span>Armando la placa…</span>
                  </>
                )}
              </div>
            )}
          </div>
          {current && missing.length > 0 && (
            <p className="text-sm text-muted-foreground">
              No pudimos cargar{" "}
              {missing.length === 1 ? "una imagen" : "algunas imágenes"} (un
              escudo o el logo del sponsor): la placa sale sin{" "}
              {missing.length === 1 ? "ella" : "ellas"}.
            </p>
          )}
          <DialogFooter>
            {current?.share ? (
              <>
                <Button type="button" variant="outline" onClick={download}>
                  <Download aria-hidden />
                  Descargar placa
                </Button>
                <Button type="button" onClick={share}>
                  <Share2 aria-hidden />
                  Compartir
                </Button>
              </>
            ) : (
              <Button type="button" disabled={!current} onClick={download}>
                <Download aria-hidden />
                Descargar placa
              </Button>
            )}
          </DialogFooter>
        </DialogContent>
      </Dialog>
      {open &&
        ready &&
        !current &&
        createPortal(
          // La placa a tamaño real, fuera de la vista: de acá sale el PNG.
          <div
            ref={canvas}
            aria-hidden
            style={{
              position: "fixed",
              left: 0,
              top: 0,
              width: 0,
              height: 0,
              overflow: "hidden",
              pointerEvents: "none",
              zIndex: -1,
            }}
          >
            {render(format, image)}
          </div>,
          document.body,
        )}
    </>
  )
}

export default SharePlacaButton

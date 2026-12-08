import { useQuery } from "@tanstack/react-query"
import { ChevronLeft, ChevronRight } from "lucide-react"
import { useState } from "react"

import { PublicService } from "@/client"
import {
  SEASON_SLIDE_TITLES,
  type SeasonAchievementText,
  SeasonSummaryPlaca,
  SeasonSummaryPlacaButton,
  seasonSlideAlt,
  seasonSlides,
} from "@/components/Placas/SeasonSummaryPlaca"
import { achievementSummary } from "@/components/Public/Achievements"
import { publicKey } from "@/components/Public/queries"
import { Button } from "@/components/ui/button"
import { photoSrc } from "@/lib/people"

/** La vista previa: la placa en historia, a un cuarto de su tamaño. */
const PREVIEW_SCALE = 0.25

/** Las imágenes en la vista previa van como en el resto de la página (en desarrollo,
 * desde la API); al armar el PNG, `SharePlacaButton` las pasa a data URL. */
const previewImage = (url: string | null | undefined) => photoSrc(url) ?? null

/** El resumen de temporada del jugador (E12.7): aparece cuando terminó el torneo (la
 * API devuelve null antes, y para un menor siempre). Se recorre placa por placa y cada
 * una se comparte o se descarga en historia o en post. */
export function SeasonSummarySection({
  orgSlug,
  tournamentId,
  personId,
}: {
  orgSlug: string
  tournamentId: string
  personId: string
}) {
  const [index, setIndex] = useState(0)
  const { data: summary } = useQuery({
    queryKey: [...publicKey(orgSlug), tournamentId, "season-summary", personId],
    queryFn: async () =>
      (
        await PublicService.readPublicSeasonSummary({
          path: {
            org_slug: orgSlug,
            tournament_id: tournamentId,
            person_id: personId,
          },
        })
      ).data,
    retry: false,
  })
  // Sin resumen, la API responde null (el cliente lo puede dar como un objeto vacío).
  if (!summary?.person_id) return null
  const achievements: SeasonAchievementText[] = (
    summary.achievements ?? []
  ).map((a) => ({ key: a.key, ...achievementSummary(a) }))
  const slides = seasonSlides(summary, achievements)
  const current = Math.min(index, slides.length - 1)
  const slide = slides[current]
  const title = SEASON_SLIDE_TITLES[slide]
  return (
    <section
      aria-labelledby="resumen-temporada"
      className="flex flex-col gap-3 rounded-xl border bg-card p-4"
    >
      <div>
        <h2 id="resumen-temporada" className="font-semibold">
          Resumen de temporada
        </h2>
        <p className="text-sm text-muted-foreground">
          El torneo terminó: {slides.length} placas para recorrer y compartir.
        </p>
      </div>
      <div className="flex flex-col items-center gap-3 sm:flex-row sm:items-start">
        <div
          role="img"
          aria-label={seasonSlideAlt(summary, slide, achievements, "story")}
          className="shrink-0 overflow-hidden rounded-lg border shadow-sm"
          style={{ width: 1080 * PREVIEW_SCALE, height: 1920 * PREVIEW_SCALE }}
        >
          <div
            aria-hidden
            style={{
              width: 1080,
              height: 1920,
              transform: `scale(${PREVIEW_SCALE})`,
              transformOrigin: "0 0",
              pointerEvents: "none",
            }}
          >
            <SeasonSummaryPlaca
              format="story"
              slide={slide}
              summary={summary}
              achievements={achievements}
              image={previewImage}
            />
          </div>
        </div>
        <div className="flex w-full min-w-0 flex-col gap-3">
          <p aria-live="polite" className="text-sm">
            <span className="tabular text-muted-foreground">
              Placa {current + 1} de {slides.length}
            </span>
            <br />
            <strong>{title}</strong>
          </p>
          <div className="flex gap-2">
            <Button
              type="button"
              variant="outline"
              size="icon"
              aria-label="Placa anterior"
              disabled={current === 0}
              onClick={() => setIndex(current - 1)}
            >
              <ChevronLeft aria-hidden />
            </Button>
            <Button
              type="button"
              variant="outline"
              size="icon"
              aria-label="Placa siguiente"
              disabled={current === slides.length - 1}
              onClick={() => setIndex(current + 1)}
            >
              <ChevronRight aria-hidden />
            </Button>
          </div>
          <div>
            <SeasonSummaryPlacaButton
              key={slide}
              summary={summary}
              slide={slide}
              achievements={achievements}
            />
          </div>
        </div>
      </div>
    </section>
  )
}

export default SeasonSummarySection

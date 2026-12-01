import { useState } from "react"

import type { GamePublic, RoundPublic } from "@/client"
import GameScheduleDialog from "./GameScheduleDialog"
import RoundScheduleDialog from "./RoundScheduleDialog"

interface Options {
  orgSlug: string
  tournamentId: string
  /** Para el atajo de una fecha: el cuadro de la fecha. */
  groupId?: string
  /** Cómo se nombra un partido ("MKT vs. TyG"). */
  gameLabel: (game: GamePublic) => string
}

/**
 * Los diálogos para programar un partido o una fecha entera. Devuelve con qué abrirlos
 * y los diálogos para renderizar una sola vez.
 */
const useScheduleDialogs = ({
  orgSlug,
  tournamentId,
  groupId,
  gameLabel,
}: Options) => {
  const [game, setGame] = useState<{ game: GamePublic; title: string } | null>(
    null,
  )
  const [round, setRound] = useState<RoundPublic | null>(null)

  const dialogs = (
    <>
      <GameScheduleDialog
        orgSlug={orgSlug}
        tournamentId={tournamentId}
        game={game?.game ?? null}
        title={game?.title ?? ""}
        onClose={() => setGame(null)}
      />
      {groupId && (
        <RoundScheduleDialog
          orgSlug={orgSlug}
          tournamentId={tournamentId}
          groupId={groupId}
          round={round}
          gameLabel={gameLabel}
          onClose={() => setRound(null)}
        />
      )}
    </>
  )

  return {
    /** `context`: dónde está el partido ("Fecha 1", "Semifinal · Partido 2"). */
    editGame: (target: GamePublic, context: string) =>
      setGame({ game: target, title: `${gameLabel(target)} · ${context}` }),
    scheduleRound: setRound,
    dialogs,
  }
}

export default useScheduleDialogs

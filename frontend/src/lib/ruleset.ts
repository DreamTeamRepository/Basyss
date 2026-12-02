import type { Ruleset } from "@/client"

export type RuleKey = keyof Ruleset

export interface Rule {
  key: RuleKey
  label: string
  /** Para qué sirve, si el nombre no alcanza. */
  hint?: string
  /** La unidad que va después del número ("min", "pts", "%"). */
  unit?: string
  /** Los mismos límites que valida el backend (app/domain/ruleset.py). */
  min: number
  max: number
}

export interface RuleGroup {
  id: string
  title: string
  rules: Rule[]
}

/** El reglamento agrupado como se muestra, con los términos del glosario. */
export const RULE_GROUPS: RuleGroup[] = [
  {
    id: "game",
    title: "Juego",
    rules: [
      { key: "period_count", label: "Cuartos", min: 1, max: 8 },
      {
        key: "period_minutes",
        label: "Duración de cada cuarto",
        unit: "min",
        min: 1,
        max: 20,
      },
      {
        key: "overtime_minutes",
        label: "Duración del suplementario",
        unit: "min",
        min: 1,
        max: 10,
      },
      {
        key: "personal_foul_limit",
        label: "Faltas personales para quedar fuera",
        min: 1,
        max: 10,
      },
      {
        key: "team_foul_limit",
        label: "Faltas de equipo por cuarto antes del bonus",
        hint: "Desde la siguiente falta del cuarto, el rival tira libres.",
        min: 1,
        max: 10,
      },
      {
        key: "timeouts_first_half",
        label: "Tiempos muertos en el primer tiempo",
        min: 0,
        max: 10,
      },
      {
        key: "timeouts_second_half",
        label: "Tiempos muertos en el segundo tiempo",
        min: 0,
        max: 10,
      },
      {
        key: "timeouts_per_overtime",
        label: "Tiempos muertos por suplementario",
        min: 0,
        max: 5,
      },
    ],
  },
  {
    id: "standings",
    title: "Clasificación",
    rules: [
      {
        key: "points_win",
        label: "Puntos por partido ganado",
        unit: "pts",
        min: 0,
        max: 10,
      },
      {
        key: "points_loss",
        label: "Puntos por partido perdido",
        hint: "También la derrota por default.",
        unit: "pts",
        min: 0,
        max: 10,
      },
      {
        key: "points_forfeit",
        label: "Puntos por W.O.",
        hint: "Para el equipo que no se presentó. El partido queda 20 a 0.",
        unit: "pts",
        min: 0,
        max: 10,
      },
    ],
  },
  {
    id: "players",
    title: "Jugadores",
    rules: [
      {
        key: "lineup_max_players",
        label: "Máximo de jugadores por alineación",
        hint: "Puede llegar a todo el plantel del equipo.",
        min: 1,
        max: 30,
      },
      {
        key: "leaders_min_games_percent",
        label: "Mínimo de partidos para los líderes",
        hint: "Qué parte de los partidos de su equipo tiene que haber jugado alguien para entrar en los líderes. Es el valor de BasquetApp: FIBA no lo fija.",
        unit: "%",
        min: 0,
        max: 100,
      },
    ],
  },
  {
    id: "schedule",
    title: "Programación",
    rules: [
      {
        key: "schedule_margin_minutes",
        label: "Margen entre partidos",
        hint: "Se suma al tiempo de juego para avisar si dos partidos se pisan en la misma sede o con la misma gente. Es el valor de Basyss: FIBA no lo fija.",
        unit: "min",
        min: 0,
        max: 120,
      },
    ],
  },
]

export const RULES: Rule[] = RULE_GROUPS.flatMap((group) => group.rules)

/** "10 min", "1 pto", "2 pts", "50 %" o el número solo. */
export const formatRule = (rule: Rule, value: number) => {
  if (!rule.unit) return String(value)
  const unit = rule.unit === "pts" && value === 1 ? "pto" : rule.unit
  return `${value} ${unit}`
}

/** "Reglamento FIBA" o "FIBA con 2 cambios". */
export const rulesetSummary = (changes: number) =>
  changes === 0
    ? "Reglamento FIBA"
    : changes === 1
      ? "FIBA con 1 cambio"
      : `FIBA con ${changes} cambios`

/** Cuántas reglas cambia un torneo (las que no están en null). */
export const countChanges = (overrides: Partial<Record<RuleKey, unknown>>) =>
  Object.values(overrides).filter((value) => value != null).length

import { useEffect, useSyncExternalStore } from "react"

/**
 * El partido de ejemplo de la portada. La "Liga del Centro" y sus equipos son ficticios.
 * Como en Basyss, el marcador, la planilla y el jugada a jugada salen de la misma lista de jugadas.
 */

export type Sigla = "RSE" | "BNO"
export type TipoJugada = "2" | "3" | "1" | "reb" | "ast" | "fal"

export const equipos = {
  RSE: "Río Seco",
  ACA: "Las Acacias",
  UFE: "Unión Ferroviaria",
  BNO: "Barrio Norte",
  JUN: "Juventud Unida",
  SPA: "Social Pampa",
  TSU: "Talleres del Sur",
  EOE: "Estrella del Oeste",
} as const

export type Equipo = keyof typeof equipos

/** Fase regular cerrada: 8 equipos, 7 partidos cada uno. Puntos FIBA: 2 el ganado, 1 el perdido. */
export const tabla = (
  [
    ["RSE", 6, 532, 468, "GGPGG", 1],
    ["ACA", 5, 515, 480, "GPGGG", 1],
    ["UFE", 5, 509, 486, "PGGPG", 1],
    ["BNO", 4, 497, 490, "GGPPG", 1],
    ["JUN", 3, 478, 493, "PGPGP", 2],
    ["SPA", 2, 470, 505, "PPGPG", 2],
    ["TSU", 2, 466, 503, "GPPPP", 2],
    ["EOE", 1, 455, 497, "PPPGP", 2],
  ] as const
).map(([e, pg, pf, pc, u5, zona]) => ({
  e: e as Equipo,
  pj: 7,
  pg,
  pp: 7 - pg,
  pts: pg * 2 + (7 - pg),
  dif: pf - pc,
  u5,
  zona,
}))

export const lideres = {
  Puntos: [
    ["M. Ferreyra", "RSE", "21,4"],
    ["J. Peralta", "UFE", "19,8"],
    ["N. Bustos", "ACA", "18,1"],
    ["L. Godoy", "BNO", "17,6"],
    ["F. Quiroga", "JUN", "16,9"],
  ],
  Rebotes: [
    ["R. Medina", "BNO", "11,2"],
    ["G. Ortiz", "RSE", "9,7"],
    ["S. Acosta", "UFE", "9,1"],
    ["H. Domínguez", "SPA", "8,4"],
    ["P. Luna", "RSE", "8,0"],
  ],
  Asistencias: [
    ["D. Castro", "RSE", "7,3"],
    ["E. Sosa", "BNO", "6,6"],
    ["I. Molina", "ACA", "5,9"],
    ["C. Herrera", "TSU", "5,2"],
    ["J. Peralta", "UFE", "4,8"],
  ],
} as const

export type CategoriaLider = keyof typeof lideres

export type Jugador = {
  n: number
  nom: string
  pts: number
  reb: number
  ast: number
  fal: number
}

export type Jugada = {
  c: number
  t: number
  e: Sigla
  j: number
  tipo: TipoJugada
}

export const textoJugada: Record<TipoJugada, string> = {
  "2": "Doble convertido",
  "3": "Triple convertido",
  "1": "Libre convertido",
  reb: "Rebote",
  ast: "Asistencia",
  fal: "Falta personal",
}

const puntos: Record<TipoJugada, number> = {
  "2": 2,
  "3": 3,
  "1": 1,
  reb: 0,
  ast: 0,
  fal: 0,
}

export type Partido = {
  cuarto: number
  reloj: number
  sinSenal: boolean
  pendientes: number
  jugadores: Record<Sigla, Jugador[]>
  parciales: Record<Sigla, number[]>
  jugadas: Jugada[]
}

/** Semifinal de la Copa de Oro, en juego: 3er cuarto, 58 a 54. */
function inicial(): Partido {
  const plantel = (filas: [number, string, number, number, number, number][]) =>
    filas.map(([n, nom, pts, reb, ast, fal]) => ({
      n,
      nom,
      pts,
      reb,
      ast,
      fal,
    }))
  return {
    cuarto: 3,
    reloj: 252,
    sinSenal: false,
    pendientes: 0,
    jugadores: {
      RSE: plantel([
        [4, "M. Ferreyra", 18, 3, 2, 1],
        [7, "D. Castro", 12, 2, 6, 2],
        [10, "P. Luna", 10, 6, 1, 3],
        [12, "A. Ríos", 9, 1, 1, 0],
        [15, "G. Ortiz", 9, 8, 0, 2],
      ]),
      BNO: plantel([
        [5, "L. Godoy", 16, 4, 3, 2],
        [8, "E. Sosa", 14, 2, 5, 1],
        [9, "R. Medina", 11, 9, 0, 3],
        [11, "T. Paz", 7, 1, 2, 1],
        [14, "C. Vera", 6, 3, 1, 0],
      ]),
    },
    parciales: { RSE: [17, 20, 21], BNO: [15, 19, 20] },
    jugadas: [
      { c: 3, t: 268, e: "BNO", j: 0, tipo: "2" },
      { c: 3, t: 281, e: "RSE", j: 1, tipo: "ast" },
      { c: 3, t: 281, e: "RSE", j: 0, tipo: "3" },
      { c: 3, t: 302, e: "BNO", j: 2, tipo: "reb" },
    ],
  }
}

let partido = inicial()
const oyentes = new Set<() => void>()
const avisar = () => {
  for (const f of oyentes) f()
}

export const total = (p: Partido, e: Sigla) =>
  p.jugadores[e].reduce((s, j) => s + j.pts, 0)

export const reloj = (s: number) =>
  `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`

export function cargar(e: Sigla, j: number, tipo: TipoJugada) {
  const p = structuredClone(partido)
  const jug = p.jugadores[e][j]
  jug.pts += puntos[tipo]
  p.parciales[e][p.cuarto - 1] =
    (p.parciales[e][p.cuarto - 1] ?? 0) + puntos[tipo]
  if (tipo === "reb") jug.reb++
  if (tipo === "ast") jug.ast++
  if (tipo === "fal") jug.fal = Math.min(5, jug.fal + 1)
  p.reloj = Math.max(0, p.reloj - (4 + Math.floor(Math.random() * 14)))
  if (p.reloj === 0) {
    if (p.cuarto === 4) {
      partido = { ...inicial(), sinSenal: p.sinSenal }
      avisar()
      return
    }
    p.cuarto++
    p.reloj = 600
    p.parciales.RSE.push(0)
    p.parciales.BNO.push(0)
  }
  p.jugadas = [{ c: p.cuarto, t: p.reloj, e, j, tipo }, ...p.jugadas].slice(
    0,
    30,
  )
  if (p.sinSenal) p.pendientes++
  partido = p
  avisar()
}

export function senal(hay: boolean) {
  partido = {
    ...partido,
    sinSenal: !hay,
    pendientes: hay ? 0 : partido.pendientes,
  }
  avisar()
}

/** Una jugada al azar, como si la cargara la mesa. */
export function azar() {
  const e: Sigla = Math.random() < 0.5 ? "RSE" : "BNO"
  const r = Math.random()
  const tipo: TipoJugada =
    r < 0.38
      ? "2"
      : r < 0.52
        ? "3"
        : r < 0.62
          ? "1"
          : r < 0.82
            ? "reb"
            : r < 0.92
              ? "ast"
              : "fal"
  cargar(e, Math.floor(Math.random() * 5), tipo)
}

export function usePartido() {
  return useSyncExternalStore(
    (f) => {
      oyentes.add(f)
      return () => oyentes.delete(f)
    },
    () => partido,
  )
}

/** Mientras `corre`, la mesa de ejemplo carga una jugada cada tanto (en pausa si la pestaña no se ve). */
export function useAutoJuego(corre: boolean, cadaMs = 2600) {
  useEffect(() => {
    if (!corre) return
    const id = setInterval(() => {
      if (!document.hidden) azar()
    }, cadaMs)
    return () => clearInterval(id)
  }, [corre, cadaMs])
}

const quieto = () =>
  typeof window !== "undefined" &&
  window.matchMedia("(prefers-reduced-motion: reduce)").matches

/** Arranca en juego salvo que el visitante pida menos movimiento. */
export const arrancaEnJuego = () => !quieto()

const WHATSAPP = "5493533443911"
export const whatsapp = (
  texto = "Hola, quiero saber más sobre Basyss para mi liga.",
) => `https://wa.me/${WHATSAPP}?text=${encodeURIComponent(texto)}`

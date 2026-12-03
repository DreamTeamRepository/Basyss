import { useState } from "react"

import { cn } from "@/lib/utils"
import {
  type CategoriaLider,
  cargar,
  equipos,
  lideres,
  type Partido,
  reloj,
  type Sigla,
  senal,
  type TipoJugada,
  tabla,
  textoJugada,
  total,
  usePartido,
} from "./demo"

/** Recortes de las pantallas de Basyss con el partido de ejemplo: mismas letras, colores y tablas que la app. */

const panel =
  "overflow-hidden rounded-lg border bg-card text-card-foreground text-sm"
const cabecera =
  "flex items-baseline justify-between gap-3 border-b px-3.5 py-3"
const celda = "border-b px-2.5 py-2 text-left whitespace-nowrap"
const encabezado =
  "border-b px-2.5 py-2 text-left font-semibold text-muted-foreground"

export function Vivo({ className }: { className?: string }) {
  return (
    <span
      className={cn(
        "inline-flex items-center gap-1.5 rounded-sm bg-live px-1.5 py-0.5 text-xs font-bold text-live-foreground",
        className,
      )}
    >
      <span className="size-1.5 animate-pulse rounded-full bg-current" />
      EN VIVO
    </span>
  )
}

function LineaJugada({ p, j }: { p: Partido; j: Partido["jugadas"][number] }) {
  const jug = p.jugadores[j.e][j.j]
  return (
    <li className="grid grid-cols-[4rem_2.5rem_1fr] gap-2 border-b px-3.5 py-2 last:border-b-0 first:bg-flare/10">
      <span className="tabular text-muted-foreground">
        {j.c}C {reloj(j.t)}
      </span>
      <span className="font-bold text-muted-foreground">{j.e}</span>
      <span>
        {jug.nom} #{jug.n} · {textoJugada[j.tipo]}
      </span>
    </li>
  )
}

export function Marcador({
  jugadas = 3,
  parciales = true,
  soloResultado = false,
}: {
  jugadas?: number
  parciales?: boolean
  soloResultado?: boolean
}) {
  const p = usePartido()
  return (
    <div data-ui className={panel}>
      <div className="bg-ink px-4 py-3.5 text-ink-foreground">
        <div className="flex items-center gap-2.5 text-xs text-ink-muted">
          {soloResultado ? <span>Resultado cargado</span> : <Vivo />}
          <span>Copa de Oro · Semifinal</span>
          <span className="tabular ml-auto font-bold text-ink-foreground">
            {p.cuarto}C {reloj(p.reloj)}
          </span>
        </div>
        <div className="my-3 grid grid-cols-[1fr_auto_1fr] items-center gap-3">
          <span className="flex items-center gap-2 font-semibold">
            <Escudo>RS</Escudo>
            {equipos.RSE}
          </span>
          <span className="type-score text-4xl whitespace-nowrap sm:text-5xl">
            {total(p, "RSE")}
            <span className="mx-1.5 font-medium text-ink-muted">–</span>
            {total(p, "BNO")}
          </span>
          <span className="flex items-center justify-end gap-2 text-right font-semibold">
            {equipos.BNO}
            <Escudo variante="b">BN</Escudo>
          </span>
        </div>
        {parciales && (
          <div className="tabular flex gap-3.5 text-xs text-ink-muted">
            {p.parciales.RSE.map((x, i) => (
              <span key={i}>
                {i + 1}C{" "}
                <b className="font-semibold text-ink-foreground">
                  {x}–{p.parciales.BNO[i] ?? 0}
                </b>
              </span>
            ))}
          </div>
        )}
      </div>
      {jugadas > 0 && (
        <ol>
          {p.jugadas.slice(0, jugadas).map((j, i) => (
            <LineaJugada key={`${p.jugadas.length}-${i}`} p={p} j={j} />
          ))}
        </ol>
      )}
    </div>
  )
}

function Escudo({ children, variante }: { children: string; variante?: "b" }) {
  return (
    <span
      aria-hidden
      className={cn(
        "grid size-8 shrink-0 place-items-center rounded-full text-xs font-extrabold",
        variante === "b" ? "bg-zone-3 text-ink" : "bg-zone-2 text-white",
      )}
    >
      {children}
    </span>
  )
}

export function Planilla({ equipo = "RSE" }: { equipo?: Sigla }) {
  const p = usePartido()
  const js = p.jugadores[equipo]
  const suma = (k: "reb" | "ast" | "fal") => js.reduce((s, j) => s + j[k], 0)
  return (
    <div data-ui className={panel}>
      <div className={cabecera}>
        <b>Planilla · {equipos[equipo]}</b>
        <span className="text-xs text-muted-foreground">Formato FIBA</span>
      </div>
      <table className="w-full border-collapse">
        <thead>
          <tr>
            {["#", "Jugador", "PTS", "REB", "AST", "FAL"].map((h) => (
              <th key={h} className={encabezado}>
                {h}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {js.map((j) => (
            <tr key={j.n}>
              <td className={celda}>{j.n}</td>
              <td className={celda}>{j.nom}</td>
              <td className={cn(celda, "font-bold")}>{j.pts}</td>
              <td className={celda}>{j.reb}</td>
              <td className={celda}>{j.ast}</td>
              <td className={celda}>{j.fal}</td>
            </tr>
          ))}
        </tbody>
        <tfoot className="bg-muted font-semibold">
          <tr>
            <td className="px-2.5 py-2" />
            <td className="px-2.5 py-2">Equipo</td>
            <td className="px-2.5 py-2 font-bold">{total(p, equipo)}</td>
            <td className="px-2.5 py-2">{suma("reb")}</td>
            <td className="px-2.5 py-2">{suma("ast")}</td>
            <td className="px-2.5 py-2">{suma("fal")}</td>
          </tr>
        </tfoot>
      </table>
    </div>
  )
}

export function Tabla({ filas = 8 }: { filas?: number }) {
  return (
    <div data-ui className={cn(panel, "@container")}>
      <div className={cabecera}>
        <b>Tabla · Fase regular</b>
        <span className="text-xs text-muted-foreground">Desempate FIBA</span>
      </div>
      <table className="w-full border-collapse">
        <thead>
          <tr>
            {["", "Equipo", "PJ", "PG", "PP", "Dif", "Pts", "Últimos 5"].map(
              (h) => (
                <th
                  key={h}
                  className={cn(
                    encabezado,
                    h === "Últimos 5" && "@max-[30rem]:hidden",
                  )}
                >
                  {h}
                </th>
              ),
            )}
          </tr>
        </thead>
        <tbody>
          {tabla.slice(0, filas).map((t, i) => (
            <tr key={t.e}>
              <td
                className={cn(
                  celda,
                  "border-l-[3px]",
                  t.zona === 1 ? "border-l-zone-1" : "border-l-zone-2",
                )}
              >
                {i + 1}
              </td>
              <td className={celda}>
                <span className="font-bold text-muted-foreground">{t.e}</span>{" "}
                {equipos[t.e]}
              </td>
              <td className={celda}>{t.pj}</td>
              <td className={celda}>{t.pg}</td>
              <td className={celda}>{t.pp}</td>
              <td className={celda}>
                {t.dif > 0 ? "+" : ""}
                {t.dif}
              </td>
              <td className={cn(celda, "font-bold")}>{t.pts}</td>
              <td className={cn(celda, "@max-[30rem]:hidden")}>
                <span className="flex gap-0.5">
                  {[...t.u5].map((r, k) => (
                    <span
                      key={k}
                      className={cn(
                        "grid size-[18px] place-items-center rounded-sm text-xs font-bold text-white",
                        r === "G" ? "bg-win" : "bg-loss",
                      )}
                    >
                      {r}
                    </span>
                  ))}
                </span>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      <div className="flex flex-wrap gap-x-3.5 gap-y-1 px-3.5 py-2.5 text-xs text-muted-foreground">
        <span className="flex items-center gap-1.5">
          <span className="size-2.5 rounded-sm bg-zone-1" />
          Copa de Oro
        </span>
        <span className="flex items-center gap-1.5">
          <span className="size-2.5 rounded-sm bg-zone-2" />
          Copa de Plata
        </span>
        <span>2° y 3° igualados: define el partido entre ellos</span>
      </div>
    </div>
  )
}

export function Lideres({ inicial = "Puntos" }: { inicial?: CategoriaLider }) {
  const [cat, setCat] = useState<CategoriaLider>(inicial)
  return (
    <div data-ui className={panel}>
      <div className={cabecera}>
        <b>Líderes</b>
        <span className="text-xs text-muted-foreground">
          Promedio por partido
        </span>
      </div>
      <div
        className="flex gap-1 px-2.5 pt-2"
        role="tablist"
        aria-label="Estadística"
      >
        {(Object.keys(lideres) as CategoriaLider[]).map((k) => (
          <button
            key={k}
            type="button"
            role="tab"
            aria-selected={k === cat}
            onClick={() => setCat(k)}
            className={cn(
              "border-b-2 px-2.5 py-1.5 text-xs font-semibold",
              k === cat
                ? "border-primary text-foreground"
                : "border-transparent text-muted-foreground",
            )}
          >
            {k}
          </button>
        ))}
      </div>
      <ol className="py-1.5">
        {lideres[cat].map(([n, e, v], i) => (
          <li
            key={n}
            className="grid grid-cols-[1.5rem_1fr_auto] items-baseline gap-2 px-3.5 py-2"
          >
            <span className="tabular text-muted-foreground">{i + 1}</span>
            <span>
              {n}{" "}
              <span className="text-xs font-bold text-muted-foreground">
                {e}
              </span>
            </span>
            <b
              className={cn(
                "tabular",
                i === 0 && "type-score text-xl text-primary",
              )}
            >
              {v}
            </b>
          </li>
        ))}
      </ol>
    </div>
  )
}

export function Jugador() {
  return (
    <div data-ui className={panel}>
      <div className="flex items-center gap-3 p-3.5">
        <span
          aria-hidden
          className="grid size-12 place-items-center rounded-full bg-ink font-extrabold text-ink-foreground"
        >
          MF
        </span>
        <div>
          <b className="block text-base">Martín Ferreyra</b>
          <span className="text-xs text-muted-foreground">
            Base · #4 · Río Seco
          </span>
        </div>
      </div>
      <div className="grid grid-cols-3 border-y">
        {[
          ["21,4", "Puntos"],
          ["4,1", "Asistencias"],
          ["38 %", "Triples"],
        ].map(([v, k]) => (
          <div key={k} className="px-3.5 py-2.5">
            <b className="type-score block text-2xl">{v}</b>
            <span className="text-xs text-muted-foreground">{k}</span>
          </div>
        ))}
      </div>
      <table className="w-full border-collapse">
        <thead>
          <tr>
            {["Temporada", "Torneo", "PJ", "PTS"].map((h) => (
              <th key={h} className={encabezado}>
                {h}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {[
            ["2026", "Apertura", "9", "21,4"],
            ["2025", "Clausura", "11", "18,2"],
            ["2025", "Apertura", "10", "16,7"],
          ].map((f) => (
            <tr key={f.join()}>
              {f.map((x, i) => (
                <td key={i} className={cn(celda, i === 3 && "font-bold")}>
                  {x}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

const acciones: [TipoJugada, string][] = [
  ["2", "+2"],
  ["3", "+3"],
  ["1", "+1"],
  ["reb", "Rebote"],
  ["ast", "Asist."],
  ["fal", "Falta"],
]

/** La mesa del planillero: se elige el jugador y se toca lo que pasó. */
export function Mesa({ onCarga }: { onCarga?: () => void }) {
  const p = usePartido()
  const [sel, setSel] = useState<{ e: Sigla; j: number }>({ e: "RSE", j: 0 })
  const elegido = p.jugadores[sel.e][sel.j]
  return (
    <div data-ui className="grid gap-2.5 rounded-xl border bg-card p-3 text-sm">
      <div className="flex flex-wrap items-center gap-2.5">
        <b>
          Mesa · RSE {total(p, "RSE")}–{total(p, "BNO")} BNO
        </b>
        <span className="tabular font-semibold text-muted-foreground">
          {p.cuarto}C {reloj(p.reloj)}
        </span>
        <button
          type="button"
          aria-pressed={p.sinSenal}
          onClick={() => senal(p.sinSenal)}
          className={cn(
            "ml-auto min-h-9 rounded-md border px-2.5 text-xs font-semibold",
            p.sinSenal
              ? "border-warning bg-warning/15"
              : "border-win/40 bg-win/10",
          )}
        >
          {p.sinSenal ? `Sin señal · ${p.pendientes} por subir` : "Con señal"}
        </button>
      </div>
      <div className="grid gap-2.5 sm:grid-cols-2">
        {(["RSE", "BNO"] as const).map((e) => (
          <div key={e}>
            <span className="text-xs text-muted-foreground">{equipos[e]}</span>
            <div className="mt-1 grid grid-cols-5 gap-1.5">
              {p.jugadores[e].map((j, i) => {
                const on = sel.e === e && sel.j === i
                return (
                  <button
                    key={j.n}
                    type="button"
                    aria-pressed={on}
                    aria-label={`${j.nom}, número ${j.n}, ${j.fal} faltas`}
                    onClick={() => setSel({ e, j: i })}
                    className={cn(
                      "type-score grid min-h-13 place-items-center rounded-lg border py-1 text-lg active:scale-95",
                      on ? "border-ink bg-ink text-ink-foreground" : "bg-muted",
                    )}
                  >
                    {j.n}
                    <small className="min-h-2 text-[11px] leading-none tracking-wider">
                      {"•".repeat(j.fal)}
                    </small>
                  </button>
                )
              })}
            </div>
          </div>
        ))}
      </div>
      <p className="font-semibold">
        {elegido.nom} #{elegido.n}
      </p>
      <div className="grid grid-cols-3 gap-1.5">
        {acciones.map(([t, txt]) => (
          <button
            key={t}
            type="button"
            onClick={() => {
              onCarga?.()
              cargar(sel.e, sel.j, t)
            }}
            className={cn(
              "min-h-13 rounded-lg border text-base font-bold transition-transform active:scale-95",
              ["2", "3", "1"].includes(t) &&
                "border-primary bg-primary text-primary-foreground",
            )}
          >
            {txt}
          </button>
        ))}
      </div>
    </div>
  )
}

/** Los cruces de la Copa de Oro, con el reacomodo (el mejor contra el peor). */
export function Llave() {
  const caja =
    "flex justify-between gap-2 rounded-md border bg-card px-2.5 py-1.5"
  return (
    <div data-ui className="grid grid-cols-3 items-center gap-2.5 text-xs">
      <div className="grid gap-2">
        {[
          ["1 RSE", 79],
          ["4 BNO", 72],
          ["2 ACA", 68],
          ["3 UFE", 70],
        ].map(([n, v]) => (
          <span key={n} className={caja}>
            <span>{n}</span>
            <b className="tabular">{v}</b>
          </span>
        ))}
      </div>
      <div className="grid gap-2">
        {["RSE", "UFE"].map((n) => (
          <span key={n} className={cn(caja, "border-flare")}>
            <span>{n}</span>
            <b>–</b>
          </span>
        ))}
      </div>
      <span className={caja}>
        <span>Campeón</span>
        <b>?</b>
      </span>
    </div>
  )
}

import { Link } from "@tanstack/react-router"
import { type ReactNode, useEffect, useRef, useState } from "react"

import { Appearance } from "@/components/Common/Appearance"
import { cn } from "@/lib/utils"
import {
  arrancaEnJuego,
  equipos,
  reloj,
  type Sigla,
  senal,
  total,
  useAutoJuego,
  usePartido,
  whatsapp,
} from "./demo"
import {
  Jugador,
  Lideres,
  Llave,
  Marcador,
  Mesa,
  Planilla,
  Tabla,
  Vivo,
} from "./Fragmentos"

/** La portada pública de Basyss: para quien organiza una liga. Los datos son de ejemplo. */
export function Landing() {
  const [enJuego, setEnJuego] = useState(arrancaEnJuego)
  useAutoJuego(enJuego)
  return (
    <div className="bg-background text-foreground [&_[id]]:scroll-mt-20">
      <Portada enJuego={enJuego} setEnJuego={setEnJuego} />
      <main className="mx-auto grid max-w-[1760px] gap-2 p-2 sm:p-3">
        <Demo enJuego={enJuego} setEnJuego={setEnJuego} />
        <Pasos />
        <LoQueTrae onCarga={() => setEnJuego(false)} />
        <Planes />
        <Preguntas />
        <Accion />
      </main>
      <Pie />
    </div>
  )
}

type Juego = { enJuego: boolean; setEnJuego: (v: boolean) => void }

function WhatsappIcono() {
  return (
    <svg
      viewBox="0 0 24 24"
      aria-hidden
      className="size-5 shrink-0"
      fill="currentColor"
    >
      <path d="M12 2a10 10 0 0 0-8.6 15.1L2 22l5-1.3A10 10 0 1 0 12 2Zm0 18.2a8.2 8.2 0 0 1-4.2-1.1l-.3-.2-3 .8.8-2.9-.2-.3A8.2 8.2 0 1 1 12 20.2Zm4.5-6.1c-.2-.1-1.5-.7-1.7-.8-.2-.1-.4-.1-.6.1l-.8 1c-.1.2-.3.2-.5.1a6.7 6.7 0 0 1-3.3-2.9c-.3-.4.3-.4.8-1.4.1-.2 0-.3 0-.4l-.8-1.8c-.2-.5-.4-.4-.6-.4h-.5a1 1 0 0 0-.7.3 3 3 0 0 0-.9 2.2c0 1.3.9 2.6 1.1 2.8.1.2 1.9 2.9 4.6 4 1.7.7 2.4.8 3.2.7.5-.1 1.5-.6 1.7-1.2.2-.6.2-1.1.2-1.2-.1-.1-.2-.2-.5-.3Z" />
    </svg>
  )
}

/** La única acción de la página: escribir por WhatsApp, con el mensaje ya escrito. */
function Contanos({
  texto,
  children = "Contanos de tu liga",
  className,
}: {
  texto?: string
  children?: ReactNode
  className?: string
}) {
  return (
    <a
      href={whatsapp(texto)}
      target="_blank"
      rel="noopener"
      className={cn(
        "inline-flex min-h-12 items-center justify-center gap-2.5 rounded-md bg-primary px-5 font-bold text-primary-foreground transition-transform hover:bg-primary/90 active:scale-[0.97]",
        className,
      )}
    >
      <WhatsappIcono />
      {children}
    </a>
  )
}

function Pausa({
  enJuego,
  setEnJuego,
  className,
}: Juego & { className?: string }) {
  return (
    <button
      type="button"
      aria-pressed={!enJuego}
      onClick={() => setEnJuego(!enJuego)}
      className={cn(
        "min-h-11 rounded-md px-3 text-sm font-semibold",
        className,
      )}
    >
      {enJuego ? "Pausar el partido" : "Reanudar el partido"}
    </button>
  )
}

/** Aparece al entrar en pantalla, sin esconder nada si no hay script. */
function Revela({
  children,
  className,
  demora = 0,
}: {
  children: ReactNode
  className?: string
  demora?: number
}) {
  const ref = useRef<HTMLDivElement>(null)
  const [visto, setVisto] = useState(false)
  useEffect(() => {
    const el = ref.current
    if (!el) return
    const io = new IntersectionObserver(
      ([e]) => {
        if (e.isIntersecting) {
          setVisto(true)
          io.disconnect()
        }
      },
      { threshold: 0.15 },
    )
    io.observe(el)
    return () => io.disconnect()
  }, [])
  return (
    <div
      ref={ref}
      style={{ transitionDelay: `${demora}ms` }}
      className={cn(
        "transition-[opacity,translate] duration-700 ease-out",
        visto ? "translate-y-0 opacity-100" : "translate-y-6 opacity-0",
        className,
      )}
    >
      {children}
    </div>
  )
}

const secciones = [
  ["#probalo", "Probalo"],
  ["#como-funciona", "Cómo funciona"],
  ["#planes", "Planes"],
  ["#preguntas", "Preguntas"],
] as const

// ---- Portada: el marcador gigante -----------------------------------------------------------

// Encabezado que se esconde al bajar y vuelve apenas se sube un poco: no le quita
// pantalla al contenido y el menú queda a un gesto.
function useBarraVisible() {
  const [estado, setEstado] = useState({ oculta: false, despegada: false })
  useEffect(() => {
    let anterior = window.scrollY
    let pendiente = 0
    const medir = () => {
      pendiente = 0
      const y = window.scrollY
      const delta = y - anterior
      if (Math.abs(delta) < 6 && y > 72) return
      anterior = y
      setEstado({ oculta: delta > 0 && y > 72, despegada: y > 8 })
    }
    const alScrollear = () => {
      if (!pendiente) pendiente = requestAnimationFrame(medir)
    }
    window.addEventListener("scroll", alScrollear, { passive: true })
    return () => {
      window.removeEventListener("scroll", alScrollear)
      cancelAnimationFrame(pendiente)
    }
  }, [])
  return estado
}

function Portada(juego: Juego) {
  const p = usePartido()
  const barra = useBarraVisible()
  return (
    <header className="bg-ink text-ink-foreground">
      <div className="mx-auto flex min-h-dvh max-w-[1760px] flex-col">
        <div className="h-18">
          <div
            data-oculta={barra.oculta}
            className={cn(
              "fixed inset-x-0 top-0 z-40 bg-ink transition-[translate,box-shadow,background-color] duration-300 ease-out focus-within:translate-y-0 motion-reduce:transition-none",
              barra.oculta && "-translate-y-full",
              barra.despegada &&
                "bg-ink/95 shadow-lg shadow-black/25 backdrop-blur",
            )}
          >
            <div className="mx-auto flex h-18 max-w-[1760px] items-center gap-7 px-5 sm:px-8">
              <span className="type-display text-[1.75rem] leading-none">
                Ba<span className="text-flare">syss</span>
              </span>
              <nav
                aria-label="Secciones"
                className="ml-auto hidden gap-6 text-sm font-semibold lg:flex"
              >
                {secciones.map(([h, t]) => (
                  <a key={h} href={h} className="hover:text-flare">
                    {t}
                  </a>
                ))}
                <Link to="/login" className="text-ink-muted hover:text-flare">
                  Ingresar
                </Link>
              </nav>
              <Contanos className="hidden min-h-10 px-3.5 text-sm lg:inline-flex" />
              <Link
                to="/login"
                className="ml-auto text-sm font-semibold text-ink-muted lg:hidden"
              >
                Ingresar
              </Link>
              <Appearance className="border-white/15 bg-white/8 text-ink-foreground hover:bg-white/15 hover:text-ink-foreground dark:border-white/15 dark:bg-white/8 dark:hover:bg-white/15" />
            </div>
          </div>
        </div>

        <div className="grid gap-6 px-5 pt-4 sm:px-8 lg:grid-cols-[7fr_5fr] lg:items-end lg:pt-8">
          <h1 className="type-display text-[clamp(2.6rem,4.6vw,4.75rem)] text-balance">
            Tu liga de básquet, en vivo.
          </h1>
          <p className="max-w-[40ch] text-lg">
            Cargá cada partido desde la mesa, aunque no haya señal, y publicá
            resultados, tabla y líderes en un link para el grupo de WhatsApp.
          </p>
        </div>

        <section
          aria-label="Partido de ejemplo en vivo"
          className="grid flex-1 grid-cols-2 items-center gap-x-[2vw] gap-y-4 px-5 pt-8 sm:px-8 lg:grid-cols-[1fr_auto_1fr]"
        >
          <Lado nombre={equipos.RSE} />
          <p
            aria-live="off"
            className="col-span-2 row-start-1 flex items-baseline justify-center gap-[0.12em] text-[30vw] font-extrabold leading-[0.82] tabular lg:col-span-1 lg:row-start-auto lg:text-[clamp(7.5rem,21vw,22.5rem)]"
            style={{ fontStretch: "62%" }}
          >
            <Numero valor={total(p, "RSE")} className="text-flare" />
            <span className="text-[0.5em] text-ink-line">–</span>
            <Numero valor={total(p, "BNO")} />
          </p>
          <Lado nombre={equipos.BNO} derecha />
        </section>

        <div className="flex flex-wrap items-center justify-center gap-3.5 px-5 pt-5 text-sm text-ink-muted">
          <Vivo className="text-[13px]" />
          <span>Copa de Oro · Semifinal · Liga del Centro (de ejemplo)</span>
          <span className="tabular">
            {p.cuarto}C {reloj(p.reloj)}
          </span>
          <span className="flex w-full flex-wrap justify-center gap-3 sm:ml-5 sm:w-auto">
            <Contanos />
            <Pausa
              {...juego}
              className="bg-white/8 text-ink-foreground hover:bg-white/14"
            />
          </span>
        </div>

        <ol
          aria-label="Últimas jugadas"
          className="flex flex-col gap-2 p-3 pt-8 sm:flex-row"
        >
          {p.jugadas.slice(0, 4).map((j, i) => {
            const x = p.jugadores[j.e][j.j]
            return (
              <li
                key={`${p.jugadas.length}-${i}`}
                className={cn(
                  "grid min-w-0 flex-1 gap-0.5 rounded-lg px-4 py-3.5 text-sm",
                  i === 0 ? "bg-flare text-ink" : "bg-white/6",
                  i > 1 && "hidden sm:grid",
                )}
              >
                <small
                  className={cn(
                    "text-[13px]",
                    i === 0 ? "text-ink" : "text-ink-muted",
                  )}
                >
                  {j.c}C {reloj(j.t)} · {j.e}
                </small>
                <b className="truncate font-bold">
                  {x.nom} #{x.n}
                </b>
              </li>
            )
          })}
        </ol>
      </div>
    </header>
  )
}

function Lado({
  nombre,

  derecha,
}: {
  nombre: string

  derecha?: boolean
}) {
  return (
    <div
      className={cn(
        "row-start-2 grid gap-2 lg:row-start-auto",
        derecha && "text-right",
      )}
    >
      <b className="type-display text-[clamp(1.4rem,2.4vw,2.5rem)] leading-none">
        {nombre}
      </b>
    </div>
  )
}

/** Un número del marcador que salta un poco cuando cambia. */
function Numero({ valor, className }: { valor: number; className?: string }) {
  return (
    <span
      key={valor}
      className={cn(
        "animate-in fade-in slide-in-from-top-2 duration-500",
        className,
      )}
    >
      {valor}
    </span>
  )
}

// ---- Probalo: el nivel de detalle cambia lo que ve la tribuna --------------------------------

const niveles = [
  "Solo el resultado",
  "Planilla al terminar",
  "Jugada por jugada",
] as const

function Interruptor({
  label,
  detalle,
  on,
  onChange,
}: {
  label: string
  detalle?: string
  on: boolean
  onChange: (v: boolean) => void
}) {
  return (
    <div className="flex min-h-11 items-center justify-between gap-3 text-sm font-semibold">
      <span>
        {label}
        {detalle && (
          <small className="block font-normal text-muted-foreground">
            {detalle}
          </small>
        )}
      </span>
      <button
        type="button"
        role="switch"
        aria-checked={on}
        aria-label={label}
        onClick={() => onChange(!on)}
        className={cn(
          "relative h-7.5 w-13 shrink-0 rounded-full transition-colors",
          on ? "bg-primary" : "bg-input",
        )}
      >
        <span
          className={cn(
            "absolute top-0.75 left-0.75 size-6 rounded-full bg-white transition-transform",
            on && "translate-x-5.5",
          )}
        />
      </button>
    </div>
  )
}

function Demo(juego: Juego) {
  const p = usePartido()
  const [nivel, setNivel] = useState(2)
  const [parciales, setParciales] = useState(true)
  const [conLideres, setConLideres] = useState(false)
  const [equipo, setEquipo] = useState<Sigla>("RSE")
  return (
    <section
      id="probalo"
      aria-labelledby="t-probalo"
      className="px-2 py-20 sm:py-24"
    >
      <div className="mx-auto max-w-[760px]">
        <h2 id="t-probalo" className="text-3xl font-extrabold">
          Probá lo que ve la tribuna
        </h2>
        <p className="mt-2.5 mb-6 max-w-[56ch]">
          Elegí cuánto carga la mesa y mirá cómo cambia la página del partido.
          La liga y los equipos son de ejemplo.
        </p>
        <div className="grid overflow-hidden rounded-xl bg-muted md:min-h-[640px] md:grid-cols-[62fr_38fr]">
          <div className="grid content-start gap-3 p-4 sm:p-5">
            <Marcador
              jugadas={nivel === 2 ? 4 : 0}
              parciales={parciales}
              soloResultado={nivel === 0}
            />
            {nivel >= 1 && <Planilla equipo={equipo} />}
            {nivel >= 1 && conLideres && <Lideres />}
            {nivel === 0 && <Tabla filas={4} />}
          </div>
          <div className="grid content-start gap-1 bg-card p-4">
            <fieldset className="mb-2 grid gap-1.5">
              <legend className="mb-1.5 text-sm font-bold">
                Nivel de detalle
              </legend>
              {niveles.map((n, i) => (
                <label
                  key={n}
                  className={cn(
                    "flex min-h-11 cursor-pointer items-center gap-2.5 rounded-md px-3 text-sm font-semibold",
                    nivel === i ? "bg-ink text-ink-foreground" : "bg-muted",
                  )}
                >
                  <input
                    type="radio"
                    name="nivel"
                    checked={nivel === i}
                    onChange={() => setNivel(i)}
                    className="accent-flare"
                  />
                  {n}
                </label>
              ))}
            </fieldset>
            <Interruptor
              label="Parciales por cuarto"
              on={parciales}
              onChange={setParciales}
            />
            <Interruptor
              label="Líderes del partido"
              on={conLideres}
              onChange={setConLideres}
            />
            <Interruptor
              label="Señal en la cancha"
              detalle={
                p.sinSenal ? `${p.pendientes} jugadas por subir` : "Todo subido"
              }
              on={!p.sinSenal}
              onChange={(v) => senal(v)}
            />
            <Interruptor
              label="Partido en juego"
              on={juego.enJuego}
              onChange={juego.setEnJuego}
            />
            <label className="flex min-h-11 items-center justify-between gap-3 text-sm font-semibold">
              Planilla de
              <select
                value={equipo}
                onChange={(e) => setEquipo(e.target.value as Sigla)}
                className="rounded-md border bg-card px-2 py-1.5 text-sm"
              >
                <option value="RSE">{equipos.RSE}</option>
                <option value="BNO">{equipos.BNO}</option>
              </select>
            </label>
          </div>
        </div>
        <p className="mt-4 text-sm text-muted-foreground">
          Cada partido puede subir de nivel después: uno cargado solo con el
          resultado puede sumar su planilla al día siguiente.
        </p>
      </div>
    </section>
  )
}

// ---- Cómo funciona: acordeón de cinco pasos -------------------------------------------------

const pasos = [
  [
    "Armás la temporada",
    "Torneos, categorías y fases: todos contra todos, eliminación, copas de oro y plata. Reglamento FIBA y solo cambiás lo que cambia tu torneo.",
    "seleccion-1976",
    "50% 25%",
  ],
  [
    "Inscribís los equipos",
    "Cada equipo con su plantel y su cuerpo técnico. El delegado puede cargar los jugadores, con alta y baja.",
    "ferro-1985",
    "50% 45%",
  ],
  [
    "Programás la fecha",
    "Día, hora, sede, árbitros y planillero de cada partido. El fixture todos contra todos se arma solo.",
    "plaza-hungria",
    "50% 60%",
  ],
  [
    "Cargás desde la mesa",
    "Tablet, celular o notebook, un toque por jugada. Si se corta la señal, sigue cargando y sube todo al volver.",
    "pedro-echague",
    "55% 50%",
  ],
  [
    "Se publica solo",
    "Resultado, planilla FIBA, tabla, líderes y páginas de jugador, en un link para el grupo de WhatsApp.",
    "aro-gimnasio",
    "50% 40%",
  ],
] as const

const tonos = [
  "bg-[color-mix(in_oklch,var(--primary)_55%,black)] text-white",
  "bg-[color-mix(in_oklch,var(--primary)_75%,black)] text-white",
  "bg-primary text-primary-foreground",
  "bg-[color-mix(in_oklch,var(--primary)_60%,var(--flare))] text-ink",
  "bg-flare text-ink",
]

function Pasos() {
  const [abierto, setAbierto] = useState(0)
  return (
    <section
      id="como-funciona"
      aria-labelledby="t-pasos"
      className="rounded-lg bg-card px-3 py-20 sm:py-28"
    >
      <div className="mb-14 grid gap-4 lg:grid-cols-[5fr_1fr_5fr]">
        <h2
          id="t-pasos"
          className="type-display text-[clamp(2.25rem,4vw,3.75rem)]"
        >
          Cómo funciona
        </h2>
        <p className="lg:col-start-3">
          De la temporada al link del grupo, en cinco pasos. Lo armás una vez y
          cada fecha se carga en la mesa. Tocá cada paso.
        </p>
      </div>
      <ul className="flex flex-col overflow-hidden rounded-lg lg:h-[520px] lg:flex-row">
        {pasos.map(([titulo, texto, foto, encuadre], i) => {
          const on = abierto === i
          return (
            <li
              key={titulo}
              className={cn(
                "relative overflow-hidden transition-[flex-grow] duration-500 lg:flex-1",
                on && "lg:grow-[7]",
                tonos[i],
              )}
            >
              <button
                type="button"
                aria-expanded={on}
                onClick={() => setAbierto(i)}
                className="flex min-h-16 w-full items-center px-4 text-left text-lg font-extrabold lg:absolute lg:inset-0 lg:items-end lg:p-5"
              >
                <span
                  className={cn(
                    on && "lg:sr-only",
                    "whitespace-nowrap lg:[writing-mode:vertical-rl] lg:rotate-180",
                  )}
                >
                  {titulo}
                </span>
              </button>
              {on && (
                <div className="grid gap-6 px-4 pb-5 lg:absolute lg:inset-0 lg:grid-cols-2 lg:p-7">
                  <div className="flex flex-col justify-between gap-4">
                    <h3
                      className="hidden text-[2.5rem] leading-none font-extrabold lg:block"
                      style={{ fontStretch: "72%" }}
                    >
                      {titulo}
                    </h3>
                    <p className="max-w-[36ch]">{texto}</p>
                  </div>
                  <img
                    src={`/assets/landing/${foto}.webp`}
                    style={{ objectPosition: encuadre }}
                    alt=""
                    loading="lazy"
                    className="h-44 w-full rounded-md object-cover lg:h-full"
                  />
                </div>
              )}
            </li>
          )
        })}
      </ul>
    </section>
  )
}

// ---- Lo que trae: celdas con recortes en damero ---------------------------------------------

function Celda({
  titulo,
  texto,
  abajo,
  children,
}: {
  titulo: string
  texto: string
  abajo?: boolean
  children: ReactNode
}) {
  return (
    <Revela
      className={cn(
        "flex flex-col overflow-hidden rounded-lg bg-card md:min-h-[440px]",
        abajo && "md:flex-col-reverse",
      )}
    >
      <div className="p-6">
        <h3 className="font-bold">{titulo}</h3>
        <p className="mt-1.5 max-w-[36ch] text-sm text-muted-foreground">
          {texto}
        </p>
      </div>
      <div
        className={cn("flex-1 overflow-x-auto px-6 pb-6", abajo && "md:pt-6")}
      >
        <div className="w-full min-w-[360px]">{children}</div>
      </div>
    </Revela>
  )
}

function LoQueTrae({ onCarga }: { onCarga: () => void }) {
  return (
    <section aria-labelledby="t-trae" className="px-3 pt-20 pb-24">
      <h2
        id="t-trae"
        className="type-display mb-14 text-[clamp(2.25rem,4vw,3.75rem)]"
      >
        Lo que trae
      </h2>
      <div className="grid gap-2 md:grid-cols-2 xl:grid-cols-3">
        <Celda
          titulo="Desempate FIBA, solo"
          texto="La tabla aplica el Apéndice D y dice qué criterio definió cada puesto."
        >
          <Tabla />
        </Celda>
        <Celda
          abajo
          titulo="Copas y playoffs"
          texto="Los cruces se completan solos, con reacomodo: el mejor contra el peor clasificado."
        >
          <Llave />
        </Celda>
        <Celda
          titulo="Mesa sin señal"
          texto="Las jugadas quedan en el dispositivo y se suben solas cuando vuelve la conexión."
        >
          <Mesa onCarga={onCarga} />
        </Celda>
        <Celda
          abajo
          titulo="Página de cada jugador"
          texto="Su historial por temporada y torneo, en todas las categorías que juega."
        >
          <Jugador />
        </Celda>
        <Celda
          titulo="Líderes y MVP"
          texto="Por partido, por fecha y por torneo, con el mínimo de partidos del reglamento."
        >
          <Lideres inicial="Asistencias" />
        </Celda>
        <Celda
          abajo
          titulo="La planilla FIBA"
          texto="Puntos, rebotes, asistencias y faltas, sumados desde lo que cargó la mesa."
        >
          <Planilla equipo="BNO" />
        </Celda>
      </div>
    </section>
  )
}

// ---- Planes -----------------------------------------------------------------------------------

const filasPlanes = [
  ["Fixture, resultados y tabla", "Incluido", "Incluido"],
  ["Sitio público para compartir", "Incluido", "Incluido"],
  ["Estadísticas por jugador", "Según el plan", "Incluido"],
  ["En vivo, jugada por jugada", "Según el plan", "Incluido"],
] as const

function Planes() {
  return (
    <section
      id="planes"
      aria-labelledby="t-planes"
      className="rounded-lg bg-card px-3 py-20 sm:py-28"
    >
      <table className="w-full border-collapse text-lg md:text-[22px]">
        <thead>
          <tr className="max-md:grid max-md:grid-cols-2">
            <th className="p-5 text-left max-md:col-span-2 md:w-[36%]">
              <h2
                id="t-planes"
                className="type-display text-[clamp(2.25rem,4vw,3.75rem)]"
              >
                Planes
              </h2>
            </th>
            <th className="p-5 text-left align-top">
              <span
                className="block text-[clamp(1.75rem,3vw,2.75rem)] leading-none font-extrabold"
                style={{ fontStretch: "70%" }}
              >
                Gratis
              </span>
              <span className="mt-2 block text-lg font-medium text-muted-foreground">
                Para empezar
              </span>
            </th>
            <th className="bg-flare p-5 text-left align-top text-ink">
              <span
                className="block text-[clamp(1.75rem,3vw,2.75rem)] leading-none font-extrabold"
                style={{ fontStretch: "70%" }}
              >
                Tu liga
              </span>
              <span className="mt-2 block text-lg font-medium">
                Consultanos
              </span>
            </th>
          </tr>
        </thead>
        <tbody>
          {filasPlanes.map(([que, gratis, liga]) => (
            <tr
              key={que}
              className="odd:bg-muted max-md:grid max-md:grid-cols-2"
            >
              <th className="p-5 text-left font-semibold max-md:col-span-2 max-md:pb-1 max-md:text-base max-md:text-muted-foreground">
                {que}
              </th>
              <td className="p-5 max-md:pt-1 max-md:text-base">{gratis}</td>
              <td className="bg-flare/80 p-5 text-ink max-md:pt-1 max-md:text-base">
                {liga}
              </td>
            </tr>
          ))}
          <tr className="max-md:grid max-md:grid-cols-2">
            <td className="p-5 max-md:hidden" />
            <td className="p-5">
              <Contanos texto="Hola, quiero empezar con el plan gratis de Basyss.">
                Empezar
              </Contanos>
            </td>
            <td className="bg-flare/80 p-5">
              <Contanos
                texto="Hola, quiero saber qué plan de Basyss le conviene a mi liga."
                className="bg-ink text-ink-foreground hover:bg-ink/90"
              >
                Consultar
              </Contanos>
            </td>
          </tr>
        </tbody>
      </table>
      <p className="mt-5 px-5 text-sm text-muted-foreground">
        Las funciones de cada plan se arman por organización. Contanos cómo es
        tu liga y te decimos qué te conviene.
      </p>
    </section>
  )
}

// ---- Preguntas ---------------------------------------------------------------------------------

const preguntas = [
  [
    "¿Y si en la cancha no hay internet?",
    "La mesa guarda cada jugada en el dispositivo y la sube sola cuando vuelve la señal, sin repetir ninguna.",
  ],
  [
    "¿Hay que cargar jugada por jugada?",
    "No. En cada partido elegís: solo el resultado, la planilla con los totales al terminar o jugada por jugada.",
  ],
  [
    "¿El público tiene que instalar algo?",
    "No. Entra por un link, por ejemplo el que mandás al grupo de WhatsApp.",
  ],
  [
    "¿Qué pasa si el planillero se equivoca?",
    "Se corrige con una anulación o un reemplazo. Lo cargado no se borra, así que queda registrado qué pasó.",
  ],
  [
    "¿Sirve para el formato de mi torneo?",
    "Todos contra todos, eliminación, copas de oro y plata y playoffs con reacomodo. Si tu formato tiene algo distinto, contanos.",
  ],
  [
    "¿Otras ligas pueden ver mis datos?",
    "No. Cada organización tiene su propio espacio y sus datos no se mezclan con los de otras.",
  ],
  [
    "¿Cuánto cuesta?",
    "Hoy hay un plan gratis. Lo demás se arma según tu liga: escribinos y te contamos.",
  ],
] as const

function Preguntas() {
  return (
    <section
      id="preguntas"
      aria-labelledby="t-preguntas"
      className="overflow-hidden rounded-lg"
    >
      <div className="flex min-h-[22svh] items-end bg-primary px-5 py-8 text-primary-foreground lg:min-h-[40svh]">
        <h2
          id="t-preguntas"
          className="type-display text-[clamp(3.5rem,7vw,7rem)]"
        >
          Preguntas
        </h2>
      </div>
      <dl>
        {preguntas.map(([q, a]) => (
          <div
            key={q}
            className="grid gap-2.5 px-5 py-8 odd:bg-card even:bg-muted md:py-14 lg:grid-cols-[5fr_1fr_6fr]"
          >
            <dt className="text-2xl leading-tight font-extrabold md:text-[1.75rem]">
              {q}
            </dt>
            <dd className="max-w-[54ch] lg:col-start-3">{a}</dd>
          </div>
        ))}
      </dl>
    </section>
  )
}

// ---- La acción ---------------------------------------------------------------------------------

function Accion() {
  return (
    <section
      aria-labelledby="t-accion"
      className="grid grid-cols-2 gap-2 md:-mx-3 md:grid-cols-[2fr_8fr_2fr]"
    >
      <img
        src="/assets/landing/aro-plaza.webp"
        alt="Tablero oxidado de una cancha de plaza contra el cielo."
        loading="lazy"
        className="h-30 w-full rounded-lg object-cover md:h-90 md:rounded-l-none"
      />
      <div className="col-span-2 row-start-1 flex flex-col justify-center gap-3.5 rounded-lg bg-flare p-7 text-ink md:col-span-1 md:row-start-auto md:h-90 md:p-10">
        <h2
          id="t-accion"
          className="text-3xl leading-none font-extrabold md:text-[2.5rem]"
          style={{ fontStretch: "72%" }}
        >
          Contanos de tu liga.
        </h2>
        <p className="max-w-[52ch]">
          Escribinos por WhatsApp: cuántos equipos y categorías tienen y cómo
          cargan hoy. Te mostramos Basyss con un torneo como el tuyo.
        </p>
        <Contanos className="self-start bg-ink text-ink-foreground hover:bg-ink/90">
          Escribir por WhatsApp
        </Contanos>
      </div>
      <div className="h-30 rounded-lg bg-ink md:h-90 md:rounded-r-none dark:bg-card" />
    </section>
  )
}

// ---- Pie: el nombre construido en bloques -----------------------------------------------------

const bloques = [
  ["B", "h-full bg-foreground"],
  ["a", "h-[78%] bg-primary"],
  ["s", "h-[90%] bg-flare"],
  ["y", "h-[66%] bg-foreground"],
  ["s", "h-[84%] bg-[color-mix(in_oklch,var(--primary)_75%,black)]"],
  ["s", "h-[72%] bg-primary"],
] as const

const creditos = [
  ["Selección argentina de básquet, 1976", "dominio público"],
  ["Ferro Carril Oeste, 1985", "dominio público"],
  ["Plaza Hungría, Saavedra · Fernando Martello", "CC BY-SA 4.0"],
  ["Pre-Federal 2022, Club Pedro Echagüe · Dubstar", "CC BY-SA 4.0"],
  ["Aro en un gimnasio · J.smith", "CC BY-SA 4.0"],
  ["Cancha de plaza · Tdorante10", "CC BY-SA 4.0"],
] as const

function Pie() {
  return (
    <footer className="mx-auto max-w-[1760px] px-5 pt-24 pb-6 sm:px-8">
      <div
        aria-hidden
        className="flex h-[22svh] min-h-36 items-end gap-1 md:h-[34svh] md:min-h-56"
      >
        {bloques.map(([letra, clase], i) => (
          <span
            key={i}
            className={cn(
              "grid flex-1 place-items-end justify-center overflow-hidden rounded-t-lg pb-1.5 text-[17vw] leading-[0.78] font-black text-background md:text-[clamp(5rem,11vw,12rem)]",
              clase,
            )}
            style={{ fontStretch: "66%" }}
          >
            {letra}
          </span>
        ))}
      </div>
      <div className="mt-14 grid grid-cols-2 gap-6 text-sm md:grid-cols-[1fr_1fr_1fr_2fr_2fr]">
        <ul className="grid content-start gap-2">
          <li className="font-bold">Basyss</li>
          {secciones.map(([h, t]) => (
            <li key={h}>
              <a href={h} className="hover:underline">
                {t}
              </a>
            </li>
          ))}
        </ul>
        <ul className="grid content-start gap-2">
          <li className="font-bold">Tu cuenta</li>
          <li>
            <Link to="/login" className="hover:underline">
              Ingresar
            </Link>
          </li>
        </ul>
        <div>
          <b className="block">WhatsApp</b>
          <a
            href={whatsapp()}
            target="_blank"
            rel="noopener"
            className="hover:underline"
          >
            +54 9 3533 44-3911
          </a>
        </div>
        <div className="col-span-2 md:col-span-1">
          <b className="block">Un producto de Phyros</b>
          Villa María, Córdoba ·{" "}
          <a href="https://phyros.net" className="underline">
            phyros.net
          </a>
        </div>
        <p className="col-span-2 text-xs text-muted-foreground md:col-span-1">
          Datos de ejemplo: la Liga del Centro y sus equipos son ficticios.
        </p>
      </div>
      <p className="mt-10 max-w-[75ch] text-xs text-muted-foreground">
        Fotos vía Wikimedia Commons:{" "}
        {creditos.map(([q, l]) => `${q} (${l})`).join(" · ")}.
      </p>
    </footer>
  )
}

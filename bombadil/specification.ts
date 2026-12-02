// Especificación de Bombadil para Basyss (ADR 0011). Corre de noche contra el docker compose del CI, nunca contra
// producción: hace clics y carga datos al azar.
//
// Empieza con las propiedades y acciones de base (sin excepciones, sin errores en consola, sin 4xx/5xx) más el
// ingreso: el token va en localStorage, así que --cookie no alcanza. Al final, las propiedades de la mesa en vivo
// (etapa 7).

import { always } from "@antithesishq/bombadil"
import {
  actions,
  extract,
  registerCustomAction,
} from "@antithesishq/bombadil/browser"

export * from "@antithesishq/bombadil/browser/defaults"

const loggedIn = extract(
  (state) => state.window.localStorage.getItem("access_token") !== null,
)

const login = registerCustomAction(
  "login",
  async (_document, window, username: string, password: string) => {
    const body = new URLSearchParams({ username, password })
    const response = await window.fetch("/api/v1/login/access-token", {
      method: "POST",
      body,
    })
    if (!response.ok) {
      throw new Error(`No se pudo ingresar: ${response.status}`)
    }
    const { access_token } = await response.json()
    window.localStorage.setItem("access_token", access_token)
    window.location.assign("/")
  },
)

export const ingresar = actions(() =>
  loggedIn.current ? [] : [login("admin@example.com", "changethis")],
)

// --- La mesa en vivo (etapa 7, Q4 del ADR 0011) ------------------------------------------
// Solo miran la pantalla /mesa: en el resto de la app no hay marcador ni reloj.

const mesa = extract((state) => {
  if (!state.window.location.pathname.startsWith("/mesa/")) return null
  const doc = state.document
  const clock = doc.querySelector('[role="timer"]')?.textContent ?? null
  const score = Array.from(
    doc.querySelectorAll('section[aria-label="Marcador"] span'),
  ).map((span) => span.textContent ?? "")
  const teams = Array.from(doc.querySelectorAll("section")).filter((s) =>
    s.querySelector("h2")?.nextElementSibling?.textContent?.includes("Faltas"),
  )
  const onCourt = teams
    .map((team) => team.querySelector("ul"))
    .filter((list): list is HTMLUListElement => list !== null)
    .map((list) => list.querySelectorAll(":scope > li").length)
  return { clock, score, onCourt }
})

// El reloj de juego nunca queda negativo.
export const relojNoNegativo = always(() => {
  const clock = mesa.current?.clock
  return clock == null || /^\d+:\d{2}$/.test(clock.trim())
})

// Con los titulares cargados, siempre hay cinco en cancha por equipo.
export const cincoEnCancha = always(() =>
  (mesa.current?.onCourt ?? []).every((count) => count === 5),
)

// El marcador muestra números enteros no negativos (la suma de las jugadas que hace el
// servidor; un número raro es un estado que no cierra).
export const marcadorValido = always(() =>
  (mesa.current?.score ?? []).every((text) => !/-\d/.test(text)),
)

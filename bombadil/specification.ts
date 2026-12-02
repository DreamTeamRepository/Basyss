// Especificación de Bombadil para Basyss (ADR 0011). Corre de noche contra el docker compose del CI, nunca contra
// producción: hace clics y carga datos al azar.
//
// Empieza con las propiedades y acciones de base (sin excepciones, sin errores en consola, sin 4xx/5xx) más el
// ingreso: el token va en localStorage, así que --cookie no alcanza. Las propiedades del dominio (la mesa en vivo)
// se suman en la etapa 7.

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

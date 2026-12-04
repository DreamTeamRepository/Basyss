import { expect, type Page, test } from "@playwright/test"
import { createGame } from "./utils/mesa.ts"

test.use({ viewport: { width: 1024, height: 768 } })

async function starters(page: Page, short: string, team: string) {
  const region = page.getByRole("region", { name: team })
  for (let n = 1; n <= 5; n++) {
    await region.getByRole("button", { name: `${n} ${short}${n}` }).click()
  }
  await region.getByRole("button", { name: "Cargar titulares" }).click()
  await expect(
    region.getByRole("button", { name: `2 ✓ 1 ${short}1` }),
  ).toBeVisible()
}

async function open(
  page: Page,
  slug: string,
  tournamentId: string,
  gameId: string,
) {
  await page.goto(`/mesa/${slug}/${tournamentId}/${gameId}`)
  await expect(page.getByRole("region", { name: "Marcador" })).toBeVisible()
}

test("Wifi cortado a la mitad: el partido termina completo y sin jugadas duplicadas (E8.6)", async ({
  page,
  context,
  request,
}) => {
  const { slug, tournamentId, game, t, send } = await createGame(request)
  const home = game.home.label === "Locales" ? "LOC" : "VIS"
  const away = home === "LOC" ? "VIS" : "LOC"
  await open(page, slug, tournamentId, game.id)
  await page.getByRole("button", { name: "Tomar la carga" }).click()
  await starters(page, home, game.home.label)
  await starters(
    page,
    away,
    game.home.label === "Locales" ? "Visita" : "Locales",
  )
  await page.getByRole("button", { name: "Empezar período" }).click()
  await page.getByRole("button", { name: "Arrancar" }).click()
  const sync = page.getByRole("status", { name: "Sincronización" })
  const linked = page.getByRole("region", { name: "Jugada vinculada" })

  // Con red: un doble.
  await page.getByRole("button", { name: `2 ✓ 1 ${home}1` }).click()
  await linked.getByRole("button", { name: "Sin asistencia" }).click()
  await expect(sync).toContainText("todo sincronizado")

  // Se corta el wifi: la mesa sigue cargando, con su reloj.
  await context.setOffline(true)
  const clockBefore = await page.getByRole("timer").textContent()
  await page.getByRole("button", { name: `3 ✓ 2 ${home}2` }).click()
  await linked.getByRole("button", { name: "Sin asistencia" }).click()
  await page.getByRole("button", { name: `2 ✓ 1 ${away}1` }).click()
  await linked.getByRole("button", { name: "Sin asistencia" }).click()
  await page.getByRole("button", { name: `Pérdida 3 ${home}3` }).click()
  await expect(sync).toContainText("Sin conexión")
  await expect(sync).toContainText("3 jugadas sin sincronizar")
  await expect(page.getByRole("region", { name: "Marcador" })).toContainText(
    "5",
  )
  await expect
    .poll(() => page.getByRole("timer").textContent(), { timeout: 5000 })
    .not.toBe(clockBefore)

  // Vuelve el wifi: se manda todo, una sola vez.
  await context.setOffline(false)
  await expect(sync).toContainText("todo sincronizado", { timeout: 15000 })
  const plays = await send(`${t}/games/${game.id}/plays`, undefined, "get")
  const ids = plays.data.map((p: { id: string }) => p.id)
  expect(new Set(ids).size).toBe(ids.length)
  expect(
    plays.data.filter((p: { kind: string }) => p.kind === "shot"),
  ).toHaveLength(3)
  expect([plays.home_score, plays.away_score]).toEqual([5, 2])
})

test("Cerrar la mesa con jugadas pendientes y abrirla: siguen ahí (E8.2)", async ({
  page,
  request,
}) => {
  const { slug, tournamentId, game, t, send } = await createGame(request)
  const home = game.home.label === "Locales" ? "LOC" : "VIS"
  await open(page, slug, tournamentId, game.id)
  await page.getByRole("button", { name: "Tomar la carga" }).click()
  await starters(page, home, game.home.label)
  // El servidor no recibe lotes (como sin red).
  await page.route("**/plays/batch", (route) => route.abort())
  await page.getByRole("button", { name: `Pérdida 1 ${home}1` }).click()
  await page.getByRole("button", { name: `Pérdida 2 ${home}2` }).click()
  const sync = page.getByRole("status", { name: "Sincronización" })
  await expect(sync).toContainText("2 jugadas sin sincronizar")

  // Se cierra y se vuelve a abrir: la cola está en el dispositivo.
  await page.close()
  const again = await page.context().newPage()
  await again.route("**/plays/batch", (route) => route.abort())
  await open(again, slug, tournamentId, game.id)
  const syncAgain = again.getByRole("status", { name: "Sincronización" })
  await expect(syncAgain).toContainText("2 jugadas sin sincronizar")
  await again.unroute("**/plays/batch")
  await expect(syncAgain).toContainText("todo sincronizado", { timeout: 15000 })
  const plays = await send(`${t}/games/${game.id}/plays`, undefined, "get")
  expect(
    plays.data.filter((p: { kind: string }) => p.kind === "turnover"),
  ).toHaveLength(2)
})

test("Salir de la mesa: con jugadas sin subir pregunta antes; sin pendientes vuelve al fixture", async ({
  page,
  request,
}) => {
  const { slug, tournamentId, game } = await createGame(request)
  const home = game.home.label === "Locales" ? "LOC" : "VIS"
  await open(page, slug, tournamentId, game.id)
  await page.getByRole("button", { name: "Tomar la carga" }).click()
  await starters(page, home, game.home.label)
  await page.route("**/plays/batch", (route) => route.abort())
  await page.getByRole("button", { name: `Pérdida 1 ${home}1` }).click()
  const sync = page.getByRole("status", { name: "Sincronización" })
  await expect(sync).toContainText("1 jugadas sin sincronizar")

  await page.getByRole("link", { name: "Salir", exact: true }).click()
  const dialog = page.getByRole("dialog", { name: "Queda 1 jugada sin subir" })
  await expect(dialog).toBeVisible()
  await dialog.getByRole("button", { name: "Quedarme en la mesa" }).click()
  await expect(dialog).toBeHidden()
  await expect(page).toHaveURL(new RegExp(`/mesa/${slug}/`))

  await page.unroute("**/plays/batch")
  await expect(sync).toContainText("todo sincronizado", { timeout: 15000 })
  await page.getByRole("link", { name: "Salir", exact: true }).click()
  await expect(page).toHaveURL(
    new RegExp(`/${slug}/admin/torneos/${tournamentId}/fixture`),
  )
})

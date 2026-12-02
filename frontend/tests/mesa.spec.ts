import { expect, test } from "@playwright/test"
import { createGame } from "./utils/mesa.ts"

// La mesa es para tablet.
test.use({ viewport: { width: 1024, height: 768 } })

test("Cargar un cuarto en la mesa: titulares, tiros, rebote, falta y libres, cambio y anulación", async ({
  page,
  request,
}) => {
  const { slug, tournamentId, game, t, send } = await createGame(request)
  await page.goto(`/mesa/${slug}/${tournamentId}/${game.id}`)
  await page.getByRole("button", { name: "Tomar la carga" }).click()
  await expect(page.getByRole("button", { name: "Arrancar" })).toBeVisible()

  // El local juega de local: sus jugadores son LOC o VIS según el sorteo del fixture.
  const homeShort = game.home.label === "Locales" ? "LOC" : "VIS"
  const awayShort = homeShort === "LOC" ? "VIS" : "LOC"
  for (const short of [homeShort, awayShort]) {
    const team = page.getByRole("region", {
      name: short === "LOC" ? "Locales" : "Visita",
    })
    for (let n = 1; n <= 5; n++) {
      await team.getByRole("button", { name: `${n} ${short}${n}` }).click()
    }
    await team.getByRole("button", { name: "Cargar titulares" }).click()
    await expect(
      team.getByRole("button", { name: `2 ✓ 1 ${short}1` }),
    ).toBeVisible()
  }
  await page.getByRole("button", { name: "Empezar período" }).click()
  await page.getByRole("button", { name: "Arrancar" }).click()
  await expect(page.getByRole("button", { name: "Frenar" })).toBeVisible()

  // Doble del 1 local con asistencia del 2.
  await page.getByRole("button", { name: `2 ✓ 1 ${homeShort}1` }).click()
  const linked = page.getByRole("region", { name: "Jugada vinculada" })
  await linked.getByRole("button", { name: `2 ${homeShort}2` }).click()
  await expect(linked).toBeHidden()
  // Triple errado del visitante, rebote defensivo del 3 local.
  await page.getByRole("button", { name: `3 ✗ 1 ${awayShort}1` }).click()
  await linked.getByRole("button", { name: `3 ${homeShort}3` }).click()
  await expect(linked).toBeHidden()
  // Falta del 2 visitante y un libre convertido del 1 local.
  await page.getByRole("button", { name: `Falta 2 ${awayShort}2` }).click()
  await page.getByRole("button", { name: `TL ✓ 1 ${homeShort}1` }).click()
  // Cambio: sale el 5 local, entra el 6.
  await page.getByRole("button", { name: `Cambio 5 ${homeShort}5` }).click()
  await linked.getByRole("button", { name: `6 ${homeShort}6` }).click()
  await expect(
    page.getByRole("button", { name: `2 ✓ 6 ${homeShort}6` }),
  ).toBeVisible()
  // Un doble mal cargado del visitante, que se anula.
  await page.getByRole("button", { name: `2 ✓ 3 ${awayShort}3` }).click()
  await linked.getByRole("button", { name: "Sin asistencia" }).click()
  await page
    .getByRole("region", { name: "Últimas jugadas" })
    .getByRole("button", { name: "Anular" })
    .first()
    .click()

  await page.getByRole("button", { name: "Frenar" }).click()
  await page.getByRole("button", { name: "Terminar período" }).click()

  // El servidor tiene el cuarto: 3 a 0 y las estadísticas que salen de las jugadas.
  await expect(async () => {
    const plays = await send(`${t}/games/${game.id}/plays`, undefined, "get")
    expect([plays.home_score, plays.away_score]).toEqual([3, 0])
  }).toPass()
  const stats = await send(`${t}/games/${game.id}/play-stats`, undefined, "get")
  expect(stats.home.points).toBe(3)
  await expect(page.getByRole("region", { name: "Marcador" })).toContainText(
    "3",
  )
})

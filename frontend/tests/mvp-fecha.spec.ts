import { readFile, writeFile } from "node:fs/promises"
import path from "node:path"
import { expect, test } from "@playwright/test"
import { firstSuperuser, firstSuperuserPassword } from "./config.ts"

const apiUrl = `${process.env.VITE_API_URL}/api/v1`
const evidenceDir = process.env.EVIDENCE_DIR

test.use({ storageState: { cookies: [], origins: [] } })
// Arma su liga por la API: cuatro equipos, la primera fecha con planilla.
test.setTimeout(120_000)

test("MVP y equipo ideal de la fecha en el torneo y en el jugador (E12.3)", async ({
  page,
  request,
}) => {
  const login = await request.post(`${apiUrl}/login/access-token`, {
    form: { username: firstSuperuser, password: firstSuperuserPassword },
  })
  const headers = {
    Authorization: `Bearer ${(await login.json()).access_token}`,
  }
  const send = async (path: string, data?: unknown, method = "post") => {
    const r = await request.fetch(`${apiUrl}${path}`, { method, headers, data })
    expect(r.ok(), await r.text()).toBeTruthy()
    return r.json()
  }
  const slug = `mvp-fecha-${Math.random().toString(36).substring(2, 10)}`
  await send("/organizations/", { name: "Liga del MVP", slug })
  const season = await send(`/orgs/${slug}/seasons`, { name: "2027" })
  const category = await send(`/orgs/${slug}/categories`, {
    name: "Primera",
    gender: "male",
  })
  const tournament = await send(`/orgs/${slug}/tournaments`, {
    name: "Apertura 2027",
    season_id: season.id,
    category_id: category.id,
  })
  const t = `/orgs/${slug}/tournaments/${tournament.id}`
  const teams: [string, string][] = [
    ["Maxikiosco Tato", "MKT"],
    ["Tiro y Gimnasia", "TyG"],
    ["Balcap", "BAL"],
    ["Sportivo Norte", "SPN"],
  ]
  const teamIds: string[] = []
  for (const [name, short] of teams) {
    teamIds.push(
      (await send(`/orgs/${slug}/teams`, { name, short_name: short })).id,
    )
  }
  const regs = (await send(`${t}/registrations`, { team_ids: teamIds }))
    .data as { id: string; team: { id: string; short_name: string } }[]
  // Cinco jugadores por equipo: el primero, "Nombre Apellido" con su sigla.
  const roster: Record<string, string[]> = {}
  const names: Record<string, string> = {}
  let jersey = 0
  for (const reg of regs) {
    roster[reg.id] = []
    for (let n = 1; n <= 5; n++) {
      jersey++
      const entry = await send(
        `${t}/registrations/${reg.id}/roster/new-player`,
        {
          first_name: `Jugador${n}`,
          last_name: reg.team.short_name,
          birth_date: "1995-01-01",
          document_type: "dni",
          document_number: String(
            Math.floor(10_000_000 + Math.random() * 89_999_999),
          ),
          jersey_number: jersey,
        },
      )
      roster[reg.id].push(entry.id)
      names[entry.id] = `Jugador${n} ${reg.team.short_name}`
    }
  }
  const stage = await send(`${t}/stages`, { name: "Fase regular" })
  const group = await send(`${t}/stages/${stage.id}/groups`, {
    name: "Fase regular",
    format: "round_robin",
    slots: { registration_ids: regs.map((r) => r.id) },
  })
  const fixture = await send(`${t}/groups/${group.id}/fixture/round-robin`)
  const [fecha1] = fixture.rounds as {
    name: string
    games: {
      id: string
      home: { registration_id: string }
      away: { registration_id: string }
    }[]
  }[]
  expect(fecha1.games).toHaveLength(2)

  // Los puntos del primero de cada equipo: el local del primer partido, MVP.
  const points = [
    [30, 12],
    [20, 8],
  ]
  const ranking: string[] = []
  for (const [index, game] of fecha1.games.entries()) {
    const g = `${t}/games/${game.id}`
    const sides = [game.home.registration_id, game.away.registration_id]
    for (const reg of sides) {
      await send(
        `${g}/lineups/${reg}`,
        {
          players: roster[reg].map((id) => ({
            roster_entry_id: id,
            starter: true,
          })),
        },
        "put",
      )
    }
    await send(`${g}/status`, { status: "live" })
    await send(`${g}/result`, { home_score: 70, away_score: 60 }, "put")
    await send(`${g}/status`, { status: "final" })
    for (const [side, reg] of sides.entries()) {
      // El primero con sus puntos y el segundo con 2 menos (dobles y un libre).
      const lines = [points[index][side], points[index][side] - 2].map(
        (own, n) => ({
          roster_entry_id: roster[reg][n],
          two_made: Math.floor(own / 2),
          two_attempted: Math.floor(own / 2),
          free_made: own % 2,
          free_attempted: own % 2,
        }),
      )
      await send(`${g}/box-score/${reg}`, { lines }, "put")
    }
  }
  const home1 = fecha1.games[0].home.registration_id
  const mvp = names[roster[home1][0]]
  ranking.push(mvp, names[roster[home1][1]])

  await page.goto(`/${slug}/torneos/${tournament.id}`)
  const premios = page.getByRole("region", {
    name: `Premios de ${fecha1.name}`,
  })
  await expect(premios).toBeVisible()
  await expect(
    premios.getByRole("heading", { name: "Equipo ideal de la fecha" }),
  ).toBeVisible()
  const ideal = premios
    .getByRole("list", { name: "Equipo ideal de la fecha" })
    .getByRole("listitem")
  await expect(ideal).toHaveCount(5)
  // El primero es el MVP de la fecha (30 de valoración), y el segundo, su compañero.
  await expect(ideal.nth(0)).toContainText(mvp)
  await expect(ideal.nth(0)).toContainText("MVP de la fecha")
  await expect(ideal.nth(0)).toContainText("30")
  await expect(ideal.nth(1)).toContainText(ranking[1])
  await expect(ideal.nth(1)).not.toContainText("MVP de la fecha")
  // La segunda fecha todavía no se jugó: no tiene premios.
  await expect(page.getByRole("region", { name: /^Premios de / })).toHaveCount(
    1,
  )
  if (evidenceDir) {
    await premios.scrollIntoViewIfNeeded()
    await page.screenshot({
      path: path.join(evidenceDir, "torneo-equipo-ideal.png"),
      fullPage: true,
    })
    await page.setViewportSize({ width: 390, height: 844 })
    await premios.screenshot({
      path: path.join(evidenceDir, "torneo-equipo-ideal-celular.png"),
    })
    await page.setViewportSize({ width: 1280, height: 720 })
  }

  // Del equipo ideal al jugador: sus premios en las tarjetas de logros.
  await ideal.nth(0).getByRole("link", { name: mvp }).click()
  await expect(page.getByRole("heading", { level: 1 })).toHaveText(mvp)
  const cards = page.getByRole("region", { name: "Logros" })
  await expect(cards).toContainText("MVP del partido")
  await expect(cards).toContainText("MVP de la fecha")
  await expect(cards).toContainText("Equipo ideal de la fecha")
  await expect(cards).toContainText("30 de valoración")
  if (evidenceDir)
    await page.screenshot({
      path: path.join(evidenceDir, "jugador-premios.png"),
      fullPage: true,
    })

  // La placa del premio (la de E12.4): la valoración como protagonista.
  await cards
    .getByRole("button", {
      name: `Compartir placa: MVP de la fecha: ${mvp}`,
      exact: true,
    })
    .click()
  const dialog = page.getByRole("dialog", { name: `Placa del logro de ${mvp}` })
  await expect(dialog).toBeVisible()
  for (const [format, height] of [
    ["Historia", 1920],
    ["Post", 1350],
  ] as const) {
    await dialog.getByRole("radio", { name: new RegExp(format) }).check()
    await expect(
      dialog.getByRole("img", {
        name: new RegExp(`formato ${format.toLowerCase()}`),
      }),
    ).toBeVisible({ timeout: 20_000 })
    const download = page.waitForEvent("download")
    await dialog.getByRole("button", { name: "Descargar placa" }).click()
    const body = await readFile(await (await download).path())
    // El ancho y el alto, de la cabecera IHDR del PNG.
    expect(body.subarray(12, 16).toString("ascii")).toBe("IHDR")
    expect([body.readUInt32BE(16), body.readUInt32BE(20)]).toEqual([
      1080,
      height,
    ])
    if (evidenceDir)
      await writeFile(
        path.join(evidenceDir, `placa-mvp-fecha-${format.toLowerCase()}.png`),
        body,
      )
  }
  await page.keyboard.press("Escape")
  await expect(dialog).toBeHidden()

  // En el partido: una línea por premio.
  await cards.getByRole("link", { name: /MVP de la fecha/ }).click()
  await expect(page).toHaveURL(new RegExp(`/partidos/${fecha1.games[0].id}$`))
  const logros = page.getByRole("region", { name: "Logros del partido" })
  await expect(logros.getByText(`MVP del partido: ${mvp}`)).toBeVisible()
  await expect(logros.getByText(`MVP de la fecha: ${mvp}`)).toBeVisible()
  if (evidenceDir)
    await page.screenshot({
      path: path.join(evidenceDir, "partido-premios.png"),
      fullPage: true,
    })
})

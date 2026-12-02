import { type APIRequestContext, expect, test } from "@playwright/test"
import { firstSuperuser, firstSuperuserPassword } from "./config.ts"
import { waitForEmailHtml } from "./utils/mailpit"
import { randomEmail, randomPassword } from "./utils/random"

const apiUrl = `${process.env.VITE_API_URL}/api/v1`

/**
 * Una organización nueva con un torneo y un usuario delegado (invitado y aceptado),
 * creados por la API.
 */
async function createOrganization(request: APIRequestContext) {
  const login = await request.post(`${apiUrl}/login/access-token`, {
    form: { username: firstSuperuser, password: firstSuperuserPassword },
  })
  expect(login.ok()).toBeTruthy()
  const { access_token } = await login.json()
  const headers = { Authorization: `Bearer ${access_token}` }
  const slug = `equipos-${Math.random().toString(36).substring(2, 10)}`
  const created = await request.post(`${apiUrl}/organizations/`, {
    headers,
    data: { name: "Liga de prueba de equipos", slug },
  })
  expect(created.ok()).toBeTruthy()

  const season = await request.post(`${apiUrl}/orgs/${slug}/seasons`, {
    headers,
    data: { name: "2026" },
  })
  const category = await request.post(`${apiUrl}/orgs/${slug}/categories`, {
    headers,
    data: { name: "Primera masculino", gender: "male" },
  })
  const tournament = await request.post(`${apiUrl}/orgs/${slug}/tournaments`, {
    headers,
    data: {
      name: "Apertura 2026",
      season_id: (await season.json()).id,
      category_id: (await category.json()).id,
    },
  })
  expect(tournament.ok()).toBeTruthy()

  // El delegado: se lo invita con ese rol y acepta desde el link del email.
  const delegateEmail = randomEmail()
  const invitation = await request.post(`${apiUrl}/orgs/${slug}/invitations`, {
    headers,
    data: { email: delegateEmail, role: "delegate" },
  })
  expect(invitation.ok()).toBeTruthy()
  const emailHtml = await waitForEmailHtml({
    request,
    query: `to:${delegateEmail}`,
  })
  const token = emailHtml.match(/invitacion\?token=([^"&]+)/)?.[1]
  expect(token).toBeDefined()
  const accepted = await request.post(`${apiUrl}/invitations/${token}/accept`, {
    data: { full_name: "Lucía Delegada", password: randomPassword() },
  })
  expect(accepted.ok()).toBeTruthy()

  return { slug, tournamentId: (await tournament.json()).id as string }
}

test("Crear equipos, asignar un delegado, inscribirlos en un torneo y dar uno de baja", async ({
  page,
  request,
}) => {
  const { slug, tournamentId } = await createOrganization(request)

  await page.goto(`/${slug}/admin`)
  await page.getByRole("link", { name: "Equipos" }).click()
  await expect(page.getByRole("heading", { name: "Equipos" })).toBeVisible()
  await expect(page.getByText("Todavía no hay equipos")).toBeVisible()

  // Alta, con las validaciones del formulario.
  const dialog = page.getByRole("dialog")
  await page.getByRole("button", { name: "Nuevo equipo" }).click()
  await dialog.getByRole("button", { name: "Cargar" }).click()
  await expect(dialog.getByText("Escribí el nombre del equipo")).toBeVisible()
  await expect(
    dialog.getByText("Escribí la sigla, por ejemplo MKT"),
  ).toBeVisible()

  for (const [name, shortName] of [
    ["Maxikiosco Tato", "MKT"],
    ["Tiro y Gimnasia", "TyG"],
    ["Balcap", "BAL"],
  ]) {
    if (!(await dialog.isVisible())) {
      await page.getByRole("button", { name: "Nuevo equipo" }).click()
    }
    await dialog.getByLabel("Nombre").fill(name)
    await dialog.getByLabel("Sigla").fill(shortName)
    await dialog.getByRole("button", { name: "Cargar" }).click()
    await expect(page.getByText(`Cargaste el equipo ${name}`)).toBeVisible()
    await expect(dialog).not.toBeVisible()
  }
  await expect(page.getByText("3 equipos", { exact: true })).toBeVisible()

  // La sigla no se repite en la organización.
  await page.getByRole("button", { name: "Nuevo equipo" }).click()
  await dialog.getByLabel("Nombre").fill("Otro")
  await dialog.getByLabel("Sigla").fill("mkt")
  await dialog.getByRole("button", { name: "Cargar" }).click()
  await expect(
    dialog.getByText("Ya hay un equipo con esa sigla en la organización"),
  ).toBeVisible()
  await dialog.getByRole("button", { name: "Cancelar" }).click()
  await expect(dialog).not.toBeVisible()

  // Edición
  const tato = page.getByRole("row").filter({ hasText: "Maxikiosco Tato" })
  await tato
    .getByRole("button", { name: "Editar el equipo Maxikiosco Tato" })
    .click()
  await expect(dialog.getByLabel("Sigla")).toHaveValue("MKT")
  await dialog.getByLabel("Sigla").fill("TATO")
  await dialog.getByRole("button", { name: "Guardar" }).click()
  await expect(
    page.getByText("Guardaste los cambios de Maxikiosco Tato"),
  ).toBeVisible()
  await expect(tato).toContainText("TATO")
  await expect(tato).toContainText("Sin delegados")

  // Delegado
  await tato
    .getByRole("button", { name: "Delegados de Maxikiosco Tato" })
    .click()
  await expect(dialog.getByText("Todavía no tiene delegados.")).toBeVisible()
  await dialog.getByLabel("Asignar un delegado").click()
  await page.getByRole("option", { name: /Lucía Delegada/ }).click()
  await dialog.getByRole("button", { name: "Asignar" }).click()
  await expect(
    page.getByText(
      "Asignaste a Lucía Delegada como delegado de Maxikiosco Tato",
    ),
  ).toBeVisible()
  await expect(
    dialog.getByRole("button", { name: "Quitar a Lucía Delegada" }),
  ).toBeVisible()
  await expect(
    dialog.getByText("Todos los delegados de la organización ya delegan"),
  ).toBeVisible()
  await dialog.getByRole("button", { name: "Listo" }).click()
  await expect(tato).toContainText("Lucía Delegada")

  // Inscripción en el torneo
  await page.goto(`/${slug}/admin/torneos/${tournamentId}/equipos`)
  await expect(
    page.getByRole("heading", { name: "Equipos inscriptos" }),
  ).toBeVisible()
  await expect(
    page.getByText("Todavía no hay equipos inscriptos"),
  ).toBeVisible()

  await page.getByRole("button", { name: "Inscribir equipos" }).click()
  await dialog.getByRole("button", { name: "Inscribir" }).click()
  await expect(dialog.getByText("Elegí al menos un equipo")).toBeVisible()
  await dialog.getByRole("button", { name: "Todos" }).click()
  await dialog.getByRole("button", { name: "Inscribir 3 equipos" }).click()
  await expect(
    page.getByText("Inscribiste 3 equipos en Apertura 2026"),
  ).toBeVisible()
  await expect(dialog).not.toBeVisible()
  await expect(page.getByText("3 equipos", { exact: true })).toBeVisible()

  // Ya no quedan equipos para inscribir.
  await page.getByRole("button", { name: "Inscribir equipos" }).click()
  await expect(
    dialog.getByText(
      "Todos los equipos de la organización ya están inscriptos.",
    ),
  ).toBeVisible()
  await dialog.getByRole("button", { name: "Listo" }).click()

  // Baja
  const balcap = page.getByRole("row").filter({ hasText: "Balcap" })
  await balcap.getByRole("button", { name: "Dar de baja a Balcap" }).click()
  await dialog.getByRole("button", { name: "Dar de baja" }).click()
  await expect(
    page.getByText("Diste de baja a Balcap de Apertura 2026"),
  ).toBeVisible()
  await expect(page.getByRole("row").filter({ hasText: "Balcap" })).toHaveCount(
    0,
  )
  await expect(page.getByText("2 equipos", { exact: true })).toBeVisible()

  // Un equipo inscripto no se puede borrar; uno sin inscripciones, sí.
  await page.goto(`/${slug}/admin/equipos`)
  await expect(page.getByRole("heading", { name: "Equipos" })).toBeVisible()
  await tato
    .getByRole("button", { name: "Borrar el equipo Maxikiosco Tato" })
    .click()
  await dialog.getByRole("button", { name: "Borrar" }).click()
  await expect(dialog.getByText(/está inscripto en 1 torneo/)).toBeVisible()
  await dialog.getByRole("button", { name: "Cancelar" }).click()

  await page
    .getByRole("row")
    .filter({ hasText: "Balcap" })
    .getByRole("button", { name: "Borrar el equipo Balcap" })
    .click()
  await dialog.getByRole("button", { name: "Borrar" }).click()
  await expect(page.getByText("Borraste el equipo Balcap")).toBeVisible()
  await expect(page.getByText("2 equipos", { exact: true })).toBeVisible()
})

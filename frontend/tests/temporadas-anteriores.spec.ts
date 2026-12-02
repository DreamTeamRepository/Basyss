import { expect, test } from "@playwright/test"
import { firstSuperuser, firstSuperuserPassword } from "./config.ts"

const apiUrl = `${process.env.VITE_API_URL}/api/v1`

test.use({ storageState: { cookies: [], origins: [] } })

test("Desde el inicio se llega a un torneo de una temporada anterior (E10.4)", async ({
  page,
  request,
}) => {
  const login = await request.post(`${apiUrl}/login/access-token`, {
    form: { username: firstSuperuser, password: firstSuperuserPassword },
  })
  const headers = {
    Authorization: `Bearer ${(await login.json()).access_token}`,
  }
  const send = async (path: string, data: unknown) => {
    const r = await request.post(`${apiUrl}${path}`, { headers, data })
    expect(r.ok(), await r.text()).toBeTruthy()
    return r.json()
  }
  const slug = `temporadas-${Math.random().toString(36).substring(2, 10)}`
  await send("/organizations/", { name: "Liga con historia", slug })
  const category = await send(`/orgs/${slug}/categories`, {
    name: "Primera",
    gender: "male",
  })
  for (const [year, name] of [
    ["2025", "Clausura 2025"],
    ["2026", "Apertura 2026"],
  ]) {
    const season = await send(`/orgs/${slug}/seasons`, {
      name: year,
      starts_on: `${year}-03-01`,
    })
    await send(`/orgs/${slug}/tournaments`, {
      name,
      season_id: season.id,
      category_id: category.id,
    })
  }

  await page.goto(`/${slug}`)
  await expect(
    page.getByRole("list", { name: "Torneos", exact: true }),
  ).toContainText("Apertura 2026")
  const previous = page.getByRole("region", { name: "Temporadas anteriores" })
  await expect(previous).toContainText("2025")
  await previous.getByRole("link", { name: /Clausura 2025/ }).click()
  await expect(
    page.getByRole("heading", { name: "Clausura 2025", level: 1 }),
  ).toBeVisible()
})

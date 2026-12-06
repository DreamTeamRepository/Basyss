import { expect, test } from "@playwright/test"

test("El administrador de la plataforma define las funciones de un plan", async ({
  page,
}) => {
  const code = `plan-${Math.random().toString(36).substring(2, 8)}`
  await page.goto("/plataforma/planes")
  await expect(page.getByRole("heading", { name: "Planes" })).toBeVisible()

  await page.getByLabel("Nombre").fill(`Básico ${code}`)
  await page.getByLabel("Código").fill(code)
  await page.getByRole("button", { name: "Crear plan" }).click()
  const plan = page.getByRole("region", { name: `Básico ${code}` })
  await expect(plan).toBeVisible()

  const save = plan.getByRole("button", { name: `Guardar Básico ${code}` })
  await expect(save).toBeDisabled()
  await plan.getByLabel("Páginas públicas").check()
  await plan.getByLabel("Estadísticas por jugador").check()
  await save.click()
  await expect(page.getByText(`Guardaste el plan Básico ${code}`)).toBeVisible()

  await page.reload()
  await expect(plan.getByLabel("Páginas públicas")).toBeChecked()
  await expect(plan.getByLabel("Mesa en vivo")).not.toBeChecked()
  await expect(plan.getByLabel("Sponsor del torneo")).not.toBeChecked()
})

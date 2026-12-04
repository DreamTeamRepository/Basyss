import { expect, test } from "@playwright/test"

test.describe("sin sesión", () => {
  test.use({ storageState: { cookies: [], origins: [] } })

  test("la portada dice qué es y lleva a WhatsApp", async ({ page }) => {
    await page.goto("/")
    await expect(
      page.getByRole("heading", {
        level: 1,
        name: "Tu liga de básquet, en vivo.",
      }),
    ).toBeVisible()
    const contanos = page
      .getByRole("link", { name: "Contanos de tu liga" })
      .first()
    await expect(contanos).toHaveAttribute(
      "href",
      /^https:\/\/wa\.me\/5493533443911\?text=/,
    )
    await expect(
      page.getByRole("link", { name: "Ingresar" }).first(),
    ).toBeVisible()
  })

  test("el partido de ejemplo se puede pausar", async ({ page }) => {
    await page.goto("/")
    const pausa = page.getByRole("button", { name: "Pausar el partido" })
    await pausa.click()
    await expect(
      page.getByRole("button", { name: "Reanudar el partido" }),
    ).toHaveAttribute("aria-pressed", "true")
  })

  test("el nivel de detalle cambia lo que ve la tribuna", async ({ page }) => {
    await page.goto("/#probalo")
    const demo = page.getByRole("region", {
      name: "Probá lo que ve la tribuna",
    })
    await expect(demo.getByText("Planilla · Río Seco")).toBeVisible()
    await demo.getByLabel("Solo el resultado").check()
    await expect(demo.getByText("Resultado cargado")).toBeVisible()
    await expect(demo.getByText("Planilla · Río Seco")).toBeHidden()
    await expect(demo.getByText("Tabla · Fase regular")).toBeVisible()
  })

  test("el encabezado se esconde al bajar y vuelve al subir", async ({
    page,
  }) => {
    await page.goto("/")
    const ingresar = page.getByRole("link", { name: "Ingresar" }).first()
    await expect(ingresar).toBeInViewport()
    await page.mouse.wheel(0, 900)
    await expect(ingresar).not.toBeInViewport()
    await page.mouse.wheel(0, -150)
    await expect(ingresar).toBeInViewport()
  })

  test("la mesa de ejemplo carga una jugada", async ({ page }) => {
    await page.goto("/")
    await page.getByRole("button", { name: "Pausar el partido" }).click()
    const mesa = page.locator("[data-ui]").filter({ hasText: "Mesa · RSE" })
    await mesa.getByRole("button", { name: /^M\. Ferreyra, número 4/ }).click()
    const antes = await mesa.getByText(/^Mesa · RSE \d+/).textContent()
    await mesa.getByRole("button", { name: "+3" }).click()
    await expect(mesa.getByText(/^Mesa · RSE \d+/)).not.toHaveText(antes ?? "")
  })
})

test.describe("sin sesión: tema y login", () => {
  test.use({ storageState: { cookies: [], origins: [] } })

  test("la portada cambia a modo oscuro y lo recuerda", async ({ page }) => {
    await page.goto("/")
    await page.getByRole("button", { name: "Cambiar tema" }).click()
    await page.getByRole("menuitem", { name: "Oscuro" }).click()
    await expect(page.locator("html")).toHaveClass(/dark/)
    await page.reload()
    await expect(page.locator("html")).toHaveClass(/dark/)
  })

  test("el logo del login lleva a la portada", async ({ page }) => {
    await page.setViewportSize({ width: 1440, height: 900 })
    await page.goto("/login")
    await page.getByRole("complementary").getByRole("link").click()
    await expect(
      page.getByRole("heading", {
        level: 1,
        name: "Tu liga de básquet, en vivo.",
      }),
    ).toBeVisible()
  })
})

test("con la sesión iniciada, la portada lleva al panel", async ({ page }) => {
  await page.goto("/")
  await page.waitForURL("/inicio")
  await expect(page.getByText("¡Hola de nuevo!")).toBeVisible()
})

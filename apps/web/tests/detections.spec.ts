import { expect, test } from "@playwright/test";
import { readFileSync } from "node:fs";
import { resolve } from "node:path";

test("muestra la disponibilidad real de modelos en la foto original", async ({
  page,
}) => {
  const visit = process.env.COTA_AGISOFT_VISIT;
  test.skip(!visit, "Requiere la visita local de Agisoft");
  const access = readFileSync(resolve("../../.env.pruebas"), "utf8");
  const email = access.match(/^COTA_TEST_EMAIL=(.+)$/m)?.[1].trim();
  const password = access.match(/^COTA_TEST_PASSWORD=(.+)$/m)?.[1].trim();
  if (!email || !password) throw new Error("Falta acceso a la cuenta local");
  const csrf = await (await page.request.get("/api/v1/auth/csrf")).json();
  const login = await page.request.post("/api/v1/auth/login", {
    headers: {
      Origin: `http://127.0.0.1:${process.env.COTA_E2E_WEB_PORT ?? "5173"}`,
      "X-CSRF-Token": csrf.token,
    },
    data: { email, password },
  });
  expect(login.status()).toBe(200);
  await page.goto("/dashboard");
  await expect(page.locator(".dashboard-charts")).toBeVisible();
  const catalog = page.waitForResponse((response) =>
    response.url().endsWith("/models/available"),
  );
  await page.goto("/inspections/" + visit);

  const response = await catalog;
  expect(response.ok()).toBeTruthy();
  const models = await response.json();
  expect(
    models.some((model: { version: string }) => model.version === "pilot01"),
  ).toBe(false);
  if (models.length === 0) {
    await expect(
      page.getByText("Detección automática aún no disponible."),
    ).toBeVisible();
    await expect(
      page.getByRole("button", { name: "Analizar captura" }),
    ).toHaveCount(0);
  }
  await expect(page.getByRole("button", { name: "Anotar zona" })).toBeVisible();
});

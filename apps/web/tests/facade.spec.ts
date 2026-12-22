import { expect, test } from "@playwright/test";
import { mkdirSync, readFileSync } from "node:fs";
import { resolve } from "node:path";

const visit = process.env.COTA_AGISOFT_VISIT;

test("navegar la fachada de Agisoft y comparar con la foto reservada", async ({
  page,
}) => {
  test.skip(!visit, "Requiere la visita local de Agisoft");
  test.setTimeout(120_000);
  const version = process.env.COTA_AGISOFT_VERSION ?? "1";
  const out = resolve(
    "../../tmp",
    version === "1" ? "agisoft-browser" : "agisoft-browser-v" + version,
  );
  mkdirSync(out, { recursive: true });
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
  const asset = page.waitForResponse(
    (response) =>
      response.url().endsWith("/content?variant=mesh") &&
      (!process.env.COTA_AGISOFT_SCENE ||
        response.url().includes(process.env.COTA_AGISOFT_SCENE)),
    { timeout: 60_000 },
  );
  await page.goto("/inspections/" + visit);
  await expect(
    page.getByRole("button", { name: "Revisión de fotos originales" }),
  ).toHaveAttribute("aria-pressed", "true");
  await expect(page.getByLabel("Foto para revisión 2D")).toBeVisible();
  await page.getByRole("button", { name: "Modelo 3D orientativo" }).click();
  if (version !== "1") {
    const menu = page.getByLabel("Versión de reconstrucción");
    if (await menu.count()) {
      const option = menu
        .locator("option")
        .filter({ hasText: new RegExp("^" + version + " ·") });
      await menu.selectOption({
        value: (await option.getAttribute("value")) ?? "",
      });
      await expect(menu.locator("option:checked")).toHaveText(
        new RegExp("^" + version + " ·"),
      );
    }
  }
  const model = page.locator("#modelo");
  const display = model.locator("[data-ready=true]");
  const camera = model.getByLabel("Cámara registrada");
  await expect(display).toBeVisible({ timeout: 60_000 });
  await expect(
    model.getByRole("img", { name: /Malla 3D texturizada/ }),
  ).toBeVisible();
  const meshResponse = await asset;
  expect(meshResponse.status()).toBe(200);
  expect(meshResponse.headers()["cache-control"]).toContain("no-store");
  await model
    .getByRole("button", { name: "Comparar con foto original" })
    .click();

  for (const name of ["IMG_4305.JPG", "IMG_4334.JPG"]) {
    await camera.selectOption({ label: name + " · Control independiente" });
    const photo = model.getByRole("img", { name, exact: true });
    await expect
      .poll(() =>
        photo.evaluate((element: HTMLImageElement) => element.naturalWidth),
      )
      .toBe(4368);
    await expect(display).toBeVisible();
    await model.screenshot({
      path: resolve(out, name.replace(".JPG", ".png")),
    });
  }
  await model.getByRole("button", { name: "Girar a la derecha" }).click();
  await model.getByRole("button", { name: "Acercar" }).click();
  await model.screenshot({ path: resolve(out, "detalle.png") });
  await model.getByRole("button", { name: "Restablecer vista" }).click();
  await expect(display).toBeVisible();
  if (Number(version) >= 3) {
    await camera.selectOption({ label: "IMG_4333.JPG" });
    await expect(display).toBeVisible();
    const canvas = display.locator("canvas");
    const before = await canvas.screenshot();
    await model
      .getByRole("button", { name: "Proyectar foto original" })
      .click();
    await expect(
      model.getByText(
        /Foto original proyectada sobre las superficies visibles/,
      ),
    ).toBeVisible({ timeout: 30000 });
    await expect
      .poll(async () => (await canvas.screenshot()).equals(before))
      .toBe(false);
    await model.screenshot({ path: resolve(out, "foto-proyectada.png") });
    await model.getByRole("button", { name: "Acercar" }).click();
    await model.getByRole("button", { name: "Girar a la derecha" }).click();
    await model.screenshot({
      path: resolve(out, "foto-proyectada-detalle.png"),
    });
    await model
      .getByRole("button", { name: "Volver a textura de malla" })
      .click();
    await camera.selectOption({
      label: "IMG_4334.JPG · Control independiente",
    });
  }
  const image = model.getByRole("img", { name: "IMG_4334.JPG", exact: true });
  const photoUrl = new URL((await image.getAttribute("src")) ?? "", page.url());
  await model.getByRole("button", { name: "Revisar y anotar foto" }).click();
  await expect(
    page.getByRole("button", { name: "Revisión de fotos originales" }),
  ).toHaveAttribute("aria-pressed", "true");
  await expect(
    page.getByRole("img", { name: "IMG_4334.JPG", exact: true }),
  ).toBeVisible();
  await expect(page.getByRole("button", { name: "Anotar zona" })).toBeVisible();
  const spaces = await (await page.request.get("/api/v1/organizations")).json();
  const other = spaces.find(
    (space: { name: string; id: string }) =>
      space.name === "Segundo espacio de prueba",
  );
  expect(other).toBeTruthy();
  const switchToken = await (
    await page.request.get("/api/v1/auth/csrf")
  ).json();
  const switched = await page.request.post("/api/v1/session/organization", {
    headers: {
      Origin: `http://127.0.0.1:${process.env.COTA_E2E_WEB_PORT ?? "5173"}`,
      "X-CSRF-Token": switchToken.token,
    },
    data: { org_id: other.id },
  });
  expect(switched.ok()).toBeTruthy();
  const deniedMesh = await page.request.get(meshResponse.url(), {
    headers: { "X-Organization": other.id },
  });
  expect(deniedMesh.status()).toBe(404);
  photoUrl.searchParams.set("organization", other.id);
  expect((await page.request.get(photoUrl.toString())).status()).toBe(404);
});

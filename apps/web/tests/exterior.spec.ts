import { test, expect } from "@playwright/test";
import { execFileSync } from "node:child_process";
import { readFileSync } from "node:fs";
import { resolve } from "node:path";

test("inspección exterior con video original y seguimiento reversible", async ({
  page,
}) => {
  const root = resolve("../..");
  const preview = process.env.COTA_VIDEO_PREVIEW === "1";
  const videoFile = resolve(
    root,
    preview
      ? "../Cota3D-data/datasets/pexels-7830155/hu16-pexels-7830155.mp4"
      : "../Cota3D-descenso-simulado.mp4",
  );
  test.skip(
    !process.env.MIGRATION_URL?.includes("/cota_test_"),
    "Requiere base aislada",
  );
  const credentials = readFileSync(resolve(root, ".env.pruebas"), "utf8");
  const email = credentials.match(/^COTA_TEST_EMAIL=(.+)$/m)?.[1].trim();
  const password = credentials.match(/^COTA_TEST_PASSWORD=(.+)$/m)?.[1].trim();
  if (!email || !password) throw new Error("Falta la cuenta de pruebas");
  const click = (name: string) =>
    page.getByRole("button", { name, exact: true }).click({ timeout: 10000 });
  page.setDefaultTimeout(12000);
  const errors: string[] = [];
  page.on("pageerror", (e) => errors.push(e.message));
  await page.goto("/login");
  await page.getByLabel("Correo electrónico").fill(email);
  await page.getByLabel("Contraseña", { exact: true }).fill(password);
  await click("Iniciar sesión");
  await page
    .getByLabel("Nombre de la empresa")
    .fill("Servicios de Fachadas del Oriente");

  await click("Guardar perfil");
  await page.waitForURL("**/dashboard");
  await expect(
    page.getByRole("heading", { name: "Resumen de inspecciones" }),
  ).toBeVisible();
  await expect(page.locator(".dashboard-charts")).toBeVisible();
  await page.setViewportSize({ width: 1360, height: 830 });
  await page.getByRole("link", { name: "Inmuebles", exact: true }).click();
  await page.waitForURL("**/buildings");
  const timeOrigin = await page.evaluate(() => performance.timeOrigin);
  await click("Registrar inmueble");
  await page.getByLabel("Nombre del inmueble").fill("Centro Cultural Mirador");
  await click("Guardar inmueble");
  await page.waitForURL("**/buildings/*");
  await expect(
    page.getByText("Fachada exterior", { exact: true }).first(),
  ).toBeVisible();
  await page.getByRole("link", { name: "Inspecciones", exact: true }).click();
  await click("Nueva inspección");
  await expect(
    page.getByRole("dialog", { name: "Nueva inspección" }),
  ).toBeVisible();
  await click("Abrir inspección");
  await click("Añadir captura");
  await page.getByLabel("Video o fotografía").setInputFiles(videoFile);
  await page.getByLabel("Procedencia").selectOption("external");
  await page
    .locator("[name=attribution]")
    .fill(preview ? "Monstera Production · Pexels" : "Agisoft · Building");
  await page
    .locator("[name=source]")
    .fill(
      preview
        ? "Pexels 7830155"
        : "Simulación local de descenso sobre una fotografía de fachada",
    );
  await page
    .locator("[name=license]")
    .fill("Muestra pública para evaluación local");
  await click("Importar archivo");
  if (!preview) await click("Analizar calidad");
  await expect(page.getByText("En cola", { exact: true })).toBeVisible({
    timeout: 45000,
  });
  execFileSync("python", ["-m", "cota.worker", "--once"], {
    cwd: root,
    env: { ...process.env, PYTHONPATH: resolve(root, "backend/src") },
  });
  const video = page.locator(".inspection-picture video");
  await expect(video).toBeVisible({ timeout: 25000 });
  if (preview) {
    const list = page.locator(".pilot-list button");
    await expect(list.first()).toBeVisible();
    await list.first().click();
    await expect(page.locator(".pilot-mask").first()).toBeVisible();
    await expect(page.locator(".inspection-mark")).toHaveCount(0);
    console.log(
      await page.locator(".preview-panel>small").first().innerText(),
      await list.count(),
    );
    await page.screenshot({ path: resolve(root, "tmp/video-sin-marcas.png") });
    await click("Cuadro siguiente");
    await expect(page.locator(".pilot-mask").first()).toBeVisible();
    await page
      .getByRole("button", { name: /Ir a la última posición estimada/ })
      .click();
    await expect(page.locator(".pilot-mask").first()).toBeVisible();
    await list.first().click();
    await click("Ocultar sugerencias");
    await expect(page.locator(".pilot-mask")).toHaveCount(0);
    await click("Mostrar sugerencias");
    await click("Revisar y anotar zona");
    await expect(
      page.getByRole("dialog", { name: "Anotar zona" }),
    ).toBeVisible();
    await page
      .getByLabel("Observación manual")
      .fill("Fisura vertical en el revestimiento exterior");
    await click("Guardar anotación");
    await expect(
      page.getByText("Fisura vertical en el revestimiento exterior").first(),
    ).toBeVisible();
    expect(errors).toEqual([]);
    return;
  }
  await video.evaluate(async (v: HTMLVideoElement) => {
    v.currentTime = 6;
    await new Promise((resolve) =>
      v.addEventListener("seeked", resolve, { once: true }),
    );
  });
  await click("Seleccionar área");
  await video.scrollIntoViewIfNeeded();
  const box = await video.boundingBox();
  if (!box) throw new Error("Video sin dimensiones");
  await page.mouse.move(box.x + box.width * 0.78, box.y + box.height * 0.54);
  await page.mouse.down();
  await page.mouse.move(box.x + box.width * 0.91, box.y + box.height * 0.84, {
    steps: 5,
  });
  await page.mouse.up();
  await click("Acercar");
  await expect(page.getByLabel("Ampliación", { exact: true })).not.toHaveText(
    "100%",
  );
  await click("Restablecer");
  await click("Anotar zona");
  await page
    .locator("input[name=label]")
    .fill("Pérdida de pintura junto a la ventana");
  const result = page.waitForResponse((r) => r.url().endsWith("/motion"));
  await click("Guardar anotación");
  const trace = await (await result).json();
  expect(trace.samples.length).toBeGreaterThan(10);
  const overlay = page.locator(".inspection-box.motion");
  await expect(overlay).toBeVisible();
  await page.getByLabel("Recuadros").uncheck();
  await expect(overlay).toHaveCount(0);
  await page.getByLabel("Recuadros").check();
  await click("Reproducir video");
  await expect
    .poll(() => video.evaluate((v: HTMLVideoElement) => v.currentTime))
    .toBeGreaterThan(6.1);
  await click("Pausar video");
  await expect(video).toHaveJSProperty("paused", true);
  await expect(overlay).toBeVisible();
  await page
    .locator(".inspection-viewer")
    .screenshot({ path: resolve(root, "tmp/visor-exterior.png") });
  await page.getByRole("link", { name: "Volver a Inspecciones" }).click();
  await page.waitForURL("**/inspections");
  await page.goBack();
  await expect(video).toBeVisible();
  expect(await page.evaluate(() => performance.timeOrigin)).toBe(timeOrigin);
  expect(errors).toEqual([]);
});

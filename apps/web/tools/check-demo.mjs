// Comprobación opcional para el arranque local. El lanzador pasa las credenciales por stdin.
import { chromium, expect } from "@playwright/test";
import { mkdirSync, readFileSync } from "node:fs";
import { resolve } from "node:path";
import { text } from "node:stream/consumers";

const { email, password } = JSON.parse(await text(process.stdin));
const access = readFileSync(resolve("../../.env.pruebas"), "utf8");
const mail = access.match(/^COTA_TEST_EMAIL=(.+)$/m)?.[1].trim();
const key = access.match(/^COTA_TEST_PASSWORD=(.+)$/m)?.[1].trim();
if (!mail || !key || email !== mail || password !== key)
  throw new Error("La comprobación web requiere la cuenta única de .env.pruebas");
const out = resolve("../../tmp/browser/demo");
mkdirSync(out, { recursive: true });
const origin = "http://127.0.0.1:5173";
const browser = await chromium.launch({
  args: ["--enable-unsafe-swiftshader"],
});
const viewport = { width: 1440, height: 960 };
const errors = [];
const button = (page, name) => page.getByRole("button", { name, exact: true });
async function credentials(page, mail, key, action) {
  await page.locator('input[name="email"]').fill(mail);
  await page.locator('input[name="password"]').fill(key);
  await button(page, action).click();
}
async function logout(page) {
  const api = origin + "/api/v1/auth/";
  const token = (await (await page.request.get(api + "csrf")).json()).token;
  await page.request.post(api + "logout", {
    headers: { Origin: origin, "X-CSRF-Token": token },
  });
}
try {
  const other = await browser.newPage({ viewport });
  await other.goto(origin + "/login");
  await credentials(other, mail, key, "Iniciar sesión");
  await other.waitForURL("**/organizations");
  await button(other, "Segundo espacio de prueba").click();
  await other.waitForURL("**/buildings");
  const org = await other.evaluate(() => sessionStorage.getItem("company"));
  console.log("Acceso con la cuenta de pruebas única OK");
  const page = await browser.newPage({ viewport });
  page.on("pageerror", (e) => errors.push(e.message));
  await page.goto(origin + "/login");
  await credentials(page, email, password, "Iniciar sesión");
  await button(page, "COTA · Demostración").click();
  await page.waitForURL("**/buildings");
  const previews = page.locator("video.facade");
  await expect(previews).toHaveCount(3);
  await expect
    .poll(() => previews.evaluateAll((v) => v.every((x) => x.readyState >= 2)))
    .toBe(true);
  await page
    .locator(".inventoryItem")
    .first()
    .locator("..")
    .screenshot({ path: out + "/inventario.png" });
  await page.setViewportSize({ width: 375, height: 812 });
  expect(
    await page.evaluate(() => document.documentElement.scrollWidth),
  ).toBeLessThanOrEqual(375);
  await page.setViewportSize(viewport);
  for (const [code, name] of [
    ["ALBA", "Torre Alba"],
    ["JARDIN", "Residencial Jardín"],
    ["PATIO", "Centro Cultural Patio"],
  ]) {
    const artifact = page.waitForResponse((r) =>
      r.url().includes("/artifacts/"),
    );
    await page
      .getByRole("link", { name: "Abrir inspección de " + name })
      .click();
    const player = page.locator("video").first();
    await expect
      .poll(() => player.evaluate((v) => v.readyState))
      .toBeGreaterThan(1);
    await player.evaluate((v) => v.play());
    await expect
      .poll(() => player.evaluate((v) => v.currentTime))
      .toBeGreaterThan(0.1);
    await button(page, "Ver modelo 3D").click();
    const response = await artifact;
    expect(response.status()).toBe(200);
    for (const url of [
      response.url(),
      await player.evaluate((v) => v.src.split("?")[0]),
    ]) {
      const denied = await other.request.get(url, {
        headers: { "X-Organization": org },
      });
      expect(denied.status()).toBe(404);
    }
    const scene = page.locator("#modelo");
    const canvas = scene.locator('[data-ready="true"] canvas');
    await expect(canvas).toBeVisible({ timeout: 30000 });
    await canvas.scrollIntoViewIfNeeded();
    const before = await canvas.screenshot({ path: out + "/" + code + ".png" });
    await button(page, "Girar a la derecha").click();
    await expect
      .poll(async () => before.equals(await canvas.screenshot()))
      .toBe(false);
    await scene.locator("select").selectOption("2");
    await expect(canvas).toBeVisible({ timeout: 20000 });
    await button(page, "Volver al video").click();
    await expect
      .poll(() => player.evaluate((v) => v.currentTime))
      .toBeGreaterThan(1);
    expect(
      Math.abs((await player.evaluate((v) => v.currentTime)) - 2),
    ).toBeLessThan(0.01);
    console.log(code, "video, GLB, giro, retorno y aislamiento OK");
    await page.goto(origin + "/buildings");
  }
  await logout(other);
  await logout(page);
  expect(errors).toEqual([]);
} finally {
  await browser.close();
}

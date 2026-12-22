import { test, expect } from "@playwright/test";
import { execFileSync } from "node:child_process";
import { readFileSync, mkdirSync } from "node:fs";
import { resolve } from "node:path";
import { measureRestoredJourney } from "./performance";
const root = resolve("../..");
const data = resolve(root, "../Cota3D-data");
const out = resolve(root, "tmp/browser");
mkdirSync(out, { recursive: true });
test("cuenta, empresa, plan, edificio, visita y revisión manual", async ({
  page,
}) => {
  const preview = process.env.COTA_VIDEO_PREVIEW === "1";
  const access = readFileSync(resolve(root, ".env.pruebas"), "utf8");
  const email = access.match(/^COTA_TEST_EMAIL=(.+)$/m)?.[1].trim();
  const password = access.match(/^COTA_TEST_PASSWORD=(.+)$/m)?.[1].trim();
  if (!email || !password) throw new Error("Falta la cuenta de pruebas local");
  page.setDefaultTimeout(12000);
  const errors: string[] = [];
  page.on("pageerror", (e) => errors.push(e.message));
  const click = async (name: string) =>
    page.getByRole("button", { name, exact: true }).click({ timeout: 15000 });
  const fill = async (name: string, value: string) =>
    page.getByLabel(name, { exact: true }).fill(value);
  await page.goto("/login");
  await expect(
    page.getByText("Inspecciones de fachadas", { exact: false }),
  ).toBeVisible();
  await page.evaluate(() => document.fonts.ready);
  await page.screenshot({ path: out + "/login.png" });
  await page.setViewportSize({ width: 375, height: 800 });
  await expect(
    page.getByRole("button", { name: "Iniciar sesión" }),
  ).toBeVisible();
  await page.screenshot({ path: out + "/mobile.png" });
  await fill("Correo electrónico", email);
  await fill("Contraseña", password);
  await click("Iniciar sesión");

  await fill("Nombre de la empresa", "Inspecciones Andinas");

  await click("Guardar perfil");
  await page.waitForURL("**/dashboard");
  await expect(
    page.getByRole("heading", { name: "Resumen de inspecciones" }),
  ).toBeVisible();
  await expect(page.locator(".dashboard-charts")).toBeVisible();
  await page.setViewportSize({ width: 1360, height: 830 });
  await page.getByRole("link", { name: "Inmuebles", exact: true }).click();
  await page.waitForURL("**/buildings");
  await page.setViewportSize({ width: 375, height: 800 });
  expect(
    await page.evaluate(() => document.documentElement.scrollWidth),
  ).toBeLessThanOrEqual(375);
  await page.setViewportSize({ width: 1360, height: 830 });
  await page.getByRole("link", { name: "Administración", exact: true }).click();
  await page.getByText("Suscripción", { exact: true }).click();
  await click("Simular cambio a Profesional");
  await expect(
    page.getByText("Plan Profesional", { exact: true }),
  ).toBeVisible();
  await expect(
    page.getByRole("heading", { name: "Profesional Activo" }),
  ).toBeVisible();
  await page.screenshot({ path: out + "/subscription.png" });
  const documentStart = await page.evaluate(() => performance.timeOrigin);
  await page.getByRole("link", { name: "Inmuebles" }).click();
  await page.waitForURL("**/buildings");
  expect(await page.evaluate(() => performance.timeOrigin)).toBe(documentStart);
  await page.goBack();
  await page.waitForURL("**/subscription");
  expect(await page.evaluate(() => performance.timeOrigin)).toBe(documentStart);
  await page.goForward();
  await page.waitForURL("**/buildings");
  await click("Registrar inmueble");
  await fill("Nombre del inmueble", "Edificio Mirador");
  await page.getByLabel("Preparar la fachada exterior").uncheck();
  await click("Guardar inmueble");
  await page.waitForURL("**/buildings/*");
  await click("Definir la fachada");
  await fill("Nombre del sector", "Exterior");
  await click("Guardar sector");
  await page.getByRole("link", { name: "Inspecciones", exact: true }).click();
  await click("Nueva inspección");
  await expect(
    page.getByRole("dialog", { name: "Nueva inspección" }),
  ).toBeVisible();
  await page.getByLabel("Exterior").check();
  await page.getByText("Detalles de la visita", { exact: true }).click();
  await fill("Nombre o alcance (opcional)", "Inspección exterior inicial");
  await fill("Fecha y hora de captura (hora local)", "2026-12-17T11:10");
  await click("Abrir inspección");
  const photos = ["IMG_4287.JPG", "IMG_4288.JPG", "IMG_4289.JPG"];
  const photoFolder = resolve(data, "datasets/agisoft-building/frames");
  const attribution = "Agisoft · Building";
  const rights = "Muestra pública del proveedor · uso de evaluación local";
  for (const photo of photos) {
    await click("Añadir captura");
    await page
      .getByLabel("Video o fotografía")
      .setInputFiles(resolve(photoFolder, photo));
    await page.getByLabel("Procedencia").selectOption("external");
    await fill("Origen", "https://www.agisoft.com/downloads/sample-data/");
    await fill("Autor", attribution);
    await fill("Derechos de uso", rights);
    if (preview)
      await page.getByLabel("Analizar al terminar la carga").uncheck();
    await click("Importar archivo");
    await expect(page.getByText(photo, { exact: true }).first()).toBeVisible();
  }
  await click(preview ? "Analizar capturas" : "Analizar calidad");
  await expect(page.getByText("En cola", { exact: true })).toBeVisible();
  await page.reload();
  await expect(page.getByText("En cola", { exact: true })).toBeVisible();
  execFileSync("python", ["-m", "cota.worker", "--once"], {
    cwd: root,
    env: { ...process.env, PYTHONPATH: resolve(root, "backend/src") },
  });
  const photo = page.locator(".inspection-picture img");
  await expect(photo).toBeVisible({ timeout: 20000 });
  await page
    .locator(".inspection-thumbs")
    .getByRole("button", { name: new RegExp(photos[0]) })
    .click();
  await expect(photo).toHaveAttribute("alt", photos[0]);
  await expect
    .poll(() => photo.evaluate((img: HTMLImageElement) => img.naturalWidth))
    .toBe(4368);
  const before = await photo.boundingBox();
  if (preview)
    await expect(
      page.getByText("Fotografía analizada", { exact: false }).first(),
    ).toBeVisible();
  await click("Acercar");
  await expect(page.getByLabel("Ampliación")).toHaveText("130%");
  await expect
    .poll(async () => (await photo.boundingBox())?.width ?? 0)
    .toBeGreaterThan(before!.width);
  await click("Restablecer");
  await click("Seleccionar área");
  const drawn = (await photo.boundingBox())!;
  await page.mouse.move(
    drawn.x + drawn.width * 0.35,
    drawn.y + drawn.height * 0.35,
  );
  await page.mouse.down();
  await page.mouse.move(
    drawn.x + drawn.width * 0.55,
    drawn.y + drawn.height * 0.55,
    { steps: 5 },
  );
  await page.mouse.up();
  await expect(page.getByText(/Región seleccionada/)).toBeVisible();
  await click("Anotar zona");
  await fill("Observación manual", "Esquina de control");
  await click("Guardar anotación");
  await expect(
    page
      .locator(".inspection-results")
      .getByText("Esquina de control", { exact: false }),
  ).toBeVisible();
  await page
    .locator(".inspection-thumbs")
    .getByRole("button", { name: new RegExp(photos[1]) })
    .click();
  await expect(photo).toHaveAttribute("alt", photos[1]);
  await page.locator(".inspection-viewport").click();
  await click("Anotar zona");
  await fill("Observación manual", "Otra vista de control");
  await click("Guardar anotación");
  await expect(
    page
      .locator(".inspection-results")
      .getByText("Otra vista de control", { exact: false }),
  ).toBeVisible();
  await page
    .locator(".inspection-thumbs")
    .getByRole("button", { name: new RegExp(photos[2]) })
    .click();
  await expect(photo).toHaveAttribute("alt", photos[2]);
  await page.locator(".inspection-viewport").click();
  await click("Anotar zona");
  await fill("Observación manual", "Señal próxima independiente");
  await click("Guardar anotación");
  await expect(
    page
      .locator(".inspection-results")
      .getByText("Señal próxima independiente", { exact: false }),
  ).toBeVisible();
  await page
    .getByText("Consolidar observaciones · 3 casos provisionales", {
      exact: true,
    })
    .click();
  const cases = page.getByRole("dialog", { name: "Agrupar observaciones" });
  const caseFor = (label: string) =>
    cases.locator("section").filter({ hasText: label });
  await caseFor("Esquina de control")
    .getByLabel("Seleccionar caso para unir")
    .check();
  await caseFor("Otra vista de control")
    .getByLabel("Seleccionar caso para unir")
    .check();
  await fill(
    "Motivo de consolidación",
    "Control simulado del mismo indicio entre fotografías",
  );
  await click("Unir casos seleccionados");
  await expect(
    page.getByText("Consolidar observaciones · 2 casos provisionales", {
      exact: true,
    }),
  ).toBeVisible();
  const merged = caseFor("Esquina de control");
  await expect(
    merged.getByText("Otra vista de control", { exact: true }),
  ).toBeVisible();
  await expect(caseFor("Señal próxima independiente")).not.toContainText(
    "Esquina de control",
  );
  await merged.getByRole("button", { name: "Abrir original" }).first().click();
  await expect(page.locator("#originalCapture")).toBeInViewport();
  await page
    .getByText("Consolidar observaciones · 2 casos provisionales", {
      exact: true,
    })
    .click();
  await merged.getByLabel("Separar esta evidencia").first().check();
  await fill("Motivo de consolidación", "Comprobar separación");
  await click("Separar evidencias seleccionadas");
  await expect(
    page.getByText("Consolidar observaciones · 3 casos provisionales", {
      exact: true,
    }),
  ).toBeVisible();
  await fill("Motivo de consolidación", "Revertir separación");
  await click("Deshacer último cambio");
  await expect(
    page.getByText("Consolidar observaciones · 2 casos provisionales", {
      exact: true,
    }),
  ).toBeVisible();
  await page.reload();
  await expect(
    page.getByText("Consolidar observaciones · 2 casos provisionales", {
      exact: true,
    }),
  ).toBeVisible();
  await page
    .getByText("Revisar casos y aprobar visita · 0 de 2 resueltos", {
      exact: true,
    })
    .click();
  const caseSelect = page.getByLabel("Caso para revisar");
  const caseId = await caseSelect
    .locator("option")
    .filter({ hasText: "Esquina de control" })
    .getAttribute("value");
  await caseSelect.selectOption(caseId!);

  await page.getByRole("button", { name: "Corregir contorno" }).first().click();
  await expect(
    page.locator('svg[aria-label="Contorno en el original"]'),
  ).toBeVisible();
  await click("Redibujar contorno");
  for (const [x, y] of [
    [2, 2],
    [30, 2],
    [30, 30],
    [2, 30],
  ]) {
    await fill("X del vértice", String(x));
    await fill("Y del vértice", String(y));
    await click("Añadir vértice");
  }
  await page.getByLabel("Decisión del caso").selectOption("confirmed");
  await page.getByLabel("Clase visible").selectOption("other");
  await page.getByLabel("Prioridad del inspector").selectOption("medium");
  await fill("Motivo de revisión", "Control visual del recorrido");
  await click("Guardar revisión del caso");
  await expect(
    page.getByText("Revisar casos y aprobar visita · 1 de 2 resueltos", {
      exact: true,
    }),
  ).toBeVisible();
  await click("Finalizar inspección");
  await fill("Pendientes adicionales", "Revisar el segundo indicio");
  await fill("Motivo de cierre", "Cierre parcial de ensayo");
  await click("Cerrar inspección");
  await expect(
    page.locator(".heading").getByText(/Cerrada parcial/),
  ).toBeVisible();
  await expect(page.getByRole("button", { name: "Anotar zona" })).toHaveCount(
    0,
  );
  await page.reload();
  await page
    .getByText("Revisar casos y aprobar visita · 1 de 2 resueltos", {
      exact: true,
    })
    .click();
  await expect(
    page.getByText("Revisar el segundo indicio", { exact: true }),
  ).toBeVisible();
  await click("Generar informe PDF y CSV");
  await expect(
    page.getByRole("heading", { name: "Revisión 1 · Borrador" }),
  ).toBeVisible({ timeout: 30000 });
  await click("Aprobar y publicar");
  await expect(
    page.getByRole("heading", { name: "Revisión 1 · Publicada" }),
  ).toBeVisible();
  const pdfDownload = page.waitForEvent("download");
  await click("Descargar PDF");
  const pdfFile = await pdfDownload;
  const pdfPath = resolve(out, "informe-r1.pdf");
  await pdfFile.saveAs(pdfPath);
  expect(readFileSync(pdfPath).subarray(0, 5).toString()).toBe("%PDF-");
  const csvDownload = page.waitForEvent("download");
  await click("Descargar CSV");
  const csvFile = await csvDownload;
  const csvPath = resolve(out, "informe-r1.csv");
  await csvFile.saveAs(csvPath);
  expect(readFileSync(csvPath, "utf8")).toContain("Esquina de control");
  await page.getByText("Borradores de texto", { exact: true }).click();
  await expect(page.getByLabel("Proveedor de redacción")).toHaveValue(
    "template",
  );
  await click("Generar borrador de texto");
  await expect(
    page.getByRole("heading", { name: /· Plantilla$/ }),
  ).toBeVisible();
  await expect(
    page.getByText(/Trazabilidad de fuentes \(/).first(),
  ).toBeVisible();
  await click("Revisar casos");
  await page.getByLabel("Caso para revisar").selectOption(caseId!);
  await click("Crear orden de mantenimiento");
  await page
    .getByLabel("Responsable de la orden")
    .selectOption({ label: email });
  await fill("Fecha de vencimiento", "2026-12-31");
  await fill(
    "Indicaciones de intervención",
    "Comprobar y registrar una actuación de ensayo",
  );
  await click("Asignar orden");
  await page.waitForURL("**/orders/*");
  await expect(
    page
      .locator("p")
      .filter({ hasText: /^Comprobar y registrar una actuación de ensayo$/ }),
  ).toBeVisible();
  const attachmentName = "IMG_4290.JPG";
  const attachment = resolve(photoFolder, attachmentName);
  await click("Registrar intervención");
  await fill("Fecha y hora de ejecución", "2026-12-18T10:00");
  await fill(
    "Descripción de la intervención",
    "Ejecución sintética del recorrido",
  );
  await page
    .getByLabel("Evidencia original de ejecución")
    .setInputFiles(attachment);
  await page.getByLabel("Procedencia del adjunto").selectOption("external");
  await fill(
    "Origen del adjunto",
    "Simulación de intervención con foto original Agisoft",
  );
  await fill("Autor del adjunto", attribution);
  await fill("Derechos del adjunto", rights);
  await click("Guardar intervención");
  await expect(
    page.getByRole("link", { name: /Abrir evidencia original/ }),
  ).toBeVisible();
  await expect(
    page.getByText("Pendiente de verificación", { exact: true }),
  ).toBeVisible();
  const orderUrl = page.url();
  const originUrl = await page
    .getByRole("link", { name: "Abrir inspección de origen" })
    .getAttribute("href");
  await page.getByRole("link", { name: "Inmuebles", exact: true }).click();
  await page
    .getByRole("link", { name: "Edificio Mirador", exact: true })
    .click();
  await page.getByRole("link", { name: "Inspecciones", exact: true }).click();
  await click("Nueva inspección");
  await expect(
    page.getByRole("dialog", { name: "Nueva inspección" }),
  ).toBeVisible();
  await page.getByLabel("Exterior").check();
  await page.getByText("Detalles de la visita", { exact: true }).click();
  await fill(
    "Nombre o alcance (opcional)",
    "Inspección exterior de seguimiento",
  );
  await fill("Fecha y hora de captura (hora local)", "2026-12-19T10:00");
  await click("Abrir inspección");
  await click("Añadir captura");
  await page.getByLabel("Video o fotografía").setInputFiles(attachment);
  await page.getByLabel("Procedencia").selectOption("external");
  await fill(
    "Origen",
    "Fixture sintético de comparación · foto original Agisoft",
  );
  await fill("Autor", attribution);
  await fill("Derechos de uso", rights);
  await click("Importar archivo");
  if (!preview) await click("Analizar calidad");
  await expect(page.getByText("En cola", { exact: true })).toBeVisible();
  execFileSync("python", ["-m", "cota.worker", "--once"], {
    cwd: root,
    env: { ...process.env, PYTHONPATH: resolve(root, "backend/src") },
  });
  await page.getByRole("img", { name: attachmentName }).waitFor();
  await page.locator(".inspection-viewport").click();
  await click("Anotar zona");
  await fill("Observación manual", "Zona de control oculta");
  await click("Guardar anotación");
  await expect(
    page
      .locator(".inspection-results")
      .getByText("Zona de control oculta", { exact: false }),
  ).toBeVisible();
  await page
    .getByText("Revisar casos y aprobar visita · 0 de 1 resueltos", {
      exact: true,
    })
    .click();
  await fill("Motivo de revisión", "Oclusión simulada, falta detalle");
  await click("Guardar revisión del caso");
  await expect(page.getByText(/Falta evidencia · Revisión/)).toBeVisible();
  await click("Finalizar inspección");
  await fill("Pendientes adicionales", "Zona oculta del control sintético");
  await fill("Motivo de cierre", "Cierre parcial de control posterior");
  await click("Cerrar inspección");
  await expect(
    page.locator(".heading").getByText(/Cerrada parcial/),
  ).toBeVisible();
  await page.goto(orderUrl);
  await page.getByLabel("Evidencia posterior").selectOption({ index: 1 });
  await page.getByLabel("Comparabilidad").selectOption("occluded");
  await fill("Motivo de comparación", "Oclusión simulada en fixture posterior");
  await fill(
    "Incertidumbre y limitaciones",
    "Región oculta; comparación no concluyente",
  );
  await click("Guardar verificación");
  await expect(
    page.getByText("No comparable · Registro", { exact: true }),
  ).toBeVisible();
  await expect(
    page.getByText("Pendiente de verificación", { exact: true }),
  ).toBeVisible();
  await page.getByRole("link", { name: "Panel", exact: true }).click();
  await expect(
    page.getByRole("heading", { name: "Resumen de inspecciones" }),
  ).toBeVisible();
  await click("Detalle de visitas revisadas");
  const reviewedPanel = page
    .getByRole("heading", { name: "Visitas revisadas", exact: true })
    .locator("..");
  await expect(
    reviewedPanel.getByText("Inspección exterior inicial", { exact: true }),
  ).toBeVisible();
  await expect(
    reviewedPanel.getByText("Inspección exterior de seguimiento", {
      exact: true,
    }),
  ).toHaveCount(0);
  await page.getByText("Filtrar indicadores", { exact: false }).first().click();
  await page
    .getByRole("combobox", { name: "Inmueble", exact: true })
    .selectOption({ label: "Edificio Mirador" }, { timeout: 8000 });
  await page.getByLabel("Incluir evidencias sintéticas de ensayo").check();
  await click("Aplicar filtros");
  await expect(
    reviewedPanel.getByText("Inspección exterior de seguimiento", {
      exact: true,
    }),
  ).toBeVisible();
  await page.screenshot({ path: out + "/dashboard.png", fullPage: true });
  await page.setViewportSize({ width: 375, height: 800 });
  expect(
    await page.evaluate(() => document.documentElement.scrollWidth),
  ).toBeLessThanOrEqual(375);
  await page.setViewportSize({ width: 1360, height: 830 });
  await page.getByRole("link", { name: "Informes", exact: true }).click();
  await expect(
    page.getByRole("link", {
      name: /Inspección exterior inicial Edificio Mirador/,
    }),
  ).toBeVisible();
  await page.getByRole("link", { name: "Panel", exact: true }).click();
  await page.getByRole("link", { name: "Tendencias", exact: true }).click();
  await expect(
    page.getByRole("heading", { name: "Tendencias y próximas revisiones" }),
  ).toBeVisible();
  await page
    .locator("summary")
    .filter({ hasText: "Filtrar tendencias" })
    .click();
  await page.getByLabel("Incluir ensayos sintéticos").check();
  const trend = page.locator("section.panel").filter({
    has: page.getByRole("heading", {
      name: "Esquina de control",
      exact: true,
    }),
  });
  await expect(
    trend.getByText("Evidencia insuficiente", { exact: true }),
  ).toBeVisible();
  await expect(
    trend.getByText("Limitaciones de comparación · 1", { exact: true }),
  ).toBeVisible();
  await page.getByRole("link", { name: "Avisos", exact: true }).click();
  const notice = page.locator("article").filter({ hasText: "Orden asignada" });
  await expect(notice).toBeVisible();
  await notice
    .getByRole("button", { name: "Marcar leído", exact: true })
    .click();
  await expect(
    notice.getByRole("button", { name: "Marcar sin leer", exact: true }),
  ).toBeVisible();
  await page.reload();
  await expect(
    notice.getByRole("button", { name: "Marcar sin leer", exact: true }),
  ).toBeVisible();
  await page.getByRole("link", { name: "Administración", exact: true }).click();
  await page.getByRole("link", { name: "Configuración", exact: true }).click();
  await expect(
    page.getByRole("heading", { name: "Configuración y privacidad" }),
  ).toBeVisible();
  await expect(page.getByText("Sesión actual", { exact: true })).toBeVisible();
  await expect(page.getByLabel("Activar API Gemini")).not.toBeChecked();
  await fill("Nombre de la organización", "Inspecciones Andinas Bolivia");
  await fill("Zona horaria", "America/La_Paz");
  await click("Guardar configuración");
  await expect(
    page.locator(".heading").getByText(/Inspecciones Andinas Bolivia/),
  ).toBeVisible();
  await page.getByLabel("Tipo de actividad").selectOption("exports");
  await click("Filtrar auditoría");
  await expect(
    page.getByText("Exportaciones · Informe descargado", { exact: true }),
  ).toBeVisible();
  const auditDownload = page.waitForEvent("download");
  await click("Exportar auditoría CSV");
  const auditFile = await auditDownload;
  const auditPath = resolve(out, "auditoria.csv");
  await auditFile.saveAs(auditPath);
  expect(readFileSync(auditPath, "utf8")).toContain("report.download.pdf");
  await page.getByLabel("Tipo de actividad").selectOption("access");
  await click("Filtrar auditoría");
  await expect(
    page
      .getByText("Accesos y sesiones · Captura consultada", { exact: true })
      .first(),
  ).toBeVisible();
  await page.goto(originUrl!);
  await page
    .getByText("Revisar casos y aprobar visita · 1 de 2 resueltos", {
      exact: true,
    })
    .click();
  await fill("Motivo de reapertura", "Continuar comprobación");
  await click("Reabrir inspección");
  await expect(page.getByRole("button", { name: "Anotar zona" })).toBeVisible();
  await page.evaluate(() => scrollTo(0, 0));
  await page.screenshot({ path: out + "/workspace.png", fullPage: true });
  await page.getByText("Calidad de las capturas").click();
  await expect(
    page.getByText(/Con imágenes nítidas para revisión visual/),
  ).toBeVisible();
  if (process.env.COTA_PERF_METRICS) {
    await measureRestoredJourney(
      page,
      page.url().split("/").at(-1)!,
      process.env.COTA_PERF_METRICS,
    );
  }
  if (process.env.COTA_LAYOUT_AUDIT) {
    const start = await page.evaluate(() => performance.timeOrigin);
    const links = await page
      .locator(".shell > nav a")
      .evaluateAll((nodes) => nodes.map((n) => n.getAttribute("href")!));
    const problems: string[] = [];
    for (const route of ["visit", ...links]) {
      if (route !== "visit") {
        await page.locator(`.shell > nav a[href="${route}"]`).click();
        await expect(
          page.locator(".shell > nav [aria-current=page]"),
        ).toHaveAttribute("href", route);
        await expect(page.locator("main h1").first()).toBeVisible();
        await expect(
          page.getByText(
            /Consultando indicadores|Consultando comparaciones|Cargando avisos/,
          ),
        ).toHaveCount(0);
      }
      for (const width of [1360, 900, 375]) {
        await page.setViewportSize({ width, height: 800 });
        await page.evaluate(() => window.scrollTo(0, 0));
        await page.screenshot({
          path: resolve(out, route.replace("/", "") + "-" + width + ".png"),
          animations: "disabled",
        });
        const overflow = await page.evaluate(
          () => document.documentElement.scrollWidth - innerWidth,
        );
        if (overflow > 1) problems.push(route + " " + width + " +" + overflow);
        if (width === 375) {
          await click("Abrir menú");
          await expect(page.locator(".shell > nav")).toBeVisible();
          await expect(page.locator(".bottom span")).toBeHidden();
          if (route === "visit") await page.keyboard.press("Escape");
          else if (route === "/orders") await page.mouse.click(340, 200);
          else await click("Cerrar menú");
          await expect(page.locator(".shell > nav")).toBeHidden();
        }
      }
      await page.setViewportSize({ width: 1360, height: 830 });
    }
    expect(await page.evaluate(() => performance.timeOrigin)).toBe(start);
    expect(problems).toEqual([]);
  }
  await click("Cerrar sesión");
  await page.waitForURL("**/login");
  await fill("Correo electrónico", email);
  await fill("Contraseña", password);
  await click("Iniciar sesión");
  await page.waitForURL("**/dashboard", { timeout: 10000 });
  await expect(
    page.getByRole("heading", { name: "Resumen de inspecciones" }),
  ).toBeVisible();
  await expect(page.getByText("Crear empresa")).toHaveCount(0);
  await click("Cerrar sesión");
  await page.waitForURL("**/login");
  expect(errors).toEqual([]);
});

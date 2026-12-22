// Ejecutar desde apps/web con Node. No requiere internet ni un servidor de prueba.
import { chromium } from "playwright";
import { build } from "esbuild";
import {
  mkdirSync,
  writeFileSync,
  existsSync,
  renameSync,
  mkdtempSync,
} from "node:fs";
import { spawn } from "node:child_process";
import { once } from "node:events";
import { resolve, join } from "node:path";
import { createHash } from "node:crypto";

const out = resolve("../../../Cota3D-data/demo/v2");
mkdirSync(out, { recursive: true });
const source = (
  await build({
    entryPoints: ["tools/architecture.mjs"],
    bundle: true,
    write: false,
    format: "iife",
  })
).outputFiles[0].text;
const browser = await chromium.launch({
  args: ["--enable-unsafe-swiftshader"],
});
try {
  for (const [style, code] of ["ALBA", "JARDIN", "PATIO"].entries()) {
    const final = join(out, code);
    if (existsSync(final)) continue;
    const dir = mkdtempSync(join(out, code + "-"));
    const page = await browser.newPage();
    await page.addScriptTag({ content: source });
    const glb = Buffer.from(
      await page.evaluate((s) => window.prepare(s), style),
      "base64",
    );
    writeFileSync(join(dir, "model.glb"), glb);
    const video = spawn(
      "ffmpeg",
      [
        "-v",
        "error",
        "-f",
        "image2pipe",
        "-framerate",
        "20",
        "-c:v",
        "mjpeg",
        "-i",
        "pipe:0",
        "-an",
        "-pix_fmt",
        "yuv420p",
        "-c:v",
        "libvpx-vp9",
        "-deadline",
        "realtime",
        "-cpu-used",
        "4",
        "-threads",
        "4",
        "-crf",
        "23",
        "-b:v",
        "0",
        join(dir, "orbit.webm"),
      ],
      { stdio: ["pipe", "ignore", "inherit"] },
    );
    const done = once(video, "close");
    try {
      for (let i = 0; i < 240; i++) {
        const frame = Buffer.from(
          await page.evaluate((n) => window.frame(n), i),
          "base64",
        );
        if (!i) writeFileSync(join(dir, "preview.jpg"), frame);
        if (!video.stdin.write(frame)) await once(video.stdin, "drain");
      }
    } finally {
      video.stdin.end();
    }
    if ((await done)[0] !== 0) throw Error("Error al codificar el video");
    const result = await page.evaluate(() => window.finish());
    await page.close();
    const sha256 = createHash("sha256").update(glb).digest("hex");
    const videoHash = createHash("sha256")
      .update((await import("node:fs")).readFileSync(join(dir, "orbit.webm")))
      .digest("hex");
    writeFileSync(
      join(dir, "model.json"),
      JSON.stringify({ ...result, sha256, videoHash }),
    );
    renameSync(dir, final);
    console.log(code, result.triangles, glb.length, sha256);
  }
} finally {
  await browser.close();
}

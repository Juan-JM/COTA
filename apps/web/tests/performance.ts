import { writeFileSync } from "node:fs";
import { performance } from "node:perf_hooks";
import type { Page } from "@playwright/test";

type Sample = { endpoint: string; ms: number; status: number };

function percentile(values: number[], fraction: number) {
  if (!values.length) return null;
  const ordered = [...values].sort((a, b) => a - b);
  return (
    Math.round(ordered[Math.ceil(fraction * ordered.length) - 1] * 100) / 100
  );
}

function summary(values: number[]) {
  return {
    count: values.length,
    p50_ms: percentile(values, 0.5),
    p95_ms: percentile(values, 0.95),
    max_ms: percentile(values, 1),
  };
}

async function frames(page: Page) {
  const result = await page.evaluate(
    () =>
      new Promise<{ intervals: number[]; visibility: string }>((resolve) => {
        const intervals: number[] = [];
        let previous: number | null = null;
        let handle = 0;
        const finish = () => {
          cancelAnimationFrame(handle);
          clearTimeout(timer);
          resolve({ intervals, visibility: document.visibilityState });
        };
        function next(timestamp: number) {
          if (previous !== null) intervals.push(timestamp - previous);
          previous = timestamp;
          if (intervals.length >= 60) finish();
          else handle = requestAnimationFrame(next);
        }
        const timer = setTimeout(finish, 5000);
        handle = requestAnimationFrame(next);
      }),
  );
  return { ...summary(result.intervals), visibility: result.visibility };
}

export async function measureRestoredJourney(
  page: Page,
  visitId: string,
  destination: string,
) {
  const org = await page.evaluate(
    () => sessionStorage.getItem("company") ?? "",
  );
  const paths = [
    ["dashboard", "/api/v1/dashboard"],
    ["visit", `/api/v1/visits/${visitId}`],
    ["review", `/api/v1/visits/${visitId}/review`],
    ["orders", "/api/v1/orders"],
    ["notifications", "/api/v1/notifications"],
  ];
  async function sample(index: number): Promise<Sample> {
    const [endpoint, url] = paths[index % paths.length];
    const start = performance.now();
    const response = await page.request.get(url, {
      headers: { "X-Organization": org },
      timeout: 15000,
    });
    await response.body();
    return {
      endpoint,
      ms: performance.now() - start,
      status: response.status(),
    };
  }
  function summarize(samples: Sample[]) {
    return {
      ...summary(samples.map((s) => s.ms)),
      errors: samples.filter((s) => s.status !== 200).length,
      endpoints: Object.fromEntries(
        paths.map(([name]) => [
          name,
          summary(samples.filter((s) => s.endpoint === name).map((s) => s.ms)),
        ]),
      ),
    };
  }
  const idleFrames = frames(page);
  const idle: Sample[] = [];
  for (let i = 0; i < 15; i++) idle.push(await sample(i));
  const idleBrowser = await idleFrames;
  const loadedFrames = frames(page);
  const loaded = (
    await Promise.all(
      Array.from({ length: 4 }, async (_, worker) => {
        const results: Sample[] = [];
        for (let i = 0; i < 15; i++) results.push(await sample(worker + i));
        return results;
      }),
    )
  ).flat();
  const loadedBrowser = await loadedFrames;
  const navigation = await page.evaluate(() => {
    const entry = window.performance.getEntriesByType("navigation")[0] as
      PerformanceNavigationTiming | undefined;
    return {
      navigation_ms: entry?.duration ?? null,
      dom_content_ms: entry?.domContentLoadedEventEnd ?? null,
      first_contentful_paint_ms:
        window.performance.getEntriesByName("first-contentful-paint")[0]
          ?.startTime ?? null,
      viewport: [window.innerWidth, window.innerHeight],
    };
  });
  const origin = await page.evaluate(() => window.performance.timeOrigin);
  const currentVisit = page.url();
  const navStart = performance.now();
  await page.getByRole("link", { name: "Panel", exact: true }).click();
  await page.waitForURL("**/dashboard");
  const dashboardMs = performance.now() - navStart;
  const returnStart = performance.now();
  await page.goBack();
  await page.waitForURL(currentVisit);
  const visitMs = performance.now() - returnStart;
  const sameDocument =
    (await page.evaluate(() => window.performance.timeOrigin)) === origin;
  const report = {
    user_count: 1,
    idle: summarize(idle),
    load: { concurrency: 4, ...summarize(loaded) },
    browser: {
      idle_frames: idleBrowser,
      load_frames: loadedBrowser,
      navigation,
      spa_navigation: {
        dashboard_ms: dashboardMs,
        visit_ms: visitMs,
        same_document: sameDocument,
      },
    },
  };
  writeFileSync(destination, JSON.stringify(report, null, 2), "utf8");
  if (
    report.idle.errors ||
    report.load.errors ||
    !sameDocument ||
    idleBrowser.count < 10 ||
    loadedBrowser.count < 10
  )
    throw new Error(
      "El ensayo de desempeño registró errores o cuadros insuficientes.",
    );
}

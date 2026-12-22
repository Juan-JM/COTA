import { beforeEach, expect, test, vi } from "vitest";

const zone = (group: number, label: string) => ({
  group,
  label,
  samples: [{ pts: 0, box: [group, 2, 3, 4] }],
});
const preview = { seconds: 1, regions: [zone(0, "crack"), zone(1, "stain")] };
const server: { media_id: string; zone_key: string; restored_at: null }[] = [];
let store: Record<string, string> = {};
let offline = false;

vi.mock("../../shared/client", () => ({
  organization: () => "org",
  api: async (path: string) =>
    path.endsWith("/quality")
      ? [{ media_id: "m", result: { width: 10, height: 10, preview } }]
      : server,
  request: async (_: string, body: { media_id: string; zone_key: string }) => {
    if (offline) throw new Error("sin conexión");
    server.push({ ...body, restored_at: null });
    return { json: async () => server };
  },
}));
const { included, omitKey, groupKey } = await import("./suggestions");
const labels = async (user?: string) =>
  (await included("/visits/v", [{ id: "m" } as never], user)).map(
    (z) => z.zone.label,
  );

beforeEach(() => {
  server.length = 0;
  store = {};
  offline = false;
  vi.stubGlobal("localStorage", {
    getItem: (k: string) => store[k] ?? null,
    setItem: (k: string, v: string) => (store[k] = v),
    removeItem: (k: string) => delete store[k],
  });
});

test("una zona quitada en el servidor no entra al cierre en otro navegador", async () => {
  server.push({
    media_id: "m",
    zone_key: groupKey(preview.regions[0]),
    restored_at: null,
  });
  expect(await labels("otro")).toEqual(["stain"]);
});

test("sube el descarte que solo estaba en el navegador", async () => {
  const key = omitKey("u", "m", preview);
  store[key] = JSON.stringify([groupKey(preview.regions[1])]);
  offline = true;
  expect(await labels("u")).toEqual(["crack"]);
  expect(store[key]).toBeDefined();
  offline = false;
  expect(await labels("u")).toEqual(["crack"]);
  expect(store[key]).toBeUndefined();
  expect(await labels("otro")).toEqual(["crack"]);
});

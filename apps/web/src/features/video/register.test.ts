import { expect, test, vi } from "vitest";

type Sent = { decision: string; classification: string | null };
const marks = [
  { id: "a", media_id: "m", pts: 0, box: [1, 1, 2, 2], label: "Ventana rota" },
  { id: "b", media_id: "m", pts: 0, box: [5, 5, 2, 2], label: "Pintura caída" },
];
const decided: Record<string, Sent> = {};

vi.mock("../../shared/client", () => ({
  organization: () => "org",
  api: async (path: string, body?: Sent) => {
    if (path.endsWith("/annotations")) return marks;
    if (path.endsWith("/review"))
      return {
        version: 1,
        groups: marks.map((m) => ({
          id: "g" + m.id,
          review: null,
          evidences: [{ id: m.id }],
        })),
      };
    decided[path.split("/").at(-1)!] = body!;
    return {};
  },
}));
const { register, markKey, classify } = await import("./suggestions");

test("lo marcado se confirma y lo desmarcado se descarta", async () => {
  await register(
    "/visits/v",
    { zones: [], excluded: [], omitted: new Set(["m/" + markKey("b")]) },
    () => {},
  );
  expect(decided.ga).toMatchObject({
    decision: "confirmed",
    classification: "glass",
  });
  expect(decided.gb).toMatchObject({
    decision: "discarded",
    classification: null,
  });
  expect(classify("Sin puerta")).toBe("other");
});

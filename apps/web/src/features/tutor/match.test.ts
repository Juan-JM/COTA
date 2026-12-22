import { describe, expect, it } from "vitest";
import { allowed, screenOf, topics } from "./knowledge";
import { MAYBE, intent, search } from "./match";

describe("tutor", () => {
  it.each([
    ["¿Cómo registro un edificio?", "building-new"],
    ["quiero agregar una fachada", "sector-new"],
    ["como creo una visita", "inspection-new"],
    ["¿cómo subo las fotos del dron?", "upload"],
    ["la IA marcó algo que no es un daño", "review"],
    ["quiero marcar una grieta a mano", "annotate"],
    ["cómo apruebo la visita", "close-visit"],
    ["necesito el PDF", "report"],
    ["asignar una reparación a un técnico", "order-new"],
    ["invitar un usuario", "invite"],
    ["olvidé mi clave", "recover"],
    ["¿qué es la recurrencia?", "concept-metrics"],
    ["como hago zoom", "zoom"],
    ["ver el riesgo del edificio", "forecast"],
  ])("%s", (question, id) => {
    const [best] = search(question);
    expect(best?.topic.id).toBe(id);
    expect(best.score).toBeGreaterThanOrEqual(MAYBE);
  });

  it("no responde preguntas ajenas a la aplicación", () => {
    for (const q of ["cuál es la capital de Francia", "recétame una sopa"])
      expect(search(q)[0]?.score ?? 0).toBeLessThan(MAYBE);
  });

  it("reconoce saludos y preguntas sobre la pantalla", () => {
    expect(intent("Hola")).toBe("greeting");
    expect(intent("¿qué hago ahora?")).toBe("next");
    expect(intent("¿Qué puedo hacer aquí?")).toBe("here");
    expect(intent("¿dónde está la campana?")).toBe("where");
    expect(intent("¿qué hago si la foto sale borrosa?")).toBe("question");
  });

  it("respeta los roles y la pantalla", () => {
    expect(allowed("inspector", ["owner"])).toBe(false);
    expect(allowed("manage", ["admin"])).toBe(true);
    expect(screenOf("inspections", "abc")).toBe("inspection");
    expect(screenOf("inspections", "new")).toBe("inspections");
  });

  it("cada tema tiene un identificador único", () => {
    expect(new Set(topics.map((t) => t.id)).size).toBe(topics.length);
  });
});

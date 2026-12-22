import { expect, it } from "vitest";
import { nearest, region } from "./coordinates";
it("conserva el cuadro con tiempos irregulares", () => {
  expect(nearest([0, 0.017, 0.11, 0.14], 0.109)).toBe(1);
  expect(nearest([0, 0.017, 0.11, 0.14], 0.11)).toBe(2);
});
it("limita la lupa al borde original", () =>
  expect(region(1, 1, 1920, 1080, 4)).toEqual([1760, 990, 160, 90]));

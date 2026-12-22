/** Lectura de lo que hay en pantalla para señalar el elemento correcto. */
import type { Step } from "./knowledge";
import { normalize } from "./match";

const CONTROLS = "button, a[href], summary, [role=tab], select, textarea, input, label";

export function isVisible(el: Element) {
  if (el.closest(".tutor-layer, .tutor-panel, .tutor-fab, [hidden], [inert]")) return false;
  const rect = el.getBoundingClientRect();
  if (!rect.width || !rect.height) return false;
  const style = getComputedStyle(el);
  if (style.visibility === "hidden" || style.display === "none") return false;
  // El menú plegado del teléfono está dibujado pero fuera de la ventana.
  return rect.right > 0 && rect.left < document.documentElement.clientWidth;
}

/** Con un diálogo abierto solo se puede tocar lo que está dentro. */
export const openDialog = () => document.querySelector<HTMLDialogElement>("dialog[open]");

function textOf(el: Element) {
  return normalize(
    el.getAttribute("aria-label") ||
      (el as HTMLElement).innerText ||
      el.getAttribute("title") ||
      el.getAttribute("placeholder") ||
      "",
  );
}

function byLabel(label: string, root: ParentNode) {
  const wanted = normalize(label);
  let partial: Element | undefined;
  for (const el of root.querySelectorAll(CONTROLS)) {
    if (!isVisible(el)) continue;
    const text = textOf(el);
    if (text === wanted) return el;
    if (!partial && text.startsWith(wanted + " ")) partial = el;
  }
  return partial;
}

export function find(step: Step): Element | null {
  const root: ParentNode = openDialog() ?? document;
  if (step.target) {
    for (const el of root.querySelectorAll(step.target)) if (isVisible(el)) return el;
    // En pantallas angostas el menú está plegado: primero hay que abrirlo.
    if (step.target.startsWith("#main-menu")) {
      const toggle = document.querySelector("[aria-controls='main-menu']");
      if (toggle && isVisible(toggle)) return toggle;
    }
  }
  return step.label ? (byLabel(step.label, root) ?? null) : null;
}

/** El control que la pregunta nombra: «¿dónde está Descargar CSV?». */
export function namedControl(question: string) {
  const asked = ` ${normalize(question)} `;
  let best: { el: Element; label: string; size: number } | undefined;
  for (const el of (openDialog() ?? document).querySelectorAll<HTMLElement>(CONTROLS)) {
    if (!isVisible(el)) continue;
    const text = textOf(el);
    if (text.length < 4 || text.length <= (best?.size ?? 0) || !asked.includes(` ${text} `)) continue;
    const label = (el.getAttribute("aria-label") || el.innerText || el.title).trim();
    best = { el, label: label.split("\n")[0].slice(0, 60), size: text.length };
  }
  return best;
}

/** Indicación del propio flujo de la inspección abierta. */
export function nextAction() {
  const text = document.querySelector<HTMLElement>(".flow-steps p")?.innerText;
  return text?.replace(/^qué hacer ahora:\s*/i, "").trim();
}

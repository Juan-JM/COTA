/**
 * Recorrido guiado: oscurece la pantalla, deja a la vista el elemento de cada
 * paso y lo explica. Nunca bloquea la aplicación: la persona toca el botón real
 * y el recorrido avanza solo.
 */
import { go } from "../../shared/navigation";
import type { Step } from "./knowledge";
import { find, openDialog } from "./page";

const WAIT_MS = 4000;
const GAP = 14;
const PAD = 6;

export class Tour {
  private steps: Step[] = [];
  private index = -1;
  private target: Element | null = null;
  private since = 0;
  private frame = 0;
  private advance = 0;
  private layer?: HTMLDivElement;

  constructor(
    private speak: (text: string) => void,
    private onEnd: () => void,
  ) {}

  get active() {
    return this.index >= 0;
  }

  start(steps: Step[]) {
    this.end();
    if (!steps.length) return;
    this.steps = steps;
    const layer = document.createElement("div");
    layer.className = "tutor-layer";
    layer.innerHTML = `
      <div class="tutor-spot" hidden></div>
      <div class="tutor-card" role="dialog" aria-label="Recorrido guiado" aria-live="polite">
        <header><strong>Tutor</strong><small></small>
          <button type="button" data-act="close" aria-label="Terminar el recorrido">×</button></header>
        <p class="tutor-say"></p>
        <p class="tutor-hint"></p>
        <footer><button type="button" data-act="back">Atrás</button>
          <button type="button" data-act="next">Siguiente</button></footer>
      </div>`;
    layer.addEventListener("click", (event) => {
      event.stopPropagation();
      const act = (event.target as HTMLElement).dataset.act;
      if (act === "close") this.end();
      if (act === "back") this.show(this.index - 1);
      if (act === "next") this.show(this.index + 1);
    });
    this.layer = layer;
    document.body.append(layer);
    document.addEventListener("click", this.onClick, true);
    window.addEventListener("keydown", this.onKey, true);
    this.show(0);
    this.frame = requestAnimationFrame(this.loop);
  }

  end = () => {
    if (!this.active) return;
    this.index = -1;
    cancelAnimationFrame(this.frame);
    clearTimeout(this.advance);
    this.advance = 0;
    document.removeEventListener("click", this.onClick, true);
    window.removeEventListener("keydown", this.onKey, true);
    this.layer?.remove();
    this.layer = undefined;
    this.onEnd();
  };

  private element<T extends Element = HTMLElement>(selector: string) {
    return this.layer!.querySelector(selector) as unknown as T;
  }

  private show(index: number) {
    if (index < 0 || !this.active && this.index !== -1) return;
    if (index >= this.steps.length) return this.end();
    const forward = index > this.index;
    this.index = index;
    this.target = null;
    this.since = Date.now();
    clearTimeout(this.advance);
    this.advance = 0;
    const step = this.steps[index];
    // Los pasos dentro de una página concreta llevan allí si todavía no se está.
    if (forward && step.path && location.pathname !== step.path && !find(step)) go(step.path);
    this.element(".tutor-say").textContent = step.say;
    this.element(".tutor-hint").textContent = "";
    this.element("small").textContent =
      this.steps.length > 1 ? `Paso ${index + 1} de ${this.steps.length}` : "";
    this.element<HTMLButtonElement>("[data-act=back]").hidden = index === 0;
    this.element("[data-act=next]").textContent =
      index === this.steps.length - 1 ? "Entendido" : "Siguiente";
    this.speak(step.say);
  }

  private loop = () => {
    if (!this.layer) return;
    const step = this.steps[this.index];
    // Un diálogo modal deja inerte el resto: el recorrido se muda dentro de él.
    const host = openDialog() ?? document.body;
    if (this.layer.parentElement !== host) host.append(this.layer);
    if (!this.target?.isConnected || !this.target.getClientRects().length) {
      this.target = find(step);
      if (this.target) {
        this.target.scrollIntoView({ block: "center", inline: "nearest" });
        this.element(".tutor-hint").textContent =
          this.index < this.steps.length - 1 ? "Tócalo y seguimos con lo que sigue." : "";
      } else if (Date.now() - this.since > WAIT_MS) {
        this.element(".tutor-hint").textContent =
          "Todavía no lo veo en pantalla. Puede depender del estado del trabajo, de tus datos o de tu rol. Completa este paso y pulsa Siguiente.";
      }
    }
    this.place();
    this.frame = requestAnimationFrame(this.loop);
  };

  private place() {
    const spot = this.element(".tutor-spot");
    const card = this.element(".tutor-card");
    const width = document.documentElement.clientWidth;
    const height = window.innerHeight;
    const box = card.getBoundingClientRect();
    const clamp = (value: number, max: number) => Math.max(12, Math.min(value, max - 12));
    spot.hidden = !this.target;
    if (!this.target) {
      card.style.left = `${clamp(width - box.width - 20, width - box.width)}px`;
      card.style.top = `${clamp(height - box.height - 96, height - box.height)}px`;
      return;
    }
    const rect = this.target.getBoundingClientRect();
    Object.assign(spot.style, {
      top: `${rect.top - PAD}px`,
      left: `${rect.left - PAD}px`,
      width: `${rect.width + PAD * 2}px`,
      height: `${rect.height + PAD * 2}px`,
    });
    let left = rect.left + rect.width / 2 - box.width / 2;
    let top: number;
    if (height - rect.bottom - GAP >= box.height) top = rect.bottom + GAP;
    else if (rect.top - GAP >= box.height) top = rect.top - GAP - box.height;
    else {
      top = height - box.height - 12;
      if (width - rect.right - GAP >= box.width) left = rect.right + GAP;
      else if (rect.left - GAP >= box.width) left = rect.left - GAP - box.width;
    }
    card.style.left = `${clamp(left, width - box.width)}px`;
    card.style.top = `${clamp(top, height - box.height)}px`;
  }

  private onClick = (event: MouseEvent) => {
    if (this.advance || !this.target?.contains(event.target as Node)) return;
    if (this.index === this.steps.length - 1) {
      this.advance = window.setTimeout(this.end, 300);
      return;
    }
    // El botón del menú solo despliega: el mismo paso señala luego el enlace.
    if (this.target.getAttribute("aria-controls") === "main-menu") {
      this.target = null;
      return;
    }
    // Escribir o elegir en un campo no completa el paso.
    if (this.target.matches("input, select, textarea, fieldset, form")) return;
    this.advance = window.setTimeout(() => this.show(this.index + 1), 500);
  };

  private onKey = (event: KeyboardEvent) => {
    if (event.key !== "Escape") return;
    // Escape cierra el recorrido sin cerrar el formulario que está debajo.
    event.preventDefault();
    event.stopPropagation();
    this.end();
  };
}

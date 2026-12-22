/** Voz local es_MX (Piper) para las respuestas y escucha del navegador a pedido. */
import { request } from "../../shared/client";

type Recognition = {
  lang: string;
  interimResults: boolean;
  onresult: ((event: { results: ArrayLike<ArrayLike<{ transcript: string }>> }) => void) | null;
  onerror: ((event: { error: string }) => void) | null;
  onend: (() => void) | null;
  start(): void;
  stop(): void;
  abort(): void;
};

const Constructor = (window as never as Record<string, new () => Recognition>);
const Engine = Constructor.SpeechRecognition ?? Constructor.webkitSpeechRecognition;

export const canListen = !!Engine;

let turn = 0;
let audio: HTMLAudioElement | undefined;

export async function speak(text: string) {
  silence();
  const current = turn;
  const clean = text.replace(/[«»]/g, "").replace(/✕/g, "la equis").replace(/^\d+\.\s*/, "").slice(0, 600);
  if (!clean) return;
  try {
    const response = await request("/help/speech", { text: clean });
    const url = URL.createObjectURL(await response.blob());
    if (current !== turn) return URL.revokeObjectURL(url);
    audio = new Audio(url);
    audio.onended = () => URL.revokeObjectURL(url);
    await audio.play();
  } catch {
    // Sin la voz local, o si el navegador no la deja sonar, habla el navegador.
    if (current === turn) browserVoice(clean);
  }
}

function browserVoice(text: string) {
  if (!("speechSynthesis" in window)) return;
  const utterance = new SpeechSynthesisUtterance(text);
  const spanish = window.speechSynthesis.getVoices().filter((v) => v.lang.startsWith("es"));
  // Una voz instalada en el equipo no envía el texto a ningún servicio.
  utterance.voice = spanish.find((v) => v.localService) ?? spanish[0] ?? null;
  utterance.lang = utterance.voice?.lang ?? "es-MX";
  window.speechSynthesis.speak(utterance);
}

export function silence() {
  turn++;
  audio?.pause();
  audio = undefined;
  if ("speechSynthesis" in window) window.speechSynthesis.cancel();
}

/** Devuelve cómo detener la escucha. */
export function listen(on: {
  text: (partial: string) => void;
  done: (final: string) => void;
  error: (message: string) => void;
}) {
  if (!Engine) return () => {};
  silence();
  const recognition = new Engine();
  recognition.lang = "es-ES";
  recognition.interimResults = true;
  let heard = "";
  recognition.onresult = (event) => {
    heard = Array.from(event.results, (r) => r[0].transcript).join(" ");
    on.text(heard);
  };
  recognition.onerror = ({ error }) => {
    if (error === "aborted" || error === "no-speech") return;
    on.error(
      error === "not-allowed"
        ? "No tengo permiso para usar el micrófono. Actívalo en el navegador o escribe tu pregunta."
        : "No pude escucharte. Escribe tu pregunta.",
    );
  };
  recognition.onend = () => on.done(heard.trim());
  recognition.start();
  return () => recognition.stop();
}

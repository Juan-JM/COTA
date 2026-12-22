/**
 * Tutor: enseña a usar la aplicación. Responde por escrito o por voz y recorre
 * la pantalla señalando cada botón. Solo enseña: no modifica datos.
 */
import { useEffect, useRef, useState } from "react";
import {
  CircleHelp,
  Mic,
  RotateCcw,
  Send,
  Square,
  Volume2,
  VolumeX,
  X,
} from "lucide-react";
import { api } from "../../shared/client";
import {
  allowed,
  needText,
  screenOf,
  screens,
  topics,
  type Screen,
  type Step,
  type Topic,
} from "./knowledge";
import { MAYBE, SURE, intent, search } from "./match";
import { find, namedControl, nextAction } from "./page";
import { Tour } from "./tour";
import { canListen, listen, silence, speak } from "./voice";
import "./tutor.css";

type Message = {
  from: "user" | "tutor";
  text: string;
  steps?: Step[];
  suggestions?: string[];
};

type Reply = Omit<Message, "from">;

const byId = (id: string) => topics.find((t) => t.id === id);

const GREETING =
  "Hola, soy tu tutor. Pregúntame cómo hacer algo y te lo señalo en la pantalla.";

function read<T>(storage: Storage, key: string, fallback: T): T {
  try {
    return JSON.parse(storage.getItem(key) ?? "null") ?? fallback;
  } catch {
    return fallback;
  }
}

function suggested(screen: Screen) {
  const here = topics.filter((t) => t.screens?.includes(screen)).map((t) => t.id);
  return [...new Set([...here, "start"])].slice(0, 4);
}

function teach(topic: Topic, roles: string[]): Reply {
  if (!allowed(topic.need, roles) && topic.need)
    return {
      text: `${topic.answer} Con tu rol actual no puedes hacerlo: lo hace alguien con rol de ${needText[topic.need]}.`,
    };
  return { text: topic.answer, steps: topic.steps };
}

function describe(screen: Screen): Reply {
  const info = screens[screen];
  const tour = info.tour.filter((step) => find(step));
  return {
    text: `Estás en «${info.name}»: ${info.about}.`,
    steps: tour.length ? tour : undefined,
  };
}

/** Lo que se puede responder sin consultar al modelo. */
function local(question: string, screen: Screen, roles: string[]): Reply | undefined {
  const kind = intent(question);
  if (kind === "greeting") return { text: GREETING, suggestions: suggested(screen) };
  if (kind === "thanks") return { text: "Cuando quieras. Aquí estoy si surge otra duda." };
  if (kind === "here") return describe(screen);
  if (kind === "next") {
    const next = nextAction();
    if (next) return { text: next, steps: [{ say: next, target: ".flow-steps" }] };
    return { ...describe(screen), suggestions: suggested(screen) };
  }
  if (kind === "where") {
    const control = namedControl(question);
    if (control)
      return {
        text: `Te muestro «${control.label}».`,
        steps: [{ say: `Aquí está «${control.label}».`, label: control.label }],
      };
  }
  const [best] = search(question, screen);
  return best && best.score >= SURE ? teach(best.topic, roles) : undefined;
}

export function Tutor({ page, id, roles = [] }: { page: string; id?: string; roles?: string[] }) {
  const screen = screenOf(page, id);
  const signedIn = !["login", "register", "recover"].includes(screen);
  const [open, setOpen] = useState(() => read(sessionStorage, "tutor-open", false));
  const [messages, setMessages] = useState<Message[]>(() =>
    read(sessionStorage, "tutor-chat", []),
  );
  const [draft, setDraft] = useState("");
  const [busy, setBusy] = useState(false);
  const [listening, setListening] = useState(false);
  const [muted, setMuted] = useState(() => read(localStorage, "tutor-muted", false));
  const [touring, setTouring] = useState(false);
  const mutedRef = useRef(muted);
  mutedRef.current = muted;
  const stopListening = useRef<() => void>(undefined);
  const turn = useRef(0);
  const body = useRef<HTMLDivElement>(null);
  const input = useRef<HTMLInputElement>(null);
  const tour = useRef<Tour>(undefined);
  const say = (text: string) => {
    if (!mutedRef.current) speak(text);
  };

  useEffect(() => {
    tour.current = new Tour(say, () => {
      silence();
      setTouring(false);
    });
    return () => {
      tour.current?.end();
      stopListening.current?.();
      silence();
      turn.current++;
    };
  }, []);
  useEffect(() => {
    sessionStorage.setItem("tutor-chat", JSON.stringify(messages.slice(-30)));
    sessionStorage.setItem("tutor-open", JSON.stringify(open));
    body.current?.scrollTo({ top: body.current.scrollHeight });
  }, [messages, open, busy]);

  function walk(steps: Step[]) {
    setOpen(false);
    setTouring(true);
    tour.current?.start(steps);
  }

  function answer(reply: Reply) {
    setMessages((list) => [...list, { from: "tutor", ...reply }]);
    if (reply.steps) walk(reply.steps);
    else say(reply.text);
  }

  async function interpret(question: string): Promise<Reply> {
    const matches = search(question, screen);
    if (signedIn) {
      try {
        const previous = messages.filter((m) => m.from === "user").slice(-2).map((m) => m.text);
        const { topic } = await api<{ topic: string | null }>("/help/interpret", {
          question,
          screen: screens[screen].name,
          previous,
          topics: topics.map((t) => ({ id: t.id, title: t.title })),
        });
        const found = topic ? byId(topic) : undefined;
        if (found) return teach(found, roles);
      } catch {
        // Sin modelo local disponible se responde con la guía.
      }
    }
    if (matches[0] && matches[0].score >= MAYBE) return teach(matches[0].topic, roles);
    const close = matches.slice(0, 3).map((m) => m.topic.id);
    return {
      text: "No estoy seguro de haber entendido. Prueba con otras palabras o elige uno de estos temas.",
      suggestions: close.length ? close : suggested(screen),
    };
  }

  async function ask(text: string) {
    const question = text.trim();
    if (!question || busy) return;
    tour.current?.end();
    silence();
    setDraft("");
    setMessages((list) => [...list, { from: "user", text: question }]);
    const quick = local(question, screen, roles);
    if (quick) return answer(quick);
    const current = ++turn.current;
    setBusy(true);
    const reply = await interpret(question);
    if (current !== turn.current) return;
    setBusy(false);
    answer(reply);
  }

  function pick(topicId: string) {
    const topic = byId(topicId)!;
    setMessages((list) => [...list, { from: "user", text: topic.title }]);
    answer(teach(topic, roles));
  }

  function microphone() {
    if (listening) return stopListening.current?.();
    setListening(true);
    stopListening.current = listen({
      text: setDraft,
      done: (heard) => {
        setListening(false);
        if (heard) void asking.current(heard);
      },
      error: (text) => answer({ text }),
    });
  }
  // La escucha termina después: necesita la conversación de ese momento.
  const asking = useRef(ask);
  asking.current = ask;

  function reset() {
    tour.current?.end();
    silence();
    turn.current++;
    setBusy(false);
    setMessages([]);
  }

  function close() {
    stopListening.current?.();
    silence();
    setOpen(false);
  }

  return (
    <>
      {!open && !touring && (
        <button type="button" className="tutor-fab" onClick={() => setOpen(true)}>
          <CircleHelp size={20} aria-hidden="true" />
          <span>Tutor</span>
        </button>
      )}
      {open && (
        <section
          className="tutor-panel"
          aria-label="Tutor de la aplicación"
          onKeyDown={(e) => e.key === "Escape" && close()}
        >
          <header>
            <div>
              <strong>Tutor</strong>
              <small role="status">
                {listening ? "Te escucho…" : busy ? "Pensando…" : "Aprende a usar COTA"}
              </small>
            </div>
            <button type="button" aria-label="Conversación nueva" title="Conversación nueva" onClick={reset}>
              <RotateCcw size={16} />
            </button>
            <button
              type="button"
              aria-label={muted ? "Activar la voz" : "Silenciar la voz"}
              title={muted ? "Activar la voz" : "Silenciar la voz"}
              aria-pressed={muted}
              onClick={() => {
                localStorage.setItem("tutor-muted", JSON.stringify(!muted));
                setMuted(!muted);
                silence();
              }}
            >
              {muted ? <VolumeX size={16} /> : <Volume2 size={16} />}
            </button>
            <button type="button" aria-label="Cerrar tutor" onClick={close}>
              <X size={18} />
            </button>
          </header>
          <div className="tutor-body" ref={body} aria-live="polite">
            <p className="tutor-bubble">{GREETING}</p>
            {messages.map((m, i) => (
              <div key={i} className={"tutor-bubble" + (m.from === "user" ? " mine" : "")}>
                <p>{m.text}</p>
                {m.steps && (
                  <>
                    {m.steps.length > 1 && (
                      <ol>
                        {m.steps.map((s) => (
                          <li key={s.say}>{s.say.replace(/^\d+\.\s*/, "")}</li>
                        ))}
                      </ol>
                    )}
                    <button type="button" onClick={() => walk(m.steps!)}>
                      Enséñame en pantalla
                    </button>
                  </>
                )}
                {m.suggestions?.map((s) => (
                  <button type="button" key={s} onClick={() => pick(s)}>
                    {byId(s)?.title}
                  </button>
                ))}
              </div>
            ))}
            {busy && <p className="tutor-bubble">Buscando en la guía…</p>}
          </div>
          <div className="tutor-chips" aria-label="Sugerencias">
            <button type="button" onClick={() => void ask("¿Qué puedo hacer aquí?")}>
              ¿Qué puedo hacer aquí?
            </button>
            {screen === "inspection" && (
              <button type="button" onClick={() => void ask("¿Qué hago ahora?")}>
                ¿Qué hago ahora?
              </button>
            )}
            {suggested(screen).map((s) => (
              <button type="button" key={s} onClick={() => pick(s)}>
                {byId(s)!.title}
              </button>
            ))}
          </div>
          <form
            onSubmit={(e) => {
              e.preventDefault();
              void ask(draft);
            }}
          >
            {canListen && (
              <button
                type="button"
                aria-label={listening ? "Dejar de escuchar" : "Preguntar por voz"}
                title="El reconocimiento de voz del navegador puede enviar el audio a su proveedor"
                onClick={microphone}
              >
                {listening ? <Square size={16} /> : <Mic size={16} />}
              </button>
            )}
            <input
              ref={input}
              autoFocus
              value={draft}
              maxLength={300}
              placeholder="¿Qué quieres aprender?"
              aria-label="Pregunta para el tutor"
              onChange={(e) => setDraft(e.target.value)}
            />
            <button type="submit" aria-label="Enviar" disabled={busy || !draft.trim()}>
              <Send size={16} />
            </button>
          </form>
        </section>
      )}
    </>
  );
}

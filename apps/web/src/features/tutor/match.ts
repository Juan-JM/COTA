/** Búsqueda local del tema que responde una pregunta. Funciona sin modelo ni red. */
import { topics, type Screen, type Topic } from "./knowledge";

const STOP = new Set(
  (
    "a al algo como con cual cuando de del donde el ella en es esa ese eso esta este esto hacer hace hago " +
    "la las le lo los me mi mis o para pero por porque puedo puede que quiero se si sin sobre su sus te " +
    "tengo tiene tu un una uno unos unas y ya yo ver ahora aqui necesito favor porfa ayuda ayudame " +
    "ensename explicame dime muestrame sirve funciona significa app aplicacion sistema programa"
  ).split(" "),
);

/** Palabras que la gente usa para lo mismo. */
const SAME: Record<string, string> = {};
for (const group of [
  "crear creo creas crea registrar registro nuevo nueva agregar agrego anadir anado alta creacion",
  "editar edito modificar modifico cambiar cambio corregir corrijo actualizar",
  "eliminar elimino borrar borro quitar quito remover archivar descartar descarto desmarcar",
  "subir subo cargar cargo importar adjuntar adjunto carga",
  "inmueble edificio propiedad casa torre",
  "inspeccion visita revision",
  "foto fotografia imagen captura video archivo",
  "hallazgo dano deteccion fisura grieta falla defecto",
  "informe reporte pdf csv",
  "orden reparacion reparar arreglar arreglo intervencion mantenimiento",
  "miembro usuario persona colaborador tecnico empleado",
  "invitar invito invitacion",
  "panel dashboard indicador grafico estadistica",
  "pronostico prediccion riesgo",
  "aviso notificacion alerta campana",
  "contrasena clave password",
  "analizar analisis analizo detectar",
  "cerrar cierro cierre aprobar apruebo finalizar terminar",
  "descargar descargo exportar exporto bajar generar genero",
  "zoom acercar ampliar lupa amplio",
]) {
  const [first, ...rest] = group.split(" ");
  for (const word of [first, ...rest]) SAME[word] = first;
}

export function normalize(text: string) {
  return text
    .toLowerCase()
    .normalize("NFD")
    .replace(/[\u0300-\u036f]/g, "")
    .replace(/[^a-z0-9]+/g, " ")
    .trim();
}

function canonical(word: string) {
  if (SAME[word]) return SAME[word];
  for (const cut of [word.replace(/es$/, ""), word.replace(/s$/, "")])
    if (cut.length > 2 && SAME[cut]) return SAME[cut];
  return word.length > 4 ? word.replace(/s$/, "") : word;
}

export function words(text: string) {
  return [
    ...new Set(
      normalize(text)
        .split(" ")
        .filter((w) => w && !STOP.has(w))
        .map(canonical),
    ),
  ];
}

const index = topics.map((topic) => ({
  topic,
  phrases: [topic.title, ...topic.ask].map(words).filter((p) => p.length),
}));

const frequency = new Map<string, number>();
for (const { phrases } of index)
  for (const word of new Set(phrases.flat())) frequency.set(word, (frequency.get(word) ?? 0) + 1);

const weight = (word: string) => Math.log(1 + index.length / (frequency.get(word) ?? 1));
const total = (list: string[]) => list.reduce((sum, w) => sum + weight(w), 0);

export type Match = { topic: Topic; score: number };

/** Temas ordenados por parecido; 1 es una coincidencia exacta. */
export function search(question: string, screen?: Screen): Match[] {
  const query = words(question);
  if (!query.length) return [];
  return index
    .map(({ topic, phrases }) => {
      const best = Math.max(
        ...phrases.map((phrase) => {
          const shared = query.filter((w) => phrase.includes(w));
          return shared.length ? total(shared) / Math.sqrt(total(query) * total(phrase)) : 0;
        }),
      );
      // La pantalla desempata entre temas parecidos; no inventa coincidencias.
      const here = best && screen && topic.screens?.includes(screen) ? 0.04 : 0;
      return { topic, score: best + here };
    })
    .filter((m) => m.score > 0)
    .sort((a, b) => b.score - a.score);
}

/** Desde aquí la respuesta local se da sin consultar al modelo. */
export const SURE = 0.6;
/** Por debajo no se ofrece como respuesta, solo como sugerencia. */
export const MAYBE = 0.42;

export type Intent = "greeting" | "thanks" | "next" | "here" | "where" | "question";

export function intent(question: string): Intent {
  const q = normalize(question);
  if (/^(hola|buenas|buenos dias|buenas tardes|buenas noches|que tal|hey)( tutor)?$/.test(q))
    return "greeting";
  if (/^(muchas )?gracias\b|^(ok|listo|perfecto|entendido)$/.test(q)) return "thanks";
  if (/\b(que (hago|sigue|toca|debo hacer)( ahora| despues| aqui)?|y ahora que|siguiente paso|que falta)$/.test(q))
    return "next";
  if (/\b(que (puedo|se puede) hacer (aqui|en esta)|que es esta (pantalla|pagina|vista)|explica(me)? (esta|la) (pantalla|pagina|vista)|donde estoy|que hay aqui)\b/.test(q))
    return "here";
  if (/^(donde (esta|queda|encuentro|veo)|senala|ubica)/.test(q)) return "where";
  return "question";
}

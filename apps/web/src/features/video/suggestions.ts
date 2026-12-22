import { api, organization, request, type Media } from "../../shared/client";

// Los hallazgos de la IA van incluidos salvo que el inspector los quite.
export type Zone = {
  group: number;
  label: string;
  severity?: string;
  note?: string;
  samples: { pts: number; box: number[] }[];
};
type Capture = {
  media_id: string;
  result: {
    width: number;
    height: number;
    preview?: {
      version?: string;
      seconds: number;
      regions: Zone[];
    };
  };
};
type Mark = {
  id: string;
  media_id: string;
  pts: number;
  box: number[];
  label: string;
};
type Summary = {
  version: number;
  groups: {
    id: string;
    review?: { decision: string; reason: string } | null;
    evidences: { id: string }[];
  }[];
};

export type Dismissal = {
  media_id: string;
  zone_key: string;
  created_at: string;
  restored_at: string | null;
};
type Previewed = {
  media_id: string;
  preview: { version?: string; seconds: number; regions: Zone[] };
};

/** Clave con la que versiones anteriores guardaban el descarte en el navegador. */
export const omitKey = (
  user: string,
  media: string,
  preview: { version?: string; seconds: number },
) =>
  [
    "cota",
    "omit",
    organization(),
    user,
    media,
    preview.version,
    preview.seconds,
  ].join("/");

export function groupKey(r: Zone) {
  const first = r.samples[0];
  return [r.group, r.label, first.pts, ...first.box].join(":");
}
export function readDismissed(key: string): string[] {
  try {
    const stored = JSON.parse(localStorage.getItem(key) ?? "[]");
    return Array.isArray(stored)
      ? stored.filter((x) => typeof x === "string")
      : [];
  } catch {
    return [];
  }
}
export function forgetDismissed(key: string, zone: string) {
  const rest = readDismissed(key).filter((x) => x !== zone);
  if (rest.length) localStorage.setItem(key, JSON.stringify(rest));
  else localStorage.removeItem(key);
}
export const setDismissed = (
  path: string,
  media_id: string,
  zone_key: string,
  dismissed: boolean,
) =>
  request(
    path + "/dismissals",
    { media_id, zone_key, dismissed },
    "PATCH",
  ).then((r) => r.json() as Promise<Dismissal[]>);
export const dismissedId = (media: string, zone: string) => media + "/" + zone;

/**
 * Zonas quitadas de la visita, con su fecha. Con `user` (un inspector) sube al
 * servidor lo que todavía esté guardado solo en este navegador.
 */
export async function dismissals(
  path: string,
  captures: Previewed[],
  user?: string,
) {
  const rows = await api<Dismissal[]>(path + "/dismissals");
  const found = new Map(
    rows
      .filter((r) => !r.restored_at)
      .map((r) => [dismissedId(r.media_id, r.zone_key), r.created_at]),
  );
  for (const { media_id, preview } of user ? captures : []) {
    const key = omitKey(user!, media_id, preview);
    const local = readDismissed(key);
    if (!local.length) continue;
    const zones = preview.regions.map(groupKey);
    try {
      for (const zone of local.filter((z) => zones.includes(z)))
        await setDismissed(path, media_id, zone, true);
      localStorage.removeItem(key);
    } catch {
      // Se reintentará; mientras tanto siguen quitadas en este navegador.
    }
    for (const zone of local) found.set(dismissedId(media_id, zone), "");
  }
  return found;
}
export function clipBox(
  [x, y, w, h]: number[],
  size: { width: number; height: number },
) {
  const left = Math.max(0, x),
    top = Math.max(0, y);
  return [
    left,
    top,
    Math.min(size.width, x + w) - left,
    Math.min(size.height, y + h) - top,
  ];
}
const sameMark = (
  mark: Mark,
  media: string,
  pts: number,
  box: number[],
  label: string,
) =>
  mark.media_id === media &&
  mark.pts === pts &&
  mark.label === label &&
  mark.box.every((n, i) => Math.abs(n - box[i]) <= 2);

/** Identidad de una anotación manual desmarcada. */
export const markKey = (id: string) => "mark:" + id;

const UNCHECKED = "Desmarcado en la revisión visual";

/** Lo marcado y lo desmarcado de todas las capturas de la visita. */
export async function selection(path: string, media: Media[], user?: string) {
  const captures = (await api<Capture[]>(path + "/quality")).flatMap(
    ({ media_id, result }) =>
      result.preview && media.some((m) => m.id === media_id)
        ? [{ media_id, result, preview: result.preview }]
        : [],
  );
  const omitted = await dismissals(path, captures, user);
  const all = captures.flatMap(({ media_id, result, preview }) =>
    preview.regions
      .filter((r, i) => r.group === i)
      .map((zone) => ({ media: media_id, size: result, zone })),
  );
  const out = (z: (typeof all)[number]) =>
    omitted.has(dismissedId(z.media, groupKey(z.zone)));
  return {
    zones: all.filter((z) => !out(z)),
    excluded: all.filter(out),
    omitted: new Set(omitted.keys()),
  };
}

/** Zonas de la IA que entran al cierre, de todas las capturas de la visita. */
export async function included(path: string, media: Media[], user?: string) {
  return (await selection(path, media, user)).zones;
}

const zoneText = (zone: Zone) => zone.note?.trim() || zone.label;
/** Marca guardada a partir de una zona sugerida. */
export const copies = (
  mark: Mark,
  { media, size, zone }: Awaited<ReturnType<typeof included>>[number],
) =>
  sameMark(
    mark,
    media,
    zone.samples[0].pts,
    clipBox(zone.samples[0].box, size),
    zoneText(zone).slice(0, 120),
  );

const WORDS: [RegExp, string][] = [
  [/ventana|vidrio|cristal/, "glass"],
  [/pintura/, "paint"],
  [/fisura|grieta|raja/, "crack"],
  [/óxido|oxido|corro/, "corrosion"],
  [/moho|alga/, "mold"],
  [/desprend|revestimiento/, "surface_loss"],
  [/vegeta|planta|maleza/, "vegetation"],
  [/mancha|humedad/, "stain"],
  [/suelto|caíd|caid|escombro|rot[oa]/, "loose"],
];
/** Tipo de daño de una anotación escrita a mano. */
export function classify(text: string) {
  const lower = text.toLowerCase();
  return WORDS.find(([word]) => word.test(lower))?.[1] ?? "other";
}

/** Deja confirmado todo lo marcado y descartado lo que se desmarcó. */
export async function register(
  path: string,
  chosen: Awaited<ReturnType<typeof selection>>,
  progress: (done: number, total: number) => void,
) {
  const { zones, excluded, omitted } = chosen;
  const marks = await api<Mark[]>(path + "/annotations");
  const done = new Set<string>();
  async function decide(
    mark: Mark,
    values: { classification: string; priority: string; reason: string } | null,
  ) {
    done.add(mark.id);
    const review = await api<Summary>(path + "/review");
    const group = review.groups.find((g) =>
      g.evidences.some((e) => e.id === mark.id),
    );
    if (!group) return;
    const prior = group.review;
    if (values) {
      // Una decisión hecha a mano en los casos se respeta.
      if (
        prior &&
        prior.reason !== UNCHECKED &&
        prior.decision !== "needs_evidence"
      )
        return;
    } else if (
      prior?.decision === "discarded" ||
      // El caso sigue vivo mientras alguna de sus evidencias esté marcada.
      group.evidences.some((e) => {
        const other = marks.find((x) => x.id === e.id);
        return other && other.id !== mark.id && !unchecked(other);
      })
    )
      return;
    await api(
      path + "/review/cases/" + group.id,
      {
        decision: values ? "confirmed" : "discarded",
        reason: values?.reason ?? UNCHECKED,
        classification: values?.classification ?? null,
        priority: values?.priority ?? null,
        contours: [],
      },
      review.version,
    );
  }
  function unchecked(mark: Mark) {
    return (
      omitted.has(dismissedId(mark.media_id, markKey(mark.id))) ||
      (excluded.some((z) => copies(mark, z)) &&
        !zones.some((z) => copies(mark, z)))
    );
  }
  let count = 0;
  const total = zones.length;
  // Las listas muestran primero lo más reciente: se guarda al revés para que
  // el número de cada hallazgo coincida en el visor y el informe.
  for (const item of [...zones].reverse()) {
    progress(count++, total);
    const { media, size, zone } = item;
    const sample = zone.samples[0];
    const text = zoneText(zone);
    const mark =
      marks.find((x) => copies(x, item)) ??
      (await api<Mark>(path + "/annotations", {
        media_id: media,
        pts: sample.pts,
        box: clipBox(sample.box, size),
        label: text.slice(0, 120),
      }));
    await decide(mark, {
      classification: zone.label,
      priority: zone.severity ?? "medium",
      reason: text.slice(0, 500),
    });
  }
  for (const mark of marks) {
    if (done.has(mark.id)) continue;
    await decide(
      mark,
      unchecked(mark)
        ? null
        : {
            classification: classify(mark.label),
            priority: "medium",
            reason: mark.label,
          },
    );
  }
}

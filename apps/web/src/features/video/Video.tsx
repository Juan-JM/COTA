import { Modal } from "../../design/Modal";
import { useEffect, useRef, useState, useMemo, type PointerEvent } from "react";
import { useQueries, useQuery, useQueryClient } from "@tanstack/react-query";
import { duracion } from "../../shared/time";
import { Action, Alert, Empty } from "../../design/Common";
import {
  api,
  base,
  message,
  organization,
  useData,
  type Media,
  type Person,
  type Sector,
  type Visit,
} from "../../shared/client";
import { PhotoScene, Scene, type Reconstruction } from "../scene/Scene";
import { Consolidation, type Mark } from "../findings/Consolidation";
import { nearest, region } from "./coordinates";
import {
  Detections,
  overlaysAt,
  useDetectionRuns,
  type DetectionOverlay,
} from "./Detections";
import "./viewer.css";
import {
  clipBox,
  dismissals,
  dismissedId,
  forgetDismissed,
  groupKey,
  markKey,
  classify,
  omitKey,
  setDismissed,
} from "./suggestions";
import { useThumbs } from "./thumbs";

type Frame = {
  ordinal: number;
  pts: number;
  reason: string;
  sharpness: number;
  shot: number;
};
const pilotLabels = {
  crack: "Posible fisura",
  surface_loss: "Posible desprendimiento",
  stain: "Posible mancha o humedad",
  mold: "Posible moho o algas",
  glass: "Posible vidrio o ventana dañada",
  corrosion: "Posible óxido o corrosión",
  loose: "Posible elemento suelto",
  vegetation: "Posible vegetación",
  paint: "Posible pintura deteriorada",
  other: "Otro daño visible",
};
const severities = { low: "Leve", medium: "Moderado", high: "Grave" };
const classes = [
  "crack",
  "surface_loss",
  "stain",
  "mold",
  "paint",
  "glass",
  "corrosion",
  "loose",
  "vegetation",
  "other",
] as const;
const classNames = {
  crack: "Fisuras",
  surface_loss: "Desprendimientos",
  stain: "Manchas",
  mold: "Moho",
  glass: "Vidrios",
  corrosion: "Óxido",
  loose: "Sueltos",
  vegetation: "Vegetación",
  paint: "Pintura",
  other: "Otros",
};
type Category = (typeof classes)[number];
type Suggestion = {
  group: number;
  label: keyof typeof pilotLabels;
  png: string;
  severity?: keyof typeof severities;
  note?: string;
  samples: { pts: number; box: number[] }[];
};
type Info = {
  preview?: {
    state: "experimental" | "failed" | "unusable";
    version?: string;
    evaluated: number;
    seconds: number;
    regions: Suggestion[];
  };
  width: number;
  height: number;
  time_base: [number, number];
  frames: Frame[];
  usable: number;
  shots: number;
};
const reason: Record<string, string> = {
  blur: "Nitidez insuficiente",
  exposure: "Exposición insuficiente",
  usable: "Apto para revisión visual",
};
// La reconstrucción 3D no dio resultados utilizables: se conserva sin accesos en pantalla.
const SHOW_3D: boolean = false;
export const mediaUrl = (media: Media) =>
  `${base}/media/${media.id}/stream?organization=${encodeURIComponent(organization())}`;

export function Video({
  visit,
  sectors,
  inspector,
}: {
  visit: Visit & { media: Media[] };
  sectors: Sector[];
  inspector: boolean;
}) {
  const path = "/visits/" + visit.id;
  const [sector, filter] = useState("");
  const [selected, select] = useState<string>();
  const [showModel, setShowModel] = useState(false);
  const [jump, setJump] = useState<Mark>();
  const clips = visit.media.filter(
    (x) => !sector || (x.sector_id ?? "unassigned") === sector,
  );
  const quality = useData<{ media_id: string; result: Info }[]>(
    path + "/quality",
  );
  const marks = useData<Mark[]>(path + "/annotations");
  const m = clips.find((x) => x.id === selected) ?? clips[0];
  const currentSector = sectors.find((x) => x.id === m?.sector_id);
  const q = quality.data?.find((x) => x.media_id === m?.id)?.result;
  const photos = useData<Reconstruction[]>(
    path + "/reconstructions",
    visit.media.some((x) => x.mime.startsWith("image/")),
  );
  const facades = (photos.data ?? [])
    .filter((r) => r.manifest?.state === "mesh" && r.manifest.photo_views)
    .sort((a, b) => {
      const version = (r: Reconstruction) =>
        r.manifest?.state === "mesh"
          ? (r.manifest.photo_model_version ?? 1)
          : 0;
      return version(b) - version(a);
    });
  const facade =
    facades.find(
      (r) =>
        r.manifest?.state === "mesh" &&
        r.manifest.photo_model_scope !== "detail",
    ) ?? facades[0];
  const selectMedia = (id: string) => {
    select(id);
    setJump(undefined);
    setShowModel(false);
  };
  return (
    <>
      <Alert error={marks.error || quality.error} />
      <section
        className="inspection-viewer"
        aria-label="Visor de detección de daños"
      >
        <header className="inspection-header">
          <div>
            <h2>Revisión visual</h2>
            <p>Selecciona un hallazgo o marca una zona en el original.</p>
          </div>
          <span className="inspection-status">
            {clips.length} {clips.length === 1 ? "captura" : "capturas"}
          </span>
        </header>
        {facade && showModel ? (
          <div className="inspection-orientation">
            <button className="secondary" onClick={() => setShowModel(false)}>
              Volver a capturas originales
            </button>
            <PhotoScene
              key={facade.id}
              row={facade}
              onOpenPhoto={(id) => {
                filter("");
                selectMedia(id);
              }}
            />
          </div>
        ) : (
          <div
            className={
              "inspection-layout" +
              (clips.length === 1 && !facade && q ? " only-capture" : "")
            }
          >
            <nav
              className="inspection-media"
              hidden={clips.length === 1 && !facade && !!q}
              aria-label="Capturas de inspección"
            >
              <h3>Capturas</h3>
              <label>
                Sector
                <select
                  value={sector}
                  onChange={(e) => {
                    filter(e.target.value);
                    select(undefined);
                    setJump(undefined);
                  }}
                >
                  <option value="">Todos los sectores</option>
                  {sectors
                    .filter((s) =>
                      visit.media.some((x) => x.sector_id === s.id),
                    )
                    .map((s) => (
                      <option key={s.id} value={s.id}>
                        {s.code} · {s.name}
                      </option>
                    ))}
                  {visit.media.some((x) => !x.sector_id) && (
                    <option value="unassigned">Sin sector asignado</option>
                  )}
                </select>
              </label>
              <div className="inspection-thumbs">
                {clips.map((x) => (
                  <button
                    key={x.id}
                    type="button"
                    aria-pressed={x.id === m?.id}
                    onClick={() => selectMedia(x.id)}
                  >
                    <span className="inspection-thumb">
                      {x.mime.startsWith("image/") ? (
                        <img src={mediaUrl(x)} alt="" loading="lazy" />
                      ) : (
                        <video
                          src={mediaUrl(x) + "#t=0.001"}
                          preload="metadata"
                          muted
                          playsInline
                          aria-hidden="true"
                        />
                      )}
                    </span>
                    <span>
                      <strong>{x.name}</strong>
                      <small>
                        {x.mime.startsWith("image/") ? "Fotografía" : "Video"} ·{" "}
                        {marks.data?.filter((mark) => mark.media_id === x.id)
                          .length ?? 0}{" "}
                        en revisión
                      </small>
                    </span>
                  </button>
                ))}
              </div>
              {SHOW_3D && facade && (
                <button
                  className="inspection-orientation-link"
                  type="button"
                  onClick={() => setShowModel(true)}
                >
                  Modelo 3D orientativo
                </button>
              )}
            </nav>
            {!m ? (
              <Empty>Sin capturas para este sector.</Empty>
            ) : q && q.frames.length ? (
              <Stage
                key={m.id}
                sector={currentSector}
                path={path}
                info={q}
                media={m}
                marks={marks.data?.filter((x) => x.media_id === m.id) || []}
                inspector={inspector}
                jump={jump?.media_id === m.id ? jump : undefined}
              />
            ) : (
              <section className="inspection-card inspection-pending">
                <h3>{m.name}</h3>
                {m.mime.startsWith("image/") ? (
                  <img src={mediaUrl(m)} alt={m.name} />
                ) : (
                  <video src={mediaUrl(m)} controls preload="metadata" />
                )}
                <p>
                  {quality.isLoading
                    ? "Consultando calidad…"
                    : "La información de calidad y los fotogramas aún no están disponibles."}
                </p>
              </section>
            )}
          </div>
        )}
      </section>
      <Consolidation
        path={path}
        sectors={sectors}
        inspector={inspector}
        openOriginal={(mark) => {
          filter("");
          select(mark.media_id);
          setShowModel(false);
          setJump({ ...mark });
        }}
      />
    </>
  );
}

type Drag = {
  start: [number, number];
  focus: number[];
  client: [number, number];
  size: [number, number];
  pan: boolean;
};
type Reference = {
  annotation: string;
  source: string;
  png: string;
  samples: { pts: number; box: number[] }[];
};
type Motion = {
  samples: { pts: number; box: number[] }[];
  reason: string;
  last_valid_pts: number;
};
function Stage({
  path,
  sector,
  info: q,
  media: m,
  marks,
  inspector,
  jump,
}: {
  path: string;
  sector?: Sector;
  info: Info;
  media: Media;
  marks: Mark[];
  inspector: boolean;
  jump?: Mark;
}) {
  const video = useRef<HTMLVideoElement>(null);
  const picture = useRef<HTMLDivElement>(null);
  const drag = useRef<Drag | undefined>(undefined);
  const [zoom, setZoom] = useState(1);
  const [focus, setFocus] = useState([0.5, 0.5]);
  const [current, at] = useState(0);
  const [displayPts, setDisplayPts] = useState<number>();
  const [instant, setInstant] = useState(0);
  const [duration, setDuration] = useState(0);
  const [playing, setPlaying] = useState(false);
  const [failure, failed] = useState(false);
  const [mode, setMode] = useState<"pan" | "area">("pan");
  const [area, setArea] = useState<number[]>();
  const [draft, setDraft] = useState<number[]>();
  const [showMasks, setShowMasks] = useState(true);
  const [showBoxes, setShowBoxes] = useState(true);
  const [detection, setDetection] = useState<DetectionOverlay>();
  const [picked, setPicked] = useState<string[]>([]);
  const [tracking, setTracking] = useState<Mark[]>([]);
  const image = m.mime.startsWith("image/");
  const url = mediaUrl(m);
  const times = useMemo(
    () =>
      q.frames.map(
        (f) => ((f.pts - q.frames[0].pts) * q.time_base[0]) / q.time_base[1],
      ),
    [q],
  );
  const frame = q.frames[current] ?? q.frames[0];
  const pts = image ? q.frames[0].pts : displayPts;
  const runs = useDetectionRuns(path);
  const reference = useData<Reference | null>(
    `/media/${m.id}/reference-layer`,
    marks.length > 0,
  );
  const layer = reference.data;
  const sample = layer?.samples.find((sample) => sample.pts === pts);
  const selectedRef = marks.find((mark) => mark.id === layer?.annotation);
  const first = marks[0];
  const initial = useRef(false);
  useEffect(() => {
    if (image || !first || initial.current || jump || !reference.isSuccess)
      return;
    initial.current = true;
    const mark = selectedRef || first;
    if (!layer) setTracking([mark]);
    if (
      video.current &&
      video.current.paused &&
      video.current.currentTime < 0.05
    ) {
      seekPts(mark.pts);
    }
  }, [first, selectedRef, layer, image, jump, reference.isSuccess]);
  // Cada anotación seguida tiene su propio recorrido; se muestran a la vez.
  const motions = useQueries({
    queries: (image ? [] : tracking).map((mark) => ({
      queryKey: [organization(), `/annotations/${mark.id}/motion`],
      queryFn: () => api<Motion>(`/annotations/${mark.id}/motion`),
    })),
  });
  const followed = motions.flatMap((query, i) => {
    const sample = query.data?.samples.find((x) => x.pts === pts);
    return sample ? [{ mark: tracking[i], sample }] : [];
  });
  const overlays = overlaysAt(runs.data ?? [], m.id, pts);
  const masks = [...new Set(overlays.map((o) => o.url))];
  const framed = marks.filter(
    (mark) =>
      mark.pts === pts &&
      mark.id !== layer?.annotation &&
      !followed.some((x) => x.mark.id === mark.id),
  );
  const clamp = (n: number, min = 0, max = 1) =>
    Math.max(min, Math.min(max, n));
  function center(target: number[], scale: number) {
    const margin = 0.5 / scale;
    setFocus(target.map((n) => clamp(n, margin, 1 - margin)));
  }
  function changeZoom(scale: number, target = focus) {
    const next = clamp(scale, 1, 8);
    setZoom(next);
    center(target, next);
  }
  const viewport = useRef<HTMLDivElement>(null);
  const controls = useRef({ zoom, focus, changeZoom, resetView });
  controls.current = { zoom, focus, changeZoom, resetView };
  useEffect(() => {
    const box = viewport.current;
    if (!box) return;
    // Ctrl + rueda: acerca hacia el puntero sin ampliar toda la página.
    function wheel(e: WheelEvent) {
      if (!(e.ctrlKey || e.metaKey) || !picture.current) return;
      e.preventDefault();
      const { zoom, focus, changeZoom } = controls.current;
      const rect = picture.current.getBoundingClientRect();
      const next = clamp(zoom * (e.deltaY < 0 ? 1.2 : 1 / 1.2), 1, 8);
      const cursor = [
        clamp((e.clientX - rect.left) / rect.width),
        clamp((e.clientY - rect.top) / rect.height),
      ];
      changeZoom(
        next,
        cursor.map((c, i) => c - ((c - focus[i]) * zoom) / next),
      );
    }
    function keys(e: KeyboardEvent) {
      if (!(e.ctrlKey || e.metaKey) || !box) return;
      if (!box.matches(":hover") && !box.contains(document.activeElement))
        return;
      const { zoom, changeZoom, resetView } = controls.current;
      if (e.key === "+" || e.key === "=") changeZoom(zoom * 1.3);
      else if (e.key === "-") changeZoom(zoom / 1.3);
      else if (e.key === "0") resetView();
      else return;
      e.preventDefault();
    }
    box.addEventListener("wheel", wheel, { passive: false });
    window.addEventListener("keydown", keys);
    return () => {
      box.removeEventListener("wheel", wheel);
      window.removeEventListener("keydown", keys);
    };
  }, [m.id]);
  function resetView() {
    changeZoom(1, [0.5, 0.5]);
    setDetection(undefined);
    setPicked([]);
  }
  function seekTime(t: number) {
    setArea(undefined);
    if (video.current) {
      video.current.pause();
      setDisplayPts(undefined);
      video.current.currentTime = t;
    }
    setInstant(t);
    at(nearest(times, t));
  }
  function seek(i: number) {
    if (i >= 0 && i < times.length) seekTime(times[i] + 0.0001);
  }
  function seekPts(target: number) {
    seekTime(
      ((target - q.frames[0].pts) * q.time_base[0]) / q.time_base[1] + 0.0001,
    );
  }
  function openBox(box: number[]) {
    const [x, y, w, h] = box;
    setArea(box);
    const target = [(x + w / 2) / q.width, (y + h / 2) / q.height];
    changeZoom(
      clamp(Math.min(q.width / (w * 2.5), q.height / (h * 2.5)), 1, 8),
      target,
    );
  }
  function openMark(mark: Mark) {
    if (!image && mark.id !== layer?.annotation)
      setTracking((list) =>
        list.some((x) => x.id === mark.id) ? list : [...list, mark],
      );
    setDetection(undefined);
    pick([]);
    setPicked((list) => (list.includes(mark.id) ? list : [...list, mark.id]));
    setShowBoxes(true);
    seekPts(mark.pts);
    setShowMasks(true);
    if (image)
      openBox(layer?.annotation === mark.id ? layer.samples[0].box : mark.box);
    else changeZoom(1, [0.5, 0.5]);
    setArea(undefined);
  }
  // Un clic añade la anotación a las visibles; otro clic la quita.
  function toggleMark(mark: Mark) {
    if (!picked.includes(mark.id)) return openMark(mark);
    setPicked((list) => list.filter((x) => x !== mark.id));
    setTracking((list) => list.filter((x) => x.id !== mark.id));
  }
  function openDetection(overlay: DetectionOverlay) {
    setPicked([]);
    setShowMasks(true);
    setShowBoxes(true);
    seekPts(overlay.pts);
    setDetection(overlay);
    openBox(overlay.box);
  }
  useEffect(() => {
    if (jump) {
      openMark(jump);
      document
        .getElementById("originalCapture")
        ?.scrollIntoView({ block: "start" });
    }
  }, [jump]);
  function updateTime(time: number) {
    const index = nearest(times, time);
    setInstant(time);
    setDisplayPts(q.frames[index].pts);
    at(index);
  }
  useEffect(() => {
    const v = video.current;
    if (!v || !v.requestVideoFrameCallback) return;
    let tick = 0;
    const next = () => {
      tick = v.requestVideoFrameCallback((_, data) => {
        updateTime(data.mediaTime);
        next();
      });
    };
    next();
    return () => v.cancelVideoFrameCallback(tick);
  }, [q]);
  function point(e: PointerEvent<HTMLDivElement>): [number, number] {
    const r = picture.current!.getBoundingClientRect();
    return [
      clamp((e.clientX - r.left) / r.width),
      clamp((e.clientY - r.top) / r.height),
    ];
  }
  function pointerDown(e: PointerEvent<HTMLDivElement>) {
    if (e.button !== 0 || !picture.current) return;
    e.preventDefault();
    if (mode === "pan" && zoom <= 1 && !e.ctrlKey && !e.metaKey) return;
    const rect = picture.current.getBoundingClientRect();
    drag.current = {
      start: point(e),
      focus,
      client: [e.clientX, e.clientY],
      size: [rect.width, rect.height],
      pan: mode === "pan" || e.ctrlKey || e.metaKey,
    };
    e.currentTarget.setPointerCapture(e.pointerId);
    if (!drag.current.pan) {
      video.current?.pause();
      setDetection(undefined);
      setPicked([]);
    }
  }
  function selection(start: number[], end: number[]) {
    const x = Math.min(
      q.width - 1,
      Math.floor(Math.min(start[0], end[0]) * q.width),
    );
    const y = Math.min(
      q.height - 1,
      Math.floor(Math.min(start[1], end[1]) * q.height),
    );
    return [
      x,
      y,
      Math.max(
        1,
        Math.min(
          q.width - x,
          Math.round(Math.abs(start[0] - end[0]) * q.width),
        ),
      ),
      Math.max(
        1,
        Math.min(
          q.height - y,
          Math.round(Math.abs(start[1] - end[1]) * q.height),
        ),
      ),
    ];
  }
  function pointerMove(e: PointerEvent<HTMLDivElement>) {
    const d = drag.current;
    if (!d) return;
    if (d.pan)
      center(
        [
          d.focus[0] - (e.clientX - d.client[0]) / d.size[0],
          d.focus[1] - (e.clientY - d.client[1]) / d.size[1],
        ],
        zoom,
      );
    else setDraft(selection(d.start, point(e)));
  }
  function pointerUp(e: PointerEvent<HTMLDivElement>) {
    const d = drag.current;
    if (!d) return;
    drag.current = undefined;
    if (!d.pan) {
      const target = point(e);
      const next =
        Math.hypot(e.clientX - d.client[0], e.clientY - d.client[1]) > 5
          ? selection(d.start, target)
          : region(target[0], target[1], q.width, q.height, zoom);
      setArea(next);
      setDraft(undefined);
    }
  }
  function boxStyle(box: number[]) {
    return {
      left: `${(100 * box[0]) / q.width}%`,
      top: `${(100 * box[1]) / q.height}%`,
      width: `${(100 * box[2]) / q.width}%`,
      height: `${(100 * box[3]) / q.height}%`,
    };
  }
  const [noting, note] = useState(false);
  const [showScene, setShowScene] = useState(false);
  const preview = q.preview;
  const segments = preview?.regions ?? [];
  const [chosen, pick] = useState<number[]>([]);
  const suggestions = useMemo(
    () => segments.filter((r, i) => r.group === i),
    [segments],
  );
  const user = useData<Person>("/me");
  const client = useQueryClient();
  const omittedQuery = useQuery({
    queryKey: [organization(), path, "dismissals", m.id, user.data?.id],
    queryFn: () =>
      dismissals(
        path,
        preview ? [{ media_id: m.id, preview }] : [],
        inspector ? user.data!.id : undefined,
      ),
    enabled: !!user.data,
  });
  const omitted = omittedQuery.data;
  const omittedAt = (r: Suggestion) =>
    omitted?.get(dismissedId(m.id, groupKey(r)));
  const [dismissing, setDismissing] = useState(false);
  const [dismissFailure, setDismissFailure] = useState("");
  const [categories, filterCategories] = useState<Category[]>([]);
  const isOn = (r: Suggestion) => omittedAt(r) === undefined;
  const active = suggestions.filter(isOn);
  const listed = suggestions.filter(
    (r) => !categories.length || categories.includes(r.label as Category),
  );
  // Las desmarcadas solo se dibujan mientras se están mirando.
  const visible = listed.filter((r) => isOn(r) || chosen.includes(r.group));
  const visibleIds = new Set(visible.map((r) => r.group));
  // Mismo número en la imagen y en la lista.
  const numberOf = (r: Suggestion) => suggestions.indexOf(r) + 1;
  const picks = visible.filter((r) => chosen.includes(r.group));
  const selected = picks.at(-1);
  function changeCategory(next: Category | "all") {
    showOnlyManual(false);
    filterCategories((list) =>
      next === "all"
        ? []
        : list.includes(next)
          ? list.filter((x) => x !== next)
          : [...list, next],
    );
    pick([]);
    setPicked([]);
  }
  /** Marca o desmarca un hallazgo del informe; queda guardado en el servidor. */
  async function include(zone: string, on: boolean) {
    if (!omitted || !inspector) return;
    setDismissing(true);
    setDismissFailure("");
    try {
      await setDismissed(path, m.id, zone, !on);
      if (on && preview)
        forgetDismissed(omitKey(user.data!.id, m.id, preview), zone);
      await client.invalidateQueries();
    } catch (e) {
      setDismissFailure(message(e));
    } finally {
      setDismissing(false);
    }
  }
  function moment(r: Suggestion) {
    return image
      ? ""
      : (
          ((r.samples[0].pts - q.frames[0].pts) * q.time_base[0]) /
          q.time_base[1]
        ).toFixed(1) + " s";
  }
  const clip = (box: number[]) => clipBox(box, q);
  const noteOf = (r: Suggestion) => r.note?.trim() || pilotLabels[r.label];
  // Al cerrar, cada sugerencia se guarda como anotación: no se lista dos veces.
  const isCopy = (mark: Mark) =>
    segments.some((r) =>
      r.samples.some(
        (x) =>
          mark.pts === x.pts &&
          [noteOf(r), r.label].some((t) => mark.label === t.slice(0, 120)) &&
          mark.box.every((n, i) => Math.abs(n - clip(x.box)[i]) <= 2),
      ),
    );
  const manual = marks.filter((mark) => !isCopy(mark));
  const markOn = (mark: Mark) =>
    !omitted?.has(dismissedId(m.id, markKey(mark.id)));
  const manualNumber = (mark: Mark) =>
    suggestions.length + manual.indexOf(mark) + 1;
  const categoryOf = (mark: Mark) => classify(mark.label) as Category;
  const [onlyManual, showOnlyManual] = useState(false);
  const manualListed = manual.filter(
    (mark) => !categories.length || categories.includes(categoryOf(mark)),
  );
  const marked = active.length + manual.filter(markOn).length;
  const seconds = (at: number) =>
    ((at - q.frames[0].pts) * q.time_base[0]) / q.time_base[1];
  const thumbs = useThumbs(url, image, q.width, [
    ...suggestions.map((r) => ({
      key: String(r.group),
      seconds: seconds(r.samples[0].pts),
      box: clip(r.samples[0].box),
    })),
    ...manual.map((mark) => ({
      key: mark.id,
      seconds: seconds(mark.pts),
      box: mark.box,
    })),
  ]);
  const filtering = !!categories.length || !!picked.length || !!picks.length;
  // Con un filtro activo solo quedan las marcas de ese tipo de daño.
  const visibleMarks = framed.filter((mark) => {
    if (picked.length) return picked.includes(mark.id);
    if (isCopy(mark) || !markOn(mark)) return false;
    if (picks.length) return false;
    return !categories.length || categories.includes(categoryOf(mark));
  });
  const inView = segments.flatMap((r) => {
    if (!visibleIds.has(r.group)) return [];
    const position = r.samples.find((s) => s.pts === pts);
    return position ? [{ r, position }] : [];
  });
  const range = selected
    ? segments
        .filter((r) => r.group === selected.group)
        .flatMap((r) => r.samples)
        .sort((a, b) => a.pts - b.pts)
    : (layer?.samples ?? motions.at(-1)?.data?.samples);
  function locate(r: Suggestion) {
    const sample = r.samples[0];
    setDetection(undefined);
    changeZoom(1, [0.5, 0.5]);
    setPicked([]);
    setShowMasks(true);
    pick((list) => (list.includes(r.group) ? list : [...list, r.group]));
    // Si ya se ve en este momento del video no hace falta saltar.
    if (!image && !r.samples.some((x) => x.pts === pts)) seekPts(sample.pts);
  }
  function toggle(r: Suggestion) {
    if (chosen.includes(r.group))
      pick((list) => list.filter((x) => x !== r.group));
    else locate(r);
  }
  const suggested = inView.find(({ r }) => r.group === selected?.group);
  const start = range?.[0]?.pts;
  const stop = range?.at(-1)?.pts;
  const percent = (t: number) =>
    Math.max(
      0,
      Math.min(
        100,
        (100 * (t - q.frames[0].pts) * q.time_base[0]) /
          q.time_base[1] /
          (duration || 1),
      ),
    );
  return (
    <>
      <section className="inspection-card inspection-main" id="originalCapture">
        <header className="inspection-card-header">
          <div>
            <h3>{m.name}</h3>
            <small>
              {image ? "Fotografía original" : "Video original"} · {q.width} ×{" "}
              {q.height} px
            </small>
          </div>
          <span className="inspection-status">
            {reason[frame.reason] ?? frame.reason}
          </span>
        </header>
        <div className="inspection-toolbar">
          <label>
            <input
              type="checkbox"
              disabled={
                !segments.length &&
                !layer &&
                !runs.data?.some((run) => run.media_id === m.id)
              }
              checked={showMasks}
              onChange={(e) => setShowMasks(e.target.checked)}
            />
            Máscaras
          </label>
          <label>
            <input
              type="checkbox"
              checked={showBoxes}
              onChange={(e) => setShowBoxes(e.target.checked)}
            />
            Recuadros
          </label>
          <div className="inspection-tools">
            <button
              className="secondary"
              aria-pressed={mode === "area"}
              onClick={() => setMode("area")}
              title="Dibuja una región en el original"
            >
              Seleccionar área
            </button>
            <button
              className="secondary"
              aria-pressed={mode === "pan"}
              onClick={() => setMode("pan")}
              title="Desplaza la vista ampliada"
            >
              Desplazar
            </button>
            <button
              className="secondary"
              aria-label="Alejar"
              disabled={zoom <= 1}
              onClick={() => changeZoom(zoom / 1.3)}
            >
              −
            </button>
            <output aria-label="Ampliación">{Math.round(zoom * 100)}%</output>
            <button
              className="secondary"
              aria-label="Acercar"
              disabled={zoom >= 8}
              onClick={() => {
                const target = area
                  ? [
                      (area[0] + area[2] / 2) / q.width,
                      (area[1] + area[3] / 2) / q.height,
                    ]
                  : focus;
                changeZoom(zoom * 1.3, target);
              }}
            >
              +
            </button>
            <button className="secondary" onClick={resetView}>
              Restablecer
            </button>
            {SHOW_3D && !image && (
              <button className="secondary" onClick={() => setShowScene(true)}>
                Modelo 3D
              </button>
            )}
            <button
              className="secondary"
              onClick={(e) => {
                if (document.fullscreenElement) void document.exitFullscreen();
                else
                  void e.currentTarget
                    .closest(".inspection-layout")
                    ?.requestFullscreen();
              }}
            >
              Pantalla completa
            </button>
          </div>
        </div>
        {!inspector && (area || mode === "area") && (
          <div className="area-bar" role="status">
            <span>
              La inspección está cerrada. Para anotar, reábrela en «Finalizar
              inspección», más abajo.
            </span>
          </div>
        )}
        {inspector && !failure && (area || mode === "area") && (
          <div className="area-bar" role="status">
            <span>
              {area
                ? "Zona seleccionada."
                : "Arrastra sobre la imagen para marcar la zona."}
            </span>
            {area && (
              <button
                type="button"
                onClick={() => {
                  video.current?.pause();
                  note(true);
                }}
              >
                Anotar zona
              </button>
            )}
            <button
              type="button"
              className="secondary"
              onClick={() => {
                setArea(undefined);
                setMode("pan");
              }}
            >
              Cancelar
            </button>
          </div>
        )}
        <div
          ref={viewport}
          className={`inspection-viewport ${mode} ${zoom > 1 ? "zoomed" : ""}`}
          tabIndex={0}
          aria-label="Imagen ampliable. Usa las flechas para desplazar y más o menos para ampliar."
          onPointerDown={pointerDown}
          onPointerMove={pointerMove}
          onPointerUp={pointerUp}
          onPointerCancel={() => {
            drag.current = undefined;
            setDraft(undefined);
          }}
          onKeyDown={(e) => {
            if (e.ctrlKey || e.metaKey) return;
            if (e.key === "+" || e.key === "=") changeZoom(zoom * 1.3);
            else if (e.key === "-") changeZoom(zoom / 1.3);
            else if (e.key.startsWith("Arrow"))
              center(
                [
                  focus[0] +
                    ((Number(e.key === "ArrowRight") -
                      Number(e.key === "ArrowLeft")) *
                      0.05) /
                      zoom,
                  focus[1] +
                    ((Number(e.key === "ArrowDown") -
                      Number(e.key === "ArrowUp")) *
                      0.05) /
                      zoom,
                ],
                zoom,
              );
            else return;
            e.preventDefault();
          }}
        >
          <div
            className="inspection-picture"
            ref={picture}
            style={{
              ["--zoom" as string]: zoom,
              aspectRatio: `${q.width}/${q.height}`,
              width: `min(100%, calc(var(--view-h) * ${q.width / q.height}))`,
              transform: `translate(${(0.5 - focus[0]) * 100 * zoom}%, ${(0.5 - focus[1]) * 100 * zoom}%) scale(${zoom})`,
            }}
          >
            {image ? (
              <img
                alt={m.name}
                src={url}
                draggable={false}
                onError={() => failed(true)}
              />
            ) : (
              <video
                ref={video}
                src={url}
                preload="metadata"
                playsInline
                onError={() => failed(true)}
                onPlay={() => {
                  setPlaying(true);
                  setArea(undefined);
                }}
                onPause={() => setPlaying(false)}
                onEnded={() => setPlaying(false)}
                onSeeking={() => setDisplayPts(undefined)}
                onLoadedMetadata={(e) => {
                  setDuration(e.currentTarget.duration || 0);
                  if (jump) openMark(jump);
                  else if (selectedRef) seekPts(selectedRef.pts);
                }}
                onLoadedData={(e) => {
                  if (!e.currentTarget.seeking)
                    updateTime(e.currentTarget.currentTime);
                }}
                onSeeked={(e) => {
                  // Al volver al mismo cuadro en pausa puede no llegar otro callback de video.
                  updateTime(e.currentTarget.currentTime);
                }}
                onTimeUpdate={(e) => {
                  if (!e.currentTarget.requestVideoFrameCallback)
                    updateTime(e.currentTarget.currentTime);
                }}
              />
            )}
            {layer && sample && showMasks && !filtering && (
              <div
                aria-label={layer.source}
                className="reference-mask"
                style={{
                  ...boxStyle(sample.box),
                  maskImage: `url(data:image/png;base64,${layer.png})`,
                }}
              />
            )}
            {layer && sample && showBoxes && !filtering && (
              <div
                className="inspection-box projected"
                style={boxStyle(sample.box)}
              >
                <span>{selectedRef?.label}</span>
              </div>
            )}
            {inView
              .filter(({ r }) => !picks.length || chosen.includes(r.group))
              .filter(() => !picked.length || !!picks.length)
              .map(({ r, position }) => (
                <div
                  key={r.group}
                  className="pilot-overlay"
                  data-defect={r.label}
                >
                  {showMasks && (
                    <div
                      className="reference-mask pilot-mask"
                      aria-label={pilotLabels[r.label]}
                      style={{
                        ...boxStyle(position.box),
                        maskImage: `url(data:image/png;base64,${r.png})`,
                      }}
                    />
                  )}
                  {showBoxes && (
                    <div
                      className="inspection-box pilot-box"
                      style={boxStyle(position.box)}
                    >
                      <span title={pilotLabels[r.label]}>
                        {numberOf(r)}
                        {chosen.includes(r.group) &&
                          ` · ${pilotLabels[r.label]}`}
                      </span>
                    </div>
                  )}
                </div>
              ))}
            {showMasks &&
              !filtering &&
              masks.map((mask) => (
                <div
                  key={mask}
                  className="inspection-mask"
                  aria-label="Máscara de candidato automático"
                  style={{ maskImage: `url(${mask})` }}
                />
              ))}
            {showBoxes &&
              !filtering &&
              overlays.map((o, i) => (
                <div
                  key={`${o.url}-${i}`}
                  className="inspection-box automatic"
                  style={boxStyle(o.box)}
                >
                  <span>{o.label}</span>
                </div>
              ))}
            {showBoxes &&
              visibleMarks
                .filter(
                  (mark) => picked.includes(mark.id) || !isCopy(mark),
                )
                .map((mark) => (
                  <div
                    key={mark.id}
                    className={`inspection-box manual ${picked.includes(mark.id) ? "active" : ""}`}
                    style={boxStyle(mark.box)}
                  >
                    <span title={mark.label}>
                      {picked.includes(mark.id)
                        ? mark.label
                        : manualNumber(mark)}
                    </span>
                  </div>
                ))}
            {showBoxes &&
              followed
                .filter(({ mark }) =>
                  picked.length ? picked.includes(mark.id) : !filtering,
                )
                .map(({ mark, sample }) => (
                  <div
                    key={mark.id}
                    className="inspection-box motion"
                    style={boxStyle(sample.box)}
                  >
                    <span title={mark.label}>
                      {manualNumber(mark)}
                    </span>
                  </div>
                ))}
            {!playing && (draft || area) && (
              <div
                className="inspection-box selection"
                style={boxStyle((draft ?? area)!)}
              />
            )}
            {inspector && !playing && !draft && area && (
              <button
                type="button"
                className="area-action"
                // Junto a la zona marcada, sin salirse del cuadro.
                style={{
                  left: `${Math.min(75, (100 * area[0]) / q.width)}%`,
                  top: `${Math.min(88, (100 * (area[1] + area[3])) / q.height)}%`,
                }}
                onPointerDown={(e) => e.stopPropagation()}
                onClick={() => {
                  video.current?.pause();
                  note(true);
                }}
              >
                Anotar zona
              </button>
            )}
          </div>
        </div>
        {failure && (
          <p role="alert" className="inspection-error">
            El navegador no pudo reproducir este formato.{" "}
            <a href={url} download={m.name}>
              Descargar original
            </a>
          </p>
        )}
        {!image && (
          <div className="inspection-player">
            <div className="inspection-playline">
              <button
                type="button"
                aria-label={playing ? "Pausar video" : "Reproducir video"}
                onClick={() =>
                  playing ? video.current?.pause() : void video.current?.play()
                }
              >
                {playing ? "Ⅱ" : "▶"}
              </button>
              <span>{instant.toFixed(2)} s</span>
              <div className="review-range">
                <input
                  aria-label="Posición del video"
                  type="range"
                  min={0}
                  max={duration || times[times.length - 1] || 0.01}
                  step={0.001}
                  value={instant}
                  onChange={(e) => seekTime(Number(e.target.value))}
                />
                {start !== undefined && stop !== undefined && (
                  <i
                    className="visible-range"
                    aria-hidden="true"
                    style={{
                      left: percent(start) + "%",
                      width: percent(stop) - percent(start) + "%",
                    }}
                  />
                )}
              </div>
              <span>{duration.toFixed(2)} s</span>
            </div>
            <div className="inspection-playline inspection-frames">
              <button
                className="secondary"
                disabled={!current}
                onClick={() => seek(current - 1)}
              >
                Cuadro anterior
              </button>
              <small>
                Plano {frame.shot + 1} de {q.shots}
              </small>
              <button
                className="secondary"
                disabled={current === times.length - 1}
                onClick={() => seek(current + 1)}
              >
                Cuadro siguiente
              </button>
            </div>
            {q.shots > 1 && (
              <label>
                Ir al plano{" "}
                <select
                  value={frame.shot}
                  onChange={(e) =>
                    seek(
                      q.frames.findIndex(
                        (f) => f.shot === Number(e.target.value),
                      ),
                    )
                  }
                >
                  {Array.from({ length: q.shots }, (_, i) => (
                    <option key={i} value={i}>
                      Plano {i + 1}
                    </option>
                  ))}
                </select>
              </label>
            )}
          </div>
        )}
        {inspector && !failure && (
          <>
            {noting && area && (
              <Modal
                title="Anotar zona"
                description={m.name}
                onClose={() => note(false)}
              >
                <Action
                  label="Guardar anotación"
                  submit={async (d) => {
                    const saved = await api<Mark>(path + "/annotations", {
                      media_id: m.id,
                      pts: frame.pts,
                      box: area,
                      label: d.label,
                    });
                    note(false);
                    setArea(undefined);
                    if (!image && saved?.id) {
                      pick([]);
                      initial.current = true;
                      setTracking((list) => [...list, saved]);
                      setPicked([saved.id]);
                    }
                  }}
                >
                  <label>
                    Observación manual
                    <input
                      name="label"
                      defaultValue={
                        selected &&
                        suggested &&
                        String(area) === String(clip(suggested.position.box))
                          ? (
                              selected.note ?? pilotLabels[selected.label]
                            ).slice(0, 120)
                          : ""
                      }
                      placeholder="Ej. Fisura junto al marco de la ventana"
                      required
                      minLength={2}
                      maxLength={120}
                    />
                  </label>
                </Action>
              </Modal>
            )}
          </>
        )}
        <footer className="inspection-hint">
          {mode === "area"
            ? "Arrastra para seleccionar una región de daño. Ctrl + rueda amplía; Ctrl + arrastrar mueve; Ctrl + 0 restablece."
            : "Arrastra para mover el original ampliado."}
        </footer>
      </section>
      <aside className="inspection-card inspection-results">
        <div className="results-column">
          <header className="inspection-card-header">
            <div>
              <h3>Hallazgos</h3>
            </div>
          </header>
          <div className="inspection-results-body">
            <Alert error={reference.error} />
            <div className="preview-panel">
              {preview?.state === "failed" ? (
                <p>
                  No se completó el análisis automático. Revisa el original
                  manualmente.
                </p>
              ) : preview?.state === "unusable" ? (
                <p>
                  La captura no tiene suficiente nitidez o exposición para el
                  análisis.
                </p>
              ) : (
                preview && (
                  <small>
                    {image
                      ? "Fotografía analizada"
                      : preview.evaluated + " fotogramas analizados"}{" "}
                    · análisis en {duracion(preview.seconds)}
                  </small>
                )
              )}
              <p className="marked-count" role="status">
                <strong>
                  {marked} de {suggestions.length + manual.length}
                </strong>{" "}
                marcados para el informe
              </p>
              <small>
                {inspector
                  ? "Desmarca lo que no corresponda."
                  : "Para cambiar lo que va al informe, reabre la inspección."}
              </small>
              <div
                className="damage-choices"
                role="group"
                aria-label="Filtrar por tipo de daño"
              >
                <button
                  type="button"
                  aria-pressed={!categories.length && !onlyManual}
                  onClick={() => changeCategory("all")}
                >
                  Todos <b>{suggestions.length + manual.length}</b>
                </button>
                {manual.length > 0 && (
                  <button
                    type="button"
                    aria-pressed={onlyManual}
                    onClick={() => {
                      changeCategory("all");
                      showOnlyManual(true);
                    }}
                  >
                    Anotados a mano <b>{manual.length}</b>
                  </button>
                )}
                {classes
                  .map((k) => ({
                    k,
                    total:
                      suggestions.filter((r) => r.label === k).length +
                      manual.filter((x) => categoryOf(x) === k).length,
                  }))
                  .filter(({ total }) => total)
                  .map(({ k, total }) => (
                    <button
                      type="button"
                      key={k}
                      data-defect={k}
                      aria-pressed={categories.includes(k)}
                      onClick={() => changeCategory(k)}
                    >
                      <i aria-hidden="true" />
                      {classNames[k]} <b>{total}</b>
                    </button>
                  ))}
              </div>
              {(dismissFailure || omittedQuery.error) && (
                <small role="alert">
                  {dismissFailure || message(omittedQuery.error)}
                </small>
              )}
              {!suggestions.length && !manual.length && (
                <p>
                  Sin hallazgos todavía. Revisa el original y usa «Seleccionar
                  área» para añadir uno.
                </p>
              )}
              {selected && !suggested && !image && (
                <small>La zona elegida no aparece en este fotograma.</small>
              )}
              <ul className="finding-list">
                {(onlyManual ? [] : listed).map((r) => (
                  <li
                    key={r.group}
                    className={isOn(r) ? "" : "off"}
                    data-defect={r.label}
                  >
                    <input
                      type="checkbox"
                      checked={isOn(r)}
                      disabled={!inspector || !omitted || dismissing}
                      aria-label={`Incluir el hallazgo ${numberOf(r)} en el informe`}
                      onChange={(e) => include(groupKey(r), e.target.checked)}
                    />
                    <button
                      type="button"
                      aria-pressed={chosen.includes(r.group)}
                      onClick={() => toggle(r)}
                    >
                      <span className="finding-thumb">
                        {thumbs[r.group] && (
                          <img src={thumbs[r.group]} alt="" />
                        )}
                      </span>
                      <span className="finding-text">
                        <strong>
                          <i aria-hidden="true" />
                          {numberOf(r)}. {pilotLabels[r.label]}
                          {r.severity && ` · ${severities[r.severity]}`}
                        </strong>
                        {r.note && <em>{r.note}</em>}
                        {!image && <small>{moment(r)}</small>}
                      </span>
                    </button>
                  </li>
                ))}
                {manualListed.length > 0 && (
                  <li className="finding-heading">
                    Anotados a mano ({manualListed.length})
                  </li>
                )}
                {manualListed.map((mark) => (
                  <li
                    key={mark.id}
                    className={markOn(mark) ? "" : "off"}
                    data-defect={categoryOf(mark)}
                  >
                    <input
                      type="checkbox"
                      checked={markOn(mark)}
                      disabled={!inspector || !omitted || dismissing}
                      aria-label={`Incluir el hallazgo ${manualNumber(mark)} en el informe`}
                      onChange={(e) =>
                        include(markKey(mark.id), e.target.checked)
                      }
                    />
                    <button
                      type="button"
                      aria-pressed={picked.includes(mark.id)}
                      onClick={() => toggleMark(mark)}
                    >
                      <span className="finding-thumb">
                        {thumbs[mark.id] && (
                          <img src={thumbs[mark.id]} alt="" />
                        )}
                      </span>
                      <span className="finding-text">
                        <strong>
                          <i aria-hidden="true" />
                          {manualNumber(mark)}. {mark.label}
                        </strong>
                        <em>Anotado a mano</em>
                        {!image && (
                          <small>{seconds(mark.pts).toFixed(1)} s</small>
                        )}
                      </span>
                    </button>
                  </li>
                ))}
              </ul>
              {!image && manual.length > 0 && (
                <button
                  type="button"
                  className="secondary"
                  aria-pressed={tracking.length >= manual.length}
                  onClick={() =>
                    setTracking(tracking.length >= manual.length ? [] : manual)
                  }
                >
                  {tracking.length >= manual.length
                    ? "Dejar de seguir"
                    : "Seguir anotaciones en el video"}
                </button>
              )}
              {motions.some((x) => x.isFetching) && (
                <small role="status">Calculando desplazamiento…</small>
              )}
              <Alert error={motions.find((x) => x.error)?.error} />
              {!image && selected && stop !== undefined && (
                <button
                  type="button"
                  className="secondary"
                  onClick={() => seekPts(stop)}
                >
                  Ir a la última posición estimada ·{" "}
                  {seconds(stop).toFixed(2)} s
                </button>
              )}
            </div>
            {layer && (
              <div className="layer-note">
                <strong>
                  {image ? "Máscara de referencia" : "Seguimiento simulado"}
                </strong>
                <small>{layer.source}</small>
                {!image && (
                  <small>
                    Visible de{" "}
                    {times[
                      q.frames.findIndex((f) => f.pts === layer.samples[0].pts)
                    ]?.toFixed(1)}{" "}
                    a{" "}
                    {times[
                      q.frames.findIndex(
                        (f) => f.pts === layer.samples.at(-1)?.pts,
                      )
                    ]?.toFixed(1)}{" "}
                    s
                  </small>
                )}
              </div>
            )}
            <div>
              <Detections
                preview={!!preview}
                path={path}
                media={m.id}
                pts={frame.pts}
                image={image}
                inspector={inspector}
                usable={frame.reason === "usable"}
                show={openDetection}
                runs={runs}
                active={detection}
              />
            </div>
          </div>
        </div>
      </aside>
      {!image && showScene && (
        <Modal
          title="Modelo 3D orientativo"
          description={m.name}
          onClose={() => setShowScene(false)}
        >
          <Scene
            key={frame.shot}
            sector={sector}
            path={path}
            mediaId={m.id}
            shot={frame.shot}
            onJump={(target) => {
              setShowScene(false);
              seekPts(target);
            }}
          />
        </Modal>
      )}
    </>
  );
}

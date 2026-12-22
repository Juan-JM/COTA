import { Link, go } from "../../shared/navigation";
import { useState, useRef, useEffect } from "react";
import { ChevronRight, Pause, Plus, Search } from "lucide-react";
import { Action, Alert, Empty, Go, Heading } from "../../design/Common";
import { Modal } from "../../design/Modal";
import {
  api,
  client,
  dateTime,
  request,
  useData,
  Problem,
  type Company,
  type Building,
  type Visit,
  type Media,
  type Person,
} from "../../shared/client";
import type { Detail } from "../buildings/Portfolio";
import { Video } from "../video/Video";
import { ReviewPanel } from "../findings/ReviewPanel";
import { capturas, duracion } from "../../shared/time";
import { ViewsSelect } from "./ViewsSelect";
import { mediaUrl } from "../video/Video";
import { uploadOriginal } from "../../shared/upload";
import { assignOrders } from "../maintenance/Orders";
import { ReportsPanel } from "../reports/ReportsPanel";
const states: Record<string, string> = {
  draft: "Borrador",
  ready: "Lista para analizar",
  processing: "Procesando",
  reviewable: "Para revisión",
  approved: "Aprobada",
  partial: "Cerrada parcial",
  queued: "En cola",
  running: "Analizando calidad",
  completed: "Completado",
  failed: "No se pudo procesar",
  cancelled: "Cancelado",
};
export function Visits({
  company,
  initiallyOpen = false,
}: {
  company: Company;
  initiallyOpen?: boolean;
}) {
  const visits = useData<Visit[]>("/visits", true, 5000);
  const buildings = useData<Building[]>("/buildings");
  const [creating, setCreating] = useState(initiallyOpen);
  const [term, setTerm] = useState("");
  const [status, setStatus] = useState("");
  const [sort, setSort] = useState("recent");
  const names = new Map(buildings.data?.map((b) => [b.id, b.name]));
  const normalize = (s: string) =>
    s
      .normalize("NFD")
      .replace(/[\u0300-\u036f]/g, "")
      .toLowerCase();
  const filtered = (visits.data ?? [])
    .filter(
      (v) =>
        (!status || status === v.state) &&
        normalize(
          [names.get(v.building_id), v.scope, dateTime(v.captured_at)].join(
            " ",
          ),
        ).includes(normalize(term.trim())),
    )
    .sort(
      (a, b) =>
        (sort === "recent" ? 1 : -1) *
        (Date.parse(b.captured_at) - Date.parse(a.captured_at)),
    );
  function close() {
    setCreating(false);
    if (initiallyOpen) go("/inspections", true);
  }
  return (
    <>
      <Heading
        title="Inspecciones"
        subtitle="Abre una visita para revisar las capturas y decidir qué hallazgos registrar."
      >
        <button type="button" onClick={() => setCreating(true)}>
          <Plus size={16} /> Nueva inspección
        </button>
      </Heading>
      <section className="panel">
        <div className="visit-filters">
          <div className="search">
            <Search size={17} aria-hidden="true" />
            <input
              type="search"
              aria-label="Buscar inspecciones"
              placeholder="Buscar por inmueble o motivo"
              value={term}
              onChange={(e) => setTerm(e.target.value)}
            />
          </div>
          <select
            aria-label="Estado de la inspección"
            value={status}
            onChange={(e) => setStatus(e.target.value)}
          >
            <option value="">Todos los estados</option>
            {[
              "reviewable",
              "processing",
              "draft",
              "ready",
              "approved",
              "partial",
            ].map((k) => (
              <option key={k} value={k}>
                {states[k]}
              </option>
            ))}
          </select>
          <select
            aria-label="Orden de las inspecciones"
            value={sort}
            onChange={(e) => setSort(e.target.value)}
          >
            <option value="recent">Más recientes</option>
            <option value="oldest">Más antiguas</option>
          </select>
        </div>
        {visits.data && (
          <div className="visit-count" role="status">
            {filtered.length} de {visits.data.length} inspecciones
            {(term || status) && (
              <button
                className="secondary"
                onClick={() => {
                  setTerm("");
                  setStatus("");
                }}
              >
                Limpiar filtros
              </button>
            )}
          </div>
        )}
        {visits.data?.length && !filtered.length ? (
          <Empty>Sin coincidencias. Cambia el nombre o el estado.</Empty>
        ) : null}
        <Alert error={visits.error} />
        {filtered.map((v) => (
          <Link key={v.id} className="building" href={"/inspections/" + v.id}>
            <div>
              <strong>
                {names.get(v.building_id) ||
                  (buildings.isPending
                    ? "Cargando inmueble…"
                    : "Inmueble archivado")}
              </strong>
              <p>
                {v.scope} · {dateTime(v.captured_at)} ·{" "}
                {capturas(v.photos, v.videos)}
              </p>
            </div>
            <span className="tag" data-visit-state={v.state}>
              {states[v.state] ?? v.state}
            </span>
            <ChevronRight />
          </Link>
        ))}
        {visits.data?.length === 0 && (
          <Empty>No hay inspecciones registradas.</Empty>
        )}
      </section>
      {creating && (
        <Modal
          title="Nueva inspección"
          description="Selecciona el inmueble y los sectores que vas a revisar."
          onClose={close}
        >
          <VisitForm />
        </Modal>
      )}
    </>
  );
}
export function NewVisit({ company }: { company: Company }) {
  return <Visits company={company} initiallyOpen />;
}
function VisitForm() {
  const [selected, set] = useState(
    new URLSearchParams(location.search).get("building") || "",
  );
  const buildings = useData<Building[]>("/buildings");
  const id =
    selected || (buildings.data?.length === 1 ? buildings.data[0].id : "");
  const detail = useData<Detail>("/buildings/" + id, !!id);
  const sectors =
    detail.data?.sectors.filter((sector) => !sector.archived) || [];
  const now = new Date();
  const localDate = new Date(now.valueOf() - now.getTimezoneOffset() * 60000)
    .toISOString()
    .slice(0, 16);
  return (
    <>
      <div>
        {buildings.data?.length === 0 ? (
          <Go href="/buildings">Registrar inmueble</Go>
        ) : (
          <Action
            label="Abrir inspección"
            disabled={!id || !sectors.length}
            submit={async (d, f) => {
              const sectorIds = new FormData(f).getAll("sector");
              if (!sectorIds.length)
                throw new Problem(400, "Selecciona al menos un sector.");
              const row = await api<Visit>("/visits", {
                building_id: id,
                scope:
                  d.scope.trim() ||
                  (
                    "Inspección de " +
                    sectors
                      .filter((s) => sectorIds.includes(s.id))
                      .map((s) => s.name)
                      .join(", ")
                  ).slice(0, 400),
                sector_ids: sectorIds,
                captured_at: new Date(d.date).toISOString(),
              });
              go("/inspections/" + row.id);
            }}
          >
            <label>
              Inmueble
              <select required value={id} onChange={(e) => set(e.target.value)}>
                <option value="">Selecciona un inmueble</option>
                {buildings.data?.map((b) => (
                  <option value={b.id} key={b.id}>
                    {b.name}
                  </option>
                ))}
              </select>
            </label>
            <Alert error={detail.error || buildings.error} />
            {detail.data && (
              <fieldset key={id}>
                <legend>Sectores previstos</legend>
                {sectors.map((x) => (
                  <label className="inline" key={x.id}>
                    <input
                      type="checkbox"
                      name="sector"
                      value={x.id}
                      defaultChecked
                    />
                    {x.name}
                  </label>
                ))}
                {!detail.data.sectors.some((x) => !x.archived) && (
                  <Link href={"/buildings/" + id}>
                    Define un sector para continuar
                  </Link>
                )}
              </fieldset>
            )}
            <details className="advanced">
              <summary>Detalles de la visita</summary>
              <label>
                Nombre o alcance (opcional)
                <input name="scope" minLength={2} maxLength={400} />
              </label>
              <label>
                Fecha y hora de captura (hora local)
                <input
                  name="date"
                  type="datetime-local"
                  required
                  defaultValue={localDate}
                />
              </label>
            </details>
          </Action>
        )}
      </div>
    </>
  );
}
import { FlowSteps } from "./FlowSteps";
type Job = {
  id: string;
  state: string;
  attempts: number;
  kind?: string;
  progress?: number;
  started_at?: string | null;
  finished_at?: string | null;
  server_time?: string;
};
const elapsed = (job: Job, end?: string | null) =>
  job.started_at && end
    ? (Date.parse(end) - Date.parse(job.started_at)) / 1000
    : 0;
function Progress({ job, media }: { job: Job; media: Media[] }) {
  if (job.state === "queued")
    return (
      <p role="status">En cola: empezará en cuanto termine el anterior.</p>
    );
  const done = job.progress ?? 0;
  const spent = elapsed(job, job.server_time);
  // Antes del primer avance solo hay una estimación por tipo de archivo.
  const guess = media.reduce(
    (total, m) => total + (m.mime.startsWith("video/") ? 240 : 45),
    30,
  );
  const left =
    done > 0.05 ? (spent * (1 - done)) / done : Math.max(guess - spent, 10);
  return (
    <div role="status">
      <progress
        className="analysis-progress"
        max={1}
        // Sin valor, la barra se mueve: aún no hay un porcentaje que mostrar.
        value={done || undefined}
        aria-label="Avance del análisis"
      />
      <p>
        <strong>
          {done ? `${Math.round(done * 100)} %` : "Leyendo las capturas"}
        </strong>{" "}
        · lleva {duracion(spent)} · faltan unos {duracion(left)}
      </p>
    </div>
  );
}
type Full = Visit & {
  media: Media[];
  sectors: { sector_id: string }[];
  jobs: Job[];
};
function Upload({
  visit,
  building,
  close,
}: {
  visit: Full;
  building: Detail;
  close: () => void;
}) {
  const [external, setExternal] = useState(false);
  const session = useData<Person>("/me");
  const [progress, set] = useState(""),
    [busy, working] = useState(false);
  const pause = useRef(false);
  const [selected, setSelected] = useState(false);
  const [videos, setVideos] = useState<string[]>([]);
  useEffect(() => () => videos.forEach(URL.revokeObjectURL), [videos]);
  const preview = import.meta.env.VITE_COTA_VIDEO_PREVIEW === "1";
  const [queuedError, queueError] = useState(false);
  async function send(d: Record<string, string>, form: HTMLFormElement) {
    pause.current = false;
    working(true);
    try {
      const files = new FormData(form).getAll("file") as File[];
      for (const [index, file] of files.entries()) {
        const uploaded = await uploadOriginal(
          file,
          "/visits/" + visit.id + "/uploads",
          "/uploads/",
          {
            source: external ? d.source : "Captura propia",
            license: external
              ? d.license
              : "Uso autorizado por quien realizó la captura",
            attribution: d.attribution,
            sector_id: d.sector_id,
          },
          (text: string) =>
            set(
              files.length > 1
                ? `Archivo ${index + 1} de ${files.length} · ${text}`
                : text,
            ),
          () => pause.current,
        );
        if (!uploaded) {
          set("En pausa. Vuelve a importar los archivos para continuar.");
          return;
        }
      }
      set("Archivo verificado.");
      if (preview && selected && d.start === "on") {
        try {
          await request(
            "/visits/" + visit.id + "/jobs",
            { tasks: ["quality"], views: Number(d.views) || null },
            "POST",
            { "Idempotency-Key": crypto.randomUUID() },
          );
        } catch {
          queueError(true);
          await client.invalidateQueries();
          return;
        }
      }
      close();
    } catch (e) {
      set("Carga interrumpida. Selecciona el mismo archivo para reanudar.");
      throw e;
    } finally {
      working(false);
    }
  }
  return (
    <Modal
      title="Añadir captura"
      description="Selecciona el archivo y confirma que está autorizado su uso."
      onClose={() => {
        if (!busy) close();
      }}
    >
      {queuedError ? (
        <>
          <p>
            Archivo guardado. No se pudo iniciar el análisis. Puedes iniciarlo
            desde la inspección.
          </p>
          <button onClick={close}>Volver a la inspección</button>
        </>
      ) : (
        <Action label="Importar archivo" submit={send} reset={false}>
          <label>
            Video o fotografía
            <input
              type="file"
              name="file"
              multiple
              onChange={(e) => {
                const files = Array.from(e.target.files ?? []);
                setSelected(!!files.length);
                setVideos(
                  files
                    .filter((f) => f.type.startsWith("video/"))
                    .map((f) => URL.createObjectURL(f)),
                );
              }}
              required
              accept=".jpg,.jpeg,.png,.mp4,.mov,.webm"
            />
          </label>
          {preview && selected && (
            <div className="layer-note">
              <label className="inline">
                <input type="checkbox" defaultChecked name="start" />
                Analizar al terminar la carga
              </label>
              {videos.length > 0 && <ViewsSelect sources={videos} />}
              <small>
                La IA local buscará posibles daños en fotografías y en una
                muestra de cada video. Revisa las sugerencias antes de
                anotarlas. Selecciona ahora todos los archivos: después del
                análisis no se pueden añadir más a esta visita.
              </small>
            </div>
          )}
          {visit.sectors.length === 1 ? (
            <>
              <input
                type="hidden"
                name="sector_id"
                value={visit.sectors[0].sector_id}
              />
              <p>
                Sector{" "}
                {
                  building.sectors.find(
                    (s) => s.id === visit.sectors[0].sector_id,
                  )?.name
                }
              </p>
            </>
          ) : (
            <label>
              Sector
              <select required name="sector_id">
                {visit.sectors.map((x) => (
                  <option key={x.sector_id} value={x.sector_id}>
                    {building.sectors.find((s) => s.id === x.sector_id)?.name}
                  </option>
                ))}
              </select>
            </label>
          )}
          <label>
            Procedencia
            <select
              value={external ? "external" : "own"}
              onChange={(e) => setExternal(e.target.value === "external")}
            >
              <option value="own">Captura propia</option>
              <option value="external">
                Captura de otra persona o fuente externa
              </option>
            </select>
          </label>
          <label>
            Autor
            <input
              key={external ? "external" : session.data?.email}
              name="attribution"
              required
              maxLength={160}
              defaultValue={external ? "" : session.data?.email}
            />
          </label>
          {external ? (
            <>
              <label>
                Origen
                <input name="source" required maxLength={500} />
              </label>
              <label>
                Derechos de uso
                <input name="license" required maxLength={160} />
              </label>
            </>
          ) : (
            <label className="inline">
              <input type="checkbox" name="permission" required />
              Confirmo que es una captura propia y está autorizado su uso en
              esta inspección.
            </label>
          )}
        </Action>
      )}
      {progress && <p role="status">{progress}</p>}
      {busy && (
        <button
          onClick={() => {
            pause.current = true;
          }}
          className="secondary"
        >
          <Pause />
          Pausar
        </button>
      )}
    </Modal>
  );
}
type Coverage = {
  sector_id: string;
  files: number;
  usable_frames: number;
};
function CoverageReview({
  path,
  building,
}: {
  path: string;
  building: Detail;
}) {
  const { data, error } = useData<Coverage[]>(path + "/coverage");
  return (
    <details className="panel">
      <summary>Calidad de las capturas</summary>
      <Alert error={error} />
      <small>
        Las imágenes nítidas permiten revisar las señales visibles. Las medidas
        requieren una referencia de escala.
      </small>
      {data?.map((s) => (
        <div className="row" key={s.sector_id}>
          <strong>
            {building.sectors.find((x) => x.id === s.sector_id)?.name}
          </strong>
          <p>
            {s.files} {s.files === 1 ? "captura" : "capturas"} ·{" "}
            {s.files === 0
              ? "Sin capturas"
              : s.usable_frames === 0
                ? "Detalle insuficiente"
                : "Con imágenes nítidas para revisión visual"}
          </p>
        </div>
      ))}
    </details>
  );
}
export function Workspace({ id, company }: { id: string; company: Company }) {
  const [addingCapture, setAddingCapture] = useState(false);
  const path = "/visits/" + id;
  const { data: v, error } = useData<Full>(path, true, 2500);
  const { data: b, error: other } = useData<Detail>(
    "/buildings/" + v?.building_id,
    !!v,
  );
  if (!v || !b)
    return error || other ? (
      <Alert error={error || other} />
    ) : (
      <p>Abriendo inspección…</p>
    );
  const j =
    v.jobs.find((x) => ["running", "queued"].includes(x.state)) || v.jobs[0];
  const finished = v.jobs.find(
    (x) => x.kind === "quality" && x.state === "completed",
  );
  const took = finished ? elapsed(finished, finished.finished_at) : 0;
  return (
    <>
      <Heading
        title={b.name}
        subtitle={
          v.scope + " · " + dateTime(v.captured_at) + " · " + states[v.state]
        }
      >
        {!addingCapture &&
          !["reviewable", "approved", "partial", "processing"].includes(
            v.state,
          ) && (
            <button type="button" onClick={() => setAddingCapture(true)}>
              <Plus size={16} /> Añadir captura
            </button>
          )}
      </Heading>
      <FlowSteps state={v.state} />
      {took > 0 && (
        <p>
          <small>
            Análisis realizado en {duracion(took)} ·{" "}
            {capturas(
              v.media.filter((x) => x.mime.startsWith("image/")).length,
              v.media.filter((x) => x.mime.startsWith("video/")).length,
            )}
          </small>
        </p>
      )}
      {["reviewable", "approved", "partial"].includes(v.state) ? (
        <>
          <Video
            visit={v}
            sectors={b.sectors}
            inspector={
              company.roles.includes("inspector") && v.state === "reviewable"
            }
          />
          <ReviewPanel
            media={v.media}
            path={path}
            sectors={b.sectors}
            inspector={company.roles.includes("inspector")}
            canAssign={assignOrders(company.roles)}
          />
          <CoverageReview path={path} building={b} />
          {["approved", "partial"].includes(v.state) && (
            <ReportsPanel
              path={path}
              inspector={company.roles.includes("inspector")}
            />
          )}
        </>
      ) : (
        <div>
          <section className="panel">
            <h2>Archivos de la visita</h2>
            {v.media.map((m) => (
              <div className="row" key={m.id}>
                <strong>{m.name}</strong>
                <p>
                  {m.mime} · {(m.size / 1e6).toFixed(2)} MB
                </p>
              </div>
            ))}
            {!v.media.length && (
              <Empty>
                Añade un video o una fotografía para evaluar su calidad.
              </Empty>
            )}
            {j && (
              <div className="row">
                <h2>{states[j.state]}</h2>
                <p>
                  {import.meta.env.VITE_COTA_VIDEO_PREVIEW === "1" &&
                  v.media.length > 0
                    ? "Comprobando nitidez y buscando indicios en las capturas con IA local experimental."
                    : "Comprobación de nitidez de las capturas"}
                </p>
                {["running", "queued"].includes(j.state) && (
                  <>
                    <Progress job={j} media={v.media} />
                    <p>
                      Puedes salir de esta vista y volver mientras el trabajador
                      analiza la captura.
                    </p>
                    <Action
                      secondary
                      label="Cancelar análisis"
                      submit={() => api("/jobs/" + j.id + "/cancel", {})}
                    />
                  </>
                )}
                {["failed", "cancelled"].includes(j.state) && (
                  <Action
                    label="Reintentar análisis"
                    submit={() => api("/jobs/" + j.id + "/retry", {})}
                  />
                )}
              </div>
            )}
            {!j && v.state === "ready" && (
              <Action
                label={
                  import.meta.env.VITE_COTA_VIDEO_PREVIEW === "1" &&
                  v.media.length > 0
                    ? "Analizar capturas"
                    : "Analizar calidad"
                }
                submit={async (d) => {
                  await request(
                    path + "/jobs",
                    { tasks: ["quality"], views: Number(d.views) || null },
                    "POST",
                    { "Idempotency-Key": crypto.randomUUID() },
                  );
                  await client.invalidateQueries();
                }}
              >
                {import.meta.env.VITE_COTA_VIDEO_PREVIEW === "1" &&
                  v.media.some((m) => m.mime.startsWith("video/")) && (
                    <ViewsSelect
                      sources={v.media
                        .filter((m) => m.mime.startsWith("video/"))
                        .map(mediaUrl)}
                    />
                  )}
              </Action>
            )}
          </section>
          {addingCapture && v.state !== "processing" && (
            <Upload
              visit={v}
              building={b}
              close={() => setAddingCapture(false)}
            />
          )}
        </div>
      )}
    </>
  );
}

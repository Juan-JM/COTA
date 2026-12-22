import { useQuery } from "@tanstack/react-query";
import {
  copies,
  dismissedId,
  groupKey,
  markKey,
  register,
  selection,
} from "../video/suggestions";
import { useState } from "react";
import { Action, Alert, Empty } from "../../design/Common";
import { Modal } from "../../design/Modal";
import "./review.css";
import {
  api,
  organization,
  Problem,
  useData,
  type Media,
  type Person,
  type Sector,
} from "../../shared/client";
import type { Evidence } from "./Consolidation";
import { ContourEditor, type Point } from "./ContourEditor";
import { CreateOrder } from "../maintenance/Orders";

type Decision = "confirmed" | "discarded" | "needs_evidence";
type Review = {
  id: string;
  decision: Decision;
  classification: string | null;
  priority: string | null;
  reason: string;
  author: string;
  created_at: string;
  revision: number;
  contours: Record<string, Point[]>;
};
type Group = { id: string; evidences: Evidence[]; review: Review | null };
type Approval = {
  id: string;
  action: string;
  revision: number;
  reason: string;
  author: string;
  snapshot_digest: string;
  snapshot: {
    pending?: { cases: string[]; sectors: string[]; notes: string[] };
  };
};
type Summary = {
  version: number;
  state: string;
  groups: Group[];
  approval: Approval | null;
  sectors: { sector_id: string; files: number; usable_frames: number }[];
};
const decisions = {
  confirmed: "Confirmado",
  discarded: "Descartado",
  needs_evidence: "Falta evidencia",
};
const classes = {
  crack: "Fisura visible",
  stain: "Mancha visible",
  surface_loss: "Pérdida de revestimiento",
  mold: "Moho o algas",
  paint: "Pintura deteriorada",
  glass: "Vidrio o ventana dañada",
  corrosion: "Óxido o corrosión",
  loose: "Elemento suelto o roto",
  vegetation: "Vegetación",
  other: "Otra señal visible",
};
const priorities = {
  low: "Baja",
  medium: "Media",
  high: "Alta",
  urgent: "Urgente",
};

function CaseForm({
  group,
  path,
  version,
  editable,
}: {
  group: Group;
  path: string;
  version: number;
  editable: boolean;
}) {
  const [decision, setDecision] = useState<Decision>(
    group.review?.decision ?? "confirmed",
  );
  const [corrections, setCorrections] = useState(group.review?.contours ?? {});
  const [editor, setEditor] = useState<string>();
  const mark = group.evidences.find((m) => m.id === editor);
  const review = group.review;
  const [expectedVersion] = useState(version);
  return (
    <div className="stack">
      <p>
        {review
          ? `${decisions[review.decision]} · Revisión ${review.revision} · ${review.reason}`
          : "Irá al informe si está marcado. Aquí puedes corregir su clase o prioridad."}
      </p>
      {review?.classification && review.priority && (
        <p>
          {classes[review.classification as keyof typeof classes]} · Prioridad{" "}
          {priorities[review.priority as keyof typeof priorities]}
        </p>
      )}
      {review && (
        <small>
          Revisado el {new Date(review.created_at).toLocaleString("es-BO")}
        </small>
      )}
      <div className="review-evidence stack">
        <h3>Evidencias del caso</h3>
        {group.evidences.map((evidence) => (
          <div className="between" key={evidence.id}>
            <span>
              {evidence.label} · {evidence.media_name}
            </span>
            {editable && (
              <button
                type="button"
                className="secondary"
                onClick={() =>
                  setEditor(editor === evidence.id ? undefined : evidence.id)
                }
              >
                {editor === evidence.id ? "Cerrar editor" : "Corregir contorno"}
              </button>
            )}
          </div>
        ))}
        {mark && editable && (
          <ContourEditor
            key={mark.id}
            evidence={mark}
            correction={corrections[mark.id]}
            change={(points) =>
              setCorrections((previous) => {
                const next = { ...previous };
                if (points) next[mark.id] = points;
                else delete next[mark.id];
                return next;
              })
            }
          />
        )}
      </div>
      {editable && (
        <Action
          reset={false}
          label="Guardar revisión del caso"
          submit={(fields) =>
            api(
              path + "/cases/" + group.id,
              {
                decision,
                reason: fields.reason,
                classification:
                  decision === "confirmed" ? fields.classification : null,
                priority: decision === "confirmed" ? fields.priority : null,
                contours: Object.entries(corrections).map(
                  ([annotation_id, points]) => ({ annotation_id, points }),
                ),
              },
              expectedVersion,
            )
          }
        >
          <label>
            Decisión del caso
            <select
              value={decision}
              onChange={(e) => setDecision(e.target.value as Decision)}
            >
              {Object.entries(decisions).map(([value, label]) => (
                <option key={value} value={value}>
                  {label}
                </option>
              ))}
            </select>
          </label>
          {decision === "confirmed" && (
            <>
              <label>
                Clase visible
                <select
                  name="classification"
                  required
                  defaultValue={review?.classification ?? ""}
                >
                  <option value="" disabled>
                    Seleccionar clase
                  </option>
                  {Object.entries(classes).map(([value, label]) => (
                    <option value={value} key={value}>
                      {label}
                    </option>
                  ))}
                </select>
              </label>
              <label>
                Prioridad del inspector
                <select
                  name="priority"
                  required
                  defaultValue={review?.priority ?? ""}
                >
                  <option value="" disabled>
                    Seleccionar prioridad
                  </option>
                  {Object.entries(priorities).map(([value, label]) => (
                    <option value={value} key={value}>
                      {label}
                    </option>
                  ))}
                </select>
              </label>
            </>
          )}
          <label>
            Motivo de revisión
            <input name="reason" required minLength={2} maxLength={500} />
          </label>
        </Action>
      )}
    </div>
  );
}

export function ReviewPanel({
  path,
  sectors,
  inspector,
  canAssign,
  media,
}: {
  media: Media[];
  path: string;
  sectors: Sector[];
  inspector: boolean;
  canAssign: boolean;
}) {
  const endpoint = path + "/review";
  const { data, error, refetch } = useData<Summary>(endpoint);
  const history = useData<{ reviews: Review[]; approvals: Approval[] }>(
    endpoint + "/history",
  );
  const [selected, select] = useState<string>();
  const [showHistory, setShowHistory] = useState(false);
  const groups = data?.groups ?? [];
  // Zonas de la IA que entrarán al cerrar; cambia cuando se quita alguna.
  const user = useData<Person>("/me");
  const [saving, setSaving] = useState("");
  const loadZones = () =>
    selection(path, media, inspector ? user.data!.id : undefined);
  const zones = useQuery({
    queryKey: [organization(), path, "included", user.data?.id],
    queryFn: loadZones,
    enabled: !!user.data,
  });
  const marks = useData<
    {
      id: string;
      media_id: string;
      pts: number;
      box: number[];
      label: string;
    }[]
  >(path + "/annotations");
  // Lo marcado: zonas de la IA y anotaciones manuales que no sean su copia.
  const incoming =
    data?.state === "reviewable" && zones.data && marks.data
      ? zones.data.zones.length +
        marks.data.filter(
          (mark) =>
            !zones.data.omitted.has(
              dismissedId(mark.media_id, markKey(mark.id)),
            ) &&
            ![...zones.data.zones, ...zones.data.excluded].some((z) =>
              copies(mark, z),
            ),
        ).length
      : 0;
  const group = groups.find((g) => g.id === selected) ?? groups[0];
  const uncovered = data?.sectors.filter((s) => s.usable_frames === 0) ?? [];
  const sectorName = (id: string) =>
    sectors.find((s) => s.id === id)?.name ?? "Sector sin nombre";
  const editable = inspector && data?.state === "reviewable";
  const closed = data?.state === "approved" || data?.state === "partial";
  // Al cerrar se confirma todo lo marcado; solo un sector sin capturas lo deja parcial.
  const closureMode = uncovered.length ? "partial" : "approved";
  const confirmed = groups.filter(
    (g) => g.review?.decision === "confirmed",
  ).length;

  return (
    <section className="panel stack inspection-review">
      <h2>{closed ? "Inspección cerrada" : "Cerrar inspección"}</h2>
      <Alert error={error ?? zones.error} />
      {!data ? (
        <Empty>Consultando revisión…</Empty>
      ) : (
        <div className="stack">
          <div className="stack review-step-body">
              <p>
                <strong>{closed ? confirmed : incoming}</strong>{" "}
                {closed
                  ? "hallazgos en el informe."
                  : "hallazgos marcados irán al informe (de todas las capturas). Para quitar alguno, desmárcalo arriba."}
              </p>
              {uncovered.map((s) => (
                <small key={s.sector_id}>
                  Sin captura apta · {sectorName(s.sector_id)}
                </small>
              ))}
              {saving && <p role="status">{saving}</p>}
              {!closed && !incoming && (
                <p className="empty-report" role="alert">
                  <strong>
                    No hay hallazgos marcados: el informe saldrá vacío.
                  </strong>{" "}
                  Antes de cerrar, marca los hallazgos en «Revisión visual».
                </p>
              )}
              {editable && (
                <Action
                  key={data.version}
                  label="Cerrar inspección"
                  submit={async (fields) => {
                    let version = data.version;
                    if (zones.data) {
                      // Otra sesión pudo marcar o desmarcar hallazgos.
                      const fresh = await loadZones();
                      const ids = (s: typeof fresh) =>
                        [
                          ...s.zones.map(
                            (z) => z.media + "/" + groupKey(z.zone),
                          ),
                          ...s.omitted,
                        ]
                          .sort()
                          .join();
                      if (ids(fresh) !== ids(zones.data)) {
                        await zones.refetch();
                        throw new Problem(
                          409,
                          "La lista de hallazgos cambió. Revísala y vuelve a cerrar.",
                        );
                      }
                      try {
                        await register(path, fresh, (done, total) =>
                          setSaving(
                            `Guardando hallazgos ${done + 1} de ${total}…`,
                          ),
                        );
                        version = (await api<Summary>(endpoint)).version;
                      } finally {
                        setSaving("");
                      }
                    }
                    await api(
                      endpoint + "/approve",
                      {
                        mode: closureMode,
                        reason: fields.reason,
                        coverage_confirmed: fields.coverage === "on",
                        pending: [],
                      },
                      version,
                    );
                  }}
                >
                  {!incoming && (
                    <label className="inline">
                      <input type="checkbox" required /> Cerrar de todos modos,
                      sin hallazgos
                    </label>
                  )}
                  <label className="inline">
                    <input name="coverage" type="checkbox" required /> Confirmo
                    que revisé las capturas
                  </label>
                  <label>
                    Comentario de cierre
                    <input
                      name="reason"
                      minLength={2}
                      maxLength={500}
                      required
                      defaultValue="Revisión visual completada."
                    />
                  </label>
                </Action>
              )}
              {closed && data.approval && (
                <>
                  {canAssign && groups.length > 0 && (
                    <CreateOrder
                      visit={path.split("/").at(-1)!}
                      approval={data.approval.id}
                    />
                  )}
                  <p>
                    <strong>
                      {data.state === "partial"
                        ? "Cerrada parcial"
                        : "Aprobada"}
                    </strong>{" "}
                    · {data.approval.reason}
                  </p>
                  <small>
                    Registro de aprobación · Revisión {data.approval.revision}
                  </small>
                  {data.approval.snapshot.pending?.notes.map((note) => (
                    <p key={note}>{note}</p>
                  ))}
                  {inspector && (
                    <Action
                      label="Reabrir inspección"
                      submit={async (fields) => {
                        await api(
                          endpoint + "/reopen",
                          { reason: fields.reason },
                          data.version,
                        );
                      }}
                    >
                      <label>
                        Motivo de reapertura
                        <input
                          name="reason"
                          required
                          minLength={2}
                          maxLength={500}
                        />
                      </label>
                    </Action>
                  )}
                </>
              )}
            </div>
          {editable && group && (
            <details>
              <summary>Ajustar un hallazgo a mano (opcional)</summary>
              <div className="stack review-step-body">
                <label>
                  Hallazgo
                  <select
                    value={group.id}
                    onChange={(e) => select(e.target.value)}
                  >
                    {groups.map((g) => (
                      <option value={g.id} key={g.id}>
                        {g.evidences[0].label} ·{" "}
                        {g.review ? decisions[g.review.decision] : "Marcado"}
                      </option>
                    ))}
                  </select>
                </label>
                <CaseForm
                  key={`${group.id}-${data.version}`}
                  group={group}
                  path={endpoint}
                  version={data.version}
                  editable={editable}
                />
              </div>
            </details>
          )}
          <div className="between">
            <button
              type="button"
              className="secondary"
              onClick={() => setShowHistory(true)}
            >
              Historial de decisiones y cierres
            </button>
            <button
              type="button"
              className="secondary"
              onClick={() => {
                refetch();
                zones.refetch();
              }}
            >
              Actualizar revisión
            </button>
          </div>
          {showHistory && (
            <Modal
              title="Historial de decisiones y cierres"
              onClose={() => setShowHistory(false)}
            >
              <Alert error={history.error} />
              {history.data?.reviews.map((r) => (
                <p key={r.id}>
                  Revisión {r.revision} · {decisions[r.decision]} · {r.reason} ·{" "}
                  {new Date(r.created_at).toLocaleString("es-BO")}
                </p>
              ))}
              {history.data?.approvals.map((a) => (
                <p key={a.id}>
                  Revisión {a.revision} ·{" "}
                  {a.action === "reopened"
                    ? "Reabierta"
                    : a.action === "partial"
                      ? "Parcial"
                      : "Aprobada"}{" "}
                  · {a.reason}
                </p>
              ))}
            </Modal>
          )}
        </div>
      )}
    </section>
  );
}

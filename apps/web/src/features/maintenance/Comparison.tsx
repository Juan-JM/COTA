import { Link } from "../../shared/navigation";
import { useState } from "react";
import { Action, Alert, Empty } from "../../design/Common";
import { base, organization, request, useData } from "../../shared/client";
import type { Evidence } from "../findings/Consolidation";
import type { Point } from "../findings/ContourEditor";

type Original = Evidence & {
  quality: string;
  decision: string | null;
  sector_name: string | null;
  contour?: Point[] | null;
};
type Later = {
  visit_id: string;
  approval_id: string;
  scope: string;
  captured_at: string;
  state: string;
  evidences: Original[];
};
type Verification = {
  id: string;
  created_at: string;
  action: string;
  visibility: string;
  outcome: string;
  reason: string;
  uncertainty: string;
  author: string;
  evidence: { before: Original; after: Original | null };
};
type ComparisonData = {
  version: number;
  state: string;
  before: Original[];
  later: Later[];
  history: Verification[];
};
const quality: Record<string, string> = {
  usable: "Captura apta",
  blur: "Nitidez insuficiente",
  exposure: "Exposición insuficiente",
  unknown: "Calidad sin verificar",
};
const visibilityLabels = {
  matched: "Misma zona y detalle suficiente",
  occluded: "Oclusión",
  insufficient_detail: "Detalle insuficiente",
  different_view: "Vista distinta",
  no_evidence: "Sin evidencia de la zona",
};
const outcomes = {
  not_comparable: "No comparable",
  improved: "Mejoría visible",
  unchanged: "Sin cambio visible",
  worsened: "Deterioro visible mayor",
  resolved: "Señal ausente en zona revisada",
  recurrence: "Señal reaparecida",
};

export function OriginalPreview({
  evidence,
  source,
  zoom,
}: {
  evidence: Original;
  source?: string;
  /** Recorta alrededor del hallazgo en lugar de mostrar la toma completa. */
  zoom?: boolean;
}) {
  const [ready, setReady] = useState(false);
  const [failed, setFailed] = useState(false);
  const url =
    source ??
    `${base}/media/${evidence.media_id}/stream?organization=${encodeURIComponent(organization())}`;
  const [width, height] = evidence.image_size;
  const [x, y, w, h] = evidence.box;
  const cw = zoom ? Math.min(width, Math.max(w * 2, h * 2.2, width / 8)) : width;
  const ch = zoom ? Math.min(height, cw * 0.75) : height;
  const left = Math.max(0, Math.min(width - cw, x + w / 2 - cw / 2));
  const top = Math.max(0, Math.min(height - ch, y + h / 2 - ch / 2));
  const points = evidence.contour ?? [
    [x, y],
    [x + w, y],
    [x + w, y + h],
    [x, y + h],
  ];
  return (
    <div className="order-preview">
      <strong>{evidence.label}</strong>
      <small>
        {evidence.media_name} · {evidence.sector_name ?? "Sin sector"} ·{" "}
        {quality[evidence.quality] ?? "Calidad sin verificar"}
      </small>
      <div
        style={{
          position: "relative",
          aspectRatio: `${cw}/${ch}`,
          background: "var(--dark)",
          overflow: "hidden",
          borderRadius: 8,
        }}
      >
        <div
          style={{
            position: "absolute",
            width: `${(100 * width) / cw}%`,
            height: `${(100 * height) / ch}%`,
            left: `${(-100 * left) / cw}%`,
            top: `${(-100 * top) / ch}%`,
          }}
        >
        {evidence.media_mime.startsWith("image/") ? (
          <img
            alt={evidence.media_name}
            src={url}
            style={{ width: "100%", height: "100%" }}
            onLoad={() => setReady(true)}
            onError={() => setFailed(true)}
          />
        ) : (
          <video
            muted
            playsInline
            preload="auto"
            src={url}
            style={{ width: "100%", height: "100%" }}
            onLoadedMetadata={(event) => {
              event.currentTarget.currentTime = evidence.seconds + 0.0001;
            }}
            onSeeked={() => setReady(true)}
            onLoadedData={(event) => {
              if (
                Math.abs(event.currentTarget.currentTime - evidence.seconds) <
                0.001
              )
                setReady(true);
            }}
            onError={() => setFailed(true)}
          />
        )}
        {ready && !failed && (
          <svg
            viewBox={`0 0 ${width} ${height}`}
            style={{
              position: "absolute",
              inset: 0,
              width: "100%",
              height: "100%",
              pointerEvents: "none",
            }}
          >
            <polygon
              points={points.map((p) => p.join(",")).join(" ")}
              fill="rgba(48,176,145,0.12)"
              stroke="#5fe0bb"
              strokeWidth={Math.max(1, width / 400)}
            />
          </svg>
        )}
        </div>
      </div>
      {failed && <p role="alert">No se pudo mostrar el original.</p>}
      <Link href={url} target="_blank" rel="noreferrer">
        Abrir archivo original
      </Link>
    </div>
  );
}

export function OrderComparison({
  id,
  intervention,
  inspector,
}: {
  id: string;
  intervention?: string;
  inspector: boolean;
}) {
  const { data, error } = useData<ComparisonData>(`/orders/${id}/comparison`);
  const [beforeId, setBefore] = useState("");
  const [visitId, setVisit] = useState("");
  const [afterId, setAfter] = useState("");
  const [visibility, setVisibility] =
    useState<keyof typeof visibilityLabels>("no_evidence");
  const [outcome, setOutcome] =
    useState<keyof typeof outcomes>("not_comparable");
  const [action, setAction] = useState("record");
  const before = data?.before.find((e) => e.id === beforeId) ?? data?.before[0];
  const visit =
    data?.later.find((candidate) => candidate.visit_id === visitId) ??
    data?.later[0];
  const after = visit?.evidences.find((e) => e.id === afterId);
  const eligible =
    inspector &&
    intervention &&
    data &&
    ["submitted", "closed"].includes(data.state);

  return (
    <section className="panel order-section order-comparison">
      <h2>Comparar visitas y verificar intervención</h2>
      <p>
        Compara la evidencia anterior con una inspección posterior de la misma
        zona para comprobar el resultado de la actuación.
      </p>
      <Alert error={error} />
      {!data ? (
        <Empty>Consultando originales…</Empty>
      ) : !visit ? (
        <Empty>
          {intervention
            ? "Se requiere una visita posterior cerrada del mismo inmueble, capturada después de la intervención."
            : "Primero registra la intervención. Después podrás comparar su resultado con una inspección posterior."}
        </Empty>
      ) : (
        <>
          <div className="order-comparison-grid">
            <div className="order-comparison-card">
              <h3>Antes de la intervención</h3>
              <label>
                Evidencia anterior
                <select
                  value={before?.id ?? ""}
                  onChange={(e) => setBefore(e.target.value)}
                >
                  {data.before.map((mark) => (
                    <option key={mark.id} value={mark.id}>
                      {mark.label} · {mark.media_name}
                    </option>
                  ))}
                </select>
              </label>
              {before && <OriginalPreview key={before.id} evidence={before} />}
            </div>
            <div className="order-comparison-card">
              <h3>Después de la intervención</h3>
              <label>
                Visita posterior
                <select
                  value={visit.visit_id}
                  onChange={(e) => {
                    setVisit(e.target.value);
                    setAfter("");
                  }}
                >
                  {data.later.map((candidate) => (
                    <option key={candidate.visit_id} value={candidate.visit_id}>
                      {candidate.scope} ·{" "}
                      {new Date(candidate.captured_at).toLocaleDateString(
                        "es-BO",
                      )}
                    </option>
                  ))}
                </select>
              </label>
              <label>
                Evidencia posterior
                <select
                  value={afterId}
                  onChange={(e) => setAfter(e.target.value)}
                >
                  <option value="">Sin evidencia seleccionada</option>
                  {visit.evidences.map((mark) => (
                    <option key={mark.id} value={mark.id}>
                      {mark.label} · {mark.sector_name ?? "Sin sector"} ·{" "}
                      {quality[mark.quality]}
                    </option>
                  ))}
                </select>
              </label>
              {after ? (
                <OriginalPreview key={after.id} evidence={after} />
              ) : (
                <Empty>
                  Selecciona la evidencia posterior de la zona que quieres
                  comparar.
                </Empty>
              )}
            </div>
          </div>
          {eligible && before && (
            <div className="order-verification">
              <h3>Registrar resultado de la comparación</h3>
              <p>
                Indica si las imágenes muestran la misma zona con suficiente
                detalle, qué cambió y qué dudas permanecen.
              </p>
              <Action
                key={data.version}
                label="Guardar verificación"
                submit={async (fields) => {
                  await request(
                    `/orders/${id}/verify`,
                    {
                      intervention_id: intervention,
                      before_annotation_id: before.id,
                      after_visit_id: visit.visit_id,
                      after_approval_id: visit.approval_id,
                      after_annotation_id: after?.id ?? null,
                      visibility,
                      outcome,
                      action,
                      reason: fields.reason,
                      uncertainty: fields.uncertainty,
                    },
                    "POST",
                    { "If-Match": String(data.version) },
                  );
                  setAction("record");
                }}
              >
                <label>
                  Comparabilidad
                  <select
                    value={visibility}
                    onChange={(event) => {
                      const value = event.target
                        .value as keyof typeof visibilityLabels;
                      setVisibility(value);
                      setOutcome(
                        value === "matched" ? "unchanged" : "not_comparable",
                      );
                      setAction("record");
                    }}
                  >
                    {Object.entries(visibilityLabels).map(([value, label]) => (
                      <option key={value} value={value}>
                        {label}
                      </option>
                    ))}
                  </select>
                </label>
                <label>
                  Cambio observado
                  <select
                    value={outcome}
                    onChange={(e) => {
                      setOutcome(e.target.value as keyof typeof outcomes);
                      setAction("record");
                    }}
                  >
                    {Object.entries(outcomes)
                      .filter(([value]) =>
                        visibility === "matched"
                          ? value !== "not_comparable"
                          : value === "not_comparable",
                      )
                      .map(([value, label]) => (
                        <option key={value} value={value}>
                          {label}
                        </option>
                      ))}
                  </select>
                </label>
                <label>
                  Decisión sobre la orden
                  <select
                    value={action}
                    onChange={(e) => setAction(e.target.value)}
                  >
                    <option value="record">Registrar comparación</option>
                    {visibility === "matched" &&
                      outcome === "resolved" &&
                      data.state === "submitted" && (
                        <option value="close">Verificar y cerrar orden</option>
                      )}
                    {visibility === "matched" &&
                      [
                        "improved",
                        "unchanged",
                        "worsened",
                        "recurrence",
                      ].includes(outcome) && (
                        <option value="reopen">
                          Reabrir orden por persistencia
                        </option>
                      )}
                  </select>
                </label>
                <label>
                  Motivo de comparación
                  <textarea
                    name="reason"
                    minLength={2}
                    maxLength={1000}
                    required
                  />
                </label>
                <label>
                  Incertidumbre y limitaciones
                  <textarea
                    name="uncertainty"
                    minLength={2}
                    maxLength={1000}
                    required
                  />
                </label>
              </Action>
            </div>
          )}
        </>
      )}
      {!!data?.history.length && (
        <details open className="order-verification-history">
          <summary>Historial de verificación</summary>
          {data.history.map((entry) => (
            <section className="order-evidence" key={entry.id}>
              <strong>
                {outcomes[entry.outcome as keyof typeof outcomes]} ·{" "}
                {entry.action === "close"
                  ? "Cierre verificado"
                  : entry.action === "reopen"
                    ? "Reapertura"
                    : "Registro"}
              </strong>
              <p>{entry.reason}</p>
              <small>
                {entry.uncertainty} ·{" "}
                {new Date(entry.created_at).toLocaleString("es-BO")}
              </small>
              <div className="order-comparison-grid">
                <OriginalPreview evidence={entry.evidence.before} />
                {entry.evidence.after && (
                  <OriginalPreview evidence={entry.evidence.after} />
                )}
              </div>
            </section>
          ))}
        </details>
      )}
    </section>
  );
}

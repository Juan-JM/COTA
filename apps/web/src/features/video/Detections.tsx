import { useEffect, useState } from "react";
import { Action, Alert } from "../../design/Common";
import { api, base, organization, request, useData } from "../../shared/client";

type Model = { task: string; version: string; classes: Record<string, number> };
type Region = { component: number; bbox: number[]; mean_probability: number };
type Output = {
  class: string;
  threshold: number;
  mask_id: string;
  regions: Region[];
};
type Sample = { pts: number; bbox: number[]; mask_id: string; origin: string };
type Run = {
  id: string;
  job_id: string;
  media_id: string;
  pts: number;
  task: string;
  model_version: string;
  parent_id: string | null;
  state: string;
  result: {
    outputs?: Output[];
    evidence?: Sample[];
    label?: string;
    reason?: string;
    last_valid_pts?: number;
  } | null;
};
export type DetectionOverlay = {
  pts: number;
  box: number[];
  url: string;
  label?: string;
};
const labels: Record<string, string> = {
  crack: "Fisura visible",
  surface_loss: "Pérdida de revestimiento",
  mold: "Moho o algas",
  paint: "Pintura deteriorada",
  glass: "Vidrio o ventana dañada",
  corrosion: "Óxido o corrosión",
  loose: "Elemento suelto o roto",
  vegetation: "Vegetación",
  stain: "Mancha visible",
};
const states: Record<string, string> = {
  queued: "En cola",
  running: "Analizando",
  completed: "Finalizado",
  failed: "Falló",
  cancelled: "Cancelado",
};
const reasons: Record<string, string> = {
  sequence_end: "Fin de secuencia",
  scene_cut: "Corte de plano",
  missing_detection: "Detección perdida",
  geometry_changed: "Geometría distinta",
  insufficient_texture: "Textura insuficiente",
  lost_flow: "Movimiento perdido",
  inconsistent_motion: "Movimiento incoherente",
  lost_overlap: "Región perdida",
  ambiguous_detection: "Región ambigua",
};

function maskUrl(run: string, mask: string) {
  return `${base}/analyses/${run}/masks/${mask}?organization=${encodeURIComponent(organization())}`;
}

export function useDetectionRuns(path: string) {
  const [poll, setPoll] = useState(false);
  const runs = useData<Run[]>(
    path + "/observations",
    true,
    poll ? 1500 : undefined,
  );
  useEffect(() => {
    setPoll(
      (runs.data ?? []).some((row) =>
        ["queued", "running"].includes(row.state),
      ),
    );
  }, [runs.data]);
  return runs;
}

export function overlaysAt(runs: Run[], media: string, pts?: number) {
  const overlays: DetectionOverlay[] = [];
  for (const run of runs) {
    if (run.media_id !== media || run.state !== "completed") continue;
    for (const output of run.result?.outputs ?? []) {
      if (run.pts !== pts) continue;
      for (const region of output.regions) {
        overlays.push({
          pts: run.pts,
          box: region.bbox,
          url: maskUrl(run.id, output.mask_id),
          label: labels[output.class],
        });
      }
    }
    for (const sample of run.result?.evidence ?? []) {
      if (sample.pts !== pts) continue;
      overlays.push({
        pts: sample.pts,
        box: sample.bbox,
        url: maskUrl(run.id, sample.mask_id),
        label: labels[run.result?.label ?? ""],
      });
    }
  }
  return overlays;
}

export function Detections({
  preview,
  path,
  media,
  pts,
  image,
  inspector,
  usable,
  show,
  runs,
  active,
}: {
  path: string;
  media: string;
  pts: number;
  image: boolean;
  inspector: boolean;
  usable: boolean;
  show: (overlay: DetectionOverlay) => void;
  preview: boolean;
  runs: ReturnType<typeof useDetectionRuns>;
  active?: DetectionOverlay;
}) {
  const models = useData<Model[]>("/models/available");
  const relevant = (runs.data ?? []).filter((row) => row.media_id === media);
  if (preview && !models.data?.length && !relevant.length && !runs.error)
    return null;
  if (models.data?.length === 0 && !relevant.length && !runs.error)
    return (
      <small>Revisión manual · Detección automática aún no disponible.</small>
    );
  const automaticModels = Array.from(
    new Map((models.data ?? []).map((model) => [model.task, model])).values(),
  );
  return (
    <>
      <hr />
      <h2>Detección y seguimiento</h2>
      <Alert error={models.error || runs.error} />
      {models.data?.length === 0 && (
        <p>
          Detección automática no disponible. No hay modelos aptos publicados.
        </p>
      )}
      {!!models.data?.length && inspector && usable && (
        <Action
          label="Analizar captura"
          submit={async () => {
            try {
              for (const model of automaticModels) {
                await request(
                  path + "/analyses",
                  {
                    media_id: media,
                    task: model.task,
                    version: model.version,
                    pts,
                  },
                  "POST",
                  { "Idempotency-Key": crypto.randomUUID() },
                );
              }
            } finally {
              await runs.refetch();
            }
          }}
        />
      )}
      {relevant.map((run) => (
        <details
          key={run.id}
          open={run.state !== "completed" || run.pts === pts}
        >
          <summary>
            {run.parent_id ? "Seguimiento" : "Candidatos"} · {run.model_version} · {states[run.state]}
          </summary>
          {run.state === "failed" && inspector && (
            <Action
              label="Reintentar"
              secondary
              submit={() => api(`/jobs/${run.job_id}/retry`, {})}
            />
          )}
          {["queued", "running"].includes(run.state) && inspector && (
            <Action
              label="Cancelar"
              secondary
              submit={() => api(`/jobs/${run.job_id}/cancel`, {})}
            />
          )}
          {run.result?.outputs?.map((output) => (
            <Candidates
              key={output.class}
              run={run}
              output={output}
              image={image}
              inspector={inspector}
              show={show}
              active={active}
            />
          ))}
          {run.result?.evidence && (
            <div className="stack">
              <p>
                {labels[run.result.label ?? ""]} ·{" "}
                {reasons[run.result.reason ?? ""] ?? "Seguimiento terminado"}
              </p>
              <small>Máscaras precalculadas.</small>
              {run.result.evidence.map((sample) => (
                <button
                  className="secondary"
                  type="button"
                  key={sample.pts}
                  onClick={() =>
                    show({
                      pts: sample.pts,
                      box: sample.bbox,
                      url: maskUrl(run.id, sample.mask_id),
                      label: labels[run.result?.label ?? ""],
                    })
                  }
                >
                  {sample.origin === "initial_candidate"
                    ? "Candidato inicial"
                    : "Redetectado"}
                </button>
              ))}
            </div>
          )}
        </details>
      ))}
    </>
  );
}

function Candidates({
  run,
  output,
  image,
  inspector,
  show,
  active,
}: {
  run: Run;
  output: Output;
  image: boolean;
  inspector: boolean;
  show: (overlay: DetectionOverlay) => void;
  active?: DetectionOverlay;
}) {
  const [selected, select] = useState(output.regions[0]?.component);
  const region = output.regions.find((entry) => entry.component === selected);
  const url = maskUrl(run.id, output.mask_id);
  return (
    <div className="stack">
      <b>
        {labels[output.class]} · {output.regions.length} candidatos
      </b>
      {region && (
        <>
          <div className="inspection-findings">
            {output.regions.map((item) => (
              <button
                type="button"
                className="secondary inspection-finding"
                key={item.component}
                aria-pressed={
                  active?.url === url &&
                  active.pts === run.pts &&
                  selected === item.component
                }
                onClick={() => {
                  select(item.component);
                  show({
                    pts: run.pts,
                    box: item.bbox,
                    url,
                    label: labels[output.class],
                  });
                }}
              >
                <span>{item.component}</span>
                <span>
                  <strong>{labels[output.class]}</strong>
                  <small>
                    {(100 * item.mean_probability).toFixed(1)} %
                  </small>
                </span>
              </button>
            ))}
          </div>
          <small>
            Confianza del modelo {(100 * region.mean_probability).toFixed(1)} %
          </small>
          <button
            type="button"
            className="secondary"
            onClick={() =>
              show({
                pts: run.pts,
                box: region.bbox,
                url,
                label: labels[output.class],
              })
            }
          >
            Ver candidato en original
          </button>
          <a href={url} target="_blank" rel="noreferrer">
            Abrir máscara de clase
          </a>
          {inspector && (
            <>
              <Action
                label="Confirmar observación"
                submit={(data) =>
                  api(`/analyses/${run.id}/confirm`, {
                    label: output.class,
                    component: region.component,
                    description: data.description,
                  })
                }
              >
                <label>
                  Descripción revisada
                  <input
                    name="description"
                    defaultValue={labels[output.class]}
                    minLength={2}
                    maxLength={120}
                    required
                  />
                </label>
              </Action>
              {!image && (
                <Action
                  label="Seguir región"
                  secondary
                  submit={() =>
                    request(
                      `/analyses/${run.id}/tracks`,
                      {
                        label: output.class,
                        component: region.component,
                        count: 12,
                      },
                      "POST",
                      { "Idempotency-Key": crypto.randomUUID() },
                    )
                  }
                />
              )}
            </>
          )}
        </>
      )}
    </div>
  );
}

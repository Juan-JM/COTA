import { useState } from "react";
import { Alert, Empty } from "../../design/Common";
import { Modal } from "../../design/Modal";
import { api, client, useData, type Sector } from "../../shared/client";

export type Mark = {
  id: string;
  media_id: string;
  pts: number;
  box: number[];
  label: string;
};
export type Evidence = Mark & {
  author: string;
  created_at: string;
  sector_id: string | null;
  media_name: string;
  media_sha256: string;
  media_mime: string;
  time_base: [number, number] | null;
  image_size: [number, number];
  seconds: number;
  analysis_origin?: {
    model_task: string;
    model_version: string;
    weights_sha256: string;
  } | null;
};
type Group = { id: string; evidences: Evidence[] };
type State = { version: number; can_undo: boolean; groups: Group[] };
type Change =
  | { action: "merge"; group_ids: string[] }
  | { action: "split"; group_id: string; annotation_ids: string[] }
  | { action: "undo" };
type Event = {
  id: string;
  action: Change["action"];
  author: string;
  reason: string;
  revision: number;
  created_at: string;
};
const labels = { merge: "Unión", split: "Separación", undo: "Deshacer" };

export function Consolidation({
  path,
  sectors,
  inspector,
  openOriginal,
}: {
  path: string;
  sectors: Sector[];
  inspector: boolean;
  openOriginal: (mark: Mark) => void;
}) {
  const endpoint = path + "/consolidation";
  const state = useData<State>(endpoint);
  const history = useData<Event[]>(endpoint + "/history");
  const [selected, select] = useState<string[]>([]);
  const [splitFrom, setSplitFrom] = useState<string>();
  const [splitMarks, setSplitMarks] = useState<string[]>([]);
  const [reason, setReason] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>();
  const [success, setSuccess] = useState("");
  const [opened, setOpened] = useState(false);
  const groups = state.data?.groups ?? [];
  const canMerge = groups.length > 1;
  const canSplit = groups.some((group) => group.evidences.length > 1);
  const mergeIds = selected.filter((id) =>
    groups.some((group) => group.id === id),
  );
  const splitting = groups.find((group) => group.id === splitFrom);
  const splitIds = splitMarks.filter((id) =>
    splitting?.evidences.some((mark) => mark.id === id),
  );

  function toggle(ids: string[], id: string) {
    return ids.includes(id)
      ? ids.filter((value) => value !== id)
      : [...ids, id];
  }

  async function edit(change: Change) {
    if (!state.data || busy) return;
    setBusy(true);
    setError(undefined);
    setSuccess("");
    try {
      await api(
        endpoint,
        { ...change, reason: reason.trim() },
        state.data.version,
      );
      select([]);
      setSplitMarks([]);
      setSplitFrom(undefined);
      setReason("");
      setSuccess("Cambios guardados.");
      await client.invalidateQueries();
    } catch (err) {
      setError(err);
      await state.refetch();
    } finally {
      setBusy(false);
    }
  }

  if (state.error && inspector) return <Alert error={state.error} />;
  if (
    !inspector ||
    groups.reduce((count, group) => count + group.evidences.length, 0) < 2
  )
    return null;
  return (
    <div className="panel between">
      <div>
        <h3>Observaciones repetidas</h3>
        <p>Agrupa distintas vistas de una misma señal visible.</p>
      </div>
      <button
        type="button"
        className="secondary"
        onClick={() => setOpened(true)}
      >
        Consolidar observaciones · {groups.length} casos provisionales
      </button>
      {opened && (
        <Modal
          title="Agrupar observaciones"
          description="Selecciona las observaciones que muestran la misma señal."
          onClose={() => {
            if (!busy) setOpened(false);
          }}
        >
          <Alert error={state.error || error} />
          {!state.data ? (
            <Empty>Consultando observaciones…</Empty>
          ) : groups.length === 0 ? (
            <Empty>
              Guarda una anotación sobre una foto o video para comenzar.
            </Empty>
          ) : (
            <div className="stack">
              <p>
                El inspector decide qué observaciones corresponden a la misma
                señal visible.
              </p>
              {groups.map((group) => (
                <section key={group.id} className="panel stack">
                  <div className="between">
                    <strong>
                      {group.evidences.length}{" "}
                      {group.evidences.length === 1
                        ? "evidencia"
                        : "evidencias"}
                    </strong>
                    {canMerge && (
                      <label className="inline">
                        <input
                          type="checkbox"
                          checked={mergeIds.includes(group.id)}
                          onChange={() => select(toggle(mergeIds, group.id))}
                        />
                        Seleccionar caso para unir
                      </label>
                    )}
                  </div>
                  {group.evidences.map((mark) => {
                    const sector = sectors.find(
                      (value) => value.id === mark.sector_id,
                    );
                    return (
                      <div key={mark.id} className="stack">
                        <strong>{mark.label}</strong>
                        <small>
                          {mark.media_name} ·{" "}
                          {sector ? sector.name : "Sin sector asignado"}{" "}
                        </small>
                        <small>
                          Registrada el{" "}
                          {new Date(mark.created_at).toLocaleString("es-BO")}
                        </small>
                        {mark.analysis_origin && (
                          <small>Señal sugerida y revisada en la captura</small>
                        )}
                        <button
                          type="button"
                          className="secondary"
                          onClick={() => {
                            setOpened(false);
                            openOriginal(mark);
                          }}
                        >
                          Abrir original
                        </button>
                        {inspector && group.evidences.length > 1 && (
                          <label className="inline">
                            <input
                              type="checkbox"
                              checked={
                                splitFrom === group.id &&
                                splitIds.includes(mark.id)
                              }
                              onChange={() => {
                                setSplitFrom(group.id);
                                setSplitMarks(
                                  toggle(
                                    splitFrom === group.id ? splitIds : [],
                                    mark.id,
                                  ),
                                );
                              }}
                            />
                            Separar esta evidencia
                          </label>
                        )}
                      </div>
                    );
                  })}
                </section>
              ))}
              {inspector && (
                <>
                  <label>
                    Motivo de consolidación
                    <input
                      value={reason}
                      onChange={(event) => setReason(event.target.value)}
                      maxLength={500}
                    />
                  </label>
                  {success && (
                    <small role="status" className="success">
                      {success}
                    </small>
                  )}
                  <div className="tabs">
                    {canMerge && (
                      <button
                        type="button"
                        disabled={
                          busy ||
                          reason.trim().length < 2 ||
                          mergeIds.length < 2
                        }
                        onClick={() =>
                          edit({ action: "merge", group_ids: mergeIds })
                        }
                      >
                        Unir casos seleccionados
                      </button>
                    )}
                    {canSplit && (
                      <button
                        type="button"
                        className="secondary"
                        disabled={
                          busy ||
                          reason.trim().length < 2 ||
                          !splitting ||
                          splitIds.length === 0 ||
                          splitIds.length >= splitting.evidences.length
                        }
                        onClick={() =>
                          splitting &&
                          edit({
                            action: "split",
                            group_id: splitting.id,
                            annotation_ids: splitIds,
                          })
                        }
                      >
                        Separar evidencias seleccionadas
                      </button>
                    )}
                    {state.data.can_undo && (
                      <button
                        type="button"
                        className="secondary"
                        disabled={
                          busy ||
                          reason.trim().length < 2 ||
                          !state.data.can_undo
                        }
                        onClick={() => edit({ action: "undo" })}
                      >
                        Deshacer último cambio
                      </button>
                    )}
                  </div>
                </>
              )}
            </div>
          )}
          <details>
            <summary>Historial de cambios</summary>
            <Alert error={history.error} />
            {history.data?.length === 0 && (
              <p>Aún no hay cambios registrados.</p>
            )}
            {history.data?.map((event) => (
              <p key={event.id}>
                <strong>{labels[event.action]}</strong> · {event.reason}
                <br />
                <small>
                  Revisión {event.revision} ·{" "}
                  {new Date(event.created_at).toLocaleString("es-BO")}
                </small>
              </p>
            ))}
          </details>
        </Modal>
      )}
    </div>
  );
}

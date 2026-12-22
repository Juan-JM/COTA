import { useEffect, useState } from "react";
import { Alert } from "../../design/Common";
import { request, useData } from "../../shared/client";

type Notes = {
  summary: string;
  actions: { tipo: string; recomendacion: string }[];
  observations: string;
  model: string;
  version: number;
};

/** Lo que la IA local redacta y el inspector corrige antes de generar el PDF. */
export function Analysis({ path }: { path: string }) {
  const notes = useData<Notes>(`${path}/report-notes`);
  const [draft, edit] = useState<Notes>();
  const [busy, setBusy] = useState("");
  const [status, tell] = useState("");
  const [error, setError] = useState<unknown>(null);
  useEffect(() => {
    if (notes.data) edit(notes.data);
  }, [notes.data]);
  if (!draft) return <Alert error={notes.error} />;

  const changed = JSON.stringify(draft) !== JSON.stringify(notes.data);
  async function run(label: string, done: string, action: () => Promise<void>) {
    setBusy(label);
    tell("");
    setError(null);
    try {
      await action();
      await notes.refetch();
      tell(done);
    } catch (e) {
      setError(e);
    } finally {
      setBusy("");
    }
  }
  async function save() {
    const { summary, actions, observations } = draft!;
    await request(
      `${path}/report-notes`,
      { summary, actions, observations },
      "PUT",
      { "If-Match": String(draft!.version) },
    );
  }

  return (
    <div className="stack analysis">
      <h3>Análisis para el informe</h3>
      <small>
        La IA de este equipo redacta un borrador con los hallazgos confirmados.
        Revísalo, corrige lo que haga falta y añade tus observaciones.
      </small>
      <button
        type="button"
        className="secondary"
        disabled={!!busy}
        onClick={() =>
          run("generate", "Borrador listo. Revísalo.", async () => {
            // Primero se guardan las observaciones para que la IA las tenga.
            if (changed) await save();
            await request(`${path}/report-notes/generate`, {}, "POST");
          })
        }
      >
        {busy === "generate"
          ? "Redactando… puede tardar hasta un minuto"
          : draft.summary
            ? "Volver a redactar con IA"
            : "Redactar con IA"}
      </button>
      {(draft.summary || draft.actions.length > 0) && (
        <>
          <label>
            Resumen
            <textarea
              rows={5}
              maxLength={2000}
              value={draft.summary}
              onChange={(e) => edit({ ...draft, summary: e.target.value })}
            />
          </label>
          {draft.actions.map((action, i) => (
            <label key={action.tipo}>
              {i + 1}. {action.tipo}
              <textarea
                rows={2}
                minLength={2}
                maxLength={600}
                value={action.recomendacion}
                onChange={(e) =>
                  edit({
                    ...draft,
                    actions: draft.actions.map((a, j) =>
                      j === i ? { ...a, recomendacion: e.target.value } : a,
                    ),
                  })
                }
              />
            </label>
          ))}
        </>
      )}
      <label>
        Observaciones del inspector
        <textarea
          rows={4}
          maxLength={4000}
          placeholder="Lo que viste en sitio y quieres que conste en el informe"
          value={draft.observations}
          onChange={(e) => edit({ ...draft, observations: e.target.value })}
        />
      </label>
      <button
        type="button"
        disabled={!changed || !!busy}
        onClick={() =>
          run("save", "Guardado. Genera el informe para incluirlo.", save)
        }
      >
        Guardar cambios
      </button>
      {status && <p role="status">{status}</p>}
      <Alert error={error} />
    </div>
  );
}

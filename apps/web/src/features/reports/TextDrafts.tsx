import { useState } from "react";
import { Alert } from "../../design/Common";
import { request, useData, client } from "../../shared/client";

type Provider = "template" | "local" | "api";
type Preferences = {
  local_enabled: boolean;
  api_enabled: boolean;
  version: number;
};
type Draft = {
  id: string;
  provider_requested: Provider;
  provider_used: Provider;
  fallback_reason: string | null;
  content: { paragraphs: { text: string; source_ids: string[] }[] };
  author: string;
  created_at: string;
};
const labels = {
  template: "Plantilla",
  local: "Modelo local",
  api: "API Gemini",
};
const reasons: Record<string, string> = {
  provider_disabled: "Proveedor desactivado en la empresa.",
  provider_unavailable: "Proveedor no disponible.",
  invalid_output: "Respuesta del proveedor incompatible con las evidencias.",
};

export function DraftTextPanel({
  reportId,
  inspector,
}: {
  reportId: string;
  inspector: boolean;
}) {
  const path = `/reports/${reportId}/draft-text`;
  const history = useData<Draft[]>(path);
  const settings = useData<Preferences>("/text-preferences", inspector);
  const [provider, setProvider] = useState<Provider>("template");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>(null);

  async function generate() {
    setError(null);
    setBusy(true);
    try {
      await request(path, { provider }, "POST");
      await history.refetch();
    } catch (e) {
      setError(e);
    } finally {
      setBusy(false);
    }
  }

  return (
    <details>
      <summary>Borradores de texto</summary>
      <p>Redacción opcional basada en las evidencias del informe.</p>
      <Alert error={error || history.error || settings.error} />
      {inspector && (
        <div>
          <label>
            Proveedor de redacción
            <select
              value={provider}
              onChange={(e) => setProvider(e.target.value as Provider)}
              disabled={busy}
            >
              <option value="template">{labels.template}</option>
              <option value="local" disabled={!settings.data?.local_enabled}>
                {labels.local}
              </option>
              <option value="api" disabled={!settings.data?.api_enabled}>
                {labels.api}
              </option>
            </select>
          </label>
          <button type="button" onClick={generate} disabled={busy}>
            {busy ? "Generando…" : "Generar borrador de texto"}
          </button>
        </div>
      )}
      {history.data?.length === 0 && <p>Sin borradores todavía.</p>}
      {history.data?.map((draft) => (
        <article key={draft.id}>
          <h4>
            {new Date(draft.created_at).toLocaleString("es")} ·{" "}
            {labels[draft.provider_used]}
          </h4>
          <p>
            Proveedor solicitado: {labels[draft.provider_requested]}
          </p>
          {draft.fallback_reason && (
            <p role="status">
              {reasons[draft.fallback_reason]} Se utilizó la plantilla.
            </p>
          )}
          {draft.content.paragraphs.map((paragraph, index) => (
            <div key={index}>
              <p>{paragraph.text}</p>
              <details>
                <summary>
                  Trazabilidad de fuentes ({paragraph.source_ids.length})
                </summary>
                <ul>
                  {paragraph.source_ids.map((id) => (
                    <li key={id}>{id}</li>
                  ))}
                </ul>
              </details>
            </div>
          ))}
        </article>
      ))}
    </details>
  );
}

export function TextPreferencesPanel({ canManage }: { canManage: boolean }) {
  const path = "/text-preferences";
  const settings = useData<Preferences>(path);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>(null);

  async function change(key: "local_enabled" | "api_enabled", value: boolean) {
    if (!settings.data) return;
    setBusy(true);
    setError(null);
    try {
      await request(path, { [key]: value }, "PATCH", {
        "If-Match": String(settings.data.version),
      });
    } catch (e) {
      setError(e);
    } finally {
      await client.invalidateQueries();
      setBusy(false);
    }
  }

  return (
    <section className="panel">
      <h2>Redacción asistida</h2>
      <p>
        La plantilla siempre está disponible. Los proveedores reciben únicamente
        códigos anónimos de hechos del informe.
      </p>
      <Alert error={error || settings.error} />
      <label>
        <input
          type="checkbox"
          checked={Boolean(settings.data?.local_enabled)}
          disabled={!canManage || busy || !settings.data}
          onChange={(e) => change("local_enabled", e.target.checked)}
        />{" "}
        Activar modelo local (LM Studio)
      </label>
      <label>
        <input
          type="checkbox"
          checked={Boolean(settings.data?.api_enabled)}
          disabled={!canManage || busy || !settings.data}
          onChange={(e) => change("api_enabled", e.target.checked)}
        />{" "}
        Activar API Gemini
      </label>
    </section>
  );
}

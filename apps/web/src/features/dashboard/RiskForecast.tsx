import { useState } from "react";
import { Link } from "../../shared/navigation";
import { Modal } from "../../design/Modal";
import { Action, Alert } from "../../design/Common";
import { api, organization, useData } from "../../shared/client";

type Profile = {
  version: number;
  year_built: number | null;
  floors: number | null;
  materials: string[];
  previous_result: string | null;
};
type Risk = {
  profile: Profile;
  missing: string[];
  limits: string[];
  unavailable?: string;
  forecast: null | {
    probabilities: Record<string, number>;
    level: string;
    unsafe_base_rate: number;
    used_history: boolean;
    open_cases: number;
    priority_cases: number;
    model_version: string;
    recommendations: { action: string; reason: string; when: string }[];
  };
};

const materials: Record<string, string> = {
  masonry: "Ladrillo o bloque (mampostería)",
  natural_stone: "Piedra natural",
  terra_cotta: "Terracota",
  cast_stone: "Piedra artificial",
  concrete: "Hormigón",
  stucco: "Revoque o estuco",
  metal: "Metal",
  glass: "Vidrio",
  other: "Otro",
};
const results: Record<string, string> = {
  safe: "Sin problemas",
  swarmp: "Necesitaba reparación o mantenimiento",
  unsafe: "Había condiciones peligrosas",
};
const classes: Record<string, string> = {
  safe: "Segura",
  swarmp: "Requiere reparación",
  unsafe: "Insegura",
};
const levels: Record<string, string> = {
  low: "Riesgo relativo bajo",
  medium: "Riesgo relativo medio",
  high: "Riesgo relativo alto",
};
const fieldNames: Record<string, string> = {
  year_built: "año de construcción",
  floors: "pisos",
  materials: "materiales",
  previous_result: "resultado de la última revisión",
};
const percent = (value: number) => `${Math.round(value * 100)} %`;
const path = (id: string) => `/buildings/${id}/risk`;

/** Datos que el inspector declara en la ficha del inmueble. */
export function FacadeData({ id, edit }: { id: string; edit: boolean }) {
  const { data, error } = useData<Risk>(path(id));
  const [editing, setEditing] = useState(false);
  const profile = data?.profile;
  return (
    <section className="panel">
      {editing && profile && (
        <Modal title="Datos de la fachada" onClose={() => setEditing(false)}>
          <Action
            label="Guardar datos"
            reset={false}
            submit={async (d) => {
              await api(`/buildings/${id}/facade-profile`, {
                version: profile.version,
                year_built: d.year_built ? Number(d.year_built) : null,
                floors: d.floors ? Number(d.floors) : null,
                materials: Object.keys(materials).filter(
                  (key) => d["material_" + key],
                ),
                previous_result: d.previous_result || null,
              });
              setEditing(false);
            }}
          >
            <p>
              <small>Todo es opcional. Deja vacío lo que no sepas.</small>
            </p>
            <label>
              Año de construcción
              <input
                name="year_built"
                type="number"
                min={1600}
                max={2100}
                defaultValue={profile.year_built ?? ""}
              />
            </label>
            <label>
              Número de pisos
              <input
                name="floors"
                type="number"
                min={1}
                max={200}
                defaultValue={profile.floors ?? ""}
              />
            </label>
            <fieldset>
              <legend>Materiales de la fachada</legend>
              {Object.entries(materials).map(([key, label]) => (
                <label className="inline" key={key}>
                  <input
                    type="checkbox"
                    name={"material_" + key}
                    defaultChecked={profile.materials.includes(key)}
                  />
                  {label}
                </label>
              ))}
            </fieldset>
            <label>
              ¿Cómo quedó la última revisión?
              <select
                name="previous_result"
                defaultValue={profile.previous_result ?? ""}
              >
                <option value="">Sin revisión previa o no lo sé</option>
                {Object.entries(results).map(([value, label]) => (
                  <option key={value} value={value}>
                    {label}
                  </option>
                ))}
              </select>
            </label>
          </Action>
        </Modal>
      )}
      <header className="between">
        <h2>Datos para el pronóstico</h2>
        {edit && profile && (
          <button
            type="button"
            className="secondary"
            onClick={() => setEditing(true)}
          >
            Completar datos
          </button>
        )}
      </header>
      <Alert error={error} />
      {profile && (
        <dl>
          <dt>Año de construcción</dt>
          <dd>{profile.year_built ?? "Sin registrar"}</dd>
          <dt>Pisos</dt>
          <dd>{profile.floors ?? "Sin registrar"}</dd>
          <dt>Materiales</dt>
          <dd>
            {profile.materials.map((m) => materials[m]).join(", ") ||
              "Sin registrar"}
          </dd>
          <dt>Última revisión</dt>
          <dd>{results[profile.previous_result ?? ""] ?? "Sin registrar"}</dd>
        </dl>
      )}
      <p>
        <Link href="/insights">Ver el pronóstico en Tendencias</Link>
      </p>
    </section>
  );
}

function Result({ id }: { id: string }) {
  const { data, error } = useData<Risk>(path(id));
  if (!data) return error ? <Alert error={error} /> : <p>Calculando…</p>;
  const forecast = data.forecast;
  return (
    <div className="stack">
      {!forecast ? (
        <p>{data.unavailable}</p>
      ) : (
        <>
          <p>
            <span className="tag">{levels[forecast.level]}</span> Estimación
            para la próxima inspección. Referencia de fachada insegura en los
            datos: {percent(forecast.unsafe_base_rate)}.
          </p>
          <div className="dashboard-metrics">
            {Object.entries(classes).map(([key, label]) => (
              <div key={key}>
                <strong>{percent(forecast.probabilities[key])}</strong>
                <p>{label}</p>
              </div>
            ))}
          </div>
          {!forecast.used_history && (
            <p role="note">
              <strong>Pronóstico muy débil:</strong> sin el resultado de una
              revisión anterior, el modelo no acierta más que elegir siempre la
              clase más común.
            </p>
          )}
          <h3>Recomendaciones</h3>
          <ul>
            {forecast.recommendations.map((item) => (
              <li key={item.action}>
                <strong>{item.when}:</strong> {item.action}
                <br />
                <small>{item.reason}</small>
              </li>
            ))}
          </ul>
        </>
      )}
      {!!data.missing.length && (
        <small>
          Sin registrar: {data.missing.map((key) => fieldNames[key]).join(", ")}
          . <Link href={`/buildings/${id}`}>Completar en la ficha</Link>
        </small>
      )}
      <details>
        <summary>Límites de este pronóstico</summary>
        <ul>
          {data.limits.map((limit) => (
            <li key={limit}>{limit}</li>
          ))}
        </ul>
        {forecast && <small>Modelo {forecast.model_version}</small>}
      </details>
    </div>
  );
}

export function RiskForecast({
  buildings,
}: {
  buildings: { id: string; name: string }[];
}) {
  const [chosen, choose] = useState("");
  const id = buildings.some((b) => b.id === chosen)
    ? chosen
    : (buildings[0]?.id ?? "");
  if (!id) return null;
  return (
    <section className="panel stack" style={{ marginBottom: 18 }}>
      <h2>Pronóstico de riesgo de fachada</h2>
      <label>
        Inmueble a pronosticar
        <select value={id} onChange={(e) => choose(e.target.value)}>
          {buildings.map((b) => (
            <option key={b.id} value={b.id}>
              {b.name}
            </option>
          ))}
        </select>
      </label>
      <Result key={organization() + id} id={id} />
    </section>
  );
}

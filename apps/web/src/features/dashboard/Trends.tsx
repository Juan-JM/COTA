import { Link } from "../../shared/navigation";
import { useState } from "react";
import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { Alert, Empty, Heading } from "../../design/Common";
import { api, inspect, organization, type Company } from "../../shared/client";
import { RiskForecast } from "./RiskForecast";
import {
  Activity,
  AnalyticsState,
  ModelQuality,
  Operations,
  PortfolioKpis,
  RiskPortfolio,
  useAnalytics,
} from "./Analytics";

type Point = {
  visit_id: string;
  captured_at: string;
  scope: string;
  label: string;
  outcome: string;
  uncertainty: string;
  sources: number;
};
type Series = {
  id: string;
  label: string;
  building: string;
  priority: string;
  state: string;
  basis: string;
  points: Point[];
  limitations: Point[];
  comparable_visits: number;
  next_review: string;
  order_due_on: string | null;
};
type Data = {
  series: Series[];
  buildings: { id: string; name: string }[];
  sectors: { id: string; building_id: string; name: string }[];
  method: string;
};
const basisLabels: Record<string, string> = {
  single: "Una visita",
  two_comparable: "Dos visitas comparables",
  series: "Serie descriptiva",
  insufficient: "Evidencia insuficiente",
};
const outcomes: Record<string, string> = {
  initial: "Observación inicial",
  improved: "Mejoría visible",
  unchanged: "Sin cambio visible",
  worsened: "Deterioro visible mayor",
  resolved: "Resolución visible",
  recurrence: "Recurrencia visible",
  not_comparable: "No comparable",
};
const priorities: Record<string, string> = {
  low: "Baja",
  medium: "Media",
  high: "Alta",
  urgent: "Urgente",
};

function EvidencePoint({ point, company }: { point: Point; company: Company }) {
  const href = inspect(company.roles)
    ? `/inspections/${point.visit_id}`
    : `/reports/${point.visit_id}`;
  return (
    <div className="row">
      <Link href={href}>{point.scope}</Link> ·{" "}
      <strong>{outcomes[point.outcome]}</strong>
      <p>
        {new Date(point.captured_at).toLocaleString("es-BO")} · {point.label} ·{" "}
        {point.sources} {point.sources === 1 ? "fuente" : "fuentes"}
      </p>
      <small>{point.uncertainty}</small>
    </div>
  );
}

export function Trends({ company }: { company: Company }) {
  const [building, setBuilding] = useState("");
  const [sector, setSector] = useState("");
  const [priority, setPriority] = useState("");
  const [synthetic, setSynthetic] = useState(false);
  const [tab, setTab] = useState("risk");
  const analytics = useAnalytics(building);
  const params = new URLSearchParams();
  if (building) params.set("building_id", building);
  if (sector) params.set("sector_id", sector);
  if (priority) params.set("priority", priority);
  params.set("include_synthetic", String(synthetic));
  const path = `/trends?${params.toString()}`;
  const { data, error, isFetching } = useQuery({
    queryKey: [organization(), path],
    queryFn: () => api<Data>(path),
    placeholderData: keepPreviousData,
  });
  return (
    <>
      <Heading
        title="Tendencias y próximas revisiones"
        subtitle="Pronostica el riesgo de la fachada y compara visitas al mismo inmueble."
      />
      <Alert error={error} />
      {!data ? (
        <Empty>Consultando comparaciones…</Empty>
      ) : (
        <>
          <details className="filter-panel">
            <summary>
              Filtrar tendencias
              <small>
                {building || sector || priority || synthetic
                  ? "Filtros aplicados"
                  : "Todos los inmuebles"}
              </small>
            </summary>
            <div className="thirds">
              <label>
                Inmueble
                <select
                  value={building}
                  onChange={(e) => {
                    setBuilding(e.target.value);
                    setSector("");
                  }}
                >
                  <option value="">Todos los edificios</option>
                  {data.buildings.map((b) => (
                    <option value={b.id} key={b.id}>
                      {b.name}
                    </option>
                  ))}
                </select>
              </label>
              <label>
                Sector de tendencias
                <select
                  value={sector}
                  onChange={(e) => setSector(e.target.value)}
                >
                  <option value="">Todos los sectores</option>
                  {data.sectors
                    .filter((s) => !building || s.building_id === building)
                    .map((s) => (
                      <option value={s.id} key={s.id}>
                        {s.name}
                      </option>
                    ))}
                </select>
              </label>
              <label>
                Prioridad de tendencias
                <select
                  value={priority}
                  onChange={(e) => setPriority(e.target.value)}
                >
                  <option value="">Todas</option>
                  {Object.entries(priorities).map(([value, label]) => (
                    <option key={value} value={value}>
                      {label}
                    </option>
                  ))}
                </select>
              </label>
            </div>
            <label className="inline">
              <input
                type="checkbox"
                checked={synthetic}
                onChange={(e) => setSynthetic(e.target.checked)}
              />{" "}
              Incluir ensayos sintéticos
            </label>
            <small>
              {data.method}
              {isFetching ? " · Actualizando…" : ""}
            </small>
          </details>
          {analytics.data ? (
            <PortfolioKpis data={analytics.data} />
          ) : (
            <AnalyticsState error={analytics.error} />
          )}
          <div className="chart-controls" role="tablist">
            {(
              [
                ["risk", "Riesgo"],
                ["activity", "Evolución"],
                ["work", "Trabajo"],
                ["compare", "Comparación de visitas"],
                ["model", "Calidad del modelo"],
              ] as const
            ).map(([key, label]) => (
              <button
                type="button"
                role="tab"
                key={key}
                aria-selected={tab === key}
                className={tab === key ? "" : "secondary"}
                onClick={() => setTab(key)}
              >
                {label}
              </button>
            ))}
          </div>
          {analytics.data && tab === "risk" && (
            <>
              <RiskPortfolio data={analytics.data} />
              <RiskForecast buildings={data.buildings} />
            </>
          )}
          {analytics.data && tab === "activity" && (
            <Activity data={analytics.data} />
          )}
          {analytics.data && tab === "work" && (
            <Operations data={analytics.data} />
          )}
          {analytics.data && tab === "model" && (
            <ModelQuality data={analytics.data} />
          )}
          {tab === "compare" && (
            <>
              <section className="panel stack" style={{ marginTop: 18 }}>
                <h2>¿Qué hallazgos se pueden comparar?</h2>
                {data.series.length > 0 &&
                  data.series.every((s) => s.basis === "single") && (
                    <p>
                      Por ahora hay una sola visita por hallazgo. Registra una
                      segunda inspección de la misma zona para comparar cambios.
                    </p>
                  )}
                <div className="dashboard-metrics">
                  {Object.entries(basisLabels).map(([key, label]) => (
                    <div key={key}>
                      <strong>
                        {data.series.filter((s) => s.basis === key).length}
                      </strong>
                      <p>{label}</p>
                    </div>
                  ))}
                </div>
              </section>
              {data.series.length === 0 && (
                <Empty>
                  No hay hallazgos confirmados para los filtros seleccionados.
                </Empty>
              )}
              {data.series.map((series) => (
                <section
                  className="panel stack"
                  key={series.id}
                  style={{ marginTop: 18 }}
                >
                  <div className="between">
                    <div>
                      <h2>{series.label}</h2>
                      <small>
                        {series.building} · Prioridad{" "}
                        {priorities[series.priority]} ·{" "}
                        {series.state === "closed" ? "Cerrado" : "Abierto"}
                      </small>
                    </div>
                    <span className="tag">{basisLabels[series.basis]}</span>
                  </div>
                  <p>{series.next_review}</p>
                  {series.order_due_on && (
                    <small>
                      Vence el{" "}
                      {new Date(
                        series.order_due_on + "T00:00:00",
                      ).toLocaleDateString("es-BO", {
                        day: "numeric",
                        month: "short",
                        year: "numeric",
                      })}
                    </small>
                  )}
                  <details open>
                    <summary>
                      Observaciones comparables · {series.comparable_visits}
                    </summary>
                    {series.points.map((point) => (
                      <EvidencePoint
                        key={point.visit_id}
                        point={point}
                        company={company}
                      />
                    ))}
                  </details>
                  {!!series.limitations.length && (
                    <details>
                      <summary>
                        Limitaciones de comparación ·{" "}
                        {series.limitations.length}
                      </summary>
                      {series.limitations.map((point, index) => (
                        <EvidencePoint
                          key={`${point.visit_id}-${index}`}
                          point={point}
                          company={company}
                        />
                      ))}
                    </details>
                  )}
                </section>
              ))}
            </>
          )}
        </>
      )}
    </>
  );
}

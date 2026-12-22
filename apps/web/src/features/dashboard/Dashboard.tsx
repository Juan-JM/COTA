import { Link } from "../../shared/navigation";
import { useState } from "react";
import { keepPreviousData, useQuery } from "@tanstack/react-query";
import {
  api,
  canEdit,
  inspect,
  organization,
  type Company,
} from "../../shared/client";
import { Alert, Empty, Go, Heading } from "../../design/Common";
import { assignOrders } from "../maintenance/Orders";
import "./dashboard.css";
import {
  Activity,
  AnalyticsState,
  Operations,
  PortfolioKpis,
  useAnalytics,
} from "./Analytics";

type Row = {
  id: string;
  label: string;
  building: string;
  kind: string;
  state?: string;
  when?: string;
  visit_id?: string;
  priority?: string;
  classification?: string;
  due_on?: string;
  files?: number;
  usable_frames?: number;
  mine?: boolean;
};
type Metric = {
  value: number | null;
  numerator: number | null;
  denominator: number | null;
  rows: Row[];
  previous: number | null;
  delta: number | null;
  missing_history?: number;
};
type Filter = {
  building_id?: string;
  sector_id?: string;
  from_date?: string;
  to_date?: string;
  classification?: string;
  priority?: string;
  include_synthetic?: boolean;
};
type Data = {
  timezone: string;
  cutoff: string;
  updated_at: string;
  filters: Filter;
  metrics: Record<string, Metric>;
  history: Row[];
  consumption: { label: string; used: number; limit: number }[];
  plan_name: string;
  options: {
    buildings: { id: string; name: string; archived: boolean }[];
    sectors: { id: string; building_id: string; name: string }[];
  };
};
const titles: Record<string, string> = {
  buildings: "Edificios activos",
  reviewed: "Visitas revisadas",
  open: "Hallazgos abiertos",
  urgent: "Atención prioritaria",
  coverage: "Cobertura evaluable",
  overdue: "Órdenes vencidas",
  recurrence: "Recurrencia",
};
const states: Record<string, string> = {
  approved: "Aprobada",
  partial: "Parcial",
  open: "Abierto",
  closed: "Cerrado",
  assigned: "Asignada",
  submitted: "Pendiente de verificación",
  reopened: "Reabierta",
  record: "Comparación registrada",
  close: "Cierre verificado",
  reopen: "Reapertura",
};
const priorities: Record<string, string> = {
  low: "Baja",
  medium: "Media",
  high: "Alta",
  urgent: "Urgente",
};
const number = new Intl.NumberFormat("es-BO", { maximumFractionDigits: 2 });

function format(id: string, value: number | null) {
  return value === null
    ? "Sin dato"
    : id === "recurrence"
      ? `${number.format(value * 100)} %`
      : number.format(value);
}

function link(row: Row, company: Company) {
  if (row.kind === "building") return `/buildings/${row.id}`;
  if (row.kind === "order" && (assignOrders(company.roles) || row.mine))
    return `/orders/${row.id}`;
  if (inspect(company.roles) && row.kind === "visit")
    return `/inspections/${row.id}`;
  if (inspect(company.roles) && row.visit_id)
    return `/inspections/${row.visit_id}`;
  if (row.kind === "visit") return `/reports/${row.id}`;
  return null;
}

function Detail({ rows, company }: { rows: Row[]; company: Company }) {
  if (!rows.length)
    return (
      <Empty>
        No hay registros para este indicador en el ámbito seleccionado.
      </Empty>
    );
  return (
    <div className="stack">
      {rows.map((row, index) => {
        const path = link(row, company);
        return (
          <div className="building" key={`${row.kind}-${row.id}-${index}`}>
            <div>
              {path ? (
                <Link href={path}>
                  <strong>{row.label}</strong>
                </Link>
              ) : (
                <strong>{row.label}</strong>
              )}
              <p>
                {row.building}
                {row.when
                  ? ` · ${new Date(row.when).toLocaleString("es-BO")}`
                  : ""}
              </p>
              {row.due_on && <small>Vence {row.due_on}</small>}
              {row.files !== undefined && (
                <small>
                  {row.files} archivos · {row.usable_frames} cuadros aptos ·
                  Área prevista sin dato
                </small>
              )}
            </div>
            {row.priority && (
              <span className="tag">{priorities[row.priority]}</span>
            )}
            {row.state && (
              <span className="tag">{states[row.state] ?? row.state}</span>
            )}
          </div>
        );
      })}
    </div>
  );
}

function MetricCards({
  ids,
  metrics,
  selected,
  select,
}: {
  ids: string[];
  metrics: Data["metrics"];
  selected: string;
  select: (id: string) => void;
}) {
  return (
    <div
      className={`dashboard-kpis${ids.length === 3 ? " dashboard-kpis-secondary" : ""}`}
    >
      {ids.map((id) => {
        const metric = metrics[id];
        const title = titles[id];
        return (
          <section className="panel dashboard-kpi" key={id}>
            <small className="dashboard-kpi-label">{title}</small>
            <strong className="dashboard-kpi-value">
              {format(id, metric.value)}
            </strong>
            <small>
              {metric.denominator === null
                ? "Sin denominador evaluable"
                : `${metric.numerator} de ${metric.denominator}`}
            </small>
            {!!metric.missing_history && (
              <small>
                {metric.missing_history} registros sin estado histórico
                verificable
              </small>
            )}
            <small className="dashboard-kpi-comparison">
              {metric.delta === null
                ? "Sin comparación anterior"
                : `Anterior: ${format(id, metric.previous)} · ${metric.delta > 0 ? "+" : ""}${number.format(id === "recurrence" ? metric.delta * 100 : metric.delta)}${id === "recurrence" ? " pp" : ""}`}
            </small>
            <button
              type="button"
              className="secondary"
              aria-pressed={selected === id}
              aria-controls="dashboard-indicator-detail"
              onClick={() => select(id)}
            >
              Detalle de {title.toLowerCase()}
            </button>
          </section>
        );
      })}
    </div>
  );
}

function ReviewChart({ rows }: { rows: Row[] }) {
  const approved = rows.filter((row) => row.state === "approved").length;
  const partial = rows.filter((row) => row.state === "partial").length;
  const total = approved + partial;
  const approvedShare = total ? (approved / total) * 100 : 0;

  return (
    <section className="panel dashboard-chart">
      <h2>Resultado de las revisiones</h2>
      <p>Inspecciones revisadas en el período seleccionado.</p>
      <div className="dashboard-review-chart">
        <div
          aria-hidden="true"
          className="dashboard-donut"
          style={
            total
              ? {
                  background: `conic-gradient(var(--accent) ${approvedShare}%, #b97825 0)`,
                }
              : undefined
          }
        >
          <div className="dashboard-donut-center">
            <strong>{number.format(total)}</strong>
            <small>Revisadas</small>
          </div>
        </div>
        <ul
          className="dashboard-chart-legend"
          aria-label="Inspecciones por resultado"
        >
          <li>
            <span
              className="dashboard-swatch dashboard-approved"
              aria-hidden="true"
            />
            <span>Aprobadas</span>
            <strong>{number.format(approved)}</strong>
          </li>
          <li>
            <span
              className="dashboard-swatch dashboard-partial"
              aria-hidden="true"
            />
            <span>Parciales</span>
            <strong>{number.format(partial)}</strong>
          </li>
          <li className="dashboard-chart-total">
            <span>Total revisadas</span>
            <strong>{number.format(total)}</strong>
          </li>
        </ul>
      </div>
      {!total && (
        <small className="dashboard-chart-empty">
          Aún no hay inspecciones revisadas en este período.
        </small>
      )}
    </section>
  );
}

function PriorityChart({ rows }: { rows: Row[] }) {
  return (
    <section className="panel dashboard-chart">
      <h2>Hallazgos por prioridad</h2>
      <p>Distribución de los hallazgos abiertos en el corte seleccionado.</p>
      <ul
        className="dashboard-priority-chart"
        aria-label="Hallazgos abiertos por prioridad"
      >
        {Object.entries(priorities)
          .reverse()
          .map(([key, label]) => {
            const count = rows.filter((row) => row.priority === key).length;
            return (
              <li key={key}>
                <span>{label}</span>
                <div className="dashboard-bar-track" aria-hidden="true">
                  <div
                    className={`dashboard-bar-fill dashboard-priority-${key}`}
                    style={{
                      width: `${rows.length ? (count / rows.length) * 100 : 0}%`,
                    }}
                  />
                </div>
                <strong>{number.format(count)}</strong>
              </li>
            );
          })}
      </ul>
      <small
        className={
          rows.length ? "dashboard-chart-caption" : "dashboard-chart-empty"
        }
      >
        {rows.length
          ? `${number.format(rows.length)} hallazgos abiertos en total.`
          : "No hay hallazgos abiertos en el ámbito seleccionado."}
      </small>
    </section>
  );
}

export function Dashboard({ company }: { company: Company }) {
  const [query, setQuery] = useState("");
  const [chosenBuilding, setBuilding] = useState("");
  const [selected, select] = useState("open");
  const [draftSector, setSector] = useState("");
  const path = `/dashboard${query ? `?${query}` : ""}`;
  const analytics = useAnalytics(
    new URLSearchParams(query).get("building_id") ?? "",
  );
  const { data, error, isFetching } = useQuery({
    queryKey: [organization(), path],
    queryFn: () => api<Data>(path),
    placeholderData: keepPreviousData,
  });
  const hasBuildings = data?.options.buildings.some((item) => !item.archived);
  return (
    <>
      <Heading
        title="Resumen de inspecciones"
        subtitle={
          data?.metrics.reviewed.rows.some((r) =>
            r.label.endsWith("· Simulación"),
          )
            ? "El período incluye inspecciones simuladas"
            : company.name
        }
      >
        {hasBuildings === false && canEdit(company.roles) && (
          <Go href="/buildings">Registrar primer inmueble</Go>
        )}
      </Heading>
      <Alert error={error} />
      {!data ? (
        <Empty>Consultando indicadores…</Empty>
      ) : (
        <>
          <details className="filter-panel">
            <summary>
              Filtrar indicadores
              <small>
                {data.filters.from_date && data.filters.to_date
                  ? [data.filters.from_date, data.filters.to_date]
                      .map((date) => date.split("-").reverse().join("/"))
                      .join(" – ")
                  : "Todas las fechas"}
                {query && " · Filtros aplicados"}
              </small>
            </summary>
            <form
              className="stack"
              onSubmit={(event) => {
                event.preventDefault();
                const fields = new FormData(event.currentTarget);
                const params = new URLSearchParams();
                for (const [key, value] of fields.entries())
                  if (typeof value === "string" && value)
                    params.set(key, value);
                setQuery(params.toString());
              }}
            >
              <div className="thirds">
                <label>
                  Inmueble
                  <select
                    name="building_id"
                    value={chosenBuilding}
                    onChange={(e) => {
                      setBuilding(e.target.value);
                      setSector("");
                    }}
                  >
                    <option value="">Todos los edificios</option>
                    {data.options.buildings.map((b) => (
                      <option key={b.id} value={b.id}>
                        {b.name}
                        {b.archived ? " · archivado" : ""}
                      </option>
                    ))}
                  </select>
                </label>
                <label>
                  Sector
                  <select
                    name="sector_id"
                    value={draftSector}
                    onChange={(e) => setSector(e.target.value)}
                  >
                    <option value="">Todos los sectores</option>
                    {data.options.sectors
                      .filter(
                        (s) =>
                          !chosenBuilding || s.building_id === chosenBuilding,
                      )
                      .map((s) => (
                        <option key={s.id} value={s.id}>
                          {
                            data.options.buildings.find(
                              (b) => b.id === s.building_id,
                            )?.name
                          }{" "}
                          · {s.name}
                        </option>
                      ))}
                  </select>
                </label>
                <label>
                  Desde
                  <input
                    type="date"
                    name="from_date"
                    defaultValue={data.filters.from_date}
                    required
                  />
                </label>
                <label>
                  Hasta
                  <input
                    type="date"
                    name="to_date"
                    defaultValue={data.filters.to_date}
                    required
                  />
                </label>
                <label>
                  Clase visible
                  <select
                    name="classification"
                    defaultValue={data.filters.classification ?? ""}
                  >
                    <option value="">Todas</option>
                    <option value="crack">Fisura</option>
                    <option value="stain">Mancha</option>
                    <option value="surface_loss">
                      Pérdida de revestimiento
                    </option>
                    <option value="mold">Moho o algas</option>
                    <option value="paint">Pintura deteriorada</option>
                    <option value="glass">Vidrio o ventana dañada</option>
                    <option value="corrosion">Óxido o corrosión</option>
                    <option value="loose">Elemento suelto o roto</option>
                    <option value="vegetation">Vegetación</option>
                    <option value="other">Otra</option>
                  </select>
                </label>
                <label>
                  Prioridad
                  <select
                    name="priority"
                    defaultValue={data.filters.priority ?? ""}
                  >
                    <option value="">Todas</option>
                    {Object.entries(priorities).map(([key, label]) => (
                      <option key={key} value={key}>
                        {label}
                      </option>
                    ))}
                  </select>
                </label>
              </div>
              <label className="inline">
                <input
                  type="checkbox"
                  name="include_synthetic"
                  value="true"
                  defaultChecked={data.filters.include_synthetic}
                />{" "}
                Incluir evidencias sintéticas de ensayo
              </label>
              <button type="submit">Aplicar filtros</button>
            </form>
            <small>
              {data.timezone} · Corte{" "}
              {new Date(data.cutoff).toLocaleString("es-BO", {
                timeZone: data.timezone,
              })}
              {isFetching ? " · Actualizando…" : ""}
            </small>
          </details>
          {analytics.data ? (
            <PortfolioKpis data={analytics.data} />
          ) : (
            <AnalyticsState error={analytics.error} />
          )}
          <h2>Indicadores del período</h2>
          <MetricCards
            ids={["buildings", "reviewed", "open", "urgent"]}
            metrics={data.metrics}
            selected={selected}
            select={select}
          />
          <div className="dashboard-charts">
            <ReviewChart rows={data.metrics.reviewed.rows} />
            <PriorityChart rows={data.metrics.open.rows} />
          </div>
          <MetricCards
            ids={["coverage", "overdue", "recurrence"]}
            metrics={data.metrics}
            selected={selected}
            select={select}
          />
          {analytics.data && (
            <>
              <h2>Estado del trabajo</h2>
              <small>
                Situación actual del inmueble elegido o de toda la empresa. No
                aplica los filtros de fecha, clase ni prioridad.
              </small>
              <Operations data={analytics.data} />
              <h2>Evolución</h2>
              <Activity data={analytics.data} />
            </>
          )}
          <section className="panel stack" id="dashboard-indicator-detail">
            <h2>{titles[selected]}</h2>
            <Detail rows={data.metrics[selected].rows} company={company} />
          </section>
          <div className="columns" style={{ margin: "18px 0" }}>
            <section className="panel stack activity-scroll">
              <h2>Actividad del período</h2>
              <Detail rows={data.history} company={company} />
            </section>
            <section className="panel stack">
              <h2>Uso del plan · {data.plan_name}</h2>
              {data.consumption.map((item) => (
                <div className="dashboard-plan-item" key={item.label}>
                  <div>
                    <strong>{item.label}</strong>
                    <small>
                      {item.label.includes("GB") &&
                      item.used > 0 &&
                      item.used < 0.01
                        ? `${number.format(item.used * 1000)} MB / ${number.format(item.limit)} GB`
                        : `${number.format(item.used)} / ${number.format(item.limit)}`}
                    </small>
                  </div>
                  {item.limit > 0 && (
                    <progress
                      aria-label={`Uso de ${item.label}`}
                      value={item.used}
                      max={item.limit}
                    />
                  )}
                </div>
              ))}
              <small>
                Originales, adjuntos e informes registrados. Límites
                ilustrativos del plan simulado.
              </small>
              <Link href="/subscription">Ver suscripción</Link>
            </section>
          </div>
        </>
      )}
    </>
  );
}

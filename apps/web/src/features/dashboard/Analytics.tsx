import { useState } from "react";
import { Alert, Empty } from "../../design/Common";
import { useData } from "../../shared/client";
import {
  Bars,
  ChartCard,
  Columns,
  Donut,
  Kpi,
  Scatter,
  Stacked,
  number,
  percent,
} from "./charts";

type Forecast = {
  probabilities: { safe: number; swarmp: number; unsafe: number };
  level: "low" | "medium" | "high";
  used_history: boolean;
};
type Building = {
  id: string;
  name: string;
  year_built: number | null;
  materials: string[];
  visits: number;
  last_visit: string | null;
  open_cases: number;
  priority_cases: number;
  forecast: Forecast | null;
  next_review_on: string | null;
};
export type Analytics = {
  today: string;
  buildings: Building[];
  events: { kind: string; date: string }[];
  cases: { classification: string; priority: string; open: boolean }[];
  orders: { id: string; state: string; due_on: string; building: string }[];
  visit_states: string[];
  model: null | {
    test_rows: number;
    train_rows: number;
    test_cycle: number;
    methods: {
      name: string;
      with_history: number;
      without_history: number | null;
    }[];
    calibration: { predicted: number; observed: number; rows: number }[];
    importance: Record<string, number>;
  };
};

const STATUS = { good: "#0ca30c", warning: "#fab219", critical: "#d03b3b" };
const levels = [
  ["high", "Alto", STATUS.critical],
  ["medium", "Medio", STATUS.warning],
  ["low", "Bajo", STATUS.good],
] as const;
const results: [string, string][] = [
  ["Segura", STATUS.good],
  ["Requiere reparación", STATUS.warning],
  ["Insegura", STATUS.critical],
];
const classes: Record<string, string> = {
  crack: "Fisura",
  stain: "Mancha",
  surface_loss: "Pérdida de revestimiento",
  mold: "Moho o algas",
  paint: "Pintura deteriorada",
  glass: "Vidrio dañado",
  corrosion: "Corrosión",
  loose: "Elemento suelto",
  vegetation: "Vegetación",
  other: "Otra",
};
const priorities: [string, string][] = [
  ["urgent", "Urgente"],
  ["high", "Alta"],
  ["medium", "Media"],
  ["low", "Baja"],
];
const orderStates: [string, string][] = [
  ["assigned", "Asignada"],
  ["submitted", "Por verificar"],
  ["reopened", "Reabierta"],
  ["closed", "Cerrada"],
];
const visitStates: Record<string, string> = {
  reviewable: "Por revisar",
  approved: "Aprobada",
  partial: "Parcial",
};
const materials: Record<string, string> = {
  masonry: "Mampostería",
  natural_stone: "Piedra natural",
  terra_cotta: "Terracota",
  cast_stone: "Piedra artificial",
  concrete: "Hormigón",
  stucco: "Revoque",
  metal: "Metal",
  glass: "Vidrio",
  other: "Otro",
};
const methods: Record<string, string> = {
  model: "Modelo de COTA",
  logistic: "Regresión logística",
  majority: "Clase más común",
  same_as_before: "Igual que la vez anterior",
};
const variables: Record<string, string> = {
  previous_result: "Última revisión",
  building_age: "Antigüedad",
  floors: "Pisos",
  materials: "Materiales",
};

const day = (text: string) =>
  new Date(text.length === 10 ? text + "T00:00:00" : text);
const short = (date: Date) =>
  date.toLocaleDateString("es-BO", { day: "numeric", month: "short" });
const long = (text: string) =>
  day(text).toLocaleDateString("es-BO", {
    day: "numeric",
    month: "short",
    year: "numeric",
  });
const tally = <T,>(list: T[], match: (item: T) => boolean) =>
  list.filter(match).length;

/** Cuenta eventos por semana o por mes, terminando hoy. */
function series(data: Analytics, kind: string, unit: "week" | "month") {
  const end = day(data.today);
  end.setDate(end.getDate() + 1);
  return Array.from({ length: 12 }, (_, i) => {
    const back = 11 - i;
    let from: Date, to: Date;
    if (unit === "week") {
      to = new Date(end);
      to.setDate(to.getDate() - back * 7);
      from = new Date(to);
      from.setDate(from.getDate() - 7);
    } else {
      from = new Date(end.getFullYear(), day(data.today).getMonth() - back, 1);
      to = new Date(from.getFullYear(), from.getMonth() + 1, 1);
    }
    const value = tally(data.events, (e) => {
      const when = new Date(e.date);
      return e.kind === kind && when >= from && when < to;
    });
    const label =
      unit === "week"
        ? short(from)
        : from.toLocaleDateString("es-BO", { month: "short" });
    const text =
      unit === "week"
        ? `Semana del ${short(from)}`
        : from.toLocaleDateString("es-BO", { month: "long", year: "numeric" });
    return { label, text, value };
  });
}

export function useAnalytics(building = "") {
  return useData<Analytics>(
    "/analytics" + (building ? "?building_id=" + building : ""),
  );
}

export function Activity({ data }: { data: Analytics }) {
  const [unit, setUnit] = useState<"week" | "month">("week");
  return (
    <>
      <div className="chart-controls">
        <label>
          Agrupar actividad por
          <select
            value={unit}
            onChange={(e) => setUnit(e.target.value as "week" | "month")}
          >
            <option value="week">Semana (últimas 12)</option>
            <option value="month">Mes (últimos 12)</option>
          </select>
        </label>
      </div>
      <div className="chart-grid">
        {(
          [
            ["visit", "Inspecciones", "Según la fecha de captura."],
            ["finding", "Hallazgos confirmados", "Según la fecha de cierre."],
            ["order", "Órdenes creadas", "Según la fecha de asignación."],
            [
              "intervention",
              "Evidencias de trabajo",
              "Enviadas por mantenimiento.",
            ],
          ] as const
        ).map(([kind, title, note]) => {
          const items = series(data, kind, unit);
          return (
            <ChartCard
              key={kind}
              title={title}
              note={note}
              columns={["Período", "Cantidad"]}
              rows={
                items.some((i) => i.value)
                  ? items.map((i) => [i.text, i.value])
                  : []
              }
            >
              <Columns items={items} />
            </ChartCard>
          );
        })}
      </div>
    </>
  );
}

export function Operations({ data }: { data: Analytics }) {
  const open = data.cases.filter((c) => c.open);
  const byClass = Object.entries(classes)
    .map(([key, label]) => ({
      label,
      value: tally(open, (c) => c.classification === key),
    }))
    .filter((i) => i.value)
    .sort((a, b) => b.value - a.value);
  const byPriority = priorities.map(([key, label]) => ({
    label,
    value: tally(open, (c) => c.priority === key),
  }));
  const byState = orderStates.map(([key, label]) => ({
    label,
    value: tally(data.orders, (o) => o.state === key),
  }));
  const byVisit = Object.entries(visitStates).map(([key, label]) => ({
    label,
    value: tally(data.visit_states, (s) => s === key),
  }));
  const byBuilding = data.buildings
    .filter((b) => b.open_cases)
    .sort((a, b) => b.open_cases - a.open_cases)
    .map((b) => ({ label: b.name, value: b.open_cases }));
  const due = data.orders
    .filter((o) => o.state !== "closed")
    .map((o) => ({
      ...o,
      days: Math.round(
        (day(o.due_on).getTime() - day(data.today).getTime()) / 86400000,
      ),
    }))
    .sort((a, b) => a.days - b.days);
  const card = (
    title: string,
    note: string,
    items: { label: string; value: number }[],
    column: string,
  ) => (
    <ChartCard
      title={title}
      note={note}
      columns={[column, "Cantidad"]}
      rows={
        items.some((i) => i.value) ? items.map((i) => [i.label, i.value]) : []
      }
    >
      <Bars items={items} />
    </ChartCard>
  );
  return (
    <div className="chart-grid">
      {card(
        "Hallazgos abiertos por tipo",
        "Casos confirmados sin cerrar.",
        byClass,
        "Tipo",
      )}
      {card(
        "Hallazgos abiertos por prioridad",
        "Prioridad puesta por el inspector.",
        byPriority,
        "Prioridad",
      )}
      {card(
        "Órdenes por estado",
        "Todas las órdenes de trabajo.",
        byState,
        "Estado",
      )}
      {card(
        "Inspecciones por estado",
        "Avance de la revisión.",
        byVisit,
        "Estado",
      )}
      {card(
        "Hallazgos abiertos por inmueble",
        "Dónde se concentra el trabajo.",
        byBuilding,
        "Inmueble",
      )}
      <ChartCard
        title="Vencimiento de órdenes abiertas"
        note="Días que faltan para cada fecha límite."
        columns={["Inmueble", "Vence", "Días"]}
        rows={due.map((o) => [o.building, long(o.due_on), o.days])}
      >
        <Bars
          items={due.map((o, i) => ({
            label:
              o.building +
              (due.findIndex((x) => x.building === o.building) === i
                ? ""
                : ` (${i + 1})`),
            value: Math.abs(o.days),
            text: o.days < 0 ? `Vencida ${-o.days} d` : `${o.days} d`,
            color:
              o.days < 0
                ? STATUS.critical
                : o.days <= 3
                  ? STATUS.warning
                  : undefined,
          }))}
        />
      </ChartCard>
    </div>
  );
}

export function RiskPortfolio({ data }: { data: Analytics }) {
  const rated = data.buildings
    .filter((b) => b.forecast)
    .sort(
      (a, b) =>
        b.forecast!.probabilities.unsafe - a.forecast!.probabilities.unsafe,
    );
  const agenda = [...rated].sort((a, b) =>
    a.next_review_on!.localeCompare(b.next_review_on!),
  );
  const byMaterial = Object.entries(materials)
    .map(([key, label]) => {
      const list = rated.filter((b) => b.materials.includes(key));
      const value = list.length
        ? list.reduce((s, b) => s + b.forecast!.probabilities.unsafe, 0) /
          list.length
        : 0;
      return { label: `${label} (${list.length})`, value, count: list.length };
    })
    .filter((i) => i.count)
    .sort((a, b) => b.value - a.value);
  const color = (b: Building) =>
    levels.find(([key]) => key === b.forecast!.level)![2];
  return (
    <div className="chart-grid">
      <ChartCard
        wide
        title="Pronóstico por inmueble"
        note="Reparto de probabilidades de la próxima inspección, del más al menos expuesto. La cifra es la probabilidad de salir insegura."
        columns={["Inmueble", "Segura", "Requiere reparación", "Insegura"]}
        rows={rated.map((b) => [
          b.name,
          percent(b.forecast!.probabilities.safe),
          percent(b.forecast!.probabilities.swarmp),
          percent(b.forecast!.probabilities.unsafe),
        ])}
      >
        <Stacked
          series={results}
          rows={rated.map((b) => ({
            label: b.name,
            end: percent(b.forecast!.probabilities.unsafe),
            values: [
              b.forecast!.probabilities.safe,
              b.forecast!.probabilities.swarmp,
              b.forecast!.probabilities.unsafe,
            ],
          }))}
        />
      </ChartCard>
      <ChartCard
        title="Inmuebles por nivel de riesgo"
        note="Comparado con la frecuencia de los datos de entrenamiento."
        columns={["Nivel", "Inmuebles"]}
        rows={
          rated.length
            ? levels.map(([key, label]) => [
                label,
                tally(rated, (b) => b.forecast!.level === key),
              ])
            : []
        }
      >
        <Donut
          caption="inmuebles"
          items={levels.map(([key, label, tone]) => ({
            label: "Riesgo " + label.toLowerCase(),
            color: tone,
            value: tally(rated, (b) => b.forecast!.level === key),
          }))}
        />
      </ChartCard>
      <ChartCard
        title="Agenda de inspecciones sugeridas"
        note="Fecha sugerida a partir de la última visita: 3, 12 o 24 meses según el riesgo."
        columns={["Inmueble", "Última visita", "Sugerida"]}
        rows={agenda.map((b) => [
          b.name,
          b.last_visit ? long(b.last_visit) : "Sin visitas",
          long(b.next_review_on!),
        ])}
      >
        <ol className="bar-list agenda">
          {agenda.slice(0, 8).map((b) => (
            <li key={b.id}>
              <span>{long(b.next_review_on!)}</span>
              <span>{b.name}</span>
              <strong style={{ borderBottom: `4px solid ${color(b)}` }}>
                {levels.find(([key]) => key === b.forecast!.level)![1]}
              </strong>
            </li>
          ))}
        </ol>
      </ChartCard>
      <ChartCard
        title="Año de construcción y riesgo"
        note="Cada punto es un inmueble; el color indica su nivel."
        columns={["Inmueble", "Año", "Insegura"]}
        rows={rated
          .filter((b) => b.year_built)
          .map((b) => [
            b.name,
            b.year_built!,
            percent(b.forecast!.probabilities.unsafe),
          ])}
      >
        <Scatter
          xLabel="Año de construcción"
          yLabel="Probabilidad de salir insegura según el año"
          dots={rated
            .filter((b) => b.year_built)
            .map((b) => ({
              x: b.year_built!,
              y: b.forecast!.probabilities.unsafe,
              label: b.name,
              color: color(b),
            }))}
        />
      </ChartCard>
      <ChartCard
        title="Riesgo medio por material"
        note="Promedio de tus inmuebles que declaran cada material; entre paréntesis, cuántos son."
        columns={["Material", "Probabilidad media de insegura"]}
        rows={byMaterial.map((i) => [i.label, percent(i.value)])}
      >
        <Bars
          max={1}
          items={byMaterial.map((i) => ({ ...i, text: percent(i.value) }))}
        />
      </ChartCard>
    </div>
  );
}

export function ModelQuality({ data }: { data: Analytics }) {
  const model = data.model;
  if (!model) return <Empty>No hay métricas del modelo instaladas.</Empty>;
  const importance: Record<string, number> = {};
  for (const [key, value] of Object.entries(model.importance)) {
    const group = key.startsWith("material_") ? "materials" : key;
    importance[group] = (importance[group] ?? 0) + Math.max(0, value);
  }
  const total = Object.values(importance).reduce((a, b) => a + b, 0) || 1;
  const accuracy = (field: "with_history" | "without_history") =>
    model.methods
      .filter((m) => m[field] !== null)
      .map((m) => ({
        label: methods[m.name],
        value: m[field]!,
        text: `${number.format(m[field]! * 100)} %`,
        color: m.name === "model" ? undefined : "#9aabb0",
      }));
  return (
    <div className="chart-grid">
      {(
        [
          ["with_history", "Acierto con la última revisión"],
          ["without_history", "Acierto sin la última revisión"],
        ] as const
      ).map(([field, title]) => (
        <ChartCard
          key={field}
          title={title}
          note={`Exactitud medida en ${number.format(model.test_rows)} casos del ciclo ${model.test_cycle} de Nueva York.`}
          columns={["Método", "Exactitud"]}
          rows={accuracy(field).map((i) => [i.label, i.text])}
        >
          <Bars max={1} items={accuracy(field)} />
        </ChartCard>
      ))}
      <ChartCard
        title="Probabilidad dicha frente a lo ocurrido"
        note="Cinco grupos de casos. Cuanto más parecidas las dos barras, más fiable es el porcentaje."
        columns={["Grupo", "Predicho", "Observado"]}
        rows={model.calibration.map((c, i) => [
          i + 1,
          percent(c.predicted),
          percent(c.observed),
        ])}
      >
        <Bars
          max={1}
          items={model.calibration.flatMap((c, i) => [
            {
              label: `Grupo ${i + 1} · predicho`,
              value: c.predicted,
              text: percent(c.predicted),
              color: "#9aabb0",
            },
            {
              label: `Grupo ${i + 1} · ocurrido`,
              value: c.observed,
              text: percent(c.observed),
            },
          ])}
        />
      </ChartCard>
      <ChartCard
        title="Qué datos usa más el modelo"
        note="Peso relativo de cada entrada en la prueba."
        columns={["Dato", "Peso"]}
        rows={Object.entries(importance).map(([k, v]) => [
          variables[k] ?? k,
          percent(v / total),
        ])}
      >
        <Bars
          max={1}
          items={Object.entries(importance)
            .sort((a, b) => b[1] - a[1])
            .map(([k, v]) => ({
              label: variables[k] ?? k,
              value: v / total,
              text: percent(v / total),
            }))}
        />
      </ChartCard>
    </div>
  );
}

export function PortfolioKpis({ data }: { data: Analytics }) {
  const rated = data.buildings.filter((b) => b.forecast);
  const high = tally(rated, (b) => b.forecast!.level === "high");
  const mean = rated.length
    ? rated.reduce((s, b) => s + b.forecast!.probabilities.unsafe, 0) /
      rated.length
    : null;
  const open = data.cases.filter((c) => c.open);
  const active = data.orders.filter((o) => o.state !== "closed");
  const overdue = tally(active, (o) => o.due_on < data.today);
  const closed = data.orders.length - active.length;
  const next = rated.map((b) => b.next_review_on!).sort()[0];
  return (
    <div className="kpi-grid">
      <Kpi
        label="Inmuebles con pronóstico"
        value={`${rated.length} / ${data.buildings.length}`}
        note="Con datos de fachada"
      />
      <Kpi
        label="En riesgo alto"
        value={high}
        note="Revisar en 3 meses"
        tone={high ? "critical" : "good"}
      />
      <Kpi
        label="Probabilidad media de insegura"
        value={mean === null ? "Sin dato" : percent(mean)}
        note="Promedio de la cartera"
      />
      <Kpi
        label="Hallazgos abiertos"
        value={open.length}
        note={`${tally(open, (c) => c.priority === "high" || c.priority === "urgent")} de prioridad alta o urgente`}
      />
      <Kpi
        label="Órdenes vencidas"
        value={overdue}
        note={`De ${active.length} órdenes abiertas`}
        tone={overdue ? "critical" : "good"}
      />
      <Kpi
        label="Órdenes cerradas"
        value={
          data.orders.length ? percent(closed / data.orders.length) : "Sin dato"
        }
        note={`${closed} de ${data.orders.length}`}
      />
      <Kpi
        label="Próxima inspección sugerida"
        value={next ? short(day(next)) : "Sin dato"}
        note={next ? String(day(next).getFullYear()) : "Faltan datos"}
      />
    </div>
  );
}

export function AnalyticsState({ error }: { error: unknown }) {
  return error ? <Alert error={error} /> : <Empty>Preparando gráficos…</Empty>;
}

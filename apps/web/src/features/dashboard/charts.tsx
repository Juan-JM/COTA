/** Gráficos propios en HTML y SVG, sin dependencias. Cada uno ofrece su tabla. */
import { useState, type ReactNode } from "react";
import "./charts.css";

export const number = new Intl.NumberFormat("es-BO", {
  maximumFractionDigits: 1,
});
export const percent = (value: number) => `${Math.round(value * 100)} %`;

export function Kpi({
  label,
  value,
  note,
  tone,
}: {
  label: string;
  value: ReactNode;
  note: string;
  tone?: "good" | "warning" | "critical";
}) {
  return (
    <div className={`kpi-tile${tone ? " kpi-" + tone : ""}`}>
      <small>{label}</small>
      <strong>{value}</strong>
      <span>{note}</span>
    </div>
  );
}

export function ChartCard({
  title,
  note,
  columns,
  rows,
  wide,
  children,
}: {
  title: string;
  note: string;
  columns: string[];
  rows: (string | number)[][];
  wide?: boolean;
  children: ReactNode;
}) {
  return (
    <section className={`panel chart-card${wide ? " chart-wide" : ""}`}>
      <h2>{title}</h2>
      <p>{note}</p>
      {rows.length ? (
        children
      ) : (
        <p className="chart-empty">Todavía no hay datos para este gráfico.</p>
      )}
      {!!rows.length && (
        <details className="chart-table">
          <summary>Ver tabla</summary>
          <table>
            <thead>
              <tr>
                {columns.map((c) => (
                  <th key={c}>{c}</th>
                ))}
              </tr>
            </thead>
            <tbody>
              {rows.map((row, i) => (
                <tr key={i}>
                  {row.map((cell, j) => (
                    <td key={j}>{cell}</td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </details>
      )}
    </section>
  );
}

export type Item = {
  label: string;
  value: number;
  text?: string;
  color?: string;
};

export function Bars({ items, max }: { items: Item[]; max?: number }) {
  const top = max ?? Math.max(1, ...items.map((i) => i.value));
  return (
    <ul className="bar-list">
      {items.map((item) => (
        <li
          key={item.label}
          title={`${item.label}: ${item.text ?? number.format(item.value)}`}
        >
          <span>{item.label}</span>
          <div className="bar-track" aria-hidden="true">
            <div
              style={{
                width: `${(item.value / top) * 100}%`,
                background: item.color,
              }}
            />
          </div>
          <strong>{item.text ?? number.format(item.value)}</strong>
        </li>
      ))}
    </ul>
  );
}

export function Legend({ items }: { items: [string, string][] }) {
  return (
    <ul className="chart-legend">
      {items.map(([label, color]) => (
        <li key={label}>
          <span style={{ background: color }} aria-hidden="true" />
          {label}
        </li>
      ))}
    </ul>
  );
}

/** Barras de 100 %: el reparto de cada fila entre varias clases. */
export function Stacked({
  rows,
  series,
}: {
  rows: { label: string; values: number[]; end: string }[];
  series: [string, string][];
}) {
  return (
    <>
      <Legend items={series} />
      <ul className="bar-list">
        {rows.map((row) => (
          <li key={row.label}>
            <span>{row.label}</span>
            <div className="stack-track">
              {row.values.map((value, i) => (
                <div
                  key={series[i][0]}
                  style={{ flexGrow: value, background: series[i][1] }}
                  title={`${row.label} · ${series[i][0]}: ${percent(value)}`}
                />
              ))}
            </div>
            <strong>{row.end}</strong>
          </li>
        ))}
      </ul>
    </>
  );
}

export function Donut({ items, caption }: { items: Item[]; caption: string }) {
  const total = items.reduce((sum, i) => sum + i.value, 0);
  let start = 0;
  const radius = 54,
    length = 2 * Math.PI * radius;
  return (
    <div className="donut">
      <svg viewBox="0 0 140 140" role="img" aria-label={caption}>
        {items.map((item) => {
          const size = total ? (item.value / total) * length : 0;
          const offset = start;
          start += size;
          return size ? (
            <circle
              key={item.label}
              cx="70"
              cy="70"
              r={radius}
              fill="none"
              stroke={item.color}
              strokeWidth="18"
              strokeDasharray={`${Math.max(0, size - 2)} ${length}`}
              strokeDashoffset={-offset}
              transform="rotate(-90 70 70)"
            >
              <title>
                {item.label}: {item.value}
              </title>
            </circle>
          ) : null;
        })}
        <text x="70" y="70" textAnchor="middle" className="donut-total">
          {total}
        </text>
        <text x="70" y="88" textAnchor="middle" className="donut-caption">
          {caption}
        </text>
      </svg>
      <ul className="chart-legend column">
        {items.map((item) => (
          <li key={item.label}>
            <span style={{ background: item.color }} aria-hidden="true" />
            {item.label}: <strong>{item.value}</strong>
          </li>
        ))}
      </ul>
    </div>
  );
}

/** Columnas en el tiempo, con lectura al pasar el cursor. */
export function Columns({ items }: { items: Item[] }) {
  const [active, setActive] = useState<number | null>(null);
  const top = Math.max(1, ...items.map((i) => i.value));
  const current = active === null ? null : items[active];
  return (
    <div className="column-chart">
      <p className="chart-readout">
        {current
          ? `${current.text ?? current.label}: ${current.value}`
          : `Máximo del período: ${top}`}
      </p>
      <div className="column-plot" onMouseLeave={() => setActive(null)}>
        {items.map((item, i) => (
          <button
            type="button"
            key={i}
            className={active === i ? "active" : ""}
            aria-label={`${item.text ?? item.label}: ${item.value}`}
            onMouseEnter={() => setActive(i)}
            onFocus={() => setActive(i)}
          >
            <i style={{ height: `${(item.value / top) * 100}%` }} />
          </button>
        ))}
      </div>
      <div className="column-axis" aria-hidden="true">
        {items.map((item, i) => (
          <span key={i}>{i % 2 === 0 ? item.label : ""}</span>
        ))}
      </div>
    </div>
  );
}

export type Dot = {
  x: number;
  y: number;
  label: string;
  color: string;
};

export function Scatter({
  dots,
  xLabel,
  yLabel,
}: {
  dots: Dot[];
  xLabel: string;
  yLabel: string;
}) {
  const [active, setActive] = useState<Dot | null>(null);
  const xs = dots.map((d) => d.x);
  const min = Math.floor((Math.min(...xs) - 5) / 10) * 10;
  const max = Math.ceil((Math.max(...xs) + 5) / 10) * 10;
  const x = (v: number) => 44 + ((v - min) / (max - min || 1)) * 500;
  const y = (v: number) => 200 - v * 180;
  return (
    <div className="scatter">
      <p className="chart-readout">
        {active
          ? `${active.label}: ${active.x}, ${percent(active.y)}`
          : "Pasa el cursor por un punto para ver el edificio."}
      </p>
      <svg viewBox="0 0 560 240" role="img" aria-label={yLabel}>
        {[0, 0.25, 0.5, 0.75, 1].map((v) => (
          <g key={v}>
            <line x1="44" x2="544" y1={y(v)} y2={y(v)} />
            <text x="38" y={y(v) + 4} textAnchor="end">
              {percent(v)}
            </text>
          </g>
        ))}
        {[min, Math.round((min + max) / 2), max].map((v) => (
          <text key={v} x={x(v)} y="220" textAnchor="middle">
            {v}
          </text>
        ))}
        <text x="294" y="237" textAnchor="middle">
          {xLabel}
        </text>
        {dots.map((dot) => (
          <circle
            key={dot.label}
            cx={x(dot.x)}
            cy={y(dot.y)}
            r="6"
            fill={dot.color}
            tabIndex={0}
            onMouseEnter={() => setActive(dot)}
            onFocus={() => setActive(dot)}
          >
            <title>
              {dot.label}: {dot.x}, {percent(dot.y)}
            </title>
          </circle>
        ))}
      </svg>
    </div>
  );
}

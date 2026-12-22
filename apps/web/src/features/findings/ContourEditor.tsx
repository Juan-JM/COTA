import { useState } from "react";
import { base, organization } from "../../shared/client";
import type { Evidence } from "./Consolidation";

export type Point = [number, number];

export function ContourEditor({
  evidence,
  correction,
  change,
}: {
  evidence: Evidence;
  correction?: Point[];
  change: (points?: Point[]) => void;
}) {
  const [width, height] = evidence.image_size;
  const [x, y, w, h] = evidence.box;
  const proposal: Point[] = [
    [x, y],
    [x + w, y],
    [x + w, y + h],
    [x, y + h],
  ];
  const points = correction ?? proposal;
  const [loaded, setLoaded] = useState(false);
  const [failed, setFailed] = useState(false);
  const [coordinate, setCoordinate] = useState<Point>([x, y]);
  const url = `${base}/media/${evidence.media_id}/stream?organization=${encodeURIComponent(organization())}`;
  const image = evidence.media_mime.startsWith("image/");
  const stroke = Math.max(1, width / 400);
  const polygon = (values: Point[]) => values.map((p) => p.join(",")).join(" ");

  function add(point: Point) {
    if (
      points.length < 128 &&
      !points.some(([px, py]) => px === point[0] && py === point[1])
    )
      change([...points, point]);
  }

  return (
    <section className="panel stack" aria-label="Editor de contorno">
      <strong>
        {evidence.media_name} · {width} × {height} px
      </strong>
      <p>
        Redibuja sobre el original o añade vértices con sus coordenadas en
        píxeles.
      </p>
      <div
        style={{
          position: "relative",
          aspectRatio: `${width}/${height}`,
          overflow: "hidden",
          background: "var(--dark)",
        }}
      >
        {image ? (
          <img
            alt="Evidencia original para corregir"
            src={url}
            style={{ width: "100%", height: "100%" }}
            onLoad={() => setLoaded(true)}
            onError={() => setFailed(true)}
          />
        ) : (
          <video
            src={url}
            preload="auto"
            muted
            playsInline
            style={{ width: "100%", height: "100%" }}
            onLoadedMetadata={(event) => {
              event.currentTarget.currentTime = evidence.seconds + 0.0001;
            }}
            onSeeked={() => setLoaded(true)}
            onLoadedData={(event) => {
              if (
                Math.abs(event.currentTarget.currentTime - evidence.seconds) <
                0.001
              )
                setLoaded(true);
            }}
            onError={() => setFailed(true)}
          />
        )}
        {loaded && !failed && (
          <svg
            viewBox={`0 0 ${width} ${height}`}
            aria-label="Contorno en el original"
            style={{
              position: "absolute",
              inset: 0,
              width: "100%",
              height: "100%",
              cursor: "crosshair",
            }}
            onClick={(event) => {
              const bounds = event.currentTarget.getBoundingClientRect();
              add([
                Math.round(
                  ((event.clientX - bounds.left) * width) / bounds.width,
                ),
                Math.round(
                  ((event.clientY - bounds.top) * height) / bounds.height,
                ),
              ]);
            }}
          >
            <polygon
              points={polygon(proposal)}
              fill="none"
              stroke="#ffcb77"
              strokeWidth={stroke}
              strokeDasharray={`${stroke * 3} ${stroke * 2}`}
            />
            {points.length >= 3 ? (
              <polygon
                points={polygon(points)}
                fill="rgba(49,173,142,0.20)"
                stroke="#5fe0bb"
                strokeWidth={stroke}
              />
            ) : (
              <polyline
                points={polygon(points)}
                fill="none"
                stroke="#5fe0bb"
                strokeWidth={stroke}
              />
            )}
            {points.map(([px, py]) => (
              <circle
                key={`${px},${py}`}
                cx={px}
                cy={py}
                r={stroke * 2}
                fill="#5fe0bb"
              />
            ))}
          </svg>
        )}
      </div>
      {failed ? (
        <p role="alert">No se pudo abrir este original.</p>
      ) : !loaded ? (
        <p>Abriendo instante original…</p>
      ) : (
        <>
          <small>
            Propuesta en amarillo · contorno de revisión en verde ·{" "}
            {points.length} vértices
          </small>
          <div className="tabs">
            <button
              type="button"
              className="secondary"
              onClick={() => change([])}
            >
              Redibujar contorno
            </button>
            <button
              type="button"
              className="secondary"
              disabled={!points.length}
              onClick={() => change(points.slice(0, -1))}
            >
              Deshacer punto
            </button>
            <button
              type="button"
              className="secondary"
              onClick={() => change(undefined)}
            >
              Restaurar propuesta
            </button>
          </div>
          <div className="tabs">
            <label>
              X del vértice
              <input
                type="number"
                min={0}
                max={width}
                value={coordinate[0]}
                onChange={(e) =>
                  setCoordinate([Number(e.target.value), coordinate[1]])
                }
              />
            </label>
            <label>
              Y del vértice
              <input
                type="number"
                min={0}
                max={height}
                value={coordinate[1]}
                onChange={(e) =>
                  setCoordinate([coordinate[0], Number(e.target.value)])
                }
              />
            </label>
            <button
              type="button"
              className="secondary"
              disabled={
                coordinate[0] < 0 ||
                coordinate[0] > width ||
                coordinate[1] < 0 ||
                coordinate[1] > height ||
                !coordinate.every(Number.isInteger)
              }
              onClick={() => add(coordinate)}
            >
              Añadir vértice
            </button>
          </div>
        </>
      )}
    </section>
  );
}

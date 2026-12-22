import { useEffect, useRef, useState, type PointerEvent } from "react";
import "./map.css";

const TILE = 256;
const WIDTH = 480;
const HEIGHT = 260;
// Santa Cruz de la Sierra: punto de partida cuando no hay ubicación.
const START = { lat: -17.7833, lon: -63.1821 };

type Point = { lat: number; lon: number };
type Found = { lat: string; lon: string; display_name: string };

// Proyección Web Mercator en píxeles del mapa del nivel de zoom.
function project({ lat, lon }: Point, zoom: number) {
  const size = TILE * 2 ** zoom;
  const sin = Math.sin((lat * Math.PI) / 180);
  return [
    ((lon + 180) / 360) * size,
    (0.5 - Math.log((1 + sin) / (1 - sin)) / (4 * Math.PI)) * size,
  ];
}
function unproject(x: number, y: number, zoom: number): Point {
  const size = TILE * 2 ** zoom;
  return {
    lon: (x / size) * 360 - 180,
    lat:
      (Math.atan(Math.sinh(Math.PI * (1 - (2 * y) / size))) * 180) / Math.PI,
  };
}
const text = (p: Point) => `${p.lat.toFixed(6)}, ${p.lon.toFixed(6)}`;

/** Busca una dirección y deja mover el marcador sobre OpenStreetMap. */
export function MapPicker({
  value,
  change,
}: {
  value: string;
  change: (value: string) => void;
}) {
  const parts = value.split(",").map(Number);
  const marker =
    parts.length === 2 && parts.every(Number.isFinite)
      ? { lat: parts[0], lon: parts[1] }
      : undefined;
  const [center, move] = useState<Point>(marker ?? START);
  const [zoom, setZoom] = useState(marker ? 17 : 13);
  const [query, ask] = useState("");
  const [results, show] = useState<Found[]>([]);
  const [status, tell] = useState("");
  const drag = useRef<{ x: number; y: number; from: number[] }>(undefined);
  const moved = useRef(false);
  const [cx, cy] = project(center, zoom);
  const left = cx - WIDTH / 2,
    top = cy - HEIGHT / 2;
  const tiles = [];
  for (let x = Math.floor(left / TILE); x * TILE < left + WIDTH; x++)
    for (let y = Math.floor(top / TILE); y * TILE < top + HEIGHT; y++)
      if (x >= 0 && y >= 0 && x < 2 ** zoom && y < 2 ** zoom)
        tiles.push({ x, y });
  const pin = marker && project(marker, zoom);
  // Si las coordenadas cambian fuera del mapa visible, se centra en ellas.
  useEffect(() => {
    if (!marker || !pin) return;
    if (
      Math.abs(pin[0] - cx) > WIDTH / 2 ||
      Math.abs(pin[1] - cy) > HEIGHT / 2
    ) {
      move(marker);
      setZoom(17);
    }
  }, [value]);
  function place(p: Point) {
    change(text(p));
  }
  function go(p: Point) {
    move(p);
    setZoom(17);
    place(p);
    show([]);
  }
  async function search() {
    if (query.trim().length < 3) return tell("Escribe al menos 3 letras.");
    tell("Buscando…");
    try {
      const answer = await fetch(
        "https://nominatim.openstreetmap.org/search?format=json&limit=5&accept-language=es&q=" +
          encodeURIComponent(query.trim()),
      );
      if (!answer.ok) throw new Error();
      const found: Found[] = await answer.json();
      show(found);
      tell(found.length ? "" : "No se encontró esa dirección.");
    } catch {
      tell("No se pudo buscar. Revisa la conexión a internet.");
    }
  }
  function down(e: PointerEvent<HTMLDivElement>) {
    drag.current = { x: e.clientX, y: e.clientY, from: [cx, cy] };
    moved.current = false;
    e.currentTarget.setPointerCapture(e.pointerId);
  }
  function over(e: PointerEvent<HTMLDivElement>) {
    const d = drag.current;
    if (!d) return;
    const dx = e.clientX - d.x,
      dy = e.clientY - d.y;
    if (Math.hypot(dx, dy) > 4) moved.current = true;
    if (moved.current) move(unproject(d.from[0] - dx, d.from[1] - dy, zoom));
  }
  function up(e: PointerEvent<HTMLDivElement>) {
    if (drag.current && !moved.current) {
      const box = e.currentTarget.getBoundingClientRect();
      // El mapa puede mostrarse más angosto que su tamaño de dibujo.
      const x = left + (e.clientX - box.left) + (WIDTH - box.width) / 2;
      const y = top + (e.clientY - box.top);
      place(unproject(x, y, zoom));
    }
    drag.current = undefined;
  }
  return (
    <div className="map-picker">
      <div className="map-search">
        <input
          aria-label="Buscar dirección en el mapa"
          placeholder="Calle, barrio o lugar, ciudad"
          value={query}
          onChange={(e) => ask(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Enter") {
              e.preventDefault();
              search();
            }
          }}
        />
        <button type="button" className="secondary" onClick={search}>
          Buscar
        </button>
      </div>
      {results.length > 0 && (
        <ul className="map-results">
          {results.map((r) => (
            <li key={r.lat + r.lon}>
              <button
                type="button"
                className="secondary"
                onClick={() => go({ lat: Number(r.lat), lon: Number(r.lon) })}
              >
                {r.display_name}
              </button>
            </li>
          ))}
        </ul>
      )}
      {status && <small role="status">{status}</small>}
      <div
        className="map-canvas"
        style={{ height: HEIGHT }}
        onPointerDown={down}
        onPointerMove={over}
        onPointerUp={up}
      >
        <div className="map-sheet" style={{ width: WIDTH, height: HEIGHT }}>
          {tiles.map(({ x, y }) => (
            <img
              key={`${zoom}/${x}/${y}`}
              alt=""
              draggable={false}
              src={`https://tile.openstreetmap.org/${zoom}/${x}/${y}.png`}
              style={{ left: x * TILE - left, top: y * TILE - top }}
            />
          ))}
          {pin && (
            <span
              className="map-pin"
              style={{ left: pin[0] - left, top: pin[1] - top }}
            />
          )}
        </div>
        <div className="map-zoom" onPointerDown={(e) => e.stopPropagation()}>
          <button
            type="button"
            aria-label="Acercar mapa"
            onClick={() => setZoom(Math.min(19, zoom + 1))}
          >
            +
          </button>
          <button
            type="button"
            aria-label="Alejar mapa"
            onClick={() => setZoom(Math.max(3, zoom - 1))}
          >
            −
          </button>
        </div>
      </div>
      <small>
        Haz clic en el mapa para poner el marcador. Mapa © colaboradores de
        OpenStreetMap; la búsqueda envía el texto escrito a ese servicio.
      </small>
    </div>
  );
}

import { MapPicker } from "./MapPicker";
import { Modal, Editor } from "../../design/Modal";
import { Link, go } from "../../shared/navigation";
import { useState, useRef, useEffect } from "react";
import { Building2, ChevronRight, Plus, Search } from "lucide-react";
import { Action, Alert, Empty, Heading } from "../../design/Common";
import {
  api,
  base,
  canEdit,
  inspect,
  dateTime,
  organization,
  useData,
  type Building,
  type Company,
  type Sector,
  type Visit,
  type Media,
} from "../../shared/client";
import { capturas } from "../../shared/time";
import { FacadeData } from "../dashboard/RiskForecast";

function Preview({ visit }: { visit: Visit }) {
  const ref = useRef<HTMLSpanElement>(null);
  const [visible, show] = useState(false);
  useEffect(() => {
    if (!ref.current) return;
    const observer = new IntersectionObserver(([entry]) => {
      if (entry.isIntersecting) {
        show(true);
        observer.disconnect();
      }
    });
    observer.observe(ref.current);
    return () => observer.disconnect();
  }, []);
  const { data } = useData<{ media: Media[] }>("/visits/" + visit.id, visible);
  const photo = data?.media.find((item) => item.mime.startsWith("image/"));
  const video = data?.media.find((item) => item.mime.startsWith("video/"));
  const [failed, hide] = useState(false);
  if (!visible) return <span ref={ref} className="facade" aria-hidden="true" />;
  if (photo && !failed)
    return (
      <img
        className="facade"
        alt=""
        loading="lazy"
        decoding="async"
        onError={() => hide(true)}
        src={
          base +
          "/media/" +
          photo.id +
          "/stream?organization=" +
          encodeURIComponent(organization())
        }
      />
    );
  if (!video || failed) return <Building2 />;
  return (
    <video
      className="facade"
      aria-hidden="true"
      muted
      playsInline
      preload="metadata"
      tabIndex={-1}
      onError={() => hide(true)}
      src={
        base +
        "/media/" +
        video.id +
        "/stream?organization=" +
        organization() +
        "#t=0.01"
      }
    />
  );
}
function summary(visits: Visit[], building: string) {
  const own = visits.filter((v) => v.building_id === building);
  if (!own.length) return "Sin inspecciones";
  const last = own.reduce((a, b) =>
    Date.parse(b.captured_at) > Date.parse(a.captured_at) ? b : a,
  );
  return `${own.length} ${own.length === 1 ? "inspección" : "inspecciones"} · última ${dateTime(last.captured_at)}`;
}
// Acepta "-17.77, -63.19" o un enlace largo de Google Maps.
export function coordinates(text = "") {
  const found =
    text.match(/!3d(-?\d+\.\d+)!4d(-?\d+\.\d+)/) ||
    text.match(/@(-?\d+\.\d+),(-?\d+\.\d+)/) ||
    text.match(/(-?\d+\.\d+)\s*,\s*(-?\d+\.\d+)/);
  return found ? `${found[1]},${found[2]}` : "";
}
function MapView({ building }: { building: Building }) {
  const place = coordinates(building.location) || building.address;
  if (!place)
    return (
      <p>
        <small>
          Sin ubicación. Usa «Editar datos» para añadir la dirección o las
          coordenadas.
        </small>
      </p>
    );
  const q = encodeURIComponent(place);
  return (
    <div className="building-map">
      <iframe
        title={"Ubicación de " + building.name}
        loading="lazy"
        referrerPolicy="no-referrer"
        src={"https://maps.google.com/maps?z=17&output=embed&q=" + q}
      />
      <a
        href={"https://www.google.com/maps/search/?api=1&query=" + q}
        target="_blank"
        rel="noreferrer"
      >
        Abrir en Google Maps
      </a>
    </div>
  );
}
function LocationField({ value }: { value?: string }) {
  const [text, set] = useState(value || "");
  const [message, tell] = useState("");
  const [picking, pickOnMap] = useState(false);
  return (
    <>
    <label>
      Ubicación en el mapa <small>(opcional)</small>
      <input
        name="location"
        maxLength={300}
        value={text}
        onChange={(e) => set(e.target.value)}
        placeholder="Coordenadas o enlace de Google Maps"
      />
      <button
        type="button"
        className="secondary"
        onClick={() => {
          tell("Buscando tu posición…");
          navigator.geolocation.getCurrentPosition(
            ({ coords }) => {
              set(
                `${coords.latitude.toFixed(6)}, ${coords.longitude.toFixed(6)}`,
              );
              tell("Posición actual añadida.");
            },
            () => tell("No se pudo obtener la posición."),
          );
        }}
      >
        Usar mi ubicación actual
      </button>
      <button
        type="button"
        className="secondary"
        aria-expanded={picking}
        onClick={() => pickOnMap(!picking)}
      >
        {picking ? "Cerrar mapa" : "Buscar en el mapa"}
      </button>
      {message && <small role="status">{message}</small>}
      {text && !coordinates(text) && (
        <small>
          No se reconocen coordenadas; el mapa usará la dirección.
        </small>
      )}
    </label>
    {picking && (
      <MapPicker value={coordinates(text)} change={set} />
    )}
    </>
  );
}
function BuildingFields({ item }: { item?: Building }) {
  return (
    <>
      <label>
        Nombre del inmueble
        <input name="name" required maxLength={120} defaultValue={item?.name} />
      </label>
      <label>
        Dirección <small>(opcional)</small>
        <input name="address" maxLength={200} defaultValue={item?.address} />
      </label>
      <LocationField value={item?.location} />
      <details className="advanced">
        <summary>Detalles adicionales</summary>
        <label>
          Tipo de inmueble
          <input
            name="kind"
            maxLength={64}
            defaultValue={item?.kind || "Inmueble"}
          />
        </label>
        <label>
          Código interno <small>(se asigna automáticamente)</small>
          <input name="code" maxLength={40} defaultValue={item?.code} />
        </label>
      </details>
    </>
  );
}
function assetFields(d: Record<string, string>, kind: string) {
  return {
    ...d,
    name: d.name.trim(),
    kind: d.kind.trim() || kind,
    code: d.code.trim() || d.name.trim().slice(0, 40),
  };
}
export function Portfolio({ company }: { company: Company }) {
  const [q, search] = useState(""),
    [archived, toggle] = useState(false),
    [creating, setCreating] = useState(false);
  const { data, error, isPending } = useData<Building[]>(
    "/buildings?archived=" + archived + "&q=" + encodeURIComponent(q),
  );
  const visits = useData<Visit[]>(
    "/visits",
    inspect(company.roles) && !archived,
  );
  return (
    <>
      {canEdit(company.roles) && creating && (
        <Modal title={"Registrar inmueble"} onClose={() => setCreating(false)}>
          <Action
            label="Guardar inmueble"
            submit={async ({ default_facade, ...d }) => {
              const row = await api<Building>("/buildings", {
                ...assetFields(d, "Inmueble"),
                default_facade: default_facade === "on",
              });
              setCreating(false);
              go("/buildings/" + row.id);
            }}
          >
            <BuildingFields />
            <label className="inline">
              <input type="checkbox" name="default_facade" defaultChecked />
              Preparar la fachada exterior para la primera inspección
            </label>
          </Action>
        </Modal>
      )}
      <Heading
        title="Inmuebles"
        subtitle="Consulta los inmuebles de tu empresa y sus inspecciones."
      >
        <div className="between">
          {canEdit(company.roles) && (
            <button type="button" onClick={() => setCreating(true)}>
              <Plus size={16} /> Registrar inmueble
            </button>
          )}
        </div>
      </Heading>
      <div>
        <section className="panel">
          <div className="tools">
            <label className="search">
              <Search size={17} />
              <input
                type="search"
                aria-label="Buscar inmueble"
                placeholder="Buscar por nombre, código o tipo"
                value={q}
                onChange={(e) => search(e.target.value)}
              />
            </label>
            <label className="inline">
              <input
                type="checkbox"
                checked={archived}
                onChange={(e) => toggle(e.target.checked)}
              />
              Archivados
            </label>
          </div>
          <Alert error={error} />
          {isPending && <p>Cargando inmuebles…</p>}
          {data?.map((b) => {
            const visit =
              !archived &&
              inspect(company.roles) &&
              visits.data
                ?.filter(
                  (v) =>
                    v.building_id === b.id &&
                    ["reviewable", "approved", "partial"].includes(v.state),
                )
                .sort(
                  (a, b) =>
                    Number(b.state === "reviewable") -
                      Number(a.state === "reviewable") ||
                    Date.parse(b.captured_at) - Date.parse(a.captured_at),
                )[0];
            return (
              <div className="building inventoryItem" key={b.id}>
                {visit ? (
                  <Preview key={visit.id} visit={visit} />
                ) : (
                  <Building2 />
                )}
                <div>
                  <Link className="buildingName" href={"/buildings/" + b.id}>
                    {b.name} <ChevronRight size={16} />
                  </Link>
                  <p>{b.address || b.kind}</p>
                  {inspect(company.roles) && !archived && visits.data && (
                    <small>{summary(visits.data, b.id)}</small>
                  )}
                </div>
              </div>
            );
          })}
          {data?.length === 0 && (
            <Empty>
              <Building2 size={36} />
              <h2>
                {q || archived ? "Sin coincidencias" : "Aún no hay inmuebles"}
              </h2>
              {!q && !archived && (
                <p>
                  Registra el primer inmueble para definir los sectores que vas
                  a inspeccionar.
                </p>
              )}
            </Empty>
          )}
        </section>
      </div>
    </>
  );
}
export type Detail = Building & {
  sectors: Sector[];
  elements: { id: string; name: string; material: string; sector_id: string }[];
};
function SectorFields({ item, detail }: { item?: Sector; detail: Detail }) {
  return (
    <>
      <label>
        Nombre del sector
        <input
          name="name"
          required
          maxLength={120}
          list="sector-presets"
          placeholder="Ej. Fachada lateral izquierda"
          defaultValue={item?.name}
        />
        <datalist id="sector-presets">
          {[
            "Fachada frontal",
            "Fachada lateral izquierda",
            "Fachada lateral derecha",
            "Fachada posterior",
            "Escalera exterior",
            "Azotea",
          ]
            .filter((n) => !detail.sectors.some((x) => x.name === n))
            .map((n) => (
              <option key={n} value={n} />
            ))}
        </datalist>
      </label>
      <details className="advanced">
        <summary>Detalles adicionales</summary>
        <label>
          Código interno
          <input name="code" maxLength={40} defaultValue={item?.code} />
        </label>
        <label>
          Tipo
          <input
            name="kind"
            maxLength={64}
            defaultValue={item?.kind || "Fachada"}
          />
        </label>
        <label>
          Sector superior
          <select name="parent_id" defaultValue={item?.parent_id || ""}>
            <option value="">Edificio completo</option>
            {detail.sectors
              .filter((x) => !x.archived && x.id !== item?.id)
              .map((x) => (
                <option key={x.id} value={x.id}>
                  {x.name}
                </option>
              ))}
          </select>
        </label>
      </details>
    </>
  );
}
const visitStates: Record<string, string> = {
  draft: "Borrador",
  ready: "Lista para analizar",
  processing: "Procesando",
  reviewable: "Para revisión",
  approved: "Aprobada",
  partial: "Cerrada parcial",
};
function SectorCard({
  sector,
  detail,
  visits,
  edit,
}: {
  sector: Sector;
  detail: Detail;
  visits: Visit[];
  edit: boolean;
}) {
  const own = visits
    .filter((v) => v.sector_ids?.includes(sector.id))
    .sort((a, b) => Date.parse(b.captured_at) - Date.parse(a.captured_at));
  return (
    <section className="sector-card">
      <header className="between">
        <h3>
          {sector.name}
          {sector.archived && <small> · Archivado</small>}
        </h3>
        <small>
          {own.length} {own.length === 1 ? "inspección" : "inspecciones"}
        </small>
      </header>
      {own.map((v) => (
        <Link className="building" key={v.id} href={"/inspections/" + v.id}>
          <div>
            <strong>{dateTime(v.captured_at)}</strong>
            <p>
              {v.scope} · {capturas(v.photos, v.videos)}
            </p>
          </div>
          <span className="tag" data-visit-state={v.state}>
            {visitStates[v.state] ?? v.state}
          </span>
          <ChevronRight size={18} />
        </Link>
      ))}
      {edit && (
        <Editor title="Editar sector">
          <Action
            reset={false}
            label="Guardar cambios"
            submit={(d) =>
              api(
                "/sectors/" + sector.id,
                {
                  ...assetFields(d, sector.kind),
                  parent_id: d.parent_id || null,
                  archived: !!d.archived,
                },
                sector.version,
              )
            }
          >
            <SectorFields item={sector} detail={detail} />
            <label className="inline">
              <input
                type="checkbox"
                name="archived"
                defaultChecked={sector.archived}
              />
              Archivado
            </label>
          </Action>
        </Editor>
      )}
    </section>
  );
}
export function BuildingPage({
  company,
  id,
}: {
  company: Company;
  id: string;
}) {
  const path = "/buildings/" + id;
  const { data: b, error } = useData<Detail>(path);
  const visits = useData<Visit[]>("/visits", inspect(company.roles));
  const history = visits.data?.filter((v) => v.building_id === id) ?? [];
  const [creatingSector, setCreatingSector] = useState(false);
  const [editing, setEditing] = useState(false);
  if (!b) return error ? <Alert error={error} /> : <p>Cargando inmueble…</p>;
  const edit = canEdit(company.roles) && !b.archived;
  return (
    <>
      {edit && creatingSector && (
        <Modal title="Añadir sector" onClose={() => setCreatingSector(false)}>
          <Action
            label="Guardar sector"
            submit={async (d) => {
              await api(path + "/sectors", {
                ...assetFields(d, "Fachada"),
                parent_id: d.parent_id || null,
              });
              setCreatingSector(false);
            }}
          >
            <SectorFields detail={b} />
          </Action>
        </Modal>
      )}
      {canEdit(company.roles) && editing && (
        <Modal title="Editar datos del inmueble" onClose={() => setEditing(false)}>
          <Action
            label="Guardar cambios"
            reset={false}
            submit={async (d) => {
              await api(
                path,
                { ...assetFields(d, b.kind), archived: !!d.archived },
                b.version,
              );
              setEditing(false);
            }}
          >
            <BuildingFields item={b} />
            <label className="inline">
              <input
                type="checkbox"
                name="archived"
                defaultChecked={b.archived}
              />
              Archivar inmueble
            </label>
          </Action>
        </Modal>
      )}
      <Heading
        title={b.name}
        subtitle={b.archived ? "Inmueble archivado" : "Ficha del inmueble"}
      >
        {inspect(company.roles) && !b.archived && (
          <Link className="reviewLink" href={"/inspections/new?building=" + id}>
            <Plus size={16} /> Nueva inspección
          </Link>
        )}
      </Heading>
      <div className="stack">
        <section className="panel">
          <header className="between">
            <h2>Datos del inmueble</h2>
            {canEdit(company.roles) && (
              <button
                type="button"
                className="secondary"
                onClick={() => setEditing(true)}
              >
                Editar datos
              </button>
            )}
          </header>
          <div className="building-facts">
            <dl>
              <dt>Tipo</dt>
              <dd>{b.kind}</dd>
              <dt>Dirección</dt>
              <dd>{b.address || "Sin registrar"}</dd>
              <dt>Coordenadas</dt>
              <dd>{coordinates(b.location) || "Sin registrar"}</dd>
              <dt>Sectores</dt>
              <dd>{b.sectors.filter((x) => !x.archived).length}</dd>
              <dt>Inspecciones</dt>
              <dd>{history.length}</dd>
            </dl>
            <MapView building={b} />
          </div>
        </section>
        <FacadeData id={id} edit={canEdit(company.roles) && !b.archived} />
        <section className="panel">
          <header className="between">
            <h2>Sectores e inspecciones</h2>
            {edit && (
              <button type="button" onClick={() => setCreatingSector(true)}>
                <Plus size={16} /> Añadir sector
              </button>
            )}
          </header>
          <p>
            <small>
              Un sector es cada parte del edificio que se inspecciona por
              separado: una fachada, la escalera o la azotea.
            </small>
          </p>
          {b.sectors.length ? (
            b.sectors.map((x) => (
              <SectorCard
                key={x.id}
                sector={x}
                detail={b}
                visits={history}
                edit={edit}
              />
            ))
          ) : (
            <Empty>Añade el primer sector que vas a inspeccionar.</Empty>
          )}
        </section>
      </div>
    </>
  );
}

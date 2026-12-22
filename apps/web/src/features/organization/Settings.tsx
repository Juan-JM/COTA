import { useState } from "react";
import { useMutation } from "@tanstack/react-query";
import { Action, Alert, Empty, Heading } from "../../design/Common";
import {
  api,
  client,
  manage,
  request,
  useData,
  type Company,
  type Person,
} from "../../shared/client";
import { TextPreferencesPanel } from "../reports/TextDrafts";

type OrganizationSettings = {
  id: string;
  name: string;
  timezone: string;
  version: number;
};
type Session = { id: string; current: boolean; expires: string };
type Member = { user_id: string; email: string };
type Audit = {
  id: string;
  action: string;
  category: string;
  actor: string | null;
  resource: string;
  created_at: string;
};
const categories: Record<string, string> = {
  all: "Todas",
  roles: "Roles e invitaciones",
  access: "Accesos y sesiones",
  exports: "Exportaciones",
  settings: "Configuración",
  technical: "Operación técnica",
};
const actionLabels: Record<string, string> = {
  "analysis.queued": "Análisis solicitado",
  "annotation.manual": "Anotación manual",
  "annotation.model_confirmed": "Detección confirmada",
  "audit.exported": "Auditoría exportada",
  "building.changed": "Inmueble actualizado",
  "building.created": "Inmueble registrado",
  "case.review": "Hallazgo revisado",
  "element.added": "Elemento añadido",
  "media.accessed": "Captura consultada",
  "media.ready": "Captura importada",
  "member.invited": "Invitación enviada",
  "member.joined": "Miembro incorporado",
  "order.assigned": "Orden asignada",
  "order.intervention": "Intervención registrada",
  "order.reassigned": "Orden reasignada",
  "organization.created": "Empresa creada",
  "organization.settings": "Preferencias actualizadas",
  "quality.queued": "Calidad de captura en evaluación",
  "quality.retried": "Evaluación reintentada",
  "report.created": "Informe generado",
  "report.download.pdf": "Informe descargado",
  "report.download.csv": "Datos del informe descargados",
  "report.published": "Informe publicado",
  "report.text_draft": "Borrador generado",
  "report.text_preferences": "Preferencias de redacción actualizadas",
  "roles.changed": "Permisos actualizados",
  "sector.saved": "Sector guardado",
  "session.selected": "Empresa seleccionada",
  "session.logged_out": "Sesión cerrada",
  "subscription.simulated": "Plan simulado",
  "visit.opened": "Inspección abierta",
};

function AuditPanel({ company }: { company: Company }) {
  const [query, setQuery] = useState("");
  const [offset, setOffset] = useState(0);
  const [error, setError] = useState<unknown>();
  const members = useData<Member[]>("/members");
  const filters = query ? `&${query}` : "";
  const rows = useData<Audit[]>(`/audit?offset=${offset}&limit=50${filters}`);
  const date = (value: string) =>
    new Date(value).toLocaleString("es-BO", { timeZone: company.timezone });
  async function exportCsv() {
    setError(undefined);
    try {
      const response = await request(
        `/audit/export${query ? `?${query}` : ""}`,
      );
      const url = URL.createObjectURL(await response.blob());
      const a = document.createElement("a");
      a.href = url;
      a.download = "auditoria.csv";
      a.click();
      setTimeout(() => URL.revokeObjectURL(url), 1000);
      await client.invalidateQueries();
    } catch (reason) {
      setError(reason);
    }
  }
  return (
    <section className="panel stack">
      <h2>Auditoría de la empresa</h2>
      <form
        className="stack"
        onSubmit={(event) => {
          event.preventDefault();
          const params = new URLSearchParams();
          for (const [key, value] of new FormData(event.currentTarget))
            if (typeof value === "string" && value) params.set(key, value);
          setQuery(params.toString());
          setOffset(0);
        }}
      >
        <div className="thirds">
          <label>
            Tipo de actividad
            <select name="category">
              {Object.entries(categories).map(([key, name]) => (
                <option key={key} value={key}>
                  {name}
                </option>
              ))}
            </select>
          </label>
          <label>
            Desde auditoría
            <input name="from_date" type="date" />
          </label>
          <label>
            Hasta auditoría
            <input name="to_date" type="date" />
          </label>
          <label>
            Actor de auditoría
            <select name="actor">
              <option value="">Todos los miembros</option>
              {members.data?.map((member) => (
                <option key={member.user_id} value={member.user_id}>
                  {member.email}
                </option>
              ))}
            </select>
          </label>
        </div>
        <div className="tabs">
          <button type="submit">Filtrar auditoría</button>
          <button type="button" className="secondary" onClick={exportCsv}>
            Exportar auditoría CSV
          </button>
        </div>
      </form>
      <Alert error={rows.error || members.error || error} />
      {rows.data?.length === 0 && (
        <Empty>No hay actividad para este filtro.</Empty>
      )}
      {rows.data?.map((row) => (
        <div className="row" key={row.id}>
          <strong>
            {categories[row.category]} ·{" "}
            {actionLabels[row.action] || "Actividad registrada"}
          </strong>
          <p>
            {date(row.created_at)} ·{" "}
            {members.data?.find((m) => m.user_id === row.actor)?.email ??
              (row.actor ? "Usuario registrado" : "Sistema")}
          </p>
        </div>
      ))}
      <div className="tabs">
        <button
          type="button"
          className="secondary"
          disabled={offset === 0}
          onClick={() => setOffset(Math.max(0, offset - 50))}
        >
          Anterior
        </button>
        <button
          type="button"
          className="secondary"
          disabled={!rows.data || rows.data.length < 50}
          onClick={() => setOffset(offset + 50)}
        >
          Siguiente
        </button>
      </div>
    </section>
  );
}

export function Settings({ company }: { company: Company }) {
  const profile = useData<Person>("/me");
  const organization = useData<OrganizationSettings>("/settings/organization");
  const sessions = useData<Session[]>("/auth/sessions");
  const admin = manage(company.roles);
  const revoke = useMutation({
    mutationFn: (id: string) => api(`/auth/sessions/${id}/revoke`, {}),
    onSuccess: () => client.invalidateQueries(),
  });
  return (
    <>
      <Heading title="Configuración y privacidad" subtitle={company.name} />
      <div className="columns">
        <section className="panel stack">
          <h2>Mi cuenta</h2>
          <Alert error={profile.error || sessions.error || revoke.error} />
          <p>{profile.data?.email}</p>
          <small>Idioma de la interfaz: español.</small>
          <h2>Sesiones activas</h2>
          {sessions.data
            ?.slice()
            .sort(
              (a, b) =>
                Number(b.current) - Number(a.current) ||
                Date.parse(b.expires) - Date.parse(a.expires),
            )
            .map((session) => (
              <div className="row between" key={session.id}>
                <div>
                  <strong>
                    {session.current ? "Sesión actual" : "Otra sesión"}
                  </strong>
                  <p>
                    Vence {new Date(session.expires).toLocaleString("es-BO")}
                  </p>
                </div>
                {!session.current && (
                  <button
                    type="button"
                    className="secondary"
                    disabled={revoke.isPending}
                    onClick={() => revoke.mutate(session.id)}
                  >
                    Revocar sesión
                  </button>
                )}
              </div>
            ))}
        </section>
        <section className="panel stack">
          <h2>Identidad de la empresa</h2>
          <Alert error={organization.error} />
          {organization.data &&
            (admin ? (
              <Action
                key={organization.data.version}
                label="Guardar configuración"
                reset={false}
                submit={(fields) =>
                  api(
                    "/settings/organization",
                    fields,
                    organization.data!.version,
                  )
                }
              >
                <label>
                  Nombre de la organización
                  <input
                    name="name"
                    defaultValue={organization.data.name}
                    minLength={2}
                    maxLength={120}
                    required
                  />
                </label>
                <label>
                  Zona horaria
                  <input
                    name="timezone"
                    defaultValue={organization.data.timezone}
                    minLength={2}
                    maxLength={80}
                    required
                  />
                </label>
              </Action>
            ) : (
              <>
                <p>{organization.data.name}</p>
                <p>{organization.data.timezone}</p>
              </>
            ))}
          <small>
            Los originales y las evidencias se almacenan en el espacio privado
            de la empresa. Las exportaciones requieren permisos vigentes.
          </small>
        </section>
      </div>
      <div style={{ margin: "18px 0" }}>
        <TextPreferencesPanel canManage={admin} />
      </div>
      {admin && <AuditPanel company={company} />}
    </>
  );
}

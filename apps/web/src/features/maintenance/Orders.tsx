import { Link, go } from "../../shared/navigation";
import { useState } from "react";
import { Action, Alert, Empty, Heading } from "../../design/Common";
import { Modal } from "../../design/Modal";
import {
  api,
  base,
  organization,
  request,
  useData,
  type Company,
} from "../../shared/client";
import { uploadOriginal } from "../../shared/upload";
import { OrderComparison, OriginalPreview } from "./Comparison";
import "./maintenance.css";

type Assignee = { id: string; email: string };
type Attachment = {
  id: string;
  name: string;
  sha256: string;
  size: number;
  source: string;
  attribution: string;
  license: string;
};
type Intervention = {
  id: string;
  author: string;
  note: string;
  occurred_at: string;
  attachment: Attachment & { mime: string };
};
type Item = {
  group_id: string;
  label: string;
  priority: string;
  state: "pending" | "review" | "returned" | "resolved";
  before: Parameters<typeof OriginalPreview>[0]["evidence"];
  after: Intervention | null;
  check: { approved: boolean; reason: string } | null;
};
type Order = {
  id: string;
  version: number;
  visit_id: string;
  group_id: string | null;
  approval_id: string;
  total: number;
  resolved: number;
  items?: Item[];
  building_name: string;
  visit_scope: string;
  label: string;
  classification: string;
  priority: string;
  assignee_id: string;
  assignee_email: string;
  due_on: string;
  instructions: string;
  state: string;
  interventions?: Intervention[];
};
const states: Record<string, string> = {
  assigned: "Asignada",
  submitted: "Pendiente de verificación",
  closed: "Cerrada",
  reopened: "Reabierta",
};
const priorities: Record<string, string> = {
  low: "Baja",
  medium: "Media",
  high: "Alta",
  urgent: "Urgente",
};

function OrderStatus({ state }: { state: string }) {
  return (
    <span className={`order-status order-status-${state}`}>
      {states[state] ?? state}
    </span>
  );
}

function dueDate(value: string) {
  return new Date(`${value}T00:00:00`).toLocaleDateString("es-BO", {
    day: "numeric",
    month: "short",
    year: "numeric",
  });
}
export const assignOrders = (roles: string[]) =>
  roles.some((role) => ["owner", "admin", "inspector"].includes(role));
export const viewOrders = (roles: string[]) =>
  assignOrders(roles) || roles.includes("maintenance");

function AssignmentFields({
  assignees,
  order,
}: {
  assignees: Assignee[];
  order?: Order;
}) {
  return (
    <>
      <label>
        Responsable de la orden
        <select
          name="assignee_id"
          required
          defaultValue={order?.assignee_id ?? ""}
        >
          <option value="" disabled>
            Seleccionar responsable
          </option>
          {assignees.map((member) => (
            <option key={member.id} value={member.id}>
              {member.email}
            </option>
          ))}
        </select>
      </label>
      <label>
        Fecha de vencimiento
        <input
          type="date"
          name="due_on"
          defaultValue={order?.due_on}
          required
        />
      </label>
      <label>
        Indicaciones de intervención
        <textarea
          name="instructions"
          required
          minLength={2}
          maxLength={2000}
          defaultValue={order?.instructions}
        />
      </label>
    </>
  );
}

export function CreateOrder({
  visit,
  approval,
}: {
  visit: string;
  approval: string;
}) {
  const assignees = useData<Assignee[]>("/orders/assignees");
  const orders = useData<Order[]>("/orders");
  const [showCreate, setShowCreate] = useState(false);
  const existing = orders.data?.find(
    (order) =>
      order.visit_id === visit &&
      !order.group_id &&
      order.approval_id === approval,
  );
  return (
    <section className="panel order-create">
      <div>
        <h2>Orden de mantenimiento</h2>
        <p>
          Una sola orden con todos los hallazgos del informe. Cada uno se
          resuelve con su evidencia.
        </p>
      </div>
      <Alert error={assignees.error || orders.error} />
      {existing ? (
        <Link className="button secondary" href={`/orders/${existing.id}`}>
          Abrir orden · {states[existing.state]}
        </Link>
      ) : assignees.data && orders.data ? (
        <>
          <button type="button" onClick={() => setShowCreate(true)}>
            Crear orden de mantenimiento
          </button>
          {showCreate && (
            <Modal
              title="Crear orden de mantenimiento"
              onClose={() => setShowCreate(false)}
              description="Selecciona un responsable, una fecha de entrega y las indicaciones para atender los hallazgos."
            >
              <Action
                label="Asignar orden"
                submit={async (fields) => {
                  const order = await api<Order>("/orders", {
                    ...fields,
                    visit_id: visit,
                    approval_id: approval,
                  });
                  setShowCreate(false);
                  go(`/orders/${order.id}`);
                }}
              >
                <AssignmentFields assignees={assignees.data} />
              </Action>
            </Modal>
          )}
        </>
      ) : (
        <Empty>Consultando responsables…</Empty>
      )}
    </section>
  );
}

function InterventionForm({
  order,
  group,
  onDone,
}: {
  order: Order;
  group?: string;
  onDone: () => void;
}) {
  const [progress, setProgress] = useState("");
  const [external, setExternal] = useState(false);
  const session = useData<{ email: string }>("/me");
  return (
    <Action
      label="Guardar intervención"
      reset={false}
      submit={async (fields, form) => {
        const file = new FormData(form).get("file") as File;
        try {
          const upload = await uploadOriginal<Attachment>(
            file,
            `/orders/${order.id}/uploads`,
            "/order-uploads/",
            {
              source: external ? fields.source : "Captura propia",
              attribution: fields.attribution,
              license: external
                ? fields.license
                : "Uso autorizado por quien realizó la captura",
            },
            setProgress,
          );
          if (!upload) return;
          await request(
            `/orders/${order.id}/interventions`,
            {
              upload_id: upload.id,
              group_id: group,
              note: fields.note,
              occurred_at: new Date(fields.occurred_at).toISOString(),
            },
            "POST",
            { "If-Match": String(order.version) },
          );
          onDone();
        } catch (error) {
          setProgress(
            "Carga o registro interrumpido. Selecciona el mismo archivo para reanudar.",
          );
          throw error;
        }
      }}
    >
      <label>
        Fecha y hora de ejecución
        <input name="occurred_at" type="datetime-local" required />
      </label>
      <label>
        Descripción de la intervención
        <textarea name="note" minLength={2} maxLength={2000} required />
      </label>
      <div className="order-form-guidance">
        <strong>Evidencia de ejecución</strong>
        <p>
          Adjunta una fotografía o un video original de la actuación realizada.
        </p>
      </div>
      <label>
        Evidencia original de ejecución
        <input
          type="file"
          name="file"
          required
          accept=".jpg,.jpeg,.png,.mp4,.mov,.webm"
        />
      </label>
      <label>
        Procedencia del adjunto
        <select
          value={external ? "external" : "own"}
          onChange={(event) => setExternal(event.target.value === "external")}
        >
          <option value="own">Captura propia</option>
          <option value="external">
            Captura de otra persona o fuente externa
          </option>
        </select>
      </label>
      <label>
        Autor del adjunto
        <input
          key={external ? "external" : session.data?.email}
          name="attribution"
          minLength={2}
          maxLength={160}
          required
          defaultValue={external ? "" : session.data?.email}
        />
      </label>
      {external ? (
        <>
          <label>
            Origen del adjunto
            <input name="source" minLength={2} maxLength={500} required />
          </label>
          <label>
            Derechos del adjunto
            <input name="license" minLength={2} maxLength={160} required />
          </label>
        </>
      ) : (
        <small>
          Confirma que la captura es tuya y puedes autorizar su uso en esta
          orden.
        </small>
      )}
      {progress && <small role="status">{progress}</small>}
    </Action>
  );
}

const itemStates = {
  pending: "Pendiente",
  review: "Por aprobar",
  returned: "Devuelto",
  resolved: "Resuelto",
};

function OrderItems({
  order,
  inspector,
}: {
  order: Order;
  inspector: boolean;
}) {
  const [adding, add] = useState<string>();
  const org = encodeURIComponent(organization());
  const items = order.items ?? [];
  const item = items.find((x) => x.group_id === adding);
  return (
    <section className="panel order-section">
      <h2>
        Hallazgos del informe · {order.resolved} de {order.total} resueltos
      </h2>
      <progress value={order.resolved} max={order.total || 1} />
      {items.map((entry, i) => {
        const after = entry.after;
        const file = after
          ? `${base}/interventions/${after.id}/attachment?organization=${org}`
          : "";
        return (
          <article key={entry.group_id} className="order-item">
            <header>
              <strong>
                {i + 1}. {entry.label}
              </strong>
              <small>Prioridad {priorities[entry.priority]}</small>
              <span className={`item-state item-${entry.state}`}>
                {itemStates[entry.state]}
              </span>
            </header>
            <div className="order-item-grid">
              <div>
                <h3>Antes</h3>
                <OriginalPreview
                  zoom
                  evidence={entry.before}
                  source={`${base}/orders/${order.id}/originals/${entry.before.media_id}?organization=${org}`}
                />
              </div>
              <div>
                <h3>Después</h3>
                {after ? (
                  <>
                    {after.attachment.mime.startsWith("image/") ? (
                      <img
                        className="order-after"
                        src={file}
                        alt={"Evidencia de " + entry.label}
                      />
                    ) : (
                      <video
                        className="order-after"
                        src={file}
                        controls
                        preload="metadata"
                      />
                    )}
                    <p>{after.note}</p>
                    <small>
                      {new Date(after.occurred_at).toLocaleString("es-BO")}
                    </small>
                  </>
                ) : (
                  <Empty>Sin evidencia todavía.</Empty>
                )}
              </div>
            </div>
            {entry.state === "returned" && entry.check && (
              <p role="alert">Devuelto: {entry.check.reason}</p>
            )}
            {(entry.state === "pending" || entry.state === "returned") && (
              <button type="button" onClick={() => add(entry.group_id)}>
                Adjuntar evidencia
              </button>
            )}
            {entry.state === "review" && inspector && after && (
              <Action
                key={after.id}
                label="Registrar decisión"
                submit={async (fields) => {
                  await request(
                    `/orders/${order.id}/checks`,
                    {
                      intervention_id: after.id,
                      approved: fields.decision === "approve",
                      reason: fields.reason,
                    },
                    "POST",
                    { "If-Match": String(order.version) },
                  );
                }}
              >
                <label>
                  Decisión del inspector
                  <select name="decision" defaultValue="approve">
                    <option value="approve">Aprobar: quedó resuelto</option>
                    <option value="return">Devolver: falta corregir</option>
                  </select>
                </label>
                <label>
                  Comentario
                  <input
                    name="reason"
                    required
                    minLength={2}
                    maxLength={1000}
                  />
                </label>
              </Action>
            )}
          </article>
        );
      })}
      {item && (
        <Modal
          title="Adjuntar evidencia"
          onClose={() => add(undefined)}
          description={item.label}
        >
          <InterventionForm
            key={order.version}
            order={order}
            group={item.group_id}
            onDone={() => add(undefined)}
          />
        </Modal>
      )}
    </section>
  );
}

export function OrdersPage({ company, id }: { company: Company; id?: string }) {
  const [showEdit, setShowEdit] = useState(false);
  const [showIntervention, setShowIntervention] = useState(false);
  const orders = useData<Order[]>("/orders", !id);
  const detail = useData<Order>(`/orders/${id}`, !!id);
  const assignees = useData<Assignee[]>(
    "/orders/assignees",
    !!id && assignOrders(company.roles),
  );
  if (!id)
    return (
      <>
        <Heading
          title="Órdenes de mantenimiento"
          subtitle="Primero se muestran las órdenes abiertas que vencen antes."
        />
        <section className="panel order-list" aria-label="Listado de órdenes">
          <Alert error={orders.error} />
          {orders.data?.length === 0 && (
            <Empty>
              No hay órdenes asignadas. Se crean a partir de los hallazgos de
              una inspección revisada.
            </Empty>
          )}
          {!orders.data && !orders.error && <Empty>Consultando órdenes…</Empty>}
          {orders.data
            ?.slice()
            .sort(
              (a, b) =>
                Number(a.state === "closed") - Number(b.state === "closed") ||
                a.due_on.localeCompare(b.due_on),
            )
            .map((order) => (
              <Link
                key={order.id}
                className="order-list-item"
                href={`/orders/${order.id}`}
              >
                <div className="order-list-main">
                  <strong>{order.label}</strong>
                  <span>
                    {order.building_name} · {order.visit_scope}
                  </span>
                  <small>Responsable: {order.assignee_email}</small>
                </div>
                <div className="order-list-meta">
                  <OrderStatus state={order.state} />
                  <small>
                    Prioridad {priorities[order.priority]} ·{" "}
                    {order.state === "closed" ? "plazo" : "vence"}{" "}
                    {dueDate(order.due_on)}
                  </small>
                </div>
              </Link>
            ))}
        </section>
      </>
    );
  const order = detail.data;
  if (!order)
    return detail.error ? (
      <Alert error={detail.error} />
    ) : (
      <Empty>Consultando orden…</Empty>
    );
  const editable = ["assigned", "reopened"].includes(order.state);
  const canAssign = assignOrders(company.roles);
  const reportStep =
    order.state === "closed"
      ? "Todos los hallazgos fueron aprobados."
      : order.state === "submitted"
        ? "Hay evidencias esperando la aprobación del inspector."
        : "Adjunta la evidencia en cada hallazgo, más abajo.";
  const nextStep = !order.group_id
    ? reportStep
    : editable
    ? "Realiza la actuación indicada y registra una evidencia de ejecución."
    : order.state === "submitted"
      ? company.roles.includes("inspector")
        ? "Revisa la inspección posterior y verifica el resultado antes de decidir el cierre."
        : "La intervención registrada está a la espera de revisión por un inspector."
      : "La intervención ha sido verificada y la orden está cerrada.";
  return (
    <>
      <Heading
        title={order.label}
        subtitle={`${order.building_name} · ${order.visit_scope}`}
      />
      <div className="order-detail">
        <section className="panel order-status-panel">
          <div>
            <small>Estado de la orden</small>
            <div className="order-status-heading">
              <OrderStatus state={order.state} />
            </div>
            <p>{nextStep}</p>
          </div>
          {editable && order.group_id && (
            <button type="button" onClick={() => setShowIntervention(true)}>
              Registrar intervención
            </button>
          )}
        </section>
        <section className="panel order-section">
          <div className="order-section-heading">
            <h2>Asignación</h2>
            {editable && assignees.data && (
              <button
                type="button"
                className="secondary"
                onClick={() => setShowEdit(true)}
              >
                Editar asignación
              </button>
            )}
          </div>
          <dl className="order-facts">
            <div>
              <dt>Responsable</dt>
              <dd>{order.assignee_email}</dd>
            </div>
            <div>
              <dt>Vencimiento</dt>
              <dd>{dueDate(order.due_on)}</dd>
            </div>
            <div>
              <dt>Prioridad</dt>
              <dd>{priorities[order.priority]}</dd>
            </div>
          </dl>
          <div className="order-instructions">
            <strong>Indicaciones de intervención</strong>
            <p>{order.instructions}</p>
          </div>
          {canAssign && (
            <Link href={`/inspections/${order.visit_id}`}>
              Abrir inspección de origen
            </Link>
          )}
          <Alert error={assignees.error} />
          {showEdit && editable && assignees.data && (
            <Modal
              title="Editar asignación"
              onClose={() => setShowEdit(false)}
              description="Actualiza el responsable, la fecha de entrega o las indicaciones de la intervención."
            >
              <Action
                key={order.version}
                label="Guardar asignación"
                reset={false}
                submit={async (fields) => {
                  await api(`/orders/${id}`, fields, order.version);
                  setShowEdit(false);
                }}
              >
                <AssignmentFields assignees={assignees.data} order={order} />
              </Action>
            </Modal>
          )}
        </section>
        {!order.group_id ? (
          <OrderItems
            order={order}
            inspector={company.roles.includes("inspector")}
          />
        ) : (
          <>
        <section className="panel order-section">
          <h2>Evidencia de ejecución</h2>
          {!order.interventions?.length && (
            <Empty>La orden aún no tiene intervenciones registradas.</Empty>
          )}
          {showIntervention && editable && (
            <Modal
              title="Registrar intervención"
              onClose={() => setShowIntervention(false)}
              description="Indica qué se hizo, cuándo se hizo y adjunta una evidencia del resultado."
            >
              <InterventionForm
                key={order.version}
                order={order}
                onDone={() => setShowIntervention(false)}
              />
            </Modal>
          )}
          {order.interventions?.map((item) => (
            <article key={item.id} className="order-evidence">
              <strong>{item.note}</strong>
              <small>
                {new Date(item.occurred_at).toLocaleString("es-BO")}
              </small>
              <Link
                href={`${base}/interventions/${item.id}/attachment?organization=${encodeURIComponent(organization())}`}
                target="_blank"
                rel="noreferrer"
              >
                Abrir evidencia original · {item.attachment.name}
              </Link>
              <small>
                {item.attachment.source} · {item.attachment.attribution} ·{" "}
                {item.attachment.license}
              </small>
              <details className="order-file-details">
                <summary>Datos del archivo</summary>
                <small>
                  Tamaño:{" "}
                  {Math.max(
                    1,
                    Math.round(item.attachment.size / 1024),
                  ).toLocaleString("es-BO")}{" "}
                  KB
                </small>
              </details>
            </article>
          ))}
        </section>
        {canAssign && !!order.interventions?.length && (
          <OrderComparison
            id={order.id}
            intervention={order.interventions?.[0]?.id}
            inspector={company.roles.includes("inspector")}
          />
        )}
          </>
        )}
      </div>
    </>
  );
}

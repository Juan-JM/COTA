import { Editor } from "../../design/Modal";
import { useState } from "react";
import { Check } from "lucide-react";
import { Action, Alert, Heading } from "../../design/Common";
import {
  api,
  change,
  date,
  manage,
  useData,
  type Company,
} from "../../shared/client";

type Selected = { active_org: string };
export function ProfileSetup({
  destination = "/dashboard",
}: {
  destination?: string;
}) {
  const [invited, setInvited] = useState(false);
  return (
    <section className="panel compact">
      <Heading
        title="Completa tu perfil"
        subtitle="Vincula tu cuenta con tu empresa una sola vez."
      />
      <Action
        key={String(invited)}
        label={invited ? "Aceptar invitación" : "Guardar perfil"}
        submit={async (d) => {
          const r = await api<Selected>(
            invited ? "/invites/accept" : "/organizations",
            invited
              ? { token: d.token }
              : { name: d.name.trim(), inspector: true },
          );
          change(r.active_org, destination);
        }}
      >
        {invited ? (
          <label>
            Código de invitación
            <input name="token" required />
          </label>
        ) : (
          <label>
            Nombre de la empresa
            <input
              name="name"
              required
              minLength={2}
              maxLength={120}
              autoComplete="organization"
            />
          </label>
        )}
      </Action>
      <button
        type="button"
        className="secondary"
        onClick={() => setInvited(!invited)}
      >
        {invited ? "Usar mi propia empresa" : "Tengo una invitación"}
      </button>
    </section>
  );
}

const labels: Record<string, string> = {
  owner: "Propietario",
  admin: "Administrador",
  inspector: "Inspector",
  analyst: "Analista",
  maintenance: "Personal de mantenimiento",
  reader: "Lector",
};
type Member = {
  email: string;
  roles: string[];
  active: boolean;
  id: string;
  version: number;
};
function Choose({ roles = [] }: { roles?: string[] }) {
  return (
    <fieldset>
      <legend>Roles</legend>
      {Object.keys(labels)
        .filter((x) => x !== "owner")
        .map((x) => (
          <label key={x} className="inline">
            <input
              type="checkbox"
              name="roles"
              value={x}
              defaultChecked={roles.includes(x)}
            />
            {labels[x]}
          </label>
        ))}
    </fieldset>
  );
}
export function Team({ company }: { company: Company }) {
  const { data, error } = useData<Member[]>("/members", manage(company.roles));
  return (
    <>
      <Heading title="Miembros" subtitle={company.name}>
        <Editor title="Invitar a un miembro">
          {" "}
          <Action
            label="Crear invitación"
            success="Código enviado al buzón local. Válido durante tres días."
            submit={(d, f) =>
              api("/invites", {
                email: d.email,
                roles: new FormData(f).getAll("roles"),
              })
            }
          >
            <label>
              Correo electrónico
              <input required name="email" type="email" />
            </label>
            <Choose />
          </Action>
        </Editor>
      </Heading>
      <Alert error={error} />
      <div className="stack">
        {" "}
        <section className="panel">
          <h2>Equipo</h2>
          {data?.map((m) => (
            <div key={m.id} className="row">
              <div>
                <strong>{m.email}</strong>
                <p>
                  {m.roles.map((x) => labels[x]).join(" · ")} ·{" "}
                  {m.active ? "Activo" : "Acceso retirado"}
                </p>
              </div>
              {!m.roles.includes("owner") && (
                <Editor title="Editar acceso">
                  <Action
                    submit={(_, f) =>
                      api(
                        "/members/" + m.id,
                        {
                          active: new FormData(f).has("active"),
                          roles: new FormData(f).getAll("roles"),
                        },
                        m.version,
                      )
                    }
                    label="Guardar permisos"
                    reset={false}
                    success="Acceso actualizado"
                  >
                    <Choose roles={m.roles} />
                    <label className="inline">
                      <input
                        type="checkbox"
                        name="active"
                        defaultChecked={m.active}
                      />
                      Acceso activo
                    </label>
                  </Action>
                </Editor>
              )}
            </div>
          ))}
        </section>
      </div>
    </>
  );
}
type Plan = {
  code: string;
  name: string;
  buildings: number;
  members: number;
  gb: number;
};
export function Subscription({ company }: { company: Company }) {
  const plans = useData<Plan[]>("/plans");
  const sub = useData<{ plan: string; review_on: string }>("/subscription");
  const usage = useData<{ buildings: number; members: number; bytes: number }>(
    "/usage",
  );
  const active = plans.data?.find((p) => p.code === sub.data?.plan);
  const u = usage.data;
  if (!active || !u || !sub.data)
    return (
      <>
        <Alert error={plans.error || sub.error || usage.error} />
        <p>Consultando el plan…</p>
      </>
    );
  const values: [string, number, number, string][] = [
    ["Edificios", u.buildings, active.buildings, ""],
    ["Miembros", u.members, active.members, ""],
    ["Almacenamiento", u.bytes / 1e9, active.gb, " GB"],
  ];
  return (
    <>
      <Heading
        title="Plan y uso de la empresa"
        subtitle={
          company.name +
          "　 /　 Solo el propietario puede simular un cambio de plan"
        }
      />
      <div className="banner">
        <div>
          <span className="kicker">Plan actual</span>
          <h1>
            {active.name} <span className="tag">Activo</span>
          </h1>
          <p>
            Próximo corte simulado　 /　{date(sub.data.review_on + "T12:00:00")}
          </p>
        </div>
        <div>
          <h2>Simulación · sin cargos</h2>
          <p>
            Explora los planes sin registrar datos bancarios. No se realizarán
            cobros.
          </p>
        </div>
      </div>
      <h2>Uso actual</h2>
      <div className="thirds">
        {values.map(([label, n, max, unit]) => (
          <div className="panel" key={label}>
            <div className="between">
              {label}
              <b>
                {n > 0 && n < 0.01
                  ? "Menos de 0,01"
                  : n.toLocaleString("es-BO", {
                      maximumFractionDigits: 2,
                    })}{" "}
                de {max}
                {unit}
              </b>
            </div>
            <progress aria-label={label} value={Math.min(n, max)} max={max} />
            {n > max && (
              <small className="warning">
                Límite ilustrativo superado. Conservas el acceso.
              </small>
            )}
          </div>
        ))}
      </div>
      <h2>Comparar planes</h2>
      <div className="thirds">
        {plans.data?.map((p) => (
          <div
            key={p.code}
            className={"panel " + (p === active ? "selected" : "")}
          >
            <h2 className="between">
              {p.name}
              {p === active && <span className="tag">Plan actual</span>}
            </h2>
            <strong>{p.buildings} edificios</strong>
            <p>
              {p.members} miembros　 /　 {p.gb} GB
            </p>
            {p === active ? (
              <div className="choice">
                <Check size={16} />
                Plan seleccionado
              </div>
            ) : (
              company.roles.includes("owner") && (
                <Action
                  label={"Simular cambio a " + p.name}
                  secondary
                  submit={() =>
                    api("/subscription/simulations", { plan: p.code })
                  }
                />
              )
            )}
          </div>
        ))}
      </div>
    </>
  );
}

import { Bell } from "lucide-react";
import { useState } from "react";
import { Link } from "../../shared/navigation";
import { viewOrders } from "../maintenance/Orders";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Alert, Empty, Heading } from "../../design/Common";
import {
  request,
  inspect,
  useData,
  type Visit,
  type Building,
  type Company,
} from "../../shared/client";

type Notice = {
  id: string;
  kind: string;
  label: string;
  when: string;
  destination: string;
  read: boolean;
};
type Notices = { unread: number; items: Notice[] };

function useNotices(company: Company, poll: boolean) {
  return useQuery<Notices>({
    queryKey: [company.id, "/notifications"],
    queryFn: async () =>
      (
        await request("/notifications", undefined, "GET", {}, company.id)
      ).json(),
    refetchInterval: poll ? 30_000 : false,
  });
}
export function NotificationBell({
  company,
  active,
}: {
  company: Company;
  active: boolean;
}) {
  const count = useNotices(company, true).data?.unread;
  const title = count ? "Avisos · " + count + " sin leer" : "Avisos";
  return (
    <Link
      className="notice-bell"
      href="/notifications"
      title={title}
      aria-label="Avisos"
      aria-describedby="unread-total"
      aria-current={active ? "page" : undefined}
    >
      <Bell size={21} aria-hidden="true" />
      <span id="unread-total" className="notice-description">
        {count === undefined ? "" : count + " sin leer"}
      </span>
      {!!count && (
        <span className="notice-badge" aria-hidden="true">
          {count > 99 ? "99+" : count}
        </span>
      )}
    </Link>
  );
}
export function Notifications({ company }: { company: Company }) {
  const client = useQueryClient();
  const allowed = inspect(company.roles);
  const canSeeOrders = viewOrders(company.roles);
  const orders = useData<
    { id: string; building_name: string; label: string }[]
  >("/orders", canSeeOrders);
  const visits = useData<Visit[]>("/visits", allowed);
  const buildings = useData<Building[]>("/buildings", allowed);
  const names = new Map(buildings.data?.map((b) => [b.id, b.name]));
  const targets = new Map(
    visits.data?.map((v) => [
      "/inspections/" + v.id,
      [names.get(v.building_id), v.scope].filter(Boolean).join(" · "),
    ]),
  );
  const key = [company.id, "/notifications"];
  if (!allowed) targets.clear();
  if (canSeeOrders)
    orders.data?.forEach((o) =>
      targets.set("/orders/" + o.id, o.building_name + " · " + o.label),
    );
  const notices = useNotices(company, false);
  const [unreadOnly, filterUnread] = useState(false);
  const items = notices.data?.items.filter((item) => !unreadOnly || !item.read);
  const mark = useMutation({
    mutationFn: async (item: Notice) =>
      (
        await request(
          `/notifications/${item.id}`,
          { read: !item.read },
          "PATCH",
          {},
          company.id,
        )
      ).json(),
    onSuccess: () => client.invalidateQueries({ queryKey: key }),
  });
  const format = new Intl.DateTimeFormat("es-BO", {
    dateStyle: "medium",
    timeStyle: "short",
    timeZone: company.timezone,
  });

  return (
    <div className="stack">
      <Heading
        title="Avisos"
        subtitle={
          notices.data
            ? `${notices.data.unread} sin leer`
            : "Actividad de tus tareas"
        }
      >
        <label className="inline">
          <input
            type="checkbox"
            checked={unreadOnly}
            onChange={(e) => filterUnread(e.target.checked)}
          />
          Solo sin leer
        </label>
      </Heading>
      <Alert error={notices.error || mark.error} />
      {notices.isPending && <p role="status">Cargando avisos…</p>}
      {items?.length === 0 && (
        <Empty>
          {unreadOnly
            ? "Estás al día. No hay avisos sin leer."
            : "No tienes avisos."}
        </Empty>
      )}
      <section className="notice-list">
        {items?.map((item) => (
          <article
            key={item.id}
            className="notice-row"
            data-unread={!item.read}
          >
            <div>
              <strong>{item.label}</strong>
              {targets.has(item.destination) && (
                <p className="notice-target">{targets.get(item.destination)}</p>
              )}
              <p>
                {format.format(new Date(item.when))} ·{" "}
                {item.read ? "Leído" : "Sin leer"}
              </p>
            </div>
            <div className="actions">
              <Link className="button" href={item.destination}>
                Abrir{" "}
                {item.destination.startsWith("/orders/")
                  ? "orden"
                  : "inspección"}
              </Link>
              <button
                className="secondary"
                type="button"
                disabled={mark.isPending}
                onClick={() => mark.mutate(item)}
              >
                {item.read ? "Marcar sin leer" : "Marcar leído"}
              </button>
            </div>
          </article>
        ))}
      </section>
    </div>
  );
}

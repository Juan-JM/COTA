import { ArrowLeft, ChevronRight } from "lucide-react";
import { DetailName } from "../design/Common";
import { Link, go, internalPath, setNavigation } from "../shared/navigation";
import { createRoot } from "react-dom/client";
import { QueryClientProvider } from "@tanstack/react-query";
import {
  RouterProvider,
  createRootRoute,
  createRoute,
  createRouter,
  Outlet,
  useRouterState,
} from "@tanstack/react-router";
import {
  Building2,
  ClipboardList,
  Wrench,
  LayoutDashboard,
  FileText,
  TrendingUp,
  Bell,
  Settings as SettingsIcon,
  Users,
  Layers,
  LogOut,
  Menu,
  X,
} from "lucide-react";
import { useEffect, useState } from "react";
import "@fontsource-variable/inter/index.css";
import "../design/tokens.css";
import {
  client,
  useData,
  api,
  change,
  organization,
  adoptOrganization,
  useContextVersion,
  manage,
  inspect,
  Problem,
  type Person,
  type Company,
} from "../shared/client";
import { Alert, Brand } from "../design/Common";
import { Access } from "../features/auth/Access";
import {
  ProfileSetup,
  Team,
  Subscription,
} from "../features/organization/Organization";
import { Portfolio, BuildingPage } from "../features/buildings/Portfolio";
import { Visits, NewVisit, Workspace } from "../features/inspections/Visits";
import { OrdersPage, viewOrders } from "../features/maintenance/Orders";
import { Dashboard } from "../features/dashboard/Dashboard";
import { Trends } from "../features/dashboard/Trends";
import {
  Notifications,
  NotificationBell,
} from "../features/notifications/Notifications";
import { Settings } from "../features/organization/Settings";
import { ReportsPage } from "../features/reports/ReportsPanel";
import { Tutor } from "../features/tutor/Tutor";

if (typeof Worker !== "undefined")
  new Worker(new URL("../shared/alive.ts", import.meta.url), { type: "module" });
function Shell() {
  const [detail, setDetail] = useState("");
  const path = useRouterState({ select: (s) => s.location.pathname });
  const search = useRouterState({ select: (s) => s.location.searchStr });
  const [open, toggle] = useState(false);
  const session = useData<Person>("/me");
  const organizations = useData<Company[]>("/organizations", !!session.data);
  const loginRequired =
    session.error instanceof Problem && session.error.status === 401;
  const next = internalPath(path + search);
  const active = organizations.data?.find(
    (item) => item.id === session.data?.active_org,
  );
  const [activationError, setActivationError] = useState<unknown>();
  const destination =
    internalPath(new URLSearchParams(search).get("next")) ||
    next ||
    "/dashboard";
  useEffect(() => {
    if (loginRequired) {
      go(next ? "/login?next=" + encodeURIComponent(next) : "/login", true);
    } else if (active) {
      if (organization() !== active.id) adoptOrganization(active.id);
      if (path === "/organizations" || path === "/") go(destination, true);
    } else if (organizations.data?.length && session.data) {
      const company =
        organizations.data.find((c) => c.roles.includes("owner")) ||
        organizations.data[0];
      let cancelled = false;
      api("/session/organization", { org_id: company.id })
        .then(() => {
          if (!cancelled) change(company.id, destination);
        })
        .catch((e) => {
          if (!cancelled) setActivationError(e);
        });
      return () => {
        cancelled = true;
      };
    }
  }, [
    active,
    loginRequired,
    next,
    path,
    destination,
    organizations.data,
    session.data,
  ]);
  useEffect(() => {
    toggle(false);
  }, [path]);
  useEffect(() => {
    if (!open) return;
    const mobile = window.matchMedia("(max-width: 800px)");
    const close = () => toggle(false);
    const escape = (e: KeyboardEvent) => {
      if (e.key === "Escape") close();
    };
    const trigger = document.querySelector<HTMLButtonElement>(
      "[aria-controls='main-menu']",
    );
    document.querySelector<HTMLButtonElement>("#main-menu .mobile")?.focus();
    document.addEventListener("keydown", escape);
    mobile.addEventListener("change", close);
    return () => {
      document.removeEventListener("keydown", escape);
      mobile.removeEventListener("change", close);
      trigger?.focus({ preventScroll: true });
    };
  }, [open]);
  if (loginRequired)
    return (
      <p role="status" className="loading">
        Abriendo acceso…
      </p>
    );
  if (session.error || organizations.error)
    return (
      <div className="panel">
        <Alert error={session.error || organizations.error} />
        <button
          onClick={() => {
            void session.refetch();
            if (session.data) void organizations.refetch();
          }}
        >
          Reintentar
        </button>
      </div>
    );
  if (!session.data || !organizations.data)
    return <p className="loading">Abriendo espacio de trabajo…</p>;
  const company = organizations.data.find(
    (x) => x.id === organization() && x.id === session.data.active_org,
  );
  const [page, id] = path.slice(1).split("/");
  if (activationError)
    return (
      <div className="panel">
        <Alert error={activationError} />
        <button
          onClick={() => {
            setActivationError(undefined);
            void session.refetch();
            void organizations.refetch();
          }}
        >
          Reintentar
        </button>
      </div>
    );
  if (
    organizations.data.length &&
    (!company || page === "organizations" || !page)
  )
    return (
      <p role="status" className="loading">
        Abriendo tu empresa…
      </p>
    );
  const links = [
    { slug: "dashboard", text: "Panel", icon: LayoutDashboard, show: true },
    { slug: "insights", text: "Tendencias", icon: TrendingUp, show: true },
    { slug: "buildings", text: "Inmuebles", icon: Building2, show: true },
    {
      slug: "inspections",
      text: "Inspecciones",
      icon: ClipboardList,
      show: inspect(company?.roles || []),
    },
    {
      slug: "orders",
      text: "Órdenes",
      icon: Wrench,
      show: viewOrders(company?.roles || []),
    },
    { slug: "reports", text: "Informes", icon: FileText, show: true },
    { slug: "notifications", text: "Avisos", icon: Bell, show: true },
    {
      slug: "team",
      text: "Miembros",
      icon: Users,
      show: manage(company?.roles || []),
    },
    { slug: "subscription", text: "Suscripción", icon: Layers, show: true },
    { slug: "settings", text: "Configuración", icon: SettingsIcon, show: true },
  ];
  const admin = links.filter(
    (l) => l.show && ["team", "subscription", "settings"].includes(l.slug),
  );
  const panel = links.filter((l) => ["dashboard", "insights"].includes(l.slug));
  const isAdmin = admin.some((l) => l.slug === page);
  const isPanel = panel.some((l) => l.slug === page);
  const sections = isAdmin ? admin : isPanel ? panel : [];
  const menu = [
    ...links.filter(
      (l) =>
        l.show &&
        ["dashboard", "buildings", "inspections", "orders", "reports"].includes(
          l.slug,
        ),
    ),
    { slug: admin[0].slug, text: "Administración", icon: SettingsIcon },
  ];
  const current = links.find((l) => l.slug === page && l.show);
  return (
    <div className={"shell " + (open ? "open" : "")}>
      {open && (
        <div
          className="menu-shade"
          aria-hidden="true"
          onClick={() => toggle(false)}
        />
      )}
      <nav id="main-menu" aria-label="Navegación principal">
        <Brand />
        <button
          className="mobile"
          aria-label="Cerrar menú"
          onClick={() => toggle(false)}
        >
          <X />
        </button>
        {company &&
          menu.map((l) => (
            <div key={l.slug}>
              {l.slug === "dashboard" && (
                <span className="group">Operación</span>
              )}
              {l.slug === admin[0].slug && (
                <span className="group">Organización</span>
              )}
              <Link
                href={"/" + l.slug}
                onClick={() => toggle(false)}
                aria-current={
                  (
                    l.slug === "dashboard"
                      ? isPanel
                      : l.slug === admin[0].slug
                        ? isAdmin
                        : l.slug === page
                  )
                    ? "page"
                    : undefined
                }
              >
                <l.icon size={18} />
                {l.text}
              </Link>
            </div>
          ))}
        <div className="bottom">
          <details>
            <summary>Mi cuenta</summary>
            <span>{session.data.email}</span>
          </details>
          <button
            onClick={async () => {
              await api("/auth/logout", {});
              change("", "/login");
            }}
          >
            <LogOut size={16} />
            Cerrar sesión
          </button>
        </div>
      </nav>
      <div className="workspace" inert={open}>
        <header>
          <button
            className="mobile"
            aria-label="Abrir menú"
            aria-controls="main-menu"
            aria-expanded={open}
            onClick={() => toggle(true)}
          >
            <Menu />
          </button>
          <nav className="crumbs" aria-label="Ubicación">
            {current && id ? (
              <>
                <Link
                  href={"/" + current.slug}
                  aria-label={"Volver a " + current.text}
                >
                  <ArrowLeft size={17} />
                  {current.text}
                </Link>
                <ChevronRight size={15} />
                <span aria-current="page">
                  {id === "new" ? "Nueva inspección" : detail || "Detalle"}
                </span>
              </>
            ) : (
              <span aria-current="page">
                {isAdmin
                  ? "Administración"
                  : isPanel
                    ? "Panel"
                    : current?.text || "Mi perfil"}
              </span>
            )}
          </nav>
          {company && (
            <Link className="tag" href="/subscription">
              Plan{" "}
              {
                {
                  essential: "Esencial",
                  professional: "Profesional",
                  portfolio: "Cartera",
                }[company.plan]
              }
            </Link>
          )}
          {company && (
            <NotificationBell
              company={company}
              active={page === "notifications"}
            />
          )}
        </header>
        <main key={company?.id + path + search}>
          {company && sections.length > 0 && (
            <nav
              className="section-links"
              aria-label={
                isAdmin ? "Secciones de administración" : "Secciones del panel"
              }
            >
              {sections.map((l) => (
                <Link
                  key={l.slug}
                  href={"/" + l.slug}
                  aria-current={page === l.slug ? "page" : undefined}
                >
                  <l.icon aria-hidden="true" size={17} />
                  {l.slug === "dashboard" ? "Resumen" : l.text}
                </Link>
              ))}
            </nav>
          )}
          <DetailName.Provider value={setDetail}>
            {!company ? (
              <ProfileSetup destination={destination} />
            ) : !current ? (
              <p>No tienes permiso para esta vista.</p>
            ) : page === "team" ? (
              <Team company={company} />
            ) : page === "subscription" ? (
              <Subscription company={company} />
            ) : page === "orders" ? (
              <OrdersPage company={company} id={id} />
            ) : page === "dashboard" ? (
              <Dashboard company={company} />
            ) : page === "insights" ? (
              <Trends company={company} />
            ) : page === "notifications" ? (
              <Notifications company={company} />
            ) : page === "settings" ? (
              <>
                <Settings company={company} />
                {organizations.data.length > 1 && (
                  <details className="filter-panel">
                    <summary>Accesos anteriores</summary>
                    {organizations.data
                      .filter((c) => c.id !== company.id)
                      .map((c) => (
                        <button
                          key={c.id}
                          onClick={async () => {
                            try {
                              await api("/session/organization", {
                                org_id: c.id,
                              });
                              change(c.id, "/dashboard");
                            } catch (e) {
                              setActivationError(e);
                            }
                          }}
                        >
                          {c.name}
                        </button>
                      ))}
                  </details>
                )}
              </>
            ) : page === "reports" ? (
              <ReportsPage company={company} id={id} />
            ) : page === "inspections" ? (
              id === "new" ? (
                <NewVisit company={company} />
              ) : id ? (
                <Workspace id={id} company={company} />
              ) : (
                <Visits company={company} />
              )
            ) : id ? (
              <BuildingPage company={company} id={id} />
            ) : (
              <Portfolio company={company} />
            )}
          </DetailName.Provider>
        </main>
      </div>
      <Tutor
        page={company ? page : "profile"}
        id={id}
        roles={company?.roles}
      />
    </div>
  );
}
function Page() {
  const path = useRouterState({ select: (s) => s.location.pathname });
  const search = useRouterState({ select: (s) => s.location.searchStr });
  const contextVersion = useContextVersion();
  const page = path.slice(1);
  return ["login", "register", "recover", "reset", "verify"].includes(page) ? (
    <>
      <Access
        key={page}
        page={page}
        next={internalPath(new URLSearchParams(search).get("next"))}
      />
      <Tutor page={page} />
    </>
  ) : (
    <Shell key={contextVersion} />
  );
}
const root = createRootRoute({ component: Outlet });
const routes = [
  "/",
  "/login",
  "/register",
  "/verify",
  "/recover",
  "/reset",
  "/organizations",
  "/buildings",
  "/buildings/$id",
  "/dashboard",
  "/insights",
  "/notifications",
  "/inspections",
  "/inspections/$id",
  "/orders",
  "/orders/$id",
  "/reports",
  "/reports/$id",
  "/team",
  "/subscription",
  "/settings",
].map((path) =>
  createRoute({ getParentRoute: () => root, path, component: Page }),
);
const router = createRouter({
  routeTree: root.addChildren(routes),
  defaultNotFoundComponent: () => <Link href="/">Volver a COTA</Link>,
});
setNavigation((href, replace) => {
  void router.navigate({ href, replace });
});
createRoot(document.getElementById("root")!).render(
  <QueryClientProvider client={client}>
    <RouterProvider router={router} />
  </QueryClientProvider>,
);

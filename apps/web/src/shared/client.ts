import { QueryClient, useQuery } from "@tanstack/react-query";
import { useSyncExternalStore } from "react";
import { go, internalPath } from "./navigation";
import type { paths } from "../generated/http";
export type Person = { id: string; email: string; active_org: string | null };
export type Company = {
  id: string;
  name: string;
  roles: string[];
  timezone: string;
  plan: string;
};
export type Row = {
  id: string;
  version: number;
  name: string;
  kind: string;
  code: string;
  archived: boolean;
};
export type Sector = Row & { parent_id: string | null };
export type Building = Row & { address: string; location?: string };
export type Visit = {
  id: string;
  scope: string;
  captured_at: string;
  state: string;
  building_id: string;
  photos?: number;
  videos?: number;
  sector_ids?: string[];
};
export type Media = {
  id: string;
  sector_id: string | null;
  name: string;
  size: number;
  mime: string;
  sha256: string;
};
export const client = new QueryClient({
  defaultOptions: {
    queries: { retry: false, staleTime: 3000, refetchOnWindowFocus: true },
  },
});
export const base = "/api/v1";
export const channel = new BroadcastChannel("cota-context");
let contextVersion = 0;
const subscribers = new Set<() => void>();
function subscribe(listener: () => void) {
  subscribers.add(listener);
  return () => {
    subscribers.delete(listener);
  };
}
export function useContextVersion() {
  return useSyncExternalStore(subscribe, () => contextVersion);
}
function notifyContext() {
  contextVersion++;
  subscribers.forEach((listener) => listener());
}
export function organization() {
  return sessionStorage.getItem("company") || "";
}
export function clear() {
  client.clear();
  sessionStorage.removeItem("company");
  notifyContext();
}
export function change(id = "", path = "/organizations") {
  client.clear();
  sessionStorage.removeItem("company");
  if (id) sessionStorage.setItem("company", id);
  channel.postMessage("refresh");
  notifyContext();
  go(path, true);
}
channel.onmessage = () => {
  clear();
  go("/organizations", true);
};
export function adoptOrganization(id: string) {
  sessionStorage.setItem("company", id);
  notifyContext();
}
export class Problem extends Error {
  constructor(
    public status: number,
    msg: string,
  ) {
    super(msg);
  }
}
export async function request(
  path: string,
  body?: unknown,
  method = body === undefined ? "GET" : "POST",
  extra: Record<string, string> = {},
  org = organization(),
) {
  const version = contextVersion;
  const headers: Record<string, string> = { "X-Organization": org, ...extra };
  if (body !== undefined) {
    const res = await fetch(base + "/auth/csrf");
    if (!res.ok)
      throw new Problem(res.status, "No se pudo iniciar la operación.");
    headers["X-CSRF-Token"] = (await res.json()).token;
    if (!(body instanceof Blob)) headers["Content-Type"] = "application/json";
  }
  const r = await fetch(base + path, {
    method,
    headers,
    body: body instanceof Blob ? body : JSON.stringify(body),
  });
  if (!r.ok) {
    const e = await r.json().catch(() => ({}));
    if (
      version === contextVersion &&
      ((r.status === 401 && path != "/me" && !path.startsWith("/auth/")) ||
        e.code === "organization_changed")
    ) {
      const next =
        r.status === 401
          ? internalPath(
              window.location.pathname +
                window.location.search +
                window.location.hash,
            )
          : undefined;
      clear();
      go(
        r.status === 401
          ? next
            ? "/login?next=" + encodeURIComponent(next)
            : "/login"
          : "/organizations",
        true,
      );
    }
    throw new Problem(
      r.status,
      e.message || "No se pudo completar la solicitud.",
    );
  }
  return r;
}
export async function api<T = unknown>(
  path: string,
  body?: unknown,
  version?: number,
): Promise<T> {
  return (
    await request(
      path,
      body,
      version ? "PATCH" : undefined,
      version ? { "If-Match": String(version) } : {},
    )
  ).json();
}
export function useData<T>(
  path: keyof paths | string,
  enabled = true,
  interval?: number,
) {
  return useQuery<T>({
    queryKey: [organization(), path],
    queryFn: () => api<T>(path),
    enabled,
    refetchInterval: interval,
  });
}
export const message = (e: unknown) =>
  e instanceof Problem
    ? e.message
    : "No se pudo conectar. Comprueba la conexión y vuelve a intentarlo.";
export const date = (d: string) =>
  new Date(d).toLocaleDateString("es-BO", {
    day: "numeric",
    month: "short",
    year: "numeric",
  });
export const dateTime = (d: string) =>
  date(d) +
  ", " +
  new Date(d).toLocaleTimeString("es-BO", {
    hour: "2-digit",
    minute: "2-digit",
  });
export function fields(form: HTMLFormElement) {
  return Object.fromEntries(new FormData(form)) as Record<string, string>;
}
export const manage = (roles: string[]) =>
  roles.includes("owner") || roles.includes("admin");
export function canEdit(roles: string[]) {
  return manage(roles) || roles.includes("analyst");
}
export function inspect(roles: string[]) {
  return canEdit(roles) || roles.includes("inspector");
}

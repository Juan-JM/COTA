import type { ComponentPropsWithoutRef } from "react";

type Navigate = (href: string, replace?: boolean) => void;
let navigate: Navigate;

export function setNavigation(handler: Navigate) {
  navigate = handler;
}

export function go(href: string, replace = false) {
  navigate(href, replace);
}

export function internalPath(value: string | null): string | undefined {
  if (!value || !value.startsWith("/") || value.startsWith("//")) return;
  let url: URL;
  try {
    url = new URL(value, window.location.origin);
  } catch {
    return;
  }
  if (url.origin !== window.location.origin) return;
  const area = url.pathname.split("/")[1];
  if (
    ![
      "dashboard",
      "insights",
      "notifications",
      "buildings",
      "inspections",
      "orders",
      "reports",
      "team",
      "subscription",
      "settings",
    ].includes(area)
  )
    return;
  return url.pathname + url.search + url.hash;
}

export function Link({
  href,
  onClick,
  ...props
}: ComponentPropsWithoutRef<"a">) {
  return (
    <a
      {...props}
      href={href}
      onClick={(event) => {
        onClick?.(event);
        if (
          !href ||
          !href.startsWith("/") ||
          href.startsWith("//") ||
          href.startsWith("/api/") ||
          props.download !== undefined ||
          (props.target && props.target !== "_self") ||
          event.defaultPrevented ||
          event.button !== 0 ||
          event.ctrlKey ||
          event.metaKey ||
          event.shiftKey ||
          event.altKey
        )
          return;
        event.preventDefault();
        go(href);
      }}
    />
  );
}

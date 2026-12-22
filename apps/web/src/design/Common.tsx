import { useContext, createContext, useEffect } from "react";
import { FinishDialog } from "./Modal";
export const DetailName = createContext<((title: string) => void) | undefined>(
  undefined,
);
import { Link } from "../shared/navigation";
import { useState, type FormEvent, type ReactNode } from "react";
import { fields, message, client } from "../shared/client";
import { ArrowRight, AlertCircle } from "lucide-react";
export function Brand() {
  return (
    <div className="brand">
      <svg
        width="32"
        height="36"
        viewBox="0 0 32 36"
        fill="none"
        stroke="currentColor"
        strokeWidth="3"
        strokeLinecap="round"
        strokeLinejoin="round"
        aria-hidden
      >
        <path d="M3 31 V14 L28 2 M11 10 V27 M20 6 V23" />
      </svg>
      COTA
    </div>
  );
}
export function Alert({ error }: { error: unknown }) {
  return error ? (
    <div role="alert" className="alert">
      <AlertCircle size={17} />
      {message(error)}
    </div>
  ) : null;
}
export function Empty({ children }: { children: ReactNode }) {
  return <div className="empty">{children}</div>;
}
export function Action({
  submit,
  label,
  children,
  success = "",
  reset = true,
  secondary = false,
  disabled = false,
}: {
  submit: (
    data: Record<string, string>,
    form: HTMLFormElement,
  ) => Promise<unknown>;
  label: string;
  children?: ReactNode;
  success?: string;
  reset?: boolean;
  secondary?: boolean;
  disabled?: boolean;
}) {
  const finish = useContext(FinishDialog);
  const [busy, set] = useState(false),
    [err, error] = useState<unknown>(),
    [done, ok] = useState(false);
  async function handle(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = e.currentTarget;
    set(true);
    error(null);
    ok(false);
    try {
      await submit(fields(form), form);
      if (reset) form.reset();
      ok(true);
      finish?.();
      await client.invalidateQueries();
    } catch (e) {
      error(e);
    } finally {
      set(false);
    }
  }
  return (
    <form onSubmit={handle} className="stack">
      {children}
      <Alert error={err} />
      {success && done && (
        <small role="status" className="success">
          {success}
        </small>
      )}
      <button
        disabled={busy || disabled}
        className={secondary ? "secondary" : ""}
      >
        {busy ? "Guardando…" : label}
      </button>
    </form>
  );
}
export function Heading({
  title,
  subtitle,
  children,
}: {
  title: string;
  subtitle: string;
  children?: ReactNode;
}) {
  const detail = useContext(DetailName);
  useEffect(() => {
    detail?.(title);
    return () => detail?.("");
  }, [detail, title]);
  return (
    <div className="heading">
      <div>
        <h1>{title}</h1>
        <p>{subtitle}</p>
      </div>
      {children}
    </div>
  );
}
export function Go({ href, children }: { href: string; children: ReactNode }) {
  return (
    <Link className="button" href={href}>
      {children}
      <ArrowRight size={16} />
    </Link>
  );
}

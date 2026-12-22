import { Link } from "../../shared/navigation";
import { useState } from "react";
import { Alert, Empty, Heading } from "../../design/Common";
import { Analysis } from "./Analysis";
import { request, useData, manage, type Company } from "../../shared/client";

type Report = {
  id: string;
  revision: number;
  version: number;
  state: "draft" | "published";
  created_at: string;
  published_at: string | null;
  pdf_sha256: string;
  csv_sha256: string;
};

type Reports = { can_create: boolean; reports: Report[] };
type PublishedVisit = {
  visit_id: string;
  scope: string;
  building_name: string;
  count: number;
  latest: Report;
};

export function ReportsPage({
  company,
  id,
}: {
  company: Company;
  id?: string;
}) {
  const visits = useData<PublishedVisit[]>("/reports", !id);
  if (id)
    return (
      <>
        <Heading title="Expediente de informes" subtitle={company.name} />
        <ReportsPanel
          path={`/visits/${id}`}
          inspector={company.roles.includes("inspector")}
        />
      </>
    );
  return (
    <>
      <Heading
        title="Informes"
        subtitle={
          manage(company.roles)
            ? "Prepara borradores desde las inspecciones cerradas y consulta aquí sus versiones."
            : "Consulta las versiones disponibles de cada inspección."
        }
      />
      <section className="panel stack">
        <Alert error={visits.error} />
        {visits.data?.length === 0 && (
          <Empty>No hay informes disponibles.</Empty>
        )}
        {visits.data?.map((visit) => (
          <Link
            className="building"
            href={`/reports/${visit.visit_id}`}
            key={visit.visit_id}
          >
            <div>
              <strong>{visit.scope}</strong>
              <p>
                {visit.building_name} · {visit.count}{" "}
                {visit.count === 1 ? "informe" : "informes"}
              </p>
            </div>
            <span className="tag">
              Revisión {visit.latest.revision} ·{" "}
              {visit.latest.state === "published" ? "Publicada" : "Borrador"}
            </span>
          </Link>
        ))}
      </section>
    </>
  );
}

export function ReportsPanel({
  path,
  inspector,
}: {
  path: string;
  inspector: boolean;
}) {
  const reports = useData<Reports>(`${path}/reports`);
  const [error, setError] = useState<unknown>(null);
  const [busy, setBusy] = useState(false);

  async function act(action: () => Promise<unknown>, refresh = true) {
    setBusy(true);
    setError(null);
    try {
      await action();
      if (refresh) await reports.refetch();
    } catch (e) {
      setError(e);
    } finally {
      setBusy(false);
    }
  }

  async function download(report: Report, format: "pdf" | "csv") {
    const response = await request(
      `/reports/${report.id}/download?format=${format}`,
    );
    const url = URL.createObjectURL(await response.blob());
    const anchor = document.createElement("a");
    anchor.href = url;
    anchor.download = `informe-r${report.revision}.${format}`;
    anchor.click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  }

  return (
    <section className="panel">
      <h2>Informes de inspección</h2>
      <Alert error={error || reports.error} />
      {inspector && reports.data?.can_create && <Analysis path={path} />}
      {inspector && reports.data?.can_create && (
        <button
          type="button"
          disabled={busy}
          onClick={() => act(() => request(`${path}/reports`, {}, "POST"))}
        >
          Generar informe PDF y CSV
        </button>
      )}
      {reports.isLoading && <p>Cargando informes…</p>}
      {reports.data && !reports.data.reports.length && (
        <Empty>No hay informes disponibles.</Empty>
      )}
      {reports.data?.reports.map((report) => (
        <article key={report.id}>
          <h3>
            Revisión {report.revision} ·{" "}
            {report.state === "published" ? "Publicada" : "Borrador"}
          </h3>
          <p>
            {new Date(report.published_at || report.created_at).toLocaleString(
              "es",
            )}
          </p>
          <div>
            <button
              type="button"
              disabled={busy}
              onClick={() => act(() => download(report, "pdf"), false)}
            >
              Descargar PDF
            </button>
            <button
              type="button"
              disabled={busy}
              onClick={() => act(() => download(report, "csv"), false)}
            >
              Descargar CSV
            </button>
            {inspector && report.state === "draft" && (
              <button
                type="button"
                disabled={
                  busy ||
                  report.id !== reports.data?.reports[0]?.id ||
                  !reports.data?.can_create
                }
                onClick={() =>
                  act(() =>
                    request(`/reports/${report.id}/approve`, {}, "POST", {
                      "If-Match": String(report.version),
                    }),
                  )
                }
              >
                Aprobar y publicar
              </button>
            )}
          </div>
        </article>
      ))}
    </section>
  );
}

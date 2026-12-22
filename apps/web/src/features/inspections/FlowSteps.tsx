const steps = [
  "Subir capturas",
  "Analizar",
  "Revisar hallazgos",
  "Cerrar inspección",
  "Informe y órdenes",
];

const guide: Record<string, [number, string]> = {
  draft: [
    0,
    "Sube todas las fotos o videos de esta visita con «Añadir captura». Puedes elegir varios archivos a la vez.",
  ],
  ready: [1, "Las capturas están cargadas. Inicia el análisis."],
  processing: [1, "Se está analizando. Puedes esperar aquí o volver más tarde."],
  reviewable: [
    2,
    "Los hallazgos de la IA ya están incluidos: quita con ✕ los incorrectos y añade a mano los que falten. Después cierra la inspección más abajo.",
  ],
  approved: [4, "Genera el informe en PDF y asigna las órdenes de mantenimiento."],
  partial: [4, "Genera el informe en PDF y asigna las órdenes de mantenimiento."],
};

export function FlowSteps({ state }: { state: string }) {
  const [current, next] = guide[state] ?? guide.draft;
  return (
    <section className="flow-steps" aria-label="Pasos de la inspección">
      <ol>
        {steps.map((step, index) => (
          <li
            key={step}
            data-state={
              index < current ? "done" : index === current ? "current" : "next"
            }
            aria-current={index === current ? "step" : undefined}
          >
            <span>{index + 1}</span>
            {step}
          </li>
        ))}
      </ol>
      <p>
        <strong>Qué hacer ahora:</strong> {next}
      </p>
    </section>
  );
}

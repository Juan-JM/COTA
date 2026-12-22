/**
 * Guía de uso que consulta el tutor. Cada tema responde una tarea o un concepto
 * y, si corresponde, lo recorre en pantalla. Al cambiar un texto de botón en la
 * aplicación, actualizar aquí su `label`.
 */

export type Screen =
  | "dashboard"
  | "insights"
  | "buildings"
  | "building"
  | "inspections"
  | "inspection"
  | "orders"
  | "order"
  | "reports"
  | "report"
  | "notifications"
  | "team"
  | "subscription"
  | "settings"
  | "profile"
  | "login"
  | "register"
  | "recover";

/** Permiso que exige la tarea, con los mismos criterios que la aplicación. */
export type Need = "edit" | "inspect" | "inspector" | "manage" | "orders" | "assign";

export type Step = {
  say: string;
  /** Selector CSS del elemento que se señala. */
  target?: string;
  /** Texto visible del botón, campo o enlace que se señala. */
  label?: string;
  /** Ruta donde vive el elemento; el tutor va allí si hace falta. */
  path?: string;
};

export type Topic = {
  id: string;
  title: string;
  /** Otras formas de preguntar lo mismo. */
  ask: string[];
  answer: string;
  steps?: Step[];
  need?: Need;
  /** Pantallas donde se sugiere este tema. */
  screens?: Screen[];
};

const menu = (path: string, say: string): Step => ({
  say,
  target: `#main-menu a[href="${path}"]`,
});

const toInspections = menu("/inspections", "Entra en «Inspecciones» desde el menú.");
const openVisit = (say = "Abre la visita con la que vas a trabajar."): Step => ({
  say,
  target: "main a[href^='/inspections/']",
  path: "/inspections",
});

export const topics: Topic[] = [
  {
    id: "intro",
    title: "¿Para qué sirve COTA?",
    ask: [
      "qué es cota",
      "para qué sirve esta aplicación",
      "qué hace este sistema",
      "cómo funciona el programa",
    ],
    answer:
      "COTA sirve para inspeccionar fachadas y exteriores con fotos y videos. Registras tus inmuebles, haces una visita, revisas los daños que sugiere la IA, generas el informe y das seguimiento a las reparaciones.",
    screens: ["dashboard", "login"],
  },
  {
    id: "start",
    title: "¿Por dónde empiezo?",
    ask: [
      "cómo empiezo",
      "enséñame a usar la aplicación",
      "soy nuevo y no sé qué hacer",
      "guíame paso a paso",
      "tutorial completo",
      "recorrido general",
      "cuál es el flujo de trabajo",
    ],
    answer:
      "El trabajo va en orden: inmueble, inspección, capturas, revisión, cierre, informe y órdenes. Te muestro dónde está cada cosa.",
    steps: [
      menu("/buildings", "1. En «Inmuebles» registras cada edificio y sus sectores exteriores."),
      menu("/inspections", "2. En «Inspecciones» creas la visita, subes fotos o videos y revisas los daños."),
      menu("/reports", "3. En «Informes» descargas el PDF y el CSV de cada visita cerrada."),
      menu("/orders", "4. En «Órdenes» asignas reparaciones y compruebas que quedaron hechas."),
      menu("/dashboard", "5. En «Panel» ves el estado general, las tendencias y el pronóstico."),
    ],
    screens: ["dashboard", "buildings"],
  },
  {
    id: "building-new",
    title: "¿Cómo registro un inmueble?",
    ask: [
      "registrar un edificio",
      "crear un inmueble",
      "añadir una propiedad",
      "dar de alta un edificio nuevo",
    ],
    need: "edit",
    answer: "Los inmuebles se registran desde «Inmuebles». Solo el nombre es obligatorio.",
    steps: [
      menu("/buildings", "Entra en «Inmuebles» desde el menú."),
      { say: "Pulsa «Registrar inmueble».", label: "Registrar inmueble", path: "/buildings" },
      { say: "Escribe el nombre del edificio.", target: ".work-dialog input[name=name]" },
      {
        say: "La dirección y la ubicación son opcionales. Cuando termines pulsa «Guardar inmueble».",
        label: "Guardar inmueble",
      },
    ],
    screens: ["buildings", "dashboard"],
  },
  {
    id: "sector-new",
    title: "¿Cómo añado un sector?",
    ask: [
      "crear un sector",
      "agregar una fachada al edificio",
      "registrar la azotea o la escalera",
      "dividir el inmueble en partes",
    ],
    need: "edit",
    answer:
      "Un sector es una parte del edificio que se inspecciona por separado: una fachada, la escalera o la azotea.",
    steps: [
      menu("/buildings", "Entra en «Inmuebles»."),
      { say: "Abre el inmueble.", target: "main a[href^='/buildings/']", path: "/buildings" },
      { say: "Pulsa «Añadir sector».", label: "Añadir sector" },
      { say: "Elige o escribe el nombre del sector.", target: ".work-dialog input[name=name]" },
      { say: "Pulsa «Guardar sector».", label: "Guardar sector" },
    ],
    screens: ["building"],
  },
  {
    id: "building-edit",
    title: "¿Cómo edito los datos de un inmueble?",
    ask: [
      "cambiar la dirección del edificio",
      "modificar el nombre del inmueble",
      "poner la ubicación en el mapa",
      "archivar un inmueble",
      "eliminar un edificio",
    ],
    need: "edit",
    answer:
      "Abre el inmueble y pulsa «Editar datos». Allí cambias nombre, dirección y ubicación, y puedes archivarlo. Archivar conserva el historial; no se borra.",
    steps: [
      menu("/buildings", "Entra en «Inmuebles»."),
      { say: "Abre el inmueble.", target: "main a[href^='/buildings/']", path: "/buildings" },
      { say: "Pulsa «Editar datos».", label: "Editar datos" },
    ],
    screens: ["building"],
  },
  {
    id: "inspection-new",
    title: "¿Cómo creo una inspección?",
    ask: [
      "nueva inspección",
      "crear una visita",
      "empezar a inspeccionar un edificio",
      "programar una revisión de fachada",
    ],
    need: "inspect",
    answer: "Una inspección es una visita a un inmueble. Primero debe existir el inmueble con un sector.",
    steps: [
      toInspections,
      { say: "Pulsa «Nueva inspección».", label: "Nueva inspección", path: "/inspections" },
      { say: "Elige el inmueble.", target: ".work-dialog select, main select[required]" },
      {
        say: "Marca los sectores que vas a revisar y confirma con el botón de abajo.",
        target: ".work-dialog form button:not([type=button]), main fieldset",
      },
    ],
    screens: ["inspections", "building"],
  },
  {
    id: "upload",
    title: "¿Cómo subo fotos o videos?",
    ask: [
      "añadir captura",
      "cargar imágenes",
      "importar un video del dron",
      "adjuntar fotografías a la inspección",
      "subir archivos",
    ],
    need: "inspect",
    answer:
      "Dentro de la inspección, «Añadir captura». Selecciona todos los archivos de una vez: después del análisis no se pueden añadir más a esa visita. Admite JPG, PNG, MP4, MOV y WEBM.",
    steps: [
      toInspections,
      openVisit("Abre la visita que todavía está sin analizar."),
      { say: "Pulsa «Añadir captura».", label: "Añadir captura" },
      { say: "Elige todas las fotos y videos.", target: ".work-dialog input[type=file]" },
      {
        say: "Indica el sector y el autor, confirma el permiso de uso y pulsa «Importar archivo».",
        label: "Importar archivo",
      },
    ],
    screens: ["inspection", "inspections"],
  },
  {
    id: "analyze",
    title: "¿Cómo analizo las capturas?",
    ask: [
      "detectar daños",
      "iniciar el análisis con ia",
      "buscar fisuras automáticamente",
      "cuánto tarda el análisis",
      "cancelar o reintentar el análisis",
    ],
    need: "inspect",
    answer:
      "Si dejaste marcado «Analizar al terminar la carga», empieza solo. Si no, pulsa «Analizar capturas» dentro de la inspección. Puedes salir y volver mientras trabaja.",
    steps: [
      toInspections,
      openVisit(),
      { say: "Pulsa «Analizar capturas» y espera a que termine.", label: "Analizar capturas" },
    ],
    screens: ["inspection"],
  },
  {
    id: "review",
    title: "¿Cómo reviso los daños detectados?",
    ask: [
      "revisar hallazgos",
      "quitar una detección incorrecta",
      "descartar un falso positivo",
      "la ia marcó algo que no es un daño",
      "desmarcar un hallazgo",
      "filtrar por tipo de daño",
    ],
    need: "inspector",
    answer:
      "Cada hallazgo tiene una casilla. Los marcados van al informe: desmarca los que no correspondan. Pulsa uno de la lista para verlo sobre la imagen.",
    steps: [
      toInspections,
      openVisit("Abre una visita en estado «Para revisión»."),
      { say: "Con estos botones filtras por tipo de daño.", target: ".damage-choices" },
      {
        say: "En la lista, desmarca lo incorrecto y pulsa un hallazgo para ubicarlo en la imagen.",
        target: ".finding-list",
      },
    ],
    screens: ["inspection"],
  },
  {
    id: "annotate",
    title: "¿Cómo marco un daño a mano?",
    ask: [
      "anotar una zona",
      "añadir un hallazgo que la ia no vio",
      "dibujar un recuadro sobre la foto",
      "seleccionar área",
      "agregar observación manual",
    ],
    need: "inspector",
    answer:
      "Pulsa «Seleccionar área», arrastra sobre la imagen alrededor del daño y luego «Anotar zona». Escribe lo observado y guarda.",
    steps: [
      toInspections,
      openVisit("Abre una visita en estado «Para revisión»."),
      { say: "Pulsa «Seleccionar área».", label: "Seleccionar área" },
      {
        say: "Arrastra sobre la imagen para marcar la zona. Después aparece «Anotar zona».",
        label: "Anotar zona",
      },
    ],
    screens: ["inspection"],
  },
  {
    id: "zoom",
    title: "¿Cómo amplío la imagen o avanzo el video?",
    ask: [
      "hacer zoom",
      "acercar la foto",
      "ver el video cuadro por cuadro",
      "lupa para ver el detalle",
      "pantalla completa",
      "ocultar máscaras y recuadros",
    ],
    answer:
      "Usa «Acercar» y «Alejar» para ampliar y «Desplazar» para moverte. En video hay cuadro anterior y siguiente. También puedes activar u ocultar las máscaras y recuadros.",
    steps: [
      { say: "Con estos controles acercas y alejas el original.", target: "[aria-label='Acercar']" },
    ],
    screens: ["inspection"],
  },
  {
    id: "close-visit",
    title: "¿Cómo cierro la inspección?",
    ask: [
      "aprobar la visita",
      "terminar la revisión",
      "finalizar inspección",
      "confirmar los hallazgos",
    ],
    need: "inspector",
    answer:
      "Cuando la lista esté correcta, baja a «Cerrar inspección». Todo lo marcado queda confirmado y entra al informe.",
    steps: [
      toInspections,
      openVisit("Abre la visita que ya revisaste."),
      { say: "Revisa el resumen y pulsa «Cerrar inspección».", label: "Cerrar inspección" },
    ],
    screens: ["inspection"],
  },
  {
    id: "reopen",
    title: "¿Cómo reabro una inspección cerrada?",
    ask: ["corregir una inspección ya aprobada", "cambiar hallazgos después de cerrar", "reabrir visita"],
    need: "inspector",
    answer:
      "En la inspección cerrada usa «Reabrir inspección» e indica el motivo. Queda registrado en el historial.",
    steps: [
      toInspections,
      openVisit("Abre la visita cerrada."),
      { say: "Pulsa «Reabrir inspección».", label: "Reabrir inspección" },
    ],
    screens: ["inspection"],
  },
  {
    id: "report",
    title: "¿Cómo genero y descargo el informe?",
    ask: [
      "generar pdf",
      "descargar csv",
      "crear el reporte de la inspección",
      "publicar el informe",
      "exportar resultados",
    ],
    answer:
      "Primero cierra la inspección. Luego, al final de la misma página, «Generar informe PDF y CSV», descarga y, si corresponde, «Aprobar y publicar». Las versiones publicadas también están en «Informes».",
    steps: [
      toInspections,
      openVisit("Abre una visita ya cerrada."),
      { say: "Pulsa «Generar informe PDF y CSV».", label: "Generar informe PDF y CSV" },
      { say: "Descarga el PDF desde aquí.", label: "Descargar PDF" },
    ],
    screens: ["inspection", "reports", "report"],
  },
  {
    id: "report-ai",
    title: "¿Cómo redacto el análisis del informe con IA?",
    ask: [
      "redactar con ia",
      "escribir el resumen del informe",
      "añadir observaciones del inspector",
      "recomendaciones en el informe",
    ],
    need: "inspector",
    answer:
      "En la inspección cerrada, «Análisis para el informe»: «Redactar con IA», corrige el texto, añade tus observaciones y «Guardar cambios». Necesita LM Studio abierto; también puedes escribir solo las observaciones.",
    steps: [
      toInspections,
      openVisit("Abre una visita ya cerrada."),
      { say: "Pulsa «Redactar con IA».", label: "Redactar con IA" },
      { say: "Corrige lo que haga falta y guarda.", label: "Guardar cambios" },
    ],
    screens: ["inspection"],
  },
  {
    id: "order-new",
    title: "¿Cómo creo una orden de mantenimiento?",
    ask: [
      "asignar una reparación",
      "mandar a arreglar un daño",
      "crear orden de trabajo",
      "poner responsable y fecha de vencimiento",
    ],
    need: "assign",
    answer:
      "Las órdenes salen de una inspección cerrada con hallazgos. Eliges responsable, fecha límite e indicaciones.",
    steps: [
      toInspections,
      openVisit("Abre una visita ya cerrada."),
      { say: "Pulsa «Crear orden de mantenimiento».", label: "Crear orden de mantenimiento" },
      { say: "Elige el responsable, la fecha y asigna la orden.", label: "Asignar orden" },
    ],
    screens: ["inspection", "orders"],
  },
  {
    id: "order-work",
    title: "¿Cómo registro que hice una reparación?",
    ask: [
      "adjuntar evidencia de ejecución",
      "registrar intervención",
      "completar mi orden",
      "subir foto del trabajo terminado",
    ],
    need: "orders",
    answer:
      "Abre tu orden y en cada hallazgo usa «Adjuntar evidencia»: fecha, descripción y la foto o video del resultado. Luego un inspector la revisa.",
    steps: [
      menu("/orders", "Entra en «Órdenes»."),
      { say: "Abre tu orden.", target: "main a[href^='/orders/']", path: "/orders" },
      { say: "Pulsa «Adjuntar evidencia» en el hallazgo reparado.", label: "Adjuntar evidencia" },
    ],
    screens: ["orders", "order"],
  },
  {
    id: "order-check",
    title: "¿Cómo apruebo o devuelvo una reparación?",
    ask: [
      "verificar el cierre de una orden",
      "revisar la evidencia del técnico",
      "rechazar un trabajo",
      "cerrar la orden",
    ],
    need: "inspector",
    answer:
      "En la orden, compara «Antes» y «Después». En «Decisión del inspector» aprueba o devuelve con un comentario. La orden se cierra cuando todo queda aprobado.",
    steps: [
      menu("/orders", "Entra en «Órdenes»."),
      { say: "Abre una orden pendiente de verificación.", target: "main a[href^='/orders/']", path: "/orders" },
      { say: "Compara y registra tu decisión aquí.", label: "Registrar decisión" },
    ],
    screens: ["order"],
  },
  {
    id: "compare",
    title: "¿Cómo comparo dos visitas?",
    ask: [
      "comparar inspecciones",
      "antes y después",
      "ver si el daño empeoró",
      "evolución de una fisura",
    ],
    answer:
      "En «Panel», pestaña «Tendencias», la sección «Comparación de visitas» muestra los hallazgos comparables entre visitas del mismo inmueble.",
    steps: [
      { say: "Entra en «Tendencias».", target: "a[href='/insights']", path: "/dashboard" },
      { say: "Abre «Comparación de visitas».", label: "Comparación de visitas", path: "/insights" },
    ],
    screens: ["insights", "orders"],
  },
  {
    id: "dashboard",
    title: "¿Qué muestra el panel?",
    ask: [
      "ver indicadores",
      "resumen general",
      "cuántos hallazgos abiertos hay",
      "órdenes vencidas",
      "filtrar por fechas en el panel",
      "gráficos y estadísticas",
    ],
    answer:
      "El panel resume inmuebles, visitas, hallazgos abiertos, atención prioritaria y órdenes vencidas. Pulsa una cifra para ver su detalle y usa «Filtrar indicadores» para acotar.",
    steps: [
      menu("/dashboard", "Entra en «Panel»."),
      { say: "Aquí filtras por inmueble, fechas, clase o prioridad.", label: "Filtrar indicadores", path: "/dashboard" },
    ],
    screens: ["dashboard"],
  },
  {
    id: "forecast",
    title: "¿Cómo veo el pronóstico de riesgo?",
    ask: [
      "riesgo de la fachada",
      "predicción de daños",
      "qué edificio revisar primero",
      "tendencias y próximas revisiones",
      "completar datos para el pronóstico",
    ],
    answer:
      "En «Tendencias», pestaña «Riesgo». Es una prioridad orientativa de revisión, no una fecha de fallo. Mejora si completas año, pisos y materiales en la ficha del inmueble.",
    steps: [
      { say: "Entra en «Tendencias».", target: "a[href='/insights']", path: "/dashboard" },
      { say: "La pestaña «Riesgo» muestra el pronóstico.", label: "Riesgo", path: "/insights" },
    ],
    screens: ["insights", "building"],
  },
  {
    id: "notifications",
    title: "¿Dónde veo los avisos?",
    ask: ["notificaciones", "campana", "alertas de vencimiento", "marcar como leído"],
    answer:
      "La campana de arriba muestra tus avisos: trabajos, vencimientos e intervenciones. Cada uno te lleva a donde hay que actuar.",
    steps: [{ say: "Aquí están tus avisos.", target: "header a[href='/notifications']" }],
    screens: ["notifications", "dashboard"],
  },
  {
    id: "invite",
    title: "¿Cómo invito a un miembro?",
    ask: [
      "invitar un usuario",
      "añadir un usuario a mi empresa",
      "agregar un técnico o inspector",
      "enviar invitación",
      "cambiar roles y permisos",
      "quitar el acceso a alguien",
    ],
    need: "manage",
    answer:
      "En «Administración», «Miembros»: «Invitar a un miembro» con su correo y rol. Para cambiar o retirar el acceso usa «Editar acceso».",
    steps: [
      { say: "Entra en «Miembros».", target: "a[href='/team']", path: "/settings" },
      { say: "Pulsa «Invitar a un miembro».", label: "Invitar a un miembro", path: "/team" },
      { say: "Escribe su correo y marca los roles.", target: ".work-dialog input[name=email]" },
      { say: "Pulsa «Crear invitación».", label: "Crear invitación" },
    ],
    screens: ["team", "settings"],
  },
  {
    id: "roles",
    title: "¿Qué puede hacer cada rol?",
    ask: ["qué es un inspector", "diferencia entre roles", "permisos", "por qué no veo un botón"],
    answer:
      "Propietario y administrador gestionan todo y los miembros. El analista registra inmuebles e inspecciones. El inspector revisa, cierra y verifica reparaciones. Mantenimiento atiende sus órdenes. Si no ves un botón, puede ser por tu rol.",
    screens: ["team"],
  },
  {
    id: "plan",
    title: "¿Cómo funciona la suscripción?",
    ask: ["cambiar de plan", "cuánto cuesta", "límite de inmuebles", "pagar la suscripción"],
    answer:
      "Los planes son una simulación: no hay cobros ni tarjetas. Ves tu uso y puedes simular un cambio sin perder datos ni acceso.",
    steps: [{ say: "Aquí ves tu plan y el uso actual.", target: "header a[href='/subscription']" }],
    screens: ["subscription"],
  },
  {
    id: "settings",
    title: "¿Dónde está la configuración?",
    ask: [
      "cambiar la zona horaria",
      "nombre de la empresa",
      "sesiones abiertas",
      "auditoría",
      "exportar la actividad",
    ],
    answer:
      "En «Administración», «Configuración»: identidad de la empresa, zona horaria, sesiones activas y auditoría exportable.",
    steps: [{ say: "Entra en «Administración».", target: "#main-menu a[href='/team'], #main-menu a[href='/subscription'], #main-menu a[href='/settings']" }],
    screens: ["settings"],
  },
  {
    id: "logout",
    title: "¿Cómo cierro sesión?",
    ask: ["salir de mi cuenta", "cambiar de usuario", "desconectarme"],
    answer: "Abajo en el menú está «Cerrar sesión».",
    steps: [{ say: "Pulsa aquí para salir.", target: "#main-menu .bottom button" }],
  },
  {
    id: "concept-finding",
    title: "¿Qué es un hallazgo?",
    ask: ["qué significa candidato", "qué es una observación confirmada", "qué tipos de daño detecta"],
    answer:
      "Un hallazgo es una señal visible sobre una captura: fisura, desprendimiento, mancha, moho, pintura, vidrio, óxido, elemento suelto o vegetación. La IA solo sugiere; el inspector decide. No es un diagnóstico estructural.",
    screens: ["inspection"],
  },
  {
    id: "concept-metrics",
    title: "¿Qué significan cobertura y recurrencia?",
    ask: ["qué es cobertura evaluable", "qué es recurrencia", "qué es atención prioritaria"],
    answer:
      "Cobertura evaluable es la parte prevista que tiene imágenes aptas para revisar. Recurrencia son los casos que volvieron a aparecer tras cerrarse. Atención prioritaria son los casos abiertos con prioridad alta o urgente.",
    screens: ["dashboard"],
  },
  {
    id: "capture-tips",
    title: "¿Cómo tomo buenas capturas?",
    ask: ["consejos para las fotos", "por qué dice nitidez insuficiente", "calidad de las imágenes", "exposición insuficiente"],
    answer:
      "Toma las fotos con buena luz, de frente y enfocadas, con algo de solape entre ellas. En video muévete despacio. Lo borroso u oscuro se marca como no apto. Para medir haría falta una referencia de escala.",
    screens: ["inspection", "inspections"],
  },
  {
    id: "login",
    title: "¿Cómo entro a mi cuenta?",
    ask: ["iniciar sesión", "no puedo ingresar", "acceder al sistema"],
    answer: "Escribe tu correo y contraseña y pulsa «Iniciar sesión».",
    steps: [
      { say: "Tu correo.", target: "input[type=email]", path: "/login" },
      { say: "Tu contraseña.", target: "input[type=password]" },
    ],
    screens: ["login"],
  },
  {
    id: "signup",
    title: "¿Cómo creo una cuenta?",
    ask: ["registrarme", "crear usuario nuevo", "tengo una invitación de mi empresa"],
    answer:
      "Pulsa «Crear cuenta», escribe correo, una contraseña de al menos 10 caracteres y tu empresa. Si te invitaron, marca «Tengo una invitación de mi empresa».",
    steps: [{ say: "Completa estos datos.", target: "main form, form", path: "/register" }],
    screens: ["login", "register"],
  },
  {
    id: "recover",
    title: "Olvidé mi contraseña",
    ask: ["recuperar contraseña", "cambiar mi clave", "no recuerdo la contraseña"],
    answer:
      "En el acceso usa «Olvidé mi contraseña». En esta instalación local el código llega al buzón de desarrollo y caduca en 30 minutos.",
    steps: [{ say: "Escribe tu correo y pide el código.", target: "form", path: "/recover" }],
    screens: ["login", "recover"],
  },
];

/** Qué hay en cada pantalla, para «¿qué puedo hacer aquí?». */
export const screens: Record<Screen, { name: string; about: string; tour: Step[] }> = {
  dashboard: {
    name: "Panel",
    about: "el resumen de tu cartera: indicadores, evolución y actividad",
    tour: [
      { say: "Filtra por inmueble, fechas o prioridad.", label: "Filtrar indicadores" },
      { say: "Pasa a las tendencias y el pronóstico.", target: "main a[href='/insights']" },
    ],
  },
  insights: {
    name: "Tendencias",
    about: "el pronóstico de riesgo, la evolución y la comparación de visitas",
    tour: [{ say: "Cambia de vista con estas pestañas.", target: "[role=tablist]" }],
  },
  buildings: {
    name: "Inmuebles",
    about: "la lista de edificios de tu empresa",
    tour: [
      { say: "Registra un edificio nuevo.", label: "Registrar inmueble" },
      { say: "Búscalo por nombre, código o tipo.", target: "[aria-label='Buscar inmueble']" },
      { say: "Abre uno para ver su ficha.", target: "main a[href^='/buildings/']" },
    ],
  },
  building: {
    name: "Ficha del inmueble",
    about: "los datos, sectores e historial de un edificio",
    tour: [
      { say: "Corrige nombre, dirección o ubicación.", label: "Editar datos" },
      { say: "Completa los datos que usa el pronóstico.", label: "Completar datos" },
      { say: "Define las partes que se inspeccionan.", label: "Añadir sector" },
      { say: "Empieza una visita de este inmueble.", label: "Nueva inspección" },
    ],
  },
  inspections: {
    name: "Inspecciones",
    about: "las visitas y su estado",
    tour: [
      { say: "Crea una visita nueva.", label: "Nueva inspección" },
      { say: "Busca o filtra las visitas.", target: ".visit-filters" },
      { say: "Abre una para trabajarla.", target: "main a[href^='/inspections/']" },
    ],
  },
  inspection: {
    name: "Inspección",
    about: "el trabajo de una visita: capturas, revisión, cierre e informe",
    tour: [
      { say: "Aquí ves en qué paso vas y qué toca hacer.", target: ".flow-steps" },
      { say: "Sube las fotos y videos.", label: "Añadir captura" },
      { say: "El visor muestra los originales y los daños.", target: "[aria-label='Visor de detección de daños']" },
      { say: "Marca lo que va al informe.", target: ".finding-list" },
      { say: "Cierra la visita cuando termines.", label: "Cerrar inspección" },
      { say: "Genera el informe.", label: "Generar informe PDF y CSV" },
    ],
  },
  orders: {
    name: "Órdenes",
    about: "las órdenes de mantenimiento, primero las que vencen antes",
    tour: [{ say: "Abre una orden para ver qué falta.", target: "main a[href^='/orders/']" }],
  },
  order: {
    name: "Orden de mantenimiento",
    about: "los hallazgos a reparar, su evidencia y la aprobación",
    tour: [
      { say: "Sube la evidencia del trabajo.", label: "Adjuntar evidencia" },
      { say: "El inspector decide aquí.", label: "Registrar decisión" },
    ],
  },
  reports: {
    name: "Informes",
    about: "las versiones de informe de cada inspección",
    tour: [{ say: "Abre un expediente para descargarlo.", target: "main a[href^='/reports/']" }],
  },
  report: {
    name: "Expediente de informes",
    about: "las versiones de un informe",
    tour: [{ say: "Descarga el PDF.", label: "Descargar PDF" }],
  },
  notifications: {
    name: "Avisos",
    about: "la actividad que requiere tu atención",
    tour: [{ say: "Muestra solo lo pendiente.", label: "Solo sin leer" }],
  },
  team: {
    name: "Miembros",
    about: "las personas de tu empresa y sus roles",
    tour: [{ say: "Suma a alguien a la empresa.", label: "Invitar a un miembro" }],
  },
  subscription: {
    name: "Suscripción",
    about: "el plan simulado y su uso, sin cobros",
    tour: [{ say: "Tu uso actual frente a los límites.", target: "main progress" }],
  },
  settings: {
    name: "Configuración",
    about: "la empresa, tus sesiones y la auditoría",
    tour: [
      { say: "Cambia nombre o zona horaria.", label: "Guardar configuración" },
      { say: "Exporta la actividad registrada.", label: "Exportar auditoría CSV" },
    ],
  },
  profile: {
    name: "Mi perfil",
    about: "la vinculación de tu cuenta con una empresa",
    tour: [{ say: "Escribe el nombre de tu empresa o el código de invitación.", target: "main form" }],
  },
  login: {
    name: "Acceso",
    about: "la entrada a tu cuenta",
    tour: [{ say: "Ingresa tus datos.", target: "form" }],
  },
  register: {
    name: "Crear cuenta",
    about: "el registro de una cuenta nueva",
    tour: [{ say: "Completa tus datos.", target: "form" }],
  },
  recover: {
    name: "Recuperar acceso",
    about: "la recuperación de la contraseña",
    tour: [{ say: "Pide el código con tu correo.", target: "form" }],
  },
};

export function screenOf(page: string, id?: string): Screen {
  if (page === "buildings") return id ? "building" : "buildings";
  if (page === "inspections") return id && id !== "new" ? "inspection" : "inspections";
  if (page === "orders") return id ? "order" : "orders";
  if (page === "reports") return id ? "report" : "reports";
  if (page === "verify" || page === "reset") return "recover";
  return page in screens ? (page as Screen) : "dashboard";
}

export function allowed(need: Need | undefined, roles: string[]) {
  if (!need) return true;
  const any = (...list: string[]) => list.some((role) => roles.includes(role));
  if (need === "manage") return any("owner", "admin");
  if (need === "edit") return any("owner", "admin", "analyst");
  if (need === "inspect") return any("owner", "admin", "analyst", "inspector");
  if (need === "inspector") return any("inspector");
  if (need === "assign") return any("owner", "admin", "inspector");
  return any("owner", "admin", "inspector", "maintenance");
}

export const needText: Record<Need, string> = {
  manage: "propietario o administrador",
  edit: "propietario, administrador o analista",
  inspect: "propietario, administrador, analista o inspector",
  inspector: "inspector",
  assign: "propietario, administrador o inspector",
  orders: "mantenimiento, inspector o administración",
};

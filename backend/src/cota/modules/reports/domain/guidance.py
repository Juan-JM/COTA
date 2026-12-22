"""Texto orientativo por tipo de daño visible. No sustituye la evaluación del técnico."""

GUIDANCE = {
    "crack": (
        "Fisura visible",
        "Línea de rotura en el acabado o en el muro. Puede permitir la entrada de agua y crecer con el tiempo.",
        "Medir su ancho y longitud en sitio, marcar sus extremos y volver a revisarla. "
        "Pedir evaluación técnica si atraviesa el muro, es diagonal o aumenta.",
    ),
    "surface_loss": (
        "Desprendimiento de revestimiento",
        "Falta o separación de enlucido, pintura gruesa o cerámica. Deja el soporte expuesto y puede caer material.",
        "Restringir el paso bajo la zona si hay piezas sueltas, retirar el material inestable y reponer el revestimiento.",
    ),
    "stain": (
        "Mancha o humedad",
        "Cambio de color que suele relacionarse con agua, suciedad o sales. La foto no permite confirmar la causa.",
        "Revisar bajantes, sellos y remates superiores. Comprobar humedad en sitio antes de limpiar o pintar.",
    ),
    "mold": (
        "Moho o algas",
        "Crecimiento biológico que indica humedad persistente y deteriora el acabado.",
        "Eliminar la fuente de humedad, limpiar con producto biocida y aplicar protección.",
    ),
    "paint": (
        "Pintura deteriorada",
        "Pintura descascarada, ampollada o decolorada. El muro queda menos protegido frente al agua.",
        "Raspar, reparar el soporte, aplicar sellador y repintar con pintura para exteriores.",
    ),
    "glass": (
        "Vidrio o ventana dañada",
        "Vidrios rotos o ausentes y marcos dañados. Hay riesgo de cortes, caída de fragmentos e ingreso de agua.",
        "Señalizar la zona inferior, retirar fragmentos sueltos y reponer vidrio, marco y sellos.",
    ),
    "corrosion": (
        "Óxido o corrosión",
        "Metal oxidado en escaleras, barandas, tuberías o marcos. Puede perder resistencia con el tiempo.",
        "Revisar en sitio la pérdida de material y las uniones, limpiar el óxido y aplicar protección anticorrosiva.",
    ),
    "loose": (
        "Elemento suelto o roto",
        "Pieza, chapa, malla o accesorio desprendido o deformado que puede caer.",
        "Asegurar o retirar cuanto antes y reponer la pieza.",
    ),
    "vegetation": (
        "Vegetación",
        "Plantas creciendo sobre la fachada o junto a su base. Las raíces abren juntas y retienen humedad.",
        "Retirar la vegetación desde la raíz, sellar las juntas afectadas y vigilar su reaparición.",
    ),
    "other": (
        "Otra señal visible",
        "Elemento que el inspector considera necesario revisar.",
        "Revisar en sitio y definir la actuación.",
    ),
}

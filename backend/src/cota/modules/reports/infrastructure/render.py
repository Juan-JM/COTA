import base64
import csv
import json
from datetime import datetime
from functools import partial
from io import BytesIO
from xml.sax.saxutils import escape

import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont
from reportlab.lib import colors
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.pdfgen.canvas import Canvas
from reportlab.platypus import Image as Picture
from reportlab.platypus import KeepTogether, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from ..domain.guidance import GUIDANCE

LABELS = {
    "approved": "Aprobada",
    "partial": "Cierre parcial",
    "confirmed": "Confirmado",
    "discarded": "Descartado",
    "needs_evidence": "Falta evidencia",
    "crack": "Fisura visible",
    "stain": "Mancha visible",
    "surface_loss": "Pérdida de revestimiento",
    "mold": "Moho o algas",
    "glass": "Vidrio o ventana dañada",
    "corrosion": "Óxido o corrosión",
    "loose": "Elemento suelto o roto",
    "vegetation": "Vegetación",
    "paint": "Pintura deteriorada",
    "other": "Otra señal visible",
    "low": "Baja",
    "medium": "Media",
    "high": "Alta",
    "urgent": "Urgente",
    "record": "Registro",
    "close": "Cierre verificado",
    "reopen": "Reapertura",
    "matched": "Misma zona",
    "occluded": "Oclusión",
    "insufficient_detail": "Detalle insuficiente",
    "different_view": "Vista distinta",
    "no_evidence": "Sin evidencia",
    "not_comparable": "No comparable",
    "improved": "Mejoría visible",
    "unchanged": "Sin cambio visible",
    "worsened": "Deterioro visible mayor",
    "resolved": "Señal ausente en zona revisada",
    "recurrence": "Recurrencia",
}


def label(value):
    return LABELS.get(value, value or "Pendiente")


def json_text(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True)


def safe(value):
    if value is None:
        return ""
    if isinstance(value, (dict, list)):
        return json_text(value)
    if isinstance(value, str) and (
        value.lstrip().startswith(("=", "+", "-", "@")) or value.startswith(("\t", "\r", "\n"))
    ):
        return "'" + value
    return value


def records(report):
    snapshot = report["snapshot"]
    approval = snapshot["approval"]
    data = approval["snapshot"]
    common = {
        "informe": str(report["id"]),
        "revision": report["revision"],
        "huella_snapshot": report["snapshot_digest"],
        "edificio": snapshot.get("building", {}).get("name"),
        "visita": str(report["visit_id"]),
        "alcance": data["visit"]["scope"],
        "captura": data["visit"]["captured_at"],
        "aprobacion": approval["id"],
        "autor_aprobacion": approval["author"],
        "huella_aprobacion": approval["snapshot_digest"],
        "cierre": approval["action"],
        "motivo_cierre": approval["reason"],
        "pendientes": data["pending"],
        "cobertura_confirmada": data["coverage_confirmed"],
        "limites": snapshot["limits"],
        "version_plantilla": snapshot["template_version"],
    }
    yield {**common, "tipo": "visita"}
    for sector in data["sectors"]:
        yield {
            **common,
            "tipo": "cobertura",
            "sector": snapshot["sectors"].get(sector["sector_id"]),
            "sector_id": sector["sector_id"],
            "detalle": sector,
        }
    for case in data["groups"]:
        review = case.get("review") or {}
        for mark in case["evidences"]:
            original = snapshot["originals"][mark["media_id"]]
            yield {
                **common,
                "tipo": "evidencia",
                "caso": case["id"],
                "decision": review.get("decision", "Pendiente"),
                "clasificacion": review.get("classification"),
                "prioridad": review.get("priority"),
                "motivo": review.get("reason"),
                "autor_revision": review.get("author"),
                "evidencia": mark["id"],
                "etiqueta": mark.get("label"),
                "sector": snapshot["sectors"].get(mark["sector_id"]),
                "sector_id": mark["sector_id"],
                "original": mark["media_name"],
                "original_id": mark["media_id"],
                "huella_original": mark["media_sha256"],
                "origen": original.get("source"),
                "atribucion": original.get("attribution"),
                "licencia": original.get("license"),
                "pts": mark["pts"],
                "base_tiempo": mark["time_base"],
                "segundos": mark["seconds"],
                "contorno": review.get("contours", {}).get(mark["id"]),
                "detalle": mark,
            }
    for verification in snapshot["verifications"]:
        event = verification["event"]
        yield {
            **common,
            "tipo": "verificación",
            "caso": verification["group_id"],
            "motivo": event["reason"],
            "detalle": verification,
        }


def csv_report(path, report):
    fields = [
        "informe",
        "revision",
        "huella_snapshot",
        "edificio",
        "visita",
        "alcance",
        "captura",
        "aprobacion",
        "autor_aprobacion",
        "huella_aprobacion",
        "cierre",
        "motivo_cierre",
        "pendientes",
        "cobertura_confirmada",
        "limites",
        "version_plantilla",
        "tipo",
        "sector",
        "sector_id",
        "caso",
        "decision",
        "clasificacion",
        "prioridad",
        "motivo",
        "autor_revision",
        "evidencia",
        "etiqueta",
        "original",
        "original_id",
        "huella_original",
        "origen",
        "atribucion",
        "licencia",
        "pts",
        "base_tiempo",
        "segundos",
        "contorno",
        "detalle",
    ]
    with path.open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        for row in records(report):
            writer.writerow({key: safe(value) for key, value in row.items()})


COLORS = {
    "crack": "#d6284b",
    "surface_loss": "#d97706",
    "stain": "#0284c7",
    "mold": "#15803d",
    "paint": "#7c3aed",
    "other": "#e0218a",
    "glass": "#06b6d4",
    "corrosion": "#9a3412",
    "loose": "#facc15",
    "vegetation": "#65a30d",
}
ACCENT = colors.HexColor("#145D56")


def when(value):
    try:
        return datetime.fromisoformat(str(value)).strftime("%d/%m/%Y")
    except ValueError:
        return str(value)


def shape(row, scale):
    """Contorno revisado si existe; si no, la caja anotada, en píxeles de la vista."""
    contour = row["contorno"]
    if contour:
        points = [(p["x"], p["y"]) if isinstance(p, dict) else tuple(p) for p in contour]
    else:
        x, y, w, h = row["detalle"]["box"]
        points = [(x, y), (x + w, y), (x + w, y + h), (x, y + h)]
    return [(x * scale, y * scale) for x, y in points]


def badge(draw, position, number, color, size):
    x, y = position
    x, y = max(x, size), max(y, size)
    draw.ellipse((x - size, y - size, x + size, y + size), fill=color, outline="white", width=3)
    draw.text((x, y), str(number), fill="white", anchor="mm", font=ImageFont.load_default(size=size * 1.2))


# Daños que se entienden mejor por su contorno que por un recuadro.
CONTOUR_ONLY = {"paint", "corrosion", "crack"}


def inside(box, width, height):
    """La parte de la caja que cae dentro de la imagen; así se guardó la anotación."""
    x, y, w, h = box
    left, top = max(0, x), max(0, y)
    right = min(width, x + w) if width else x + w
    bottom = min(height, y + h) if height else y + h
    return [left, top, right - left, bottom - top]


def crop(png, box, seen):
    """Recorta el contorno igual que la caja, para que no se deforme en los bordes."""
    image = Image.open(BytesIO(base64.b64decode(png)))
    sx, sy = image.width / box[2], image.height / box[3]
    left, top = (seen[0] - box[0]) * sx, (seen[1] - box[1]) * sy
    part = image.crop(
        (round(left), round(top), max(round(left) + 1, round(left + seen[2] * sx)), max(round(top) + 1, round(top + seen[3] * sy)))
    )
    output = BytesIO()
    part.save(output, "PNG")
    return base64.b64encode(output.getvalue()).decode()


def area_of(row, size, png):
    """Máscara del daño: contorno revisado, contorno de la IA o el área marcada."""
    scale = size[0] / row["detalle"]["image_size"][0]
    layer = Image.new("L", size, 0)
    if png and not row["contorno"]:
        x, y, w, h = [v * scale for v in row["detalle"]["box"]]
        mask = Image.open(BytesIO(base64.b64decode(png))).convert("L")
        mask = mask.resize((max(1, round(w)), max(1, round(h))))
        layer.paste(mask.point(lambda v: 255 if v > 127 else 0), (round(x), round(y)))
    else:
        ImageDraw.Draw(layer).polygon(shape(row, scale), fill=255)
    return layer


def bounds(row, scale):
    points = shape(row, scale)
    xs, ys = [p[0] for p in points], [p[1] for p in points]
    return min(xs), min(ys), max(xs), max(ys)


def draw_finding(view, row, png, number=None):
    color = COLORS.get(row["clasificacion"], COLORS["other"])
    kind = row["clasificacion"]
    mask = area_of(row, view.size, png)
    width = max(3, view.width // 300)
    box = mask.getbbox()
    if not box:
        return
    pad = width * 3
    region = (max(0, box[0] - pad), max(0, box[1] - pad), min(view.width, box[2] + pad), min(view.height, box[3] + pad))
    local = mask.crop(region)
    if kind == "crack":
        local = local.filter(ImageFilter.MaxFilter(3))
    fill = Image.new("RGB", local.size, color)
    part = view.crop(region)
    part.paste(fill, (0, 0), local.point(lambda v: (215 if kind == "crack" else 135) if v else 0))
    if kind not in ("paint", "crack") or not png:
        edge = ImageChops.subtract(local.filter(ImageFilter.MaxFilter(5)), local)
        part.paste(fill, (0, 0), edge)
    view.paste(part, region[:2])
    draw = ImageDraw.Draw(view)
    scale = view.width / row["detalle"]["image_size"][0]
    left, top, right, bottom = bounds(row, scale)
    if kind not in CONTOUR_ONLY and not row["contorno"]:
        draw.rectangle((left, top, right, bottom), outline=color, width=width)
    if number is None:
        return
    size = max(14, view.width // 68)
    anchor = (left, top)
    if kind == "paint" and png:
        # La esquina de una zona pintada puede caer en el cielo: se ancla sobre el propio daño.
        ys, xs = np.nonzero(np.asarray(mask))
        if len(xs):
            nearest = np.argmin((xs - xs.mean()) ** 2 + (ys - ys.mean()) ** 2)
            anchor = (int(xs[nearest]), int(ys[nearest]))
    badge(draw, anchor, number, color, size)


def marked(original, marks, masks):
    """Devuelve la foto con los hallazgos señalados y numerados."""
    view = original.copy()
    for number, row in marks:
        draw_finding(view, row, masks.get(row["evidencia"]), number)
    return view


def around(original, rows):
    """Recorte que contiene todos los hallazgos, con margen para reconocer el lugar."""
    boxes = [bounds(row, original.width / row["detalle"]["image_size"][0]) for row in rows]
    left, top = min(b[0] for b in boxes), min(b[1] for b in boxes)
    right, bottom = max(b[2] for b in boxes), max(b[3] for b in boxes)
    pad = max(original.width * 0.09, (right - left) * 0.18, (bottom - top) * 0.18)
    return (
        int(max(0, left - pad)),
        int(max(0, top - pad)),
        int(min(original.width, right + pad)),
        int(min(original.height, bottom + pad)),
    )


def flowable(image, max_width, max_height):
    image = image.copy()
    image.thumbnail((1400, 1800))
    stream = BytesIO()
    image.save(stream, format="JPEG", quality=88)
    stream.seek(0)
    scale = min(max_width / image.width, max_height / image.height)
    return Picture(stream, width=image.width * scale, height=image.height * scale)


def pdf_report(path, report, files):
    styles = getSampleStyleSheet()
    styles["BodyText"].fontSize = 10
    styles["BodyText"].leading = 14
    for name in ("Title", "Heading2", "Heading3"):
        styles[name].textColor = ACCENT
    snapshot = report["snapshot"]
    people = snapshot.get("people", {})
    rows = list(records(report))
    visit = rows[0]
    marks = [row for row in rows if row["tipo"] == "evidencia"]
    numbers = {}
    for row in marks:
        if row["decision"] != "discarded":
            numbers.setdefault(row["caso"], len(numbers) + 1)
    cases = {}
    for row in marks:
        if row["caso"] in numbers:
            cases.setdefault(row["caso"], []).append(row)
    story = []

    def paragraph(value, style="BodyText"):
        return Paragraph(value, styles[style])

    def line(value, style="BodyText"):
        story.append(paragraph(escape(str(value)).replace("\n", "<br/>"), style))

    def field(title, value):
        story.append(paragraph(f"<b>{escape(title)}:</b> {escape(str(value))}"))

    def table(data, widths):
        grid = Table(
            [[paragraph(escape(str(cell))) for cell in row] for row in data],
            colWidths=widths,
            repeatRows=1,
            hAlign="LEFT",
        )
        grid.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#E1F0E9")),
                    ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#D6DEDA")),
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ]
            )
        )
        story.append(grid)

    def title_of(case):
        first = case[0]
        if first["clasificacion"] in GUIDANCE:
            return GUIDANCE[first["clasificacion"]][0]
        return first["etiqueta"] or "Señal por confirmar"

    def priority_of(case):
        first = case[0]
        return label(first["prioridad"]) if first["decision"] == "confirmed" else "Por confirmar"

    line("Informe de inspección de fachada", "Title")
    line(visit["edificio"] or "Inmueble", "Heading2")
    if snapshot.get("building", {}).get("address"):
        field("Dirección", snapshot["building"]["address"])
    if snapshot.get("organization"):
        field("Empresa", snapshot["organization"])
    field("Alcance", visit["alcance"])
    field("Fecha de captura", when(visit["captura"]))
    field("Inspector responsable", people.get(str(visit["autor_aprobacion"]), "Sin dato"))
    field("Resultado", f"{label(visit['cierre'])}. {visit['motivo_cierre']}")
    field("Versión del informe", report["revision"])

    line("Resumen", "Heading2")
    if cases:
        found = "1 hallazgo" if len(cases) == 1 else f"{len(cases)} hallazgos"
        line(f"Se señalan {found} en las capturas revisadas.")
        story.append(Spacer(1, 0.2 * cm))
        table(
            [["N.º", "Tipo de daño", "Sector", "Prioridad"]]
            + [
                [numbers[key], title_of(case), case[0]["sector"] or "Sin sector", priority_of(case)]
                for key, case in cases.items()
            ],
            [1.3 * cm, 7 * cm, 5.2 * cm, 3 * cm],
        )
    else:
        line("No se registraron hallazgos en las imágenes revisadas. Esto no garantiza que no existan daños.")

    analysis = snapshot.get("analysis") or {}
    if analysis.get("summary"):
        line("Análisis y recomendaciones", "Heading2")
        line(analysis["summary"])
        for number, action in enumerate(analysis["actions"], 1):
            story.append(
                paragraph(f"<b>{number}. {escape(action['tipo'])}:</b> {escape(action['recomendacion'])}")
            )
        if analysis.get("model"):
            line("Borrador redactado por una IA local y revisado por el inspector antes de publicar.", "Italic")
    if analysis.get("observations"):
        line("Observaciones del inspector", "Heading2")
        line(analysis["observations"])

    views = {}
    for case in cases.values():
        for row in case:
            views.setdefault((row["original_id"], row["pts"]), []).append((numbers[row["caso"]], row))
    masks = snapshot.get("masks", {})
    photos = {}
    pairs = {}
    heading = [paragraph("Ubicación de los hallazgos", "Heading2")]
    for (original_id, pts), found in views.items():
        original = Image.open(files.photo(snapshot["originals"][original_id], pts)).convert("RGB")
        photos[(original_id, pts)] = original
        name = f"{found[0][1]['sector'] or 'Sector'} · {found[0][1]['original']}"
        frame = around(original, [row for _, row in found])
        kinds = {}
        for number, row in found:
            kinds.setdefault(row["clasificacion"], []).append((number, row))
        sheets = [(name, found)]
        if len(kinds) > 1:
            for kind, items in kinds.items():
                sheets.append((f"Mapa: {label(kind)} ({len(items)}) · {found[0][1]['original']}", items))
        for title, items in sheets:
            story.append(
                KeepTogether(
                    heading
                    + [
                        paragraph(escape(title), "Heading3"),
                        flowable(marked(original, items, masks).crop(frame), 16.5 * cm, 20 * cm),
                        Spacer(1, 0.4 * cm),
                    ]
                )
            )
            heading = []
        for number, row in found:
            if number not in pairs:
                area = around(original, [row])
                view = original.copy()
                draw_finding(view, row, masks.get(row["evidencia"]))
                pairs[number] = Table(
                    [[flowable(original.crop(area), 8.2 * cm, 6 * cm), flowable(view.crop(area), 8.2 * cm, 6 * cm)]],
                    colWidths=[8.5 * cm, 8.5 * cm],
                )

    heading = [paragraph("Muestra y recomendación de cada hallazgo", "Heading2")]
    for key, case in cases.items():
        number, first = numbers[key], case[0]
        block = [paragraph(escape(f"Hallazgo {number} · {title_of(case)}"), "Heading3")]
        if number in pairs:
            block.append(pairs[number])
        known = GUIDANCE.get(first["clasificacion"])
        details = [("Prioridad", priority_of(case))]
        if first["motivo"]:
            details.append(("Observación", first["motivo"]))
        if known:
            details += [("Qué significa", known[1]), ("Recomendación", known[2])]
        if any(row["detalle"].get("analysis_origin") for row in case):
            details.append(("Origen", "Sugerido por el análisis automático y confirmado por el inspector"))
        for title, value in details:
            block.append(paragraph(f"<b>{escape(title)}:</b> {escape(str(value))}"))
        story.append(KeepTogether(heading + block))
        heading = []
        story.append(Spacer(1, 0.3 * cm))

    events = [row["detalle"]["event"] for row in rows if row["tipo"] == "verificación"]
    if events:
        line("Seguimiento del mantenimiento", "Heading2")
        for event in events:
            field(
                label(event["action"]),
                f"{label(event['outcome'])}. {event['reason']} Incertidumbre: {event['uncertainty']}",
            )

    line("Alcance de la revisión", "Heading2")
    coverage = [row for row in rows if row["tipo"] == "cobertura"]
    if coverage:
        table(
            [["Sector", "Archivos revisados"]]
            + [[row["sector"] or "Sin nombre", row["detalle"]["files"]] for row in coverage],
            [11 * cm, 5.5 * cm],
        )
    for note in visit["pendientes"]["notes"]:
        line(f"Pendiente: {note}")
    line(visit["limites"])
    line("Las recomendaciones son orientativas y deben ser validadas por un técnico antes de intervenir.")

    def footer(canvas, doc):
        canvas.setFillColor(colors.darkgrey)
        canvas.setFont("Helvetica", 9)
        canvas.drawString(2 * cm, cm, "COTA · Control y Observación Técnica Asistida")
        canvas.drawRightString(doc.pagesize[0] - 2 * cm, cm, f"Página {doc.page}")

    SimpleDocTemplate(str(path), title=f"COTA · Informe {report['revision']}", author="COTA").build(
        story, onFirstPage=footer, onLaterPages=footer, canvasmaker=partial(Canvas, invariant=1)
    )


def render(directory, report, files):
    csv_report(directory / "report.csv", report)
    pdf_report(directory / "report.pdf", report, files)

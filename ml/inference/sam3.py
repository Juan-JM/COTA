"""Detección y contorno de daños con SAM 3 a partir de consultas de texto.

Las consultas se eligieron probándolas sobre fachadas reales. Todo se ejecuta en el equipo.
Requiere los pesos de SAM 3 y el código oficial en tmp/motores (licencia SAM de Meta).
"""

import base64
import json
import os
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from concurrent.futures import TimeoutError as Waiting
from contextlib import nullcontext
from functools import lru_cache
from pathlib import Path
from urllib.request import ProxyHandler, Request, build_opener

import cv2
import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
ENGINE = ROOT / "tmp" / "motores"
WEIGHTS = Path(os.environ.get("COTA_SAM3_WEIGHTS", ROOT.parent / "Cota3D-data" / "models" / "sam3" / "sam3.pt"))

# Servidor sin GPU: la detección se pide a sam3_server.py, que llega por un túnel.
REMOTE = os.environ.get("COTA_SAM3_URL", "").rstrip("/")

# Consulta, confianza mínima.
QUERIES = {
    "paint": ("peeling paint", 0.22),
    "wall": ("damaged wall", 0.45),
    "glass": ("open window", 0.28),
    # Ve huecos grandes en un muro de vidrio que la consulta anterior deja a medias.
    "hole": ("hole in the glass wall", 0.6),
    "corrosion": ("rusty metal", 0.4),
    "vegetation": ("weeds", 0.4),
    "loose": ("debris", 0.35),
    "netting": ("green netting", 0.2),
    # Óxido tenue: solo cuenta sobre escaleras, barandas y postes (ver "structure").
    "rust_faint": ("rusty metal", 0.25),
    # Calaminas sueltas o caídas, y fierros tirados.
    "sheet": ("corrugated metal sheet", 0.6),
    "scrap": ("scrap metal on the ground", 0.25),
}
# Las fisuras son finas: se buscan aparte, en zonas pequeñas.
CRACK = {"crack": ("crack", 0.24)}
# Zonas que no son daño y se descuentan.
EXCLUSIONS = {
    "window": ("window", 0.5),
    "door": ("open doorway", 0.5),
    "gate": ("door", 0.45),
    "opening": ("dark opening in wall", 0.5),
    "shutter": ("corrugated metal gate", 0.3),
    "stairs": ("metal staircase", 0.4),
    "pole": ("metal pole", 0.3),
}
NOTES = {
    "paint": "Pintura desprendida en esta zona del muro.",
    "crack": "Línea de fisura visible en el muro.",
    "glass": "Paño abierto, roto o sin vidrio.",
    "corrosion": "Metal con óxido o corrosión.",
    "vegetation": "Plantas creciendo junto a la fachada.",
    "loose": "Piezas sueltas, caídas o rotas.",
}


def available():
    if REMOTE:
        return True
    return WEIGHTS.is_file() and (ENGINE / "sam3-src").is_dir()


@lru_cache(maxsize=1)
def processor():
    for name in ("libs", "sam3-src"):
        sys.path.append(str(ENGINE / name))
    from sam3.model.sam3_image_processor import Sam3Processor
    from sam3.model_builder import build_sam3_image_model

    model = build_sam3_image_model(
        checkpoint_path=str(WEIGHTS),
        device="cuda",
        load_from_HF=False,
        enable_inst_interactivity=False,
    )
    release_text_encoder(model)
    return Sam3Processor(model, device="cuda", confidence_threshold=0.2)


def release_text_encoder(model):
    """Codifica una vez las consultas fijas y saca de la GPU el codificador de texto.

    Con 6 GB el modelo completo no cabe junto a una imagen y el resto va a la RAM,
    varias veces más lenta. Los resultados son los mismos.
    """
    import torch

    backbone = model.backbone
    prompts = [prompt for prompt, _ in {**QUERIES, **EXCLUSIONS, **CRACK}.values()]
    with torch.inference_mode(), torch.autocast(device_type="cuda", dtype=torch.bfloat16):
        ready = {prompt: backbone.forward_text([prompt], device="cuda") for prompt in prompts}
    backbone.forward_text = lambda captions, *args, **kwargs: ready[captions[0]]
    backbone.language_backbone.to("cpu")
    torch.cuda.empty_cache()


def load():
    """Carga el modelo. Libera antes la GPU si quedó el modelo de lenguaje de la app."""
    if REMOTE:
        fetch("/health", timeout=10)
        return
    import torch

    if not available():
        raise RuntimeError("Faltan los pesos o el código de SAM 3")
    if not torch.cuda.is_available():
        raise RuntimeError("SAM 3 requiere GPU")
    lms = Path.home() / ".lmstudio" / "bin" / "lms.exe"
    if lms.exists() and not processor.cache_info().currsize:
        subprocess.run([str(lms), "unload", "cota-vision"], capture_output=True, timeout=120)
    processor()


def starts(length, side):
    if length <= side:
        return [0]
    count = int(np.ceil((length - side) / (side * 0.85))) + 1
    return [round(i * (length - side) / (count - 1)) for i in range(count)]


def query(image, tick, wanted, side):
    """Máscaras por consulta sobre toda la imagen, recorriendo zonas solapadas."""
    import torch

    engine = processor()
    height, width = image.shape[:2]
    found = {name: [] for name in wanted}
    context = torch.autocast(device_type="cuda", dtype=torch.bfloat16) if torch.cuda.is_available() else nullcontext()
    for top in starts(height, side):
        for left in starts(width, side):
            tick()
            crop = image[top : top + side, left : left + side]
            with torch.inference_mode(), context:
                state = engine.set_image(Image.fromarray(crop))
                outputs = {}  # dos consultas con la misma frase se calculan una sola vez
                for name, (prompt, minimum) in wanted.items():
                    if prompt not in outputs:
                        engine.reset_all_prompts(state)
                        output = engine.set_text_prompt(state=state, prompt=prompt)
                        outputs[prompt] = output["masks"], output["scores"]
                    for mask, score in zip(*outputs[prompt], strict=True):
                        if float(score) < minimum:
                            continue
                        local = np.squeeze(mask.cpu().numpy()).astype(bool)
                        if not local.any():
                            continue
                        full = np.zeros((height, width), bool)
                        full[top : top + crop.shape[0], left : left + crop.shape[1]] = local
                        found[name].append(full)
    return found


def union(masks, shape):
    result = np.zeros(shape, bool)
    for mask in masks:
        result |= mask
    return result


def components(mask, minimum, join=3):
    """Separa una máscara en zonas. `join` une trozos cercanos del mismo daño."""
    grown = cv2.dilate(mask.astype(np.uint8), np.ones((join, join), np.uint8))
    count, labels = cv2.connectedComponents(grown)
    for index in range(1, count):
        piece = (labels == index) & mask
        if piece.sum() >= minimum:
            yield piece


def merge(masks):
    """Une las zonas que repiten el mismo daño en recortes vecinos."""
    kept = []
    for mask in sorted(masks, key=lambda m: -m.sum()):
        for index, other in enumerate(kept):
            common = (mask & other).sum()
            if common > 0.5 * mask.sum():
                kept[index] = other | mask
                break
        else:
            kept.append(mask)
    return kept


def bare_paint(rgb, zone):
    """Dentro de la zona señalada, los píxeles claramente más oscuros que la pintura sana."""
    light = rgb.mean(axis=2)
    wall = zone & (rgb[:, :, 2].astype(int) - rgb[:, :, 0] < 45) & (light > 70)
    if wall.sum() < 100:
        return np.zeros_like(zone)
    threshold = np.percentile(light[wall], 88) - 26
    mask = (wall & (light < threshold)).astype(np.uint8) * 255
    return cv2.medianBlur(mask, 5) > 0


def glazed(rgb, piece):
    """Fracción de vidrio reflejante alrededor de un hueco: separa un paño roto de una puerta."""
    ys, xs = np.nonzero(piece)
    dx, dy = int((xs.max() - xs.min() + 1) * 0.7), int((ys.max() - ys.min() + 1) * 0.5)
    top, left = max(0, ys.min() - dy), max(0, xs.min() - dx)
    area = rgb[top : ys.max() + dy + 1, left : xs.max() + dx + 1].astype(int)
    around = ~piece[top : ys.max() + dy + 1, left : xs.max() + dx + 1]
    blue = reflective(area)
    return blue[around].mean() if around.any() else 0.0


def reflective(rgb):
    """Píxeles de vidrio que refleja el cielo."""
    return (rgb[:, :, 2].astype(int) - rgb[:, :, 0] > 45) & (rgb[:, :, 2] > 110)


def fetch(path, data=None, timeout=900):
    request = Request(REMOTE + path, data, {"Content-Type": "image/png"})
    with build_opener(ProxyHandler({})).open(request, timeout=timeout) as response:
        return json.load(response)


def remote_detect(rgb, tick):
    ok, png = cv2.imencode(".png", cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR))
    if not ok:
        raise ValueError("No se pudo codificar la imagen.")
    with ThreadPoolExecutor(1) as pool:
        answer = pool.submit(fetch, "/detect", png.tobytes())
        while True:
            # El trabajo debe seguir avisando que está vivo mientras el equipo calcula.
            tick()
            try:
                items = answer.result(timeout=2)
                break
            except Waiting:
                pass
    for item in items:
        mask = np.frombuffer(base64.b64decode(item["pixels"]), np.uint8)
        item["pixels"] = cv2.imdecode(mask, cv2.IMREAD_GRAYSCALE) > 0
    return items


def detect(rgb, tick=lambda: None, step=lambda fraction: None):
    if REMOTE:
        return remote_detect(rgb, tick)
    load()
    longest = max(rgb.shape[:2])
    wide, fine = max(640, longest // 3), max(360, longest // 5)
    tiles = sum(len(starts(rgb.shape[0], side)) * len(starts(rgb.shape[1], side)) for side in (wide, fine))
    done = 0

    def counted():
        nonlocal done
        tick()
        step(done / tiles)
        done += 1

    masks = query(rgb, counted, {**QUERIES, **EXCLUSIONS}, wide)
    masks.update(query(rgb, counted, CRACK, fine))
    shape = rgb.shape[:2]
    total = shape[0] * shape[1]
    window = union(masks["window"], shape)
    doorway = union(masks["door"], shape)
    doors = doorway | union(masks["gate"] + masks["shutter"], shape)
    structure = union(masks["stairs"] + masks["pole"], shape)

    zones = []
    paint = [m & ~window & ~doors & ~structure for m in masks["paint"] + masks["wall"]]
    edges = cv2.Canny(cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY), 40, 100) > 0
    for mask in merge([m for m in paint if m.sum() > 0.001 * total]):
        # La pintura pelada tiene muchos bordes; una pared lisa en sombra casi ninguno.
        if edges[mask].mean() < 0.05:
            continue
        bare = bare_paint(rgb, mask)
        # Menos de un 8 % de soporte expuesto es pintura envejecida, no desprendida.
        if bare.sum() > 0.08 * mask.sum():
            zones.append(("paint", bare, mask))
    lines = np.zeros(shape, bool)
    for piece in components(union(masks["crack"], shape), 40, 9):
        ys, xs = np.nonzero(piece)
        box = (xs.max() - xs.min() + 1) * (ys.max() - ys.min() + 1)
        # Una fisura es una línea larga y delgada, no una mancha que rellena su caja.
        if max(np.ptp(xs), np.ptp(ys)) > 30 and piece.sum() < 0.35 * box:
            lines |= piece
    # Los tramos cercanos son una misma zona agrietada: un solo hallazgo, no decenas.
    for piece in components(lines, 40, max(9, max(shape) // 25)):
        zones.append(("crack", piece, piece))
    openings = union(masks["opening"], shape)
    # Dentro de un hueco real se ve el interior; si refleja el cielo, el vidrio sigue ahí.
    shine = reflective(rgb)
    holes = [m for m in masks["hole"] if glazed(rgb, m) >= 0.35 and shine[m].mean() < 0.3]
    # Un paño que refleja el cielo casi entero está sano, aunque el modelo lo señale.
    # Lo que se ve entre los peldaños y barandas de una escalera no es un paño abierto.
    opened = [m for m in masks["glass"] if shine[m].mean() < 0.6 and structure[m].mean() < 0.5]
    for piece in components(union(opened + holes, shape), 0.00025 * total):
        around = glazed(rgb, piece)
        # Un hueco rodeado de muro y no de vidrio es una puerta, no una ventana.
        if (piece & doors).sum() >= 0.5 * piece.sum() and around < 0.35:
            continue
        if (piece & openings).sum() >= 0.5 * piece.sum() and around < 0.15:
            continue
        zones.append(("glass", piece, piece))
    rust = (union(masks["corrosion"], shape) | (union(masks["rust_faint"], shape) & structure)) & ~doors
    # Una calamina caída es más ancha que alta; un portón, no.
    # Lo que el borde de la foto corta no se puede juzgar por su forma.
    # Un portón acanalado parece calamina: se reconoce porque entero es casi tan alto como ancho.
    gates = union(
        [m for m in masks["shutter"] if np.ptp(np.nonzero(m)[0]) > 0.6 * np.ptp(np.nonzero(m)[1])], shape
    )
    fallen = [
        m
        for m in masks["sheet"]
        if np.ptp(np.nonzero(m)[1]) > 1.4 * np.ptp(np.nonzero(m)[0])
        and (m & gates).sum() < 0.5 * m.sum()
        and not m[:3].any()
        and not m[-3:].any()
    ]
    for label, mask, minimum, join in (
        ("corrosion", rust, 0.0015 * total, 9),
        ("vegetation", union(masks["vegetation"], shape), 0.0004 * total, 15),
        # Piedras y restos pequeños del terreno no son daños de la fachada.
        ("loose", union(masks["loose"] + masks["netting"] + masks["scrap"] + fallen, shape), 0.001 * total, 9),
    ):
        for piece in components(mask, minimum, join):
            # Una franja que cruza casi toda la foto es el terreno, no un daño de la fachada.
            ys, xs = np.nonzero(piece)
            wide = np.ptp(xs) >= 0.6 * shape[1] and np.ptp(ys) < 0.3 * shape[0]
            lawn = label == "vegetation" and piece.sum() > 0.015 * total
            if not wide and not lawn:
                zones.append((label, piece, piece))

    result = []
    for label, pixels, zone in zones:
        ys, xs = np.nonzero(zone)
        x, y, u, v = xs.min(), ys.min(), xs.max() + 1, ys.max() + 1
        share = pixels.sum() / total
        severity = "high" if label == "glass" or share > 0.02 else "medium" if share > 0.004 or label == "crack" else "low"
        result.append(
            {
                "label": label,
                "box": [int(x), int(y), int(u - x), int(v - y)],
                "pixels": pixels[y:v, x:u],
                "severity": severity,
                "note": NOTES[label],
            }
        )
    order = {"crack": 0, "glass": 1, "loose": 2, "corrosion": 3, "paint": 4, "vegetation": 5}
    return sorted(result, key=lambda item: (order[item["label"]], item["box"][1]))

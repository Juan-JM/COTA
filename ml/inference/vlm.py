"""Revisión por zonas con un modelo de visión y lenguaje local (LM Studio) y SAM 2.1.

El modelo de lenguaje localiza y describe los daños; SAM dibuja el contorno de cada caja.
Todo se ejecuta en el equipo: las imágenes no salen a servicios externos.
"""

import base64
import io
import json
import os
import re
import shutil
import subprocess
import sys
from functools import lru_cache
from pathlib import Path

import numpy as np
from PIL import Image

from ml.datasets.fetch import DATA

API = "http://127.0.0.1:1234/v1"
MODEL = os.environ.get("COTA_VLM_MODEL", "qwen/qwen3-vl-4b")
IDENT = "cota-vision"
ROOT = Path(__file__).resolve().parents[2]
LABELS = ("crack", "surface_loss", "stain", "mold", "paint", "glass", "corrosion", "loose", "vegetation", "other")
SEVERITY = ("low", "medium", "high")

PROMPT = """You are a building facade inspector. This image is ONE ZONE of a facade photograph.
Examine it systematically, from top to bottom and left to right, and report EVERY visible defect.
Check each of these categories one by one:
- "paint": peeling, blistering, flaking or badly faded paint; patches where old paint came off.
- "surface_loss": missing or detached plaster, render, tile or concrete; holes; exposed substrate or rebar.
- "crack": cracks or fissures in walls or concrete, including thin ones.
- "stain": damp patches, water runoff streaks, dirt accumulation, rust streaks, white salt deposits.
- "mold": mould, algae or moss (dark or green biological film on a surface).
- "glass": broken, cracked or missing window glass, empty panes, damaged or bent window frames. Inspect EVERY window pane by pane.
- "corrosion": rust or corroded metal on stairs, railings, pipes, supports, doors or frames.
- "loose": hanging, bent, detached or broken pieces (sheets, netting, rails, boxes, fixtures).
- "vegetation": plants, weeds or roots growing on the building or against its base.
- "other": any other visible damage that fits none of the above.
Doorways, windows and other openings of the design are not defects, even without a door leaf.
A dark rectangular hole in a solid wall behind a stair landing or balcony is a DOORWAY, never "glass" or "surface_loss".
Report "glass" only inside a window made of glass panes: a pane that is missing, broken or cracked.
A smooth, evenly painted wall is not damaged.
Do not report sky, clouds, lawn, ground, people, shadows, reflections, cables, or intact building features.
Report separate areas as separate items: draw one box around each patch, never one box around the whole wall.
A box should normally cover less than one third of the image. Report "crack" only if you can see a distinct line.
There is no limit on the number of items.
Answer with a JSON array only. Each item:
{"label":"paint","bbox_2d":[x1,y1,x2,y2],"severity":"low|medium|high","note":"qué daño concreto es y en qué elemento, en español"}
Coordinates are normalized 0-1000 from the top left. Keep boxes tight. If the zone has no defects, answer []. /no_think"""


def lms():
    found = shutil.which("lms") or str(Path.home() / ".lmstudio" / "bin" / "lms.exe")
    if not Path(found).exists():
        raise RuntimeError("LM Studio no está instalado")
    return found


def ensure_server():
    import requests

    try:
        requests.get(API + "/models", timeout=5).raise_for_status()
    except requests.RequestException:
        subprocess.run([lms(), "server", "start"], check=True, capture_output=True, timeout=120)


def ensure_model():
    ensure_server()
    run = subprocess.run([lms(), "ps"], capture_output=True, text=True, timeout=60, errors="replace")
    if IDENT in run.stdout:
        return
    subprocess.run(
        [lms(), "load", MODEL, "-y", "--identifier", IDENT, "-c", "4096", "--gpu", "max", "--ttl", "1800"],
        check=True,
        capture_output=True,
        timeout=240,
    )


def parse(answer):
    """Admite respuestas cortadas: recupera cada objeto completo."""
    items = []
    for fragment in re.findall(r"\{[^{}]*\}", answer):
        try:
            item = json.loads(fragment)
            box = [float(v) for v in item["bbox_2d"]]
            x, y, u, v = box
            if item["label"] not in LABELS or not (0 <= x < u <= 1000 and 0 <= y < v <= 1000):
                continue
        except (KeyError, TypeError, ValueError):
            continue
        severity = item.get("severity")
        items.append(
            {
                "label": item["label"],
                "box": box,
                "severity": severity if severity in SEVERITY else "medium",
                "note": str(item.get("note", ""))[:200],
            }
        )
    return items


def ask(tile):
    import requests

    stream = io.BytesIO()
    tile.save(stream, "JPEG", quality=92)
    url = "data:image/jpeg;base64," + base64.b64encode(stream.getvalue()).decode()
    response = requests.post(
        API + "/chat/completions",
        json={
            "model": IDENT,
            "temperature": 0,
            "max_tokens": 1500,
            "messages": [
                {
                    "role": "user",
                    "content": [
                        {"type": "image_url", "image_url": {"url": url}},
                        {"type": "text", "text": PROMPT},
                    ],
                }
            ],
        },
        timeout=180,
    )
    response.raise_for_status()
    return parse(response.json()["choices"][0]["message"]["content"])


@lru_cache(maxsize=1)
def segmenter(device):
    sys.path.insert(0, str(ROOT / "tmp" / "sam-libs"))
    from transformers import Sam2Config, Sam2Model

    root = DATA / "models" / "sam2.1-hiera-tiny"
    config = json.loads((root / "config.json").read_bytes())
    config["model_type"] = "sam2"
    model = Sam2Model.from_pretrained(root, config=Sam2Config.from_dict(config))
    return model.eval().to(device)


def segment(tile, boxes, device):
    import torch

    model = segmenter(device)
    with torch.inference_mode():
        pixels = torch.tensor(np.array(tile.resize((1024, 1024))), device=device).float() / 255
        pixels = (pixels - pixels.new_tensor([0.485, 0.456, 0.406])) / pixels.new_tensor(
            [0.229, 0.224, 0.225]
        )
        features = model.get_image_embeddings(pixels.permute(2, 0, 1)[None])
        prompts = torch.tensor([boxes], device=device, dtype=torch.float32) * 1.024
        output = model(image_embeddings=features, input_boxes=prompts, multimask_output=False)
        masks = torch.nn.functional.interpolate(
            output.pred_masks[0], size=(tile.height, tile.width), mode="bilinear", align_corners=False
        )
    return masks[:, 0].cpu().numpy() > 0


def starts(length, side):
    if length <= side:
        return [0]
    count = int(np.ceil((length - side) / (side * 0.88))) + 1
    return [round(i * (length - side) / (count - 1)) for i in range(count)]


def overlap(a, b):
    x, y, w, h = a
    u, v, r, s = b
    common = max(0, min(x + w, u + r) - max(x, u)) * max(0, min(y + h, v + s) - max(y, v))
    return common / min(w * h, r * s)


def detect(rgb, tick=lambda: None):
    """Hallazgos de una imagen RGB: etiqueta, caja en píxeles, máscara recortada, severidad y nota."""
    ensure_model()
    image = Image.fromarray(rgb)
    side = max(640, max(image.size) // 3)
    found = []
    for top in starts(image.height, side):
        for left in starts(image.width, side):
            tick()
            tile = image.crop((left, top, min(image.width, left + side), min(image.height, top + side)))
            scale = max(1, 1024 / max(tile.size))
            items = ask(tile.resize((round(tile.width * scale), round(tile.height * scale))))
            if not items:
                continue
            # SAM usa el procesador: junto al modelo de lenguaje desborda una GPU de 6 GB.
            masks = segment(tile, [item["box"] for item in items], "cpu")
            for item, mask in zip(items, masks, strict=True):
                x, y, u, v = item["box"]
                x, u = int(x * tile.width / 1000), int(np.ceil(u * tile.width / 1000))
                y, v = int(y * tile.height / 1000), int(np.ceil(v * tile.height / 1000))
                if u - x < 8 or v - y < 8:
                    continue
                # Una "fisura" que ocupa media zona es una respuesta genérica, no una localización.
                if item["label"] == "crack" and (u - x) * (v - y) > 0.4 * tile.width * tile.height:
                    continue
                pixels = mask[y:v, x:u]
                if pixels.sum() < 0.05 * pixels.size:
                    pixels = np.ones_like(pixels)
                area = (u - x) * (v - y) / (tile.width * tile.height)
                # Una fisura es delgada: si su contorno rellena la caja, no hay línea localizada.
                if item["label"] == "crack" and area > 0.04 and pixels.mean() > 0.5:
                    continue
                if item["label"] == "paint" and item["severity"] == "low" and area > 0.15:
                    continue
                box = [left + x, top + y, pixels.shape[1], pixels.shape[0]]
                # Las zonas se solapan: se conserva una sola vez cada daño repetido.
                if any(
                    f["label"] == item["label"] and overlap(f["box"], box) > 0.6 for f in found
                ):
                    continue
                found.append(
                    {
                        "label": item["label"],
                        "box": box,
                        "pixels": pixels,
                        "severity": item["severity"],
                        "note": item["note"],
                    }
                )
    return found

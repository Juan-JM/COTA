"""Revalida las huellas y coordenadas de ensayos de inferencia y trayectoria."""

import argparse
import json
from pathlib import Path

import cv2
import numpy as np
from PIL import Image

from ml.datasets.fetch import DATA

from .experiment import video_metadata
from .registry import candidate
from .tiled import sha256


def verify(source, folder):
    report = json.loads((folder / "manifest.json").read_text(encoding="utf8"))
    if report["experimental"] is not True or report["eligible"] is not False:
        raise ValueError("Manifiesto experimental inválido.")
    if sha256(source) != report["source_sha256"]:
        raise ValueError("Huella del original distinta.")
    shape = (report["height"], report["width"])
    tracking = "models" not in report
    if tracking or report["pts"] is not None:
        times, size, time_base = video_metadata(source)
        if time_base != report["time_base"]:
            raise ValueError("Base temporal distinta del original.")
        if tracking:
            points = [evidence["pts"] for evidence in report["evidence"]]
            if report["reason"] == "sequence_end":
                if not points or points[-1] != report["attempted_pts"]:
                    raise ValueError("Último PTS de secuencia incoherente.")
            else:
                points.append(report["attempted_pts"])
        else:
            points = [report["pts"]]
        if any(times.count(pts) != 1 for pts in points):
            raise ValueError("PTS ausente o ambiguo en el original.")
        start = times.index(points[0])
        if times[start:start + len(points)] != points or any(a >= b for a, b in zip(points, points[1:])):
            raise ValueError("PTS no consecutivos en el original.")
    else:
        with Image.open(source) as photo:
            size = photo.size
            if photo.getexif().get(274, 1) in (5, 6, 7, 8):
                size = size[::-1]
        if report["time_base"] is not None:
            raise ValueError("Una fotografía no tiene base temporal.")
    if size != shape[::-1]:
        raise ValueError("Dimensiones distintas del original orientado.")

    def mask(entry):
        filename = entry["mask"]
        if Path(filename).name != filename or not filename.endswith(".png"):
            raise ValueError("Ruta de máscara inválida.")
        path = folder / filename
        if sha256(path) != entry["mask_sha256"]:
            raise ValueError("Huella de máscara distinta.")
        array = cv2.imread(str(path), cv2.IMREAD_UNCHANGED)
        if array is None or array.shape != shape or array.dtype != np.uint8 or not np.isin(array, [0, 255]).all():
            raise ValueError("Máscara ajena a las coordenadas originales.")
        return array

    if "models" in report:
        total = 0
        for model in report["models"]:
            spec = candidate(DATA, model["task"], model.get("version", "pilot01"))
            if spec.digest != model["weights_sha256"]:
                raise ValueError("Versión o huella de pesos distinta.")
            expected_thresholds = dict(zip(spec.names, spec.thresholds, strict=True))
            if {entry["class"]: entry["threshold"] for entry in model["outputs"]} != expected_thresholds:
                raise ValueError("Clase o umbral diferente de la evaluación.")
            for entry in model["outputs"]:
                array = mask(entry)
                count, _, stats, _ = cv2.connectedComponentsWithStats(array, connectivity=8)
                expected = [(list(map(int, row[:4])), int(row[4])) for row in stats[1:]]
                actual = [(row["bbox"], row["area_pixels"]) for row in entry["regions"]]
                if count - 1 != len(actual) or actual != expected or cv2.countNonZero(array) != entry["positive_pixels"]:
                    raise ValueError("Regiones distintas de la máscara.")
                total += 1
        return {"masks": total, "experimental": True}

    task = "fcd" if report["class"] == "crack" else "bfdd"
    spec = candidate(DATA, task, report["version"])
    if (report["model_sha256"] != spec.digest
            or report["threshold"] != spec.thresholds[spec.names.index(report["class"])]) :
        raise ValueError("Versión, huella o umbral de trayectoria distinto.")
    previous = None
    for evidence in report["evidence"]:
        pts = evidence["pts"]
        if previous is not None and pts <= previous:
            raise ValueError("PTS de trayectoria fuera de orden.")
        array = mask(evidence)
        if cv2.countNonZero(array) != evidence["area_pixels"] or list(cv2.boundingRect(array)) != evidence["bbox"]:
            raise ValueError("Región de trayectoria incoherente.")
        previous = pts
    if previous != report["last_valid_pts"] or (previous is not None and report["attempted_pts"] < previous):
        raise ValueError("Última evidencia de trayectoria incoherente.")
    return {"masks": len(report["evidence"]), "last_valid_pts": previous, "experimental": True}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("folder", type=Path)
    args = parser.parse_args()
    print(json.dumps(verify(args.source, args.folder)))

"""Registro local de versiones con promoción técnica expresa y evidencia trazable."""

import hashlib
import json
import re
from collections import defaultdict
from dataclasses import dataclass, replace
from pathlib import Path


@dataclass(frozen=True)
class ModelSpec:
    task: str
    weights: Path
    digest: str
    labels: tuple
    names: tuple
    thresholds: tuple
    experimental: bool
    version: str = "pilot01"


def sha256(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def read(path):
    return json.loads(path.read_bytes())


def folder_for(root, task, version):
    if task not in ("fcd", "bfdd") or not re.fullmatch(r"[a-zA-Z0-9_-]{1,64}", version):
        raise ValueError("Modelo o versión desconocidos.")
    folder = root / "models" / task / version
    if not folder.resolve().is_relative_to(root.resolve()):
        raise ValueError("Versión fuera del directorio local de modelos.")
    return folder


def candidate(root, task, version):
    folder = folder_for(root, task, version)
    config = read(folder / "config.json")
    report = read(folder / "metrics.json")
    weights = folder / "best.pt"
    if (
        config["task"] != task
        or config["experimental"] is not True
        or config["architecture"] != "Unet/resnet18"
        or config["patch"] != 512
    ):
        raise ValueError("Configuración de entrenamiento no reconocida.")
    if (
        sha256(weights) != report["weights"]
        or sha256(root / f"{task}.json") != config["manifest"]
    ):
        raise ValueError("Huella de pesos o manifiesto no coincide.")
    if config.get("external_training"):
        extra = config["external_training"]
        artifact(root, extra["manifest"], extra["sha256"])
    labels = tuple(config["classes"])
    if labels != ((1,) if task == "fcd" else (4, 5)):
        raise ValueError("Clases de entrenamiento no reconocidas.")
    if task == "bfdd":
        from ml.evaluation.verify_bfdd_labels import verify

        names = verify(root)["mapping"]
    else:
        names = {1: "crack"}
    thresholds = {m["label"]: m["threshold"] for m in report["test"]["network"]}
    if set(thresholds) != set(labels) or any(
        not 0 < value < 1 for value in thresholds.values()
    ):
        raise ValueError("Umbrales de la versión no válidos.")
    return ModelSpec(
        task,
        weights,
        report["weights"],
        labels,
        tuple(names[i] for i in labels),
        tuple(thresholds[i] for i in labels),
        True,
        version,
    )


def artifact(root, name, expected):
    path = (root / name).resolve()
    if not path.is_relative_to(root.resolve()) or sha256(path) != expected:
        raise ValueError("Huella o ubicación de evidencia de publicación no válida.")
    return path


def check_metrics(row, counts):
    hit, found, real = counts
    expected = {
        "true_positive": hit,
        "predicted_pixels": found,
        "positive_pixels": real,
        "precision": hit / found if found else None,
        "recall": hit / real if real else None,
        "dice": 2 * hit / (found + real) if found + real else None,
        "iou": hit / (found + real - hit) if found + real - hit else None,
    }
    if any(row[key] != value for key, value in expected.items()):
        raise ValueError("Métricas evaluadas incoherentes.")


def check_evaluation(result, support, spec):
    """Reconcilia conteos de cada original y métricas agregadas con la reserva revisada."""
    rows = {row["image"]: row for row in result["images"]}
    if len(rows) != len(result["images"]) or set(rows) != set(support):
        raise ValueError("Imágenes evaluadas distintas de la reserva.")
    for name, label in zip(spec.names, spec.labels, strict=True):
        hit = found = real = 0
        groups = defaultdict(lambda: [0, 0, 0])
        for image, expected in support.items():
            row = rows[image]
            values = row["classes"][name]
            tp, pred, positive = (
                values[key]
                for key in ("true_positive", "predicted_pixels", "positive_pixels")
            )
            if (
                row["building"] != expected["building"]
                or row["evaluated_pixels"] != expected["evaluated_pixels"]
                or positive != expected["classes"][label]
                or any(type(v) is not int for v in (tp, pred, positive))
                or not 0 <= tp <= min(pred, positive)
                or pred + positive - tp > expected["evaluated_pixels"]
            ):
                raise ValueError("Conteos de predicción o soporte incoherentes.")
            hit += tp
            found += pred
            real += positive
            check_metrics(values, (tp, pred, positive))
            group = groups[expected["building"]]
            group[0] += tp
            group[1] += pred
            group[2] += positive
        if set(result["buildings"]) != set(groups):
            raise ValueError("Inmuebles evaluados distintos de la reserva.")
        for building, counts in groups.items():
            check_metrics(result["buildings"][building][name], counts)
        aggregate = result["aggregate"][name]
        if aggregate["positive_buildings"] != sum(
            value[2] > 0 for value in groups.values()
        ):
            raise ValueError("Totales de evaluación incoherentes.")
        check_metrics(aggregate, (hit, found, real))


def published(root, task, version):
    if version == "pilot01":
        raise ValueError("Los pilotos no son elegibles para publicación.")
    folder = folder_for(root, task, version)
    decision = read(folder / "publication.json")
    if (
        decision["state"] != "published"
        or not decision["approved_by"].strip()
        or not decision["approved_at"]
        or not decision["license_review"].strip()
        or not decision["independent_buildings_review"].strip()
    ):
        raise ValueError(
            "Falta decisión técnica de publicación y revisión de procedencia."
        )
    spec = candidate(root, task, version)
    if decision["weights_sha256"] != spec.digest:
        raise ValueError("La decisión corresponde a otros pesos.")
    report = read(
        artifact(root, decision["evaluation_report"], decision["evaluation_sha256"])
    )
    reserve = artifact(root, decision["reserve_manifest"], report["manifest_sha256"])
    extra = read(folder / "config.json").get("external_training")
    if extra:
        training_rows = read(artifact(root, extra["manifest"], extra["sha256"]))["rows"]
        reserve_rows = read(reserve)["rows"]
        if {row["image_sha256"] for row in training_rows} & {
            row["sha256"] for row in reserve_rows
        } or {row["group"] for row in training_rows} & {
            row["building"] for row in reserve_rows
        }:
            raise ValueError("Cruce de reserva con el entrenamiento adicional.")
    from ml.evaluation.external_reserve import audit

    checked = audit(reserve, root, include_support=True)
    if (
        not checked["ready_for_preliminary_evaluation"]
        or checked["buildings"] < 2
        or report["buildings"] != checked["buildings"]
        or report["reviewed"] != checked["reviewed"]
    ):
        raise ValueError("Reserva por inmueble pendiente de comprobación.")
    result = report["results"][task]
    if (
        result["version"] != version
        or result["weights_sha256"] != spec.digest
        or result["thresholds"] != dict(zip(spec.names, spec.thresholds, strict=True))
    ):
        raise ValueError("La evaluación corresponde a otro modelo o umbral.")
    if set(result["aggregate"]) != set(spec.names):
        raise ValueError("Resultados incompletos por clase.")
    check_evaluation(result, checked["support"], spec)
    acceptance = decision["quality_acceptance"]
    if set(acceptance) != set(spec.names):
        raise ValueError("Faltan criterios técnicos aprobados por clase.")
    for name, row in result["aggregate"].items():
        limits = acceptance[name]
        precision, recall, support = (
            limits["precision"],
            limits["recall"],
            limits["positive_buildings"],
        )
        if (
            not 0 < precision <= 1
            or not 0 < recall <= 1
            or type(support) is not int
            or support < 1
        ):
            raise ValueError("Criterios técnicos de aceptación no válidos.")
        if (
            (row.get("precision") or 0) < precision
            or (row.get("recall") or 0) < recall
            or row["positive_buildings"] < support
        ):
            raise ValueError(
                "Precisión, sensibilidad o soporte por inmueble insuficientes."
            )
    return replace(spec, experimental=False)


def available(root):
    models = []
    for task in ("fcd", "bfdd"):
        for path in sorted((root / "models" / task).glob("*/publication.json")):
            try:
                spec = published(root, task, path.parent.name)
            except (OSError, ValueError, KeyError, TypeError, AttributeError):
                continue  # Una versión inválida nunca aparece como utilizable.
            models.append(
                {
                    "task": task,
                    "version": spec.version,
                    "weights_sha256": spec.digest,
                    "classes": dict(zip(spec.names, spec.thresholds, strict=True)),
                }
            )
    return models

"""Auditoría de pilot01 en lectura, sin ejecutar ni publicar pesos."""

import json
from collections import Counter
from math import isclose

from ml.datasets.fetch import DATA, digest


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def reserve(manifest):
    rows = manifest["rows"]
    require(manifest["license"] and manifest["url"], "Procedencia incompleta")
    require(
        Counter(r["split"] for r in rows) == manifest["counts"],
        "Recuento de particiones",
    )
    groups, images, test = {}, set(), {}
    for row in rows:
        split, group = row["split"], row["group"]
        if split == "excluded":
            continue
        require(
            group and split in ("train", "valid", "test"), "Grupo o partición ausente"
        )
        require(groups.setdefault(group, split) == split, "Cruce de grupos")
        require(row["image_sha256"] not in images, "Imagen repetida")
        images.add(row["image_sha256"])
        if split == "test":
            require(row["image"] not in test, "Ruta repetida")
            test[row["image"]] = row
    require(set(groups.values()) == {"train", "valid", "test"}, "Falta una partición")
    return test


def check_metrics(report, test, labels, validation):
    images = report["images"]
    require(
        len(images) == len(test) and {r["image"] for r in images} == set(test),
        "Reserva incompleta o duplicada",
    )
    require(
        len(report["network"]) == len(labels) == len(validation), "Salidas incompletas"
    )
    results = []
    for i, label in enumerate(labels):
        network, chosen = report["network"][i], validation[i]
        require(
            network["label"] == chosen["label"] == label
            and 0 < network["threshold"] == chosen["threshold"] < 1,
            "Índice o umbral incorrecto",
        )
        tp = pred = real = positives = 0
        for image in images:
            row = test[image["image"]]
            require(len(image["classes"]) == len(labels), "Falta una salida por imagen")
            m = image["classes"][i]
            hit, found, support = (
                m[k] for k in ("true_positive", "predicted_pixels", "positive_pixels")
            )
            require(
                all(type(v) is int for v in (hit, found, support))
                and support == row["classes"].get(str(label), 0)
                and 0 <= hit <= min(found, support)
                and found + support - hit <= row["size"][0] * row["size"][1],
                "Soporte incoherente",
            )
            tp += hit
            pred += found
            real += support
            positives += support > 0
        require(
            (tp, pred, real)
            == (
                network["true_positive"],
                network["predicted_pixels"],
                network["positive_pixels"],
            ),
            "Totales incoherentes",
        )
        for key, num, den in (
            ("precision", tp, pred),
            ("recall", tp, real),
            ("dice", 2 * tp, pred + real),
            ("iou", tp, pred + real - tp),
        ):
            require(
                isclose(network[key], num / den) if den else network[key] is None,
                f"Métrica incoherente {key}",
            )
        below = [key for key in ("precision", "recall") if (network[key] or 0) < 0.80]
        results.append(
            dict(**network, positive_images=positives, below_pilot_reference=below)
        )
    return results


def audit(root=DATA):
    output = {}
    for task, labels in (("bfdd", [4, 5]), ("fcd", [1])):
        folder = root / "models" / task / "pilot01"
        config, curve, report = [
            json.loads((folder / f"{name}.json").read_bytes())
            for name in ("config", "curve", "metrics")
        ]
        path = root / f"{task}.json"
        require(
            config["task"] == task
            and config["classes"] == labels
            and config["experimental"] is True,
            "Configuración distinta del piloto",
        )
        require(
            digest(path) == config["manifest"]
            and digest(folder / "best.pt") == report["weights"],
            "Huella de pesos o manifiesto incorrecta",
        )
        best = max(curve, key=lambda row: row["dice"])
        require(
            report["epoch"] == best["epoch"],
            "Época distinta a la elegida en validación",
        )
        test = reserve(json.loads(path.read_bytes()))
        output[task] = check_metrics(report["test"], test, labels, best["validation"])
        if task == "bfdd":
            external = test
        else:
            output["external_bfdd"] = check_metrics(
                report["external_bfdd"], external, labels, best["validation"]
            )
    # Una auditoría aritmética nunca autoriza la publicación de pilot01.
    from ml.evaluation.verify_bfdd_labels import verify

    semantics = verify(root)
    reasons = ["Sin validación por edificio"]
    if any(m["below_pilot_reference"] for rows in output.values() for m in rows):
        reasons.append("Precisión o sensibilidad inferior a la referencia del piloto")
    return {
        "eligible": False,
        "blockers": reasons,
        "bfdd_mapping": semantics["mapping"],
        "results": output,
    }


if __name__ == "__main__":
    print(json.dumps(audit(), ensure_ascii=False, indent=2))

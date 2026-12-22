"""Promoción con metadatos y reserva sintéticos; no instala pesos reales."""

import json

import pytest
from ml.inference.registry import available, published, sha256
from PIL import Image


def test_publication_checks_reviewed_support_decision_and_hashes(tmp_path):
    def write(path, data):
        path.write_text(json.dumps(data), encoding="utf8")
        return path

    for task in ("fcd", "bfdd"):
        write(tmp_path / f"{task}.json", {"rows": []})
    rows, evaluated = [], []
    for index in range(2):
        image = tmp_path / f"photo-{index}.png"
        mask = tmp_path / f"mask-{index}.png"
        Image.new("RGB", (2, 2), (index, 0, 0)).save(image)
        labels = Image.new("L", (2, 2))
        labels.putdata([0, 1, 1, 255])
        labels.save(mask)
        rows.append(
            {
                "building": f"synthetic-{index}",
                "source": "synthetic",
                "author": "synthetic",
                "license": "synthetic",
                "license_url": "synthetic",
                "image": image.name,
                "sha256": sha256(image),
                "width": 2,
                "height": 2,
                "review_status": "approved",
                "reviewers": ["synthetic-a", "synthetic-b"],
                "mask": mask.name,
                "mask_sha256": sha256(mask),
            }
        )
        evaluated.append(
            {
                "image": image.name,
                "building": f"synthetic-{index}",
                "evaluated_pixels": 3,
                "classes": {
                    "crack": {
                        "true_positive": 2,
                        "predicted_pixels": 2,
                        "positive_pixels": 2,
                        "precision": 1.0,
                        "recall": 1.0,
                        "dice": 1.0,
                        "iou": 1.0,
                    }
                },
            }
        )
    reserve = write(tmp_path / "reserve.json", {"rows": rows, "expected": 2})
    folder = tmp_path / "models/fcd/synthetic-v2"
    folder.mkdir(parents=True)
    weights = folder / "best.pt"
    weights.write_bytes(b"control sintetico: no es un checkpoint")
    digest = sha256(weights)
    write(
        folder / "config.json",
        {
            "task": "fcd",
            "experimental": True,
            "architecture": "Unet/resnet18",
            "patch": 512,
            "classes": [1],
            "manifest": sha256(tmp_path / "fcd.json"),
        },
    )
    write(
        folder / "metrics.json", {"weights": digest, "test": {"network": [{"label": 1, "threshold": 0.5}]}}
    )
    result = {
        "version": "synthetic-v2",
        "weights_sha256": digest,
        "thresholds": {"crack": 0.5},
        "images": evaluated,
        "buildings": {row["building"]: row["classes"] for row in evaluated},
        "aggregate": {
            "crack": {
                "true_positive": 4,
                "predicted_pixels": 4,
                "positive_pixels": 4,
                "positive_buildings": 2,
                "precision": 1.0,
                "recall": 1.0,
                "dice": 1.0,
                "iou": 1.0,
            }
        },
    }
    report = write(
        tmp_path / "evaluation.json",
        {"manifest_sha256": sha256(reserve), "reviewed": 2, "buildings": 2, "results": {"fcd": result}},
    )
    decision = {
        "state": "published",
        "approved_by": "synthetic",
        "approved_at": "synthetic",
        "license_review": "synthetic",
        "independent_buildings_review": "synthetic",
        "weights_sha256": digest,
        "evaluation_report": report.name,
        "evaluation_sha256": sha256(report),
        "reserve_manifest": reserve.name,
        "quality_acceptance": {"crack": {"precision": 0.8, "recall": 0.8, "positive_buildings": 2}},
    }
    publication = folder / "publication.json"
    assert available(tmp_path) == []
    write(publication, decision)
    assert published(tmp_path, "fcd", "synthetic-v2").experimental is False
    assert available(tmp_path)[0]["version"] == "synthetic-v2"
    with pytest.raises(ValueError, match="pilotos"):
        published(tmp_path, "fcd", "pilot01")
    # Ni siquiera una decisión con nueva huella puede aceptar conteos incoherentes.
    result["aggregate"]["crack"]["precision"] = 0.9
    write(
        report,
        {"manifest_sha256": sha256(reserve), "reviewed": 2, "buildings": 2, "results": {"fcd": result}},
    )
    assert available(tmp_path) == []
    decision["evaluation_sha256"] = sha256(report)
    write(publication, decision)
    assert available(tmp_path) == []

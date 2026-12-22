"""Calcula un sector fotogramétrico de mayor resolución sobre cámaras existentes."""

import argparse
import json
import shutil
from pathlib import Path

import numpy as np
import pycolmap
from facade_control import measure
from facade_lab import basis, dense, texture


def clip_front(footprint):
    points = np.asarray(footprint)
    result = []
    for a, b in zip(points, np.roll(points, -1, axis=0), strict=True):
        da, db = (v[1] - 0.33 * v[0] - 0.15 for v in (a, b))
        if da <= 0:
            result.append(a.tolist())
        if (da <= 0) != (db <= 0):
            result.append((a + da / (da - db) * (b - a)).tolist())
    return result


def finish(binary, parent, images):
    detail = parent / "detail-entrance"
    rec = pycolmap.Reconstruction(parent / "sparse/0")
    crop = json.loads((parent / "crop-v3.json").read_text())
    crop.update(
        basis=basis(rec).tolist(),
        footprint=clip_front(crop["footprint"]),
        max_edge=0.07,
        max_faces=350_000,
        texture_image_size=4368,
        mipmaps=False,
    )
    (detail / "crop.json").write_text(json.dumps(crop, indent=2))
    shutil.copytree(parent / "review", detail / "review")
    (detail / "review.txt").write_text("IMG_4305.JPG\nIMG_4334.JPG\n")
    texture(binary, detail, images, crop)
    report = json.dumps(measure(detail), indent=2)
    (detail / "facade/control.json").write_text(report, encoding="utf-8")
    print(report)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("binary", type=Path)
    parser.add_argument("parent", type=Path)
    parser.add_argument("images", type=Path)
    parser.add_argument("--finish", action="store_true")
    args = parser.parse_args()
    binary, parent, images = args.binary, args.parent, args.images
    if args.finish:
        finish(binary, parent, images)
        return
    detail = parent / "detail-entrance"
    sparse = detail / "sparse/0"
    sparse.mkdir(parents=True)
    rec = pycolmap.Reconstruction(parent / "sparse/0")
    selection = {
        f"IMG_{i}.JPG"
        for i in [4302, 4303, 4304, 4306, 4307, 4308, 4331, 4332, 4333, 4335, 4336]
    }
    if not selection <= {im.name for im in rec.images.values()}:
        raise ValueError("Faltan cámaras del sector")
    for image in list(rec.images.values()):
        if image.name not in selection:
            rec.deregister_frame(image.frame_id)
    if rec.num_reg_images() != len(selection):
        raise ValueError("El sector incluye cámaras ajenas")
    rec.write(sparse)
    (detail / "images.txt").write_text("\n".join(sorted(selection)))
    dense(binary, detail, images, image_size=3000, sources=5)


if __name__ == "__main__":
    main()

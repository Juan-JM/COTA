"""Fusiona geometrías registradas en el mismo marco sin completar huecos."""

import hashlib
import json
import struct
import sys
from pathlib import Path
import shutil

import cv2
import numpy as np
from cota.modules.geometry.infrastructure.surface import read_surface


def normals(triangles):
    n = np.cross(triangles[:, 1] - triangles[:, 0], triangles[:, 2] - triangles[:, 0])
    return n / np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-12)


class SurfaceCoverage:
    def __init__(self, triangles, tolerance=0.012):
        self.triangles = triangles
        self.normal = normals(triangles)
        self.centers = np.ascontiguousarray(triangles.mean(axis=1), dtype=np.float32)
        self.index = cv2.flann_Index(self.centers, {"algorithm": 1, "trees": 4})
        self.tolerance = tolerance
        self.lower = triangles.min(axis=(0, 1)) - tolerance
        self.upper = triangles.max(axis=(0, 1)) + tolerance

    def covers(self, points, normal):
        result = np.zeros(len(points), dtype=bool)
        inside = np.flatnonzero(
            ((points >= self.lower) & (points <= self.upper)).all(axis=1)
        )
        k = min(16, len(self.triangles))
        for start in range(0, len(inside), 8192):
            rows = inside[start : start + 8192]
            q = np.ascontiguousarray(points[rows], dtype=np.float32)
            indices, _ = self.index.knnSearch(q, k, params={"checks": 64})
            t = self.triangles[indices]
            n = self.normal[indices]
            a, u, v = t[:, :, 0], t[:, :, 1] - t[:, :, 0], t[:, :, 2] - t[:, :, 0]
            w = q[:, None, :] - a
            dot = lambda x, y: np.sum(x * y, axis=2)
            uu, uv, vv = dot(u, u), dot(u, v), dot(v, v)
            wu, wv = dot(w, u), dot(w, v)
            denominator = uu * vv - uv * uv
            valid = denominator > 1e-18
            safe = np.where(valid, denominator, 1)
            s = (vv * wu - uv * wv) / safe
            r = (uu * wv - uv * wu) / safe
            # Una pequeña tolerancia baricéntrica compensa el redondeo de las aristas.
            same = dot(n, normal[rows, None, :]) > 0.5
            covered = (
                valid
                & same
                & (np.abs(dot(n, w)) <= self.tolerance)
                & ((s >= -0.02) & (r >= -0.02) & (s + r <= 1.02))
            )
            result[rows] = covered.any(axis=1)
        return result


def split_triangles(values):
    a, b, c = values.transpose(1, 0, 2)
    ab, bc, ca = (a + b) / 2, (b + c) / 2, (c + a) / 2
    return np.stack(
        [
            np.stack(s, axis=1)
            for s in ((a, ab, ca), (ab, b, bc), (ca, bc, c), (ab, bc, ca))
        ],
        axis=1,
    ).reshape(-1, 3, values.shape[-1])


def retain_base(base, uv, coverage, depth=2):
    kept, kept_uv = [], []
    removed = 0
    for level in range(depth + 1):
        if not len(base):
            break
        n = normals(base)
        center = base.mean(axis=1)
        center_covered = coverage.covers(center, n)
        vertices = coverage.covers(
            base.reshape(-1, 3), np.repeat(n, 3, axis=0)
        ).reshape(-1, 3)
        all_covered = center_covered & vertices.all(axis=1)
        none_covered = ~center_covered & ~vertices.any(axis=1)
        if level == depth:
            keep, discard = ~center_covered, center_covered
        else:
            keep, discard = none_covered, all_covered
        removed += int(discard.sum())
        kept.append(base[keep])
        kept_uv.append(uv[keep])
        mixed = ~(keep | discard)
        base, uv = split_triangles(base[mixed]), split_triangles(uv[mixed])
    return np.concatenate(kept), np.concatenate(kept_uv), removed


def write_glb(path, parts):
    doc = {
        "asset": {"version": "2.0", "generator": "COTA"},
        "extensionsUsed": ["KHR_materials_unlit"],
        "scene": 0,
        "scenes": [{"nodes": [0]}],
        "nodes": [{"mesh": 0}],
        "meshes": [{"primitives": []}],
        "materials": [],
        "textures": [],
        "samplers": [{"wrapS": 33071, "wrapT": 33071, "minFilter": 9729}],
        "images": [],
        "accessors": [],
        "bufferViews": [],
    }
    binary = bytearray()

    def buffer(data, target=None):
        index = len(doc["bufferViews"])
        info = {"buffer": 0, "byteOffset": len(binary), "byteLength": len(data)}
        if target:
            info["target"] = target
        doc["bufferViews"].append(info)
        binary.extend(data)
        binary.extend(b"\0" * (-len(binary) % 4))
        return index

    for index, (xyz, uv, atlas) in enumerate(parts):
        xyz = np.ascontiguousarray(xyz.reshape(-1, 3), dtype="<f4")
        uv = np.ascontiguousarray(uv.reshape(-1, 2), dtype="<f4")
        if not len(xyz) or len(xyz) != len(uv):
            raise ValueError("Parte sin geometría válida")
        if not np.isfinite(xyz).all() or not np.isfinite(uv).all():
            raise ValueError("Coordenadas no válidas")
        offset = len(doc["accessors"])
        doc["accessors"].extend(
            [
                {
                    "bufferView": buffer(xyz.tobytes(), 34962),
                    "componentType": 5126,
                    "count": len(xyz),
                    "type": "VEC3",
                    "min": xyz.min(axis=0).tolist(),
                    "max": xyz.max(axis=0).tolist(),
                },
                {
                    "bufferView": buffer(uv.tobytes(), 34962),
                    "componentType": 5126,
                    "count": len(uv),
                    "type": "VEC2",
                },
            ]
        )
        png = atlas.read_bytes()
        if not png.startswith(b"\x89PNG\r\n\x1a\n"):
            raise ValueError("Atlas PNG incorrecto")
        doc["images"].append({"bufferView": buffer(png), "mimeType": "image/png"})
        doc["textures"].append({"source": index, "sampler": 0})
        doc["materials"].append(
            {
                "extensions": {"KHR_materials_unlit": {}},
                "pbrMetallicRoughness": {
                    "baseColorTexture": {"index": index},
                    "metallicFactor": 0,
                },
            }
        )
        doc["meshes"][0]["primitives"].append(
            {
                "attributes": {"POSITION": offset, "TEXCOORD_0": offset + 1},
                "material": index,
            }
        )
    doc["buffers"] = [{"byteLength": len(binary)}]
    header = json.dumps(doc, separators=(",", ":")).encode()
    header += b" " * (-len(header) % 4)
    with path.open("xb") as handle:
        handle.write(
            struct.pack(
                "<4sIIII",
                b"glTF",
                2,
                28 + len(header) + len(binary),
                len(header),
                0x4E4F534A,
            )
        )
        handle.write(header)
        handle.write(struct.pack("<I4s", len(binary), b"BIN\0"))
        handle.write(binary)


def main(folder):
    from facade_control import measure

    full = folder / "facade-v3/texture"
    detail = folder / "detail-entrance/facade/texture"
    output = folder / "facade-v5"
    output.mkdir()
    xyz, uv, _ = read_surface(full / "mesh.ply")
    fine, fine_uv, _ = read_surface(detail / "mesh.ply")
    base, high = xyz.reshape(-1, 3, 3), fine.reshape(-1, 3, 3)
    # Ambas mallas provienen exactamente del mismo ajuste de cámaras.
    retained, retained_uv, removed = retain_base(
        base, uv.reshape(-1, 3, 2), SurfaceCoverage(high)
    )
    glb = output / "mesh.glb"
    write_glb(
        glb,
        [
            (retained, retained_uv, full / "texture.png"),
            (high, fine_uv.reshape(-1, 3, 2), detail / "texture.png"),
        ],
    )
    report = {
        "faces": len(retained) + len(high),
        "bytes": glb.stat().st_size,
        "sha256": hashlib.sha256(glb.read_bytes()).hexdigest(),
        "base_input_faces": len(base),
        "detail_input_faces": len(high),
        "base_faces": len(retained),
        "detail_faces": len(high),
        "removed_subfaces": removed,
    }
    (output / "mesh.json").write_text(json.dumps(report, indent=2))
    for name in ("cloud.json", "sparse.glb"):
        shutil.copyfile(folder / "facade-v3" / name, output / name)
    print(json.dumps(report, indent=2), flush=True)
    vertices = np.concatenate([retained, high]).reshape(-1, 3)
    controls = measure(folder, 3, vertices=vertices)
    (output / "control.json").write_text(json.dumps(controls, indent=2))
    print(json.dumps(controls, indent=2))


if __name__ == "__main__":
    main(Path(sys.argv[1]))

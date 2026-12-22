"""PLY texturizado de COLMAP 4.2 a GLB autónomo en los ejes del visor."""

import hashlib
import json
import struct

import cv2
import numpy as np


def read_surface(path):
    with path.open("rb") as stream:
        header = [stream.readline(160).strip() for _ in range(11)]
        if (
            header[:3] != [b"ply", b"format ascii 1.0", b"comment TextureFile texture.png"]
            or not header[3].startswith(b"element vertex ")
            or header[4:7] != [b"property float " + key for key in (b"x", b"y", b"z")]
            or not header[7].startswith(b"element face ")
            or header[8:]
            != [
                b"property list uchar int vertex_indices",
                b"property list uchar float texcoord",
                b"end_header",
            ]
        ):
            raise ValueError("PLY incompatible")
        nv, nf = [int(header[i].split()[-1]) for i in (3, 7)]
        if not (0 < nv <= 2_000_000 and 0 < nf <= 1_000_000):
            raise ValueError("Tamaño de malla no apto para la vista ligera")
        vertices = np.loadtxt(stream, dtype="<f4", max_rows=nv, ndmin=2)
        faces = np.loadtxt(stream, ndmin=2, max_rows=nf + 1)
    if (
        vertices.shape != (nv, 3)
        or faces.shape != (nf, 11)
        or not np.isfinite(vertices).all()
        or not np.isfinite(faces).all()
        or not (faces[:, 0] == 3).all()
        or not (faces[:, 4] == 6).all()
    ):
        raise ValueError("Triangulación incompleta")
    indices = faces[:, 1:4]
    coords = faces[:, 5:]
    if (
        indices.min() < 0
        or indices.max() >= nv
        or not (indices == np.floor(indices)).all()
        or coords.min() < 0
        or coords.max() > 1
    ):
        raise ValueError("Índices o textura fuera de rango")
    # COLMAP deja las seis coordenadas a cero cuando ninguna vista respalda la cara.
    valid = (coords != 0).any(axis=1)
    if not valid.any():
        raise ValueError("Sin caras con textura")
    xyz = vertices[indices[valid].astype(np.int32).reshape(-1)]
    xyz[:, 1:] *= -1
    uv = coords[valid].reshape(-1, 2).astype("<f4")
    uv[:, 1] = 1 - uv[:, 1]
    return xyz, uv, int((~valid).sum())


def export_mesh(directory, output, *, mipmaps=True):
    xyz, uv, missing = read_surface(directory / "mesh.ply")
    png = (directory / "texture.png").read_bytes()
    if (
        not png.startswith(b"\x89PNG\r\n\x1a\n")
        or cv2.imdecode(np.frombuffer(png, np.uint8), cv2.IMREAD_COLOR) is None
    ):
        raise ValueError("Atlas incompleto")
    data = xyz.tobytes() + uv.tobytes() + png
    doc = {
        "asset": {"version": "2.0", "generator": "COTA"},
        "extensionsUsed": ["KHR_materials_unlit"],
        "scene": 0,
        "scenes": [{"nodes": [0]}],
        "nodes": [{"mesh": 0}],
        "meshes": [{"primitives": [{"attributes": {"POSITION": 0, "TEXCOORD_0": 1}, "material": 0}]}],
        "materials": [
            {
                "extensions": {"KHR_materials_unlit": {}},
                "pbrMetallicRoughness": {"baseColorTexture": {"index": 0}, "metallicFactor": 0},
            }
        ],
        "textures": [{"source": 0, "sampler": 0}],
        "samplers": [{"wrapS": 33071, "wrapT": 33071, **({} if mipmaps else {"minFilter": 9729})}],
        "images": [{"bufferView": 2, "mimeType": "image/png"}],
        "buffers": [{"byteLength": len(data)}],
        "bufferViews": [
            {"buffer": 0, "byteLength": xyz.nbytes, "target": 34962},
            {"buffer": 0, "byteOffset": xyz.nbytes, "byteLength": uv.nbytes, "target": 34962},
            {"buffer": 0, "byteOffset": xyz.nbytes + uv.nbytes, "byteLength": len(png)},
        ],
        "accessors": [
            {
                "bufferView": 0,
                "componentType": 5126,
                "count": len(xyz),
                "type": "VEC3",
                "min": xyz.min(0).tolist(),
                "max": xyz.max(0).tolist(),
            },
            {"bufferView": 1, "componentType": 5126, "count": len(uv), "type": "VEC2"},
        ],
    }
    header = json.dumps(doc, separators=(",", ":")).encode()
    header += b" " * (-len(header) % 4)
    data += b"\0" * (-len(data) % 4)
    blob = (
        struct.pack("<4sIIII", b"glTF", 2, 28 + len(header) + len(data), len(header), 0x4E4F534A)
        + header
        + struct.pack("<I4s", len(data), b"BIN\0")
        + data
    )
    output.write_bytes(blob)
    return {
        "bytes": len(blob),
        "sha256": hashlib.sha256(blob).hexdigest(),
        "faces": len(xyz) // 3,
        "untextured_faces": missing,
    }

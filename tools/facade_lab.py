"""Reconstrucción local de la muestra Building de Agisoft con COLMAP 4.2."""

import argparse
import json
from pathlib import Path

import numpy as np
import pycolmap
from cota.modules.geometry.infrastructure.dense import count_elements, execute
from cota.modules.geometry.infrastructure.scene import export_points
from cota.modules.geometry.infrastructure.surface import export_mesh


def run_colmap(binary, folder, stage, **options):
    execute(binary.resolve(), stage, options, folder, lambda: None)


def dense(binary, folder, images, *, image_size=2000, sources=6):
    workspace = folder / "dense"
    workspace.mkdir()
    run_colmap(
        binary,
        workspace,
        "image_undistorter",
        image_path=images,
        input_path=folder / "sparse/0",
        output_path=workspace,
        max_image_size=image_size,
    )
    config = workspace / "stereo/patch-match.cfg"
    lines = config.read_text().splitlines()
    config.write_text(
        "\n".join(
            f"__auto__, {sources}" if s.startswith("__auto__") else s for s in lines
        )
        + "\n"
    )
    run_colmap(
        binary,
        workspace,
        "patch_match_stereo",
        workspace_path=workspace,
        **{
            "PatchMatchStereo.max_image_size": image_size,
            "PatchMatchStereo.cache_size": 3,
            "PatchMatchStereo.gpu_index": 0,
            "PatchMatchStereo.num_iterations": 3,
        },
    )
    run_colmap(
        binary,
        workspace,
        "stereo_fusion",
        workspace_path=workspace,
        output_path=workspace / "fused.ply",
        input_type="geometric",
        **{"StereoFusion.cache_size": 3, "StereoFusion.num_threads": 6},
    )
    run_colmap(
        binary,
        workspace,
        "delaunay_mesher",
        input_path=workspace,
        output_path=workspace / "reference.ply",
        **{"DelaunayMeshing.num_threads": 6},
    )


def basis(rec):
    up = -np.mean(
        [im.cam_from_world().rotation.matrix()[1] for im in rec.images.values()], axis=0
    )
    up /= np.linalg.norm(up)
    right = np.cross(up, [0, 0, 1])
    if np.linalg.norm(right) < 0.01:
        right = np.cross(up, [1, 0, 0])
    right /= np.linalg.norm(right)
    return np.stack([right, np.cross(right, up), up], axis=1)


def in_perimeter(xyz_local, footprint, heights):
    x, y, z = xyz_local.T
    inside = np.zeros(len(xyz_local), dtype=bool)
    for a, b in zip(footprint, np.roll(footprint, -1, axis=0), strict=True):
        if a[1] != b[1]:
            crossing = (y < a[1]) != (y < b[1])
            inside ^= crossing & (x < a[0] + (y - a[1]) * (b[0] - a[0]) / (b[1] - a[1]))
    return inside & (z >= heights[0]) & (z <= heights[1])


def crop_mesh(src, dest, frame, footprint, heights, max_edge=None):
    with src.open("rb") as stream:
        header = [stream.readline().strip() for _ in range(9)]
        if (
            header[:2] != [b"ply", b"format binary_little_endian 1.0"]
            or header[3:6] != [b"property float " + axis for axis in (b"x", b"y", b"z")]
            or header[7:] != [b"property list uchar int vertex_index", b"end_header"]
        ):
            raise ValueError("Formato de malla de COLMAP inesperado")
        vertex_count, face_count = (int(header[i].split()[-1]) for i in (2, 6))
        xyz = np.fromfile(stream, "<f4", count=vertex_count * 3).reshape(-1, 3)
        dtype = np.dtype([("n", "u1"), ("index", "<i4", 3)])
        faces = np.fromfile(stream, dtype, count=face_count)
    if len(faces) != face_count or (faces["n"] != 3).any():
        raise ValueError("Malla incompleta")
    inside = in_perimeter(xyz @ frame, footprint, heights)
    faces = faces[inside[faces["index"]].all(axis=1)]
    if max_edge is not None:
        triangles = xyz[faces["index"]]
        longest = np.linalg.norm(
            triangles - np.roll(triangles, -1, axis=1), axis=2
        ).max(axis=1)
        faces = faces[longest <= max_edge]
    if not len(faces):
        raise ValueError(
            "El recorte no contiene caras. Comprueba perímetro y orientación."
        )
    unique, inverse = np.unique(faces["index"], return_inverse=True)
    faces["index"] = inverse.reshape(-1, 3)
    header[2] = f"element vertex {len(unique)}".encode()
    header[6] = f"element face {len(faces)}".encode()
    with dest.open("xb") as stream:
        stream.write(b"\n".join(header) + b"\n")
        xyz[unique].tofile(stream)
        faces.tofile(stream)
    return len(faces)


def texture(binary, folder, images, crop, version=1):
    rec = pycolmap.Reconstruction(folder / "sparse/0")
    frame = np.array(crop["basis"]) if "basis" in crop else basis(rec)
    dense = folder / "dense"
    output = folder / ("facade" if version == 1 else f"facade-v{version}")
    output.mkdir()
    polygon = np.array(crop["footprint"], dtype=float)
    face_count = crop_mesh(
        dense / "reference.ply",
        output / "selected.ply",
        frame,
        polygon,
        crop["heights"],
        crop.get("max_edge"),
    )
    run_colmap(
        binary,
        output,
        "mesh_simplifier",
        input_path=output / "selected.ply",
        output_path=output / "light.ply",
        **{
            "MeshSimplification.target_face_ratio": min(
                1.0, crop.get("max_faces", 250_000) / face_count
            )
        },
    )
    rectified = output / "textures-source"
    rectified.mkdir()
    run_colmap(
        binary,
        output,
        "image_undistorter",
        image_path=images,
        input_path=folder / "sparse/0",
        output_path=rectified,
        max_image_size=crop.get("texture_image_size", 3200),
    )
    textured = output / "texture"
    textured.mkdir()
    run_colmap(
        binary,
        output,
        "mesh_texturer",
        workspace_path=rectified,
        input_path=output / "light.ply",
        output_path=textured,
        output_type="TXT",
        **{
            "MeshTextureMapping.num_threads": 6,
            "MeshTextureMapping.inpaint_radius": crop.get("atlas_border_radius", 0),
            "MeshTextureMapping.texture_scale_factor": crop.get(
                "texture_scale_factor", 0.65
            ),
            "MeshTextureMapping.atlas_patch_padding": crop.get("texture_padding", 2),
        },
    )
    from PIL import Image

    atlas = textured / "texture.png"
    with Image.open(atlas) as im:
        if max(im.size) > 8192:
            im.thumbnail((8192, 8192), Image.Resampling.LANCZOS)
            im.save(textured / "texture-8192.png")
    limited = textured / "texture-8192.png"
    if limited.is_file():
        atlas.rename(textured / "texture-full.png")
        limited.rename(atlas)
    result = export_mesh(
        textured, output / "mesh.glb", mipmaps=crop.get("mipmaps", version == 1)
    )
    print(
        json.dumps(
            {
                "faces_unclipped": count_elements(dense / "reference.ply", b"face"),
                "faces_selected": face_count,
                "mesh": result,
            },
            indent=2,
        )
    )
    (output / "mesh.json").write_text(json.dumps(result, indent=2))
    points = list(rec.points3D.values())
    retained = in_perimeter(
        np.array([p.xyz for p in points]) @ frame, polygon, crop["heights"]
    )
    cloud = export_points(
        rec,
        output / "sparse.glb",
        points=[p for p, keep in zip(points, retained, strict=True) if keep],
    )
    cloud["points"] = int(retained.sum())
    (output / "cloud.json").write_text(json.dumps(cloud, indent=2))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("profile", choices=["dense", "texture"])
    parser.add_argument("binary", type=Path)
    parser.add_argument("folder", type=Path)
    parser.add_argument("images", type=Path)
    parser.add_argument("--crop", type=Path)
    parser.add_argument("--version", type=int, choices=[1, 2, 3], default=1)
    args = parser.parse_args()
    if args.profile == "dense":
        dense(args.binary, args.folder, args.images)
    else:
        if args.crop is None:
            parser.error("texture requiere --crop")
        texture(
            args.binary,
            args.folder,
            args.images,
            json.loads(args.crop.read_text()),
            args.version,
        )


if __name__ == "__main__":
    main()

"""MVS local opcional. Cada intento trabaja solo en su propia carpeta."""

import hashlib
import os
import subprocess
import time
from pathlib import Path


def execute(exe, stage, options, folder, tick, timeout=3600):
    args = [str(exe), stage]
    for key, value in options.items():
        args.extend(["--" + key, str(value)])
    with (folder / (stage + ".log")).open("xb") as log:
        tick()
        deadline = time.monotonic() + timeout
        with subprocess.Popen(args, stdout=log, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL) as proc:
            try:
                while proc.poll() is None:
                    remaining = deadline - time.monotonic()
                    if remaining <= 0:
                        raise TimeoutError(stage)
                    try:
                        proc.wait(timeout=min(5, remaining))
                    except subprocess.TimeoutExpired:
                        tick()
            finally:
                if proc.poll() is None:
                    proc.kill()
                    proc.wait()
            if proc.returncode:
                raise RuntimeError(stage)


def stages(folder, model):
    dense = folder / "dense"
    yield (
        "image_undistorter",
        {
            "image_path": folder / "frames",
            "input_path": folder / "sparse" / str(model),
            "output_path": dense,
            "max_image_size": 1600,
        },
    )
    yield (
        "patch_match_stereo",
        {
            "workspace_path": dense,
            "PatchMatchStereo.max_image_size": 1600,
            "PatchMatchStereo.cache_size": 3,
            "PatchMatchStereo.gpu_index": 0,
        },
    )
    yield (
        "stereo_fusion",
        {
            "workspace_path": dense,
            "output_path": dense / "fused.ply",
            "input_type": "geometric",
            "StereoFusion.cache_size": 3,
            "StereoFusion.num_threads": 4,
        },
    )
    yield (
        "delaunay_mesher",
        {
            "input_path": dense,
            "output_path": dense / "reference.ply",
            "DelaunayMeshing.num_threads": 4,
        },
    )
    yield (
        "mesh_simplifier",
        {
            "input_path": dense / "reference.ply",
            "output_path": dense / "light.ply",
            "MeshSimplification.target_face_ratio": 0.35,
        },
    )
    yield (
        "mesh_texturer",
        {
            "workspace_path": dense,
            "input_path": dense / "light.ply",
            "output_path": dense / "texture",
            "MeshTextureMapping.num_threads": 4,
            "MeshTextureMapping.inpaint_radius": 0,
            "MeshTextureMapping.apply_color_correction": 0,
            "output_type": "TXT",
        },
    )


def count_elements(path, element):
    with path.open("rb") as file:
        for _ in range(64):
            line = file.readline(512).strip()
            if line.startswith(b"element " + element + b" "):
                count = int(line.split()[-1])
                if count > 0:
                    return count
                break
            if not line or line == b"end_header":
                break
    raise ValueError("Geometría vacía")


def enrich(folder, result, tick):
    exe = os.getenv("COTA_COLMAP_CUDA")
    if not exe:
        return
    stage = "config"
    try:
        binary = Path(exe)
        if not binary.is_absolute() or not binary.is_file():
            raise ValueError("Ruta de COLMAP inválida")
        with binary.open("rb") as executable:
            result["mvs"] = {
                "executable_sha256": hashlib.file_digest(executable, "sha256").hexdigest(),
                "max_image_size": 1600,
                "fusion": "geometric",
                "mesher": "delaunay",
                "face_ratio": 0.35,
            }
        dense = folder / "dense"
        dense.mkdir()
        for stage, options in stages(folder, result["model"]):
            if stage == "mesh_texturer":
                (dense / "texture").mkdir()
            execute(binary, stage, options, dense, tick)
            if stage == "stereo_fusion":
                result.update(dense=True, dense_points=count_elements(dense / "fused.ply", b"vertex"))
            if stage == "delaunay_mesher":
                result["reference_faces"] = count_elements(dense / "reference.ply", b"face")
        stage = "glb"
        from .surface import export_mesh

        tick()
        mesh = export_mesh(dense / "texture", folder / "mesh.glb")
        result.update(
            state="mesh",
            mesh=mesh,
            reason="Superficie estimada a partir de vistas coincidentes. Los huecos no se pueden evaluar.",
        )
    except InterruptedError:
        raise
    except (OSError, RuntimeError, ValueError, OverflowError):
        result.update(
            failed_stage=stage,
            reason=f"No se completó la superficie en {stage}. Se conserva la nube dispersa.",
        )

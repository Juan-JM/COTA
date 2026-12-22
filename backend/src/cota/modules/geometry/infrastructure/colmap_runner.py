from pathlib import Path
import pycolmap as col


def reconstruct(directory: Path):
    database = directory / "sfm.db"
    frames = directory / "frames"
    result = directory / "sparse"
    result.mkdir()
    opts = col.FeatureExtractionOptions()
    opts.max_image_size = 1600
    opts.sift.max_num_features = 4096
    opts.num_threads = 4
    col.extract_features(
        database, frames, camera_mode=col.CameraMode.SINGLE, extraction_options=opts, device=col.Device.cpu
    )
    pairs = col.SequentialPairingOptions()
    pairs.overlap = 5
    matching = col.FeatureMatchingOptions()
    matching.num_threads = 4
    col.match_sequential(database, matching_options=matching, pairing_options=pairs, device=col.Device.cpu)
    config = col.IncrementalPipelineOptions()
    config.num_threads = 4
    config.min_model_size = 4
    models = col.incremental_mapping(database, frames, result, options=config)
    if not models:
        raise ValueError("No se pudieron recuperar las cámaras")
    idx = max(models, key=lambda i: models[i].num_reg_images())
    m = models[idx]
    return dict(
        version=col.__version__,
        model=idx,
        cameras=sorted(x.name for x in m.images.values()),
        points=m.num_points3D(),
        mean_error_px=m.compute_mean_reprojection_error(),
        units="relative",
    )

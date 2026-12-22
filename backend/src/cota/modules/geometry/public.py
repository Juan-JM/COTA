def directory(root, org, visit, attempt):
    return root / "tenants" / str(org) / "visits" / str(visit) / "reconstructions" / str(attempt)


def build(path, folder, quality, shot, tick, sector_id):
    from .infrastructure.scene import build as run

    return run(path, folder, quality, shot, tick, sector_id)


def reconstruct(directory):
    from .infrastructure.colmap_runner import reconstruct as run

    return run(directory)

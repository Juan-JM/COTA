"""Ensayo reproducible de la toma orbital, en un directorio nuevo."""

import json, sys, time
from pathlib import Path
from cota.modules.geometry.public import reconstruct
from cota.modules.media.public import sample


def run(video, folder):
    start = time.perf_counter()
    if not (folder / "sample.json").exists():
        meta = sample(video, folder / "frames")
        (folder / "sample.json").write_text(json.dumps(meta, indent=2))
    result = reconstruct(folder)
    result["elapsed_s"] = round(time.perf_counter() - start, 2)
    (folder / "scene.json").write_text(json.dumps(result, indent=2))
    print(result)


if __name__ == "__main__":
    run(*map(Path, sys.argv[1:]))

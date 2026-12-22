import shutil
import subprocess
from hashlib import file_digest
from io import BytesIO
from pathlib import Path

from PIL import Image, ImageOps

from cota.modules.inspections.public import Files
from cota.shared.ports import Error, require


def fingerprint(path):
    with path.open("rb") as stream:
        return file_digest(stream, "sha256").hexdigest(), path.stat().st_size


class ReportFiles:
    def __init__(self, root: Path, org):
        self.originals = Files(root, org)
        self.folder = root / "tenants" / str(org) / "visits"

    def directory(self, report):
        return self.folder / str(report["visit_id"]) / "reports" / str(report["id"])

    def photo(self, media, pts):
        path = self.originals.path(media, raw=True)
        try:
            require(
                fingerprint(path) == (media["sha256"], media["size"]),
                409,
                "La huella del original no coincide.",
            )
            if media["mime"].startswith("image/"):
                with Image.open(path) as source:
                    image = ImageOps.exif_transpose(source).convert("RGB")
            else:
                # Preserve source timestamps and select an exact presentation timestamp.
                frame = subprocess.check_output(
                    [
                        "ffmpeg",
                        "-v",
                        "error",
                        "-protocol_whitelist",
                        "file",
                        "-copyts",
                        "-i",
                        str(path),
                        "-map",
                        "0:v:0",
                        "-an",
                        "-vf",
                        f"select=eq(pts\\,{int(pts)})",
                        "-fps_mode",
                        "passthrough",
                        "-frames:v",
                        "1",
                        "-f",
                        "image2pipe",
                        "-vcodec",
                        "png",
                        "-threads",
                        "1",
                        "pipe:1",
                    ],
                    timeout=180,
                    stderr=subprocess.DEVNULL,
                )
                with Image.open(BytesIO(frame)) as source:
                    image = source.convert("RGB")
            image.thumbnail((1400, 1000))
            rendered = BytesIO()
            image.save(rendered, format="PNG")
            rendered.seek(0)
            return rendered
        except (OSError, ValueError, subprocess.SubprocessError) as error:
            raise Error(
                409, "El original o instante indicado no está disponible para el informe."
            ) from error

    def write(self, report, render):
        directory = self.directory(report)
        directory.mkdir(parents=True, exist_ok=False)
        try:
            render(directory)
            result = {}
            for format in ("pdf", "csv"):
                digest, size = fingerprint(directory / f"report.{format}")
                result.update({f"{format}_sha256": digest, f"{format}_size": size})
            return result
        except Exception:
            shutil.rmtree(directory, ignore_errors=True)
            raise

    def download(self, report, format):
        path = self.directory(report) / f"report.{format}"
        try:
            require(
                fingerprint(path) == (report[f"{format}_sha256"], report[f"{format}_size"]),
                409,
                "El archivo del informe no coincide con su huella.",
            )
        except OSError as error:
            raise Error(404, "El archivo del informe no está disponible.") from error
        return path

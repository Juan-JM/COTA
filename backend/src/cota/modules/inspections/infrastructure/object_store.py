from pathlib import Path
import hashlib, subprocess, os
from cota.shared.ports import require, Error
from cota.modules.media.public import probe


class Files:
    def __init__(self, root, org):
        self.folder = root / "tenants" / str(org) / "visits"

    def path(self, item, raw=False):
        return (
            self.folder
            / str(item["visit_id"])
            / ("raw" if raw else "staging")
            / str(item.get("upload_id", item["id"]))
        )

    def append(self, item, data):
        path = self.path(item)
        path.parent.mkdir(parents=True, exist_ok=True)
        require(not self.path(item, True).exists(), 409, "El archivo ya se publicó.")
        with path.open("r+b" if path.exists() else "w+b") as f:
            require(f.seek(0, 2) >= item["received"], 409, "El fragmento previo no está disponible.")
            f.seek(item["received"])
            f.write(data)
            f.truncate()
            f.flush()
            os.fsync(f.fileno())

    def publish(self, item):
        raw = self.path(item, True)
        path = raw if raw.exists() else self.path(item)
        with path.open("rb") as stream:
            require(
                path.stat().st_size == item["size"]
                and hashlib.file_digest(stream, "sha256").hexdigest() == item["sha256"],
                422,
                "La huella final no coincide.",
            )
            stream.seek(0)
            magic = stream.read(16)
        ext = Path(item["name"]).suffix.lower()
        kind = {
            "jpeg": "image/jpeg",
            "png": "image/png",
            "webm": "video/webm",
            "mp4": "video/mp4",
            "mov": "video/quicktime",
        }
        expected = "jpeg" if ext == ".jpg" else ext[1:]
        if magic.startswith(b"\xff\xd8\xff"):
            fmt = "jpeg"
        elif magic.startswith(b"\x89PNG\r\n\x1a\n"):
            fmt = "png"
        elif magic.startswith(bytes.fromhex("1a45dfa3")):
            fmt = "webm"
        elif magic[4:8] == b"ftyp":
            fmt = "mov" if magic[8:12] == b"qt  " else "mp4"
        else:
            fmt = None
        require(fmt and fmt == expected, 422, "El contenido no corresponde al formato indicado.")
        try:
            meta = probe(path)
            stream = meta["streams"][0]
            require(0 < stream["width"] * stream["height"] <= 50_000_000, 422, "Resolución no admitida.")
            if fmt == "webm":
                require(stream["codec_name"] in {"vp8", "vp9", "av1"}, 422, "Códec incompatible.")
            subprocess.run(
                [
                    "ffmpeg",
                    "-v",
                    "error",
                    "-xerror",
                    "-threads",
                    "2",
                    "-protocol_whitelist",
                    "file",
                    "-i",
                    str(path),
                    "-frames:v",
                    "1",
                    "-f",
                    "null",
                    "-",
                ],
                timeout=30,
                check=True,
                stderr=subprocess.DEVNULL,
            )
        except (ValueError, KeyError, subprocess.SubprocessError):
            raise Error(422, "No se pudo decodificar la imagen.") from None
        if raw != path:
            raw.parent.mkdir(exist_ok=True)
            path.rename(raw)
            raw.chmod(0o444)
        return kind[fmt]

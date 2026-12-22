"""Carga local autenticada de ejemplos. Requiere el trabajador de tools/dev.py."""

import argparse
import json
import os
import subprocess
import time
from getpass import getpass
from hashlib import sha256
from uuid import UUID, uuid4

from cota.api import app, prefix
from cota.bootstrap import database, storage
from cota.modules.geometry.public import directory
from cota.modules.identity.public import identity
from cota.modules.tenancy.public import scope
from cota.shared.postgres import Postgres
from dev import check_local_settings
from fastapi.testclient import TestClient
from local_db import root
from local_db import storage as local

SPACE = "COTA · Demostración"
DATA = root.parent / "Cota3D-data"
CACHE = DATA / "demo/v2"
EXAMPLES = [
    (
        "PATIO",
        "Centro Cultural Patio",
        "Cultural",
        "Simulación · Patio y lucernario",
        "2026-12-10T14:00:00Z",
    ),
    (
        "JARDIN",
        "Residencial Jardín",
        "Vivienda",
        "Simulación · Balcones y terrazas",
        "2026-12-12T17:00:00Z",
    ),
    (
        "ALBA",
        "Torre Alba",
        "Oficinas",
        "Simulación · Fachada y parasoles",
        "2026-12-14T13:30:00Z",
    ),
]


def check(ok, message):
    if not ok:
        raise RuntimeError(message)


def publish_mesh(session, org, media, folder):
    # La importación es independiente de COLMAP. Su origen queda en manifiesto, trabajo y auditoría.
    model = (folder / "model.glb").read_bytes()
    spec = json.loads((folder / "model.json").read_text())
    digest = sha256(model).hexdigest()
    check(model[:4] == b"glTF" and digest == spec["sha256"], "Malla alterada")
    with database().begin() as connection:
        db = Postgres(connection)
        me = identity(db, storage()).session(session, True)
        roles = scope(db, me, org)
        check(
            "owner" in roles and db.count("memberships") == 1,
            "La demostración requiere un espacio privado",
        )
        item = db.one("media", id=UUID(media["id"]))
        visit = item["visit_id"]
        check(item["sha256"] == spec["videoHash"], "El video no corresponde a la malla")
        check(
            db.one("visits", id=visit, lock=True)["state"] == "reviewable",
            "Falta calidad",
        )
        quality = db.one("quality", media_id=item["id"], visit_id=visit)["result"]
        check(
            quality["shots"] == 1 and len(quality["frames"]) == 240,
            "Secuencia incompatible",
        )
        poses = [
            {"position": p["position"], "pts": quality["frames"][p["ordinal"]]["pts"]}
            for p in spec["poses"]
        ]
        attempt = uuid4()
        path = directory(storage(), db.org, visit, attempt)
        path.mkdir(parents=True)
        artifact = {"sha256": digest, "bytes": len(model)}
        manifest = {
            "state": "simulation",
            "triangles": spec["triangles"],
            "poses": poses,
            "time_base": quality["time_base"],
            "artifact": artifact,
            "video_sha256": item["sha256"],
        }
        (path / "model.glb").write_bytes(model)
        (path / "manifest.json").write_text(json.dumps(manifest))
        job = db.insert(
            "jobs",
            kind="simulation_import",
            visit_id=visit,
            request_key=str(item["id"]),
            fingerprint=digest,
            state="completed",
            attempts=1,
            attempt_id=attempt,
        )
        row = db.insert(
            "scenes",
            media_id=item["id"],
            visit_id=visit,
            shot=0,
            job_id=job["id"],
            attempt_id=attempt,
            manifest=manifest,
        )
        db.audit("geometry.simulation_imported", row["id"])


class Demo:
    def __init__(self, client):
        self.client = client
        self.org = ""

    def call(self, path, body=None, **headers):
        headers.update({"Origin": os.environ["APP_ORIGIN"], "X-Organization": self.org})
        if body is not None:
            headers["X-CSRF-Token"] = self.client.get(prefix + "/auth/csrf").json()[
                "token"
            ]
        if isinstance(body, bytes):
            reply = self.client.patch(prefix + path, content=body, headers=headers)
        elif body is None:
            reply = self.client.get(prefix + path, headers=headers)
        else:
            reply = self.client.post(prefix + path, json=body, headers=headers)
        check(reply.is_success, f"{path} HTTP {reply.status_code}")
        return reply.json()

    def select(self):
        spaces = [x for x in self.call("/organizations") if x["name"] == SPACE]
        check(len(spaces) <= 1, "Nombre ambiguo")
        if not spaces:
            self.org = self.call("/organizations", {"name": SPACE, "inspector": True})[
                "active_org"
            ]
            with database().begin() as conn:
                db = Postgres(conn)
                me = identity(db, storage()).session(self.client.cookies["sid"])
                scope(db, me, self.org)
                db.audit("demo.created", self.org)
        else:
            self.org = spaces[0]["id"]
            self.call("/session/organization", {"org_id": self.org})
        with database().begin() as conn:
            db = Postgres(conn)
            me = identity(db, storage()).session(self.client.cookies["sid"])
            roles = scope(db, me, self.org)
            check(
                "owner" in roles
                and "inspector" in roles
                and db.count("memberships") == 1
                and db.one(
                    "audit", actor=me["id"], action="demo.created", resource=self.org
                ),
                "Ese nombre ya corresponde a otro espacio. No se modificó.",
            )

    def wait(self, job):
        for _ in range(480):
            state = self.call("/jobs/" + job)["state"]
            if state == "completed":
                return
            check(
                state in ("queued", "running"),
                "Trabajo interrumpido. Revisa el trabajador.",
            )
            time.sleep(1)
        raise TimeoutError("Comprueba que tools/dev.py esté activo")

    def load(self, code, name, kind, title, captured):
        folder = CACHE / code
        data = (folder / "orbit.webm").read_bytes()
        digest = sha256(data).hexdigest()
        check(
            digest == json.loads((folder / "model.json").read_text())["videoHash"],
            "Video alterado",
        )
        b = next((v for v in self.call("/buildings") if v["code"] == code), None)
        if not b:
            b = self.call(
                "/buildings",
                {
                    "code": code,
                    "name": name,
                    "kind": kind,
                    "address": "Edificio simulado",
                },
            )
        check(b["name"] == name, "Código de edificio en uso")
        path = "/buildings/" + b["id"]
        detail = self.call(path)
        sectors = []
        for key, label, element, material in [
            (
                "EXT",
                "Envolvente exterior",
                "Paños de fachada",
                "Vidrio simulado",
            ),
            (
                "TOP",
                "Cubierta",
                "Remate",
                "Hormigón simulado",
            ),
        ]:
            sector = next((s for s in detail["sectors"] if s["code"] == key), None)
            if not sector:
                sector = self.call(
                    path + "/sectors", {"code": key, "name": label, "kind": "Exterior"}
                )
            if not any(e["sector_id"] == sector["id"] for e in detail["elements"]):
                self.call(
                    "/sectors/" + sector["id"] + "/elements",
                    {"name": element, "material": material},
                )
            sectors.append(sector["id"])
        visit = next(
            (
                v
                for v in self.call("/visits")
                if v["building_id"] == b["id"] and v["scope"] == title
            ),
            None,
        )
        if not visit:
            visit = self.call(
                "/visits",
                {
                    "building_id": b["id"],
                    "scope": title,
                    "sector_ids": sectors,
                    "captured_at": captured,
                },
            )
        path = "/visits/" + visit["id"]
        info = self.call(path)
        if not info["media"]:
            upload = self.call(
                path + "/uploads",
                {
                    "name": code.lower() + ".webm",
                    "source": "Simulación original · órbita de cámara en Three.js",
                    "attribution": "COTA",
                    "license": "Demostración interna",
                    "sector_id": sectors[0],
                    "sha256": digest,
                    "size": len(data),
                },
            )
            url = "/uploads/" + upload["id"]
            for pos in range(upload["received"], len(data), 4194304):
                part = data[pos : pos + 4194304]
                self.call(
                    url,
                    part,
                    **{
                        "Upload-Offset": str(pos),
                        "Upload-Checksum": sha256(part).hexdigest(),
                    },
                )
            self.call(url + "/complete", {})
            info = self.call(path)
        (media,) = info["media"]
        check(media["sha256"] == digest, "La visita ya tiene otro video")
        if info["state"] != "reviewable":
            job = self.call(
                path + "/jobs",
                {"tasks": ["quality"]},
                **{"Idempotency-Key": "demo:" + media["id"]},
            )
            self.wait(job["job_id"])
        scenes = path + "/reconstructions"
        if not self.call(scenes):
            publish_mesh(self.client.cookies["sid"], self.org, media, folder)
        (scene,) = self.call(scenes)
        self.wait(scene["job_id"])
        manifest = self.call("/reconstructions/" + scene["id"] + "/manifest")
        check(
            manifest["state"] == "simulation", "Falta geometría"
        )
        response = self.client.get(
            prefix + "/artifacts/" + scene["id"] + "/content",
            headers={"X-Organization": self.org},
        )
        check(
            response.is_success
            and sha256(response.content).hexdigest() == manifest["artifact"]["sha256"],
            "Error de entrega GLB",
        )
        print(
            code,
            manifest["state"],
            len(manifest["poses"]),
            manifest.get("points", manifest.get("triangles")),
            "SHA-256 OK",
            flush=True,
        )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("email")
    parser.add_argument(
        "--check-web", action="store_true", help="Prueba adicional con Chromium local"
    )
    args = parser.parse_args()
    check_local_settings(os.environ)
    check(
        storage() == local
        and not os.getenv("PGHOSTADDR")
        and not os.getenv("PGSERVICE"),
        "Solo entorno local",
    )
    check(
        all((CACHE / code / "model.json").exists() for code, *_ in EXAMPLES),
        "Ejecuta node tools/render-demo.mjs desde apps/web",
    )
    credentials = {"email": args.email, "password": getpass("Contraseña local: ")}
    with TestClient(app, base_url=os.environ["APP_ORIGIN"]) as client:
        demo = Demo(client)
        demo.call(
            "/auth/login",
            credentials,
        )
        try:
            demo.select()
            for example in EXAMPLES:
                demo.load(*example)
        finally:
            demo.call("/auth/logout", {})
    if args.check_web:
        subprocess.run(
            ["node", "tools/check-demo.mjs"],
            cwd=root / "apps/web",
            input=json.dumps(credentials).encode(),
            check=True,
        )


if __name__ == "__main__":
    main()

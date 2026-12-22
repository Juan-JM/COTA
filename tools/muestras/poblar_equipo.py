"""Población de demostración: equipo por roles, fichas para el pronóstico y órdenes en varios estados.

Usa la API local en marcha (Iniciar COTA.bat) y la cuenta de .env.pruebas. Los datos son inventados.
Las contraseñas del equipo se generan al azar y quedan en .env.equipo, fuera de Git.
"""

import hashlib
import io
import json
import secrets
from datetime import datetime, timedelta, timezone
from pathlib import Path

import requests
from dotenv import dotenv_values
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[2]
URL = "http://127.0.0.1:8000/api/v1"
ORG = "Inspecciones del Oriente"
NOW = datetime.now(timezone(timedelta(hours=-4)))
TEAM = {
    "administracion@example.com": ["admin"],
    "analista@example.com": ["analyst"],
    "inspectora@example.com": ["inspector"],
    "inspector.campo@example.com": ["inspector"],
    "mantenimiento1@example.com": ["maintenance"],
    "mantenimiento2@example.com": ["maintenance"],
    "consulta@example.com": ["reader"],
}
# código: (año, pisos, materiales, última revisión). Inventados para la demostración.
PROFILES = {
    "Alameda": (1928, 3, ["masonry", "stucco"], "swarmp"),
    "Borda": (1962, 7, ["masonry"], "safe"),
    "Broadstairs": (1905, 2, ["masonry", "stucco"], "unsafe"),
    "Cedros": (1978, 9, ["masonry", "concrete"], "unsafe"),
    "Denver": (1996, 4, ["concrete", "glass", "metal"], "safe"),
    "Girasol": (1969, 6, ["masonry"], "swarmp"),
    "Luna": (2008, 3, ["stucco", "concrete"], "safe"),
    "Magdalena": (1910, 5, ["masonry", "stucco", "metal"], "swarmp"),
    "Mirador": (1954, 4, ["natural_stone", "masonry"], "swarmp"),
    "Olivos": (2015, 8, ["concrete", "glass"], None),
    "Parque": (1987, 2, ["stucco", "glass"], "swarmp"),
    "Recoletos": (1935, 8, ["natural_stone", "terra_cotta"], "unsafe"),
    "Rialto": (1973, 12, ["masonry", "concrete", "metal"], "swarmp"),
    "SanJuan": (1890, 2, ["natural_stone"], "unsafe"),
    "Edificio real (prueba de demo)": (1990, 3, ["masonry", "stucco"], None),
}


class Client:
    def __init__(self, email, password):
        self.email, self.password = email, password
        self.s = requests.Session()
        self.s.trust_env = False
        self.s.headers["Origin"] = "http://127.0.0.1:5173"

    def call(self, path, body=None, method=None, version=None, raw=None, **headers):
        method = method or ("GET" if body is None and raw is None else "POST")
        if method != "GET":
            headers["X-CSRF-Token"] = self.s.get(URL + "/auth/csrf", timeout=30).json()["token"]
        if version is not None:
            headers["If-Match"] = str(version)
        reply = self.s.request(
            method, URL + path, json=body, data=raw, headers=headers, timeout=90
        )
        if not reply.ok:
            raise RuntimeError(f"{method} {path} {reply.status_code} {reply.text[:200]}")
        return reply.json() if reply.content else None

    def login(self):
        self.call("/auth/login", {"email": self.email, "password": self.password})
        return self

    def enter(self, org):
        self.s.headers["X-Organization"] = org
        self.call("/session/organization", {"org_id": org})
        return self


def passwords():
    path = ROOT / ".env.equipo"
    saved = dotenv_values(path) if path.exists() else {}
    for email in TEAM:
        saved.setdefault(email, "Cota-" + secrets.token_urlsafe(9))
    path.write_text("".join(f"{email}={value}\n" for email, value in saved.items()), "utf-8")
    return saved


def invitation(storage, email):
    files = sorted((storage / "mail").glob("*.json"), key=lambda f: f.stat().st_mtime_ns, reverse=True)
    for file in files:
        item = json.loads(file.read_text("utf-8"))
        if item["recipient"] == email and item["purpose"] == "invite":
            return item["code"]
    raise RuntimeError("No se encontró la invitación local de " + email)


def team(owner, org):
    storage = Path(dotenv_values(ROOT / ".env")["COTA_DATA_DIR"])
    secret = passwords()
    members = {m["email"] for m in owner.call("/members")}
    clients = {}
    for email, roles in TEAM.items():
        person = Client(email, secret[email])
        if email not in members:
            person.call("/auth/register", {"email": email, "password": secret[email]})
            owner.call("/invites", {"email": email, "roles": roles})
            person.login().call("/invites/accept", {"token": invitation(storage, email)})
        else:
            person.login()
        clients[email] = person.enter(org)
        print("usuario", email, roles[0])
    return clients


def profiles(owner, buildings):
    for code, building in buildings.items():
        if code not in PROFILES:
            continue
        path = f"/buildings/{building['id']}"
        current = owner.call(path + "/risk")["profile"]
        if current["version"]:
            continue
        year, floors, materials, previous = PROFILES[code]
        owner.call(
            path + "/facade-profile",
            {
                "version": 0,
                "year_built": year,
                "floors": floors,
                "materials": materials,
                "previous_result": previous,
            },
        )
        print("ficha", code)


def photo(title):
    """Imagen que se declara como simulación; no representa una reparación real."""
    image = Image.new("RGB", (1280, 800), (232, 236, 234))
    draw = ImageDraw.Draw(image)
    draw.rectangle((40, 40, 1240, 760), outline=(19, 56, 62), width=6)
    big, small = ImageFont.load_default(size=64), ImageFont.load_default(size=36)
    draw.text((100, 260), "SIMULACIÓN", font=big, fill=(19, 56, 62))
    draw.text((100, 370), "Evidencia de ejemplo, no es una reparación real", font=small, fill=(19, 56, 62))
    draw.text((100, 440), title, font=small, fill=(19, 56, 62))
    buffer = io.BytesIO()
    image.save(buffer, "PNG")
    return buffer.getvalue()


def evidence(worker, order, group=None):
    detail = worker.call(f"/orders/{order['id']}")
    if detail["interventions"]:
        return
    data = photo(f"{order['building_name']} {group[:8] if group else ''}")
    upload = worker.call(
        f"/orders/{order['id']}/uploads",
        {
            "name": "evidencia-simulada.png",
            "size": len(data),
            "sha256": hashlib.sha256(data).hexdigest(),
            "source": "Simulación de demostración",
            "attribution": "COTA",
            "license": "Demostración interna",
        },
    )
    if upload["state"] != "complete":
        worker.call(
            f"/order-uploads/{upload['id']}",
            method="PATCH",
            raw=data,
            **{"Upload-Offset": "0", "Upload-Checksum": hashlib.sha256(data).hexdigest()},
        )
        worker.call(f"/order-uploads/{upload['id']}/complete", {})
    worker.call(
        f"/orders/{order['id']}/interventions",
        {
            "upload_id": upload["id"],
            "note": "Simulación: limpieza, sellado y registro fotográfico de la zona.",
            "occurred_at": (NOW - timedelta(hours=3)).isoformat(),
            "group_id": group,
        },
        version=detail["version"],
    )


def assign(owner, order, worker_id, days, instructions):
    owner.call(
        f"/orders/{order['id']}",
        {
            "assignee_id": worker_id,
            "due_on": str(NOW.date() + timedelta(days=days)),
            "instructions": instructions,
        },
        method="PATCH",
        version=order["version"],
    )


def work(owner, clients, buildings):
    ids = {m["email"]: m["user_id"] for m in owner.call("/members")}
    first, second = "mantenimiento1@example.com", "mantenimiento2@example.com"
    plan = {
        "Denver": (first, 10, False),
        "SanJuan": (second, 4, True),
        "Broadstairs": (first, 6, True),
        "Cedros": (second, 2, False),
    }
    names = {b["id"]: code for code, b in buildings.items()}
    for order in owner.call("/orders"):
        code = names[order["building_id"]]
        if code not in plan or order["state"] != "assigned" or order["assignee_email"] in TEAM:
            continue
        email, days, done = plan[code]
        assign(owner, order, ids[email], days, "Simulación. Atender el hallazgo y documentar el resultado.")
        if done:
            evidence(clients[email], order)
        print("orden", code, email)
    parque = buildings["Parque"]["id"]
    orders = [o for o in owner.call("/orders") if o["building_id"] == parque]
    if not orders:
        visit = next(v for v in owner.call("/visits") if v["building_id"] == parque)
        review = owner.call(f"/visits/{visit['id']}/review")
        owner.call(
            "/orders",
            {
                "visit_id": visit["id"],
                "approval_id": review["approval"]["id"],
                "assignee_id": ids[first],
                "due_on": str(NOW.date() + timedelta(days=5)),
                "instructions": "Simulación. Reponer el revestimiento y enviar evidencia.",
            },
        )
        orders = [o for o in owner.call("/orders") if o["building_id"] == parque]
    order = orders[0]
    inspector = clients["inspectora@example.com"]
    for item in inspector.call(f"/orders/{order['id']}")["items"]:
        if item["state"] == "pending":
            evidence(clients[first], order, item["group_id"])
        detail = inspector.call(f"/orders/{order['id']}")
        waiting = next(i for i in detail["items"] if i["group_id"] == item["group_id"])
        if waiting["state"] == "review":
            inspector.call(
                f"/orders/{order['id']}/checks",
                {
                    "intervention_id": waiting["after"]["id"],
                    "approved": True,
                    "reason": "Simulación: evidencia revisada para la demostración.",
                },
                version=detail["version"],
            )
    print("orden Parque verificada")


def main():
    env = dotenv_values(ROOT / ".env.pruebas")
    owner = Client(env["COTA_TEST_EMAIL"], env["COTA_TEST_PASSWORD"]).login()
    org = next(o for o in owner.call("/organizations") if o["name"] == ORG)["id"]
    owner.enter(org)
    buildings = {b["code"]: b for b in owner.call("/buildings")}
    clients = team(owner, org)
    profiles(owner, buildings)
    work(owner, clients, buildings)
    print("--- comprobación")
    for code, building in sorted(buildings.items()):
        forecast = owner.call(f"/buildings/{building['id']}/risk")["forecast"]
        if forecast:
            print(code, forecast["level"], round(forecast["probabilities"]["unsafe"] * 100), "%")
    for order in owner.call("/orders"):
        print(order["building_name"], order["state"], order["assignee_email"])
    for email, person in clients.items():
        if TEAM[email] == ["maintenance"]:
            print(email, "ve", len(person.call("/orders")), "órdenes")


if __name__ == "__main__":
    main()

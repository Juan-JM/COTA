import csv
import hashlib
import io
import subprocess
from uuid import uuid4

import pytest
from maintenance.test_orders import chunk, invite, later_visit, metadata, photo
from PIL import Image

from cota.api import prefix
from cota.modules.reports.infrastructure.object_store import ReportFiles
from cota.modules.reports.infrastructure.render import safe
from cota.shared.ports import Error


def download(browser, report, format):
    return browser.client.get(
        prefix + f"/reports/{report['id']}/download?format={format}",
        headers={"X-Organization": browser.org},
    )


def test_versioned_reports(user):
    user.company()
    building = user.call("/buildings", {"name": "Edificio", "code": "E", "kind": "Oficinas"}, 201)
    sector = user.call(
        f"/buildings/{building['id']}/sectors",
        {"name": "Fachada norte", "code": "F", "kind": "Sector"},
        201,
    )
    visit, _, approval = later_visit(
        user, building, sector, "2026-12-17T12:00:00Z", "Inspección técnica", "confirmed"
    )
    path = f"/visits/{visit['id']}"
    reader = invite(user, ["reader"])
    assert reader.call(path + "/reports")["reports"] == []
    assert reader.call("/reports") == []
    reader.call(path + "/reports", {}, 403)
    first = user.call(path + "/reports", {}, 201)
    assert first["approval_id"] == approval["id"]
    assert first["state"] == "draft"
    assert reader.call(path + "/reports")["reports"] == []
    assert download(reader, first, "pdf").status_code == 404
    for format in ("pdf", "csv"):
        response = download(user, first, format)
        assert response.status_code == 200
        assert "private" in response.headers["cache-control"]
        assert hashlib.sha256(response.content).hexdigest() == first[f"{format}_sha256"]
        assert len(response.content) == first[f"{format}_size"]
    pdf = download(user, first, "pdf").content
    assert pdf.startswith(b"%PDF") and b"/Subtype /Image" in pdf
    rows = list(csv.DictReader(io.StringIO(download(user, first, "csv").content.decode("utf-8-sig"))))
    assert any(
        row["sector"] == "Fachada norte"
        and row["tipo"] == "evidencia"
        and row["pts"] == "0"
        and row["alcance"] == "Inspección técnica"
        for row in rows
    )
    endpoint = f"/reports/{first['id']}/approve"
    user.call(endpoint, {}, 412, **{"If-Match": "999"})
    published = user.call(endpoint, {}, **{"If-Match": str(first["version"])})
    assert published["state"] == "published"
    assert reader.call("/reports")[0]["visit_id"] == visit["id"]
    downloads = user.call("/audit?category=exports")
    assert any(
        row["action"] == "report.download.pdf" and row["resource"] == first["id"] for row in downloads
    )
    reader.call("/audit?category=exports", status=403)
    assert download(reader, first, "pdf").content == pdf
    obsolete = user.call(path + "/reports", {}, 201)
    review = path + "/review"
    user.call(
        review + "/reopen",
        {"reason": "Nueva revisión"},
        method="PATCH",
        **{"If-Match": str(user.call(review)["version"])},
    )
    user.call(f"/reports/{obsolete['id']}/approve", {}, 409, **{"If-Match": str(obsolete["version"])})
    user.call(path + "/reports", {}, 409)
    latest = user.call(
        review + "/approve",
        {
            "mode": "partial",
            "reason": "Revisión posterior",
            "coverage_confirmed": False,
            "pending": ["Comprobación adicional"],
        },
        method="PATCH",
        **{"If-Match": str(user.call(review)["version"])},
    )
    third = user.call(path + "/reports", {}, 201)
    assert third["revision"] == 3 and third["approval_id"] == latest["id"]
    user.call(f"/reports/{third['id']}/approve", {}, **{"If-Match": str(third["version"])})
    assert download(reader, first, "pdf").content == pdf
    user.company("Otra compañía")
    assert download(user, first, "pdf").status_code == 404
    user.call(path + "/reports", status=404)


def test_formula_and_original_integrity(tmp_path):
    assert safe("=HYPERLINK()") == "'=HYPERLINK()"
    assert safe(" \t@CMD") == "' \t@CMD"
    assert safe(-1) == -1
    files = ReportFiles(tmp_path, uuid4())
    original = {"id": uuid4(), "visit_id": uuid4(), "mime": "image/png"}
    path = files.originals.path(original, True)
    path.parent.mkdir(parents=True)
    Image.new("RGB", (24, 32), (10, 30, 60)).save(path, format="PNG")
    data = path.read_bytes()
    original.update(sha256=hashlib.sha256(data).hexdigest(), size=len(data))
    assert Image.open(files.photo(original, 0)).size == (24, 32)
    path.write_bytes(b"incorrecto")
    with pytest.raises(Error, match="huella"):
        files.photo(original, 0)


def test_report_includes_verification_history(user):
    user.company()
    building = user.call("/buildings", {"name": "Torre", "code": "T", "kind": "Oficinas"}, 201)
    sector = user.call(
        f"/buildings/{building['id']}/sectors", {"name": "Muro", "code": "M", "kind": "Sector"}, 201
    )
    before, mark, approval = later_visit(
        user, building, sector, "2026-12-17T12:00:00Z", "Antes", "confirmed"
    )
    maintainer = invite(user, ["maintenance"])
    assignee = next(item for item in user.call("/orders/assignees") if item["email"] == maintainer.email)
    order = user.call(
        "/orders",
        {
            "visit_id": before["id"],
            "approval_id": approval["id"],
            "group_id": mark["id"],
            "assignee_id": assignee["id"],
            "due_on": "2026-12-25",
            "instructions": "Registrar control",
        },
        201,
    )
    path = f"/orders/{order['id']}"
    image = photo("green")
    upload = maintainer.call(path + "/uploads", metadata("ejecucion.png", image), 201)
    upload_path = f"/order-uploads/{upload['id']}"
    assert chunk(maintainer, upload_path, image).status_code == 200
    uploaded = maintainer.call(upload_path + "/complete", {})
    submitted = maintainer.call(
        path + "/interventions",
        {
            "upload_id": uploaded["id"],
            "note": "Intervención sintética",
            "occurred_at": "2026-12-18T12:00:00Z",
        },
        201,
        **{"If-Match": str(order["version"])},
    )
    after, after_mark, after_approval = later_visit(
        user, building, sector, "2026-12-19T12:00:00Z", "Después", "discarded"
    )
    recorded = user.call(
        path + "/verify",
        {
            "intervention_id": submitted["interventions"][0]["id"],
            "after_visit_id": after["id"],
            "after_approval_id": after_approval["id"],
            "before_annotation_id": mark["id"],
            "after_annotation_id": after_mark["id"],
            "visibility": "occluded",
            "outcome": "not_comparable",
            "action": "record",
            "reason": "Oclusión de control",
            "uncertainty": "Sin escala verificada",
        },
        201,
        **{"If-Match": str(submitted["version"])},
    )
    for visit in (before, after):
        report = user.call(f"/visits/{visit['id']}/reports", {}, 201)
        rows = list(csv.DictReader(io.StringIO(download(user, report, "csv").content.decode("utf-8-sig"))))
        matches = [row for row in rows if row["tipo"] == "verificación"]
        assert len(matches) == 1
        assert recorded["history"][0]["id"] in matches[0]["detalle"]
        assert "Oclusión de control" in matches[0]["detalle"]


def test_video_uses_exact_pts(tmp_path):
    files = ReportFiles(tmp_path, uuid4())
    original = {"id": uuid4(), "visit_id": uuid4(), "mime": "video/mp4"}
    path = files.originals.path(original, True)
    path.parent.mkdir(parents=True)
    subprocess.run(
        [
            "ffmpeg",
            "-v",
            "error",
            "-f",
            "lavfi",
            "-i",
            "color=red:s=32x32:r=1:d=1",
            "-f",
            "lavfi",
            "-i",
            "color=blue:s=32x32:r=1:d=1",
            "-filter_complex",
            "[0:v][1:v]concat=n=2:v=1:a=0",
            "-r",
            "1",
            "-f",
            "mp4",
            str(path),
        ],
        check=True,
    )
    from cota.modules.media.public import probe

    frames = probe(path, frames=True)["frames"]
    data = path.read_bytes()
    original.update(sha256=hashlib.sha256(data).hexdigest(), size=len(data))
    red = Image.open(files.photo(original, frames[0]["pts"])).getpixel((8, 8))
    blue = Image.open(files.photo(original, frames[1]["pts"])).getpixel((8, 8))
    assert red[0] > 200 and red[2] < 30
    assert blue[2] > 200 and blue[0] < 30
    with pytest.raises(Error, match="instante"):
        files.photo(original, frames[1]["pts"] + 1)

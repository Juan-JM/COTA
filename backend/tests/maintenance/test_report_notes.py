from test_orders import later_visit

from cota.modules.reports.infrastructure import writer


def test_ai_analysis_is_edited_by_the_inspector_and_reaches_the_report(user, monkeypatch):
    # Respuesta sintética: la prueba no depende de tener el modelo cargado.
    def fake(url, payload, headers=None, timeout=15):
        content = (
            '{"resumen":"Revisar la fachada.","acciones":['
            '{"tipo":"Otra señal visible","recomendacion":"Revisar en sitio."},'
            '{"tipo":"Moho o algas","recomendacion":"No existe."}]}'
        )
        return {"choices": [{"message": {"content": content}}]}

    monkeypatch.setattr(writer, "post", fake)
    user.company()
    building = user.call("/buildings", {"name": "Torre", "code": "T", "kind": "Oficinas"}, 201)
    sector = user.call(
        f"/buildings/{building['id']}/sectors", {"name": "Muro", "code": "M", "kind": "Sector"}, 201
    )
    visit, _, _ = later_visit(user, building, sector, "2026-12-17T12:00:00Z", "Sin puerta", "confirmed")
    path = f"/visits/{visit['id']}/report-notes"

    assert user.call(path)["version"] == 0
    draft = user.call(path + "/generate", {})
    # El daño que no está en la inspección se elimina.
    assert [a["tipo"] for a in draft["actions"]] == ["Otra señal visible"]
    body = {"summary": "Texto corregido.", "actions": draft["actions"], "observations": "Visto en sitio."}
    saved = user.call(path, body, method="PUT", **{"If-Match": str(draft["version"])})
    assert saved["observations"] == "Visto en sitio." and saved["version"] == draft["version"] + 1
    user.call(path, body, 412, method="PUT", **{"If-Match": str(draft["version"])})

    report = user.call(f"/visits/{visit['id']}/reports", {}, 201)
    pdf = user.client.get(
        f"/api/v1/reports/{report['id']}/download?format=pdf",
        headers={"X-Organization": user.org},
    )
    assert pdf.status_code == 200 and pdf.content.startswith(b"%PDF")

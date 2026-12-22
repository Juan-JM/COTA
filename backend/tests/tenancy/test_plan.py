from conftest import Browser


def test_downgrade_keeps_over_limit_buildings_and_inspections_available(user):
    org = user.company()
    limits = {plan["code"]: plan["buildings"] for plan in user.call("/plans")}
    assert user.call("/subscription")["plan"] == "essential"
    assert limits["essential"] == 3
    assert user.call("/usage")["buildings"] == 0

    buildings = []
    for number in range(1, 5):
        payload = {"name": f"Torre de prueba {number}", "code": f"T{number}", "kind": "Oficinas"}
        buildings.append(user.call("/buildings", payload, 201)["id"])
    assert user.call("/usage")["buildings"] == 4

    user.call("/subscription/simulations", {"plan": "professional"})
    assert user.call("/subscription")["plan"] == "professional"
    change = user.call("/subscription/simulations", {"plan": "essential"})
    assert change["simulated"] is True
    user.call("/auth/logout", {})
    user.login()
    user.call("/session/organization", {"org_id": org})
    current = user.call("/subscription")
    assert current["plan"] == "essential"
    assert current["status"] == "active"
    assert current["simulated"] is True
    assert user.call("/usage")["buildings"] == 4
    assert {item["id"] for item in user.call("/buildings")} == set(buildings)

    sector = user.call(
        f"/buildings/{buildings[-1]}/sectors",
        {"name": "Fachada", "code": "F", "kind": "Sector"},
        201,
    )
    user.call(
        "/visits",
        {
            "building_id": buildings[-1],
            "sector_ids": [sector["id"]],
            "scope": "Muro exterior de prueba",
            "captured_at": "2026-12-17T12:00:00Z",
        },
        201,
    )


def test_reader_cannot_simulate_plan_change(user):
    user.company()
    reader = Browser().signup()
    user.call("/invites", {"email": reader.email, "roles": ["reader"]}, 201)
    invitation = reader.call("/invites/accept", {"token": reader.mail("invite")})
    reader.org = invitation["active_org"]
    assert reader.call("/subscription")["plan"] == "essential"
    reader.call("/subscription/simulations", {"plan": "professional"}, 403)
    assert user.call("/subscription")["plan"] == "essential"

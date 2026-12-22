def test_inventory(user):
    a = user.company()
    payload = dict(name="Hotel Alameda", code="HA", kind="Hotel")
    building = user.call("/buildings", payload, 201)
    url = "/buildings/" + building["id"]
    user.call("/buildings", payload, 409)
    assert len(user.call("/buildings?q=alame")) == 1
    staircase = dict(name="Escalera exterior", kind="Escalera", code="E")
    top = user.call(url + "/sectors", staircase, 201)
    child = user.call(
        url + "/sectors", dict(name="Descanso", code="D", kind="Descanso", parent_id=top["id"]), 201
    )
    user.call(
        "/sectors/" + top["id"],
        dict(staircase, parent_id=child["id"], archived=False),
        422,
        "PATCH",
        **{"If-Match": "1"},
    )
    user.company("Campus")
    user.call(url, status=404)
    other = user.call("/buildings", payload, 201)
    user.call("/buildings/" + other["id"] + "/sectors", dict(staircase, parent_id=top["id"]), 404)
    user.org = user.call("/session/organization", dict(org_id=a))["active_org"]
    user.call(url, dict(payload, archived=True), 200, "PATCH", **{"If-Match": "1"})
    user.call(url, dict(payload, archived=False), 412, "PATCH", **{"If-Match": "1"})
    assert not user.call("/buildings")
    assert len(user.call(url)["sectors"]) == 2

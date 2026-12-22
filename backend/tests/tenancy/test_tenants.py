from conftest import Browser


def test_switch_invite_and_revoke(user):
    a = user.company()
    user.call("/subscription/simulations", {"plan": "professional"})
    b = user.company("Universidad Ribera")
    assert user.call("/subscription")["plan"] == "essential"
    assert len(user.call("/organizations")) == 2
    user.org = a
    user.call("/subscription/simulations", {"plan": "portfolio"}, 409)
    user.call("/session/organization", dict(org_id=a))
    assert user.call("/subscription")["plan"] == "professional"
    guest = Browser().signup()
    guest.call("/session/organization", dict(org_id=b), 404)
    user.call("/invites", dict(email=guest.email, roles=["owner"]), 422)
    user.call("/invites", dict(email=guest.email, roles=["inspector", "reader"]), 201)
    token = guest.mail("invite")
    user.call("/invites/accept", dict(token=token), 404)
    guest.org = guest.call("/invites/accept", dict(token=token))["active_org"]
    guest.call("/invites/accept", dict(token=token), 422)
    guest.call("/subscription/simulations", {"plan": "portfolio"}, 403)
    assert len(guest.call("/organizations")) == 1
    members = user.call("/members")
    for m in members:
        owner = "owner" in m["roles"]
        user.call(
            "/members/" + m["id"],
            dict(active=False, roles=["reader"]),
            403 if owner else 200,
            "PATCH",
            **{"If-Match": "1"},
        )
    guest.call("/subscription", status=403)
    assert not guest.call("/organizations")
    assert any(a["action"] == "member.revoked" for a in user.call("/audit"))

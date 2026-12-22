from cota.worker import release_due


def test_release_only_when_idle_and_web_closed_or_long_idle():
    assert not release_due(idle=10, silent=999)
    assert not release_due(idle=60, silent=5)
    assert release_due(idle=25, silent=40)
    assert release_due(idle=301, silent=5)

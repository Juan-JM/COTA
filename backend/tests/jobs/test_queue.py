import pytest
from uuid import uuid4
from sqlalchemy import text
from cota.bootstrap import database
from cota.modules.jobs.public import Queue


def test_lease_and_isolation():
    org = str(uuid4())
    kind = str(uuid4())
    q = Queue(database(True))
    with database().begin() as c:
        c.execute(text("select set_config('cota.org',:org,true)"), dict(org=org))
        job = q.enqueue(c, kind, "key", "hash")
        assert q.enqueue(c, kind, "key", "hash").id == job.id
        with pytest.raises(ValueError):
            q.enqueue(c, kind, "key", "other")
    with database().begin() as c:
        for company in ["", str(uuid4())]:
            c.execute(text("select set_config('cota.org',:org,true)"), dict(org=company))
            assert not c.scalar(text("select id from jobs where id=:job"), dict(job=job.id))
    first = q.claim([kind])
    assert first and q.heartbeat(first) and not q.claim([kind])
    with database(True).begin() as c:
        c.execute(
            text("update jobs set lease_until=now()-interval '1 second' where id=:id"), dict(id=job.id)
        )
    second = q.claim([kind])
    assert not q.finish(first)
    assert q.finish(second) == "completed"
    assert not q.finish(second)
    with database().begin() as c:
        c.execute(text("select set_config('cota.org',:org,true)"), dict(org=org))
        assert list(
            c.scalars(
                text("select state from job_events where job_id=:job order by sequence"), dict(job=job.id)
            )
        ) == ["queued", "running", "running", "completed"]

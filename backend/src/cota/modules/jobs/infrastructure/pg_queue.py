from sqlalchemy import text


class Queue:
    def __init__(self, engine):
        self.engine = engine

    @staticmethod
    def enqueue(c, kind, key, fingerprint, visit=None, views=None):
        params = dict(kind=kind, key=key, fp=fingerprint, visit=visit, views=views)
        row = (
            c.execute(
                text("""INSERT INTO jobs(org_id,kind,request_key,fingerprint,visit_id,views)
            VALUES(current_org(),:kind,:key,:fp,:visit,:views)
            ON CONFLICT(org_id,kind,request_key) DO NOTHING RETURNING *"""),
                params,
            )
            .mappings()
            .first()
        )
        if not row:
            row = (
                c.execute(
                    text(
                        "SELECT * FROM jobs WHERE org_id=current_org() AND kind=:kind AND request_key=:key"
                    ),
                    params,
                )
                .mappings()
                .one()
            )
            if row.fingerprint != fingerprint or row.visit_id != visit:
                raise ValueError("idempotency_conflict")
        return row

    def claim(self, kinds):
        with self.engine.begin() as c:
            c.execute(
                text("""UPDATE jobs SET state=CASE WHEN cancel_requested THEN 'cancelled' ELSE 'failed' END,
              sequence=sequence+1,lease_until=NULL WHERE state='running' AND lease_until<now() AND (attempts>=3 OR cancel_requested)""")
            )
            return (
                c.execute(
                    text("""UPDATE jobs SET state='running', attempts=attempts+1,
              sequence=sequence+1, attempt_id=gen_random_uuid(),lease_until=now()+interval '60 seconds'
              WHERE id=(SELECT id FROM jobs WHERE kind=ANY(:kinds) AND NOT cancel_requested AND
                (state='queued' OR (state='running' AND lease_until<now() AND attempts<3))
                ORDER BY created_at,id FOR UPDATE SKIP LOCKED LIMIT 1)
              RETURNING id,org_id,attempt_id,kind,visit_id,views"""),
                    dict(kinds=list(kinds)),
                )
                .mappings()
                .first()
            )

    def heartbeat(self, job):
        with self.engine.begin() as c:
            return (
                c.execute(
                    text("""UPDATE jobs SET lease_until=now()+interval '60 seconds'
            WHERE id=:id AND attempt_id=:attempt_id AND state='running' AND lease_until>now()
            AND NOT cancel_requested"""),
                    dict(job),
                ).rowcount
                == 1
            )

    def progress(self, job, value):
        with self.engine.begin() as c:
            c.execute(
                text("""UPDATE jobs SET progress=:value
              WHERE id=:id AND attempt_id=:attempt_id AND state='running'"""),
                dict(job, value=max(0.0, min(1.0, value))),
            )

    def finish(self, job, success=True, publish=None):
        with self.engine.begin() as c:
            state = c.scalar(
                text("""UPDATE jobs SET state=CASE WHEN cancel_requested THEN 'cancelled'
            ELSE :outcome END, sequence=sequence+1,lease_until=NULL
            WHERE id=:id AND org_id=:org_id AND attempt_id=:attempt_id AND state='running'
            AND lease_until>now() RETURNING state"""),
                dict(job, outcome="completed" if success else "failed"),
            )
            if state == "completed" and publish:
                c.execute(text("SELECT set_config('cota.org',:org,true)"), dict(org=str(job.org_id)))
                publish(c)
            return state

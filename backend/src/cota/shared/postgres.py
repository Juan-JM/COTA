"""Adaptador SQL. Las tablas y columnas provienen solo de servicios internos."""

from functools import lru_cache
from threading import Lock
from sqlalchemy import MetaData, Table, select, func, text

reflection_lock = Lock()


@lru_cache(maxsize=8)
def metadata(engine):
    return MetaData()


class Postgres:
    def __init__(self, connection):
        self.c = connection
        self.org = None
        self.actor = None

    def context(self, **values):
        for key, value in values.items():
            self.c.execute(
                text("select set_config(:key,:value,true)"), dict(key="cota." + key, value=str(value))
            )
            setattr(self, key, value)

    def table(self, name):
        with reflection_lock:
            schema = metadata(self.c.engine)
            if name not in schema.tables:
                # Reflect through this transaction instead of borrowing a second pooled connection.
                Table(name, schema, autoload_with=self.c, resolve_fks=False)
            return schema.tables[name]

    def query(self, name, where):
        t = self.table(name)
        q = select(t).filter_by(**where)
        if "org_id" in t.c and self.org is not None:
            q = q.where(t.c.org_id == self.org)
        return q

    def one(self, table, *, lock=False, **where):
        q = self.query(table, where)
        if lock:
            q = q.with_for_update()
        result = self.c.execute(q).mappings().one_or_none()
        return dict(result) if result else None

    def all(self, table, *, limit=250, **where):
        t = self.table(table)
        q = self.query(table, where)
        if "created_at" in t.c:
            q = q.order_by(t.c.created_at.desc())
        q = q.order_by(*t.primary_key.columns)
        return [dict(row) for row in self.c.execute(q.limit(limit)).mappings()]

    def insert(self, table, **values):
        t = self.table(table)
        if "org_id" in t.c:
            values["org_id"] = self.org
        return dict(self.c.execute(t.insert().values(**values).returning(t)).mappings().one())

    def update(self, table, id, **values):
        t = self.table(table)
        q = t.update().where(t.c.id == id)
        if "org_id" in t.c:
            q = q.where(t.c.org_id == self.org)
        if "version" in t.c:
            values["version"] = t.c.version + 1
        return dict(self.c.execute(q.values(**values).returning(t)).mappings().one())

    def count(self, table, **where):
        return self.c.scalar(select(func.count()).select_from(self.query(table, where).subquery()))

    def visit_summaries(self):
        """Lo que la lista de inspecciones muestra sin abrir cada visita."""
        rows = self.c.execute(
            text("""SELECT v.id,
              (SELECT count(*) FROM media m WHERE m.visit_id=v.id AND m.mime LIKE 'image/%') AS photos,
              (SELECT count(*) FROM media m WHERE m.visit_id=v.id AND m.mime LIKE 'video/%') AS videos,
              ARRAY(SELECT s.sector_id::text FROM visit_sectors s WHERE s.visit_id=v.id) AS sector_ids
            FROM visits v WHERE v.org_id=current_org()""")
        )
        return {row["id"]: dict(row) for row in rows.mappings()}

    def timed_jobs(self, visit_id):
        rows = self.c.execute(
            text("""SELECT j.*,
              (SELECT max(e.created_at) FROM job_events e WHERE e.job_id=j.id AND e.state='running') AS started_at,
              (SELECT max(e.created_at) FROM job_events e WHERE e.job_id=j.id
                 AND e.state IN ('completed','failed','cancelled')) AS finished_at,
              now() AS server_time
            FROM jobs j WHERE j.org_id=current_org() AND j.visit_id=:visit
            ORDER BY j.created_at DESC"""),
            dict(visit=visit_id),
        )
        return [dict(row) for row in rows.mappings()]

    def audit(self, action, resource):
        self.insert("audit", actor=self.actor, action=action, resource=str(resource))

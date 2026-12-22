import os, time, sys, shutil
from cota.bootstrap import database, profile, storage
from cota.modules.jobs.public import Queue


from cota.modules.inspections.public import Files
from cota.modules.media.public import analyze
from cota.modules.push.jobs import finished
from cota.shared.postgres import Postgres


def quality(queue, job):
    def tick():
        if not queue.heartbeat(job):
            raise InterruptedError()

    queue.progress(job, 0)
    with queue.engine.begin() as c:
        db = Postgres(c)
        db.context(org=job.org_id)
        items = db.all("media", visit_id=job.visit_id, limit=None)
    files = Files(storage(), job.org_id)
    results = []
    for index, item in enumerate(items):
        tick()

        def report(fraction, index=index):
            tick()
            queue.progress(job, (index + fraction) / len(items))

        original = files.path(item, True)
        info = analyze(original, item["mime"], tick, lambda f, report=report: report(0.1 * f))
        if os.environ.get("COTA_VIDEO_PREVIEW") == "1" and item["mime"].startswith(("video/", "image/")):
            try:
                from ml.inference.preview import scan

                info["preview"] = scan(
                    original, info, item["sha256"], tick, lambda f, report=report: report(0.1 + 0.9 * f),
                    views=job.views,
                )
            except InterruptedError:
                raise
            except Exception as exc:
                print("Vista experimental de capturas no disponible:", type(exc).__name__, flush=True)
                info["preview"] = {"state": "failed", "regions": [], "evaluated": 0}
        results.append((item["id"], info))
        queue.progress(job, (index + 1) / len(items))

    def publish(c):
        db = Postgres(c)
        db.context(org=job.org_id)
        for mid, data in results:
            db.insert("quality", visit_id=job.visit_id, media_id=mid, job_id=job.id, result=data)
        db.update("visits", job.visit_id, state="reviewable")

    queue.finish(job, publish=publish)


from cota.modules.geometry.public import build, directory
from threading import Event, Thread


def reconstruct(queue, job):
    with queue.engine.begin() as c:
        db = Postgres(c)
        db.context(org=job.org_id)
        scene = db.one("scenes", job_id=job.id)
        item = db.one("media", id=scene["media_id"], visit_id=job.visit_id)
        info = db.one("quality", media_id=item["id"], visit_id=job.visit_id)["result"]
    path = Files(storage(), job.org_id).path(item, True)
    folder = directory(storage(), job.org_id, job.visit_id, job.attempt_id)

    def tick():
        if not queue.heartbeat(job):
            raise InterruptedError()

    tick()
    result = build(path, folder, info, scene["shot"], tick, item["sector_id"])
    tick()

    def publish(c):
        db = Postgres(c)
        db.context(org=job.org_id)
        db.update("scenes", scene["id"], manifest=result, attempt_id=job.attempt_id)

    queue.finish(job, publish=publish)


def renew(queue, job, done):
    while not done.wait(15):
        if not queue.heartbeat(job):
            break


# Código de salida con el que el trabajador pide que lo vuelvan a arrancar, ya sin modelo.
RELEASE = 75


def release_due(idle, silent):
    """`idle`: segundos sin trabajos. `silent`: segundos sin aviso de la web abierta."""
    return idle > 300 or (idle > 20 and silent > 30)


def silence():
    try:
        return time.time() - (storage() / "web.alive").stat().st_mtime
    except OSError:
        return float("inf")


def once(queue):
    job = queue.claim(["storage_check", "quality", "reconstruction", "analysis"])
    if not job:
        return False
    if job.kind == "storage_check":
        queue.finish(job, shutil.disk_usage(storage()).free > 0)
    else:
        done = Event()
        renewal = Thread(target=renew, args=(queue, job, done), daemon=True)
        renewal.start()
        try:
            if job.kind == "quality":
                quality(queue, job)
            elif job.kind == "analysis":
                from cota.modules.vision.application.processing import process

                process(queue, job)
            else:
                reconstruct(queue, job)
        except InterruptedError:
            pass
        except Exception as error:
            print("Error de procesamiento", job.id, type(error).__name__, flush=True)
            queue.finish(job, False)
        finally:
            done.set()
        finished(queue, job)
    return True


if __name__ == "__main__":
    print("Trabajador", profile(), flush=True)
    q = Queue(database(worker=True))
    release = os.environ.get("COTA_RELEASE_IDLE") == "1"
    last = time.monotonic()
    while True:
        processed = once(q)
        if "--once" in sys.argv:
            break
        if processed:
            last = time.monotonic()
            continue
        # Solo terminar el proceso devuelve toda la RAM y la memoria de la GPU.
        if release and "torch" in sys.modules and release_due(time.monotonic() - last, silence()):
            print("Modelo descargado: RAM y GPU libres.", flush=True)
            sys.exit(RELEASE)
        time.sleep(1)

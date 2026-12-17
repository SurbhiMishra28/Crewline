"""Persistent job worker. Claims jobs from the database so work survives restarts and is not run twice
across server instances (Postgres uses FOR UPDATE SKIP LOCKED)."""
import logging
import threading
import time

from . import config as C, db, engine

log = logging.getLogger("crewline.worker")
_stop = threading.Event()
_thread = None
_running = 0
_count_lock = threading.Lock()


def _run():
    while not _stop.is_set():
        try:
            job = db.claim_job(time.time())
            if not job:
                _stop.wait(0.4)
                continue
            err = None
            try:
                engine.handle_job(job)
            except Exception as e:
                log.exception("job %s (%s) failed", job["id"], job["kind"])
                err = f"{type(e).__name__}: {e}"
            db.finish_job(job["id"], err)
        except Exception:
            log.exception("worker loop error")
            _stop.wait(1)


def start():
    """Start the worker thread. Several active app lifespans share one worker (safe for nested test clients)."""
    global _thread, _running
    if not C.RUN_WORKER:
        return
    with _count_lock:
        _running += 1
        if _thread and _thread.is_alive():
            return
        _stop.clear()
        _thread = threading.Thread(target=_run, name="crewline-worker", daemon=True)
        _thread.start()


def stop():
    global _running
    with _count_lock:
        _running = max(0, _running - 1)
        if _running:
            return
        _stop.set()
        t = _thread
    if t:
        t.join(timeout=2)

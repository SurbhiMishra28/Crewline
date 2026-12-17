"""Read-only diagnostic: prints DB health, recent agent actions and checks live LLM connectivity (no secrets)."""
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from crewline import config as C, db, llm  # noqa: E402


def main():
    print("DB:", C.DB_PATH, "exists:", C.DB_PATH.exists())
    db.init()
    print("LLM live key set:", bool(C.LLM_API_KEY), "model:", C.LLM_MODEL,
          "base:", C.LLM_BASE_URL, "fallback:", C.LLM_FALLBACK_MODEL or "(none)")
    print("MIN_INTERVAL:", C.LLM_MIN_INTERVAL, "TIMEOUT:", C.LLM_TIMEOUT, "MAX_OUTPUT_TOKENS:", C.MAX_OUTPUT_TOKENS)
    for t in ("projects", "tasks", "jobs", "tenants", "users"):
        try:
            print(t, db.row(f"SELECT COUNT(*) c FROM {t}")["c"])
        except Exception as e:
            print(t, "ERR", e)
    print("\nProjects:")
    for p in db.rows("SELECT id,tenant_id,client,status,tokens_used,token_cap,cost_used,cost_cap,payment_status,services FROM projects ORDER BY id"):
        print(" ", dict(p))
    print("\nTasks by status:")
    for r in db.rows("SELECT status, COUNT(*) c FROM tasks GROUP BY status"):
        print(" ", dict(r))
    print("\nJobs:")
    for j in db.rows("SELECT id,kind,ref,status,available_at FROM jobs ORDER BY id DESC LIMIT 15"):
        print(" ", dict(j))
    print("\nRecent actions:")
    for a in db.rows("SELECT ts,project_id,agent,action,substr(detail,1,140) detail,tokens FROM actions ORDER BY id DESC LIMIT 25"):
        print(" ", dict(a))
    print("\nRecent failed checks:")
    for t in db.rows("SELECT id,project_id,agent,title,status,attempts,checks FROM tasks WHERE checks IS NOT NULL ORDER BY id DESC LIMIT 20"):
        c = db.jload(t["checks"], {}) or {}
        if not c.get("ok"):
            fails = [i for i in (c.get("items") or []) if i.get("status") == "fail"]
            print(" ", t["id"], t["project_id"], t["agent"], t["title"], t["status"], fails[:3])
    if C.LLM_API_KEY:
        print("\nLive LLM test...")
        t0 = time.time()
        try:
            text, tokens, live = llm.chat("Reply with exactly: OK", "Health check", "seo_analyst", "task", {"client": "Test"})
            print(f"  live={live} tokens={tokens} secs={time.time()-t0:.1f} reply={(text or '')[:120]!r}")
        except Exception as e:
            print(f"  FAILED secs={time.time()-t0:.1f}: {type(e).__name__}: {e}")


if __name__ == "__main__":
    main()

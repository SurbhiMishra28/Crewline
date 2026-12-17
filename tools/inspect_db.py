"""Print task rows, error output and the last task outputs for inspection."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from crewline import config as C, db  # noqa: E402

db.init()
print("fallback key set:", bool(C.LLM_FALLBACK_API_KEY), "model:", C.LLM_FALLBACK_MODEL, "base:", C.LLM_FALLBACK_BASE_URL)
print("\nTASKS:")
for t in db.rows("SELECT id,project_id,idx,agent,title,status,attempts,rejections,substr(output,1,300) o,checks FROM tasks ORDER BY idx"):
    c = db.jload(t["checks"], {}) or {}
    print(f"#{t['id']} p{t['project_id']} idx={t['idx']} {t['agent']} | {t['title']} | {t['status']} att={t['attempts']} rej={t['rejections']} check={c.get('summary')}")
    if t["status"] == "error":
        print("   ERROR OUTPUT:", (t["o"] or "")[:500])
print("\nMESSAGES (last 12):")
for m in db.rows("SELECT ts,sender,receiver,substr(text,1,220) text FROM messages ORDER BY id DESC LIMIT 12"):
    print(" ", dict(m))
print("\nPROJECT 1 DETAIL:")
print(" ", dict(db.row("SELECT id,client,status,plan,substr(briefs,1,600) briefs FROM projects WHERE id=1") or {}))

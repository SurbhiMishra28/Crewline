"""Probe the configured OpenAI-compatible LLM: show content, reasoning and finish_reason without printing keys."""
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import httpx  # noqa: E402
from crewline import config as C  # noqa: E402


def probe(label, key, base, model, messages, max_tokens):
    t0 = time.time()
    try:
        r = httpx.post(f"{base.rstrip('/')}/chat/completions", timeout=180,
                       headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
                       json={"model": model, "messages": messages, "temperature": C.LLM_TEMPERATURE,
                             "max_tokens": max_tokens})
    except Exception as e:
        print(f"[{label}] EXC {type(e).__name__}: {e} after {time.time()-t0:.1f}s")
        return
    dt = time.time() - t0
    print(f"[{label}] status={r.status_code} secs={dt:.1f}")
    if r.status_code >= 300:
        print("  body:", r.text[:400])
        return
    d = r.json()
    ch = (d.get("choices") or [{}])[0]
    msg = ch.get("message") or {}
    print("  finish_reason:", ch.get("finish_reason"), "usage:", d.get("usage"))
    print("  message keys:", list(msg.keys()))
    print("  content len:", len(msg.get("content") or ""), "reasoning len:", len(msg.get("reasoning_content") or msg.get("reasoning") or ""))
    print("  content head:", repr((msg.get("content") or "")[:160]))
    rc = msg.get("reasoning_content") or msg.get("reasoning") or ""
    if rc:
        print("  reasoning tail:", repr(rc[-160:]))


def main():
    sysmsg = ("You are an AI employee at Crewline. Reply with JSON only: "
              '{"verdict":"approve"|"revise","strengths":["..."],"problems":["..."],"fix":"..."}.')
    usermsg = "Review this website copy:\n" + ("Welcome to Brew & Bloom Cafe. Fresh coffee, warm service. " * 40)
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 1200
    probe("primary-short", C.LLM_API_KEY, C.LLM_BASE_URL, C.LLM_MODEL,
          [{"role": "system", "content": "Reply with exactly: OK"}, {"role": "user", "content": "Health check"}], n)
    probe("primary-review", C.LLM_API_KEY, C.LLM_BASE_URL, C.LLM_MODEL,
          [{"role": "system", "content": sysmsg}, {"role": "user", "content": usermsg}], C.MAX_OUTPUT_TOKENS)
    long_review = ("Review this SEO deliverable for a cafe website. " + "Page title and meta description examples. " * 140)
    probe("primary-long-review", C.LLM_API_KEY, C.LLM_BASE_URL, C.LLM_MODEL,
          [{"role": "system", "content": sysmsg}, {"role": "user", "content": long_review}], C.MAX_OUTPUT_TOKENS)
    probe("primary-long-review-8k", C.LLM_API_KEY, C.LLM_BASE_URL, C.LLM_MODEL,
          [{"role": "system", "content": sysmsg}, {"role": "user", "content": long_review}], 8000)
    if C.LLM_FALLBACK_API_KEY and C.LLM_FALLBACK_MODEL:
        probe("fallback-review", C.LLM_FALLBACK_API_KEY, C.LLM_FALLBACK_BASE_URL, C.LLM_FALLBACK_MODEL,
              [{"role": "system", "content": sysmsg}, {"role": "user", "content": usermsg}], C.MAX_OUTPUT_TOKENS)


if __name__ == "__main__":
    main()

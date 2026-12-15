import logging
import threading
import time

from . import config as C, placeholders

log = logging.getLogger("crewline")
_lock = threading.Lock()
_last = [0.0]
_models = {}


def is_live():
    return bool(C.LLM_API_KEY)


def fallback_configured():
    return bool(C.LLM_FALLBACK_API_KEY and C.LLM_FALLBACK_MODEL)


def _make(api_key, base_url, model):
    from langchain_openai import ChatOpenAI
    return ChatOpenAI(model=model, api_key=api_key, base_url=base_url,
                      temperature=C.LLM_TEMPERATURE, timeout=C.LLM_TIMEOUT, max_retries=4,
                      max_tokens=C.MAX_OUTPUT_TOKENS)


def _get(which):
    if which not in _models:
        if which == "fallback":
            _models[which] = _make(C.LLM_FALLBACK_API_KEY, C.LLM_FALLBACK_BASE_URL, C.LLM_FALLBACK_MODEL)
        else:
            _models[which] = _make(C.LLM_API_KEY, C.LLM_BASE_URL, C.LLM_MODEL)
    return _models[which]


def _wait():
    # Stay under free-tier requests-per-minute limits.
    with _lock:
        gap = C.LLM_MIN_INTERVAL - (time.time() - _last[0])
        if gap > 0:
            time.sleep(gap)
        _last[0] = time.time()


def _extract(resp, system, user):
    text = resp.content if isinstance(resp.content, str) else "".join(
        p.get("text", "") if isinstance(p, dict) else str(p) for p in resp.content)
    usage = getattr(resp, "usage_metadata", None) or {}
    tokens = usage.get("total_tokens") or (len(system) + len(user) + len(text)) // 4
    return (text or "").strip(), int(tokens)


def _call(which, system, user, messages=False):
    from langchain_core.messages import HumanMessage, SystemMessage
    _wait()
    resp = _get(which).invoke([SystemMessage(content=system), HumanMessage(content=user)])
    return _extract(resp, system, user)


def chat(system, user, agent, kind, ctx=None):
    """Returns (text, tokens_used, live). Tries the fallback model if the primary fails or returns empty text."""
    if not is_live():
        text = placeholders.make(agent, kind, user, ctx or {})
        return text, (len(system) + len(user) + len(text)) // 4, False
    error = None
    try:
        text, tokens = _call("primary", system, user)
        if text:
            return text, tokens, True
        error = RuntimeError("The model returned an empty reply.")
    except Exception as e:
        error = e
    if fallback_configured():
        try:
            text, tokens = _call("fallback", system, user)
            if text:
                log.warning("primary model failed (%s); used fallback model %s", error, C.LLM_FALLBACK_MODEL)
                return text, tokens, True
        except Exception as fe:
            error = RuntimeError(f"primary failed ({error}); fallback failed ({fe})")
    if isinstance(error, RuntimeError):
        raise RuntimeError(f"LLM call failed: {type(error).__name__}: {str(error)[:300]}")
    raise RuntimeError(f"LLM call failed: {type(error).__name__}: {str(error)[:300]}")

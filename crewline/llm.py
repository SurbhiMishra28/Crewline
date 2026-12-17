import logging
import threading
import time

from . import config as C, placeholders

log = logging.getLogger("crewline")
_lock = threading.Lock()
_last = [0.0]
_models = {}

SYSTEM_INSTRUCTION = "\n\nKeep internal reasoning brief and output only the final answer. Do not include analysis or explanation after JSON."


def is_live():
    return bool(C.LLM_API_KEY)


def fallback_configured():
    return bool(C.LLM_FALLBACK_API_KEY and C.LLM_FALLBACK_MODEL)


def _make(api_key, base_url, model):
    from langchain_openai import ChatOpenAI
    return ChatOpenAI(model=model, api_key=api_key, base_url=base_url,
                      temperature=C.LLM_TEMPERATURE, timeout=C.LLM_TIMEOUT, max_retries=4,
                      max_tokens=C.MAX_OUTPUT_TOKENS_CODE)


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
    text = resp.choices[0].message.content if hasattr(resp, "choices") else (resp.content if isinstance(resp.content, str) else "".join(
        p.get("text", "") if isinstance(p, dict) else str(p) for p in resp.content))
    usage = getattr(resp, "usage_metadata", None) or {}
    tokens = usage.get("total_tokens") or (len(system) + len(user) + len(text)) // 4
    # LangChain AIMessage exposes finish_reason in response_metadata; fall back to message attrs.
    finish = None
    if hasattr(resp, "response_metadata") and isinstance(resp.response_metadata, dict):
        finish = resp.response_metadata.get("finish_reason")
    if not finish and hasattr(resp, "choices") and resp.choices:
        choice = resp.choices[0]
        finish = getattr(choice, "finish_reason", None)
        if not finish and hasattr(choice, "message"):
            finish = getattr(choice.message, "finish_reason", None)
    return (text or "").strip(), int(tokens), finish


def _call(which, system, user, max_tokens=None):
    from langchain_core.messages import HumanMessage, SystemMessage
    _wait()
    sys = system + SYSTEM_INSTRUCTION if system else SYSTEM_INSTRUCTION
    if max_tokens is None:
        max_tokens = C.MAX_OUTPUT_TOKENS_CODE
    resp = _get(which).invoke([SystemMessage(content=sys), HumanMessage(content=user)], max_tokens=max_tokens)
    return _extract(resp, sys, user)


def chat(system, user, agent, kind, ctx=None, max_tokens=None):
    """Returns (text, tokens_used, live). Tries the fallback model if the primary fails or returns empty text.
    Retries once on empty/reasoning-length output with doubled token budget."""
    if not is_live():
        text = placeholders.make(agent, kind, user, ctx or {})
        return text, (len(system) + len(user) + len(text)) // 4, False
    error = None
    tried = 0
    while tried < 2:
        tried += 1
        max_t = max_tokens if max_tokens is not None else (C.MAX_OUTPUT_TOKENS_CODE if tried == 1 else C.MAX_OUTPUT_TOKENS_CODE * 2)
        sys = (system + SYSTEM_INSTRUCTION) if system else SYSTEM_INSTRUCTION
        try:
            text, tokens, finish = _call("primary", system, user, max_tokens=max_t)
            if text and text.strip():
                return text, tokens, True
            # If first try and model said length exceeded, retry with more tokens;
            # otherwise fail through to fallback
            if finish and finish.lower() == "length" and tried == 1:
                continue  # loop will retry with doubled budget
            # If empty after all tries, try fallback
        except Exception as e:
            error = e
            if tried == 2 and fallback_configured():
                try:
                    text, tokens, finish = _call("fallback", system, user, max_tokens=max_t)
                    if text and text.strip():
                        log.warning("primary failed; used fallback model %s", C.LLM_FALLBACK_MODEL)
                        return text, tokens, True
                except Exception as fe:
                    error = RuntimeError(f"primary failed ({error}); fallback failed ({fe})")
            break  # exit retry loop
    if fallback_configured():
        try:
            text, tokens, finish = _call("fallback", system, user, max_tokens=max_t if 'max_t' in dir() else C.MAX_OUTPUT_TOKENS_CODE)
            if text and text.strip():
                log.warning("primary model failed; used fallback model %s", C.LLM_FALLBACK_MODEL)
                return text, tokens, True
        except Exception as fe:
            error = RuntimeError(f"primary failed ({error}); fallback failed ({fe})")
    if isinstance(error, RuntimeError):
        raise RuntimeError(f"LLM call failed: {type(error).__name__}: {str(error)[:300]}")
    raise RuntimeError(f"LLM call failed: {type(error).__name__}: {str(error)[:300]}")

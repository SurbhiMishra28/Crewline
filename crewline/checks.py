"""The hard gate. Real validation of what an agent produced, run before anything reaches the CEO's queue."""
import ast
import io
import json
import re
import shutil
import subprocess
import tempfile
from html.parser import HTMLParser
from pathlib import PurePosixPath

from . import config as C
from .agents import CODE_ROLES, REQUIRED_FILE

TRACK = {"div", "section", "main", "header", "footer", "nav", "ul", "ol", "table", "form", "script", "style",
         "a", "button", "article", "aside", "head", "body", "html"}
EXTERNAL = ("http://", "https://", "//", "#", "mailto:", "tel:", "data:", "javascript:")
MIN_DOC = 300


class _H(HTMLParser):
    def __init__(self):
        super().__init__()
        self.stack, self.errors, self.refs = [], [], []
        self.title = self.viewport = self.doctype = False

    def handle_decl(self, d):
        self.doctype |= d.lower().startswith("doctype")

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        self.title |= tag == "title"
        self.viewport |= tag == "meta" and (a.get("name") or "").lower() == "viewport"
        for k in ("href", "src"):
            if a.get(k):
                self.refs.append(a[k])
        if tag in TRACK:
            self.stack.append(tag)

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        if tag in TRACK:
            self.stack.pop()

    def handle_endtag(self, tag):
        if tag not in TRACK:
            return
        if tag not in self.stack:
            self.errors.append(f"stray </{tag}>")
            return
        while self.stack[-1] != tag:
            self.errors.append(f"<{self.stack.pop()}> is never closed")
        self.stack.pop()


def _item(file, tool, status, detail=""):
    return {"file": file, "tool": tool, "status": status, "detail": detail}


def _html(name, code, known):
    p = _H()
    try:
        p.feed(code)
        p.close()
    except Exception as e:
        return [_item(name, "html parser", "fail", str(e))]
    errs = p.errors + [f"<{t}> is never closed" for t in p.stack]
    miss = [x for x in ("title",) if not p.title]
    if not p.viewport:
        miss.append("viewport meta tag")
    if not p.doctype:
        miss.append("doctype")
    for r in p.refs:
        if r.startswith(EXTERNAL) or not r.strip():
            continue
        path = re.sub(r"^(\./)+", "", r.split("#")[0].split("?")[0]).lstrip("/")
        if path and not path.endswith("/") and path not in known:
            errs.append(f"links to {r}, which does not exist")
    if miss:
        errs.append("missing " + ", ".join(miss))
    return [_item(name, "HTML structure + links", "fail" if errs else "pass", "; ".join(errs[:6]) or "tags balanced, links resolve")]


def _js(name, code):
    node = shutil.which("node")
    if not node:
        return [_item(name, "node --check", "skipped", "node is not installed on this server")]
    with tempfile.TemporaryDirectory() as d:
        f = f"{d}/x.js"
        with open(f, "w", encoding="utf-8") as fp:
            fp.write(code)
        try:
            r = subprocess.run([node, "--check", f], capture_output=True, text=True, timeout=20)
        except subprocess.TimeoutExpired:
            return [_item(name, "node --check", "fail", "timed out")]
    if r.returncode:
        msg = [l for l in r.stderr.splitlines() if l.strip()][:4]
        return [_item(name, "node --check", "fail", " | ".join(msg).replace(f"{d}/", ""))]
    return [_item(name, "node --check", "pass", "syntax valid")]


def _py(name, code):
    try:
        ast.parse(code)
    except SyntaxError as e:
        return [_item(name, "python ast", "fail", f"line {e.lineno}: {e.msg}")]
    try:
        from pyflakes.api import check
        from pyflakes.reporter import Reporter
        out = io.StringIO()
        check(code, name, Reporter(out, io.StringIO()))
        msgs = out.getvalue().splitlines()
    except ImportError:
        return [_item(name, "python ast", "pass", "syntax valid (pyflakes not installed)")]
    bad = [m for m in msgs if "undefined name" in m]
    if bad:
        return [_item(name, "pyflakes", "fail", "; ".join(bad[:4]))]
    return [_item(name, "pyflakes", "pass", f"syntax valid, {len(msgs)} style note(s)" if msgs else "syntax valid, lint clean")]


def _css(name, code):
    c = re.sub(r"/\*.*?\*/", "", code, flags=re.S)
    ok = c.count("{") == c.count("}") and c.strip() != ""
    return [_item(name, "css braces", "pass" if ok else "fail", "balanced" if ok else "unbalanced braces or empty file")]


def _json(name, code):
    try:
        json.loads(code)
        return [_item(name, "json.loads", "pass", "valid JSON")]
    except ValueError as e:
        return [_item(name, "json.loads", "fail", str(e)[:120])]


SECRET_RE = re.compile(r"(\bsk-[A-Za-z0-9_\-]{20,}|\bgsk_[A-Za-z0-9]{20,}|\bAKIA[0-9A-Z]{16}\b|-----BEGIN [A-Z ]*PRIVATE KEY-----|\bre_[A-Za-z0-9]{24,}\b)")
RISKY_JS = re.compile(r"\beval\s*\(|new\s+Function\s*\(|document\.write\s*\(")


def _security(name, code):
    bad = []
    if SECRET_RE.search(code):
        bad.append("looks like a secret or API key")
    for secret in (C.LLM_API_KEY, C.LLM_FALLBACK_API_KEY, C.RESEND_API_KEY, C.CEO_PASSWORD, C.CEO_PASSWORD_HASH,
                   C.SMTP_PASS, C.IMAP_PASS, C.S3_ACCESS_KEY, C.S3_SECRET_KEY, C.JWT_SECRET):
        if secret and len(secret) > 7 and secret in code:
            bad.append("contains one of your configured secrets")
            break
    if name.lower().endswith((".js", ".html")) and RISKY_JS.search(code):
        bad.append("uses eval, new Function or document.write")
    return _item(name, "security scan", "fail" if bad else "pass", "; ".join(bad) or "no secrets or risky calls")


def run(agent, text, files, known, meta=None):
    items = []
    known = set(known) | set(files)
    if agent in CODE_ROLES:
        req = REQUIRED_FILE[agent]
        if req not in files:
            items.append(_item(req, "required file", "fail", f"{req} was not returned in FILE: blocks"))
        for name, code in files.items():
            ext = PurePosixPath(name).suffix.lower()
            if not code.strip():
                items.append(_item(name, "non-empty", "fail", "file is empty"))
            elif ext in (".html", ".htm"):
                items += _html(name, code, known)
            elif ext == ".js":
                items += _js(name, code)
            elif ext == ".py":
                items += _py(name, code)
            elif ext == ".css":
                items += _css(name, code)
            elif ext == ".json":
                items += _json(name, code)
            else:
                items.append(_item(name, "non-empty", "pass", "text file present"))
    else:
        n = len(text.strip())
        items.append(_item("output", "length", "pass" if n >= MIN_DOC else "fail",
                           f"{n} characters" if n >= MIN_DOC else f"only {n} characters; expected at least {MIN_DOC}"))
        if re.search(r"lorem ipsum", text, re.I):
            items.append(_item("output", "filler text", "fail", "contains lorem ipsum"))
    if agent == "sales_exec":
        d = (meta or {}).get("drafts") or []
        real = (meta or {}).get("leads") or []
        if not real:
            items.append(_item("drafts", "email drafts", "pass", "no real public listings found; no drafts created"))
        else:
            names = {str(l.get("name", "")).lower() for l in real}
            bad = [x for x in d if len(x.get("subject", "")) < 3 or len(x.get("body", "")) < 40]
            unknown = [x for x in d if str(x.get("lead", "")).lower() not in names]
            detail = ("no valid DRAFTS_JSON list found" if not d else f"{len(bad)} draft(s) too short" if bad
                      else f"{len(unknown)} draft(s) for businesses not in the public listings" if unknown
                      else f"{len(d)} draft(s), none sent")
            items.append(_item("drafts", "email drafts", "fail" if (not d or bad or unknown) else "pass", detail))
    for name, code in (files.items() if files else [("output", text)]):
        items.append(_security(name, code))
    fails = [i for i in items if i["status"] == "fail"]
    passed = sum(i["status"] == "pass" for i in items)
    return {"ok": not fails, "items": items,
            "summary": ("PASS" if not fails else "FAIL") + f": {passed} passed, {len(fails)} failed, "
                       f"{len(items) - passed - len(fails)} skipped"}

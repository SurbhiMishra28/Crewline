"""Render a small screenshot of a task's generated website with headless Chrome/Edge."""
import shutil
import subprocess
import tempfile
import threading
from pathlib import Path

from . import config as C

_cache = {}
_lock = threading.Lock()


def _browser():
    if C.CHROME_PATH and Path(C.CHROME_PATH).exists():
        return C.CHROME_PATH
    for name in ("chrome", "google-chrome", "chromium", "msedge", "chromium-browser"):
        p = shutil.which(name)
        if p:
            return p
    for p in (r"C:\Program Files\Google\Chrome\Application\chrome.exe",
              r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
              r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
              r"C:\Program Files\Microsoft\Edge\Application\msedge.exe"):
        if Path(p).exists():
            return p
    return None


def screenshot(files):
    files = files or {}
    if "index.html" not in files:
        return None
    key = hash(tuple(sorted(files.items())))
    with _lock:
        if key in _cache:
            return _cache[key]
    exe = _browser()
    if not exe:
        return None
    with tempfile.TemporaryDirectory() as d:
        base = Path(d)
        for name, code in files.items():
            p = base / name
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(code, encoding="utf-8")
        out = base / "shot.png"
        cmd = [exe, "--headless=new", "--disable-gpu", "--no-sandbox", "--hide-scrollbars",
               "--disable-extensions", "--no-first-run",
               f"--user-data-dir={base / 'profile'}", "--window-size=1280,900",
               "--virtual-time-budget=2500", f"--screenshot={out}", (base / "index.html").as_uri()]
        try:
            subprocess.run(cmd, capture_output=True, timeout=45, check=False)
        except Exception:
            return None
        if not out.exists() or out.stat().st_size == 0:
            return None
        png = out.read_bytes()
    with _lock:
        if len(_cache) > 30:
            _cache.clear()
        _cache[key] = png
    return png

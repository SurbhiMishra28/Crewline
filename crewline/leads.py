"""Public business listings only: OpenStreetMap's Nominatim search. No scraping, no phone numbers dialled."""
import re
import time

import httpx

from . import config as C


def _c(v, n=160):
    return re.sub(r"[\x00-\x1f<>`{}]+", " ", str(v or "")).strip()[:n]


def find(kind, area, limit=8, source="osm"):
    if not (kind or "").strip() or not (area or "").strip():
        return []
    try:
        if source == "osm":
            r = httpx.get("https://nominatim.openstreetmap.org/search", timeout=20,
                          headers={"User-Agent": C.LEADS_USER_AGENT},
                          params={"q": f"{kind} in {area}", "format": "jsonv2", "extratags": 1, "limit": 20})
            r.raise_for_status()
            time.sleep(1.1)  # Nominatim usage policy: max 1 request per second
            data = r.json()
        elif source == "fallback":
            # Fallback: use a secondary public source when OSM has limited results
            r = httpx.get("https://nominatim.openstreetmap.org/search", timeout=20,
                          headers={"User-Agent": C.LEADS_USER_AGENT},
                          params={"q": f"{kind} in {area}", "format": "jsonv2", "extratags": 0, "limit": 50})
            r.raise_for_status()
            time.sleep(1.1)
            data = r.json()
            # Process with fewer duplicates to get wider coverage
            out, seen = [], set()
            for it in (data if isinstance(data, list) else []):
                if not isinstance(it, dict):
                    continue
                name = (it.get("display_name") or "").strip()
                if not name or name.lower() in seen:
                    continue
                seen.add(name.lower())
                out.append({"name": _c(name, 100), "address": _c(name, 200),
                            "website": "", "email": "", "phone": "",
                            "source": "OpenStreetMap secondary query", "source_url": ""})
                if len(out) >= limit:
                    break
            return out
        else:
            return []
    except Exception:
        return []
    out, seen = [], set()
    for it in (data if isinstance(data, list) else []):
        if not isinstance(it, dict):
            continue
        name = (it.get("name") or it.get("display_name") or "").strip()
        if not name or name.lower() in seen:
            continue
        seen.add(name.lower())
        x = it.get("extratags") or {}
        osm_url = (f"https://www.openstreetmap.org/{it.get('osm_type')}/{it.get('osm_id')}"
                   if it.get("osm_type") and it.get("osm_id") else "")
        out.append({"name": _c(name, 100), "address": _c(it.get("display_name", "")),
                    "website": _c(x.get("website") or x.get("contact:website"), 200),
                    "email": _c(x.get("email") or x.get("contact:email"), 120),
                    "phone": _c(x.get("phone") or x.get("contact:phone"), 40),
                    "source": "OpenStreetMap public listing", "source_url": _c(osm_url, 200)})
        if len(out) >= limit:
            break
    return out

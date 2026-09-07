"""Read-only MediaWiki client. A run stores fresh JSON responses for audit/rebuild."""
from __future__ import annotations

import json
import time
import threading
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

SERVERS = {"sgs": "十周年", "msgs": "移动版", "sgsol": "Online"}
REQUEST_LOCK = threading.Lock()
NEXT_REQUEST = 0.0


def save_json(path, value, compact=False):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(path.suffix + ".tmp")
    temp.write_text(json.dumps(value, ensure_ascii=False, indent=None if compact else 2,
                               separators=(",", ":") if compact else None), encoding="utf-8")
    temp.replace(path)


class WikiClient:
    def __init__(self, server, delay=1.2):
        self.server = server
        self.base = f"https://wiki.biligame.com/{server}"
        self.delay = delay
        self.last_request = 0
        self.requests = 0

    def get(self, **params):
        global NEXT_REQUEST
        url = self.base + "/api.php?" + urlencode({"format": "json", "formatversion": 2, **params})
        for attempt in range(5):
            with REQUEST_LOCK:
                time.sleep(max(0, NEXT_REQUEST - time.monotonic()))
                NEXT_REQUEST = time.monotonic() + self.delay
            try:
                self.last_request = time.monotonic()
                self.requests += 1
                request = Request(url, headers={"User-Agent": "SGS-Skin-Gallery/2.0 (public wiki catalogue)", "Accept": "application/json"})
                with urlopen(request, timeout=45) as response:
                    result = json.load(response)
                if "error" in result:
                    raise RuntimeError(f"{self.server}: API error {result['error']}")
                return result
            except (HTTPError, URLError, TimeoutError, json.JSONDecodeError) as exc:
                if attempt == 4:
                    raise
                pause = min(40, 3 * 2 ** attempt)
                if isinstance(exc, HTTPError):
                    if exc.code not in (429, 500, 502, 503, 504, 567):
                        raise
                    pause = max(pause, min(60, int(exc.headers.get("Retry-After", "0") or 0)))
                print(f"{self.server}: retry {attempt + 1}, wait {pause}s ({exc}); {params}", flush=True)
                time.sleep(pause)

    def iterate(self, **params):
        continuation = {}
        while True:
            result = self.get(**params, **continuation)
            yield result
            continuation = result.get("continue")
            if not continuation:
                break

    def listing(self, name, **params):
        rows = []
        for result in self.iterate(action="query", list=name, **params):
            rows.extend(result.get("query", {}).get(name, []))
        return rows

    def pages(self, titles):
        pages = {}
        aliases = {}
        titles = sorted(set(titles))
        for offset in range(0, len(titles), 50):
            for result in self.iterate(action="query", titles="|".join(titles[offset:offset + 50]),
                                       prop="revisions|images|categories", rvprop="content|timestamp|ids", rvslots="main",
                                       imlimit="500", cllimit="500", redirects=1):
                query = result.get("query", {})
                for alias in query.get("normalized", []) + query.get("redirects", []):
                    aliases[alias["from"]] = alias["to"]
                for page in query.get("pages", []):
                    entry = pages.setdefault(page["title"], {"title": page["title"], "images": [], "categories": []})
                    for field in ("images", "categories"):
                        entry[field] = list(dict.fromkeys(entry[field] + [p["title"] for p in page.get(field, [])]))
                    if page.get("revisions"):
                        rev = page["revisions"][0]
                        entry.update(raw=rev.get("slots", {}).get("main", {}).get("content", ""),
                                     timestamp=rev.get("timestamp", ""), revision=rev.get("revid"))
                    if page.get("missing"):
                        entry["missing"] = True
            if offset % 500 == 0:
                print(f"{self.server}: page contents {min(offset + 50, len(titles))}/{len(titles)}", flush=True)
        return {"pages": pages, "aliases": aliases}

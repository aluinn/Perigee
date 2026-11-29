"""Minimal Space-Track client: throttled, and every response cached on disk.

Space-Track limits: 30 requests/minute and 300/hour. We wait >= 6 s between
requests (max ~10/min) and never repeat a query that is already cached.
Credentials come from .env (SPACETRACK_USER / SPACETRACK_PASSWORD) and are
never logged or written to the cache.
"""
from __future__ import annotations

import hashlib
import json
import os
import time
from datetime import datetime, timezone
from pathlib import Path

import requests
from dotenv import load_dotenv

BASE = "https://www.space-track.org"
MIN_INTERVAL_S = 6.0
ROOT = Path(__file__).resolve().parents[3]
CACHE_DIR = ROOT / "analysis" / "data" / "cache" / "spacetrack"


class SpaceTrack:
    def __init__(self) -> None:
        load_dotenv(ROOT / ".env")
        self._session: requests.Session | None = None
        self._last = 0.0
        CACHE_DIR.mkdir(parents=True, exist_ok=True)

    def _login(self) -> requests.Session:
        if self._session is None:
            s = requests.Session()
            r = s.post(
                f"{BASE}/ajaxauth/login",
                data={
                    "identity": os.environ["SPACETRACK_USER"],
                    "password": os.environ["SPACETRACK_PASSWORD"],
                },
                timeout=60,
            )
            r.raise_for_status()
            self._session = s
        return self._session

    def query(self, path: str) -> list[dict]:
        """GET a basicspacedata query path (JSON). Cached forever by path."""
        key = hashlib.sha256(path.encode()).hexdigest()[:16]
        f = CACHE_DIR / f"{key}.json"
        if f.exists():
            return json.loads(f.read_text())["rows"]
        wait = MIN_INTERVAL_S - (time.time() - self._last)
        if wait > 0:
            time.sleep(wait)
        r = self._login().get(f"{BASE}/basicspacedata/query/{path}", timeout=300)
        self._last = time.time()
        r.raise_for_status()
        rows = r.json()
        f.write_text(
            json.dumps(
                {
                    "query": path,
                    "retrieved_utc": datetime.now(timezone.utc).isoformat(),
                    "n_rows": len(rows),
                    "rows": rows,
                }
            )
        )
        return rows

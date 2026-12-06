from copy import deepcopy
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler
import json
from pathlib import Path
import threading
import time
from urllib.parse import urlsplit

from scripts.update import collect_data


SNAPSHOT_PATH = Path(__file__).resolve().parents[1] / "data" / "data.json"
CACHE_TTL_SECONDS = 60
SOURCE_SECTIONS = {
    "yahoo_finance": "quotes",
    "bcb_sgs": "macro",
    "google_news_rss": "news",
}
_cache_lock = threading.Lock()
_cache_data = None
_cache_at = 0.0


def _read_snapshot():
    try:
        with SNAPSHOT_PATH.open(encoding="utf-8") as snapshot:
            data = json.load(snapshot)
    except (OSError, json.JSONDecodeError) as exc:
        print("Não foi possível ler o snapshot local:", exc)
        return None
    return data if _has_data(data) else None


def _has_data(data):
    return isinstance(data, dict) and any(
        isinstance(data.get(section), list) and data[section]
        for section in SOURCE_SECTIONS.values()
    )


def _sources_for(data, default_status="cached"):
    sources = data.get("sources") if isinstance(data, dict) else None
    result = deepcopy(sources) if isinstance(sources, dict) else {}
    for source, section in SOURCE_SECTIONS.items():
        if source not in result:
            items = data.get(section, []) if isinstance(data, dict) else []
            result[source] = {
                "status": default_status if items else "offline",
                "items": len(items),
                "expected": None,
                "updated": data.get("updated") if isinstance(data, dict) else None,
            }
    return result


def _merge_sections(fresh, previous):
    result = deepcopy(fresh)
    fresh_sources = _sources_for(fresh, "ok")
    previous_sources = _sources_for(previous) if _has_data(previous) else {}
    result["sources"] = {}
    has_fresh_data = False

    for source, section in SOURCE_SECTIONS.items():
        items = fresh.get(section)
        if isinstance(items, list) and items:
            result[section] = items
            result["sources"][source] = fresh_sources[source]
            has_fresh_data = True
            continue

        old_items = previous.get(section, []) if isinstance(previous, dict) else []
        if old_items:
            result[section] = old_items
            source_info = deepcopy(previous_sources[source])
            source_info["status"] = "stale"
            source_info["items"] = len(old_items)
            result["sources"][source] = source_info
        else:
            result[section] = items if isinstance(items, list) else []
            result["sources"][source] = fresh_sources[source]

    source_is_active = any(
        source.get("status") in ("ok", "partial")
        for source in result["sources"].values()
    )
    if not has_fresh_data and not source_is_active and isinstance(previous, dict):
        result["updated"] = previous.get("updated")
    result["stale"] = any(
        source.get("status") == "stale" for source in result["sources"].values()
    )
    return result


def _load_data():
    global _cache_data, _cache_at
    with _cache_lock:
        now = time.monotonic()
        if _cache_data is not None and now - _cache_at < CACHE_TTL_SECONDS:
            return _cache_data

        previous = _cache_data or _read_snapshot()
        try:
            fresh = collect_data()
            if not isinstance(fresh, dict) or not all(
                isinstance(fresh.get(section), list)
                for section in SOURCE_SECTIONS.values()
            ):
                raise ValueError("Formato de dados coletados inválido")
        except Exception as exc:
            print("Falha ao coletar dados para a API:", exc)
            fresh = {
                "updated": datetime.now(timezone.utc).isoformat(),
                "quotes": [],
                "macro": [],
                "news": [],
                "sources": {
                    source: {
                        "status": "offline",
                        "items": 0,
                        "expected": None,
                        "updated": None,
                    }
                    for source in SOURCE_SECTIONS
                },
            }

        data = _merge_sections(fresh, previous)
        if not _has_data(data):
            raise RuntimeError("Nenhuma fonte de dados respondeu e não há snapshot válido")

        _cache_data = data
        _cache_at = now
        return data


def _health_data():
    data = _cache_data or _read_snapshot()
    if not _has_data(data):
        return {
            "status": "unavailable",
            "snapshot_age_seconds": None,
            "active_sources": [],
            "sources": _sources_for({}, "offline"),
        }, 503

    age = None
    try:
        updated = datetime.fromisoformat(data["updated"].replace("Z", "+00:00"))
        age = max(0, int((datetime.now(timezone.utc) - updated).total_seconds()))
    except (KeyError, AttributeError, TypeError, ValueError):
        pass

    sources = _sources_for(data)
    active_sources = [
        name for name, source in sources.items()
        if source.get("status") in ("ok", "partial")
    ]
    return {
        "status": "ok" if active_sources else "degraded",
        "snapshot_age_seconds": age,
        "active_sources": active_sources,
        "sources": sources,
    }, 200


class handler(BaseHTTPRequestHandler):
    def _send_json(self, status, payload, cache_control="no-store"):
        body = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Cache-Control", cache_control)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        path = urlsplit(self.path).path
        if path == "/api/health":
            payload, status = _health_data()
            self._send_json(status, payload)
            return
        if path != "/api/data":
            self.send_error(404)
            return

        try:
            data = _load_data()
            self._send_json(
                200,
                data,
                "public, max-age=0, s-maxage=600, stale-while-revalidate=60",
            )
        except Exception as exc:
            print("Falha ao responder dados para a Vercel:", exc)
            self._send_json(502, {"error": "Não foi possível atualizar os dados"})

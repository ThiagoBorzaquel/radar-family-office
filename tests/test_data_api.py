import json
import threading
import unittest
import urllib.error
from http.server import HTTPServer
from urllib.request import urlopen
from unittest.mock import patch

import api.data
from scripts import update
from api.data import handler
from api.health import handler as health_handler


class DataApiTests(unittest.TestCase):
    def setUp(self):
        api.data._cache_data = None
        api.data._cache_at = 0.0
        self.snapshot_patch = patch("api.data._read_snapshot", return_value=None)
        self.snapshot_patch.start()
        self.server = HTTPServer(("127.0.0.1", 0), handler)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.url = f"http://127.0.0.1:{self.server.server_port}/api/data"
        self.health_server = HTTPServer(("127.0.0.1", 0), health_handler)
        self.health_thread = threading.Thread(target=self.health_server.serve_forever, daemon=True)
        self.health_thread.start()
        self.health_url = f"http://127.0.0.1:{self.health_server.server_port}/api/health"

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join()
        self.health_server.shutdown()
        self.health_server.server_close()
        self.health_thread.join()
        self.snapshot_patch.stop()

    def test_returns_collected_data_with_shared_cache_policy(self):
        data = {"updated": "2026-11-20T00:00:00+00:00", "quotes": [], "macro": [{}], "news": []}
        with patch("api.data.collect_data", return_value=data):
            with urlopen(self.url) as response:
                body = json.loads(response.read())

        self.assertEqual(body["quotes"], data["quotes"])
        self.assertEqual(body["macro"], data["macro"])
        self.assertEqual(body["news"], data["news"])
        self.assertEqual(body["sources"]["bcb_sgs"]["status"], "ok")
        self.assertEqual(
            response.headers["Cache-Control"],
            "public, max-age=0, s-maxage=600, stale-while-revalidate=60",
        )

    def test_returns_uncached_error_when_all_sources_are_empty(self):
        data = {"updated": "2026-11-20T00:00:00+00:00", "quotes": [], "macro": [], "news": []}
        with patch("api.data.collect_data", return_value=data):
            with self.assertRaises(urllib.error.HTTPError) as error:
                urlopen(self.url)

        self.assertEqual(error.exception.code, 502)
        self.assertEqual(error.exception.headers["Cache-Control"], "no-store")
        error.exception.close()

    def test_preserves_last_good_section_when_a_source_is_unavailable(self):
        previous = {
            "updated": "2026-11-20T00:00:00+00:00",
            "quotes": [],
            "macro": [{"name": "Selic", "value": 10}],
            "news": [],
        }
        fresh = {
            "updated": "2026-11-21T00:00:00+00:00",
            "quotes": [{"sym": "SPX", "price": 100}],
            "macro": [],
            "news": [],
        }
        with patch("api.data._read_snapshot", return_value=previous), patch(
            "api.data.collect_data", return_value=fresh
        ):
            with urlopen(self.url) as response:
                body = json.loads(response.read())

        self.assertEqual(body["macro"], previous["macro"])
        self.assertEqual(body["sources"]["bcb_sgs"]["status"], "stale")
        self.assertTrue(body["stale"])

    def test_reuses_in_memory_data_within_cache_ttl(self):
        data = {"updated": "2026-11-20T00:00:00+00:00", "quotes": [], "macro": [{}], "news": []}
        with patch("api.data.collect_data", return_value=data) as collect:
            with urlopen(self.url):
                pass
            with urlopen(self.url):
                pass

        collect.assert_called_once()

    def test_collection_reports_partial_source_health(self):
        with patch.object(update, "QUOTES", [("A", "A", "group"), ("B", "B", "group")]), patch.object(
            update, "BCB", [(1, "Macro")]
        ), patch.object(
            update, "FEEDS", [("one", "topic", "br"), ("two", "topic", "br")]
        ), patch.object(
            update, "quote", side_effect=[{"sym": "A"}, None]
        ), patch.object(
            update, "bcb", return_value={"name": "Macro"}
        ), patch.object(
            update,
            "feed",
            side_effect=[
                ([{
                    "title": "News",
                    "url": "https://example.com",
                    "source": "Example",
                    "topic": "topic",
                    "region": "br",
                    "ts": "2026-11-20T00:00:00+00:00",
                }], True),
                ([], False),
            ],
        ):
            data = update.collect_data()

        self.assertEqual(data["sources"]["yahoo_finance"]["status"], "partial")
        self.assertEqual(data["sources"]["bcb_sgs"]["status"], "ok")
        self.assertEqual(data["sources"]["google_news_rss"]["status"], "partial")

    def test_health_reports_snapshot_age_and_active_sources(self):
        snapshot = {
            "updated": "2026-11-20T00:00:00+00:00",
            "quotes": [{"sym": "SPX", "price": 100}],
            "macro": [],
            "news": [],
            "sources": {
                "yahoo_finance": {"status": "ok", "items": 1, "expected": 1},
            },
        }
        with patch("api.data._read_snapshot", return_value=snapshot):
            with urlopen(self.health_url) as response:
                body = json.loads(response.read())

        self.assertEqual(response.status, 200)
        self.assertGreater(body["snapshot_age_seconds"], 0)
        self.assertEqual(body["active_sources"], ["yahoo_finance"])

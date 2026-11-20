import json
import threading
import unittest
import urllib.error
from http.server import HTTPServer
from urllib.request import urlopen
from unittest.mock import patch

from api.data import handler


class DataApiTests(unittest.TestCase):
    def setUp(self):
        self.server = HTTPServer(("127.0.0.1", 0), handler)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.url = f"http://127.0.0.1:{self.server.server_port}/api/data"

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join()

    def test_returns_collected_data_with_shared_cache_policy(self):
        data = {"updated": "2026-11-20T00:00:00+00:00", "quotes": [], "macro": [{}], "news": []}
        with patch("api.data.collect_data", return_value=data):
            with urlopen(self.url) as response:
                body = json.loads(response.read())

        self.assertEqual(body, data)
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

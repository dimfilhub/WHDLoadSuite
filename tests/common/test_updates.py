"""Update check: version comparison, reading GitHub's answer, the once-a-day rule and the background thread."""
import http.server
import json
import threading
import unittest
from unittest import mock

from common import updates


class VersionTest(unittest.TestCase):
    def test_parse(self):
        self.assertEqual(updates.parse_version("v1.2.0"), (1, 2, 0))
        self.assertEqual(updates.parse_version("1.10"), (1, 10))
        self.assertIsNone(updates.parse_version("latest"))

    def test_is_newer(self):
        self.assertTrue(updates.is_newer("1.0.1", "1.0.0"))
        self.assertTrue(updates.is_newer("v1.10.0", "1.9.9"))      # numbers, not text
        self.assertTrue(updates.is_newer("1.1", "1.0.9"))
        self.assertFalse(updates.is_newer("1.0", "1.0.0"))          # same version
        self.assertFalse(updates.is_newer("0.9", "1.0.0"))
        self.assertFalse(updates.is_newer("garbage", "1.0.0"))


class _Handler(http.server.BaseHTTPRequestHandler):
    body, status = b"", 200

    def do_GET(self):
        self.send_response(self.status)
        self.end_headers()
        self.wfile.write(self.body)

    def log_message(self, *args):
        pass


class FetchTest(unittest.TestCase):
    def serve(self, body, status=200):
        handler = type("H", (_Handler,), {"body": body if isinstance(body, bytes) else json.dumps(body).encode(), "status": status})
        server = http.server.HTTPServer(("127.0.0.1", 0), handler)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        return f"http://127.0.0.1:{server.server_port}/"

    def test_reads_release(self):
        url = self.serve({"tag_name": "v2.0.0", "html_url": "https://github.com/x/y/releases/tag/v2.0.0", "body": " Notes "})
        release = updates.fetch_latest(url)
        self.assertEqual((release.version, release.notes), ("2.0.0", "Notes"))
        self.assertTrue(release.url.endswith("v2.0.0"))

    def test_unsafe_page_url_falls_back(self):
        release = updates.fetch_latest(self.serve({"tag_name": "1.1", "html_url": "file:///etc/passwd"}))
        self.assertEqual(release.url, updates.RELEASES_URL)

    def test_bad_answers_are_oserror(self):
        for body, status in ((b"not json", 200), ({"no": "tag"}, 200), ({"tag_name": "nightly"}, 200), (b"{}", 404)):
            with self.assertRaises(OSError, msg=(body, status)):
                updates.fetch_latest(self.serve(body, status))

    def test_unreachable_is_oserror(self):
        with self.assertRaises(OSError):
            updates.fetch_latest("http://127.0.0.1:1/", timeout=2)


class ScheduleTest(unittest.TestCase):
    def test_due(self):
        self.assertTrue(updates.due(0))
        self.assertFalse(updates.due(1000, now=1000 + 3600))
        self.assertTrue(updates.due(1000, now=1000 + 25 * 3600))
        self.assertTrue(updates.due(5000, now=1000))       # saved time in the future: nonsense, check again

    def test_background_result_and_error(self):
        got = []
        done = threading.Event()
        release = updates.Release("2.0", "https://x", "")
        updates.check_in_background(lambda r, e: (got.append((r, e)), done.set()), fetch=lambda: release).join(5)
        self.assertEqual(got, [(release, None)])
        got.clear()

        def fail():
            raise OSError("offline")
        updates.check_in_background(lambda r, e: got.append((r, e)), fetch=fail).join(5)
        self.assertEqual(got, [(None, "offline")])


if __name__ == "__main__":
    unittest.main()

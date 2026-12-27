import sqlite3
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock

from knowledge.collector import MAX_BYTES, Reply, collect
from knowledge.registry import VERSION, load
from tests.test_registry import fixture


class Clock:
    now = 1735689600  # January 1, 2025 UTC

    def time(self):
        return self.now

    def sleep(self, seconds):
        self.now += seconds


class CollectorTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name) / "state.sqlite"
        self.clock = Clock()
        self.items = [fixture()]
        self.snapshot = lambda: dict(schema=1, taxonomy=VERSION, items=self.items)
        self.allow = Mock(return_value=True)

    def run_batch(self, *responses, batch="first"):
        self.request = Mock(side_effect=responses)
        return collect(
            self.path, batch, self.snapshot, self.allow, self.request, clock=self.clock
        )

    def rows(self, query):
        db = sqlite3.connect(self.path)
        try:
            return db.execute(query).fetchall()
        finally:
            db.close()

    def test_real_seed_never_requested(self):
        self.snapshot = load
        self.assertEqual(list(self.run_batch().values()), ["blocked"] * 58)
        self.request.assert_not_called()

    def test_preflight_denial(self):
        self.allow.return_value = False
        self.assertEqual(self.run_batch()["one"], "blocked")
        self.request.assert_not_called()

    def test_reject_redirect_denial_and_unexpected_payload(self):
        for code, body in [
            (302, b"x"),
            (403, b"x"),
            (304, b""),
            (200, b""),
            (200, b"x" * (MAX_BYTES + 1)),
        ]:
            self.assertEqual(
                self.run_batch(Reply(code, body), batch=str((code, len(body))))["one"],
                "rejected",
            )
            self.assertEqual(self.request.call_count, 1)
        self.assertFalse(self.rows("SELECT hash FROM payloads"))

    def test_conditional_refresh(self):
        self.run_batch(Reply(200, b"abc", '"tag"', "yesterday"))
        self.assertEqual(self.run_batch(Reply(304), batch="next")["one"], "unchanged")
        self.request.assert_called_once_with(
            self.items[0]["url"],
            {"If-None-Match": '"tag"', "If-Modified-Since": "yesterday"},
        )
        self.assertEqual(
            self.run_batch(Reply(200, b"abc"), batch="third")["one"], "duplicate"
        )
        self.assertEqual(len(self.rows("SELECT hash FROM payloads")), 1)

    def test_resume_after_interruption(self):
        self.items.append(fixture("two"))
        start = self.clock.time()
        with self.assertRaises(KeyboardInterrupt):
            self.run_batch(Reply(200, b"abc"), KeyboardInterrupt())
        self.assertEqual(
            self.run_batch(Reply(200, b"abc")), {"one": "stored", "two": "duplicate"}
        )
        self.assertEqual(self.clock.time() - start, 10)
        self.assertEqual(self.request.call_count, 1)
        self.run_batch()
        self.request.assert_not_called()
        self.assertEqual(self.rows("SELECT body FROM payloads"), [(b"abc",)])

    def test_retry_window_and_cap(self):
        start = self.clock.time()
        self.assertEqual(
            self.run_batch(Reply(429, retry_after=15), TimeoutError(), Reply(503))[
                "one"
            ],
            "exhausted",
        )
        self.assertEqual(self.clock.time() - start, 20)
        self.assertEqual(
            self.rows("SELECT outcome FROM events ORDER BY rowid"),
            [
                (s,)
                for s in [
                    "started",
                    "retry",
                    "started",
                    "retry",
                    "started",
                    "exhausted",
                ]
            ],
        )
        self.run_batch()
        self.request.assert_not_called()

    def test_retry_succeeds(self):
        self.assertEqual(
            self.run_batch(ConnectionError(), Reply(200, b"abc"))["one"], "stored"
        )
        self.assertEqual(self.allow.call_count, 2)

    def test_expired_during_wait(self):
        self.assertEqual(
            self.run_batch(Reply(429, retry_after=32 * 86400))["one"], "blocked"
        )
        self.assertEqual(self.request.call_count, 1)

    def test_withdrawn_during_request(self):
        def withdraw(url, headers):
            self.items[0]["state"] = "withdrawn"
            return Reply(200, b"abc")

        self.assertEqual(
            collect(
                self.path,
                "batch",
                self.snapshot,
                self.allow,
                withdraw,
                clock=self.clock,
            )["one"],
            "blocked",
        )
        self.assertFalse(self.rows("SELECT hash FROM payloads"))

    def test_expired_during_response(self):
        def delayed(url, headers):
            self.clock.sleep(32 * 86400)
            return Reply(200, b"late")

        result = collect(
            self.path, "batch", self.snapshot, self.allow, delayed, clock=self.clock
        )
        self.assertEqual(result["one"], "blocked")
        self.assertFalse(self.rows("SELECT hash FROM payloads"))

    def test_changed_content_preserves_versions(self):
        self.run_batch(Reply(200, b"abc"))
        self.run_batch(Reply(200, b"def"), batch="second")
        self.assertEqual(
            self.rows("SELECT body FROM payloads ORDER BY body"), [(b"abc",), (b"def",)]
        )

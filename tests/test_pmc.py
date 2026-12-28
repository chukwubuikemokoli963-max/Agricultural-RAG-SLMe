from datetime import date, timedelta
from hashlib import sha256
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch, MagicMock

from knowledge import pmc
from knowledge.processing import pmc_body, extract
from knowledge.registry import subject_digest, plan, USES


class PmcTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.draft = pmc.drafts()
        self.item = next(i for i in self.draft["items"] if i["state"] == "pending")

    def approve_fixture(self, item):
        self.draft["items"] = [item]
        proof = sha256(b"fixture").hexdigest()
        (self.root / proof).write_bytes(b"fixture")
        item.update(
            state="approved",
            review=dict(
                subject_sha256=subject_digest(item),
                reviewer="Test fixture",
                jurisdiction="NG",
                terms_url=pmc.TERMS,
                license_url=pmc.BY,
                proof_sha256=proof,
                reviewed=date.today().isoformat(),
                expires=(date.today() + timedelta(days=2)).isoformat(),
                attribution="Fixture",
                publisher_verified=True,
                access=True,
                robots=True,
                third_party=True,
                opt_out=False,
                interval_seconds=2,
                rights={
                    k: "allow" if k in ("store", "index") else "deny" for k in USES
                },
            ),
        )

    def execute(self):
        path = self.root / "registry.json"
        path.write_text(json.dumps(self.draft))
        return pmc.run(self.root / "test.db", "fixture", path, self.root)

    def test_frozen_drafts(self):
        self.assertEqual(len(self.draft["items"]), 100)
        self.assertEqual(sum(i["state"] == "conflict" for i in self.draft["items"]), 1)
        self.assertFalse(plan(self.draft)[0])
        with patch.object(pmc, "_get") as get:
            self.assertEqual(len(self.execute()), 100)
            get.assert_not_called()

    def test_conflict_cannot_be_overridden(self):
        item = next(i for i in self.draft["items"] if i["state"] == "conflict")
        self.approve_fixture(item)
        with patch.object(pmc, "_get") as get:
            self.assertEqual(self.execute()[item["id"]], "blocked")
            get.assert_not_called()

    def test_missing_archive(self):
        self.approve_fixture(self.item)
        (self.root / self.item["review"]["proof_sha256"]).write_bytes(b"changed")
        with patch.object(pmc, "_get") as get:
            self.assertEqual(self.execute()[self.item["id"]], "blocked")
            get.assert_not_called()

    def test_robots_change(self):
        self.approve_fixture(self.item)
        with patch.object(pmc, "_get", return_value=pmc.Reply(200, b"changed")) as get:
            self.assertEqual(self.execute()[self.item["id"]], "blocked")
            self.assertEqual(get.call_count, 1)

    def test_observation(self):
        source = dict(pmcid="PMC123", pmid="999", title="Title")
        record = dict(
            pmcid="PMC123",
            pmid=999,
            title="Title",
            doi="doi",
            version=1,
            is_pmc_openaccess=True,
            is_retracted=False,
            is_manuscript=False,
            is_historical_ocr=False,
            license_code="CC BY",
            text_url="s3://pmc-oa-opendata/PMC123.1/PMC123.1.txt?md5=" + "f" * 32,
        )

        def check(**changes):
            return pmc.observation(
                "doi", source, json.dumps({**record, **changes}).encode()
            )["holds"]

        self.assertFalse(check())
        self.assertEqual(check(is_retracted=True), ["status"])
        self.assertEqual(check(license_code="CC BY-NC-ND"), ["license"])
        self.assertEqual(check(doi="another"), ["identity"])
        self.assertEqual(check(text_url="https://example.org/"), ["text"])

    def test_fixed_destination(self):
        for url in (
            "http://example.org",
            self.item["url"] + "?query=1",
            pmc.ROOT + "PMC1.1/PMC2.1.txt",
        ):
            with self.assertRaises(ValueError):
                pmc._get(url)
        with patch.object(
            pmc.socket, "getaddrinfo", return_value=[(0, 0, 0, "", ("127.0.0.1", 443))]
        ):
            with self.assertRaises(ValueError):
                pmc._get(self.item["url"])
        self.assertIsNone(pmc.NoRedirect().redirect_request(None))

    def test_oversize(self):
        with patch.object(
            pmc.socket, "getaddrinfo", return_value=[(0, 0, 0, "", ("8.8.8.8", 443))]
        ), patch.object(pmc, "build_opener") as opener:
            response = opener.return_value.open.return_value.__enter__.return_value
            response.status = 200
            response.url = self.item["url"]
            response.headers = {"Content-Length": str(pmc.MAX_BYTES + 1)}
            with self.assertRaises(ValueError):
                pmc._get(self.item["url"])
            response.read.assert_not_called()

    def test_collection(self):
        self.approve_fixture(self.item)
        audit = pmc.load(pmc.AUDIT)["records"][self.item["id"][4:]]
        reply = pmc.Reply(
            200,
            (
                "DOI: "
                + self.item["id"][4:]
                + "\nLicense: Creative Commons Attribution\n\x9f"
                + "=" * 30
                + "\x9fbody"
            ).encode(),
            '"' + audit["etag"] + '"',
        )
        with patch.object(pmc, "observation", return_value=audit), patch.object(
            pmc.time, "sleep"
        ), patch.object(
            pmc, "_get", side_effect=[pmc.Reply(404), pmc.Reply(200, b"{}"), reply]
        ) as get:
            self.assertEqual(self.execute()[self.item["id"]], "stored")
            self.assertEqual(get.call_args.args[1]["If-Match"], reply.etag)
        with self.assertRaises(ValueError):
            pmc._text(self.item, "different", {}, MagicMock(return_value=reply))

    def test_body(self):
        raw = (
            "DOI: test\nLicense: Creative Commons Attribution\ncontact@example.org\n\x9f"
            + "=" * 30
            + "\x9f\nPublic prose\nDOI: peer-review\nprivate"
        ).encode()
        self.assertEqual(extract(pmc_body(raw, "test")), ["Public prose"])
        with self.assertRaises(ValueError):
            pmc_body(raw, "different")

    def test_worksheet_must_be_completed(self):
        worksheet = pmc.worksheet()
        self.assertEqual(sum("review" in i for i in worksheet["items"]), 99)
        with self.assertRaises(ValueError):
            plan(worksheet)

    def test_mismatched_license_text(self):
        raw = (
            "DOI: test\nLicense: Creative Commons Attribution NonCommercial\n\x9f"
            + "=" * 30
            + "\x9fbody"
        ).encode()
        with self.assertRaises(ValueError):
            pmc_body(raw, "test")

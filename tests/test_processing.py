import json
import sqlite3
import unittest
from datetime import date
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory

from pypdf import PdfWriter
from pypdf.generic import DecodedStreamObject, NameObject, DictionaryObject

from knowledge.collector import Reply, collect
from knowledge.processing import build, inspect, fingerprint, resolve, extract
from knowledge.registry import VERSION, subject_digest
from tests.test_registry import fixture
from tests.test_collector import Clock

DAY = date(2025, 1, 1)


class ProcessingTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.db = Path(temp.name) / "state.sqlite"
        self.items = [fixture()]
        self.registry = dict(schema=1, taxonomy=VERSION, items=self.items)
        self.clock = Clock()
        self.reviews = {}

    def ingest(self, *bodies, batch="first"):
        replies = iter(bodies)
        collect(
            self.db,
            batch,
            lambda: self.registry,
            lambda job: True,
            lambda url, headers: Reply(200, next(replies)),
            clock=self.clock,
        )

    def review(self):
        docs, _ = inspect(self.db, self.registry, today=DAY)
        self.reviews = {
            key: dict(
                family=key,
                reviewer="Fixture reviewer",
                decision="primary",
                fingerprint=fingerprint(doc),
            )
            for key, doc in docs.items()
        }

    def manifest(self):
        return build(self.db, self.registry, self.reviews, today=DAY)

    def test_rebuild_and_resolve_every_span(self):
        self.ingest(b"  Drought   affects maize.\f" + b"soil " * 200)
        self.assertFalse(json.loads(self.manifest())["documents"])
        self.review()
        first = self.manifest()
        self.assertEqual(first, self.manifest())
        result = json.loads(first)
        doc = result["documents"]["one"]
        self.assertIn("problem.drought", doc["topics"])
        self.assertEqual(doc["pages"][0], "Drought affects maize.")
        self.assertEqual(len(result["citations"]), 3)
        for span in result["citations"]:
            self.assertEqual(resolve(result["documents"], span), span["text"])
        for edit in (
            dict(raw="wrong"),
            dict(page=0),
            dict(start=-1),
            dict(text="wrong"),
        ):
            with self.assertRaises(ValueError):
                resolve(result["documents"], {**span, **edit})

    def test_scan_and_pdf(self):
        pdf = PdfWriter()
        page = pdf.add_blank_page(100, 100)
        font = DictionaryObject(
            {
                NameObject("/Type"): NameObject("/Font"),
                NameObject("/Subtype"): NameObject("/Type1"),
                NameObject("/BaseFont"): NameObject("/Helvetica"),
            }
        )
        page[NameObject("/Resources")] = DictionaryObject(
            {NameObject("/Font"): DictionaryObject({NameObject("/F1"): font})}
        )
        stream = DecodedStreamObject()
        stream.set_data(b"BT /F1 12 Tf 10 20 Td (Maize) Tj ET")
        page[NameObject("/Contents")] = pdf._add_object(stream)
        output = BytesIO()
        pdf.write(output)
        self.assertEqual(extract(output.getvalue()), ["Maize"])
        image_page = pdf.add_blank_page(100, 100)
        image = DecodedStreamObject()
        image.set_data(b"q 100 0 0 100 0 0 cm BI /W 1 /H 1 /CS /G /BPC 8 ID \x80 EI Q")
        image_page[NameObject("/Contents")] = pdf._add_object(image)
        output = BytesIO()
        pdf.write(output)
        self.ingest(output.getvalue())
        self.assertIn("OCR", json.loads(self.manifest())["holds"]["one"][0])

    def test_invalid_input(self):
        for body in (b"\xff", b"<html>hidden</html>", b"\0", b"  "):
            with self.assertRaises(ValueError):
                extract(body)

    def test_normalized_duplicates(self):
        self.items.append(fixture("two"))
        self.ingest(b"Cassava leaves", b" cassava   leaves ")
        self.review()
        self.assertFalse(json.loads(self.manifest())["documents"])
        self.reviews["two"].update(family="one", decision="variant")
        self.assertEqual(list(json.loads(self.manifest())["documents"]), ["one"])

    def test_near_duplicate(self):
        self.items.append(fixture("two"))
        text = " ".join(map(str, range(40))).encode()
        self.ingest(text, text + b" appendix")
        self.review()
        self.assertFalse(json.loads(self.manifest())["documents"])

    def test_translation_and_family_withdrawal(self):
        other = fixture("two")
        other["language"] = "language.pcm"
        other["review"]["subject_sha256"] = subject_digest(other)
        self.items.append(other)
        self.ingest(b"No rain", b"Rain no dey fall")
        self.review()
        self.reviews["two"].update(family="one", decision="variant")
        self.assertEqual(list(json.loads(self.manifest())["documents"]), ["one"])
        other["state"] = "withdrawn"
        result = json.loads(self.manifest())
        self.assertFalse(result["documents"])
        self.assertFalse(result["citations"])
        self.assertIn("withdrawn", result["holds"]["two"])

    def test_revision_invalidates_review(self):
        self.ingest(b"first")
        self.review()
        self.ingest(b"second", batch="second")
        self.assertFalse(json.loads(self.manifest())["documents"])
        self.review()
        self.assertEqual(
            json.loads(self.manifest())["documents"]["one"]["pages"], ["second"]
        )

    def test_expiry(self):
        self.ingest(b"fixture")
        self.review()
        expired = build(self.db, self.registry, self.reviews, today=date(2025, 2, 1))
        self.assertFalse(json.loads(expired)["citations"])

    def test_corrupt_payload(self):
        self.ingest(b"fixture")
        db = sqlite3.connect(self.db)
        with db:
            db.execute("UPDATE payloads SET body=?", (b"changed",))
        db.close()
        with self.assertRaises(ValueError):
            self.manifest()

    def test_cli_does_not_replace_snapshot(self):
        from unittest.mock import patch
        from knowledge.processing import main

        self.ingest(b"example")
        self.review()
        registry = self.db.with_suffix(".json")
        ledger = self.db.with_suffix(".reviews")
        target = self.db.with_suffix(".snapshot")
        registry.write_text(json.dumps(self.registry))
        ledger.write_text(json.dumps(self.reviews))
        with patch(
            "sys.argv",
            list(map(str, ["processing", self.db, registry, ledger, target])),
        ), patch("builtins.print"):
            main()
            self.assertEqual(
                target.read_bytes(), build(self.db, self.registry, self.reviews)
            )
            with self.assertRaises(FileExistsError):
                main()

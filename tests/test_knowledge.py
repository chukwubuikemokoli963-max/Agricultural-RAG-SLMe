import csv
import unittest

from jsonschema import ValidationError

from knowledge.catalog import (
    ROOT,
    TERMS,
    build_index,
    candidates,
    migrate,
    resolve,
    validate,
)


def rows():
    with (ROOT.parent / "data/documents.csv").open(
        encoding="utf8", newline=""
    ) as source:
        yield from csv.DictReader(source)


class KnowledgeTests(unittest.TestCase):
    def setUp(self):
        self.row = next(row for row in rows() if row["crop"] != "(general)")
        self.record = migrate(self.row)
        self.text = self.row["text"]

    def test_synonyms_and_unicode(self):
        self.assertEqual(resolve("crop", " CORN "), "crop.maize")
        self.assertEqual(resolve("country", "Co\u0302te d'Ivoire"), "country.ci")
        self.assertEqual(candidates("crop", "Kasava", "pcm"), ("crop.cassava",))
        self.assertEqual(
            candidates("problem", "rain no dey fall", "pcm"), ("problem.drought",)
        )
        self.assertFalse(candidates("problem", "rain no dey fall", "en"))

    def test_no_guessing(self):
        self.assertEqual(
            candidates("crop", "beans"), ("crop.common_bean", "crop.cowpea")
        )
        self.assertEqual(candidates("crop", "unknown"), ())
        for label in ("beans", "unknown"):
            with self.assertRaises(ValueError):
                migrate(dict(self.row, crop=label))

    def test_bad_catalog(self):
        for labels in ({"en": [" "]}, {"en": ["x"], "xx": ["y"]}, {"en": "x"}):
            with self.assertRaises(ValueError):
                build_index({**TERMS, "crop.example": labels})

    def test_migration(self):
        records = [migrate(row) for row in rows()]
        self.assertEqual(len(records), 695)
        self.assertEqual(len({r["id"] for r in records}), 695)
        self.assertEqual(sum(r["crop"] is None for r in records), 63)
        self.assertTrue(
            all(r["review"] == "pending" and not r["edges"] for r in records)
        )
        self.assertEqual(self.record, migrate(self.row))

    def test_invalid_migration(self):
        for changes in (
            dict(document_id=""),
            dict(origin="external"),
            dict(country="?"),
        ):
            with self.assertRaises(ValueError):
                migrate({**self.row, **changes})

    def test_record_guards(self):
        for changes in (
            dict(version="2.0.0"),
            dict(review="approved"),
            dict(country="crop.maize"),
            dict(zone="zone.unknown"),
            dict(license=" "),
            dict(url="file:///tmp"),
            dict(extra=True),
            dict(language="language.xx"),
        ):
            with self.subTest(changes=changes), self.assertRaises(
                (ValidationError, ValueError)
            ):
                validate({**self.record, **changes}, self.text)
        with self.assertRaises(ValueError):
            validate(self.record, self.text + "!")

    def test_external_provenance(self):
        external = dict(self.record, origin="external", url="https://example.org/item")
        with self.assertRaises(ValidationError):
            validate(external, self.text)
        external["retrieved"] = "2025-01-01T00:00:00Z"
        validate(external, self.text)
        for change in (dict(url=None), dict(retrieved="yesterday")):
            with self.assertRaises(ValidationError):
                validate({**external, **change}, self.text)

    def test_edge_contract(self):
        edge = dict(relation="faces", target="problem.drought", start=0, end=7)
        record = dict(self.record, edges=[edge])
        validate(record, self.text)
        with self.assertRaises(ValueError):
            validate(dict(record, crop=None), self.text)
        for change in (
            dict(start=-1),
            dict(start=7),
            dict(end=len(self.text) + 1),
            dict(target="crop.maize"),
            dict(relation="cures"),
        ):
            with self.assertRaises((ValueError, ValidationError)):
                validate(dict(record, edges=[{**edge, **change}]), self.text)

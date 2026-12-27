import io
import unittest

from knowledge.registry import USES, load, plan
from knowledge.shortlist import BASE, reconcile, registry, write_queue


class ShortlistTests(unittest.TestCase):
    def setUp(self):
        self.epmc = load(BASE / "europepmc.json")
        self.cross = load(BASE / "crossref.json")
        self.proof = load(BASE / "evidence.json")
        self.doi = next(iter(self.epmc))

    def rows(self):
        return reconcile(self.epmc, self.cross, self.proof)

    def test_rebuild(self):
        output = io.StringIO()
        write_queue(output)
        self.assertEqual(output.getvalue().encode(), (BASE / "review.csv").read_bytes())
        rows = self.rows()
        self.assertEqual(len(rows), 100)
        self.assertEqual(sum("ng" in row["countries"].split() for row in rows), 60)
        self.assertEqual(len({r["publisher"] for r in rows}), 7)
        earlier = load(BASE.parent / "pilot" / "observations.json")
        self.assertFalse(set(self.epmc) & {r["doi"] for r in earlier["records"]})

    def test_no_permissions(self):
        self.epmc[self.doi]["state"] = "approved"
        snapshot = registry(self.rows())
        for use in USES:
            jobs, blocked = plan(snapshot, [use])
            self.assertFalse(jobs)
            self.assertEqual(len(blocked), 100)

    def test_duplicate_pmcid(self):
        self.epmc[self.doi]["pmcid"] = list(self.epmc.values())[1]["pmcid"]
        with self.assertRaises(ValueError):
            self.rows()

    def test_missing_deposit(self):
        del self.cross[self.doi]
        with self.assertRaises(ValueError):
            self.rows()

    def test_invalid_deposit(self):
        for field, value in [
            ("title", "unrelated"),
            ("vor", "https://example.org/licenses/by/4.0/"),
            ("start", "2099-01-01"),
        ]:
            with self.subTest(field=field):
                original = self.cross[self.doi][field]
                self.cross[self.doi][field] = value
                with self.assertRaises(ValueError):
                    self.rows()
                self.cross[self.doi][field] = original

    def test_notice_disagreement(self):
        next(iter(self.proof["notices"].values()))[
            "notice"
        ] = "https://creativecommons.org/licenses/by/3.0/"
        with self.assertRaises(ValueError):
            self.rows()

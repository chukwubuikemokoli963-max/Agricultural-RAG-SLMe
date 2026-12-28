import json
import unittest
from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory

from knowledge.catalog import VERSION
from knowledge.collector import collect, Reply
from knowledge.graph import active, build, expand, precision, propose, sample
from knowledge.graph_demo import fixture
from knowledge.processing import build as manifest, inspect, fingerprint
from tests.test_collector import Clock
from tests.test_registry import fixture as source


class GraphTests(unittest.TestCase):
    def setUp(self):
        self.snapshot, self.ledger = fixture()

    def graph(self):
        return build(self.snapshot, self.ledger)

    def query(self, crop="maize", country="ng", season="wet", zone=None):
        return expand(
            self.snapshot,
            self.ledger,
            "crop." + crop,
            "country." + country,
            season,
            zone,
        )

    def test_conflict_and_pending(self):
        graph = self.graph()
        self.assertEqual(len(graph["edges"]), 14)
        self.assertEqual(len(active(graph)), 11)
        conflicts = [e for e in graph["edges"].values() if e["conflict"]]
        self.assertEqual({e["polarity"] for e in conflicts}, {"supports", "disputes"})
        self.assertNotIn("problem.flood", {e["target"] for e in self.query()})
        self.assertNotIn("pest.aphid", {e["target"] for e in self.query("cassava")})
        self.assertFalse(active(build(self.snapshot, propose(self.snapshot))))

    def test_scope(self):
        self.assertEqual(len(self.query()), 3)
        self.assertEqual(self.query(country="gh")[0]["target"], "intervention.mulching")
        self.assertEqual(self.query(season="dry")[0]["target"], "problem.drought")
        self.ledger[0]["zone"] = "zone.sahel"
        self.assertEqual(len(self.query()), 2)
        self.assertEqual(len(self.query(zone="zone.sahel")), 1)
        self.assertFalse(self.query(zone="zone.humid_forest"))
        self.ledger[0]["season"] = "unspecified"
        self.assertFalse(self.query(season="unspecified", zone="zone.sahel"))

    def test_duplicate_decision(self):
        self.ledger.append(dict(self.ledger[0], state="rejected"))
        with self.assertRaises(ValueError):
            self.graph()

    def test_invalid_edges(self):
        for change in (
            dict(reviewer=" "),
            dict(note=""),
            dict(page=0),
            dict(end=True),
            dict(relation="cures"),
            dict(target="country.ng"),
            dict(excerpt="different"),
            dict(zone="zone.unknown"),
            dict(polarity="unknown"),
            dict(season="summer"),
        ):
            with self.subTest(change=change), self.assertRaises(ValueError):
                build(self.snapshot, [{**self.ledger[0], **change}])

    def test_revised_document(self):
        self.snapshot["documents"]["practice-01"]["pages"][0] += " Revision."
        self.assertEqual(len(self.query()), 2)
        self.assertEqual(len(self.graph()["excluded"]), 1)

    def test_withdrawal(self):
        self.ledger[0]["state"] = "withdrawn"
        del self.snapshot["documents"]["practice-02"]
        self.assertEqual(len(self.query()), 1)
        self.assertNotIn("pest.fall_armyworm", self.graph()["nodes"])
        self.snapshot["holds"]["practice-03"] = ["withdrawn"]
        with self.assertRaises(ValueError):
            self.graph()

    def test_precision(self):
        graph = self.graph()
        chosen = sample(graph, 2)
        self.assertEqual(chosen, sample(graph, 2))
        self.assertNotIn("reviewer", next(iter(chosen.values())))
        votes = {
            k: dict(reviewer="independent-fixture", supported=i == 0, note="test only")
            for i, k in enumerate(chosen)
        }
        self.assertEqual(precision(graph, votes, 2)["precision"], 0.5)
        with self.assertRaises(ValueError):
            precision(graph, votes, 3)
        votes[next(iter(votes))]["reviewer"] = "simulated"
        with self.assertRaises(ValueError):
            precision(graph, votes, 2)

    def test_order(self):
        first = self.graph()
        self.ledger.reverse()
        self.assertEqual(first, self.graph())

    def test_real_pipeline_fixture(self):
        registry = dict(schema=1, taxonomy=VERSION, items=[source()])
        day = date(2025, 1, 1)
        with TemporaryDirectory() as root:
            db = Path(root) / "state.sqlite"
            collect(
                db,
                "practice",
                lambda: registry,
                lambda job: True,
                lambda url, h: Reply(200, b"Plot A. Maize showed wilting."),
                clock=Clock(),
            )
            docs, _ = inspect(db, registry, today=day)
            reviews = {
                "one": dict(
                    family="test",
                    reviewer="fixture",
                    decision="primary",
                    fingerprint=fingerprint(docs["one"]),
                )
            }

            def current():
                return json.loads(manifest(db, registry, reviews, today=day))

            rows = propose(current())
            self.assertEqual(rows[0]["start"], 8)
            rows[0].update(
                state="approved",
                season="wet",
                polarity="supports",
                reviewer="simulated",
                note="Fixture only",
            )
            self.assertEqual(len(active(build(current(), rows))), 1)
            registry["items"][0]["state"] = "withdrawn"
            self.assertFalse(build(current(), rows)["edges"])

    def test_search_terms(self):
        from knowledge.graph import search_terms

        args = (self.snapshot, self.ledger, "crop.maize", "country.ng", "dry")
        terms = search_terms(*args, language="language.pcm")
        self.assertEqual(list(terms), ["rain no dey fall"])
        self.assertEqual(terms["rain no dey fall"], [self.query(season="dry")[0]["id"]])
        self.assertEqual(self.graph()["mode"], "demo")

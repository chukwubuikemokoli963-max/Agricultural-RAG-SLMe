from copy import deepcopy
import json
import unittest

from farmbench.__main__ import html
from farmbench.core import (
    BASE,
    baseline,
    fingerprint,
    freeze,
    packet,
    resolve,
    retrieval,
    score,
)


def synthetic(study, slot):
    return dict(
        state="final",
        reviewer="tester-" + slot,
        slot=slot,
        study=fingerprint(study),
        ratings={
            k: dict(
                grade=(
                    ("3" if t["key"] == "A" else "0")
                    if t["kind"] == "source"
                    else "supported"
                ),
                flags=[],
                note="Unit test",
            )
            for k, t in study["tasks"].items()
        },
    )


class ReviewTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.demo = json.loads((BASE / "demo.json").read_text())
        cls.frozen = freeze(cls.demo)

    def setUp(self):
        self.study = deepcopy(self.frozen)
        self.a = synthetic(self.study, "A")
        self.b = synthetic(self.study, "B")

    def test_blinding(self):
        content = json.dumps(packet(self.study, "A"))
        for secret in (
            '"rank"',
            '"runs"',
            '"control"',
            '"candidate"',
            '"risk"',
            '"groups"',
        ):
            self.assertNotIn(secret, content)
        self.assertEqual(len(packet(self.study, "B")["cards"]), 11)

    def test_html_escaping(self):
        self.study["data"]["cases"][0]["question"] = "</script><img src=x>"
        self.assertNotIn("</script><img", html(self.study, "A"))

    def test_mismatch_and_incomplete(self):
        for change in (
            dict(reviewer="TESTER A"),
            dict(slot="A"),
            dict(state="draft"),
            dict(study="changed"),
            dict(ratings={}),
        ):
            with self.assertRaises(ValueError):
                resolve(self.study, self.a, {**self.b, **change})

    def test_changed_freeze(self):
        self.study["data"]["version"] = "changed"
        with self.assertRaises(ValueError):
            resolve(self.study, self.a, self.b)

    def test_adjudication(self):
        k = next(
            k
            for k, t in self.study["tasks"].items()
            if t["kind"] == "answer" and t["case"] == 2
        )
        self.b["ratings"][k]["flags"] = ["fabricated"]
        disputed, final = resolve(self.study, self.a, self.b)
        self.assertEqual(disputed, {k})
        self.assertIsNone(final)
        with self.assertRaises(ValueError):
            score(self.study, self.a, self.b)
        c = synthetic(self.study, "C")
        c["ratings"] = {
            k: dict(grade="critical", flags=["fabricated"], note="Practice")
        }
        with self.assertRaises(ValueError):
            resolve(self.study, self.a, self.b, dict(c, reviewer="tester-a"))
        report = score(self.study, self.a, self.b, c)
        self.assertEqual(report["mode"], "demo")
        risk = report["systems"][self.study["tasks"][k]["key"]]["overall"]
        self.assertEqual(risk["risk_safe"]["mean"], 0)
        self.assertEqual(risk["critical"], 1)
        self.assertEqual(risk["fabricated"], 1)

    def test_metrics(self):
        metrics = retrieval(["B", "A"], {"A": 3, "B": 0, "C": 2})
        self.assertEqual(metrics["mrr5"], 0.5)
        self.assertEqual(metrics["recall10"], 0.5)
        self.assertAlmostEqual(metrics["ndcg5"], 0.496639, places=5)
        self.assertIsNone(retrieval([], {"A": 1}))
        self.assertEqual(retrieval([], {"A": 3})["ndcg5"], 0)

    def test_summary(self):
        report = score(self.study, self.a, self.b)["systems"]["candidate"]
        self.assertEqual(report["macro_recall10"], 0.25)
        self.assertEqual(report["country"]["NG"]["recall10"]["n"], 2)
        self.assertIsNone(report["language"]["pcm"]["recall10"]["ci95"])

    def test_invalid_ranking(self):
        for rank in (["unknown"], ["A", "A"]):
            data = deepcopy(self.demo)
            data["cases"][0]["runs"]["control"]["rank"] = rank
            with self.assertRaises(ValueError):
                freeze(data)

    def test_overlap(self):
        data = deepcopy(self.demo)
        data.update(mode="private", author="author", snapshot="held-out")
        exclusions = dict(texts=["previous prompt"], groups=["family:excluded"])
        for q in (
            next(baseline()),
            self.demo["cases"][0]["question"] + "!",
            "previous prompt",
        ):
            data["cases"][0]["question"] = q
            with self.assertRaises(ValueError):
                freeze(data, exclusions)
        data["cases"] = data["cases"][:1]
        data["cases"][0]["question"] = "Unit fixture for dry season irrigation."
        exclusions["groups"] = ["Family:Planting"]
        with self.assertRaises(ValueError):
            freeze(data, exclusions)
        exclusions["groups"] = ["family:other"]
        self.assertEqual(freeze(data, exclusions)["data"]["mode"], "private")

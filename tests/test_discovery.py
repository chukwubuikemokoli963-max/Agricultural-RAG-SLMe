import unittest
from knowledge.discovery import PILOT, reconcile
from knowledge.registry import load, plan, USES


class DiscoveryTests(unittest.TestCase):
    def setUp(self):
        self.data = load(PILOT)

    def test_frozen_observations(self):
        snapshot, report = reconcile(self.data)
        self.assertEqual(snapshot, load(PILOT.with_name("candidates.json")))
        self.assertEqual(
            {k: v["license_check"] for k, v in report.items()},
            {
                "prototype:21": "conflict",
                "prototype:650": "repository only",
                "prototype:652": "corroborated",
                "prototype:694": "corroborated",
            },
        )
        self.assertTrue(all(row["title_changed"] for row in report.values()))
        for use in USES:
            jobs, blocked = plan(snapshot, [use])
            self.assertEqual(len(blocked), 4)
            self.assertFalse(jobs)

    def test_untrusted_fields_cannot_promote(self):
        self.data["records"][2].update(state="approved", review={"access": True})
        snapshot, _ = reconcile(self.data)
        self.assertFalse(plan(snapshot)[0])

    def test_unknown_license_is_held(self):
        self.data["records"][2]["crossref"][
            "vor_license"
        ] = "https://example.org/licenses/by/4.0/"
        snapshot, report = reconcile(self.data)
        self.assertEqual(report["prototype:652"]["license_check"], "conflict")
        self.assertEqual(snapshot["items"][2]["state"], "conflict")

    def test_mismatched_evidence(self):
        for path, value in [
            (("handle",), "other"),
            (("article", "sha256"), "missing"),
            (("robots", "url"), "https://example.org/robots.txt"),
            (("doi",), "10.9999/other"),
        ]:
            data = load(PILOT)
            target = data["records"][2]
            for field in path[:-1]:
                target = target[field]
            target[path[-1]] = value
            with self.assertRaises(ValueError):
                reconcile(data)

    def test_duplicate(self):
        self.data["records"].append(self.data["records"][2])
        with self.assertRaises(ValueError):
            reconcile(self.data)

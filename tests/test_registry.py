import unittest
from datetime import date

from knowledge.registry import (
    USES,
    VERSION,
    load,
    plan,
    seed,
    subject_digest,
    unique_keys,
)


def fixture(key="one", interval=5):
    item = dict(
        id=key,
        publisher="Fixture",
        url="https://farm.example/" + key,
        country="country.ng",
        crop="crop.maize",
        language="language.en",
        license="CC-BY-4.0",
        state="approved",
    )
    item["review"] = dict(
        subject_sha256=subject_digest(item),
        reviewer="Test reviewer",
        jurisdiction="NG",
        terms_url="https://farm.example/terms",
        license_url="https://creativecommons.org/licenses/by/4.0/",
        proof_sha256="a" * 64,
        reviewed="2025-01-01",
        expires="2025-02-01",
        attribution="Fixture author, example item, CC BY 4.0",
        publisher_verified=True,
        access=True,
        robots=True,
        third_party=True,
        opt_out=False,
        interval_seconds=interval,
        rights={k: "allow" if k in {"store", "index"} else "unknown" for k in USES},
    )
    return item


def decide(*items, scopes=("index",), day="2025-01-01"):
    return plan(
        dict(schema=1, taxonomy=VERSION, items=list(items)),
        scopes,
        today=date.fromisoformat(day),
    )


class RegistryTests(unittest.TestCase):
    def test_candidates(self):
        registry = load()
        self.assertEqual(registry, seed())
        jobs, blocked = plan(registry)
        self.assertEqual(len(blocked), 58)
        self.assertFalse(jobs)

    def test_approved_and_host_limit(self):
        jobs, blocked = decide(fixture(), fixture("two", 12))
        self.assertFalse(blocked)
        self.assertEqual([job["interval_seconds"] for job in jobs], [12, 12])
        self.assertEqual(jobs[0]["scopes"], ["index", "store"])
        self.assertEqual(jobs[0]["url"], fixture()["url"])

    def test_validity_window(self):
        for day in ("2024-12-31", "2025-02-01"):
            self.assertFalse(decide(fixture(), day=day)[0])

    def test_missing_and_withdrawn(self):
        item = fixture()
        for state in ("withdrawn", "denied", "conflict", "pending"):
            self.assertFalse(decide(dict(item, state=state))[0])
        del item["review"]
        self.assertFalse(decide(item)[0])

    def test_access_and_ownership(self):
        for field in (
            "access",
            "publisher_verified",
            "robots",
            "third_party",
            "opt_out",
        ):
            item = fixture()
            item["review"][field] = field == "opt_out"
            self.assertFalse(decide(item)[0], field)

    def test_scopes(self):
        self.assertFalse(decide(fixture(), scopes=["train"])[0])
        for scope, value in (
            ("train", "conflict"),
            ("store", "deny"),
            ("index", "unknown"),
        ):
            item = fixture()
            item["review"]["rights"][scope] = value
            self.assertFalse(decide(item)[0])
        with self.assertRaises(ValueError):
            decide(fixture(), scopes=["all"])

    def test_incomplete_terms_and_invalid_limits(self):
        for key, value in (
            ("terms_url", ""),
            ("reviewer", " "),
            ("interval_seconds", True),
            ("interval_seconds", 0),
            ("proof_sha256", "missing"),
            ("rights", {}),
        ):
            item = fixture()
            item["review"][key] = value
            with self.assertRaises(ValueError):
                decide(item)

    def test_license_hold(self):
        item = fixture()
        item["license"] = "CC-BY-SA-4.0"
        item["review"]["subject_sha256"] = subject_digest(item)
        self.assertFalse(decide(item)[0])

    def test_no_review_transfer(self):
        self.assertFalse(decide(dict(fixture(), url="https://farm.example/other"))[0])

    def test_invalid_snapshot(self):
        for change in (
            dict(country="crop.maize"),
            dict(url="https://user@farm.example/a"),
            dict(url="https://farm.example/../other"),
            dict(state="yes"),
        ):
            with self.assertRaises(ValueError):
                decide(fixture(), dict(fixture("two"), **change))
        with self.assertRaises(ValueError):
            plan(dict(schema=1, taxonomy="old", items=[]))

    def test_duplicates(self):
        with self.assertRaises(ValueError):
            unique_keys([("access", False), ("access", True)])
        for change in (dict(id="one"), dict(url=fixture()["url"])):
            with self.assertRaises(ValueError):
                decide(fixture(), dict(fixture("two"), **change))

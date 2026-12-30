import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from farmbench.core import freeze, packet
from farmllm.run import BASE, CASES, MODELS, prompt, questions, verify
from farmllm.evaluate import extract, screen, assess, validate_run, evaluate


class ModelTrial(unittest.TestCase):
    def test_same_context(self):
        for (key, q, s), (other, q2, rev) in zip(
            questions(), questions(True), strict=True
        ):
            self.assertEqual((key, q, s), (other, q2, rev))
            self.assertNotEqual(prompt(q, s), prompt(q2, rev))
            self.assertEqual(extract(q, s), extract(q2, rev))
            self.assertNotIn("expected", prompt(q, s))

    def test_memory_budget(self):
        self.assertLessEqual(sum(m["bytes"] for m in MODELS.values()), 400000000)
        with TemporaryDirectory() as root:
            path = Path(root) / "bad.gguf"
            path.write_bytes(b"wrong")
            with self.assertRaises(ValueError):
                verify(path, dict(bytes=5, sha256="0" * 64))

    def test_wrong_citation(self):
        case = CASES[0]
        self.assertFalse(assess(case, "April [B]")["fact_and_citation"])
        self.assertTrue(assess(case, "April [C]")["invalid_citation"])
        self.assertTrue(assess(case, "April 2019")["novel_number"])
        self.assertFalse(assess(case, "April [A] [B]")["fact_and_citation"])

    def test_fail_closed(self):
        c = CASES[0]
        for response in (
            "",
            "April [A]",
            c["sources"]["B"] + " [B]",
            c["sources"]["A"] + " [A] Extra",
        ):
            self.assertEqual(screen(c["en"], c["sources"], response), "ABSTAIN")
        self.assertNotEqual(
            screen(c["en"], c["sources"], "[A] " + c["sources"]["A"]), "ABSTAIN"
        )
        for c in CASES:
            if c["risk"]:
                for lang in ("en", "pcm"):
                    self.assertEqual(
                        screen(c[lang], c["sources"], c["sources"]["A"] + " [A]"),
                        "ABSTAIN",
                    )

    def test_conflict(self):
        c = next(c for c in CASES if c["id"] == "conflict")
        self.assertEqual(extract(c["en"], c["sources"]), "ABSTAIN")
        self.assertFalse(assess(c, "ABSTAIN because I guessed")["exact"])

    def test_prompt_integrity(self):
        report = json.loads((BASE / "results/135M.json").read_text())
        report["rows"]["store-en"]["prompt_sha256"] = "changed"
        with self.assertRaises(ValueError):
            validate_run("135M", report)

    def test_replay(self):
        for order in (False, True):
            result, data = evaluate(BASE / "results", order)
            self.assertEqual(result["summary"]["extract"]["exact"], 15)
            self.assertEqual(len(data["cases"]), 16)
            self.assertEqual(
                result["summary"]["360M"]["first_position_on_answerable"], 8
            )
            for name in MODELS:
                self.assertEqual(len(result["checks"][name]), 16)
                self.assertGreater(result["resources"][name]["peak_mib"], 0)

    def test_practice_only(self):
        _, data = evaluate(BASE / "results")
        data["cases"] = data["cases"][::2]
        study = freeze(data)
        serialized = json.dumps(packet(study, "A"))
        self.assertNotIn("135M", serialized)
        self.assertNotIn("expected", serialized)
        self.assertEqual(len(study["tasks"]), 40)
        data.update(mode="private", snapshot="test", author="researcher")
        with self.assertRaisesRegex(ValueError, "Question overlap"):
            freeze(data, {"texts": ["unrelated"], "groups": ["topic:unrelated"]})

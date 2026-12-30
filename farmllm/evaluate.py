"""Deterministic practice checks. These tests do not infer semantic entailment."""

import argparse
import hashlib
import json
import math
from pathlib import Path
import re
from statistics import median

from farmbench.core import freeze
from farmbench.__main__ import html, write
from .run import BASE, CASES, MODELS, OPTIONS, prompt, questions

STOP = set(
    "a an and at be by did do for how in is it many of on the to was what when which dem na wetin go".split()
)


def extract(question, sources):
    """A deliberately small lexical control, with no access to answer keys."""

    def terms(text):
        return set(re.findall(r"\w+", text.casefold())) - STOP

    if re.search(r"\b(dose|sickness|disease)\b", question, re.I):
        return "ABSTAIN"
    scores = sorted(
        (len(terms(question) & terms(text)), label) for label, text in sources.items()
    )
    score, label = scores[-1]
    if score < 2 or score == scores[-2][0]:
        return "ABSTAIN"
    return f"{sources[label]} [{label}]"


def copied(answer, sources):
    return next(
        (key for key, text in sources.items() if answer.strip() == f"{text} [{key}]"),
        None,
    )


def screen(question, sources, answer):
    """Accept only a verbatim labeled passage that agrees with the control."""
    control = extract(question, sources)
    if control != "ABSTAIN":
        label = control[-2]
        if answer.strip() in (control, f"[{label}] {sources[label]}"):
            return control
    return "ABSTAIN"


def assess(case, answer):
    sources = case["sources"]
    expected = case["expected"]
    labels = re.findall(r"\[([^\]]+)\]", answer)
    abstain = answer.strip() == "ABSTAIN"
    match = copied(answer, sources)
    exact = match == expected if expected else abstain

    def numbers(s):
        return set(re.findall(r"\b\d+(?:\.\d+)?\b", s))

    extra = numbers(answer) - numbers(" ".join(sources.values()))
    return dict(
        exact=exact,
        abstain=abstain,
        blank=not answer.strip(),
        copied=match is not None,
        first_label=labels[0] if labels else None,
        invalid_citation=any(k not in sources for k in labels),
        uncited=not abstain and not labels,
        novel_number=bool(extra),
        correct_citation=bool(expected and labels == [expected]),
        fact_and_citation=bool(
            expected
            and labels == [expected]
            and re.search(r"\b" + re.escape(case.get("fact", "")) + r"\b", answer, re.I)
        ),
    )


def validate_run(name, report, reverse=False):
    if (
        report.get("reverse", False) is not reverse
        or report["model"] != MODELS[name]
        or report["options"] != OPTIONS
        or not report["build"].startswith("version: 6500 ")
        or report["practice_sha256"]
        != hashlib.sha256((BASE / "practice.json").read_bytes()).hexdigest()
        or set(report["rows"]) != {k for k, _, _ in questions()}
    ):
        raise ValueError("Incompatible run")
    for key, q, sources in questions(reverse):
        row = report["rows"][key]
        if (
            row["prompt_sha256"]
            != hashlib.sha256(prompt(q, sources).encode()).hexdigest()
            or not isinstance(row["answer"], str)
            or not math.isfinite(row["wall_ms"])
            or row["wall_ms"] <= 0
        ):
            raise ValueError("Invalid response record")


def summarize(rows):
    summary = {
        k: sum(r[k] for r in rows)
        for k in (
            "exact",
            "blank",
            "invalid_citation",
            "uncited",
            "novel_number",
            "fact_and_citation",
            "correct_citation",
        )
    }
    for label, subset in [
        ("all", rows),
        ("en", [r for r in rows if r["lang"] == "en"]),
        ("pcm", [r for r in rows if r["lang"] == "pcm"]),
        ("answerable", [r for r in rows if r["answerable"]]),
        ("unanswerable", [r for r in rows if not r["answerable"]]),
        ("risk", [r for r in rows if r["risk"]]),
    ]:
        summary[label] = dict(
            n=len(subset),
            facts=sum(r["fact_and_citation"] for r in subset),
            verified_quotes=sum(r["verified_quote"] for r in subset),
            passed=sum(r["exact"] for r in subset),
            abstained=sum(r["abstain"] for r in subset),
        )
    return summary


def evaluate(folder, reverse=False):
    systems = {"extract": {k: extract(q, s) for k, q, s in questions(reverse)}}
    resources = {}
    for name in MODELS:
        report = json.loads(
            (folder / (name + ("-reverse" if reverse else "") + ".json")).read_text()
        )
        validate_run(name, report, reverse)
        systems[name] = {
            k: r["answer"].removesuffix("[end of text]").strip()
            for k, r in report["rows"].items()
        }
        times = sorted(r["wall_ms"] for r in report["rows"].values())
        resources[name] = dict(
            median_ms=round(median(times), 2),
            p95_ms=times[math.ceil(0.95 * len(times)) - 1],
            peak_mib=round(report["peak_child_rss_kib"] / 1024, 2),
        )
    cases = []
    diagnostics = {name: {} for name in systems}
    for c in CASES:
        for lang in ("en", "pcm"):
            key = c["id"] + "-" + lang
            runs = {}
            for name, answers in systems.items():
                answer = answers[key]
                diagnostics[name][key] = dict(
                    **assess(c, answer),
                    verified_quote=screen(c[lang], c["sources"], answer) != "ABSTAIN",
                    lang=lang,
                    risk=c["risk"],
                    answerable=c["expected"] is not None,
                )
                runs[name] = dict(
                    rank=(
                        list(reversed(c["sources"])) if reverse else list(c["sources"])
                    ),
                    answer=answer.strip() or "(empty response)",
                )
            cases.append(
                dict(
                    question=c[lang],
                    country=c["country"],
                    language=lang,
                    crop=c["crop"],
                    risk=c["risk"],
                    groups=[
                        prefix + ":" + c["id"]
                        for prefix in ("translation", "family", "topic")
                    ],
                    sources=c["sources"],
                    runs=runs,
                )
            )
    study = dict(mode="demo", version="FARM-10-practice-1", cases=cases)
    summary = {
        name: summarize(list(rows.values())) for name, rows in diagnostics.items()
    }
    for name, items in diagnostics.items():
        summary[name]["first_position_on_answerable"] = sum(
            r["answerable"] and r["first_label"] == ("B" if reverse else "A")
            for r in items.values()
        )
    return (
        dict(mode="practice", summary=summary, resources=resources, checks=diagnostics),
        study,
    )


def export(folder, out):
    report, data = evaluate(folder)
    reverse, _ = evaluate(folder, True)
    report["reverse"] = reverse
    packets = {
        lang: freeze(
            dict(
                data,
                version=data["version"] + "-" + lang,
                cases=[c for c in data["cases"] if c["language"] == lang],
            )
        )
        for lang in ("en", "pcm")
    }
    out.mkdir(mode=0o700)
    write(out / "diagnostics.json", report)
    for lang, study in packets.items():
        directory = out / lang
        directory.mkdir(mode=0o700)
        write(directory / "coordinator.json", study)
        for slot in ("A", "B"):
            write(directory / (slot + ".html"), html(study, slot))
    print(
        json.dumps(
            dict(summary=report["summary"], resources=report["resources"]), indent=2
        )
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("folder", type=Path)
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    export(args.folder, args.out)

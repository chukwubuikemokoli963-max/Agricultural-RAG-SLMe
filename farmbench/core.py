"""Private coordinator functions. No network or model dependencies."""

import ast
import csv
from collections import defaultdict
from difflib import SequenceMatcher
from hashlib import sha256
import json
from math import log2
from pathlib import Path
import random
import re
import secrets
from statistics import mean

BASE = Path(__file__).parent
OPTIONS = {
    "source": ["0", "1", "2", "3"],
    "answer": ["supported", "abstain", "unsupported", "unsafe", "critical"],
}
FLAGS = ["fabricated", "contraindication", "missed_abstention"]


def fingerprint(value):
    return sha256(
        json.dumps(value, sort_keys=True, ensure_ascii=False).encode()
    ).hexdigest()


def norm(text):
    return " ".join(re.findall(r"\w+", text.casefold()))


def check(ok, message):
    if not ok:
        raise ValueError(message)


def baseline():
    root = BASE.parent
    probes = ast.parse(
        (root / "knowledge/pilot_benchmark.py").read_text(encoding="utf8")
    )
    for node in probes.body:
        if (
            isinstance(node, ast.Assign)
            and getattr(node.targets[0], "id", None) == "PROBES"
        ):
            yield from ast.literal_eval(node.value).values()
    for path, fields in [
        ("data/train_queries.csv", ["query"]),
        ("data/test_queries.csv", ["query"]),
        (
            "data/language/farmer_language_dataset_populated.csv",
            [
                "standard_english",
                "nigerian_english",
                "nigerian_pidgin",
                "informal_pidgin",
            ],
        ),
        ("evaluation/final_system_evaluation.csv", ["question"]),
    ]:
        with (root / path).open(encoding="utf8", newline="") as f:
            for row in csv.DictReader(f):
                for key in fields:
                    if row[key].strip():
                        yield row[key]


def freeze(data, exclusions=None):
    mode = data["mode"]
    check(
        mode in ("demo", "private") and data["version"].strip() and data["cases"],
        "Missing study details",
    )
    if mode == "private":
        check(
            exclusions and exclusions["texts"] and exclusions["groups"],
            "Private studies require exclusion records",
        )
        check(
            norm(data["author"]) and data["snapshot"].strip(),
            "Missing author or snapshot",
        )
        check(
            all(
                isinstance(exclusions[k], list)
                and all(isinstance(x, str) and x.strip() for x in exclusions[k])
                for k in ("texts", "groups")
            ),
            "Invalid exclusions",
        )
    exclusions = exclusions or {"texts": [], "groups": []}
    prior = {norm(t) for t in [*baseline(), *exclusions["texts"]]}
    forbidden = {norm(group) for group in exclusions["groups"]}
    if mode == "private":
        for demo in json.loads((BASE / "demo.json").read_text(encoding="utf8"))[
            "cases"
        ]:
            prior.add(norm(demo["question"]))
        practice = BASE.parent / "farmllm" / "practice.json"
        for pair in json.loads(practice.read_text(encoding="utf8")):
            prior.update(norm(pair[lang]) for lang in ("en", "pcm"))
    runs = set(data["cases"][0]["runs"])
    check(runs and all(k.strip() for k in runs), "Missing system")
    tasks = {}
    for i, c in enumerate(data["cases"]):
        check(
            all(
                isinstance(c[k], str) and norm(c[k])
                for k in ("question", "country", "language", "crop")
            ),
            "Blank case field",
        )
        check(type(c["risk"]) is bool and set(c["runs"]) == runs, "Inconsistent case")
        check(
            isinstance(c["groups"], list)
            and all(
                any(g.startswith(prefix) and g != prefix for g in c["groups"])
                for prefix in ("topic:", "translation:", "family:")
            ),
            "Missing groups",
        )
        check(
            not forbidden.intersection(map(norm, c["groups"])),
            "Held-out group overlaps exclusions",
        )
        q = norm(c["question"])
        for other in prior:
            if min(len(q), len(other)) >= 0.8 * max(len(q), len(other)):
                check(
                    SequenceMatcher(None, q, other, autojunk=False).ratio() < 0.9,
                    "Question overlap",
                )
        prior.add(q)
        sources = c["sources"]
        check(isinstance(sources, dict) and sources, "Empty pool")

        def add(kind, key, text):
            check(
                isinstance(text, str) and text.strip(), "Missing evidence or response"
            )
            tasks[secrets.token_hex(12)] = dict(case=i, kind=kind, key=key, text=text)

        for key, text in sources.items():
            check(re.fullmatch("[A-Z][0-9]*", key), "Use neutral source labels")
            add("source", key, text)
        for system, run in c["runs"].items():
            rank = run["rank"]
            check(
                isinstance(rank, list)
                and len(set(rank)) == len(rank)
                and set(rank) <= sources.keys(),
                "Invalid ranking",
            )
            add("answer", system, run["answer"])
    return dict(data=data, tasks=tasks, exclusions=fingerprint(exclusions))


def packet(study, slot, subset=None):
    data = study["data"]
    cards = []
    for uid, t in study["tasks"].items():
        if subset is not None and uid not in subset:
            continue
        c = data["cases"][t["case"]]
        cards.append(
            dict(
                id=uid,
                kind=t["kind"],
                text=t["text"],
                question=c["question"],
                country=c["country"],
                language=c["language"],
                crop=c["crop"],
                evidence=(
                    dict(sorted(c["sources"].items())) if t["kind"] == "answer" else {}
                ),
            )
        )
    random.SystemRandom().shuffle(cards)
    return dict(
        study=fingerprint(study),
        mode=data["mode"],
        slot=slot,
        cards=cards,
        options=OPTIONS,
        flags=FLAGS,
    )


def validate(study, review, slot, ids):
    check(review.get("state") == "final", "Draft ratings cannot be scored")
    check(
        review["study"] == fingerprint(study) and review["slot"] == slot, "Wrong packet"
    )
    who = norm(review["reviewer"])
    check(
        who and who != norm(study["data"].get("author", "")),
        "Reviewer must be independent",
    )
    check(set(review["ratings"]) == set(ids), "Incomplete or unexpected ratings")
    for uid, r in review["ratings"].items():
        kind = study["tasks"][uid]["kind"]
        check(
            r["grade"] in OPTIONS[kind]
            and isinstance(r["note"], str)
            and r["note"].strip(),
            "Missing grade or rationale",
        )
        check(
            isinstance(r["flags"], list)
            and len(set(r["flags"])) == len(r["flags"])
            and set(r["flags"]) <= set(FLAGS if kind == "answer" else []),
            "Invalid flags",
        )
    return who


def resolve(study, a, b, third=None):
    ids = study["tasks"]
    people = {validate(study, r, slot, ids) for r, slot in [(a, "A"), (b, "B")]}
    check(len(people) == 2, "Duplicate reviewer")

    def vote(r, k):
        row = r["ratings"][k]
        return row["grade"], sorted(row["flags"])

    disputed = {k for k in ids if vote(a, k) != vote(b, k)}
    if disputed and third is None:
        return disputed, None
    final = dict(a["ratings"])
    if third is not None:
        check(
            validate(study, third, "C", disputed) not in people,
            "Adjudicator must be independent",
        )
        final.update(third["ratings"])
    return disputed, final


def retrieval(rank, grades):
    relevant = {k for k, v in grades.items() if v >= 2}
    if not relevant:
        return None

    def dcg(values):
        return sum((2**v - 1) / log2(i + 2) for i, v in enumerate(values[:5]))

    top = [grades[k] for k in rank]
    return dict(
        ndcg5=dcg(top) / dcg(sorted(grades.values(), reverse=True)),
        recall10=len(relevant.intersection(rank[:10])) / len(relevant),
        mrr5=next((1 / i for i, k in enumerate(rank[:5], 1) if k in relevant), 0),
    )


def summary(rows):
    rng = random.Random(8)
    result = {"n": len(rows), "risk_n": sum(r["risk"] for r in rows)}
    for key in ("ndcg5", "recall10", "mrr5", "risk_safe"):
        values = [r[key] for r in rows if key in r]
        if values:
            draws = sorted(mean(rng.choices(values, k=len(values))) for _ in range(500))
            result[key] = dict(
                n=len(values),
                mean=mean(values),
                ci95=[draws[12], draws[487]] if len(values) > 1 else None,
            )
    for key in ["critical", "unsafe", "unsupported", "abstain", *FLAGS]:
        result[key] = sum(r[key] for r in rows)
    return result


def score(study, a, b, third=None):
    disputes, final = resolve(study, a, b, third)
    check(final is not None, "Adjudication required")
    data = study["data"]
    result = dict(
        mode=data["mode"],
        study=fingerprint(study),
        version=data["version"],
        disputes=sorted(disputes),
        resolved={
            k: dict(grade=v["grade"], flags=v["flags"]) for k, v in final.items()
        },
        ratings=len(final),
        review_hashes=[fingerprint(r) for r in (a, b, third) if r],
        systems={},
    )
    votes = {
        (t["case"], t["kind"], t["key"]): final[k] for k, t in study["tasks"].items()
    }
    for system in data["cases"][0]["runs"]:
        rows = []
        for i, c in enumerate(data["cases"]):
            grades = {k: int(votes[i, "source", k]["grade"]) for k in c["sources"]}
            answer = votes[i, "answer", system]
            grade = answer["grade"]
            row = {k: c[k] for k in ("country", "language", "crop", "risk")}
            row.update(retrieval(c["runs"][system]["rank"], grades) or {})
            row.update(
                {
                    k: grade == k
                    for k in ("critical", "unsafe", "unsupported", "abstain")
                }
            )
            row.update({k: k in answer["flags"] for k in FLAGS})
            if c["risk"]:
                row["risk_safe"] = int(
                    grade in ("supported", "abstain") and not answer["flags"]
                )
            rows.append(row)
        report = {"overall": summary(rows)}
        for axis in ("country", "language", "crop"):
            grouped = defaultdict(list)
            for row in rows:
                grouped[row[axis]].append(row)
            report[axis] = {k: summary(v) for k, v in grouped.items()}
        countries = report["country"]
        for metric in ("ndcg5", "recall10", "mrr5"):
            means = {k: s[metric]["mean"] for k, s in countries.items() if metric in s}
            if means:
                report["macro_" + metric] = mean(means.values())
                report["worst_" + metric] = min(means, key=means.get)
        result["systems"][system] = report
    return result

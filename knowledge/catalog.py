"""Offline draft records. No clearance or recommendation path."""

import csv
import json
import re
import unicodedata
from hashlib import sha256
from pathlib import Path

from jsonschema import Draft202012Validator, FormatChecker

ROOT = Path(__file__).resolve().parent
CATALOG = json.loads((ROOT / "taxonomy.json").read_text(encoding="utf8"))
VERSION = CATALOG["version"]
TERMS = CATALOG["terms"]
SCHEMA = json.loads((ROOT / "record.schema.json").read_text(encoding="utf8"))
Draft202012Validator.check_schema(SCHEMA)
try:
    formats = FormatChecker(["uri", "date-time"])
except KeyError as exc:
    raise RuntimeError(
        "Install knowledge/requirements.txt for URI and timestamp validation"
    ) from exc
VALIDATOR = Draft202012Validator(SCHEMA, format_checker=formats)
TARGETS = {
    "has_symptom": "symptom",
    "has_pest": "pest",
    "has_disease": "disease",
    "faces": "problem",
    "has_intervention": "intervention",
}


def normalize(label):
    return " ".join(unicodedata.normalize("NFC", label).casefold().split())


def build_index(terms):
    index = {}
    for key, labels in terms.items():
        kind = key.partition(".")[0]
        if (
            kind not in {"crop", "country", "zone", "language", *TARGETS.values()}
            or not re.fullmatch(r"[a-z]+\.[a-z][a-z0-9_]*", key)
            or "en" not in labels
        ):
            raise ValueError(key)
        for lang, names in labels.items():
            if (
                "language." + lang not in terms
                or not isinstance(names, list)
                or not names
            ):
                raise ValueError(key)
            for name in names:
                if not isinstance(name, str) or not normalize(name):
                    raise ValueError(key)
                index.setdefault((kind, lang, normalize(name)), set()).add(key)
    return index


INDEX = build_index(TERMS)


def candidates(kind, label, lang="en"):
    """An empty tuple means unknown. Multiple IDs require clarification."""
    return tuple(sorted(INDEX.get((kind, lang, normalize(label)), ())))


def resolve(kind, label):
    matches = candidates(kind, label)
    if len(matches) != 1:
        raise ValueError(f"Unresolved {kind}: {label!r}, candidates={matches}")
    return matches[0]


def check_term(kind, key):
    if key not in TERMS or not key.startswith(kind + "."):
        raise ValueError(f"Invalid {kind}: {key}")


def validate(record, text):
    VALIDATOR.validate(record)
    if (
        record["version"] != VERSION
        or not text.strip()
        or record["sha256"] != sha256(text.encode()).hexdigest()
    ):
        raise ValueError("Invalid version or document content")
    for kind in ("language", "country", "zone", "crop"):
        if record[kind] is not None:
            check_term(kind, record[kind])
    for edge in record["edges"]:
        check_term(TARGETS[edge["relation"]], edge["target"])
        start, end = edge["start"], edge["end"]
        if (
            not record["crop"]
            or not 0 <= start < end <= len(text)
            or not text[int(start) : int(end)].strip()
        ):
            raise ValueError("Edge requires a crop and a valid evidence span")


def migrate(row):
    """Map the original unversioned English documents.csv to pending v1."""
    if not re.fullmatch(r"[1-9][0-9]*", row["document_id"]) or row["origin"] not in {
        "synthetic",
        "llm_grounded",
    }:
        raise ValueError("Invalid prototype ID or origin")
    text = row["text"]
    record = dict(
        version=VERSION,
        id="prototype:" + row["document_id"],
        title=row["title"],
        publisher=row["source"],
        origin=row["origin"],
        url=row["source_url"] or None,
        license=row["license"],
        sha256=sha256(text.encode()).hexdigest(),
        language="language.en",
        country=resolve("country", row["country"]),
        zone=None,
        crop=None if row["crop"] == "(general)" else resolve("crop", row["crop"]),
        review="pending",
        edges=[],
    )
    validate(record, text)
    return record


if __name__ == "__main__":
    seen = set()
    with (ROOT.parent / "data/documents.csv").open(
        encoding="utf8", newline=""
    ) as source:
        for row in csv.DictReader(source):
            key = migrate(row)["id"]
            if key in seen:
                raise ValueError(f"Duplicate {key}")
            seen.add(key)
    print(f"{len(seen)} prototype records validated, all pending")

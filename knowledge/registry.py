"""Offline, exact-item collection decisions for reviewed registry snapshots."""

import csv
from hashlib import sha256
import json
import re
from datetime import date, datetime, timezone
from urllib.parse import urlsplit

from .catalog import ROOT, VERSION, check_term, migrate

USES = {"store", "index", "quote", "redistribute", "translate", "train"}
LICENSES = {"CC0-1.0", "CC-BY-3.0", "CC-BY-4.0"}
STATES = {"pending", "approved", "conflict", "withdrawn", "denied"}


def seed():
    """Import claims only. Never merge this output over reviewer decisions."""
    items = []
    with (ROOT.parent / "data/documents.csv").open(
        encoding="utf8", newline=""
    ) as source:
        for row in csv.DictReader(source):
            if not row["source_url"]:
                continue
            record = migrate(row)
            items.append(
                {
                    k: record[k]
                    for k in (
                        "id",
                        "publisher",
                        "url",
                        "license",
                        "country",
                        "crop",
                        "language",
                    )
                }
                | {"state": "pending"}
            )
    return {"schema": 1, "taxonomy": VERSION, "items": items}


def unique_keys(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"Repeated field: {key}")
        result[key] = value
    return result


def load(path=ROOT / "sources.json"):
    return json.loads(path.read_text(encoding="utf8"), object_pairs_hook=unique_keys)


def fields(obj, names):
    if not isinstance(obj, dict) or set(obj) != set(names.split()):
        raise ValueError(f"Expected fields: {names}")


def required_text(obj, names):
    for key in names.split():
        if not isinstance(obj[key], str) or not obj[key].strip():
            raise ValueError(f"Missing text: {key}")


def host(url):
    # Deliberately narrow canonical form. Reject redirects and aliases upstream.
    if not re.fullmatch(r"https://[a-z0-9.-]+/[A-Za-z0-9._~/-]*", url):
        raise ValueError("Expected a canonical HTTPS URL")
    parsed = urlsplit(url)
    labels = parsed.hostname.split(".")
    if (
        len(labels) < 2
        or not labels[-1].isalpha()
        or any(
            not re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?", label)
            for label in labels
        )
        or {"..", "."}.intersection(parsed.path.split("/"))
        or "//" in parsed.path
    ):
        raise ValueError("Invalid host or path")
    return parsed.hostname


def subject_digest(item):
    """Bind the review to the reviewed metadata, independent of withdrawal state."""
    subject = {k: v for k, v in item.items() if k not in ("review", "state")}
    return sha256(
        json.dumps(subject, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()


def review_blocks(item, today, requested):
    review = item["review"]
    fields(
        review,
        "subject_sha256 reviewer jurisdiction terms_url license_url proof_sha256 reviewed expires attribution publisher_verified access robots third_party opt_out interval_seconds rights",
    )
    required_text(
        review,
        "subject_sha256 reviewer jurisdiction terms_url license_url proof_sha256 reviewed expires attribution",
    )
    for key in ("terms_url", "license_url"):
        host(review[key])
    if not re.fullmatch("[0-9a-f]{64}", review["proof_sha256"]):
        raise ValueError("Expected SHA-256 for the archived review evidence")
    start, end = (date.fromisoformat(review[key]) for key in ("reviewed", "expires"))
    if start >= end:
        raise ValueError("Invalid review period")
    if type(review["interval_seconds"]) is not int or review["interval_seconds"] < 1:
        raise ValueError("Invalid minimum request interval")
    rights = review["rights"]
    fields(rights, " ".join(sorted(USES)))
    if any(v not in ("allow", "deny", "unknown", "conflict") for v in rights.values()):
        raise ValueError("Invalid rights decision")
    blocks = []
    if review["subject_sha256"] != subject_digest(item):
        blocks.append("metadata changed")
    if not start <= today < end:
        blocks.append("outside review period")
    if item["license"] not in LICENSES:
        blocks.append("license needs separate review")
    for key, expected in (
        ("publisher_verified", True),
        ("access", True),
        ("robots", True),
        ("third_party", True),
        ("opt_out", False),
    ):
        if type(review[key]) is not bool:
            raise ValueError(key)
        if review[key] != expected:
            blocks.append(key)
    if "conflict" in rights.values():
        blocks.append("conflicting rights")
    blocks.extend(scope for scope in sorted(requested) if rights[scope] != "allow")
    return blocks


def plan(registry, scopes=("index",), *, today=None):
    """Validate the entire snapshot before returning any jobs."""
    fields(registry, "schema taxonomy items")
    if (
        type(registry["schema"]) is not int
        or registry["schema"] != 1
        or registry["taxonomy"] != VERSION
        or not isinstance(registry["items"], list)
    ):
        raise ValueError("Unsupported snapshot")
    if (
        not isinstance(scopes, (list, tuple, set, frozenset))
        or not scopes
        or not set(scopes) <= USES
    ):
        raise ValueError("Specify supported uses")
    requested = set(scopes) | {"store"}
    today = today or datetime.now(timezone.utc).date()
    jobs, blocked, intervals = [], {}, {}
    ids, urls = set(), set()
    for item in registry["items"]:
        core = "id publisher url license country crop language state"
        reviewed = isinstance(item, dict) and "review" in item
        fields(item, core + (" review" if reviewed else ""))
        required_text(item, "id publisher url license country language state")
        key, url, state = item["id"], item["url"], item["state"]
        domain = host(url)
        if key in ids or url in urls or state not in STATES:
            raise ValueError(f"Duplicate ID/URL or invalid state: {key}")
        ids.add(key)
        urls.add(url)
        for kind in ("country", "language", "crop"):
            if item[kind] is not None:
                check_term(kind, item[kind])
        reasons = (
            review_blocks(item, today, requested) if reviewed else ["missing review"]
        )
        if state != "approved":
            reasons.append(state)
        if reasons:
            blocked[key] = reasons
            continue
        review = item["review"]
        intervals[domain] = max(intervals.get(domain, 0), review["interval_seconds"])
        jobs.append(
            dict(
                id=key,
                url=url,
                host=domain,
                scopes=sorted(requested),
                expires=review["expires"],
                proof_sha256=review["proof_sha256"],
                attribution=review["attribution"],
                license=item["license"],
            )
        )
    for job in jobs:
        job["interval_seconds"] = intervals[job["host"]]
    return jobs, blocked


if __name__ == "__main__":
    jobs, blocked = plan(load())
    print(f"{len(jobs)} eligible, {len(blocked)} blocked for storage and indexing")

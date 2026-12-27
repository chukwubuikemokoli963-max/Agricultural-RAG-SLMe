"""Reconcile a metadata pilot offline. No path from discovery to approval."""

import csv
from datetime import date
import re
from urllib.parse import urlsplit

from .catalog import ROOT, VERSION
from .registry import load, plan, required_text

PILOT = ROOT / "pilot" / "observations.json"
LICENSE_PATHS = {
    "/licenses/by/4.0/": "CC-BY-4.0",
    "/licenses/by/3.0/": "CC-BY-3.0",
    "/licenses/by-sa/4.0/": "CC-BY-SA-4.0",
    "/publicdomain/zero/1.0/": "CC0-1.0",
}


def cc_label(url):
    parts = urlsplit(url)
    if parts.netloc != "creativecommons.org" or parts.scheme not in ("https", "http"):
        return None
    return LICENSE_PATHS.get(parts.path)


def check_evidence(value):
    required_text(value, "url sha256")
    if not value["url"].startswith("https://") or not re.fullmatch(
        "[0-9a-f]{64}", value["sha256"]
    ):
        raise ValueError("Invalid evidence pointer")


def reconcile(observations):
    date.fromisoformat(observations["observed_utc"])
    for field in ("resolver_robots", "repository_robots"):
        check_evidence(observations[field])
    seeds = {item["id"]: item for item in load()["items"]}
    with (ROOT.parent / "data/documents.csv").open(
        encoding="utf8", newline=""
    ) as stream:
        titles = {
            "prototype:" + row["document_id"]: row["title"]
            for row in csv.DictReader(stream)
        }
    items = []
    report = {}
    dois = set()
    for record in observations["records"]:
        key = record["seed_id"]
        seed = seeds[key]
        if seed["url"] != record["handle"]:
            raise ValueError("Handle mismatch")
        required_text(record, "title publisher publication_date repository_license")
        check_evidence(record["repository"])
        url = record["repository"]["url"]
        if not url.startswith("https://cgspace.cgiar.org/items/"):
            raise ValueError("Unexpected repository")
        labels = {seed["license"], record["repository_license"]}
        doi = record["doi"]
        if doi:
            if doi.casefold() in dois:
                raise ValueError("Repeated DOI")
            dois.add(doi.casefold())
            for field in ("crossref", "terms", "article", "robots"):
                check_evidence(record[field])
            if record["crossref"]["url"] != "https://api.crossref.org/works/" + doi:
                raise ValueError("DOI mismatch")
            if (
                urlsplit(record["article"]["url"]).netloc
                != urlsplit(record["robots"]["url"]).netloc
            ):
                raise ValueError("Robots host mismatch")
            labels.update(
                (record["notice"], cc_label(record["crossref"]["vor_license"]))
            )
        if record["embedded_rights"]:
            labels.add(cc_label(record["embedded_rights"]))
        conflict = len(labels) != 1
        finding = (
            "conflict" if conflict else ("corroborated" if doi else "repository only")
        )
        report[key] = dict(
            license_check=finding, title_changed=titles[key] != record["title"]
        )
        # Preserve legacy geographic tags only as unverified review hints.
        items.append(
            dict(
                seed,
                id="discovery:" + key.split(":")[1],
                publisher=record["publisher"],
                url=url,
                license=record["repository_license"],
                state="conflict" if conflict else "pending",
            )
        )
    snapshot = dict(schema=1, taxonomy=VERSION, items=items)
    jobs, _ = plan(snapshot)
    if jobs:
        raise ValueError("Discovery must never authorize collection")
    return snapshot, report


if __name__ == "__main__":
    snapshot, report = reconcile(load(PILOT))
    for key, row in report.items():
        print(
            key,
            row["license_check"],
            "title differs" if row["title_changed"] else "same title",
        )
    print(len(snapshot["items"]), "metadata candidates, 0 authorized")

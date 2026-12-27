"""Validate the frozen FARM-06 bibliographic sample and emit a review queue."""

import csv
from datetime import date
import re
import sys
from urllib.parse import parse_qs, urlsplit

from .registry import ROOT, VERSION, load, plan, required_text

BASE = ROOT / "pilot100"
COUNTRIES = {
    "ng": "Nigeria|Nigerian",
    "gh": "Ghana",
    "ke": "Kenya",
    "tz": "Tanzania",
    "et": "Ethiopia",
    "mw": "Malawi",
    "ug": "Uganda",
}
CROPS = "cassava maize cowpea sorghum groundnut yam rice millet soybean tomato cocoa".split()


def normalized(title):
    return re.sub("[^a-z0-9]", "", title.casefold())


def by4(url):
    return bool(re.fullmatch(r"https?://creativecommons\.org/licenses/by/4\.0/?", url))


def labels(title, terms):
    return [
        key
        for key, pattern in terms.items()
        if re.search(r"\b(?:" + pattern + r")\b", title, re.I)
    ]


def reconcile(epmc, crossref, evidence):
    observed = date.fromisoformat(evidence["date"])
    requests = evidence["requests"]
    notices = evidence["notices"]
    if epmc.keys() != crossref.keys() or not notices.keys() <= epmc.keys():
        raise ValueError("Mismatched DOI sets")
    for source in [*requests.values(), *notices.values()]:
        if not re.fullmatch("[0-9a-f]{64}", source["sha256"]):
            raise ValueError("Invalid response digest")
    rows = []
    seen = set()
    for doi, record in sorted(epmc.items()):
        deposit = crossref[doi]
        required_text(record, "title author pmid pmcid")
        required_text(deposit, "publisher title")
        title = record["title"]
        identity = normalized(title)
        if (
            not re.fullmatch(r"10\.[0-9]{4,9}/[a-z0-9._/-]+", doi)
            or not re.fullmatch("PMC[0-9]+", record["pmcid"])
            or not record["pmid"].isdigit()
            or identity != normalized(deposit["title"])
        ):
            raise ValueError(f"Publication identity mismatch: {doi}")
        for field, value in [
            ("title", identity),
            ("pmid", record["pmid"]),
            ("pmcid", record["pmcid"]),
        ]:
            if (field, value) in seen:
                raise ValueError(f"Duplicate {field}")
            seen.add((field, value))
        batch = urlsplit(requests[deposit["query"]]["url"])
        if batch.hostname != "api.crossref.org" or "doi:" + doi not in parse_qs(
            batch.query
        )["filter"][0].split(","):
            raise ValueError("Missing DOI in batch")
        if (
            record["license"] != "cc by"
            or not by4(deposit["vor"])
            or date.fromisoformat(deposit["start"]) > observed
        ):
            raise ValueError(f"License discrepancy: {doi}")
        notice = notices.get(doi)
        if notice and (
            not by4(notice["notice"])
            or doi not in notice["url"]
            or not re.fullmatch("[0-9a-f]{64}", notice["robots_sha256"])
        ):
            raise ValueError("Check publisher notice")
        countries = labels(title, COUNTRIES)
        crops = labels(title, {crop: crop for crop in CROPS})
        query = record["query"]
        if (
            not countries
            or not crops
            or record["language"] != "eng"
            or query not in ("ng", "region")
            or query not in requests
            or (query == "ng" and "ng" not in countries)
            or (query == "region" and not set(countries) - {"ng"})
        ):
            raise ValueError(f"Invalid title hints: {doi}")
        rows.append(
            dict(
                doi=doi,
                title=title,
                first_author=record["author"],
                year=record["year"],
                publisher=deposit["publisher"],
                countries=" ".join(countries),
                crops=" ".join(crops),
                affiliation_hints=" ".join(record["affiliations"]),
                europepmc="https://europepmc.org/article/MED/" + record["pmid"],
                crossref="https://api.crossref.org/works/" + doi,
                publication="https://doi.org/" + doi,
                license_claim="CC-BY-4.0",
                publisher_check=notice["url"] if notice else "pending",
                collection="blocked",
            )
        )
    return sorted(
        rows,
        key=lambda row: (
            row["publisher_check"] == "pending",
            "ng" not in row["countries"].split(),
            row["doi"],
        ),
    )


def registry(rows):
    items = []
    for row in rows:
        crops = row["crops"].split()
        items.append(
            dict(
                id="lead:" + row["doi"],
                publisher=row["publisher"],
                url=row["europepmc"],
                license=row["license_claim"],
                state="pending",
                language="language.en",
                country="country." + row["countries"].split()[0],
                crop="crop." + crops[0] if len(crops) == 1 else None,
            )
        )
    snapshot = dict(schema=1, taxonomy=VERSION, items=items)
    if plan(snapshot)[0]:
        raise ValueError("Unexpected collection permission")
    return snapshot


def write_queue(stream):
    rows = reconcile(
        *(
            load(BASE / name)
            for name in ("europepmc.json", "crossref.json", "evidence.json")
        )
    )
    registry(rows)
    writer = csv.DictWriter(stream, fieldnames=list(rows[0]), lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)


if __name__ == "__main__":
    write_queue(sys.stdout)

"""Restricted PMC Open Data adapter. Imports and audit generation are offline."""

import argparse
from email.utils import parsedate_to_datetime
from hashlib import sha256
import ipaddress
import json
from pathlib import Path
import re
import socket
import time
from urllib.error import HTTPError
from urllib.request import HTTPRedirectHandler, Request, build_opener

from .collector import Reply, collect, MAX_BYTES
from .registry import USES, load, plan, unique_keys, subject_digest
from .shortlist import BASE, normalized, reconcile, registry

HOST = "pmc-oa-opendata.s3.amazonaws.com"
ROOT = "https://" + HOST + "/"
AUDIT = BASE / "pmc.json"
TERMS = "https://pmc.ncbi.nlm.nih.gov/tools/cloud/"
BY = "https://creativecommons.org/licenses/by/4.0/"


def key(pmcid):
    if not re.fullmatch("PMC[0-9]+", pmcid):
        raise ValueError("Unexpected PMCID")
    return f"{pmcid}.1/{pmcid}.1"


def observation(doi, source, raw):
    data = json.loads(raw, object_pairs_hook=unique_keys)
    stem = key(source["pmcid"])
    location = re.fullmatch(
        r"s3://pmc-oa-opendata/" + re.escape(stem) + r"\.txt\?md5=([a-f0-9]{32})",
        data.get("text_url") or "",
    )
    checks = {
        "identity": data.get("pmcid") == source["pmcid"]
        and str(data.get("pmid")) == source["pmid"]
        and (data.get("doi") or "").casefold() == doi
        and data.get("version") == 1,
        "title": normalized(data["title"]) == normalized(source["title"]),
        "open": data.get("is_pmc_openaccess") is True,
        "license": data.get("license_code") == "CC BY",
        "status": data.get("is_retracted") is False,
        "edition": data.get("is_manuscript") is False
        and data.get("is_historical_ocr") is False,
        "text": bool(location),
    }
    return dict(
        sha256=sha256(raw).hexdigest(),
        metadata=ROOT + stem + ".json",
        license=data.get("license_code"),
        etag=location[1] if location else None,
        holds=[name for name, ok in checks.items() if not ok],
    )


def audit_metadata(directory):
    """Rebuild the audit records from saved version-1 JSON objects."""
    return {
        doi: observation(
            doi, source, (directory / (source["pmcid"] + ".1.json")).read_bytes()
        )
        for doi, source in load(BASE / "europepmc.json").items()
    }


def drafts():
    sources = load(BASE / "europepmc.json")
    rows = reconcile(
        sources, load(BASE / "crossref.json"), load(BASE / "evidence.json")
    )
    snapshot = registry(rows)
    audit = load(AUDIT)["records"]
    if sources.keys() != audit.keys():
        raise ValueError("Incomplete PMC audit")
    for item, row in zip(snapshot["items"], rows, strict=True):
        doi = row["doi"]
        item.update(
            id="pmc:" + doi,
            url=ROOT + key(sources[doi]["pmcid"]) + ".txt",
            state="conflict" if audit[doi]["holds"] else "pending",
        )
    return snapshot


def worksheet():
    """Prepare explicitly incomplete, non-collectable review records."""
    snapshot = drafts()
    for item in snapshot["items"]:
        if item["state"] != "pending":
            continue
        item["review"] = dict(
            subject_sha256=subject_digest(item),
            reviewer="",
            jurisdiction="",
            terms_url=TERMS,
            license_url=BY,
            proof_sha256="",
            reviewed="",
            expires="",
            attribution="",
            publisher_verified=False,
            access=False,
            robots=False,
            third_party=False,
            opt_out=True,
            interval_seconds=5,
            rights={k: "unknown" for k in sorted(USES)},
        )
    return snapshot


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def retry_delay(value):
    if not value:
        return 0
    if value.isdecimal():
        return int(value)
    return max(0, int(parsedate_to_datetime(value).timestamp() - time.time()) + 1)


def _get(url, headers=None):
    if url != ROOT + "robots.txt" and not re.fullmatch(
        re.escape(ROOT) + r"(PMC[0-9]+\.1)/\1\.(json|txt)", url
    ):
        raise ValueError("Outside PMC v1 objects")
    addresses = socket.getaddrinfo(HOST, 443, type=socket.SOCK_STREAM)
    if not addresses or any(
        not ipaddress.ip_address(a[4][0]).is_global for a in addresses
    ):
        raise ValueError("Nonpublic destination")
    request = Request(
        url,
        headers={
            "User-Agent": "FarmDocResearch/0.1",
            "Accept-Encoding": "identity",
            **(headers or {}),
        },
    )
    try:
        response = build_opener(NoRedirect()).open(request, timeout=12)
    except HTTPError as exc:
        with exc:
            return Reply(
                exc.code, retry_after=retry_delay(exc.headers.get("Retry-After"))
            )
    with response:
        limit = MAX_BYTES if url.endswith(".txt") else 262144
        length = response.headers.get("Content-Length")
        if (
            response.url != url
            or response.status != 200
            or response.headers.get("Content-Encoding", "identity") != "identity"
            or not length
            or not length.isdecimal()
            or not 0 < int(length) <= limit
        ):
            raise ValueError("Unexpected response")
        body = response.read(limit + 1)
        if len(body) != int(length):
            raise ValueError("Length mismatch")
        return Reply(
            200,
            body,
            response.headers.get("ETag", ""),
            response.headers.get("Last-Modified", ""),
        )


def _text(job, etag, headers, transport=_get):
    conditional = {
        k: v for k, v in headers.items() if k in {"If-None-Match", "If-Modified-Since"}
    }
    tag = '"' + etag + '"'
    reply = transport(job["url"], {**conditional, "If-Match": tag})
    if reply.status == 200:
        if (
            reply.etag != tag
            or b"\x00" in reply.body
            or not reply.body.decode("utf8").strip()
        ):
            raise ValueError("Unexpected text object")
    return reply


def run(database, batch, registry_path, archive):
    expected = {item["id"]: item for item in drafts()["items"]}
    audit = load(AUDIT)["records"]
    sources = load(BASE / "europepmc.json")
    ready = {}
    last_request = None

    def paced(url, headers=None):
        nonlocal last_request
        if last_request is not None:
            time.sleep(max(0, interval - (time.monotonic() - last_request)))
        last_request = time.monotonic()
        reply = _get(url, headers)
        if reply.status in (429, 503) and (
            url.endswith(".json") or url.endswith("robots.txt")
        ):
            raise RuntimeError(
                f"PMC unavailable. Retry after at least {reply.retry_after} seconds"
            )
        return reply

    def snapshot():
        return load(registry_path)

    initial = snapshot()
    jobs, _ = plan(initial)
    if len(jobs) > 3:
        raise ValueError("Pilot limited to three approved jobs per run")
    interval = max([2] + [job["interval_seconds"] for job in jobs])

    def frozen():
        if snapshot() != initial:
            raise ValueError("Registry changed during collection")
        return initial

    def preflight(job):
        ready.clear()
        item = next(i for i in frozen()["items"] if i["id"] == job["id"])
        draft = expected.get(job["id"])
        if (
            not draft
            or draft["state"] != "pending"
            or any(item[k] != v for k, v in draft.items() if k != "state")
        ):
            return False
        review = item["review"]
        if (
            review["terms_url"] != TERMS
            or review["license_url"] != BY
            or job["interval_seconds"] < 2
        ):
            return False
        proof = archive / job["proof_sha256"]
        if (
            not proof.is_file()
            or sha256(proof.read_bytes()).hexdigest() != job["proof_sha256"]
        ):
            return False
        doi = job["id"][4:]
        observed = audit[doi]
        # The reviewed bucket had no robots file. Stop if this changes.
        if paced(ROOT + "robots.txt").status != 404:
            return False
        reply = paced(observed["metadata"])
        if (
            reply.status != 200
            or observation(doi, sources[doi], reply.body) != observed
        ):
            return False
        # Wait before the collector performs its final eligibility check.
        time.sleep(interval)
        ready[job["url"]] = (job, observed["etag"])
        return True

    def fetch(url, headers):
        job, etag = ready.pop(url)
        result = _text(job, etag, headers, paced)
        if result.status == 200:
            from .processing import pmc_body

            pmc_body(result.body, job["id"][4:])
        return result

    return collect(database, batch, frozen, preflight, fetch)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--worksheet", action="store_true")
    mode.add_argument(
        "--live", nargs=4, metavar=("DB", "BATCH", "REGISTRY", "PROOF_DIR")
    )
    args = parser.parse_args()
    if args.live:
        db, batch, source, archive = args.live
        print(run(db, batch, Path(source), Path(archive)))
    else:
        print(json.dumps(worksheet() if args.worksheet else drafts(), indent=2))

"""Build internal, reviewed index snapshots from offline FARM-03 fixtures."""

from contextlib import closing
from datetime import datetime, timezone
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import re
import sqlite3
import unicodedata

from pypdf import PdfReader
from pypdf.errors import PyPdfError

from .catalog import TERMS, VERSION
from .collector import MAX_BYTES, digest
from .registry import plan, required_text, fields

EXTRACTOR = "1.0.0"


def pmc_body(body, doi):
    """Isolate article prose in the supported PMC cloud plain-text layout."""
    text = body.decode("utf8")
    header, mark, content = text.partition("\x9f" + "=" * 30 + "\x9f")
    if (
        not mark
        or "DOI: " + doi not in header.splitlines()
        or not any(
            line.startswith("License:") and "Creative Commons Attribution" in line
            for line in header.splitlines()
        )
        or re.search(
            r"(?i)non[ -]?commercial|no[ -]?derivatives|CC[ -]BY[ -](?:NC|ND|SA)",
            header,
        )
    ):
        raise ValueError("Unexpected PMC identity, format or license")
    content = re.split(
        r"(?im)^(?:references\s*$|DOI: |JOURNAL INFORMATION$)", content, maxsplit=1
    )[0]
    return re.sub(r"\S+@\S+", "[contact removed]", content).encode()


def extract(body):
    if not 0 < len(body) <= MAX_BYTES:
        raise ValueError("invalid size")
    if body.startswith(b"%PDF-"):
        pdf = PdfReader(BytesIO(body), strict=True)
        if pdf.is_encrypted or not 0 < len(pdf.pages) <= 250:
            raise ValueError("unsupported PDF")
        raw = [page.extract_text() for page in pdf.pages]
    else:
        raw = body.decode("utf-8-sig").split("\f")
    pages = []
    for page in raw:
        text = unicodedata.normalize("NFC", " ".join(page.split()))
        if not text:
            raise ValueError("needs OCR or blank-page review")
        if any(unicodedata.category(c) == "Cc" for c in text) or re.search(
            r"<[a-zA-Z!/][^>]*>", text
        ):
            raise ValueError("unsupported markup or binary")
        pages.append(text)
    return pages


def classify(pages, language):
    text = " ".join(pages).casefold()
    lang = language.split(".")[1]
    return sorted(
        key
        for key, labels in TERMS.items()
        if key.split(".")[0]
        in {"problem", "symptom", "disease", "pest", "intervention"}
        and any(
            re.search(r"(?<!\w)" + re.escape(label.casefold()) + r"(?!\w)", text)
            for label in labels.get(lang, [])
        )
    )


def inspect(path, registry, *, today=None):
    jobs, holds = plan(registry, today=today)
    items = {item["id"]: item for item in registry["items"]}
    candidates = {}
    with closing(
        sqlite3.connect(Path(path).resolve().as_uri() + "?mode=ro", uri=True)
    ) as db:
        db.execute("BEGIN")
        for job in jobs:
            key = job["id"]
            row = db.execute(
                """SELECT subject,url,proof,hash,at,snapshot,outcome FROM events
                WHERE item=? ORDER BY rowid DESC LIMIT 1""",
                (key,),
            ).fetchone()
            if (
                not row
                or row[:3] != (digest(job), job["url"], job["proof_sha256"])
                or row[-1] not in ("stored", "duplicate", "unchanged")
            ):
                holds[key] = ["no current successful collection"]
                continue
            _, _, _, raw, at, revision, _ = row
            payload = db.execute(
                "SELECT body FROM payloads WHERE hash=?", (raw,)
            ).fetchone()
            if not payload or sha256(payload[0]).hexdigest() != raw:
                raise ValueError(f"Invalid payload for {key}")
            try:
                body = payload[0]
                if key.startswith("pmc:"):
                    body = pmc_body(body, key[4:])
                pages = extract(body)
            except (ValueError, PyPdfError) as error:
                holds[key] = [str(error)]
                continue
            item = items[key]
            candidates[key] = dict(
                id=key,
                raw=raw,
                pages=pages,
                extractor="pmc-1.0.0" if key.startswith("pmc:") else EXTRACTOR,
                taxonomy=VERSION,
                registry=revision,
                checked_at=datetime.fromtimestamp(at, timezone.utc).isoformat(),
                source={
                    k: item[k]
                    for k in (
                        "publisher",
                        "url",
                        "language",
                        "country",
                        "crop",
                        "license",
                    )
                },
                proof=job["proof_sha256"],
                attribution=job["attribution"],
                topics=classify(pages, item["language"]),
            )
    return candidates, holds


def fingerprint(doc):
    # A 304 refresh does not change the reviewed content.
    return digest({k: v for k, v in doc.items() if k not in ("checked_at", "registry")})


def similarities(docs):
    """Flag exact normalized text and near matches for family adjudication."""
    seen = {}
    for key in sorted(docs):
        text = " ".join(docs[key]["pages"]).casefold()
        words = text.split()
        shingles = set(zip(words, words[1:], words[2:]))
        for other, (prior, grams) in seen.items():
            if prior == text or (
                shingles and len(shingles & grams) / len(shingles | grams) >= 0.85
            ):
                yield other, key
        seen[key] = (text, shingles)


def citations(doc):
    for number, page in enumerate(doc["pages"], 1):
        for start in range(0, len(page), 800):
            end = min(start + 800, len(page))
            yield dict(
                id=doc["id"],
                raw=doc["raw"],
                page=number,
                start=start,
                end=end,
                text=page[start:end],
            )


def resolve(docs, citation):
    doc = docs[citation["id"]]
    number, start, end = (citation[k] for k in ("page", "start", "end"))
    if not 1 <= number <= len(doc["pages"]) or doc["raw"] != citation["raw"]:
        raise ValueError("Invalid document revision or page")
    page = doc["pages"][number - 1]
    if not 0 <= start < end <= len(page) or page[start:end] != citation["text"]:
        raise ValueError("Invalid span")
    return page[start:end]


def build(path, registry, reviews, *, today=None):
    docs, holds = inspect(path, registry, today=today)
    families = {}
    blocked = set()
    for key, review in reviews.items():
        fields(review, "family reviewer fingerprint decision")
        required_text(review, "family reviewer fingerprint decision")
        if review["decision"] not in ("primary", "variant", "withdrawn"):
            raise ValueError("Invalid family decision")
        family = review["family"]
        families.setdefault(family, []).append(key)
        if (
            review["decision"] == "withdrawn"
            or key not in docs
            or review["fingerprint"] != fingerprint(docs[key])
        ):
            blocked.add(family)
    for key in docs.keys() - reviews.keys():
        holds[key] = ["pending review"]
    for pair in similarities(docs):
        groups = {reviews[key]["family"] for key in pair if key in reviews}
        if len(groups) != 1 or any(key not in reviews for key in pair):
            blocked.update(groups)
    selected = {}
    for family, keys in sorted(families.items()):
        primary = [k for k in keys if reviews[k]["decision"] == "primary"]
        if family in blocked or len(primary) != 1:
            for key in keys:
                holds.setdefault(key, ["family review required"])
            continue
        key = primary[0]
        selected[key] = {
            **docs[key],
            "family": family,
            "reviewer": reviews[key]["reviewer"],
        }
        for variant in set(keys) - {key}:
            holds[variant] = ["family variant"]
    spans = [span for doc in selected.values() for span in citations(doc)]
    for span in spans:
        resolve(selected, span)
    manifest = dict(
        schema=1,
        registry=digest(registry),
        reviews=digest(reviews),
        documents=selected,
        citations=spans,
        holds=holds,
    )
    return (
        json.dumps(manifest, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
        + "\n"
    ).encode()


def main():
    import argparse
    from .registry import load

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("database", type=Path)
    parser.add_argument("registry", type=Path)
    parser.add_argument("reviews", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    snapshot = build(args.database, load(args.registry), load(args.reviews))
    with args.output.open("xb") as target:
        target.write(snapshot)
    print(sha256(snapshot).hexdigest(), args.output)


if __name__ == "__main__":
    main()

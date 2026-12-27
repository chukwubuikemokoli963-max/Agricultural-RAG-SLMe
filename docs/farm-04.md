# FARM-04 | Reviewed internal index snapshots

Use only trusted offline fixtures with the [collector](farm-03.md). This module reads SQLite in read-only mode. It writes a new internal snapshot on request. No public distribution, model training or agronomic endorsement follows from this step.

## Reproduce locally

Use Python 3.12 in a virtual environment from the repository root.

```sh
python -m pip install -r knowledge/requirements.txt
python -m unittest tests.test_processing -v
python -m unittest discover
python -m knowledge.registry
```

The tests generate temporary SQLite files, a text PDF and an image-only page. They verify byte-identical rebuilds, every span, invalid payloads, near matches, translation families, revisions, expiry and withdrawal. The shipped registry has no eligible documents. No production corpus is included.

## Review workflow

1. Finish collection and retain its immutable registry snapshots, proof archive and SQLite event history. Work in private storage outside Git. Pass the current FARM-02 registry to inspect. It checks storage and indexing rights, the latest event per ID, job identity, proof digest and raw bytes. A failed latest attempt holds the item even if a previous fetch succeeded.
2. Review the page text, metadata, topics, local applicability, accuracy, safety and attribution against the source. Inspect all matches returned by similarities. Group translations, mirrors and related editions manually under a stable family ID. Keep all known members in the ledger, including withdrawals. Reviewers must independently verify permissions and their own authority.
3. Store a JSON object keyed by source ID. Each entry contains exactly family, reviewer, fingerprint and decision. Use the value from fingerprint(doc) on the reviewed candidate. Choose one primary per family and mark other members variant. Use withdrawn for a takedown. Never automatically approve candidates. An empty object holds every document.

```python
from pathlib import Path
from knowledge.processing import inspect, fingerprint, similarities
from knowledge.registry import load

docs, holds = inspect("state.sqlite", load(Path("current.json")))
for key, doc in docs.items():
    print(key, fingerprint(doc), doc["topics"])
print(list(similarities(docs)), holds)
```

4. Export into a fresh private path, then archive the printed SHA-256 with the exact inputs, code revision and environment.

```sh
python -m knowledge.processing state.sqlite current.json reviews.json snapshot.json
```

The CLI uses the current UTC date. Rebuilds are deterministic for the same database, registry, ledger, eligibility date and software versions. A changed source, extraction, attribution or proof requires a fresh review. Unchanged conditional responses preserve the review fingerprint. Digest checks do not authenticate reviewers.

## Quality and lineage

- Inputs are UTF-8 text with optional form-feed page breaks or text PDFs up to 250 pages. An empty page holds the whole item for OCR or blank-page review. OCR is not bundled. Verify partially scanned pages and reading order manually. Run untrusted PDFs only after adding parser isolation and resource limits.
- Cleaned pages use NFC and collapsed whitespace. FARM-01 language-specific whole-label matches suggest topics. Crop, country and language come from the registry. Topic matches cannot establish diagnosis or relevance.
- Equal case-folded text or word-trigram Jaccard similarity of at least 0.85 triggers family checks. Unassigned matches and disagreements block selection. Comparisons are quadratic and intended for small fixtures. Translations require human linkage.
- Each citation contains the source ID, raw SHA-256, one-based page and zero-based half-open character offsets into cleaned page text. Spans cover at most 800 characters. The builder resolves every span against the selected documents. Original PDF coordinates are unavailable.
- Any retained family member that is missing, withdrawn, expired or stale blocks that family and its citations on rebuild. Remove superseded snapshots and invalidate downstream indexes separately. This step does not erase archives or recall earlier exports.

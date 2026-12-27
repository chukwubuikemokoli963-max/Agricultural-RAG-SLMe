# FARM-02 | Agricultural source registry

[The seed snapshot](../knowledge/sources.json) holds 58 distinct Handle links from the prototype. All carry CGIAR publisher claims. The other 637 rows lack source URLs. No publisher, destination, license or access permission has been independently verified. No network requests are made by this module. The initial queue is empty.

## Offline checks

Use the isolated Python 3.12 environment in [FARM-01](farm-01.md) with knowledge/requirements.txt installed. Run from the repository root.

```sh
python -m knowledge.registry
python -m unittest discover
python -m compileall -q knowledge tests farmdoc
```

The seed is a frozen control for the migration test. Keep working reviews in a separate version-controlled snapshot with restricted write access. Never regenerate it from the CSV. The [test fixture](../tests/test_registry.py) shows a complete fictional review with dummy hashes and dates. Do not import test decisions.

```python
from pathlib import Path
from knowledge.registry import load, plan

snapshot = load(Path("knowledge/sources.json"))
jobs, blocked = plan(snapshot, scopes=["index"])
for key, reasons in blocked.items():
    print(key, reasons)
```

## Reviewing an item

1. Assign a stable ID and verify publisher identity, authorship and jurisdiction from the original publication. Match country, language and optional crop to FARM-01 IDs. Record the exact canonical HTTPS item URL. Handle links are discovery leads. Check the destination independently before substituting it. Version 1 supports lowercase DNS names and simple paths without query strings, credentials, ports, fragments or percent escapes.
2. Archive dated copies of applicable terms, item license, attribution, third-party exclusions, access permission, opt-outs and robots policy for the intended user agent and path. Record terms_url, license_url and the SHA-256 of this evidence bundle as proof_sha256. Keep private evidence outside Git. Record reviewer identity and jurisdiction. Use attribution containing creator, title, original URL, license and any changes.
3. Verify publisher_verified, access, robots and third_party independently. Each must be true and opt_out must be false. Record a positive integer interval_seconds at least as restrictive as publisher rules. The planner applies the longest interval among eligible items on each host. Use ISO dates for reviewed (inclusive) and expires (exclusive) in UTC. Choose the earliest applicable expiry or scheduled recheck.
4. Set rights for store, index, quote, redistribute, translate and train individually to allow, deny, unknown or conflict. Storage is always required. Every requested use requires allow. Any conflict stops the entire item. The initial license allowlist covers CC0-1.0, CC-BY-3.0 and CC-BY-4.0 subject to verified terms. Hold share-alike, NC, ND and unfamiliar licenses for separate review.
5. Compute subject_sha256 with knowledge.registry.subject_digest(item) after checking the metadata. Attach the review and set state to approved only after human clearance. Other states are pending, denied, conflict and withdrawn. Require independent review of snapshot changes, including decisions, dates and evidence. The digest detects metadata drift. It cannot authenticate reviewers or validate evidence contents.

## FARM-03 handoff

Use only jobs from a trusted current snapshot. Invalid fields, duplicate keys, repeated URLs or IDs and incompatible taxonomy versions abort the batch. Missing reviews and policy holds produce blocked reasons. Jobs carry the exact URL, scopes, attribution, license, proof digest, expiry and host interval. Pin the snapshot revision in the collection log.

Before each request or retry, recheck the current decision, evidence archive, DNS destination, robots rules, site terms and shared host budget across workers. Refuse redirects until each destination is separately reviewed. Stop on changes or opt-outs. Withdrawn items require queue cancellation and downstream removal by ID. Never treat queue eligibility as clearance for generated prototype text, agronomic recommendations or unrequested reuse.

# FARM-07 | PMC text retrieval and research pilot

## Decision and evidence

On 28 December 2026 UTC, 100 version-one JSON records from the [NLM PMC Cloud Service](https://pmc.ncbi.nlm.nih.gov/tools/cloud/) were checked against [FARM-06](farm-06.md). All matched DOI, PMCID, PMID, normalized title, version and text object path. All were marked open access and unretracted. These fields describe the observed edition. They cannot rule out later corrections or withdrawals.

**99 pending, one conflict, zero production approvals.** The [PMC metadata for PMC6546964](https://pmc-oa-opendata.s3.amazonaws.com/PMC6546964.1/PMC6546964.1.json) reports CC BY-NC-ND for [the cassava study](https://doi.org/10.1016/j.heliyon.2019.e01855). This conflicts with the [Crossref deposit](https://api.crossref.org/works/10.1016/j.heliyon.2019.e01855). Hold it until the publisher resolves scope and version. The earlier CSV remains a historical observation. For the other 99, PMC corroborates the license family. Direct publisher review remains outstanding for 96 of those and the conflicting article.

[PMC observations](../knowledge/pilot100/pmc.json) include exact metadata URLs, response hashes, object identifiers and hold reasons. ETags are conditional request validators. SHA-256 identifies the actual bytes. Rebuild with knowledge.pmc.audit_metadata on a directory of archived PMCID.1.json objects. The audit rebuilt identically locally.

## Separate research trial

The trial used only the three publisher notices documented in FARM-06. The local research run checked the archived article hashes and CC BY 4.0 notice links, refreshed PMC metadata and used the adapter's bounded conditional GET directly for three text files (239,578 bytes total). This was separate from the human-reviewed production queue. No reviewer decisions were generated. No figures, PDFs or supplementary files were requested. [Attribution and hashes](../knowledge/pilot100/trial.json) identify each source and modification. The texts remain outside Git.

The adapter checks the PMC section marker and article DOI, removes front matter, stops at references or appended DOI records and masks email-like tokens. Citations use cleaned body offsets. These three files had no remaining @ characters. The parser is specific to this export layout. Review for omitted material, sensitive data and third-party excerpts before wider use.

| BM25 on 308 training queries | Recall@5 | MRR@5 | nDCG@5 |
| --- | ---: | ---: | ---: |
| Original 695 documents | 0.401623 | 0.558712 | 0.491434 |
| Original plus three article bodies | 0.411350 | 0.575974 | 0.504873 |

The original 4,194 judgments give new texts zero gain. Adding long texts changes BM25 collection statistics and the ordering of old items. These changes do not establish better field accuracy. Three article-specific smoke queries each ranked the intended paper first in the combined index. They were written with the titles known. Independent experts still need to judge both pools blind.

## Reproduction

Use the FARM-04 environment with Python 3.12, numpy 2.3.5 and rank-bm25 0.2.2. The last command accepts either the extracted research package or the exact raw PMCID.txt files. Both produced identical output.

```sh
python -m unittest discover
python -m knowledge.pmc > pending.json
python -m knowledge.pmc --worksheet > private-review.json
python -m knowledge.pilot_benchmark /workspace/FARM-07
```

## Private review and collection

1. Work outside Git. The worksheet is intentionally incomplete. Select up to three pending items, retain the schema and taxonomy headers and remove unrelated rows from the working copy. Never override conflicts. Reconcile geographic hints with the paper. Correct any wrong mappings through a reviewed source change.
2. Follow [FARM-02](farm-02.md). An independent reviewer verifies the exact text endpoint, publisher, item rights, exclusions, terms, current robots and opt-outs. Archive the dated evidence under its SHA-256 filename. Record that digest, name, jurisdiction, dates, attribution and scope decisions. Check access, robots, third-party material and publisher identity explicitly. Record opt-out status accurately. Grant only supported uses. Require storage and indexing, an interval of at least two seconds and a reviewed state of approved. Keep the original subject digest. The software verifies bytes and declared decisions but cannot authenticate a reviewer or interpret the proof.
3. For authorized runs only, invoke `python -m knowledge.pmc --live state.sqlite BATCH reviewed.json PROOF_DIR`. Use the same batch to resume. No HTTP request is made for a pending registry. The adapter rechecks eligibility, registry stability, local evidence and unchanged PMC metadata. It expects the bucket robots path to return the observed 404. Any change stops that item for review. An absent robots file provides no license grant.
4. Use the [FARM-04](farm-04.md) review ledger before export. On withdrawal, mark the registry and family ledger withdrawn, stop workers, rebuild and invalidate older files and indexes. Revoke access to retained quarantine copies pending the applicable deletion policy. A changed metadata response requires a new audit and fresh review.

## Operational boundaries

Only the fixed public PMC HTTPS host and canonical version-one keys are supported. Redirects, nonpublic DNS results, compressed transfers, missing lengths, oversized replies, changed validators and unexpected identities fail closed. The socket timeout is 12 seconds per operation. Metadata is capped at 256 KiB and text at 8 MiB. Use trusted egress and proxy settings. DNS checks are not connection pinning. A single worker owns its database. Operator review, deletion of previous exports and continuous retraction monitoring remain external. No scheduled ingestion, deployment or automatic release is enabled.

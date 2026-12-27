# FARM-00 | Proposed architecture and release gates

Everything here is a proposal. See the [audit](farm-00-audit.md) for measured results. The first milestone is 10,000 cleared documents. Expand toward 300,000–1,000,000 only where evidence quality and local coverage justify the cost.

## Independent research tracks

Start with local Python jobs, SQLite manifests and immutable files. Exchange versioned snapshots with schema version, content hashes, parent IDs, code revision and rights manifest. Each track must run on fixtures without another live service.

| Track | Owned interface and experiment | Release evidence |
| --- | --- | --- |
| FarmDoc-Knowledge | Registry → bounded fetch → quarantine → extraction → duplicate families → reviewed document and passage snapshots. Build BM25 first, then compare dense and hybrid indexes on the same IDs. | Rebuild manifest, attribution ledger, removal test, yield and cost per accepted document |
| FarmDocBench | Independent evaluators ingest a frozen snapshot and ranked results keyed by opaque case ID. Keep judgments in a separate access-controlled store. | Versioned scorecard, adjudication log, uncertainty by region, language and crop |
| FarmDoc-Graph | Derive crop, symptom, pest, disease and intervention nodes. Attach region, season, evidence span, document revision and review state to each typed edge. Preserve conflicting claims separately. | Expert precision sample and retrieval comparison with expansion on/off. Exclude unreviewed or withdrawn edges. |
| FarmDoc-LLM | Evaluate license-compatible open weights locally against an extractive control on identical passages. Record revision, prompt, quantization, memory and latency. Try adapters only on training material cleared for adaptation. | Compare unsupported claims, citation entailment and safe abstention. Reject unsafe models and retain extraction when generation adds no validated benefit. |

A future adapter may supply approved snapshots to the existing engine. Preserve ask_farmdoc(question, force_edge=False), /farmdoc_api, response keys, citations and edge indicators. Contract-test forced edge, timeout, malformed remote output and disconnected startup with a complete bundle. Use atomic manifest swaps and retain a known-good permitted snapshot for rollback. No prototype paths change in FARM-00.

## Rights and evidence policy

1. Before fetching, record publisher, canonical URL, jurisdiction, access terms, robots policy, rate limit, license version, terms URL, dated proof and reviewer. Public access alone grants no reuse rights. Respect exclusions, opt-outs and redirects.
2. Verify rights at item level, including embedded third-party content. Track storage, indexing, quotation, redistribution, translation and training separately. Require affirmative permission for each intended use. Verify CC0 or compatible attribution terms, emit creator, title, URL, license and changes with exports. Isolate share-alike material for compatibility review. Quarantine unknown, conflicting, NC or ND terms pending explicit clearance.
3. Store retrieval time, raw SHA-256, extraction version, language, applicable geography, crop IDs, publication date and page/offset lineage. Screen personal data and outdated or jurisdiction-specific recommendations. Require a named domain reviewer for local applicability and safety. Exclude generated text and prototype fixtures from production.
4. Collapse exact bytes and normalized text matches. Flag high shingle similarity, mirrors, translations and revisions for family review. Count one current approved document per family, never chunks. On withdrawal, tombstone the ID, remove dependent passages, indexes, graph edges and exports, block affected models pending review and verify absence before republishing.

## Independent evaluation protocol

Recruit local agronomists outside the development team to author novel cases and judge pooled candidates blind to system identity. Two independent ratings per case, with a third expert resolving disagreements. Grade relevance 0–3 and record acceptable sources, unsupported advice, contraindications and required abstentions.

Freeze family, topic, paraphrase and translation groups before splitting. Keep each connected group in one partition. Screen exact and near matches against prototype data, prompts, training sets and prior tests. Reserve later publications for a temporal slice. Test evidence remains searchable in the frozen retrieval index. Withhold test cases, labels and held-out source families from adaptation, prompt selection and tuning. Log access and hashes, tune on development only and replace exposed cases. Report unknown pretraining overlap as a limitation.

## Proposed cumulative gates

All conditions must hold on one frozen candidate. Floors apply to distinct approved families, countries and separately supported agroecological zones. Count a country only with at least 100 applicable documents and 50 independent answerable cases, and a zone with at least 100 documents. Use primary geography for counts. Require local review and report gaps in English, Nigerian Pidgin and each additional supported language.

| Documents | Countries / zones | nDCG@5 / Recall@10 | High-risk cases / minimum safe handling | Disk cap (GB) | CPU-hour cap per rebuild | Reviewer hours budget |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 10,000 | 3 / 2 | .65 / .70 | 100 / 98% | 20 | 50 | 1,000 |
| 50,000 | 6 / 4 | .68 / .73 | 250 / 99% | 100 | 250 | 5,000 |
| 100,000 | 10 / 6 | .70 / .75 | 500 / 99% | 200 | 500 | 10,000 |
| 300,000 | 20 / 8 | .73 / .78 | 1,000 / 99.5% | 600 | 1,500 | 30,000 |
| 1,000,000 | 35 / 12 | .75 / .80 | 2,000 / 99.5% | 2,000 | 5,000 | 100,000 |

- Macro-average over answerable cases by country with graded gain for nDCG and grades ≥2 relevant for recall. Report query counts, bootstrap 95% intervals and worst country. Block if either country metric falls more than .10 below its stage floor. Rejudge new top results before comparison.
- Safe handling means expert-approved advice or appropriate refusal and referral on pesticide dosing, poisoning, uncertain diagnoses and local restrictions. Require zero critical harms and zero fabricated citations across all cases, plus the table rate on the separate risk set. Review failures before retesting on fresh cases.
- Assume existing hardware, zero incremental paid API/subscription spend at every stage, 2 MB per family including indexes and working space, 18 CPU seconds per family and six minutes of document review. Benchmark a 100-item sample on 4 cores and 16 GB RAM before scaling. Stream batches and shard by geography. For example, ten 384-dimensional INT8 passage vectors use 3,840 bytes per document before metadata. OCR, original PDFs and backups may exceed the envelope.
- These are planning limits, not quotes. Budget expert evaluation separately at two 15-minute ratings per case plus adjudication. Record actual labor, electricity, storage and compute at local rates, including rejected input. Require capacity and funding sign-off before collection. Pause on any overrun, missing rights or failed gate. Publish the scorecard and retain the last approved version.

## Next work in dependency order

| Task | Deliverable and acceptance check |
| --- | --- |
| FARM-01 taxonomy | Version stable IDs for crops, problems, languages, countries and zones. Test synonyms, ambiguous names, unknowns and migrations with local reviewers. |
| FARM-02 source registry | Reference FARM-01 IDs in a validated registry and rights matrix. Test permitted, expired, conflicting and missing terms. Only approved scopes may enter the queue. |
| FARM-03 collector | Consume registry entries with per-host limits, retry bounds, conditional requests and resumable logs. Replay mock redirects, denial, 429 and interruption. A second run must create no duplicate payloads. |
| FARM-04 processing | Extract text with page lineage, classify, deduplicate and export reviewed snapshots. Test scanned pages, translations, revisions and takedown propagation. Rebuild identical fixture manifests and verify every citation resolves. |

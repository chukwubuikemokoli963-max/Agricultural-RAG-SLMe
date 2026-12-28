# FARM-09 | FarmDoc-Graph

This offline research module connects FARM-01 crop IDs to symptoms, pests, diseases, environmental problems and interventions. It leaves FarmDoc inference unchanged. Associations supply optional search vocabulary only. They do not establish diagnosis, causation, treatment or safety.

## Explore the practice graph

Use the [FARM-04](farm-04.md) environment with Python 3.12. The BM25 comparison also uses rank-bm25 0.2.2 and numpy 2.3.5.

```sh
python -m knowledge.graph_demo ../explorer.html
python -m knowledge.graph_demo
python -m unittest tests.test_graph
```

Open the new HTML file locally. It embeds only the synthetic example and makes no network requests. Select wet-season maize in Nigeria and inspect both flooding notes. Toggle the search filter to hide opposing claims. Cassava shows a pending pest observation. Rice switches the example to Ghana. All 14 documents, claims and decisions are simulated. Eleven links participate in expansion, two conflict and one awaits review.

## Build a private graph

Use an up-to-date FARM-04 manifest generated from the current registry and document reviews. Retain the original manifest and the full version history of the decision ledger in controlled storage outside Git. Run commands from the repository root.

```sh
python -m knowledge.graph propose /private/snapshot.json > /private/proposals.json
python -m knowledge.graph build /private/snapshot.json /private/ledger.json > /private/graph.json
python -m knowledge.graph terms /private/snapshot.json /private/ledger.json --context crop.maize country.ng wet
python -m knowledge.graph sample /private/snapshot.json /private/ledger.json > /private/sample.json
python -m knowledge.graph precision /private/snapshot.json /private/ledger.json /private/votes.json
```

1. Proposals match language-specific labels within a sentence and inherit the document crop and country. No crop means no proposal. Inspect skipped material manually. Literal matching can miss synonyms or cross-sentence statements and cannot detect negation reliably.
2. A local agronomist checks the complete passage, attribution, scope and opposing evidence. Keep one current row per claim in ledger.json. Correct the span or add a manual row where appropriate. Use the exact cleaned excerpt, one-based page and zero-based half-open character offsets. The revision fingerprint binds the claim to document content, provenance and document review. Never infer season from publication date.
3. Set season to wet, dry or unspecified. Set zone to a FARM-01 zone ID or null. Use supports or disputes for polarity. Only approved decisions with a named reviewer and rationale can participate. Pending rows may retain unknown polarity. Use rejected or withdrawn to remove a decision. Keep only one current decision per span and target. Archive superseded decisions separately.
4. The graph preserves opposing approved claims sharing crop, target, relation, country, zone and season. Neither direction contributes terms. Disputes alone never expand a query. An unspecified season never expands. A null zone matches only an unzoned query. Use --zone zone.sahel for an exact zone or --language language.pcm for Nigerian Pidgin terms. A missing translation contributes nothing. Results map each preferred label to the contributing edge IDs.
5. Rebuild the manifest and graph on every withdrawal or revision. The terms command rebuilds from its inputs. Missing or stale sources and withdrawn claims lose their links. Never serve old files or caches. This module trusts operator-supplied snapshots and reviewer identities. It cannot discover withdrawals outside those inputs. Remove historical exports according to the rights policy.

## Evaluation

The sample command selects up to 20 eligible links without replacement using seed 9. It removes decision notes and reviewer names. Give the expert the matching source context and keep identities separate. For each sampled ID, supply a JSON object with reviewer, supported (Boolean) and note. Use a distinct independent reviewer. Count a link as supported only when both the assertion and its geographic and seasonal applicability are justified. Precision is supported links divided by the number sampled. The tool rejects empty, incomplete and self-rated samples. No independent expert score exists yet.

The practice comparison fits one BM25 index to 14 notes, restricts results to the same country and wet season in both arms, and adds the preferred label of each eligible neighbor once. The three highest positive-score document suffixes were as follows.

| Query | Original | Expanded |
| --- | --- | --- |
| Maize, Nigeria | 01, 04 | 01, 03, 02 |
| Cassava, Nigeria | 08, 09 | 08, 09, 11 |
| Rice, Ghana | 12, 13, 14 | 12, 14, 13 |

These are mechanical checks. A conflict blocks term expansion but does not remove an ordinary keyword match. For an effectiveness study, freeze the same reviewed corpus for both arms, blind the pooled results under [FARM-08](farm-08.md) and compare graded relevance, recall, harm flags and regional slices. The current implementation scans documents and rebuilds in memory. Measure performance and add snapshot-bound indexes before large-scale use.

# FARM-05 | Publication and rights pilot

**Decision — keep all four records on hold.** Prioritize a text-only rights review of the SOIL paper and the PLOS study. The pilot includes bibliographic metadata only. No article text, figures, supplementary files or prototype answers enter an index.

## Findings from 27 December 2026 UTC

We sampled one Handle per license label among the 58 leads, taking the first row in CSV order for each label. This deliberately covers rare labels and cannot estimate accuracy across the corpus. Each Handle redirected through a CGSpace handle path to an item UUID. All four item labels agreed with the prototype. All four titles differed. The prototype's CGIAR label identifies a repository association and does not identify the publisher of each work.

| Prototype ID | Primary evidence | Decision |
| --- | --- | --- |
| 694 | [CGSpace](https://cgspace.cgiar.org/items/218884fe-ca4b-4ff8-a773-719fe987f3b1), [SOIL article](https://soil.copernicus.org/articles/1/491/2015/), [Crossref](https://api.crossref.org/works/10.5194/soil-1-491-2015) | The item notice and version-of-record deposit agree on [CC BY 3.0](https://creativecommons.org/licenses/by/3.0/). The [general terms](https://www.soil-journal.net/policies/general_terms.html) discuss 4.0. Preserve the older article license and attribution. Local adaptation across sub-Saharan Africa does not validate the inherited Nigeria tag. |
| 652 | [CGSpace](https://cgspace.cgiar.org/items/723869f9-c0e1-4298-817c-a637fd2538f6), [PLOS ONE article](https://journals.plos.org/plosone/article?id=10.1371/journal.pone.0079929), [Crossref](https://api.crossref.org/works/10.1371/journal.pone.0079929) | The copyright paragraph and deposit agree on [CC0 1.0](https://creativecommons.org/publicdomain/zero/1.0/). [PLOS terms](https://plos.org/terms-of-use/) allow item-specific exceptions. Cite the authors. This work describes cowpea pest transcriptomes. Its title alone cannot support the prototype's field management advice or Ghana-specific use. |
| 21 | [CGSpace](https://cgspace.cgiar.org/items/8678e1a6-e56d-40ff-a319-3f3e5958d6df), [Agronomy article](https://www.mdpi.com/2073-4395/14/12/3025), [Crossref](https://api.crossref.org/works/10.3390/agronomy14123025) | The visible article license and deposit say CC BY 4.0. The same HTML head has dc.rights pointing to CC BY 3.0. Resolve the version discrepancy and review third-party exceptions under [MDPI terms](https://www.mdpi.com/about/termsofuse) before reuse. |
| 650 | [CGSpace](https://cgspace.cgiar.org/items/8602a95f-2268-44b6-8e47-7ca16d107ace) | The record describes field data in Qob Elisa, Lebanon. The inherited Kenya tag needs correction. No citation DOI was found on this page. CC BY-SA 4.0 remains a repository claim outside the initial FARM-02 allowlist. Verify the actual dataset, publisher rights and share-alike obligations separately. |

## Audit trail and access

[Observations](../knowledge/pilot/observations.json) record author lists, dates and titles from CGSpace, the displayed usage-rights facet, article notices, Crossref license URLs for the version of record and SHA-256 digests of the response bodies inspected. Null fields indicate missing observations. Digests identify responses and cannot replace archived evidence. Dynamic pages can change. Recheck on the linked pages before a decision. No source HTML is committed.

The [Handle rules](https://hdl.handle.net/robots.txt) specified one request per second. The [CGSpace rules](https://cgspace.cgiar.org/robots.txt) excluded search and other routes. We used direct item paths. [PLOS](https://journals.plos.org/robots.txt) specified a 30-second delay. [SOIL](https://soil.copernicus.org/robots.txt) and [MDPI](https://www.mdpi.com/robots.txt) showed no wildcard exclusion for the inspected article paths. These observations apply only to the inspected paths and date. They do not establish bulk collection permission or authorize a different endpoint.

## Reproduce the offline comparison

Use the FARM-04 Python environment. From the repository root run

```sh
python -m knowledge.discovery
python -m unittest tests.test_discovery -v
python -m unittest discover
```

The comparison reads fixed observations without making requests. Tests rebuild the [candidate registry](../knowledge/pilot/candidates.json), reject inconsistent evidence pointers and check every FARM-02 use. This registry is separate from the original 58 leads. Its URLs are repository landing pages. Country and crop are inherited review hints only. Never promote these entries in place.

## Before collecting a single document

1. Create a separate reviewed entry for the exact permitted text endpoint. The PLOS query URL is outside the current canonical URL policy. Do not remove the query or substitute an unverified path.
2. Independently verify publisher identity, usage rights, third-party exclusions, terms, current robots policy, request budget and opt-outs. Archive dated evidence, identify the reviewer and set expiry and explicit scopes. Rights do not transfer to generated summaries.
3. Verify language, applicable geography and crop against the publication. Obtain agronomic review before using evidence for advice. Keep translations and duplicate editions in one family.
4. Require a reviewed live transport and withdrawal procedure as described in [FARM-03](farm-03.md) before any collection. No transport or approvals are introduced here.

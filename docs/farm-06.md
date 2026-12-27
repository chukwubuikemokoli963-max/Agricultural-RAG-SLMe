# FARM-06 | African crop literature review queue

[Open the 100 candidate publications](../knowledge/pilot100/review.csv). This metadata pilot expands [FARM-05](farm-05.md) with a separate journal sample. It contributes **zero approved documents** to production. No full text, personal contact details or credentials are included.

## Priority reviews

The first three rows have publisher-page CC BY 4.0 links consistent with the Crossref version-of-record deposits. The other 97 await direct publisher checks. These checks cover the displayed notice only. Before collection, review third-party content, attribution, corrections, local relevance, automated access and the exact endpoint.

| Publication | Why review it | Question for the local reviewer |
| --- | --- | --- |
| [Mkuhlani et al., 2024](https://journals.plos.org/plosone/article?id=10.1371/journal.pone.0300427) | Nigerian maize sowing dates | Which location, weather assumptions and varieties constrain the sowing windows? |
| [Agre et al., 2023](https://www.frontiersin.org/journals/plant-science/articles/10.3389/fpls.2023.1051840/full) | White Guinea yam landraces in Nigeria | Which traits were measured, and where can the findings be applied? |
| [Kenea et al., 2024](https://journals.plos.org/plosone/article?id=10.1371/journal.pone.0304004) | Maize fertilizer use and plant density in Ethiopia | Which trial conditions would preclude extrapolation to other regions? |

## Coverage and limitations

The 2017–2025 sample spans seven publishers. Title matches include Nigeria (60), Ethiopia (13), Ghana (12), Kenya (7), Uganda (5), Tanzania (3) and Malawi (2). Crop matches include maize (32), cassava (23), soybean (9), cocoa (8), cowpea (8), sorghum (7), tomato (5), yam (5), rice (4), groundnut (2) and millet (1). Multiple matches per title are possible. The geographic counts are discovery hints, not verified study locations.

Affiliation strings mention IITA in 37 papers, CIMMYT in seven, CGIAR in six, ICRISAT in two and FAO in one. These counts overlap. An author's affiliation does not establish institutional endorsement, ownership or publishing rights. English journal literature and maize and cassava dominate. Prioritize local extension publications, millet and groundnut in the next sample. The sample cannot estimate corpus-wide quality or represent all African farming systems.

## Evidence and selection

On 27 December 2026 UTC, two [Europe PMC](https://europepmc.org/RestfulWebService) metadata queries targeted country and crop names in titles, CC BY, DOI and publication years 2015–2025. The Nigerian query returned all 144 hits. The regional query returned the first 180 of 474. We selected MED records with PMC identifiers and queried [Crossref](https://www.crossref.org/documentation/retrieve-metadata/rest-api/) in ten batches covering 187 DOIs. Screening retained 166 journal records with matching normalized titles and explicit CC BY 3.0 or 4.0 version-of-record links, excluding update notices. The final purposive selection favors crop production and agronomic research, with 60 Nigerian and 40 regional leads. All 100 selected deposits specify 4.0 and have effective dates on or before the check. Europe PMC labels the license family without a version. The services may share upstream data.

[Europe PMC fields](../knowledge/pilot100/europepmc.json) and [Crossref fields](../knowledge/pilot100/crossref.json) contain the selected records. [Evidence](../knowledge/pilot100/evidence.json) lists request URLs, response-body SHA-256 values and publisher spot checks. Those hashes identify observed responses. They cannot reconstruct pages or prove terms. The source services can change. Fresh queries may return different records. No raw responses are committed.

## Rebuild offline

Use the Python 3.12 environment from FARM-04. From the repository root run

```sh
python -m knowledge.shortlist > /tmp/farm06.csv
cmp /tmp/farm06.csv knowledge/pilot100/review.csv
python -m unittest discover
```

The offline comparison checks the selected 100 pairs, DOI batches, normalized titles, unique PMIDs and PMCIDs, effective dates and notices. It does not repeat the original search or manually curated selection. FARM-02 receives pending metadata leads only. Its single-country field takes the first configured match and ambiguous crops remain null. The CSV preserves all matches. Neither title matching nor uniqueness rules out translated or revised duplicates.

Keep the frozen queue unchanged. Use a separate [reviewed registry](farm-02.md) for independently checked content endpoints. Respect current publisher rules, retain evidence and review every use independently. Resolve related versions, withdrawals and field safety before [snapshot export](farm-04.md). Never turn a metadata URL into a download job. The live transport and expert reviews remain outstanding.

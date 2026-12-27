# FARM-01 | Draft knowledge contracts

This optional module works alongside the original application. It never fetches a source, writes a corpus or changes inference. The 58 concepts in [taxonomy.json](../knowledge/taxonomy.json) are a starter vocabulary pending regional review.

## Run from the repository root

Use Python 3.12 in an isolated environment. Installation needs a package index or cached wheels. Validation runs offline.

```sh
python -m venv .venv
source .venv/bin/activate
python -m pip install -r knowledge/requirements.txt
python -m knowledge.catalog
python -m unittest discover
```

The validator requires URI and date-time format checks. A minimal jsonschema install can silently skip these, so the module checks for them at startup.

## Resolve names before assigning IDs

```python
from knowledge.catalog import candidates

candidates("crop", "kasava", "pcm")  # ('crop.cassava',)
candidates("crop", "beans")          # ('crop.common_bean', 'crop.cowpea')
candidates("crop", "unknown")        # ()
```

IDs are permanent and scoped by kind. Country suffixes use lower-case ISO 3166-1 alpha-2 codes. Language suffixes follow BCP 47. The first string per language is the preferred label. Remaining entries are aliases. Lookup applies Unicode NFC, case folding and whitespace normalization to whole labels. Ask for clarification on multiple matches and queue unknown labels for review. Never infer a zone from country alone. Zone names are broad descriptors without geographic boundaries.

Add languages as language IDs before adding localized lists. Keep English labels. Add compatible terms in minor releases and correct spelling in patch releases. Never reuse IDs. For splits or merges, publish a major version with an explicit old-to-new mapping, hold ambiguous rows for manual review and retain the old snapshot for rollback. Update the schema version constant and migration tests together. Only the original CSV to v1 migration is implemented.

## Migrate and validate

Call migrate(row) on a CSV dictionary from data/documents.csv. It returns a pending record with a prototype-prefixed ID. The CLI checks uniqueness and discards results. English is assumed for prototype document text. The 63 general rows get a null crop. All zones remain unknown. Publisher and license strings are inherited claims. Preserve the input for replay.

Use [record.schema.json](../knowledge/record.schema.json) for structural validation and validate(record, text) for catalog membership, digest and evidence checks. External drafts require a URL and RFC 3339 retrieval time. FARM-02 must establish item-level rights and approved uses separately. The schema permits pending records only.

A record covers one primary crop, country and language. Each edge inherits that crop as subject, country, zone, pending state and document revision (ID plus SHA-256 of exact UTF-8 text). Evidence uses zero-based Python character offsets with exclusive end. Store raw file hashes separately at collection. The five relations map respectively to symptoms, pests, diseases, problems and interventions via TARGETS in catalog.py. A valid span cannot establish factual support. Do not expose pending edges in answers.

## Local review before adoption

- Have a regional agronomist review crop distinctions, zone terminology and pest, disease and intervention labels. Check sample evidence spans against sources.
- Have Nigerian Pidgin speakers test aliases, spelling variants, unknowns and clarification prompts, including beans. Record locale, reviewer, date, catalog version and disagreements.
- Review every changed mapping against the previous release and rerun the migration. Quarantine unresolved mappings. No independent reviewer sign-off has been obtained.

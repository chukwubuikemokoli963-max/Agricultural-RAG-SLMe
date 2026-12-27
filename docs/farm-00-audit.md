# FARM-00 | FarmDoc baseline audit

**Decision** — Preserve v0.1.0 as a research control. No document was independently cleared for production in this audit. Start with rights and taxonomy work in the [proposed roadmap](farm-00-roadmap.md).

## Verified at main commit 445629ae12faa31a4d28ffbb0e40a4649fbca51d

The 31 tracked files cover the root README, ignore rules and dependencies, five data files, three design/provenance notes, nine evaluation exports, ten FarmDoc files and one 52-cell notebook. No tracked CI workflow, standalone test suite, root license, container specification or AGENTS.md was present. Cell indices below are zero-based.

| Area | Evidence and implications |
| --- | --- |
| Corpus | Of 695 rows in data/documents.csv, 637 are tagged synthetic (CC0) with empty URLs. The other 58 have URLs and llm_grounded labels, with 55 CC-BY-4.0 and one each CC-BY-3.0, CC-BY-SA-4.0 and CC0-1.0. These are metadata claims. docs/dataset_provenance.md flags unresolved rights. Country and publisher tags cannot establish local validity or authorship. |
| Supervision | data/train_queries.csv has 308 questions and data/qrels_train.csv has 4,194 judgments. Both foreign keys resolve. data/test_queries.csv has 200 unlabelled questions. All 308 rows in data/language/farmer_language_dataset_populated.csv are synthetic_pending_review. Cell 32 groups ranking splits by topic and injects positives for training. That does not establish independence from source families or benchmark authors. |
| Retrieval | docs/architecture.md describes the broader pipeline. docs/farmdoc_architecture.md describes online BM25, BGE, E5, reciprocal rank fusion and LambdaRank. farmdoc/config.json names BAAI/bge-small-en-v1.5 and a 0.45 passage threshold. farmdoc/edge_engine.py loads local CPU assets. farmdoc/evidence_quality.py filters passages using crop, intent and quantity rules. Rules cannot verify agronomic advice. |
| Startup | farmdoc/README.md and install_windows.bat create a virtual environment via the Windows workflow. start_windows.bat runs app.py, which binds Gradio on 127.0.0.1 port 7860 with sharing disabled. farmdoc_ui.py builds the interface. farmdoc_config.json leaves remote_url empty. Even with a remote URL, app.py constructs the edge engine at import before fallback can operate. |
| Packaging | edge_engine.py lines 20–43 require documents.csv, embeddings_int8.npy, embedding_scales.npy and bge_model/ beside the module. All are missing there. The CSV under data/ alone cannot guarantee vector alignment. .gitignore excludes several weight formats. Require a trusted bundle with ordered IDs, dimensions, hashes and model revision before testing. |
| Environment | Root requirements.txt is unpinned, includes a bare edge entry and omits notebook dependencies such as LightGBM. farmdoc/requirements.txt pins the UI and inference stack including torch 2.11.0. evaluation/environment_versions.json records a separate Python 3.13.16 environment. Notebook cell 0 clones an unpinned checkout under /content, cell 45 uses /kaggle/working and cell 46 enables sharing. Do not execute all cells unattended. |

## Executed locally

Linux CPU, Python 3.12.14. No weights, external datasets, server or paid services were needed. The working files excluding Git occupied about 1.2 MiB. Peak RAM and latency were not benchmarked.

- Python compilation succeeded. unittest discovered zero tests. pytest was initially absent. A user install failed on a read-only path. Installing pytest 9.2.0 in a temporary target worked, and discovery exited 5 with no tests and one anyio deprecation warning.
- Notebook cells 1, 3 and 4 produced **Recall@5 0.401623, MRR@5 0.558712 and nDCG@5 0.491434** over the 308 training queries. Zero duplicate document IDs or empty title-plus-text records. This measures the mixed prototype corpus only.
- All seven cell 48 relevance checks passed against the checked-in filter, covering cassava, drought, manure and chemical quantities.
- Cells 47–49 full edge, remote and paired regressions remain unverified. Importing sentence_transformers failed, the bundle is incomplete and no backend is configured. Windows installation, device fallback and GPU experiments were not exercised.

### Reproduce from the repository root

Use a clean checkout of the SHA above. Review the selected notebook code first. The following runs only the local baseline and filter cases. The initial package installation needs a package mirror or cached wheels.

```bash
python -m venv /tmp/farm00
source /tmp/farm00/bin/activate
python -m pip install numpy==2.3.5 pandas==2.2.3 rank-bm25==0.2.2 pytest==9.2.0
python -m compileall -q farmdoc
python -m unittest discover
python -m pytest -q  # expect exit 5 on this baseline
python - <<'PY'
import json
from pathlib import Path
import pandas as pd

DATA_DIR = Path("data")
cells = json.loads(Path("notebook/Agricultural_RAG_SLMe.ipynb").read_text())["cells"]
display = print
for i in (1, 3, 4):
    exec("".join(cells[i]["source"]))

from farmdoc.evidence_quality import passage_is_relevant
block = "".join(cells[48]["source"]).split("quality_tests = ", 1)[1].split("quality_df =", 1)[0]
checks = eval(block.strip())
print(sum(t["passed"] for t in checks), "passed of", len(checks))
assert len(checks) == 7 and all(t["passed"] for t in checks)
assert qrels.document_id.isin(documents.document_id).all()
assert qrels.query_id.isin(queries.query_id).all()
print(documents.groupby(["origin","license"], dropna=False).size())
PY
```

## Historical exports only

Under evaluation/, final_system_evaluation.csv and final_system_metrics.csv record 30 questions per mode. Evidence was returned for 14/24 agricultural questions on edge and 18/24 online despite reported 100% functional passes. Mean times were 1.531 s and 0.267 s respectively. edge_raw_responses.json and the two PNG charts are archived outputs. quality_regression_tests.csv records seven results. project_metrics.json reports LambdaRank nDCG@5 of 0.8565 and Qwen generation screen pass rate of zero. Different splits and pipelines preclude a direct gain claim over the rerun. All 48 agricultural_expert_review.csv rows lack reviewer names and correctness scores. None of these exports establishes independent safety or correctness.

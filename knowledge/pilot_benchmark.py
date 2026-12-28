"""Compare BM25 rankings with three isolated PMC research texts."""

import csv
from hashlib import sha256
from pathlib import Path
import re
import sys

import numpy as np
from rank_bm25 import BM25Okapi

from .processing import extract, pmc_body
from .pmc import BASE, load
from .catalog import ROOT

PROBES = {
    "10.1371/journal.pone.0300427": "When should maize be sown in Nigeria across different agroecological zones?",
    "10.1371/journal.pone.0304004": "How does plant density affect maize fertilizer response in Jimma Ethiopia?",
    "10.3389/fpls.2023.1051840": "How variable are white Guinea yam landraces in Nigeria?",
}


def tokens(text):
    return re.findall(r"\b[a-z0-9]+\b", text.lower())


def rows(name):
    with (ROOT.parent / "data" / (name + ".csv")).open(
        encoding="utf8", newline=""
    ) as source:
        return list(csv.DictReader(source))


def compare(directory):
    records = rows("documents")
    ids = [r["document_id"] for r in records]
    corpus = [tokens(r["title"] + " " + r["text"]) for r in records]
    queries = rows("train_queries")
    labels = {q["query_id"]: {} for q in queries}
    for row in rows("qrels_train"):
        labels[row["query_id"]][row["document_id"]] = float(row["relevance"])
    sources = load(BASE / "europepmc.json")
    discount = np.log2(np.arange(2, 7))

    def dcg(values):
        return np.sum((2 ** np.asarray(values) - 1) / discount[: len(values)])

    def evaluate():
        model = BM25Okapi(corpus)

        def ranking(question):
            return [
                ids[i] for i in np.argsort(model.get_scores(tokens(question)))[::-1][:5]
            ]

        scores = []
        for query in queries:
            rel = labels[query["query_id"]]
            relevant = {k for k, v in rel.items() if v > 0}
            top = ranking(query["query"])
            hits = [k for k in top if k in relevant]
            ideal = dcg(sorted(rel.values(), reverse=True)[:5])
            scores.append(
                (
                    len(hits) / len(relevant) if relevant else 0,
                    1 / (top.index(hits[0]) + 1) if hits else 0,
                    dcg([rel.get(k, 0) for k in top]) / ideal if ideal else 0,
                )
            )
        print(len(ids), np.mean(scores, axis=0))
        for doi, q in PROBES.items():
            print(doi, ranking(q))

    evaluate()
    manifest = load(BASE / "trial.json")
    for doi in PROBES:
        source = sources[doi]
        expected = manifest[doi]
        prepared = directory / expected["file"]
        if prepared.exists():
            text = prepared.read_text(encoding="utf8")
        else:
            raw = (directory / (source["pmcid"] + ".txt")).read_bytes()
            if sha256(raw).hexdigest() != expected["sha256"]:
                raise ValueError("Unexpected research file")
            text = " ".join(extract(pmc_body(raw, doi)))
        if sha256(text.encode()).hexdigest() != expected["body_sha256"]:
            raise ValueError("Unexpected article body")
        corpus.append(tokens(source["title"] + " " + text))
        ids.append(doi)
    evaluate()


if __name__ == "__main__":
    compare(Path(sys.argv[1]))

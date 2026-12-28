"""Synthetic examples for graph mechanics only."""

from hashlib import sha256
from pathlib import Path
import json
import re
from .graph import build, search_terms, propose, VERSION


def fixture():
    rows = [
        ("maize", "ng", "wet", "Fall armyworm was recorded in the maize plot."),
        ("maize", "ng", "wet", "Wilting was recorded during the field inspection."),
        ("maize", "ng", "wet", "Crop rotation was listed in the farm notebook."),
        ("maize", "ng", "wet", "Flooding reached the edge of the maize plot."),
        ("maize", "ng", "wet", "The second observer disputed flooding in this plot."),
        ("maize", "ng", "dry", "Drought was recorded in the dry season."),
        ("maize", "gh", "wet", "Mulching was documented on this maize plot."),
        ("cassava", "ng", "wet", "Cassava mosaic disease was recorded in this plot."),
        ("cassava", "ng", "wet", "Yellow leaves were recorded in a cassava field."),
        ("cassava", "ng", "wet", "The log mentions an aphid near the field."),
        ("cassava", "ng", "wet", "Mulching was recorded during the inspection."),
        ("rice", "gh", "wet", "Bacterial leaf blight of rice was recorded."),
        ("rice", "gh", "wet", "Flooding was recorded near the rice field."),
        ("rice", "gh", "wet", "The log records wilting in the rice field."),
    ]
    docs = {}
    seasons = {}
    for i, (crop, country, season, text) in enumerate(rows, 1):
        key = f"practice-{i:02d}"
        raw = sha256(text.encode()).hexdigest()
        docs[key] = dict(
            id=key,
            raw=raw,
            proof="practice",
            attribution="Synthetic practice note",
            reviewer="fixture",
            family=key,
            taxonomy=VERSION,
            pages=[text],
            source=dict(
                crop="crop." + crop,
                country="country." + country,
                language="language.en",
                url="https://example.invalid/" + key,
            ),
        )
        seasons[key] = season
    snapshot = dict(schema=1, documents=docs, holds={}, mode="demo")
    ledger = propose(snapshot)
    for row in ledger:
        key = row["document"]
        row["season"] = seasons[key]
        if key != "practice-10":
            row.update(
                state="approved",
                reviewer="simulated",
                note="Fixture only",
                polarity="disputes" if key == "practice-05" else "supports",
            )
    return snapshot, ledger


def compare():
    from rank_bm25 import BM25Okapi

    snapshot, ledger = fixture()
    docs = snapshot["documents"]

    def tokens(t):
        return re.findall(r"\w+", t.casefold())

    index = BM25Okapi([tokens(d["pages"][0]) for d in docs.values()])
    for crop, country, query in [
        ("maize", "ng", "maize"),
        ("cassava", "ng", "cassava"),
        ("rice", "gh", "rice"),
    ]:
        terms = search_terms(
            snapshot, ledger, "crop." + crop, "country." + country, "wet"
        )
        scoped = {
            e["document"]
            for e in ledger
            if e["season"] == "wet"
            and docs[e["document"]]["source"]["country"] == "country." + country
        }
        for enabled in (False, True):
            words = tokens(query)
            if enabled:
                for term in sorted(terms):
                    words.extend(tokens(term))
            scores = index.get_scores(words)
            print(
                crop,
                "expanded" if enabled else "baseline",
                [
                    k
                    for k, v in sorted(zip(docs, scores), key=lambda p: -p[1])
                    if v > 0 and k in scoped
                ][:3],
            )


def export(path):
    snapshot, ledger = fixture()
    graph = build(snapshot, ledger)
    data = json.dumps(graph).replace("<", "\\u003c")
    template = Path(__file__).with_name("graph_demo.html").read_text(encoding="utf8")
    with path.open("x", encoding="utf8") as out:
        out.write(template.replace("__GRAPH__", data))


if __name__ == "__main__":
    import sys

    if len(sys.argv) > 1:
        export(Path(sys.argv[1]))
    else:
        compare()

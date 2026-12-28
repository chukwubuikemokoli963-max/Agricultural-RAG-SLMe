"""FarmDoc-Graph: rebuild from the current internal FARM-04 manifest and edge ledger."""

from collections import defaultdict
import re
import random
import json
import argparse
from pathlib import Path

from .catalog import TARGETS, TERMS, VERSION, check_term
from .collector import digest
from .processing import fingerprint, resolve
from .registry import fields, load, required_text

SEASONS = {"wet", "dry", "unspecified"}
RELATIONS = {kind: relation for relation, kind in TARGETS.items()}


def check_snapshot(snapshot):
    if snapshot["schema"] != 1:
        raise ValueError("Unsupported snapshot")
    for key, doc in snapshot["documents"].items():
        required_text(doc, "id reviewer family proof attribution")
        if (
            doc["id"] != key
            or key in snapshot["holds"]
            or doc["taxonomy"] != VERSION
            or not re.fullmatch("[0-9a-f]{64}", doc["raw"])
        ):
            raise ValueError("Invalid reviewed document")
        check_term("country", doc["source"]["country"])
        check_term("language", doc["source"]["language"])
        if doc["source"]["crop"] is not None:
            check_term("crop", doc["source"]["crop"])


def propose(snapshot):
    """Find literal label matches in sentences. These carry no polarity or approval."""
    check_snapshot(snapshot)
    proposals = []
    for key, doc in sorted(snapshot["documents"].items()):
        source = doc["source"]
        if not source["crop"]:
            continue
        revision = fingerprint(doc)
        lang = source["language"].split(".")[1]
        for page, text in enumerate(doc["pages"], 1):
            for sentence in re.finditer(r"[^.!?\n]+[.!?]*", text):
                span = sentence.group().strip()
                if not span:
                    continue
                start = text.index(span, sentence.start())
                for term, labels in TERMS.items():
                    kind = term.split(".")[0]
                    if kind not in RELATIONS:
                        continue
                    if any(
                        re.search(r"(?<!\w)" + re.escape(name) + r"(?!\w)", span, re.I)
                        for name in labels.get(lang, [])
                    ):
                        proposals.append(
                            dict(
                                document=key,
                                revision=revision,
                                page=page,
                                start=start,
                                end=start + len(span),
                                target=term,
                                relation=RELATIONS[kind],
                                season="unspecified",
                                zone=None,
                                polarity="unknown",
                                state="pending",
                                reviewer="",
                                note="",
                                excerpt=span,
                            )
                        )
    return proposals


def build(snapshot, ledger):
    check_snapshot(snapshot)
    docs = snapshot["documents"]
    revisions = {key: fingerprint(doc) for key, doc in docs.items()}
    edges = {}
    excluded = {}
    groups = defaultdict(list)
    for row in ledger:
        fields(
            row,
            "document revision page start end target relation season zone polarity state reviewer note excerpt",
        )
        key = row["document"]
        state = row["state"]
        if state not in {"pending", "approved", "rejected", "withdrawn"}:
            raise ValueError("Unknown review state")
        if row["relation"] not in TARGETS or row["season"] not in SEASONS:
            raise ValueError("Unknown relation or season")
        check_term(TARGETS[row["relation"]], row["target"])
        if row["zone"] is not None:
            check_term("zone", row["zone"])
        if row["polarity"] not in {"supports", "disputes", "unknown"}:
            raise ValueError("Invalid polarity")
        uid = digest(
            {
                k: v
                for k, v in row.items()
                if k not in {"reviewer", "note", "state", "polarity"}
            }
        )
        if uid in edges or uid in excluded:
            raise ValueError(
                "Duplicate claim. Keep one current decision per span and target."
            )
        if (
            state in {"withdrawn", "rejected"}
            or key not in docs
            or row["revision"] != revisions[key]
        ):
            excluded[uid] = (
                state
                if state in {"withdrawn", "rejected"}
                else "missing or revised source"
            )
            continue
        doc = docs[key]
        crop = doc["source"]["crop"]
        if not crop or any(type(row[k]) is not int for k in ("page", "start", "end")):
            raise ValueError("Missing crop or invalid offsets")
        citation = dict(
            id=key,
            raw=doc["raw"],
            page=row["page"],
            start=row["start"],
            end=row["end"],
            text=row["excerpt"],
        )
        if not resolve(docs, citation).strip():
            raise ValueError("Empty evidence")
        if state == "approved":
            required_text(row, "reviewer note")
            if row["polarity"] == "unknown":
                raise ValueError("Explicit decision required")
        country = doc["source"]["country"]
        edge = dict(
            **row,
            id=uid,
            crop=crop,
            country=country,
            family=doc["family"],
            raw=doc["raw"],
            url=doc["source"]["url"],
            attribution=doc["attribution"],
            conflict=False
        )
        edges[uid] = edge
        if state == "approved":
            groups[
                crop,
                row["relation"],
                row["target"],
                country,
                row["zone"],
                row["season"],
            ].append(edge)
    for group in groups.values():
        if len({e["polarity"] for e in group}) > 1:
            for e in group:
                e["conflict"] = True
    nodes = {
        key: TERMS[key]
        for edge in edges.values()
        for key in (edge["crop"], edge["target"])
    }
    return dict(
        schema=1,
        mode=snapshot.get("mode", "internal"),
        snapshot=digest(snapshot),
        taxonomy=VERSION,
        nodes=nodes,
        edges=dict(sorted(edges.items())),
        excluded=excluded,
    )


def active(graph):
    return [
        e
        for e in graph["edges"].values()
        if e["state"] == "approved"
        and e["polarity"] == "supports"
        and not e["conflict"]
        and e["season"] != "unspecified"
    ]


def expand(snapshot, ledger, crop, country, season, zone=None):
    """Rebuild on query so an older graph cannot override a new source hold."""
    check_term("crop", crop)
    check_term("country", country)
    if zone is not None:
        check_term("zone", zone)
    if season not in SEASONS:
        raise ValueError("Invalid season")
    return [
        e
        for e in active(build(snapshot, ledger))
        if (e["crop"], e["country"], e["season"], e["zone"])
        == (crop, country, season, zone)
    ]


def search_terms(
    snapshot, ledger, crop, country, season, zone=None, language="language.en"
):
    """One-hop expansion vocabulary with explicit supporting claim IDs."""
    check_term("language", language)
    lang = language.split(".")[1]
    terms = defaultdict(list)
    for edge in expand(snapshot, ledger, crop, country, season, zone):
        labels = TERMS[edge["target"]].get(lang, [])
        if labels:
            terms[labels[0]].append(edge["id"])
    return dict(sorted(terms.items()))


def sample(graph, n=20, seed=9):
    candidates = active(graph)
    if type(n) is not int or n < 1:
        raise ValueError("Positive sample size required")
    chosen = random.Random(seed).sample(candidates, min(n, len(candidates)))
    return {
        e["id"]: {k: v for k, v in e.items() if k not in ("reviewer", "note", "state")}
        for e in chosen
    }


def precision(graph, votes, n=20, seed=9):
    chosen = sample(graph, n, seed)
    if not chosen or set(votes) != set(chosen):
        raise ValueError("Need one independent decision per sampled edge")
    for key, vote in votes.items():
        fields(vote, "reviewer supported note")
        required_text(vote, "reviewer note")
        if (
            type(vote["supported"]) is not bool
            or vote["reviewer"].strip().casefold()
            == graph["edges"][key]["reviewer"].strip().casefold()
        ):
            raise ValueError("Independent Boolean judgment required")
    return dict(
        mode=graph["mode"],
        n=len(chosen),
        precision=sum(v["supported"] for v in votes.values()) / len(chosen),
        snapshot=graph["snapshot"],
    )


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "action", choices=["propose", "build", "sample", "precision", "terms"]
    )
    parser.add_argument("snapshot", type=Path)
    parser.add_argument("ledger", type=Path, nargs="?")
    parser.add_argument("votes", type=Path, nargs="?")
    parser.add_argument("--context", nargs=3, metavar=("CROP", "COUNTRY", "SEASON"))
    parser.add_argument("--zone")
    parser.add_argument("--language", default="language.en")
    args = parser.parse_args()
    snapshot = load(args.snapshot)
    if args.action == "propose":
        result = propose(snapshot)
    elif args.action == "terms":
        if not args.ledger or not args.context:
            parser.error("Provide ledger and --context CROP COUNTRY SEASON")
        result = search_terms(
            snapshot,
            load(args.ledger),
            *args.context,
            zone=args.zone,
            language=args.language
        )
    else:
        if not args.ledger:
            parser.error("A current ledger is required")
        graph = build(snapshot, load(args.ledger))
        if args.action == "precision":
            if not args.votes:
                parser.error("An independent review file is required")
            result = precision(graph, load(args.votes))
        else:
            result = sample(graph) if args.action == "sample" else graph
    print(json.dumps(result, sort_keys=True, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()

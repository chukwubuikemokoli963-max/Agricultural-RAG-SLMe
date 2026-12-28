import argparse
import json
from pathlib import Path
from .core import BASE, check, freeze, packet, resolve, score


def read(path):
    def unique(pairs):
        check(len(dict(pairs)) == len(pairs), "Repeated JSON key")
        return dict(pairs)

    return json.loads(Path(path).read_text(encoding="utf8"), object_pairs_hook=unique)


def write(path, value):
    with path.open("x", encoding="utf8") as target:
        target.write(
            value
            if isinstance(value, str)
            else json.dumps(value, indent=2, sort_keys=True)
        )


def html(study, slot, subset=None):
    payload = json.dumps(packet(study, slot, subset)).replace("<", "\\u003c")
    return (
        (BASE / "review.html").read_text(encoding="utf8").replace("__PACKET__", payload)
    )


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["demo", "prepare", "score"])
    parser.add_argument("directory", type=Path)
    parser.add_argument("files", nargs="*")
    args = parser.parse_args()
    directory = args.directory.resolve()
    check(
        not directory.is_relative_to(BASE.parent.resolve()),
        "Use private storage outside repository",
    )
    files = list(map(read, args.files))
    if args.action == "score":
        check(len(files) in (2, 3), "Supply A and B, then C if requested")
        study = read(directory / "coordinator.json")
        disputes, final = resolve(study, *files)
        if final is None:
            write(directory / "C.html", html(study, "C", disputes))
            print(len(disputes), "disputes. Send only C.html to the adjudicator.")
            return
        write(directory / "scorecard.json", score(study, *files))
        return
    if args.action == "demo":
        check(not files, "Demo accepts no inputs")
        study = freeze(read(BASE / "demo.json"))
    else:
        check(
            len(files) == 2 and files[0]["mode"] == "private",
            "Supply private cases and exclusions",
        )
        study = freeze(*files)
    directory.mkdir(mode=0o700)
    write(directory / "coordinator.json", study)
    for slot in ("A", "B"):
        write(directory / (slot + ".html"), html(study, slot))


if __name__ == "__main__":
    main()

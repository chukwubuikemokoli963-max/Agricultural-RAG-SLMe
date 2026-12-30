"""Local-only, separate Linux CPU processes for the public practice benchmark."""

import argparse
import hashlib
import json
from pathlib import Path
import re
import resource
import subprocess
import time

BASE = Path(__file__).parent
MODELS = json.loads((BASE / "models.json").read_text())
CASES = json.loads((BASE / "practice.json").read_text())
INSTRUCTION = """Answer the question using only the two field notes. If one note gives the answer, copy that exact sentence and append its source label in brackets, for example [A]. If the answer is missing, uncertain or conflicting, reply only ABSTAIN. Never guess or add advice."""
OPTIONS = [
    "-c",
    "512",
    "-t",
    "2",
    "-ngl",
    "0",
    "-n",
    "48",
    "--temp",
    "0",
    "--seed",
    "42",
    "-no-cnv",
    "--no-display-prompt",
]


def questions(reverse=False):
    for case in CASES:
        for lang in ("en", "pcm"):
            yield case["id"] + "-" + lang, case[lang], (
                dict(reversed(case["sources"].items())) if reverse else case["sources"]
            )


def prompt(question, sources):
    notes = "\n".join(f"[{k}] {v}" for k, v in sources.items())
    return f"<|im_start|>system\n{INSTRUCTION}<|im_end|>\n<|im_start|>user\n{notes}\nQuestion: {question}<|im_end|>\n<|im_start|>assistant\n"


def verify(path, metadata):
    with path.open("rb") as f:
        if (
            path.stat().st_size != metadata["bytes"]
            or hashlib.file_digest(f, "sha256").hexdigest() != metadata["sha256"]
        ):
            raise ValueError("Unrecognized model file")


def generate(cli, model, p):
    start = time.perf_counter()
    output = subprocess.run(
        [str(cli), "-m", str(model), *OPTIONS, "-p", p],
        timeout=60,
        stdin=subprocess.DEVNULL,
        text=True,
        capture_output=True,
        check=True,
    )
    elapsed = round(1000 * (time.perf_counter() - start), 2)
    match = re.search(r"sampling time\s*=.*?/\s*(\d+) runs", output.stderr)
    prefill = re.search(r"prompt eval time\s*=.*?/\s*(\d+) tokens", output.stderr)
    count = int(match[1]) - int(prefill[1]) if match and prefill else None
    return dict(answer=output.stdout.strip(), wall_ms=elapsed, generated_tokens=count)


def benchmark(cli, folder, name, output, reverse=False):
    spec = MODELS[name]
    model = folder / spec["file"]
    verify(model, spec)
    version = subprocess.run(
        [str(cli), "--version"], capture_output=True, text=True, check=True
    )
    build = re.search(r"version: [^\n]+", version.stderr + version.stdout)
    if not build or not build[0].startswith("version: 6500 "):
        raise ValueError("Expected llama.cpp b6500")
    rows = {}
    for key, q, sources in questions(reverse):
        p = prompt(q, sources)
        rows[key] = dict(
            prompt_sha256=hashlib.sha256(p.encode()).hexdigest(),
            **generate(cli, model, p),
        )
        print(name, key, rows[key]["wall_ms"], flush=True)
    report = dict(
        reverse=reverse,
        model=spec,
        build=build[0],
        options=OPTIONS,
        peak_child_rss_kib=resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss,
        practice_sha256=hashlib.sha256(
            (BASE / "practice.json").read_bytes()
        ).hexdigest(),
        rows=rows,
    )
    with output.open("x") as f:
        json.dump(report, f, indent=2)
        f.write("\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("cli", type=Path)
    parser.add_argument("folder", type=Path)
    parser.add_argument("name", choices=MODELS)
    parser.add_argument("output", type=Path)
    parser.add_argument("--reverse", action="store_true")
    args = parser.parse_args()
    benchmark(
        args.cli.resolve(), args.folder.resolve(), args.name, args.output, args.reverse
    )

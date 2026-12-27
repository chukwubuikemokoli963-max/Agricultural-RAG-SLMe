# FARM-03 | Offline collection and recovery

The collector consumes the [FARM-02 registry](farm-02.md) through callbacks. It has no HTTP client. The 58 candidate links remain blocked. The simulated responses in [the tests](../tests/test_collector.py) exercise successful collection without fetching documents.

## Replay

Use Python 3.12 with knowledge/requirements.txt installed as described in FARM-01. Run from the repository root.

```sh
python -m unittest tests.test_collector -v
python -m unittest discover
python -m knowledge.registry
```

The following offline demonstration uses a fictional reviewed item, a simulated clock and temporary storage.

```python
from tempfile import TemporaryDirectory
from pathlib import Path
from knowledge.collector import collect, Reply
from knowledge.registry import VERSION
from tests.test_collector import Clock
from tests.test_registry import fixture

registry = lambda: {"schema": 1, "taxonomy": VERSION, "items": [fixture()]}
responses = iter([Reply(429, retry_after=10), Reply(200, b"sample", etag='"1"'), Reply(304)])
clock = Clock()
with TemporaryDirectory() as directory:
    for batch in ("initial", "initial", "refresh"):
        result = collect(Path(directory) / "state.sqlite", batch, registry,
                         lambda job: job["host"] == "farm.example",
                         lambda url, headers: next(responses), clock=clock)
        print(result)
```

Expect stored, stored and unchanged. The second invocation reads the completed result without consuming a response.

## Operational contract

- Use one private SQLite file outside the repository per collection and one worker. The registry callback returns a fresh trusted snapshot. The planner requires storage and indexing permissions. Initial exclusions are returned as blocked without creating request events. Changes to the snapshot stop further requests under the old plan.
- Preflight must explicitly return True for each attempt. Request receives the exact URL and conditional headers and returns one Reply. The fixture supplies parsed Retry-After seconds. Redirects, access denials, unsolicited 304s, empty responses and bodies over 8 MiB are rejected. Only complete 200 responses enter quarantine.
- A host reservation and started event commit before dispatch. Host spacing and retry delays survive normal restarts. Timeouts, connection errors, 408, 429 and selected 5xx responses use the longest of the host interval, exponential backoff and server delay. Each batch allows three attempts per job, including interrupted attempts.
- Resume with the same file, batch ID and job metadata. Completed, rejected, blocked and exhausted jobs retain their results. An interrupted request may replay in full. Recovery works at document granularity. A new batch revalidates cached ETags and Last-Modified values. Changed job metadata starts a separate history.
- The events table records UTC epoch time, batch, job digest, item ID, URL, registry digest, proof digest, attempt, outcome, status and payload digest. Archive the corresponding registry snapshot separately. Payloads are keyed by SHA-256. Distinct sources retain their own events even when bytes match. Use events ordered by rowid to trace retries. A started event without a result indicates interruption.

## Before any live collection

A future transport must enforce public DNS destinations, TLS verification, disabled redirects, streaming byte limits, timeouts and validated response headers. Preflight must independently check current robots policy, terms, evidence and opt-outs. Never reuse the demonstration callback for real items. Authorization changes prevent new writes but do not erase historical data. Implement withdrawal handling across retained versions before live use.

This small simulation revalidates the full registry repeatedly and serializes waits across hosts. Benchmark and redesign scheduling and snapshot lookup before scaling. No live throughput, legal clearance or agronomic quality is implied.

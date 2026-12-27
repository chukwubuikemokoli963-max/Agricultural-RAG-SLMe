"""Offline FARM-03 collection engine. No network transport is included."""

from contextlib import closing
from dataclasses import dataclass
from datetime import datetime, timezone
from hashlib import sha256
import json
import sqlite3
import time

from .registry import plan

MAX_BYTES = 8 * 1024 * 1024
ATTEMPTS = 3


@dataclass(frozen=True)
class Reply:
    status: int
    body: bytes = b""
    etag: str = ""
    modified: str = ""
    retry_after: int = 0  # delay seconds supplied by the simulated transport


def digest(value):
    return sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()


def prepare(db):
    db.executescript("""
    CREATE TABLE IF NOT EXISTS hosts(host TEXT PRIMARY KEY, ready REAL);
    CREATE TABLE IF NOT EXISTS payloads(hash TEXT PRIMARY KEY, body BLOB);
    CREATE TABLE IF NOT EXISTS cache(subject TEXT PRIMARY KEY, hash TEXT, etag TEXT, modified TEXT);
    CREATE TABLE IF NOT EXISTS events(
        batch TEXT, subject TEXT, item TEXT, url TEXT, snapshot TEXT, proof TEXT,
        at REAL, attempt INTEGER, outcome TEXT, status INTEGER, hash TEXT);
    CREATE INDEX IF NOT EXISTS progress ON events(batch,subject);
    """)


def collect(path, batch, registry, preflight, request, *, clock=time):
    """Run or resume a single-worker batch with trusted local fixture callbacks."""
    if not isinstance(batch, str) or not batch.strip():
        raise ValueError("A stable batch ID is required")

    def current():
        snapshot = registry()
        day = datetime.fromtimestamp(clock.time(), timezone.utc).date()
        jobs, blocked = plan(snapshot, today=day)
        return digest(snapshot), {j["id"]: j for j in jobs}, blocked

    revision, jobs, blocked = current()

    def eligible(job):
        latest, active, _ = current()
        return latest == revision and active.get(job["id"]) == job

    results = {key: "blocked" for key in blocked}
    with closing(sqlite3.connect(path)) as db:
        prepare(db)
        # Keep a single writer across commits, including a simulated interruption.
        db.execute("PRAGMA locking_mode=EXCLUSIVE")
        db.execute("BEGIN EXCLUSIVE")
        db.commit()
        for key, job in jobs.items():
            subject = digest(job)
            prefix = (batch, subject, key, job["url"], revision, job["proof_sha256"])

            def log(outcome, status=None, content=None):
                db.execute(
                    "INSERT INTO events VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                    (*prefix, clock.time(), attempt, outcome, status, content),
                )
                results[key] = outcome

            previous = db.execute(
                "SELECT attempt,outcome FROM events WHERE batch=? AND subject=? ORDER BY rowid DESC LIMIT 1",
                (batch, subject),
            ).fetchone()
            attempt = 0
            if previous:
                attempt, outcome = previous
                if outcome not in ("started", "retry"):
                    results[key] = outcome
                    continue
            domain = job["host"]
            cached = db.execute(
                "SELECT hash,etag,modified FROM cache WHERE subject=?", (subject,)
            ).fetchone()
            headers = {}
            if cached:
                if cached[1]:
                    headers["If-None-Match"] = cached[1]
                if cached[2]:
                    headers["If-Modified-Since"] = cached[2]

            while attempt < ATTEMPTS:
                slot = db.execute(
                    "SELECT ready FROM hosts WHERE host=?", (domain,)
                ).fetchone()
                if slot and slot[0] > clock.time():
                    clock.sleep(max(0, slot[0] - clock.time()))
                if (
                    not eligible(job)
                    or preflight(dict(job)) is not True
                    or not eligible(job)
                ):
                    with db:
                        log("blocked")
                    break
                attempt += 1
                with db:
                    db.execute(
                        "INSERT OR REPLACE INTO hosts VALUES (?,?)",
                        (domain, clock.time() + job["interval_seconds"]),
                    )
                    log("started")
                try:
                    response = request(job["url"], dict(headers))
                except (TimeoutError, ConnectionError):
                    response = Reply(0)
                status = response.status
                with db:
                    if status in (0, 408, 429, 500, 502, 503, 504):
                        delay = max(2 ** (attempt - 1), response.retry_after)
                        db.execute(
                            "UPDATE hosts SET ready=max(ready,?) WHERE host=?",
                            (clock.time() + delay, domain),
                        )
                        log("retry" if attempt < ATTEMPTS else "exhausted", status)
                        if attempt < ATTEMPTS:
                            continue
                    elif not eligible(job):
                        log("blocked", status)
                    elif status == 304 and headers:
                        log("unchanged", status, cached[0])
                    elif (
                        status == 200
                        and isinstance(response.body, bytes)
                        and 0 < len(response.body) <= MAX_BYTES
                    ):
                        content = sha256(response.body).hexdigest()
                        added = db.execute(
                            "INSERT OR IGNORE INTO payloads VALUES (?,?)",
                            (content, response.body),
                        ).rowcount
                        db.execute(
                            "INSERT OR REPLACE INTO cache VALUES (?,?,?,?)",
                            (subject, content, response.etag, response.modified),
                        )
                        log("stored" if added else "duplicate", status, content)
                    else:
                        log("rejected", status)
                break
            else:
                with db:
                    log("exhausted")
    return results

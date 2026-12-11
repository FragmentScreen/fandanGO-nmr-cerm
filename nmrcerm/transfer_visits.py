"""Backfill or deposit newly ready CERM visits into ARIA."""

import argparse
from contextlib import closing
import csv
import json
import os
from pathlib import Path
import sqlite3
import sys
from urllib.parse import urlsplit

from fGOaria import AriaClient

from nmrcerm.actions.generate_experiment_metadata import fetch_visit_samples
from nmrcerm.actions.send_metadata import upload_visit


TARGETS = ("LOCAL", "BETA", "LIVE")


def read_visits(path):
    with path.open(newline="", encoding="utf-8") as stream:
        rows = csv.DictReader(stream)
        if rows.fieldnames != ["cerm_visit_id", "aria_visit_id"]:
            raise ValueError("Expected CSV header cerm_visit_id,aria_visit_id")
        visits = {}
        for row in rows:
            try:
                source = int(row["cerm_visit_id"])
                target = int(row["aria_visit_id"])
                if min(source, target) < 1 or None in row:
                    raise ValueError
            except (TypeError, ValueError):
                raise ValueError(f"Invalid visit mapping on CSV line {rows.line_num}") from None
            if source in visits and visits[source] != target:
                raise ValueError(f"CERM visit {source} has multiple ARIA destinations")
            visits[source] = target
        return visits


def read_export(path, visits):
    """Group the canonical bulk export by CERM visit for the selected mappings."""
    with path.open(encoding="utf-8") as stream:
        payload = json.load(stream)
    if not isinstance(payload, dict) or not isinstance(payload.get("samples"), list):
        raise ValueError("Expected a CERM bulk export with a top-level samples list")

    samples_by_visit = {source: [] for source in visits}
    for sample in payload["samples"]:
        vid = sample.get("vid") if isinstance(sample, dict) else None
        if not isinstance(vid, str) or not vid.startswith("PID"):
            continue
        number = vid[3:]
        if number.isascii() and number.isdecimal():
            source = int(number)
            if source in samples_by_visit:
                samples_by_visit[source].append(sample)
    missing = [str(source) for source, samples in samples_by_visit.items() if not samples]
    if missing:
        raise ValueError(f"No samples in the CERM bulk export for visits: {', '.join(missing)}")
    return samples_by_visit


def transfer(visits, state_path, target_mode, endpoint, samples_by_visit=None):
    aria = AriaClient(True)
    failed = False
    logged_in = False
    with closing(sqlite3.connect(state_path)) as db:
        db.execute("""CREATE TABLE IF NOT EXISTS visit_transfer (
            cerm_visit_id INTEGER PRIMARY KEY,
            aria_visit_id INTEGER NOT NULL,
            status TEXT NOT NULL
        )""")
        db.execute("""CREATE TABLE IF NOT EXISTS transfer_destination (
            id INTEGER PRIMARY KEY CHECK (id = 1),
            mode TEXT NOT NULL,
            endpoint TEXT NOT NULL
        )""")
        with db:
            db.execute("BEGIN IMMEDIATE")
            existing = db.execute("SELECT mode, endpoint FROM transfer_destination WHERE id = 1").fetchone()
            if existing is None and db.execute("SELECT 1 FROM visit_transfer LIMIT 1").fetchone():
                raise ValueError(
                    "This ledger has transfers without a recorded ARIA destination. "
                    "Reconcile them and bind the ledger to its original destination before retrying."
                )
            if existing is not None and existing != (target_mode, endpoint):
                raise ValueError("This ledger belongs to another ARIA destination. Use a separate ledger.")
            db.execute("INSERT OR IGNORE INTO transfer_destination VALUES (1, ?, ?)",
                       (target_mode, endpoint))
        for source, target in visits.items():
            previous = db.execute(
                "SELECT aria_visit_id, status FROM visit_transfer WHERE cerm_visit_id = ?",
                (source,),
            ).fetchone()
            if previous:
                if previous == (target, "complete"):
                    print(f"CERM {source} already deposited")
                    continue
                print(f"CERM {source} requires reconciliation (saved destination/status {previous})",
                      file=sys.stderr)
                failed = True
                continue

            try:
                samples = (fetch_visit_samples(str(source)) if samples_by_visit is None
                           else samples_by_visit[source])
                if not logged_in:
                    aria.login()
                    logged_in = True
            except Exception as exc:
                print(f"CERM {source}: preparation failed: {type(exc).__name__}: {exc}",
                      file=sys.stderr)
                failed = True
                continue

            with db:
                claim = db.execute(
                    """INSERT OR IGNORE INTO visit_transfer
                       (cerm_visit_id, aria_visit_id, status) VALUES (?, ?, 'pending')""",
                    (source, target),
                ).rowcount
            if not claim:
                print(f"CERM {source} claimed by another run; check ledger on next run")
                failed = True
                continue

            success, info = upload_visit(aria, target, samples)
            if success and not info["failed_operations"]:
                with db:
                    db.execute("UPDATE visit_transfer SET status = 'complete' WHERE cerm_visit_id = ?",
                               (source,))
                print(f"CERM {source} deposited into ARIA {target_mode} visit {target}")
            else:
                print(f"CERM {source}: upload incomplete; reconcile ARIA {target_mode} visit {target}",
                      file=sys.stderr)
                failed = True
    return int(failed)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path, help="CSV mapping ready CERM visits to ARIA visits")
    parser.add_argument("--export", type=Path, help="Use a CERM bulk JSON snapshot instead of the live API")
    parser.add_argument("--state", type=Path, help="Persistent SQLite ledger shared by all runs")
    parser.add_argument("--apply", action="store_true", help="Create records in the selected ARIA environment")
    args = parser.parse_args()
    try:
        mode = os.getenv("DEV", "").strip().upper()
        if mode and mode not in TARGETS:
            parser.error("Set DEV to LOCAL, BETA, or LIVE")
        visits = read_visits(args.manifest)
        samples_by_visit = read_export(args.export, visits) if args.export else None
        if not args.apply:
            for source, target in visits.items():
                count = "" if samples_by_visit is None else f" ({len(samples_by_visit[source])} samples)"
                print(f"CERM {source} -> ARIA {mode or '(target unspecified)'} {target}{count}")
            return 0
        if args.state is None or not mode:
            parser.error("--apply requires --state and DEV set to LOCAL, BETA, or LIVE")
        endpoint_key = f"ARIA_GQL_{mode}"
        endpoint = os.getenv(endpoint_key, "").strip()
        url = urlsplit(endpoint)
        if mode == "LOCAL":
            if url.scheme not in ("http", "https") or url.hostname not in ("localhost", "127.0.0.1", "::1"):
                parser.error("ARIA_GQL_LOCAL must use a loopback address")
        elif (url.scheme != "https" or not url.hostname
              or (mode == "LIVE" and url.hostname ==
                  urlsplit(os.getenv("ARIA_GQL_BETA", "").strip()).hostname)):
            parser.error(f"Set {endpoint_key} to the HTTPS endpoint for {mode}")
        os.environ["DEV"] = mode
        os.environ[endpoint_key] = endpoint
        if not all(os.getenv(key) for key in ("ARIA_CONNECTION_USERNAME", "ARIA_CONNECTION_PASSWORD")):
            parser.error("Set ARIA_CONNECTION_USERNAME and ARIA_CONNECTION_PASSWORD for unattended login")
        return transfer(visits, args.state, mode, endpoint, samples_by_visit)
    except (OSError, ValueError, sqlite3.Error) as exc:
        print(exc, file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())

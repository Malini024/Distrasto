"""
Break Management CLI for the Trade Settlement & Reconciliation Platform.

Provides ops engineers a terminal tool to:
  - List current open breaks (filtered by severity)
  - Assign an exception to an engineer
  - Resolve an exception with notes

Uses simulated in-memory data when no API endpoint is available (standalone mode),
or connects to a running Exception Management API when --api-url is given.

Usage:
    # Standalone (simulated data)
    python scripts/breaks_cli.py list
    python scripts/breaks_cli.py list --severity HIGH
    python scripts/breaks_cli.py assign <exception-id> <engineer>
    python scripts/breaks_cli.py resolve <exception-id> "Reviewed and corrected."

    # Against live API
    python scripts/breaks_cli.py --api-url http://localhost:8002 list
"""

import argparse
import json
import random
import sys
import uuid
from datetime import datetime, timedelta
from typing import Optional

import httpx

SEVERITY_ORDER = {"CRITICAL": 0, "HIGH": 1, "MEDIUM": 2, "LOW": 3}
SEVERITIES = ["CRITICAL", "HIGH", "MEDIUM", "LOW"]
STATUSES = ["open", "assigned", "resolved", "escalated"]


def _generate_sample_exceptions(count: int = 20) -> list[dict]:
    """Generate sample exception data for standalone mode."""
    exceptions = []
    for i in range(count):
        sev = random.choice(SEVERITIES)
        created = datetime.utcnow() - timedelta(hours=random.randint(1, 72))
        exceptions.append({
            "exception_id": str(uuid.uuid4()),
            "match_id": str(uuid.uuid4()),
            "internal_trade_id": f"TRADE-{i:06d}",
            "external_trade_id": f"TRADE-{i:06d}",
            "severity": sev,
            "reason": random.choice([
                "Price mismatch outside tolerance",
                "Quantity mismatch",
                "Symbol mismatch",
                "Settlement date mismatch",
                "Missing external record",
            ]),
            "status": random.choice(["open", "assigned"]),
            "assigned_to": random.choice([None, "alice", "bob", "carol"]),
            "resolution_notes": None,
            "created_at": created.isoformat() + "Z",
            "resolved_at": None,
        })
    exceptions.sort(key=lambda e: (SEVERITY_ORDER.get(e["severity"], 99), e["created_at"]))
    return exceptions


_sample_store: list[dict] = []


def _get_store(api_url: Optional[str]) -> list[dict]:
    global _sample_store
    if api_url:
        return None  # signal to use API
    if not _sample_store:
        _sample_store = _generate_sample_exceptions()
    return _sample_store


def _print_table(rows: list[dict], fields: list[str], headers: list[str]):
    """Print a simple aligned table."""
    col_widths = []
    for i, field in enumerate(fields):
        max_w = len(headers[i])
        for r in rows:
            val = str(r.get(field, "") or "")
            if len(val) > max_w:
                max_w = min(len(val), 48)
        col_widths.append(max_w)

    sep = " | "
    header_line = sep.join(h.ljust(col_widths[i]) for i, h in enumerate(headers))
    print(header_line)
    print("-" * len(header_line))
    for r in rows:
        cells = []
        for i, field in enumerate(fields):
            raw = str(r.get(field, "") or "")
            if len(raw) > col_widths[i]:
                raw = raw[: col_widths[i] - 3] + "..."
            cells.append(raw.ljust(col_widths[i]))
        print(sep.join(cells))
    print(f"\n  Total: {len(rows)} exceptions")


def cmd_list(args):
    store = _get_store(args.api_url)
    if store is None:
        _list_via_api(args)
        return

    filtered = store
    if args.status:
        filtered = [e for e in filtered if e["status"] == args.status]
    if args.severity:
        filtered = [e for e in filtered if e["severity"].upper() == args.severity.upper()]

    if not filtered:
        print("No exceptions match the current filters.")
        return

    fields = ["exception_id", "severity", "status", "assigned_to", "reason", "created_at"]
    headers = ["EXCEPTION ID", "SEVERITY", "STATUS", "ASSIGNED TO", "REASON", "CREATED AT"]
    _print_table(filtered[: args.limit], fields, headers)


def _list_via_api(args):
    params = {"page_size": args.limit}
    if args.status:
        params["status"] = args.status
    if args.severity:
        params["severity"] = args.severity.lower()

    try:
        resp = httpx.get(f"{args.api_url}/v1/exceptions", params=params, timeout=10)
        resp.raise_for_status()
        data = resp.json()
        items = data.get("items", [])
        if not items:
            print("No exceptions returned from API.")
            return
        fields = ["exception_id", "severity", "status", "assigned_to", "reason", "created_at"]
        headers = ["EXCEPTION ID", "SEVERITY", "STATUS", "ASSIGNED TO", "REASON", "CREATED AT"]
        _print_table(items, fields, headers)
    except Exception as e:
        print(f"API request failed: {e}")
        sys.exit(1)


def cmd_assign(args):
    store = _get_store(args.api_url)
    if store is None:
        _assign_via_api(args)
        return

    for exc in store:
        if exc["exception_id"] == args.exception_id:
            exc["assigned_to"] = args.engineer
            exc["status"] = "assigned"
            print(f"Assigned {args.exception_id[:8]}... to {args.engineer}")
            return
    print(f"Exception {args.exception_id} not found.")


def _assign_via_api(args):
    try:
        resp = httpx.patch(
            f"{args.api_url}/v1/exceptions/{args.exception_id}",
            json={"assigned_to": args.engineer, "status": "assigned"},
            timeout=10,
        )
        resp.raise_for_status()
        print(f"Assigned {args.exception_id[:8]}... to {args.engineer}")
    except Exception as e:
        print(f"API request failed: {e}")
        sys.exit(1)


def cmd_resolve(args):
    store = _get_store(args.api_url)
    if store is None:
        _resolve_via_api(args)
        return

    for exc in store:
        if exc["exception_id"] == args.exception_id:
            exc["status"] = "resolved"
            exc["resolution_notes"] = args.notes
            exc["resolved_at"] = datetime.utcnow().isoformat() + "Z"
            print(f"Resolved {args.exception_id[:8]}...")
            return
    print(f"Exception {args.exception_id} not found.")


def _resolve_via_api(args):
    try:
        resp = httpx.patch(
            f"{args.api_url}/v1/exceptions/{args.exception_id}",
            json={"status": "resolved", "resolution_notes": args.notes},
            timeout=10,
        )
        resp.raise_for_status()
        print(f"Resolved {args.exception_id[:8]}...")
    except Exception as e:
        print(f"API request failed: {e}")
        sys.exit(1)


def main():
    parser = argparse.ArgumentParser(
        description="Break Management CLI — view and resolve settlement exceptions"
    )
    parser.add_argument(
        "--api-url",
        default=None,
        help="Base URL of the Exception Management API (e.g. http://localhost:8002). "
             "Omit for standalone simulated mode.",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    # list
    list_parser = subparsers.add_parser("list", help="List exceptions")
    list_parser.add_argument("--status", default=None, choices=STATUSES, help="Filter by status")
    list_parser.add_argument("--severity", default=None, choices=SEVERITIES, help="Filter by severity")
    list_parser.add_argument("--limit", type=int, default=30, help="Max rows to display")
    list_parser.set_defaults(func=cmd_list)

    # assign
    assign_parser = subparsers.add_parser("assign", help="Assign an exception to an engineer")
    assign_parser.add_argument("exception_id", help="Exception ID")
    assign_parser.add_argument("engineer", help="Engineer name / ID")
    assign_parser.set_defaults(func=cmd_assign)

    # resolve
    resolve_parser = subparsers.add_parser("resolve", help="Resolve an exception with notes")
    resolve_parser.add_argument("exception_id", help="Exception ID")
    resolve_parser.add_argument("notes", help="Resolution notes")
    resolve_parser.set_defaults(func=cmd_resolve)

    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()

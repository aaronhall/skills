#!/usr/bin/env python3
"""Say which live tickets are late, by the clock.

An agent can be busy for hours without finishing anything, so this never asks
whether agents look busy. It reads the wave state file and compares times:

- a ticket: open longer than settings.ticketMinutes (default 120), not counting
  its waitedMinutes
- a step (build, a review, a fix, the slow gate): longer than settings.stepMinutes
  (default 60)
- a review: a FAIL in round 3 or later

A late ticket or step comes up again each time its time doubles. Each line ends
with a key; once the key is in the ticket's `stalls`, that line stays quiet.
Parked and finished tickets are skipped.

Usage:  python3 stall-check.py [--state .pi/wave-state.json]
"""
import argparse
import datetime
import json
import re
import sys

DEFAULT_TICKET = 120
DEFAULT_STEP = 60
INACTIVE_STATUSES = ("parked", "merged", "closed", "archived", "abandoned")


def limit(settings, key, default):
    value = settings.get(key)
    return value if isinstance(value, int) and not isinstance(value, bool) and value > 0 else default


def minutes_since(stamp, now):
    """Whole minutes since an ISO time with a time zone; None if it's unusable or in the future."""
    try:
        then = datetime.datetime.fromisoformat(str(stamp).replace("Z", "+00:00"))
        age = int((now - then).total_seconds() // 60)
    except (ValueError, TypeError):
        return None
    return age if age >= 0 else None


def span(minutes):
    hours, rest = divmod(minutes, 60)
    return f"{hours} h {rest} min" if hours else f"{rest} min"


def late(prefix, age, base, reported):
    """The key to report for this age, or None if it's on time or already reported."""
    if age < base:
        return None
    level = base
    while level * 2 <= age:
        level *= 2
    if any(f"{prefix} {base * 2 ** n}m" in reported for n in range(32) if base * 2 ** n >= level):
        return None
    return f"{prefix} {level}m"


def check(state, now):
    settings = state.get("settings")
    settings = settings if isinstance(settings, dict) else {}
    ticket_limit = limit(settings, "ticketMinutes", DEFAULT_TICKET)
    step_limit = limit(settings, "stepMinutes", DEFAULT_STEP)
    tickets = state.get("tickets")
    lines = []
    for number, ticket in (tickets if isinstance(tickets, dict) else {}).items():
        if not isinstance(ticket, dict) or ticket.get("status") in INACTIVE_STATUSES:
            continue
        reported = ticket.get("stalls")
        reported = reported if isinstance(reported, list) else []
        step = ticket.get("step")
        step = step if isinstance(step, dict) else {}
        name = step.get("name") or "unnamed step"
        age = minutes_since(ticket.get("startedAt"), now)
        step_age = minutes_since(step.get("at"), now)

        missing = [field for field, value in (("startedAt", age), ("step.at", step_age)) if value is None]
        if missing:
            lines.append(f"NO CLOCK #{number}: set {' and '.join(missing)} in the state file "
                         "(UTC, from `date -u +%FT%TZ`, not in the future)")
        if age is not None:
            waited = ticket.get("waitedMinutes")
            waited = waited if isinstance(waited, (int, float)) and not isinstance(waited, bool) else 0
            age = max(0, int(age - waited))
            key = late("ticket", age, ticket_limit, reported)
            if key:
                now_in = f", now in {name} for {span(step_age)}" if step_age is not None else ""
                lines.append(f"STALLED #{number}: open for {span(age)} (limit {ticket_limit} min){now_in}. key: {key}")
        if step_age is not None:
            key = late(f"{name} {step.get('at')}", step_age, step_limit, reported)
            if key:
                lines.append(f"STALLED #{number}: {name} has taken {span(step_age)} (limit {step_limit} min). key: {key}")
        verdicts = ticket.get("verdicts")
        for verdict in verdicts if isinstance(verdicts, list) else []:
            if not isinstance(verdict, dict) or verdict.get("verdict") != "FAIL":
                continue
            tier = re.fullmatch(r"r(\d+)", str(verdict.get("tier")))
            if tier and int(tier[1]) >= 3 and f"{tier[0]} FAIL" not in reported:
                lines.append(f"STALLED #{number}: review {tier[0]} failed. key: {tier[0]} FAIL")
    return lines


def main():
    ap = argparse.ArgumentParser(description="Say which live tickets are late, by the clock.")
    ap.add_argument("--state", default=".pi/wave-state.json")
    args = ap.parse_args()
    try:
        with open(args.state, encoding="utf-8") as fh:
            state = json.load(fh)
    except FileNotFoundError:
        sys.exit(f"stall-check: state file not found: {args.state}")
    except json.JSONDecodeError as exc:
        sys.exit(f"stall-check: invalid JSON in {args.state}: {exc}")
    if not isinstance(state, dict):
        sys.exit(f"stall-check: expected a JSON object in {args.state}")
    print("\n".join(check(state, datetime.datetime.now(datetime.timezone.utc))) or "NO STALLS")


if __name__ == "__main__":
    main()

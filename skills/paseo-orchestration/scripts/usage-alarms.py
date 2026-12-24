#!/usr/bin/env python3
"""Say which usage-limit alarms the orchestrator should set.

Reads the reset times of the Claude and OpenCode Go subscriptions from
`paseo usage ls`, compares them with the alarms recorded in the wave state file
(`usageAlarms`), and prints what to create, keep and delete. It changes nothing:
the orchestrator creates the alarms as one-shot heartbeats and records them.

Usage:  python3 usage-alarms.py [--state .pi/wave-state.json]

An alarm rings 5 minutes after its reset. A short window that reports no reset
time yet (it hasn't been used since the last reset) gets an alarm one window
length from now, so the chain of alarms never breaks.
"""
import argparse
import datetime
import json
import os
import subprocess
import sys

SOURCES = {"claude": "Claude", "opencode-go": "OpenCode Go"}
# The 5-hour windows. OpenCode Go doesn't report a duration for its own.
SHORT_WINDOWS = ("five_hour", "rolling")
SHORT_LENGTH = datetime.timedelta(hours=5)
DELAY = datetime.timedelta(minutes=5)       # after the reset, so the limit has really lifted
TOLERANCE = datetime.timedelta(minutes=3)   # recorded alarms this close to the wanted time are kept
UTC = datetime.timezone.utc
PLAYBOOK = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "orchestrator.md")


def parse_time(text):
    try:
        when = datetime.datetime.fromisoformat(str(text).replace("Z", "+00:00"))
    except ValueError:
        return None
    return when.astimezone(UTC) if when.tzinfo else when.replace(tzinfo=UTC)


def stamp(when):
    return when.strftime("%Y-%m-%dT%H:%MZ")


def round_up(when):
    """Cron has no seconds."""
    whole = when.replace(second=0, microsecond=0)
    return whole if whole == when else whole + datetime.timedelta(minutes=1)


def wanted_alarms(reports, now):
    """{key: ring time} plus notes. Windows of one subscription that reset together share an alarm."""
    alarms, notes, seen = {}, [], set()
    for report in reports:
        source = report.get("sourceId")
        if source not in SOURCES:
            continue
        body = report.get("report") or {}
        if body.get("status") != "available" or not body.get("windows"):
            continue  # expired logins show up as extra rows
        prefix = source
        if source in seen:  # a second account on the same subscription
            prefix = f"{source}@{str(report.get('id', '')).split(':')[-1][:8]}"
        seen.add(source)
        times = set()
        for window in body["windows"]:
            name = window.get("id") or "window"
            reset = parse_time(window.get("resetsAt"))
            if reset is None or reset <= now:
                if name not in SHORT_WINDOWS:
                    notes.append(f"{prefix}/{name}: no reset time reported, no alarm")
                    continue
                reset = now + SHORT_LENGTH
                notes.append(f"{prefix}/{name}: no reset time reported yet, using one window length from now")
            ring = round_up(reset + DELAY)
            if ring in times:
                continue
            times.add(ring)
            alarms[f"{prefix}/{name}"] = ring
    for source, label in SOURCES.items():
        if source not in seen:
            notes.append(f"{label}: no usage data on this host, so no alarm. Tell the human if a lane uses it.")
    return alarms, notes


def plan(wanted, recorded, now):
    """Split into alarms to keep, create, and delete."""
    keep, create, delete = {}, dict(wanted), []
    for key, entry in recorded.items():
        entry = entry if isinstance(entry, dict) else {"id": entry}
        at = parse_time(entry.get("at"))
        if at is None or at > now:  # otherwise it has rung, and a one-shot heartbeat is spent
            if at and key in wanted and entry.get("id") and abs(at - wanted[key]) <= TOLERANCE:
                keep[key] = entry
                del create[key]
            elif entry.get("id"):
                delete.append((key, entry["id"]))
    return keep, create, delete


def prompt(state_path):
    return (f"Usage-limit alarm: a subscription limit has just reset. Follow **Usage limits** in {PLAYBOOK}, step 3 "
            f"(wave state: {os.path.abspath(state_path)}). Read that file in full first if its text isn't in this "
            "conversation.")


def render(keep, create, delete, notes, state_path):
    lines = [f"keep    {key}  rings {entry.get('at')}  id={entry['id']}" for key, entry in keep.items()]
    lines += [f"delete  {key}  id={alarm_id}  (its reset time moved)" for key, alarm_id in delete]
    for key, ring in create.items():
        lines.append(f'create  {key}  cron="{ring.minute} {ring.hour} {ring.day} {ring.month} *"  timezone="UTC"  '
                     f'maxRuns=1  name="usage alarm {key}"  record at={stamp(ring)}')
    lines += [f"note    {note}" for note in notes]
    if create:
        lines += ["", "Prompt for every alarm you create:", prompt(state_path), "",
                  'Then set `usageAlarms` in the wave state file to exactly the kept and created alarms: '
                  '{"<key>": {"id": "<heartbeat id>", "at": "<record at>"}}']
    elif not delete:
        lines.append("Nothing to change.")
    return "\n".join(lines)


def read_usage():
    try:
        done = subprocess.run(["paseo", "usage", "ls", "--json", "--refresh"],
                              capture_output=True, text=True, timeout=90)
    except FileNotFoundError:
        sys.exit("usage-alarms: `paseo` isn't on PATH; tell the human no usage alarms are set")
    except subprocess.TimeoutExpired:
        sys.exit("usage-alarms: `paseo usage ls` took over 90 seconds; run this again")
    try:
        reports = json.loads(done.stdout)
    except json.JSONDecodeError:
        reports = None
    if done.returncode or not isinstance(reports, list):
        sys.exit(f"usage-alarms: `paseo usage ls` failed (exit {done.returncode}): {done.stderr.strip()[:300]}")
    return reports


def main():
    ap = argparse.ArgumentParser(description="Say which usage-limit alarms to set.")
    ap.add_argument("--state", default=".pi/wave-state.json")
    args = ap.parse_args()
    try:
        with open(args.state, encoding="utf-8") as fh:
            recorded = json.load(fh).get("usageAlarms") or {}
    except FileNotFoundError:
        sys.exit(f"usage-alarms: state file not found: {args.state}")
    except (json.JSONDecodeError, AttributeError) as exc:
        sys.exit(f"usage-alarms: can't read {args.state}: {exc}")
    now = datetime.datetime.now(UTC)
    wanted, notes = wanted_alarms(read_usage(), now)
    print(render(*plan(wanted, recorded, now), notes, args.state))


if __name__ == "__main__":
    main()

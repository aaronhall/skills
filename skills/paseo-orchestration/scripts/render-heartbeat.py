#!/usr/bin/env python3
"""Render the wave heartbeat prompt from the orchestrator's wave state file.

The orchestrator playbook says the heartbeat prompt is RENDERED from the wave
state file -- never hand-written, never edited. Rotation = re-run this script,
delete the old heartbeat by its recorded ID, create the new one.

Usage:  python3 render-heartbeat.py [--state .pi/wave-state.json]
        python3 render-heartbeat.py --ids      # live worker + rebase worker agent IDs
        python3 render-heartbeat.py --cron     # cron for settings.heartbeatMinutes (default 30)

--state defaults to .pi/wave-state.json relative to the current directory.
The context warn threshold comes from settings.contextWarnTokens (default 250000).
Context is measured with paseo-ctx-usage.py (same directory), not Paseo's
LastUsage, which doesn't reflect context size.
"""
import argparse
import json
import os
import sys

TICK_SCRIPT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "tick-issue.py")
CTX_SCRIPT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "paseo-ctx-usage.py")
STALL_SCRIPT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "stall-check.py")
PLAYBOOK = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "orchestrator.md")

DEFAULT_CTX_WARN = 250_000
DEFAULT_MINUTES = 30
STALL_MINUTES = 20  # an age, so one sweep can spot a stall however far apart sweeps are
# Lanes the heartbeat doesn't poll (finished, or parked waiting on the human).
INACTIVE_STATUSES = ("parked", "merged", "closed", "archived", "abandoned")


def load(path):
    try:
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    except FileNotFoundError:
        sys.exit(f"render-heartbeat: state file not found: {path}")
    except json.JSONDecodeError as exc:
        sys.exit(f"render-heartbeat: invalid JSON in {path}: {exc}")


def as_dict(value, key="agentId"):
    """Tolerate hand-edited entries: a bare string is treated as an agent ID."""
    if isinstance(value, dict):
        return value
    if isinstance(value, str) and value:
        return {key: value}
    return {}


def live_tickets(state):
    """Tickets with an active lane (not parked or finished)."""
    return [
        (issue, t)
        for issue, t in state.get("tickets", {}).items()
        if t.get("status") not in INACTIVE_STATUSES
    ]


def cron(state):
    """The heartbeat interval as a cron expression."""
    minutes = (state.get("settings") or {}).get("heartbeatMinutes") or DEFAULT_MINUTES
    if not isinstance(minutes, int) or minutes < 1 or 60 % minutes:
        sys.exit(f"render-heartbeat: settings.heartbeatMinutes must divide 60 evenly, got {minutes!r}")
    return "0 * * * *" if minutes == 60 else f"*/{minutes} * * * *"


def render(state, path=".pi/wave-state.json"):
    settings = state.get("settings") or {}
    ctx_warn = settings.get("contextWarnTokens") or DEFAULT_CTX_WARN
    agent_id = os.environ.get("PASEO_AGENT_ID") or "<your own agent ID>"
    wave = state.get("wave", "?")
    base = state.get("baseSha", "?")

    lines = [
        f"Wave heartbeat: {wave} (base {base}). Report ACTIONABLES ONLY.",
        "",
        f"First run `python3 {STALL_SCRIPT} --state {os.path.abspath(path)}`. Every line it "
        "prints except NO STALLS is an actionable, however busy the agents look: follow "
        f"**Stalls** in {PLAYBOOK} now, in this turn.",
        "",
        "Call the Paseo `list_agents` tool ONCE for all agents, with "
        f"labels={{\"paseo.parent-agent-id\": \"{agent_id}\"}} and limit=100, and "
        "read status, updatedAt and attentionReason. If an agent below is "
        "missing from the reply, look it up with query=<its id>. "
        "For each live worker, also run "
        f"`python3 {CTX_SCRIPT} <id> | grep CONTEXT`. Report ONLY if something "
        "needs orchestrator action: status changed to idle/closed/error, an "
        f"attentionReason you haven't handled, CONTEXT tokens above {ctx_warn} (warn-only, never "
        "a stop), CONTEXT unavailable for a pi agent, or updatedAt more than "
        f"{STALL_MINUTES} minutes old (compare with `date -u`) while status is running (possible stall). Always "
        "include the CONTEXT line for each live worker in any report.",
        "If the stall check printed NO STALLS, every live worker is running with a "
        "recent updatedAt, and nothing needs attention, reply with exactly: ALL-QUIET",
        "",
        "Live workers:",
    ]
    for issue, t in live_tickets(state):
        w = as_dict(t.get("worker"))
        lines.append(
            f"- #{issue} {t.get('status')}  agent={w.get('agentId')}  "
            f"model={w.get('model')}  branch={t.get('branch')}"
        )
        revs = as_dict(t.get("reviewers"), key="r1")
        for tier in sorted(revs):
            r = as_dict(revs[tier])
            if r.get("agentId"):
                lines.append(f"    {tier}: agent={r.get('agentId')} model={r.get('model')}")
        rebase = t.get("rebase") if isinstance(t.get("rebase"), dict) else {}
        for role in ("worker", "reviewer"):
            a = as_dict(rebase.get(role))
            if a.get("agentId"):
                lines.append(f"    rebase-{role}: agent={a.get('agentId')} model={a.get('model')}")
    ti = state.get("trackingIssue") or {}
    if ti.get("issue") and settings.get("repo"):
        lines += [
            "",
            "Tracking-issue structure check (read-only): run "
            f"`python3 {TICK_SCRIPT} check --repo {settings['repo']} --issue {ti['issue']} "
            f"--expect-headings {ti.get('headings', 0)} --expect-lanes {ti.get('lanes', 0)}`. "
            "Exit 6 (DRIFT) is an actionable: report it. Never edit the issue body from this sweep.",
        ]
    lines += [
        "",
        "Also report if any ticket's PR exists but its head SHA differs from the "
        "wave state file, or a ticket shows merged upstream but still reads as "
        "live here (state drift).",
        "",
        "Do NOT relay review findings, do NOT read review files. Except as "
        "**Stalls** says, do NOT steer workers and do NOT merge anything: the rest of "
        "this sweep only surfaces drift for the orchestrator to act on.",
    ]
    return "\n".join(lines)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--state", default=".pi/wave-state.json")
    ap.add_argument("--ids", action="store_true", help="print live worker and rebase worker agent IDs only")
    ap.add_argument("--cron", action="store_true", help="print the heartbeat's cron expression only")
    args = ap.parse_args()

    state = load(args.state)

    if args.cron:
        print(cron(state))
        return 0

    if args.ids:
        for _issue, t in live_tickets(state):
            rebase = t.get("rebase") if isinstance(t.get("rebase"), dict) else {}
            for w in (t.get("worker"), rebase.get("worker")):
                agent_id = as_dict(w).get("agentId")
                if agent_id:
                    print(agent_id)
        return 0

    print(render(state, args.state))
    return 0


if __name__ == "__main__":
    sys.exit(main())

#!/usr/bin/env python3
"""Send one message from this agent to another. Every message between roles
goes through here, so delivery and protocol are the same for everyone.

Delivery is always a queued `paseo send` (it waits for the recipient's
running turn to end) with no finish notice: nobody is ever subscribed to
anybody's turns. Paseo attaches this agent's ID as the sender. Queued
messages that reach a busy agent arrive together in its next turn.

Usage:
  send.py --setup <S> --to <target> --kind <KIND>
          (--message <text> | --message-file <path or ->) [--state <F>] [--dry-run]

Targets:
  orchestrator         the wave state file's `owner`
  merger               the wave state file's `mergerId`
  feedback-collector   the one unarchived agent labelled role=feedback-collector
  <agent ID>           a full agent UUID

Kinds:
  HANDOFF       finished work for the recipient (to the orchestrator, or a
                lane to the merger, or a merge review to the merger)
  NEEDS_HUMAN   only to the orchestrator
  REPORT        a status line (the merger's CI results, wave merged)
  QUESTION      the recipient answers with ANSWER; end your turn after sending
  ANSWER        the reply to a QUESTION, to the agent that asked
  RELAY         only from the orchestrator: Aaron's answer to a NEEDS_HUMAN
  RETRY         only from the orchestrator: your last turn hit a provider
                error; carry on where you stopped
  FEEDBACK      only to the feedback collector, and the only kind it takes

A lead's own helpers (scout, implementer) don't use this for their results:
the lead hears their final response. They may send FEEDBACK.

stdout: one line saying what was sent and what to do next.
Exit codes: 0 sent (or --dry-run printed), 2 bad input, 3 setup or state
file unreadable, 5 Paseo failed or the recipient can't be found.
"""
import argparse
import json
import os
import re
import subprocess
import sys

KINDS = ("HANDOFF", "NEEDS_HUMAN", "REPORT", "QUESTION", "ANSWER", "RELAY", "RETRY", "FEEDBACK")
HELPER_ROLES = ("scout", "implementer")
STATE_TARGETS = {"orchestrator": "owner", "merger": "mergerId"}
UUID = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$")
SCRIPT = os.path.abspath(__file__)
PASEO_TIMEOUT = 60


class Refuse(Exception):
    """Bad input: exit 2."""


class SetupError(Exception):
    """Setup or state file unreadable: exit 3."""


class PaseoFailed(Exception):
    """Paseo failed, or the recipient doesn't exist or is archived: exit 5."""


def paseo(args, env=None):
    """Run `paseo <args>` and return stdout. Tests replace this."""
    try:
        proc = subprocess.run(["paseo", *args], capture_output=True, text=True,
                              timeout=PASEO_TIMEOUT, env=env)
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise PaseoFailed(f"paseo {args[0]}: {exc}")
    if proc.returncode != 0:
        detail = (proc.stderr or proc.stdout).strip()[:300]
        raise PaseoFailed(f"paseo {args[0]}: exit {proc.returncode}: {detail}")
    return proc.stdout


def read_json(path, what):
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError) as exc:
        raise SetupError(f"can't read {what} {path}: {exc}")
    if not isinstance(data, dict):
        raise SetupError(f"{what} {path} isn't a JSON object")
    return data


def list_agents():
    """Every agent on this host, archived and background included, keyed by ID."""
    out = paseo(["ls", "--json", "-a", "-g"])
    try:
        rows = json.loads(out)
    except ValueError as exc:
        raise PaseoFailed(f"paseo ls: bad JSON: {exc}")
    if not isinstance(rows, list):
        raise PaseoFailed("paseo ls: expected a JSON list")
    agents = {}
    for row in rows:
        if isinstance(row, dict) and isinstance(row.get("id"), str):
            labels = row.get("labels") if isinstance(row.get("labels"), dict) else {}
            agents[row["id"]] = {"labels": labels, "archived": row.get("archivedAt") is not None}
    return agents


def resolve_target(to, state, agents):
    """The recipient's agent ID."""
    if to in STATE_TARGETS:
        key = STATE_TARGETS[to]
        target = state.get(key)
        if not isinstance(target, str) or not target:
            raise SetupError(f"the wave state file has no `{key}`")
    elif to == "feedback-collector":
        live = [aid for aid, a in agents.items()
                if a["labels"].get("role") == "feedback-collector" and not a["archived"]]
        if len(live) != 1:
            raise PaseoFailed(f"expected one live agent labelled role=feedback-collector, found {len(live)}")
        return live[0]
    elif UUID.match(to):
        target = to
    else:
        raise Refuse(f"--to must be orchestrator, merger, feedback-collector or a full agent ID, got {to!r}")
    if target not in agents:
        raise PaseoFailed(f"no agent {target}")
    if agents[target]["archived"]:
        raise PaseoFailed(f"agent {target} is archived")
    return target


def check_rules(kind, to, sender, sender_role, owner):
    if kind == "FEEDBACK" and to != "feedback-collector":
        raise Refuse("FEEDBACK goes only to the feedback collector (--to feedback-collector)")
    if to == "feedback-collector" and kind != "FEEDBACK":
        raise Refuse("the feedback collector takes only FEEDBACK")
    if kind == "NEEDS_HUMAN" and to != "orchestrator":
        raise Refuse("NEEDS_HUMAN goes only to the orchestrator (--to orchestrator)")
    if kind in ("RELAY", "RETRY") and sender != owner:
        raise Refuse(f"only the orchestrator (the wave state's owner) sends {kind}")
    if sender_role in HELPER_ROLES and kind != "FEEDBACK":
        raise Refuse(f"a {sender_role} reports to its lead in its final response; only FEEDBACK goes through here")


def compose(kind, body, sender, sender_labels, setup_path):
    role = sender_labels.get("role") or "agent"
    issue = sender_labels.get("issue")
    who = f"{role} (#{issue})" if issue else role
    head = f"[paseo-orchestration] {kind} from {who} `{sender}`"
    if kind == "RELAY":
        head += ": Aaron's answer to your NEEDS_HUMAN"
    elif kind == "RETRY":
        head += ": your last turn hit a provider error. Carry on where you stopped"
    parts = [head, body.strip()]
    if kind == "QUESTION":
        parts.append(
            "Answer only; change nothing because of this question. Reply with:\n"
            f"`{SCRIPT} --setup {setup_path} --to {sender} --kind ANSWER --message '<answer>'`\n"
            "then end your turn.")
    return "\n\n".join(parts)


def next_step(kind, target):
    if kind in ("HANDOFF", "NEEDS_HUMAN"):
        return f"sent {kind} to {target}. End your turn now."
    if kind == "QUESTION":
        return f"sent QUESTION to {target}. End your turn now; the answer arrives as a new message."
    return f"sent {kind} to {target}."


def read_body(a):
    if a.message is not None:
        body = a.message
    else:
        try:
            if a.message_file == "-":
                body = sys.stdin.read()
            else:
                with open(a.message_file, encoding="utf-8") as f:
                    body = f.read()
        except OSError as exc:
            raise Refuse(f"can't read --message-file {a.message_file}: {exc}")
    if not body.strip():
        raise Refuse("the message is empty")
    return body


def parse(argv):
    p = argparse.ArgumentParser(prog="send.py", description="Send one message to another agent.")
    p.add_argument("--setup", required=True, help="setup file")
    p.add_argument("--state", help="wave state file (default: wave-state.json next to the setup file)")
    p.add_argument("--to", required=True, help="orchestrator, merger, feedback-collector, or a full agent ID")
    p.add_argument("--kind", required=True, choices=KINDS)
    body = p.add_mutually_exclusive_group(required=True)
    body.add_argument("--message", help="the message text")
    body.add_argument("--message-file", help="a UTF-8 file with the message, or - for stdin")
    p.add_argument("--dry-run", action="store_true", help="print the message and the paseo command; send nothing")
    return p.parse_args(argv)


def run(a):
    sender = (os.environ.get("PASEO_AGENT_ID") or "").strip()
    if not sender:
        raise Refuse("no $PASEO_AGENT_ID: send.py runs inside a Paseo agent")
    setup_path = os.path.abspath(a.setup)
    read_json(setup_path, "setup file")
    state_path = os.path.abspath(a.state or os.path.join(os.path.dirname(setup_path), "wave-state.json"))
    state = read_json(state_path, "state file")
    owner = state.get("owner")
    body = read_body(a)
    agents = list_agents()
    sender_labels = agents.get(sender, {}).get("labels", {})
    check_rules(a.kind, a.to, sender, sender_labels.get("role"), owner)
    target = resolve_target(a.to, state, agents)
    if target == sender:
        raise Refuse("that's you")
    prompt = compose(a.kind, body, sender, sender_labels, setup_path)
    # PASEO_AGENT_ID stays in the environment so Paseo names this agent as the
    # sender. `paseo send` never subscribes the sender to finish notices.
    argv = ["send", target, "--behavior", "queue", "--no-wait", "--prompt", prompt]
    if a.dry_run:
        print(json.dumps({"paseo": argv}, indent=2))
        return 0
    paseo(argv, env=dict(os.environ))
    print(next_step(a.kind, target))
    return 0


def main(argv=None):
    a = parse(sys.argv[1:] if argv is None else argv)
    try:
        return run(a)
    except Refuse as exc:
        print(f"send.py: {exc}", file=sys.stderr)
        return 2
    except SetupError as exc:
        print(f"send.py: {exc}", file=sys.stderr)
        return 3
    except PaseoFailed as exc:
        print(f"send.py: {exc}", file=sys.stderr)
        return 5


if __name__ == "__main__":
    sys.exit(main())

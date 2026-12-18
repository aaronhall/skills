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
  feedback-collector   the wave state file's `feedbackCollectorId`
  <agent ID>           a full agent UUID

Kinds, and who sends each to whom (any other pairing is refused):
  HANDOFF       finished work: scoper, lead or reviewer -> orchestrator;
                orchestrator (a lane) or merge reviewer -> merger
  NEEDS_HUMAN   scoper, lead, reviewer or merger -> orchestrator
  REPORT        a status line: merger -> orchestrator (CI results, wave
                merged); orchestrator -> anyone (a test run's result line)
  QUESTION      merger or merge reviewer -> lead, which replies with ANSWER;
                end your turn after sending
  ANSWER        lead -> the merger or merge reviewer that asked
  RELAY         orchestrator -> anyone: Aaron's answer to a NEEDS_HUMAN
  RETRY         orchestrator -> anyone: your last turn hit a provider
                error; carry on where you stopped
  FEEDBACK      anyone -> feedback collector, the only kind it takes

Roles: the wave state file's `owner` is the orchestrator. Every other agent
is known by its `role` label, which spawn_args.py sets. Scouts and
implementers report to their spawner in their final response, so they send
only FEEDBACK. An agent labelled orchestrator that isn't the owner is a
retired one (a message would revive it): it neither sends nor receives.

A message is at most 64 KiB of UTF-8 with no NUL bytes: send a long text's
file path instead.

stdout: one line saying what was sent and what to do next.
Exit codes: 0 sent (or --dry-run printed), 2 bad input (a refused pairing
included), 3 setup or state file unreadable, or this agent isn't one of
the run's (neither the state's owner nor labelled with a role), 5 Paseo
failed or the recipient can't be found.
"""
import argparse
import json
import os
import re
import shlex
import subprocess
import sys

KINDS = ("HANDOFF", "NEEDS_HUMAN", "REPORT", "QUESTION", "ANSWER", "RELAY", "RETRY", "FEEDBACK")
HELPER_ROLES = ("scout", "implementer")
ROLES = ("orchestrator", "scoper", "lead", "reviewer", "merger", "merge-reviewer",
         "feedback-collector", *HELPER_ROLES)
# kind -> {sender role: recipient roles}. A pairing not listed is refused.
ROUTES = {
    "HANDOFF": {"scoper": ("orchestrator",), "lead": ("orchestrator",), "reviewer": ("orchestrator",),
                "orchestrator": ("merger",), "merge-reviewer": ("merger",)},
    "NEEDS_HUMAN": dict.fromkeys(("scoper", "lead", "reviewer", "merger"), ("orchestrator",)),
    "REPORT": {"merger": ("orchestrator",), "orchestrator": ROLES},
    "QUESTION": dict.fromkeys(("merger", "merge-reviewer"), ("lead",)),
    "ANSWER": {"lead": ("merger", "merge-reviewer")},
    "RELAY": {"orchestrator": ROLES},
    "RETRY": {"orchestrator": ROLES},
    "FEEDBACK": dict.fromkeys(ROLES, ("feedback-collector",)),
}
STATE_TARGETS = {"orchestrator": "owner", "merger": "mergerId", "feedback-collector": "feedbackCollectorId"}
UUID = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$")
SCRIPT = os.path.abspath(__file__)
PASEO_TIMEOUT = 60
MAX_MESSAGE = 64 * 1024  # bytes; Linux caps one argv string at 128 KiB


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
    elif UUID.match(to):
        target = to
    else:
        raise Refuse(f"--to must be orchestrator, merger, feedback-collector or a full agent ID, got {to!r}")
    if target not in agents:
        raise PaseoFailed(f"no agent {target}")
    if agents[target]["archived"]:
        raise PaseoFailed(f"agent {target} is archived")
    return target


def role_of(aid, state, agents):
    """The agent's role: the state's owner is the orchestrator, anyone else has a role label.
    None for an agent that is neither, or a retired orchestrator."""
    if aid == state.get("owner"):
        return "orchestrator"
    role = agents.get(aid, {}).get("labels", {}).get("role")
    return role if role in ROLES and role != "orchestrator" else None


def a_or_an(role):
    return ("an " if role[0] in "aeiou" else "a ") + role


def check_route(kind, sender_role, recipient_role):
    if sender_role in HELPER_ROLES and kind != "FEEDBACK":
        raise Refuse(f"{a_or_an(sender_role)} reports to its spawner in its final response; "
                     "only FEEDBACK goes through here")
    allowed = ROUTES[kind].get(sender_role)
    if allowed is None:
        raise Refuse(f"{a_or_an(sender_role)} doesn't send {kind}")
    if recipient_role not in allowed:
        raise Refuse(f"{kind} from {a_or_an(sender_role)} goes only to the {' or '.join(allowed)}, "
                     f"not to the {recipient_role}")


def compose(kind, body, sender, role, issue, setup_path, state_path):
    who = f"{role} (#{issue})" if issue else role
    head = f"[paseo-orchestration] {kind} from {who} `{sender}`"
    if kind == "RELAY":
        head += ": Aaron's answer to your NEEDS_HUMAN"
    elif kind == "RETRY":
        head += ": your last turn hit a provider error. Carry on where you stopped"
    parts = [head, body.strip()]
    if kind == "QUESTION":
        cmd = shlex.join([SCRIPT, "--setup", setup_path, "--state", state_path, "--to", sender, "--kind", "ANSWER"])
        parts.append(
            "Answer only; change nothing because of this question. Reply with:\n"
            f"`{cmd} --message '<answer>'`\n"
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
        except (OSError, UnicodeDecodeError) as exc:
            raise Refuse(f"can't read --message-file {a.message_file}: {exc}")
    if not body.strip():
        raise Refuse("the message is empty")
    if "\0" in body:
        raise Refuse("the message has a NUL byte")
    if len(body.encode("utf-8", "replace")) > MAX_MESSAGE:
        raise Refuse(f"the message is over {MAX_MESSAGE // 1024} KiB: send a file path instead")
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
    body = read_body(a)
    agents = list_agents()
    sender_role = role_of(sender, state, agents)
    if sender_role is None:
        raise SetupError(f"you ({sender}) aren't one of this run's agents: neither the state file's `owner` "
                         "nor labelled with a role (a retired orchestrator counts as neither)")
    target = resolve_target(a.to, state, agents)
    if target == sender:
        raise Refuse("that's you")
    recipient_role = a.to if a.to in STATE_TARGETS else role_of(target, state, agents)
    if recipient_role is None:
        raise Refuse(f"agent {target} isn't one of this run's agents (no role label, or a retired orchestrator)")
    check_route(a.kind, sender_role, recipient_role)
    issue = agents[sender]["labels"].get("issue") if sender in agents else None
    prompt = compose(a.kind, body, sender, sender_role, issue, setup_path, state_path)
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


if __name__ == "__main__":  # pragma: no cover  (entry point; tests call main())
    sys.exit(main())

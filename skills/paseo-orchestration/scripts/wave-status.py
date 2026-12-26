#!/usr/bin/env python3
"""Print the live part of the orchestrator's wave state file.

The state file collects history (finished tickets, old review rounds, ad-hoc
notes) and can grow past 100 KB. This prints what the orchestrator needs to act:
settings, human rulings, live and parked tickets with their latest verdict, and
finished tickets by number only. Whatever it leaves out or shortens is named in
the output with its size, so nothing disappears silently.

Usage:  python3 wave-status.py [--state .pi/wave-state.json]
        python3 wave-status.py --ticket 45     # one ticket in full
        python3 wave-status.py --archive       # move finished tickets to history

--archive appends finished tickets to wave-history.jsonl beside the state file,
then removes them from the state file.
"""
import argparse
import datetime
import json
import os
import sys
import tempfile

FINISHED = ("merged", "closed", "archived", "abandoned")
KNOWN_TOP = ("settings", "wave", "baseSha", "heartbeatId", "usageAlarms", "humanRulings", "trackingIssue", "tickets")
KNOWN_TICKET = ("issue", "title", "branch", "workspaceId", "package", "packageOverrides", "worker",
                "reviewers", "rebase", "pr", "headSha", "baseSha", "status", "verdicts", "openQuestions", "extraPaths",
                "slowGate", "startedAt", "waitedMinutes", "step", "stalls")
PLAYBOOK = ("orchestrator.md", "models.md", "packages.md")
SKILL_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MAX_VALUE = 600       # characters shown of one setting, override or verdict
MAX_RULINGS = 8_000   # characters of human rulings shown, newest kept


def compact(value):
    return value if isinstance(value, str) else json.dumps(value, ensure_ascii=False, separators=(",", ":"))


def short(value, limit=MAX_VALUE):
    text = compact(value)
    if len(text) <= limit:
        return text
    return f"{text[:limit]}… [shortened, {len(text)} chars in the file]"


def as_dict(value):
    """Tolerate hand-edited entries: a bare string is treated as an agent ID."""
    if isinstance(value, dict):
        return value
    return {"agentId": value} if isinstance(value, str) and value else {}


def is_finished(ticket):
    return isinstance(ticket, dict) and ticket.get("status") in FINISHED


def agent_line(role, value):
    agent = as_dict(value)
    if not agent.get("agentId"):
        return None
    model = " ".join(str(agent[k]) for k in ("model", "thinking") if agent.get(k))
    return f"    {role}: {agent['agentId']} {model}".rstrip()


def round_key(name):
    digits = "".join(c for c in name if c.isdigit())
    return (int(digits) if digits else 0, name)


def ticket_lines(number, ticket):
    if not isinstance(ticket, dict):
        return [f"- #{number}: {short(ticket)}"]
    lines = [f"- #{number} [{ticket.get('status') or 'no status'}] {ticket.get('title') or ''}".rstrip()]
    facts = [f"{k}={ticket[k]}" for k in ("branch", "workspaceId", "pr", "headSha", "baseSha", "package") if ticket.get(k)]
    if facts:
        lines.append("    " + "  ".join(facts))
    if ticket.get("packageOverrides"):
        lines.append(f"    packageOverrides: {short(ticket['packageOverrides'])}")
    if ticket.get("extraPaths"):  # never shortened: checked before granting the same files again
        lines.append(f"    extraPaths: {compact(ticket['extraPaths'])}")
    if ticket.get("slowGate"):
        lines.append(f"    slowGate: {short(ticket['slowGate'])}")
    clock = [f"{k}={compact(ticket[k])}" for k in ("startedAt", "waitedMinutes", "step", "stalls") if ticket.get(k)]
    if clock:
        lines.append("    clock: " + "  ".join(clock))
    lines.append(agent_line("worker", ticket.get("worker")))

    reviewers = ticket.get("reviewers")
    reviewers = reviewers if isinstance(reviewers, dict) else {"r1": reviewers}
    live = [k for k in sorted(reviewers, key=round_key) if as_dict(reviewers[k]).get("agentId")]
    if live:
        lines.append(agent_line(f"reviewer {live[-1]}", reviewers[live[-1]]))

    rebase = ticket.get("rebase")
    if isinstance(rebase, dict):
        facts = [f"{k}={rebase[k]}" for k in ("kind", "oldBase", "oldHead", "newHead")
                 if rebase.get(k) and rebase[k] != "clean|conflicted"]
        if facts:
            lines.append("    rebase: " + "  ".join(facts))
        lines += [agent_line(f"rebase {role}", rebase.get(role)) for role in ("worker", "reviewer")]

    verdicts = ticket.get("verdicts")
    if isinstance(verdicts, list) and verdicts:
        lines.append(f"    latest verdict ({len(verdicts)} so far): {short(verdicts[-1])}")
    elif verdicts:
        lines.append(f"    verdicts: {short(verdicts)}")

    questions = ticket.get("openQuestions")
    questions = questions if isinstance(questions, list) else [questions]
    for question in filter(None, questions):  # never shortened: the human answers these
        lines.append(f"    WAITING ON THE HUMAN: {compact(question)}")

    extra = [f"{k} ({len(compact(v))} chars)" for k, v in ticket.items() if k not in KNOWN_TICKET and v]
    if extra:
        lines.append(f"    not shown: {', '.join(extra)}")
    return [line for line in lines if line]


def ruling_lines(rulings):
    if not isinstance(rulings, list):
        rulings = [rulings] if rulings else []
    shown, used = [], 0
    for ruling in reversed(rulings):
        text = compact(ruling)
        if shown and used + len(text) > MAX_RULINGS:
            break
        shown.append(f"- {text}")
        used += len(text)
    lines = list(reversed(shown))
    if len(shown) < len(rulings):
        lines.insert(0, f"- [{len(rulings) - len(shown)} older rulings not shown: read `humanRulings` in the "
                        "file before you decide anything they might cover]")
    return lines


def render(state, path):
    size = os.path.getsize(path)
    changed = datetime.datetime.fromtimestamp(os.path.getmtime(path)).strftime("%Y-%m-%d %H:%M")
    tickets = state.get("tickets")
    tickets = tickets if isinstance(tickets, dict) else {}
    done = {n: t for n, t in tickets.items() if is_finished(t)}
    active = {n: t for n, t in tickets.items() if n not in done}

    lines = [f"Wave state: {os.path.abspath(path)} ({size / 1000:.1f} KB, last changed {changed})",
             f"wave={state.get('wave')}  baseSha={state.get('baseSha')}  heartbeatId={state.get('heartbeatId')}",
             f"trackingIssue={compact(state.get('trackingIssue'))}",
             f"usageAlarms={compact(state.get('usageAlarms') or 'none set')}", "", "Settings:"]
    settings = state.get("settings")
    if isinstance(settings, dict):
        lines += [f"- {k}: {short(v)}" for k, v in settings.items() if v not in ("", None, [], {})]
    elif settings:
        lines.append(f"- {short(settings)}")
    lines += ["", "Human rulings (still in force):"] + (ruling_lines(state.get("humanRulings")) or ["- none"])
    lines += ["", f"Live and parked tickets ({len(active)}):"]
    for number, ticket in active.items():
        lines += ticket_lines(number, ticket)
    if done:
        lines += ["", f"Finished ({len(done)}, {len(compact(done)) / 1000:.1f} KB, move out with --archive): "
                  + " ".join(f"#{n}" for n in done)]
    extra = [f"{k} ({len(compact(v))} chars)" for k, v in state.items() if k not in KNOWN_TOP and v]
    if extra:
        lines += ["", f"Other keys, not shown: {', '.join(extra)}"]
    lines += ["", "Route, never rule: questions about the work go back to the worker or on to the human, word for word, "
              "without your view (orchestrator.md, Decisions)."]
    lines += ["This is the state, not the rules. If your context was compacted since you last read them, read "
              f"these in full before you act: {', '.join(os.path.join(SKILL_DIR, f) for f in PLAYBOOK)}"]
    return "\n".join(lines)


def archive(state, path):
    """Append finished tickets to the history file, then drop them from the state file."""
    tickets = state.get("tickets")
    done = {n: t for n, t in tickets.items() if is_finished(t)} if isinstance(tickets, dict) else {}
    if not done:
        return "wave-status: no finished tickets to archive"
    path = os.path.realpath(path)
    folder = os.path.dirname(path)
    history = os.path.join(folder, "wave-history.jsonl")
    now = datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")
    # History first: a crash between the two writes duplicates entries, never loses them.
    with open(history, "a", encoding="utf-8") as fh:
        for number, ticket in done.items():
            fh.write(json.dumps({"archivedAt": now, "wave": state.get("wave"), "issue": number, "ticket": ticket},
                                ensure_ascii=False) + "\n")
        fh.flush()
        os.fsync(fh.fileno())
    state = {**state, "tickets": {n: t for n, t in tickets.items() if n not in done}}
    before = os.path.getsize(path)
    fd, temp = tempfile.mkstemp(dir=folder, prefix=".wave-state-")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(state, fh, indent=2, ensure_ascii=False)
            fh.write("\n")
        os.chmod(temp, os.stat(path).st_mode & 0o777)
        os.replace(temp, path)
    except BaseException:
        os.unlink(temp)
        raise
    return (f"wave-status: moved {len(done)} finished tickets to {history} "
            f"({before / 1000:.1f} KB -> {os.path.getsize(path) / 1000:.1f} KB)")


def main():
    ap = argparse.ArgumentParser(description="Print the live part of the wave state file.")
    ap.add_argument("--state", default=".pi/wave-state.json")
    group = ap.add_mutually_exclusive_group()
    group.add_argument("--ticket", help="print one ticket in full")
    group.add_argument("--archive", action="store_true", help="move finished tickets to wave-history.jsonl")
    args = ap.parse_args()
    try:
        with open(args.state, encoding="utf-8") as fh:
            state = json.load(fh)
    except FileNotFoundError:
        sys.exit(f"wave-status: state file not found: {args.state}")
    except json.JSONDecodeError as exc:
        sys.exit(f"wave-status: invalid JSON in {args.state}: {exc}")
    if not isinstance(state, dict):
        sys.exit(f"wave-status: expected a JSON object in {args.state}")

    if args.ticket:
        number = args.ticket.lstrip("#")
        ticket = (state.get("tickets") or {}).get(number)
        if ticket is None:
            sys.exit(f"wave-status: no ticket #{number} in {args.state} (finished ones may be in wave-history.jsonl)")
        print(json.dumps(ticket, indent=2, ensure_ascii=False))
    elif args.archive:
        print(archive(state, args.state))
    else:
        print(render(state, args.state))


if __name__ == "__main__":
    main()

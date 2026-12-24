#!/usr/bin/env python3
"""Report a Paseo agent's current context size.

Paseo's own LastUsage can't be used for this: InputTokens counts only
uncached input, and CachedTokens is summed over every request in the turn.
The real context size is the usage of the agent's LAST request, which lives in
the harness session log.

Lookup: Paseo agent record ($PASEO_HOME/agents/**/<agentId>.json)
  -> persistence.nativeHandle (the pi session .jsonl)
  -> totalTokens of the last usage entry
  -> context window from pi's models store ($PI_CODING_AGENT_DIR/models-store.json).

Limits: pi-harness agents on this host only. Reads Paseo's and pi's on-disk
formats, which are internal and may change on upgrade.

Usage:  python3 paseo-ctx-usage.py <full-agent-uuid> | grep CONTEXT
        (defaults to $PASEO_AGENT_ID, i.e. the calling agent)
Output: CONTEXT: <tokens> / <window> = <pct>%   (or CONTEXT: unavailable (<reason>))
"""
import json
import os
import pathlib
import sys
from typing import NoReturn

PASEO_HOME = pathlib.Path(os.environ.get("PASEO_HOME") or os.path.expanduser("~/.paseo"))
PI_AGENT_DIR = pathlib.Path(os.environ.get("PI_CODING_AGENT_DIR") or os.path.expanduser("~/.pi/agent"))

# pi-bare is pi without the AGENTS.md files; its sessions are stored the same way.
PI_HARNESSES = ("pi", "pi-bare")


def unavailable(reason, code=1) -> NoReturn:
    print(f"CONTEXT: unavailable ({reason})")
    sys.exit(code)


def last_usage(session_file):
    last = None
    with open(session_file, encoding="utf-8", errors="replace") as fh:
        for line in fh:
            try:
                o = json.loads(line)
            except ValueError:
                continue
            if not isinstance(o, dict):
                continue
            msg = o.get("message")
            if not isinstance(msg, dict):
                msg = {}
            u = o.get("usage")
            if not isinstance(u, dict):
                u = msg.get("usage")
            if isinstance(u, dict) and "totalTokens" in u:
                last = u
    return last


def context_window(model):
    if not model or "/" not in model:
        return None
    prov, mid = model.split("/", 1)
    try:
        store = json.loads((PI_AGENT_DIR / "models-store.json").read_text())
    except (OSError, ValueError):
        return None
    for m in store.get(prov, {}).get("models", []):
        if m.get("id") == mid:
            return m.get("contextWindow")
    return None


def main():
    agent_id = sys.argv[1] if len(sys.argv) > 1 else os.environ.get("PASEO_AGENT_ID", "")
    if not agent_id:
        unavailable("need an agent id argument or PASEO_AGENT_ID")

    matches = list((PASEO_HOME / "agents").rglob(f"{agent_id}.json"))
    if not matches:
        unavailable(f"agent {agent_id} not found under {PASEO_HOME}/agents (full UUID required)")
    adata = json.loads(matches[0].read_text())

    provider = adata.get("provider")
    model = adata.get("config", {}).get("model") or adata.get("runtimeInfo", {}).get("model")
    sess_file = adata.get("persistence", {}).get("nativeHandle")
    print(f"agent: {adata.get('id')} title={adata.get('title')}")
    print(f"harness: {provider}  model: {model}")
    print(f"session: {sess_file}")

    if provider not in PI_HARNESSES:
        unavailable(f"harness {provider!r} not supported, pi only")
    if not sess_file or not os.path.isfile(sess_file):
        unavailable("session file missing")

    usage = last_usage(sess_file)
    if not usage:
        unavailable("no usage recorded yet")
    tokens = usage["totalTokens"]

    ctx = context_window(model)
    if ctx:
        print(f"contextWindow: {ctx}")
        print(f"CONTEXT: {tokens} / {ctx} = {tokens / ctx * 100:.2f}%")
    else:
        print(f"CONTEXT: {tokens} / unknown window")
    return 0


if __name__ == "__main__":
    sys.exit(main())

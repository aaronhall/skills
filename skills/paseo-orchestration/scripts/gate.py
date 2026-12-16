#!/usr/bin/env python3
"""Run a project gate in the background, so a long suite never ends an agent's turn.

Status: stub. To be written (v2 planning R9, C4). Spec:

Usage:
  gate.py start --setup <setup.json> --lane <N> --gate fast|slow [--worktree <path>]
  gate.py wait  --id <run-id> [--max-seconds 540]
  gate.py status --id <run-id>
  gate.py teardown --setup <setup.json> --lane <N> [--worktree <path>]

- `start` launches the gate command from the setup file (`gates.fast` or
  `gates.slow`), detached, and prints a run ID and log path at once.
- Every run gets a new log file; never reuse one (a reused log nearly
  produced a false green in cobrowser).
- Slow gates take a host-wide lock unless the setup says parallel slow
  gates are safe, so parallel lanes take turns. A queued run counts as
  running.
- `wait` blocks for at most --max-seconds (always under Claude's
  10-minute tool-call cap) and prints status: queued, running, passed or
  failed, with the exit code, pass counts when parseable, and the log path.
  Exit 0 passed, 1 failed, 75 still running (call `wait` again).
- `teardown` runs the setup's teardown command and prints the cleanup
  evidence the setup names (resource counts before and after).
- Check every write and state change, like tick-issue.py does.
"""
import sys

if __name__ == "__main__":
    sys.exit("gate.py: not implemented yet")

#!/usr/bin/env python3
"""Watch a run without waking the orchestrator's model for nothing.

Status: stub. To be written (v2 planning R2, C4). Replaces the 5-minute
model heartbeat: in cobrowser, 85 of 89 heartbeat wake-ups found nothing to
do. Spec:

- Read the state file. For each live agent: Paseo status, updatedAt and
  pending permissions. For each lane: git state in its worktree (head,
  uncommitted count, rebase in progress). Plus `paseo usage --json`
  (select by sourceId with summary: true).
- Wake the orchestrator only when something needs it: an agent finished,
  errored or needs permission and no notice arrived (always the case for
  the merger, whose turns the orchestrator doesn't listen to); no change
  across two
  polls (a possible stall); usage projected to cross the pause threshold
  before the next poll.
- Open question: whether Paseo can run a scheduled command without a model
  turn. If it can't, the fallback is a schedule whose tiny prompt runs
  this script and ends the turn at once when it prints nothing.
"""
import sys

if __name__ == "__main__":
    sys.exit("poll.py: not implemented yet")

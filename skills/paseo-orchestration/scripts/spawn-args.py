#!/usr/bin/env python3
"""Render a role's mechanical spawn message and Paseo arguments.

Status: stub. To be written (v2 planning R10). Used by the orchestrator, and
by any role that spawns helpers. Spec:

Usage:
  spawn-args.py --setup <setup.json> --role <role> --issue <N>
                [--round <n>] [--review-file <path>] [--notes <path>]
                [--wave-branch <name>] [--ci-failed <sha>]
                [--issues <N,N,...>] [--merge-log <path>] [--workspace <id>]
  spawn-args.py handoff --setup <setup.json> --merger <agentId> --issue <N>
                --pr <n> --head <sha> --lead <agentId> [--last] [--parked <N,...>]

- Prints JSON with `create_agent` arguments: title (`<N> <role> r<n>`),
  labels (`issue`, `role`, `round`), provider, settings
  (`thinkingOptionId`, and `modeId` only when the harness has modes) from
  the role's entry under `package` in the setup file, workspaceId, and
  initialPrompt.
- initialPrompt is mechanical and nothing else:
  "Read <skillDir>/roles/common.md and <skillDir>/roles/<role>.md and
  follow them. Issue #<N> in <owner/name>. Setup: <setup path>." plus one
  line per extra the role needs (roles/orchestrator.md, Spawning).
- For a first-round lead, also prints `create_workspace` arguments
  (worktree, branch-off, branch name from the pattern,
  baseBranch origin/<wave branch>) and creates the empty notes file
  `.pi/notes/<N>.md` if it doesn't exist.
- For the merger (`--issues`, no `--issue`): also prints `create_workspace`
  arguments for its own worktree, branched from origin/<wave branch>.
- `handoff` prints `send_agent_prompt` arguments for handing a done lane
  to the merger: `activeTurnBehavior: "queue"`, `notifyOnFinish: false`,
  and a one-line prompt with issue, PR, head SHA and lead session ID
  (`--last` and `--parked` mark the wave's final hand-off).
- Refuses a role that isn't in the package.
"""
import sys

if __name__ == "__main__":
    sys.exit("spawn-args.py: not implemented yet")

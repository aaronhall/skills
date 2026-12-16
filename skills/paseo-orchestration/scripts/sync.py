#!/usr/bin/env python3
"""Bring a lane's branch up to date with the wave branch before merging.

Status: stub. To be written (v2 planning R8). Used by the merger. Spec:

Usage:
  sync.py --worktree <path> --base origin/<wave branch> [--setup <setup.json>]

- `git fetch origin`. Record the old head, the old base
  (`git merge-base <old-head> <--base>`) and the target.
- Classify with `git merge-tree --write-tree --name-only`: clean or
  conflicted, with the conflicted files.
- Clean: rebase onto the target (headless: GIT_EDITOR=true).
- Conflicted: resolve add-only conflicts mechanically, where both sides
  only added lines (lockfiles, appended table rows, appended list
  entries). Every real conflict in cobrowser was this kind. Stop on any
  other conflict and leave the worktree clean.
- Report as JSON: old head, old base, target, new head (if rebased),
  kind, files resolved mechanically, files still conflicted, and the
  landed-side context for the merger: each PR merged since the old base
  (number, title, linked issue), the files both sides changed, and the
  command for the landed diff on those files.
- Never push and never run gates: the merger does both.
"""
import sys

if __name__ == "__main__":
    sys.exit("sync.py: not implemented yet")

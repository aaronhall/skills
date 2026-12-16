#!/usr/bin/env python3
"""Reject any nit-fixer change that could alter behavior.

Status: stub. To be written (v2 planning R6, G10). Spec:

Usage:
  nit-guard.py --worktree <path> [--against HEAD]

- Inspect the diff. Allow hunks in docs and markdown files, and hunks in
  code files that change only comments. Reject everything else.
- Exit 0 when every hunk is allowed. Exit 1 listing each rejected hunk
  (file and line range).
"""
import sys

if __name__ == "__main__":
    sys.exit("nit-guard.py: not implemented yet")

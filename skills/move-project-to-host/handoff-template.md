# HANDOFF: <project> (<source> → <destination>, <YYYY-MM-DD>)

Written on the source machine at the end of its phase of work. The destination session reads all of this before doing anything else. Facts here were true at the commit that added this file. Where this file and the repo docs disagree on process, the repo docs win.

## What this project is

<2–4 sentences: what it does, who it's for, what's out of scope.>

## Where things stand

- Phase: <e.g. design done, nothing scaffolded / scaffolded, first feature half-built>
- Branch to work from: `<branch>`
- Key docs, in reading order:
  - `<path>`: <one line on why to read it>
- Issues / PRs / milestones: <refs, or "none yet">

## Decisions made

<One entry per decision: what was decided, why, and what was rejected. Only include decisions that aren't written down in the repo; otherwise point to the doc.>

## Open questions

<What's unresolved, who decides it, and what it blocks.>

## Next steps

<In order. What to do first, candidate tickets, ordering constraints (files or modules that can't change in parallel).>

## Build, run, verify

- Toolchain on the source: <e.g. node 24.x, pnpm 10.x>
- Install: `<command>`
- Verify: `<command>` <or "none yet">
- Run: `<command>`; ports: <list or "none">

## Source-specific notes

<Anything that won't carry over: absolute paths, OS-only tools, services running only on the source, env differences. "None" if none.>

## Carry-over files

These files must exist on the destination but don't go through GitHub. The destination copies them with scp and never reads them. Paths are relative to the project root; a trailing `/` means a directory.

```carry-over
host <ssh host the destination uses to reach the source>
path <absolute path of the project on the source>
home <$HOME on the source>
```

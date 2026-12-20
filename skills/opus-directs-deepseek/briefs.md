# Briefs

Templates for what you send subagents. Fill every `<...>`; delete lines that
don't apply. The subagent sees only the brief, so put everything it needs in
it. DeepSeek follows "must" and "must not" and ignores "maybe" and "if
possible". It calls work verified that it never ran or opened, and about
one citation in twelve is wrong, so every brief asks for sources and raw
output.

## Subtask

The general template. Use it for gathering, research, drafting, building,
analysis, checking: anything.

```
<If the task lives in a project: Read <path to its AGENTS.md or CLAUDE.md>
first.>

Goal: <one or two sentences: what this subtask produces and what it's for>
Context: <what I already know and have decided, so you don't re-derive
it: the overall task in a line, the outline or interface this piece fits
into, definitions, scope>
Inputs: <paths, URLs, data, prior results to start from>

You must: <the requirements that matter most>
You must not: <out of scope; for files: edit anything outside the write
set below, commit, push, switch branches, install global packages>
<Write set, if it writes files: you may create or edit only these files:
<paths>. List any other file the work seems to need in your report
instead of touching it.>

Done means: <a concrete finish line: `<command>` exits 0; every question
below answered or marked "not found"; a draft of <length> covering
<points>>. Keep going until then, or until you're blocked.

Output: <the form: a file at /tmp/odd-<slug>/<name>, a list, a table,
code in the write set>. Your final response is a report of at most 25
lines:
- Status: done | partial | blocked
- Where the output is.
- Evidence: for every factual claim, its source (URL or `file:line`);
  for every command you say passed, the command and the last lines of
  its output, pasted raw. Write "not found" or "not checked" rather
  than guess.
- Not done: anything unfinished or unchecked. Write "none" only if
  that's true.
- Guesses: anything you assumed rather than checked.
```

For a pure read-and-report scout, add: "You must not create, edit or delete
any file except under /tmp/odd-<slug>/." and make the answer come first in
the report.

## Revision

Send with `send_agent_prompt` to the same agent, when a result needs rework
rather than editing.

```
Review of your work. Address every point below. The same rules apply.

R1 <where: file:line, section, item>: <the problem>. Want: <what it
should be>. Check: <how you'll know it's fixed>.
R2 ...

Report in the same format, plus one line per point: `R<n> done` or
`R<n> not done: <why>`.
```

## Escalation

For a fresh `sonnet` or `opus` agent, after a DeepSeek subtask fails two
revisions. Start from the **Subtask** brief and add:

```
History: a cheaper model attempted this. Its output is at <paths>:
<build on it | discard it and start over>. Points still open after two
revisions:
<R-numbered points, quoted>

Keep going until everything asked for is done; stop and ask only if you
can't continue. When it's done, stop and report. You must not spawn
subagents or start review rounds.
```

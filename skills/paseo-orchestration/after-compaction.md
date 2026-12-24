Your conversation was just compacted: the summary replaced your rules and your task. Do this before anything else, even in the middle of a task or with a message waiting.

1. Find your role. Call Paseo's `list_agents` tool with `query` set to your own agent ID (`echo $PASEO_AGENT_ID`) and `includeBackground: true`. Your role is the `role` label on the entry whose `agentId` is exactly yours. Use only that label. Never work out your role from the summary, your title, or the files around you.
2. Act on the label. The files are in `~/.agents/skills/paseo-orchestration/`.

   | `role` | Read in full with your file-reading tool | Then follow |
   |---|---|---|
   | `orchestrator` | `SKILL.md` | its "After a compaction or a resume" section |
   | `worker` or `rebaser` | `worker.md`, then the brief your system prompt names | "After a compaction" in `worker.md` |
   | `reviewer` | `reviewer.md`, then the brief your system prompt names | "After a compaction" in `reviewer.md` |

3. If the lookup fails, or there's no `role` label, or it has any other value: stop. Don't continue the task, guess, or set a label yourself. End your turn with `NO ROLE AFTER COMPACTION: <your agent ID> <what the lookup returned>`.
4. If you're a worker, rebaser, or reviewer and your system prompt names no brief, or the file isn't there: stop in the same way, with `NO BRIEF AFTER COMPACTION: <your agent ID>`.

Remembering these files isn't having them. Read them even if your summary describes them.

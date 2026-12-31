# Understanding Aegis

A self-contained guide for coming back to this codebase later and understanding it step by
step, without needing any earlier conversation or tool. Written for Aegis 0.3.0
(December 2026).

| # | Document | Read it when you want to know |
|---|---|---|
| 1 | [How Aegis runs](01-how-aegis-runs.md) | What happens, in order, from a question to a grounded answer, and which file does each step |
| 2 | [Module guide](02-module-guide.md) | What every package and important file is for, including look-alike files that differ |
| 3 | [Running and operating it](03-running-and-operating.md) | Every command: MCP server, web app, statements, live bank sync, evals, tests |
| 4 | [Questions and answers](04-questions-and-answers.md) | The "why" behind design choices: models, APIs, temperature, MCP, CrewAI, data freshness |

**Fastest path to understanding:** read document 1 top to bottom (about 15 minutes), then open
the files it names in the same order. Use document 2 as a map and document 4 when something
looks odd.

Related reference material elsewhere in this repo:

- `docs/GETTING_STARTED.md` — setup guide for users: ask Claude, daily alerts, linked cards
- `docs/DAILY_CHECK.md` — turning the daily check on or off, and moving it between laptops
- `docs/NEW_LAPTOP.md` — moving the project to another computer: what to copy and what to set up again
- `CLAUDE.md` — project rules, release steps and upkeep, read automatically by Claude Code
- `ARCHITECTURE.md` — the "Current state" snapshot and how the model defaults were measured
- `CHANGELOG.md` — release history
- `DEMO.md` — a timed demo script
- `.env.example` — every setting, with comments

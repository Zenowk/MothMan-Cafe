---
name: daily-autonomous-loop
description: Make one video from channel numbers to review/ without stopping for approval. Use when the creator starts or schedules the automatic run.
---
# Daily run

1. `studio.cmd src/daily_loop.py prepare` pulls channel numbers and writes `work/daily-loop/agent-prompt.md`. Follow that page.
2. `studio.cmd src/pipeline.py` hands out each stage and tests it. The run ends at FINISHED or STUCK.
3. Report the review path, minutes per stage, and anything a viewer would notice.

Rules for this run:

- Continue an unfinished run before starting another.
- Channel handles and links stay in `work/channels.json`. Never try to pass a login wall or CAPTCHA. Use the saved numbers and say so.
- Stop at `review/`. The creator approves and publishes.
- When new results arrive, `studio.cmd src/daily_loop.py postmortem` compares hits with flops. Trust it only where several posts agree.

# Shared agent rules

This repository is usable with any AI coding harness or model. In our studio workflow we currently build with OMP, Astra, Neon, Codex, and Antigravity; follow these rules across every session and agent so handoffs stay clean.

1. Read the local `STATUS.md` and run `studio.cmd src/review_app.py --inbox` at session start to pick up approved scripts, open cue or timecode edit notes, and scrapped items before starting new work. On a new clone, run `studio.cmd bootstrap` and `studio.cmd src/publish.py sync` first.
2. Run all Python commands through `studio.cmd` in this root directory, never a global Python installation.
3. Register each episode through the private `src/productions/catalog.py` and `src/productions/scores.py` hooks in [the production template](templates/production.md). They populate `src/stories.py` (`EPISODES`) and `src/soundtrack.py` (`SOUND_SPECS`). Never put production data or special cases in shared modules.
4. Use `part=None` in `Episode` for standalone one-off videos (`review/<Title>/`) and `part=N` only when a script earns multiple parts (`<Title>-Part-<N>`).
5. All renders land in `review/<slug>/` with `manifest.json`. Never move or copy files into `ready-to-publish/` without explicit human approval via `studio.cmd src/publish.py approve <id>`.
6. Keep the Obsidian vault at `studio/Roblox Studio/` (`episodes/`, `series/`, `qa/`) updated with plain YAML frontmatter (`status`: `idea`, `script`, `review`, `ready-to-publish`, `published`), and run `studio.cmd src/publish.py sync` before finishing a session.
7. Never overwrite `studio/Roblox Studio/.obsidian/`.
   Keep all scenes, characters, scores, scripts, prompts containing story details, research, vault notes, status, backups and outputs local. Never force-add ignored files, clean ignored paths or push private history. Only general-purpose tools, reusable prompts and blank templates belong in Git. Review file contents, not just names, before committing.
8. Keep all scripts and docs free of AI filler prose (straight quotes, no em or en dashes, active verbs, concrete mechanisms).
9. Follow `.agents/skills/media-researcher/SKILL.md` as the standard for every new episode or redo (standalone or series): start with live online media research saved in `studio/Roblox Studio/research/`, pass the 5-point Story Clarity Audit and an independent cold-read test on the script alone, and verify clear cause-and-effect logic before running audio synthesis or writing 3D scene code.
10. Apply `.agents/skills/directing-craft/SKILL.md` for hooks, shot sizing, camera discipline, mood staging, and lighting contrast on every cut. Keep the headless OpenGL renderer (`src/stage.py`) as the default engine; use `.agents/skills/roblox-studio-engine/SKILL.md` and `src/roblox_studio_mcp.py` only when the creator explicitly opts into rendering in Roblox Studio.

## Who does what

- Default: one agent handles research, scripting, revisions, checks and production. No second model or handoff file is required. A human can provide the independent cold read.
- Only split the work if the creator opts in with `work/script-handoff.json` (see [setup](README.md#optional-script-handoff)). Use the configured labels, not assumptions about the current model.
- In split mode the producer researches each new batch, saves the pitch cards, then runs `studio.cmd src/review_app.py --script-brief` followed by every new pitch ID in presentation order. Give the creator the resulting private brief. A shortlist is not a selection.
- The writer drafts or revises only the requested narration and returns timed Markdown. The writer does not edit registries, studio notes, media or approvals. The producer owns the session sync and handoff, script checks, independent cold read, registration, staging, casting, audio, editing, rendering, covers and QA. Send wording changes back to the writer.
- In either mode, stop for owner script approval before audio or scene production. Changed narration needs fresh review. Never treat script approval as cut approval.

## Creative review

- For every new brainstorm, present at least five distinct original pitches in the chosen genre or mix. Follow the media researcher card format and stop for the creator to shortlist or select. A shortlist is not permission to script. Resume an already selected story without another pitch round.
- Make the broad premise recognizable, not the source's execution. Change the world, cast, mechanism, choices and payoff. Reject a pitch that retells the same scenes with different names.

- Before creative work, read only the **Creative direction** section of `studio/Roblox Studio/Welcome.md` if present. Keep stable creator preferences there, not in Git. Save episode-specific decisions in the matching note. Replace superseded preferences instead of appending a history.
- Keep the creator's exact constraints. On a miss, name the requested result and what differed. When a real choice blocks work, show the smallest useful comparison and ask one focused question.
- Start with the hook, voice and visible story rule. Compare the same excerpt or camera angle before polishing a full cut. Change one thing per pass. Reuse that sample to evaluate future models; document what improved and what got worse.
- For references and feedback videos, use the timestamp procedure in the media researcher skill. Study pacing, legibility and staging. Create original scenes, characters and performances.

## Usage budget

- One lead owns direction, story logic and integration. Read the handoff and relevant note, not the project history. Reuse cited mechanics, rigs, score helpers and QA results for unchanged work. On a new story or redo, do the required live research once, not once per specialist.
- Give one fresh reader only the narration and ask for a plain retelling and unclear beats. Use a lightweight reader or a human. Repeat only after story changes.
- A solo agent can perform casting, audio and editing directly. When using specialists, assign distinct deliverables and involve only affected roles for revisions. Give each the approved cue sheet, interfaces and owned files, not the whole conversation. Request paths, issues and evidence in five lines or fewer. No recursive delegation or parallel competing drafts.
- Use lightweight models when available for mechanical work. Reserve deeper reasoning for creative decisions, failed checks and ambiguous continuity. Do not launch a model to check file formats, count words or retype logs.
- Run `studio.cmd src/check.py ID` before synthesis and add `--audio` after it. Reuse existing audio for visual-only changes. Review the storyboard before a full render. The lead runs integration checks once. Listen for pronunciation and inspect the actual picture; a passing command cannot judge either.

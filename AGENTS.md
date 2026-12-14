# Shared agent rules (Codex and Antigravity)

This repository is shared between Codex (OMP) and Antigravity. Follow these rules on every session so handoffs stay clean.

1. Read the local `STATUS.md` before editing or rendering. On a new clone, run `studio.cmd bootstrap` and `studio.cmd src/publish.py sync` to create it.
2. Run all Python commands through `studio.cmd` in this root directory, never a global Python installation.
3. Register each episode through the private `src/productions/catalog.py` and `src/productions/scores.py` hooks in [the production template](templates/production.md). They populate `src/stories.py` (`EPISODES`) and `src/soundtrack.py` (`SOUND_SPECS`). Never put production data or special cases in shared modules.
4. Use `part=None` in `Episode` for standalone one-off videos (`review/<Title>/`) and `part=N` only when a script earns multiple parts (`<Title>-Part-<N>`).
5. All renders land in `review/<slug>/` with `manifest.json`. Never move or copy files into `ready-to-publish/` without explicit human approval via `studio.cmd src/publish.py approve <id>`.
6. Keep the Obsidian vault at `studio/Roblox Studio/` (`episodes/`, `series/`, `qa/`) updated with plain YAML frontmatter (`status`: `idea`, `script`, `review`, `ready-to-publish`), and run `studio.cmd src/publish.py sync` before finishing a session.
7. Never overwrite `studio/Roblox Studio/.obsidian/`.
   Keep all scenes, characters, scores, scripts, prompts containing story details, research, vault notes, status, backups and outputs local. Never force-add ignored files, clean ignored paths or push private history. Only general-purpose tools, reusable prompts and blank templates belong in Git. Review file contents, not just names, before committing.
8. Keep all scripts and docs free of AI filler prose (straight quotes, no em or en dashes, active verbs, concrete mechanisms).
9. Follow `.agents/skills/media-researcher/SKILL.md` as the standard for every new episode or redo (standalone or series): start with live online media research saved in `studio/Roblox Studio/research/`, pass the 5-point Story Clarity Audit and an independent cold-read test on the script alone, and verify clear cause-and-effect logic before running audio synthesis or writing 3D scene code.

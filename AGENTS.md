# Shared agent rules

This repository is usable with any AI coding harness or model. In our studio workflow we currently build with OMP, Astra, Neon, Codex, and Antigravity; follow these rules across every session and agent so handoffs stay clean.

1. Read the local `STATUS.md` and run `studio.cmd src/review_app.py --inbox` at session start to pick up approved scripts, open cue or timecode edit notes, and scrapped items before starting new work. On a new clone, run `studio.cmd bootstrap` and `studio.cmd src/publish.py sync` first.
2. Run all Python commands through `studio.cmd` in this root directory, never a global Python installation.
3. Register each episode through the private `src/productions/catalog.py` and `src/productions/scores.py` hooks in [the production template](templates/production.md). They populate `src/stories.py` (`EPISODES`) and `src/soundtrack.py` (`SOUND_SPECS`). Never put production data or special cases in shared modules.
4. Use `part=None` in `Episode` for standalone one-off videos (`review/<Title>/`) and `part=N` only when a script earns multiple parts (`<Title>-Part-<N>`).
5. All renders land in `review/<slug>/` with `manifest.json`. Never move or copy files into `ready-to-publish/` without explicit human approval via `studio.cmd src/publish.py approve <id>`.
6. Keep the Obsidian vault at `studio/Roblox Studio/` (`episodes/`, `series/`, `monsters/`, `qa/`) updated with plain YAML frontmatter (`status`: `idea`, `script`, `review`, `ready-to-publish`, `published`), and run `studio.cmd src/publish.py sync` before finishing a session.
7. Never overwrite `studio/Roblox Studio/.obsidian/`.
   Keep all scenes, characters, scores, scripts, prompts containing story details, research, vault notes, status, backups and outputs local. Never force-add ignored files, clean ignored paths or push private history. Only general-purpose tools, reusable prompts and blank templates belong in Git. Review file contents, not just names, before committing.
8. Keep all scripts and docs free of AI filler prose (straight quotes, no em or en dashes, active verbs, concrete mechanisms).
9. Follow `.agents/skills/channel-growth/SKILL.md` **first** before pitching, scripting, or making any new video (existing channel or brand-new channel researching a niche): run `studio.cmd src/channel_metrics.py report`, audit local `studio/Roblox Studio/Channel-Profile.md` and `work/channel-profile.json` or live viral niche references, keep the channel locked to one Semantic ID lane, identify any `>=3x` median hit streaks (`5` follow-up pitches) or `20-30` upload format-switch triggers, lock 3-5 spoken and muted visual hooks plus music/sound recommendations (keywords, mood/BPM, cut choice), then feed that brief into `.agents/skills/media-researcher/SKILL.md`. Save live story research in `studio/Roblox Studio/research/`, pass the 5-point Story Clarity Audit and an independent cold-read test on the script alone, and verify clear cause-and-effect logic before running audio synthesis or writing 3D scene code.
10. Apply `.agents/skills/directing-craft/SKILL.md` for hooks, shot sizing, camera discipline, performance direction, mood staging, and lighting contrast on every cut. Keep the headless OpenGL renderer (`src/stage.py`) as the default engine; use `.agents/skills/roblox-studio-engine/SKILL.md`, `src/roblox_studio_mcp.py`, and `src/roblox_motion.luau` only when the creator explicitly opts into rendering in Roblox Studio.
11. Use `.agents/skills/lowpoly-analog-horror/SKILL.md` and `src/lowpoly.py` when building non-Roblox PS1/low-poly or analog horror episodes (`style='lowpoly'` or `'analog'`), and return to `.agents/skills/channel-growth/SKILL.md` before final upload to generate per-platform TikTok, Instagram Reels, and YouTube Shorts upload packages.
12. For creature sourcing, rigging, motion blocking, and motion verification across either engine, load the matching skills on demand: `creature-foundry` (`src/monsters.py`, optional `src/blender_mcp.py`), `roblox-rigging`, `animation-craft`, `creature-animation`, `animation-library` (`src/motion.py`), `motion-reference-researcher`, and `animation-qa` (`src/motion_qa.py`). Hero monsters must come from the local Monster Vault, Roblox Studio native free generators, rigged Creator Store assets, or optional Blender MCP, never from primitive Luau sticks.

## Who does what

- Default: one capable lead handles research, scripting, rigging, animation, checks and production by loading the relevant skills (`SKILL.md` -> `references/`) as needed. Keep `work/script-handoff.json` intact when enabled; never launch overlapping agent chains or six separate model calls for one beat.
- Only split writing if the creator opts in with `work/script-handoff.json` (see [setup](README.md#optional-script-handoff)). Use the configured labels, not assumptions about the current model.
- Production responsibilities map directly to skills (a solo lead covers all six, delegating only truly independent deliverables):
  - **Director:** storytelling, shot sizing, emotional intent, acting direction, continuity (`directing-craft`).
  - **Rigging Specialist:** creature sourcing/reuse (`creature-foundry`, `src/monsters.py`, optional `src/blender_mcp.py`), skeleton structure, script sanitation, `Motor6D`/`Bone` checks, rig capability gate (`roblox-rigging`, `src/roblox_motion.luau`).
  - **Character Animator:** human acting, key poses, weight transfer, interactions (`animation-craft`, `animation-library`, `src/motion.py`).
  - **Creature Animator:** non-human gaits, crawling/climbing, predatory timing (`creature-animation`).
  - **Motion QA Specialist:** `src/motion_qa.py` telemetry + preview strip inspection and timestamped motion defects (`animation-qa`).
  - **Producer:** audio sync, capture/render pipeline, editing, `check.py`, `publish.py`, and usage efficiency (`roblox-studio-engine` / `render.py`).
- In split mode the producer researches each new batch, saves the pitch cards, then runs `studio.cmd src/review_app.py --script-brief` followed by every new pitch ID in presentation order. Give the creator the resulting private brief. A shortlist is not a selection.
- The writer drafts or revises only the requested narration and returns timed Markdown. The writer does not edit registries, studio notes, media or approvals. The producer owns the session sync and handoff, script checks, independent cold read, registration, staging, casting, audio, editing, rendering, covers and QA. Send wording changes back to the writer.
- Stop at each approval gate cleanly: never treat script approval as storyboard approval, never treat storyboard approval as motion approval, and never treat a cut in `review/` as publish approval.

## Production workflow gates

0. Channel growth, median/streak audit (`src/channel_metrics.py`), viral hook & music/sound research (`channel-growth`) -> 1. Story research, pitches & script approval (`media-researcher`, `check.py ID` + cold read + 10-15s pacing & `61s+` check) -> 2. Environment, cast & monster lookup/creation (`src/monsters.py` + `creature-foundry`; reuse approved sets/casts/monsters) -> 3. Asset sanitation (`Rig.sanitize`) -> 4. Rig capability verification (`Rig.inspect`) -> 5. Frame-1 (`0.0s`) muted hook inspection (`frame1-hook.png`) + Storyboard / Place-1 visual approval (`--preview`) -> 6. Animation blocking (`motion.py` / `roblox_motion.luau`) -> 7. Key poses & world-space contact planning -> 8. Short motion previews (`2-5s` @ 30 fps for key climbs/interactions/reactions; reuse unchanged approved clips) -> 9. Motion QA (`studio.cmd src/motion_qa.py` + preview visual check) -> 10. Owner motion approval -> 11. Animation polishing (retake affected beats only) -> 12. Full capture / render (`9:16` `TikTok.mp4`/`Scored.mp4` + optional native `16:9` `YouTube.mp4` & `src/compile_longform.py` 8-10+ min anthology) -> 13. Final video QA (`check.py --audio` + FFmpeg + decoded frames) -> 14. Owner review in `review/` & per-platform upload package (`channel-growth`).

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

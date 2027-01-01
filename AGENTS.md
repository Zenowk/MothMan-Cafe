# Shared agent rules

Any coding agent can work here. This page holds the rules that are always true. What to do next comes from the pipeline.

## Making a video

```bat
studio.cmd src/pipeline.py status
studio.cmd src/pipeline.py start SLUG --title "Two To Four Words"
studio.cmd src/pipeline.py next SLUG
studio.cmd src/pipeline.py done SLUG
```

- `next` prints one brief. Do that stage, then `done` tests it and moves on or names the fix. Nine stages: premise, script, concept, model, voice, film, scene, render, package.
- The brief is complete. Load a skill only when the brief or the creator asks for it.
- Work straight through to `review/<title>/` unless the creator asks to approve steps. Fix your own flaws without asking. When a run is out of tries, run `stuck` and say why in one sentence.
- The maker of a script, scene or cut does not judge it. Use a fresh reader or critic.
- A video is one story file, `src/productions/kit/SLUG.json`, filmed by the shared kit (`src/stage.py`). Write new scene code only for the one moment the kit cannot do. Work outside the kit follows [templates/production.md](templates/production.md).

## Session start and finish

- On a new clone: `studio.cmd bootstrap`, then `studio.cmd src/publish.py sync`.
- If `.data-git/` exists, run `studio.cmd src/data_sync.py sync` at the start and again before you finish. It stops when it would delete many shared files. Leave it stopped and tell the creator. If it says sync is paused, carry on. Only the creator resumes it.
- Read `studio.cmd src/review_app.py --inbox` for the creator's notes. Open notes come before new work.
- Before finishing, run `studio.cmd src/publish.py sync`.

## Always

1. Run Python only through `studio.cmd`. In Git Bash use `./studio.sh` with the same arguments. `./studio.sh test` runs every test.
2. Only the creator approves and publishes. Never run `publish.py approve`, move files into `ready-to-publish/`, or upload without an explicit yes. A cut in `review/` is not approved.
3. The toolkit repo is public-safe. Scenes, characters, scripts, scores, prompts with story details, research, vault notes, status, backups and outputs stay out of it and travel only through `src/data_sync.py`. Never force-add ignored files, clean ignored paths, or push private history. Read file contents before committing, not just names.
4. Shared modules in `src/` hold general tools. Anything about one video goes in `src/productions/`.
5. Never overwrite `studio/Roblox Studio/.obsidian/`. Vault notes use plain YAML frontmatter with `status`: `idea`, `script`, `review`, `ready-to-publish` or `published`.
6. Run at most 2 Blender processes, and 1 for a heavy scene. Each takes 4 to 6 GB.
7. Scripts and docs use straight quotes, no em or en dashes, active verbs and concrete facts.
8. Keep finished videos out of skills, templates and this page. An old episode is not an instruction.
9. Look at the real picture and listen to the real sound before you say something works. Judge scores are predictions. Views and retention are results.

## Creative

- The creator's exact words come first. Stable tastes live in the **Creative direction** section of `studio/Roblox Studio/Welcome.md`. Replace an old preference there. Do not add a second one beside it.
- Borrow a structure, never a plot. Change the world, cast, cause, choices and payoff.
- When a real choice blocks the work, show the smallest useful comparison and ask one question.

## When the creator asks for something specific

| Request | Use |
| --- | --- |
| Make the pipeline itself better | `studio.cmd src/loop.py status`, then `run`. Tasks are in `work/loop/roadmap.md` |
| A fix at a marked moment | `targeted-retake` |
| Channel numbers, upload text | `channel-growth` |
| Study a reference video | `studio.cmd src/reference_study.py URL` and `media-researcher` |
| Review a finished film | `video-critic` |
| A monster or a new rig | `creature-foundry`, `creature-animation`, `animation-craft` |
| Split writer and producer | `work/script-handoff.json`, see [README](README.md#optional-script-handoff-split-writer-mode) |
| Roblox Studio rendering | `roblox-studio-engine`, `roblox-rigging` (off until enabled in the Skills tab) |

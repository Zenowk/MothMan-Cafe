# Mothman Cafe video toolkit

Make original vertical stories with block avatars, local narration, animated captions, music and sound effects. Each creator starts with an empty studio. GitHub shares the tools and blank templates, not your productions. No Roblox Studio, Blender, paid voice service or cloud login is required to render.

## First run

Use Windows x64, Git for Windows and a GPU driver with OpenGL 3.3 and multisampling. Accept the repository invitation, then run these commands in Command Prompt outside a cloud sync folder:

```bat
git clone https://github.com/Zenowk/MothmMan-Cafe.git
cd MothmMan-Cafe
studio.cmd bootstrap
studio.cmd src/publish.py sync
studio.cmd src/publish.py list
```

An empty episode list is correct. `bootstrap` downloads and verifies portable uv and the two Kokoro voice files, installs Python 3.12 locally and builds `.venv`. After moving this folder, `studio.cmd install` rebuilds the environment. Always use `studio.cmd` for Python.

## Prompts to give your coding agent

Open the clone as your agent's workspace. Run each prompt separately. Replace the bracketed choices, not the shared files.

**1. Find a story.**

> Read AGENTS.md and my local STATUS.md. Follow .agents/skills/media-researcher/SKILL.md. Research [horror anthology / cultivation and martial arts / anime-inspired fantasy] and pitch three original stories for a vertical video. Give each a one-sentence rule, a visible change in the first five seconds, a choice, and a payoff that uses an earlier clue. Use original characters, scenes and dialogue. Save sources privately and stop for my selection.

**2. Plan the selected pitch.**

> Turn my selection into a self-contained story of at least 60 seconds. Start the narration exactly with "In this town," at zero. Aim for 140 to 165 words over 68 seconds. Use concrete first-person language. Give each timed beat a visible action, camera angle, facial reaction and sound cue. Resolve the main question. Only plan further parts if there is a new question worth answering. Complete the clarity audit and get an independent reader to explain the narration without seeing the outline. Fix unclear beats. Save the private episode note and show me the script before production.

**3. Produce the approved script.**

> Follow templates/production.md. Use separate casting, audio and editing agents when available. Work only in private production files, not shared modules. Give each character a readable block silhouette and simple expressive face. Animate the camera and body language around the timed actions. Use the local narrator, duck original music under dialogue and synchronize effects. Generate audio and a storyboard. Inspect every panel for continuity, readable captions, framing and mute-watch clarity. Show me the storyboard before rendering the cuts.

**4. Render and check.**

> Render both cuts of the selected ID, inspect decoded frames and verify runtime, sound, caption timing and the opening phrase. Save QA and update the local handoff. Report paths and any issues. Leave both cuts in review. Do not approve, upload or commit anything.

## From storyboard to review

The [production template](templates/production.md) covers local registration, cast, scenes and sound. The [episode note](templates/episode.md) is a blank worksheet. For an existing local ID, replace `ID` below:

```bat
studio.cmd src/audio.py ID
studio.cmd src/render.py ID --preview
```

Inspect `review/<slug>/storyboard.jpg` before continuing. A preview is not a finished video. Rerun audio after dialogue, timing or sound changes. Render the full video again after any production change.

```bat
studio.cmd src/render.py ID
studio.cmd src/publish.py sync
studio.cmd src/publish.py list
```

Watch both 1080x1920, 30 fps cuts. `Scored.mp4` includes original music. `TikTok.mp4` has narration and effects only, so you can add licensed music in TikTok. Manually upload the completed review folder with both MP4s, storyboard and manifest to the shared Google Drive review folder. `sync` updates local notes, not Drive. Only after explicit human approval, use `studio.cmd src/publish.py approve ID --cut scored --copy` or `--cut tiktok --copy` for the selected cut. This stages a local copy; it does not post to TikTok.

## Share tools, not productions

- Keep scripts, scenes, casts, scores and filled prompts in `src/productions/` or the local `studio/Roblox Studio/` vault. Research, QA, `STATUS.md`, `work/`, `review/` and `ready-to-publish/` stay local. **Back these up separately.** A new clone cannot restore them. Never clean ignored files or clone over a working studio.
- Use Git branches and pull requests only for reusable changes. `.gitignore` excludes new files by default. Add a narrow exception for a new shared tool, check its contents for story material and never force-add private files. A change inside an already tracked file is still visible to Git.
- To remove only the runtime, close the studio and remove `.tools/`, `.venv/` and `assets/voice/`. Keep private work and backups. Bootstrap can restore the dependencies.

# Mothman Cafe video toolkit

Create vertical 1080x1920, 30 fps block-avatar shorts using local GPU rendering, offline voice synthesis, animated punch captions, cover thumbnails, music, and sound effects. No Roblox Studio, Blender, cloud rendering, or paid voice service is required.

This repository holds only reusable engine tools, shaders, fonts, agent instructions, and blank templates. All story scripts, 3D scene scripts, character casts, rendered videos, thumbnails, and Obsidian notes stay local on your machine.

## How the toolkit works

Every video starts as a timed script (`In this town,` at `0.00s`) paired with a Python scene function that poses block avatars, props, lighting, and cameras for any timestamp `t` in seconds. From there, a six-stage CLI pipeline checks timing, synthesizes speech and sound effects, renders a 20-panel preview grid, encodes the final vertical MP4, generates a matching cover thumbnail, and promotes approved cuts for upload.

```mermaid
flowchart LR
    A["Private script & 3D scene\n(src/productions/)"] --> B["1. Validate lines & timing\nstudio.cmd src/check.py ID"]
    B --> C["2. Generate voice, foley & captions\nstudio.cmd src/audio.py ID"]
    C --> D["3. Inspect 20-panel preview\nstudio.cmd src/render.py ID --preview"]
    D --> E["4. Encode 1080x1920 MP4 & cover\nrender.py ID + thumbnail.py ID"]
    E --> F["5. Promote on human approval\nstudio.cmd src/publish.py approve ID"]
```

1. Register your script, duration (at least 60 seconds), and voice profile inside the untracked `src/productions/catalog.py` hook described in [templates/production.md](templates/production.md).
2. Run `src/check.py` to check timestamps, caption line lengths, and phoneme readability before you spend time on audio synthesis.
3. Run `src/audio.py` to cache spoken lines with local ONNX voices (`work/voice-cache/`), build `captions.json`, and mix dialogue, foley, and optional instrumental music into 48 kHz stereo WAV stems (`clean.wav` and `mix.wav`).
4. Run `src/render.py ID --preview` to build a 20-panel `storyboard.jpg` on your GPU in roughly one second so you can check faces, hair, lighting, and caption clearance before rendering every frame.
5. Run `src/render.py ID` to encode voice-plus-effects `TikTok.mp4` by default (pass `--scored` to also build `Scored.mp4` with music), and run `src/thumbnail.py` to render a clean `1080x1920` cover frame without mid-sentence captions.
6. Promote finished cuts with `src/publish.py approve`. Everything renders into `review/` first, and only `approve` moves a verified MP4 into `ready-to-publish/` alongside `manifest.json`, `storyboard.jpg`, and `tiktok-upload.txt`.

## Repository layout

Git ignores everything by default (`*` in `.gitignore`) and allowlists only reusable tools so private story IP never leaks to GitHub.

### What lives in Git

| Path | Purpose |
| --- | --- |
| `src/stage.py`, `src/shaders/` | ModernGL 3.3 forward + shadow renderer (`box`, `ball`, `card`), dynamic point lights, bloom, fog, and depth of field |
| `src/avatars.py`, `src/faces.py`, `src/typography.py` | Solid block-arm character rig, 8 reusable 3D hairstyles, swappable 2D facial expressions, and pill badges |
| `src/narration.py`, `src/audio.py`, `src/soundtrack.py` | Cached local Kokoro (`classic` and `adam`) speech synthesis, foley mixer, and animated caption timing (`captions.json`) |
| `src/check.py`, `src/editor.py`, `src/render.py`, `src/thumbnail.py` | Pre-render validation, 20-panel storyboards, H.264 vertical MP4 encoding, and clean `1080x1920` cover generation |
| `src/stories.py`, `src/publish.py`, `src/review_app.py` | Private `src/productions/` loader, SHA-256 review manifests, localhost script/dailies/scrap review gate, agent `--inbox`, and `/media-researcher` Prompt Creator |
| `AGENTS.md`, `templates/`, `.agents/skills/` | Shared workspace rules, episode/production templates, and media research playbook for AI agents |
| `studio.cmd`, `bootstrap.ps1`, `requirements.txt` | Portable `uv` bootstrapper and Python 3.12 virtual environment runner |

### What stays local and private

- `src/productions/`: Private episode registry (`catalog.py`), music/foley score hooks (`scores.py`), and custom scene modules.
- `studio/Roblox Studio/`: Optional local Obsidian vault tracking episode notes, series bibles, research, and QA logs.
- `STATUS.md`: Auto-updated episode status table and manual session handoff notes.
- `work/`: Cached TTS takes, mixed WAV stems, and `captions.json`.
- `review/`, `ready-to-publish/`, and `published-videos/`: Rendered `TikTok.mp4`, `Scored.mp4`, `storyboard.jpg`, `thumbnail.png`, `manifest.json`, and `tiktok-upload.txt` (with optional post-upload MP4 cleanup in `published-videos/`).

## Tools and AI workflow

- The local runtime uses Python 3.12 installed automatically by portable `uv` through `studio.cmd`, OpenGL 3.3 (`moderngl`), `Pillow`, `numpy`, `scipy`, `soundfile`, `imageio-ffmpeg`, Kokoro ONNX (`classic` at 1.3x and `adam` at 1.0x using `am_adam`), and an optional local Obsidian vault.
- Our studio currently drives builds with **OMP**, **Astra**, and **Neon** alongside Codex and Antigravity. The repository stays completely harness-agnostic and model-agnostic so any AI coding agent, LLM harness, or human developer can operate it directly through `AGENTS.md`, `.agents/skills/`, `templates/`, and `studio.cmd`.

## Quick start

Use Windows x64, Git for Windows, and a GPU driver supporting OpenGL 3.3 with multisampling. Run these commands in Command Prompt outside a cloud-synced folder:

```bat
git clone https://github.com/Zenowk/MothMan-Cafe.git
cd MothMan-Cafe
studio.cmd bootstrap
studio.cmd src/publish.py sync
studio.cmd src/publish.py list
```

After setup, double-click `Open-Review-App.cmd` to open the local Review & Prompt Creator UI in your browser without typing Python commands. Clicking **Open-Review-App.cmd** again while it is running opens a tab to the active server, and **Stop Server** in the header shuts it down cleanly.

An empty episode list is expected on a fresh clone. `studio.cmd bootstrap` downloads portable `uv` and the default Kokoro voice files, installs Python 3.12 locally, and prepares `.venv`. Run any CLI Python scripts through `studio.cmd`, never a global Python installation. If you move the folder, run `studio.cmd install` to repair the virtual environment.

## Narrator voices (`classic` and `adam`)

Productions use Kokoro `am_adam` with only two supported profiles: `classic` (primary default, synthesized at 1.0x and played at 1.3x so pace and pitch rise together following the [Classic voice recipe](https://inthistown.io/in-this-town-ai-voice)) and `adam` (normal 1.0x playback).

Save short test lines in a private `work/read.txt` beginning with `In this town,`, then compare both profiles:

```bat
studio.cmd src/audio.py --audition work/read.txt --voices classic adam
```

Listen to `work/auditions/read-playback/comparison.wav` (`classic.wav` and `adam.wav`). Leave at least 0.16s after non-final lines and 0.42s before the episode end so captions never crowd cuts. Raw speech takes are cached in `work/voice-cache/`; delete that folder to clear cached takes.

## Build an episode

Read [templates/production.md](templates/production.md) to set up `src/productions/catalog.py`, `src/productions/scores.py`, and your private scene module, and copy [templates/episode.md](templates/episode.md) to track notes in Obsidian. Once registered under `ID`, run each gate in order:

```bat
studio.cmd src/check.py ID
studio.cmd src/audio.py ID
studio.cmd src/check.py ID --audio
studio.cmd src/render.py ID --preview
```

Open `review/<slug>/storyboard.jpg` and inspect framing, faces, hair fit, lighting contrast, and lower caption clearance before rendering full video. Re-run `audio.py` after script or sound timing edits.

```bat
studio.cmd src/render.py ID
studio.cmd src/render.py ID --scored
studio.cmd src/thumbnail.py ID --time 45.0 --badge "PART 1" --title "SERIES TITLE" --subtitle "HOOK LINE"
studio.cmd src/publish.py sync
studio.cmd src/publish.py list
```

- `studio.cmd src/render.py ID` writes voice-plus-effects `TikTok.mp4` (`1080x1920`, `30 fps`, `48 kHz` stereo) so licensed TikTok music never clashes with background stems.
- Pass `--scored` when you also want `Scored.mp4` with original instrumental audio.
- `studio.cmd src/thumbnail.py` captures a clean caption-free frame at `--time` and composites crisp title typography inside the safe top area for both 9:16 feeds and 3:4 profile grids.
- Double-click `Open-Review-App.cmd` (or run `studio.cmd src/review_app.py`) to plan new pitches, inspect scripts, review cuts, or export prompt/retake notes to Antigravity, OMP, Astra, Neon, or any coding agent (`--inbox` gives agents all pending approvals and edit notes at session start):

```bat
Open-Review-App.cmd
studio.cmd src/review_app.py --inbox
studio.cmd src/publish.py approve ID --cut tiktok --copy
studio.cmd src/publish.py published ID
studio.cmd src/publish.py purge ID
```

Approval verifies source timestamps and SHA-256 hashes before staging `TikTok.mp4` (or `Scored.mp4`), `storyboard.jpg`, `manifest.json`, and `tiktok-upload.txt` inside `ready-to-publish/<slug>/`. Once uploaded to TikTok, marking an episode **published** moves it into `published-videos/<slug>/` for optional Drive backup and lets you delete heavy local MP4s while keeping metadata receipts. Uploading to Drive or TikTok stays manual.

## Prompts for your AI agent

Open this repository in any coding agent workspace and give it one stage prompt at a time. Replace bracketed placeholders rather than editing shared toolkit rules.

1. **Research and pitch a story**

	> Read AGENTS.md and my local STATUS.md. Follow .agents/skills/media-researcher/SKILL.md. Research [horror anthology / cultivation and martial arts / anime-inspired fantasy] and pitch three original stories for a vertical video. Give each a one-sentence rule, a visible change in the first five seconds, a choice, and a payoff that uses an earlier clue. Use original characters, scenes, and dialogue. Save sources privately and stop for my selection.

2. **Write and test the script**

	> Turn my selection into a self-contained story of at least 60 seconds. Start the narration exactly with "In this town," at zero. Plan short lines for Classic at 1.3x, leave room for reactions and reveals, and use concrete first-person language. Give each timed beat a visible action, camera angle, facial reaction, and sound cue. Resolve the main question, complete the clarity audit, and run an independent cold read on the narration alone before writing audio or scene code. Save the private episode note and show me the script first.

3. **Build cast, audio, and storyboard**

	> Follow templates/production.md and the usage budget in AGENTS.md. Assign only changed work to specialists and reuse unchanged audio, rigs, and helpers. Keep characters strictly in solid Roblox block-arm style with readable silhouettes and expressive faces. Animate camera and body language around shared BEATS timestamps, run check.py and audio checks, inspect the 20-panel storyboard for continuity and caption clearance, and report back before rendering full MP4 cuts.

4. **Render and verify final cuts**

	> Render the selected ID, run FFmpeg stream and decode checks, and verify runtime, sound sync, caption timing, and cover thumbnail framing. Save visual QA and update the local handoff. Leave cuts in review unless explicitly told to run publish.py approve.

5. **Iterate from a reference**

	> Review [link or file] at [timestamps]. Compare the hook, expression, framing, or vocal delivery I flagged with our current sample. Report concrete differences in priority order and test one targeted change on a single excerpt or storyboard frame before reworking the full episode. Keep stable preferences under Creative direction in studio/Roblox Studio/Welcome.md.

## Git hygiene and maintenance

- Keep private files local by never force-adding ignored folders (`review/`, `ready-to-publish/`, `work/`, `src/productions/`, `studio/Roblox Studio/`, `STATUS.md`, `backups/`) or placing story characters, scripts, or titles inside tracked files. Always review `git diff --cached` before committing a reusable change.
- Back up private work separately because a fresh Git clone recovers only the shared toolkit.
- Reclaim runtime space by closing the studio and deleting `.tools/`, `.venv/`, and downloaded model files in `assets/voice/` without touching private work. Running `studio.cmd bootstrap` restores the environment.

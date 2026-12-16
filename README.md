# Mothman Cafe video toolkit

Create vertical 1080x1920, 30 fps Roblox block-avatar and PS1/low-poly analog horror shorts using local GPU rendering, offline voice synthesis, animated punch captions, cover thumbnails, music, and sound effects. No Roblox Studio, Blender, cloud rendering, or paid voice service is required.

This repository holds only reusable engine tools, shaders, fonts, agent skills, and blank templates. All story scripts, 3D scene scripts, character casts, rendered videos, thumbnails, and Obsidian notes stay local on your machine.

## How the toolkit works

Every episode starts from a timed script (`In this town,` at `0.00s`) paired with a Python scene function that poses block avatars, props, lighting, and cameras at any timestamp `t` in seconds. From planning to TikTok upload and local disk cleanup, the workflow moves through seven explicit stages:

```mermaid
flowchart TD
    A["1. Plan and pitch<br/>Open-Review-App.cmd Prompt Creator + media-researcher"] --> B["2. Register and validate script<br/>studio.cmd src/check.py ID + Script Review"]
    B --> C["3. Synthesize voice, foley, and captions<br/>studio.cmd src/audio.py ID"]
    C --> D["4. Preview 20-panel storyboard and render MP4 + cover<br/>render.py ID --preview, render.py ID, thumbnail.py ID"]
    D --> E["5. Dailies review in review/<br/>Safe Zones, timecode retakes, or reversible Scrap"]
    E --> F["6. Promote approved cuts to ready-to-publish/<br/>studio.cmd src/publish.py approve ID"]
    F --> G["7. Mark published in published-videos/<br/>Drive backup path + optional local MP4 cleanup"]
```

1. **Plan and pitch:** Choose a genre or mix in **Prompt Creator**. Give the Stage 1 prompt to your agent for at least five original pitches. Click **Refresh Pitches** to compare the cards in `work/pitch-options.json`. Shortlist in chat, then send the selected card's Stage 2 prompt to the same agent or your [optional script writer](#optional-script-handoff).
2. **Register and validate script:** Add your script, runtime (at least 60 seconds), and voice profile (`classic` or `adam`) to the untracked `src/productions/catalog.py` hook described in [templates/production.md](templates/production.md). Run `studio.cmd src/check.py ID` and review/approve lines in **Script Review**.
3. **Synthesize voice, foley, and captions:** Run `studio.cmd src/audio.py ID` to cache ONNX narration takes (`work/voice-cache/`), build `captions.json`, and mix dialogue, foley, and optional instrumental music into 48 kHz stereo WAV stems (`clean.wav` and `mix.wav`).
4. **Preview and encode:** Run `studio.cmd src/render.py ID --preview` to render a 20-panel `storyboard.jpg` on your GPU in roughly one second. Inspect framing, hair fit, lighting, and caption clearance, then encode `TikTok.mp4` (and optional `Scored.mp4`) and render a clean cover with `src/thumbnail.py`.
5. **Dailies review:** Scrub `review/<slug>/TikTok.mp4` in the Review App with TikTok Safe Zones toggled on, log timestamped retake notes if fixes are needed, or archive unwanted drafts into `work/scrapped/`.
6. **Promote to Ready to Publish:** Approve verified cuts with `studio.cmd src/publish.py approve ID` or inside **Dailies Review**. Only verified hashes move or copy into `ready-to-publish/<slug>/` alongside `storyboard.jpg`, `manifest.json`, and `tiktok-upload.txt`.
7. **Publish and reclaim disk space:** After posting to TikTok, click **Mark as Published** (or run `studio.cmd src/publish.py published ID`) to move files to `published-videos/<slug>/`. Back that folder up to Google Drive if desired, then delete heavy local MP4s while keeping tiny JSON/text receipts and `status: published` synced in Obsidian.

## Local Review App (`Open-Review-App.cmd`)

Double-click `Open-Review-App.cmd` in the repository root (or create a Desktop shortcut to it) to launch the localhost Review & Prompt Creator workbench at `http://127.0.0.1:8765/` without typing Python commands.

- **First-run bootstrap:** If `.venv` is missing on a fresh clone, `Open-Review-App.cmd` automatically runs `studio.cmd bootstrap` before opening the app.
- **Existing browser profile & single instance:** Launches into your active default browser profile instead of spawning an isolated profile window. Opening `Open-Review-App.cmd` again while the server is running opens a tab to the active server.
- **Clean shutdown:** Click **Stop Server** in the header (`POST /api/shutdown`) to close the local server cleanly.

| Tab | What it does |
| --- | --- |
| **Script Review** | Runs `check.py` plus `/unslop` linting, lets you pin cue edits, blocks approval until issues resolve and supports reversible Scrap. Copy the prompt for the current agent, or for the writer on retakes in split mode. |
| **Dailies Review** | Streams `review/<slug>/` MP4s (`Space` play/pause, `J`/`L` seek 2s) with TikTok 3:4/UI/caption Safe Zones overlay, 20-panel storyboard lightbox, timecode retake pins, overflow Scrap menu, and cut approval. |
| **Ready to Publish** | Displays SHA-256 verification status, 3:4 cover thumbnail crop guide, copyable `tiktok-upload.txt`, and the **Mark as Published** panel with optional TikTok URL and duplicate `review/` cleanup. |
| **Published** | Lists episodes in `published-videos/<slug>/` with local MP4 size (`Cloud Only` once cleared), `Copy published-videos Path` for Drive backups, direct TikTok URL links, and confirmation-gated **Delete Local Media**. |
| **Scrapped** | Holds archived review cuts from `work/scrapped/` and scrapped scripts with one-click **Restore Script & Video**. |
| **Prompt Creator** | Generates a research prompt, loads editable pitch cards and provides a script prompt after selection. Split mode adds a producer review prompt for the returned draft. |

### Agent handoff via `--inbox`

Any coding agent starts a session cleanly by reading `AGENTS.md`, `STATUS.md`, and running:

```bat
studio.cmd src/review_app.py --inbox
studio.cmd src/review_app.py --inbox --json
```

That outputs all approved scripts waiting for audio/3D scenes, open cue or timecode edit notes, and scrapped episodes in one call.

## Local Obsidian vault (AI brain and quick overview)

Open `studio/Roblox Studio/` as a local vault in [Obsidian](https://obsidian.md/). It stays private and Git-ignored (your `.obsidian/` settings are never overwritten) while serving two roles side-by-side with the Review App:

1. **Persistent AI brain across agents and sessions:** Stores your creative preferences, episode shooting scripts, research sources, series rules, and QA logs in plain Markdown so OMP, Astra, Neon, Codex, Antigravity, or any coding agent can resume work immediately without re-explaining past sessions.
2. **Fast human glance without launching the app:** Lets you read scripts, check YAML `status` tags (`idea`, `script`, `review`, `ready-to-publish`, `published`), browse research notes, and scan mirrored edit feedback straight from Obsidian or `STATUS.md` without starting `Open-Review-App.cmd`.

| Vault path | Purpose |
| --- | --- |
| `studio/Roblox Studio/Welcome.md` | Stable **Creative direction** preferences read before new creative work |
| `studio/Roblox Studio/episodes/` | One note per episode copied from [templates/episode.md](templates/episode.md), holding YAML frontmatter status, shooting script table, clarity audit checks, and review notes mirrored automatically from `src/review_app.py` |
| `studio/Roblox Studio/series/` | Multi-part series bibles and shared continuity rules |
| `studio/Roblox Studio/research/` | Saved `/media-researcher` source notes that also populate the Review App's **Prompt Creator** sidebar |
| `studio/Roblox Studio/qa/` | Visual QA logs, storyboard checks, and comparison test notes |

Run `studio.cmd src/publish.py sync` anytime to sync every episode note's YAML `status` and the root `STATUS.md` table with `review/`, `ready-to-publish/`, and `published-videos/`.

## Repository layout

Git ignores everything by default (`*` in `.gitignore`) and allowlists only reusable tools so private story IP never leaks to GitHub.

### What lives in Git

| Path | Purpose |
| --- | --- |
| `Open-Review-App.cmd` | Double-click Windows launcher for the localhost Review App with auto-bootstrap and single-instance reuse |
| `studio.cmd`, `bootstrap.ps1`, `requirements.txt` | Portable `uv` bootstrapper and isolated Python 3.12 virtual environment runner |
| `src/stage.py`, `src/shaders/` | ModernGL 3.3 forward and shadow renderer (`box`, `ball`, `wedge`, `cone`, `card`), dynamic point lights, bloom, fog, DOF, and PS1/VHS retro passes |
| `src/avatars.py`, `src/faces.py`, `src/lowpoly.py`, `src/motion.py`, `src/roblox_motion.luau`, `src/typography.py` | Solid block-arm character rig, 8 reusable 3D hairstyles, swappable 2D expressions, PS1 low-poly builders, parameterized `Timeline`/`Clip` animation library, Studio Luau rig/telemetry helpers, and pill badges |
| `src/motion_qa.py` | Automated joint/contact telemetry and frame-sequence Motion QA checker (`motion_strip.jpg` generator) |
| `src/narration.py`, `src/audio.py`, `src/soundtrack.py` | Cached local Kokoro (`classic` and `adam`) speech synthesis, foley mixer, and animated caption timing (`captions.json`) |
| `src/check.py`, `src/editor.py`, `src/render.py`, `src/thumbnail.py` | Pre-render validation, 20-panel storyboards, H.264 vertical MP4 encoding, and clean `1080x1920` cover generation |
| `src/stories.py`, `src/publish.py`, `src/review_app.py` | Private `src/productions/` loader, SHA-256 review/publish manifests, `published-videos/` storage cleanup, localhost review UI, `--inbox`, and Prompt Creator |
| `src/roblox_studio_mcp.cmd`, `src/roblox_studio_mcp.py` | Optional Windows launcher, diagnostics (`--check`), and config writer for Roblox Studio's built-in `StudioMCP` |
| `AGENTS.md`, `templates/`, `.agents/skills/` | Shared workspace rules, episode/production templates, and reusable skills for AI agents |

### Bundled AI agent skills

| Skill | License & Purpose |
| --- | --- |
| `.agents/skills/media-researcher/` | Researches horror/progression mechanics, runs the 5-point Story Clarity Audit, and runs a cold-read test before synthesis or 3D work. |
| `.agents/skills/channel-growth/` | Audits TikTok/Instagram/YouTube niche & cross-platform gaps, generates 3-5 hooks, matches sounds, and writes platform upload descriptions. |
| `.agents/skills/lowpoly-analog-horror/` | Guides PS1 low-poly and VHS/CRT analog horror builds (`style='lowpoly'` / `'analog'`) using `src/lowpoly.py` and retro shader passes. |
| `.agents/skills/directing-craft/` | MIT (`laSenu/roblox-in-this-town`) vertical 9:16 directing, 1.5s hook rules, performance continuity, mood staging, and lighting QA for either engine. |
| `.agents/skills/animation-craft/` | Pose-to-pose blocking, anticipation, follow-through, weight transfer, and 30 fps action recipes (`references/recipes.md`). |
| `.agents/skills/roblox-rigging/` | R6/R15/custom `Motor6D`/`Bone` rigging rules, script sanitation, `Rig.inspect()` gate, and Studio MCP tool limits. |
| `.agents/skills/animation-qa/` | Automated `src/motion_qa.py` telemetry/frame validation and calibrated visual motion inspection before full renders. |
| `.agents/skills/creature-animation/` | Non-human crawls, stalks, climbing, pounces, head tracking, and the 12-stage surface climb choreography. |
| `.agents/skills/animation-library/` | Usage and extension contracts for `src/motion.py` (`Timeline`/`Clip`) and `src/roblox_motion.luau`. |
| `.agents/skills/motion-reference-researcher/` | Movement, weight, contact, and horror timing reference analysis (pairs with `media-researcher`). |
| `.agents/skills/roblox-studio-engine/` | MIT (`laSenu/roblox-in-this-town`) strictly opt-in alternate pipeline using live Roblox Studio over `StudioMCP` and `src/roblox_motion.luau`. |
| `.agents/skills/impeccable/` | Apache-2.0 UI craft, Operate-mode layout, contrast, progressive disclosure, and anti-slop review checks. |
| `.agents/skills/ui-ux-pro-max/` | MIT offline Python design-system and UX search tool (`studio.cmd .agents/skills/ui-ux-pro-max/scripts/search.py`). |

### What stays local and private

- `src/productions/`: Private episode registry (`catalog.py`), music/foley score hooks (`scores.py`), and custom scene modules.
- `studio/Roblox Studio/`: Optional local Obsidian vault tracking episode notes, series bibles, research, and QA logs.
- `STATUS.md`: Auto-updated episode status table and manual session handoff notes.
- `work/`: Cached TTS takes (`voice-cache/`), mixed WAV stems, `captions.json`, `review-notes/`, `pitch-options.json`, and reversible `scrapped/` archives.
- `review/`, `ready-to-publish/`, and `published-videos/`: Rendered `TikTok.mp4`, `Scored.mp4`, `storyboard.jpg`, `thumbnail.png`, `manifest.json`, and `tiktok-upload.txt` (with optional post-upload MP4 cleanup in `published-videos/`).

## Tools and AI workflow

- **Visual styles (`roblox`, `lowpoly`, `analog`):** Registered episodes in `src/productions/catalog.py` default to `style='roblox'` (rounded block avatars, smooth lighting, strict `"In this town,"` opener). Pass `style='lowpoly'` for crisp PS1 pixelation/dithering and sharp faceted geometry (`src/lowpoly.py`), or `style='analog'` for heavier VHS tracking, CRT scanlines, and thick analog horror fog (cold tape/broadcast openers allowed).
- The default runtime uses Python 3.12 installed automatically by portable `uv` through `studio.cmd`, OpenGL 3.3 (`moderngl`), `Pillow`, `numpy`, `scipy`, `soundfile`, `imageio-ffmpeg`, Kokoro ONNX (`classic` at 1.3x and `adam` at 1.0x using `am_adam`), and an optional local Obsidian vault.
- **Optional Roblox Studio MCP engine:** If you prefer real Roblox Studio maps, R6 rigs, and Creator Store lighting over the fast headless OpenGL renderer (trading ~16-20s GPU renders for ~15-35 minute uncovered Studio viewport captures), install Roblox Studio, turn on **Assistant > ... > Manage MCP Servers > Enable Studio as MCP Server**, set `StarterPlayer.AvatarJointUpgrade = Disabled` in your `.rbxl` place, and verify with:

  ```bat
  studio.cmd src/roblox_studio_mcp.py --check
  studio.cmd src/roblox_studio_mcp.py --write-omp
  studio.cmd src/roblox_studio_mcp.py --print-config
  ```

  See [.agents/skills/roblox-studio-engine/SKILL.md](.agents/skills/roblox-studio-engine/SKILL.md) before running an episode in Roblox Studio.
- Our studio drives builds with **OMP**, **Astra**, and **Neon** alongside Codex and Antigravity. The repository stays harness-agnostic and model-agnostic so any AI coding agent or human developer can operate it through `AGENTS.md`, `.agents/skills/`, `templates/`, and `studio.cmd`.

## Optional script handoff

**One agent is the default.** Use the same model from pitch through production, with a human or fresh reader for the independent cold read. No extra account, model or settings file is required.

To separate writing from production, create `work/script-handoff.json` locally and refresh the Review App. Example:

```json
{"producer": "Astra", "writer": "Neon"}
```

These are labels, not model connections. Use your own names (letters, digits, underscores or hyphens). The app prepares prompts and files. You decide when to send them. Remove the setting file and refresh to return to solo mode.

1. The producer researches the ideas once and appends cards to `work/pitch-options.json`. Export the current batch in the order you want to present it, replacing the example IDs with at least five real ones:

   ```bat
   studio.cmd src/review_app.py --script-brief id1 id2 id3 id4 id5
   ```

2. Give the writer the resulting `work/NEON-SCRIPTS.md` and your chosen title or number. With another writer label the filename changes accordingly. Each export replaces the temporary brief, not your saved cards or drafts. After card edits, export again or send the selected card's **Copy Neon Prompt** directly.
3. The writer returns timed narration in `work/neon-<pitch-id>-scripts.md` or chat. Give the producer the draft and **Copy Astra Review Prompt**. The producer checks the story and timing, arranges an independent cold read and registers the script. Script retakes go back to the writer.
4. Approve the script before the producer starts audio, animation or editing. Review the resulting cut separately. All settings, pitches, briefs and drafts stay local.

## Quick start

Use Windows x64, Git for Windows, and a GPU driver supporting OpenGL 3.3 with multisampling. Run these commands in Command Prompt outside a cloud-synced folder:

```bat
git clone https://github.com/Zenowk/MothMan-Cafe.git
cd MothMan-Cafe
studio.cmd bootstrap
studio.cmd src/publish.py sync
studio.cmd src/publish.py list
```

After setup, double-click `Open-Review-App.cmd` to open the Review App in your browser. An empty episode list is expected on a fresh clone. `studio.cmd bootstrap` downloads portable `uv` and the default Kokoro voice files, installs Python 3.12 locally, and prepares `.venv`. Run any CLI Python scripts through `studio.cmd`, never a global Python installation. If you move the folder, run `studio.cmd install` to repair `.venv`.

## Narrator voices (`classic` and `adam`)

Productions use Kokoro `am_adam` with two supported profiles: `classic` (primary default, synthesized at 1.0x and played at 1.3x so pace and pitch rise together following the [Classic voice recipe](https://inthistown.io/in-this-town-ai-voice)) and `adam` (normal 1.0x playback).

Save short test lines in a private `work/read.txt` beginning with `In this town,`, then compare both profiles:

```bat
studio.cmd src/audio.py --audition work/read.txt --voices classic adam
```

Listen to `work/auditions/read-playback/comparison.wav` (`classic.wav` and `adam.wav`). Leave at least 0.16s after non-final lines and 0.42s before the episode end so captions never crowd cuts. `check.py ID --audio` reports the total and longest gaps between spoken lines from caption timing, excluding the final hold. Shorten empty gaps before speeding up the voice. Raw speech takes cache inside `work/voice-cache/`; delete that folder to clear cached takes.

## Build an episode

Read [templates/production.md](templates/production.md) to set up `src/productions/catalog.py`, `src/productions/scores.py`, and your private scene module, and copy [templates/episode.md](templates/episode.md) to track notes in Obsidian. Once registered under `ID`, run each gate in order:

```bat
studio.cmd src/check.py ID
studio.cmd src/audio.py ID
studio.cmd src/check.py ID --audio
studio.cmd src/render.py ID --preview
```

Open `review/<slug>/storyboard.jpg` (or inspect it inside **Dailies Review**) for framing, faces, hair fit, lighting contrast, and lower caption clearance before rendering full video. Re-run `audio.py` after script or sound timing edits.

```bat
studio.cmd src/render.py ID
studio.cmd src/render.py ID --scored
studio.cmd src/thumbnail.py ID --time 45.0 --badge "PART 1" --title "SERIES TITLE" --subtitle "HOOK LINE"
studio.cmd src/publish.py sync
studio.cmd src/publish.py list
```

- `studio.cmd src/render.py ID` writes voice-plus-effects `TikTok.mp4` (`1080x1920`, `30 fps`, `48 kHz` stereo) so licensed TikTok music never clashes with background stems.
- Pass `--scored` when you also want `Scored.mp4` with original instrumental audio.
- `studio.cmd src/thumbnail.py` captures a clean caption-free frame at `--time` and composites title typography inside the safe top area for both 9:16 feeds and 3:4 profile grids.
- Review, approve, publish, and reclaim storage using `Open-Review-App.cmd` or the CLI:

```bat
Open-Review-App.cmd
studio.cmd src/review_app.py --inbox
studio.cmd src/publish.py approve ID --cut tiktok --copy
studio.cmd src/publish.py published ID
studio.cmd src/publish.py purge ID
```

Approval checks source timestamps and SHA-256 hashes before staging `TikTok.mp4` (or `Scored.mp4`), `storyboard.jpg`, `manifest.json`, and `tiktok-upload.txt` inside `ready-to-publish/<slug>/`. Marking an episode **published** moves it to `published-videos/<slug>/` for optional Drive backup, and `purge` deletes heavy local MP4s while keeping metadata receipts. Uploading to Google Drive or TikTok stays manual.

## Prompts for your AI agent

Open this repository in any coding agent workspace and give it one stage prompt at a time (or generate customized Stage 1 and Stage 2 prompts inside the Review App's **Prompt Creator** tab):

1. **Research and pitch a story**

	> Read AGENTS.md and my local STATUS.md. Follow .agents/skills/media-researcher/SKILL.md. Research [horror / wuxia / xianxia / cultivation / anime / manga / manhwa / another genre or mix]. Pitch at least five distinct original stories. Keep the broad premise recognizable, but invent the world, characters, rules, scenes and ending. For each title give an "In this town," hook, one rule, four visual beats with a choice, a planted payoff, sequel potential and a music suggestion. Save sources and pitch cards locally. Recommend one, then stop for my selection.

2. **Write and test the script** (solo; in split mode use the writer and producer prompts above)

	> Turn my selection into a self-contained story of at least 60 seconds. Start the narration exactly with "In this town," at zero. Plan short lines for Classic at 1.3x, leave room for reactions and reveals, and use concrete first-person language. Resolve the main question, complete the clarity audit and arrange an independent cold read on the narration alone. Register the script, run studio.cmd src/check.py ID and save the private episode note. Stop for my script approval.

3. **Build cast, audio, and storyboard**

	> Follow templates/production.md and the usage budget in AGENTS.md. Assign only changed work to specialists and reuse unchanged audio, rigs, and helpers. Keep characters strictly in solid Roblox block-arm style with readable silhouettes and expressive faces. Animate camera and body language around shared BEATS timestamps, run check.py and audio checks, inspect the 20-panel storyboard for continuity and caption clearance, and report back before rendering full MP4 cuts.

4. **Render and verify final cuts**

	> Render the selected ID, run FFmpeg stream and decode checks, and verify runtime, sound sync, caption timing, and cover thumbnail framing. Save visual QA and update the local handoff. Leave cuts in review unless explicitly told to run publish.py approve.

5. **Iterate from a reference**

	> Review [link or file] at [timestamps]. Compare the hook, expression, framing, or vocal delivery I flagged with our current sample. Report concrete differences in priority order and test one targeted change on a single excerpt or storyboard frame before reworking the full episode. Keep stable preferences under Creative direction in studio/Roblox Studio/Welcome.md.

## Git hygiene and maintenance

- Keep private files local by never force-adding ignored folders (`review/`, `ready-to-publish/`, `published-videos/`, `work/`, `src/productions/`, `studio/Roblox Studio/`, `STATUS.md`, `backups/`) or placing story characters, scripts, or titles inside tracked files. Always review `git diff --cached` before committing a reusable change.
- Back up private work separately because a fresh Git clone recovers only the shared toolkit.
- Reclaim runtime space by closing the studio and deleting `.tools/`, `.venv/`, and downloaded model files in `assets/voice/` without touching private work. Running `studio.cmd bootstrap` restores the environment.

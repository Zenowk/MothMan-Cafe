# Short-Form 3D Story Video Toolkit

Create vertical 1080x1920, 30 fps Roblox block-avatar and PS1/low-poly analog horror shorts using local GPU rendering, offline voice synthesis, animated punch captions, cover thumbnails, music, and sound effects. No Roblox Studio, Blender, cloud rendering, or paid voice service is required to start, while both **Roblox Studio MCP** and **Blender MCP** are supported as optional 3D workflows.

This repository holds only reusable engine tools, shaders, fonts, agent skills, and blank templates. Every creator keeps their own channel profiles, scripts, monster vaults, 3D scene scripts, character casts, rendered videos, thumbnails, and Obsidian notes strictly private and local.

## How the toolkit works

Every video starts **before scripting** with viral hook patterns and music/sound research, then moves through story validation, reusable monster sourcing, animation blocking, Motion QA, GPU or Studio rendering, review, and storage cleanup:

```mermaid
flowchart TD
    A["0. Channel growth, viral hooks & sounds<br/>channel-growth (first step before scripting)"] --> B["1. Research, pitches & script approval<br/>Prompt Creator + media-researcher + check.py ID"]
    B --> C["2. Monsters, sets, rigs & voice synthesis<br/>src/monsters.py + creature-foundry + src/audio.py ID"]
    C --> D["3. Preview storyboard, block motion & Motion QA<br/>render.py ID --preview + src/motion_qa.py"]
    D --> E["4. Encode MP4 + cover & Dailies Review<br/>render.py ID + thumbnail.py ID -> review/"]
    E --> F["5. Promote approved cuts to ready-to-publish/<br/>studio.cmd src/publish.py approve ID"]
    F --> G["6. Post with platform package & reclaim disk<br/>channel-growth Stage B -> published-videos/"]
```

0. **Channel growth, hooks & music recommendations FIRST (`channel-growth`):** Audit your local channel profile (or research 3-5 top viral shorts in your target niche if starting a fresh channel). Lock **3-5 spoken + muted visual hooks** and **3 music/sound recommendations** (search keywords, target mood/BPM, volume mix, and whether to post clean `TikTok.mp4` for in-app trending audio or `Scored.mp4` with a matching synth bed).
1. **Plan, pitch & validate script (`media-researcher`):** Feed those hook and sound choices into **Prompt Creator** (or your AI agent) for at least five original pitches. Click **Refresh Pitches** to inspect cards in `work/pitch-options.json`, pick one, pass the 5-point Story Clarity Audit + independent cold read, register it in private `src/productions/catalog.py` ([templates/production.md](templates/production.md)), and verify with `studio.cmd src/check.py ID`.
2. **Synthesize voice, foley & captions (`audio.py`):** Run `studio.cmd src/audio.py ID` to cache local Kokoro ONNX voice takes (`work/voice-cache/`), build word-timed `captions.json`, and mix dialogue, foley, and optional instrumental stems into 48 kHz stereo WAV files (`clean.wav` and `mix.wav`).
3. **Source or build 3D creatures & rigs (`creature-foundry` + `src/monsters.py`):** Check your local Monster Vault (`studio.cmd src/monsters.py list`) first so recurring creatures reuse in one second. For new monsters, pick your preferred path: fast procedural/low-poly OpenGL geometry (`src/lowpoly.py`), **Roblox Studio's free native generators** (`generate_avatar` / `generate_mesh` / `segment_mesh`), rigged Creator Store assets, or **optional Blender MCP** (`src/blender_mcp.py`).
4. **Preview storyboard, block motion & pass Motion QA:** Run `studio.cmd src/render.py ID --preview` for a 20-panel `storyboard.jpg` in roughly one second. Compose articulated motion via `src/motion.py` (OpenGL) or `src/roblox_motion.luau` (Roblox Studio), test key action beats with a short 2-5s preview + `studio.cmd src/motion_qa.py`, inspect `motion_strip.jpg`, and fix any contact or snap issues before full capture.
5. **Render, Dailies Review & Ready to Publish:** Encode `TikTok.mp4` (and optional `Scored.mp4`) + clean cover (`src/thumbnail.py`), scrub inside `Open-Review-App.cmd` with TikTok Safe Zones, then promote verified SHA-256 cuts with `studio.cmd src/publish.py approve ID`.
6. **Upload & reclaim local disk space:** Generate platform-tailored TikTok, Instagram Reels, and YouTube Shorts descriptions from `channel-growth`, click **Mark as Published** (or `studio.cmd src/publish.py published ID`), back up `published-videos/<slug>/` if desired, and delete heavy local MP4s while keeping tiny receipts and `status: published` synced in Obsidian.

## How to use the bundled skills

All AI agent skills live in `.agents/skills/` and are discovered automatically by compatible coding agents (OMP, Codex CLI, Claude Code, Antigravity, Cursor, and others). Use this table to pick the right skill for each phase:

| Phase | Bundled skill(s) | What they do & key command / file |
| --- | --- | --- |
| **1. Pre-production hooks & music** | `channel-growth` | **Run first.** Benchmarks your channels or target niche, outputs 3-5 spoken/muted hooks, and recommends 3 matching music/sound options + cut strategy before scripting. Uses `templates/channel-profile.md`. |
| **2. Story research & cold read** | `media-researcher`, `unslop` | Researches genre mechanics, writes 5 original pitches (`work/pitch-options.json`), runs the 5-point Story Clarity Audit + cold-read check, and strips AI prose filler. |
| **3. Creating & reusing 3D monsters** | `creature-foundry`, `roblox-rigging` | Checks local Monster Vault (`studio.cmd src/monsters.py list`) first; bans bare stick-block monsters; routes new creatures through 2D concept approval -> **Roblox Studio free native generators** (`generate_avatar`, `generate_mesh`) or **optional Blender MCP** (`studio.cmd src/blender_mcp.py --check`) or Creator Store -> `Rig.inspect()`. |
| **4. Visual style & directing** | `directing-craft`, `lowpoly-analog-horror`, `roblox-studio-engine` *(opt-in)* | Enforces vertical 9:16 hooks (`0-1.5s`), camera framing, lighting contrast, PS1/VHS shaders (`style='lowpoly'` / `'analog'`, `src/lowpoly.py`), or opt-in Roblox Studio `StudioMCP` capture. |
| **5. Animation blocking & Motion QA** | `animation-craft`, `creature-animation`, `animation-library`, `motion-reference-researcher`, `animation-qa` | Composes layered 30 fps keyframe clips (`src/motion.py`, `src/roblox_motion.luau`), plans quadruped/ceiling crawls (`12-stage` surface climb), studies reference movement mechanics, and runs automated contact/snap/freeze checks via `studio.cmd src/motion_qa.py`. |
| **6. Platform upload packages** | `channel-growth` *(Stage B)* | Generates separate copy-paste captions, hashtags, titles, and sound search hints for TikTok, Instagram Reels, and YouTube Shorts. |
| **7. Review App UI work** *(maintainers)* | `impeccable`, `ui-ux-pro-max` | Offline UX design system and interface craft checks when customizing `src/review_app.py`. |

## Optional 3D engines & MCP setup (Roblox Studio & Blender)

The toolkit's **default renderer** is local headless OpenGL 3.3 (`src/stage.py` + `src/render.py`, ~16-20s per 65s 1080p MP4). You can also opt into live **Roblox Studio MCP**, **Blender MCP**, or both, depending on your preferred workflow:

### Option A: Roblox Studio MCP (`src/roblox_studio_mcp.py`)

Best for authentic R6/R15 Roblox worlds, Creator Store maps, and Roblox Studio's **free built-in 3D AI generators** (`generate_avatar`, `generate_mesh`, `segment_mesh`, `auto_setup_avatar`):

1. **Daily free quota note:** Studio's native generators run on a free daily allowance (view remaining quota inside Studio via **Assistant > `...` > Usage**). Keep paid Robux overage turned **off**; when free quota runs out, switch to Creator Store assets (`search_asset`), saved Monster Vault entries, or Blender MCP.
2. **One-time Studio setup:**
   - Open your `.rbxl` place in Roblox Studio and set `StarterPlayer > AvatarJointUpgrade = Disabled` so scripted `Motor6D` R6 poses work cleanly.
   - Click **Assistant** (top-right) > **`...` > Manage MCP Servers** > turn **Enable Studio as MCP Server** to **On**.
3. **Verify and register MCP config:**
   ```bat
   studio.cmd src/roblox_studio_mcp.py --check
   studio.cmd src/roblox_studio_mcp.py --print-config
   studio.cmd src/roblox_studio_mcp.py --write-omp
   studio.cmd src/roblox_studio_mcp.py --write-antigravity
   ```
   See [.agents/skills/roblox-studio-engine/SKILL.md](.agents/skills/roblox-studio-engine/SKILL.md) before capturing inside Studio.

### Option B: Blender MCP (`src/blender_mcp.py`)

Best for **PS1/low-poly analog horror monsters**, **custom non-humanoid `Armature` rigging**, and **kitbashing or resizing recurring monsters** (exporting `.glb`/`.obj` to OpenGL `src/stage.py` or `.fbx` to Roblox Studio):

1. Install **Blender 3.0+** and the `blender-mcp` addon (`addon.py`) inside Blender **Edit > Preferences > Add-ons**.
2. Open Blender, open the right-hand sidebar (`N`) -> **BlenderMCP** -> click **Connect to MCP server**.
3. Check installation and register MCP in your AI harness:
   ```bat
   studio.cmd src/blender_mcp.py --check
   studio.cmd src/blender_mcp.py --print-config
   studio.cmd src/blender_mcp.py --write-omp
   studio.cmd src/blender_mcp.py --write-antigravity
   ```
   Tip: Use Blender MCP for low-poly silhouettes, rigging, and kitbashing existing meshes; for quick concept-to-3D organic horror beasts in Roblox Studio, pair a 2D A-pose concept image (`store_image`) with `generate_avatar` or `generate_mesh`.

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

1. **Persistent AI brain across agents and sessions:** Stores your creative preferences, channel profile, monster contracts, shooting scripts, research sources, series rules, and QA logs in plain Markdown so any coding agent can resume work immediately without re-explaining past sessions.
2. **Fast human glance without launching the app:** Lets you read scripts, check YAML `status` tags (`idea`, `script`, `review`, `ready-to-publish`, `published`), browse your local Monster Vault and research notes, and scan mirrored edit feedback straight from Obsidian or `STATUS.md` without starting `Open-Review-App.cmd`.

| Vault path | Purpose |
| --- | --- |
| `studio/Roblox Studio/Welcome.md` | Stable **Creative direction** preferences read before new creative work |
| `studio/Roblox Studio/Channel-Profile.md` | Local channel handles, baseline analytics, winning patterns, and upload checklist ([templates/channel-profile.md](templates/channel-profile.md)) |
| `studio/Roblox Studio/monsters/` | Local Monster Vault notes created from [templates/monster.md](templates/monster.md) via `src/monsters.py` |
| `studio/Roblox Studio/episodes/` | One note per episode copied from [templates/episode.md](templates/episode.md), holding YAML frontmatter status, shooting script table, clarity audit checks, and review notes mirrored automatically from `src/review_app.py` |
| `studio/Roblox Studio/series/` | Multi-part series bibles and shared continuity rules |
| `studio/Roblox Studio/research/` | Saved `channel-growth` & `media-researcher` source notes that also populate the Review App's **Prompt Creator** sidebar |
| `studio/Roblox Studio/qa/` | Visual QA logs, Motion QA reports, and comparison test notes |

Run `studio.cmd src/publish.py sync` anytime to sync every episode note's YAML `status` and the root `STATUS.md` table with `review/`, `ready-to-publish/`, and `published-videos/`.

## Repository layout

Git ignores everything by default (`*` in `.gitignore`) and allowlists only reusable tools so private story IP, personal accounts, and renders never leak to GitHub.

### What lives in Git

| Path | Purpose |
| --- | --- |
| `Open-Review-App.cmd` | Double-click Windows launcher for the localhost Review App with auto-bootstrap and single-instance reuse |
| `studio.cmd`, `bootstrap.ps1`, `requirements.txt` | Portable `uv` bootstrapper and isolated Python 3.12 virtual environment runner |
| `src/stage.py`, `src/shaders/` | ModernGL 3.3 forward and shadow renderer (`box`, `ball`, `wedge`, `cone`, `card`), dynamic point lights, bloom, fog, DOF, and PS1/VHS retro passes |
| `src/avatars.py`, `src/faces.py`, `src/lowpoly.py`, `src/motion.py`, `src/roblox_motion.luau`, `src/typography.py` | Solid block-arm character rig, 8 reusable 3D hairstyles, swappable 2D expressions, PS1 low-poly builders, parameterized `Timeline`/`Clip` animation library, Studio Luau rig/telemetry helpers, and pill badges |
| `src/monsters.py`, `src/motion_qa.py` | Local Monster Vault CLI (`work/monsters/catalog.json` + Obsidian notes) and automated Motion QA telemetry/frame validator (`motion_strip.jpg` generator) |
| `src/narration.py`, `src/audio.py`, `src/soundtrack.py` | Cached local Kokoro (`classic` and `adam`) speech synthesis, foley mixer, and animated caption timing (`captions.json`) |
| `src/check.py`, `src/editor.py`, `src/render.py`, `src/thumbnail.py` | Pre-render validation, 20-panel storyboards, H.264 vertical MP4 encoding, and clean `1080x1920` cover generation |
| `src/stories.py`, `src/publish.py`, `src/review_app.py` | Private `src/productions/` loader, SHA-256 review/publish manifests, `published-videos/` storage cleanup, localhost review UI, `--inbox`, and Prompt Creator |
| `src/roblox_studio_mcp.cmd`, `src/roblox_studio_mcp.py`, `src/blender_mcp.py` | Optional Windows launchers, health checks (`--check`), and config writers for Roblox Studio MCP and Blender MCP |
| `AGENTS.md`, `templates/`, `.agents/skills/` | Shared workspace rules, blank Markdown/production/monster/channel templates, and 14 reusable skills for AI agents |

### Bundled AI agent skills

| Skill | License & Purpose |
| --- | --- |
| `.agents/skills/channel-growth/` | **First pre-production step** (channel/niche audit, 3-5 spoken + visual hooks, 3 music/sound recommendations) plus Stage B upload descriptions for TikTok, IG Reels, and YT Shorts. |
| `.agents/skills/media-researcher/` | Researches genre mechanics, writes 5 original pitches aligned with the chosen hook/sound brief, and runs the 5-point Story Clarity Audit + cold-read test. |
| `.agents/skills/creature-foundry/` | Sources and generates 3D monsters via the local Monster Vault (`src/monsters.py`), 2D concept sheets, Roblox Studio free native generators (`generate_avatar` / `generate_mesh`), Creator Store assets, or optional Blender MCP. |
| `.agents/skills/lowpoly-analog-horror/` | Guides PS1 low-poly and VHS/CRT analog horror builds (`style='lowpoly'` / `'analog'`) using `src/lowpoly.py` and retro shader passes. |
| `.agents/skills/directing-craft/` | MIT (`laSenu/roblox-in-this-town`) vertical 9:16 directing, 1.5s hook rules, performance continuity, mood staging, and lighting QA for either engine. |
| `.agents/skills/animation-craft/` | Pose-to-pose blocking, anticipation, follow-through, weight transfer, and 30 fps action recipes (`references/recipes.md`). |
| `.agents/skills/roblox-rigging/` | R6/R15/custom `Motor6D`/`Bone` rigging rules, script sanitation, `Rig.inspect()` gate, and Studio MCP tool contracts. |
| `.agents/skills/animation-qa/` | Automated `src/motion_qa.py` telemetry/frame validation and calibrated visual motion inspection before full renders. |
| `.agents/skills/creature-animation/` | Non-human crawls, stalks, climbing, pounces, head tracking, R15 beast crouching, and the 12-stage surface climb choreography. |
| `.agents/skills/animation-library/` | Usage and extension contracts for `src/motion.py` (`Timeline`/`Clip`) and `src/roblox_motion.luau`. |
| `.agents/skills/motion-reference-researcher/` | Movement, weight, contact, and horror timing reference analysis (pairs with `media-researcher`). |
| `.agents/skills/roblox-studio-engine/` | MIT (`laSenu/roblox-in-this-town`) strictly opt-in alternate pipeline using live Roblox Studio over `StudioMCP`, free daily Studio 3D generators, and `src/roblox_motion.luau`. |
| `.agents/skills/impeccable/` | Apache-2.0 UI craft, Operate-mode layout, contrast, progressive disclosure, and anti-slop review checks. |
| `.agents/skills/ui-ux-pro-max/` | MIT offline Python design-system and UX search tool (`studio.cmd .agents/skills/ui-ux-pro-max/scripts/search.py`). |

### What stays local and private

- `src/productions/`: Private episode registry (`catalog.py`), music/foley score hooks (`scores.py`), and custom scene modules.
- `studio/Roblox Studio/`: Optional local Obsidian vault (`episodes/`, `series/`, `monsters/`, `research/`, `qa/`, `Channel-Profile.md`, `Welcome.md`).
- `STATUS.md`: Auto-updated episode status table and manual session handoff notes.
- `work/`: Cached TTS takes (`voice-cache/`), mixed WAV stems, `captions.json`, `monsters/catalog.json`, `channel-profile.json`, `review-notes/`, `pitch-options.json`, and reversible `scrapped/` archives.
- `review/`, `ready-to-publish/`, and `published-videos/`: Rendered `TikTok.mp4`, `Scored.mp4`, `storyboard.jpg`, `thumbnail.png`, `manifest.json`, and `tiktok-upload.txt` (with optional post-upload MP4 cleanup in `published-videos/`).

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
studio.cmd src/monsters.py list
studio.cmd src/check.py ID
studio.cmd src/audio.py ID
studio.cmd src/check.py ID --audio
studio.cmd src/render.py ID --preview
```

Open `review/<slug>/storyboard.jpg` (or inspect it inside **Dailies Review**) for framing, faces, hair fit, lighting contrast, and lower caption clearance. For animated character or creature beats, validate a 2-5s preview clip with Motion QA before rendering the full cut:

```bat
studio.cmd src/motion_qa.py --telemetry work/qa/telemetry.json --frames-dir work/qa/frames --strip work/qa/motion_strip.jpg
```

Once preview and Motion QA pass, render and sync:

```bat
studio.cmd src/render.py ID
studio.cmd src/render.py ID --scored
studio.cmd src/thumbnail.py ID --time 45.0 --badge "PART 1" --title "SERIES TITLE" --subtitle "HOOK LINE"
studio.cmd src/publish.py sync
studio.cmd src/publish.py list
```

- `studio.cmd src/render.py ID` writes voice-plus-effects `TikTok.mp4` (`1080x1920`, `30 fps`, `48 kHz` stereo) so licensed TikTok music never clashes with background stems.
- Pass `--scored` when you also want `Scored.mp4` with original instrumental audio (recommended when paired with `channel-growth` YouTube Shorts / Reels guidance).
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

Open this repository in any coding agent workspace (OMP, Codex, Claude Code, Antigravity) and run one stage prompt at a time:

1. **Pre-production: audit niche, viral hooks, and music/sounds FIRST (`channel-growth`)**

   > Read AGENTS.md and follow .agents/skills/channel-growth/SKILL.md Stage A first before any story research or scripting. [Use my local Channel-Profile.md / Benchmark 3-5 top viral shorts in <genre/style>]. Output: (1) winning hook formula and pacing, (2) 3-5 distinct 0-3s spoken + muted visual hook options + cover headline options, and (3) 3 music/sound recommendations with exact TikTok/Reels search keywords, target mood/BPM, volume mix, and whether to post clean TikTok.mp4 or Scored.mp4. Stop for my hook and sound selection.

2. **Research and pitch 5 original stories (`media-researcher`)**

   > Follow .agents/skills/media-researcher/SKILL.md using my selected hook and music/sound brief from channel-growth. Research [horror / wuxia / xianxia / cultivation / anime / manga / manhwa / analog horror / mix]. Pitch at least five distinct original stories built around that sound mood and hook shape. For each pitch include title, hook, one-sentence rule, four visual beats, planted payoff, sequel potential, and exact music cue direction. Save notes locally, recommend one, and stop for my selection.

3. **Write and validate the script**

   > Turn my selection into a self-contained script of at least 60 seconds paced for the recommended sound vibe (`In this town,` at 0.00s for `style='roblox'`, or a cold tape/broadcast opener for `lowpoly`/`analog`). Pass the 5-point Story Clarity Audit and an independent cold-read test on the narration alone, register the episode locally, run `studio.cmd src/check.py ID`, save the private episode note, and stop for my script approval.

4. **Source, generate, and bank 3D monsters (`creature-foundry` + `src/monsters.py`)**

   > Follow .agents/skills/creature-foundry/SKILL.md. Run `studio.cmd src/monsters.py list` first to check my local Monster Vault. For new creatures, let me approve a clean front-facing neutral A-pose 2D concept sheet first if helpful, then generate using [Roblox Studio's free native generators (`generate_avatar` / `generate_mesh` via `store_image`) / Creator Store rigged asset / optional Blender MCP via `src/blender_mcp.py`]. Never build hero monsters out of bare stick blocks. Keep dark tones readable with charcoal/slate contrast, run `Rig.sanitize()` and `Rig.inspect()`, show 1 clean test still (`Selection:Set({})`), and bank approved monsters with `studio.cmd src/monsters.py add`.

5. **Rig, block animation, preview, and pass Motion QA**

   > Follow directing-craft, roblox-rigging, animation-craft, creature-animation, animation-library (`src/motion.py` / `src/roblox_motion.luau`), and animation-qa. Capture a 20-panel storyboard (`--preview`) or Place-1 still first. After approval, capture only a short 2-5s @ 30 fps preview of key creature/character movement, run `studio.cmd src/motion_qa.py`, inspect `motion_strip.jpg`, and stop for my motion approval before full capture or render.

6. **Render, verify, and build platform upload packages**

   > Render the verified episode (`TikTok.mp4` and/or `--scored`), run `check.py ID --audio` and FFmpeg decode checks, generate the clean cover with `src/thumbnail.py`, and run `.agents/skills/channel-growth/SKILL.md` Stage B to create tailored TikTok, Instagram Reels, and YouTube Shorts descriptions, hashtags, and sound notes. Leave cuts in `review/` unless explicitly told to run `publish.py approve`.

7. **Alternative visual style: PS1 low-poly or VHS analog horror (`lowpoly-analog-horror`)**

   > Follow `.agents/skills/lowpoly-analog-horror/SKILL.md` and `src/lowpoly.py` using `style='lowpoly'` or `style='analog'` inside the local OpenGL renderer (optionally paired with Blender MCP faceted `.glb`/`.obj` exports). Deliver the 20-panel storyboard before rendering the full cut.

## Optional script handoff (split writer mode)

**One agent is the default.** Use one model from channel research through production, with a human or fresh reader for the independent cold read. To separate scriptwriting from production, create `work/script-handoff.json` locally and refresh the Review App:

```json
{"producer": "ProducerAgent", "writer": "WriterAgent"}
```

These are labels, not hard-coded model connections. Remove the JSON file and refresh to return to solo mode.

1. The producer runs `channel-growth` + `media-researcher`, saves `work/pitch-options.json`, and exports a brief:
   ```bat
   studio.cmd src/review_app.py --script-brief id1 id2 id3 id4 id5
   ```
2. Send the generated `work/<WRITER>-SCRIPTS.md` brief and chosen pitch to the writer.
3. The writer returns timed Markdown narration; the producer verifies with `check.py ID` + cold read before starting audio or 3D production.

## Harness compatibility and workspace settings

- The toolkit works with any coding harness (OMP, Codex CLI, Claude Code, Antigravity, Cursor) through `AGENTS.md`, `.agents/skills/`, `templates/`, and `studio.cmd`.
- Keep session token/quota usage efficient in OMP by enabling earlier auto-compaction (`omp config set compaction.thresholdPercent 50`) and reserving higher reasoning levels for rigging fixes or scene composition rather than file checks.

## Git hygiene and maintenance

- Keep private files local by never force-adding ignored folders (`review/`, `ready-to-publish/`, `published-videos/`, `work/`, `src/productions/`, `studio/Roblox Studio/`, `STATUS.md`, `backups/`) or placing story characters, channel handles, scripts, or titles inside tracked files. Always review `git diff --cached` before committing a reusable change.
- Back up private work separately because a fresh Git clone recovers only the shared toolkit.
- Reclaim runtime space by closing the studio and deleting `.tools/`, `.venv/`, and downloaded model files in `assets/voice/` without touching private work. Running `studio.cmd bootstrap` restores the environment.

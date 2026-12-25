# Short-Form & Long-Form 3D Horror Story Video Toolkit

Render vertical **9:16** shorts (`1080x1920`) and **16:9** anthologies (`1920x1080`) with Blender EEVEE, offline voice synthesis, animated captions, thumbnails, music and sound effects. Three.js still directs existing scenes and renders the low-poly and analog presets.

Install Blender 5.3 for the default renderer. No Node.js, Roblox Studio, cloud rendering or paid voice service is required. Both **Roblox Studio MCP** and **Blender MCP** are optional authoring tools.

## What this toolkit does (and why it exists)

Most creators run into two walls with AI video workflows:
1. **Slop and view jails:** Posting random formats, slow openings that lose viewers with the sound muted, janky stick-figure rigs, or under-60-second clips that earn zero on TikTok Creator Rewards and fall short of YouTube's long-form watch-hour requirements.
2. **Broken cross-platform sizing:** Cropping a 16:9 YouTube video into 9:16 cuts off half the scene and hurts retention on both apps.

This toolkit solves both by building episodes out of **modular `65-90s` 3D scenes** rendered natively at **both `9:16` and `16:9`**:
- **One creative asset feeds both payouts:** Ship each `65-90s` chapter natively in `9:16` (`TikTok.mp4` for `61s+` TikTok Creator Rewards, Shorts, and Reels) to find hits quickly, then render 4-6 winners in native `16:9` (`YouTube.mp4`) and stitch them with `src/compile_longform.py` into an **8-10+ minute YouTube Long-Form anthology** with mid-roll ad eligibility and `youtube-chapters.txt`.
- **Built-in retention & monetization discipline:** Tracks your median ("Normal") views, spots `>=3x` median hits for 5-video follow-up streaks, verifies Frame 1 (`0.0s`) works with the sound muted (`frame1-hook.png`), flags >12-15s flat pacing stretches (`src/check.py`), and verifies 3D motion telemetry (`src/motion_qa.py`) before spending time on full renders.
- **Public vs. private boundaries:** The public repository excludes production files by default. You choose whether to sync work with collaborators or send selected material to a provider.

## How the workflow runs end-to-end

```mermaid
flowchart TD
    A["0. Channel growth, 3x hit audit & sound lookup<br/>src/channel_metrics.py + channel-growth (FIRST step)"] --> B["1. Research, 5 pitches & pacing check<br/>Prompt Creator + media-researcher + check.py ID"]
    B --> C["2. Monster Vault, Studio/Blender & voice stems<br/>src/monsters.py + creature-foundry + src/audio.py ID"]
    C --> D["3. Frame-1 muted hook check, storyboard & Motion QA<br/>render.py ID --preview + src/motion_qa.py"]
    D --> E["4. Native 9:16 & 16:9 renders + covers<br/>render.py ID (--aspect 16:9) + thumbnail.py ID"]
    E --> F["5. Optional 8-10+ min YouTube Anthology<br/>studio.cmd src/compile_longform.py"]
    F --> G["6. Dailies Review, Ready to Publish & Cleanup<br/>Open-Review-App.cmd -> publish.py -> channel-growth"]
```

0. **Channel growth, median audit & music/sound lookup FIRST (`channel-growth` + `src/channel_metrics.py`):** Before writing a script, check your local channel metrics (`studio.cmd src/channel_metrics.py report`) or benchmark 3-5 viral shorts in one consistent niche lane. Lock **3-5 spoken + muted Frame-1 hooks** and **3 music/sound recommendations** (TikTok/Reels search keywords, mood/BPM, volume mix, and cut choice).
1. **Pitch, script & retention pacing audit (`media-researcher` + `src/check.py`):** Turn the brief into 5 original pitches inside `work/pitch-options.json`, pick one, pass the 5-point Story Clarity Audit + cold read, register it in private `src/productions/catalog.py` ([templates/production.md](templates/production.md)), and run `studio.cmd src/check.py ID` to verify narration, `61s+` TikTok length, short hook timing, and `10-15s` beat resets.
2. **Audio synthesis & captions (`src/audio.py`):** Run `studio.cmd src/audio.py ID` to cache local Kokoro ONNX dialogue takes (`work/voice-cache/`), build word-timed `captions.json`, and mix `clean.wav` (voice + SFX for TikTok trending overlays) and `mix.wav` (voice + SFX + original music for YouTube / `Scored.mp4`).
3. **Create or reuse 3D monsters & rigs (`creature-foundry` + `src/monsters.py`):** Check your local Monster Vault (`studio.cmd src/monsters.py list`) first so recurring creatures load in one second. For new creatures, load rigged `.glb` models directly into Three.js (`loadGLB` in `src/three_engine/props.js`), use **Roblox Studio's free native generators** (`generate_avatar` / `generate_mesh` / `segment_mesh`), rigged Creator Store models, or **optional Blender MCP** (`src/blender_mcp.py`).
4. **Inspect Frame-1 muted hook, storyboard & Motion QA (`render.py --preview` + `motion_qa.py`):** Run `studio.cmd src/render.py ID --preview` to generate `frame1-hook.png` and `storyboard.jpg` (featuring the `0.00s` & `1.00s` Muted Scroll-Stop Check at the top). For articulated character or creature actions, run a 2-5s preview through `studio.cmd src/motion_qa.py` and inspect `motion_strip.jpg` before full capture.
5. **Render native `9:16` + optional `16:9` YouTube cuts & thumbnails:** Run `render.py ID` for `TikTok.mp4` (`1080x1920`, optional `--scored`), pass `--aspect 16:9` for native `YouTube.mp4` (`1920x1080`, zero cropping), and generate both `9:16` and `16:9` covers with `src/thumbnail.py`. Stitch 4-6 episodes into an 8-10+ minute YouTube video with `src/compile_longform.py`.
6. **Review, approve, post & free local disk space:** Inspect cuts in `Open-Review-App.cmd`, promote via `publish.py approve`, generate platform-tailored captions/titles with `channel-growth` Stage B, then click **Mark as Published** to move media to `published-videos/` for backup and optional MP4 cleanup.

## Concrete examples (copy-paste CLI workflow)

### Example 1: Log views, find your `3x` hits, and trigger a 5-video streak

```bat
studio.cmd src/channel_metrics.py log --platform tiktok --title "Never Answer At 2 AM" --views 18400 --series-format "town-rule" --duration 72
studio.cmd src/channel_metrics.py log --platform youtube --kind longform --title "5 Night Rules Anthology" --views 12500 --series-format "town-rule" --duration 520
studio.cmd src/channel_metrics.py report
```

Prints each platform's median ("Normal") views across the last 20 posts, flags `HIT (>=3x)` / `BREAKOUT (>=5x)` videos, alerts when a streak is active (next 5 videos stay in that winning format), warns after 20+ posts with zero 3x hits, and tracks TikTok `61s+` and YouTube `8+ min` readiness.

### Example 2: Check retention pacing, inspect Frame 1 muted hook, and render `9:16`

```bat
studio.cmd src/check.py ep01
studio.cmd src/audio.py ep01
studio.cmd src/check.py ep01 --audio
studio.cmd src/render.py ep01 --preview
```

Open `review/<slug>/frame1-hook.png` and `review/<slug>/storyboard.jpg` first: confirm `0.00s` grabs attention with sound off and `10-15s` beat resets stay tight before encoding:

```bat
studio.cmd src/render.py ep01
studio.cmd src/thumbnail.py ep01 --time 45.0 --title "NOT MY DAD" --accent "#ff3333" --text-pos bottom --zoom 1.15 --focus 0.5,0.45
```

`src/thumbnail.py` enforces a **3-word max** by default, supports `--video <mp4>` or `--image <png>` (handy for Roblox Studio or analog horror cuts), grades to match `--style roblox|analog`, and writes `<name>-grid-check.png` so you can verify half-second legibility at actual `180x240` phone-grid size.

### Example 3: Render native `16:9` episodes and compile an `8-10 min` YouTube anthology

Because your scenes live in 3D, you never crop portrait video for YouTube. Render each episode natively at `1920x1080`, build a widescreen cover (`thumbnail-youtube.png`), and stitch 4-6 stories together with `src/compile_longform.py`:

```bat
studio.cmd src/render.py ep01 --aspect 16:9 --preview
studio.cmd src/render.py ep01 --aspect 16:9
studio.cmd src/thumbnail.py ep01 --aspect 16:9 --time 45.0 --title "NEVER LOOK UP" --accent "#ffe047"
studio.cmd src/compile_longform.py --episodes ep01 ep02 ep03 ep04 ep05 --title "5 HORROR RULES AFTER MIDNIGHT" --out review/Rules-Anthology/YouTube.mp4
```

You can also compile any folder of local `1920x1080` MP4s (including Roblox Studio captures):

```bat
studio.cmd src/compile_longform.py --files ep1.mp4 ep2.mp4 ep3.mp4 ep4.mp4 --titles "The Hallway Rule" "The Porch Light" "Midnight Knock" "Cellar Door" --out review/My-Anthology/YouTube.mp4
```

That normalizes loudness across stories, inserts crisp `1920x1080` chapter cards, writes `youtube-chapters.txt` (`0:00 ...`), and confirms whether total runtime clears `8:00` for YouTube mid-roll ads.

### Example 4: Reuse or build 3D monsters (`src/monsters.py` + Studio / Blender)

```bat
studio.cmd src/monsters.py list
studio.cmd src/monsters.py add shadow-guard --name "Shadow Guardian" --engine roblox-studio --rig r15 --asset-id rbxassetid://123456 --scale 1.25 --tags "horror,bulky,horned" --status approved
studio.cmd src/blender_mcp.py --check
```

### Example 5: Review a rendered video and generate an OMP retake prompt (`src/video_review.py`)

```bat
studio.cmd src/video_review.py review/<slug>/TikTok.mp4
```

Extracts 1 fps timeline contact sheets (`sheet_1.jpg`, `sheet_2.jpg`), `frame1_0.0s.png`, audio stats, and auto-flagged dark/blown-out/void stills so `video-critic` can inspect every second and write a targeted retake prompt for OMP.

## How to use the bundled skills

All AI agent skills live in `.agents/skills/` and load automatically in compatible coding harnesses (OMP, Codex CLI, Claude Code, Antigravity, Cursor):

| Phase | Bundled skill(s) | Purpose & key tool |
| --- | --- | --- |
| **0. Hooks, niche math & sounds** | `channel-growth` *(Stage A1)* | **Run first.** Runs `src/channel_metrics.py report`, keeps one Semantic ID lane, generates 3-5 spoken + muted hooks, and recommends 3 music/sound directions + cut choices before scripting. |
| **1. Story pitches, clarity & viral check** | `media-researcher`, `channel-growth` *(Stage A2)*, `unslop` | Researches genre mechanics, writes 5 original pitches (`work/pitch-options.json`), runs the Story Clarity Audit + cold read, and benchmarks the drafted script against real viral TikTok/Shorts/Reels (`Stage A2`) before `audio.py`. |
| **2. Creating & reusing monsters** | `creature-foundry`, `roblox-rigging` | Checks local Monster Vault (`studio.cmd src/monsters.py list`) first; bans bare stick-block monsters; routes new creatures through 2D concept approval -> Roblox Studio free generators (`generate_avatar`, `generate_mesh`) or optional Blender MCP (`src/blender_mcp.py`) or Creator Store -> `Rig.inspect()`. |
| **3. Directing, style & retention** | `directing-craft`, `lowpoly-analog-horror`, `roblox-studio-engine` *(opt-in)* | Enforces the Frame-1 (`0.0s`) muted hook gate (`frame1-hook.png`), 10-15s beat resets, dual `9:16` / `16:9` framing, PS1/VHS retro styles (`style='lowpoly'` / `'analog'` in `stage_host.html`), or opt-in Roblox Studio `StudioMCP` capture. |
| **4. Animation & Motion QA** | `animation-craft`, `creature-animation`, `animation-library`, `motion-reference-researcher`, `animation-qa` | Composes layered 30 fps clips (`src/three_engine/motion.js`, `src/motion.py`, `src/roblox_motion.luau`), choreographs non-human crawls/climbs, studies reference mechanics, and runs automated defect detection via `studio.cmd src/motion_qa.py`. |
| **5. Final cut review & retake prompt** | `video-critic` | Runs `studio.cmd src/video_review.py <mp4>`, inspects `sheet_*.jpg` + stills against captions, ranks timestamped defects, and writes a surgical copy-paste retake prompt for OMP. |
| **6. Platform upload packages** | `channel-growth` *(Stage B)* | Generates separate copy-paste captions, hashtags, titles, and sound search hints for TikTok `61s+`, IG Reels, YT Shorts, and YT Long-Form (`youtube-chapters.txt`). |
| **7. Review App UI** *(maintainers)* | `impeccable`, `ui-ux-pro-max` | Offline UX design system and interface checks when updating `src/review_app.py`. |

## Optional 3D engines & MCP setup (Roblox Studio & Blender)

Install **Blender 5.3** for EEVEE storyboards, covers and final cuts. Set `BLENDER_BIN` to the executable if Blender is not on PATH or in its standard Windows installation folder. No MCP connection is required. Use a project-relative `.blend` scene with an active camera and an animated timeline, or keep an existing rigid Three.js scene. JS scenes still need Playwright and Edge/Chromium for direction. Use native Blender for skinned characters and instanced geometry. The `lowpoly` and `analog` presets keep their WebGL effects. Optional authoring integrations:

### Option A: Roblox Studio MCP (`src/roblox_studio_mcp.py`)

Best for authentic R6/R15 Roblox worlds, Creator Store props, and Roblox Studio's **free built-in 3D AI generators** (`generate_avatar`, `generate_mesh`, `segment_mesh`, `auto_setup_avatar`):

1. **Free daily quota note:** Studio's native generators run on a free daily allowance (view quota in Studio via **Assistant > `...` > Usage**). Keep paid Robux overage turned **off**; if you hit the daily cap, fall back to your Monster Vault, Creator Store assets (`search_asset`), or Blender MCP.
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
   Read [.agents/skills/roblox-studio-engine/SKILL.md](.agents/skills/roblox-studio-engine/SKILL.md) before capturing inside Studio.

### Option B: Blender MCP (`src/blender_mcp.py`)

Best for **PS1/low-poly analog horror monsters**, **custom non-humanoid `Armature` rigging**, and **kitbashing or resizing recurring monsters** (exporting `.glb`/`.gltf` straight into Three.js `loadGLB()` or `.fbx` to Roblox Studio):

1. Install **Blender 3.0+** and the `blender-mcp` addon (`addon.py`) inside Blender **Edit > Preferences > Add-ons**.
2. Open Blender, open the sidebar (`N`) -> **BlenderMCP** -> click **Connect to MCP server**.
3. Check installation and register MCP in your AI harness:
   ```bat
   studio.cmd src/blender_mcp.py --check
   studio.cmd src/blender_mcp.py --print-config
   studio.cmd src/blender_mcp.py --write-omp
   studio.cmd src/blender_mcp.py --write-antigravity
   ```

## Local Review App (`Open-Review-App.cmd`)

Double-click `Open-Review-App.cmd` in the repository root (or create a Desktop shortcut to it) to launch the localhost Review & Prompt Creator workbench at `http://127.0.0.1:8765/` without typing Python commands.

- **First-run bootstrap:** If `.venv` is missing on a fresh clone, `Open-Review-App.cmd` runs `studio.cmd bootstrap` automatically before opening the app.
- **Existing browser profile & single instance:** Launches into your active default browser profile instead of spawning an isolated window. Opening `Open-Review-App.cmd` again opens a tab to the running server.
- **Clean shutdown:** Click **Stop Server** in the header (`POST /api/shutdown`) to close the server cleanly.

| Tab | What it does |
| --- | --- |
| **Script Review** | Runs `check.py` plus `/unslop` linting, lets you pin cue edits, blocks approval until issues resolve, and supports reversible Scrap. |
| **Dailies Review** | Streams `review/<slug>/` MP4s (`Space` play/pause, `J`/`L` seek 2s) with TikTok Safe Zones overlay, 20-panel storyboard lightbox, timecode retake pins, overflow Scrap menu, and cut approval. |
| **Ready to Publish** | Displays SHA-256 verification status, 3:4 cover crop guide, copyable `tiktok-upload.txt`, and **Mark as Published** with optional upload URL tracking. |
| **Published** | Lists episodes in `published-videos/<slug>/` with local MP4 size (`Cloud Only` once cleared), Drive backup path copy, and confirmation-gated **Delete Local Media**. |
| **Scrapped** | Holds archived cuts from `work/scrapped/` and scrapped scripts with one-click **Restore Script & Video**. |
| **Prompt Creator** | Generates research prompts, loads editable pitch cards, and builds stage prompts for your coding agent. |
| **Skills** | Browse stage presets, edit private copies, test fields and restore earlier versions without changing bundled Markdown. |

### Direct a revision in the Review App

Existing installations: run `studio.cmd install` after updating the dependencies. Start the app as usual. Choose **Settings > Appearance > Navigation** for top tabs or a collapsible tree. On a small screen use **Menu** for stages and **Queue** for items in a stage.

1. In **Dailies Review**, set In and Out in seconds or drag the waveform. Out is excluded. Check **Time range** and **Audio clip**, then **Mark first frame**. Circle the prop with **Ellipse** and choose **Save to prompt**. For a script, choose **Use in prompt** on the cue instead.
2. In **Agent**, select **Targeted Retake**, **Propose** and **Directed**. Describe the desired result. Lock dialogue and music. Review each attachment, the marked region and the exact text. References like `@F1` are ordered by the tray. Only pinned earlier exchanges go to a model.
3. **Copy with manifest** works without a connection. Attach the listed derivatives manually, then paste the complete JSON reply under **Review a copied reply offline**. Or open **Settings > Connections**, save a named Agent profile and consent to the small inference test. Select the verified model in Agent. **Review and run** requires separate confirmation of the current payload and destination. A two-call budget permits one repeat of the same request on malformed output. No alternate route is tried.
4. Compare options and check only the changes to keep. **Apply checked** writes a private draft or a timecoded note, not an approval. Reopen the thread for undo or branch from a turn. A changed source requires a new preview. Private draft edits take precedence over the unchanged catalog while its source revision matches. Review the script, storyboard, motion and cut separately before promotion.

In **Prompt Creator**, **Use in Agent** starts a separate brainstorm with the selected inspiration, format, voice, references and locks. Save a card and choose **Select for scripting** to see its script prompt. A shortlist does not unlock it. After editing, save and select the new version.

Keys are session-only unless saved with Windows Credential Manager. Use **Forget key** before changing a remembered destination. Use only trusted local endpoints. Provider retention and charges may apply. Profiles, thread history, overlays, auditions and private presets stay in `work/review-workspace/`, outside both the toolkit and production data sync. Applied pitch cards and review notes still use the existing private production files.

In **Script Review**, open **Voice audition** for a cue. Kokoro remains offline by default. A verified Speech profile enables supported OpenAI Realtime, Gemini speech or compatible Custom TTS. Review the exact words and directions separately. Compare A and B at matched loudness. Confirm the words and caption timing before choosing a take. Timing without provider timestamps is an estimate. A recorded cue requires separate replacement consent. `studio.cmd src/audio.py ID` uses selected takes without contacting a provider. Check `studio.cmd src/check.py ID` before synthesis and add `--audio` afterwards.

### Agent handoff via `--inbox`

Any coding agent starts cleanly by reading `AGENTS.md`, `STATUS.md`, and running:

```bat
studio.cmd src/review_app.py --inbox
studio.cmd src/review_app.py --inbox --json
```

## Local Obsidian vault (AI brain and quick overview)

Open `studio/Roblox Studio/` as a local vault in [Obsidian](https://obsidian.md/). It stays private and Git-ignored (your `.obsidian/` settings are never overwritten):

| Vault path | Purpose |
| --- | --- |
| `studio/Roblox Studio/Welcome.md` | Stable **Creative direction** preferences read before new creative work |
| `studio/Roblox Studio/Channel-Profile.md` | Local channel handles, Semantic ID lane, YPP 6-point checklist, and baseline stats ([templates/channel-profile.md](templates/channel-profile.md)) |
| `studio/Roblox Studio/monsters/` | Local Monster Vault notes synced by `src/monsters.py` ([templates/monster.md](templates/monster.md)) |
| `studio/Roblox Studio/episodes/` | One note per episode copied from [templates/episode.md](templates/episode.md), tracking frontmatter status, scripts, clarity checks, and review notes |
| `studio/Roblox Studio/series/` | Multi-part series bibles and continuity rules |
| `studio/Roblox Studio/research/` | Saved `channel-growth` & `media-researcher` research notes feeding **Prompt Creator** |
| `studio/Roblox Studio/qa/` | Visual QA and Motion QA logs |

Run `studio.cmd src/publish.py sync` anytime to sync note statuses and the root `STATUS.md` table.

## Repository layout

Git ignores everything by default (`*` in `.gitignore`) and allowlists only reusable tools so private story IP, accounts, and outputs never reach GitHub.

### What lives in Git

| Path | Purpose |
| --- | --- |
| `Open-Review-App.cmd` | Double-click Windows launcher for the localhost Review App with auto-bootstrap and single-instance reuse |
| `studio.cmd`, `bootstrap.ps1`, `requirements.txt` | Portable `uv` bootstrapper and isolated Python 3.12 virtual environment runner |
| `src/three_engine/`, `src/three_render.py` | Offline vendored Three.js (MIT, `three@0.174.0`, `GLTFLoader`, `RoundedBoxGeometry`, `EffectComposer` + `UnrealBloomPass`), WebGL2 `stage_host.html` (`9:16` & `16:9` + `roblox`/`lowpoly`/`analog` styles + subtle edge vignette + interactive scrubber), beveled Roblox-style `avatars.js` (`RoundedBoxGeometry` limbs/head, procedural flannel/hoodie/jacket/stripes outfits, elbows/knees, 9 hairstyles incl. hood, flush transparent `CanvasTexture` faces), `motion.js` (velocity-continuous `keyframes` + acting clips), `props.js` (procedural wood/tile PBR textures, rooms/crates/lamps/props, and `loadGLB` with deterministic `THREE.AnimationMixer` playback via `setAnimationTime(t)`), `demo_scene.js`, and headless Playwright/Edge GPU driver |
| `src/motion.py`, `src/roblox_motion.luau`, `src/roblox_actors.luau`, `src/studio_capture.py` | Python motion helpers, Roblox Studio Luau rig/IK/telemetry helpers, clip-driven Studio actors (catalog avatars, block-head faces, scrubbed `AnimationTrack`s), and a persistent StudioMCP capture client |
| `src/monsters.py`, `src/motion_qa.py`, `src/video_review.py`, `src/channel_metrics.py` | Local Monster Vault CLI, automated Motion QA telemetry/frame checker (`motion_strip.jpg`), post-render MP4 forensics extractor (`sheet_*.jpg`), and median/3x-hit/streak analyzer |
| `src/narration.py`, `src/audio.py`, `src/soundtrack.py` | Cached local Kokoro (`classic` and `adam`) speech synthesis, foley mixer, and animated caption timing (`captions.json`) |
| `src/check.py`, `src/editor.py`, `src/render.py`, `src/thumbnail.py`, `src/compile_longform.py` | Pre-render + pacing validation, Frame-1 muted hook + 20-panel storyboards, `9:16` + `16:9` H.264 encoding, covers, and 8-10+ min YouTube anthology compiler |
| `src/stories.py`, `src/publish.py`, `src/review_app.py` | Private `src/productions/` loader, SHA-256 manifests, `published-videos/` cleanup, localhost review UI, `--inbox`, and Prompt Creator |
| `src/roblox_studio_mcp.cmd`, `src/roblox_studio_mcp.py`, `src/blender_mcp.py` | Optional Windows launchers, health checks (`--check`), and harness MCP config writers for Roblox Studio and Blender |
| `AGENTS.md`, `templates/`, `.agents/skills/` | Shared workspace rules, blank Markdown/production/monster/channel templates, and reusable agent skills |

### Bundled AI agent skills

| Skill | Purpose |
| --- | --- |
| `.agents/skills/channel-growth/` | Three-stage growth skill (kept in one skill to save agent context): **(A1)** `channel_metrics.py` median/3x-hit/streak audit + hooks + 3 sound recommendations, **(A2)** pre-audio viral script benchmark against TikTok/Shorts/Reels, and **(B)** platform upload packages. |
| `.agents/skills/media-researcher/` | Researches genre mechanics, writes 5 original pitches aligned with the chosen hook/sound brief, and runs the 5-point Story Clarity Audit + cold read. |
| `.agents/skills/creature-foundry/` | Sources and generates 3D monsters via local Monster Vault (`src/monsters.py`), 2D concept sheets, Roblox Studio free generators (`generate_avatar` / `generate_mesh`), Creator Store assets, or optional Blender MCP. |
| `.agents/skills/lowpoly-analog-horror/` | Guides PS1 low-poly and VHS/CRT analog horror builds (`style='lowpoly'` / `'analog'`) using Three.js retro modes and optional Blender MCP `.glb` exports. |
| `.agents/skills/directing-craft/` | MIT (`laSenu/roblox-in-this-town`) Frame-1 muted scroll-stop rules, 10-15s beat resets, dual `9:16`/`16:9` framing, and lighting QA for either engine. |
| `.agents/skills/animation-craft/` | Pose-to-pose blocking, anticipation, follow-through, weight transfer, and 30 fps action recipes (`references/recipes.md`). |
| `.agents/skills/roblox-rigging/` | R6/R15/custom `Motor6D`/`Bone` rigging rules, script sanitation, `Rig.inspect()` gate, and Studio MCP tool contracts. |
| `.agents/skills/animation-qa/` | Automated `src/motion_qa.py` telemetry/frame validation and calibrated visual motion inspection before full renders. |
| `.agents/skills/video-critic/` | Post-render MP4 inspection via `src/video_review.py`: checks decoded frames against captions/story rules, ranks exact timestamped defects, and generates targeted OMP retake prompts. |
| `.agents/skills/creature-animation/` | Non-human crawls, stalks, climbing, pounces, head tracking, R15 beast crouching, and the 12-stage surface climb choreography. |
| `.agents/skills/animation-library/` | Usage and extension contracts for `src/motion.py` (`Timeline`/`Clip`) and `src/roblox_motion.luau`. |
| `.agents/skills/motion-reference-researcher/` | Movement, weight, contact, and horror timing reference analysis (pairs with `media-researcher`). |
| `.agents/skills/roblox-studio-engine/` | MIT (`laSenu/roblox-in-this-town`) strictly opt-in alternate pipeline using live Roblox Studio over `StudioMCP`, free daily Studio 3D generators, and `src/roblox_motion.luau`. |
| `.agents/skills/targeted-retake/` | Directs a focused fix for a marked frame, time range, and optional sound reference without modifying approved cuts. |
| `.agents/skills/voice-direction/` | Directs one speaker on a selected cue at matched loudness while keeping script, captions, and recorded takes separate. |
| `.agents/skills/impeccable/` | Apache-2.0 UI craft, Operate-mode layout, contrast, and anti-slop review checks. *(maintainer)* |
| `.agents/skills/ui-ux-pro-max/` | MIT offline Python design-system search tool (`studio.cmd .agents/skills/ui-ux-pro-max/scripts/search.py`). *(maintainer)* |
| `.agents/skills/ponytail/` | MIT scoping discipline for shared toolkit code (`src/*.py`, `src/three_engine/`, `templates`). *(maintainer)* |

### What stays local and private

- `src/productions/`: Private episode registry (`catalog.py`), music/foley score hooks (`scores.py`), and custom scene modules.
- `studio/Roblox Studio/`: Optional local Obsidian vault (`episodes/`, `series/`, `monsters/`, `research/`, `qa/`, `Channel-Profile.md`, `Welcome.md`).
- `STATUS.md`: Auto-updated episode status table and manual session handoff notes.
- `work/`: Cached TTS takes (`voice-cache/`), mixed WAV stems, `captions.json`, `monsters/catalog.json`, `channel-profile.json`, `review-notes/`, `pitch-options.json`, and reversible `scrapped/` archives.
- `review/`, `ready-to-publish/`, and `published-videos/`: Rendered `TikTok.mp4`, `Scored.mp4`, `YouTube.mp4`, `frame1-hook.png`, `storyboard.jpg`, `thumbnail.png`, `thumbnail-youtube.png`, `youtube-chapters.txt`, `manifest.json`, and `tiktok-upload.txt`.

## Adapting this toolkit for another niche (what to keep vs. remove)

Out of the box, the defaults, prompt recipes, retro passes, and voice pacing target **horror storytelling** (creatures, town rules, low-poly VHS dread). Because the horror add-ons are decoupled from the core Three.js/audio pipeline, you can trim or swap pieces cleanly without breaking `render.py`, `audio.py`, `publish.py`, or `review_app.py`:

### Safe-to-remove horror & optional files

| If your channel does not need... | Safely delete these files/folders | Notes |
| --- | --- | --- |
| **Monsters / non-human creatures** | `.agents/skills/creature-foundry/`, `.agents/skills/creature-animation/`, `src/monsters.py`, `templates/monster.md` | No core Python module imports `monsters.py`; or keep `monsters.py` and repurpose it for recurring pets, mechs, or NPC casts. |
| **PS1 / VHS analog horror visuals** | `.agents/skills/lowpoly-analog-horror/` | Delete if you only render clean stylized scenes (`style='roblox'` in `stage_host.html`). |
| **Roblox Studio MCP pipeline** | `.agents/skills/roblox-studio-engine/`, `.agents/skills/roblox-rigging/`, `src/roblox_studio_mcp.py`, `src/roblox_studio_mcp.cmd`, `src/roblox_motion.luau`, `src/roblox_actors.luau`, `src/studio_capture.py` | Optional for offline EEVEE and Three.js rendering. |
| **Blender MCP modeling helper** | `src/blender_mcp.py` | Delete if you do not use Blender. |
| **Review App UI design skills** | `.agents/skills/impeccable/`, `.agents/skills/ui-ux-pro-max/` | Maintainer-only UI skills for modifying `src/review_app.py`; deleting them never affects video production. |

### 3 quick tweaks for non-horror genres

1. **Choose the spoken opening:** Set `opening_policy='default'` to retain style and `require_town_hook` behavior, `'exact'` with `opening_prefix='...'` for a required phrase, or `'free'` for no required phrase. All start at zero. The concept seed is only inspiration. For a text audition, add `--episode ID`, `--opening free` or `--opening exact --prefix "..."`.
2. **Update niche instructions:** Adjust `AGENTS.md` Rules 11-12 and `.agents/skills/channel-growth/SKILL.md` / `media-researcher/SKILL.md` to reflect your genre's Semantic ID lane, hooks, and music mood.
3. **Sync `.gitignore`:** If you delete any optional tracked files in your own fork, remove their corresponding `!` allowlist lines in `.gitignore`.

### Core files to keep (works for any niche)

Keep `studio.cmd`, `Open-Review-App.cmd`, `bootstrap.ps1`, `requirements.txt`, `assets/font/`, `templates/episode.md`, `templates/production.md`, `templates/channel-profile.md`, the core engine (`src/three_engine/`, `src/three_render.py`, `src/motion.py`, `src/motion_qa.py`, `src/video_review.py`, `src/narration.py`, `src/audio.py`, `src/soundtrack.py`, `src/check.py`, `src/editor.py`, `src/render.py`, `src/thumbnail.py`, `src/compile_longform.py`, `src/channel_metrics.py`, `src/stories.py`, `src/publish.py`, `src/review_app.py`), and the core skills (`channel-growth`, `media-researcher`, `directing-craft`, `animation-craft`, `animation-library`, `motion-reference-researcher`, `animation-qa`, `video-critic`).

## Quick start

Use Windows x64, Git for Windows, and Microsoft Edge (or Chrome) with WebGL2 GPU support. Run these commands in Command Prompt outside a cloud-synced folder:

```bat
git clone https://github.com/Zenowk/MothMan-Cafe.git
cd MothMan-Cafe
studio.cmd bootstrap
studio.cmd src/publish.py sync
studio.cmd src/publish.py list
```

After setup, double-click `Open-Review-App.cmd` to open the Review App in your browser. An empty episode list is expected on a fresh clone. `studio.cmd bootstrap` downloads portable `uv` and the default Kokoro voice files, installs Python 3.12 locally, and prepares `.venv`. Run any CLI Python scripts through `studio.cmd`, never a global Python installation. If you move the folder, run `studio.cmd install` to repair `.venv`.

## Narrator voices (`classic` and `adam`)

Productions use Kokoro `am_adam` with two supported profiles: `classic` (primary default, synthesized at 1.0x and played at 1.3x so pace and pitch rise together) and `adam` (normal 1.0x playback). Audition lines in a private `work/read.txt`:

```bat
studio.cmd src/audio.py --audition work/read.txt --voices classic adam
```

Leave at least 0.16s after non-final lines and 0.42s before the episode end so captions never crowd cuts.

## Prompts for your AI agent

Open this repository in any coding agent workspace (OMP, Codex CLI, Claude Code, Antigravity) and run one stage prompt at a time:

1. **Pre-production: audit metrics, viral hooks, and music/sounds FIRST (`channel-growth`)**

   > Read AGENTS.md and follow .agents/skills/channel-growth/SKILL.md Stage A1 first before any story research or scripting. Run `studio.cmd src/channel_metrics.py report` (or benchmark 3-5 viral shorts in `<genre/style>`), keep the channel inside one Semantic ID lane, check whether an active 3x-hit streak applies, and output: (1) winning format & hook structure, (2) 3-5 distinct 0-3s spoken + Frame-1 muted hook options + cover headlines, and (3) 3 music/sound recommendations with TikTok/Reels search keywords, target mood/BPM, volume mix, and TikTok vs. Scored/YouTube cut guidance. Stop for my selection.

2. **Research and pitch 5 original stories (`media-researcher`)**

   > Follow .agents/skills/media-researcher/SKILL.md using my selected hook, streak format, and sound brief from channel-growth. Research `<genre or mix>` and pitch at least five distinct original `65-90s` stories built around that sound mood and hook shape. For each pitch include title, hook, one-sentence rule, four visual beats (spaced every 10-15s), planted payoff, anthology/sequel fit, and music cue direction. Save notes locally, recommend one, and stop for my selection.

3. **Write, viral-benchmark, and validate the script (`channel-growth` Stage A2 + `check.py`)**

   > Turn my selection into a self-contained `65-90s` script paced for the recommended sound vibe (using the selected spoken policy at 0.00s). Run `.agents/skills/channel-growth/SKILL.md` Stage A2 to score it against 3-5 real viral TikTok/Shorts/Reels examples (returning surgical hook/twist rewrites if weak), pass the 5-point Story Clarity Audit and an independent cold read, register the episode locally, run `studio.cmd src/check.py ID` to confirm `61s+` TikTok eligibility and 10-15s beat pacing, save the private note, and stop for my script approval.

4. **Source, generate, and bank 3D monsters (`creature-foundry` + `src/monsters.py`)**

   > Follow .agents/skills/creature-foundry/SKILL.md. Run `studio.cmd src/monsters.py list` first to check my local Monster Vault. For new creatures, let me approve a clean front-facing neutral A-pose 2D concept sheet first if helpful, then generate using [Roblox Studio's free native generators (`generate_avatar` / `generate_mesh` via `store_image`) / Creator Store rigged asset / optional Blender MCP via `src/blender_mcp.py`]. Never build hero monsters out of bare stick blocks. Keep dark tones readable with charcoal/slate contrast, run `Rig.sanitize()` and `Rig.inspect()`, show 1 clean test still (`Selection:Set({})`), and bank approved monsters with `studio.cmd src/monsters.py add`.

5. **Inspect Frame-1 muted hook, storyboard, block animation & Motion QA**

   > Follow directing-craft, roblox-rigging, animation-craft, creature-animation, animation-library (`src/motion.py` / `src/roblox_motion.luau`), and animation-qa. Capture `--preview` first and check `frame1-hook.png` with sound off plus the 20-panel storyboard (verifying 10-15s visual changes and clean left/right room dressing if rendering `16:9` later). After approval, capture only a short 2-5s @ 30 fps motion preview, run `studio.cmd src/motion_qa.py`, inspect `motion_strip.jpg`, and stop for my motion approval before full capture or render.

6. **Render `9:16` + native `16:9` cuts, compile Long-Form, and build upload packages**

   > Render the verified episode in `9:16` (`TikTok.mp4`) and/or native `16:9` (`--aspect 16:9`), run `check.py ID --audio` and FFmpeg checks, generate covers with `src/thumbnail.py` (using `--aspect 16:9` for `thumbnail-youtube.png`), optionally compile 4-6 episodes into an 8-10+ min anthology with `src/compile_longform.py`, and run `channel-growth` Stage B for tailored TikTok `61s+`, Reels, Shorts, and YouTube Long-Form packages. Leave cuts in `review/` unless explicitly told to run `publish.py approve`.

7. **Alternative visual style: PS1 low-poly or VHS analog horror (`lowpoly-analog-horror`)**

   > Follow `.agents/skills/lowpoly-analog-horror/SKILL.md` using `style='lowpoly'` or `style='analog'` inside the Three.js engine (`src/three_engine/`, optionally paired with Blender MCP `.glb` exports). Deliver `frame1-hook.png` and the 20-panel storyboard before rendering the full cut.

8. **Review a finished MP4 and generate a targeted OMP retake prompt (`video-critic`)**

   > Follow `.agents/skills/video-critic/SKILL.md`. Run `studio.cmd src/video_review.py review/<slug>/TikTok.mp4`, inspect every generated contact sheet and key still, compare what is on screen against the burned-in captions, list what works alongside exact timestamped defects, and give me a single copy-paste retake prompt for OMP that checks a compact 4-6 still sheet before re-rendering video.

## Optional script handoff (split writer mode)

**One agent is the default.** Use one model from channel research through production, with a human or fresh reader for the cold read. To separate scriptwriting from production, create `work/script-handoff.json` locally and refresh the Review App:

```json
{"producer": "ProducerAgent", "writer": "WriterAgent"}
```

Remove the JSON file and refresh to return to solo mode.

## Harness compatibility and workspace settings

- Works with any coding harness (OMP, Codex CLI, Claude Code, Antigravity, Cursor) through `AGENTS.md`, `.agents/skills/`, `templates/`, and `studio.cmd`.
- Keep session quota lean in OMP by enabling earlier auto-compaction (`omp config set compaction.thresholdPercent 50`) and using higher reasoning only when solving tough rigging or spatial framing problems.

## Git hygiene and maintenance

- Keep private files local by never force-adding ignored folders (`review/`, `ready-to-publish/`, `published-videos/`, `work/`, `src/productions/`, `studio/Roblox Studio/`, `STATUS.md`, `backups/`) or placing story characters, channel handles, scripts, or titles inside tracked files. Always review `git diff --cached` before committing a reusable change.
- Back up private work separately because a fresh Git clone recovers only the shared toolkit.
- To work with a collaborator, create a private GitHub repo and run `studio.cmd src/data_sync.py init <url>` once, then `studio.cmd src/data_sync.py sync`. It shares scenes, scripts, vault notes, models and narration takes. Videos, voice models and `STATUS.md` stay on each machine. If two people changed the same lines, resolve the listed files and sync again.
- Reclaim runtime space by closing the studio and deleting `.tools/`, `.venv/`, and downloaded model files in `assets/voice/` without touching private work. Running `studio.cmd bootstrap` restores the environment.

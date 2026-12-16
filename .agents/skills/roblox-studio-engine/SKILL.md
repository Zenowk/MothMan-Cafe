---
name: roblox-studio-engine
description: Opt-in alternate renderer using real Roblox Studio via StudioMCP instead of the default headless OpenGL renderer (`src/stage.py`). Use ONLY when the user explicitly asks to render in Roblox Studio or asks about Roblox Studio MCP setup.
---

# Optional Roblox Studio Engine (Opt-In Only)

**Default rule:** This toolkit's standard renderer is `src/stage.py` + `src/render.py` (ModernGL 3.3, headless GPU, ~16-20s per 1080p MP4). Use **this** skill only when the creator explicitly opts into capturing frames from **Roblox Studio** via `StudioMCP`.

| Capability | Default OpenGL (`src/render.py`) | Optional Roblox Studio (`StudioMCP`) |
| --- | --- | --- |
| Render time (65s 1080p) | ~16-20s (headless background) | ~15-35 min (viewport must stay visible on screen) |
| Assets | Procedural Python block geometry & textures | Live `.rbxl` places, Creator Store models, R6 rigs |
| Storyboards & Review App | Native `storyboard.jpg`, `TikTok.mp4`, `publish.py` | Assemble captured frames into `review/<slug>/TikTok.mp4` |

## 1. Local setup and health check

1. **In Roblox Studio (4 clicks, one time per update):**
   - Open Roblox Studio and open a place file (set `StarterPlayer > AvatarJointUpgrade = Disabled` in Properties so code-driven R6 poses work cleanly).
   - Open the **Assistant** panel (top-right toolbar), click **`...` > Manage MCP Servers**, and toggle **Enable Studio as MCP Server** to **On**.
2. **Verify connection from this workspace:**
   ```bat
   studio.cmd src/roblox_studio_mcp.py --check
   ```
   Optional flags:
   - `--print-config` prints ready-to-paste JSON (`~/.omp/agent/mcp.json` for OMP, `mcp_config.json` for Antigravity/Claude/Cursor) and TOML snippets using `src/roblox_studio_mcp.cmd`.
   - `--write-omp` adds `"Roblox_Studio"` to `~/.omp/agent/mcp.json`.
   - `--write-antigravity` adds `"Roblox_Studio"` to `~/.gemini/config/mcp_config.json`.
   - Keep `src/roblox_studio_mcp.cmd` as the MCP command on Windows; it forwards to `%LOCALAPPDATA%\Roblox\mcp.bat` when present or auto-discovers the newest `%LOCALAPPDATA%\Roblox\Versions\version-*\StudioMCP.exe`.

## 2. Rigging, sanitation, and deterministic Studio animation

Follow `.agents/skills/creature-foundry/SKILL.md`, `.agents/skills/roblox-rigging/SKILL.md`, and use `src/roblox_motion.luau` before writing any shot timing:

### Built-in free Roblox Studio 3D generators (check quota, $0 spend)

Roblox Studio's native generators run on a **free daily allowance** inside Studio (view remaining quota in **Assistant > `...` > Usage**). Never enable paid Robux overage without explicit owner permission.

- **Hero monsters & bulky/tall characters:** Use `generate_avatar` (`pipelineName="npc"`, `r15Plus=false`, `dynamicHead=false`) in upright neutral A-pose so you get a real textured, fully rigged R15 asset automatically. For exact control before generating 3D, pass an approved 2D A-pose sheet via `store_image` -> `attachedImageUri`.
- **Non-humanoid crawlers / multi-limbed creatures:** Use `generate_mesh` (`segmentation="explicit"`, `partNames=[...]` up to 8 movable parts, optional `hintImage` from `store_image`), then wire `Motor6D` joints at limb seams and validate with `Rig.inspect()`.
- **Existing single-piece meshes:** Slice with `segment_mesh` (up to 5 movable parts) or run `auto_setup_avatar` for humanoid shapes.
- **No primitive stick monsters:** Never replace missing 3D assets with bare Luau stick cylinders/cubes. Check `studio.cmd src/monsters.py list` first, then Studio generators / Creator Store (`search_asset`) / optional Blender MCP.

1. **Agents plan; Python + Luau execute loops:** Never capture frame-by-frame through MCP tool calls in chat. Run a local Python controller (`subprocess` JSON-RPC 2.0 to `StudioMCP`) that invokes one pure Luau `frame(t)` function per frame.
2. **Validate & bind every rig first (`Rig.sanitize` + `Rig.inspect` + `Rig.bind`):** Strip every embedded `Script`/`LocalScript`/`ModuleScript` immediately after `insert_asset`, reject rigid `0`-joint models for acting, verify `AvatarJointUpgrade = Disabled` for R6, and separate root placement (`PivotTo`) from local `Motor6D` joint articulation (`baseC0 * offset` in Edit mode, or `Motor6D.Transform` if layered over `Animator` in Play mode). Moving whole rigid models with `PivotTo()` alone is prohibited for character/creature acting.
3. **Studio MCP animation tool compatibility limits (verified):**
   - `generate_animation`: targets **R15+ rigs** only (or upscales R6 assets to R15); cannot drive R6 or custom non-humanoid `Motor6D` creatures natively. Keep reusable R6/custom creature choreography deterministic in `src/roblox_motion.luau` and `src/motion.py`.
   - `auto_setup_avatar`: rigs static models as **R15** humanoids (3-5 min cloud job); avoid `r15_plus=true` when solid block hands are required.
   - `screen_capture`: Edit-mode viewport capture (used by deterministic `frame(t)` loops). `video_capture`: **Client playtest mode only**.
4. **Target the right Studio window & Luau parser trap:** Call `list_roblox_studios` and pass `studio_id` explicitly. Never place `--` comments on the same line immediately before `end` inside `execute_luau` snippets.
5. **Prop contact & lighting warm-up:** Track exact contact anchors on doors, crates, and beds (`Rig.sampleTelemetry`), run a warm-up capture after swapping textures/lights so no single-frame flash leaks into frame 1, and always restore `CameraType = Fixed` and `EditQualityLevel = Automatic` in `finally`.

## 3. Motion previews, QA, and full capture efficiency

- **Reuse approved rigs, environments, and animations:** Keep verified characters, rooms, and `roblox_motion.luau` clips cached across shots and sequels rather than rebuilding or re-sampling unchanged assets.
- **Motion preview gate (`2-5s` @ `30 fps`):** Before full-episode capture (`15-35 min`), capture short previews for walks/turns, climbs, and key reactions, run `studio.cmd src/motion_qa.py --telemetry ... --frames-dir ...`, inspect `motion_strip.jpg`, and retake **only affected frame ranges** by global frame index.
- **Crisp custom 2D faces & asset cleanup:** Use `Weld` (never `WeldConstraint`) + `SurfaceGui` (`PixelsPerStud = 400`), disable any stray `DepthOfFieldEffect` / `BlurEffect`, lock `EditQualityLevel.Level21` during capture, and never upload images/models without owner consent.

## 4. Workflow integration with the toolkit

1. Follow `.agents/skills/directing-craft/SKILL.md` for shot pacing, hooks, framing, and safe boxes.
2. Validate the script and generate speech/foley/captions first using the standard pipeline (`studio.cmd src/check.py ID`, `studio.cmd src/audio.py ID`, `studio.cmd src/check.py ID --audio`).
3. Build **Place 1** first, render an 8-12 panel stills contact sheet, fix framing/lighting/rig issues in one pass, and get owner sign-off before running a 15-35 minute full background capture (`--keep-visible` warning: Studio window cannot be covered or minimized during capture).
4. Crop to exact 9:16 from measured viewport height, overlay `work/audio/<id>/captions.json` via Pillow + FFmpeg (`1080x1920`, `30 fps`, H.264), mux `work/audio/<id>/clean.wav` (`TikTok.mp4`, and optional `mix.wav` -> `Scored.mp4`), save to `review/<slug>/`, and sync with `studio.cmd src/publish.py sync` + `studio.cmd src/publish.py record <id>` (never copy to `ready-to-publish/` without `publish.py approve`).

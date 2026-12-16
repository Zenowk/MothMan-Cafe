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

## 2. Core Roblox Studio architecture rules

Adapted from `laSenu/roblox-in-this-town` (`references/pipeline.md`, MIT):

1. **Agents plan; Python + Luau execute loops:** Never capture frame-by-frame through MCP tool calls in chat. Run a local Python controller (`subprocess` JSON-RPC 2.0 to `StudioMCP`) that invokes one pure Luau `frame(t)` function per frame.
2. **Target the right Studio window:** Call `list_roblox_studios` and match the place file name; always pass `studio_id` explicitly if multiple Studio windows are open. Only one process should talk to `StudioMCP` at a time.
3. **Pure time-based `frame(t)`:** Every frame must rebuild camera, character joints/faces, lighting, and props purely from timestamp `t` (anchored to `audio.py` speech word timings). Avoid persistent mutable `_G` state that breaks after Studio restarts.
4. **Luau syntax trap:** Never put a `--` comment on the same line right before `end` inside `execute_luau` snippets; Roblox Studio's single-line chunk parser fails on trailing comments before `end`.

## 3. Asset hygiene, quality, and rendering traps

- **Strip free-model scripts immediately:** Inspect every Creator Store model loaded into the place and remove embedded `Script`/`LocalScript` children before use.
- **Do not upload assets without consent:** Never upload user images or decals to Roblox without explicit owner confirmation.
- **Crisp custom 2D faces:** Weld an invisible thin front card (`Transparency = 1`, `CanCollide = false`, `Massless = true`) onto the head with a classic `Weld` (never `WeldConstraint`, which draws green viewport helpers) holding a `SurfaceGui` (`PixelsPerStud = 400`, `ImageLabel`). Wait 1 warm-up capture after swapping textures so Roblox flushes textures cleanly.
- **Capture settings and safe cleanup (`finally` block):**
  - Lock `settings().Rendering.EditQualityLevel = Enum.QualityLevel.Level21` while capturing frames (`Automatic` silently downgrades detail).
  - Disable any leftover `DepthOfFieldEffect` or `BlurEffect` and keep only one `Atmosphere` so near characters stay sharp.
  - Give decorative lights `Shadows = false` unless shadows drive the shot, or capture speed drops sharply.
  - Always restore `workspace.CurrentCamera.CameraType = Enum.CameraType.Fixed` and `EditQualityLevel = Enum.QualityLevel.Automatic` in a `finally` block so the user's mouse camera is never locked after a run or error.

## 4. Workflow integration with MothMan-Cafe

1. Follow `.agents/skills/directing-craft/SKILL.md` for shot pacing, hooks, framing, and safe boxes.
2. Validate the script and generate speech/foley/captions first using the standard pipeline (`studio.cmd src/check.py ID`, `studio.cmd src/audio.py ID`, `studio.cmd src/check.py ID --audio`).
3. Build **Place 1** first, render an 8-12 panel stills contact sheet, fix framing/lighting/rig issues in one pass, and get owner sign-off before running a 15-35 minute full background capture (`--keep-visible` warning: Studio window cannot be covered or minimized during capture).
4. Crop to exact 9:16 from measured viewport height, overlay `work/audio/<id>/captions.json` via Pillow + FFmpeg (`1080x1920`, `30 fps`, H.264), mux `work/audio/<id>/clean.wav` (`TikTok.mp4`, and optional `mix.wav` -> `Scored.mp4`), save to `review/<slug>/`, and sync with `studio.cmd src/publish.py sync` + `studio.cmd src/publish.py record <id>` (never copy to `ready-to-publish/` without `publish.py approve`).

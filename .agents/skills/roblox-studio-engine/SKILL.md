---
name: roblox-studio-engine
description: Opt-in alternate renderer using real Roblox Studio via StudioMCP instead of the default offline Three.js engine (`src/three_engine/` + `src/three_render.py`). Use ONLY when the user explicitly asks to render in Roblox Studio or asks about Roblox Studio MCP setup.
---

# Optional Roblox Studio Engine (Opt-In Only)

**Default rule:** This toolkit renders with the offline Three.js engine (`src/three_engine/`, `src/three_render.py`, `src/render.py`; scenes are `src/productions/<scene>.js` modules exporting `setup(THREE, ctx)` and `direct(t, ctx)`). Use **this** skill only when the creator explicitly opts into Roblox Studio.

| Capability | Default Three.js (`src/render.py`) | Optional Roblox Studio (`StudioMCP`) |
| --- | --- | --- |
| Render time (62s 1080p) | Minutes, headless Edge/Chromium WebGL2 | `~0.5-1.0s` per frame through `screen_capture` (`20-30 min`), Studio window must stay visible |
| Assets | Block avatars, props, `.glb` monsters, CanvasTexture faces | Catalog avatars (`HumanoidDescription`), Creator Store props, Studio generators |
| Motion | Keyframed clips in `src/three_engine/motion.js` | Real `AnimationTrack` clips (default R15 clips + `generate_animation`) |

## 1. Local setup and health check

1. In Roblox Studio open a place, then **Assistant > `...` > Manage MCP Servers > Enable Studio as MCP Server**.
2. Verify from this workspace: `studio.cmd src/roblox_studio_mcp.py --check` (`--print-config`, `--write-omp`, `--write-antigravity` wire MCP clients; `src/roblox_studio_mcp.cmd` forwards to `StudioMCP.exe`).
3. Close side panels (`list_plugin_actions` + `open_plugin --no-open` for Explorer, Properties, Toolbox, Terrain, Command Bar, Device Simulator, AI Assistant) and size the Studio window tall and narrow (about `820x1440`). `screen_capture` returns at most `1920x1080`, so a tall window gives a `~700x1080` viewport you crop to `9:16` and scale to `720x1280` or `1080x1920`.

## 2. Clip-driven actors (never hand-set joint angles)

Fluid motion comes from real animation clips, not from writing joint offsets per frame.

- **Spawn cast from the catalog** with `src/roblox_actors.luau` (`A.spawn`): `Players:CreateHumanoidModelFromDescription` builds an R15 avatar with catalog hair, shirts, pants and layered clothing. Search items with the public catalog API (`catalog.roblox.com/v1/search/items/details`, subcategory `56` shirts, `57` pants) and preview with `thumbnails.roblox.com`; keep requests a few seconds apart (HTTP 429).
- **Block head + flush face:** `A.spawn` swaps the round head for a block head and paints the face as `Frame`s in a `SurfaceGui` on its `Front` face (`LightInfluence = 1`), so faces sit flush and take room light. Swap expressions with `A.face(actor, "scared")`. Re-seat hair and hoods for the block head with `A.fit(actor, pattern, scale, offset)`.
- **Accessories need Welds in Edit mode:** catalog accessories arrive with `RigidConstraint`s that only the physics solver enforces, so hair stays behind when the body animates. `A.spawn` replaces them with classic `Weld`s after parenting (the Humanoid rebuilds accessory joints on parent).
- **Clips:** default R15 clips are in `A.CLIP` (idle, walk, run, wave, point, cheer, sit). Generate acting clips with `generate_animation --textPrompt "..."` (about `20s` each, returns a published `rbxassetid`; one in ten fails, so retry with a reworded prompt). Measure each clip's length and root drift before blocking (`sleepwalk`-style prompts include forward root motion).
- **Deterministic scrubbing in Edit mode:** `A.pose(actor, {{clip = id, time = t, weight = w}})` plays every layer at speed `0`, sets `TimePosition`, then calls `Animator:StepAnimations(0)`. The same `t` always gives the same pose, so frames line up with `clean.wav`.
- **Placement:** `A.place(actor, floorCFrame)` stands feet on the floor. Cancel clip root drift by re-centring the `LowerTorso` over the mark. Park every actor that a shot does not use, or leftover bodies block later cameras.

## 3. Shots and capture

1. **Agents plan; Python + Luau execute loops.** Use `src/studio_capture.py` (`Studio`): one persistent StudioMCP JSON-RPC session; `s.install(name, path)` loads a Luau file as a fresh `ModuleScript` (`_G[name]`), `s.luau(code)` runs code, `s.shot()` clears `Selection` and returns PNG bytes.
2. **Drive the camera from Luau, not from `screen_capture` arguments:** set `CameraType = Scriptable`, `CFrame` and `FieldOfView` in the frame function, then `task.wait()` twice before capturing. `SurfaceGui` faces only update after a rendered frame, and `screen_capture`'s camera arguments cannot set FOV.
3. **Portrait framing:** `FieldOfView` is vertical, so a `9:16` crop only covers `0.56x` the horizontal span. Medium shots need `FOV 56-66` at `3.5-6` studs; check every shot with a stills contact sheet before a full capture.
4. **Known traps:** `SurfaceGui` faces behind `Glass`-material parts do not render, so use `SmoothPlastic` with `Transparency 0.7` for door glass. Light faces from the camera side; a character lit only from behind renders as a black silhouette. Delete probe models before shooting.
5. **Lighting:** `Technology = Future`, warm practical lamp plus cool moon or porch rim, `Atmosphere` haze, `EditQualityLevel = Level21` during capture.

## 4. Rigging, sanitation, and generators

Follow `.agents/skills/creature-foundry/SKILL.md` and `.agents/skills/roblox-rigging/SKILL.md`:

- Strip every embedded `Script`/`LocalScript`/`ModuleScript` after `insert_asset` (Creator Store models insert through `insert_asset`; `InsertService:LoadAsset` is denied for assets you do not own).
- `generate_avatar` (`pipelineName="npc"`, `r15Plus=false`, `dynamicHead=false`) for hero monsters; `generate_mesh` / `segment_mesh` / `auto_setup_avatar` for creatures; never primitive stick monsters.
- Generators run on a free daily allowance; never enable paid overage or upload images and models without owner consent.
- `src/roblox_motion.luau` remains for custom `Motor6D` creature rigs that clips cannot drive.

## 5. Workflow integration

1. Validate script and audio first (`studio.cmd src/check.py ID`, `src/audio.py ID`, `src/check.py ID --audio`).
2. Build Place 1, render a stills contact sheet at caption midpoints, fix framing and lighting, and get owner sign-off before the full capture.
3. Capture frames at `30 fps` story time, assemble with `work/audio/<id>/captions.json` and `clean.wav` into `review/<slug>/TikTok.mp4` (`1080x1920`, H.264, 48 kHz), then `studio.cmd src/publish.py sync`. Never copy to `ready-to-publish/` without `publish.py approve`.

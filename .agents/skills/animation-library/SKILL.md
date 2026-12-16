---
name: animation-library
description: Guide for composing, blending, layering, mirroring, and reusing parameterized animations via `src/motion.py` (Python/OpenGL) and `src/roblox_motion.luau` (Roblox Studio). Use instead of re-writing bespoke walk cycles or reactions per episode.
---

# Reusable Animation Library (`motion.py` & `roblox_motion.luau`)

Stop rebuilding basic locomotion and reaction poses from scratch on each episode. Compose episodes by scheduling parameterized clips into a deterministic `Timeline` evaluated at timestamp `t`, keeping private scene choreography completely separate in `src/productions/` or local Studio scripts.

## 1. Python / OpenGL usage (`src/motion.py` + `src/avatars.py`)

```python
from motion import Clip, Timeline

hero_tl = Timeline([
    Clip('walk_cycle', start=0.0, duration=3.0, speed=1.0, emotion='creep', loop=True),
    Clip('turn_in_place', start=3.0, duration=0.8, intensity=1.0, blend_in=0.14),
    Clip('fear_recoil', start=4.1, duration=1.2, intensity=1.1, blend_in=0.10),
    Clip('look_around', start=3.6, duration=1.0, overlay=True, priority=2),
], rig_name='hero', scale=1.0)

pose = hero_tl.evaluate(t)
cast_actor(d, root @ transform(pose.root_pos, pose.root_rot), 'narrator', pose=pose)
```

### Built-in parameterized clips (`motion.CLIPS`)
`idle_breath`, `walk_cycle`, `run_cycle`, `turn_in_place`, `sit_to_stand`, `reach_and_grab`, `open_door`, `carry_prop`, `point_at`, `look_around`, `fear_recoil`, `shock_freeze`, `defensive_brace`, `creature_stalk`, `creature_crawl`, `creature_climb_surface`.

### Standard clip parameters
`start`, `duration`, `speed`, `intensity`, `scale`, `emotion`, `target_pos`, `target_character`, `contact_point`, `blend_in`, `blend_out`, `loop`, `mirror`, `priority`, `overlay`.

- **Blending (`overlay=False`):** Smoothly cross-fades all joint + root transforms (`smoothstep` over `blend_in`/`blend_out`) using shortest-path angle interpolation so transitions never snap `350 deg` backward.
- **Layering (`overlay=True`, higher `priority`):** Overrides/adds head tracking, pointing, or arm reaches right over an active walk or idle without duplicating the walk cycle.
- **Built-in QA export:** Call `hero_tl.sample_telemetry(times, rig_height=4.0, floor_y=0.0, cuts=(...), holds=(...), impacts=(...))` and pipe directly into `src/motion_qa.py`.

## 2. Roblox Studio Luau usage (`src/roblox_motion.luau`)

```lua
local MotionLib = require(path.to.roblox_motion)
assert(#MotionLib.Rig.sanitize(npcModel) >= 0)
local check = MotionLib.Rig.inspect(npcModel)
assert(check.animatable, table.concat(check.issues, "; "))

local rig = MotionLib.Rig.bind(npcModel)
local pose = MotionLib.Clips.walkCycle((t % 1.0), 1.0, 1.0)
MotionLib.Rig.applyPose(rig, pose, baseCFrame) -- Edit mode deterministic baseC0 * offset
local sample = MotionLib.Rig.sampleTelemetry(rig, t, { cut = false }, pose)
```

## 3. Extending the library

- Put **general-purpose** new clips (applicable across 2+ genres/episodes) into `src/motion.py` and/or `src/roblox_motion.luau`.
- Keep **episode-specific props/story beats** inside local private scene modules (`src/episode_*.py` or private Studio scripts) driving `Timeline` layers cleanly.
- Never add empty stubs, placeholder no-ops, or untested functions — add an entry to `test_animation_suite.py` or a synthetic check whenever adding a reusable clip.

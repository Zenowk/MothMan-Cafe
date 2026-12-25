---
name: lowpoly-analog-horror
description: Build crisp PS1 low-poly and VHS/CRT analog horror shorts with the Three.js retro presets (`src/three_engine/`, `style='lowpoly'` or `'analog'`). Use when creating non-Roblox low-poly, PS1, or analog horror videos.
---

# Low-Poly and Analog Horror Mode (`style='lowpoly'` / `'analog'`)

Use this mode alongside `.agents/skills/directing-craft/SKILL.md` whenever the creator asks for **PS1 low-poly** visuals or **VHS/CRT analog horror** instead of Roblox block characters. Existing Roblox episodes default to `style='roblox'` and are unaffected.

## 1. Pick the rendering preset in `Episode`

The cold openings below are style defaults. Honor an explicit `require_town_hook`, `opening_policy='exact'` with a nonempty `opening_prefix`, or `opening_policy='free'`. All policies start at zero.

Register episodes in `src/productions/catalog.py` with `style='lowpoly'` or `style='analog'`. `src/three_engine/stage_host.html` applies the preset before your scene's `setup(THREE, ctx)` runs (`ctx.style` tells the scene which one is active):

| Style | Best for | What the engine does | Script opening rule |
| --- | --- | --- | --- |
| `'lowpoly'` | Clean PS1 explainers, eerily quiet retro outdoors | Renders 468 rows (263x468 in 9:16) with nearest-neighbor upscale (chunky pixels), no antialiasing, light fog (`0.035`) | Cold opening allowed (does not require `"In this town,"`) |
| `'analog'` | Found footage, EAS broadcasts, security tapes, forest/bunker dread | Renders 468 rows, dense fog (`0.085`), VHS scanlines on the HUD layer | Cold opening allowed (`"Tape four..."`, `"Emergency alert..."`) |

Captions draw on the HUD canvas above the pixelated 3D layer, so every word stays sharp on phones.

## 2. Build sharp low-poly geometry in the scene module

Never mix the bevelled Roblox avatars (`createAvatar`) into `lowpoly` or `analog` worlds unless a meta gag calls for it. In `src/productions/<scene>.js`:

- **Faceted shapes:** plain `BoxGeometry`, `ConeGeometry(r, h, 6)` pines, `CylinderGeometry` with 6-8 segments, and `flatShading: true` on `MeshStandardMaterial`.
- **Tiny nearest-neighbor textures:** paint 32-64 px `CanvasTexture`s (planks, concrete speckle, grass, bark, CRT static) and set `magFilter = minFilter = THREE.NearestFilter`.
- **Ready props in `src/three_engine/props.js`:** `createStreetLamp`, `createCrtTv`, `createCrate`, `createRoom`, plus `loadGLB` for Blender MCP `.glb` exports (`creature-foundry`).

## 3. Directing & lighting for analog dread

- **Never a frozen frame by accident:** give each shot a slow push, pull or drift, and give characters blinks, gaze shifts and narration-driven mouths.
- **Readable darkness:** a mostly black frame works when one subject still reads on a phone. Lift shadows that only hide the set or faces.
- **Build the hero:** sculpt faces and clothing for the characters on screen instead of stacking plain boxes.

- **Single practical light + thick fog:** one amber streetlight, cabin window, or cyan CRT in heavy `scene.fog` (`FogExp2` `0.06-0.09`) so distant pines dissolve into black-teal mist (`directing-craft` value separation still applies).
- **Stillness beats frenzy:** hold eerie shots slightly longer while silhouettes barely drift, or slowly push the camera down an empty corridor toward a glowing CRT or doorway.
- **Optional VHS HUD:** draw timestamps or REC marks inside the scene (a camera-facing plane with a `CanvasTexture`), keeping the lower-third caption band clear.
- **Pair with `channel-growth`:** output clean `TikTok.mp4` for trending in-app horror ambient tracks or `Scored.mp4` with sparse drone/static foley (`soundtrack.py`).

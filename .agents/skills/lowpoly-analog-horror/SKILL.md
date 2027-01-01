---
name: lowpoly-analog-horror
description: Build crisp PS1 low-poly and VHS/CRT analog horror shorts with the Three.js retro presets (`src/three_engine/`, `style='lowpoly'` or `'analog'`). Use when creating non-Roblox low-poly, PS1, or analog horror videos.
---

# Low-Poly and Analog Horror Mode (`style='lowpoly'` / `'analog'`)

Use this mode alongside `.agents/skills/directing-craft/SKILL.md` whenever the creator asks for **PS1 low-poly** visuals or **VHS/CRT analog horror** instead of Roblox block characters. Existing Roblox episodes default to `style='roblox'` and are unaffected.

## 1. Pick the rendering preset in `Episode`

Every style opens cold at zero unless the creator sets `opening_policy='exact'` with a nonempty `opening_prefix`.

Register episodes in `src/productions/catalog.py` with `style='lowpoly'` or `style='analog'`. `src/three_engine/stage_host.html` applies the preset before your scene's `setup(THREE, ctx)` runs (`ctx.style` tells the scene which one is active):

| Style | Best for | What the engine does |
| --- | --- | --- |
| `'lowpoly'` | Clean PS1 explainers, empty, low-activity retro outdoors | Renders 468 rows (263x468 in 9:16) with nearest-neighbor upscale (chunky pixels), no antialiasing, light fog (`0.035`) |
| `'analog'` | Found footage, emergency broadcasts, security cameras | Renders 468 rows, dense fog (`0.085`), VHS scanlines on the HUD layer |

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
- **Stillness beats frenzy:** hold tense low-motion shots slightly longer while silhouettes barely drift, or slowly push the camera down an empty corridor toward a glowing CRT or doorway.
- **Optional VHS HUD:** draw timestamps or REC marks inside the scene (a camera-facing plane with a `CanvasTexture`), keeping the lower-third caption band clear.
- **Pair with `channel-growth`:** output clean `TikTok.mp4` for trending in-app horror ambient tracks or `Scored.mp4` with sparse drone/static foley (`soundtrack.py`).

## 4. Three.js craft & PS2/shader recipes

Distilled from `CloudAI-X/threejs-skills` and `artemnovitckii/claude-animation-skills` (`/ps2`, `/roblox`, `/low-poly`) without adding a competing renderer:

- **Pure function of `t` (determinism):** Build meshes, props, and seeded RNG variations once inside `setup(THREE, ctx)`. Drive `direct(t, ctx)` strictly from `t` (never `Math.random()` or frame-history clocks) so retakes and frame scrubs stay identical.
- **Readable night fill & 3-switch shadows:** Pair a single practical light with a low `HemisphereLight(sky, ground, intensity)` instead of flat `AmbientLight` so dark faces keep 3D form. When enabling shadows, set all three switches (`renderer.shadowMap.enabled = true`, `light.castShadow = true`, and `mesh.castShadow` / `receiveShadow = true`).
- **Post-processing pass order:** When using `EffectComposer`, keep strict order: `RenderPass` (or `RenderPixelatedPass`) -> linear-space effects (`UnrealBloomPass` for glowing eyes, CRT screens, or streetlamps using `emissiveIntensity > 1` with a tuned luminance `threshold`) -> `OutputPass` last so tone mapping and sRGB conversion run once.
- **GLSL shader color safety:** End custom `ShaderMaterial` fragment shaders with `#include <tonemapping_fragment>` and `#include <colorspace_fragment>` so custom CRT, fog, or glitch passes match scene exposure instead of washing out.
- **PS2 night-street & game-HUD look:** For early-2000s PS2 dread or comedy-horror, pair speckled wet asphalt (`#5c5a72`) with streetlamp/neon reflections, subtle motion ghosting, and diegetic game-HUD overlays (mini-radar, button prompt, or slam title kept clear of the lower-third caption band).

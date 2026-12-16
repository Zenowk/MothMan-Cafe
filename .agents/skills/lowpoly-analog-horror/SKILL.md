---
name: lowpoly-analog-horror
description: Build crisp PS1 low-poly and VHS/CRT analog horror shorts inside the toolkit OpenGL renderer (`src/stage.py`, `src/lowpoly.py`, `style='lowpoly'` or `'analog'`). Use when creating non-Roblox low-poly, PS1, or analog horror videos.
---

# Low-Poly and Analog Horror Mode (`style='lowpoly'` / `'analog'`)

Use this mode alongside `.agents/skills/directing-craft/SKILL.md` whenever the creator asks for **PS1 low-poly** visuals or **VHS/CRT analog horror** instead of Roblox block characters. Existing Roblox episodes default to `style='roblox'` and are unaffected.

## 1. Pick the rendering preset in `Episode`

Register episodes in `src/productions/catalog.py` with `style='lowpoly'` or `style='analog'`:

| Style | Best for | Visual look | Script opening rule |
| --- | --- | --- | --- |
| `'lowpoly'` | Clean PS1 explainers, eerily quiet retro outdoors, stylized low-poly horror | Screen-grid vertex snap (`190`), 64px texel lock, moderate Bayer dithering, light scanlines | Cold opening allowed (does not require `"In this town,"`) |
| `'analog'` | Found footage, EAS broadcasts, security tapes, dark forest/bunker dread | Stronger vertex snap (`160`), 48px texel lock, dense cold fog, heavy dithering, CRT scanlines & VHS tracking noise | Cold opening allowed (`"Tape four..."`, `"Emergency alert..."`, etc.) |

You can override presets per shot inside `direct(d, t)`:
- `d.vertex_snap` (`0` off, `140-220` stronger PS1 jitter)
- `d.tex_quant` (`0` off, `32-64` pixelates `card` textures cleanly)
- `d.fog_density` (`0.04-0.11`) and `d.fog_color` (RGB floats `(r, g, b)` or `(-1, -1, -1)` for sky night tint)
- `d.retro = (px_height, dither_strength, scanline_strength, vhs_noise)`

## 2. Use sharp low-poly geometry (`src/lowpoly.py`)

Never mix smooth rounded Roblox avatars with `lowpoly` or `analog` worlds unless a meta gag calls for it. Build scenes cleanly with:
- **Zero-bevel sharp boxes:** Always pass `radius=0.` on `d.box(...)` for crisp faceted edges.
- **Faceted prisms & trees:** Use `d.wedge(...)` for pitched roofs/slopes and `d.cone(...)` (6-sided pyramid) for PS1 pines and lamp cones.
- **Tiny nearest-neighbor textures:** Load `lowpoly.lowpoly_images()` (weathered planks, concrete speckle, dark forest grass, bark, CRT static, VHS HUD, gaunt analog faces, warning signs). Because `stage.frag` quantizes UVs and `lowpoly.py` upscales with `NEAREST`, texels stay razor sharp even up close.
- **Ready helpers in `src/lowpoly.py`:** `pine_tree`, `street_lamp`, `crt_tv`, `analog_cabin`, `lowpoly_figure`, `vhs_hud`, `warning_sign`.

## 3. Directing & lighting for analog dread

- **Single practical light + thick fog:** Put one amber streetlight (`street_lamp`), cabin window, or cyan CRT television in heavy `fog_density` (`0.06-0.09`) so distant pines dissolve into black-teal mist (`directing-craft` value separation still applies).
- **Stillness beats frenzy:** Hold eerie shots slightly longer while silhouettes barely drift, or slowly push the camera down an empty corridor toward a glowing CRT or doorway.
- **Optional VHS HUD:** Place `d.card(camera_aligned_or_world, ..., 'vhs_hud', glow=1.0)` carefully, or keep corners clear of the lower-third captions (`finish.frag` renders captions crisp *above* the scanlines/pixelation so viewers on phones always read every word effortlessly).
- **Pair with `channel-growth`:** Output clean `TikTok.mp4` for trending in-app horror ambient tracks or `Scored.mp4` with sparse drone/static foley (`soundtrack.py`).

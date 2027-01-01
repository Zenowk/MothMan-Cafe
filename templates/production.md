# Private production template

Copy `templates/episode.md` to `studio/Roblox Studio/episodes/<slug>.md`. Fill it in there, not in Git. Use a short unique lowercase ID with hyphens, a file-safe title with hyphens instead of spaces, and a valid lowercase JS filename with underscores. For a standalone, use `part=None` in Python and `part: null` in the note. For a series, use `part=N`, `type: series`, and append `-Part-N` only to the folder and note slug, not the base title.

Create `src/productions/` on first use. The following are **file templates**, not an included story. Substitute your private values for all angle brackets. If either registry already exists, add only the new entry to the returned dictionary; never replace the other entries.

## `src/productions/catalog.py`

```python
def episodes():
    from stories import Episode

    return {
        '<id>': Episode(
            id='<id>', title='<title-slug>', part=None, duration=68,
            script=[
                (0, '<spoken opening including any required prefix>'),
                # Add all approved (start_seconds, spoken_text) cues in order.
            ],
            scene_module='src/productions/<scene_name>.js', sound_key='<id>',
            voice='classic',  # Natural Kokoro Adam take played at 1.3x.
            style='roblox',   # 'roblox', 'lowpoly', or 'analog'
            intro_seed='',    # Inspiration, not a required phrase.
            opening_policy='free',  # 'free' or 'exact'
            opening_prefix='',  # Required and nonempty for 'exact'.
        ),
    }
```

Use a whole number of seconds, at least 61 for TikTok Creator Rewards eligibility. Start at zero, increase cue times strictly, and finish speaking before the end. Check pacing and gaps with `studio.cmd src/check.py ID --audio`.

Copy the selected card's seed and spoken policy. Free is a cold open. Exact requires the chosen words. An opening can span several caption groups. `voice_directions={0: '<performance only>'}` never changes the caption text. Use `recordings={0: '<private take>.wav'}` for a performed line and `pronunciations={0: '<alternate spoken spelling>'}` to keep the caption words.

### Impact frames (optional)

Omit both fields for a normal episode. See `directing-craft` for when to use them.

```python
impact_cues=[
    {'time': 2.0, 'type': 'silhouette_impact', 'subliminal_text': '<2 to 5 words>'},
    {'time': 41.5, 'type': 'insert_card', 'prompt': '<the exact subject and action at this beat>',
     'style': 'ink_sketch',  # 'ink_sketch', 'bw_manga' or 'retro_ui'
     'hitstop_frames': 2, 'impact_frames': 2, 'seed': 1234, 'shake_intensity': 0.6},
],
frame_style='full',  # 'letterbox' (1:1 box) or 'letterbox-4:3' for black bars on 9:16
```

Cues must sit at least 1s apart. `time` is when the hit lands: the hitstop freezes the frames just before it and the punch follows, so the runtime never changes. Run `studio.cmd src/audio.py ID` after changing cue times (the encoder refuses stale stems), then `studio.cmd src/render.py ID --preview` and inspect `review/<slug>/impact-strips.jpg`.

`insert_card` art comes from an image model on this machine. Put one of these in `work/impact-backend.json` (private, not in Git):

| Backend | Config | Requirement |
| --- | --- | --- |
| ComfyUI | `{"backend": "comfyui", "checkpoint": "<file>.safetensors"}` | Server on `127.0.0.1:8188`. Use `"workflow"` for an API-format graph with `{prompt}`, `{negative}`, `{seed}`, `{width}`, `{height}` values. |
| Automatic1111 / Forge | `{"backend": "a1111"}` | Started with `--api` on `127.0.0.1:7860`. |
| stable-diffusion.cpp | `{"backend": "sdcpp", "binary": "<path>/sd-cli.exe", "model": "<file>"}` | Extra flags go in `"args"`. |
| diffusers | `{"backend": "diffusers", "python": "<venv python>", "model": "<local path>"}` | A separate environment with torch and diffusers. |

Optional keys: `url`, `steps`, `cfg`, `sampler`, `timeout`, and `sizes` (for example `{"portrait": [512, 768]}` for SD 1.5; defaults suit SDXL). Check the setup with `studio.cmd src/impact_art.py --check`. Cards cache in `work/impact-cache/<id>/`. Pass `--regen-impact` for a new take (a fixed `seed` reproduces the same image), and `--impact-fallback` to check layout with placeholder art before a model is installed. Cards generate before Blender starts, then the backend is asked to free VRAM.

## `src/productions/scores.py`

```python
def build_scores():
    from soundtrack import standard_score

    return {'<id>': standard_score()}
```

For phone, radio or through-the-wall voices, pass `voice_fx=your_function` to `Episode`. It receives `(stem, script, cast)` and edits the mono 48 kHz narration in place before mixing.

`TikTok.mp4` carries voice and effects only, for adding an in-app sound. Set `music_in_tiktok=True` on the `Episode` to include the score.

`standard_score()` synthesizes an instrumental bed. For synchronized effects pass a local function as `standard_score(foley=your_function)`. It receives `(bus, rng)` and adds samples in place to a 48 kHz stereo float array, with time on the first axis. Keep custom melodies, effect timing, and scene imports private.

## Blender EEVEE (default)

For a native production, set `scene_module='src/productions/<scene_name>.blend'`. Pack textures, set an active camera and time the first frame to zero seconds. The renderer samples from the scene start at its own frame rate. Check both aspect ratios if delivering both cuts.

For rigid JS scenes the renderer evaluates `direct` and sends meshes, textures, poses and lights to EEVEE. Optional `eevee(t, ctx)` can return JSON for a sibling `<scene_name>.eevee.py` hook whose `setup(scene)` returns `direct(t, data)` for Blender-only assets. Mark replaced JS roots with `userData.eeveeReplace = true`.

### The world around the set

Build the hero set by hand, then generate everything past it. Works in native scenes and in `.eevee.py` hooks.

```python
from world_gen import World

world = World(scene, seed=7, place='suburb', time='night',
              keep=(-15, -32, 15, 33),      # hero rectangle x0, y0, x1, y1: nothing generated inside
              surface=(-40, -60, 40, 90),   # where the hero set already has road and lawn
              dress=[(12.5, 1), (-12.5, -1)])  # hero lots (y, side) that should get bins, bikes, chairs
# in direct(t): world.update(t)
```

- Places: `suburb`, `town`, `city`, `country`. Times: `night`, `dusk`, `dawn`, `golden`, `day`, `overcast`. The same seed always builds the same place.
- Units are metres, Z up, road along Y. Use `origin`, `heading` and `scale` for other sets. Match `road_half`, `setback` and `lot` to the hero street.
- It replaces the scene's sky, so delete the set's own sky and moon. `light=True` adds a matching sun or moon. Leave it off when the set is already lit.
- A car passes only when there is no `keep`, or with `traffic=True`.
- Choose a seed first: `studio.cmd src/world_gen.py --place town --time golden --seed 4 --out work/world.jpg`.

## `src/productions/<scene_name>.js` (Three.js ES module)

Write each episode scene as a plain Three.js ES module exporting `setup(THREE, ctx)` and `direct(t, ctx)`. Zero Node.js or bundler step is required: `src/three_engine/stage_host.html` maps `'three'` and `'three/addons/'` offline and renders deterministically at any timestamp `t`.

```javascript
import { createAvatar, poseAvatar } from '/src/three_engine/avatars.js';
import { idleBreath, recoilFear } from '/src/three_engine/motion.js';
import { createRoom, createCrate, loadGLB } from '/src/three_engine/props.js';

export async function setup(THREE, ctx) {
  const { scene } = ctx;
  scene.background = new THREE.Color('#090d18');
  scene.fog = new THREE.FogExp2('#090d18', 0.04);

  scene.add(new THREE.HemisphereLight('#7898d4', '#221814', 0.65));
  const key = new THREE.DirectionalLight('#ffdcb4', 1.4);
  key.position.set(3.0, 5.0, 4.0);
  key.castShadow = true;
  scene.add(key);

  scene.add(createRoom({ width: 9, height: 4.4, depth: 9 }));

  const lead = createAvatar({
    skin: '#f2c8a2',
    shirt: '#b8242a',
    pants: '#1d2432',
    hair: '#221814',
    hairStyle: 'parted',
    face: 'neutral',
  });
  scene.add(lead.root);

  // Optional: load a rigged .glb monster from work/monsters/
  // const monster = await loadGLB('/work/monsters/<slug>.glb');
  // scene.add(monster.scene);

  ctx.state.lead = lead;
}

export function direct(t, ctx) {
  const { camera, state } = ctx;
  const pose = t < 2.0 ? idleBreath(t, { face: 'neutral' }) : recoilFear(t, 2.0, 0.8);
  pose.root_pos = [0, 0, -0.5];
  pose.root_rot = [0, 10, 0];
  poseAvatar(state.lead, pose);

  camera.position.set(0.3, 1.85, 3.6);
  camera.lookAt(0, 1.35, -0.5);
}
```

`direct(t, ctx)` receives absolute seconds `t` and must be deterministic (previews sample timestamps out of order, so compute every pose from `t` rather than frame-to-frame mutable state). Keep solid block arms with zero sculpted fingers on character rigs, and keep key subjects clear of the lower caption zone.

## Handoff

Save research, QA, continuity notes, and review decisions locally. Neither rendering nor syncing authorizes publication.

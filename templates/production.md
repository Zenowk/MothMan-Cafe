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
            opening_policy='default',  # 'default', 'exact', or 'free'
            opening_prefix='',  # Required and nonempty for 'exact'.
        ),
    }
```

Use a whole number of seconds, at least 61 for TikTok Creator Rewards eligibility. Start at zero, increase cue times strictly, and finish speaking before the end. Check pacing and gaps with `studio.cmd src/check.py ID --audio`.

Copy the selected card's seed and spoken policy. Style default preserves `require_town_hook` when specified and otherwise requires `"In this town,"` for Roblox. Exact overrides style with the chosen words. Free removes only the phrase requirement. An opening can span several caption groups. `voice_directions={0: '<performance only>'}` never changes the caption text. Use `recordings={0: '<private take>.wav'}` for a performed line and `pronunciations={0: '<alternate spoken spelling>'}` to keep the caption words.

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

# Private production template

Copy `templates/episode.md` to `studio/Roblox Studio/episodes/<slug>.md`. Fill it in there, not in Git. Use a short unique lowercase ID with hyphens, a file-safe title with hyphens instead of spaces, and a valid Python module name with underscores. For a standalone, use `part=None` in Python and `part: null` in the note. For a series, use `part=N`, `type: series`, and append `-Part-N` only to the folder and note slug, not the base title.

Create `src/productions/` on first use. The following are **file templates**, not an included story. Substitute your private values for all angle brackets. If either registry already exists, add only the new entry to the returned dictionary; never replace the other entries.

## `src/productions/catalog.py`

```python
def episodes():
    from stories import Episode

    return {
        '<id>': Episode(
            id='<id>', title='<title-slug>', part=None, duration=68,
            script=[
                (0, 'In this town, <rule>'),
                # Add all approved (start_seconds, spoken_text) cues in order.
            ],
            scene_module='productions.<module_name>', sound_key='<id>',
            voice='classic',  # Natural Kokoro Adam take played at 1.3x.
        ),
    }
```

Use a whole number of seconds, at least 60. Start at zero, increase cue times strictly and finish speaking before the end. The first caption must be `IN THIS TOWN,`. Check the gaps between lines with `studio.cmd src/check.py ID --audio`. For a quick read, start with 0.25 to 0.45 seconds between takes. Reserve longer holds for an action or reveal. Move the matching shots and sound cues with the lines.

## `src/productions/scores.py`

```python
def build_scores():
    from soundtrack import standard_score

    return {'<id>': standard_score()}
```

`standard_score()` synthesizes an instrumental bed. For synchronized effects pass a local function as `standard_score(foley=your_function)`. It receives `(bus, rng)` and adds samples in place to a 48 kHz stereo float array, with time on the first axis. Keep custom melodies, effect timing and scene imports private. The mixer produces one cut with music and one without.

## `src/productions/<module_name>.py`

Use this framing setup to check the rig, then direct the approved beats with your own sets, blocking, camera moves, expressions and timing. Replace the six colors with local hex values. Do not ship a framing test as a video.

Keep arms solid from shoulder to flat end. Pose the whole arm to point or reach. For a tight insert, use `from avatars import block_arm_closeup` and `block_arm_closeup(stage, contact, palette, scale=0.5)` with an `Avatar` palette and a `transform` at the prop. The sleeve extends along local -Y. Keep the block clear of text. Never add fingers or thumbs.

```python
from math import sin
from avatars import Avatar, Avatars
from stage import I, transform

rig = Avatars({'lead': Avatar('<skin>', '<shadow>', '<hair>', '<highlight>', '<shirt>', '<trim>')})


def images():
    return rig.build_faces()


def direct(stage, t):
    stage.clear()
    stage.time = t
    stage.box(I, (0, -.1, 0), (18, .2, 18), '#8797a5')
    root = transform((0, 0, 0), (0, 6 * sin(t), 0))
    rig.actor(stage, root, 'lead', mood='smile', blink=t % 3 < .1, arms=(0, 12 * sin(t)))
    stage.camera((0, 2.25, 0), 3.4 + .15 * sin(t), yaw=5 * sin(.5 * t))
```

The stage uses X right, Y up, +Z toward the viewer. `images()` returns a texture dictionary; add PIL images for `stage.card`. Use `typography.font` and `typography.lettering` for readable props. `direct(stage, t)` gets absolute seconds and must set a camera every frame. The renderer samples times out of order for previews, so derive poses from time, not the previous frame. Keep important details clear of the caption area. Use `prepare(stage)` only for additional textures generated on the GPU.

## Handoff

Follow [the render steps](../README.md#from-storyboard-to-review). Save the research, QA, continuity notes and review decision locally. Use the status table to check which cuts exist. Neither rendering nor syncing authorizes publication.

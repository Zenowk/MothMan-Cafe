"""Film a story file. One JSON file per video replaces a fresh set, light rig, camera and acting script.

    studio.cmd src/stage.py voice SLUG [--draft]     record the lines and time everything to them
    studio.cmd src/stage.py proof SLUG               one still per shot, with faces, feet and spacing measured
    studio.cmd src/stage.py draft SLUG               the whole film, small and rough, with sound
    studio.cmd src/stage.py options                  every pose, face, shot, place, mood and prop

Coordinates are metres, Z up. The camera stays on the -Y side, so screen direction never flips.
At yaw 0 a person faces the camera. A positive yaw turns them to screen right.
A line in the story file can direct:
    shot   close, medium, wide, two, over, low, high, insert, tight (all face, for the one biggest shock)      camera  push, pull, hold, shake, snap (1.5 times closer as the face changes. For shocks only), rise (slow vertical reveal), whip (fast horizontal pan)
    do     a pose from POSES for the speaker                      face    an expression
    beats  [{"at": .5, "look": "door", "do": "recoil"}, {"at": 1.1, "do": "brace", "face": "terrified"}]   the speaker changes pose, face or gaze mid line
    react  {"Gus": "shock"} or {"Gus": {"face": "shock", "do": "recoil"}}
    move   {"Nora": [x, y, yaw]}   walks there during the line. With "run": true everyone who moves sprints
    hold   extra seconds after the line     mood   change the lighting     on   who or which prop to frame
    sound  "knocks" or {"name": "thud", "at": 0.6}. Footsteps, alarms and landing props already have sound
    breath 0.5   longest pause left inside the spoken line, normally 0.2
    take   {"Nora": "phone"}   a named prop goes into the right hand      put  {"phone": [x, y, z]}
    door   bang, open, ajar or slam (every room has one, and it makes its own noise)      zoom   1.5 frames wider, 0.7 tighter
    grow   {"Nora": 1.3}   changes size on the spot and stays that size     vanish  ["Otto"]   gone from the start of this line
    snatch ["Otto"]   yanked through the door (or into the sky) as the words stop. Needs hold .6     appear {"Otto": [x, y, yaw]}   back again
    wear   {"Gus": "mask"}   mask, bag, horns, crown or shadow (black body, glowing eyes). "" takes it off. Also works for the whole story
    to     who or what the speaker looks at: a name, door, window or desk
    tone   how to say it, in a few words: "panicked", "trying not to laugh"
    speak  "I can explain everything!" with say "I can expl-"   records the whole sentence, then cuts it off mid word
    through  door, radio or deep   how the voice reaches us, for someone unseen
The place can hold "sign" (over the desk), "signs" [{"text": "NO\\nLYING", "x": -1.4, "z": 2, "color": [.85, .1, .1]}] on the back wall
(x from -1.1 to 0.3, or 2.8), and "behind": "eyes" for something watching when the door opens, or "stairs" for a lit way down to a basement.
Anime and game worlds live in worlds.py: arena, academy, blocks, village, dungeon, obby. They need no doors and can hold a "sign", a "look" and "landmarks".
A "crowd" of design names in the place fills it with people, and worlds.py finds them room. Indoors, each one needs a place in "at".
Monsters and villains live in creatures.py: "creatures": {"Name": {...}}. They take every direction a person takes, except wear.
Slapstick and game graphics live in slapstick.py: hit, up, pop, bar, aura and lines. `options` prints how to use them.
For the one thing a kit cannot do, set "module": "productions.kit.NAME" with setup(film) returning frame(t).
"""
from bisect import bisect_right
import json
from math import ceil, atan2, cos, degrees, hypot, pi, radians, sin
from pathlib import Path
import sys

try:
    import bpy
except ImportError:
    bpy = None

sys.path.insert(0, str(Path(__file__).resolve().parent))      # Blender starts this file on its own
import creatures
import slapstick
from slapstick import Fall, hold_still

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'work' / 'stage'
RATE = 60
# Arms are (forward, out, curl) in degrees from hanging straight down.
POSES = {
    'idle': {}, 'talk': dict(right=(28, 8, 52), beat=16), 'explain': dict(left=(30, 14, 58), right=(34, 14, 60), beat=14),
    'point': dict(right=(84, 4, 4), lean=5), 'point_up': dict(right=(158, 8, 6)), 'shrug': dict(left=(18, 38, 74), right=(18, 38, 74), tilt=7),
    'hands_up': dict(left=(138, 24, 14), right=(138, 24, 14), lean=-7), 'facepalm': dict(right=(86, -12, 104), down=-16),
    'crossed': dict(left=(38, -14, 84), right=(44, -14, 84), lean=-3), 'hips': dict(left=(-14, 40, 62), right=(-14, 40, 62)),
    'recoil': dict(left=(62, 20, 66), right=(62, 20, 66), lean=-15, crouch=.25), 'lean_in': dict(lean=15, left=(16, 8, 24), right=(16, 8, 24)),
    'cower': dict(left=(58, -10, 112), right=(58, -10, 112), lean=13, crouch=.7), 'wave': dict(right=(146, 20, 26), wag=17),
    'hold': dict(right=(46, -2, 62)), 'read': dict(left=(44, -6, 68), right=(44, -6, 68), down=-20), 'cheer': dict(left=(164, 14, 8), right=(164, 14, 8), bob=1),
    'slump': dict(lean=13, down=-20, crouch=.12), 'salute': dict(right=(74, 30, 128)), 'think': dict(right=(60, -10, 118), left=(28, -14, 78), tilt=6),
    'loom': dict(tilt=17, down=-7, lean=5), 'whisper': dict(right=(74, 10, 112), lean=11), 'brace': dict(left=(30, 30, 30), right=(30, 30, 30), crouch=.4, lean=7),
    'wind_up': dict(right=(-62, 26, 96), left=(54, 4, 70), lean=-9, crouch=.18), 'punch': dict(right=(92, -4, 0), left=(-30, 20, 80), lean=17, crouch=.1),
    'fight': dict(right=(52, -4, 96), left=(70, -2, 82), crouch=.28, lean=8), 'power': dict(left=(-8, 34, 74), right=(-8, 34, 74), crouch=.45, lean=-5),
    'laugh': dict(left=(34, -14, 92), right=(38, 16, 74), lean=-6, down=8, laugh=1),
}
ARRIVE, PUNCH = .34, .07      # seconds to settle into a pose, and into the one that has to land
FACE_LEADS = .2        # seconds a changed face shows before the body answers it
BLINK = .1             # seconds the eyes stay shut while the face changes
LAUGH = .57            # seconds between two beats of a laughing arm
CUT = .5               # seconds from a blow to the shot of where he landed
SNAP, CLOSER = .17, 1.5       # seconds a snap takes, and how much larger the face gets
RISE_SPAN, WHIP = 1.6, .5     # seconds for a slow vertical rise reveal, and a fast horizontal whip pan
CAPTION = .67       # where the caption sits, from the top of the frame
FACES = ('neutral', 'deadpan', 'shock', 'happy', 'angry', 'crying', 'smug', 'terrified', 'touched', 'scream')      # touched smiles through wet eyes, for the step between sad and glad. scream is nearly all mouth
# A head fills about 46% of the width in close, 34% in medium and 63% in tight. The references stay near 20 to 45%, with a full room behind it.
SHOTS = {'tight': 1.2, 'close': 1.65, 'medium': 2.2, 'wide': 4.0, 'two': 2.2, 'over': 1.45, 'low': 1.9, 'high': 2.6, 'insert': .7}
MOVES = ('push', 'pull', 'hold', 'shake', 'snap', 'rise', 'whip')
ROOMS = ('office', 'containment', 'bedroom', 'kitchen', 'diner', 'shop', 'classroom')
STREETS = ('suburb', 'town', 'city', 'country')
BANGS = (0., .42, .84)
JUMP = .78             # seconds from one landing to the next
TURN = .25             # seconds to face a new way before walking it
SNATCH = .58          # seconds it takes to be gone
DOORS = {'bang': None, 'open': 108., 'ajar': 84., 'slam': 0.}
THROUGH = ('door', 'radio', 'deep')
WEAR = ('mask', 'bag', 'horns', 'crown', 'shadow')
PROPS = ('box', 'ball', 'phone', 'clipboard', 'mug', 'sign', 'cone', 'folder', 'cake', 'bucket')
LENS, SENSOR = 40., 24.
# Places in every room that a line can frame by name: x, y, z and how tall the view is.
ANCHORS = {'door': (-2.35, 2.8, 1.25, 3.1), 'window': (1.4, 2.8, 1.75, 1.9), 'desk': (-.5, 2.1, .95, 1.5)}
WORLDS = ('arena', 'academy', 'blocks', 'village', 'dungeon', 'obby', 'open')


def anchors(kind, place=None):
    """Places a line can frame or look at by name."""
    if kind in WORLDS:
        import worlds
        return {**worlds.ANCHORS[kind], **worlds.landmark_anchors(place or {})}
    return ANCHORS if kind in ROOMS else {}


def smooth(u):
    u = min(1., max(0., u))
    return u * u * (3 - 2 * u)


def spring(u):
    """Arrive a little past the pose, then settle. u is 0 to 1."""
    u = min(1., max(0., u))
    return 1 + 2.1 * (u - 1) ** 3 + 1.1 * (u - 1) ** 2


def stresses(levels, start, done):
    """The moments in a spoken line where the voice pushes, from its loudness."""
    if levels is None:
        return [start + .05 + .55 * i for i in range(max(1, int((done - start) / .55)))]
    out = []
    for i, v in enumerate(levels):
        before = levels[max(0, i - 7):i] or [0.]
        if v > .55 and v - min(before) > .33 and (not out or start + i / RATE - out[-1] > .36):
            out.append(start + i / RATE - .05)
    return out


def walk_time(line, far, run=False):
    """Seconds a walk takes. It may run on into the next line, but it never goes faster than a jog."""
    return max(.45, far / 4.6) if run else min(max(.5, far / 1.35), max(line, far / 2.1, .5))


def clock_hour(place):
    if place.get('kind') in WORLDS:
        import worlds
        return worlds.hour(place)
    return place.get('time', 'night')


def validate(story):
    """Name every direction the kit cannot perform before Blender starts."""
    import light_kit
    import worlds
    from story_sound import SOUNDS, asked
    people = set(story.get('cast') or {})
    bad, cast = creatures.check(story, ROOMS), people | set(story.get('creatures') or {})
    props = {p.get('name') for p in story.get('props') or []}
    kind = (story.get('place') or {}).get('kind')
    if kind not in ROOMS + STREETS + WORLDS:
        bad.append(f'place.kind {kind!r}: use {", ".join(ROOMS + STREETS + WORLDS)}')
    place = story.get('place') or {}
    if kind in WORLDS:
        bad += worlds.check(place)
    elif place.get('look') or place.get('landmarks'):
        bad.append(f'place.look and place.landmarks need an anime or game place: {", ".join(WORLDS)}')
    for key in ('maps', 'relief'):
        if key in place and not isinstance(place[key], bool):
            bad.append(f'place.{key} is true or false')
    spots, down = set(anchors(kind, place)), set()
    for p in story.get('props') or []:
        if p.get('kind') not in PROPS:
            bad.append(f'prop {p.get("name")!r}: kind must be {", ".join(PROPS)}')
    if not people:
        bad.append('cast is empty')
    moods = set(light_kit.MOODS)
    hour = clock_hour(story.get('place') or {})
    if kind in STREETS + WORLDS and hour in light_kit.OUTDOOR:
        for i, m in enumerate([story.get('mood')] + [l.get('mood') for l in story.get('lines') or []]):
            if m in moods and m not in light_kit.OUTDOOR[hour]:
                bad.append(f'{"story" if not i else f"line {i - 1}"}: mood {m} under a {hour} sky does not match, use {", ".join(light_kit.OUTDOOR[hour])}')
    if story.get('mood') not in moods:
        bad.append(f'mood {story.get("mood")!r}: use {", ".join(sorted(moods))}')
    for name, what in (story.get('wear') or {}).items():
        if name not in people or not set(_list(what)) <= set(WEAR):
            bad.append(f'wear {name}: use {", ".join(WEAR)}')
    import designs
    bad += designs.crowd_flaws(story) + worlds.crowd_misplaced(story, ROOMS)
    for name in designs.crowd(story)['designs']:
        try:
            bad += [f'crowd design {name}: {b}' for b in designs.check(designs.load(name))]
        except ValueError as error:
            bad.append(f'crowd: {error}')
    if (story.get('impact_frames') or 'off') not in ('off', 'big', 'all'):
        bad.append('impact_frames is off, big or all')
    gone = {n for n, c in (story.get('creatures') or {}).items() if isinstance(c, dict) and c.get('hidden')}
    if (story.get('place') or {}).get('behind', 'dark') not in ('dark', 'eyes', 'stairs'):
        bad.append('place.behind is dark, eyes or stairs')
    for i, line in enumerate(story.get('lines') or []):
        def want(ok, text):
            if not ok:
                bad.append(f'line {i}: {text}')
        who = line.get('who') or ''
        want(not who or who in cast or line.get('offscreen'), f'{who} is not in the cast (or set "offscreen": true)')
        want(line.get('do', 'talk') in POSES, f'unknown pose {line.get("do")!r}')
        want(line.get('face', 'neutral') in FACES, f'unknown face {line.get("face")!r}')
        want(line.get('shot', 'medium') in SHOTS, f'unknown shot {line.get("shot")!r}')
        want(line.get('camera', 'push') in MOVES, f'unknown camera move {line.get("camera")!r}')
        want(line.get('camera') != 'snap' or line.get('shot', 'medium') not in ('tight', 'close', 'insert'), 'a snap needs room to come closer. Start it from medium or wider')
        want(line.get('mood', story.get('mood')) in moods, f'unknown mood {line.get("mood")!r}')
        want(not line.get('on') or line['on'] in cast | props | spots, f'cannot frame {line.get("on")!r}')
        for name, r in (line.get('react') or {}).items():
            r = {'face': r} if isinstance(r, str) else r
            want(name in cast and r.get('face', 'neutral') in FACES and r.get('do', 'idle') in POSES, f'bad reaction for {name}')
        for name in line.get('move') or {}:
            want(name in cast, f'cannot move {name}')
        for name, size in (line.get('grow') or {}).items():
            want(name in cast and isinstance(size, (int, float)) and .4 <= size <= 1.5, f'grow {name}: use 0.4 to 1.5')
        for name in line.get('vanish') or []:
            want(name in cast, f'cannot vanish {name}')
            gone.add(name)
        for name in line.get('appear') or {}:
            want(name in cast, f'cannot bring back {name}')
            gone.discard(name)
        seen = line.get('on') or (who if who in cast else '')
        want(seen not in gone, f'{seen} has vanished. Frame someone or something else with "on"')
        for name, what in (line.get('wear') or {}).items():
            want(name in people and set(_list(what)) <= set(WEAR), f'wear {name}: use {", ".join(WEAR)}, or "" for nothing')
        for name in line.get('snatch') or []:
            want(name in cast and float(line.get('hold', .2)) >= SNATCH, f'snatch needs someone in the cast and "hold" of at least {SNATCH}')
            gone.add(name)
        for beat in line.get('beats') or []:
            want(isinstance(beat, dict) and isinstance(beat.get('at'), (int, float)) and beat.get('do', 'talk') in POSES and beat.get('face', 'neutral') in FACES
                 and (not beat.get('look') or beat['look'] in cast | spots), 'a beat is {"at": seconds, "do": pose, "face": face, "look": name or door}')
        want(not line.get('to') or line['to'] in cast | spots, f'cannot look at {line.get("to")!r}')
        want(not line.get('speak') or line['speak'].startswith(line['say'].rstrip('- .')), '"speak" must start with the words in "say"')
        want(line.get('door', 'bang') in DOORS and (kind in ROOMS or 'door' not in line), f'door {line.get("door")!r}: use {", ".join(DOORS)}, indoors')
        slapstick.check(line, cast, props, down, want, kind in ROOMS)
        want(.4 <= float(line.get('zoom', 1)) <= 3, 'zoom runs from 0.4 to 3')
        want(line.get('through', 'door') in THROUGH, f'unknown "through" {line.get("through")!r}: use {", ".join(THROUGH)}')
        for name, prop in (line.get('take') or {}).items():
            want(name in cast and prop in props, f'{name} cannot take {prop}')
        for name, _ in asked(line):
            want(name in SOUNDS, f'unknown sound {name!r}')
        for prop in line.get('put') or {}:
            want(prop in props, f'unknown prop {prop}')
    return bad


# ------------------------------------------------------------------ building
def material(name, rgb, rough=.6, metal=0., glow=0.):
    m = bpy.data.materials.get(name)
    if m:
        return m
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    b = m.node_tree.nodes['Principled BSDF'].inputs
    b['Base Color'].default_value, b['Roughness'].default_value, b['Metallic'].default_value = (*rgb, 1), rough, metal
    if glow:
        b['Emission Color'].default_value, b['Emission Strength'].default_value = (*rgb, 1), glow
    return m


def weld(objects):
    """Join pieces that always move together. The look is the same, and Blender has a fraction of the objects to draw.

    Every piece costs the same time however small it is, and it is paid again for each of the sixteen passes of a frame.
    """
    groups = {}
    clear = lambda ob: any(s.material and s.material.surface_render_method == 'BLENDED' for s in ob.material_slots)      # glass must stay its own piece to sort right
    bpy.context.view_layer.update()
    for ob in objects:
        if ob.type == 'MESH' and not ob.hide_render and not ob.children and not any(m.type == 'ARMATURE' for m in ob.modifiers) and not clear(ob):
            groups.setdefault((ob.parent, ob.parent_type, ob.parent_bone, ob.visible_shadow), []).append(ob)
    ready = bpy.context.evaluated_depsgraph_get()
    jobs = [(g, [bpy.data.meshes.new_from_object(ob.evaluated_get(ready)) for ob in g]) for g in groups.values() if len(g) > 1]
    for group, meshes in jobs:
        for ob, mesh in zip(group, meshes):
            ob.modifiers.clear()
            ob.data = mesh
    gone = set()
    for group, _ in jobs:
        gone |= {ob.name for ob in group[1:]}
        with bpy.context.temp_override(active_object=group[0], object=group[0], selected_objects=group, selected_editable_objects=group):
            bpy.ops.object.join()
        uvs = getattr(group[0].data, 'uv_layers', None)
        if uvs and not any(l.active_render for l in uvs):
            uvs[0].active = uvs[0].active_render = True
    return gone


class Builder:
    textured = False      # a room turns this on, so every box it builds gets a grain
    use_maps = False
    use_relief = False

    def __init__(self, scene):
        self.coll = bpy.data.collections.new('Stage')
        scene.collection.children.link(self.coll)

    def add(self, name, data, at=(0, 0, 0), parent=None):
        ob = bpy.data.objects.new(name, data)
        self.coll.objects.link(ob)
        ob.location, ob.parent = at, parent
        return ob

    def box(self, lo, hi, rgb, bevel=.015, rough=.6, metal=0., glow=0., parent=None, name='Box', grain=None, relief=None):
        c, h = [(a + b) / 2 for a, b in zip(lo, hi)], [(b - a) / 2 for a, b in zip(lo, hi)]
        me = bpy.data.meshes.new(name)
        v = [(x * h[0], y * h[1], z * h[2]) for x in (-1, 1) for y in (-1, 1) for z in (-1, 1)]
        me.from_pydata(v, [], [(0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)])
        grain = grain or self.textured and grain_of(rgb, rough, metal, glow)
        if grain:
            import sculpt
            want_relief = bool(self.use_maps and self.use_relief and (sculpt.box_allows_relief(lo, hi) if relief is None else relief))
            me.materials.append(sculpt.surface(grain, tuple(rgb), glow=glow, real=(rough, metal), maps=self.use_maps, relief=want_relief, for_set=True))
        else:
            me.materials.append(material('M %.3f %.3f %.3f %.2f %.1f %.1f' % (*rgb, rough, metal, glow), rgb, rough, metal, glow))
        ob = self.add(name, me, c, parent)
        if grain:
            sculpt.mark(ob, c, sculpt.STUD)
        if bevel:
            m = ob.modifiers.new('Edge', 'BEVEL')
            m.width, m.segments = min(bevel, min(h) * .8), 2
        return ob

    def round(self, at, r, height, rgb, top=None, parent=None, n=28, glow=0., name='Round'):
        top = r if top is None else top
        ring = [(cos(2 * pi * i / n), sin(2 * pi * i / n)) for i in range(n)]
        me = bpy.data.meshes.new(name)
        me.from_pydata([(r * x, r * y, 0) for x, y in ring] + [(top * x, top * y, height) for x, y in ring], [],
                       [(i, (i + 1) % n, n + (i + 1) % n, n + i) for i in range(n)] + [tuple(range(n))[::-1], tuple(range(n, 2 * n))])
        me.materials.append(material('R %.3f %.3f %.3f %.1f' % (*rgb, glow), rgb, .45, 0, glow))
        return self.add(name, me, at, parent)

    def text(self, words, at, size, rgb, parent=None, glow=0., turn=0.):
        curve = bpy.data.curves.new('Sign', 'FONT')
        curve.body, curve.size, curve.align_x, curve.align_y, curve.extrude = words, size, 'CENTER', 'CENTER', .004
        curve.offset = size * .022      # the font file opens at its thinnest weight
        font = ROOT / 'assets' / 'font' / 'Montserrat.ttf'
        if font.is_file():
            curve.font = bpy.data.fonts.load(str(font), check_existing=True)
        curve.materials.append(material('T %.2f %.2f %.2f %.1f' % (*rgb, glow), rgb, .6, 0, glow))
        ob = self.add('Sign text', curve, at, parent)
        ob.rotation_euler = (pi / 2, 0, turn)
        return ob


PALETTE = {
    # wall, lower wall, floor, accent
    'office': ((.50, .55, .56), (.30, .40, .44), (.17, .19, .22), (.85, .42, .12)),
    'containment': ((.30, .50, .54), (.10, .20, .26), (.17, .20, .23), (.95, .62, .05)),
    'bedroom': ((.34, .42, .58), (.72, .70, .66), (.30, .19, .11), (.80, .28, .24)),
    'kitchen': ((.70, .62, .44), (.28, .45, .42), (.44, .40, .36), (.78, .24, .16)),
    'diner': ((.62, .30, .26), (.80, .76, .68), (.20, .20, .22), (.10, .52, .52)),
    'shop': ((.60, .62, .52), (.22, .34, .30), (.40, .39, .37), (.84, .30, .18)),
    'classroom': ((.66, .64, .50), (.32, .46, .36), (.38, .26, .16), (.20, .40, .70)),
}


# What the wall, the lower wall and the floor of each room are made of. The grains are in sculpt.SURFACES.
GRAIN = {'office': ('plaster', 'wood', 'fur'), 'containment': ('tile', 'plaster', 'plaster'), 'bedroom': ('plaster', 'wood', 'wood'), 'kitchen': ('plaster', 'tile', 'tile'),
         'diner': ('plaster', 'tile', 'tile'), 'shop': ('plaster', 'wood', 'tile'), 'classroom': ('plaster', 'wood', 'wood')}
HOMELY = ('bedroom', 'kitchen', 'diner', 'shop')      # planks, beams and a hanging lamp overhead. The others have ceiling tiles and light strips


def grain_of(rgb, rough=.6, metal=0., glow=0.):
    """What a box in a room is made of, from its paint. Lights, screens and polished tops stay smooth."""
    r, g, b = rgb
    if glow or rough < .3:
        return None
    return 'metal' if metal > .2 else 'wood' if r < .45 and r > 1.25 * g > 1.3 * b else 'plaster'


# Half the width and half the height of each thing on a back wall, in metres, and what each room hangs there.
HUNG = {'frame': (.19, .24), 'wide frame': (.27, .19), 'shelf': (.34, .17), 'clock': (.19, .19), 'poster': (.21, .29), 'note': (.09, .11), 'plate': (.13, .13), 'hook': (.05, .15), 'gauge': (.15, .12)}
WALL = {'office': ('shelf', 'poster', 'frame', 'clock') + ('note',) * 5 + ('wide frame', 'frame', 'note', 'note', 'note'),
        'containment': ('gauge', 'poster', 'gauge', 'clock', 'note', 'gauge', 'hook', 'note', 'gauge', 'hook', 'note', 'note', 'hook', 'gauge'),
        'bedroom': ('shelf', 'poster', 'wide frame', 'frame', 'clock', 'poster', 'note', 'note', 'frame', 'note', 'hook', 'hook', 'note', 'plate'),
        'kitchen': ('shelf', 'clock', 'plate', 'plate', 'hook', 'hook', 'hook', 'plate', 'note', 'frame', 'note', 'hook', 'hook', 'plate'),
        'diner': ('poster', 'wide frame', 'shelf', 'clock', 'plate', 'plate', 'plate', 'frame', 'note', 'frame', 'note', 'note', 'plate', 'hook'),
        'shop': ('shelf', 'poster', 'poster', 'clock', 'shelf', 'note', 'note', 'note', 'note', 'hook', 'hook', 'hook', 'note', 'note'),
        'classroom': ('clock', 'poster', 'shelf') + ('note',) * 9 + ('frame', 'hook')}


def sign_box(s, kind):
    """Rows of words, letter size, x, z, half width, half height, front and colour of a wall sign."""
    rows = str(s.get('text', '')).split('\n')[:4]
    size = min(.17, .95 / max(4, max(map(len, rows))) * 1.35)
    w, h = max(map(len, rows)) * size * .37 + .09, len(rows) * size * .56 + .07
    x, z, c = max(-1.6 + w, float(s.get('x', -.9))), float(s.get('z', 1.9)), tuple(s.get('color', (.95, .93, .86)))
    # In front of whatever already hangs there.
    front = 2.9 - (.9 if x + w > 2.5 and z < 2 else .37 if x - w < .45 and z + h > 1.55 else 0) * (kind == 'kitchen')
    return rows, size, x, z, w, h, front, c


def hangings(place):
    """What hangs on the back wall, as (thing, x, z, half width, half height). Nothing covers the door, the window, a sign, the furniture or another thing.

    The references show about 13 things behind a talker. A bare wall behind a head is what makes a set look empty."""
    import random
    kind = place['kind']
    pick = random.Random(int(place.get('seed', 1)) * 53 + len(kind))
    # left, right, bottom and top of what is already there
    full = [(-3.4, -1.62, 0, 3.1), (.45, 2.35, 1., 2.45)]
    full += {'kitchen': [(-1.55, .45, 1.56, 2.34), (2.5, 3.4, 0, 1.95)], 'classroom': [(-1.55, .4, 1.15, 2.4)], 'office': [(2.5, 3.3, 0, 1.5)],
             'containment': [(-.77, .35, 2.4, 2.87), (-3.4, 3.4, 1., 1.24), (3., 3.4, 0, 3.1)]}.get(kind, [])
    if place.get('sign'):
        half = len(str(place['sign'])[:28]) * .066 + .06
        full.append((-.21 - half, -.21 + half, 2.5, 2.77))
    for s in place.get('signs') or []:
        _, _, x, z, w, h, _, _ = sign_box(s, kind)
        full.append((x - w, x + w, z - h, z + h))
    out = []
    for name in WALL[kind]:
        for size in [1.] * 60 + [.8] * 80 + [.62] * 120:      # a tight spot takes a smaller one
            w, h = (size * v for v in HUNG[name])
            x, z = pick.uniform(-1.6 + w, 3.28 - w), pick.uniform(1.1 + h, 2.86 - h)
            box = x - w - .03, x + w + .03, z - h - .03, z + h + .03
            if all(box[1] < a or box[0] > b or box[3] < c or box[2] > d for a, b, c, d in full):
                full.append(box)
                out.append((name, x, z, w, h))
                break
    return out


def dress(b, place, accent):
    """Things people hang and keep on the side walls and the back wall. Shots look past the face at these, never at bare paint."""
    kind, seed, time = place['kind'], int(place.get('seed', 1)), place.get('time', 'night')
    import random
    pick = random.Random(seed * 31 + len(kind))
    dark, wood, paper = (.07, .07, .08), (.30, .18, .10), (.62, .60, .53)
    tones = [(.45, .16, .12), (.14, .30, .36), (.50, .36, .12), (.16, .30, .18), (.32, .20, .34)]

    def on(s, y0, y1, z0, z1, rgb, out=.03, start=0., bevel=.006, glow=0., grain=None):
        """A box standing `out` from a side wall, s = -1 or 1, or from the back wall, s = 0, where y runs along x."""
        x0, x1 = sorted((s * (3.32 - start), s * (3.32 - start - out)))
        lo, hi = ((x0, y0, z0), (x1, y1, z1)) if s else ((y0, 2.9 - start - out, z0), (y1, 2.9 - start, z1))
        b.box(lo, hi, rgb, bevel, .8, glow=glow, name='Dressing', grain=grain)

    def disc(s, y, z, r, rgb, out):
        ob = b.round((s * (3.32 - out / 2), y, z) if s else (y, 2.9 - out / 2, z), r, .012, rgb)
        ob.rotation_euler = (0, pi / 2, 0) if s else (pi / 2, 0, 0)

    def frame(s, y, z, w, h):
        a, c = pick.sample(tones, 2)
        on(s, y - w, y + w, z - h, z + h, wood, .04)
        on(s, y - w + .04, y + w - .04, z - h + .04, z + h - .04, a, .01, .04, 0)
        on(s, y - w * .5, y + w * .45, z - h + .04, z + h * .15, c, .008, .05, 0)

    def window(s, y, z, w, h):
        """A view of the neighbours: sky, roofs and lit rooms. One boxy room should never feel like the whole world."""
        late = time in ('night', 'dusk')
        sky, low, roof = {'night': ((.03, .05, .16), (.09, .12, .30), (.012, .016, .04)), 'dusk': ((.16, .12, .34), (.75, .32, .20), (.05, .04, .10)),
                          'day': ((.28, .55, .90), (.62, .80, .95), (.34, .26, .24)), 'overcast': ((.45, .52, .58), (.62, .66, .70), (.26, .27, .30))
                          }.get(time, ((.45, .50, .80), (.98, .66, .38), (.22, .15, .18)))
        on(s, y - w, y + w, z - h, z + h, sky, .01, 0, 0, .8)
        on(s, y - w, y + w, z - h, z - h * .2, low, .004, .01, 0, .8)
        on(s, y + w * .42, y + w * .62, z + h * .5, z + h * .5 + w * .2, (.95, .92, .75) if late else (1., .97, .85), .004, .014, .03, 2.)
        for a, c, top in ((-1, -.35, -.02), (-.3, .28, .3), (.34, 1, -.15)):
            on(s, y + a * w, y + c * w, z - h, z + top * h, roof, .006, .018, 0, .5)
            for u in (.25, .62):
                lit = (1., .68, .25) if late and pick.random() < .75 else tuple(1.6 * v for v in roof)
                at = y + (a + (c - a) * u) * w
                on(s, at - .03, at + .03, z + top * h - .17, z + top * h - .08, lit, .004, .024, 0, 1.6 if late else .5)
        for lo, hi, zo, zi in ((-w - .05, -w, -h - .05, h + .05), (w, w + .05, -h - .05, h + .05), (-w, w, h, h + .05), (-w, w, -.015, .015), (-.015, .015, -h, h)):
            on(s, y + lo, y + hi, z + zo, z + zi, paper, .05)
        on(s, y - w - .1, y + w + .1, z - h - .09, z - h - .04, paper, .13)
        cloth = pick.choice(tones)
        for side in (-1, 1):
            a, c = sorted((side * (w + .12), side * w * .72))
            on(s, y + a, y + c, z - h - .02, z + h + .1, cloth, .035, .05, .015, grain='cloth')
        on(s, y - w - .18, y + w + .18, z + h + .09, z + h + .12, wood, .05, .04)

    def shelf(s, y, z, w, tall=.27, deep=.26):
        on(s, y - w, y + w, z, z + .04, wood, deep)
        at = y - w + .05
        while at < y + w - .12:
            wide, high = pick.uniform(.05, .12), pick.uniform(.45 * tall, tall)
            on(s, at, at + wide, z + .04, z + .04 + high, pick.choice(tones + [paper]), deep * .62, .04, .012)
            at += wide + pick.choice((.01, .02, .12))

    def clock(s, y, z, r=.19):
        disc(s, y, z, r, dark, .04), disc(s, y, z, .87 * r, paper, .05)
        on(s, y - .008, y + .008, z, z + .63 * r, dark, .01, .06, 0)
        on(s, y, y + .47 * r, z - .008, z + .008, dark, .01, .06, 0)

    def board(s, y, z, w, h):
        on(s, y - w, y + w, z - h, z + h, (.34, .23, .13), .03)
        for i in range(7):
            u, v = y + pick.uniform(-w + .14, w - .14), z + pick.uniform(-h + .14, h - .14)
            on(s, u - .08, u + .08, v - .1, v + .1, pick.choice((paper, (.60, .50, .18), (.30, .44, .48))), .006, .03 + i * .003, 0)

    def pipes(s):
        for z, rgb, size in ((2.5, (.26, .30, .32), .07), (2.3, tuple(.55 * v for v in accent), .045)):
            b.round((s * 3.2, -4, z), size, 6.8, rgb).rotation_euler.x = -pi / 2
        for y in (-1.6, .2, 2.):
            on(s, y - .04, y + .04, 2.2, 2.62, dark, .2)
        on(s, -.6, .0, 1.3, 2., (.24, .27, .29), .1)
        on(s, -.54, -.06, 1.72, 1.94, (.08, .22, .2), .01, .1, 0, .5)
        for i in range(4):
            on(s, -.5 + i * .12, -.44 + i * .12, 1.45, 1.51, ((.55, .12, .08), (.5, .4, .1), (.1, .4, .2), dark)[i], .02, .1, .004, .4)
        on(s, .9, 1.5, 1.35, 1.95, tuple(.7 * v for v in accent), .02)
        on(s, .96, 1.44, 1.41, 1.89, dark, .01, .02, 0)

    for s in (-1, 1):
        if kind == 'containment':
            pipes(s)
        elif kind in ('office', 'classroom'):
            board(s, .1, 1.8, .62, .42), clock(s, 1.25, 2.3), shelf(s, -1.5, 1.75, .6), frame(s, 1.9, 1.75, .24, .3)
        elif kind != 'shop':
            shelf(s, .35, 1.72, .62), window(s, 1.5, 1.95, .36, .4), frame(s, -.95, 1.95, .34, .26), clock(s, .35, 2.45), frame(s, -2., 1.8, .24, .32)

    for name, x, z, w, h in hangings(place):
        tone, other = pick.sample(tones, 2)

        def bar(u0, u1, v0, v1, rgb, out=.008, start=.01, **k):
            """A strip on this thing, in shares of its own half width and height."""
            on(0, x + u0 * w, x + u1 * w, z + v0 * h, z + v1 * h, rgb, out, start, 0, **k)
        if name in ('frame', 'wide frame'):
            frame(0, x, z, w, h)
        elif name == 'shelf':
            shelf(0, x, z - h, w, 2 * h - .05, .15)
        elif name == 'clock':
            clock(0, x, z, w)
        elif name == 'poster':      # a big shape over two bars of print
            bar(-1, 1, -1, 1, tone, start=0.), bar(-.6, .6, -.25, .75, paper), bar(-.3, .3, 0, .5, other, .012), bar(-.8, .8, -.56, -.42, paper), bar(-.5, .5, -.8, -.68, paper)
        elif name == 'note':
            bar(-1, 1, -1, 1, pick.choice((paper, (.60, .50, .18), (.30, .44, .48), (.58, .34, .30))), start=0.)
            for v in (.5, .1, -.3):
                bar(-.7, pick.uniform(.1, .7), v - .07, v + .07, dark)
            bar(-.14, .14, .78, 1., (.6, .08, .06), .014)
        elif name == 'plate':
            disc(0, x, z, w, paper, .03), disc(0, x, z, .72 * w, tone, .046), disc(0, x, z, .5 * w, paper, .06)
        elif name == 'hook':      # a tool or a pan on a nail
            bar(-.3, .3, -.2, .9, dark, .02, 0.), bar(-1, 1, -1, -.2, tone if kind != 'containment' else (.35, .37, .4), .03, 0.)
        else:      # a gauge with two lamps
            bar(-1, 1, -1, 1, (.24, .27, .29), .07, 0.), bar(-.75, .75, -.1, .7, (.08, .34, .3), .006, .07, glow=.6)
            for u, rgb in ((-.5, (.1, .5, .2)), (.1, (.6, .4, .1))):
                bar(u, u + .35, -.7, -.35, rgb, .012, .07, glow=.6)


def room(b, place, mood_room):
    """A furnished interior with a window on a generated world, so the place goes on outside."""
    from mathutils import Vector
    kind = place['kind']
    # Walls sit a step below skin tone so a face always stands off its background.
    import sculpt
    wall, low, floor, accent = PALETTE[kind]
    wall = tuple(.62 * c for c in wall)
    back, side, tall = 2.9, 3.4, 3.1
    b.textured, (on_wall, on_low, on_floor) = True, GRAIN[kind]
    b.use_maps = bool(place.get('maps', sculpt.DEFAULT_MAPS))
    b.use_relief = bool(place.get('relief', sculpt.DEFAULT_RELIEF) and b.use_maps)
    b.box((-side - .2, -13, -.12), (side + .2, back + .2, 0), floor, 0, .5, name='Floor', grain=on_floor)
    for i in range(-3, 4) if on_floor != 'tile' else ():      # tiles bring their own lines
        b.box((i * 1. - .006, -13, 0), (i * 1. + .006, back, .002), tuple(c * .55 for c in floor), 0)
    hole = (.55, 2.25, 1.15, 2.35)       # window: x0, x1, z0, z1
    for lo, hi in (((-side, back, 0), (-2.35 - .66, back + .15, tall)), ((-2.35 + .66, back, 0), (hole[0], back + .15, tall)), ((-2.35 - .66, back, 2.15), (-2.35 + .66, back + .15, tall)), ((hole[1], back, 0), (side, back + .15, tall)),
                   ((hole[0], back, 0), (hole[1], back + .15, hole[2])), ((hole[0], back, hole[3]), (hole[1], back + .15, tall))):
        b.box(lo, hi, wall, 0, .85, name='Wall', grain=on_wall)
    for s in (-1, 1):
        b.box((s * side - .075, -13, 0), (s * side + .075, back, tall), wall, 0, .85, name='Wall', grain=on_wall)
        b.box((s * (side - .1) - .02, -13, 0), (s * (side - .1) + .02, back, .95), low, 0, .7, grain=on_low)
    for x0, x1 in ((-side, -2.35 - .7), (-2.35 + .7, side)):
        b.box((x0, back - .04, 0), (x1, back - .001, .95), low, 0, .7, grain=on_low)
        b.box((x0, back - .06, .95), (x1, back, 1.02), tuple(min(1, c * 1.5) for c in low), .01)
    trim = (.72, .72, .70)
    for x0, x1, z0, z1 in ((hole[0] - .08, hole[1] + .08, hole[2] - .1, hole[2]), (hole[0] - .08, hole[1] + .08, hole[3], hole[3] + .08),
                           (hole[0] - .08, hole[0], hole[2], hole[3]), (hole[1], hole[1] + .08, hole[2], hole[3]),
                           ((hole[0] + hole[1]) / 2 - .025, (hole[0] + hole[1]) / 2 + .025, hole[2], hole[3])):
        b.box((x0, back - .09, z0), (x1, back + .05, z1), trim, .008)
    # Low and wide shots see the ceiling, so it is built too, and every room shows where its light comes from.
    lit = 2.5 * mood_room + .6
    if kind in HOMELY:
        plank = (.42, .29, .18)
        b.box((-side, -13, tall), (side, back, tall + .1), plank, 0, .8, name='Ceiling', grain='wood')
        for i in range(-8, 9):
            b.box((i * .4 - .008, -13, tall - .006), (i * .4 + .008, back, tall), tuple(.3 * c for c in plank), 0)
        for y in (-5.2, -3.4, -1.6, .2, 2.):
            b.box((-side, y - .09, tall - .17), (side, y + .09, tall), tuple(.62 * c for c in plank), .015, .8, name='Beam', grain='wood')
        x, y = .5, 1.3      # behind the marks, above the tallest head a room allows
        b.round((x, y, 2.7), .012, tall - 2.7, (.05, .05, .05))
        b.round((x, y, 2.5), .24, .2, tuple(.6 * c for c in accent), .07)
        b.round((x, y, 2.43), .085, .09, (1., .82, .52), .06, glow=2.5 * lit)
    else:
        for x in (-1.3, 1.3):
            b.box((x - .16, -.6, tall - .04), (x + .16, 1.4, tall), (1., .96, .88), .01, glow=lit)
        b.box((-side, -13, tall), (side, back, tall + .1), (.55, .56, .56), 0, .9, name='Ceiling', grain='tile')
    door, half = -2.35, .66
    hinge = Vector((door - half, back - .05, 0))
    for lo, hi in (((door - half - .06, back - .09, 0), (door - half, back + .15, 2.2)), ((door + half, back - .09, 0), (door + half + .06, back + .15, 2.2)),
                   ((door - half - .06, back - .09, 2.15), (door + half + .06, back + .15, 2.22))):
        b.box(lo, hi, trim, .01)
    dark = (.002, .002, .004)      # a passage that swallows light, deep enough to stand in
    for lo, hi in (((door - half - .1, back + 1.9, 0), (door + half + .1, back + 2., 2.3)), ((door - half - .1, back + .15, 0), (door - half, back + 2., 2.3)),
                   ((door + half, back + .15, 0), (door + half + .1, back + 2., 2.3)), ((door - half, back + .15, 2.16), (door + half, back + 2., 2.3)),
                   ((door - half, back + .02, -.1), (door + half, back + 2., .001))):
        b.box(lo, hi, dark, 0, 1.)
    if place.get('behind') == 'stairs':
        # A lit stairwell going down: old wall, slanted rail, one bulb. A lived-in house has somewhere behind the door.
        brick = tuple(k * v for k, v in zip((.62, .46, .32), wall))
        b.box((door - half, back + 1.84, 0), (door + half, back + 1.9, 2.16), brick, 0, .9, glow=.5)
        b.box((door - half, back + .15, .001), (door + half, back + 1.84, .006), tuple(.6 * v for v in brick), 0, .9, glow=.2)
        b.box((door - half, back + .15, 0), (door - half + .02, back + 1.9, 2.16), brick, 0, .9, glow=.3)
        b.box((door + half - .02, back + .15, 0), (door + half, back + 1.9, 2.16), brick, 0, .9, glow=.3)
        for i in range(4):
            b.box((door - half, back + 1.82, .5 * i + .42), (door + half, back + 1.845, .5 * i + .45), tuple(.5 * v for v in brick), 0, .9, glow=.1)
        rail = b.box((-.8, -.03, -.03), (.8, .03, .03), (.36, .2, .1), .01, glow=.25)
        rail.location, rail.rotation_euler.y = (door, back + 1.76, .95), .52
        for x, z, w, h, c in ((-.42, 0, .2, .36, (.34, .23, .13)), (-.44, .36, .16, .26, (.40, .28, .16)), (.42, 0, .18, .3, (.30, .2, .12))):
            b.box((door + x - w, back + 1.3, z), (door + x + w, back + 1.7, z + h), c, .012, .9, glow=.1)
            b.box((door + x - .03, back + 1.295, z), (door + x + .03, back + 1.7, z + h + .003), (.5, .42, .28), 0, .9)
        b.box((door + .33, back + 1.3, 1.95), (door + .34, back + 1.31, 2.16), (.05, .05, .05))
        b.round((door + .335, back + 1.305, 1.83), .05, .12, (1., .78, .42), .03, glow=9.)
        import bpy
        bulb = bpy.data.lights.new('Stairs', 'POINT')
        bulb.energy, bulb.color, bulb.shadow_soft_size = 34., (1., .72, .4), .12
        b.add('Stairs', bulb, Vector((door + .2, back + 1.1, 1.72)))
        for x, z, c in ((-.5, 1.5, (.16, .3, .5)), (-.3, 1.5, (.55, .14, .12))):      # coats on hooks
            b.box((door + x - .08, back + 1.72, z - .5), (door + x + .08, back + 1.82, z), c, .03, .9)
            b.box((door + x - .015, back + 1.7, z), (door + x + .015, back + 1.84, z + .03), (.7, .6, .35))
        for x, z, c in ((-.04, 1.48, (.95, .9, .5)), (.14, 1.6, (.6, .85, .95)), (.1, 1.3, (.95, .7, .75))):      # children's drawings
            b.box((door + x, back + 1.825, z), (door + x + .14, back + 1.838, z + .18), c, 0, .9)
            b.box((door + x + .04, back + 1.82, z + .05), (door + x + .1, back + 1.826, z + .12), tuple(.35 * v for v in c), 0, .9)
    b.eyes = []
    if place.get('behind') == 'eyes':
        for x in (.4, .56):
            eye = b.round((door + x, back + .5, 1.86), .055, .01, (1., .96, .8), glow=5.)
            eye.rotation_euler.x = pi / 2
            b.eyes.append(eye)
    swing = b.door = b.add('Door', None, hinge)

    def leaf(lo, hi, *args):
        return b.box(tuple(Vector(lo) - hinge), tuple(Vector(hi) - hinge), *args, parent=swing)
    if kind == 'containment':
        leaf((door - half, back - .2, .02), (door + half, back - .1, 2.16), (.34, .40, .44), .03, .62, .25)      # shinier steel glints white for one frame when it swings
        for z in (.3, 1.05, 1.8):
            leaf((door - half, back - .23, z), (door + half, back - .19, z + .09), (.16, .17, .19), .01, .4, .7)
        for i in range(10):
            leaf((door - .62 + i * .125, back - .212, .55), (door - .56 + i * .125, back - .198, .8), accent if i % 2 else (.03, .03, .035), 0)
        b.round(tuple(Vector((door, back - .2, 1.42)) - hinge), .15, .05, (.55, .58, .6), parent=swing).rotation_euler.x = pi / 2
        b.round((door, back - .06, 2.42), .12, .16, (1., .10, .04), .09, glow=5.)
        for i in range(7):      # keep-clear stripes on the floor
            b.box((door - .6 + i * .18, 1.7, .001), (door - .51 + i * .18, 2.5, .004), accent, 0)
    else:
        leaf((door - half + .02, back - .18, .02), (door + half - .02, back - .11, 2.14), tuple(c * .8 for c in accent), .012)
        b.round(tuple(Vector((door + half - .14, back - .22, 1.05)) - hinge), .035, .05, (.8, .7, .4), parent=swing)
    dark, wood = (.06, .065, .075), (.34, .21, .12)
    dress(b, place, accent)
    if kind in ('office', 'containment', 'classroom'):
        b.box((-1.35, 1.75, .70), (.35, 2.45, .76), wood if kind != 'containment' else (.32, .35, .37), .012)
        for x in (-1.28, .22):
            b.box((x, 1.82, 0), (x + .06, 2.38, .70), dark, .006)
        b.box((-.95, 2.2, .82), (-.30, 2.24, 1.2), dark, .012)
        b.box((-.91, 2.19, .86), (-.34, 2.2, 1.16), (.16, .55, .62), 0, glow=1.5)
        b.box((-.7, 2.15, .76), (-.55, 2.3, .82), dark, .006)
        for i in range(3):
            b.box((.02, 1.9 + i * .01, .76 + i * .035), (.26, 2.2, .79 + i * .035), ((.8, .76, .62), accent, (.75, .75, .74))[i], .004)
    if kind == 'office':
        b.box((2.55, 1.9, 0), (3.2, 2.7, 1.45), (.40, .42, .44), .012, .4, .4)
        for z in (.35, .72, 1.09):
            b.box((2.6, 1.88, z), (3.15, 1.9, z + .31), (.46, .48, .50), .006, .4, .4)
            b.box((2.8, 1.85, z + .2), (2.95, 1.88, z + .23), (.7, .7, .7), .004)
        b.round((-3.0, 1.9, 0), .17, .32, accent, .21)
        for i in range(9):
            a = i * .7
            leaf = b.box((-.05, -.02, 0), (.05, .02, .62), (.08, .32, .12), .008, parent=None)
            leaf.location, leaf.rotation_euler = (-3.0 + .1 * cos(a), 1.9 + .1 * sin(a), .62), (.5 * sin(a), .5 * cos(a), a)
    if kind == 'containment':
        for i in range(18):
            x = -side + i * .39
            if abs(x + .1 - door) < half + .2:
                continue
            b.box((x, back - .065, 1.06), (x + .2, back - .04, 1.2), accent if i % 2 else dark, 0)
        for x in (-3.15, 3.15):
            b.round((x, 2.2, 0), .11, tall, (.38, .40, .42))
            b.round((x, 2.2, 1.4), .14, .1, accent)
        b.box((-.72, back - .07, 2.45), (.30, back - .03, 2.82), dark, .01)
    if kind == 'bedroom':
        b.box((-1.5, 1.3, .18), (.35, 2.8, .5), (.74, .72, .70), .05)
        b.box((-1.5, 1.25, .36), (.35, 2.2, .58), accent, .05)
        b.box((-1.3, 2.3, .5), (-.5, 2.72, .68), (.86, .86, .84), .07)
        b.box((-1.55, 2.76, 0), (.4, 2.86, 1.05), wood, .02)
        b.box((2.55, 2.25, 0), (3.1, 2.75, .55), wood, .015)
        b.round((2.82, 2.5, .55), .08, .2, (.7, .6, .5), .05)
        b.round((2.82, 2.5, .75), .17, .2, (1., .76, .42), .11, glow=2.5)
    if kind == 'kitchen':
        b.box((-1.6, 2.2, 0), (2.5, 2.85, .88), (.80, .78, .72), .012)
        b.box((-1.65, 2.15, .88), (2.55, 2.87, .94), (.18, .18, .2), .01, .25)
        b.box((2.55, 2.05, 0), (3.3, 2.85, 1.9), (.78, .80, .81), .04, .3, .3)
        b.box((2.6, 2.03, 1.18), (3.25, 2.052, 1.2), (.3, .32, .34), 0)
        for y, z, c in ((2.2, 1.5, (.62, .58, .3)), (2.42, 1.62, (.6, .3, .26)), (2.5, 1.36, (.34, .5, .55))):      # notes on the side we see
            b.box((2.535, y - .08, z - .1), (2.552, y + .08, z + .1), c, 0)
        for x, z, c in ((2.75, 1.55, (.6, .3, .26)), (2.98, 1.66, (.62, .6, .5)), (3.1, 1.42, (.3, .45, .5))):
            b.box((x - .08, 2.03, z - .1), (x + .08, 2.052, z + .1), c, 0)
        for x in (-1.5, -.85, -.2):
            b.box((x, 2.55, 1.6), (x + .6, 2.88, 2.3), accent, .012)
    if kind == 'diner':
        b.box((-1.7, 1.9, 0), (1.6, 2.35, 1.02), (.78, .76, .72), .015)
        b.box((-1.78, 1.82, 1.02), (1.68, 2.43, 1.08), accent, .015, .25)
        for x in (-1.2, -.2, .8):
            b.round((x, 1.35, 0), .05, .68, (.6, .6, .62))
            b.round((x, 1.35, .68), .19, .09, accent)
    if kind == 'shop':
        for s in (-1, 1):
            for z in (.35, .85, 1.35):
                b.box((s * 2.95 - .3, -.4, z), (s * 2.95 + .3, 2.5, z + .04), (.6, .6, .6), .006)
                for i in range(9):
                    c = ((.8, .2, .15), (.9, .7, .15), (.15, .45, .7), (.2, .55, .3))[(i + int(z * 2)) % 4]
                    b.box((s * 2.95 - .2, -.3 + i * .3, z + .04), (s * 2.95 + .2, -.12 + i * .3, z + .3), c, .012)
        b.box((-1.3, 1.9, 0), (.3, 2.5, .95), (.34, .36, .38), .015)
    if kind == 'classroom':
        b.box((-1.5, back - .08, 1.2), (.35, back - .04, 2.35), (.05, .16, .11), .01)
    if place.get('sign'):
        b.text(str(place['sign'])[:28], (-.21, back - .075, 2.63), .2, (1., .92, .7), glow=1.2)
    for s in place.get('signs') or []:
        # Words on the wall: a rule, a joke, a warning. They also tell the story with the sound off.
        rows, size, x, z, w, h, front, c = sign_box(s, kind)
        b.box((x - w, front - .1, z - h), (x + w, front - .07, z + h), c, .008)
        ink = (.02, .02, .025) if sum(c) > 1.2 else (1., 1., .96)
        b.text('\n'.join(rows), (x, front - .106, z), size, ink)
    b.textured = b.use_maps = b.use_relief = False


def prop(b, spec):
    """Build a small prop around its own origin, so it can be held or put down."""
    root = b.add('Prop ' + spec['name'], None, spec.get('at', (0, 0, 0)))
    c, k, kind = tuple(spec.get('color', (.8, .3, .15))), float(spec.get('size', 1)), spec['kind']
    root.scale = (k,) * 3
    dark, pale = (.04, .045, .05), (.85, .84, .80)
    if kind == 'box':
        b.box((-.16, -.16, 0), (.16, .16, .3), c, .012, parent=root)
        b.box((-.03, -.165, 0), (.03, .165, .305), tuple(x * .6 for x in c), .002, parent=root)
    elif kind == 'ball':
        z = [.16 - .155 * cos(pi * i / 10) for i in range(11)]
        for lo, hi, i in zip(z, z[1:], range(10)):
            shade = c if i != 5 else (.9, .9, .86)      # one pale band, so a roll shows
            for ob in [b.round((0, 0, lo), max(.004, .155 * sin(pi * i / 10)), hi - lo, shade, max(.004, .155 * sin(pi * (i + 1) / 10)), root)]:
                for face in ob.data.polygons:
                    face.use_smooth = len(face.vertices) == 4
    elif kind == 'phone':
        b.box((-.05, -.012, -.1), (.05, .012, .1), dark, .012, parent=root)
        b.box((-.042, -.0135, -.085), (.042, -.0115, .085), (.35, .7, 1.), .002, glow=2., parent=root)
    elif kind in ('clipboard', 'folder'):
        b.box((-.13, -.01, -.17), (.13, .01, .17), wood_or(c), .006, parent=root)
        b.box((-.11, -.016, -.15), (.11, -.009, .13), pale, .002, parent=root)
        for i in range(5):
            b.box((-.085, -.018, .08 - i * .045), (.03 + .05 * (i % 2), -.0155, .088 - i * .045), dark, 0, parent=root)
        b.box((-.05, -.024, .135), (.05, .002, .175), (.6, .6, .62), .004, metal=.7, parent=root)
    elif kind == 'mug':
        b.round((0, 0, 0), .05, .11, c, parent=root), b.box((.045, -.01, .025), (.085, .01, .085), c, .008, parent=root)
    elif kind == 'sign':
        b.round((0, 0, 0), .2, .03, dark, parent=root), b.round((0, 0, .03), .025, .9, (.5, .5, .5), parent=root)
        b.box((-.36, -.02, .9), (.36, .02, 1.4), c, .012, parent=root)
        words = str(spec.get('text', 'SIGN'))
        b.text(words, (0, -.03, 1.15), min(.17, .95 / max(4, max(map(len, words.split('\n'))))), (1, 1, 1), root)
    elif kind == 'cone':
        b.box((-.17, -.17, 0), (.17, .17, .03), (.9, .28, .04), .008, parent=root), b.round((0, 0, .03), .13, .5, (.9, .28, .04), .025, root)
        b.round((0, 0, .2), .098, .1, pale, .078, root)
    elif kind == 'cake':
        b.round((0, 0, 0), .17, .11, c, parent=root), b.round((0, 0, .11), .175, .03, pale, parent=root)
        b.round((0, 0, .14), .012, .09, (.3, .6, .9), parent=root), b.round((0, 0, .23), .014, .03, (1., .6, .15), .002, root, glow=6.)
    elif kind == 'bucket':
        b.round((0, 0, 0), .11, .26, c, .15, root)
    if spec.get('text') and kind in ('box', 'folder'):
        b.text(str(spec['text'])[:12], (0, -.17 if kind == 'box' else -.02, .16 if kind == 'box' else 0), .05, (1, 1, 1), root)
    return root


def wear(b, actor, kind):
    """Something on the head, in the rig's own units: the head is a cylinder of radius .7, from 4.1 to 5.2 up, facing -Y."""
    from mathutils import Matrix
    root = b.add('Wear ' + kind, None)
    bone = actor.arm.data.bones['Head']
    root.parent, root.parent_type, root.parent_bone = actor.arm, 'BONE', 'Head'
    root.matrix_parent_inverse = (bone.matrix_local @ Matrix.Translation((0, bone.length, 0))).inverted()

    def dot(angle, z, r, rgb, out, glow=0., tall=1., name='eye or mouth'):      # named like a face, so an impact frame leaves it readable
        a = radians(angle)
        ob = b.round((out * sin(a), -out * cos(a), z), r, .02, rgb, parent=root, glow=glow, name=name)
        ob.rotation_euler, ob.scale = (pi / 2, 0, a), (1, tall, 1)
    if kind == 'mask':
        n, r = 20, .9
        rim = [(radians(-62 + 124 * i / n), 4.2 + .2 * abs(i / n * 2 - 1) ** 2, 5.16 - .2 * abs(i / n * 2 - 1) ** 2) for i in range(n + 1)]
        me = bpy.data.meshes.new('Mask')
        me.from_pydata([(r * sin(a), -r * cos(a), z) for a, lo, hi in rim for z in (lo, hi)], [], [(2 * i, 2 * i + 2, 2 * i + 3, 2 * i + 1) for i in range(n)])
        me.materials.append(material('Mask', (.86, .84, .76), .45))
        b.add('Mask', me, parent=root).modifiers.new('Thick', 'SOLIDIFY').thickness = .05
        for s in (-1, 1):
            dot(s * 22, 4.72, .15, (.004, .004, .005), .925, tall=.8)
            dot(s * 22, 4.72, .03, (1., .95, .8), .95, 4.)
            for a, z in ((8, 4.48), (24, 4.46), (8, 4.33), (24, 4.35)):
                dot(s * a, z, .034, (.01, .01, .012), .925)
        dot(0, 4.9, .05, (.05, .30, .34), .925, tall=4.2, name='Mark')      # our own mark, not a film's
    elif kind == 'bag':
        b.round((0, 0, 3.98), 1.08, 1.75, (.48, .32, .18), 1.0, root, 24)
        for s in (-1, 1):
            dot(s * 21, 4.75, .15, (.004, .004, .005), 1.06)
            dot(s * 21, 4.75, .035, (1., .95, .8), 1.09, 4.)
        dot(0, 4.35, .2, (.03, .02, .02), 1.07, tall=.25)
    elif kind == 'horns':
        for s in (-1, 1):
            b.round((s * .5, -.1, 5.4), .17, .62, (.72, .05, .04), .02, root, 16).rotation_euler = (0, s * .38, 0)
    elif kind == 'crown':
        b.round((0, 0, 5.62), .62, .24, (.95, .66, .12), .68, root)
        for i in range(8):
            a = pi * i / 4
            b.round((.62 * sin(a), -.62 * cos(a), 5.84), .12, .26, (.95, .66, .12), .01, root, 8)
    elif kind == 'shadow':
        for s in (-1, 1):
            dot(s * 22, 4.66, .15, (1., .97, .85), .78, 6., 1.25)
    obs = [root, *root.children_recursive]
    for ob in obs:
        for coll in list(ob.users_collection):
            coll.objects.unlink(ob)
        actor.arm.users_collection[0].objects.link(ob)
    return obs


def run_time(length):
    """Seconds the video runs: the next half second, so no frozen picture sits after the last joke. Halves are whole frames at 24 and 30."""
    halves = max(120, ceil((length - .15) * 2))
    return halves // 2 if halves % 2 == 0 else halves / 2


def _list(x):
    return [x] if isinstance(x, str) and x else list(x or [])


def wood_or(c):
    return tuple(c)


# -------------------------------------------------------------------- acting
class Player:
    """Everything one person does, as a list of timed directions. Any second can be asked for in any order."""

    falls = dashes = ()
    lag = 0.      # seconds the picture is behind the voice, just after an impact frame
    # A creature has its own numbers for these. This is a person.
    base, head_high, fore, girth, wide, sight, close = 1., .865, 0., .31, .74, 1.58, 1.

    def __init__(self, name, mark, height=1.):
        from productions.wall_cast import Actor
        self.name, self.actor = name, Actor(name)
        self.start(mark)

    def start(self, mark, base=1.):
        """Standing at a mark with nothing to do yet."""
        self.base = base
        x, y, yaw = (*mark, 0)[:3]
        self.events, self.walks, self.voice = [(-9., {}, 'neutral', None)], [(-9., -8., (x, y), (x, y), yaw, yaw, [(0., x, y, yaw)])], []
        self.offset = sum(map(ord, self.name)) * .37
        self.sizes, self.scale, self.gone = [(-9., base)], self.actor.arm.scale.copy(), []
        self.stress, self.snatches, self.tucks, self.falls, self.dashes = [], [], [], [], []

    def here(self, t):
        return not any(a <= t < b for a, b in self.gone)

    def leave(self, t):
        if self.here(t):
            self.gone.append((t, 1e9))

    def appear(self, t, to):
        if self.gone:
            self.gone[-1] = (self.gone[-1][0], t)
        x, y, yaw = (*to, 0)[:3]
        self.walks.append((t, t + .01, (x, y), (x, y), yaw, yaw, [(0., x, y, yaw)]))

    def snatch(self, t, to):
        self.snatches.append((t, to))
        self.leave(t + SNATCH)

    def hit(self, t):
        """How hard the body lands on the latest stressed word, and which way it leans. Talking moves the whole person."""
        i = bisect_right(self.stress, t) - 1
        u = (t - self.stress[i]) / .42 if i >= 0 else 1.
        return (sin(pi * u ** .6) * (1 - .35 * u), 1 if i % 2 else -1) if 0 < u < 1 else (0., 1)

    def struck(self, t, how, to=None, by=None):
        x, y, yaw = self.place(t)[:3]
        fall = Fall(t, how, (x, y), yaw, to, by)
        self.falls.append(fall)
        if how == 'launch':
            self.leave(fall.land)
        elif how not in ('spin', 'squash'):
            self.walks.append((t, t + .01, fall.end, fall.end, yaw, yaw, [(0., *fall.end, yaw)]))
        return fall

    def fallen(self, t):
        """The body's state while it is in the air or on the floor, or None."""
        for f in reversed(self.falls):
            if f.at <= t:
                return f.state(t, self.size(t))

    def size(self, t):
        i = max(0, bisect_right([s[0] for s in self.sizes], t) - 1)
        was = self.sizes[i - 1][1] if i else self.sizes[0][1]
        return was + (self.sizes[i][1] - was) * spring((t - self.sizes[i][0]) / .4)

    def tall(self, t):
        return self.actor.height * self.size(t)

    def direct(self, at, do, face, look=None, late=0.):
        """The face and the eyes change at `at`. The body follows `late` seconds after."""
        self.events.append((at, POSES[do], face, look, late))

    def begins(self, i):
        """When the body starts on direction i."""
        return self.events[i][0] + sum(self.events[i][4:])

    def part(self, t, get, i, sag=0.):
        """One number of the pose, `get(pose)`, at any second. A direction that interrupts another starts from wherever the body had got to."""
        at, now = self.begins(i), get(self.events[i][1])
        span = PUNCH if self.events[i][1] is POSES['punch'] else slapstick.WIND - PUNCH if self.events[i][1] is POSES['wind_up'] else ARRIVE
        now *= 1 - sag * smooth((t - at - .5) / 1.1)
        if not i or t >= at + span:
            return now
        was = self.part(min(t, at), get, i - 1, sag)
        return was + (now - was) * spring((t - at) / span)

    def shut(self, t):
        """How far the eyes are closed to change the face, 0 to 1. A blow is too quick for that, so its eyes stay open."""
        i, most = max(0, bisect_right([e[0] for e in self.events], t) - 1), 0.
        for j in range(max(1, i), min(i + 2, len(self.events))):
            at = self.events[j][0]
            if self.events[j][2] != self.events[j - 1][2] and not any(abs(f.at - at) < .1 for f in self.falls):
                most = max(most, smooth((BLINK / 2 + .03 - abs(t - at)) / .03))
        return most

    def mirth(self, t, i):
        """A laugh: how far the arm is up, the rock of the body and the jolt of the head."""
        much, u = self.part(t, lambda e: e.get('laugh', 0.), i), (t + self.offset) / LAUGH
        return much * (.5 - .5 * cos(2 * pi * u)), much * sin(2 * pi * u), much * sin(2 * pi * (t + self.offset) / .1)

    def walk(self, start, end, to, run=False):
        """Travel time follows distance. A long way in a short line becomes a run, never a slide."""
        x0, y0, yaw0 = self.place(start)[:3]
        x1, y1, yaw1 = (*to, yaw0)[:3]
        path = self._curve((x0, y0), (x1, y1), yaw0, yaw1)
        far = path[-1][0]
        need = walk_time(end - start, far, run) + (TURN * (.5 if run else 1) if abs((path[0][3] - yaw0 + 180) % 360 - 180) > 25 else 0)
        self.walks.append((start, start + need, (x0, y0), (x1, y1), yaw0, yaw1, path))

    @staticmethod
    def _curve(a, b, yaw0, yaw1):
        """Distance, x, y and heading along a bend that leaves and arrives the way the person faces.

        People who turn while travelling sideways skate. On this path the body always moves where it points.
        """
        far = hypot(b[0] - a[0], b[1] - a[1])
        if far < .05:
            return [(0., *a, yaw0), (0., *b, yaw1)]
        head = degrees(atan2(b[0] - a[0], -(b[1] - a[1])))

        def near(yaw):
            most = min(40., 15 * far)      # a tight bend in a short walk skates, so short walks go straight
            return head + max(-most, min(most, (yaw - head + 180) % 360 - 180))
        h0, h1, reach = radians(near(yaw0)), radians(near(yaw1)), far * .36
        p = a, (a[0] + sin(h0) * reach, a[1] - cos(h0) * reach), (b[0] - sin(h1) * reach, b[1] + cos(h1) * reach), b
        out, gone = [], 0.
        for i in range(41):
            k = i / 40
            w = (1 - k) ** 3, 3 * k * (1 - k) ** 2, 3 * k * k * (1 - k), k ** 3
            x, y = (sum(c * q[j] for c, q in zip(w, p)) for j in (0, 1))
            d = (1 - k) ** 2, 2 * k * (1 - k), k * k
            dx, dy = (sum(c * (p[n + 1][j] - p[n][j]) for n, c in enumerate(d)) for j in (0, 1))
            gone += hypot(x - out[-1][1], y - out[-1][2]) if out else 0.
            out.append((gone, x, y, degrees(atan2(dx, -dy))))
        return out

    def place(self, t):
        down = self.fallen(t)
        if down:
            return *down['at'][:2], down['yaw'], 0., 0.
        w = self.walks[max(0, bisect_right([w[0] for w in self.walks], t) - 1)]
        start, end, _, b, yaw0, yaw1, path = w
        far = path[-1][0]
        first = TURN if far >= .05 and abs((path[0][3] - yaw0 + 180) % 360 - 180) > 25 else 0.      # turn, then step
        u = min(1., max(0., (t - start - first) / (end - start - first)))

        def turn(p, q, k):
            return p + ((q - p + 180) % 360 - 180) * smooth(k)
        if far < .05:
            return *b, turn(yaw0, yaw1, u), 0., 0.
        # Ease only the ends, so the middle of the walk keeps a steady speed.
        e = .45
        v = (u * u / (2 * e) if u < e else u - e / 2 if u < 1 - e else 1 - e - (1 - u) ** 2 / (2 * e)) / (1 - e)
        i = min(len(path) - 2, max(0, bisect_right([q[0] for q in path], v * far) - 1))
        p, q = path[i], path[i + 1]
        k = (v * far - p[0]) / max(1e-6, q[0] - p[0])
        x, y = p[1] + (q[1] - p[1]) * k, p[2] + (q[2] - p[2]) * k
        yaw = turn(yaw0, p[3] + (q[3] - p[3]) * k, (t - start) / TURN)
        # Whatever turn is left happens on the spot, once the feet have stopped.
        yaw = turn(yaw, yaw1, (t - end) / .3)
        # The step count is a whole number of half cycles, so both feet finish under the body.
        cycles = max(.5, round(2 * far / (self.actor.stride * self.size(end))) / 2)
        return x, y, yaw, v * cycles if 0 < u < 1 else 0., far

    def level(self, t):
        t += self.lag
        for start, end, levels in self.voice:
            if start <= t < end:
                if levels is None:
                    k = t - start
                    return max(0., sin(k * 23) * .5 + sin(k * 9.3) * .35 + .2)
                i = int((t - start) * RATE)
                return levels[i] if i < len(levels) else 0.
        return 0.

    def _aim(self, look, heads, x, y, yaw):
        """How far the head turns and tips to look at someone. A beat can turn it right round. Listening turns it part way."""
        strong = isinstance(look, tuple)
        look = look[0] if strong else look
        if look not in heads:
            return 0., 0.
        hx, hy, hz = heads[look]
        off = (degrees(atan2(hx - x, -(hy - y))) - yaw + 180) % 360 - 180
        # Stage cheat: eyes go most of the way to the other person, so the lens still sees the face.
        pan = max(-80., min(80., off)) if strong else max(-60., min(60., off * .78))
        return pan, max(-20., min(24., degrees(atan2(hz - self.sight, max(.4, hypot(hx - x, hy - y))))))

    def pose(self, t, heads):
        i = max(0, bisect_right([e[0] for e in self.events], t) - 1)
        seen, now, face = self.events[i][:3]
        was, at = self.events[i - 1][1] if i else {}, self.begins(i)      # the face is seen first, then the body starts
        x, y, yaw, step, _ = self.place(t)
        self.actor.arm.scale = self.scale * self.size(t)
        level = self.level(t)

        def value(key):
            return self.part(t, lambda e: e.get(key, 0.), i)
        # A held pose sags a little, a stressed word lifts it again, and fear shakes it. Nobody freezes.
        hit, way = self.hit(t)
        shake = {'terrified': 1., 'scream': .8, 'crying': .6, 'touched': .35}.get(face, 0.) * (sin(t * 41 + self.offset) + .6 * sin(t * 29))
        left, right = (tuple(self.part(t, lambda e: e.get(key, (0, 0, 0))[n], i, .13) for n in range(3)) for key in ('left', 'right'))
        left = left[0] + hit * (13 if way > 0 else 6) * (abs(left[0]) + abs(left[1]) > 3) + 1.5 * shake, left[1] + 5 * hit * (abs(left[1]) > 12), left[2] + 6 * hit
        right = right[0] + hit * (13 if way < 0 else 8) - 1.5 * shake, right[1] + 5 * hit * (abs(right[1]) > 12), right[2] + 9 * hit
        beat = value('beat') * (level * .7 + .3 * sin(t * 5.1 + self.offset)) * (level > .02)
        right = right[0] + beat, right[1] + value('wag') * sin(t * 13), right[2] + beat * .8
        if 'left' in now:
            left = left[0] + beat * .8, left[1], left[2] - beat * .6
        slap, rock, jolt = self.mirth(t, i)
        right = right[0] + 42 * slap, right[1], right[2] + 20 * slap
        down = value('down') - 5.5 * hit + 1.3 * sin(t * 1.3 + self.offset) + 3 * jolt
        # The head travels from the last thing it looked at. Starting from straight ahead would whip it on every new direction.
        u = smooth((t - seen) / .26)
        before, after = (self._aim(e[3], heads, x, y, yaw) for e in (self.events[max(0, i - 1)], self.events[i]))
        glance = (before[0] + (after[0] - before[0]) * u + 3.5 * hit * way, down + before[1] + (after[1] - before[1]) * u)
        # A jump: dip, leave the floor with the knees tucked, land, absorb. It counts from when the cheering began, so it never starts in mid air.
        j = i if now.get('bob') else i - 1
        while j > 0 and self.events[j - 1][1].get('bob'):
            j -= 1
        began, bob = self.begins(max(0, j)), value('bob')
        p = ((t - began) / JUMP) % 1
        rise, land = max(0., (p - .45) / .55), 0.
        if was.get('bob') and not now.get('bob'):
            # A new pose never cuts a jump short. He finishes the arc, lands on both feet, sinks and comes back up.
            down = began + ceil((at - began) / JUMP) * JUMP
            bob, since = float(t < down), t - down
            if since >= 0:
                land = sin(pi * min(1., since / .3)) + .25 * sin(pi * min(1., max(0., (since - .3) / .22)))
        hop = bob * .24 * 4 * rise * (1 - rise)
        # Weight is in the dip: the body folds and the arms swing down, then everything goes up together.
        dip = bob * sin(pi * min(1., p / .45)) if p < .45 else 0.
        fold = max(dip, land)
        land += dip + bob * .4 * sin(pi * rise) * (p >= .45)
        left, right = ((a[0] * (1 - .62 * fold), *a[1:]) for a in (left, right))
        self.facing = yaw + glance[0]
        lean, crouch = value('lean') + 2.2 * level + 3.2 * hit + 1.1 * sin(t * 1.05 + self.offset) + .5 * shake + 7 * rock, value('crouch') + land
        lean += 15 * fold
        tip = 0.
        for began, (gx, gy, gz) in self.snatches:
            if began <= t < began + SNATCH + .05:
                # Pulled by the collar. The shoulders go, then the feet leave the floor and trail toward us.
                u = min(1., (t - began) / SNATCH)
                # The feet hold for the first fifth, so the yank has something to beat.
                jerk, fly = smooth(u / .16), max(0., (u - .2) / .8) ** 1.7
                tip = 70 * smooth((u - .2) / .45)
                step = .95 + 1.5 * (u - .2) if u > .2 else 0.      # legs kick one after the other
                yaw += 16 * sin(pi * min(1., u * 1.15))
                away, rise = radians(yaw), .95 * self.size(t)
                x, y, hop = x + (gx - x) * fly, y + (gy - y) * fly, gz * fly + .3 * sin(pi * min(1., fly * 1.3)) + rise * (1 - cos(radians(tip))) * .8
                # Tip around the chest, so the hips and feet swing forward while the collar goes back.
                swing = rise * sin(radians(tip)) * smooth((u - .2) / .45)
                x, y = x + sin(away) * swing, y - cos(away) * swing
                bend = smooth((u - .2) / .4)
                lean, crouch = lean * (1 - jerk) + jerk * (-38 * (1 - bend) + 18 * bend), .35 * bend
                flail = 16 * sin(t * 44)
                left, right = (62 + 62 * jerk + flail, 24, 10), (62 + 62 * jerk - flail, 24, 10)
                glance = (glance[0] * (1 - jerk), -14 * jerk)
        for shut in self.tucks:
            if shut - .26 <= t < shut + .3:
                # A door is about to close on them. Arms come in and the shoulders lean away. The feet stay put.
                u = smooth((t - shut + .26) / .22)
                left, right, lean = tuple(v * (1 - u) for v in left), tuple(v * (1 - u) for v in right), lean - 9 * u
        flat, down = 1., self.fallen(t)
        if down:
            # Arms and legs go everywhere in the air and lie spread on the floor. The head rolls toward the lens so the face still acts.
            (x, y, hop), tip, yaw, flat, loose = slapstick.feet(down, self.size(t)), down['tip'], down['yaw'], down['flat'], down['loose']
            if flat == 1.:
                air = loose > .5
                flap = (34 if air else 5) * sin(t * (31 if air else 7) + self.offset)
                spread = slapstick.sprawl(down, flap)
                m = smooth(loose / .4)
                left, right = (tuple(p * (1 - m) + q * m for p, q in zip(a, b)) for a, b in zip((left, right), spread))
                right = right[0] - 46 * level * m, right[1], right[2]
                step, crouch, lean = (1.1 * t % 1 if air else 0.), .25 * air, lean * (1 - m)
                glance = (-.62 * ((yaw + 180) % 360 - 180) * m if not air else 0., 4 * sin(t * 2))
        shut = self.shut(t)
        self.drawn = face, round(level, 3), round(glance[0], 2), round(shut, 2)
        self.actor.pose(t, (x, y, hop), yaw, face=face, speaking=level, look=glance, lean=lean, shut=shut,
                        left=left, right=right, step=step, crouch=max(0., min(1., crouch + .5 * max(0., .12 - abs(t - at - .1)))))
        torso_turn = max(-28., min(28., glance[0] * .35)) if not down and abs(glance[0]) > 1. else 0.
        if torso_turn and hasattr(self.actor, '_bones') and 'Torso' in self.actor._bones:
            from mathutils import Matrix
            twist = Matrix.Rotation(radians(torso_turn), 3, 'Z')
            t_bone, (t_inv, t_bas) = self.actor._bones['Torso'], self.actor._rest['Torso']
            t_bone.rotation_quaternion = (t_bone.rotation_quaternion.to_matrix() @ t_inv @ twist @ t_bas).to_quaternion()
            h_bone, (h_inv, h_bas) = self.actor._bones['Head'], self.actor._rest['Head']
            h_bone.rotation_quaternion = (h_inv @ twist.transposed() @ h_bas @ h_bone.rotation_quaternion.to_matrix()).to_quaternion()
        self.actor.arm.rotation_euler.x = radians(-tip)
        self.actor.arm.scale.z *= 1 - .09 * min(1., fold) + .05 * bob * sin(pi * rise)      # a touch of squash and stretch
        if flat != 1.:
            wide = 1 + .42 * (1 - flat)
            self.actor.arm.scale = (self.actor.arm.scale.x * wide, self.actor.arm.scale.y * wide, self.actor.arm.scale.z * flat)
        if 'tilt' in now or 'tilt' in was:
            from mathutils import Matrix
            bone, tilt = self.actor._bones['Head'], value('tilt')
            inverse, basis = self.actor._rest['Head']
            bone.rotation_quaternion = (bone.rotation_quaternion.to_matrix() @ inverse @ Matrix.Rotation(radians(tilt), 3, 'Y') @ basis).to_quaternion()

    def head(self, t):
        down = self.fallen(t)
        if down:
            return slapstick.head(down, self.size(t))
        x, y = self.place(t)[:2]
        return x, y, .865 * self.tall(t)

    def middle(self):
        """Where the face is right now, from the head bone, so a crouch, a hop or a bowed head moves it."""
        from mathutils import Vector
        rig = self.actor.arm
        bone = rig.pose.bones['Head']
        return rig.matrix_world @ bone.matrix @ bone.bone.matrix_local.inverted() @ Vector((0, -.6, 4.6))


class Film:
    """Builds the whole video from the story file. `frame(t)` sets any moment without playing up to it."""

    def __init__(self, scene, source):
        import light_kit
        import story as words
        source = Path(source)
        self.story = data = json.loads(source.read_text(encoding='utf-8'))
        bad = validate(data)
        if bad:
            raise ValueError('; '.join(bad))
        clock_path = source.with_suffix('.clock.json')
        clock = json.loads(clock_path.read_text(encoding='utf-8')) if clock_path.is_file() else None
        if clock and clock.get('script') != words.voice_hash(data):
            print('[stage] The words changed after recording. Using estimated times.', flush=True)
            clock = None
        self.scene, self.rows = scene, words.timed(data, clock)
        self.length = self.rows[-1][1]
        self._scene()
        self.b = Builder(scene)
        self.rig = light_kit.Rig(scene, data['mood'])
        self._place(data['place'])
        light_kit.grade(scene, .35 if self.inside else .48)
        self.props = {p['name']: prop(self.b, p) for p in data.get('props') or []}
        used = [n for line in data['lines'] for n in (*(line.get('take') or {}).values(), *(line.get('put') or {}), *(slapstick.spec(h).get('by') for h in (line.get('hit') or {}).values()))]
        for p in data.get('props') or []:
            if 'at' not in p and p['name'] in used:
                self.props[p['name']].location.z = -9.      # waits off stage until someone takes it or it is put down
        self.flat = {p['name'] for p in data.get('props') or [] if p['kind'] in ('clipboard', 'folder')}
        self.level, self.turned = {n: o.location.z for n, o in self.props.items()}, {n: o.rotation_euler.z for n, o in self.props.items()}
        self.players = {n: Player(n, mark) for n, mark in data['cast'].items()}
        self.beasts = {n: creatures.make(n, c, scene) for n, c in (data.get('creatures') or {}).items()}
        self.players.update(self.beasts)
        self._crowd(data['place'])
        self.worn = {n: [(-9., tuple(_list((data.get('wear') or {}).get(n))))] for n in self.players}
        for start, _, line in self.rows:
            for n, what in (line.get('wear') or {}).items():
                self.worn[n].append((start, tuple(_list(what))))
        self.fx, self.flying, self.high = slapstick.Effects(self), {}, 2.
        self.blows, self.stops, self.ink, self.blow_fighters = slapstick.impacts(data, self.rows), slapstick.stops(data, self.rows), None, []
        self.costume = {n: {k: wear(self.b, self.players[n].actor, k) for k in {k for _, ks in w for k in ks}} for n, w in self.worn.items()}
        self.skins = {}
        self._extras(data.get('extras') or [])
        self.door = [(-9., 'slam')]
        self.held = []           # (time, prop, person or None, place)
        levels = (clock or {}).get('levels') or []
        for i, (start, end, line) in enumerate(self.rows):
            self._line(i, start, end, line, levels[i] if i < len(levels) else None)
        for p in self.players.values():
            p.events.sort(key=lambda e: e[0])
        self._shots()
        self._weld()
        self.hidden = []
        self.bodies = {n: [o for o in p.actor.arm.users_collection[0].objects if not o.hide_render] for n, p in self.players.items()}
        for n, kinds in self.costume.items():
            self.bodies[n] = [o for o in self.bodies[n] if not any(o in got for got in kinds.values())]
        self._measure_headroom()
        self.rig.only([o for p in self.players.values() for o in p.actor.arm.users_collection[0].objects]
                      + [o for root in (*self.props.values(), *([self.b.door] if self.inside else [])) for o in (root, *root.children_recursive)])
        self._scenery()
        self.start = {n: (tuple(o.location), tuple(o.rotation_euler)) for n, o in self.props.items()}
        self.extra = None
        if data.get('module'):
            import importlib
            self.extra = importlib.import_module(data['module']).setup(self)
        self.frame(0.)

    def _scene(self):
        s = self.scene
        # Neutral keeps toy colours saturated under a bright key. AgX washed skin and jackets to cream.
        s.view_settings.view_transform = 'Khronos PBR Neutral'
        s.eevee.use_raytracing = False      # traced bounces left grain on flat walls and doubled the frame time
        s.eevee.use_shadows, s.eevee.shadow_ray_count = True, 2      # one ray left speckles in every soft shadow
        if not s.camera:
            cam = bpy.data.objects.new('Camera', bpy.data.cameras.new('Camera'))
            s.collection.objects.link(cam)
            s.camera = cam
        d = s.camera.data
        d.sensor_fit, d.sensor_height, d.lens, d.clip_start, d.clip_end = 'VERTICAL', SENSOR, LENS, .05, 1400

    def _place(self, place):
        import sculpt
        from world_gen import World
        time, seed = place.get('time', 'night'), int(place.get('seed', 1))
        use_maps = bool(place.get('maps', sculpt.DEFAULT_MAPS))
        use_relief = bool(place.get('relief', sculpt.DEFAULT_RELIEF) and use_maps)
        self.inside, self.anchors = place['kind'] in ROOMS, anchors(place['kind'], place)
        if place['kind'] in WORLDS:
            from worlds import Realm
            self.world = Realm(self.scene, place)
            self.rig.gain = {'day': .5, 'golden': .6, 'dawn': .7}.get(self.world.time, 1.)
        elif self.inside:
            # Turn the street so it runs past the window.
            self.world = World(self.scene, seed=seed, place=place.get('outside', 'town'), time=time, origin=(0, 11.5, -.4), heading=90,
                               keep=(-60, -9, -5, 9), surface=(-8, -4, -4, 4), light=False, lamp_lights=2, people=1, maps=use_maps, relief=use_relief)
            room(self.b, place, self.rig.look['room'])
            glow = self.lamp = bpy.data.lights.new('Room', 'AREA')
            glow.shape, glow.size, glow.size_y = 'RECTANGLE', 5., 4.
            glow.use_shadow = False
            ob = bpy.data.objects.new('Room', glow)
            self.scene.collection.objects.link(ob)
            ob.location = 0, .4, 2.95
            # That one shines down, which left the ceiling a black slab. This one shines up from above every head.
            up = self.uplight = bpy.data.lights.new('Ceiling light', 'AREA')
            up.shape, up.size, up.size_y, up.use_shadow = 'RECTANGLE', 6., 8., False
            ob = bpy.data.objects.new('Ceiling light', up)
            self.scene.collection.objects.link(ob)
            ob.location, ob.rotation_euler.x = (0, -1.2, 2.55), pi
            self._room_light()
        else:
            self.world = World(self.scene, seed=seed, place=place['kind'], time=time, light=True, surface=(0, 0, 0, 0), keep=tuple(place.get('keep', (-3, -4, 3, 6))), maps=use_maps, relief=use_relief)
            # The sun already lights the face. Full film lights on top bleach skin to cream.
            self.rig.gain = {'day': .5, 'golden': .6, 'dawn': .7}.get(time, 1.)

    def _crowd(self, place):
        """Background people made from designs, so a space port is full of its own travellers."""
        import random
        import designs
        import sculpt
        import worlds
        self.folk, want = [], designs.crowd({'place': place})
        if not want['designs']:
            return
        seed = int(place.get('seed', 1))
        pick, made, girth = random.Random(seed), [], .31
        seats = None if want['at'] else getattr(self.world, 'seats', None)
        cheering = not want['at'] and (seats is not None or place['kind'] == 'obby')
        for i, name in enumerate(want['designs']):
            p = creatures.make(f'Crowd {i}', {'design': name, 'at': [0, 0, 0]}, self.scene, plain=True)
            p.events = [(-9., POSES['cheer' if cheering else 'idle'], 'happy' if cheering else 'neutral', None)]
            p.pose(1. + i, {})
            size = p.size(0)
            # Seats are small. A pad holds one person, so nobody on it is bigger than one.
            fit = .66 / size if seats is not None else min(1., 1 / size, .55 / (p.girth * size)) if cheering else 1.
            made.append((sculpt.statue(p.actor), fit))
            girth = max(girth, p.girth * size * fit)
        bpy.context.view_layer.update()
        if want['at']:
            spots = []
            for x, y, yaw in [(*q, 0)[:3] for q in want['at']]:
                z = 0. if self.inside else worlds.obby_top(x, y) if place['kind'] == 'obby' else self._ground(x, y, 2.6)
                if z is None or z < -1.5:
                    raise ValueError(f'crowd at [{x}, {y}] has no ground under it')
                spots.append((x, y, z, yaw))
        else:
            lane = self.world.verge - .36 if place['kind'] in STREETS else None
            spots = worlds.crowd_places(place['kind'], worlds.floor_used(self.story), seed, seats, self._ground, self._seen, girth, lane)
            if len(spots) < 4:
                print(f'[stage] Only {len(spots)} people fit in the crowd here. Give them places with "at".', flush=True)
        home = bpy.data.collections.new('Crowd')      # inside the world, so impact frames hide it, but never culled as scenery
        self.world.coll.children.link(home)
        for i, (x, y, z, yaw) in enumerate(spots):
            me, fit = made[i % len(made)]
            ob = bpy.data.objects.new('Crowd', me)
            home.objects.link(ob)
            ob.location, ob.scale = (x, y, z), (pick.uniform(.94, 1.05) * fit,) * 3

            def live(t, ob=ob, z=z, yaw=yaw, late=pick.uniform(0, 6)):
                up, lean, turn = worlds.crowd_motion(t, late, cheering)
                ob.location.z, ob.rotation_euler = z + up, (0, radians(lean), radians(yaw + turn))
            self.folk.append(live)

    def _meets(self, start, way, far=1e4):
        """Where a ray first meets the set. Actors and props do not count."""
        from mathutils import Vector
        start, way, graph = Vector(start), Vector(way).normalized(), bpy.context.evaluated_depsgraph_get()
        own = self.world.coll.objects
        while far > 0:
            hit, at, _, _, ob, _ = self.scene.ray_cast(graph, start, way, distance=far)
            if not hit or ob.name in own:
                return at if hit else None
            far -= (at - start).length + .01
            start = at + way * .01

    def _ground(self, x, y, high=300.):
        """Height of the first thing below. From the sky a roof counts, so nobody ends up inside a house."""
        at = self._meets((x, y, high), (0, 0, -1))
        return at.z if at else None

    def _seen(self, x, y, z):
        """Can the stage see this person's chest and head, or is there a wall in between?"""
        ways = [(x, y + 3., z + up - 1.7) for up in (.9, 1.5)]
        return not any(self._meets((0, -3, 1.7), way, hypot(*way)) for way in ways)

    def _door(self, t):
        if not self.inside:
            return
        angle, was, shake = 0., 0., 0.
        for at, what in self.door:
            if at > t:
                break
            if what == 'bang':
                since = [t - at - b for b in BANGS if t >= at + b]
                shake = max(0., 1 - since[-1] / .26) if since else 0.
            else:
                was, k = angle, min(1., (t - at) / (.16 if what == 'slam' else .5))
                angle = was + (DOORS[what] - was) * (k * k if what == 'slam' else smooth(k))
                shake = max(0., 1 - abs(t - at - .2) / .12) * .6 if what == 'slam' else 0.
        for ob in self.b.eyes:      # whatever is in there blinks
            ob.scale.y = .1 if (t + .9) % 2.7 < .13 else 1.
        d = self.b.door
        d.rotation_euler.z = radians(-angle - 2.4 * shake)
        d.location.y = 2.85 - .05 * shake * abs(sin(t * 60))

    def _rattle(self, t):
        """Small things near a door jump when it bangs, so the hit has weight."""
        if not self.inside:
            return
        hits = [at + b for at, what in self.door if what == 'bang' for b in BANGS] + [at + .16 for at, what in self.door if what == 'slam' and at > 0]
        since = min((t - h for h in hits if h <= t), default=9.)
        owner = {item: name for start, item, name, _ in self.held if start <= t}
        put = {item for start, item, name, _ in self.held if start <= t and not name}
        for i, (name, ob) in enumerate(self.props.items()):
            if owner.get(name) or ob.location.z < -1:
                continue
            x, y, z = ob.location
            near = max(0., 1 - hypot(x - ANCHORS['door'][0], y - 2.85) / 2.4)
            fade = near * max(0., 1 - since / .75) ** 2
            ob.rotation_euler = (radians(15 * fade * sin(since * 31 + i)), radians(13 * fade * sin(since * 27 + 2 * i)), 0. if name in put else self.turned[name])
            if name not in put:
                ob.location.z = self.level[name]
            ob.location.z += .055 * fade * abs(sin(since * 15))

    def _dress(self, t):
        """Masks and horns go on and off in the cut. A shadow is the same body with the light taken out of it."""
        for n, changes in self.worn.items():
            now = changes[max(0, bisect_right([c[0] for c in changes], t) - 1)][1]
            for kind, obs in self.costume[n].items():
                for ob in obs:
                    ob.hide_render = n in self.hidden or kind not in now
            dark = 'shadow' in now
            if dark != (n in self.skins):
                if dark:
                    self.skins[n] = [(slot, slot.material) for ob in self.bodies[n] if ob.type == 'MESH' for slot in ob.material_slots]
                    black = material('Shadow', (.004, .004, .007), .9)
                    for slot, _ in self.skins[n]:
                        slot.material = black
                else:
                    for slot, was in self.skins.pop(n):
                        slot.material = was

    def _room_light(self):
        """The ceiling lights follow the mood, so an alarm turns the whole room red."""
        if self.inside:
            self.lamp.energy, self.lamp.color = 240 * self.rig.look['room'], self.rig.look.get('wash', (1., .95, .88))
            self.uplight.energy, self.uplight.color = 90 * self.rig.look['room'], self.lamp.color

    def _extras(self, extras):
        from productions import recurring_cast as cast
        self.extras = []
        for i, (kind, x, y, yaw) in enumerate(extras):
            arm = cast.build_npc(kind, 'neutral', (x, y, 0), radians(yaw), f'_{i:02d}')
            arm.scale *= 1.8 / 5.75
            self.extras += arm.users_collection[0].objects

    def _line(self, i, start, end, line, levels):
        who = line.get('who') or ''
        others = [n for n, p in self.players.items() if n != who and p.here(start)]
        for name, to in (line.get('move') or {}).items():
            self.players[name].walk(start, end - .05, to, bool(line.get('run')))
            if line.get('run'):
                self.players[name].dashes.append((start, self.players[name].walks[-1][1]))
        if who in self.players:
            p = self.players[who]
            # The body starts a moment before the words, the way people do.
            p.direct(start - .1, line.get('do') or ('talk' if line.get('say') else 'idle'), line.get('face', 'neutral'),
                     line.get('to') or (min(others, key=lambda n: self._gap(who, n, start)) if others else None))
            for beat in line.get('beats') or []:
                was = p.events[-1]
                do, face = beat.get('do') or line.get('do') or 'talk', beat.get('face', was[2])
                p.direct(start + float(beat['at']), do, face, (beat['look'],) if beat.get('look') else was[3] if not isinstance(was[3], tuple) else None, FACE_LEADS * (face != was[2]))
            if line.get('say'):
                done = end - float(line.get('hold', .2))
                p.voice.append((start, done if levels is None else end, levels))
                p.stress += stresses(levels, start, done)
        hits = {n: slapstick.spec(h) for n, h in (line.get('hit') or {}).items()}
        fight = {*hits, *(h.get('by') for h in hits.values())}
        blow, hurt = min(((slapstick.moment(line, start, end, h), n) for n, h in hits.items()), default=(None, None))
        for name in others:
            r = (line.get('react') or {}).get(name)
            r = {'face': r} if isinstance(r, str) else r or {}
            if r or who in self.players:
                last = self.players[name].events[-1]
                pose = next((k for k, v in POSES.items() if v is last[1]), 'idle')
                calm = pose if pose in ('crossed', 'hips', 'hold', 'read', 'cower', 'brace', 'slump') else 'idle'
                delay = .2 + .07 * (len(name) % 3)
                at, face, look = start + delay, r.get('face', last[2]), who if who in self.players and self.players[who].here(start) else last[3]
                if r and hurt and name not in fight:
                    # A witness turns to the speaker as usual, then reacts to the blow and not to the line it is in.
                    self.players[name].direct(at, calm, last[2], look)
                    at, look = max(blow + .05, min(blow + delay, end - .15)), hurt
                self.players[name].direct(at, r.get('do', calm), face, look, FACE_LEADS * (face != last[2]))
        for name, to in (line.get('appear') or {}).items():
            self.players[name].appear(start, to)
        for name in line.get('snatch') or []:
            x, y = self.players[name].place(start)[:2]
            self.players[name].snatch(end - float(line.get('hold', .2)), (ANCHORS['door'][0], 4.3, .1) if self.inside else (x, y + .6, 7.))
        if line.get('snatch') or line.get('door') in ('bang', 'open', 'ajar'):
            # A noise at the door turns every head.
            at = start + .3 if line.get('door') else end - .2
            for name, p in self.players.items():
                if p.here(at) and name != who:
                    last = p.events[-1]
                    p.events.append((max(at, last[0] + .05), last[1], last[2], 'door'))
        for name in line.get('up') or []:
            self.players[name].falls[-1].up = start
        for name, what in (line.get('hit') or {}).items():
            self._hit(name, slapstick.spec(what), start, end, line)
        self.fx.line(start, end, line)
        for name, item in (line.get('take') or {}).items():
            self.held.append((start, item, name, None))
        if line.get('door'):
            self.door.append((start, line['door']))
        for name, size in (line.get('grow') or {}).items():
            self.players[name].sizes.append((start, float(size) * self.players[name].base))
        for name in line.get('vanish') or []:
            shut = line.get('door') == 'slam'
            self.players[name].leave(start + .15 * shut)      # the door hides them, not the cut
            if shut and self.players[name].place(start)[1] > ANCHORS['door'][1]:
                self.players[name].tucks.append(start)
        for item, at in (line.get('put') or {}).items():
            self.held.append((start, item, None, at))

    def _dash(self, q, p, at):
        """A blow lands from arm's length. Anyone further away rushes in first."""
        (x, y, yaw), (gx, gy) = q.place(at)[:3], p.place(at)[:2]
        far, arm = hypot(gx - x, gy - y), .55 + q.girth * q.size(at) + p.girth * p.size(at) + q.fore * q.size(at) * .6
        if far < arm + .35:
            return
        k = (far - arm) / far
        end = x + (gx - x) * k, y + (gy - y) * k
        head = degrees(atan2(gx - x, -(gy - y)))
        span = min(.9, max(.3, (far - arm) / 6)) + (TURN if abs((head - yaw + 180) % 360 - 180) > 25 else 0.)
        path = [(0., x, y, head), (far - arm, *end, head)]
        q.walks.append((at - .06 - span, at - .06, (x, y), end, yaw, head, path))
        q.walks.sort(key=lambda w: w[0])
        q.dashes.append((at - .06 - span, at))

    def _hit(self, name, h, start, end, line):
        p, at, by, from_ = self.players[name], slapstick.moment(line, start, end, h), h.get('by'), h.get('from')
        was = p.events[-1][2]
        if by in self.players:
            q = self.players[by]
            self._dash(q, p, at)
            from_ = q.place(at)[:2]
            keep = q.events[-1]
            q.direct(at - slapstick.WIND, 'wind_up', keep[2] if line.get('who') == by else 'angry', name)
            q.direct(at - .07, 'punch', q.events[-1][2], name)
            q.direct(at + .55, 'idle', h.get('after', 'smug'), name)
        fall = p.struck(at, h.get('how', 'flat'), h.get('to'), from_)
        self.__dict__.setdefault('blow_fighters', []).append((at, {name, *([by] if by in self.players else [])}))
        p.direct(at - .02, 'idle', h.get('face', 'shock'), p.events[-1][3])
        if fall.how not in ('launch',):
            p.direct(max(at + .1, min(fall.land + .55, end - .15)), 'idle', h.get('then', 'crying' if was == 'crying' else 'deadpan'), None)
        mid = lambda t: (*p.head(t)[:2], p.head(t)[2] - .1)
        self.fx.impact(at, mid, .95)
        if fall.how in ('flat', 'trip', 'fly'):
            self.fx.impact(fall.land, lambda t: (*fall.end, fall.floor + .05), 1.15, star=False)
        if by in self.props:
            x, y, z = p.head(at - .01)
            a = tuple(h.get('from') or ((x + .25, y - .2, 6.) if fall.how == 'squash' else (x - 2.6 if fall.end[0] >= x else x + 2.6, y - .6, 2.2)))
            rest = (x + (1.5 if fall.how == 'squash' else .9 if fall.end[0] < x else -.9), y + (.5 if fall.how == 'squash' else -.7), 0.)
            self.flying.setdefault(by, []).append((at, (*a, 2.)[:3], (x, y, z - .1 if fall.how != 'squash' else .35), rest))
        if 'bar' in h:
            self.fx.drain(name, at, h['bar'])

    def _measure_headroom(self):
        """Height from each character's head centre to the top of their hat, horns or hair, so bars and pops clear them."""
        from mathutils import Vector
        for n, p in self.players.items():
            p.pose(-9., {})
        bpy.context.view_layer.update()
        for n, p in self.players.items():
            pts = [(ob.matrix_world @ Vector(c)).z for ob in self.bodies[n] if ob.type == 'MESH' for c in ob.bound_box]
            if pts:
                p.headroom = max(.26, min(1.5, (max(pts) - p.head(-9.)[2]) / max(.1, p.size(-9.))))

    def _weld(self):
        """People are about 150 pieces each and sets hundreds. Join what never moves apart."""
        weld([ob for ob in self.b.coll.objects if not ob.parent and ob not in (self.b.eyes if self.inside else [])])
        weld([ob for root in (*self.props.values(), *([self.b.door] if self.inside else [])) for ob in root.children_recursive])
        for p in self.players.values():
            if isinstance(p.actor, creatures.Body):
                continue      # its joints were joined when it was built
            a = p.actor
            worn = {ob.name for obs in self.costume[p.name].values() for ob in obs}
            feet = {ob.name: side for side, obs in a.shoes.items() for ob in obs}
            loose = {ob.name for ob in getattr(a, 'loose', ())}
            body = [ob for ob in a.arm.users_collection[0].objects if ob.name not in worn and ob.name not in feet and ob.name not in loose and ob.data is not a._face.mesh]
            weld(body)
            for side, obs in a.shoes.items():
                lost = weld(obs)
                a.shoes[side] = [ob for ob in bpy.data.objects if feet.get(ob.name) == side and ob.name not in lost]

    def _scenery(self):
        """Centre and size of everything in the world that never moves, so each shot can skip what its lens cannot see."""
        from mathutils import Vector
        bpy.context.view_layer.update()
        still = lambda ob: ob.type == 'MESH' and ob.animation_data is None
        moving = {ob.name for _, ob, *_ in getattr(self.world, 'movers', [])}
        self.scenery, self.unseen = [], None
        if getattr(self.world, 'live', None) is not None:
            return      # the anime and game sets are a few big pieces, all in view
        for ob in self.world.coll.objects:
            parent = ob.parent
            if not still(ob) or ob.name in moving or parent and parent.name in moving:
                continue
            pts = [ob.matrix_world @ Vector(c) for c in ob.bound_box]
            mid = sum(pts, Vector()) / 8
            self.scenery.append((ob, mid, max((p - mid).length for p in pts)))
        for shot in self.shots:
            self._look(shot)
        never = set.intersection(*(s['unseen'] for s in self.shots))
        bpy.data.batch_remove([self.scenery[i][0] for i in never if not self.scenery[i][0].children])
        kept = [i for i in range(len(self.scenery)) if i not in never or self._alive(self.scenery[i][0])]
        place = {i: n for n, i in enumerate(kept)}
        self.scenery = [self.scenery[i] for i in kept]
        for shot in self.shots:
            shot['unseen'] = {place[i] for i in shot['unseen'] if i in place}

    @staticmethod
    def _alive(ob):
        try:
            return bool(ob.name)
        except ReferenceError:
            return False

    def _look(self, shot):
        """Which scenery this shot cannot see. Indoors only the window shows the street, so nearly all of it goes."""
        from mathutils import Vector
        from math import acos, asin
        if 'unseen' not in shot:
            views = []
            for k in (0., .5, 1.):
                at, aim, *_ = self.lens(shot, shot['start'] + (shot['end'] - shot['start']) * k)
                views.append((Vector(at), (Vector(aim) - Vector(at)).normalized()))
            x0, x1, z0, z1, wall = .55, 2.25, 1.15, 2.35, 2.9
            out = set()
            for i, (ob, mid, r) in enumerate(self.scenery):
                seen = False
                for at, look in views:
                    way = mid - at
                    far = way.length
                    if far <= r:
                        seen = True
                    elif self.inside:
                        if mid.y + r > wall and way.y > 0:
                            u = (wall - at.y) / way.y
                            slack = r * max(0., min(1., u)) + .25
                            x, z = at.x + way.x * u, at.z + way.z * u
                            seen = x0 - slack < x < x1 + slack and z0 - slack < z < z1 + slack
                    if not self.inside or seen:
                        seen = far <= r or far < 30 or acos(max(-1., min(1., way.dot(look) / far))) < radians(24) + asin(min(1., r / far))      # near things may throw a shadow into the picture
                    if seen:
                        break
                if not seen:
                    out.add(i)
            shot['unseen'] = out

    def _cull(self, shot):
        if self.unseen != shot.get('unseen', set()):
            for i in (self.unseen or set()) ^ shot.get('unseen', set()):
                self.scenery[i][0].hide_render = i in shot.get('unseen', set())
            self.unseen = shot.get('unseen', set())

    def mark(self, t):
        """A fingerprint of everything in this frame. The same fingerprint means the same picture, so it need not be filmed again."""
        import hashlib
        import numpy as np
        if not hasattr(self, 'base'):
            self.base = picture_hash(self.story)
        h = hashlib.sha1(f'{self.base} {t:.4f} {self.rig.mood} {self.scene.view_settings.exposure:.4f} {sorted(self.skins)} {self.ink and self.ink.up}'.encode())
        obs = self.scene.objects
        spots, hidden = np.empty(len(obs) * 16, np.float32), np.empty(len(obs), bool)
        obs.foreach_get('matrix_basis', spots), obs.foreach_get('hide_render', hidden)
        h.update((np.round(spots, 4) + 0.).tobytes()), h.update(hidden.tobytes())
        for p in self.players.values():
            if isinstance(p.actor, creatures.Body):
                h.update(repr(p.drawn).encode())
                continue
            bones = p.actor.arm.pose.bones
            turn = np.empty(len(bones) * 16, np.float32)
            bones.foreach_get('matrix_basis', turn)
            h.update((np.round(turn, 4) + 0.).tobytes()), h.update(repr(p.drawn).encode())
        if not hasattr(self, 'lights'):
            self.lights = [o.data for o in obs if o.type == 'LIGHT']
        h.update(repr([(round(d.energy, 2), *(round(c, 3) for c in d.color), round(getattr(d, 'size', 0), 3)) for d in self.lights]).encode())
        return h.hexdigest()

    def _gap(self, a, b, t):
        p, q = self.players[a].place(t), self.players[b].place(t)
        return hypot(p[0] - q[0], p[1] - q[1])

    def _shots(self):
        """One shot per line. Following lines from the same shot and subject share it, unless the camera is asked to change."""
        self.shots, mood = [], self.story['mood']
        for i, (start, end, line) in enumerate(self.rows):
            mood = line.get('mood', mood)
            names = list(self.players)
            on = line.get('on') or (line.get('who') if line.get('who') in self.players else names[0])
            shot = line.get('shot', 'medium')
            # A fight needs both fighters in the picture. Otherwise the person spoken to, then the one reacting.
            hits = line.get('hit') or {}
            fight = [n for v, h in hits.items() for n in (v, slapstick.spec(h).get('by')) if n in self.players]
            pair = fight or [n for n in (line.get('to'), *(line.get('react') or {})) if n in self.players][:1]
            last = self.shots[-1] if self.shots else None
            if last and line.get('camera') in (None, last.get('after')) and (last['shot'], last['on'], last['mood'], last['zoom']) == (shot, on, mood, float(line.get('zoom', 1))) and end - last['start'] < 5:
                last['end'] = end
                last['with'] += [n for n in pair if n not in last['with']]
            else:
                entry = {'start': start, 'end': end, 'shot': shot, 'on': on, 'camera': line.get('camera', 'push'), 'mood': mood, 'zoom': float(line.get('zoom', 1)), 'with': pair}
                if last and last['on'] != on:
                    entry['from'] = last['on']
                self.shots.append(entry)
            self._aftermath(line, start, end, self.rows[i + 1][2] if i + 1 < len(self.rows) else {})

    def _aftermath(self, line, start, end, then):
        """A wide hit cuts to whoever is on the floor once he has landed. "camera": "hold" stays wide, and so does a line that talks on."""
        hits, last = {n: slapstick.spec(h) for n, h in (line.get('hit') or {}).items()}, self.shots[-1]
        if not hits or last['shot'] not in ('two', 'wide') or line.get('camera') == 'hold':
            return
        at, name = max((slapstick.moment(line, start, end, h), n) for n, h in hits.items())
        cut, quiet = at + CUT, end - float(line.get('hold', .2)) if line.get('say') else start
        if hits[name].get('how') in ('spin', 'launch') or end - cut < .4 or cut < quiet - .1:
            return
        # If the next line looks at him too, its shot starts here. Otherwise the picture would jump twice.
        same = then if (then.get('on') or then.get('who')) == name and then.get('shot', 'medium') not in ('two', 'wide') else {}
        last['end'] = cut
        self.shots.append({'start': cut, 'end': end, 'shot': same.get('shot', 'medium'), 'on': name, 'camera': same.get('camera', 'push'), 'mood': last['mood'],
                           'zoom': float(same.get('zoom', 1)), 'with': [], 'after': same.get('camera')})

    def _snaps(self, shot):
        """When a snap starts: as the face in the shot changes, or else with the shot."""
        events = self.players[shot['on']].events if shot['on'] in self.players else []
        return next((max(shot['start'], b[0]) for a, b in zip(events, events[1:]) if a[2] != b[2] and shot['start'] - .11 < b[0] < shot['end'] - SNAP), shot['start'])

    def lens(self, shot, t):
        """Camera position, aim and frame height. Faces sit in the upper half, above the captions."""
        kind, on, high = shot['shot'], shot['on'], SHOTS[shot['shot']]
        mid = (shot['start'] + shot['end']) / 2
        others = [n for n, p in self.players.items() if n != on and p.here(mid)]
        if on in self.players:
            p = self.players[on]
            moving = p.place(shot['start'])[:2] != p.place(shot['end'])[:2]
            x, y = p.place(t if moving else mid)[:2]
            # Judge the angle from where the face points in the middle of the shot, not the chest.
            yaw = shot.get('facing')
            if yaw is None:
                p.pose(mid, {n: q.head(mid) for n, q in self.players.items()})
                yaw = shot['facing'] = p.facing
                # A bowed head sinks under the captions unless the camera sinks with it.
                bpy.context.view_layer.update()
                shot['sink'] = max(0., (p.head_high - .085) * p.tall(mid) - p.middle().z)
            high *= p.close
            body = radians(p.place(mid)[2])
            x, y = x + sin(body) * p.fore * p.size(mid), y - cos(body) * p.fore * p.size(mid)
            focus = [x, y, p.head_high * p.tall(mid) - 1.5 * shot['sink'] * (kind in ('tight', 'close', 'medium', 'over', 'low', 'high'))]
        else:
            if on in self.props:
                x, y, z = self.props[on].matrix_world.translation
                high = SHOTS['insert'] if shot['shot'] == 'medium' else high
            else:
                x, y, z, high = self.anchors[on]
            yaw, focus, kind = 0., [x, y, z + .05 * (on in self.props)], 'insert' if on in self.props else 'place'
        tumble = on in self.players and [f for f in self.players[on].falls if f.at < shot['end'] and (f.up or 1e9) + .6 > shot['start'] and f.how != 'spin']
        path = [f for f in tumble or [] if f.land > shot['start']]
        if tumble and kind == 'two':
            kind = 'wide'
        if tumble and kind not in ('two', 'wide'):
            # Follow the body through the air, then look down at whatever is left of him.
            p, f = self.players[on], tumble[-1]
            still = f.land <= shot['start']
            (x, y, z), yaw = p.head(t), 0.
            if still:
                focus, high, kind = [x, y, z + .05], max(1.5, high * (1.4 if on in self.beasts else 1)), 'down'
            else:
                cx, cy = p.place(t)[:2]
                cz = (p.fallen(t) or {'at': (0, 0, .9)})['at'][2]
                k = .8 * smooth((t - f.land) / .5)      # settle on the face once he has stopped
                cx, cy = cx + (x - cx) * k, cy + (y - cy) * k
                focus, high, kind = [cx, cy, max(.75, cz + .1)], max(3., high * 1.4), 'fall'
        rest = [self.players[n].place(shot['end'] if kind == 'wide' else mid) for n in others]
        if kind == 'wide' and on in self.players:
            x, y = self.players[on].place(shot['end'])[:2]
        yaw = (yaw + 180) % 360 - 180
        side = 1 if yaw >= 0 else -1
        turn, rise = max(-52., min(52., yaw * .72 + 5 * side)), 2.
        near = min(rest, key=lambda q: hypot(q[0] - x, q[1] - y)) if rest else None
        if kind in ('two', 'wide') and rest:
            # Someone waiting down the street would shrink everyone else to dots.
            wanted = [q for n, q in zip(others, rest) if n in shot.get('with', ())]
            group = [q for q in rest if hypot(q[0] - x, q[1] - y) < 3.2 or q in wanted] or [near] if kind == 'wide' else wanted or [near]
            hurt = [(1., f) for f in path] + [(self.players[n].size(mid), f) for n in shot.get('with', ()) if n != on
                                              for f in self.players[n].falls if f.how != 'spin' and shot['start'] < f.land and f.at < shot['end']]
            pan = [0., 0.]
            for size, f in hurt:      # whoever threw the punch, the whole flight and the body lying at the end of it
                over = .95 * size * (1 if f.end[0] >= f.start[0] else -1)
                if kind == 'wide':
                    group = group + [q for q in rest if q not in group and hypot(q[0] - f.start[0], q[1] - f.start[1]) < 2.6] + [f.start, (f.end[0] + over, f.end[1])]
                else:
                    # A two-shot stays tight on the fighters through the blow and impact frames, then pans smoothly with the flight.
                    group = group + [f.start]
                    u = smooth((t - f.at) / max(.15, f.land - f.at))
                    pan[0] += (f.end[0] + over * .4 - f.start[0]) * .65 * u
                    pan[1] += (f.end[1] - f.start[1]) * .65 * u
            xs, ys = [x] + [q[0] for q in group], [y] + [q[1] for q in group]
            big = [p for n, p in self.players.items() if n in self.beasts and p.here(mid) and (n == on or any(hypot(p.place(mid)[0] - q[0], p.place(mid)[1] - q[1]) < .1 for q in group))]
            for p in big:      # a monster is wider than the spot it stands on
                bx = x if p is self.players.get(on) else p.place(shot['end'] if kind == 'wide' else mid)[0]
                pad = max(0., p.girth * p.size(mid) - .3)
                xs += [bx - pad, bx + pad]
            focus = [(min(xs) + max(xs)) / 2 + pan[0], (min(ys) + max(ys)) / 2 + pan[1], 1.3 if kind == 'two' else .8]
            high, turn, rise = max(high, (max(xs) - min(xs) + (1.25 if kind == 'wide' else 1.05)) * 16 / 9), 6. * side, 7. if kind == 'wide' else 4.
            tallest = max([p.tall(mid) for p in big] or [0])
            if tallest > 1.9:      # room for its head above and the captions below
                high, focus[2] = max(high, tallest * 1.5), max(focus[2], tallest * .5)
        elif kind == 'wide':
            focus[2], turn, rise = 1.25, 8. * side, 6.
        elif kind == 'low':
            rise = -17.
        elif kind == 'high':
            rise = 32.
        elif kind == 'insert':
            turn, rise = 12., 18.
        elif kind == 'down':
            turn, rise = 4., 42.
        elif kind == 'fall':
            turn, rise = 5., 7.
        elif kind == 'place':
            turn, rise = -14. if x < 0 else 14., 3.
        high *= shot.get('zoom', 1)
        far = high * LENS / SENSOR
        k = smooth((t - shot['start']) / max(.5, shot['end'] - shot['start']))
        far *= {'push': 1 - .07 * k, 'pull': .93 + .09 * k}.get(shot['camera'], 1.)
        if kind in ('tight', 'close', 'medium', 'low', 'high', 'insert'):
            turn = self._clear(shot, others, focus, far, high, turn, mid)
        a, e = radians(turn), radians(rise)
        at = [focus[0] + far * sin(a) * cos(e), focus[1] - far * cos(a) * cos(e), focus[2] + far * sin(e)]
        if kind == 'over' and near:
            # Past the listener's shoulder. The listener fills the near edge of the frame.
            dx, dy = near[0] - x, near[1] - y
            gap = max(.2, hypot(dx, dy))
            at = [near[0] + dx / gap * .95 + .16 * (1 if dx < 0 else -1), min(near[1], y) - 1.0, 1.72]
            at[1] = min(at[1], y - .9)
        if shot['camera'] == 'snap':
            near = 1 - (1 - 1 / CLOSER) * smooth((t - self._snaps(shot)) / SNAP)
            at, high = [f + (a - f) * near for f, a in zip(focus, at)], high * near
        if self.inside:
            at[0] = max(-3.05, min(3.05, at[0]))
            at[2] = min(at[2], 2.9)
        at[2] = max(.18, at[2])
        drop = {'down': .15, 'fall': .1, 'tight': .13, 'close': .15, 'medium': .2, 'over': .12, 'low': .22, 'high': .22}.get(kind, 0.) * high
        aim = [focus[0], focus[1], focus[2] - drop]
        if shot['camera'] == 'rise':
            u = smooth((t - shot['start']) / max(.6, min(RISE_SPAN, shot['end'] - shot['start'])))
            lift = min(high * .48, max(.75, aim[2] - .15))
            aim[2] -= lift * (1 - u)
            at[2] = max(.18, at[2] - lift * .85 * (1 - u))
        elif shot['camera'] == 'whip':
            u = min(1., max(0., (t - shot['start']) / WHIP))
            w = u * u * u * (u * (u * 6 - 15) + 10)
            prev = shot.get('from')
            if prev in self.players:
                px, py = self.players[prev].place(shot['start'])[:2]
                dx, dy = px - aim[0], py - aim[1]
            elif prev in self.anchors:
                px, py = self.anchors[prev][:2]
                dx, dy = px - aim[0], py - aim[1]
            else:
                dx, dy = 0., 0.
            if hypot(dx, dy) < .5:
                sweep = max(1.4, high * 1.1) * (-side)
                dx, dy = cos(a) * sweep, sin(a) * sweep
            aim[0] += dx * (1 - w)
            aim[1] += dy * (1 - w)
            at[0] += dx * .22 * (1 - w)
            if self.inside:
                at[0] = max(-3.05, min(3.05, at[0]))
        s = .006 * high
        aim[0] += s * sin(t * .9) + s * .5 * sin(t * 2.3 + 1)
        aim[2] += s * sin(t * .7 + 2)
        knock = hold_still(t, [f for p in self.players.values() for f in p.falls])
        aim[0], aim[2] = aim[0] + .045 * high * knock[0], aim[2] + .045 * high * knock[1]
        if shot['camera'] == 'shake':
            q = .03 * high * max(0., 1 - (t - shot['start']) / .7)
            aim[0] += q * sin(t * 71)
            aim[2] += q * sin(t * 57 + 1)
        return at, aim, focus, high, side

    def _clear(self, shot, others, focus, far, high, turn, mid):
        """Walk the camera around anyone standing in the way. Anyone still in the way steps out of this shot."""
        if 'turn' in shot:
            return shot['turn']
        spots = {n: self.players[n].place(mid)[:2] for n in others}

        def blocked(angle):
            dx, dy = sin(radians(angle)), -cos(radians(angle))
            out = []
            for n, (x, y) in spots.items():
                along = (x - focus[0]) * dx + (y - focus[1]) * dy
                across = abs((x - focus[0]) * dy - (y - focus[1]) * dx)
                if .12 < along < far + .3 and across < self.players[n].wide * self.players[n].size(mid) + .42 * high * 9 / 16 * (1 - along / far):
                    out.append(n)
            return out
        # Seeing the face matters most, so the camera only moves a little before people are asked to step out.
        tries = sorted({turn, *(turn + a for a in (-20, -10, 10, 20))}, key=lambda a: (len(blocked(a)), abs(a - turn)))
        shot['turn'], shot['hide'] = tries[0], blocked(tries[0])
        return shot['turn']

    def shot_at(self, t):
        return self.shots[max(0, bisect_right([s['start'] for s in self.shots], t) - 1)]

    def frame(self, t, extra=None):
        from mathutils import Vector
        if self.ink:
            self.ink.show(None, None)
        clock = t
        t, drawing = slapstick.held(t, self.blows, self.stops)
        shot = self.shot_at(t)
        if shot['on'] in self.players and 'facing' not in shot:
            self.lens(shot, t)      # measures the middle of the shot by posing it, so it must happen before this moment is posed
        self._cull(shot)
        for name, (spot, turned) in self.start.items():      # back to the start, so any second can be filmed in any order
            self.props[name].location, self.props[name].rotation_euler = spot, turned
        heads = {n: p.head(t) for n, p in self.players.items()}
        heads.update({k: v[:3] for k, v in self.anchors.items()})
        for p in self.players.values():
            # The body waits for an impact frame and the voice does not, so the lips follow the voice. A drawing stays still.
            p.lag = clock - t if drawing is None else 0.
            p.pose(t, heads)
            p.lag = 0.
        for start, item, name, at in self.held:
            if start <= t:
                ob = self.props[item]
                if name:
                    p = self.players[name]
                    ob.location = p.actor.hand('R')
                    ob.rotation_euler = (radians(-12), 0, radians(p.place(t)[2]))
                    forward = Vector((sin(radians(p.place(t)[2])), -cos(radians(p.place(t)[2])), 0))
                    # A clipboard is wider than the hand, so it sits in front of the knuckles. Closer in, the hand shows through the page.
                    ob.location += forward * (.25 * p.size(t) if item in self.flat else .09) + Vector((0, 0, .06))
                    if not p.here(t):
                        ob.location.z = -9.      # it goes where its owner goes
                else:
                    ob.location, ob.rotation_euler = at, (0, 0, 0)
        for item, throws in self.flying.items():
            for at, a, b, rest in throws:
                if t >= at - slapstick.THROW:
                    ob = self.props[item]
                    ob.location, roll = slapstick.thrown(t, at, a, b, rest)
                    ob.rotation_euler = radians(roll), 0, radians(roll * .3)
        self._door(t)
        self._rattle(t)
        self.world.update(t)
        for move in self.folk:
            move(t)
        if self.held:
            bpy.context.view_layer.update()
        at, aim, focus, high, side = self.lens(shot, t)
        cam, self.high = self.scene.camera, high
        cam.location = at
        cam.rotation_euler = (Vector(aim) - Vector(at)).to_track_quat('-Z', 'Y').to_euler()
        hide = sorted({*(shot.get('hide') or []), *(n for n, p in self.players.items() if not p.here(t))})
        if hide != self.hidden:
            for n in set(hide) | set(self.hidden):
                for ob in self.bodies[n]:
                    ob.hide_render = n in hide
            self.hidden = hide
        self._dress(t)
        self.fx.update(t, cam)
        if self.rig.mood != shot['mood']:
            self.rig.set(shot['mood'])
            self._room_light()
        full, self.rig.gain = self.rig.gain, self.rig.gain * (1. if shot['on'] in self.players else .45)      # a face needs film light. A door bleaches
        self.rig.aim(focus, at, min(high, 3.2), side)
        self.rig.gain = full
        if self.extra:
            self.extra(t)
        if drawing is not None:
            from bpy_extras.object_utils import world_to_camera_view
            self.ink = self.ink or slapstick.Ink(self)
            bpy.context.view_layer.update()
            hurt = next((p for p in self.players.values() if any(abs(f.at - t) < .05 for f in p.falls)), None)
            spot = world_to_camera_view(self.scene, cam, Vector(hurt.head(t))) if hurt else (.5, .5)
            fighters = {n for at, group in getattr(self, 'blow_fighters', ()) if abs(at - t) < .05 for n in group}
            away = [n for n in self.players if fighters and n not in fighters]
            self.ink.show(drawing, (min(.8, max(.2, spot[0])), min(.8, max(.2, spot[1]))), slapstick.in_play(t, self.flying, self.held, self.hidden), away)

    # ------------------------------------------------------------- measuring
    def faces(self, t):
        """Screen boxes for heads that are turned to the lens and large enough to read."""
        from bpy_extras.object_utils import world_to_camera_view
        from mathutils import Vector
        bpy.context.view_layer.update()
        out, cam = {}, self.scene.camera
        for name, p in self.players.items():
            c = p.middle()
            away = Vector(cam.location) - c
            yaw = radians(p.facing)
            worn = self.worn[name][max(0, bisect_right([w[0] for w in self.worn[name]], t) - 1)][1]
            if p.fallen(t):
                continue
            if name in self.hidden or {'mask', 'bag', 'shadow'} & set(worn) or self.inside and c.y > 3.05 or Vector((sin(yaw), -cos(yaw), 0)).dot(away.normalized()) < .6:
                continue
            v = world_to_camera_view(self.scene, cam, c)
            tall = .12 * p.base / max(.1, v.z) * LENS / SENSOR
            if v.z > 0 and .04 < v.x < .96 and .04 < v.y < .96 and tall > .025:
                wide = tall * 16 / 9 * 1.1
                out[name] = (v.x - wide, 1 - v.y - tall, v.x + wide, 1 - v.y + tall)
        return out

    def audit(self, rate=24):
        """Feet, spacing and framing for the whole film, without rendering."""
        from mathutils import Vector
        found, last = {}, {}

        def note(kind, t, text):
            found.setdefault((kind, text.split(' (')[0]), (t, text))
        for i in range(int(self.length * rate)):
            t = i / rate
            heads = {n: p.head(t) for n, p in self.players.items()}
            walking = {n: p.place(t)[3] for n, p in self.players.items()}
            for n, p in self.players.items():
                if not p.here(t) or p.fallen(t) or walking[n] == 0 and i % 6:
                    last.pop((n, '.L'), None), last.pop((n, '.R'), None)
                    continue
                p.pose(t, heads)
            bpy.context.view_layer.update()
            for n, p in self.players.items():
                if not p.here(t) or p.fallen(t) or walking[n] == 0 and i % 6:
                    continue
                for side in () if isinstance(p.actor, creatures.Body) else ('.L', '.R'):
                    low, mid = 9., Vector((0, 0, 0))
                    for ob in p.actor.shoes[side]:
                        pts = [ob.matrix_world @ Vector(c) for c in ob.bound_box]
                        low = min(low, min(q.z for q in pts))
                        mid = sum(pts, Vector()) / 8
                    if low < -.035:
                        note('feet', t, f'{n} sinks into the floor ({low * 100:.0f} cm)')
                    if walking[n] == 0 and low > .05 and not any(e[1].get('bob') for e in p.events):
                        note('feet', t, f'{n} floats ({low * 100:.0f} cm)')
                    was = last.get((n, side))
                    if was and low < .004 and was[1] < .004 and walking[n]:
                        slip = hypot(mid.x - was[0].x, mid.y - was[0].y) * rate
                        # A push-off or a landing rolls the shoe a little. Above this the eye reads skating.
                        if slip > .8 and not any(a <= t <= b for a, b in p.dashes):
                            note('slide', t, f'{n} slides a planted foot ({slip:.1f} m/s)')
                    last[n, side] = mid.copy(), low
                    for hand in 'LR':
                        h = Vector(p.actor.hand(hand))
                        if h.z < .02:
                            note('hands', t, f'{n} puts a hand through the floor')
            names = [n for n, p in self.players.items() if p.here(t) and not p.fallen(t) and not (self.inside and heads[n][1] > 3.05)]
            for a in range(len(names)):
                for c in names[a + 1:]:
                    p, q = heads[names[a]], heads[c]
                    near = sum(self.players[n].girth * (self.players[n].size(t) if n in self.beasts else 1) for n in (names[a], c))
                    if hypot(p[0] - q[0], p[1] - q[1]) < near:
                        note('space', t, f'{names[a]} and {c} stand inside each other')
        return [{'kind': k[0], 'at': round(v[0], 2), 'text': v[1]} for k, v in found.items()]


# ------------------------------------------------------------ outside Blender
def _paths(slug):
    import story
    return story.path(slug), OUT / slug


def source_hash(slug):
    """A proof belongs to one version of the story, its clock and the kit. Comments in the kit do not count."""
    from review_store import digest
    import hashlib
    src = _paths(slug)[0]
    story = json.loads(src.read_text(encoding='utf-8')) if src.is_file() else {}
    return digest([picture_hash(story), *(hashlib.sha256(f.read_bytes()).hexdigest() if f.is_file() else '' for f in (src, src.with_suffix('.clock.json')))])


# This code never touches a picture, so changing it must not cost a new render.
OFF_CAMERA = {'_paths', 'source_hash', 'picture_hash', 'blender', 'quiet', 'retime', 'stale_mix', 'remix', 'draft_film', 'tighten', 'cut_off', 'heard_through',
              'voice', 'misheard', 'listen', 'episodes', 'main'}


def picture_hash(story):
    """The kit and the parts of a story that build the set. Comments and notes do not count, and the lines are measured frame by frame."""
    import ast
    import hashlib
    h = hashlib.sha1()
    here = Path(__file__).parent
    files = [here / (n + '.py') for n in ('stage', 'light_kit', 'slapstick', 'creatures', 'sculpt', 'worlds', 'world_gen', 'eevee_worker', 'productions/recurring_cast', 'productions/wall_cast')]
    if story.get('module'):
        files.append(here / (story['module'].replace('.', '/') + '.py'))
    for f in files:
        if f.is_file():
            tree = ast.parse(f.read_text(encoding='utf-8'))
            if f.stem == 'stage':
                tree.body = [n for n in tree.body if getattr(n, 'name', '') not in OFF_CAMERA]
            for node in ast.walk(tree):
                if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef)) and ast.get_docstring(node, clean=False) is not None:
                    node.body = node.body[1:]
            h.update(ast.dump(tree).encode())
    h.update(json.dumps({k: story.get(k) for k in ('place', 'cast', 'creatures', 'wear', 'props', 'extras', 'module', 'impact_frames')}, sort_keys=True).encode())
    import designs
    import sculpt
    for who, name in designs.needed(story):
        try:
            h.update(designs.fingerprint(designs.load(name), plain=who.startswith('crowd ')).encode() if name else b'-')
        except ValueError:
            h.update(b'?')
    place = story.get('place') or {}
    if place.get('maps', sculpt.DEFAULT_MAPS):
        kind = place.get('kind')
        set_relief = bool(place.get('relief', sculpt.DEFAULT_RELIEF))
        if kind in ROOMS:
            set_kinds = set(GRAIN[kind]) | {'plaster', 'wood', 'metal', 'cloth', 'brick', 'concrete', 'asphalt', 'rock'}
        elif kind in STREETS:
            set_kinds = {'asphalt', 'concrete', 'brick', 'plaster', 'wood', 'rock'}
        elif kind in WORLDS:
            set_kinds = {'arena': ('concrete',), 'academy': ('plaster',), 'blocks': ('brick',), 'village': ('plaster', 'rock'), 'dungeon': ('rock',), 'open': ('rock',)}.get(kind, ())
        else:
            set_kinds = ()
        if set_kinds:
            h.update(json.dumps(sculpt.map_hashes(set_kinds, for_set=True, relief=set_relief), sort_keys=True).encode())
    if story.get('cast') and sculpt.DEFAULT_MAPS:
        h.update(json.dumps(sculpt.map_hashes(('cloth', 'leather', 'metal'), for_set=False, relief=False), sort_keys=True).encode())
    return h.hexdigest()


def blender(args, source):
    import subprocess
    from eevee_render import _blender_popen_kwargs, blender_binary, blender_slot, gpu_mode
    with blender_slot():
        done = subprocess.run([blender_binary(), '-b', *gpu_mode(), '--factory-startup', '--python-exit-code', '1', '-P', str(Path(source).resolve()), '--', *map(str, args)],
                              capture_output=True, text=True, encoding='utf-8', errors='replace', **_blender_popen_kwargs())
    if done.returncode:
        raise RuntimeError((done.stdout[-2500:] + done.stderr[-1500:]).strip())
    return done.stdout


def quiet(data):
    """Turns and laughs where the camera could see someone react, and nobody does."""
    lines = [line.get('say') or line.get('see', '') for line in data['lines'] if (line.get('turn') or line.get('laugh'))
             and line.get('shot') != 'insert' and len(data.get('cast') or {}) > 1 and not line.get('react')]
    return ['Nobody reacts to these turns or laughs. Add `react` to: ' + ' | '.join(lines)] if lines else []


def retime(slug):
    """Words, tones and holds set the timing. When they change after recording, only the changed lines are recorded again.

    The mix and captions follow."""
    import story as words
    from review_store import read_json
    clock = read_json(_paths(slug)[0].with_suffix('.clock.json'), None)
    changed = bool(clock) and clock.get('script') != words.voice_hash(words.load(slug))
    if changed:
        voice(slug, draft=bool(clock.get('draft')))
    remix(slug, changed)


def stale_mix(slug):
    """Is the mix older than the takes, or made with other sound effects? A hit, a step or an impact frame moves sounds without touching the voices."""
    import story as words
    import story_sound
    from review_store import read_json
    from stories import audio_dir
    source, home = _paths(slug)[0].with_suffix('.clock.json'), ROOT / audio_dir(slug)
    clock, captions, data = read_json(source, None), home / 'captions.json', words.load(slug)
    if not clock or clock.get('script') != words.voice_hash(data):
        return False      # new words need new takes first
    return bool(not captions.is_file() or captions.stat().st_mtime < source.stat().st_mtime
                or read_json(home / 'sounds.json', None) != story_sound.mark(data, clock))


def remix(slug, force=False):
    """Mix the recordings again when the mix no longer fits the story. It never records a voice."""
    if force or stale_mix(slug):
        import subprocess
        done = subprocess.run([sys.executable, str(ROOT / 'src' / 'audio.py'), slug, '--recordings-only'], capture_output=True, text=True, encoding='utf-8', errors='replace')
        if done.returncode:
            raise RuntimeError(done.stderr[-800:] or done.stdout[-800:])
        print('The recordings or the sound effects changed, so the film was mixed again.')


def proof(slug, width=360):
    """One still per shot. Measures every readable face, every planted foot and the space between people."""
    from PIL import Image, ImageDraw
    import light_kit
    import story as words
    from review_store import write_json
    src, home = _paths(slug)
    bad = validate(words.load(slug)) + quiet(words.load(slug))
    if bad:
        return {'ok': False, 'problems': bad}
    retime(slug)
    home.mkdir(parents=True, exist_ok=True)
    for old in home.glob('shot_*.png'):
        old.unlink()
    blender([src, home, width], __file__)
    made = json.loads((home / 'shots.json').read_text(encoding='utf-8'))
    found = [f"{x['at']:.1f} s: {x['text']}" for x in made['audit']]
    high, cols = round(width * 16 / 9), 6
    shots = made['shots']
    sheet = Image.new('RGB', (cols * 240, ((len(shots) + cols - 1) // cols) * 452), '#10141a')
    draw = ImageDraw.Draw(sheet)
    for i, s in enumerate(shots):
        with Image.open(home / f'shot_{i:03d}.png') as im:
            im = im.convert('RGB')
        flaws = []
        for name, box in s['faces'].items():
            s.setdefault('light', {})[name] = reading = light_kit.measure(im, box)
            if name == s['on'] or len(s['faces']) == 1:
                whole = (creatures.full((words.load(slug).get('creatures') or {}).get(name)) or {}).get('body') in ('blob', 'serpent')      # all face, so what surrounds it is more of itself
                flaws += [f'{name} {p}' for p in light_kit.problems(reading) if not (whole and 'melts' in p)]
            if name == s['on'] and box[1] < CAPTION < box[3]:
                flaws.append(f'captions cover the face of {name}')
        found += [f"{s['t']:.1f} s {s['shot']}: {f}" for f in flaws]
        x, y = i % cols * 240, i // cols * 452
        sheet.paste(im.resize((240, 426), Image.Resampling.LANCZOS), (x, y))
        draw.text((x + 6, y + 431), f"{s['t']:.1f}s {s['shot']} {s['on']}", fill='#ff8f6b' if flaws else '#dfe7ee')
    sheet.save(home / 'proof.jpg', quality=92)
    report = {'ok': not found, 'problems': found, 'source': source_hash(slug), 'sheet': (home / 'proof.jpg').relative_to(ROOT).as_posix(),
              'shots': len(shots), 'seconds': made['seconds'], 'size': [width, high], 'lighting': [s.get('light', {}) for s in shots]}
    write_json(home / 'proof.json', report)
    return report


def draft_film(slug, width=360, fps=12):
    """The whole film, small and rough, with final sound. For judging rhythm. It is never a review cut."""
    import subprocess
    import imageio_ffmpeg
    from editor import load_captions
    from eevee_render import film_frames
    from stories import audio_dir, get_episode
    retime(slug)
    ep, home = get_episode(slug), OUT / slug
    home.mkdir(parents=True, exist_ok=True)
    out, high, frames = home / 'draft.mp4', round(width * 16 / 9 / 2) * 2, home / 'draft-frames'
    count = int(ep.duration * fps)
    film_frames(ep.scene_module, (width, high), range(count), frames, fps, captions_data=load_captions(slug), samples=4)
    subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(), '-y', '-v', 'error', '-framerate', str(fps), '-i', str(frames / 'frame_%06d.png'),
                    '-i', str(ROOT / audio_dir(slug) / 'mix.wav'), '-frames:v', str(count), '-c:v', 'libx264', '-crf', '20', '-pix_fmt', 'yuv420p', '-c:a', 'aac',
                    '-shortest', '-movflags', '+faststart', str(out)], check=True)
    return out


def tighten(wave, rate, breath=.2):
    """Shorten every pause inside a take to `breath` seconds. Recorded voices rest too long between sentences for comedy."""
    import numpy as np
    step = rate // 100
    power = np.sqrt((wave[:len(wave) // step * step].reshape(-1, step) ** 2).mean(axis=1))
    quiet = power < max(.004, np.quantile(power, .9) * .06)
    out, i, fade = [], 0, rate // 200
    while i < len(quiet):
        j = i
        while j < len(quiet) and quiet[j] == quiet[i]:
            j += 1
        part = wave[i * step:j * step].copy()
        if quiet[i] and (j - i) * .01 > breath:
            keep = int(breath * rate / 2)
            head, tail = part[:keep].copy(), part[-keep:].copy()
            head[-fade:] *= np.linspace(1, 0, fade)
            tail[:fade] *= np.linspace(0, 1, fade)
            part = np.concatenate([head, tail])
        out.append(part)
        i = j
    return np.concatenate(out + [wave[len(quiet) * step:]]).astype('float32')


def cut_off(wave, rate, whole, said, times):
    """Stop a full sentence inside a word. Asking a voice to say half a word makes it read a strange whole one."""
    import numpy as np
    said = said.rstrip('- .')
    end = len(said) / len(whole) * len(wave) / rate
    if times and Path(times).is_file():
        got = json.loads(Path(times).read_text(encoding='utf-8'))
        end = got['ends'][got['text'].index(whole) + len(said) - 1]
    wave, fade = wave[:int(end * rate)].copy(), rate // 120
    wave[-fade:] *= np.linspace(1, 0, fade)
    return wave


def heard_through(wave, rate, what):
    """A voice behind a door, on a radio, or from something far too large."""
    import numpy as np
    if what == 'deep':      # slower and lower, like a bigger throat
        slow = .84
        wave = np.interp(np.arange(0, len(wave) - 1, slow), np.arange(len(wave)), wave)
    power = np.abs(wave).max()
    spectrum, hz = np.fft.rfft(wave), np.fft.rfftfreq(len(wave), 1 / rate)
    low, high = {'door': (110, 1700), 'radio': (420, 3000), 'deep': (45, 2100)}[what]
    spectrum *= 1 / np.sqrt(1 + (hz / high) ** 6) / np.sqrt(1 + (low / np.maximum(hz, 1)) ** 4)
    wave = np.fft.irfft(spectrum, len(wave))
    if what != 'radio':     # the room on the other side. A bigger room for a bigger thing
        for delay, much in ((.031, .3), (.057, .2), (.094, .12)) if what == 'deep' else ((.019, .18),):
            n = int(delay * rate)
            wave[n:] += wave[:-n] * much
    return (wave / max(1e-6, np.abs(wave).max()) * power * .95).astype('float32')


def voice(slug, *, draft=False):
    """Record every spoken line, then time the film to the real performances."""
    import numpy as np
    import soundfile as sf
    import story as words
    from review_store import write_json
    from productions import cast_voices
    data = words.load(slug)
    takes, times, levels, recordings, t = ROOT / 'work' / 'shared-narration' / slug, [0.], [], {}, 0.
    takes.mkdir(parents=True, exist_ok=True)
    from concurrent.futures import ThreadPoolExecutor

    def record(job):
        i, line = job
        who = line.get('voice') or (creatures.voice_of(data, line.get('who')) or [line.get('who')])[0] or next(iter(data['cast']))
        whole = str(line.get('speak') or line['say']).strip()
        out = takes / f'{"draft" if draft else "cue"}_{i:02d}_{who.lower()}.wav'
        return i, (out, whole, cast_voices.synthesize_line(
            who, whole, out_wav=out, expression_hint=line.get('tone') or line.get('face', ''), use_elevenlabs=not draft, timed='speak' in line))
    spoken = [(i, line) for i, line in enumerate(data['lines']) if str(line.get('say') or '').strip()]
    with ThreadPoolExecutor(1 if draft else 4) as pool:
        done = dict(pool.map(record, spoken))
    for i, line in enumerate(data['lines']):
        say = str(line.get('say') or '').strip()
        hold = max(.2 if say else .1, float(line.get('hold', .2 if say else 1.2)))      # the mixer needs room for the tail of a word
        level = []
        if say:
            out, whole, took = done[i]
            wave, rate = sf.read(out, dtype='float32')
            wave = wave.mean(axis=1) if wave.ndim > 1 else wave
            if line.get('speak'):
                wave = cut_off(wave, rate, whole, say, took.get('times'))
            loud = np.flatnonzero(np.abs(wave) > .012)
            if not len(loud):
                raise ValueError(f'Line {i} recorded silence')
            # Dead air inside a take makes a conversation sag, so each take is cut to its own speech.
            wave = wave[max(0, loud[0] - rate // 50):loud[-1] + rate // 12]
            wave = tighten(wave, rate, float(line.get('breath', .2)))
            made = creatures.voice_of(data, line.get('who'))
            if made:
                wave = creatures.shifted(wave, made[1])
            if line.get('through'):
                wave = heard_through(wave, rate, line['through'])
            sf.write(out, wave, rate, subtype='PCM_24')
            step = rate // RATE
            blocks = wave[:len(wave) // step * step].reshape(-1, step)
            power = np.sqrt((blocks ** 2).mean(axis=1))
            level = np.minimum(1, np.convolve(power, [.25, .5, .25], 'same') / max(.001, np.quantile(power, .9))).round(3).tolist()
            recordings[str(i)] = out.relative_to(ROOT).as_posix()
            t += len(wave) / rate
        t += hold
        levels.append(level)
        times.append(round(t, 3))
    clock = {'script': words.voice_hash(data), 'draft': draft, 'times': times, 'recordings': recordings, 'levels': levels}
    write_json(words.path(slug).with_suffix('.clock.json'), clock)
    return clock


def misheard(say, heard):
    """Why a take does not match its line, or nothing. Lenient, because a listener spells names and numbers its own way."""
    from difflib import SequenceMatcher
    import re
    import unicodedata
    plain = lambda s: re.findall(r"[a-z0-9']+", unicodedata.normalize('NFKD', s.lower()).encode('ascii', 'ignore').decode())
    a, b = plain(say), plain(heard)
    twice = lambda words: sum(words[i:i + n] == words[i + n:i + 2 * n] for n in (1, 2, 3) for i in range(len(words) - 2 * n + 1))
    if twice(b) > twice(a):      # short lines like "Yep." sometimes come back doubled
        return 'repeated words'
    if len(b) > len(a) + 3:
        return 'extra words'
    if len(a) > 2 and not re.search(r'\d', heard) and SequenceMatcher(None, ' '.join(a), ' '.join(b), False).ratio() < .5:
        return 'wrong words'
    return ''


def listen(slug):
    """Write down what every take really says, offline. Catches a skipped word or an acting note read aloud. It cannot judge the acting."""
    import story as words
    try:
        from faster_whisper import WhisperModel
    except ImportError:
        print('Skipped the word check. Add it with: studio.cmd install')
        return []
    import logging
    import os
    os.environ.setdefault('HF_HUB_DISABLE_SYMLINKS_WARNING', '1')
    logging.getLogger('huggingface_hub').setLevel(logging.ERROR)
    data = words.load(slug)
    clock = json.loads(words.path(slug).with_suffix('.clock.json').read_text(encoding='utf-8'))
    try:
        ear = WhisperModel('base', device='cpu', compute_type='int8', cpu_threads=4, download_root=str(ROOT / '.tools' / 'cache' / 'whisper'))
    except Exception as error:
        print(f'Skipped the word check: {error}')
        return []
    found = []
    for i, take in clock['recordings'].items():
        say = data['lines'][int(i)]['say']
        english = say.isascii()
        heard = ' '.join(s.text.strip() for s in ear.transcribe(str(ROOT / take), language='en' if english else None, beam_size=3, condition_on_previous_text=False)[0])
        why = misheard(say, heard)
        if why:
            found.append(f'{why} in "{say}". It sounds like "{heard[:120]}"')
    return found


def episodes():
    """Every recorded story becomes a registered episode, so no catalog entry is written by hand."""
    import story as words
    from stories import Episode
    out = {}
    for src in sorted(words.KIT.glob('*.json')) if words.KIT.is_dir() else ():
        if src.name.endswith('.clock.json'):
            continue
        clock_path = src.with_suffix('.clock.json')
        try:
            data = json.loads(src.read_text(encoding='utf-8'))
            clock = json.loads(clock_path.read_text(encoding='utf-8')) if clock_path.is_file() else None
            if clock and clock.get('script') != words.voice_hash(data):
                clock = None
            script, recordings, shots = [], {}, []
            for i, (start, _, line) in enumerate(words.timed(data, clock)):
                if str(line.get('say') or '').strip():
                    if clock:
                        recordings[len(script)] = clock['recordings'][str(i)]
                    script.append((round(start, 3) if script else 0, line['say'].strip()))
                shots.append(start)
            if not script:
                continue
            length = words.timed(data, clock)[-1][1]
            out[data['id']] = Episode(
                id=data['id'], title=data['title'], part=data.get('part'), duration=run_time(length), script=script,
                scene_module=src.relative_to(ROOT).as_posix(), sound_key=data['id'], opening_policy='free', style='roblox', renderer='eevee',
                voice='classic' if recordings else 'auto', recordings=recordings, music_in_tiktok=bool(data.get('music_in_tiktok')), storyboard_times=tuple(round(s + .3, 2) for s in shots[:20]))
        except (KeyError, TypeError, ValueError, AttributeError) as error:
            print(f'Skipped {src.name}: {error}', file=sys.stderr)
    return out


def _inside(source, home, width):
    """Blender side of `proof`."""
    from time import perf_counter
    began = perf_counter()
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene, home, width = bpy.context.scene, Path(home), int(width)
    scene.render.engine = 'BLENDER_EEVEE'
    scene.render.resolution_x, scene.render.resolution_y = width, round(width * 16 / 9)
    scene.eevee.taa_render_samples, scene.render.use_persistent_data = 12, True
    film = Film(scene, source)
    built = perf_counter()
    audit = film.audit()
    checked = perf_counter()
    shots = []
    for i, s in enumerate(film.shots):
        t = min(s['end'] - .05, s['start'] + max(.5, (s['end'] - s['start']) * .6))
        t = slapstick.clear_of(t, s['start'], s['end'] - .05, film.blows)
        film.frame(t)
        shots.append({'t': round(t, 2), 'shot': s['shot'], 'on': s['on'], 'faces': film.faces(t)})
        scene.render.filepath = str(home / f'shot_{i:03d}.png')
        bpy.ops.render.render(write_still=True)
    seconds = {'build': round(built - began, 1), 'audit': round(checked - built, 1), 'render': round(perf_counter() - checked, 1)}
    (home / 'shots.json').write_text(json.dumps({'shots': shots, 'audit': audit, 'seconds': seconds}), encoding='utf-8')


def main(argv=None):
    import argparse
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest='cmd', required=True)
    q = sub.add_parser('voice')
    q.add_argument('slug'), q.add_argument('--draft', action='store_true', help='Free local voices, for timing only')
    q = sub.add_parser('proof')
    q.add_argument('slug'), q.add_argument('--width', type=int, default=360)
    sub.add_parser('draft').add_argument('slug')
    sub.add_parser('options')
    a = p.parse_args(argv)
    try:
        if a.cmd == 'voice':
            clock = voice(a.slug, draft=a.draft)
            print(f"{clock['times'][-1]:.1f} s from {len(clock['recordings'])} takes" + (' (draft voices)' if a.draft else ''))
            for line in [] if a.draft else listen(a.slug):
                print('CHECK  ' + line)
        elif a.cmd == 'draft':
            sys.path.insert(0, str(Path(__file__).resolve().parent))
            print(draft_film(a.slug))
        elif a.cmd == 'proof':
            report = proof(a.slug)
            for line in report['problems']:
                print('FIX  ' + line)
            if 'sheet' in report:
                print(f"{report['shots']} shots, {report['seconds']}, {report['sheet']}")
            print('PASS' if report['ok'] else 'NOT YET')
            return 0 if report['ok'] else 1
        else:
            import light_kit
            for name, values in (('do', POSES), ('face', FACES), ('shot', SHOTS), ('camera', MOVES), ('place.kind inside', ROOMS),
                                 ('place.kind outside', STREETS), ('place.kind anime and game', WORLDS), ('hit how', slapstick.HOW), ('pop and aura color', slapstick.COLORS), ('mood', light_kit.MOODS), ('place.time', light_kit.OUTDOOR), ('prop kind', PROPS), ('wear', WEAR), ('door', DOORS), ('through', THROUGH), ('look at or frame', ANCHORS), ('sound', __import__('story_sound').SOUNDS)):
                print(f'{name}: {", ".join(values)}')
            import worlds
            for kind, spots in worlds.ANCHORS.items():
                print(f'look at or frame in {kind}: {", ".join(spots)}')
            print(f'place.look: {", ".join(worlds.LOOKS)}')
            print(f'place.landmarks kind: {", ".join(worlds.LANDMARKS)}   ' + worlds.__doc__.split('"landmarks":')[1].split('\n\n')[0].strip())
            print(slapstick.__doc__.split('\n\n', 1)[1].rstrip())
            print('A story can hold monsters and villains:\n' + creatures.__doc__.split('\n\n', 1)[1].rstrip())
    except (ValueError, RuntimeError, OSError) as error:
        print(error)
        return 1
    return 0


if __name__ == '__main__':
    if bpy and '--' in sys.argv:
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        _inside(*sys.argv[sys.argv.index('--') + 1:])
    else:
        raise SystemExit(main())

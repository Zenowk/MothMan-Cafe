"""Anime and game worlds for story films. Each one is our own take on a kind of place, never a copy of one show or game.

    arena     anime tournament ring, packed stands that jump, banners, mountains
    academy   anime school at cherry blossom time, clock tower, gate, falling petals
    blocks    platform game: checker ground, floating bricks, prize blocks, spinning coins, candy pipes
    village   the first town of a fantasy game: cottages, quest board, windmill, castle on the hill
    dungeon   boss room: torches, pillars, throne, treasure, glowing runes
    obby      obstacle course over lava: bright pads, a sweeping bar, a finish arch
    open      bare ground, hills and a horizon, to build any other place on

A place can also carry "look" (candy, frost, lava and so on), which repaints everything, and "landmarks":
    [{"kind": "castle", "x": -14, "y": 40, "size": 22, "color": [.8, .2, .3]}]     size is the height in metres, "z" lifts it into the air
Three landmarks and a look are enough to make a place read as the one the creator named.

People play between x -3 and 3 and y -3 and 3, like everywhere else. The set fills the half circle behind them, because the
camera turns up to 52 degrees and every angle needs something worth seeing. Uses the sky, clouds and sun from world_gen.
"""
from math import atan2, cos, degrees, hypot, pi, sin, tau
from pathlib import Path
import random
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import slapstick
from world_gen import TIMES, Mesh, Shade, World

WORLDS = ('arena', 'academy', 'blocks', 'village', 'dungeon', 'obby', 'open')
HOUR = {'arena': 'day', 'academy': 'golden', 'blocks': 'day', 'village': 'day', 'dungeon': 'night', 'obby': 'day', 'open': 'day'}
# What a line can frame or look at by name: x, y, z and how tall the view is.
ANCHORS = {
    'arena': {'crowd': (0., 15.5, 3.4, 7.), 'board': (0., 13.2, 6.1, 5.)},
    'academy': {'clock': (0., 26., 8.6, 6.), 'gate': (0., 8., 2., 6.)},
    'blocks': {'block': (1.35, 2.6, 2.75, 2.2), 'flag': (-3.6, 6., 3., 6.)},
    'village': {'board': (-2.5, 3.6, 1.35, 2.6), 'mill': (8.5, 20., 6., 11.)},
    'dungeon': {'throne': (0., 7.4, 1.9, 4.4), 'chest': (2.5, 4.2, .5, 1.8)},
    'obby': {'finish': (0., 19., 4.2, 7.), 'bar': (0., 8.6, .9, 4.5)},
    'open': {'horizon': (0., 60., 5., 16.)},
}


# A look repaints a whole world. tone and how much of it, colour strength, sky from the horizon up, sunlight.
LOOKS = {
    'candy': ((1., .46, .70), .60, 1.15, ((1., .80, .88), (.98, .62, .80), (.62, .50, .95), (.40, .38, .86)), (1., .88, .84)),
    'frost': ((.62, .84, 1.), .54, 0.8, ((.86, .95, 1.), (.62, .83, 1.), (.28, .55, .92), (.10, .30, .72)), (.88, .95, 1.)),
    'lava': ((.34, .10, .06), .40, 0.9, ((1., .34, .06), (.66, .13, .04), (.24, .05, .05), (.07, .02, .03)), (1., .62, .38)),
    'toxic': ((.30, .78, .10), .50, 1.1, ((.62, .92, .22), (.34, .66, .24), (.18, .26, .36), (.10, .07, .24)), (.90, 1., .66)),
    'neon': ((.16, .08, .44), .48, 1.3, ((1., .16, .62), (.44, .10, .66), (.12, .06, .40), (.03, .02, .16)), (.80, .66, 1.)),
    'desert': ((.96, .66, .32), .48, 0.8, ((1., .86, .62), (.72, .82, .88), (.26, .60, .90), (.08, .34, .74)), (1., .90, .68)),
    'jungle': ((.16, .50, .12), .48, 1.1, ((.80, .94, .74), (.46, .80, .78), (.18, .54, .74), (.06, .28, .52)), (1., .96, .74)),
    'spooky': ((.26, .18, .42), .42, 0.8, ((.98, .52, .14), (.50, .24, .40), (.18, .11, .36), (.06, .04, .18)), (.84, .74, 1.)),
    'space': ((.40, .34, .62), .50, 0.8, ((.20, .12, .42), (.08, .06, .24), (.03, .02, .11), (.008, .006, .04)), (.90, .90, 1.)),
    'ocean': ((.10, .52, .74), .45, 1.1, ((.66, .96, .96), (.26, .82, .92), (.06, .50, .84), (.02, .24, .60)), (1., .97, .86)),
    'retro': ((.98, .60, .30), .18, 1.45, ((1., .78, .36), (.98, .46, .36), (.50, .22, .52), (.16, .10, .38)), (1., .84, .66)),
}
LANDMARKS = ('castle', 'tower', 'volcano', 'pyramid', 'portal', 'statue', 'crystal', 'mushroom', 'tree', 'ship', 'skyscraper', 'island', 'loop', 'skull',
             'gate', 'sword', 'dome', 'planet', 'pipe', 'rocks')


def check(place):
    """Name every look and landmark the kit cannot build."""
    bad = []
    if place.get('look') and place['look'] not in LOOKS:
        bad.append(f'place.look is {", ".join(LOOKS)}')
    if place.get('landmarks') and place.get('kind') == 'dungeon':
        bad.append('place.landmarks need open sky, so not in a dungeon')
    marks = place.get('landmarks') or []
    if not isinstance(marks, list) or len(marks) > 12:
        return bad + ['place.landmarks is a list of up to 12']
    for m in marks:
        if not isinstance(m, dict) or m.get('kind') not in LANDMARKS:
            bad.append(f'landmark kind is {", ".join(LANDMARKS)}')
        elif not all(isinstance(m.get(k), (int, float)) for k in ('x', 'y')) or m['y'] < 6 or not 1 <= m.get('size', 8) <= 80:
            bad.append(f'landmark {m["kind"]}: x and y in metres with y 6 or more (behind the actors), size 1 to 80 metres tall')
    return bad


def landmark_anchors(place):
    """A landmark can be framed by its kind, or by its own name."""
    out = {}
    for m in place.get('landmarks') or []:
        if isinstance(m, dict) and m.get('kind') in LANDMARKS:
            size = float(m.get('size', 8))
            out[m.get('name') or m['kind']] = (float(m.get('x', 0)), float(m.get('y', 20)), size * .5 + float(m.get('z', 0)), size * 1.25)
    return out


def _tinted(rgb, look):
    """Keep each colour's own brightness and pull its hue toward the look."""
    tone, much, strong = LOOKS[look][:3]
    grey = .30 * rgb[0] + .59 * rgb[1] + .11 * rgb[2]
    out = [grey + (c - grey) * strong for c in rgb]
    return tuple(min(1., max(0., c * (1 - much) + much * t * (.25 + 1.25 * grey))) for c, t in zip(out, tone))


def hour(place):
    """A dungeon has no sky, so it is always night there."""
    kind = place.get('kind')
    return 'night' if kind == 'dungeon' else place.get('time') or HOUR.get(kind, 'night')


def _grow(c, k):
    return tuple(min(1., v * k) for v in c)


OBBY_TONES = ((.92, .12, .12), (1., .50, .05), (.98, .82, .10), (.20, .76, .22), (.10, .50, .96), (.56, .22, .88))


def obby_slabs():
    """Every pad of the obstacle course: x, y, half width, half depth, top, colour. The first is the stage, the second has the sweeping bar."""
    tones = OBBY_TONES
    out = [(0, -2.5, 5., 7.6, 0., (.86, .88, .92)), (0, 8.6, 2.6, 2.1, .2, tones[3])]
    out += [(x, y, .75, .6, top, tones[i]) for i, (x, y, top) in enumerate(((-.9, 12.2, .6), (.9, 13.8, 1.1), (-.6, 15.5, 1.7)))]
    out.append((0, 19, 3., 2., 2.2, (.98, .96, .90)))
    # Floating side courses, so a turned camera still sees a game.
    for s in (-1, 1):
        for k in range(8):
            a, q = .5 + k * .16, 10 + 2.2 * k * .7
            out.append((s * q * sin(a), q * cos(a) - 1, .9, .9, -1. + .75 * k, tones[(k + (s > 0) * 3) % 6]))
        for k in range(6):
            out.append((s * (8.4 + .9 * (k % 2)), -6 + k * 2.6, .8, .8, -1.2 + .55 * (k % 3), tones[(k * 2 + (s > 0)) % 6]))
    return out


def obby_stands():
    """Where people can watch the course from: x, y, height. Not under the bar, in the lava spray or beneath another pad."""
    slabs = obby_slabs()
    out = [(x, y, 0.) for x, y in ((-4.2, 3.9), (-2.9, 4.2), (2.9, 4.2), (4.2, 3.9))] + [(x, 19.9, 2.2) for x in (-1.7, -.6, .6, 1.7)]
    for i, (x, y, w, d, top, _) in enumerate(slabs[6:], 6):
        under = any(j != i and q[4] > top and abs(q[0] - x) < q[2] + .45 and abs(q[1] - y) < q[3] + .45 for j, q in enumerate(slabs))
        if y > 1 and top > -.6 and not under:
            out.append((x, y, top))
    return out


# ------------------------------------------------------------------ crowds
# Where background people stand. Plain numbers, no Blender, so tests can check every kind of place.
# "crowd": ["design-name", ...] inside `place` lets the kit choose. {"designs": [...], "at": [[x, y, yaw], ...]} puts them where the story says.
SEATED = 90      # people in the stands
STANDING = 14    # people on open ground
GAP = .6         # clear floor between a crowd member and anyone who acts
ROOM = (-3., 3., -12., 2.5)      # inside the walls: x from and to, y from and to


def _number(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def floor_used(story):
    """Every stretch of floor the story uses: (x0, y0, x1, y1, half width, whether someone acts there)."""
    import creatures
    lines = story.get('lines') or []
    here, wide, out = {}, {}, []

    def grown(name):
        return max([1.] + [float(line['grow'][name]) for line in lines if name in (line.get('grow') or {})])

    def leg(name, to, more=0.):
        x, y, yaw = here[name]
        out.append((x, y, *to[:2], wide[name] + .17 * hypot(to[0] - x, to[1] - y) + more, True))      # a walk bends up to this far from the straight line
        here[name] = (*to, yaw)[:3]
    for name, mark in (story.get('cast') or {}).items():
        here[name], wide[name] = (*mark, 0)[:3], .31 * grown(name)
    for name, c in (story.get('creatures') or {}).items():
        c = creatures.full(c)
        kind = creatures.BODIES.get(c.get('body'), creatures.BODIES['person'])
        girth = kind['girth']
        if c.get('design') and c.get('body') == 'person':
            import designs
            girth = max(girth, float(designs.load(c['design']).get('girth', girth)))
        here[name], wide[name] = (*c['at'], 0)[:3], max(girth, kind['fore']) * float(c.get('size', 1.8)) / 1.8 * grown(name)
    for name in here:
        leg(name, here[name])
    for line in lines:
        for name, to in (line.get('move') or {}).items():
            leg(name, to)
        for name, to in (line.get('appear') or {}).items():
            here[name] = (*to, 0)[:3]
            leg(name, here[name])
        for name, what in (line.get('hit') or {}).items():
            h = slapstick.spec(what)
            by, source, (x, y, yaw) = h.get('by'), h.get('from'), here[name]
            if by in here:
                source = here[by][:2]
                far, arm = hypot(x - source[0], y - source[1]), .55 + wide[by] + wide[name]
                if far > arm:      # the one who swings rushes in first
                    k = (far - arm) / far
                    leg(by, (source[0] + (x - source[0]) * k, source[1] + (y - source[1]) * k))
            fall = slapstick.Fall(0., h.get('how', 'flat'), (x, y), yaw, h.get('to'), source)
            leg(name, fall.end, 3 * wide[name] if fall.how in ('flat', 'trip', 'fly') else 0.)      # lying down takes a body length
        out += [(*at[:2], *at[:2], .4, False) for at in (line.get('put') or {}).values()]
    out += [(*p['at'][:2], *p['at'][:2], .4, False) for p in story.get('props') or [] if p.get('at')]
    return out + [(x, y, x, y, .35, False) for _, x, y, _ in story.get('extras') or []]


def touches(x, y, used, wide=.31):
    """Would someone here stand on a mark, a path, a prop or a fallen body?"""
    for x0, y0, x1, y1, r, _ in used:
        dx, dy = x1 - x0, y1 - y0
        k = min(1., max(0., ((x - x0) * dx + (y - y0) * dy) / (dx * dx + dy * dy or 1.)))
        if hypot(x - x0 - k * dx, y - y0 - k * dy) < r + wide + GAP:
            return True
    return False


def hides(x, y, used, wide=.31):
    """Would someone here stand between an actor and the lens? The camera stays on the -Y side and turns up to 52 degrees."""
    for x0, y0, x1, y1, _, acts in used:
        for k in (0., .25, .5, .75, 1.) if acts else ():
            near = y0 + (y1 - y0) * k - y
            if 0 < near < 7 and abs(x - x0 - (x1 - x0) * k) < 1.3 * near + .7 + wide:
                return True
    return False


def facing(x, y):
    """The yaw that looks at the middle of the stage."""
    return degrees(atan2(-x, y))


def crowd_places(kind, used, seed=1, seats=None, ground=None, seen=None, wide=.31, lane=None):
    """[(x, y, z, yaw)] for a crowd nobody placed by hand.

    seats   the places in the stands of an arena      ground(x, y)   height of the first thing under the sky, or None over nothing
    lane    x of a pavement where passers-by walk     seen(x, y, z)  False when a wall stands between the stage and there
    """
    pick = random.Random(seed)

    def free(x, y):
        return not touches(x, y, used, wide) and not hides(x, y, used, wide)
    if kind == 'obby':
        return [(x, y, z, facing(x, y)) for x, y, z in obby_stands() if free(x, y)]
    if seats is not None:
        seats = [q for q in seats if free(*q[:2])]
        if len(seats) > SEATED:      # one from each equal share, so every row of every stand gets its people
            share = len(seats) / SEATED
            seats = [pick.choice(seats[int(i * share):int((i + 1) * share)]) for i in range(SEATED)]
        return [(x, y, z, facing(x, y)) for x, y, z in seats]
    if ground is None:
        return []
    out, probe = [], max(.5, wide)
    deep = max([13.] + [max(y0, y1) + 7 for _, y0, _, y1, _, acts in used if acts])
    for _ in range(500):
        x, y = pick.uniform(-7, 7), pick.uniform(4.5, deep)
        if not free(x, y) or any(hypot(x - q[0], y - q[1]) < max(1.5, 2.6 * wide) for q in out):
            continue
        if lane and y > 6 and abs(abs(x) - lane) < wide + .5:
            continue
        flat = [ground(x + dx, y + dy) for dx, dy in ((0, 0), (probe, 0), (-probe, 0), (0, probe), (0, -probe))]
        if any(z is None or not -.15 < z < .2 for z in flat) or seen and not seen(x, y, flat[0]):
            continue
        out.append((x, y, flat[0], facing(x, y) + pick.uniform(-35, 35)))
        if len(out) == STANDING:
            break
    return out


def crowd_motion(t, late, cheering=False):
    """(height, lean, turn) in metres and degrees. Everyone keeps their own time. Nobody slides, because these figures do not step."""
    if cheering:
        return .2 * abs(sin(t * 4.6 + late)) ** 1.5, 1.2 * sin(t * 1.7 + late), 0.
    beat = (t + late * 1.7) % (4.5 + late * .5)      # now and then one of them hops to see better
    hop = .11 * sin(pi * beat / .36) if beat < .36 else 0.
    return hop, 2.4 * sin(t * 1.7 + late), 11 * sin(t * .8 + late * 2) + 5 * cos(t * .37 + late)


def obby_top(x, y):
    """Height of the obstacle course under both feet, or None over lava."""
    tops = [top for px, py, w, d, top, _ in obby_slabs() if abs(x - px) <= w - .3 and abs(y - py) <= d - .3]
    return max(tops) if tops else None


def crowd_misplaced(story, rooms):
    """Name a crowd with nowhere to stand."""
    import designs
    kind = (story.get('place') or {}).get('kind')
    if designs.crowd_flaws(story):
        return []      # named already
    want = designs.crowd(story)
    at = want['at']
    if at and not (isinstance(at, list) and all(isinstance(q, (list, tuple)) and len(q) in (2, 3) and all(map(_number, q)) for q in at)):
        return ['place.crowd "at" is a list of places: [[x, y, yaw], ...]']
    if not want['designs']:
        return []
    if not at:
        return ['A room has no free space for a crowd. Give each one a place: "crowd": {"designs": ["design-name"], "at": [[x, y, yaw], ...]}, '
                'or use an empty list.'] if kind in rooms else []
    try:
        used = floor_used(story)
    except (TypeError, ValueError, KeyError, AttributeError, IndexError):
        used = []      # a mark or a move is written wrong, which is its own problem
    bad = []
    for x, y, *_ in at:
        if kind in rooms and not (ROOM[0] <= x <= ROOM[1] and ROOM[2] <= y <= ROOM[3]):
            bad.append(f'crowd at [{x}, {y}] is in or behind a wall. Keep x from {ROOM[0]:g} to {ROOM[1]:g} and y from {ROOM[2]:g} to {ROOM[3]:g}')
        elif kind == 'obby' and obby_top(x, y) is None:
            bad.append(f'crowd at [{x}, {y}] is over lava or on the edge of a pad')
        elif touches(x, y, used):
            bad.append(f'crowd at [{x}, {y}] stands where the cast, a creature or a prop goes')
    return bad


class Realm(World):
    def __init__(self, scene, place):
        import bpy
        self.kind, self.time = place['kind'], hour(place)
        if self.time not in TIMES:
            raise ValueError(f'time must be one of {", ".join(TIMES)}')
        self.scene, self.seed, self.place = scene, int(place.get('seed', 1)), self.kind
        import sculpt
        self.use_maps = bool(place.get('maps', sculpt.DEFAULT_MAPS))
        self.use_relief = bool(place.get('relief', sculpt.DEFAULT_RELIEF) and self.use_maps)
        self.look, self.scale, self.keep, self.surface = dict(TIMES[self.time]), 1., None, None
        self.ground = self.lawn = self.road_half = 0.
        if self.kind == 'dungeon':
            dark = (.012, .010, .022)
            self.look.update(stops=(dark,) * 4, glow=(0, 0, 0), stars=0., disk=None, cover=2., haze=90., key=((-.2, -.5, .8), (.5, .55, 1.), .25))
        elif self.time == 'day':
            # Game skies are bluer than real ones, balanced to stay inside the reference brightness and contrast band.
            self.look.update(stops=((.48, .76, .98), (.20, .54, .96), (.06, .32, .88), (.03, .16, .68)), haze=700,
                             lit=(1.08, 1.10, 1.12), shade=(.46, .58, .80),
                             key=((-.5, -.25, .8), (1., .92, .76), 2.85))
        self.paint, self.crowd = place.get('look'), place.get('crowd')
        if self.paint:
            sky, light = LOOKS[self.paint][3:]
            if self.kind != 'dungeon':
                dim = {'night': .35, 'dusk': .7}.get(self.time, 1.)
                self.look.update(stops=tuple(_grow(c, dim) for c in sky), stars=1. if self.paint == 'space' else self.look['stars'])
                self.look.update(lit=_grow(tuple(.35 + .9 * c for c in sky[0]), dim), shade=_grow(sky[1], .75 * dim), glow=_grow(sky[0], .35 * dim))
            way, _, power = self.look['key']
            self.look['key'] = way, light, power
        self.rng, self.words = random.Random(f'realm-{self.kind}-{self.seed}'), place.get('sign')
        self.coll = bpy.data.collections.new('World')
        scene.collection.children.link(self.coll)
        self.root = bpy.data.objects.new('World root', None)
        self.coll.objects.link(self.root)
        self.mats, self.meshes, self.movers, self.live = {}, {}, [], []
        self.plan = {'road': None, 'items': []}
        self.clock = self._clock()
        if scene.camera:
            scene.camera.data.clip_end = max(scene.camera.data.clip_end, 1400)
        self._sky()
        if self.kind != 'dungeon':
            self._cumulus(1.)
        self._sun()
        getattr(self, '_' + self.kind)()
        for mark in place.get('landmarks') or []:
            self._landmark(mark)
        self.update(0.)

    def mat(self, key):
        """A colour (r, g, b), optionally with glow, roughness and a set surface kind, or one of world_gen's own materials by name."""
        if not isinstance(key, tuple) or key in self.mats:
            return super().mat(key)
        import bpy
        rgb, glow, rough = key[:3], key[3] if len(key) > 3 else 0., key[4] if len(key) > 4 else .7
        surf = key[5] if len(key) > 5 else None
        if self.paint and not glow:
            rgb = _tinted(rgb, self.paint)
        if self.kind != 'dungeon' and not glow:
            rgb = tuple(c ** 1.35 for c in rgb)      # a whole sky of light washes toy colours out, so start deeper
        m = self.mats[key] = bpy.data.materials.new('Realm %.2f %.2f %.2f %s' % (*rgb, surf or ''))
        m.use_nodes = True
        s, b = Shade(m.node_tree), m.node_tree.nodes['Principled BSDF']
        b.inputs['Base Color'].default_value, b.inputs['Roughness'].default_value = (*rgb, 1), rough
        if surf and not glow:
            import sculpt
            if isinstance(surf, tuple):
                kind = surf[0]
                flat = surf[1] if len(surf) > 1 else True
                tile = surf[2] if len(surf) > 2 else None
            else:
                kind, flat, tile = surf, True, None
            mapped = getattr(self, 'use_maps', False) and sculpt.apply_set_pbr(
                m.node_tree, b, kind, rgb, rough=rough, maps=self.use_maps,
                relief=getattr(self, 'use_relief', False), flat=flat, coord='Object', tile=tile,
            )
            if not mapped:
                p = s.new('TexCoord').outputs['Object']
                grain = (s.noise(p, tile or 2.4, 4, .6) - .5) * .22
                s.put(b.inputs['Base Color'], s.mix(grain.sat(), rgb, tuple(c * .78 for c in rgb)))
                bump = s.new('Bump')
                s.put(bump.inputs['Height'], s.noise(p, (tile or 2.4) * 2., 4, .6))
                bump.inputs['Strength'].default_value, bump.inputs['Distance'].default_value = .18, .03
                s.nt.links.new(bump.outputs[0], b.inputs['Normal'])
        if glow:
            b.inputs['Emission Color'].default_value, b.inputs['Emission Strength'].default_value = (*rgb, 1), glow
        self._finish(s, b)
        return m

    def put(self, m, at=(0, 0, 0), turn=0., size=1., bevel=.02, shadow=True):
        ob = self.add(m.bake(self.mat, bevel) if isinstance(m, Mesh) else m, *at, turn, size)
        ob.visible_shadow = shadow
        return ob

    def lamp(self, at, rgb, watts, size=.3):
        import bpy
        d = bpy.data.lights.new('Realm lamp', 'POINT')
        d.energy, d.color, d.shadow_soft_size, d.use_shadow = watts, rgb, size, False
        ob = bpy.data.objects.new('Realm lamp', d)
        self.coll.objects.link(ob)
        ob.location = at
        return d

    def write(self, words, at, size, rgb, glow=.6):
        from stage import Builder
        b = Builder.__new__(Builder)
        b.coll = self.coll
        return b.text(words, at, size, rgb, glow=glow)

    def update(self, t):
        self._now.default_value = t
        if getattr(self, 'cloud_root', None):
            self.cloud_root.rotation_euler.z = t * .0011
        for move in self.live:
            move(t)

    # ------------------------------------------------------------- shared bits
    def _ground(self, rgb, z=0., size=400., hole=0.):
        m = Mesh('Realm ground')
        m.face([(-size, -size, z), (size, -size, z), (size, size, z), (-size, size, z)], rgb)
        self.put(m, bevel=0)

    def _hills(self, colours, near, far, count, high, arc=2.6):
        m = Mesh('Realm hills')
        for i in range(count):
            a = (i + self.rng.uniform(.2, .8)) / count * arc - arc / 2
            q, r = self.rng.uniform(near, far), self.rng.uniform(.6, 1.1)
            h = high * self.rng.uniform(.5, 1.)
            m.blob((q * sin(a), q * cos(a), -h * .1), (h * 1.3 * r, h * 1.1, h), self.rng.choice(colours), i * 3.1, .08, 22)
        self.put(m, bevel=0, shadow=False)

    def _peaks(self, rock, snow, q, count, high, arc=2.9):
        m = Mesh('Realm peaks')
        rock_m = (*rock, 0., .90, ('rock', False, .06))
        shade_m = (*_grow(rock, .78), 0., .92, ('rock', False, .06))
        snow_m = (*snow, 0., .82, ('plaster', False, .05))

        def massif(cx, cy, h, w, mat_rock):
            n, base, mid, cap = 9, [], [], []
            turn = self.rng.random() * tau
            for k in range(n):
                b = turn + tau * k / n
                ridge = 1.22 if k % 3 == 0 else .82
                r = w * ridge * self.rng.uniform(.86, 1.14)
                base.append((cx + r * cos(b), cy + r * sin(b), -2.))
                mid.append((cx + .62 * r * cos(b + .08), cy + .62 * r * sin(b + .08), h * self.rng.uniform(.34, .48)))
                cap.append((cx + .28 * r * cos(b - .06), cy + .28 * r * sin(b - .06), h * self.rng.uniform(.66, .78)))
            top = (cx + self.rng.uniform(-.06, .06) * w, cy + self.rng.uniform(-.06, .06) * w, h)
            m.poly(base + mid, [(k, (k + 1) % n, n + (k + 1) % n, n + k) for k in range(n)], mat_rock)
            m.poly(mid + cap, [(k, (k + 1) % n, n + (k + 1) % n, n + k) for k in range(n)], shade_m)
            m.poly(cap + [top], [(k, (k + 1) % n, n) for k in range(n)], snow_m)

        for i in range(count):
            a = (i + self.rng.uniform(.25, .75)) / count * arc - arc / 2
            h, w, d = high * self.rng.uniform(.65, 1.2), high * self.rng.uniform(.62, .92), q * self.rng.uniform(.85, 1.2)
            cx, cy = d * sin(a), d * cos(a)
            massif(cx, cy, h, w, rock_m)
            # Shoulder sub-peaks break up the cone silhouette into a mountain range.
            for side in (-1, 1):
                if self.rng.random() < .75:
                    sa = a + side * self.rng.uniform(.07, .13)
                    sd = d * self.rng.uniform(.84, .96)
                    massif(sd * sin(sa), sd * cos(sa), h * self.rng.uniform(.46, .68), w * self.rng.uniform(.52, .72), shade_m)
        self.put(m, bevel=0, shadow=False)

    def _tree(self, m, x, y, h, leaf, bark=(.22, .12, .07), puffs=6):
        m.tube((x, y, 0), (x + .1 * h * self.rng.uniform(-1, 1) * .4, y, h * .6), .07 * h * .7, .045 * h * .7, bark)
        for i in range(puffs):
            a = tau * i / puffs
            r = h * self.rng.uniform(.19, .27)
            m.blob((x + .24 * h * cos(a) * (i > 0), y + .2 * h * sin(a) * (i > 0), h * (.66 + .12 * self.rng.random() + .12 * (i == 0))), r, _grow(leaf, self.rng.choice((.82, 1., 1.12))), x * 3 + i, .25, 12)

    def _folk(self, spots, groups=6, size=1.):
        """Blocky spectators in a few merged groups. Each group jumps on its own beat."""
        if self.crowd is not None:
            self.seats = spots      # the film fills these with designed characters. An empty list means nobody came
            return
        tones = [(.85, .16, .12), (.95, .62, .08), (.12, .40, .85), (.15, .6, .3), (.9, .9, .88), (.5, .2, .7), (.95, .45, .6)]
        skins = [(.86, .62, .44), (.95, .76, .58), (.45, .27, .17), (.66, .44, .30)]
        sets = [Mesh('Realm folk') for _ in range(groups)]
        for i, (x, y, z) in enumerate(spots):
            m, c, skin = sets[self.rng.randrange(groups)], self.rng.choice(tones), self.rng.choice(skins)
            s = size * self.rng.uniform(.9, 1.1)
            m.span((x - .26 * s, y - .15 * s, z), (x + .26 * s, y + .15 * s, z + .72 * s), c)
            m.span((x - .19 * s, y - .18 * s, z + .74 * s), (x + .19 * s, y + .18 * s, z + 1.1 * s), skin)
            m.span((x - .21 * s, y - .17 * s, z + 1.0 * s), (x + .21 * s, y + .2 * s, z + 1.18 * s), self.rng.choice(((.06, .05, .05), (.25, .13, .06), (.75, .5, .15), (.45, .1, .06))))
            for e in (-.08, .08):
                m.span((x + e * s - .03 * s, y - .19 * s, z + .86 * s), (x + e * s + .03 * s, y - .178 * s, z + .95 * s), (.02, .02, .025))
            if self.rng.random() < .45:
                for e in (-.34, .34):
                    m.span((x + e * s - .08 * s, y - .1 * s, z + .5 * s), (x + e * s + .08 * s, y + .1 * s, z + 1.25 * s), c)
        obs = [self.put(m, bevel=0) for m in sets if m.v]

        def bounce(t):
            for i, ob in enumerate(obs):
                ob.location.z = .2 * abs(sin(t * (4.2 + .35 * i) + i * 1.3)) ** 1.5
        self.live.append(bounce)

    def _banner(self, m, x, y, h, rgb, pole=(.30, .18, .10)):
        pole_m = (*pole, 0., .75, ('wood', False))
        gold_m = (.90, .68, .18, 0., .30, ('metal', False))
        cloth_m = (*rgb, 0., .88, ('cloth', False))
        m.tube((x, y, 0), (x, y, h), .065, .052, pole_m)
        m.blob((x, y, h + .12), .10, gold_m, 0, 0, 10)
        m.span((x - .54, y - .035, h - .14), (x + .54, y + .035, h - .05), pole_m)
        m.prism([(x - .44, h - .14), (x + .44, h - .14), (x + .44, h - 1.95), (x, h - 2.38), (x - .44, h - 1.95)], y - .05, y - .02, cloth_m)
        m.prism([(x + .21 * sin(tau * k / 20), h - 1.02 + .21 * cos(tau * k / 20)) for k in range(20)], y - .065, y - .045, (.95, .90, .78, 0., .85, ('cloth', False)))

    # -------------------------------------------------------------- landmarks
    def _landmark(self, k):
        """One big shape people know the place by. Built at its own size around (0, 0), then put where the story wants it."""
        kind, h, q = k['kind'], float(k.get('size', 8)), self.rng
        rgb = tuple(k['color']) if k.get('color') else {'castle': (.62, .60, .66), 'tower': (.58, .46, .36), 'volcano': (.26, .16, .14), 'pyramid': (.88, .68, .34), 'portal': (.30, .28, .36),
               'statue': (.56, .58, .58), 'crystal': (.42, .30, 1.), 'mushroom': (.90, .12, .10), 'tree': (.20, .56, .16), 'ship': (.44, .24, .12), 'skyscraper': (.30, .40, .54), 'island': (.26, .58, .20),
               'loop': (.95, .66, .10), 'skull': (.88, .84, .72), 'gate': (.84, .14, .08), 'sword': (.74, .78, .86), 'dome': (.72, .80, .88), 'planet': (.90, .56, .34), 'pipe': (.12, .66, .18), 'rocks': (.44, .38, .34)}[kind]
        m, dark, pale = Mesh('Landmark ' + kind), _grow(rgb, .6), _grow(rgb, 1.3)
        glass = (1., .82, .34, 1.3)
        if kind == 'castle':
            m.span((-.5 * h, -.18 * h, 0), (.5 * h, .18 * h, .34 * h), rgb)
            m.prism([(-.09 * h, 0), (.09 * h, 0), (.09 * h, .14 * h), (0, .21 * h), (-.09 * h, .14 * h)], -.185 * h, -.17 * h, (.10, .06, .05))
            for i in range(9):
                m.span(((-.48 + .115 * i) * h, -.19 * h, .33 * h), ((-.48 + .115 * i + .06) * h, -.13 * h, .385 * h), pale)
            for x, top, r in ((-.5, .62, .10), (.5, .62, .10), (-.2, .80, .09), (.2, .74, .09), (0., .60, .13)):
                m.tube((x * h, .02 * h, 0), (x * h, .02 * h, (top - .18) * h), r * h, r * h, rgb, 14)
                m.tube((x * h, .02 * h, (top - .18) * h), (x * h, .02 * h, (top + .2) * h), r * 1.3 * h, .002, (.20, .26, .66) if not k.get('color') else dark, 14)
                m.span((x * h - .018 * h, .02 * h - r * h - .004 * h, (top - .32) * h), (x * h + .018 * h, .02 * h, (top - .25) * h), glass)
        elif kind == 'tower':
            for i in range(5):
                m.tube((0, 0, .17 * i * h), (0, 0, (.17 * i + .165) * h), (.16 - .016 * i) * h, (.15 - .016 * i) * h, rgb if i % 2 == 0 else pale, 12)
                m.span((-.02 * h, -.165 * h, (.17 * i + .06) * h), (.02 * h, -.05 * h, (.17 * i + .12) * h), glass)
            m.tube((0, 0, .84 * h), (0, 0, h), .15 * h, .002, dark, 12)
        elif kind == 'volcano':
            m.tube((0, 0, -.02 * h), (0, 0, .8 * h), .85 * h, .22 * h, rgb, 18)
            m.tube((0, 0, .80 * h), (0, 0, .84 * h), .22 * h, .17 * h, dark, 18)
            m.blob((0, 0, .80 * h), (.18 * h, .18 * h, .07 * h), (1., .30, .03, 2.6), 0, .1, 14)
            for a in (-2.2, -1.4, -.7):
                m.tube((.20 * h * cos(a), .20 * h * sin(a), .81 * h), (.58 * h * cos(a), .58 * h * sin(a), .38 * h), .03 * h, .05 * h, (1., .28, .03, 2.2), 8)
            for i in range(5):
                m.blob((.06 * h * i, 0, (.96 + .12 * i) * h), .10 * h + .03 * h * i, (.30, .26, .27), i, .3, 12)
        elif kind == 'pyramid':
            steps = 9
            for i in range(steps):
                w = .62 * h * (1 - i / steps)
                m.span((-w, -w, i / steps * h), (w, w, (i + 1) / steps * h), rgb if i % 2 else pale)
        elif kind in ('portal', 'loop'):
            n, c, r = 24, .5 * h, .42 * h
            for i in range(n):
                a, b = tau * i / n, tau * (i + 1.05) / n
                m.tube((r * sin(a), 0, c + r * cos(a)), (r * sin(b), 0, c + r * cos(b)), .065 * h, .065 * h, rgb if i % 4 or kind == 'loop' else pale, 8)
            if kind == 'portal':
                m.prism([(r * .96 * sin(tau * i / 32), c + r * .96 * cos(tau * i / 32)) for i in range(32)], -.01 * h, .01 * h, (.42, .12, 1., 1.6))
                m.prism([(r * .6 * sin(tau * i / 32), c + r * .6 * cos(tau * i / 32)) for i in range(32)], -.02 * h, .0, (.40, .72, 1., 1.9))
                m.span((-.5 * h, -.12 * h, 0), (.5 * h, .12 * h, .06 * h), dark)
        elif kind == 'statue':
            m.span((-.2 * h, -.16 * h, 0), (.2 * h, .16 * h, .16 * h), dark)
            for s in (-1, 1):
                m.span((s * .03 * h if s > 0 else -.13 * h, -.05 * h, .16 * h), (.13 * h if s > 0 else -.03 * h, .05 * h, .42 * h), rgb)
            m.span((-.14 * h, -.06 * h, .40 * h), (.14 * h, .06 * h, .68 * h), rgb)
            m.span((-.24 * h, -.05 * h, .44 * h), (-.145 * h, .05 * h, .67 * h), pale)
            m.span((.145 * h, -.05 * h, .62 * h), (.24 * h, .05 * h, .90 * h), pale)
            m.span((-.09 * h, -.08 * h, .69 * h), (.09 * h, .08 * h, .87 * h), pale)
            for s in (-1, 1):
                m.span((s * .04 * h - .015 * h, -.085 * h, .77 * h), (s * .04 * h + .015 * h, -.07 * h, .81 * h), (.05, .05, .06))
        elif kind == 'crystal':
            for i in range(7):
                a, t = tau * i / 7, .5 + .5 * (i == 0) + .12 * (i % 3)
                x, y, lean = (0., 0., 0.) if i == 0 else (.14 * h * cos(a), .14 * h * sin(a), .16 * h)
                top = (x + lean * cos(a), y + lean * sin(a), t * h * .8)
                c = (*(_grow(rgb, 1. + .2 * (i % 2))), .55, .15)
                m.tube((x, y, -.02 * h), top, .05 * h, .085 * h, c, 6)
                m.tube(top, (top[0] + lean * .25 * cos(a), top[1] + lean * .25 * sin(a), t * h), .085 * h, .002, c, 6)
        elif kind == 'mushroom':
            m.tube((0, 0, 0), (0, 0, .62 * h), .13 * h, .10 * h, (.94, .88, .74), 14)
            m.blob((0, 0, .62 * h), (.48 * h, .48 * h, .36 * h), rgb, 0, 0, 24)
            for a, z, r in ((-1.57, .80, .10), (-.7, .74, .07), (-2.4, .74, .07), (-1.2, .92, .06), (-2.0, .93, .055)):
                w = (1 - ((z - .62) / .36) ** 2) ** .5 * .47
                m.blob((w * h * cos(a), w * h * sin(a), z * h), (r * h, r * h, r * h * .8), (.97, .95, .90), 0, 0, 12)
        elif kind == 'tree':
            self._tree(m, 0, 0, h, rgb, puffs=9)
        elif kind == 'ship':
            hull = [(-.55, .30), (.62, .36), (.46, .08), (-.42, .08)]
            m.prism([(x * h, z * h) for x, z in hull], -.13 * h, .13 * h, rgb)
            m.span((-.56 * h, -.14 * h, .28 * h), (-.28 * h, .14 * h, .44 * h), dark)
            for x, t in ((-.16, .95), (.22, .84)):
                m.tube((x * h, 0, .3 * h), (x * h, 0, t * h), .018 * h, .014 * h, dark)
                m.prism([((x - .17) * h, .44 * h), ((x + .17) * h, .44 * h), ((x + .13) * h, (t - .06) * h), ((x - .13) * h, (t - .06) * h)], -.05 * h, -.035 * h, (.94, .90, .80))
            m.span((-.16 * h, -.01 * h, .95 * h), (0, .01 * h, 1.02 * h), (.08, .08, .10))
        elif kind == 'skyscraper':
            m.span((-.15 * h, -.15 * h, 0), (.15 * h, .15 * h, .86 * h), rgb)
            m.span((-.10 * h, -.10 * h, .86 * h), (.10 * h, .10 * h, .95 * h), dark)
            m.tube((0, 0, .95 * h), (0, 0, 1.1 * h), .01 * h, .003 * h, dark)
            for i in range(14):
                for j in range(5):
                    if q.random() < .72:
                        x, z = (-.125 + .055 * j) * h, (.05 + .057 * i) * h
                        m.span((x, -.153 * h, z), (x + .035 * h, -.149 * h, z + .034 * h), q.choice((glass, (.60, .80, .96), (1., .70, .30, 1.))))
        elif kind == 'island':
            m.tube((0, 0, .70 * h), (.05 * h, 0, 0), .55 * h, .03 * h, (.42, .30, .20), 12)
            m.blob((0, 0, .70 * h), (.58 * h, .58 * h, .08 * h), rgb, 1, .06, 20)
            self._tree(m2 := Mesh('Island tree'), .12 * h, 0, .42 * h, (.24, .60, .18))
            m.poly([(x, y, z + .74 * h) for x, y, z in m2.v], m2.f, _grow(rgb, .9))
        elif kind == 'skull':
            m.blob((0, 0, .58 * h), (.42 * h, .40 * h, .42 * h), rgb, 0, 0, 24)
            m.span((-.25 * h, -.36 * h, .04 * h), (.25 * h, .1 * h, .34 * h), rgb)
            for s in (-1, 1):
                m.blob((s * .16 * h, -.34 * h, .54 * h), (.10 * h, .09 * h, .11 * h), (.03, .02, .03), 0, 0, 14)
                m.blob((s * .16 * h, -.42 * h, .54 * h), .025 * h, (1., .30, .05, 3.), 0, 0, 8)
            m.prism([(-.045 * h, .34 * h), (.045 * h, .34 * h), (0, .43 * h)], -.42 * h, -.36 * h, (.03, .02, .03))
            for i in range(6):
                m.span(((-.22 + .075 * i) * h, -.375 * h, .06 * h), ((-.22 + .075 * i + .06) * h, -.35 * h, .22 * h), pale)
        elif kind == 'gate':
            for s in (-1, 1):
                m.tube((s * .42 * h, 0, 0), (s * .38 * h, 0, .82 * h), .05 * h, .045 * h, rgb, 12)
                m.span((s * .42 * h - .07 * h, -.07 * h, 0), (s * .42 * h + .07 * h, .07 * h, .08 * h), (.06, .05, .06))
            m.span((-.50 * h, -.03 * h, .64 * h), (.50 * h, .03 * h, .71 * h), rgb)
            m.prism([(-.64 * h, .90 * h), (-.56 * h, .80 * h), (.56 * h, .80 * h), (.64 * h, .90 * h), (.60 * h, .95 * h), (0, .89 * h), (-.60 * h, .95 * h)], -.06 * h, .06 * h, dark)
        elif kind == 'sword':
            m.prism([(-.07 * h, .0), (.07 * h, .0), (.07 * h, .70 * h), (-.07 * h, .70 * h)], -.018 * h, .018 * h, rgb)
            m.prism([(-.015 * h, .0), (.015 * h, .0), (.015 * h, .68 * h), (-.015 * h, .68 * h)], -.024 * h, .024 * h, dark)
            m.span((-.20 * h, -.035 * h, .70 * h), (.20 * h, .035 * h, .75 * h), (.95, .66, .10))
            m.tube((0, 0, .75 * h), (0, 0, .93 * h), .024 * h, .022 * h, (.30, .12, .10))
            m.blob((0, 0, .96 * h), .045 * h, (.95, .10, .12, .4), 0, 0, 12)
            m.blob((0, 0, 0), (.30 * h, .24 * h, .09 * h), (.36, .32, .30), 2, .3, 14)
        elif kind == 'dome':
            m.tube((0, 0, 0), (0, 0, .22 * h), .62 * h, .62 * h, dark, 28)
            m.blob((0, 0, .22 * h), (.60 * h, .60 * h, .72 * h), rgb, 0, 0, 28)
            for i in range(12):
                a = tau * i / 12
                m.span((.63 * h * cos(a) - .03 * h, .63 * h * sin(a) - .03 * h, .07 * h), (.63 * h * cos(a) + .03 * h, .63 * h * sin(a) + .03 * h, .16 * h), glass)
            m.tube((0, 0, .9 * h), (0, 0, 1.12 * h), .012 * h, .004 * h, pale)
        elif kind == 'planet':
            m.blob((0, 0, .5 * h), .40 * h, (*rgb, .25), 3, .0, 32)
            for i in range(40):
                a, b = tau * i / 40, tau * (i + 1) / 40
                m.face([(r * h * cos(c), r * h * sin(c) * .9, .5 * h + .22 * h * cos(c) * .9) for r, c in ((.52, a), (.52, b), (.68, b), (.68, a))], (*pale[:3], .35))
        elif kind == 'pipe':
            m.tube((0, 0, 0), (0, 0, .78 * h), .30 * h, .30 * h, rgb, 24)
            m.tube((0, 0, .76 * h), (0, 0, h), .37 * h, .37 * h, pale, 24)
            m.tube((0, 0, .97 * h), (0, 0, 1.003 * h), .28 * h, .28 * h, (.01, .02, .01), 24)
            m.span((-.24 * h, -.31 * h, 0), (-.18 * h, -.2 * h, .76 * h), pale)
        elif kind == 'rocks':
            for i in range(7):
                a = q.random() * tau
                r = h * (.5 if i == 0 else q.uniform(.15, .34))
                m.blob((.5 * h * cos(a) * (i > 0), .4 * h * sin(a) * (i > 0), r * .55), (r, r * .9, r * (1.5 if i == 0 else 1.)), _grow(rgb, q.uniform(.8, 1.2)), i * 2.3, .35, 12)
        ob = self.put(m, (float(k['x']), float(k['y']), float(k.get('z', 0))), turn=float(k.get('turn', 0)), bevel=0, shadow=False)
        if kind in ('planet', 'island'):
            base = ob.location.z
            self.live.append(lambda t, ob=ob, base=base, n=len(self.live): setattr(ob.location, 'z', base + .015 * h * sin(t * .7 + n)))

    def _open(self):
        """Bare ground and a horizon. The look and the landmarks decide what it is."""
        self._ground((.34, .58, .22))
        m = Mesh('Open ground')
        for i in range(90):
            a, q = self.rng.uniform(-1.3, 1.3), self.rng.uniform(4.5, 46)
            x, y = q * sin(a), q * cos(a)
            if i % 3:
                for d in (-.07, 0, .07):
                    m.tube((x + d, y, 0), (x + d * 2.4, y, self.rng.uniform(.18, .42)), .035, .004, (.26, .50, .16), 5)
            else:
                r = self.rng.uniform(.14, .5)
                m.blob((x, y, r * .3), (r, r * .9, r * .8), (.48, .46, .42, 0., .85, ('rock', False)), i, .3, 10)
        for s in (-1, 1):
            for y in range(7, 60, 9):
                m.span((s * 1.6 - .25 + .02 * y * s, y - .5, .0), (s * 1.6 + .25 + .02 * y * s, y + .5, .05), (.60, .56, .48))
        self.put(m)
        self._hills([(.24, .48, .18), (.30, .54, .20)], 62, 120, 13, 13)
        self._peaks((.34, .40, .52), (.88, .92, 1.), 220, 9, 62)

    # ------------------------------------------------------------------ anime
    def _arena(self):
        self._ground((.24, .48, .15), -1.1)
        m = Mesh('Arena ring')
        pale = (.62, .53, .40, 0., .84, 'concrete')
        warm = (.52, .43, .32, 0., .86, 'stone')
        trim_s = (.66, .57, .44, 0., .80, 'stone')
        dark_s = (.34, .28, .22, 0., .88, 'rock')
        red_t = (.72, .14, .10, 0., .78, 'brick')
        gold_m = (.92, .70, .18, 0., .32, ('metal', False))
        wood_m = (.44, .25, .12, 0., .76, 'wood')
        iron_m = (.16, .16, .19, 0., .38, ('metal', False))
        # Stepped stone podium and recessed apron molding.
        m.span((-8.5, -12.5, -1.08), (8.5, 8.5, -.82), dark_s)
        m.span((-8.3, -12.3, -.82), (8.3, 8.3, -.18), (.34, .29, .25, 0., .86, 'brick'))
        m.span((-8.55, -12.55, -.28), (8.55, 8.55, -.04), trim_s)
        # Flagstone ring with tournament border inlay instead of a bare chessboard.
        for i in range(-5, 6):
            for j in range(-8, 6):
                edge = abs(i) == 5 or j in (-8, 5)
                mat = trim_s if edge else (pale if (i + j) % 2 else warm)
                m.span((i * 1.5 - .735, j * 1.5 - .735, -.10), (i * 1.5 + .735, j * 1.5 + .735, 0.), mat)
        # Subtle fighting-ring boundary inlay (flush, clear of feet).
        for x0, x1, y0, y1 in ((-5.4, 5.4, -5.4, -5.18), (-5.4, 5.4, 5.18, 5.4), (-5.4, -5.18, -5.4, 5.4), (5.18, 5.4, -5.4, 5.4)):
            m.span((x0, y0, -.01), (x1, y1, .006), red_t)
        for s in (-1, 1):
            for y in (-3., 2.6, 8.1):
                m.span((s * 8.1 - .40, y - .40, -.05), (s * 8.1 + .40, y + .40, .18), dark_s)
                m.span((s * 8.1 - .32, y - .32, .18), (s * 8.1 + .32, y + .32, 1.02), trim_s)
                m.span((s * 8.1 - .38, y - .38, .96), (s * 8.1 + .38, y + .38, 1.08), dark_s)
                m.tube((s * 8.1, y, 1.08), (s * 8.1, y, 1.32), .26, .42, iron_m, 12)
                m.blob((s * 8.1, y, 1.42), .30, (1., .54, .06, .35, .25), 0, 0, 14)
        # Front stone steps up onto the arena platform (on the +Y far edge, outside play).
        for k in range(4):
            m.span((-1.8, 8.5 + k * .42, -1.1), (1.8, 8.95 + k * .42, -.16 - k * .24), trim_s)
        self.put(m)
        # The stands wrap the back half of the ring in straight sections, with stone pilasters, benches, front parapet and rear arcade.
        m, spots = Mesh('Arena stands'), []
        rows = 6
        stand_a = (.56, .47, .38, 0., .85, 'concrete')
        stand_b = (.48, .39, .31, 0., .87, 'stone')
        bench_m = (.52, .30, .14, 0., .74, 'wood')
        wall_m = (.66, .58, .48, 0., .84, 'plaster')
        roof_m = (.18, .28, .42, 0., .78, 'brick')
        for k in range(-3, 4):
            a = k * .42
            u, v = (cos(a), -sin(a)), (sin(a), cos(a))
            # Front parapet wall + red tournament rail before row 0.
            q0, w0 = 13.45, 13.8 * .212
            ppts = [(v[0] * d + u[0] * e, v[1] * d + u[1] * e) for d, e in ((q0 - .22, -w0), (q0 - .22, w0), (q0 + .16, w0), (q0 + .16, -w0))]
            m.poly([(*p, -1.1) for p in ppts] + [(*p, .55) for p in ppts], [(4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)], trim_s)
            rpts = [(v[0] * d + u[0] * e, v[1] * d + u[1] * e) for d, e in ((q0 - .26, -w0), (q0 - .26, w0), (q0 + .20, w0), (q0 + .20, -w0))]
            m.poly([(*p, .55) for p in rpts] + [(*p, .68) for p in rpts], [(4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)], red_t)
            for r in range(rows):
                q, z = 14. + r * 1.15, .2 + r * .85
                w = (q + .6) * .212
                pts = [(v[0] * d + u[0] * e, v[1] * d + u[1] * e) for d, e in ((q - .2, -w), (q - .2, w), (q + 1.2, w), (q + 1.2, -w))]
                low = [(*p, -1.1) for p in pts]
                m.poly(low + [(*p, z) for p in pts], [(4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)], stand_a if r % 2 else stand_b)
                # Wooden bench plank along the front lip of each tier.
                bpts = [(v[0] * d + u[0] * e, v[1] * d + u[1] * e) for d, e in ((q - .12, -w * .94), (q - .12, w * .94), (q + .42, w * .94), (q + .42, -w * .94))]
                m.poly([(*p, z - .02) for p in bpts] + [(*p, z + .05) for p in bpts], [(4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)], bench_m)
                n = int(2 * w / .78)
                spots += [(v[0] * (q + .3) + u[0] * ((i + .5) / n * 2 - 1) * w * .96, v[1] * (q + .3) + u[1] * ((i + .5) / n * 2 - 1) * w * .96, z) for i in range(n) if self.rng.random() < .9]
            # Rear plaster colonnade wall and tiled roof canopy behind the top tier.
            qb, zb = 14. + rows * 1.15 + .15, .2 + rows * .85
            wb = (qb + .4) * .212
            wpts = [(v[0] * d + u[0] * e, v[1] * d + u[1] * e) for d, e in ((qb, -wb), (qb, wb), (qb + .55, wb), (qb + .55, -wb))]
            m.poly([(*p, -1.1) for p in wpts] + [(*p, zb + 2.8) for p in wpts], [(4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)], wall_m)
            cpts = [(v[0] * d + u[0] * e, v[1] * d + u[1] * e) for d, e in ((qb - 1.5, -wb * 1.03), (qb - 1.5, wb * 1.03), (qb + .9, wb * 1.03), (qb + .9, -wb * 1.03))]
            m.poly([(*p, zb + 2.7) for p in cpts] + [(*p, zb + 3.15) for p in cpts], [(4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)], roof_m)
            for s in (-1, 1):
                px, py = v[0] * (qb - .25) + u[0] * s * wb * .92, v[1] * (qb - .25) + u[1] * s * wb * .92
                m.tube((px, py, zb - .8), (px, py, zb + 2.8), .22, .20, trim_s, 8)
        self.put(m)
        self._folk(spots)
        m = Mesh('Arena flags')
        for i, k in enumerate((-3.5, -2.5, -1.5, 1.5, 2.5, 3.5)):
            a = k * .42
            self._banner(m, 22.5 * sin(a), 22.5 * cos(a), 11.5, ((.74, .10, .09), (.12, .24, .58), (.86, .52, .08))[i % 3])
        # Colourful festival pennant bunting strung between the scoreboard and inner banner poles.
        bunting_cols = ((.82, .14, .12), (.94, .70, .10), (.14, .44, .80), (.94, .90, .82))
        for s in (-1, 1):
            p0 = (s * 3.1, 13.5, 7.1)
            a1 = s * 1.5 * .42
            p1 = (22.5 * sin(a1), 22.5 * cos(a1), 9.6)
            for j in range(12):
                u0, u1 = j / 12, (j + 1) / 12
                q0 = tuple(p0[d] + (p1[d] - p0[d]) * u0 for d in range(3))
                q1 = tuple(p0[d] + (p1[d] - p0[d]) * u1 for d in range(3))
                sag0, sag1 = 1.4 * u0 * (1 - u0), 1.4 * u1 * (1 - u1)
                a0_pt, a1_pt = (q0[0], q0[1], q0[2] - sag0), (q1[0], q1[1], q1[2] - sag1)
                m.tube(a0_pt, a1_pt, .018, .018, iron_m, 4)
                mid = ((a0_pt[0] + a1_pt[0]) / 2, (a0_pt[1] + a1_pt[1]) / 2, (a0_pt[2] + a1_pt[2]) / 2 - .55)
                m.face([a0_pt, a1_pt, mid], (*bunting_cols[j % 4], 0., .85, ('cloth', False)))
        # Scoreboard on two timber-and-stone posts, with temple eaves and hanging lanterns.
        for x in (-2.6, 2.6):
            m.span((x - .36, 13.14, -1.1), (x + .36, 13.86, .35), dark_s)
            m.tube((x, 13.5, .3), (x, 13.5, 7.3), .16, .13, (.38, .10, .08, 0., .75, ('wood', False)))
        m.span((-3.15, 13.35, 4.85), (3.15, 13.68, 7.35), (.50, .10, .08, 0., .78, 'wood'))
        m.span((-2.9, 13.3, 5.1), (2.9, 13.36, 7.1), (.05, .05, .09))
        m.prism([(-3.8, 7.3), (3.8, 7.3), (3.15, 8.1), (-3.15, 8.1)], 13.05, 13.95, roof_m)
        m.span((-3.85, 13.0, 7.22), (3.85, 14.0, 7.34), gold_m)
        for s in (-1, 1):
            m.tube((s * 3.45, 13.35, 6.75), (s * 3.45, 13.35, 7.25), .02, .02, iron_m, 6)
            m.blob((s * 3.45, 13.35, 6.52), (.20, .20, .28), (.94, .22, .10, .75, .4), 0, 0, 12)
        # Lived-in ringside props outside the play area: gong stand, weapon rack, water barrels and wooden crates.
        # Tournament gong stand (back left behind ring edge).
        m.span((-7.2, 8.9, -1.1), (-7.04, 9.06, 1.8), wood_m), m.span((-5.6, 8.9, -1.1), (-5.44, 9.06, 1.8), wood_m)
        m.span((-7.4, 8.86, 1.72), (-5.24, 9.10, 1.92), red_t)
        m.tube((-6.32, 8.92, .85), (-6.32, 9.04, .85), .62, .62, gold_m, 18)
        # Water barrels and supply crates (back right behind ring edge).
        for bx, by in ((6.1, 9.0), (6.75, 9.3)):
            m.tube((bx, by, -1.1), (bx, by, -.25), .30, .34, wood_m, 12)
            for z in (-.92, -.46):
                m.tube((bx, by, z), (bx, by, z + .05), .345, .345, iron_m, 12)
        m.span((7.2, 8.8, -1.1), (8.1, 9.6, -.35), (.44, .28, .15, 0., .80, 'wood'))
        m.span((7.35, 8.9, -.35), (7.95, 9.5, .20), (.50, .32, .18, 0., .80, 'wood'))
        self.put(m)
        words = str(self.words or 'FINAL ROUND').upper()[:22]
        self.write(words, (0, 13.27, 6.1), min(1.05, 8.4 / max(6, len(words))), (1., .78, .2), 1.3)
        self._peaks((.26, .35, .48), (.84, .90, .98), 210, 11, 70)
        self._hills([(.15, .36, .13), (.19, .42, .14)], 60, 110, 12, 12)

    def _academy(self):
        self._ground((.30, .54, .18), -.03)
        pave_a = (.64, .54, .44, 0., .84, 'concrete')
        pave_b = (.54, .45, .37, 0., .86, 'stone')
        curb_m = (.68, .64, .58, 0., .82, 'concrete')
        brick_m = (.60, .30, .20, 0., .88, 'brick')
        stone_m = (.80, .75, .68, 0., .82, 'stone')
        wood_m = (.46, .27, .14, 0., .76, 'wood')
        iron_m = (.10, .12, .16, 0., .38, ('metal', False))
        m = Mesh('Academy path')
        for j in range(-12, 22):
            for i in range(-3, 3):
                m.span((i * 1.1 + .02, j * 1.1 + .02, -.05), (i * 1.1 + 1.08, j * 1.1 + 1.08, .0 + .012), pave_a if (i + j) % 2 else pave_b)
        for s in (-1, 1):
            m.span((s * 3.42 - .12, -13, -.05), (s * 3.42 + .12, 24, .16), curb_m)
            # Brick flowerbeds with trimmed shrubs bordering the walkway.
            for y0 in (-2.5, 2.2, 10.5, 16.0):
                m.span((s * 3.55, y0, -.02), (s * 4.45, y0 + 2.8, .36), brick_m)
                m.span((s * 3.50, y0 - .05, .36), (s * 4.50, y0 + 2.85, .44), stone_m)
                for k in range(3):
                    m.blob((s * 4.0, y0 + .55 + k * .85, .64), (.36, .38, .32), (.16, .42, .14), y0 + k, .22, 10)
        self.put(m, (0, 0, -.012))
        m = Mesh('Academy school')
        wall, trim, roof, glass = (.82, .75, .64), (.50, .23, .16), (.18, .26, .40), (.20, .42, .62, .24, .15)
        wall_m = (*wall, 0., .85, 'plaster')
        trim_m = (*trim, 0., .82, 'brick')
        roof_m = (*roof, 0., .78, 'brick')
        m.span((-17, 18, 0), (17, 26, 7.4), wall_m)
        m.span((-17.3, 17.8, 7.4), (17.3, 26.2, 7.82), trim_m), m.span((-17.1, 17.85, 3.6), (17.1, 18, 3.88), stone_m), m.span((-17.1, 17.78, 0), (17.1, 18.02, .95), brick_m)
        m.prism([(-17.6, 7.8), (17.6, 7.8), (15.6, 10.2), (-15.6, 10.2)], 18, 26, roof_m)
        # Rooftop parapet rail and facade pilasters.
        for x in (-15.5, -11.0, -6.6, 6.6, 11.0, 15.5):
            m.span((x - .22, 17.82, .95), (x + .22, 18.05, 7.4), stone_m)
        for i in range(-7, 8):
            if abs(i) < 2:
                continue
            for z in (1.3, 4.6):
                m.span((i * 2.2 - .80, 17.84, z - .12), (i * 2.2 + .80, 17.98, z + 1.92), stone_m)
                m.span((i * 2.2 - .88, 17.72, z - .14), (i * 2.2 + .88, 17.98, z - .02), stone_m)
                m.span((i * 2.2 - .68, 17.8, z), (i * 2.2 + .68, 17.88, z + 1.8), glass)
                m.span((i * 2.2 - .04, 17.76, z), (i * 2.2 + .04, 17.84, z + 1.8), (.88, .86, .80)), m.span((i * 2.2 - .68, 17.76, z + .9), (i * 2.2 + .68, 17.84, z + .97), (.88, .86, .80))
        m.span((-2.9, 17, 0), (2.9, 21, 10.6), (*_grow(wall, 1.04), 0., .85, 'plaster')), m.span((-3.15, 16.8, 10.6), (3.15, 21.2, 11.05), trim_m)
        m.poly([(-3.3, 16.6, 11), (3.3, 16.6, 11), (3.3, 21.4, 11), (-3.3, 21.4, 11), (0, 19, 15)], [(0, 1, 4), (1, 2, 4), (2, 3, 4), (3, 0, 4)], roof_m)
        # Entrance portico with columns, overhang and steps.
        m.span((-2.3, 15.2, 0), (2.3, 17.0, .28), stone_m), m.span((-2.5, 14.8, 0), (2.5, 15.2, .14), stone_m)
        m.span((-2.4, 15.1, 3.25), (2.4, 17.0, 3.55), stone_m)
        for s in (-1, 1):
            m.tube((s * 1.95, 15.45, .28), (s * 1.95, 15.45, 3.25), .18, .16, stone_m, 12)
        m.prism([(1.5 * sin(tau * k / 32), 8.6 + 1.5 * cos(tau * k / 32)) for k in range(32)], 16.86, 17, trim_m)
        m.prism([(1.3 * sin(tau * k / 32), 8.6 + 1.3 * cos(tau * k / 32)) for k in range(32)], 16.8, 16.9, (.92, .90, .82))
        for k in range(12):
            a = tau * k / 12
            m.span((1.1 * sin(a) - .05, 16.77, 8.6 + 1.1 * cos(a) - .05), (1.1 * sin(a) + .05, 16.81, 8.6 + 1.1 * cos(a) + .05), iron_m)
        m.span((-.05, 16.74, 8.6), (.05, 16.79, 9.55), iron_m), m.span((-.02, 16.74, 8.55), (.7, 16.79, 8.65), iron_m)
        m.span((-1.5, 16.85, 0), (1.5, 17, 3.1), trim_m), m.span((-1.3, 16.8, 0), (-.06, 16.9, 2.9), glass), m.span((.06, 16.8, 0), (1.3, 16.9, 2.9), glass)
        self.put(m, (0, 9, 0))
        m = Mesh('Academy gate')
        # Textured brick gate pillars, stone caps, brass nameplate, lanterns and wrought-iron fence.
        for s in (-1, 1):
            m.span((s * 2.9 - .42, 7.58, 0), (s * 2.9 + .42, 8.42, 2.9), brick_m), m.span((s * 2.9 - .52, 7.48, 2.9), (s * 2.9 + .52, 8.52, 3.18), stone_m)
            m.span((s * 2.9 - .16, 7.84, 3.18), (s * 2.9 + .16, 8.16, 3.55), (1., .86, .54, .45, .3))
            m.span((s * 2.9 - .22, 7.78, 3.55), (s * 2.9 + .22, 8.22, 3.64), iron_m)
            m.span((min(s * 3.3, s * 16), 7.85, 0), (max(s * 3.3, s * 16), 8.15, 1.1), brick_m), m.span((min(s * 3.3, s * 16), 7.8, 1.1), (max(s * 3.3, s * 16), 8.2, 1.26), stone_m)
            for i in range(24):
                x = s * (3.6 + i * .48)
                m.span((x - .03, 7.97, 1.25), (x + .03, 8.03, 2.15), iron_m)
            m.span((min(s * 3.4, s * 15.2), 7.96, 2.02), (max(s * 3.4, s * 15.2), 8.04, 2.10), iron_m)
        m.span((2.65, 7.52, 1.2), (3.15, 7.58, 2.2), (.86, .72, .30, 0., .32, ('metal', False)))
        # Lived-in courtyard props: wooden benches, campus noticeboard, bike rack and stone lanterns (all clear of [-3..3]).
        for s in (-1, 1):
            for by in (-1.2, 5.4, 13.8):
                bx = s * 4.55
                m.span((bx - .24, by - .75, .42), (bx + .24, by + .75, .49), wood_m)
                m.span((bx + s * .18, by - .75, .49), (bx + s * .25, by + .75, .92), wood_m)
                for dy in (-.62, .62):
                    m.span((bx - .22, by + dy - .04, 0), (bx + .22, by + dy + .04, .42), iron_m)
            # Courtyard lamp posts along the path.
            for ly in (3.2, 11.8):
                m.tube((s * 3.65, ly, 0), (s * 3.65, ly, 2.9), .06, .045, iron_m, 8)
                m.blob((s * 3.65, ly, 3.02), .16, (1., .90, .64, .55, .3), 0, 0, 10)
        # Campus noticeboard near right gate pillar.
        for dx in (-.75, .75):
            m.span((4.8 + dx - .05, 6.45, 0), (4.8 + dx + .05, 6.55, 2.05), wood_m)
        m.span((4.05, 6.48, .95), (5.55, 6.56, 1.95), (.44, .30, .18, 0., .82, 'wood'))
        for px, pz, pc in ((4.35, 1.55, (.92, .88, .76)), (4.82, 1.42, (.84, .92, .96)), (5.22, 1.58, (.96, .84, .82))):
            m.span((px - .16, 6.45, pz - .18), (px + .16, 6.48, pz + .18), pc)
        self.put(m)
        m, pink = Mesh('Academy trees'), (.98, .54, .68)
        for s in (-1, 1):
            for y in (-3.5, 1.2, 5.6, 11., 15., 19.):
                self._tree(m, s * ((5.2 if y < 9 else 4.) + self.rng.uniform(-.3, .5)), y, self.rng.uniform(4.6, 5.6), pink, puffs=8)
            self._tree(m, s * 11, 13, 6.5, pink, puffs=8), self._tree(m, s * 9.5, 4, 5.5, pink, puffs=8)
        self.put(m, bevel=0)
        words = str(self.words or '').upper()[:16]
        if words:
            m = Mesh('Academy sign')
            m.span((-3.1, 7.8, 3.3), (3.1, 8.1, 4.1), trim_m)
            self.put(m)
            self.write(words, (0, 7.78, 3.7), min(.5, 5.6 / max(6, len(words))), (1., .9, .62), .8)
        # Petals drift down forever, each on its own loop.
        m = Mesh('Petal')
        m.face([(-.05, 0, -.03), (0, 0, -.045), (.05, 0, 0), (0, 0, .045)], (1., .62, .74, .35))
        me = m.bake(self.mat)
        petals = [(self.put(me, bevel=0, shadow=False), self.rng.uniform(-5, 5), self.rng.uniform(-3.5, 9), self.rng.random(), self.rng.uniform(.55, .9)) for _ in range(90)]

        def fall(t):
            for i, (ob, x, y, k, speed) in enumerate(petals):
                u = (k + t * speed / 6.) % 1
                ob.location = x + .6 * sin(t * 1.3 + i) + 1.6 * u, y, 5.2 * (1 - u)
                ob.rotation_euler = t * 2.1 + i, t * 1.3 + i, i
        self.live.append(fall)
        self._hills([(.18, .38, .18), (.26, .44, .22)], 70, 120, 12, 17)

    # ------------------------------------------------------------------ games
    def _blocks(self):
        grass, lip, dirt, dark = (.20, .66, .12), (.36, .84, .18), (.62, .34, .14), (.50, .26, .10)
        m = Mesh('Blocks ground')
        for i in range(-11, 12):
            for j in range(-9, 9):
                m.span((i, j, -.4), (i + 1, j + 1, 0.), grass if (i + j) % 2 else _grow(grass, 1.22))
        for i in range(-11, 12):      # the cliff edge behind, so the level reads as built from tiles
            for z in range(5):
                m.span((i, 13, -5 + z), (i + 1, 14, -4 + z), dirt if (i + z) % 2 else dark)
        for x0, x1, h in ((-11, -5, 1.), (5, 11, 1.), (7, 11, 2.), (-11, -8, 2.5), (-5, -3, .0)):
            if h:
                for i in range(int(x0), int(x1)):
                    for z in range(int(h * 2)):
                        m.span((i, 5, z / 2 - .02), (i + 1, 9, z / 2 + .5), dirt if (i + z) % 2 else dark)
                m.span((x0 - .06, 4.94, h), (x1 + .06, 9.02, h + .2), lip)
        self.put(m, bevel=.03)
        self._ground((.24, .62, .18), -5.)
        # Floating bricks and prize blocks. Ours carry a star, not a question.
        m = Mesh('Blocks bricks')
        for x, y, z, n in ((-3.2, 4.6, 3.3, 3), (2.1, 5.2, 4.6, 4), (-6.5, 8, 5.6, 4), (5.5, 9.5, 3.9, 3), (-1.5, 9.5, 6.6, 3)):
            for i in range(n):
                m.span((x + i * .82, y, z), (x + i * .82 + .8, y + .8, z + .8), (.74, .30, .14, 0., .85, 'brick'))
                for a, b in ((.36, .44),):
                    m.span((x + i * .82 - .005, y - .012, z + a), (x + i * .82 + .805, y, z + b), (.36, .13, .07))
                m.span((x + i * .82 + .36, y - .012, z + .44), (x + i * .82 + .44, y, z + .8), (.36, .13, .07))
        self.put(m, bevel=.025)
        m = Mesh('Prize block')
        m.span((-.42, -.42, -.42), (.42, .42, .42), (.10, .50, .78, .15, .35))
        for a in (-1, 1):
            for b in (-1, 1):
                m.span((a * .32 - .05, -.44, b * .32 - .05), (a * .32 + .05, -.41, b * .32 + .05), (.95, .95, .90))
        star = [((.27 if k % 2 == 0 else .12) * sin(pi * k / 5), (.27 if k % 2 == 0 else .12) * cos(pi * k / 5)) for k in range(10)]
        for y0, y1 in ((-.46, -.42),):
            m.v, n = m.v, len(star)
            m.poly([(x, y0, z) for x, z in star] + [(0, y0, 0)], [(k, (k + 1) % n, n) for k in range(n)], (1., .80, .12, .7))
        prize = m.bake(self.mat, .03)
        prizes = [(self.put(prize, at), at[2], i) for i, at in enumerate(((1.35, 2.9, 2.75), (-4., 5., 5.3), (4.6, 5.6, 4.99)))]
        m = Mesh('Coin')
        m.tube((0, -.045, 0), (0, .045, 0), .27, .27, (1., .70, .08, .35, .25), 24)
        m.span((-.05, -.06, -.14), (.05, .06, .14), (1., .88, .35, .5, .25))
        coin = m.bake(self.mat)
        coins = [(self.put(coin, at, shadow=False), at[2], i) for i, at in enumerate(
            [(-2.8 + i * .82, 5., 4.6) for i in range(3)] + [(2.5 + i * .82, 5.6, 5.9) for i in range(4)] + [(-9 + i, 6.5, 3.4) for i in range(2)] + [(7.6 + i, 6.5, 3.) for i in range(3)])]

        def play(t):
            for ob, z, i in coins:
                ob.rotation_euler.z, ob.location.z = t * 3.4 + i * .5, z + .07 * sin(t * 2.6 + i * .6)
            for ob, z, i in prizes:
                ob.location.z = z + .05 * sin(t * 2. + i * 2)
        self.live.append(play)
        m = Mesh('Candy pipes')
        for x, y, h, c in ((-4.3, 3.8, 1.5, (.72, .20, .78)), (4.1, 3.4, 1.0, (.96, .44, .10)), (8.6, 7., 3.6, (.72, .20, .78))):
            m.tube((x, y, 0), (x, y, h), .55, .55, c, 24), m.tube((x, y, h), (x, y, h + .42), .7, .7, _grow(c, 1.15), 24), m.tube((x, y, h + .4), (x, y, h + .425), .52, .52, (.03, .01, .05), 24)
            for k in range(3):
                if h > .5 + k * .9:
                    m.tube((x, y, .25 + k * .9), (x, y, .45 + k * .9), .56, .56, (.96, .92, .90), 24)
        m.tube((-3.6, 6., 0), (-3.6, 6., 5.6), .07, .06, (.92, .92, .90)), m.blob((-3.6, 6., 5.7), .17, (1., .7, .1, .3), 0, 0, 12)
        for i in range(5):
            for j in range(3):
                m.span((-3.52 + i * .32, 5.97, 4.5 + j * .32), (-3.2 + i * .32, 6.03, 4.82 + j * .32), (.95, .95, .93) if (i + j) % 2 else (.90, .12, .10))
        self.put(m, bevel=0)
        m = Mesh('Blocks bushes')
        for x, y, s in ((-2.3, 6.3, .75), (.2, 7.2, .95), (3.4, 7.4, .7), (-6.3, 3., .8), (6.4, 2.4, .9), (-6.6, -1., .8), (6.7, -1.6, .8)):
            for k in (-1, 0, 1):
                m.blob((x + k * s * .7, y, s * (.42 + .28 * (k == 0))), s * (.5 + .16 * (k == 0)), (.12, .52, .16), 0, 0, 16)
                if not k:
                    for e in (-.13, .13):
                        m.span((x + e - .035, y - s * .68, s * .74), (x + e + .035, y - s * .6, s * .98), (.02, .05, .03))
        self.put(m, bevel=0)
        # Blocky clouds in the middle distance, in front of the real sky.
        m = Mesh('Block clouds')
        for i in range(11):
            a = (i / 10 * 2 - 1) * 1.25
            q = self.rng.uniform(24, 40)
            x, y, z = q * sin(a), q * cos(a), self.rng.uniform(9, 19)
            for dx, w, h in ((0, 3.6, .9), (.3, 2.1, 1.7), (-1.1, 1., 1.3)):
                m.span((x + dx - w / 2, y - .7, z), (x + dx + w / 2, y + .7, z + h), (1., 1., 1., .55))
        self.put(m, bevel=.12, shadow=False)
        self._hills([(.22, .66, .22), (.34, .76, .24), (.16, .56, .30)], 26, 60, 15, 11)
        self._hills([(.30, .60, .80), (.38, .68, .86)], 110, 170, 11, 42)

    def _village(self):
        self._ground((.24, .50, .12), -.02)
        cobbles = ((.52, .46, .38, 0., .86, 'stone'), (.44, .38, .32, 0., .88, 'rock'), (.58, .51, .41, 0., .85, 'stone'))
        m = Mesh('Village path')
        for _ in range(520):
            y = self.rng.uniform(-13, 24)
            x = 1.1 * sin(y * .16) + self.rng.gauss(0, 1.25)
            r = self.rng.uniform(.16, .36)
            n, turn = 6, self.rng.random()
            m.face([(x + r * cos(tau * (k + turn) / n), y + r * .9 * sin(tau * (k + turn) / n), .012 + self.rng.random() * .004) for k in range(n)], self.rng.choice(cobbles))
        self.put(m, (0, 0, -.012), bevel=0)
        m = Mesh('Village path bed')
        pts = [(1.1 * sin(y * .16), y) for y in range(-14, 26, 2)]
        bed_m = (.30, .21, .13, 0., .92, 'rock')
        for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
            m.face([(x0 - 2.1, y0, -.006), (x0 + 2.1, y0, -.006), (x1 + 2.1, y1, -.006), (x1 - 2.1, y1, -.006)], bed_m)
        self.put(m, bevel=0)

        beam = (.28, .15, .08, 0., .78, 'wood')
        plaster = (.84, .75, .58, 0., .86, 'plaster')
        stone_m = (.48, .45, .41, 0., .88, 'rock')
        iron_m = (.16, .16, .19, 0., .38, ('metal', False))
        wood_m = (.50, .30, .15, 0., .78, 'wood')

        def cottage(x, y, turn, roof, w=2.4, d=2.1, h=2.5, lit=.2, sign_col=None):
            m = Mesh('Cottage')
            roof_m = (*roof, 0., .80, 'brick')
            shutter_m = (*_grow(roof, .88), 0., .74, 'wood')
            m.span((-w, -d, 0), (w, d, .45), stone_m), m.span((-w + .06, -d + .06, .45), (w - .06, d - .06, h), plaster)
            peak = h + w * .95
            m.prism([(-w + .06, h), (w - .06, h), (0, peak - .2)], -d + .06, d - .06, plaster)
            for s in (-1, 1):
                a, b, off = (s * (w + .48), h - .44), (0., peak), .22
                m.poly([(a[0], yy, a[1] + e) for yy in (-d - .42, d + .42) for e in (0, off)] + [(b[0], yy, b[1] + e) for yy in (-d - .42, d + .42) for e in (0, off)],
                       [(0, 1, 5, 4), (2, 6, 7, 3), (1, 3, 7, 5), (0, 4, 6, 2), (0, 2, 3, 1)], roof_m)
                m.span((s * w - .1, -d - .02, .4), (s * w + .1, -d + .16, h), beam)
            m.span((-w, -d - .02, h - .16), (w, -d + .12, h + .04), beam), m.span((-.08, -d - .0, h), (.08, -d + .1, peak - .25), beam)
            for s in (-1, 1):
                m.poly([(s * .1, -d - .01, h + .1), (s * .28, -d - .01, h + .1), (s * (w * .62), -d - .01, h + w * .33), (s * (w * .62 - .16), -d - .01, h + w * .36)], [(0, 1, 2, 3), (3, 2, 1, 0)], beam)
            # Stone doorstep, wooden door, porch lintel and brass knob.
            m.span((-.68, -d - .42, 0), (.68, -d, .12), stone_m)
            m.span((-.5, -d - .08, .12), (.5, -d + .1, 1.98), (.42, .20, .09, 0., .76, 'wood'))
            m.span((-.64, -d - .08, 1.98), (.64, -d + .1, 2.14), beam)
            m.span((.28, -d - .13, .98), (.38, -d - .07, 1.08), (.88, .68, .20, 0., .30, ('metal', False)))
            glow = (1., .66, .22, .25 + 2.2 * self.look['windows'], .3)
            for s in (-1, 1):
                x0 = s * w * .6
                m.span((x0 - .42, -d - .04, .95), (x0 + .42, -d + .08, 1.85), beam), m.span((x0 - .34, -d - .07, 1.03), (x0 + .34, -d, 1.77), glow)
                m.span((x0 - .03, -d - .09, 1.03), (x0 + .03, -d, 1.77), beam), m.span((x0 - .46, -d - .24, .78), (x0 + .46, -d, .95), wood_m)
                # Wooden shutters flanking each window.
                for side in (-1, 1):
                    m.span((x0 + side * .54 - .13, -d - .06, .95), (x0 + side * .54 + .13, -d + .02, 1.85), shutter_m)
                for k in range(5):
                    m.blob((x0 - .34 + k * .17, -d - .13, 1.0), .09, ((.88, .18, .20), (.92, .72, .16), (.84, .38, .64))[k % 3], k, .2, 8)
            if sign_col:
                # Wrought-iron bracket and hanging village shop sign.
                m.span((w - .15, -d - .72, 2.18), (w - .08, -d, 2.24), iron_m)
                m.span((w - .14, -d - .66, 1.62), (w - .09, -d - .12, 2.14), (*sign_col, 0., .76, 'wood'))
            m.span((w * .45, .2, h), (w * .45 + .54, .74, peak + .40), (.46, .26, .20, 0., .88, 'brick'))
            m.span((w * .45 - .06, .14, peak + .38), (w * .45 + .60, .80, peak + .50), stone_m)
            self.put(m, (x, y, 0), turn)
        cottage(-6.2, 6.4, .62, (.60, .16, .10), sign_col=(.84, .58, .16)), cottage(6.2, 7., -.62, (.16, .30, .48), sign_col=(.22, .48, .64))
        cottage(-3.3, 14.5, .25, (.20, .40, .24)), cottage(3.9, 15.5, -.2, (.58, .28, .08))
        cottage(-9.5, .2, 1.25, (.48, .24, .10)), cottage(9.6, .6, -1.25, (.54, .14, .16)), cottage(-11, 15, .6, (.16, .30, .48))
        # Quest board with textured timber and shingled roof.
        m = Mesh('Quest board')
        for x in (-.95, .95):
            m.span((x - .07, -.07, 0), (x + .07, .07, 2.15), beam)
        m.span((-.9, -.05, .8), (.9, .05, 1.9), wood_m), m.prism([(-1.2, 2.05), (1.2, 2.05), (.0, 2.55)], -.25, .25, (.60, .16, .10, 0., .82, 'brick'))
        for x, z, c in ((-.6, 1.55, (.90, .84, .68)), (-.12, 1.35, (.92, .86, .72)), (.35, 1.6, (.88, .80, .60)), (.62, 1.15, (.90, .84, .68)), (-.55, 1.02, (.92, .86, .72))):
            m.span((x - .17, -.075, z - .2), (x + .17, -.05, z + .2), c), m.blob((x, -.08, z + .16), .025, (.8, .1, .1), 0, 0, 8)
            for k in range(3):
                m.span((x - .11, -.08, z + .05 - k * .08), (x + .08, -.074, z + .075 - k * .08), (.25, .2, .15))
        self.put(m, (-2.5, 3.6, 0), .2)
        # Well, market stall, street lanterns, hay bales, barrels and fences (all clear of [-3..3, -3..3]).
        m = Mesh('Village things')
        m.tube((2.9, 4.4, 0), (2.9, 4.4, .75), .72, .72, stone_m, 16), m.tube((2.9, 4.4, .74), (2.9, 4.4, .76), .56, .56, (.03, .08, .14), 16)
        m.tube((2.9, 4.4, .70), (2.9, 4.4, .79), .76, .76, (.52, .48, .44, 0., .84, 'stone'), 16)
        for s in (-1, 1):
            m.span((2.9 + s * .62 - .06, 4.34, .7), (2.9 + s * .62 + .06, 4.46, 1.9), beam)
        m.tube((2.32, 4.4, 1.38), (3.48, 4.4, 1.38), .05, .05, wood_m, 8)
        m.prism([(2.9 - 1., 1.8), (2.9 + 1., 1.8), (2.9, 2.5)], 3.8, 5., (.46, .20, .10, 0., .82, 'brick'))
        # Market stall with striped cloth awning and colourful crates/bottles on the right.
        sx, sy = 5.1, 4.5
        m.span((sx - 1.0, sy - .45, 0), (sx + 1.0, sy + .45, .86), wood_m)
        for dx in (-.92, .92):
            for dy in (-.38, .38):
                m.span((sx + dx - .05, sy + dy - .05, .86), (sx + dx + .05, sy + dy + .05, 2.25), beam)
        for k in range(5):
            ax = sx - 1.0 + k * .40
            m.poly([(ax, sy - .65, 2.02), (ax + .40, sy - .65, 2.02), (ax + .40, sy + .55, 2.38), (ax, sy + .55, 2.38)],
                   [(0, 1, 2, 3), (3, 2, 1, 0)], (.76, .14, .12, 0., .86, ('cloth', False)) if k % 2 == 0 else (.92, .88, .78, 0., .86, ('cloth', False)))
        for cx, col in ((sx - .55, (.82, .22, .14)), (sx, (.20, .62, .24)), (sx + .55, (.88, .66, .14))):
            m.span((cx - .22, sy - .24, .86), (cx + .22, sy + .24, 1.12), beam)
            m.blob((cx, sy, 1.18), (.16, .16, .12), col, cx, .15, 8)
        # Street lantern posts along the winding path.
        for lx, ly in ((-3.8, 1.6), (3.8, 1.2), (-3.9, 9.2), (3.9, 9.6)):
            m.span((lx - .06, ly - .06, 0), (lx + .06, ly + .06, 2.65), beam)
            m.span((lx - .04, ly - .04, 2.55), (lx + (.42 if lx < 0 else -.42), ly + .04, 2.63), beam)
            bx = lx + (.36 if lx < 0 else -.36)
            m.span((bx - .10, ly - .10, 2.25), (bx + .10, ly + .10, 2.52), (1., .78, .36, .85, .3))
            m.span((bx - .14, ly - .14, 2.50), (bx + .14, ly + .14, 2.58), iron_m)
        # Hay bales beside the fence and barrels with iron hoops.
        for hx, hy in ((-6.3, 1.8), (-6.8, 2.5), (6.5, 1.6)):
            m.span((hx - .42, hy - .32, 0), (hx + .42, hy + .32, .52), (.74, .60, .24, 0., .92, 'cloth'))
        for x, y in ((-4.2, 3.4), (-4.75, 3.8), (4.6, 3.3), (-5.2, -1.4), (5., -1.1)):
            m.tube((x, y, 0), (x, y, .42), .26, .32, wood_m, 14), m.tube((x, y, .42), (x, y, .84), .32, .26, wood_m, 14)
            for z in (.16, .64):
                m.tube((x, y, z), (x, y, z + .05), .325, .325, iron_m, 14)
        for s in (-1, 1):
            for k in range(9):
                y = -7 + k * 1.1
                m.span((s * 5.6 - .05, y - .05, 0), (s * 5.6 + .05, y + .05, .85), wood_m)
            for z in (.35, .65):
                m.span((s * 5.6 - .03, -7, z), (s * 5.6 + .03, 1.8, z + .09), wood_m)
        self.put(m)
        m = Mesh('Village trees')
        for x, y, h in ((-7.5, 3.2, 4.6), (7.6, 3.6, 4.2), (-.6, 20, 6), (8.3, 12.5, 5.5), (-7.4, 11, 5.5), (-7.8, -3.4, 5.), (8.2, -3.6, 5.), (1.3, 27, 6.5), (-15, 9, 6), (15, 8, 6)):
            self._tree(m, x, y, h, (.15, .40, .11))
        self.put(m, bevel=0)
        # Windmill on the right, castle on the hill.
        m = Mesh('Mill')
        m.tube((0, 0, 0), (0, 0, 1.4), 2.08, 1.92, stone_m, 12)
        m.tube((0, 0, 1.4), (0, 0, 6.2), 1.90, 1.35, plaster, 12), m.tube((0, 0, 6.2), (0, 0, 7.9), 1.6, .05, (.54, .16, .10, 0., .82, 'brick'), 12), m.span((-.5, -2.05, 0), (.5, -1.6, 1.9), beam)
        self.put(m, (8.5, 21, 0))
        m = Mesh('Sails')
        sail_m = (.88, .84, .74, 0., .86, ('cloth', False))
        for k in range(4):
            a = pi / 2 * k
            u, v = (cos(a), sin(a)), (-sin(a), cos(a))
            for w0, w1, l0, l1, c, y in ((-.06, .06, 0, 3.6, beam, 0.), (.06, .8, .7, 3.5, sail_m, .03)):
                p = [(u[0] * l + v[0] * w, y, u[1] * l + v[1] * w) for l, w in ((l0, w0), (l1, w0), (l1, w1), (l0, w1))]
                m.poly(p + [(a_, b_ - .05, c_) for a_, b_, c_ in p], [(0, 1, 2, 3), (7, 6, 5, 4)], c)
        sails = self.put(m, (8.5, 19.15, 6.), bevel=0)
        self.live.append(lambda t: setattr(sails.rotation_euler, 'y', t * .55))
        m = Mesh('Castle')
        cstone = (.56, .56, .64, 0., .86, ('stone', False, .12))
        for x, w, h in ((-9, 3, 17), (-3.5, 4, 24), (3, 3.4, 20), (8.5, 3, 15)):
            m.span((x - w / 2, 0, 0), (x + w / 2, w, h), cstone), m.span((x - w / 2 - .5, -.5, h), (x + w / 2 + .5, w + .5, h + 1.2), _grow((.56, .56, .64), .85))
            m.poly([(x - w / 2 - .6, -.6, h + 1.2), (x + w / 2 + .6, -.6, h + 1.2), (x + w / 2 + .6, w + .6, h + 1.2), (x - w / 2 - .6, w + .6, h + 1.2), (x, w / 2, h + 7)], [(0, 1, 4), (1, 2, 4), (2, 3, 4), (3, 0, 4)], (.24, .28, .58))
        m.span((-10, .5, 0), (9.5, 3, 10), cstone)
        self.put(m, (-24, 92, 10), .2, shadow=False)
        self._hills([(.18, .40, .13), (.23, .46, .15)], 48, 105, 15, 15)
        self._peaks((.32, .38, .52), (.88, .92, .98), 260, 10, 78)

    def _dungeon(self):
        stone, dark, rune = (.20, .19, .26), (.125, .12, .175), (.16, .75, 1., 2.6)
        m = Mesh('Dungeon floor')
        for i in range(-7, 7):
            for j in range(-10, 7):
                k = self.rng.uniform(.8, 1.15)
                m.span((i * 1.3 + .02, j * 1.3 + .02, -.2), (i * 1.3 + 1.28, j * 1.3 + 1.28, 0.), (*_grow(stone if (i + j) % 2 else dark, k), 0., .86, 'rock'))
        self.put(m, bevel=.025)
        m = Mesh('Dungeon walls')
        for row in range(13):
            for i in range(-7, 8):
                x = i * 1.6 + .8 * (row % 2)
                k = self.rng.uniform(.75, 1.2)
                m.span((x - .78, 9.4 - self.rng.random() * .07, row * .72), (x + .78, 10.4, row * .72 + .7), (*_grow(stone, k), 0., .88, 'rock'))
            for s in (-1, 1):
                for j in range(-9, 7):
                    y, k = j * 1.6 + .8 * (row % 2), self.rng.uniform(.75, 1.2)
                    m.span((s * 8.6 - .5 - self.rng.random() * .05, y - .78, row * .72), (s * 8.6 + .5, y + .78, row * .72 + .7), (*_grow(stone, k), 0., .88, 'rock'))
        self.put(m, bevel=.03)
        m = Mesh('Dungeon pillars')
        torches = []
        for s in (-1, 1):
            for y in (-3.4, 1.6, 6.4):
                x = s * 5.1
                m.span((x - .75, y - .75, 0), (x + .75, y + .75, .5), dark), m.tube((x, y, .5), (x, y, 7.6), .55, .5, _grow(stone, 1.2), 10), m.span((x - .75, y - .75, 7.4), (x + .75, y + .75, 8), dark)
                tx = x - s * .78
                m.span((min(tx, x), y - .05, 2.3), (max(tx, x), y + .05, 2.4), (.06, .06, .07)), m.tube((tx, y, 2.15), (tx, y, 2.6), .06, .13, (.10, .09, .09), 8)
                torches.append((tx, y, 2.66))
        # Steps, throne and the door nobody should open.
        for i in range(3):
            m.span((-3.2 + i * .45, 6. + i * .5, 0), (3.2 - i * .45, 9.4, .25 + i * .25), _grow(dark, 1.25 + .2 * i))
        red, gold = (.50, .03, .05), (.95, .60, .12, .15, .3)
        m.span((-.95, 7.6, .75), (.95, 8.7, 1.35), (.10, .09, .12)), m.span((-.75, 7.5, 1.35), (.75, 8.5, 1.5), red)
        m.span((-1., 8.4, .75), (1., 8.8, 3.9), (.10, .09, .12)), m.span((-.7, 8.3, 1.5), (.7, 8.42, 3.5), red)
        for s in (-1, 1):
            m.span((s * .95 - .16, 7.5, .75), (s * .95 + .16, 8.6, 2.), (.14, .12, .16)), m.tube((s * .9, 8.6, 3.9), (s * 1.15, 8.6, 5.), .16, .02, gold, 8), m.blob((s * .95, 7.6, 2.08), .17, gold, 0, 0, 12)
        m.prism([(-.3, 3.9), (.3, 3.9), (.42, 4.5), (.15, 4.25), (0, 4.7), (-.15, 4.25), (-.42, 4.5)], 8.45, 8.65, gold)
        for s in (-1, 1):
            m.prism([(s * 3.4 - .7, 7.2), (s * 3.4 + .7, 7.2), (s * 3.4 + .7, 3.1), (s * 3.4, 2.4), (s * 3.4 - .7, 3.1)][::1], 9.2, 9.3, red)
            m.prism([(s * 3.4 + .38 * sin(tau * k / 6), 5.2 + .38 * cos(tau * k / 6)) for k in range(6)], 9.14, 9.22, gold)
        m.span((-.5, -14, .0), (.5, 6., .012), red), m.span((-.62, -14, .0), (-.5, 6., .014), gold), m.span((.5, -14, .0), (.62, 6., .014), gold)
        self.put(m)
        # Treasure and a chest.
        m = Mesh('Dungeon treasure')
        for cx, cy, r in ((3., 5., .75), (-3.1, 5.1, .6)):
            m.blob((cx, cy, 0), (r, r * .8, r * .5), (1., .62, .08, .1, .3), cx, .15, 14)
            for _ in range(40):
                a, q = self.rng.random() * tau, r * (.3 + .9 * self.rng.random())
                x, y, z = cx + q * cos(a), cy + q * .8 * sin(a), max(.02, r * .5 * (1 - (q / r) ** 2) + .03)
                m.tube((x, y, z), (x + .01, y - .015, z + .03), .07, .07, (1., .74, .16, .2, .25), 10)
        m.span((2.05, 3.9, 0), (2.95, 4.5, .45), (.36, .18, .08)), m.prism([(2.05 + .9 * k / 8, .47 + .26 * sin(pi * k / 8)) for k in range(9)], 3.9, 4.5, (.42, .21, .09))
        for x in (2.12, 2.5, 2.88):
            m.span((x - .05, 3.87, 0), (x + .05, 4.53, .5), gold)
        m.span((2.4, 3.83, .3), (2.6, 3.88, .52), gold)
        self.put(m)
        m = Mesh('Dungeon runes')
        ring = 2.35
        for k in range(40):
            a, b = tau * k / 40, tau * (k + .8) / 40
            for r0, r1 in ((ring, ring + .05), (ring - .42, ring - .38)):
                m.face([(r0 * cos(a), 1. + r0 * sin(a), .008), (r1 * cos(a), 1. + r1 * sin(a), .008), (r1 * cos(b), 1. + r1 * sin(b), .008), (r0 * cos(b), 1. + r0 * sin(b), .008)], rune)
            if k % 2 == 0:
                x, y, s = (ring - .19) * cos(a), 1. + (ring - .19) * sin(a), .07
                m.face([(x - s, y - s * .4, .009), (x + s * .3, y - s, .009), (x + s, y + s * .4, .009), (x - s * .3, y + s, .009)], rune)
        self.put(m, bevel=0, shadow=False)
        m, pale = Mesh('Flame'), (1., .50, .08, 5.)
        m.blob((0, 0, .12), (.13, .13, .24), pale, 1, .25, 10), m.blob((0, 0, .09), (.075, .075, .16), (1., .86, .42, 7.), 2, .2, 8)
        me = m.bake(self.mat)
        fires = [(self.put(me, at, bevel=0, shadow=False), self.lamp((at[0] * .93, at[1] - .25, at[2] + .3), (1., .50, .18), 230), i) for i, at in enumerate(torches)]
        self.lamp((0, 6.6, 4.6), (.62, .34, 1.), 260, .8), self.lamp((0, 1., .5), (.2, .7, 1.), 26, .6), self.lamp((0, -5, 6.5), (.45, .5, .9), 220, 1.)

        def flicker(t):
            for ob, d, i in fires:
                k = 1 + .16 * sin(t * 11 + i * 2) + .1 * sin(t * 23 + i * 5)
                ob.scale = (1.1 - .15 * k, 1.1 - .15 * k, k)
                d.energy = 230 * k
        self.live.append(flicker)

    def _mat_lava(self, s, b):
        t, at = self._time(s), s.new('TexCoord').outputs['Object']
        x, y, z = s.split(at)
        n = s.noise(s.join(x * .22 + t * .05, y * .22, t * .07), 1.6, 5)
        hot = (n - .42) * 5.
        col = s.ramp(hot.sat(), ((0., (.20, .012, .004)), (.35, (.85, .07, .01)), (.7, (1., .30, .02)), (1., (1., .72, .16))))
        b.inputs['Base Color'].default_value = (0, 0, 0, 1)
        s.put(b.inputs['Emission Color'], col)
        b.inputs['Emission Strength'].default_value = 1.35

    def _obby(self):
        m = Mesh('Obby lava')
        m.face([(-300, -300, 0), (300, -300, 0), (300, 300, 0), (-300, 300, 0)], 'lava')
        self.put(m, (0, 0, -4.), bevel=0)
        tones = OBBY_TONES

        def slab(m, x, y, w, d, top, c, thick=.35):
            m.span((x - w, y - d, top - thick), (x + w, y + d, top), c), m.span((x - w * .96, y - d * .96, top - thick - .5), (x + w * .96, y + d * .96, top - thick), _grow(c, .45))
        m = Mesh('Obby course')
        for spec in obby_slabs():
            slab(m, *spec)
        for i in range(-5, 5):      # a studded pad with a bright rim
            for j in range(-10, 5):
                m.span((i + .03, j + .03, -.01), (i + .97, j + .97, .012), (.30, .66, .96) if (i + j) % 2 else (.40, .74, 1.))
        for x0, x1, y0, y1 in ((-5.05, -4.85, -10, 5.1), (4.85, 5.05, -10, 5.1), (-5.05, 5.05, 4.9, 5.1)):
            m.span((x0, y0, -.02), (x1, y1, .12), (1., .84, .12))
        for i in range(-6, 6):
            for j in range(2):
                m.span((i * .5, 17 + j * .25, 2.2), (i * .5 + .5, 17.25 + j * .25, 2.215), (.04, .04, .05) if (i + j) % 2 else (.96, .96, .95))
        for s in (-1, 1):
            m.tube((s * 2.5, 19, 2.2), (s * 2.5, 19, 6.2), .16, .16, (.96, .96, .95))
            for k in range(7):
                a = k / 7
                m.tube((s * 2.5, 19, 2.4 + a * 3.7), (s * 2.5, 19, 2.65 + a * 3.7), .17, .17, tones[4])
        m.span((-2.9, 18.8, 5.6), (2.9, 19.2, 6.9), (.10, .42, .92))
        for s in (-1, 1):      # tall coloured towers in the distance
            for k in range(5):
                x, y, h = s * (14 + 7 * k), 34 - 4 * k + 5 * (k % 2), 9 + 5 * ((k * 2) % 3)
                for z in range(int(h / 2)):
                    m.span((x - 2, y - 2, -4 + z * 2), (x + 2, y + 2, -2.06 + z * 2), tones[(k + z) % 6])
        self.put(m, bevel=.05)
        words = str(self.words or 'FINISH').upper()[:12]
        self.write(words, (0, 18.76, 6.25), min(.95, 6.4 / max(6, len(words))), (1., 1., 1.), 1.)
        m = Mesh('Obby bar')
        m.tube((0, 0, 0), (0, 0, .9), .2, .2, (.95, .95, .95), 16)
        for k in range(-8, 8):
            m.tube((k * .3, 0, .62), (k * .3 + .3, 0, .62), .13, .13, (1., .12, .08, .5) if k % 2 else (.98, .98, .96), 12)
        bar = self.put(m, (0, 8.6, .2))
        self.live.append(lambda t: setattr(bar.rotation_euler, 'z', t * 2.6))
        m = Mesh('Obby bubble')
        m.blob((0, 0, 0), .3, (1., .42, .04, 2.2), 0, .1, 12)
        me = m.bake(self.mat)
        drops = [(self.put(me, bevel=0, shadow=False), s * self.rng.uniform(5.8, 11), self.rng.uniform(-2, 16), self.rng.random(), self.rng.uniform(1.5, 2.8)) for s in (-1, 1) for _ in range(7)]

        def spit(t):
            for i, (ob, x, y, k, every) in enumerate(drops):
                u = (t / every + k) % 1
                ob.location = x + .6 * u, y, -4.4 + 13 * u * (1 - u)
        self.live.append(spit)


def _preview(argv):
    """blender -b -P src/worlds.py -- OUT.png KIND [hour] [turn] : the empty set, for building. Stories never need this."""
    import bpy
    from math import radians
    out, kind, *rest = argv
    bpy.ops.wm.read_factory_settings(use_empty=True)
    s = bpy.context.scene
    s.render.engine, s.render.resolution_x, s.render.resolution_y = 'BLENDER_EEVEE', 540, 960
    s.eevee.taa_render_samples, s.view_settings.view_transform = 16, 'Khronos PBR Neutral'
    cam = bpy.data.objects.new('Camera', bpy.data.cameras.new('Camera'))
    s.collection.objects.link(cam)
    s.camera = cam
    d = cam.data
    d.sensor_fit, d.sensor_height, d.lens = 'VERTICAL', 24, 40
    Realm(s, {'kind': kind, **({'time': rest[0]} if rest and rest[0] != '-' else {})}).update(1.)
    from light_kit import grade
    grade(s, .6)
    for turn in [float(a) for a in rest[1:]] or [6.]:
        a = radians(turn)
        cam.location = 6.7 * sin(a), -6.7 * cos(a), 1.9
        cam.rotation_euler = radians(85), 0, a
        s.render.filepath = out.replace('.png', f'_{kind}_{turn:.0f}.png')
        bpy.ops.render.render(write_still=True)


if __name__ == '__main__':
    _preview(sys.argv[sys.argv.index('--') + 1:])

"""Cartoon hits, falls and game graphics for story films. The maths half runs without Blender, so sound and tests share it.

A line can carry:
    hit    {"Nora": "flat"} or {"Nora": {"how": "fly", "to": [2, 1], "by": "Gus", "at": 0.4, "bar": 10}}
           how   flat (onto his back), trip (onto his face), fly (tumbles through the air to "to"), launch (up into the sky, gone),
                 squash (flat as paper) or spin (round and round, stays standing)
           by    a person, who winds up and punches, or a prop, which flies in and bounces off. "from" is where the prop starts
           impact  true holds this blow on bold black, white and colour impact frames, when the story has "impact_frames": "big".
                   {"Nora": {"how": "flat", "impact": true}}. Keep it for the biggest hits. With "all" every hit gets them, so leave it out
           at    seconds into the line. Left out, it lands as the words stop, so give the line a "hold" of about 1
           A "two" or "wide" shot then cuts to him on the floor. "camera": "hold" stays wide
    up     ["Nora"]   gets back on his feet. Anyone down stays down until this, and can still talk
    pop    {"Nora": "-99"}   words that jump up over a head. "red", "gold", "blue" or "green" with {"text": "LEVEL UP", "color": "gold"}
    bar    {"Nora": 35}      a health bar over the head, 0 to 100. Set it again to drain it, null takes it away
    aura   {"Gus": "gold"}   powers up in flames: gold, red, blue, purple or green. "" turns it off
    lines  true              speed lines around this shot
"""
from math import atan2, cos, degrees, hypot, pi, radians, sin

HOW = {'flat': .33, 'trip': .33, 'fly': .45, 'launch': .8, 'squash': .1, 'spin': 1.3}      # seconds from the hit to the landing
RISE = .6                 # seconds to get back up
WIND = .2                 # seconds a punch is drawn back before it lands (6 frames at 30 fps)
THROW = .38               # seconds a thrown prop is in the air
COLORS = {'red': (1., .09, .05), 'gold': (1., .66, .06), 'blue': (.10, .45, 1.), 'green': (.16, .85, .22), 'purple': (.55, .14, 1.), 'white': (1., 1., 1.)}
WAIST, THICK = .9, .25    # metres from the feet to the middle of a body, and from the middle to the floor when lying


def spec(what):
    return {'how': what} if isinstance(what, str) else dict(what or {})


def moment(line, start, end, hit):
    """When the blow lands."""
    return start + float(hit['at']) if 'at' in hit else end - float(line.get('hold', .2))


def pop_at(line, start, end, name, what=None):
    """When a pop word appears: its own 'at', on the blow if the same person is hit in this line, or just after the line starts."""
    if isinstance(what, dict) and 'at' in what:
        return start + float(what['at'])
    hits = line.get('hit') or {}
    if name in hits:
        return moment(line, start, end, spec(hits[name]))
    return start + .1


def check(line, cast, props, down, want, inside):
    """Name every hit the kit cannot perform. `down` holds who is on the floor and changes as lines pass."""
    for name in line.get('up') or []:
        want(name in down, f'{name} is not on the floor')
        down.discard(name)
    for name in {*(line.get('move') or {}), *(line.get('snatch') or [])} & down:
        want(False, f'{name} is on the floor. Add "up": ["{name}"] first')
    for name, what in (line.get('hit') or {}).items():
        h = spec(what)
        want(name in cast and h.get('how', 'flat') in HOW, f'hit {name}: how is {", ".join(HOW)}')
        want(name not in down, f'{name} is already on the floor. Add "up" before the next hit')
        want(not h.get('by') or h['by'] in cast | props and h['by'] != name, f'hit {name}: "by" is a person in the cast or a prop')
        want(h.get('by') not in down, f'{h.get("by")} is on the floor and cannot hit anyone')
        to = h.get('to')
        want(not to or isinstance(to, (list, tuple)) and len(to) in (2, 3), f'hit {name}: "to" is [x, y]')
        if to and inside and isinstance(to, (list, tuple)):
            want(abs(to[0]) <= 2.5 and -3 <= to[1] <= 2, f'hit {name}: "to" is outside the room')
        want('at' in h or float(line.get('hold', .2)) >= .6, f'hit {name}: give "at", or a "hold" of at least 0.6 so we see it land')
        if h.get('how', 'flat') not in ('spin', 'launch'):
            down.add(name)
    for name, what in (line.get('pop') or {}).items():
        what = {'text': what} if isinstance(what, str) else what or {}
        want(name in cast and 0 < len(str(what.get('text', ''))) <= 14 and what.get('color', 'red') in COLORS, f'pop {name}: up to 14 letters, color {", ".join(COLORS)}')
    for name, full in (line.get('bar') or {}).items():
        want(name in cast and (full is None or isinstance(full, (int, float)) and 0 <= full <= 100), f'bar {name}: 0 to 100, or null')
    for name, color in (line.get('aura') or {}).items():
        want(name in cast and (not color or color in COLORS), f'aura {name}: use {", ".join(COLORS)}, or "" for off')


def sounds(line, start, end):
    """(seconds, sound) for everything in this module, so nobody has to place them by hand."""
    for what in (line.get('hit') or {}).values():
        h = spec(what)
        how, at = h.get('how', 'flat'), moment(line, start, end, h)
        if h.get('by'):
            yield max(0., at - WIND), 'whoosh'
        yield at, {'squash': 'squish', 'trip': 'bonk'}.get(how, 'punch')
        if how == 'launch':
            yield at + .05, 'whistle'
            yield at + HOW[how] + .1, 'twinkle'
        elif how == 'spin':
            yield at + .1, 'whoosh'
        elif how != 'squash':
            yield at + HOW[how], 'thud'
    if line.get('up'):
        yield start + .1, 'boing'
    hits = line.get('hit') or {}
    for name, what in (line.get('pop') or {}).items():
        gold = isinstance(what, dict) and what.get('color') in ('gold', 'green')
        at = pop_at(line, start, end, name, what)
        yield at + (0. if name in hits or (isinstance(what, dict) and 'at' in what) else .02), 'levelup' if gold else 'pop'
    if any((line.get('aura') or {}).values()):
        yield start, 'charge'


INKED = .375             # seconds an impact frame is held: three drawings of three frames each, long enough to read
CATCH = .45              # seconds the action then takes to catch up with the clock
APART = 2.5              # seconds between two of them. More often is a strobe, not an accent
STOP = .13               # seconds every other blow freezes the film, so the eye gets the contact
RUSH = .25               # seconds the action then takes to catch up. Shorter than any flight that matters
DUST = 1.                # seconds a cloud of dust hangs about
# Relative (dx, dy, dz, radius) lobes forming one billowing multi-lobe dust cloud cluster.
CLOUD_LOBES = (
    (0.00, 0.00, 0.08, 0.85),
    (0.58, 0.16, -0.04, 0.68),
    (-0.54, 0.22, 0.02, 0.64),
    (0.18, -0.52, -0.06, 0.62),
    (-0.24, -0.44, 0.28, 0.56),
    (0.30, 0.34, 0.36, 0.52),
    (-0.32, -0.08, 0.44, 0.48),
)
DUST_TONES = ((.74, .69, .60), (.63, .58, .49), (.82, .78, .70))
CHIP_TONES = ((.38, .33, .27), (.52, .45, .36), (.26, .24, .22))


def chip_arc(u, angle, speed, lift, floor=.03):
    """Ballistic (dx, dy, dz) for a tumbling debris chip over normalized dust time u (0..1)."""
    t = max(0., min(1., u)) * DUST
    z = .08 + lift * t - 4.9 * t * t
    if z < floor:
        t_hit = (lift + (lift * lift + 4 * 4.9 * (.08 - floor)) ** .5) / 9.8
        dt = max(0., t - t_hit)
        vz = max(.35, (lift - 9.8 * t_hit) * -.42)
        z = max(floor, floor + vz * dt - 4.9 * dt * dt)
    reach = speed * (1 - (1 - min(1., u * 1.15)) ** 1.8)
    return cos(angle) * reach, sin(angle) * reach * .78, z


def impacts(story, rows):
    """When the film stops on impact frames. "big" keeps them for hits marked "impact", "all" gives one to every hit that has room."""
    mode, out = story.get('impact_frames') or 'off', []
    if mode == 'off':
        return out
    for start, end, line in rows:
        for what in (line.get('hit') or {}).values():
            h = spec(what)
            at = moment(line, start, end, h)
            if (mode == 'all' or h.get('impact')) and (not out or at - out[-1] >= APART):
                out.append(at)
    return out


def stops(story, rows):
    """When the film freezes for a moment without a drawing: every blow that has no impact frame and is clear of the last freeze."""
    inked, out, span = impacts(story, rows), [], STOP + RUSH
    for at in sorted(moment(line, start, end, spec(what)) for start, end, line in rows for what in (line.get('hit') or {}).values()):
        if all(not a - span < at < a + INKED + CATCH for a in inked) and (not out or at - out[-1] >= span):
            out.append(at)
    return out


def _freezes(inked, plain):
    return [(a, INKED, CATCH) for a in inked] + [(a, STOP, RUSH) for a in plain]


def held(t, at, plain=()):
    """Film time at clock time t, with the blow frozen. `at` are impact frames, `plain` the short stops. Also which drawing is up, or None."""
    for a, still, catch in _freezes(at, plain):
        if a <= t < a + still:
            return a + .03, min(2, int((t - a) / still * 3 + 1e-6)) if still == INKED else None
        if a + still <= t < a + still + catch:
            return a + .03 + (t - a - still) / catch * (still + catch - .03), None
    return t, None


def shown(t, at, plain=()):
    """Clock time when the picture reaches film time t. `held` the other way round, so a sound waits for what it belongs to."""
    for a, still, catch in _freezes(at, plain):
        if a < t < a + still + catch:
            return a + (t > a + .03) * (still + (t - a - .03) / (still + catch - .03) * catch)
    return t


def dust(since):
    """How big and how solid a puff is, from 0 to 1. It swells and thins out. Shrinking reads as a pop."""
    u = min(1., max(0., since / DUST))
    return .7 + .3 * (1 - (1 - u) ** 2), 1 - _ease((u - .25) / .75)


def clear_of(t, start, end, at):
    """When to take a still instead of t, so nobody judges an ink drawing: after the blow, or just before it if the shot ends too soon."""
    for a in at:
        if a <= t < a + INKED + CATCH:
            return min(end, a + INKED + CATCH) if end >= a + INKED else max(start, a - .05)
    return t


def in_play(t, flying, held=(), hidden=()):
    """Props an impact frame must draw: one in the air or bouncing off somebody, and whatever a person in the shot is holding."""
    air = [item for item, throws in flying.items() if any(at - THROW <= t < at + .7 for at, *_ in throws)]
    thrown_away = {item for item, throws in flying.items() if any(t >= at - THROW for at, *_ in throws)}
    owner = {item: name for start, item, name, _ in held if start <= t}
    return air + [item for item, name in owner.items() if name and name not in hidden and item not in thrown_away]


def _ease(u):
    u = min(1., max(0., u))
    return u * u * (3 - 2 * u)


class Fall:
    """One blow and everything after it. Ask for any second in any order."""

    def __init__(self, at, how, here, yaw, to=None, by=None):
        self.at, self.how, self.start, self.yaw0 = at, how, tuple(here[:2]), yaw
        self.land = at + HOW[how]
        self.up = None if how not in ('spin', 'launch') else self.land
        x, y = self.start
        if by and hypot(by[0] - x, by[1] - y) > .05:
            away = (x - by[0], y - by[1])
        else:
            away = (1. if yaw <= 0 else -1., 0.)
        size = hypot(*away)
        away = away[0] / size, away[1] / size
        reach = {'fly': 2.4, 'flat': .45, 'trip': .7}.get(how, 0.)
        if how == 'trip' and not by:
            away = -away[0], -away[1]
        end = tuple(to) if to else (x + away[0] * reach, y + away[1] * reach)
        self.end, self.floor = end[:2], end[2] if len(end) > 2 else 0.
        dx, dy = self.end[0] - x, self.end[1] - y
        if hypot(dx, dy) < .05:
            dx, dy = away
        # He goes backwards from a punch and forwards from a trip, side on to the lens so the shape reads.
        back = -1 if how != 'trip' else 1
        side = 1 if back * dx >= 0 else -1
        self.yaw1 = max(50., min(112., abs(degrees(atan2(back * dx, -back * dy))))) * side
        self.far = hypot(dx, dy)

    def turn(self, k):
        return self.yaw0 + ((self.yaw1 - self.yaw0 + 180) % 360 - 180) * k

    def state(self, t, size=1.):
        """Middle of the body, tip (+ is onto the back), yaw and squash, or None when he is standing normally."""
        if t < self.at or self.up is not None and t >= self.up + (RISE if self.how not in ('spin', 'launch') else 0.):
            return None
        waist, thick = WAIST * size, THICK * size
        u = min(1., (t - self.at) / (self.land - self.at))
        x, y = (a + (b - a) * u for a, b in zip(self.start, self.end))
        after = max(0., t - self.land)
        if self.how == 'spin':
            return dict(at=(*self.start, waist), tip=7 * sin(u * 19) * u * (1 - u) * 4, yaw=self.yaw0 + 1080 * (1 - (1 - u) ** 2), flat=1., loose=.8 * (1 - u) ** .5)
        if self.how == 'launch':
            return dict(at=(*self.start, waist + 15 * u ** 1.6), tip=-25 + 620 * u, yaw=self.turn(_ease(u * 3)), flat=1., loose=1.)
        if self.how == 'squash':
            # Flat on the blow, one wobble, then he stays a pancake.
            flat = 1 - .86 * _ease(u) + .10 * sin(after * 24) * max(0., 1 - after / .5) * (after > 0)
            if self.up is not None and t >= self.up:
                k = (t - self.up) / RISE
                flat = .14 + .86 * (_ease(k * 2.2) + .28 * sin(pi * min(1., k * 2.2)) * (1 - k) + .12 * sin(k * 17) * (1 - k) ** 2)
            return dict(at=(*self.start, waist * flat), tip=0., yaw=self.yaw0, flat=flat, loose=0.)
        side = -1 if self.how == 'trip' else 1
        if self.how == 'fly':
            high = .55 + .28 * self.far
            z = waist + (self.floor + thick - waist) * u + high * 4 * u * (1 - u)
            tip = 450 * (1 - (1 - u) ** 1.25)
        else:
            # Feet leave first, so he hangs for an instant before the floor arrives.
            z = waist + (self.floor + thick - waist) * u ** 2.4 + .22 * sin(pi * u)
            tip = 90 * u ** 1.5
        # One bounce off the floor.
        b = after / .26
        if 0 < b < 1:
            z += (.20 if self.how == 'fly' else .09) * 4 * b * (1 - b)
            tip += 9 * sin(pi * b)
        yaw = self.turn(_ease(u * 3.5))
        if self.up is not None and t >= self.up:
            k = _ease((t - self.up) / RISE)
            z = self.floor + thick + (waist - thick) * k
            tip, yaw = 90 * (1 - k), self.yaw1 + ((self.yaw0 - self.yaw1 + 180) % 360 - 180) * k
            return dict(at=(x, y, z), tip=side * tip, yaw=yaw, flat=1., loose=.3 * (1 - k))
        return dict(at=(x, y, z), tip=side * (tip % 360), yaw=yaw, flat=1., loose=1. if u < 1 else .45)


def feet(state, size=1.):
    """Where the rig's origin goes, so the body turns about its middle and not its heels."""
    x, y, z = state['at']
    if state['flat'] != 1.:
        return x, y, 0.
    w, tip, yaw = WAIST * size, radians(state['tip']), radians(state['yaw'])
    return x + w * sin(tip) * sin(yaw), y - w * sin(tip) * cos(yaw), z - w * cos(tip)


def sprawl(state, flap):
    """Left and right arms of someone in the air or on the floor. Once he lies still the arm nearest the lens drops, or it hides his face."""
    left, right = (118 + flap, 46, 12), (118 - flap, 46, 12)
    if state['loose'] <= .5:
        low = 24 + flap, 30, 14
        left, right = (left, low) if (state['yaw'] + 180) % 360 > 180 else (low, right)
    return left, right


def head(state, size=1.):
    x, y, z = state['at']
    w, tip, yaw = .66 * size, radians(state['tip']), radians(state['yaw'])
    return x - w * sin(tip) * sin(yaw), y + w * sin(tip) * cos(yaw), z + w * cos(tip) * state['flat']


def dizzy_center(state, head_pos, size=1.):
    """Centre of the dizzy stars: above the head when standing, and past the crown when lying down so stars never cover the face."""
    x, y, z = head_pos
    if not state or abs(state.get('tip', 0.)) < 20:
        return x, y, z + .42 * size
    tip, yaw = radians(state['tip']), radians(state['yaw'])
    return x - .34 * size * sin(tip) * sin(yaw), y + .34 * size * sin(tip) * cos(yaw), z + .14 * size


def thrown(t, at, a, b, rest):
    """A prop on its way to somebody's face: in from `a`, hits `b` at `at`, bounces and comes to rest."""
    if t < at:
        u = max(0., 1 - (at - t) / THROW)
        arc = .5 * hypot(b[0] - a[0], b[1] - a[1]) * .5 * u * (1 - u)
        return tuple(p + (q - p) * u for p, q in zip(a, b))[:2] + (a[2] + (b[2] - a[2]) * u + arc,), 540 * u
    u = min(1., (t - at) / .7)
    z = b[2] + (rest[2] - b[2]) * u * u + .8 * u * (1 - u) * 2
    return (b[0] + (rest[0] - b[0]) * u, b[1] + (rest[1] - b[1]) * u, z), 540 + 180 * (1 - (1 - u) ** 2)


# ------------------------------------------------------------ inside Blender
class Effects:
    """Impact stars, dust, dizzy stars, floating words, health bars, flames and speed lines. All of it glows, so no light can lose it."""

    def __init__(self, film):
        self.film, self.b = film, film.b
        self.hits, self.pops, self.bars, self.auras, self.lines, self.made = [], [], {}, {}, [], {}

    # ---- what the story asks for
    def line(self, start, end, line):
        for name, what in (line.get('pop') or {}).items():
            at = pop_at(line, start, end, name, what)
            what = {'text': what} if isinstance(what, str) else what
            self.pops.append((at, name, self._words(str(what['text']), COLORS[what.get('color', 'red')])))
        for name, full in (line.get('bar') or {}).items():
            self.bars.setdefault(name, []).append((start + .1, full))
        for name, color in (line.get('aura') or {}).items():
            self.auras.setdefault(name, []).append((start, color))
        if line.get('lines'):
            self.lines.append((start, end))

    def drain(self, name, at, full):
        self.bars.setdefault(name, []).append((at, full))

    def impact(self, at, where, size=1., star=True):
        """`where(t)` gives the point, because the person may still be moving when the blow lands."""
        self.hits.append((at, where, size, star))

    # ---- parts
    def _mesh(self, name, verts, faces, rgb, glow=1.1, parent=None, rough=.8):
        import bpy
        from stage import material
        me = bpy.data.meshes.new(name)
        me.from_pydata(verts, [], faces)
        me.materials.append(material('FX %.2f %.2f %.2f %.2f %.2f' % (*rgb, glow, rough), rgb, rough, 0, glow))
        ob = self.b.add(name, me, parent=parent)
        ob.visible_shadow = False
        return ob

    def _star(self, points, inner, rgb, glow=1.1, parent=None, z=0.):
        """A flat star in the picture plane. The back half step keeps layers from fighting."""
        ring = [((1. if i % 2 == 0 else inner) * sin(pi * i / points), (1. if i % 2 == 0 else inner) * cos(pi * i / points), z) for i in range(points * 2)]
        return self._mesh('Star', ring + [(0, 0, z)], [(i, (i + 1) % (points * 2), points * 2) for i in range(points * 2)], rgb, glow, parent)

    def _cloud(self, rgb, n=10, m=5):
        """A clustered multi-lobe billowing dust cloud mesh."""
        verts, faces = [], []
        for ox, oy, oz, r in CLOUD_LOBES:
            base = len(verts)
            for j in range(m + 1):
                a = pi * j / m - pi / 2
                for i in range(n):
                    verts.append((ox + r * cos(a) * cos(2 * pi * i / n), oy + r * cos(a) * sin(2 * pi * i / n), oz + r * .82 * sin(a)))
            for j in range(m):
                faces += [(base + j * n + i, base + j * n + (i + 1) % n, base + (j + 1) * n + (i + 1) % n, base + (j + 1) * n + i) for i in range(n)]
        ob = self._mesh('Dust', verts, faces, rgb, .04, rough=.96)
        for p in ob.data.polygons:
            p.use_smooth = True
        self._fades(ob.data.materials[0])
        return ob

    def _chip(self, rgb, variant=0):
        """A small faceted blocky debris chip kicked up by a landing."""
        sx, sy, sz = ((1.15, .82, .62), (.92, 1.18, .55), (.80, .74, 1.05))[variant % 3]
        verts = [(-sx, -sy, -sz), (sx * .9, -sy * 1.05, -sz * .85), (sx * 1.05, sy * .85, -sz), (-sx * .85, sy, -sz * .9),
                 (-sx * .78, -sy * .9, sz), (sx, -sy * .75, sz * .9), (sx * .82, sy * 1.05, sz * .8), (-sx, sy * .8, sz)]
        faces = [(0, 1, 2, 3), (4, 7, 6, 5), (0, 4, 5, 1), (1, 5, 6, 2), (2, 6, 7, 3), (3, 7, 4, 0)]
        ob = self._mesh('Chip', verts, faces, rgb, 0., rough=.9)
        self._fades(ob.data.materials[0])
        return ob

    def _words(self, text, rgb):
        root = self.b.add('Pop words', None)
        size = min(.34, 1.9 / max(4, len(text)))
        for dx, dy, z, c in ((0, 0, .02, rgb), *((.028 * cos(a), .028 * sin(a) - .008, 0., (.01, .01, .02)) for a in (0, .785, 1.571, 2.356, 3.142, 3.927, 4.712, 5.498))):
            ob = self.b.text(text, (dx, dy, z), size, c, root, 1.15 if z else .0)
            ob.rotation_euler = 0, 0, 0
            ob.visible_shadow = False
        return root

    def _bar(self, name):
        if ('bar', name) not in self.made:
            root = self.b.add('Bar ' + name, None)

            def slab(x0, x1, y0, y1, z, rgb, glow):
                return self._mesh('Bar', [(x0, y0, z), (x1, y0, z), (x1, y1, z), (x0, y1, z)], [(0, 1, 2, 3)], rgb, glow, root)
            slab(-.46, .46, -.075, .075, 0., (.01, .01, .02), 0.)
            slab(-.43, .43, -.045, .045, .004, (.16, .03, .03), .6)
            fills = {k: slab(0, .86, -.045, .045, .008, COLORS[k], .9) for k in ('green', 'gold', 'red')}
            for ob in fills.values():
                ob.location.x = -.43
            self.made['bar', name] = root, fills
        return self.made['bar', name]

    def _aura(self, name, color):
        """Two rings of flame tongues, drawn as flat leaves that always face the lens."""
        if ('aura', name, color) not in self.made:
            rgb = COLORS[color]
            pale = tuple(min(1., .45 + .6 * c) for c in rgb)
            root, tongues = self.b.add('Aura ' + name, None), []
            for layer, (n, c, wide, back) in enumerate(((15, rgb, .17, -.34), (13, pale, .10, -.30))):
                for i in range(n):
                    k = i / (n - 1) * 2 - 1
                    leaf = [(-wide, 0, 0), (-wide * .8, .22, 0), (0, 1, 0), (wide * .8, .22, 0), (wide, 0, 0), (0, -.25, 0)]
                    ob = self._mesh('Flame', leaf, [(0, 5, 4, 3, 2, 1)], c, 1.2, root)
                    tongues.append((ob, k, layer, back, i * 1.7 + layer))
            self.made['aura', name, color] = root, tongues
        return self.made['aura', name, color]

    def _face(self, root, at, size, cam, spin=0.):
        root.location, root.rotation_euler, root.scale = at, cam.rotation_euler, (max(1e-4, size),) * 3
        if spin:
            root.rotation_euler.rotate_axis('Z', spin)

    @staticmethod
    def _fades(m):
        """Let each object's own colour set how see-through this material is."""
        nt = m.node_tree
        if not any(n.type == 'OBJECT_INFO' for n in nt.nodes):
            nt.links.new(nt.nodes.new('ShaderNodeObjectInfo').outputs['Alpha'], nt.nodes['Principled BSDF'].inputs['Alpha'])
            m.surface_render_method = 'DITHERED'

    @staticmethod
    def _show(root, on):
        for ob in (root, *root.children_recursive):
            ob.hide_render = not on

    # ---- every frame
    def update(self, t, cam):
        from mathutils import Vector
        film = self.film
        right, up, back = (cam.matrix_basis.to_3x3() @ Vector(v) for v in ((1, 0, 0), (0, 1, 0), (0, 0, 1)))
        # Something drawn over a person moves toward the lens and shrinks to match, so a shoulder never cuts it.
        def near(p, far=.55):
            p = Vector(p)
            return p + (Vector(cam.location) - p).normalized() * far
        for i, (at, where, size, star) in enumerate(self.hits):
            k, live = (t - at) / .2, at - .001 <= t < at + DUST
            if ('hit', i) not in self.made:
                if not live:
                    continue
                root = self.b.add('Impact', None)
                for n, inner, rgb, z, s in ((9, .5, (1., .16, .03), 0., 1.), (9, .5, (1., .72, .05), .01, .76), (9, .5, (1., 1., .9), .02, .46)):
                    self._star(n, inner, rgb, 1.15, root, z).scale = (s, s, 1)
                puffs = [self._cloud(DUST_TONES[n % len(DUST_TONES)]) for n in range(6 if star else 14)]
                chips = [self._chip(CHIP_TONES[n % len(CHIP_TONES)], n) for n in range(4 if star else 12)]
                self.made['hit', i] = root, puffs, chips
            root, puffs, chips = self.made['hit', i]
            self._show(root, live and star and k < 1)
            for ob in (*puffs, *chips):
                ob.hide_render = not live
            if not live:
                continue
            p = where(at)
            if star and k < 1:
                self._face(root, near(p), size * .5 * (.45 + .75 * _ease(k * 3)) * (1 if k < .6 else (1 - k) / .4), cam, .25 * k)
            u, (grow, solid) = (t - at) / DUST, dust(t - at)
            low = Vector((p[0], p[1], max(.06, min(p[2], .12 if not star else p[2]))))
            for n, ob in enumerate(puffs):
                if not star:
                    inner = n < 6
                    ring_n = 6 if inner else 8
                    idx = n if inner else n - 6
                    a = 2 * pi * idx / ring_n + i * 1.1 + (0. if inner else .38)
                    spread = (1 - (1 - u) ** 2.4)
                    run = size * ((.06 + .48 * spread) if inner else (.20 + .82 * spread)) * (.86 + .14 * ((n * 7) % 3))
                    billow = (.16 + .62 * u * (1 + .30 * (n % 2))) if inner else (.08 + .36 * u * (1 + .35 * (n % 2)))
                    ob.location = low + Vector((cos(a) * run, sin(a) * run * .68, billow * size))
                    s = size * ((.29 + .05 * (n % 3)) if inner else (.22 + .04 * (n % 3))) * grow
                    ob.scale = (s * 1.12, s * 1.05, s * (.96 + .22 * u))
                    ob.rotation_euler = .25 * sin(a) + u * .9, u * 1.1 * (1 if n % 2 else -1), a + u * .6
                else:
                    a = 2 * pi * n / len(puffs) + i
                    run = size * (.18 + .55 * (1 - (1 - u) ** 2.5)) * (.8 + .2 * (n % 3))
                    ob.location = low + right * cos(a) * run * .7 + up * sin(a) * run * .7
                    ob.scale = (size * .075 * grow,) * 3
                    ob.rotation_euler = a, u * 2.2, 0
                ob.color = 1, 1, 1, solid
            chip_alpha = 1. - _ease((u - .55) / .45)
            for n, ob in enumerate(chips):
                a = 2 * pi * n / len(chips) + i * 1.7 + .25
                if not star:
                    spd = size * (.80 + .70 * ((n * 5) % 4) / 3)
                    lift = 2.15 + 1.35 * ((n * 3) % 4) / 3
                    dx, dy, dz = chip_arc(u, a, spd, lift)
                    ob.location = Vector((p[0] + dx, p[1] + dy, max(.03, p[2] - .05 + dz)))
                    cs = size * (.048 + .026 * (n % 3))
                else:
                    run = size * (.25 + .85 * (1 - (1 - u) ** 2.2))
                    ob.location = low + right * cos(a) * run * .8 + up * (sin(a) * run * .8 - .45 * u * u)
                    cs = size * .022
                ob.scale = (cs, cs, cs)
                ob.rotation_euler = a + u * 11, u * 14 * (1 if n % 2 else -1), u * 9
                ob.color = 1, 1, 1, chip_alpha
        for name, p in film.players.items():
            dizzy = next((f for f in p.falls if f.how in ('flat', 'trip', 'fly') and f.land + .15 <= t < (f.up or 1e9) + .2 or f.how == 'spin' and f.land - .25 <= t < f.land + 1.1), None)
            if p.falls and ('dizzy', name) not in self.made:
                self.made['dizzy', name] = [self._star(5, .45, COLORS['gold'], 1.25) for _ in range(4)]
            for n, ob in enumerate(self.made.get(('dizzy', name), ())):
                ob.hide_render = not dizzy or name in film.hidden
                if dizzy:
                    a = t * 5 + n * pi / 2
                    size = p.size(t)
                    center = Vector(dizzy_center(p.fallen(t), p.head(t), size))
                    r = (.40 if dizzy.how == 'spin' else .30) * size
                    self._face(ob, center + Vector((r * cos(a), r * sin(a), 0.)), .085 * size, cam, t * 3 + n)
        for at, name, root in self.pops:
            u = (t - at) / 1.25
            live = 0 <= u < 1 and name not in film.hidden
            self._show(root, live)
            if live:
                from stage import spring
                p = film.players[name]
                h = Vector(p.head(t))
                shot = film.shot_at(t)
                grow = {'tight': .58, 'close': .74, 'medium': .9, 'over': .7}.get(shot['shot'], 1. + .12 * max(0., film.high - 2))
                clear = .14 + (max(.32, getattr(p, 'headroom', .32)) * p.size(t) - .18 if not p.fallen(t) else .3 * max(0., p.base - 1))
                self._face(root, near(h + up * ((.30 + .30 * (1 - (1 - min(1., u * 1.6)) ** 2)) * grow + clear)), grow * spring(u * 4.5) * min(1., (1 - u) / .16), cam, .06 * sin(u * 9))
        for name, steps in self.bars.items():
            root, fills = self._bar(name)
            past = [s for s in steps if s[0] <= t]
            full = past[-1][1] if past else None
            live = full is not None and name not in film.hidden and film.players[name].here(t)
            self._show(root, live)
            if live:
                p = film.players[name]
                was = next((s[1] for s in reversed(past[:-1]) if s[1] is not None), full)
                now = was + (full - was) * _ease((t - past[-1][0]) / .45)
                tone = 'green' if now > 50 else 'gold' if now > 22 else 'red'
                for k, ob in fills.items():
                    ob.hide_render = k != tone or now <= 0
                    ob.scale.x = max(1e-4, now / 100)
                jolt = .03 * sin(t * 70) * max(0., 1 - (t - past[-1][0]) / .4) if was != full else 0.
                grow = max(.42, min(1., .18 + .19 * film.high))
                over = (getattr(p, 'headroom', .33 + .3 * max(0., p.base - 1)) * p.size(t) + .08) if not p.fallen(t) else .33 + .3 * max(0., p.base - 1)
                self._face(root, near(Vector(p.head(t)) + right * jolt + up * (over + .09 * grow)), grow, cam)
        for name, steps in self.auras.items():
            now = next((s for s in reversed(steps) if s[0] <= t), None)
            for (kind, who, color), made in [(k, v) for k, v in self.made.items() if k[0] == 'aura' and k[1] == name]:
                self._show(made[0], bool(now) and now[1] == color and name not in film.hidden and film.players[name].here(t))
            if not now or not now[1] or name in film.hidden:
                continue
            root, tongues = self._aura(name, now[1])
            p = film.players[name]
            x, y = p.place(t)[:2]
            size, grow = p.size(t), _ease((t - now[0]) / .3)
            way = Vector((x, y, .9)) - Vector(cam.location)
            root.location = Vector((x, y, 0)) + way.normalized() * .5      # straight behind him as the lens sees it
            root.rotation_euler = cam.rotation_euler
            for ob, k, layer, _, seed in tongues:
                lick = .5 + .5 * sin(t * 13 + seed * 2.3) * sin(t * 7.1 + seed)
                arch = (1 - abs(k) ** 2.2)
                ob.location = k * .80 * size, size * (.06 + 1.18 * arch), .02 * layer
                ob.rotation_euler.z = -k * .62
                tall = size * (.55 + .42 * arch + .45 * lick) * (1 - .3 * layer) * grow
                ob.scale = size * (1.3 - .3 * lick), max(1e-4, tall), 1
        drawn = any(a <= t < b for a, b in self.lines)
        if self.lines and 'lines' not in self.made:
            import random
            pick, root, rays = random.Random(7), self.b.add('Speed lines', None), []
            for i in range(54):
                a = 2 * pi * (i + pick.uniform(-.35, .35)) / 54
                rays.append((self._mesh('Ray', [(.0, 0, 0), (1., -.035, 0), (1., .035, 0)], [(0, 1, 2)], (1., 1., 1.), 1.3, root), a, pick.random()))
            self.made['lines'] = root, rays
        if 'lines' in self.made:
            root, rays = self.made['lines']
            self._show(root, drawn)
            if drawn:
                self._face(root, Vector(cam.location) - back * 1., 1., cam)
                step = int(t * 12)      # redrawn on twos, the way a cartoonist would
                for ob, a, k in rays:
                    jump = (k * 97 + step * .618) % 1
                    inner = .235 + .12 * jump
                    ob.location = inner * .72 * cos(a), inner * 1.25 * sin(a) + .05, 0
                    ob.rotation_euler.z = a + .05 * (jump - .5)
                    ob.scale = .6, .25 + .5 * jump, 1


class Ink:
    """Impact frames: the fighters, what they wear and what hits them as hard black and white drawings in front of a burst of rays.

    Three drawings, each unlike the last. Faces keep their own paint. The set, the crowd and the extras are hidden.
    """

    # burst, outer, lit side of a body, dark side, how much of a body is lit
    DRAWN = (((1, 1, 1), (0, 0, 0), (1, 1, 1), (0, 0, 0), .35), ((0, 0, 0), (1, 1, 1), (.92, .02, .02), (0, 0, 0), .45), ((1., .52, .0), (0, 0, 0), (1., .92, .55), (0, 0, 0), .45))

    def __init__(self, film):
        import bpy
        self.film, self.up, self.was, self.away, self.guests = film, None, [], [], []
        self.coll = bpy.data.collections.new('Ink')
        film.scene.collection.children.link(self.coll)
        me = bpy.data.meshes.new('Burst')
        me.from_pydata([(-1, -1, 0), (1, -1, 0), (1, 1, 0), (-1, 1, 0)], [], [(0, 1, 2, 3)])
        self.back = bpy.data.objects.new('Burst', me)
        self.coll.objects.link(self.back)
        self.coll.hide_render = True
        self.burst, self.body = self._burst(), self._body()
        me.materials.append(self.burst[0])

    @staticmethod
    def _tree(name):
        import bpy
        m = bpy.data.materials.new(name)
        m.use_nodes = True
        nt = m.node_tree
        nt.nodes.clear()
        shine, out = nt.nodes.new('ShaderNodeEmission'), nt.nodes.new('ShaderNodeOutputMaterial')
        nt.links.new(shine.outputs[0], out.inputs[0])
        pick = nt.nodes.new('ShaderNodeMix')
        pick.data_type = 'RGBA'
        nt.links.new(pick.outputs[2], shine.inputs[0])

        def maths(op, a, b=0.):
            n = nt.nodes.new('ShaderNodeMath')
            n.operation = op
            for i, v in enumerate((a, b)):
                if hasattr(v, 'is_output'):
                    nt.links.new(v, n.inputs[i])
                else:
                    n.inputs[i].default_value = v
            return n.outputs[0]
        return m, nt, pick, maths

    def _burst(self):
        m, nt, pick, maths = self._tree('Ink burst')
        window, apart = nt.nodes.new('ShaderNodeTexCoord'), nt.nodes.new('ShaderNodeSeparateXYZ')
        nt.links.new(window.outputs['Window'], apart.inputs[0])
        x, y = maths('SUBTRACT', apart.outputs[0], .5), maths('MULTIPLY', maths('SUBTRACT', apart.outputs[1], .5), 16 / 9)
        angle, far = maths('ARCTAN2', y, x), maths('SQRT', maths('ADD', maths('MULTIPLY', x, x), maths('MULTIPLY', y, y)))
        # Noise read around a circle, so the rays have no seam.
        ring = nt.nodes.new('ShaderNodeCombineXYZ')
        nt.links.new(maths('COSINE', angle), ring.inputs[0]), nt.links.new(maths('SINE', angle), ring.inputs[1])
        noise = nt.nodes.new('ShaderNodeTexNoise')
        noise.inputs['Scale'].default_value, noise.inputs['Detail'].default_value = 7.5, 2.
        nt.links.new(ring.outputs[0], noise.inputs['Vector'])
        wide = maths('SUBTRACT', maths('MULTIPLY', far, .55), .02)      # rays start thin near the blow and widen outward
        nt.links.new(maths('GREATER_THAN', maths('ADD', noise.outputs[0], wide), .66), pick.inputs[0])
        return m, pick, [n for n in nt.nodes if n.type == 'MATH' and n.operation == 'SUBTRACT'][:2], ring

    def _body(self):
        m, nt, pick, maths = self._tree('Ink body')
        shape, way, edge = nt.nodes.new('ShaderNodeNewGeometry'), nt.nodes.new('ShaderNodeVectorMath'), nt.nodes.new('ShaderNodeLayerWeight')
        way.operation = 'DOT_PRODUCT'
        way.inputs[1].default_value = -.55, -.55, .63
        edge.inputs[0].default_value = .5
        nt.links.new(shape.outputs['Normal'], way.inputs[0])
        lit = maths('GREATER_THAN', way.outputs['Value'], .05)
        nt.links.new(maths('MULTIPLY', lit, maths('LESS_THAN', edge.outputs['Facing'], .72)), pick.inputs[0])
        return m, pick, lit.node

    def _slots(self, props, hide=()):
        """Every material slot that turns to ink. Heavy skin eyelids turn to ink too; eyeballs and pupils stay."""
        film, hide, out = self.film, set(hide), []
        for name, p in film.players.items():
            if name in hide:
                continue
            keep = {ob.name for ob in getattr(p.actor, 'loose', ())}
            face = getattr(p.actor, '_face', None)
            worn = [ob for obs in film.costume.get(name, {}).values() for ob in obs]
            for ob in (*film.bodies[name], *worn):
                is_eye = not ob.name.startswith('Lid') and any(o and o.name.startswith(('eye', 'pupil')) for o in (ob, ob.parent))
                if ob.type == 'MESH' and ob.name not in keep and not (face and ob.data is face.mesh) and not is_eye:
                    out += ob.material_slots
        return out + [slot for ob in props for slot in ob.material_slots]

    def _on(self, props, hide=()):
        self.was = [(slot, slot.material) for slot in self._slots(props, hide)]
        for slot, _ in self.was:
            slot.material = self.body[0]
        bystanders = [ob for name in hide for ob in (*self.film.bodies.get(name, ()), *(o for obs in self.film.costume.get(name, {}).values() for o in obs))]
        self.away = [ob for ob in (*self.film.extras, *bystanders) if not ob.hide_render]
        for ob in self.away:
            ob.hide_render = True
        self.guests = list(props)      # their own collection is hidden with the set, so they visit this one
        for ob in self.guests:
            self.coll.objects.link(ob)
        self._sets(True)

    def _off(self):
        for slot, was in self.was:
            slot.material = was
        for ob in self.away:
            ob.hide_render = False
        for ob in self.guests:
            self.coll.objects.unlink(ob)
        self.was, self.away, self.guests = [], [], []
        self._sets(False)

    def show(self, drawing, where, props=(), hide=()):
        """Put up drawing 0, 1 or 2 around a point in the picture, or None to go back to the film. `props` names the ones to draw; `hide` names bystanders to drop."""
        film, view = self.film, self.film.scene.view_settings
        if drawing is None:
            if self.up is not None:
                self._off()
                view.view_transform, view.look, view.exposure, view.use_curve_mapping = self.view
                self.up = None
            return
        if self.up is None:
            self.view = view.view_transform, view.look, view.exposure, view.use_curve_mapping
            self._on([ob for name in props for ob in (film.props[name], *film.props[name].children_recursive)], hide)
            view.look, view.view_transform, view.exposure, view.use_curve_mapping = 'None', 'Standard', 0., False
        self.up = drawing
        back, rays, light, dark, share = self.DRAWN[drawing]
        self.burst[1].inputs[6].default_value, self.burst[1].inputs[7].default_value = (*back, 1), (*rays, 1)
        for n, v in zip(self.burst[2], where):
            n.inputs[1].default_value = v
        self.burst[3].inputs[2].default_value = drawing * 3.7
        self.body[1].inputs[6].default_value, self.body[1].inputs[7].default_value = (*dark, 1), (*light, 1)
        self.body[2].inputs[1].default_value = share
        cam = film.scene.camera
        self.back.matrix_basis = cam.matrix_basis.copy()
        from mathutils import Vector
        self.back.location = cam.matrix_basis @ Vector((0, 0, -40))
        self.back.scale = (40,) * 3

    def _sets(self, away):
        for coll in (self.film.world.coll if self.film.world else None, self.film.b.coll):
            if coll:
                coll.hide_render = away
        self.coll.hide_render = not away


def hold_still(t, falls):
    """Camera knock for the blows and landings so far, as (sideways, up) from 0 to 1."""
    x = z = 0.
    for f in falls:
        for at, k in ((f.at, .7), (f.land, 1. if f.how in ('fly', 'flat', 'trip') else 0.)):
            u = (t - at) / .38
            if 0 <= u < 1:
                x, z = x + k * (1 - u) ** 2 * sin(t * 83), z + k * (1 - u) ** 2 * sin(t * 67 + 1)
    return x, z

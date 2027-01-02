"""Everyone in a story who is not in the main cast: locals, rivals, villains, animals, monsters and sidekicks.

    "creatures": {"Zib": {"design": "angry-chef", "at": [1.6, 1, -30]}}

    design  a model made for this story with `studio.cmd src/designs.py`. `designs.py help` explains how to make one. Every creature needs one
    at      [x, y, yaw], like a person in `cast`          size    height in metres, 0.5 to 6. People are 1.8. Left out, the design decides
    voice   a name from the cast voices, or NPC_Male, NPC_Female      pitch   semitones, -8 (huge) to 8 (tiny). Left out, size decides
    hidden  true keeps it off stage until a line says "appear"

A creature is directed like a person: who, do, face, react, move, hit, pop, bar, aura, grow, vanish, appear and snatch all work on it.
Bodies without arms lunge instead of punching.

A design stands on one of these bodies: person (the main cast's own rig, hands and walk), brute, beast (four legs), serpent,
floater, crawler (eight legs) or blob.
"""
from bisect import bisect_right
from math import cos, pi, radians, sin, tau

BODIES = {
    'person': dict(head=.88, fore=.0, girth=.31, stride=1.05, frame=1.),
    # head height and reach as a share of 1.8 m, half width on the floor, metres per two steps, all at person size
    'humanoid': dict(head=.83, fore=.0, girth=.31, stride=1.05, frame=1.),
    'brute': dict(head=.755, fore=.30, girth=.62, stride=.85, frame=1.15),
    'beast': dict(head=.73, fore=.86, girth=.52, stride=1.1, frame=1.35),
    'serpent': dict(head=.86, fore=.34, girth=.50, stride=1.4, frame=1.1),
    'floater': dict(head=.66, fore=.10, girth=.50, stride=1.4, frame=1.45),
    'crawler': dict(head=.56, fore=.52, girth=.85, stride=.7, frame=1.6),
    'blob': dict(head=.50, fore=.30, girth=.72, stride=1.0, frame=1.9),
}
MOUTHS = ('plain', 'fangs', 'tusks', 'beak', 'none')      # none is for a sculpted bill or snout that opens by itself
PARTS = ('horns', 'antlers', 'spikes', 'wings', 'tail', 'crown', 'cape', 'helmet', 'hair', 'ears', 'antennae', 'armor')
WEAPONS = ('club', 'sword', 'axe', 'hammer', 'staff')
# brow tilt (down toward the nose), brow lift, eye opening, pupil, mouth curve, mouth opening
LOOKS = {
    'neutral': (4, .0, 1., 1., .15, .0), 'deadpan': (0, -.25, .5, 1., .0, .0), 'shock': (-14, .55, 1.3, .55, -.2, .75), 'happy': (-8, .25, .9, 1.15, 1., .35),
    'angry': (26, -.25, .8, .9, -.8, .22), 'crying': (-24, .2, .75, 1.1, -1., .2), 'smug': (12, -.05, .58, 1., .75, .0),
    'terrified': (-22, .5, 1.35, .42, -.6, .55), 'touched': (-16, .2, 1., 1.25, .6, .0),
    'scream': (-20, .35, .12, 1., -.4, 1.),      # eyes squeezed shut, and the mouth does the rest
}


def full(c):
    """A creature with everything its design says, so nobody has to open two files."""
    if not isinstance(c, dict) or not c.get('design'):
        return c
    import designs
    try:
        d = designs.load(c['design'])
    except ValueError:
        return c
    table = lambda v: v if isinstance(v, dict) else {}      # designs.check names the mistake. It must not stop anything else here
    look, face = table(d.get('body')), table(d.get('face'))
    tone = {key: look[part]['color'] for key, part in (('color', 'head'), ('color', 'torso'), ('belly', 'belly'), ('accent', 'trim')) if table(look.get(part)).get('color')}
    return {**{k: d[k] for k in ('size', 'voice', 'pitch') if k in d}, **tone, 'body': d.get('base', 'person'), **face, **c}


def check(story, rooms):
    """Name every creature the kit cannot build."""
    bad, cast = [], story.get('cast') or {}
    kind = (story.get('place') or {}).get('kind')
    made = story.get('creatures') or {}
    if not isinstance(made, dict):
        return ['creatures is {"Name": {"body": ...}}']
    for name, c in made.items():
        def want(ok, text):
            if not ok:
                bad.append(f'creature {name}: {text}')
        if not isinstance(c, dict):
            want(False, 'use {"body": ..., "size": ..., "at": [x, y, yaw]}')
            continue
        if c.get('design'):
            import designs
            try:
                wrong = designs.check(designs.load(c['design']))
            except ValueError as error:
                wrong = [str(error)]
            if wrong:
                bad += [f'creature {name}: {w}' for w in wrong]
                continue
            c = full(c)
        want(name not in cast, 'the same name is already in the cast')
        want(c.get('body') in BODIES, f'body is {", ".join(BODIES)}')
        size = c.get('size', 1.8)
        want(isinstance(size, (int, float)) and .5 <= size <= 6, 'size is 0.5 to 6 metres')
        want(kind not in rooms or not isinstance(size, (int, float)) or size <= 2.4, 'rooms are 3 metres high, so size stops at 2.4 indoors')
        at = c.get('at')
        want(isinstance(at, (list, tuple)) and len(at) in (2, 3) and all(isinstance(v, (int, float)) for v in at), '"at" is [x, y, yaw]')
        want(c.get('mouth', 'plain') in MOUTHS, f'mouth is {", ".join(MOUTHS)}')
        want(isinstance(c.get('eyes', 2), int) and 1 <= c.get('eyes', 2) <= 8, 'eyes is 1 to 8')
        want(set(c.get('parts') or []) <= set(PARTS), f'parts are {", ".join(PARTS)}')
        want(not c.get('hold') or c['hold'] in WEAPONS and c.get('body') in ('humanoid', 'brute'), f'hold is {", ".join(WEAPONS)}, for a humanoid or brute')
        want(isinstance(c.get('pitch', 0), (int, float)) and -8 <= c.get('pitch', 0) <= 8, 'pitch is -8 to 8')
        for key in ('color', 'belly', 'accent'):
            rgb = c.get(key, [0, 0, 0])
            want(isinstance(rgb, (list, tuple)) and len(rgb) == 3 and all(isinstance(v, (int, float)) and 0 <= v <= 1 for v in rgb), f'{key} is [r, g, b] from 0 to 1')
    return bad


def pitch(spec):
    """Semitones for the voice. Big things sound big unless the story says otherwise, because the wrong voice is a joke too."""
    if 'pitch' in spec:
        return float(spec['pitch'])
    size = float(spec.get('size', 1.8))
    return -4. if size >= 3 else -2. if size >= 2.3 else 4. if size <= 1. else 0.


def shifted(wave, semitones):
    """A bigger throat is lower and slower. A smaller one is higher and quicker."""
    import numpy as np
    step = 2 ** (semitones / 12)
    return np.interp(np.arange(0, len(wave) - 1, step), np.arange(len(wave)), wave).astype('float32') if semitones else wave


def voice_of(story, name):
    """(voice name, semitones) for a creature, or None for a person."""
    c = (story.get('creatures') or {}).get(name)
    c = full(c)
    return None if c is None else (c.get('voice') or 'NPC_Male', pitch(c))


def _throat(name):
    """The recorded voice a name ends up with. Any NPC name falls back to one of two, as in cast_voices.resolve_character."""
    key = str(name).strip().casefold()
    if key.startswith('npc_'):
        return 'npc_female' if any(tag in key for tag in ('female', 'shopper', 'student', 'clerk')) else 'npc_male'
    return key


def voice_flaws(story):
    """Speakers a listener could not tell apart, and speakers nobody chose a voice for. People in the cast count too."""
    made, heard, plain = story.get('creatures') or {}, {}, []
    for line in story.get('lines') or []:
        who = line.get('who')
        if not who or not str(line.get('say') or '').strip():
            continue
        c = full(made.get(who))
        if isinstance(c, dict) and not (c.get('voice') or line.get('voice') or 'pitch' in c) and who not in plain:
            plain.append(who)
        try:
            voice, tone = voice_of(story, who) if isinstance(c, dict) else (who, 0.)
        except (TypeError, ValueError):      # designs.check names a pitch or size that is not a number
            continue
        heard.setdefault((_throat(line.get('voice') or voice), tone), {})[who] = None
    out = [f'Nobody chose a voice for {", ".join(plain)}. Set "voice" and "pitch" in the design.'] if plain else []
    for (voice, tone), names in heard.items():
        if len(names) > 1 and any(n in made and n not in plain for n in names):
            out.append(f'{" and ".join(names)} share the voice {voice} at pitch {tone:g}. Give one another "voice", or a "pitch" at least 2 away.')
    return out


def opening(was, face, q, level):
    """How far a mouth is open, 0 to 1, from the look on the face and the loudness of the voice."""
    a, b = LOOKS[was][5], LOOKS[face][5]
    gape = a + (b - a) * q
    return min(1., max(gape, level * .85) + .15 * gape * level)


def lid_cover(cover, wide):
    """Share of an eye covered by a resting heavy lid. Wide-eyed shock and terror snap it open."""
    if wide > 1.:
        return max(0., cover * max(0., 1. - 3. * (wide - 1.)))
    return min(.9, max(0., cover + .5 * (1. - wide)))


def mouth_shape(curve, gape, wide, n=12):
    """Upper and lower lip curves, mouth width, upper-teeth share and tongue height for one expression.

    Positive curve smiles (U-shaped bottom, bright grin teeth). Negative curve arches into a grimace or frown,
    and a mid-negative open mouth pulls inward into a shocked O-gasp so shock never reads as a laugh.
    """
    frown = max(0., -curve)
    o_mix = min(1., max(0., (frown - .05) / .15)) * min(1., max(0., (.45 - frown) / .15)) * min(1., max(0., (gape - .25) / .35))
    span = wide * (1. - .42 * o_mix)
    us = [2 * i / n - 1 for i in range(n + 1)]
    top = [wide * (.20 * curve * (u * u - .45)) + wide * (.05 + .14 * o_mix + .04 * frown) * gape * (1 - u * u) for u in us]
    drop = [wide * (.055 + (.62 - .12 * frown) * gape * (1 - u * u) ** .6 * (1 - .36 * frown * (1 - o_mix) * (1 - u * u)) * (1 if abs(u) < 1 else 0)) * (1 - .55 * u ** 6) for u in us]
    low = [t - d for t, d in zip(top, drop)]
    teeth = min(1., max(0., gape * 3.2 - .25)) * max(0., 1. - o_mix) * (1. if curve >= 0 else .45 if frown >= .5 else 0.)
    tongue = (.42 if curve >= 0 else .22) * min(1., max(0., gape * 3.2 - .25)) * max(0., 1. - .7 * o_mix)
    return us, span, top, low, teeth, tongue


def open_jaws(hinged, talk):
    """Open every sculpted jaw. Each one is (joint, degrees when wide open), and degrees above 0 go down."""
    for joint, much in hinged:
        joint.rotation_euler.x = radians(much * talk)


def _shade(rgb, k):
    return tuple(min(1., max(0., c * k)) for c in rgb)


# ------------------------------------------------------------ inside Blender
class Face:
    """Small parts, and a face made of them that can look, blink, frown and talk."""

    def prepare(self, spec, rgb, trim=None):
        self.spec = spec
        deep = lambda c: tuple(v ** 1.6 for v in c)      # film lights lift every colour, so start deeper and stay vivid
        self.skin = deep(rgb)
        self.belly = deep(spec['belly']) if spec.get('belly') else _shade(self.skin, 1.5)
        self.accent = deep(trim or spec.get('accent') or (.93, .86, .70))
        self.tusk = deep(trim or spec.get('trim') or spec.get('accent') or (.93, .86, .70))
        self.dark = _shade(self.skin, .55)
        self.brows, self.lids, self.pupils, self.mouth, self.loose, self.jaws, self.caps, self.hinged = [], [], [], None, [], [], [], []

    # ---- building blocks
    def joint(self, name, parent=None, at=(0, 0, 0)):
        return self.b.add(name, None, at, parent)

    def box(self, lo, hi, rgb, parent, bevel=.05, **kw):
        return self.b.box(lo, hi, rgb, bevel, parent=parent, rough=kw.pop('rough', .5), **kw)

    def ball(self, at, r, rgb, parent, glow=0., n=20, top=1.):
        """A smooth ellipsoid. `top` under 1 flattens the lower half, for a slime that sits on the floor."""
        import bpy
        from stage import material
        rx, ry, rz = (r,) * 3 if isinstance(r, (int, float)) else r
        m, v, f = n // 2, [], []
        for j in range(m + 1):
            a = pi * j / m - pi / 2
            for i in range(n):
                v.append((rx * cos(a) * cos(tau * i / n), ry * cos(a) * sin(tau * i / n), rz * sin(a) * (top if a < 0 else 1.)))
        for j in range(m):
            f += [(j * n + i, j * n + (i + 1) % n, (j + 1) * n + (i + 1) % n, (j + 1) * n + i) for i in range(n)]
        me = bpy.data.meshes.new('Ball')
        me.from_pydata(v, [], f)
        for p in me.polygons:
            p.use_smooth = True
        me.materials.append(material('B %.3f %.3f %.3f %.1f' % (*rgb, glow), rgb, .38, 0, glow))
        return self.b.add('Ball', me, at, parent)

    def ring(self, at, r, thick, rgb, parent, n=28, k=10):
        import bpy
        from stage import material
        v = [((r + thick * cos(tau * j / k)) * cos(tau * i / n), (r + thick * cos(tau * j / k)) * sin(tau * i / n), thick * sin(tau * j / k)) for i in range(n) for j in range(k)]
        me = bpy.data.meshes.new('Ring')
        me.from_pydata(v, [], [(i * k + j, (i + 1) % n * k + j, (i + 1) % n * k + (j + 1) % k, i * k + (j + 1) % k) for i in range(n) for j in range(k)])
        for p in me.polygons:
            p.use_smooth = True
        me.materials.append(material('B %.3f %.3f %.3f 0.0' % rgb, rgb, .38))
        return self.b.add('Ring', me, at, parent)

    def spike(self, at, r, high, rgb, parent, turn=(0, 0, 0), n=10):
        ob = self.b.round(at, r, high, rgb, .004, parent, n)
        ob.rotation_euler = tuple(radians(a) for a in turn)
        return ob

    def face(self, parent, wide, z, front, tall=None, round_=False, lip=0.):
        """Eyes, brows and a mouth on a front at y = `front`. `wide` is the width the face may use."""
        n, tall = int(self.spec.get('eyes', 2)), tall or wide
        r = wide * (.23 if n == 1 else .17 if n == 2 else .145 if n < 5 else .085)
        self.round = -front if round_ and z == 0. else 0.      # a mouth follows the curve of a round head
        rows = {1: [(0, .18)], 2: [(-.24, .14), (.24, .14)], 3: [(-.335, .10), (.335, .10), (0, .10)] if self.spec.get('row') else [(-.26, .08), (.26, .08), (0, .36)], 4: [(-.17, .06), (.17, .06), (-.38, .22), (.38, .22)]}.get(n)
        if rows is None:
            rows = [((i - (n // 2 - 1) / 2) * .8 / (n // 2), .06) for i in range(n // 2)] + [((i - (n - n // 2 - 1) / 2) * .76 / (n - n // 2), .36) for i in range(n - n // 2)]
        glow = bool(self.spec.get('glow'))
        for i, (u, w) in enumerate(rows):
            x, up = u * wide, z + w * tall
            back = (self.round - max(0., self.round ** 2 - x * x) ** .5) if self.round else .38 * abs(u) ** 2 * wide * 2 if round_ else 0.
            lid = self.joint('eye', parent, (x, front + back, up))
            look, deep = self.spec.get('eye') or {}, lambda key, rgb: tuple(c ** 2.1 for c in look.get(key) or rgb)
            shape, side = look.get('shape', 'round'), (u > 0) - (u < 0)
            w, h = {'round': (1., 1.12), 'almond': (1.45, 1.05), 'tall': (.85, 1.5), 'narrow': (1.25, .62)}[shape]
            sizes, lids_ = look.get('size', 1.), look.get('lid')
            k = float(sizes[i] if isinstance(sizes, (list, tuple)) else sizes)
            lid_val = lids_[i] if isinstance(lids_, (list, tuple)) else lids_
            lid.rotation_euler.y = radians({'almond': -24, 'narrow': 12}.get(shape, 0) * side)
            white = deep('white', (1., .80, .16) if glow else (.97, .96, .94))
            self.ball((0, 0, 0), (r * w * k, r * .40 * k, r * h * k), white, lid, 2.2 if glow else 0., 26)
            self.ball((0, r * .05, 0), (r * w * k * 1.10, r * .36 * k, r * h * k * 1.10), (.012, .012, .016), lid, 0., 26)      # an inked outline
            pupil = self.joint('pupil', lid, (0, -r * .36 * k, 0))
            pupil.rotation_euler.y = -lid.rotation_euler.y
            dot = look.get('pupil', 'round')
            if look.get('iris') and dot != 'none':
                self.ball((0, 0, 0), (r * .66 * k, r * .14, r * .74 * k), deep('iris', (.2, .5, .9)), pupil, .25, 22)
            if dot != 'none':
                wide_, tall_ = {'round': (.42, .50), 'slit': (.15, .68), 'big': (.74, .86)}[dot]
                self.ball((0, -r * .07, 0), (r * wide_ * k, r * .13, r * tall_ * k), (.25, .02, .01) if glow else (.012, .012, .016), pupil, 0., 22)
            if not glow:
                self.ball((-r * .24 * k, -r * .18, r * .30 * k), (r * .15 * k, r * .06, r * .18 * k), (1., 1., 1.), pupil, 1.2, 12)
            self.pupils.append(pupil)
            self.lids.append(lid)
            if lid_val is not None:      # a heavy upper lid, the quickest way to bored, smug or tired
                cap = self.joint('eye lid', lid)
                dome = self.ball((0, 0, 0), (r * w * k * 1.13, r * .66 * k, r * h * k * 1.13), self.skin, cap, 0., 26, .02)
                dome.name = 'Lid'
                self.ball((0, 0, -r * .03), (r * w * k * 1.17, r * .71 * k, r * .065), (.012, .012, .016), cap, 0., 26)      # the lash line follows the eye
                self.caps.append((cap, r * h * k, float(lid_val)))
            if i < (3 if n == 3 else 2) and n > 1 and not (n == 3 and i == 2):      # one giant eye says it all with its lid
                bs = self.spec.get('brow_size', 1.)
                b_val = bs[i] if isinstance(bs, (list, tuple)) else bs
                if b_val is not None:
                    brow_z = up + r * max(1.28, h * k * 1.15)
                    brow = self.joint('brow', parent, (x, front + back - r * .42, brow_z))
                    b_ = float(b_val)
                    self.box((-r * 1.1 * b_, -r * .22, -r * .17 * b_), (r * 1.1 * b_, r * .22, r * .17 * b_), tuple(c ** 2.1 for c in self.spec['brow']) if self.spec.get('brow') else self.dark, brow, .01)
                    self.brows.append((brow, -1 if u > 0 else 1 if u < 0 else 0, brow_z, r))
        self._mouth(parent, wide * (.54 if n != 1 else .46), z - (.20 if self.round else .26) * tall, front - .012 - lip)

    def _mouth(self, parent, wide, z, front):
        """One small mesh that is redrawn on every frame, so it can smile, sneer, gape and talk."""
        import bpy
        from stage import material
        style, self.cells = self.spec.get('mouth', 'plain'), 12
        if style == 'none':
            return
        if style == 'beak':
            self.jaws = [self.joint('beak', parent, (0, front, z + wide * .1)), self.joint('jaw', parent, (0, front, z + wide * .1))]
            for jaw, s in zip(self.jaws, (1, -1)):
                v = [(-wide * .34, 0, 0), (wide * .34, 0, 0), (0, 0, s * wide * .30), (0, -wide * .85, -s * wide * .02 if s > 0 else 0.)]
                me = bpy.data.meshes.new('Beak')
                me.from_pydata(v, [], [(0, 1, 2), (0, 3, 1), (1, 3, 2), (2, 3, 0)])
                me.materials.append(material('Beak', (1., .55, .05), .4))
                self.b.add('Beak', me, parent=jaw)
            return
        n = self.cells
        me = bpy.data.meshes.new('Mouth')
        faces = [(i, i + 1, n + 2 + i, n + 1 + i) for i in range(n)]
        teeth = {'fangs': [(1, 1), (4, -1), (7, -1), (10, 1)], 'tusks': [], 'plain': []}[style]
        self.fang = [(i, s) for i, s in teeth]
        base = 2 * (n + 1)
        faces += [(base + 3 * k, base + 3 * k + 1, base + 3 * k + 2) for k in range(len(self.fang))]
        self.grin = not self.fang      # a row of teeth, and a tongue
        more = base + 3 * len(self.fang)
        for k in range(1 + self.grin):
            at = more + k * 2 * (n + 1)
            faces += [(at + i, at + i + 1, at + n + 2 + i, at + n + 1 + i) for i in range(n)]
        me.from_pydata([(0, 0, 0)] * (more + (1 + self.grin) * 2 * (n + 1)), [], faces)
        me.materials.append(material('Mouth inside', (.045, .006, .012), .6))
        me.materials.append(material('Teeth', (.97, .95, .88), .35))
        me.materials.append(material('Tongue', (.72, .12, .16), .45))
        for p in me.polygons:
            p.material_index = 0 if p.index < n else 1 if p.index < n + len(self.fang) or self.grin and p.index >= 2 * n + len(self.fang) else 2
        self.mouth = self.b.add('Mouth', me, (0, front, z), parent)
        self.loose.append(self.mouth)
        self.wide = wide
        if style == 'tusks':
            for s in (-1, 1):
                self.spike((s * wide * .46, -.02, -wide * .10), wide * .09, wide * .42, self.tusk, self.mouth, (12, s * 8, 0))      # they go where the mouth goes

    def speak(self, curve, gape):
        """Redraw the mouth. curve runs from -1 (frown) to 1 (grin), gape from 0 to 1."""
        if self.spec.get('mouth') == 'beak':
            self.jaws[0].rotation_euler.x, self.jaws[1].rotation_euler.x = radians(-9 * gape), radians(26 * gape)
        if not self.mouth:
            return
        n, w, out = self.cells, self.wide, []
        us, span, tops, lows, teeth, tongue = mouth_shape(curve, gape, w, n)
        out += [(u * span / 2, 0., z) for u, z in zip(us, tops)] + [(u * span / 2, 0., z) for u, z in zip(us, lows)]
        for i, s in self.fang:
            a, b = us[i] * span / 2, us[i + 1] * span / 2
            edge = tops if s > 0 else lows
            z0, z1 = edge[i], edge[i + 1]
            out += [(a, -.006, z0), (b, -.006, z1), ((a + b) / 2, -.012, (z0 + z1) / 2 - s * w * (.24 if s > 0 else .15))]
        room = [max(0., a - b) for a, b in zip(tops, lows)]
        interp = lambda vals, u: vals[min(n, max(0, round((u + 1) * n / 2)))]
        out += [(u * span / 2 * .8, -.003, interp(lows, u * .8) + .004) for u in us] + [(u * span / 2 * .8, -.003, interp(lows, u * .8) + tongue * r * (1 - u * u)) for u, r in zip(us, room)]
        if self.grin:
            out += [(u * span / 2 * .94, -.005, interp(tops, u * .94)) for u in us] + [(u * span / 2 * .94, -.005, interp(tops, u * .94) - teeth * min(.15 * w, .40 * r)) for u, r in zip(us, room)]
        if self.round:
            out = [(x, y + self.round - max(0., self.round ** 2 - x * x) ** .5, z) for x, y, z in out]
        self.mouth.data.vertices.foreach_set('co', [v for p in out for v in p])
        self.mouth.data.update()

    def emote(self, t, offset, was, face, q, level, closed=0.):
        """Eyes, brows and mouth on their way from one look to the next."""
        tilt, lift, wide, pupil, curve, _ = (p + (r - p) * q for p, r in zip(LOOKS[was], LOOKS[face]))
        shut = max(closed, 1 - abs((t + offset) % 3.4 - .12) / .07)      # its own blinks, and one to change the face
        for lid, one in zip(self.lids, self.pupils):
            lid.scale = 1, 1, max(.08, wide * (1 - .92 * shut))
            one.scale = pupil, 1, pupil / max(.3, wide)
        for cap, high, cover in self.caps:
            cap.location.z = high * (1 - 2 * lid_cover(cover, wide))
        for brow, side, z, r in self.brows:
            brow.rotation_euler.y = radians(tilt * side)
            brow.location.z = z + r * (lift + .55 * (wide - 1) - .5 * max(0., 1 - wide))
        talk = opening(was, face, q, level)
        curve *= 1 - (.20 if curve < 0 else .45) * level
        self.speak(curve, talk)
        return round(curve, 3), round(talk, 3)


class Body(Face):
    """The parts and their joints. It stands in for the cast's rig, so the film treats both the same way."""

    def __init__(self, name, spec, scene, design=None, *, plain=False):
        import bpy
        from stage import Builder, weld
        self.spec, self.kind = spec, spec['body']
        self.coll = bpy.data.collections.new('Creature ' + name)
        scene.collection.children.link(self.coll)
        self.b = Builder.__new__(Builder)
        self.b.coll = self.coll
        self.prepare(spec, spec.get('color') or (.18, .55, .24))
        self.parts = set(spec.get('parts') or [])
        self.height, self.stride, self.shoes = 1.8, BODIES[self.kind]['stride'], {'.L': [], '.R': []}
        self.arm = self.joint('root')
        self.body = self.joint('body', self.arm)
        self.arms, self.legs, self.sway, self.wings, self.segments = [], [], [], [], []
        self.grip = None
        getattr(self, '_' + self.kind)()
        self._extras()
        if design:
            import sculpt
            sculpt.cover(self, design, plain=True) if plain else sculpt.cover(self, design)
        weld([ob for ob in self.coll.objects if ob.type == 'MESH' and ob not in self.loose])

    def face(self, parent, wide, z, front, tall=None, round_=False, lip=0.):
        """A design may say how wide and tall its face is, in studs. Left out, it fits the body."""
        stud = 1.8 / 5.75
        size = lambda key, fit: self.spec[key] * stud if self.spec.get(key) else fit
        super().face(parent, size('wide', wide), z, front, size('tall', tall or wide), bool(self.spec.get('round', round_)), lip)

    # ---- bodies, all 1.8 tall and facing -Y
    def _limb(self, x, z, thick, upper, fore, parent, hand=None):
        """One arm: shoulder, elbow and fist."""
        side = 1 if x > 0 else -1
        shoulder = self.joint('shoulder', parent, (x, 0, z))
        t = thick / 2
        self.box((-t, -t, -upper), (t, t, t * .6), self.skin if not hand else hand, shoulder, .04)
        elbow = self.joint('elbow', shoulder, (0, 0, -upper))
        self.box((-t * 1.08, -t * 1.08, -fore), (t * 1.08, t * 1.08, t * .3), self.skin if not hand else hand, elbow, .04)
        self.box((-t * 1.2, -t * 1.2, -fore - thick * .62), (t * 1.2, t * 1.2, -fore + .02), self.belly if not hand else self.skin, elbow, .05)
        fist = self.joint('fist', elbow, (0, 0, -fore - thick * .3))
        self.arms.append((shoulder, elbow, side))
        if side < 0:
            self.grip = fist
        return fist

    def _leg(self, x, y, high, thick, rgb, phase, foot=None):
        hip = self.joint('hip', self.arm, (x, y, high))
        t = thick / 2
        self.box((-t, -t, -high + .02), (t, t, .03), rgb, hip, .035)
        self.box((-t * 1.1, -t * 1.5, -high), (t * 1.1, t * 1.1, -high + .12), foot or self.dark, hip, .03)
        self.legs.append((hip, high, phase))

    def _humanoid(self):
        cloth, plate = self.skin, 'armor' in self.parts
        flesh = self.belly if self.spec.get('belly') else (.80, .55, .36)
        for s in (-1, 1):
            self._leg(s * .17, 0, .64, .30, self.dark, .25 if s > 0 else .75, _shade(self.dark, .5))
        self.box((-.34, -.17, .62), (.34, .17, 1.26), cloth, self.body, .04)
        self.box((-.35, -.18, .64), (.35, .18, .73), self.accent, self.body, .01)
        self.belly, was = flesh, self.belly
        for s in (-1, 1):
            skin, self.skin = self.skin, flesh
            self._limb(s * .46, 1.18, .23, .26, .26, self.body, cloth)
            self.skin = skin
        if plate:
            self.box((-.37, -.22, .84), (.37, .21, 1.28), self.accent, self.body, .05, metal=.6, rough=.3)
            for s in (-1, 1):
                self.ball((s * .46, 0, 1.25), (.20, .20, .15), self.accent, self.body)
        self.head = self.joint('head', self.body, (0, 0, 1.27))
        self.box((-.24, -.22, .0), (.24, .22, .47), flesh, self.head, .09)
        self.face(self.head, .44, .23, -.222)
        self.top, self.headwide, self.headback = .47, .24, .22

    def _brute(self):
        for s in (-1, 1):
            self._leg(s * .28, .05, .44, .34, self.dark, .25 if s > 0 else .75)
        self.box((-.42, -.24, .38), (.42, .30, .80), self.skin, self.body, .10)
        self.box((-.62, -.32, .72), (.62, .34, 1.36), self.skin, self.body, .14)
        self.box((-.34, -.335, .44), (.34, -.2, 1.10), self.belly, self.body, .06)
        for s in (-1, 1):
            self._limb(s * .76, 1.26, .33, .44, .42, self.body)
        if 'armor' in self.parts:
            for s in (-1, 1):
                self.ball((s * .74, .02, 1.34), (.27, .27, .20), self.accent, self.body)
            self.box((-.5, -.37, .98), (.5, -.28, 1.28), self.accent, self.body, .04, metal=.6, rough=.3)
        self.head = self.joint('head', self.body, (0, -.30, 1.14))
        self.box((-.31, -.28, .0), (.31, .24, .54), self.skin, self.head, .11)
        self.box((-.26, -.31, .0), (.26, -.1, .22), self.belly, self.head, .05)
        self.face(self.head, .56, .27, -.318)
        self.top, self.headwide, self.headback = .54, .30, .22

    def _beast(self):
        for i, (x, y) in enumerate(((-.25, -.42), (.25, -.42), (-.25, .52), (.25, .52))):
            self._leg(x, y, .66, .22, self.skin, (.25, .75, .75, .25)[i])
        self.box((-.36, -.66, .56), (.36, .74, 1.16), self.skin, self.body, .14)
        self.box((-.29, -.60, .53), (.29, .66, .7), self.belly, self.body, .05)
        self.box((-.22, -.86, .86), (.22, -.4, 1.34), self.skin, self.body, .09)
        self.head = self.joint('head', self.body, (0, -.80, 1.16))
        self.box((-.29, -.32, -.02), (.29, .22, .48), self.skin, self.head, .09)
        self.box((-.22, -.62, -.04), (.22, -.24, .20), self.belly, self.head, .06)
        for s in (-1, 1):
            self.ball((s * .09, -.625, .14), .025, self.dark, self.head)
        self.face(self.head, .52, .24, -.33)
        # The mouth belongs on the end of the snout.
        if self.mouth:
            self.mouth.location.y, self.mouth.location.z, self.wide = -.632, .065, .34 * (self.spec['wide'] * 1.8 / 5.75 / .52 if self.spec.get('wide') else 1.)
        for jaw in self.jaws:
            jaw.location.y, jaw.location.z, jaw.scale = -.60, .08, (1.3, 1.3, 1.3)
        self.top, self.headwide, self.headback = .48, .27, .2
        if 'tail' not in self.parts:
            self._tail((0, .70, 1.0), 4, .14)

    def _serpent(self):
        for i, (r, z) in enumerate(((.46, .15), (.34, .36), (.20, .53))):
            self.ring((0, .14, z), r, .165 - .012 * i, self.skin if i % 2 == 0 else self.dark, self.arm)
        at, parent = (0, .14, .50), self.body
        for i in range(6):
            r = .21 - .008 * i
            one = self.joint('neck', parent, at if i == 0 else (0, 0, .165))
            self.ball((0, 0, .06), (r, r, .15), self.skin if i % 2 else self.dark, one)
            self.ball((0, -.05, .06), (r * .8, r * .92, .13), self.belly, one)
            self.segments.append(one)
            parent = one
        self.head = self.joint('head', parent, (0, 0, .14))
        self.box((-.27, -.52, -.03), (.27, .14, .30), self.skin, self.head, .12)
        self.face(self.head, .48, .15, -.525, .42)
        self.top, self.headwide, self.headback = .30, .22, .1

    def _floater(self):
        self.head = self.joint('head', self.body, (0, 0, 1.18))
        self.ball((0, 0, 0), .58, self.skin, self.head, n=28)
        self.face(self.head, .84, .0, -.56, .80, True)
        for i in range(6):
            a = tau * i / 6
            parent = self.head
            for k in range(3):
                one = self.joint('tendril', parent, (.30 * cos(a), .30 * sin(a), -.44) if k == 0 else (0, 0, -.19))
                self.ball((0, 0, -.08), (.075 - .016 * k, .075 - .016 * k, .125), self.dark if k % 2 else self.skin, one, n=10)
                self.sway.append((one, .9 * i + .6 * k, 11 + 5 * k))
                parent = one
        self.top, self.headwide, self.headback = .54, .34, .1

    def _crawler(self):
        for i in range(8):
            s, k = (1 if i % 2 else -1), i // 2
            hip = self.joint('hip', self.arm, (s * .34, -.36 + .27 * k, .82))
            hip.rotation_euler.z = radians(-s * (50 - 34 * k))
            up = self.box((0, -.055, -.05), (.62, .055, .06), self.dark, hip, .03)
            up.location, up.rotation_euler = (s * .24, 0, .20), (0, radians(-s * 42), 0)
            low = self.box((-.045, -.045, -1.135), (.045, .045, .06), self.skin, hip, .02)      # long enough to reach the floor
            low.location, low.rotation_euler = (s * .617, 0, -.235), (0, radians(-s * 17), 0)
            self.legs.append((hip, 0., (.25 if (k + (s > 0)) % 2 else .75)))
        self.ball((0, .46, 1.02), (.56, .66, .50), self.skin, self.body, n=24)
        self.ball((0, .62, 1.22), (.34, .36, .33), self.accent, self.body)
        self.ball((0, -.16, .92), (.42, .40, .32), self.dark, self.body)
        self.head = self.joint('head', self.body, (0, -.46, .96))
        self.ball((0, 0, 0), (.38, .32, .32), self.skin, self.head, n=24)
        self.face(self.head, .58, .02, -.30, .52, True)
        self.top, self.headwide, self.headback = .28, .22, .05

    def _blob(self):
        self.ball((0, 0, .46), (.86, .80, 1.02), self.skin, self.body, n=32, top=.45)
        self.ball((.34, -.42, 1.10), (.13, .08, .17), _shade(self.belly, 1.3), self.body)
        self.head = self.joint('head', self.body, (0, 0, .86))
        self.face(self.head, .84, .06, -.72, .70, True, .075)
        self.top, self.headwide, self.headback = .58, .34, .1

    # ---- what the story adds
    def _tail(self, at, n, r):
        parent = self.body
        for k in range(n):
            one = self.joint('tail', parent, at if k == 0 else (0, .26, .0))
            self.ball((0, .12, 0), (r * (1 - .17 * k), .19, r * (1 - .17 * k)), self.skin if k % 2 == 0 else self.dark, one, n=12)
            if k == n - 1:
                self.spike((0, .24, 0), r * .7, .24, self.accent, one, (-90, 0, 0))
            self.sway.append((one, -.7 * k, -12))
            parent = one

    def _extras(self):
        has, h, top, w, back = self.parts, self.head, self.top, self.headwide, self.headback
        if 'horns' in has:
            for s in (-1, 1):
                self.spike((s * w * .78, 0, top - .06), .085, .36, self.accent, h, (0, s * 24, 0))
        if 'antlers' in has:
            for s in (-1, 1):
                self.spike((s * w * .5, .04, top - .05), .05, .50, self.accent, h, (0, s * 28, 0))
                self.spike((s * (w * .5 + .11), .04, top + .15), .035, .24, self.accent, h, (0, s * 66, 0))
                self.spike((s * (w * .5 + .15), .04, top + .24), .03, .20, self.accent, h, (0, -s * 8, 0))
        if 'antennae' in has:
            for s in (-1, 1):
                self.b.round((s * w * .4, 0, top - .03), .02, .30, self.dark, .014, h, 8).rotation_euler = (0, radians(s * 16), 0)
                self.ball((s * (w * .4 + .085), 0, top + .28), .06, self.accent, h, .8)
        if 'ears' in has:
            for s in (-1, 1):
                self.spike((s * w * .8, .02, top - .07), .12, .30, self.skin, h, (0, s * 12, 0), 4)
        if 'crown' in has:
            self.b.round((0, 0, top - .02), w * .86, .11, (1., .68, .08), w * .92, h)
            for i in range(7):
                a = tau * i / 7
                self.spike((w * .84 * sin(a), -w * .84 * cos(a), top + .07), .055, .15, (1., .68, .08), h)
        if 'helmet' in has:
            self.box((-w * 1.12, -back * .6, top * .62), (w * 1.12, back * 1.15, top + .07), self.accent, h, .06, metal=.6, rough=.3)
            self.box((-.03, -back * .7, top + .05), (.03, back * 1.1, top + .22), (.80, .08, .06), h, .02)
        if 'hair' in has:
            tone = self.accent
            self.box((-w * 1.06, -back * .9, top - .07), (w * 1.06, back * 1.12, top + .06), tone, h, .04)
            self.box((-w * 1.05, back * .5, top * .35), (w * 1.05, back * 1.14, top), tone, h, .04)
            for i in range(9):
                k = i / 8 * 2 - 1
                self.spike((k * w * .9, .05 * (i % 2) - .03, top), .10, .34 - .10 * abs(k), tone, h, (-10 + 26 * (i % 2), k * 44, 0), 6)
        if 'spikes' in has:
            spots = {'beast': [((0, y, 1.12), 20) for y in (-.45, -.2, .05, .3, .55)], 'brute': [((0, .28, z), 62) for z in (1.28, 1.06, .84)],
                     'humanoid': [((s * .46, 0, 1.26), 0) for s in (-1, 1)], 'serpent': [], 'floater': [], 'crawler': [((0, y, 1.48), 14) for y in (.3, .5, .7)],
                     'blob': [((.34 * sin(a), .1 + .34 * cos(a), 1.40), 0) for a in (-1.2, -.4, .4, 1.2)]}[self.kind]
            for at, lean in spots:
                self.spike(at, .10, .30, self.accent, self.body, (-lean, 0, 0), 6)
            if self.kind == 'floater':
                for i in range(9):
                    a = tau * i / 9
                    self.spike((.54 * sin(a), .12, .54 * cos(a)), .09, .26, self.accent, h, (0, 360 * i / 9, 0), 6)
            for one in self.segments:
                self.spike((0, .17, .08), .06, .20, self.accent, one, (-70, 0, 0), 6)
        if 'tail' in has:
            at = {'beast': (0, .70, 1.0), 'brute': (0, .28, .55), 'humanoid': (0, .16, .72), 'blob': (0, .66, .3), 'crawler': (0, 1.0, 1.0)}.get(self.kind, (0, .4, .6))
            self._tail(at, 5, .14 if self.kind in ('beast', 'brute') else .09)
        if 'wings' in has:
            z, y, span = {'beast': (1.10, -.05, 1.25), 'brute': (1.24, .32, 1.1), 'humanoid': (1.14, .18, .95), 'blob': (1.0, .5, .8), 'serpent': (1.1, .3, .9)}.get(self.kind, (1.2, .45, .9))
            import bpy
            from stage import material
            for s in (-1, 1):
                wing = self.joint('wing', self.body, (s * .2, y, z))
                v = [(0, 0, 0), (s * span * .45, .10, span * .52), (s * span, .16, span * .30), (s * span * .80, .12, -.10), (s * span * .55, .10, .06), (s * span * .36, .07, -.20), (s * span * .16, .03, -.06)]
                me = bpy.data.meshes.new('Wing')
                me.from_pydata(v, [], [(0, 1, 4), (0, 4, 5), (0, 5, 6), (1, 2, 3), (1, 3, 4)])
                me.materials.append(material('Wing %.2f %.2f %.2f' % self.belly, self.belly, .6))
                self.b.add('Wing', me, parent=wing).modifiers.new('Thick', 'SOLIDIFY').thickness = .025
                self.wings.append((wing, s))
        if 'cape' in has:
            z, y, w2 = {'brute': (1.32, .36, .58), 'beast': (1.2, .0, .34)}.get(self.kind, (1.22, .19, .34))
            cape = self.joint('cape', self.body, (0, y, z))
            tone = self.accent
            self.box((-w2, 0, -z + .12), (w2, .03, 0), tone, cape, .012)
            self.box((-w2 * 1.02, -.02, -.07), (w2 * 1.02, .05, .03), _shade(tone, .7), cape, .01)
            self.sway.append((cape, 0., 9))
        if self.spec.get('hold') and self.grip:
            self._weapon(self.spec['hold'])

    def _weapon(self, kind):
        # It points forward out of the fist when the arm hangs, so it goes up when the arm is raised.
        g, wood, steel = self.joint('weapon', self.grip), (.34, .18, .08), (.74, .78, .84)
        g.rotation_euler.x = radians(90)
        if kind == 'club':
            self.b.round((0, 0, -.16), .045, .40, wood, .07, g, 12)
            self.b.round((0, 0, .22), .07, .48, wood, .15, g, 12)
            for i in range(6):
                a = tau * i / 6
                self.spike((.12 * cos(a), .12 * sin(a), .46 + .09 * (i % 2)), .035, .12, steel, g, (90 * -sin(a), 90 * cos(a), 0), 6)
        elif kind == 'sword':
            self.box((-.03, -.03, -.16), (.03, .03, .08), wood, g, .01)
            self.box((-.15, -.04, .06), (.15, .04, .12), (1., .68, .08), g, .01)
            self.box((-.07, -.016, .12), (.07, .016, .95), steel, g, .012, metal=.7, rough=.2)
            self.spike((0, 0, .94), .072, .16, steel, g, (0, 0, 45), 4)
        elif kind in ('axe', 'hammer', 'staff'):
            self.b.round((0, 0, -.35), .035, 1.25, wood, .035, g, 10)
            if kind == 'hammer':
                self.box((-.28, -.15, .76), (.28, .15, 1.06), steel, g, .04, metal=.6, rough=.3)
            elif kind == 'axe':
                for s in (-1, 1):
                    self.box((min(0, s * .30), -.02, .56), (max(0, s * .30), .02, .92), steel, g, .03, metal=.7, rough=.25)
            else:
                self.ball((0, 0, .98), .13, self.accent if self.spec.get('accent') else (.3, .6, 1.), g, 2.5)

    def world(self, ob):
        """Where a joint is now, without asking Blender to update everything."""
        m = ob.matrix_basis.copy()
        while ob.parent:
            m = ob.parent.matrix_basis @ ob.matrix_parent_inverse @ m
            ob = ob.parent
        return m

    def hand(self, side):
        if self.arms:
            return self.world(next(a for a in self.arms if (a[2] > 0) == (side == 'L'))[1]).translation if side == 'L' else self.world(self.grip).translation
        from mathutils import Vector
        return self.world(self.head) @ Vector((0, -.5, 0))


def make(name, spec, scene, *, plain=False):
    """A creature that takes the same directions as a person."""
    from mathutils import Matrix, Vector
    import slapstick
    from stage import POSES, SNATCH, Player, smooth

    import designs
    design, spec = designs.load(spec['design']) if spec.get('design') else None, full(spec)
    if spec.get('body') == 'person':
        return _person(name, spec, design, plain=plain)

    class Creature(Player):
        def __init__(self):
            self.name, self.actor, self.spec = name, Body(name, spec, scene, design, plain=plain), spec
            kind, self.base = BODIES[spec['body']], float(spec.get('size', 1.8)) / 1.8
            x, y, yaw = (*spec['at'], 0)[:3]
            self.events, self.walks, self.voice = [(-9., {}, 'neutral', None)], [(-9., -8., (x, y), (x, y), yaw, yaw, [(0., x, y, yaw)])], []
            self.offset = sum(map(ord, name)) * .37
            self.sizes, self.scale, self.gone = [(-9., self.base)], Vector((1, 1, 1)), []
            self.stress, self.snatches, self.tucks, self.falls, self.dashes = [], [], [], [], []
            self.head_high, self.fore, self.girth, self.wide = kind['head'], kind['fore'], kind['girth'], 2.4 * kind['girth']
            self.sight, self.close, self.drawn, self.facing = 1.8 * self.base * kind['head'], max(.55, self.base * kind['frame']), (), yaw
            if spec.get('hidden'):
                self.leave(-9.)

        def head(self, t):
            down = self.fallen(t)
            if down:
                return slapstick.head(down, self.size(t))
            x, y, yaw = self.place(t)[:3]
            reach = self.fore * self.size(t)
            return x + sin(radians(yaw)) * reach, y - cos(radians(yaw)) * reach, self.head_high * self.tall(t)

        def middle(self):
            a = self.actor
            return a.world(a.head) @ Vector((0, -.2, a.top * .5 if spec['body'] not in ('floater', 'crawler', 'blob') else .05))

        def pose(self, t, heads):
            a, body = self.actor, self.actor.body
            i = max(0, bisect_right([e[0] for e in self.events], t) - 1)
            seen, now, face = self.events[i][:3]
            was_face, at = self.events[i - 1][2] if i else face, self.begins(i)      # the face is seen first, then the body starts
            x, y, yaw, step, _ = self.place(t)
            size, level = self.size(t), self.level(t)
            value = lambda key: self.part(t, lambda e: e.get(key, 0.), i)
            arm = lambda key: [self.part(t, lambda e: e.get(key, (0, 0, 0))[n], i) for n in range(3)]
            hit, way = self.hit(t)
            left, right = arm('left'), arm('right')
            for one, much in ((left, 9 if way > 0 else 4), (right, 9 if way < 0 else 4)):
                one[0] += much * hit + 2 * sin(t * 1.7 + self.offset)
                one[1] += 5 + 1.5 * sin(t * 1.3 + self.offset)
                one[2] += 10 + 6 * hit
            slap, rock, jolt = self.mirth(t, i)
            right[0] += value('beat') * level + 42 * slap
            right[2] += 20 * slap
            right[1] += value('wag') * sin(t * 13)
            shake = {'terrified': 1., 'scream': .8, 'crying': .5}.get(face, 0.) * sin(t * 41 + self.offset)
            u = smooth((t - seen) / .26)
            before, after = (self._aim(e[3], heads, x, y, yaw) for e in (self.events[max(0, i - 1)], self.events[i]))
            turn, nod = (p + (q - p) * u for p, q in zip(before, after))
            nod += value('down') - 5 * hit + 1.5 * sin(t * 1.2 + self.offset) + 3 * jolt
            # A blow is the whole body going forward, which is all an armless thing has to hit with.
            lunge = self.part(t, lambda e: 1. if e is POSES['punch'] else -.45 if e is POSES['wind_up'] else 0., i)
            hop = value('bob') * .16 * abs(sin(pi * (t - at) / .42)) if now.get('bob') else 0.
            move = smooth(abs(step) * 4)
            soft = spec['body'] in ('blob', 'floater', 'serpent')
            if spec['body'] == 'blob':
                hop += .26 * move * abs(sin(tau * step))
            lean, crouch = value('lean') + 2 * level + 3 * hit + .8 * sin(t + self.offset) + .5 * shake + 7 * rock, value('crouch')
            tip, flat = 0., 1.
            for began, (gx, gy, gz) in self.snatches:
                if began <= t < began + SNATCH + .05:
                    u = min(1., (t - began) / SNATCH)
                    fly = max(0., (u - .2) / .8) ** 1.7
                    x, y, hop, tip = x + (gx - x) * fly, y + (gy - y) * fly, gz * fly / size, 60 * smooth((u - .2) / .45)
                    left, right, face = [130 + 16 * sin(t * 44), 30, 10], [130 - 16 * sin(t * 44), 30, 10], 'terrified'
            down = self.fallen(t)
            if down:
                (x, y, hop), tip, yaw, flat, loose = slapstick.feet(down, size), down['tip'], down['yaw'], down['flat'], down['loose']
                if flat == 1.:
                    flap, m = (34 if loose > .5 else 5) * sin(t * (31 if loose > .5 else 7)), smooth(loose / .4)
                    left, right = ([p * (1 - m) + q * m for p, q in zip(one, q3)] for one, q3 in zip((left, right), slapstick.sprawl(down, flap)))
                    lean, crouch, lunge = lean * (1 - m), 0., 0.
                    turn, nod = (-.62 * ((yaw + 180) % 360 - 180) * m, 0.) if loose <= .5 else (turn, nod)      # the face still acts from the floor
                    step, move = (1.1 * t % 1 if loose > .5 else 0.), float(loose > .5)
            else:
                hop *= size
            root = a.arm
            root.location = x, y, hop
            root.rotation_euler = radians(-tip), 0, radians(yaw)
            wide = 1 + .42 * (1 - flat)
            root.scale = size * wide, size * wide, size * flat
            # Soft things squash when they land and breathe with their whole body.
            s = (.035 * sin(t * 3.1 + self.offset) + .05 * level + .10 * move * cos(2 * tau * step)) if soft else .010 * sin(t * 2.1 + self.offset)
            body.scale = 1 - s * .7, 1 - s * .7, 1 + s - .10 * crouch
            body.location = 0, -.30 * lunge, -.10 * crouch * (not soft) + .05 * move * abs(sin(tau * step)) + (.07 * sin(t * 1.9 + self.offset) if spec['body'] == 'floater' and not down else 0.)
            bend = radians(max(-18., min(20., lean * (.5 if spec['body'] == 'beast' else .8) + 10 * lunge)))
            follow = max(-24., min(24., turn * .32)) if not down else 0.
            body.rotation_euler = bend, radians(3 * move * sin(tau * step)), radians(follow)
            # It folds at the hips, not at the floor.
            waist = 0. if soft else .55
            body.location.y += waist * sin(bend)
            body.location.z += waist * (1 - cos(bend))
            for (shoulder, elbow, side), (reach, spread, curl) in zip(a.arms, (right, left)):
                swing = 26 * move * sin(tau * step) * side * max(0., 1 - abs(reach) / 60)
                shoulder.rotation_euler = (Matrix.Rotation(radians(-reach - swing), 3, 'X') @ Matrix.Rotation(radians(-side * spread), 3, 'Y')).to_euler()
                elbow.rotation_euler.x = radians(-curl)
            for hip, high, phase in a.legs:
                p = (step - phase) % 1
                reach = a.stride / 4 * (4 * p - 1 if p < .5 else 3 - 4 * p) * move
                lift = .12 * move * sin(pi * max(0., 2 * p - 1)) ** 2
                if high:
                    hip.location.z = high + lift
                    hip.rotation_euler.x = reach / high
                else:      # a crawler's legs row
                    hip.location.z, hip.rotation_euler.x = .82 + lift, reach * .5
            for n, one in enumerate(a.segments):
                one.rotation_euler = radians((-9, -4, 3, 7, 7, 4)[n] * (1 + .15 * sin(t * 1.4 + n)) + 9 * lunge), radians(4 * sin(t * 1.9 - .8 * n + self.offset)), 0
            for one, phase, much in a.sway:
                one.rotation_euler = radians(.5 * abs(much) * (sin(t * 1.7 + phase) * .6 + .4 + move)), 0, radians(much * sin(t * 2.6 + phase)) if much < 0 else 0
            for wing, side in a.wings:
                airborne = hop > .05 or spec['body'] == 'floater'
                wing.rotation_euler.y = radians(-side * (22 * sin(t * (15 if airborne else 2.6)) + 6))
            a.head.rotation_euler = (Matrix.Rotation(radians(turn - follow), 3, 'Z') @ Matrix.Rotation(radians(-nod + 2 * level), 3, 'X') @ Matrix.Rotation(radians(value('tilt') + shake), 3, 'Y')).to_euler()
            # ---- face
            shut = self.shut(t)
            drawn = a.emote(t, self.offset, was_face, face, smooth((t - seen) / .14), level, shut)
            open_jaws(a.hinged, drawn[1])
            self.facing = yaw + turn
            self.drawn = face, round(level, 3), *drawn, round(shut, 2)

    return Creature()


def _person(name, spec, design, *, plain=False):
    """Someone new on the cast's own rig, so they walk, act, fall and talk as well as the lead does."""
    from mathutils import Vector
    import sculpt
    from stage import Player, smooth

    class Person(Player):
        def __init__(self):
            self.name, self.actor, self.spec = name, sculpt.figure(name, design, plain=True) if plain else sculpt.figure(name, design), spec
            self.start(spec['at'], float(spec.get('size', 1.8)) / 1.8)
            self.head_high = BODIES['person']['head']
            self.girth, self.wide = max(.31, float(design.get('girth', .31))), max(.74, 2.4 * float(design.get('girth', .31)))
            self.sight, self.close = 1.58 * self.base, max(.55, self.base)
            if spec.get('hidden'):
                self.leave(-9.)

        def pose(self, t, heads):
            super().pose(t, heads)
            a, i = self.actor, max(0, bisect_right([e[0] for e in self.events], t) - 1)
            at, face = self.events[i][0], self.events[i][2]
            down = any(x <= t < x + 1 for x, _ in self.snatches)
            look = self.events[i - 1][2] if i else face, 'terrified' if down else face, smooth((t - at) / .14), self.level(t)
            if a.mask:
                self.drawn = *self.drawn[:4], *a.mask.emote(t, self.offset, *look, self.shut(t))
            open_jaws(a.hinged, opening(*look))
            move = smooth(abs(self.place(t)[3]) * 4)
            for root, much, late, home in a.sway:
                root.rotation_euler = radians(much * (.25 * sin(t * 1.9 + late) + 1.1 * move + .25 * move * sin(t * 9 + late))), 0, radians(.45 * much * sin(t * 1.5 + late))

    return Person()

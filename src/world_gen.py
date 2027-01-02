"""Seeded world around a hero set: sky, clouds, streets, neighbours, hills and a skyline.

Call it from any Blender scene or `<scene>.eevee.py` hook, after the hero set exists:

    from world_gen import World
    world = World(scene, seed=7, place='suburb', time='night', keep=(-12, -30, 12, 30))
    ...
    world.update(t)        # every frame: clouds drift, TVs flicker, a car passes

Z up, metres, road along local Y. `keep` is the hero rectangle (x0, y0, x1, y1) that stays empty.
`surface` is the rectangle where the hero set already has its own road and lawn (defaults to keep).
Use origin, heading and scale when the hero set uses another position, axis or unit.

Preview a seed without an episode:

    studio.cmd src/world_gen.py --place town --time golden --seed 4 --out work/world.jpg
"""
from math import cos, exp, floor, hypot, pi, radians, sin, tau
from pathlib import Path
import random
import sys

PLACES = ('suburb', 'town', 'city', 'country')
TIMES = {
    # Colours are linear RGB. `key` is (direction to light, colour, sun energy).
    'night': dict(haze=250, stops=((.16, .17, .36), (.085, .105, .28), (.032, .048, .17), (.010, .017, .075)),
                  glow=(.30, .17, .13), lit=(.30, .36, .62), shade=(.055, .065, .16), cover=.53,
                  key=((-.35, .8, .5), (.5, .65, 1.), 1.1), disk=((1.5, 1.7, 2.1), .050), stars=1., windows=.58, lamps=1.),
    'dusk': dict(haze=300, stops=((1.05, .42, .25), (.62, .30, .38), (.17, .17, .42), (.045, .07, .24)),
                 glow=(1.3, .48, .14), lit=(1.25, .52, .38), shade=(.20, .15, .32), cover=.50,
                 key=((-.5, .84, .17), (1., .55, .32), 1.5), disk=None, stars=.25, windows=.62, lamps=1.),
    'dawn': dict(haze=300, stops=((.98, .62, .48), (.72, .56, .62), (.30, .42, .72), (.12, .24, .55)),
                 glow=(1.2, .66, .32), lit=(1.3, .88, .74), shade=(.38, .36, .55), cover=.50,
                 key=((.7, .66, .24), (1., .74, .54), 2.2), disk=((3.2, 2.1, 1.3), .024), stars=0., windows=.3, lamps=.6),
    'golden': dict(haze=380, stops=((1.05, .78, .52), (.72, .70, .68), (.26, .47, .82), (.085, .24, .62)),
                   glow=(1.5, .84, .32), lit=(1.5, 1.16, .86), shade=(.50, .46, .60), cover=.50,
                   key=((-.62, .72, .32), (1., .72, .42), 3.), disk=((4., 2.9, 1.6), .024), stars=0., windows=.15, lamps=0.),
    'day': dict(haze=520, stops=((.58, .78, .98), (.30, .58, .95), (.12, .38, .86), (.05, .20, .66)),
                glow=(.28, .24, .16), lit=(1.08, 1.09, 1.10), shade=(.48, .60, .80), cover=.50,
                key=((-.45, .42, .79), (1., .93, .80), 2.55), disk=((4.5, 4.2, 3.6), .022), stars=0., windows=.04, lamps=0.),
    'overcast': dict(haze=260, stops=((.56, .60, .64), (.47, .51, .57), (.36, .40, .47), (.27, .31, .38)),
                     glow=(.05, .05, .05), lit=(.66, .69, .74), shade=(.27, .31, .38), cover=.36,
                     key=((-.3, .3, .9), (.82, .9, 1.), 1.3), disk=None, stars=0., windows=.3, lamps=0.),
}
WALLS = ((.52, .47, .36), (.20, .30, .38), (.42, .22, .19), (.30, .36, .27), (.56, .54, .50), (.33, .27, .36),
         (.58, .40, .24), (.18, .27, .28), (.50, .36, .34), (.40, .43, .47))
ROOFS = ((.06, .065, .09), (.12, .07, .06), (.085, .085, .085), (.05, .08, .085), (.15, .10, .075))
CARS = ((.42, .05, .04), (.05, .12, .28), (.55, .55, .56), (.04, .045, .05), (.10, .24, .17), (.60, .40, .08), (.33, .36, .40))
BINS = ((.03, .12, .06), (.03, .07, .16), (.04, .042, .045), (.12, .07, .04))
CLOTH = ((.55, .12, .10), (.10, .22, .42), (.60, .55, .45), (.12, .32, .22), (.58, .38, .10), (.30, .16, .36))


def smooth(a, b, x):
    q = min(1., max(0., (x - a) / (b - a)))
    return q * q * (3 - 2 * q)


class Road:
    """Centreline that runs straight past the hero set, then bends so houses close the view."""

    def __init__(self, rng, straight, reach):
        self.reach = reach
        self.y0, self.y1 = straight
        self.bends = [(rng.choice((-1, 1)) * rng.uniform(38, 62), rng.uniform(95, 130)) for _ in range(2)]

    def x(self, y):
        past, (size, length) = (y - self.y1, self.bends[0]) if y > self.y1 else (self.y0 - y, self.bends[1])
        return 0. if past <= 0 else size * (past / length) ** 2 / (1 + .35 * past / length)

    def slope(self, y):
        return (self.x(y + .5) - self.x(y - .5))

    def at(self, y, side):
        """Point `side` metres to the right of the centreline, plus the local turn in radians."""
        k = self.slope(y)
        n = hypot(1, k)
        return self.x(y) + side / n, y - side * k / n, -_atan(k)


def _atan(k):
    from math import atan
    return atan(k)


def overlaps(box, x, y, radius):
    return box is not None and box[0] - radius < x < box[2] + radius and box[1] - radius < y < box[3] + radius


def plan(seed, place, keep, *, lot=12.5, setback=6.5, reach=210., verge=3.72, dress=()):
    """Pure layout: what stands where. No Blender, so tests can check it."""
    if place not in PLACES:
        raise ValueError(f'place must be one of {", ".join(PLACES)}')
    rng = random.Random(f'{seed}-{place}')
    straight = (keep[1] - 12, keep[3] + 12) if keep else (-34, 34)
    road = Road(rng, straight, reach)
    items = []

    def put(kind, y, side, turn=0., clear=1., variant=None, **extra):
        x, yy, a = road.at(y, side)
        if (not extra.pop('inside', False) and overlaps(keep, x, yy, clear)) or hypot(x, yy) > reach + 25:
            return False
        items.append(dict(kind=kind, x=x, y=yy, turn=a + turn, variant=rng.randrange(1000) if variant is None else variant,
                          tint=rng.random(), **extra))
        return True

    step = {'suburb': lot, 'town': 9.4, 'city': 12.4, 'country': 46.}[place]
    facing = {1: -pi / 2, -1: pi / 2}
    for s in (-1, 1):
        for direction in (-1, 1):
            i = 0
            side_street = rng.randrange(3, 6)
            while i * step < reach:
                # Measured from the keep edge, so the first new lot continues the hero street's rhythm.
                edge = (keep[3] if direction > 0 else keep[1]) if keep else 0.
                y = edge + direction * (i + .5) * step
                i += 1
                if place != 'country' and i == side_street:
                    put('side_street', y, s * verge, facing[s], 0)
                    continue
                if place == 'suburb' or place == 'country' or (place == 'town' and i > 9):
                    back = setback + (rng.uniform(0, 1.4) if place == 'suburb' else rng.uniform(8, 18) if place == 'country' else 1)
                    if not put('house', y, s * back, facing[s], 4.5, lot=step):
                        continue
                    yard(put, rng, y, s, back, verge, place, facing[s])
                else:
                    put('block' if place == 'city' else 'shop', y, s * (verge + 1.9), facing[s], 3.5, lot=step)
                    shopfront(put, rng, y, s, verge, facing[s])
        # Second and third rows show roofs and windows between the front buildings.
        if place != 'country':
            for row, out in enumerate((34, 58, 84)):
                y = -reach
                while y < reach:
                    y += step * rng.uniform(1., 1.35)
                    put({'suburb': 'house', 'town': 'house', 'city': 'block'}[place], y, s * (out + rng.uniform(-3, 3)),
                        facing[s] + (pi if row == 0 else rng.choice((0, pi))), 5, lot=step, far=True)
                    if rng.random() < (.8 if place != 'city' else .2):
                        put('tree', y + rng.uniform(-6, 6), s * (out - 9 + rng.uniform(-3, 3)), rng.uniform(0, tau), 3)
        y = -reach
        while y < reach:
            y += {'suburb': 11, 'town': 17, 'city': 15, 'country': 15}[place] * rng.uniform(.8, 1.3)
            put('tree', y, s * (verge + 1.25 if place != 'country' else verge + rng.uniform(3, 20)), rng.uniform(0, tau), 2.2,
                street=place in ('town', 'city'))
        gap = 23.
        y = -reach + (0 if s > 0 else gap / 2)
        while y < reach:
            put('lamp' if place != 'country' else 'post', y, s * (verge - .42), facing[s] + pi, .6)
            if s > 0 and place != 'city':
                put('pole', y + 7, s * (verge + .35), facing[s], .6)
            y += gap
        y = -reach
        while place != 'country' and s > 0 and y < reach:
            y += rng.uniform(9, 24) if place == 'suburb' else rng.uniform(6, 11)
            put('car', y, 1.9, 0, 2.6)
    for y, s in dress:
        yard(lambda *a, **k: put(*a, **k, inside=True), rng, y, s, setback, verge, place, facing[s], built=True)
    return dict(road=road, items=items, keep=keep)


def yard(put, rng, y, s, back, verge, place, face, built=False):
    """Signs that somebody lives here. Every lot gets a different handful."""
    if not built:
        put('path', y, s * verge, face, 1, length=back - verge)
    drive = rng.choice((-1, 1)) * 4.4
    if rng.random() < .72 and not built:
        put('drive', y + drive, s * verge, face, 1, length=back - verge + .5)
        if rng.random() < .6 and back - verge > 2:
            put('car', y + drive, s * (back - 1.9), face, 2.4)
    if rng.random() < .85:
        put('bin', y - drive * rng.uniform(.5, .9), s * (verge + .5), face + rng.uniform(-.25, .25), .5)
        if rng.random() < .5:
            put('bin', y - drive * .9 + .8, s * (verge + .52), face + rng.uniform(-.3, .3), .5)
    put('mailbox', y + 1.25, s * (verge + .22), face, .4)
    if rng.random() < .5:
        put('fence', y, s * (verge + .75), face, 1.5)
    for kind, odds, along, out in (('hoop', .16, drive, back - .3), ('bike', .3, rng.uniform(-3, 3), back - 1.2),
                                   ('ball', .25, rng.uniform(-3, 3), back - rng.uniform(1, 2)),
                                   ('chair', .4, rng.uniform(1.6, 2.6), back - .9), ('hedge', .6, 2.8, back - .6),
                                   ('hedge', .6, -2.8, back - .6), ('planter', .5, 1.15, back - .5),
                                   ('leaves', .35, rng.uniform(-3, 3), back - 1.6), ('washing', .35, rng.uniform(5.2, 6.2), back + 4),
                                   ('trampoline', .12, 6, back + 7), ('yard_sign', .14, -1.7, verge + 1)):
        if rng.random() < odds:
            put(kind, y + along, s * out, face + rng.uniform(-.2, .2) * (kind not in ('hoop', 'hedge')), .8)


def shopfront(put, rng, y, s, verge, face):
    out = verge + 1.25
    for kind, odds, along in (('bin', .35, 3.6), ('planter', .5, -3.4), ('planter', .35, 3.1), ('bench', .3, -1.4),
                              ('bags', .3, 4.1), ('bike', .25, 2.2), ('yard_sign', .25, 1.2)):
        if rng.random() < odds:
            put(kind, y + along, s * out, face, .8)


def cloud_spots(rng, amount=1., shapes=6):
    """Every cloud as (shape, bearing, distance, height, turn, size). Each third one is a tower that stands low and fills the sky behind the roofs."""
    count, out = round(26 * amount), []
    for i in range(count):
        a, tower = tau * (i + rng.uniform(-.3, .3)) / count, i % 3 == 0
        out.append((rng.randrange(shapes), a, rng.uniform(430, 640), rng.uniform(38, 66) if tower else rng.uniform(85, 150) + (i % 3) * 62, a + pi / 2 + rng.uniform(-.3, .3),
                    (rng.uniform(1.7, 2.5), 1.6, rng.uniform(2.6, 3.6)) if tower else (rng.uniform(.9, 1.7), 1., rng.uniform(.75, 1.25))))
    return out


# ------------------------------------------------------------------ Blender side
try:
    import bpy
    from mathutils import Matrix, Vector, noise
except ImportError:
    bpy = None


class Ex:
    """Readable shader maths: Ex wraps a float socket, and operators add Math nodes."""

    def __init__(self, nt, socket):
        self.nt, self.s = nt, socket

    def _op(self, op, *args, clamp=False):
        n = self.nt.nodes.new('ShaderNodeMath')
        n.operation, n.use_clamp = op, clamp
        for i, v in enumerate((self, *args)):
            if isinstance(v, Ex):
                self.nt.links.new(v.s, n.inputs[i])
            else:
                n.inputs[i].default_value = v
        return Ex(self.nt, n.outputs[0])

    def __add__(self, o): return self._op('ADD', o)
    def __sub__(self, o): return self._op('SUBTRACT', o)
    def __mul__(self, o): return self._op('MULTIPLY', o)
    def __truediv__(self, o): return self._op('DIVIDE', o)
    def __pow__(self, o): return self._op('POWER', o)
    def __neg__(self): return self._op('MULTIPLY', -1.)
    def __lt__(self, o): return self._op('LESS_THAN', o)
    def __gt__(self, o): return self._op('GREATER_THAN', o)
    __radd__, __rmul__ = __add__, __mul__
    def inv(self): return self * -1. + 1.
    def sat(self): return self._op('ADD', 0., clamp=True)
    def floor(self): return self._op('FLOOR')
    def fract(self): return self._op('FRACT')
    def abs(self): return self._op('ABSOLUTE')
    def max(self, o): return self._op('MAXIMUM', o)
    def exp(self): return self._op('EXPONENT')

    def step(self, a, b):
        n = self.nt.nodes.new('ShaderNodeMapRange')
        n.interpolation_type = 'SMOOTHSTEP'
        self.nt.links.new(self.s, n.inputs[0])
        n.inputs[1].default_value, n.inputs[2].default_value = a, b
        return Ex(self.nt, n.outputs[0])


class Shade:
    """Small node toolkit bound to one tree."""

    def __init__(self, nt):
        self.nt = nt

    def new(self, kind, **props):
        n = self.nt.nodes.new('ShaderNode' + kind)
        for k, v in props.items():
            setattr(n, k, v)
        return n

    def put(self, socket, v):
        if isinstance(v, Ex):
            v = v.s
        if isinstance(v, bpy.types.NodeSocket):
            self.nt.links.new(v, socket)
        elif isinstance(v, (tuple, list)):
            socket.default_value = (*v, 1)[:len(socket.default_value)]
        else:
            socket.default_value = v

    def split(self, vector):
        n = self.new('SeparateXYZ')
        self.put(n.inputs[0], vector)
        return [Ex(self.nt, o) for o in n.outputs]

    def join(self, *xyz):
        n = self.new('CombineXYZ')
        for i, v in enumerate(xyz):
            self.put(n.inputs[i], v)
        return n.outputs[0]

    def mix(self, k, a, b, blend='MIX'):
        n = self.new('Mix', data_type='RGBA', blend_type=blend)
        self.put(n.inputs[0], k)
        self.put(n.inputs[6], a)
        self.put(n.inputs[7], b)
        return n.outputs[2]

    def noise(self, vector, scale, detail=3, rough=.5, w=None):
        n = self.new('TexNoise', noise_dimensions='3D' if w is None else '4D')
        self.put(n.inputs['Vector'], vector)
        if w is not None:
            self.put(n.inputs['W'], w)
        for k, v in (('Scale', scale), ('Detail', detail), ('Roughness', rough)):
            n.inputs[k].default_value = v
        return Ex(self.nt, n.outputs[0])

    def white(self, *xyz):
        n = self.new('TexWhiteNoise', noise_dimensions='3D')
        self.put(n.inputs[0], self.join(*xyz))
        return Ex(self.nt, n.outputs[0])

    def dot(self, vector, direction):
        n = self.new('VectorMath', operation='DOT_PRODUCT')
        self.put(n.inputs[0], vector)
        n.inputs[1].default_value = Vector(direction).normalized()
        return Ex(self.nt, n.outputs['Value'])

    def prop(self, name, kind='OBJECT'):
        n = self.new('Attribute', attribute_type=kind, attribute_name=name)
        return n.outputs['Color'], Ex(self.nt, n.outputs['Fac'])

    def uv(self, name):
        n = self.new('UVMap')
        n.uv_map = name
        return self.split(n.outputs[0])

    def ramp(self, k, stops):
        n = self.new('ValToRGB')
        self.put(n.inputs[0], k)
        e = n.color_ramp.elements
        while len(e) < len(stops):
            e.new(.5)
        for el, (at, c) in zip(e, stops):
            el.position, el.color = at, (*c, 1)
        return n.outputs[0]


class Mesh:
    """Collect faces with a material key and two UV layers, then bake one shared mesh."""

    def __init__(self, name):
        self.name, self.v, self.f, self.m, self.uv, self.cell, self.soft = name, [], [], [], [], [], []
        self.keys, self.n = [], 0

    def face(self, pts, key, uv=None, cell=(0., 0.)):
        self.poly(pts, [tuple(range(len(pts)))], key, [uv] if uv else None, cell)

    def poly(self, verts, faces, key, uvs=None, cell=(0., 0.), soft=False):
        n = len(self.v)
        self.v += [tuple(p) for p in verts]
        if key not in self.keys:
            self.keys.append(key)
        for i, f in enumerate(faces):
            self.f.append(tuple(a + n for a in f))
            self.m.append(self.keys.index(key))
            self.uv.append(uvs[i] if uvs else [(0., 0.)] * len(f))
            self.cell.append(cell)
            self.soft.append(soft)

    def span(self, a, b, key):
        (x0, y0, z0), (x1, y1, z1) = [[f(p, q) for p, q in zip(a, b)] for f in (min, max)]
        v = [(x, y, z) for z in (z0, z1) for x, y in ((x0, y0), (x1, y0), (x1, y1), (x0, y1))]
        self.poly(v, [(3, 2, 1, 0), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)], key)

    def tube(self, a, b, r0, r1, key, n=8):
        a, b = Vector(a), Vector(b)
        q = (b - a).to_track_quat('Z', 'Y')
        v = [c + q @ Vector((r * cos(i * tau / n), r * sin(i * tau / n), 0)) for c, r in ((a, r0), (b, r1)) for i in range(n)]
        self.poly(v, [(i, (i + 1) % n, n + (i + 1) % n, n + i) for i in range(n)], key, soft=True)
        self.poly(v, [tuple(reversed(range(n))), tuple(range(n, 2 * n))], key)

    def blob(self, c, r, key, seed=0., rough=.3, n=12):
        rx, ry, rz = (r, r, r) if isinstance(r, (int, float)) else r
        v, m = [], n // 2
        for j in range(m + 1):
            for i in range(n):
                a = pi * j / m
                p = Vector((sin(a) * cos(i * tau / n), sin(a) * sin(i * tau / n), cos(a)))
                k = 1 + rough * noise.noise(p * 1.9 + Vector((seed, seed * .7, 0)))
                v.append((c[0] + rx * p.x * k, c[1] + ry * p.y * k, c[2] + rz * p.z * k))
        self.poly(v, [(j * n + i, (j + 1) * n + i, (j + 1) * n + (i + 1) % n, j * n + (i + 1) % n)
                      for j in range(m) for i in range(n)], key, soft=True)

    def prism(self, outline, y0, y1, key):
        """Extrude an (x, z) outline along Y."""
        v = [(x, y, z) for y in (y0, y1) for x, z in outline]
        n = len(outline)
        self.poly(v, [tuple(range(n)), tuple(reversed(range(n, 2 * n)))] +
                  [(i, n + i, n + (i + 1) % n, (i + 1) % n) for i in range(n)], key)

    def window(self, c, right, w, h, lit=0., frame='trim', bars=True):
        """Glass pane with frame and sill on a wall. `right` runs along the wall, seen from outside."""
        self.n += 1
        c, u = Vector(c), Vector(right)
        out = u.cross(Vector((0, 0, 1)))
        up = Vector((0, 0, 1))

        def bar(u0, u1, z0, z1, depth):
            pts = [c + u * a + up * z + out * o for o in (-.02, depth) for a, z in ((u0, z0), (u1, z0), (u1, z1), (u0, z1))]
            self.poly(pts, [(4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)], frame)
        for side in (-1, 1):
            bar(side * (w / 2 + .05) - .06, side * (w / 2 + .05) + .06, -h / 2 - .1, h / 2 + .1, .075)
        bar(-w / 2, w / 2, h / 2, h / 2 + .12, .075)
        bar(-w / 2 - .16, w / 2 + .16, -h / 2 - .13, -h / 2, .14)
        if bars:
            bar(-w / 2, w / 2, -.025, .025, .05)
            bar(-.022, .022, -h / 2, h / 2, .045)
        pts = [c + u * a + up * z + out * .02 for a, z in ((-w / 2, -h / 2), (w / 2, -h / 2), (w / 2, h / 2), (-w / 2, h / 2))]
        self.face(pts, 'glass', [(0, 0), (1, 0), (1, 1), (0, 1)], (self.n * .137 + .05, lit))

    def bake(self, mats, bevel=0.):
        me = bpy.data.meshes.new(self.name)
        me.from_pydata(self.v, [], self.f)
        for k in self.keys:
            me.materials.append(mats(k))
        me.polygons.foreach_set('material_index', self.m)
        me.polygons.foreach_set('use_smooth', self.soft)
        pane, cell = me.uv_layers.new(name='pane'), me.uv_layers.new(name='cell')
        pane.data.foreach_set('uv', [x for poly in self.uv for p in poly for x in p])
        cell.data.foreach_set('uv', [x for poly, c in zip(self.uv, self.cell) for _ in poly for x in c])
        me.update()
        if bevel:
            ob = bpy.data.objects.new('bake', me)
            bpy.context.scene.collection.objects.link(ob)
            mod = ob.modifiers.new('Edge', 'BEVEL')
            mod.width, mod.segments, mod.limit_method, mod.harden_normals = bevel, 2, 'ANGLE', True
            done = bpy.data.meshes.new_from_object(ob.evaluated_get(bpy.context.evaluated_depsgraph_get()))
            bpy.data.objects.remove(ob)
            bpy.data.meshes.remove(me)
            done.name = self.name
            return done
        return me


# World material keys mapped to (sculpt surface kind, flat large face eligible for relief).
SET_SURFACE = {
    'road': ('asphalt', True), 'concrete': ('concrete', True), 'kerb': ('concrete', False),
    'brick': ('brick', True), 'masonry': ('brick', True), 'wall': ('plaster', True),
    'wood': ('wood', False), 'rock': ('rock', False),
}


class World:
    def __init__(self, scene, *, seed=1, place='suburb', time='night', keep=None, surface=None, origin=(0, 0, 0), heading=0.,
                 scale=1., ground=0., lawn=.12, road_half=2.8, lot=12.5, setback=6.5, sky=True, light=False, clouds=1.,
                 traffic=None, people=None, lamp_lights=6, dress=(), maps=None, relief=None):
        if time not in TIMES:
            raise ValueError(f'time must be one of {", ".join(TIMES)}')
        import sculpt
        self.scene, self.seed, self.place, self.time = scene, seed, place, time
        self.use_maps = sculpt.DEFAULT_MAPS if maps is None else bool(maps)
        self.use_relief = bool((sculpt.DEFAULT_RELIEF if relief is None else bool(relief)) and self.use_maps)
        self.look, self.scale, self.road_half = TIMES[time], scale, road_half
        self.ground, self.lawn = ground, lawn
        self.keep, self.surface = keep, surface or keep
        self.rng = random.Random(f'world-{seed}')
        self.coll = bpy.data.collections.new('World')
        scene.collection.children.link(self.coll)
        self.root = bpy.data.objects.new('World root', None)
        self.coll.objects.link(self.root)
        self.root.location, self.root.scale = origin, (scale,) * 3
        self.root.rotation_euler.z = radians(heading)
        self.mats, self.meshes, self.movers = {}, {}, []
        self.clock = self._clock()
        self.verge = road_half + .92
        self.pave = self.verge + (1.95 if place in ('town', 'city') else 0)
        self.plan = plan(seed, place, keep, lot=lot, setback=setback, verge=self.verge, dress=dress)
        if scene.camera:
            scene.camera.data.clip_end = max(scene.camera.data.clip_end, 1400 * scale)
        self._surface()
        self._stand()
        self._wires()
        self._far()
        if sky:
            self._sky()
        self._cumulus(clouds)
        if light:
            self._sun()
        self._lamp_lights(lamp_lights)
        # A car through the hero street is a story choice, so a set with a keep must ask for it.
        if (keep is None if traffic is None else traffic) and place != 'country':
            self._traffic()
        self._walkers((1 if self.look['lamps'] else 4) if people is None else people)
        self.update(0.)

    # ---------------------------------------------------------- shared nodes
    def _clock(self):
        """One value drives every animated shader, so update() touches a single socket."""
        g = bpy.data.node_groups.new('World clock', 'ShaderNodeTree')
        g.interface.new_socket('t', in_out='OUTPUT', socket_type='NodeSocketFloat')
        v, out = g.nodes.new('ShaderNodeValue'), g.nodes.new('NodeGroupOutput')
        g.links.new(v.outputs[0], out.inputs[0])
        self._now = v.outputs[0]
        return g

    def _time(self, s):
        n = s.nt.nodes.new('ShaderNodeGroup')
        n.node_tree = self.clock
        return Ex(s.nt, n.outputs[0])

    def _finish(self, s, shader):
        """Aerial perspective: distance fades every surface into the horizon colour."""
        nt = s.nt
        far = Ex(nt, s.new('CameraData').outputs['View Distance'])
        k = (far * (-1. / (self.look['haze'] * self.scale))).exp().inv() * .93
        haze = s.new('Emission')
        a, b = self.look['stops'][:2]
        s.put(haze.inputs[0], tuple((p + q) / 2 for p, q in zip(a, b)))
        haze.inputs[1].default_value = .8
        mix = s.new('MixShader')
        s.put(mix.inputs[0], k)
        nt.links.new(shader.outputs[0], mix.inputs[1])
        nt.links.new(haze.outputs[0], mix.inputs[2])
        nt.links.new(mix.outputs[0], nt.nodes['Material Output'].inputs[0])

    def mat(self, key):
        if key in self.mats:
            return self.mats[key]
        m = self.mats[key] = bpy.data.materials.new('World ' + key)
        m.use_nodes = True
        s = Shade(m.node_tree)
        b = m.node_tree.nodes['Principled BSDF']
        rgb, rough, metal, emit = {
            'trim': ((.62, .62, .62), .55, 0, 0), 'dark': ((.03, .03, .035), .6, .2, 0), 'concrete': ((.34, .34, .35), .85, 0, 0),
            'kerb': ((.48, .48, .48), .8, 0, 0), 'wood': ((.20, .12, .07), .8, 0, 0), 'bark': ((.095, .065, .05), .95, 0, 0),
            'brick': ((.28, .13, .10), .9, 0, 0), 'paint': ((.72, .55, .22), .6, 0, 0), 'tyre': ((.015, .015, .017), .9, 0, 0),
            'metal': ((.35, .36, .38), .35, .8, 0), 'bulb': ((1., .62, .26), .5, 0, 8. * self.look['lamps']),
            'tail': ((.8, .012, .008), .4, 0, 1.3 * self.look['lamps']), 'head': ((1., .9, .7), .3, 0, 12. * self.look['lamps'] + .2),
            'beacon': ((1., .04, .03), .5, 0, 9), 'skin': ((.62, .42, .30), .7, 0, 0), 'denim': ((.05, .075, .14), .85, 0, 0),
            'terracotta': ((.40, .17, .09), .9, 0, 0), 'bag': ((.02, .022, .025), .3, 0, 0), 'roof': ((.1, .1, .1), .85, 0, 0),
            'red': ((.5, .05, .03), .6, 0, 0), 'leaf_litter': ((.34, .15, .04), .95, 0, 0),
        }.get(key, ((.5, .5, .5), .7, 0, 0))
        b.inputs['Base Color'].default_value = (*rgb, 1)
        b.inputs['Roughness'].default_value, b.inputs['Metallic'].default_value = rough, metal
        if emit:
            b.inputs['Emission Color'].default_value = (*rgb, 1)
            b.inputs['Emission Strength'].default_value = emit
        mapped = False
        if key in SET_SURFACE and getattr(self, 'use_maps', False):
            import sculpt
            surf_kind, is_flat = SET_SURFACE[key]
            tint = s.prop('tint')[0] if key in ('wall', 'masonry') else None
            use_rgb = ((.042, .044, .054) if self.time in ('night', 'overcast') else (.072, .072, .076)) if key == 'road' else rgb
            use_rough = (.35 if self.time in ('night', 'overcast') else .80) if key == 'road' else (.9 if key == 'masonry' else rough)
            mapped = sculpt.apply_set_pbr(m.node_tree, b, surf_kind, use_rgb, rough=use_rough, maps=self.use_maps, relief=getattr(self, 'use_relief', False), flat=is_flat, coord='Object', tint_socket=tint)
        custom = None if mapped else getattr(self, '_mat_' + key, None)
        if custom:
            custom(s, b)
        self._finish(s, b)
        return m

    def _near(self, s, a=16., b=60.):
        """1 near the lens, 0 far away. Fine lines fade before they shimmer."""
        return (Ex(s.nt, s.new('CameraData').outputs['View Distance']) * (1 / self.scale)).step(a, b).inv()

    def _mat_wall(self, s, b):
        col, _ = s.prop('tint')
        z = s.split(s.new('TexCoord').outputs['Object'])[2]
        lap = (z / .19).fract()
        near = self._near(s)
        lines = (lap > .88) * near * .6
        grime = (s.noise(s.new('TexCoord').outputs['Object'], .9, 4) - .5) * .5 + z.step(0, 1.1).inv() * .22
        s.put(b.inputs['Base Color'], s.mix((lines + grime).sat(), col, (.035, .035, .04)))
        bump = s.new('Bump')
        s.put(bump.inputs['Height'], lap.inv())
        s.put(bump.inputs['Strength'], near * .6)
        bump.inputs['Distance'].default_value = .03
        s.nt.links.new(bump.outputs[0], b.inputs['Normal'])

    def _mat_masonry(self, s, b):
        col, _ = s.prop('tint')
        x, y, z = s.split(s.new('TexCoord').outputs['Object'])
        tex = s.new('TexBrick')
        s.put(tex.inputs['Vector'], s.join(x + y, z, 0.))
        tex.inputs['Scale'].default_value = 2.1
        for k, v in (('Color1', .0), ('Color2', .45), ('Mortar', 1.)):
            tex.inputs[k].default_value = (v, v, v, 1)
        tone = s.split(tex.outputs['Color'])[0] * self._near(s, 14, 48) * .5
        soot = (s.noise(s.join(x, y, z), .5, 4) - .42) * .6
        s.put(b.inputs['Base Color'], s.mix((tone + soot).sat(), col, (.10, .09, .085)))
        b.inputs['Roughness'].default_value = .9

    def _mat_accent(self, s, b):
        s.put(b.inputs['Base Color'], s.prop('accent')[0])
        b.inputs['Roughness'].default_value = .45

    def _mat_car(self, s, b):
        s.put(b.inputs['Base Color'], s.prop('tint')[0])
        b.inputs['Roughness'].default_value = .28
        b.inputs['Coat Weight'].default_value = .5

    def _mat_roof(self, s, b):
        col, _ = s.prop('roof')
        x, y, z = s.split(s.new('TexCoord').outputs['Object'])
        row = (z / .13).floor()
        tone = s.white((x / .33 + row * .5).floor(), row, (y / 40).floor()) * self._near(s, 20, 70)
        s.put(b.inputs['Base Color'], s.mix(tone * .55, col, (.012, .012, .018)))

    def _mat_glass(self, s, b):
        """Each pane picks its own state: dark, lamp, TV, curtain, or somebody standing there."""
        u, v, _ = s.uv('pane')
        cell, kind, _ = s.uv('cell')
        _, who = s.prop('seed')
        r1, r2, r3 = (s.white(cell * 9.7, who * 37., k) for k in (1., 2., 3.))
        home = kind < .1
        on = ((r1 < self.look['windows']) + (kind > .5)).sat()
        edge = r2 * .16 + .1
        fold = (u * 34.)._op('SINE') * home * .12 + .85
        curtain = ((u < edge) + (u > edge.inv())).sat() * (kind < .1)
        blind = (v > r3 * .55 + .5) * (r2 > .45) * (kind < .1)
        person = (r3 > .93) * home * (((u - .5) / .13 * ((u - .5) / .13) + (v - .66) / .15 * ((v - .66) / .15)) < 1.)
        body = (r3 > .93) * home * ((u - .5).abs() < .23) * (v < .53)
        shelf = (v < .24) * ((u * 3. + r2 * 5).fract() < .7)
        glow = (v * .5 + .6) * (s.noise(s.join(u * 2, v * 2, r1 * 50), 1.5) * .6 + .7)
        glow = glow * (person + body).sat().inv() * (shelf * .6).inv() * fold
        t = self._time(s)
        tv = (r2 > .84) * home
        flick = s.white((t * 5.).floor(), who * 91., 4.) * .55 + .5
        warm = s.mix(r3, (1., .36, .07), (1., .56, .20))
        lamp = s.mix(tv, warm, (.30, .52, 1.))
        lamp = s.mix(((curtain + blind).sat() * .6), lamp, s.mix(r1, (.8, .20, .05), (.8, .42, .17)))
        power = on * glow * ((tv * (flick - 1.)) + 1.)
        s.put(b.inputs['Base Color'], s.mix((curtain + blind).sat() * .85, (.025, .035, .05), s.mix(r1, (.42, .36, .30), (.24, .28, .34))))
        b.inputs['Roughness'].default_value = .09
        s.put(b.inputs['Emission Color'], lamp)
        s.put(b.inputs['Emission Strength'], power * (1.9 if self.look['lamps'] else .9))

    def _mat_tower(self, s, b):
        """Skyline wall: UVs are metres, so one shader lights thousands of offices."""
        u, v, _ = s.uv('pane')
        _, who = s.prop('seed')
        col, _ = s.prop('tint')
        cu, cv = (u / 2.6).floor(), (v / 3.3).floor()
        hole = ((u / 2.6).fract() - .5).abs().step(.36, .40).inv() * ((v / 3.3).fract() - .5).abs().step(.28, .33).inv()
        on = s.white(cu, cv, who * 53.) < (who * .8 + .15) * self.look['windows']
        tone = s.white(cu, cv, who * 53. + 9.)
        s.put(b.inputs['Base Color'], s.mix(hole, col, (.05, .07, .10)))
        s.put(b.inputs['Emission Color'], s.mix(tone, (1., .44, .12), (.62, .74, 1.)))
        s.put(b.inputs['Emission Strength'], hole * on * (tone * .5 + .2) * (1. if self.look['lamps'] else .25))
        b.inputs['Roughness'].default_value = .4

    def _mat_lawn(self, s, b):
        p = s.new('TexCoord').outputs['Object']
        grass = s.mix(s.noise(p, .11, 3), (.022, .075, .035), (.065, .15, .05))
        grass = s.mix(s.noise(p, 2.6, 4) * .7, grass, (.035, .10, .035))
        dry = s.noise(p, .035, 2).step(.52, .68) * (.8 if self.place == 'country' else .35)
        s.put(b.inputs['Base Color'], s.mix(dry, grass, (.22, .19, .07)))
        b.inputs['Roughness'].default_value = .95

    _mat_hill = _mat_lawn

    def _mat_leaf(self, s, b):
        col, _ = s.prop('tint')
        p = s.new('TexCoord').outputs['Object']
        s.put(b.inputs['Base Color'], s.mix(s.noise(p, 3.2, 4), s.mix(.45, col, (.01, .025, .02)), col))
        b.inputs['Roughness'].default_value = .9

    def _mat_road(self, s, b):
        p = s.new('TexCoord').outputs['Object']
        wet = s.noise(p, .8, 3).step(.47, .62)
        rain = self.time in ('night', 'overcast')
        tar = s.mix(s.noise(p, 2.1, 4), *(((.022, .024, .034), (.062, .064, .076)) if rain else ((.060, .060, .064), (.085, .084, .086))))
        patch = s.noise(p, .16, 1).step(.56, .58) * (.5 if rain else .3)
        s.put(b.inputs['Base Color'], s.mix(patch, tar, (.016, .017, .02)))
        s.put(b.inputs['Roughness'], wet * (.4 if rain else .08) + (.12 if rain else .78))

    # -------------------------------------------------------------- placing
    def add(self, mesh, x=0., y=0., z=0., turn=0., size=1., parent=None, **props):
        ob = bpy.data.objects.new(mesh.name, mesh)
        self.coll.objects.link(ob)
        ob.parent = parent or self.root
        ob.location, ob.rotation_euler.z = (x, y, z), turn
        ob.scale = (size,) * 3 if isinstance(size, (int, float)) else size
        for k, v in props.items():
            ob[k] = list(v) if isinstance(v, tuple) else v
        return ob

    def mesh(self, kind, variant=0, bevel=0., **kw):
        key = (kind, variant, *sorted(kw.items()))
        if key not in self.meshes:
            m = Mesh(f'World {kind} {variant}')
            getattr(self, '_make_' + kind)(m, random.Random(f'{self.seed}-{kind}-{variant}'), **kw)
            self.meshes[key] = m.bake(self.mat, bevel)
        return self.meshes[key]

    def _stand(self):
        kinds = dict(house=(9, .02), shop=(7, .02), block=(6, .02), tree=(6, 0), car=(4, .035), bin=(1, .015), mailbox=(1, .01),
                     fence=(3, 0), hoop=(1, .01), bike=(1, 0), ball=(1, 0), chair=(1, .01), hedge=(3, 0), planter=(2, 0),
                     leaves=(2, 0), washing=(3, 0), trampoline=(1, 0), yard_sign=(1, .01), bench=(1, .01), bags=(2, 0),
                     lamp=(1, 0), post=(1, 0), pole=(1, 0))
        leaves = ((.055, .15, .05), (.04, .12, .075), (.09, .16, .04), (.20, .10, .03), (.03, .10, .07))
        for n, it in enumerate(self.plan['items']):
            kind, v, tint = it['kind'], it['variant'], it['tint']
            if kind in ('path', 'drive', 'side_street'):
                self._strip(it)
                continue
            count, bevel = kinds[kind]
            far = it.get('far')
            extra = {}
            if kind in ('shop', 'block'):
                extra['wide'] = it['lot']
            me = self.mesh(kind, v % count, 0. if far else bevel, **extra)
            pick = random.Random(v * 31 + n)
            colour = {'car': CARS, 'tree': leaves[:3] if tint < .8 else leaves, 'hedge': leaves[:3]}.get(kind, WALLS)
            tint_rgb = tuple(c * pick.uniform(.8, 1.15) for c in pick.choice(colour))
            size = pick.uniform(.82, 1.25) * (.8 if it.get('street') else 1) if kind == 'tree' else 1.
            z = self.ground if kind == 'car' and abs(it['x'] - self.plan['road'].x(it['y'])) < self.road_half else self.lawn
            self.add(me, it['x'], it['y'], z, it['turn'], size, tint=tint_rgb, seed=pick.random(),
                     roof=pick.choice(ROOFS), accent=pick.choice(BINS if kind == 'bin' else CLOTH))

    def _strip(self, it):
        width = {'path': 1.3, 'drive': 2.9, 'side_street': 5.4}[it['kind']]
        length = it.get('length', 120.)
        key = ('strip', it['kind'], round(length, 1))
        if key not in self.meshes:
            m = Mesh('World ' + it['kind'])
            if it['kind'] == 'side_street':
                m.span((-width / 2 - 1, 0, -.05), (width / 2 + 1, length, .004), 'kerb')
                m.span((-width / 2, -1., -.05), (width / 2, length, .012), 'road')
            else:
                m.span((-width / 2, 0, -.05), (width / 2, length, .014), 'concrete')
            self.meshes[key] = m.bake(self.mat)
        self.add(self.meshes[key], it['x'], it['y'], self.lawn, it['turn'])

    def _surface(self):
        """Road, kerbs and lawn outside the hero surface. Sections follow the bend."""
        road, hole = self.plan['road'], self.surface
        m = Mesh('World street')
        ys = [i * 3. for i in range(-75, 76)]
        if hole:
            ys = sorted({*(y for y in ys if not hole[1] < y < hole[3]), hole[1], hole[3]})
        half, kerb, z, top = self.road_half, self.road_half + .2, self.ground, self.lawn

        def ring(y):
            return [Vector((*road.at(y, x)[:2], h)) for x, h in
                    ((-self.pave, top), (-kerb, top), (-half, top + .012), (-half, z), (half, z), (half, top + .012), (kerb, top), (self.pave, top))]
        for a, b in zip(ys, ys[1:]):
            if hole and a >= hole[1] and b <= hole[3]:
                continue
            p, q = ring(a), ring(b)
            for i, key in enumerate(('concrete', 'kerb', 'kerb', 'road', 'kerb', 'kerb', 'concrete')):
                m.face((p[i], p[i + 1], q[i + 1], q[i]), key)
            if round(a / 3) % 2 == 0:
                c, e = [Vector((*road.at(y, x)[:2], z + .006)) for y in (a + .4, a + 2.2) for x in (-.06, .06)], 'paint'
                m.face((c[0], c[1], c[3], c[2]), e)
        self.add(m.bake(self.mat))
        m = Mesh('World lawn')
        x0, y0, x1, y1 = hole or (0, 0, 0, 0)
        # The lawn sits under the pavement and stays out of the road, so nothing shares a plane.
        far = 232.
        edge = self.pave - .01
        rows = [i * 6. for i in range(-39, 40)]
        rows = sorted({*rows, y0, y1}) if hole else rows
        for a, b in zip(rows, rows[1:]):
            inside = hole and a >= y0 and b <= y1
            for s in (-1, 1):
                near = [abs(x1 if s > 0 else x0)] * 2 if inside else None
                pa = Vector((x1 if s > 0 else x0, a, top)) if near else Vector((*road.at(a, s * edge)[:2], top))
                pb = Vector((x1 if s > 0 else x0, b, top)) if near else Vector((*road.at(b, s * edge)[:2], top))
                quad = (pa, Vector((s * far, a, top)), Vector((s * far, b, top)), pb)
                m.face(quad if s > 0 else quad[::-1], 'lawn')
        self.add(m.bake(self.mat))

    def _wires(self):
        poles = sorted((i for i in self.plan['items'] if i['kind'] == 'pole'), key=lambda i: i['y'])
        m = Mesh('World wires')
        for a, b in zip(poles, poles[1:]):
            if b['y'] - a['y'] > 60:
                continue
            for off, h in ((-.7, 7.35), (0, 7.5), (.7, 7.35), (.1, 6.3)):
                ends = [Vector((p['x'] + off * cos(p['turn'] + pi / 2 * 0), p['y'] + off * sin(p['turn']), self.lawn + h)) for p in (a, b)]
                last = None
                for k in range(9):
                    q = k / 8
                    p = ends[0].lerp(ends[1], q) - Vector((0, 0, 3.2 * q * (1 - q)))
                    if last:
                        m.tube(last, p, .016, .016, 'dark', 4)
                    last = p
        if m.f:
            self.add(m.bake(self.mat))

    # -------------------------------------------------------------- makers
    def _make_house(self, m, r):
        w, d, floors = r.uniform(8.6, 10.4), r.uniform(6.8, 8), 1 if r.random() < .22 else 2
        x, top = w / 2, .35 + 2.75 * floors
        m.span((-x - .06, -.05, -.3), (x + .06, d + .05, .35), 'brick')
        m.span((-x, 0, .35), (x, d, top), 'wall')
        for a in (-x, x):
            m.span((a - .08, -.05, .3), (a + .08, .1, top), 'trim')
        if floors == 2:
            m.span((-x - .04, -.045, 2.98), (x + .04, .05, 3.14), 'trim')
        rise, over = r.uniform(2., 3.1), .42
        if r.random() < .6:       # ridge parallel to the street
            outline = [(-over, top - .08), (d / 2, top + rise), (d + over, top - .08), (d + over, top + .1), (d / 2, top + rise + .2), (-over, top + .1)]
            self._turned(m, outline, -x - .4, x + .4, 'roof')
            self._turned(m, [(0, top), (d, top), (d / 2, top + rise - .05)], -x + .01, x - .01, 'wall')
            gx, gw = r.choice((-1, 1)) * w * .23, 1.9
            gable = top + rise * .78
            m.prism([(gx - gw, top - .1), (gx + gw, top - .1), (gx, gable)], -.03, d / 2, 'wall')
            for s in (-1, 1):
                m.prism([(gx + s * (gw + .32), top - .32), (gx, gable + .02), (gx, gable + .22), (gx + s * (gw + .42), top - .2)], -.42, d / 2, 'roof')
                m.prism([(gx + s * (gw + .32), top - .36), (gx, gable - .02), (gx, gable + .1), (gx + s * (gw + .38), top - .26)], -.47, -.41, 'trim')
            m.window((gx, -.035, top + .55), (1, 0, 0), .7, .75)
        else:
            m.prism([(-x, top), (x, top), (0, top + rise + .5)], 0, d, 'wall')
            for s in (-1, 1):
                m.prism([(s * (x + .45), top - .2), (0, top + rise + .52), (0, top + rise + .74), (s * (x + .55), top - .05)], -.5, d + .5, 'roof')
                m.prism([(s * (x + .45), top - .24), (0, top + rise + .46), (0, top + rise + .6), (s * (x + .5), top - .1)], -.56, -.49, 'trim')
            m.window((0, -.01, top + .95), (1, 0, 0), 1., 1.1)
        cx = r.choice((-1, 1)) * w * .3
        m.span((cx - .35, d * .6, top), (cx + .35, d * .6 + .65, top + rise + 1.1), 'brick')
        m.span((cx - .42, d * .6 - .07, top + rise + 1.1), (cx + .42, d * .6 + .72, top + rise + 1.24), 'concrete')
        # Openings. The door keeps its bay, so windows never collide with it.
        door = r.choice((-1, 0, 1)) * w * .18
        for f in range(floors):
            z = .35 + 2.75 * f + 1.5
            for bx in (-w * .33, door * 0, w * .33) if f else (-w * .33, w * .33):
                wide = 1.5 if f == 0 else 1.2
                if f == 0 and abs(bx - door) < 1.7:
                    wide = .9
                    bx += .45 * (1 if bx > door else -1)
                m.window((bx, 0, z), (1, 0, 0), wide, 1.35)
                if r.random() < .5:
                    for s in (-1, 1):
                        m.span((bx + s * (wide / 2 + .32) - .17, -.05, z - .7), (bx + s * (wide / 2 + .32) + .17, 0, z + .7), 'accent')
            for by in (d * .3, d * .7):
                m.window((x, by, z), (0, 1, 0), 1., 1.2)
                m.window((-x, by, z), (0, -1, 0), 1., 1.2)
            for bx in (-w * .3, 0, w * .3):
                m.window((bx, d, z), (-1, 0, 0), 1.2, 1.2)
        m.span((door - .62, -.07, .35), (door + .62, .05, 2.6), 'trim')
        m.span((door - .5, -.1, .35), (door + .5, 0, 2.48), 'accent')
        m.span((door + .33, -.16, 1.38), (door + .4, -.1, 1.46), 'metal')
        m.span((door + .8, -.2, 2.0), (door + .96, 0, 2.28), 'bulb')
        if r.random() < .7:
            pw = r.choice((1.5, 1.9, w / 2 - .2))
            px = 0 if pw > 2.5 else door
            m.span((px - pw, -1.6, -.2), (px + pw, 0, .33), 'wood')
            m.prism([(px - pw - .2, 2.85), (px + pw + .2, 2.85), (px + pw + .2, 3.0), (px - pw - .2, 3.0)], -1.85, 0, 'roof')
            for s in (-1, 1):
                m.span((px + s * (pw - .1) - .07, -1.55, .33), (px + s * (pw - .1) + .07, -1.41, 2.86), 'trim')
                lo, hi = sorted((door + s * .7, px + s * (pw - .1)))
                if hi - lo > .3:
                    m.span((lo, -1.52, 1.1), (hi, -1.45, 1.18), 'trim')
                    for k in range(int((hi - lo) / .18)):
                        m.span((lo + k * .18, -1.5, .33), (lo + k * .18 + .05, -1.46, 1.1), 'trim')
        for k in range(2):
            m.span((door - .7, -1.95 + .18 * k, -.2), (door + .7, -1.5, .12 * k + .1), 'concrete')
        m.span((x, d * .48, .1), (x + .7, d * .48 + .8, .85), 'metal')

    @staticmethod
    def _turned(m, outline, x0, x1, key):
        """Extrude a (y, z) outline along X."""
        v = [(x, y, z) for x in (x0, x1) for y, z in outline]
        n = len(outline)
        m.poly(v, [tuple(reversed(range(n))), tuple(range(n, 2 * n))] + [(i, (i + 1) % n, n + (i + 1) % n, n + i) for i in range(n)], key)

    def _make_shop(self, m, r, wide):
        w, d, floors = wide - .04, r.uniform(9, 12), r.choice((1, 2, 2, 3))
        x, top, skin = w / 2, 3.9 + 3.1 * floors, r.choice(('masonry', 'masonry', 'wall'))
        m.span((-x, 0, 0), (x, d, top), skin)
        m.span((-x, -.12, 3.3), (x, .02, 4.), 'accent')
        m.span((-x + .7, -.17, 3.42), (x - .7, -.1, 3.88), 'trim')
        # Blocky lettering: reads as a sign without claiming a real name.
        a = -x + 1.1
        while a < x - 1.3:
            step = r.choice((.16, .2, .24))
            if r.random() < .84:
                m.span((a, -.2, 3.5), (a + step, -.16, 3.5 + r.choice((.22, .3, .3))), 'dark')
            a += step + .08
        m.span((-x - .02, -.2, top - .28), (x + .02, .1, top + .25), 'trim')
        for a in (-x + .15, x - .15):
            m.span((a - .15, -.1, 0), (a + .15, .02, 3.3), 'trim')
        m.span((-x + .3, -.1, 0), (x - .3, .02, .55), 'brick')
        door = r.choice((-1, 1)) * (x - 1.2)
        m.window((-door * .28, 0, 1.85), (1, 0, 0), w * .62, 2.3, lit=1. if r.random() < .6 else .25, frame='dark', bars=False)
        m.window((door, 0, 1.45), (1, 0, 0), 1., 2.5, lit=.25, frame='dark', bars=False)
        if r.random() < .7:
            for k in range(int(w / .5)):
                a = -x + .25 + k * .5
                m.poly([(a, -.1, 3.25), (a + .5, -.1, 3.25), (a + .5, -1.35, 2.7), (a, -1.35, 2.7), (a, -1.35, 2.5), (a + .5, -1.35, 2.5)],
                       [(0, 1, 2, 3), (3, 2, 5, 4), (3, 2, 1, 0)], 'accent' if k % 2 else 'trim')
        m.span((x - .5, -1.1, 4.3), (x - .42, -.1, 5.2), 'accent')
        for f in range(floors):
            n = 3 if w > 8 else 2
            for k in range(n):
                m.window(((k - (n - 1) / 2) * w / n, 0, 5.4 + 3.1 * f), (1, 0, 0), 1.25, 1.7)
                m.window(((k - (n - 1) / 2) * w / n, d, 5.4 + 3.1 * f), (-1, 0, 0), 1.25, 1.5)
        m.span((-1.5, d * .5, top), (.2, d * .5 + 1.4, top + 1.1), 'metal')
        if r.random() < .4:
            for a, b in ((-.8, -.8), (.8, -.8), (.8, .8), (-.8, .8)):
                m.span((1.5 + a - .06, d * .4 + b - .06, top), (1.5 + a + .06, d * .4 + b + .06, top + 1.6), 'wood')
            m.tube((1.5, d * .4, top + 1.6), (1.5, d * .4, top + 3.6), 1.15, 1.15, 'wood', 14)
            m.tube((1.5, d * .4, top + 3.6), (1.5, d * .4, top + 4.5), 1.25, .05, 'roof', 14)

    def _make_block(self, m, r, wide):
        floors = r.randint(4, 8)
        self._make_shop(m, r, wide)
        w, d, low = wide - .04, 11., m.v[0][2] + 7
        top = low + floors * 3.1
        x = w / 2
        m.span((-x + .01, .02, low - 2), (x - .01, d, top), 'masonry')
        m.span((-x - .02, -.2, top - .2), (x + .02, .1, top + .4), 'trim')
        for f in range(floors):
            for k in range(4):
                a = (k - 1.5) * w / 4
                m.window((a, .02, low + 1.5 + 3.1 * f), (1, 0, 0), 1.15, 1.7)
                m.window((a, d, low + 1.5 + 3.1 * f), (-1, 0, 0), 1.15, 1.6)
                if r.random() < .14:
                    m.span((a - .36, -.34, low + .6 + 3.1 * f), (a + .36, .0, low + 1.1 + 3.1 * f), 'metal')
            if f and f % 2 == 0:
                m.span((-1.6, -1., low + .4 + 3.1 * f), (1.6, 0, low + .47 + 3.1 * f), 'dark')
                m.span((-1.6, -1., low + 1.25 + 3.1 * f), (1.6, -.95, low + 1.32 + 3.1 * f), 'dark')
                for k in range(13):
                    m.span((-1.6 + k * .265, -.99, low + .4 + 3.1 * f), (-1.57 + k * .265, -.96, low + 1.3 + 3.1 * f), 'dark')

    def _make_tree(self, m, r):
        h = r.uniform(4.6, 6.4)
        if r.random() < (.5 if self.place == 'country' else .2):
            m.tube((0, 0, -.2), (0, 0, h * .4), .16, .12, 'bark')
            n = 18
            for k in range(7):
                z, q = h * (.16 + .135 * k), 1.75 - .225 * k
                tips = [(q * (1. if i % 2 else .74) * r.uniform(.9, 1.1), z - (.2 if i % 2 else 0.) + r.uniform(-.05, .05)) for i in range(n)]
                v = [(a * cos(i * tau / n + k), a * sin(i * tau / n + k), b) for i, (a, b) in enumerate(tips)] + [(0, 0, z + h * .27), (0, 0, z + .1)]
                m.poly(v, [(i, (i + 1) % n, n) for i in range(n)] + [((i + 1) % n, i, n + 1) for i in range(n)], 'leaf', soft=True)
            return
        m.tube((0, 0, -.2), (.1, 0, h * .6), .2, .1, 'bark')
        for k in range(3):
            a = k * 2.1 + r.random()
            m.tube((.05, 0, h * .42), (.9 * cos(a), .9 * sin(a), h * .68), .08, .04, 'bark', 6)
        m.blob((.1, 0, h * .84), (1.35, 1.35, 1.1), 'leaf', r.uniform(0, 50), .28, 20)
        for k in range(11):
            a, up = k * 2.4 + r.uniform(-.3, .3), (k % 4) / 3
            q, out = r.uniform(.55, .9), 1.3 * (1 - .55 * up)
            m.blob((.1 + out * cos(a), out * sin(a), h * (.64 + .34 * up)), (q, q, q * .85), 'leaf', r.uniform(0, 50), .3, 16)

    def _make_car(self, m, r):
        long, roof, van = r.uniform(3.9, 4.5), r.uniform(1.38, 1.5), r.random() < .3
        a, w = long / 2, .88
        m.prism([(-w, .32), (w, .32), (w, .84), (w - .06, .9), (-w + .06, .9), (-w, .84)], -a, a, 'car')
        rear, front = a * (.94 if van else .7), -a * .42
        h = roof + (.3 if van else 0)
        v = [(-w + .05, front - .5, .88), (w - .05, front - .5, .88), (w - .05, rear, .88), (-w + .05, rear, .88),
             (-w + .2, front + .2, h), (w - .2, front + .2, h), (w - .2, rear - (.1 if van else .5), h), (-w + .2, rear - (.1 if van else .5), h)]
        m.poly(v, [(4, 5, 6, 7)], 'car')
        m.poly(v, [(0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)], 'dark')
        m.span((-w + .21, front + .22, h - .03), (w - .21, rear - (.12 if van else .52), h + .03), 'car')
        for s in (-1, 1):
            mid = (front + rear) / 2
            m.poly([(s * (w - .04), mid - .04, .88), (s * (w - .04), mid + .04, .88), (s * (w - .19), mid + .04, h), (s * (w - .19), mid - .04, h)],
                   [(0, 1, 2, 3)[::s]], 'car')
            for y in (-a * .6, a * .6):
                m.tube((s * (w - .2), y, .33), (s * (w + .03), y, .33), .33, .33, 'tyre', 22)
                m.tube((s * (w + .03), y, .33), (s * (w + .045), y, .33), .18, .16, 'metal', 10)
            m.span((s * .62 - .16, -a - .02, .6), (s * .62 + .16, -a + .05, .74), 'trim')
            m.span((s * .68 - .14, a - .05, .62), (s * .68 + .14, a + .02, .78), 'tail')
        m.span((-w, -a - .05, .3), (w, -a + .1, .46), 'dark')
        m.span((-w, a - .1, .3), (w, a + .05, .46), 'dark')

    def _make_bin(self, m, r):
        v = [(s * q, t * q * 1.1, z) for z, q in ((.08, .24), (.98, .31)) for s, t in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
        m.poly(v, [(3, 2, 1, 0), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)], 'accent')
        m.span((-.34, -.4, .98), (.34, .38, 1.06), 'accent')
        for s in (-1, 1):
            m.tube((s * .2, .3, .1), (s * .28, .3, .1), .1, .1, 'tyre', 10)

    def _make_mailbox(self, m, r):
        m.span((-.04, -.04, -.1), (.04, .04, 1.02), 'wood')
        m.span((-.12, -.26, 1.02), (.12, .26, 1.2), 'accent')
        m.tube((0, -.26, 1.2), (0, .26, 1.2), .12, .12, 'accent', 12)
        m.span((.13, .05, 1.2), (.15, .2, 1.42), 'red')

    def _make_fence(self, m, r):
        half, kind = 5.9, r.randrange(3)
        for lo, hi in ((-half, -.85), (.85, 2.6)):
            if kind == 2:
                m.blob(((lo + hi) / 2, 0, .42), ((hi - lo) / 2, .32, .55), 'leaf', r.uniform(0, 9), .25, 24)
                continue
            key = 'trim' if kind == 0 else 'wood'
            h = .95 if kind == 0 else 1.15
            for z in (.35, .75):
                m.span((lo, .02, z), (hi, .06, z + .07), key)
            n = int((hi - lo) / .2)
            for k in range(n):
                a = lo + k * (hi - lo) / n + .03
                if kind == 1 and r.random() < .05:
                    continue
                m.span((a, -.015, .05), (a + .12, .02, h + r.uniform(-.02, .02)), key)

    def _make_hoop(self, m, r):
        m.tube((0, 0, 0), (0, 0, 3.1), .06, .05, 'dark')
        m.span((-.85, -.5, 2.85), (.85, -.45, 3.95), 'trim')
        m.span((-.3, -.52, 3.0), (.3, -.5, 3.4), 'red')
        for k in range(14):
            a, b = k * tau / 14, (k + 1) * tau / 14
            m.tube((.23 * cos(a), -.76 + .23 * sin(a), 3.03), (.23 * cos(b), -.76 + .23 * sin(b), 3.03), .012, .012, 'terracotta', 5)

    def _make_bike(self, m, r):
        for y in (-.52, .52):
            for k in range(16):
                a, b = k * tau / 16, (k + 1) * tau / 16
                m.tube((.0, y + .33 * cos(a), .33 + .33 * sin(a)), (0, y + .33 * cos(b), .33 + .33 * sin(b)), .018, .018, 'tyre', 5)
        for a, b in (((0, -.52, .33), (0, -.34, .86)), ((0, -.38, .74), (0, .1, .3)), ((0, .1, .3), (0, .24, .84)),
                     ((0, -.36, .78), (0, .2, .72)), ((0, .52, .33), (0, .22, .74)), ((0, .52, .33), (0, .1, .3)), ((-.24, -.3, .92), (.24, -.3, .92))):
            m.tube(a, b, .02, .02, 'accent', 6)
        m.span((-.06, .12, .83), (.06, .36, .89), 'dark')

    def _make_ball(self, m, r):
        m.blob((0, 0, .12), .12, 'accent', rough=0)

    def _make_chair(self, m, r):
        m.span((-.28, -.28, .36), (.28, .28, .42), 'wood')
        m.span((-.28, .24, .42), (.28, .3, .98), 'wood')
        for x in (-.25, .25):
            m.span((x - .03, -.28, .6), (x + .03, .28, .64), 'wood')
            for y in (-.25, .25):
                m.span((x - .025, y - .025, 0), (x + .025, y + .025, .6), 'wood')

    def _make_hedge(self, m, r):
        for k in range(3):
            q = r.uniform(.38, .55)
            m.blob((k * .75 - .75, r.uniform(-.1, .1), q * .7), (q, q, q * .9), 'leaf', r.uniform(0, 40), .5, 14)

    def _make_planter(self, m, r):
        m.tube((0, 0, 0), (0, 0, .36), .17, .23, 'terracotta', 12)
        m.blob((0, 0, .52), (.25, .25, .24), 'leaf', r.uniform(0, 30), .7, 12)
        for k in range(7):
            a = k * 2.4
            m.blob((.19 * cos(a), .19 * sin(a), .6 + .05 * (k % 3)), .05, 'accent', rough=0, n=6)

    def _make_leaves(self, m, r):
        for k in range(70):
            a, q = r.uniform(0, tau), abs(r.gauss(0, .55))
            x, y, b, s = q * cos(a), q * sin(a), r.uniform(0, tau), .07
            z = .015 + .16 * exp(-q * q * 5) * r.random()
            m.face([(x + s * cos(b + j * pi / 2), y + s * sin(b + j * pi / 2), z + r.uniform(0, .03)) for j in range(4)], 'leaf_litter')

    def _make_washing(self, m, r):
        for y in (-2, 2):
            m.span((-.04, y - .04, 0), (.04, y + .04, 1.95), 'wood')
            m.span((-.4, y - .03, 1.86), (.4, y + .03, 1.92), 'wood')
        for x in (-.3, .3):
            m.tube((x, -2, 1.9), (x, 2, 1.9), .008, .008, 'dark', 4)
            y = -1.8
            while y < 1.6:
                wide, drop = r.uniform(.35, .8), r.uniform(.5, .95)
                m.span((x - .01, y, 1.9 - drop), (x + .01, y + wide, 1.9), r.choice(('accent', 'trim', 'denim')))
                y += wide + .1

    def _make_trampoline(self, m, r):
        m.tube((0, 0, .68), (0, 0, .72), 1.5, 1.5, 'dark', 24)
        for k in range(8):
            a = k * tau / 8
            m.tube((1.5 * cos(a), 1.5 * sin(a), 0), (1.5 * cos(a), 1.5 * sin(a), 2.1), .03, .03, 'metal', 6)

    def _make_yard_sign(self, m, r):
        for s in (-1, 1):
            m.span((s * .3 - .025, -.02, 0), (s * .3 + .025, .02, .85), 'wood')
        m.span((-.38, -.04, .4), (.38, -.01, .88), 'trim')
        m.span((-.3, -.05, .68), (.3, -.03, .78), 'accent')
        m.span((-.3, -.05, .5), (.16, -.03, .57), 'dark')

    def _make_bench(self, m, r):
        for k in range(3):
            m.span((-.8, -.2 + k * .15, .42), (.8, -.08 + k * .15, .47), 'wood')
        for k in range(2):
            m.span((-.8, .26, .58 + k * .18), (.8, .3, .7 + k * .18), 'wood')
        for s in (-.65, .65):
            m.span((s - .03, -.2, 0), (s + .03, .3, .42), 'dark')
            m.span((s - .03, .24, .42), (s + .03, .28, .9), 'dark')

    def _make_bags(self, m, r):
        for k in range(3):
            q = r.uniform(.24, .34)
            m.blob((k * .42 - .4, r.uniform(-.12, .12), q * .8), (q, q, q * 1.05), 'bag', r.uniform(0, 30), .6, 14)

    def _make_lamp(self, m, r):
        m.tube((0, 0, 0), (0, 0, .5), .1, .08, 'dark')
        m.tube((0, 0, .4), (0, 0, 4.9), .055, .045, 'dark')
        m.tube((0, 0, 4.85), (0, -1.15, 5.12), .04, .035, 'dark')
        m.span((-.13, -1.6, 5.06), (.13, -1.02, 5.18), 'dark')
        m.span((-.1, -1.56, 5.02), (.1, -1.08, 5.07), 'bulb')

    def _make_post(self, m, r):
        m.span((-.05, -.05, 0), (.05, .05, 1.1), 'wood')
        for z in (.45, .85):
            m.span((-5.5, -.02, z), (5.5, .02, z + .1), 'wood')
        for k in range(-2, 3):
            m.span((k * 2.6 - .05, -.05, 0), (k * 2.6 + .05, .05, 1.1), 'wood')

    def _make_pole(self, m, r):
        m.tube((0, 0, -.2), (0, 0, 7.9), .14, .1, 'bark', 8)
        m.span((-.95, -.05, 7.15), (.95, .05, 7.28), 'wood')
        for a in (-.7, 0, .7):
            m.tube((a, 0, 7.28), (a, 0, 7.42), .04, .03, 'trim', 6)
        m.tube((.24, 0, 6.2), (.24, 0, 6.85), .2, .2, 'metal', 10)

    # ------------------------------------------------------------ distance
    def _far(self):
        """Hills ring the map, with a skyline and one landmark on the road's bearing."""
        rng, m = random.Random(f'far-{self.seed}'), Mesh('World hills')
        n, radii = 128, (200, 232, 262, 300, 345, 400, 470, 560, 680, 820)
        tall = {'suburb': 52, 'town': 62, 'city': 30, 'country': 86}[self.place]
        off = Vector((rng.uniform(0, 99), rng.uniform(0, 99), 0))

        def height(x, y):
            q = hypot(x, y)
            ridge = .55 + .9 * noise.noise(Vector((x, y, 0)) / 170 + off) + .32 * noise.noise(Vector((x, y, 0)) / 62 + off)
            return self.lawn - 1.2 + tall * smooth(212, 600, q) * max(.06, ridge) + 1.2 * smooth(200, 240, q)
        rows = []
        for q in radii:
            rows.append([(q * cos(i * tau / n), q * sin(i * tau / n), height(q * cos(i * tau / n), q * sin(i * tau / n))) for i in range(n)])
        m.poly([p for row in rows for p in row], [(j * n + i, (j + 1) * n + i, (j + 1) * n + (i + 1) % n, j * n + (i + 1) % n)
                                                  for j in range(len(rows) - 1) for i in range(n)], 'hill', soft=True)
        self.add(m.bake(self.mat))
        leaves = ((.04, .11, .045), (.03, .09, .05), (.06, .12, .035))
        for k in range({'suburb': 420, 'town': 420, 'city': 160, 'country': 620}[self.place]):
            a, q = rng.uniform(0, tau), rng.uniform(205, 400)
            x, y = q * cos(a), q * sin(a)
            # Clumped woods read as land. Even scatter reads as noise.
            if noise.noise(Vector((x, y, 9)) / 55 + off) < -.02 and rng.random() < .8:
                continue
            self.add(self.mesh('tree', rng.randrange(6)), x, y, height(x, y) - .4, rng.uniform(0, tau), rng.uniform(1.1, 2.),
                     tint=rng.choice(leaves), seed=rng.random())
        # Lit farmhouses and estates climb the near slopes.
        for k in range({'suburb': 46, 'town': 54, 'city': 20, 'country': 14}[self.place]):
            a, q = rng.uniform(0, tau), rng.uniform(222, 360)
            x, y = q * cos(a), q * sin(a)
            self.add(self.mesh('house', rng.randrange(9)), x, y, height(x, y) - .3, rng.choice((0, .5, 1, 1.5)) * pi + rng.uniform(-.2, .2),
                     tint=rng.choice(WALLS), roof=rng.choice(ROOFS), accent=rng.choice(CLOTH), seed=rng.random())
        towers = {'suburb': 30, 'town': 22, 'city': 120, 'country': 0}[self.place]
        centre = rng.uniform(.38, .62) * pi
        for k in range(towers):
            spread = .3 if self.place != 'city' else pi
            off_axis = rng.gauss(0, spread)
            a = centre + off_axis + (pi if k % 2 else 0) if self.place != 'city' else rng.uniform(0, tau)
            q = rng.uniform(400, 620) if self.place != 'city' else rng.uniform(235, 420)
            peak = exp(-(off_axis / .2) ** 2) if self.place != 'city' else rng.random() ** 2
            self._tower(rng, q * cos(a), q * sin(a), height(q * cos(a), q * sin(a)) - 16,
                        (38 + 62 * peak * rng.uniform(.6, 1.)) if self.place != 'city' else 24 + 95 * peak)
        self._landmark(rng, height)

    def _tower(self, rng, x, y, z, h):
        m = Mesh('World tower')
        w, d = rng.uniform(13, 24), rng.uniform(13, 22)
        levels = [(1., 0, h * .72), (.74, h * .72, h)] if rng.random() < .5 else [(1., 0, h)]
        for k, z0, z1 in levels:
            a, b = w * k / 2, d * k / 2
            c = ((-a, -b), (a, -b), (a, b), (-a, b))
            for i in range(4):
                p, q = c[i], c[(i + 1) % 4]
                run = hypot(q[0] - p[0], q[1] - p[1])
                m.face([(*p, z0), (*q, z0), (*q, z1), (*p, z1)], 'tower', [(0, z0), (run, z0), (run, z1), (0, z1)])
            m.face([(*p, z1) for p in c], 'dark')
        if h > 62:
            m.tube((0, 0, h), (0, 0, h + 16), .5, .12, 'metal', 6)
            m.blob((0, 0, h + 16), .8, 'beacon', rough=0, n=8)
        grey = rng.uniform(.04, .26)
        self.add(m.bake(self.mat), x, y, z, rng.uniform(-.3, .3), tint=(grey, grey * 1.03, grey * 1.12), seed=rng.random())

    def _landmark(self, rng, height):
        """A water tower or radio mast gives the town one thing to recognise from any street."""
        for kind, a in (('tower', rng.uniform(.2, .8) * pi), ('mast', rng.uniform(1.2, 1.8) * pi)):
            x, y = 215 * cos(a), 215 * sin(a)
            m = Mesh('World ' + kind)
            if kind == 'tower':
                for k in range(6):
                    b = k * tau / 6
                    m.tube((6 * cos(b), 6 * sin(b), 0), (4.2 * cos(b), 4.2 * sin(b), 25), .32, .26, 'metal', 8)
                m.tube((0, 0, 0), (0, 0, 25), .6, .6, 'metal', 10)
                m.tube((0, 0, 24), (0, 0, 27), 2, 6.4, 'accent', 24)
                m.tube((0, 0, 27), (0, 0, 32), 6.4, 6.4, 'trim', 24)
                m.tube((0, 0, 32), (0, 0, 35.5), 6.5, .2, 'accent', 24)
                m.blob((0, 0, 36), .5, 'beacon', rough=0, n=8)
            else:
                for k in range(3):
                    b = k * tau / 3
                    m.tube((2.2 * cos(b), 2.2 * sin(b), 0), (.3 * cos(b), .3 * sin(b), 62), .14, .1, 'metal', 5)
                for k in range(12):
                    q = 2.2 - 1.9 * k / 12
                    for j in range(3):
                        b, c = j * tau / 3, (j + 1) * tau / 3
                        m.tube((q * cos(b), q * sin(b), k * 5.1), (q * .87 * cos(c), q * .87 * sin(c), k * 5.1 + 5), .07, .07, 'metal', 4)
                for z in (31, 62):
                    m.blob((0, 0, z), .75, 'beacon', rough=0, n=8)
            self.add(m.bake(self.mat), x, y, height(x, y) - .5, tint=(.4, .4, .42), accent=rng.choice(CLOTH), seed=rng.random())

    def _sky(self):
        look = self.look
        world = self.scene.world or bpy.data.worlds.new('World sky')
        self.scene.world = world
        world.use_nodes = True
        nt = world.node_tree
        nt.nodes.clear()
        out, bg = nt.nodes.new('ShaderNodeOutputWorld'), nt.nodes.new('ShaderNodeBackground')
        bg.name = 'Background'
        nt.links.new(bg.outputs[0], out.inputs[0])
        s = Shade(nt)
        ray = s.new('TexCoord').outputs['Generated']
        x, y, z = s.split(ray)
        up = z.sat()
        base = s.ramp(up, tuple(zip((0., .13, .42, 1.), look['stops'])))
        key = Vector(look['key'][0]).normalized()
        flat = Vector((key.x, key.y, 0)).normalized()
        glow = (s.dot(ray, flat) * .5 + .5).sat() ** 5. * (up * -7.).exp()
        base = s.mix(glow, base, s.mix(1., base, look['glow'], 'ADD'))
        t = self._time(s)
        # High cloud: project the ray onto a plane, then light it with a second sample nearer the key.
        px, py = x / (up + .2), y / (up + .2)
        drift = t * .0045

        def puff(dx=0., dy=0.):
            p = s.join(px * .9 + drift + dx, py * 1.35 + dy, self.seed * 3.1)
            return s.noise(p, 1.25, 7, .56, t * .006)
        here, toward = puff(), puff(flat.x * .11, flat.y * .11)
        veil = here.step(look['cover'], look['cover'] + .2) * up.step(.015, .17)
        rim = ((here - toward) * 4.5 + .48).sat()
        cloud = s.mix(rim, look['shade'], look['lit'])
        if look['stars']:
            star = s.new('TexVoronoi')
            s.put(star.inputs['Vector'], ray)
            star.inputs['Scale'].default_value = 120
            mag = s.split(star.outputs['Color'])[0]
            dots = (Ex(nt, star.outputs['Distance']) < mag * .07 + .02) * (mag * mag * 1.5 + .12)
            dots = dots * veil.inv() * up.step(.04, .3) * look['stars']
            base = s.mix(1., base, s.join(dots, dots, dots * 1.15), 'ADD')
        if look['disk']:
            colour, size = look['disk']
            near = s.dot(ray, key)
            disk = near.step(cos(size * 1.08), cos(size * .94))
            halo = near.sat() ** 340. * .22 + near.sat() ** 40. * .09
            base = s.mix(1., base, s.mix(halo, (0, 0, 0), colour), 'ADD')
            if look['stars'] == 1.:      # a moon this big needs its dark seas and craters
                seas = s.noise(ray, 26, 2).step(.48, .60) * .45 + s.noise(ray, 75, 1).step(.60, .66) * .3
                colour = s.mix(seas.sat(), colour, tuple(.5 * c for c in colour))
            base = s.mix(disk, base, colour)
        base = s.mix(veil * .88, base, cloud)
        base = s.mix(z.step(-.05, 0.).inv(), base, look['stops'][0])
        s.put(bg.inputs[0], base)
        bg.inputs[1].default_value = 1. if look['lamps'] < 1 else .8
        self.background = bg

    def _mat_cloud(self, s, b):
        """Self-lit puffs: hero lights never reach the sky, so clouds keep the hour's colour."""
        look = self.look
        n = s.new('NewGeometry').outputs['Normal']
        k = (s.dot(n, look['key'][0]) * .42 + s.split(n)[2] * .22 + .42
             + (s.noise(s.new('TexCoord').outputs['Object'], .12, 5) - .5) * .5).step(.05, .95)
        b.inputs['Base Color'].default_value = (0, 0, 0, 1)
        b.inputs['Specular IOR Level'].default_value = 0
        s.put(b.inputs['Emission Color'], s.mix(k, look['shade'], look['lit']))
        b.inputs['Emission Strength'].default_value = .92

    def _cumulus(self, amount):
        if amount <= 0:
            return
        rng = random.Random(f'cloud-{self.seed}')
        puffs = []
        for v in range(6):
            m = Mesh('World cloud')
            wide = rng.uniform(22, 38)
            towers = [(rng.uniform(-.55, .55), rng.uniform(.6, 1.)) for _ in range(3)]
            for k in range(44):
                x = rng.uniform(-1, 1)
                dome = max(top * exp(-((x - c) / .3) ** 2) for c, top in towers) * (1 - x * x) ** .5
                q = rng.uniform(2.6, 4.6) + 3.4 * dome
                m.blob((x * wide, rng.gauss(0, 4.5), rng.random() ** .6 * 21 * dome + 1.), q, 'cloud', k * 7., .12, 16)
            m.v = [(x, y, z if z > 0 else z * .16) for x, y, z in m.v]
            me = m.bake(self.mat)
            ob = bpy.data.objects.new('bake', me)
            self.coll.objects.link(ob)
            mod = ob.modifiers.new('Union', 'REMESH')
            mod.mode, mod.voxel_size, mod.use_smooth_shade = 'VOXEL', .8, True
            mod = ob.modifiers.new('Soft', 'SMOOTH')
            mod.factor, mod.iterations = .5, 2
            done = bpy.data.meshes.new_from_object(ob.evaluated_get(bpy.context.evaluated_depsgraph_get()))
            bpy.data.objects.remove(ob)
            done.materials.clear()
            done.materials.append(self.mat('cloud'))
            puffs.append(done)
        self.cloud_root = bpy.data.objects.new('World clouds', None)
        self.coll.objects.link(self.cloud_root)
        self.cloud_root.parent = self.root
        for i, a, q, z, turn, size in cloud_spots(rng, amount):
            ob = self.add(puffs[i], q * cos(a), q * sin(a), z, turn, size, parent=self.cloud_root)
            ob.visible_shadow = False

    def _sun(self):
        direction, colour, energy = self.look['key']
        d = bpy.data.lights.new('World key', 'SUN')
        d.color, d.energy, d.angle = colour, energy, .02
        ob = bpy.data.objects.new('World key', d)
        self.coll.objects.link(ob)
        ob.parent = self.root
        ob.rotation_euler = (-Vector(direction)).to_track_quat('-Z', 'Y').to_euler()

    def _lamp_lights(self, count):
        """Light the nearest generated lamps. The rest only glow, which keeps the frame cheap."""
        if not self.look['lamps']:
            return
        mid = ((self.keep[0] + self.keep[2]) / 2, (self.keep[1] + self.keep[3]) / 2) if self.keep else (0, 0)
        lamps = sorted((i for i in self.plan['items'] if i['kind'] == 'lamp'), key=lambda i: hypot(i['x'] - mid[0], i['y'] - mid[1]))
        for it in lamps[:count]:
            d = bpy.data.lights.new('World lamp', 'SPOT')
            d.energy, d.color = 1100 * self.look['lamps'] * self.scale ** 2, (1., .56, .22)
            d.spot_size, d.spot_blend, d.shadow_soft_size, d.use_shadow = radians(145), .8, .2, False
            ob = bpy.data.objects.new('World lamp', d)
            self.coll.objects.link(ob)
            ob.parent = self.root
            a = it['turn']
            ob.location = it['x'] + 1.3 * sin(a), it['y'] - 1.3 * cos(a), self.lawn + 4.95

    # -------------------------------------------------------------- motion
    def _traffic(self):
        rng = random.Random(f'traffic-{self.seed}')
        for k, lane in enumerate((-1, -1)):
            ob = self.add(self.mesh('car', k, .035), tint=CARS[k + 1], seed=.3, roof=ROOFS[0], accent=CLOTH[0])
            m = Mesh('World beams')
            for s in (-1, 1):
                m.blob((s * .62, -2.28, .66), .11, 'head', rough=0, n=8)
            self.add(m.bake(self.mat), parent=ob)
            self.movers.append(('car', ob, lane, .5 * k + rng.uniform(.05, .3), 8.))

    def _make_torso(self, m, r):
        m.span((-.25, -.13, .78), (.25, .13, 1.34), 'accent')
        m.span((-.16, -.15, 1.38), (.16, .15, 1.7), 'skin')
        m.span((-.18, -.17, 1.6), (.18, .17, 1.76), 'dark')

    def _make_limb(self, m, r, arm=False):
        m.span((-.11, -.11, -.56 if arm else -.78), (.11, .11, 0), 'accent' if arm else 'denim')

    def _walkers(self, count):
        rng = random.Random(f'walk-{self.seed}')
        for k in range(count):
            body = self.add(self.mesh('torso', 0, .02), accent=rng.choice(CLOTH), tint=WALLS[0], seed=rng.random())
            limbs = []
            for s, arm in ((-1, False), (1, False), (-1, True), (1, True)):
                limbs.append(self.add(self.mesh('limb', 0, .02, arm=arm), s * (.36 if arm else .125), 0, 1.33 if arm else .78, parent=body, accent=body['accent']))
            self.movers.append(('walker', body, rng.choice((-1, 1)), rng.random(), rng.uniform(1.1, 1.4), limbs))

    def update(self, t):
        """Seekable: the same t always gives the same world."""
        self._now.default_value = t
        if getattr(self, 'cloud_root', None):
            self.cloud_root.rotation_euler.z = t * .0011
        beacon = self.mats.get('beacon')
        if beacon:
            beacon.node_tree.nodes['Principled BSDF'].inputs['Emission Strength'].default_value = 1. + 13 * smooth(.55, .7, t / 1.9 % 1) * (1 - smooth(.85, 1, t / 1.9 % 1))
        road = self.plan['road']
        for kind, ob, lane, phase, speed, *rest in self.movers:
            # Cars wrap behind the bends. Walkers pace outside the keep, so nobody pops in view.
            reach, back = 170., 0.
            if kind == 'walker' and self.keep:
                start = self.keep[3] + 2 if lane > 0 else 2 - self.keep[1]
                run = (phase * 90 + speed * t) % 120.
                y, back = lane * (start + min(run, 120 - run)), pi * (run > 60)
            else:
                y = ((phase * 2 * reach + speed * t) % (2 * reach) - reach) * lane
            x, yy, a = road.at(y, lane * (1.05 if kind == 'car' else self.verge - .36))
            ob.location = x, yy, self.ground if kind == 'car' else self.lawn
            ob.rotation_euler.z = a + (pi if lane > 0 else 0) + back
            if rest:
                stride = .55 * sin(t * speed * 4.6 + phase * 9)
                for limb, sign in zip(rest[0], (1, -1, -1, 1)):
                    limb.rotation_euler.x = sign * stride
                ob.location.z += .02 * abs(cos(t * speed * 4.6 + phase * 9))


# ------------------------------------------------------------------- preview
def _preview_inside(argv):
    place, time, seed, folder = argv
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.render.engine = 'BLENDER_EEVEE'
    scene.render.resolution_x, scene.render.resolution_y = 540, 960
    scene.view_settings.view_transform, scene.view_settings.look = 'AgX', 'AgX - Medium High Contrast'
    scene.view_settings.exposure = .5 if TIMES[time]['lamps'] else -.25
    scene.eevee.taa_render_samples = 16
    cam = bpy.data.objects.new('Camera', bpy.data.cameras.new('Camera'))
    scene.collection.objects.link(cam)
    scene.camera = cam
    cam.data.sensor_fit, cam.data.lens = 'VERTICAL', 26
    world = World(scene, seed=int(seed), place=place, time=time, light=True)
    print('[world]', len(world.coll.objects), 'objects,', len(world.meshes), 'shared meshes', flush=True)
    shots = (((.6, -14, 1.5), (-.6, 20, 3.4), 0.), ((-2.6, 6, 1.7), (9, 17, 2.4), 2.), ((3.4, 10, 1.4), (-8, -8, 3.2), 4.), ((0, -24, 15), (0, 40, 5), 6.))
    for i, (at, aim, t) in enumerate(shots):
        cam.location = at
        cam.rotation_euler = (Vector(aim) - Vector(at)).to_track_quat('-Z', 'Y').to_euler()
        world.update(t)
        scene.render.filepath = f'{folder}/{i}.png'
        bpy.ops.render.render(write_still=True)


def main(argv=None):
    import argparse
    import subprocess
    from tempfile import TemporaryDirectory
    from PIL import Image
    from eevee_render import _blender_popen_kwargs, blender_binary, blender_slot
    p = argparse.ArgumentParser(description='Preview a generated world from four cameras.')
    p.add_argument('--place', choices=PLACES, default='suburb')
    p.add_argument('--time', choices=tuple(TIMES), default='night')
    p.add_argument('--seed', type=int, default=1)
    p.add_argument('--out', type=Path, default=Path('work/world.jpg'))
    a = p.parse_args(argv)
    with TemporaryDirectory() as folder, blender_slot():
        done = subprocess.run([blender_binary(), '-b', '--factory-startup', '--python-exit-code', '1', '-P', str(Path(__file__).resolve()), '--',
                               a.place, a.time, str(a.seed), folder], capture_output=True, text=True, encoding='utf-8', errors='replace',
                              **_blender_popen_kwargs())
        if done.returncode:
            raise SystemExit(done.stdout[-3000:] + done.stderr[-3000:])
        print('\n'.join(x for x in done.stdout.splitlines() if x.startswith('[world]')))
        sheet = Image.new('RGB', (4 * 540, 960))
        for i in range(4):
            with Image.open(f'{folder}/{i}.png') as im:
                sheet.paste(im.convert('RGB'), (i * 540, 0))
    a.out.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(a.out, quality=93)
    print(a.out)
    return 0


if __name__ == '__main__':
    if bpy and '--' in sys.argv:
        _preview_inside(sys.argv[sys.argv.index('--') + 1:])
    else:
        raise SystemExit(main())

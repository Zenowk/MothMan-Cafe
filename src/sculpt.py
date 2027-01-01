"""Turns a character design (see designs.py) into a detailed blocky model inside Blender.

Every shape is measured in studs, like the main cast: a head is 1.4 wide and 1.2 high, a torso 2 x 1 x 2, an arm or leg 1 x 1 x 2.
Shapes sit on a body part and move with it. Each part has its own origin in its middle, +x to the right of the picture, -y to the front, +z up.
On arms and legs +x points away from the body, and one shape dresses both sides unless it has a "side".
"""
from math import atan2, cos, hypot, pi, radians, sin, tau

STUD = 1.8 / 5.27      # metres, for a person 1.8 m tall
# Middle of each part on the cast's rig, and the bone that carries it. {s} is the side.
PARTS = {
    'head': ((0, 0, 4.64), 'Head'), 'torso': ((0, 0, 3.), 'Torso'), 'hips': ((0, 0, 2.05), 'Root'),
    'arm': ((1.49, 0, 3.6), 'Arm.{s}'), 'forearm': ((1.49, 0, 2.8), 'Elbow.{s}'), 'hand': ((1.49, 0, 2.25), 'Elbow.{s}'),
    'leg': ((.505, 0, 1.6), 'Leg.{s}'), 'shin': ((.505, 0, .85), 'Knee.{s}'), 'foot': ((.505, -.05, .25), 'Knee.{s}'),
}
PAINT = .68      # the share of light the brightest paint sends back
LIMBS = ('arm', 'forearm', 'hand', 'leg', 'shin', 'foot')
SHAPES = ('box', 'ball', 'cone', 'tube', 'plate', 'loft', 'ring', 'cloth', 'skirt', 'letters', 'picture')
# rough, metal, grain, grain size (per stud), depth of the grain, colour spread, then extras
SURFACES = {
    'skin': (.48, 0, 'noise', 7, .10, .10, {'Subsurface Weight': .08}), 'plastic': (.34, 0, None, 1, 0, .04, {'Coat Weight': .25}),
    'cloth': (.86, 0, 'weave', 10, .35, .16, {'Sheen Weight': .25}), 'leather': (.50, 0, 'cells', 24, .14, .12, {'Coat Weight': .12}),
    'metal': (.30, .85, 'brushed', 6, .10, .22, {}), 'gold': (.24, .9, 'noise', 9, .06, .14, {}), 'rust': (.72, .45, 'noise', 5, .5, .55, {}),
    'scales': (.42, 0, 'scales', 7, .85, .30, {'Coat Weight': .3}), 'fur': (.92, 0, 'fur', 14, .55, .16, {'Sheen Weight': .5}),
    'hair': (.64, 0, 'fur', 7, .5, .34, {'Coat Weight': .04}), 'bone': (.56, 0, 'noise', 6, .3, .22, {}), 'stone': (.88, 0, 'rock', 3.4, .9, .34, {}),
    'wood': (.70, 0, 'wood', 2.6, .5, .40, {}), 'rubber': (.66, 0, None, 1, 0, .05, {}), 'slime': (.10, 0, 'noise', 2, .15, .18, {'Coat Weight': .9, 'Subsurface Weight': .3}),
    'crystal': (.08, 0, 'rock', 1.6, .3, .45, {'Coat Weight': .8}), 'glass': (.05, 0, None, 1, 0, .03, {'Coat Weight': 1.}),
    'lava': (.80, 0, 'lava', 2.4, .8, .3, {}), 'glow': (.5, 0, None, 1, 0, 0, {}), 'plaster': (.88, 0, 'noise', 5, .16, .10, {}), 'tile': (.38, 0, 'tile', .9, .5, .10, {}),
}
PATTERNS = ('stripes', 'bands', 'spots', 'checker', 'camo', 'panels', 'stars', 'fade', 'circuit', 'stitches')
HAIR = ('messy', 'ponytail', 'short', 'bob', 'spiky', 'long', 'mohawk', 'swept', 'none')
FROM_CAST = {'short': 'hair_short', 'bob': 'hair_bob'}


# ------------------------------------------------------------ colour and texture
def _deep(rgb):
    """Paint that films as the colour asked for. Film light burns bright paint out and crushes dark paint, so bright starts lower and dark higher."""
    return tuple(PAINT * min(1., max(0., c)) ** 1.7 for c in rgb)


def surface(kind, rgb, second=None, pattern=None, size=1., glow=0., real=None):
    """A painted material: worn light edges, darker undersides, real grain, and an optional pattern in a second colour.

    `real` is (roughness, metal) for a set or a cast member whose colours already suit the film light. They keep both, and gain the grain.
    """
    import bpy
    second = second or tuple(c * .45 for c in rgb)
    name = f'S {kind} {tuple(round(c, 3) for c in (*rgb, *second))} {pattern} {size:.2f} {glow:.1f} {real}'
    m = bpy.data.materials.get(name)
    if m:
        return m
    rough, metal, grain, scale, depth, spread, more = SURFACES[kind]
    rough, metal = real or (rough, metal)
    film = tuple if real else _deep
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    bsdf = nt.nodes['Principled BSDF']

    def node(kind_, inputs=None, **props):
        n = nt.nodes.new('ShaderNode' + kind_)
        for k, v in props.items():
            setattr(n, k, v)
        for k, v in (inputs or {}).items():
            if hasattr(v, 'is_output'):
                nt.links.new(v, n.inputs[k])
            else:
                n.inputs[k].default_value = v
        return n

    def maths(op, a, b=0., c=None):
        return node('Math', {0: a, 1: b, **({2: c} if c is not None else {})}, operation=op).outputs[0]

    def mix(k, a, b):
        n = node('Mix', data_type='RGBA')
        for i, v in ((0, k), (6, a), (7, b)):
            if hasattr(v, 'is_output'):
                nt.links.new(v, n.inputs[i])
            else:
                n.inputs[i].default_value = v if i == 0 else (*v, 1)
        return n.outputs[2]
    place = node('Attribute', attribute_name='Spot').outputs['Vector']
    edge = node('Attribute', attribute_name='Edge').outputs['Fac']
    low = node('Attribute', attribute_name='Low').outputs['Fac']

    def at(k, stretch=(1, 1, 1)):
        return node('Mapping', {'Vector': place, 'Scale': tuple(k * s for s in stretch)}).outputs[0]

    def noise(k, stretch=(1, 1, 1), detail=3.):
        return node('TexNoise', {'Vector': at(k, stretch), 'Scale': 1., 'Detail': detail}).outputs[0]

    def cells(k, feature='F1'):
        return node('TexVoronoi', {'Vector': at(k), 'Scale': 1.}, feature=feature).outputs[0]

    def wave(k, axis, bend=0.):
        return node('TexWave', {'Vector': at(k), 'Scale': 1., 'Distortion': bend}, bands_direction=axis).outputs[1]

    def dashes(k):
        """A row of thread just inside the top and the bottom of a piece. They run round it, whichever way it faces."""
        x, y, _ = node('SeparateXYZ', {0: at(k * 3)}).outputs
        rows = [maths('MULTIPLY', maths('GREATER_THAN', low, a), maths('LESS_THAN', low, b)) for a, b in ((.10, .17), (.80, .87))]
        return maths('MULTIPLY', maths('LESS_THAN', maths('FRACT', maths('ADD', x, y)), .62), maths('MAXIMUM', *rows))
    step = lambda v, a, b: node('MapRange', {0: v, 1: a, 2: b}, interpolation_type='SMOOTHSTEP').outputs[0]
    base = tuple(c / PAINT for c in _deep(rgb)) if metal and not real else film(rgb)      # metal shows the room, not its paint
    light, dark = tuple(min(1., c * (1 + spread) + .02 * spread) for c in base), tuple(c * (1 - spread) for c in base)

    def tiles():
        """1 on a tile, 0 in the grout, on a wall or a floor. The axis a face looks along draws no line, or the whole face could be grout."""
        spot, way = (node('SeparateXYZ', {0: v}).outputs for v in (at(scale), node('NewGeometry').outputs['Normal']))
        lines = [maths('MULTIPLY', step(maths('ABSOLUTE', maths('SUBTRACT', maths('FRACT', maths('ADD', p, .37)), .5)), .47, .485), maths('LESS_THAN', maths('ABSOLUTE', n), .5)) for p, n in zip(spot, way)]
        return maths('SUBTRACT', 1., maths('MAXIMUM', maths('MAXIMUM', lines[0], lines[1]), lines[2]))
    tone = noise(1.7 if grain != 'rock' else 2.4)
    bump = {None: None, 'noise': lambda: noise(scale), 'brushed': lambda: noise(scale, (.35, .35, 6.)), 'cells': lambda: cells(scale), 'rock': lambda: cells(scale),
            'scales': lambda: maths('SUBTRACT', 1., cells(scale)), 'fur': lambda: noise(scale, (2.2, 2.2, .30), 5.), 'wood': lambda: wave(scale, 'X', 5.),
            'weave': lambda: maths('MULTIPLY', wave(scale, 'X'), wave(scale, 'Z')), 'lava': lambda: cells(scale, 'DISTANCE_TO_EDGE'), 'tile': tiles}[grain]
    bump = bump() if bump else None
    colour = mix(step(tone, .32, .68), dark, light)
    if grain in ('scales', 'fur', 'wood', 'rock', 'cells') and bump:
        colour = mix(step(bump, .2, .8) if grain != 'scales' else step(bump, .3, .75), tuple(c * (1 - .9 * spread) for c in base), colour)
    elif grain == 'weave':
        colour = mix(step(bump, .05, .5), tuple(c * (1 - 1.6 * spread) for c in base), colour)
        colour = mix(maths('MULTIPLY', step(noise(1.1, (1., 1., .4)), .54, .74), .30), colour, tuple(c * .55 for c in base))      # soft painted folds
    elif grain == 'tile':
        colour = mix(bump, tuple(c * .5 for c in base), colour)
    if pattern:
        k = 1.6 / max(.05, size)
        mask = {
            'stripes': lambda: step(wave(k * .8, 'Z', 1.6), .55, .62), 'bands': lambda: step(wave(k * .8, 'Z'), .5, .53),
            'spots': lambda: step(cells(k), .34, .30), 'checker': lambda: node('TexChecker', {'Vector': at(k), 'Scale': 1.}).outputs[1],
            'camo': lambda: step(noise(k, detail=1.), .52, .54), 'panels': lambda: step(node('TexBrick', {'Vector': at(k, (1, 1, 1)), 'Scale': 1., 'Mortar Size': .03}).outputs[1], .4, .6),
            'stars': lambda: step(cells(k * 2.2), .10, .06), 'fade': lambda: low,
            'circuit': lambda: step(cells(k * 1.2, 'DISTANCE_TO_EDGE'), .05, .03), 'stitches': lambda: dashes(k)}[pattern]()
        colour = mix(mask, colour, film(second))
    # Hand painted shading: undersides darker, worn edges lighter.
    colour = mix(maths('MULTIPLY', low, .22), colour, tuple(c * .30 for c in base))
    if kind not in ('glow', 'glass', 'slime', 'hair'):
        bright = tuple(min(1., c * (1.9 if metal else 1.45) + (.05 if metal else .025)) for c in base)
        colour = mix(maths('MULTIPLY', edge, .38), colour, bright)
    nt.links.new(colour, bsdf.inputs['Base Color'])
    bsdf.inputs['Roughness'].default_value, bsdf.inputs['Metallic'].default_value = rough, metal
    for k, v in more.items():
        bsdf.inputs[k].default_value = v
    if bump and depth:
        b = node('Bump', {'Strength': depth * .55, 'Distance': .05, 'Height': bump})
        nt.links.new(b.outputs[0], bsdf.inputs['Normal'])
    if kind == 'lava':
        cracks = step(bump, .10, .02)
        nt.links.new(mix(cracks, (0, 0, 0), (1., .22, .02)), bsdf.inputs['Emission Color'])
        bsdf.inputs['Emission Strength'].default_value = glow or 4.
    elif pattern == 'circuit' and glow:
        nt.links.new(mix(mask, (0, 0, 0), _deep(second)), bsdf.inputs['Emission Color'])
        bsdf.inputs['Emission Strength'].default_value = glow
    elif glow or kind == 'glow':
        bsdf.inputs['Emission Color'].default_value, bsdf.inputs['Emission Strength'].default_value = (*(c / (1 if metal or real else PAINT) for c in base), 1), glow or 2.2
    return m


# ------------------------------------------------------------ geometry
def _curve(points, steps=6):
    """A smooth line through the points. Each point may carry extra numbers, such as a radius."""
    p = [points[0], *points, points[-1]]
    out = []
    for a, b, c, d in zip(p, p[1:], p[2:], p[3:]):
        for j in range(steps):
            t = j / steps
            out.append(tuple(y + .5 * t * ((z - x) + t * ((2 * x - 5 * y + 4 * z - w) + t * (3 * (y - z) + w - x))) for x, y, z, w in zip(a, b, c, d)))
    return [*out, tuple(points[-1])]


def _loft(bm, rings):
    rows = [[bm.verts.new(p) for p in ring] for ring in rings]
    n = len(rows[0])
    for a, b in zip(rows, rows[1:]):
        for i in range(n):
            bm.faces.new((a[i], a[(i + 1) % n], b[(i + 1) % n], b[i]))
    bm.faces.new(rows[0][::-1]), bm.faces.new(rows[-1])


def _shape(bm, s):
    """Fill `bm` with one shape around its own origin. Returns the default edge rounding."""
    from mathutils import Vector
    import bmesh
    kind = s['kind']
    if kind == 'box':
        (w, d, h), (tx, ty) = (v / 2 for v in s['size']), s.get('taper', (1, 1))
        lean = s.get('lean', (0, 0))
        _loft(bm, [[(x * w * k, y * d * q, 0) for x, y in ((-1, -1), (1, -1), (1, 1), (-1, 1))] for k, q in ((1, 1), (tx, ty))])
        bm.verts.ensure_lookup_table()
        for i, v in enumerate(bm.verts):
            v.co.z = -h if i < 4 else h
            if i >= 4:
                v.co.x, v.co.y = v.co.x + lean[0], v.co.y + lean[1]
        return min(.07, min(w, d, h) * .5)
    if kind == 'ball':
        w, d, h = (v / 2 for v in s['size'])
        lo, hi = s.get('cut', (0, 1))
        m, n, rings = 14, 28, []
        for j in range(m + 1):
            a = pi * (lo + (hi - lo) * j / m) - pi / 2
            r = max(.004, cos(a))
            rings.append([(w * r * cos(tau * i / n), d * r * sin(tau * i / n), h * sin(a)) for i in range(n)])
        _loft(bm, rings)
        return .03 if (lo, hi) != (0, 1) else 0.
    if kind == 'cone':
        r, top, h, n = s['r'], s.get('r2', 0.), s['high'], int(s.get('sides', 24))
        _loft(bm, [[(max(.004, q) * cos(tau * (i + .5) / n), max(.004, q) * sin(tau * (i + .5) / n), z) for i in range(n)] for q, z in ((r, 0.), (top, h))])
        return 0. if top < .02 and n > 8 else min(.04, h * .3, max(r, top) * .3)
    if kind == 'tube':
        path, r = s['path'], s.get('r', .1)
        rs = [r] * len(path) if isinstance(r, (int, float)) else [r[min(len(r) - 1, round(i * (len(r) - 1) / max(1, len(path) - 1)))] for i in range(len(path))]
        line, n, flat = _curve([(*p, q) for p, q in zip(path, rs)]), int(s.get('sides', 14)), s.get('flat', 1.)
        rings, side = [], None
        for i, p in enumerate(line):
            way = Vector(line[min(i + 1, len(line) - 1)][:3]) - Vector(line[max(i - 1, 0)][:3])
            way = way.normalized() if way.length > 1e-6 else Vector((0, 0, 1))
            side = way.cross(side.cross(way)) if side else way.cross(Vector(s.get('out', (0, 1, 0))))      # carried along, so the tube never twists
            if side.length < 1e-3:
                side = way.cross(Vector((1, 0, 0)))
            side.normalize()
            up = way.cross(side) * flat
            rings.append([Vector(p[:3]) + max(.004, p[3]) * (side * cos(tau * k / n) + up * sin(tau * k / n)) for k in range(n)])
        _loft(bm, rings)
        return 0.
    if kind == 'loft':
        keys = [(q['z'], q['w'] / 2, q['d'] / 2, q.get('x', 0.), q.get('y', 0.), q.get('round', .5)) for q in s['sections']]
        rows, n, rings = _curve(keys, 5) if s.get('smooth', True) and len(keys) > 2 else keys, 36, []
        for z, w, d, x, y, soft in rows:
            e = 2 / (2 + 9 * (1 - min(1., max(0., soft))) ** 1.5)
            part = lambda c: (abs(c) ** e) * (1 if c >= 0 else -1)
            rings.append([(x + max(.004, w) * part(cos(tau * i / n)), y + max(.004, d) * part(sin(tau * i / n)), z) for i in range(n)])
        _loft(bm, rings)
        return .03
    if kind == 'plate':
        pts, thick = [tuple(p) for p in s['points']], s.get('thick', .1)
        for _ in range(int(s.get('smooth', 0))):
            pts = [q for a, b in zip(pts, pts[1:] + pts[:1]) for q in (tuple(.75 * u + .25 * v for u, v in zip(a, b)), tuple(.25 * u + .75 * v for u, v in zip(a, b)))]
        if sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(pts, pts[1:] + pts[:1])) < 0:
            pts = pts[::-1]
        front, back = [bm.verts.new((x, -thick / 2, z)) for x, z in pts], [bm.verts.new((x, thick / 2, z)) for x, z in pts]
        bm.faces.new(front), bm.faces.new(back[::-1])
        for i in range(len(pts)):
            k = (i + 1) % len(pts)
            bm.faces.new((front[k], front[i], back[i], back[k]))
        return min(.04, thick * .35)
    if kind == 'ring':
        r, thick, n, k = s['r'], s.get('thick', .08), 36, 12
        tall = s.get('tall', thick)
        v = [[bm.verts.new(((r + thick * cos(tau * j / k)) * cos(tau * i / n), (r + thick * cos(tau * j / k)) * sin(tau * i / n), tall * sin(tau * j / k))) for j in range(k)] for i in range(n)]
        for i in range(n):
            for j in range(k):
                bm.faces.new((v[i][j], v[(i + 1) % n][j], v[(i + 1) % n][(j + 1) % k], v[i][(j + 1) % k]))
        return 0.
    if kind in ('cloth', 'skirt'):
        high, folds, deep, ragged = s['high'], s.get('folds', 5), s.get('depth', .09), s.get('ragged', 0.)
        nx, nz = (64, 10) if kind == 'skirt' else (40, 12)
        sides = []
        for skin in (0., .035):
            grid = []
            for j in range(nz + 1):
                v = j / nz
                row = []
                for i in range(nx + (kind == 'cloth')):
                    u = i / nx
                    tear = 1 - ragged * v * (.5 + .5 * sin(u * folds * 9.1) * sin(u * 23 + 1)) * (v > .7)
                    if kind == 'cloth':
                        w = s['wide'] * (1 - v) + s.get('wide2', s['wide'] * 1.35) * v
                        row.append(bm.verts.new(((u - .5) * w, deep * sin(u * pi * folds) * (.25 + v) + s.get('flare', .25) * v * v + .14 * (2 * u - 1) ** 2 * -1 + skin, -high * v * tear)))
                    else:
                        r = s['r'] * (1 - v) + s.get('r2', s['r'] * 1.4) * v + deep * sin(u * tau * folds) * v + skin
                        row.append(bm.verts.new((r * cos(tau * u), r * s.get('flat', .7) * sin(tau * u), -high * v * tear)))
                grid.append(row)
            sides.append(grid)
        m, shut = len(sides[0][0]), kind == 'skirt'
        for k, grid in enumerate(sides):
            for a, b in zip(grid, grid[1:]):
                for i in range(m if shut else m - 1):
                    q = (a[i], b[i], b[(i + 1) % m], a[(i + 1) % m])
                    bm.faces.new(q if k == 0 else q[::-1])
        a, b = sides
        for row in (0, nz):
            for i in range(m if shut else m - 1):
                bm.faces.new((a[row][i], a[row][(i + 1) % m], b[row][(i + 1) % m], b[row][i]))
        if not shut:
            for i in (0, m - 1):
                for j in range(nz):
                    bm.faces.new((a[j][i], a[j + 1][i], b[j + 1][i], b[j][i]))
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        return 0.
    if kind == 'picture':
        w, h = s['size']
        n = 24
        rows = [[bm.verts.new((-w / 2 + w * i / n, 0, z)) for i in range(n + 1)] for z in (-h / 2, h / 2)]
        uv = bm.loops.layers.uv.new('UVMap')
        for i in range(n):
            f = bm.faces.new((rows[0][i], rows[0][i + 1], rows[1][i + 1], rows[1][i]))
            for loop, at in zip(f.loops, ((i, 0), (i + 1, 0), (i + 1, 1), (i, 1))):
                loop[uv].uv = at[0] / n, at[1]
        return 0.
    if kind == 'letters':
        import bpy
        from stage import ROOT
        curve = bpy.data.curves.new('Letters', 'FONT')
        curve.body, curve.size, curve.align_x, curve.align_y, curve.extrude = str(s['text']), s.get('size', .5), 'CENTER', 'CENTER', s.get('thick', .06) / 2
        font = ROOT / 'assets' / 'font' / 'Montserrat.ttf'
        if font.is_file():
            curve.font = bpy.data.fonts.load(str(font), check_existing=True)
        ob = bpy.data.objects.new('Letters', curve)
        bm.from_mesh(ob.to_mesh())
        for v in bm.verts:
            v.co = Vector((v.co.x, -v.co.z, v.co.y))
        bpy.data.objects.remove(ob), bpy.data.curves.remove(curve)
        return 0.
    raise ValueError(f'unknown shape {kind}')


def mesh(s, mirrored=False, extra=None):
    """One finished mesh for a shape: rounded edges, smooth shading and the paint marks the materials read."""
    import bmesh
    import bpy
    from mathutils import Euler, Matrix, Vector
    bm = bmesh.new()
    bevel = s.get('bevel', _shape(bm, s))
    wrap = s.get('wrap')
    if wrap and s['kind'] != 'picture':
        # Bend it around an upright pole, so a visor hugs a head and a plate hugs a chest.
        reach = max(abs(v.co.x) for v in bm.verts)
        n = max(2, int(reach * 2 / max(.05, wrap * .14)))
        for i in range(1, n):
            bmesh.ops.bisect_plane(bm, geom=[*bm.verts, *bm.edges, *bm.faces], plane_co=(-reach + 2 * reach * i / n, 0, 0), plane_no=(1, 0, 0))
    worn = bm.verts.layers.float.new('Edge')
    if bevel:
        sharp = [e for e in bm.edges if len(e.link_faces) == 2 and e.calc_face_angle(0.) > radians(32)]
        if sharp:
            made = bmesh.ops.bevel(bm, geom=sharp, offset=bevel, segments=3, profile=.6, affect='EDGES', clamp_overlap=True)
            new = set(made['faces'])
            for f in new:
                for v in f.verts:
                    v[worn] = 1. if all(q in new for q in v.link_faces) else .25
    if wrap:
        for v in bm.verts:
            a, r = v.co.x / wrap, wrap - v.co.y
            v.co.x, v.co.y = r * sin(a), -r * cos(a)
    zs = [v.co.z for v in bm.verts]
    lo, hi = min(zs), max(zs)
    low = bm.verts.layers.float.new('Low')
    for v in bm.verts:
        v[low] = (1 - (v.co.z - lo) / max(1e-4, hi - lo)) ** 1.6
    move = Matrix.Translation(Vector(s.get('at', (0, 0, 0)))) @ Euler([radians(a) for a in s.get('turn', (0, 0, 0))]).to_matrix().to_4x4()
    move = move @ Matrix.Scale(float(s.get('scale', 1.)), 4)
    if extra:
        move = extra @ move
    if mirrored:
        move = Matrix.Diagonal((-1, 1, 1, 1)) @ move
    bm.transform(move)
    if mirrored:
        bmesh.ops.reverse_faces(bm, faces=bm.faces)
    spot = bm.verts.layers.float_vector.new('Spot')      # where the paint sits. It stays put when pieces are joined or bent
    shift = (sum(map(ord, s['kind'])) * .37 + len(str(s.get('at')))) % 7
    for v in bm.verts:
        v[spot] = v.co + Vector((shift, 0, 0))
    me = bpy.data.meshes.new(s.get('name', s['kind'].title()))
    bm.to_mesh(me)
    bm.free()
    for p in me.polygons:
        p.use_smooth = True
    me.set_sharp_from_angle(angle=radians(48))
    return me


def spread(s):
    """Every copy of a shape, as (mirrored, extra move)."""
    from mathutils import Euler, Matrix, Vector
    moves = [Matrix.Identity(4)]
    if s.get('around'):
        n = int(s['around'])
        arc, start = s.get('arc', 360), s.get('from', 0)
        moves = [Matrix.Rotation(radians(start + arc * i / (n if arc == 360 else max(1, n - 1))), 4, 'Z') for i in range(n)]
    if s.get('copies'):
        c, n = s['copies'], int(s['copies']['n'])
        at = Matrix.Translation(Vector(s.get('at', (0, 0, 0))))
        each = []
        for i in range(n):
            turn = Euler([radians(a * i) for a in c.get('turn', (0, 0, 0))]).to_matrix().to_4x4()
            each.append(Matrix.Translation(Vector(c.get('step', (0, 0, 0))) * i) @ at @ turn @ Matrix.Scale(float(c.get('scale', 1.)) ** i, 4) @ at.inverted())
        moves = [m @ e for m in moves for e in each]
    return [(flip, m) for m in moves for flip in ((False, True) if s.get('mirror') else (False,))]


def hang(s, flip=False):
    """Every copy of a swinging shape, as (mirrored, extra move, hinge). Each copy swings from its own hinge, on its own side."""
    from mathutils import Matrix, Vector
    out = []
    for mirrored, move in spread(s):
        hinge = move @ Matrix.Translation(Vector(s.get('at', (0, 0, 0))))
        if mirrored != flip:
            hinge = Matrix.Diagonal((-1, 1, 1, 1)) @ hinge
        out.append((mirrored != flip, move, hinge.translation.copy()))
    return out


def pivot(s):
    """Where a jaw turns, from the middle of the head. Every copy of the shape turns around the same place."""
    from mathutils import Vector
    return Vector(s.get('hinge') or s.get('at', (0, 0, 0)))


def picture(file, kind='cloth', glow=0.):
    """Painted art as a surface: clothes, emblems, screens and faces drawn by an image model."""
    import bpy
    glow = glow or (2.2 if kind == 'glow' else 0.)
    name = f'P {file} {kind} {glow:.1f}'
    m = bpy.data.materials.get(name)
    if m:
        return m
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt, (rough, metal, *_, more) = m.node_tree, SURFACES[kind]
    b, tex, gamma, level = nt.nodes['Principled BSDF'], nt.nodes.new('ShaderNodeTexImage'), nt.nodes.new('ShaderNodeGamma'), nt.nodes.new('ShaderNodeMix')
    tex.image, tex.extension = bpy.data.images.load(str(file), check_existing=True), 'EXTEND'
    gamma.inputs[1].default_value = 1.7 / 2.2      # the same paint as `_deep`, so art and plain parts match
    level.data_type, level.inputs[0].default_value, level.inputs[6].default_value = 'RGBA', PAINT, (0, 0, 0, 1)
    nt.links.new(tex.outputs[0], gamma.inputs[0]), nt.links.new(gamma.outputs[0], level.inputs[7]), nt.links.new(level.outputs[2], b.inputs['Base Color'])
    for k, v in more.items():
        b.inputs[k].default_value = v
    b.inputs['Roughness'].default_value, b.inputs['Metallic'].default_value = rough, metal
    if tex.image.channels == 4 and tex.image.depth == 32:
        nt.links.new(tex.outputs[1], b.inputs['Alpha'])
        m.surface_render_method = 'DITHERED'
    if glow:
        nt.links.new(gamma.outputs[0], b.inputs['Emission Color'])
        b.inputs['Emission Strength'].default_value = glow
    return m


def paint(s, fallback):
    if s.get('kind') == 'picture':
        import designs
        return picture(designs.art(s['file']), s.get('material', 'cloth'), float(s.get('glow', 0.)))
    return surface(s.get('material', 'plastic'), tuple(s.get('color') or fallback), s.get('color2'), s.get('pattern'), float(s.get('pattern_size', 1.)), float(s.get('glow', 0.)))


def mark(ob, at=(0, 0, 0), stud=1.):
    """Give a mesh from somewhere else the paint marks the materials need. `at` and `stud` say where it stands and how long a stud is there,
    so the grain runs on from one piece of a wall to the next at the right size."""
    me = ob.data
    if 'Spot' in me.attributes or not me.vertices:
        return
    import numpy as np
    n = len(me.vertices)
    co = np.empty(n * 3, np.float32)
    me.vertices.foreach_get('co', co)
    z = co[2::3]
    me.attributes.new('Spot', 'FLOAT_VECTOR', 'POINT').data.foreach_set('vector', (co + np.tile(np.asarray(at, np.float32), n)) / stud)
    me.attributes.new('Low', 'FLOAT', 'POINT').data.foreach_set('value', (1 - (z - z.min()) / max(1e-4, float(np.ptp(z)))) ** 1.6)
    me.attributes.new('Edge', 'FLOAT', 'POINT').data.foreach_set('value', np.zeros(n, np.float32))


def hair(style, rgb, seed=1):
    """Flat locks of hair in layers on a head, for the styles the cast does not wear."""
    import random
    pick, out = random.Random(seed), []

    def lock(path, r, tone=1., face=(0, 1, 0), flat=.28):
        """`face` is the way the broad side looks, so a lock lies on the head like a strip and never stands on its edge."""
        out.append({'on': 'head', 'kind': 'tube', 'path': path, 'r': [r * .8, r, r * .8, .01], 'flat': flat, 'out': face, 'color': [min(1, c * tone) for c in rgb], 'material': 'hair', 'sides': 10})
    cap = {'on': 'head', 'kind': 'ball', 'size': [1.5, 1.5, 1.3], 'cut': [.5, 1], 'at': [0, .04, .12], 'color': [c * .7 for c in rgb], 'material': 'hair'}
    out.append(cap)
    if style == 'mohawk':
        for i in range(13):
            a = radians(-48 + 13.4 * i)
            y, z = .66 * sin(a), .12 + .62 * cos(a)
            lock([[0, y, z], [pick.uniform(-.05, .05), y * 1.5, z + .42 * cos(a)], [0, y * 1.9 + .18, z + .78 * max(.2, cos(a))]], .17, pick.choice((.85, 1, 1.15)), (1, 0, 0), .5)
        cap['size'] = [1.43, 1.43, 1.24]
        return out
    n = 56      # many thin ones read as strands. A few fat ones read as plastic
    for i in range(n if style != 'swept' else 43):
        a = tau * i * .381966
        rise = 1 - (i + .5) / n * .98      # 1 on the crown, 0 at the hairline
        r = .72 * (1 - rise ** 2) ** .5
        x, y, z = r * sin(a), r * cos(a), .10 + .62 * rise
        face, away = y < -.34, (x, y, .72 * rise)
        if style == 'spiky':
            far = pick.uniform(.45, .85) * (.55 if face else 1)
            up = .5 + .5 * rise
            lock([[x * .9, y * .9, z], [x * 1.25, y * 1.2, z + far * .55 * up], [x * (1.3 + far * .55), y * (1.25 + far * .5) + .05, z + far * up + (-.25 if face else .05)]], .17, pick.choice((.82, 1, 1, 1.2)), (0, .2, 1), .42)
        elif style == 'swept':
            lock([[x, y * .9 - .05, z], [x * 1.12 + .10, y + .22, z + .20], [x * 1.15 + .18, y + .62, z + .14], [x * 1.1 + .1, y + .95, z - .12]], .18, pick.choice((.82, 1, 1, 1.2)), away)
        elif style == 'long':
            if face:
                lock([[x * .6, -.5, .62], [x * 1.1, -.76, .42], [x * 1.5, -.72, .16]], .13, pick.choice((.9, 1.1)), (0, -1, .5))
            else:
                down = pick.uniform(1.5, 2.1) * (1 if y > -.1 else .7)
                lock([[x * .5, y * .5, .70], [x * 1.16, y * 1.16, .30], [x * 1.22, y * 1.22, -down * .5], [x * 1.1, y * 1.28, -down]], .20, pick.choice((.82, 1, 1, 1.15)), (x, y, .3))
    return out


# ------------------------------------------------------------ people on the cast's rig
def figure(name, design):
    """The cast's rig, hands, walk and face with this design's own body, clothes and shapes. Returns an Actor."""
    from productions import recurring_cast as cast
    from productions.wall_cast import Actor
    look, hide = design.get('body') or {}, set(design.get('hide') or [])
    skin = (look.get('head') or {}).get('color', (.86, .66, .50))

    def part(key, fallback):
        return {'color': fallback, 'material': 'cloth', **(look.get(key) or {})}
    top = part('torso', (.3, .32, .4))
    wears = {'head': {'material': 'skin', 'color': skin, **(look.get('head') or {})}, 'torso': top, 'arms': part('arms', top['color']),
             'hands': {'material': 'skin', 'color': skin, **(look.get('hands') or {})}, 'legs': part('legs', (.18, .19, .24)), 'feet': {'material': 'rubber', 'color': (.12, .12, .14), **(look.get('feet') or {})}}
    style, tone = (design.get('hair') or {}).get('style', 'none'), (design.get('hair') or {}).get('color', (.13, .12, .14))

    class Kit(cast._Kit):
        def dress(self):
            box = self.box
            self.bone = 'Torso'
            if 'torso' not in hide:
                box('Torso', (0, 0, 3), (2, 1, 2), 'torso', .09)
                box('Neck', (0, 0, 4.012), (.76, .68, .22), 'head', .085)
            for s, side in ((1, '.L'), (-1, '.R')):
                self.bone, x = 'Arm' + side, 1.49 * s
                if 'arms' not in hide:
                    box('Sleeve' + side, (x, 0, 3.285), (.985, .98, 1.437), 'arms', .09, 'Elbow' + side)
                self.bone = 'Elbow' + side
                if 'hands' not in hide:
                    box('Hand' + side, (x, 0, 2.27), (.90, .91, .60), 'hands', .10)
                self.bone, x = 'Leg' + side, .505 * s
                if 'legs' not in hide:
                    box('Leg' + side, (x, 0, 1.17), (.985, .98, 1.72), 'legs', .08, 'Knee' + side)
                self.bone = 'Knee' + side
                # Something must always stand on the floor, or the feet cannot be locked to it.
                box('Shoe' + side, (x, -.055, .20), (.98, 1.12, .40), 'feet', .10)

        def hair(self):
            if style in ('messy', 'ponytail', *FROM_CAST):
                self.variant = {'messy': next(iter(cast.CAST_SPECS)), 'ponytail': list(cast.CAST_SPECS)[1]}.get(style, name)
                super().hair()
    paint_ = {'skin': skin, 'shirt': top['color'], 'shirt_trim': top['color'], 'pants': wears['legs']['color'], 'shoes': wears['feet']['color'], 'hair': tone, 'accent': tone}
    spec = {'scale': (1, 1, 1), **paint_, **({'hat': FROM_CAST[style]} if style in FROM_CAST else {})}
    kit = Kit(name, spec)
    for key, p in wears.items():
        kit.m[key] = paint(p, skin)
    kit.m['skin'] = kit.m['head']
    kit.face('neutral'), kit.hair(), kit.dress()
    for ob in kit.col.objects:
        if ob.type == 'MESH':
            mark(ob)
    actor = Actor(name, kit.arm)
    actor.kit, actor.sway, actor.hinged, actor.loose, actor.mask = kit, [], [], [], None
    shapes = list(design.get('shapes') or [])
    if style in ('spiky', 'long', 'mohawk', 'swept'):
        shapes = hair(style, tone, sum(map(ord, name))) + shapes
    if 'head' in hide:
        for ob in kit.col.objects:
            if ob.name.startswith(name + '_Head'):
                ob.hide_render = True
    for s in shapes:
        limb = s['on'] in LIMBS
        for side in ([s['side']] if s.get('side') else 'LR') if limb else ('',):
            _mount(actor, s, side)
    _expression(actor, design)
    return actor


def _mount(actor, s, side):
    """Put a shape and all its copies on a body part of the cast's rig."""
    import bpy
    kit = actor.kit
    (x, y, z), bone = PARTS[s['on']]
    flip = side == 'R'
    kit.bone = bone.format(s=side)
    from mathutils import Matrix
    centre = Matrix.Translation((-x if flip else x, y, z))
    look, jaw = paint(s, (.5, .5, .5)), None
    if s.get('jaw'):
        jaw = bpy.data.objects.new('Jaw', None)
        kit.attach(jaw)
        jaw.location = centre @ pivot(s)
        actor.hinged.append((jaw, float(s['jaw'])))
    for mirrored, move, hinge in hang(s, flip):
        me = mesh(s, mirrored, move)
        me.materials.append(look)
        ob = bpy.data.objects.new(kit.name + '_' + me.name, me)
        if jaw:
            me.transform(Matrix.Translation(-pivot(s)))
            kit.col.objects.link(ob)
            ob.parent = jaw
        elif s.get('sway'):
            root = bpy.data.objects.new('Sway', None)
            kit.attach(root)
            root.location = centre @ hinge
            actor.sway.append((root, float(s['sway']), len(actor.sway) * .7, root.location.copy()))
            me.transform(Matrix.Translation(-hinge))
            kit.col.objects.link(ob)
            ob.parent = root
        else:
            me.transform(centre)
            kit.attach(ob)
            if s['on'] == 'foot':
                actor.shoes['.' + side].append(ob)
        if s['kind'] in ('box', 'plate'):
            ob.modifiers.new('Flat panels', 'WEIGHTED_NORMAL').keep_sharp = True


def _expression(actor, design):
    """Drawn faces can change their ink. Sculpted ones get real eyes, brows and a mouth."""
    import bpy
    face, kit = design.get('face') or {}, actor.kit
    plane = actor._face.mesh
    if face.get('style', 'drawn') == 'drawn' and 'head' not in (design.get('hide') or []):
        if face.get('ink') or face.get('white') or face.get('glow'):
            for m in {m.name: m for m in (*plane.materials, *(q for q in bpy.data.materials if q.name.startswith(kit.name + '_Face')))}.values():
                nt = m.node_tree
                tex, bsdf = nt.nodes['FaceTexture'], next(n for n in nt.nodes if n.type == 'BSDF_PRINCIPLED')
                grey, mix = nt.nodes.new('ShaderNodeRGBToBW'), nt.nodes.new('ShaderNodeMix')
                mix.data_type = 'RGBA'
                mix.inputs[6].default_value, mix.inputs[7].default_value = (*_deep(face.get('ink') or (.13, .10, .15)), 1), (*_deep(face.get('white') or (1, 1, 1)), 1)
                nt.links.new(tex.outputs['Color'], grey.inputs[0]), nt.links.new(grey.outputs[0], mix.inputs[0])
                nt.links.new(mix.outputs[2], bsdf.inputs['Base Color'])
                if face.get('glow'):
                    nt.links.new(mix.outputs[2], bsdf.inputs['Emission Color'])
                    bsdf.inputs['Emission Strength'].default_value = float(face['glow'])
        return
    for ob in kit.col.objects:
        if ob.data is plane:
            ob.hide_render = True
    from creatures import Face
    from stage import Builder
    spec = {'mouth': 'plain', 'eyes': 2, **face}
    mask = actor.mask = Face.__new__(Face)
    mask.b = Builder.__new__(Builder)
    mask.b.coll = kit.col
    head = (design.get('body') or {}).get('head') or {}
    mask.prepare(spec, head.get('color', (.86, .66, .50)), face.get('trim'))
    kit.bone = 'Head'
    root = bpy.data.objects.new('Mask', None)
    kit.attach(root)
    x, y, z = face.get('at', (0, 0, 0))
    root.location, root.scale = (x, y, 4.64 + z), (1 / STUD,) * 3
    mask.face(root, float(face.get('wide', 1.25)) * STUD, 0., -.712 * STUD, float(face.get('tall', 1.15)) * STUD, face.get('round', 'head' not in (design.get('hide') or [])))
    actor.loose = mask.loose
    for cap, *_ in mask.caps:      # lids are the same skin as the head
        for ob in cap.children:
            if ob.name.startswith('Lid'):
                ob.data.materials.clear()
                ob.data.materials.append(surface(head.get('material', 'skin'), head.get('color', (.86, .66, .50))))


# ------------------------------------------------------------ shapes on the other bodies
def cover(body, design):
    """Paint a beast, serpent, crawler, floater, brute or blob with real materials and add the design's shapes."""
    import bpy
    from mathutils import Matrix
    k, look, hide = 1.8 / 5.75, design.get('body') or {}, set(design.get('hide') or [])
    main = {'material': 'skin', **(look.get('torso') or {}), **(look.get('head') or {})}
    grain = main['material']
    faces = {*body.loose}
    for j in (*body.lids, *(b[0] for b in body.brows), *body.jaws, *([body.mouth] if body.mouth else [])):      # tusks hang on the mouth
        faces |= {j, *j.children_recursive}
    where = {'head': (body.head, (0, 0, body.top / 2 if body.kind not in ('floater', 'crawler', 'blob') else 0))}
    where['torso'] = {'floater': (body.head, (0, 0, 0)), 'crawler': (body.body, (0, .3, 1.)), 'blob': (body.body, (0, 0, .5)), 'brute': (body.body, (0, 0, 1.04)),
                      'beast': (body.body, (0, 0, .88)), 'serpent': (body.segments[2] if body.segments else body.body, (0, 0, 0))}.get(body.kind, (body.body, (0, 0, .95)))
    limbs = {'arm': [(a[0], (0, 0, -.2), a[2]) for a in body.arms], 'forearm': [(a[1], (0, 0, -.2), a[2]) for a in body.arms], 'hand': [(a[1], (0, 0, -.5), a[2]) for a in body.arms],
             'leg': [(h, (0, 0, -high * .35), 1 if h.location.x > 0 else -1) for h, high, _ in body.legs], 'foot': [(h, (0, 0, -high + .06), 1 if h.location.x > 0 else -1) for h, high, _ in body.legs]}
    limbs['shin'] = [(h, (0, 0, -high * .68), 1 if h.location.x > 0 else -1) for h, high, _ in body.legs]
    where['hips'] = (body.arm, (0, .14, .33)) if body.kind == 'serpent' else where['torso']      # a serpent's hips are the coils on the floor
    if body.kind == 'crawler':      # its legs reach out sideways from the hip, so each part has its own middle
        for part, out, up in (('leg', .24, .20), ('shin', .617, -.235), ('foot', .76, -.70)):
            limbs[part] = [(h, (side * out, 0, up), side) for h, _, side in limbs['leg']]
    gone = {joint for key, one in (('head', where['head']), ('torso', where['torso'])) if key in hide for joint in [one[0]]} | {j for key, part in (('arms', 'arm'), ('arms', 'forearm'), ('legs', 'leg')) if key in hide for j, *_ in limbs[part]}
    if body.kind == 'serpent' and 'torso' in hide:      # every ring of the neck, and the coils it stands on
        gone |= {body.arm, *body.segments}
    if 'tail' in hide:
        gone |= {j for j, *_ in body.sway if j.name.startswith(('tail', 'tendril'))}
    shift = [v * k for v in (design.get('face') or {}).get('at', (0, 0, 0))]
    for j in (*body.lids, *(b[0] for b in body.brows), body.mouth, *getattr(body, 'jaws', ())):
        if j:
            j.location = [a + b for a, b in zip(j.location, shift)]
    body.brows[:] = [(j, side, z + shift[2], r) for j, side, z, r in body.brows]
    for ob in list(body.coll.objects):
        if ob.type != 'MESH' or ob in faces:
            continue
        if ob.parent in gone:
            bpy.data.objects.remove(ob)
            continue
        mark(ob)
        for slot in ob.material_slots:
            b = slot.material.node_tree.nodes['Principled BSDF'].inputs
            if b['Emission Strength'].default_value == 0 or b['Emission Color'].default_value[:3] == (1, 1, 1):
                rgb = tuple(c ** (1 / 2.1) for c in b['Base Color'].default_value[:3])
                metal = b['Metallic'].default_value > .3
                slot.material = surface('metal' if metal else grain, rgb, main.get('color2'), main.get('pattern') if not metal else None, float(main.get('pattern_size', 1.)), float(main.get('glow', 0.)))
        for m in ob.modifiers:
            if m.type == 'BEVEL':
                m.segments, m.width = 4, m.width * 1.25
    for s in design.get('shapes') or []:
        spots = [(*q, 'L' if q[2] > 0 else 'R') for q in limbs[s['on']]] if s['on'] in LIMBS else [(*where[s['on']], 1, '')]
        for joint, at, side, letter in spots:
            if s.get('side') and letter and s['side'] != letter:
                continue
            jaw = None
            if s.get('jaw'):
                jaw = body.joint('hinge', joint, tuple(a + k * h for a, h in zip(at, pivot(s))))
                body.hinged.append((jaw, float(s['jaw'])))
            for mirrored, move, hinge in hang(s, letter == 'R'):
                me, root = mesh(s, mirrored, move), joint
                if jaw:
                    root = jaw
                    me.transform(Matrix.Scale(k, 4) @ Matrix.Translation(-pivot(s)))
                elif s.get('sway'):
                    root = body.joint('sway', joint, tuple(a + k * h for a, h in zip(at, hinge)))
                    body.sway.append((root, .7 * len(body.sway), abs(float(s['sway']))))
                    me.transform(Matrix.Scale(k, 4) @ Matrix.Translation(-hinge))
                else:
                    me.transform(Matrix.Translation(at) @ Matrix.Scale(k, 4))
                me.materials.append(paint(s, (.5, .5, .5)))
                ob = body.b.add(me.name, me, (0, 0, 0), root)
                if s['kind'] in ('box', 'plate'):
                    ob.modifiers.new('Flat panels', 'WEIGHTED_NORMAL').keep_sharp = True


def statue(actor):
    """One still mesh of a posed figure, for a crowd. Standing copies share it, so fifty cost little more than one."""
    import bpy
    bpy.context.view_layer.update()
    ready, objects = bpy.context.evaluated_depsgraph_get(), []
    home = actor.arm.users_collection[0]
    for ob in list(home.objects):
        if ob.type == 'MESH' and not ob.hide_render:
            me = bpy.data.meshes.new_from_object(ob.evaluated_get(ready))
            me.transform(ob.matrix_world)
            new = bpy.data.objects.new('Statue', me)
            bpy.context.scene.collection.objects.link(new)
            objects.append(new)
    with bpy.context.temp_override(active_object=objects[0], object=objects[0], selected_objects=objects, selected_editable_objects=objects):
        bpy.ops.object.join()
    me = objects[0].data
    bpy.data.objects.remove(objects[0])
    for ob in list(home.objects):
        bpy.data.objects.remove(ob)
    bpy.data.collections.remove(home)
    return me

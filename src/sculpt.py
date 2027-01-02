"""Turns a character design (see designs.py) into a detailed blocky model inside Blender.

Every shape is measured in studs, like the main cast: a head is 1.4 wide and 1.2 high, a torso 2 x 1 x 2, an arm or leg 1 x 1 x 2.
Shapes sit on a body part and move with it. Each part has its own origin in its middle, +x to the right of the picture, -y to the front, +z up.
On arms and legs +x points away from the body, and one shape dresses both sides unless it has a "side".
"""
import hashlib
from math import atan2, cos, hypot, pi, radians, sin, tau
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SURFACE_DIR = ROOT / 'work' / 'surfaces'
POLYHAVEN_DIR = ROOT / 'work' / 'polyhaven'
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
FLAT_SHAPES = ('box', 'plate', 'picture')
FLAT_MIN_SPAN, FLAT_MIN_AREA = .75, .70      # studs and square studs: smaller faces skip relief
SET_MIN_SPAN, SET_MIN_AREA = .80, 1.00       # metres and square metres for large set faces (walls, floors)
DEFAULT_MAPS, DEFAULT_RELIEF = True, True
POM_STEPS = 4
POM_STEP_GROUP = 'Sculpt POM Step'
STYLISED = ('cloth', 'leather', 'metal', 'wood', 'stone', 'scales')
POLYHAVEN = {'brick': 'brick', 'concrete': 'concrete', 'plaster': 'plaster', 'asphalt': 'asphalt', 'rock': 'rock_boulder_cracked'}
MAP_SUFFIXES = ('.png', '.jpg', '.jpeg', '.webp')
# tile (per stud), normal strength, relief depth (UV units), rough spread, mean rough, mean linear luminance (None = direct multiply)
MAP_STYLE = {
    'cloth': (.90, .55, .025, .22, .50, None),
    'leather': (.85, .60, .030, .30, .50, None),
    'metal': (.55, .55, .035, .35, .50, None),
    'wood': (.45, .65, .040, .28, .50, None),
    'stone': (.50, .75, .050, .22, .50, None),
    'scales': (.75, .75, .045, .35, .50, None),
    'brick': (.26, .80, .045, .35, .53, .12),
    'concrete': (.24, .55, .025, .30, .74, .24),
    'plaster': (.28, .45, .020, .25, .92, .38),
    'asphalt': (.26, .65, .025, .35, .77, .10),
    'rock': (.25, .80, .045, .30, .80, .34),
}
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
    'brick': (.88, 0, 'rock', 3.2, .75, .28, {}), 'concrete': (.84, 0, 'noise', 4.5, .25, .14, {}), 'asphalt': (.82, 0, 'noise', 8., .35, .14, {}), 'rock': (.86, 0, 'rock', 3.0, .85, .30, {}),
}
PATTERNS = ('stripes', 'bands', 'spots', 'checker', 'camo', 'panels', 'stars', 'fade', 'circuit', 'stitches')
HAIR = ('messy', 'ponytail', 'short', 'bob', 'spiky', 'long', 'mohawk', 'swept', 'none')
FROM_CAST = {'short': 'hair_short', 'bob': 'hair_bob'}


# ------------------------------------------------------------ PBR maps and relief
def _find_map(folder, stems):
    if not folder or not Path(folder).is_dir():
        return None
    folder = Path(folder)
    for stem in stems:
        for ext in MAP_SUFFIXES:
            p = folder / f'{stem}{ext}'
            if p.is_file():
                return p
    return None


def surface_maps(kind, *, for_set=False, surface_dir=None, polyhaven_dir=None):
    """Find existing PBR maps on disk for a surface kind: color, rough, normal and height. Missing files are omitted."""
    sdir = SURFACE_DIR if surface_dir is None else Path(surface_dir)
    pdir = POLYHAVEN_DIR if polyhaven_dir is None else Path(polyhaven_dir)
    out = {}

    def scan_stylised(name):
        for slot in ('color', 'rough', 'normal', 'height'):
            if slot not in out:
                p = _find_map(sdir, (f'{name}_{slot}', f'{name}-{slot}'))
                if p:
                    out[slot] = p

    def scan_polyhaven(name):
        prefix = POLYHAVEN.get(name)
        if not prefix:
            return
        for slot, stems in (('color', (f'{prefix}_Diffuse', f'{prefix}_diff', f'{prefix}_color')),
                            ('rough', (f'{prefix}_Rough', f'{prefix}_rough')),
                            ('normal', (f'{prefix}_nor_gl', f'{prefix}_normal')),
                            ('height', (f'{prefix}_height', f'{prefix}_disp'))):
            if slot not in out:
                p = _find_map(pdir, stems)
                if p:
                    out[slot] = p
        if 'height' not in out:
            p = _find_map(sdir, (f'{name}_height', f'{prefix}_height'))
            if p:
                out['height'] = p

    if for_set and kind in POLYHAVEN:
        scan_polyhaven(kind)
        scan_stylised(kind)
    else:
        scan_stylised(kind)
        if kind in POLYHAVEN:
            scan_polyhaven(kind)
    return out


def picture_maps(file):
    """Companion normal, roughness and height maps beside painted art (e.g. torso-front-normal.png, torso-front-rough.png)."""
    p = Path(file)
    if not p.parent.is_dir():
        return {}
    out = {}
    for slot in ('normal', 'rough', 'height'):
        found = _find_map(p.parent, (f'{p.stem}-{slot}', f'{p.stem}_{slot}'))
        if found:
            out[slot] = found
    return out


def _file_digest(path):
    return hashlib.sha1(Path(path).read_bytes()).hexdigest()


def map_hashes(kinds, *, for_set=False, relief=True, surface_dir=None, polyhaven_dir=None):
    """Content hashes of every surface map file that would be read for these material kinds."""
    out = {}
    for kind in sorted({k for k in kinds if k}):
        found = surface_maps(kind, for_set=for_set, surface_dir=surface_dir, polyhaven_dir=polyhaven_dir)
        used = {slot: _file_digest(p) for slot, p in sorted(found.items()) if slot != 'height' or relief}
        if used:
            out[kind] = used
    return out


def picture_map_hashes(file, *, maps=True, relief=True):
    """Content hashes of companion maps beside a painted art file."""
    if not maps:
        return {}
    found = picture_maps(file)
    return {slot: _file_digest(p) for slot, p in sorted(found.items()) if slot != 'height' or relief}


def shape_allows_relief(s):
    """Relief (parallax occlusion mapping) belongs only on large flat faces, never small or curved shapes."""
    if not isinstance(s, dict) or s.get('kind') not in FLAT_SHAPES or s.get('wrap'):
        return False
    kind, scale = s['kind'], abs(float(s.get('scale', 1.)))
    if kind == 'picture':
        size = s.get('size') or (0, 0)
        w, h = abs(float(size[0])) * scale, abs(float(size[1])) * scale
        return min(w, h) >= FLAT_MIN_SPAN and w * h >= FLAT_MIN_AREA
    if kind == 'box':
        taper = s.get('taper', (1, 1))
        if min(float(taper[0]), float(taper[1])) < .4:
            return False
        dims = sorted((abs(float(v)) * scale for v in (s.get('size') or (0, 0, 0))), reverse=True)
        return len(dims) >= 2 and dims[1] >= FLAT_MIN_SPAN and dims[0] * dims[1] >= FLAT_MIN_AREA
    pts = [(float(x) * scale, float(z) * scale) for x, z in (s.get('points') or ())]
    if len(pts) < 3:
        return False
    xs, zs = [p[0] for p in pts], [p[1] for p in pts]
    area = .5 * abs(sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(pts, pts[1:] + pts[:1])))
    return min(max(xs) - min(xs), max(zs) - min(zs)) >= FLAT_MIN_SPAN and area >= FLAT_MIN_AREA


def box_allows_relief(lo, hi):
    """True when a set box (in metres) has a large flat face such as a wall, floor, ceiling or door."""
    dims = sorted((abs(b - a) for a, b in zip(lo, hi)), reverse=True)
    return len(dims) >= 2 and dims[1] >= SET_MIN_SPAN and dims[0] * dims[1] >= SET_MIN_AREA


def body_part_allows_relief(part):
    """On a plain person body, only the flat torso block gets relief. Cylindrical heads and narrow limbs keep normal maps."""
    return part == 'torso'


def _load_image(path, *, color=True):
    import bpy
    img = bpy.data.images.load(str(path), check_existing=True)
    if not color and hasattr(img, 'colorspace_settings'):
        img.colorspace_settings.name = 'Non-Color'
    return img


def _shader_helpers(nt):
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

    def maths(op, a, b=0., c=None, clamp=False):
        return node('Math', {0: a, 1: b, **({2: c} if c is not None else {})}, operation=op, use_clamp=clamp).outputs[0]

    def vmath(op, a, b=None, scale=None):
        ins = {0: a}
        if b is not None:
            ins[1] = b
        if scale is not None:
            ins['Scale'] = scale
        n = node('VectorMath', ins, operation=op)
        return n.outputs['Value'] if op == 'DOT_PRODUCT' else n.outputs['Vector']

    def mix(k, a, b, blend='MIX'):
        n = node('Mix', data_type='RGBA', blend_type=blend)
        for i, v in ((0, k), (6, a), (7, b)):
            if hasattr(v, 'is_output'):
                nt.links.new(v, n.inputs[i])
            else:
                n.inputs[i].default_value = v if i == 0 else (*v, 1)
        return n.outputs[2]

    return node, maths, vmath, mix


def _pom_step_group():
    """Shared shader node group for one linear-interpolated parallax occlusion step."""
    import bpy
    g = bpy.data.node_groups.get(POM_STEP_GROUP)
    if g:
        return g
    g = bpy.data.node_groups.new(POM_STEP_GROUP, 'ShaderNodeTree')
    for name, stype in (('Prev UV', 'NodeSocketVector'), ('Cur UV', 'NodeSocketVector'),
                        ('Prev Diff', 'NodeSocketFloat'), ('Cur Diff', 'NodeSocketFloat'),
                        ('Hit', 'NodeSocketFloat'), ('Hit UV', 'NodeSocketVector')):
        g.interface.new_socket(name, in_out='INPUT', socket_type=stype)
    for name, stype in (('Hit', 'NodeSocketFloat'), ('Hit UV', 'NodeSocketVector')):
        g.interface.new_socket(name, in_out='OUTPUT', socket_type=stype)
    inp, out = g.nodes.new('NodeGroupInput'), g.nodes.new('NodeGroupOutput')
    _, maths, vmath, _ = _shader_helpers(g)
    crossed = maths('MULTIPLY', maths('LESS_THAN', inp.outputs['Cur Diff'], 1e-6), maths('SUBTRACT', 1., inp.outputs['Hit']))
    denom = maths('MAXIMUM', maths('SUBTRACT', inp.outputs['Prev Diff'], inp.outputs['Cur Diff']), 1e-5)
    weight = maths('DIVIDE', inp.outputs['Prev Diff'], denom, clamp=True)
    interp = vmath('ADD', inp.outputs['Prev UV'], vmath('SCALE', vmath('SUBTRACT', inp.outputs['Cur UV'], inp.outputs['Prev UV']), scale=weight))
    hit_uv = vmath('ADD', inp.outputs['Hit UV'], vmath('SCALE', vmath('SUBTRACT', interp, inp.outputs['Hit UV']), scale=crossed))
    g.links.new(maths('MAXIMUM', inp.outputs['Hit'], crossed), out.inputs['Hit'])
    g.links.new(hit_uv, out.inputs['Hit UV'])
    return g


def _pom_group(height_path, extension='REPEAT', steps=POM_STEPS):
    """Shared parallax occlusion mapping node group for a height map, using few steps for speed."""
    import bpy
    hp = Path(height_path).resolve()
    tag = hashlib.sha1(str(hp).encode()).hexdigest()[:10]
    name = f'Sculpt POM {hp.stem[:20]} {tag} {extension} {steps}'
    g = bpy.data.node_groups.get(name)
    if g:
        return g
    step_tree = _pom_step_group()
    g = bpy.data.node_groups.new(name, 'ShaderNodeTree')
    for sname in ('UV', 'Step'):
        g.interface.new_socket(sname, in_out='INPUT', socket_type='NodeSocketVector')
    g.interface.new_socket('UV', in_out='OUTPUT', socket_type='NodeSocketVector')
    inp, out = g.nodes.new('NodeGroupInput'), g.nodes.new('NodeGroupOutput')
    node, maths, vmath, _ = _shader_helpers(g)
    img = _load_image(hp, color=False)

    def sample(uv_sock):
        t = node('TexImage', {'Vector': uv_sock}, image=img, projection='FLAT', extension=extension)
        return t.outputs[0]

    uv = inp.outputs['UV']
    step = inp.outputs['Step']
    prev_uv = uv
    prev_diff = maths('SUBTRACT', 1., sample(uv))
    hit = maths('LESS_THAN', prev_diff, 1e-6)
    hit_uv = uv
    for k in range(1, steps + 1):
        cur_uv = vmath('ADD', uv, vmath('SCALE', step, scale=float(k)))
        cur_diff = maths('SUBTRACT', 1. - k / steps, sample(cur_uv))
        sg = g.nodes.new('ShaderNodeGroup')
        sg.node_tree = step_tree
        for k_, v in (('Prev UV', prev_uv), ('Cur UV', cur_uv), ('Prev Diff', prev_diff), ('Cur Diff', cur_diff), ('Hit', hit), ('Hit UV', hit_uv)):
            g.links.new(v, sg.inputs[k_])
        hit, hit_uv = sg.outputs['Hit'], sg.outputs['Hit UV']
        prev_uv, prev_diff = cur_uv, cur_diff
    g.links.new(hit_uv, out.inputs['UV'])
    return g


def _triplanar_pom(nt, p, n_obj, height_path, depth, steps=POM_STEPS):
    """Offset a 3D triplanar coordinate along the dominant flat face plane via the shared POM node group."""
    node, maths, vmath, _ = _shader_helpers(nt)
    px, py, pz = node('SeparateXYZ', {0: p}).outputs
    nx, ny, nz = node('SeparateXYZ', {0: n_obj}).outputs
    ax, ay, az = maths('ABSOLUTE', nx), maths('ABSOLUTE', ny), maths('ABSOLUTE', nz)
    is_x = maths('MULTIPLY', maths('GREATER_THAN', ax, ay), maths('GREATER_THAN', ax, az))
    is_y = maths('MULTIPLY', maths('SUBTRACT', 1., is_x), maths('GREATER_THAN', ay, az))
    is_z = maths('MULTIPLY', maths('SUBTRACT', 1., is_x), maths('SUBTRACT', 1., is_y))
    v_obj = node('VectorTransform', {'Vector': node('NewGeometry').outputs['Incoming']}, vector_type='VECTOR', convert_from='WORLD', convert_to='OBJECT').outputs[0]
    vx, vy, vz = node('SeparateXYZ', {0: v_obj}).outputs
    u = maths('ADD', maths('MULTIPLY', is_x, py), maths('MULTIPLY', maths('ADD', is_y, is_z), px))
    v = maths('ADD', maths('MULTIPLY', maths('ADD', is_x, is_y), pz), maths('MULTIPLY', is_z, py))
    vu = maths('ADD', maths('MULTIPLY', is_x, vy), maths('MULTIPLY', maths('ADD', is_y, is_z), vx))
    vv = maths('ADD', maths('MULTIPLY', maths('ADD', is_x, is_y), vz), maths('MULTIPLY', is_z, vy))
    vn = maths('MAXIMUM', .25, maths('ADD', maths('ADD', maths('MULTIPLY', is_x, maths('ABSOLUTE', vx)), maths('MULTIPLY', is_y, maths('ABSOLUTE', vy))), maths('MULTIPLY', is_z, maths('ABSOLUTE', vz))))
    scale = maths('DIVIDE', -depth / steps, vn)
    pom = nt.nodes.new('ShaderNodeGroup')
    pom.node_tree = _pom_group(height_path, 'REPEAT', steps)
    nt.links.new(node('CombineXYZ', {'X': u, 'Y': v, 'Z': 0.}).outputs[0], pom.inputs['UV'])
    nt.links.new(node('CombineXYZ', {'X': maths('MULTIPLY', vu, scale), 'Y': maths('MULTIPLY', vv, scale), 'Z': 0.}).outputs[0], pom.inputs['Step'])
    uh, vh, _ = node('SeparateXYZ', {0: pom.outputs['UV']}).outputs
    du, dv = maths('SUBTRACT', uh, u), maths('SUBTRACT', vh, v)
    dx = maths('MULTIPLY', maths('ADD', is_y, is_z), du)
    dy = maths('ADD', maths('MULTIPLY', is_x, du), maths('MULTIPLY', is_z, dv))
    dz = maths('MULTIPLY', maths('ADD', is_x, is_y), dv)
    return vmath('ADD', p, node('CombineXYZ', {'X': dx, 'Y': dy, 'Z': dz}).outputs[0])


def _triplanar_normal(nt, p, n_obj, normal_path, strength):
    """Map an OpenGL normal map from three sides without UVs and output a World-space normal."""
    node, maths, vmath, _ = _shader_helpers(nt)
    img = _load_image(normal_path, color=False)
    px, py, pz = node('SeparateXYZ', {0: p}).outputs
    nx, ny, nz = node('SeparateXYZ', {0: n_obj}).outputs
    ax, ay, az = (maths('POWER', maths('ABSOLUTE', c), 4.) for c in (nx, ny, nz))
    total = maths('MAXIMUM', maths('ADD', maths('ADD', ax, ay), az), 1e-5)
    wx, wy, wz = (maths('DIVIDE', a, total) for a in (ax, ay, az))

    def plane(u_s, v_s):
        tex = node('TexImage', {'Vector': node('CombineXYZ', {'X': u_s, 'Y': v_s, 'Z': 0.}).outputs[0]}, image=img, projection='FLAT', extension='REPEAT').outputs[0]
        centered = vmath('SCALE', vmath('ADD', tex, (-.5, -.5, -.5)), scale=2. * strength)
        sx, sy, _ = node('SeparateXYZ', {0: centered}).outputs
        return sx, sy

    tx_x, ty_x = plane(py, pz)
    tx_y, ty_y = plane(px, pz)
    tx_z, ty_z = plane(px, py)
    dnx = maths('ADD', maths('MULTIPLY', wy, tx_y), maths('MULTIPLY', wz, tx_z))
    dny = maths('ADD', maths('MULTIPLY', wx, tx_x), maths('MULTIPLY', wz, ty_z))
    dnz = maths('ADD', maths('MULTIPLY', wx, ty_x), maths('MULTIPLY', wy, ty_y))
    n_pert = vmath('NORMALIZE', vmath('ADD', n_obj, node('CombineXYZ', {'X': dnx, 'Y': dny, 'Z': dnz}).outputs[0]))
    return node('VectorTransform', {'Vector': n_pert}, vector_type='NORMAL', convert_from='OBJECT', convert_to='WORLD').outputs[0]


def _uv_pom(nt, uv, height_path, depth, steps=POM_STEPS):
    """Offset 2D UV coordinates on a flat painted picture using the shared POM node group."""
    node, maths, vmath, _ = _shader_helpers(nt)
    geom = node('NewGeometry')
    inc, norm = geom.outputs['Incoming'], geom.outputs['Normal']
    tan = node('Tangent', direction_type='UV_MAP', uv_map='UVMap').outputs[0]
    bitan = vmath('CROSS_PRODUCT', norm, tan)
    vn = maths('MAXIMUM', .25, maths('ABSOLUTE', vmath('DOT_PRODUCT', inc, norm)))
    scale = maths('DIVIDE', -depth / steps, vn)
    step = node('CombineXYZ', {'X': maths('MULTIPLY', vmath('DOT_PRODUCT', inc, tan), scale),
                               'Y': maths('MULTIPLY', vmath('DOT_PRODUCT', inc, bitan), scale), 'Z': 0.}).outputs[0]
    pom = nt.nodes.new('ShaderNodeGroup')
    pom.node_tree = _pom_group(height_path, 'EXTEND', steps)
    nt.links.new(uv, pom.inputs['UV'])
    nt.links.new(step, pom.inputs['Step'])
    return pom.outputs['UV']


def _wire_pbr_maps(nt, bsdf, kind, p, n_obj, base_colour, rough, found, *, use_relief=False):
    """Wire triplanar color, roughness, normal and optional POM relief onto a shader node tree. Returns (colour_out, rough_out, normal_out)."""
    node, maths, _, mix = _shader_helpers(nt)
    _, n_str, depth, r_spread, r_mean, c_mean = MAP_STYLE.get(kind, (.5, .6, .03, .28, .5, None))
    if use_relief and 'height' in found:
        p = _triplanar_pom(nt, p, n_obj, found['height'], depth)
    colour = base_colour
    if 'color' in found:
        col_img = _load_image(found['color'], color=True)
        col_tex = node('TexImage', {'Vector': p}, image=col_img, projection='BOX', projection_blend=.25, extension='REPEAT').outputs[0]
        if c_mean is not None:      # Polyhaven diffuse: normalize luminance around 1 so set palettes keep their brightness
            bw = node('RGBToBW', {0: col_tex}).outputs[0]
            mod = node('MapRange', {0: bw, 1: 0., 2: 2. * c_mean, 3: .72, 4: 1.28}, clamp=True).outputs[0]
            col_tex = node('CombineXYZ', {'X': mod, 'Y': mod, 'Z': mod}).outputs[0]
        colour = mix(.85 if c_mean is None else .9, colour, col_tex, blend='MULTIPLY')
    rough_out = None
    if 'rough' in found:
        r_img = _load_image(found['rough'], color=False)
        r_tex = node('TexImage', {'Vector': p}, image=r_img, projection='BOX', projection_blend=.25, extension='REPEAT').outputs[0]
        delta = maths('MULTIPLY', maths('SUBTRACT', r_tex, r_mean), r_spread)
        rough_out = maths('MAXIMUM', .04, maths('MINIMUM', .98, maths('ADD', rough, delta)))
        nt.links.new(rough_out, bsdf.inputs['Roughness'])
    normal_out = None
    if 'normal' in found:
        normal_out = _triplanar_normal(nt, p, n_obj, found['normal'], n_str)
        nt.links.new(normal_out, bsdf.inputs['Normal'])
    elif 'height' in found:
        h_img = _load_image(found['height'], color=False)
        h_tex = node('TexImage', {'Vector': p}, image=h_img, projection='BOX', projection_blend=.25, extension='REPEAT').outputs[0]
        normal_out = node('Bump', {'Strength': n_str * .65, 'Distance': .05, 'Height': h_tex}).outputs[0]
        nt.links.new(normal_out, bsdf.inputs['Normal'])
    return colour, rough_out, normal_out


def apply_set_pbr(nt, bsdf, kind, base_rgb, *, rough=.7, maps=None, relief=None, flat=False, coord='Object', tint_socket=None, tile=None):
    """Apply three-side PBR maps and optional flat-face relief to a set material node tree. Returns False to fall back to procedural shading."""
    use_maps = DEFAULT_MAPS if maps is None else bool(maps)
    if not use_maps:
        return False
    found = surface_maps(kind, for_set=True)
    if not found:
        return False
    use_relief = bool((DEFAULT_RELIEF if relief is None else bool(relief)) and flat and 'height' in found)
    node, _, _, _ = _shader_helpers(nt)
    tc = node('TexCoord')
    base_vec = node('Attribute', attribute_name='Spot').outputs['Vector'] if coord == 'Spot' else tc.outputs['Object']
    # Sets work in metres when coord == 'Object', whereas MAP_STYLE tiles are per stud.
    k = tile if tile is not None else MAP_STYLE.get(kind, (.3,))[0] / (STUD if coord == 'Object' else 1.)
    p = node('Mapping', {'Vector': base_vec, 'Scale': (k, k, k)}).outputs[0]
    colour, rough_out, _ = _wire_pbr_maps(nt, bsdf, kind, p, tc.outputs['Normal'], tint_socket if tint_socket is not None else base_rgb, rough, found, use_relief=use_relief)
    nt.links.new(colour, bsdf.inputs['Base Color'])
    if rough_out is None:
        bsdf.inputs['Roughness'].default_value = rough
    return True


# ------------------------------------------------------------ colour and texture
def _deep(rgb):
    """Paint that films as the colour asked for. Film light burns bright paint out and crushes dark paint, so bright starts lower and dark higher."""
    return tuple(PAINT * min(1., max(0., c)) ** 1.7 for c in rgb)


def surface(kind, rgb, second=None, pattern=None, size=1., glow=0., real=None, maps=None, relief=False, for_set=False):
    """A painted material: worn light edges, darker undersides, real grain or three-side PBR maps, and an optional pattern in a second colour.

    `real` is (roughness, metal) for a set or a cast member whose colours already suit the film light. They keep both, and gain the grain.
    `maps` and `relief` toggle PBR map sets and parallax relief (falling back cleanly to procedural shading when maps are missing).
    `relief` defaults to False so only callers that verified a large flat face opt into parallax occlusion mapping.
    """
    import bpy
    second = second or tuple(c * .45 for c in rgb)
    use_maps = DEFAULT_MAPS if maps is None else bool(maps)
    found = surface_maps(kind, for_set=for_set) if use_maps else {}
    use_relief = bool(relief and found and 'height' in found)
    key = f'{kind}|{tuple(round(c, 3) for c in (*rgb, *second))}|{pattern}|{size:.2f}|{glow:.1f}|{real}|{int(bool(found))}|{int(use_relief)}|{int(for_set)}'
    name = f'S {kind} {hashlib.sha1(key.encode()).hexdigest()[:12]}'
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

    node, maths, _, mix = _shader_helpers(nt)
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

    rough_linked = normal_linked = False
    bump = None
    if found:
        tile = MAP_STYLE.get(kind, (.5,))[0]
        n_obj = node('TexCoord').outputs['Normal']
        colour, r_out, n_out = _wire_pbr_maps(nt, bsdf, kind, at(tile), n_obj, base, rough, found, use_relief=use_relief)
        rough_linked, normal_linked = r_out is not None, n_out is not None
        if 'color' not in found:
            colour = mix(step(noise(1.7 if grain != 'rock' else 2.4), .32, .68), dark, light)
    if not found or not normal_linked:
        tone = noise(1.7 if grain != 'rock' else 2.4)
        bump = {None: None, 'noise': lambda: noise(scale), 'brushed': lambda: noise(scale, (.35, .35, 6.)), 'cells': lambda: cells(scale), 'rock': lambda: cells(scale),
                'scales': lambda: maths('SUBTRACT', 1., cells(scale)), 'fur': lambda: noise(scale, (2.2, 2.2, .30), 5.), 'wood': lambda: wave(scale, 'X', 5.),
                'weave': lambda: maths('MULTIPLY', wave(scale, 'X'), wave(scale, 'Z')), 'lava': lambda: cells(scale, 'DISTANCE_TO_EDGE'), 'tile': tiles}[grain]
        bump = bump() if bump else None
        if not found:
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
    if not rough_linked:
        bsdf.inputs['Roughness'].default_value = rough
    bsdf.inputs['Metallic'].default_value = metal
    for k, v in more.items():
        bsdf.inputs[k].default_value = v
    if not normal_linked and bump and depth:
        b = node('Bump', {'Strength': depth * .55, 'Distance': .05, 'Height': bump})
        nt.links.new(b.outputs[0], bsdf.inputs['Normal'])
    if kind == 'lava' and bump:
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


def picture(file, kind='cloth', glow=0., maps=None, relief=False):
    """Painted art as a surface: clothes, emblems, screens and faces drawn by an image model.

    Picks up companion `-normal`, `-rough` and `-height` maps beside `file` when `maps` is on, and adds parallax relief when `relief` is on and `-height` exists.
    `relief` defaults to False so curved or wrapped pictures never get parallax occlusion mapping by accident.
    """
    import bpy
    glow = glow or (2.2 if kind == 'glow' else 0.)
    use_maps = DEFAULT_MAPS if maps is None else bool(maps)
    found = picture_maps(file) if use_maps else {}
    use_relief = bool(relief and 'height' in found)
    hp = Path(file).resolve()
    key = f'{hp}|{kind}|{glow:.1f}|{",".join(sorted(found))}|{int(use_relief)}'
    name = f'P {hp.stem[:24]} {hashlib.sha1(key.encode()).hexdigest()[:12]}'
    m = bpy.data.materials.get(name)
    if m:
        return m
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt, (rough, metal, *_, more) = m.node_tree, SURFACES[kind]
    b, tex, gamma, level = nt.nodes['Principled BSDF'], nt.nodes.new('ShaderNodeTexImage'), nt.nodes.new('ShaderNodeGamma'), nt.nodes.new('ShaderNodeMix')
    tex.image, tex.extension = bpy.data.images.load(str(file), check_existing=True), 'EXTEND'
    uv = None
    if found:
        uv = nt.nodes.new('ShaderNodeTexCoord').outputs['UV']
        if use_relief:
            uv = _uv_pom(nt, uv, found['height'], MAP_STYLE.get(kind, (.5, .6, .03))[2])
        nt.links.new(uv, tex.inputs['Vector'])
    gamma.inputs[1].default_value = 1.7 / 2.2      # the same paint as `_deep`, so art and plain parts match
    level.data_type, level.inputs[0].default_value, level.inputs[6].default_value = 'RGBA', PAINT, (0, 0, 0, 1)
    nt.links.new(tex.outputs[0], gamma.inputs[0]), nt.links.new(gamma.outputs[0], level.inputs[7]), nt.links.new(level.outputs[2], b.inputs['Base Color'])
    for k, v in more.items():
        b.inputs[k].default_value = v
    if 'rough' in found:
        rt = nt.nodes.new('ShaderNodeTexImage')
        rt.image, rt.extension = _load_image(found['rough'], color=False), 'EXTEND'
        nt.links.new(uv, rt.inputs['Vector'])
        nt.links.new(rt.outputs[0], b.inputs['Roughness'])
    else:
        b.inputs['Roughness'].default_value = rough
    if 'normal' in found:
        nm_tex, nm = nt.nodes.new('ShaderNodeTexImage'), nt.nodes.new('ShaderNodeNormalMap')
        nm_tex.image, nm_tex.extension = _load_image(found['normal'], color=False), 'EXTEND'
        nm.space, nm.uv_map = 'TANGENT', 'UVMap'
        nm.inputs['Strength'].default_value = .7
        nt.links.new(uv, nm_tex.inputs['Vector'])
        nt.links.new(nm_tex.outputs[0], nm.inputs['Color'])
        nt.links.new(nm.outputs['Normal'], b.inputs['Normal'])
    b.inputs['Metallic'].default_value = metal
    if tex.image.channels == 4 and tex.image.depth == 32:
        nt.links.new(tex.outputs[1], b.inputs['Alpha'])
        m.surface_render_method = 'DITHERED'
    if glow:
        nt.links.new(gamma.outputs[0], b.inputs['Emission Color'])
        b.inputs['Emission Strength'].default_value = glow
    return m


def paint(s, fallback, *, maps=None, relief=None, allow_relief=None):
    use_maps = (DEFAULT_MAPS if maps is None else bool(maps)) if 'maps' not in s else bool(s['maps'])
    want_relief = (DEFAULT_RELIEF if relief is None else bool(relief)) if 'relief' not in s else bool(s['relief'])
    flat = shape_allows_relief(s) if allow_relief is None else bool(allow_relief)
    use_relief = bool(use_maps and want_relief and flat)
    if s.get('kind') == 'picture':
        import designs
        return picture(designs.art(s['file']), s.get('material', 'cloth'), float(s.get('glow', 0.)), maps=use_maps, relief=use_relief)
    return surface(s.get('material', 'plastic'), tuple(s.get('color') or fallback), s.get('color2'), s.get('pattern'), float(s.get('pattern_size', 1.)), float(s.get('glow', 0.)), maps=use_maps, relief=use_relief)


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
def figure(name, design, *, plain=False):
    """The cast's rig, hands, walk and face with this design's own body, clothes and shapes. Returns an Actor."""
    from productions import recurring_cast as cast
    from productions.wall_cast import Actor
    look, hide = design.get('body') or {}, set(design.get('hide') or [])
    skin = (look.get('head') or {}).get('color', (.86, .66, .50))
    use_maps = False if plain else bool(design.get('maps', DEFAULT_MAPS))
    use_relief = False if plain else bool(design.get('relief', DEFAULT_RELIEF) and use_maps)

    def part(key, fallback):
        return {'color': fallback, 'material': 'cloth', **(look.get(key) or {})}
    top = part('torso', (.3, .32, .4))
    wears = {'head': {'material': 'skin', 'color': skin, **(look.get('head') or {})}, 'torso': top, 'arms': part('arms', top['color']),
             'hands': {'material': 'skin', 'color': skin, **(look.get('hands') or {})}, 'legs': part('legs', (.18, .19, .24)), 'feet': {'material': 'rubber', 'color': (.12, .12, .14), **(look.get('feet') or {})}}
    style, tone = (design.get('hair') or {}).get('style', 'none'), (design.get('hair') or {}).get('color', (.13, .12, .14))

    class Kit(cast._Kit):
        def material(self, key, rgb, rough, metal=0, grain=None, thread=None):
            if grain:
                self.m[key] = surface(grain, tuple(v ** 2.1 for v in rgb), thread and tuple(v ** 2.1 for v in thread), thread and 'stitches', real=(rough, metal), maps=use_maps, relief=False)
                return
            super().material(key, rgb, rough, metal, grain=None, thread=None)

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
        p_use = {k: v for k, v in p.items() if k not in ('maps', 'relief')} if plain else p
        kit.m[key] = paint(p_use, skin, maps=use_maps, relief=use_relief, allow_relief=body_part_allows_relief(key))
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
            _mount(actor, s, side, maps=use_maps, relief=use_relief, plain=plain)
    head_maps = False if plain else bool((look.get('head') or {}).get('maps', use_maps))
    _expression(actor, design, maps=head_maps)
    return actor


def _mount(actor, s, side, *, maps=None, relief=None, plain=False):
    """Put a shape and all its copies on a body part of the cast's rig."""
    import bpy
    kit = actor.kit
    (x, y, z), bone = PARTS[s['on']]
    flip = side == 'R'
    kit.bone = bone.format(s=side)
    from mathutils import Matrix
    centre = Matrix.Translation((-x if flip else x, y, z))
    s_maps = False if plain else (s.get('maps', DEFAULT_MAPS if maps is None else bool(maps)))
    s_relief = False if plain else (s.get('relief', DEFAULT_RELIEF if relief is None else bool(relief)))
    s_use = {**s, 'maps': bool(s_maps), 'relief': bool(s_relief)}
    look, jaw = paint(s_use, (.5, .5, .5)), None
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


def _expression(actor, design, *, maps=None):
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
                ob.data.materials.append(surface(head.get('material', 'skin'), head.get('color', (.86, .66, .50)), maps=maps, relief=False))


# ------------------------------------------------------------ shapes on the other bodies
def cover(body, design, *, plain=False):
    """Paint a beast, serpent, crawler, floater, brute or blob with real materials and add the design's shapes."""
    import bpy
    from mathutils import Matrix
    k, look, hide = 1.8 / 5.75, design.get('body') or {}, set(design.get('hide') or [])
    use_maps = False if plain else bool(design.get('maps', DEFAULT_MAPS))
    use_relief = False if plain else bool(design.get('relief', DEFAULT_RELIEF) and use_maps)
    main = {'material': 'skin', **(look.get('torso') or {}), **(look.get('head') or {})}
    body_maps = False if plain else bool(main.get('maps', use_maps))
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
                slot.material = surface('metal' if metal else grain, rgb, main.get('color2'), main.get('pattern') if not metal else None, float(main.get('pattern_size', 1.)), float(main.get('glow', 0.)), maps=body_maps, relief=False)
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
                s_use = {**s, 'maps': False if plain else bool(s.get('maps', use_maps)), 'relief': False if plain else bool(s.get('relief', use_relief))}
                me.materials.append(paint(s_use, (.5, .5, .5)))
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


# ------------------------------------------------------------ stylised PBR map generator
def _smoothstep(a, b, x):
    import numpy as np
    if a > b:
        return 1. - _smoothstep(b, a, x)
    t = np.clip((x - a) / max(1e-6, b - a), 0., 1.)
    return t * t * (3. - 2. * t)


def _normal_from_height(h, strength=6.):
    """Tileable OpenGL normal map (RGB uint8) from a periodic [0, 1] height field."""
    import numpy as np
    du = (np.roll(h, -1, axis=1) - np.roll(h, 1, axis=1)) * .5
    dv = (np.roll(h, 1, axis=0) - np.roll(h, -1, axis=0)) * .5
    nx, ny, nz = -du * strength, -dv * strength, np.ones_like(h)
    inv = 1. / np.sqrt(nx * nx + ny * ny + nz * nz)
    rgb = np.stack((.5 * nx * inv + .5, .5 * ny * inv + .5, .5 * nz * inv + .5), axis=-1)
    return np.clip(np.round(rgb * 255.), 0, 255).astype(np.uint8)


def _height_from_normal(path, size=512):
    """Integrate a tileable OpenGL normal map into a [0, 1] height field via 2D FFT Poisson solve."""
    import numpy as np
    from PIL import Image
    with Image.open(path) as im:
        arr = np.asarray(im.convert('RGB').resize((size, size), Image.Resampling.BILINEAR), np.float64) / 255.
    n = arr * 2. - 1.
    nz = np.maximum(.2, n[..., 2])
    gx, gy = -n[..., 0] / nz, -n[..., 1] / nz
    kx = tau * np.fft.fftfreq(size)[None, :]
    ky = tau * np.fft.fftfreq(size)[:, None]
    denom = kx * kx + ky * ky
    denom[0, 0] = 1.
    hf = -1j * (kx * np.fft.fft2(gx) - ky * np.fft.fft2(gy)) / denom
    hf[0, 0] = 0.
    h = np.fft.ifft2(hf).real
    lo, hi = np.percentile(h, 2), np.percentile(h, 98)
    return np.clip((h - lo) / max(1e-6, hi - lo), 0., 1.)


def _stylised_fields(kind, size=512):
    """Return (color, rough, height, normal_strength) float arrays in [0, 1] for one stylised Roblox PBR set."""
    import numpy as np
    axis = np.linspace(0., 1., size, endpoint=False, dtype=np.float64)
    u, v = np.meshgrid(axis, axis)      # u: left->right, v: top->bottom
    if kind == 'cloth':
        n = 6.
        # Continuous over/under weave: warp rides high when cos > 0 and dips smoothly under weft at cell edges.
        phase_u, phase_v = pi * u * n, pi * v * n
        ribbon_u = np.sin(np.clip(((v * n) % 1. - .07) / .86, 0., 1.) * pi) ** .42
        ribbon_v = np.sin(np.clip(((u * n) % 1. - .07) / .86, 0., 1.) * pi) ** .42
        arch = np.cos(phase_u) * np.cos(phase_v)
        wu = ribbon_u * (.48 + .52 * np.clip(arch, -1., 1.))
        wv = ribbon_v * (.48 - .52 * np.clip(arch, -1., 1.))
        weave = np.maximum(wu, wv)
        fold = .5 + .5 * np.sin(tau * (u + v))
        h = np.clip(.16 + .70 * weave + .12 * fold, 0., 1.)
        r = np.clip(.66 - .24 * weave - .04 * fold, .15, .85)
        c = np.clip(.78 + .19 * weave + .03 * fold, .65, 1.)
        return c, r, h, 7.5
    if kind == 'leather':
        rng, cells = np.random.default_rng(19), 7
        pts = np.stack(((np.arange(cells)[:, None] + .18 + .64 * rng.random((cells, cells))) / cells,
                        (np.arange(cells)[None, :] + .18 + .64 * rng.random((cells, cells))) / cells), axis=-1).reshape(-1, 2)
        d1 = np.full_like(u, 9.)
        d2 = np.full_like(u, 9.)
        for px, py in pts:
            dx = np.abs(u - px)
            dy = np.abs(v - py)
            dx = np.minimum(dx, 1. - dx)
            dy = np.minimum(dy, 1. - dy)
            d = np.sqrt(dx * dx + dy * dy) * cells
            closer = d < d1
            d2 = np.where(closer, d1, np.minimum(d2, d))
            d1 = np.where(closer, d, d1)
        pad = _smoothstep(.0, .28, d2 - d1) * (1. - .14 * np.clip(d1 / .75, 0., 1.) ** 2)
        crease = .5 + .5 * np.cos(tau * (u - v) + .5 * np.sin(tau * v))
        h = np.clip(.34 + .54 * pad + .10 * crease, 0., 1.)
        r = np.clip(.64 - .28 * pad - .04 * crease, .15, .85)
        c = np.clip(.82 + .15 * pad + .03 * crease, .68, 1.)
        return c, r, h, 5.5
    if kind == 'metal':
        gx = np.minimum((u * 2.) % 1., 1. - (u * 2.) % 1.)
        gy = np.minimum((v * 2.) % 1., 1. - (v * 2.) % 1.)
        edge = np.minimum(gx, gy)
        plate = _smoothstep(.016, .052, edge)
        rivets = np.zeros_like(u)
        for rx in (.09, .41, .59, .91):
            for ry in (.09, .41, .59, .91):
                dx = np.minimum(np.abs(u - rx), 1. - np.abs(u - rx))
                dy = np.minimum(np.abs(v - ry), 1. - np.abs(v - ry))
                rivets = np.maximum(rivets, _smoothstep(.032, .012, np.sqrt(dx * dx + dy * dy)))
        scratches = np.zeros_like(u)
        for a, b, x0, y0, length in ((.38, .92, .22, .26, .18), (-.55, .83, .71, .68, .15), (.18, .98, .66, .24, .12)):
            du, dv = u - x0, v - y0
            du -= np.round(du)
            dv -= np.round(dv)
            along = du * a + dv * b
            across = np.abs(-du * b + dv * a)
            scratches = np.maximum(scratches, _smoothstep(.0045, .001, across) * _smoothstep(length, length * .6, np.abs(along)))
        brush = .018 * np.sin(tau * (v * 22. + .18 * np.sin(tau * u * 2.)))
        rim = _smoothstep(.04, .065, edge) * (1. - _smoothstep(.065, .11, edge))
        h = np.clip(.20 + .68 * plate + .10 * rivets - .18 * scratches + brush, 0., 1.)
        r = np.clip(.44 + .32 * (1. - plate) + .26 * scratches - .08 * rivets + brush * 1.5, .15, .85)
        c = np.clip(.74 + .22 * plate + .05 * rim + .04 * rivets - .10 * scratches, .65, 1.)
        return c, r, h, 8.
    if kind == 'wood':
        rows = 3.
        row = np.floor(v * rows).astype(int)
        pv = (v * rows) % 1.
        pu = (u + row * .37) % 1.
        plank = _smoothstep(.016, .058, np.minimum(pv, 1. - pv)) * _smoothstep(.008, .026, np.minimum(pu, 1. - pu))
        warp = .14 * np.sin(tau * u + row * 1.9) + .05 * np.sin(tau * u * 2. + row * .7)
        grain = .5 + .5 * np.sin(tau * ((v * rows + warp) * 3.2))
        tone = np.take([.93, 1., .88], row % 3)
        level = np.take([.88, 1., .94], row % 3)
        h = np.clip(.16 + .74 * plank * (.88 + .12 * grain) * level, 0., 1.)
        r = np.clip(.72 - .24 * plank - .08 * grain, .15, .85)
        c = np.clip(.72 + .21 * plank * tone + .06 * grain * plank, .65, 1.)
        return c, r, h, 8.5
    if kind == 'stone':
        rows, cols = 4., 2.
        wy = v + .003 * np.sin(tau * u * 2.)
        wx = u + .003 * np.sin(tau * v * 4.)
        row = np.floor((wy * rows) % rows).astype(int)
        pv = (wy * rows) % 1.
        pu = (wx * cols + .5 * (row % 2)) % 1.
        col = np.floor((wx * cols + .5 * (row % 2)) % cols).astype(int)
        edge = np.minimum(np.minimum(pv, 1. - pv), np.minimum(pu, 1. - pu) * (rows / cols))
        block = _smoothstep(.022, .078, edge)
        idx = (row * 2 + col) % 8
        tone = np.take([.92, .99, .86, .95, .90, 1., .88, .96], idx)
        level = np.take([.92, 1., .86, .96, .90, .98, .88, .94], idx)
        rim = _smoothstep(.055, .085, edge) * (1. - _smoothstep(.085, .14, edge))
        facet = .04 * np.sin(tau * (u + v) + idx * 1.3)
        h = np.clip(.14 + .76 * block * level + facet * block, 0., 1.)
        r = np.clip(.78 - .28 * block - facet, .15, .85)
        c = np.clip(.70 + .24 * block * tone + .05 * rim, .65, 1.)
        return c, r, h, 9.5
    if kind == 'scales':
        rows, cols = 6., 5.
        h = np.full_like(u, .14)
        rim = np.zeros_like(u)
        # Render scales from top rows down so lower scales overlap cleanly beneath upper ones.
        for r_off in (-1, 0, 1):
            for c_off in (-1, 0, 1):
                ry = np.floor(v * rows) + r_off
                stagger = .5 * (ry % 2)
                cx = np.floor(u * cols - stagger) + c_off
                du = (u * cols - stagger) - (cx + .5)
                dv = (v * rows) - (ry + .45)
                rad = np.sqrt((du / .56) ** 2 + (dv / .68) ** 2)
                inside = (rad < 1.) & (dv > -.55)
                dome = np.clip(1. - rad * rad, 0., 1.) ** .55
                slope = np.clip(.55 + .45 * (dv + .55) / 1.23, 0., 1.)
                sh = .22 + .74 * dome * slope * _smoothstep(1., .84, rad)
                edge_hi = _smoothstep(.96, .84, rad) * (1. - _smoothstep(.84, .68, rad)) * (dv > 0.)
                h = np.where(inside, np.maximum(h, sh), h)
                rim = np.where(inside, np.maximum(rim, edge_hi), rim)
        r = np.clip(.70 - .36 * h, .15, .85)
        c = np.clip(.72 + .23 * h + .05 * rim, .65, 1.)
        return c, r, h, 9.5
    raise ValueError(f'no stylised recipe for {kind}')


def make_maps(surface_dir=None, polyhaven_dir=None, size=512):
    """Generate the six stylised Roblox PBR sets and integrated height maps for any Polyhaven normal maps."""
    import numpy as np
    from PIL import Image
    sdir = Path(SURFACE_DIR if surface_dir is None else surface_dir)
    pdir = Path(POLYHAVEN_DIR if polyhaven_dir is None else polyhaven_dir)
    sdir.mkdir(parents=True, exist_ok=True)
    made = []

    def save_gray(path, arr):
        Image.fromarray(np.clip(np.round(arr * 255.), 0, 255).astype(np.uint8), mode='L').save(path)
        made.append(path)

    for kind in STYLISED:
        c, r, h, n_str = _stylised_fields(kind, size)
        save_gray(sdir / f'{kind}_color.png', c)
        save_gray(sdir / f'{kind}_rough.png', r)
        save_gray(sdir / f'{kind}_height.png', h)
        nor = sdir / f'{kind}_normal.png'
        Image.fromarray(_normal_from_height(h, n_str), mode='RGB').save(nor)
        made.append(nor)
    for kind, prefix in POLYHAVEN.items():
        nor = _find_map(pdir, (f'{prefix}_nor_gl', f'{prefix}_normal'))
        if nor:
            save_gray(sdir / f'{kind}_height.png', _height_from_normal(nor, size))
    return made


if __name__ == '__main__':
    import sys
    if sys.argv[1:] == ['maps']:
        for p in make_maps():
            print(p.relative_to(ROOT).as_posix())
    else:
        print('Usage: studio.cmd src/sculpt.py maps')

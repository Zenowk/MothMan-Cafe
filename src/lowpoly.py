"""Reusable PS1 / low-poly geometry builders and tiny pixel textures for analog horror."""
from math import cos, sin
from random import Random

from PIL import Image, ImageDraw

from stage import I, transform
from typography import font


def _nearest(im):
    return im.convert('RGBA').resize((768, 768), Image.Resampling.NEAREST)


def pixel_planks(seed=11, base=(78, 56, 40), dark=(42, 29, 20), size=48):
    """Low-resolution weathered wood planks upscaled with nearest-neighbor sampling."""
    rng = Random(seed)
    im = Image.new('RGB', (size, size), base)
    d = ImageDraw.Draw(im)
    for y in range(0, size, 8):
        shade = tuple(max(0, min(255, c + rng.randint(-12, 10))) for c in base)
        d.rectangle((0, y, size - 1, y + 6), fill=shade)
        d.line((0, y + 7, size - 1, y + 7), fill=dark)
        seam = rng.randrange(size)
        d.line((seam, y, seam, y + 6), fill=dark)
    return _nearest(im)


def pixel_concrete(seed=23, base=(76, 80, 84), size=48):
    """Grimy speckled concrete/asphalt texture for PS1 roads, bunkers, and walls."""
    rng = Random(seed)
    im = Image.new('RGB', (size, size), base)
    px = im.load()
    for y in range(size):
        for x in range(size):
            delta = rng.randint(-16, 14)
            px[x, y] = tuple(max(0, min(255, c + delta)) for c in base)
    return _nearest(im)


def pixel_grass(seed=37, base=(24, 44, 28), accent=(36, 62, 36), size=48):
    """Dark low-poly forest floor / grass texels."""
    rng = Random(seed)
    im = Image.new('RGB', (size, size), base)
    px = im.load()
    for y in range(size):
        for x in range(size):
            col = accent if rng.random() < .24 else base
            delta = rng.randint(-8, 8)
            px[x, y] = tuple(max(0, min(255, c + delta)) for c in col)
    return _nearest(im)


def pixel_bark(seed=41, base=(44, 30, 22), size=32):
    """Striated dark tree bark texture."""
    rng = Random(seed)
    im = Image.new('RGB', (size, size), base)
    d = ImageDraw.Draw(im)
    for x in range(0, size, 3):
        delta = rng.randint(-12, 10)
        col = tuple(max(0, min(255, c + delta)) for c in base)
        d.line((x, 0, x, size - 1), fill=col, width=rng.choice((1, 2)))
    return _nearest(im)


def vhs_static(seed=9, size=64):
    """High-contrast CRT snow / VHS static screen texture."""
    rng = Random(seed)
    im = Image.new('RGB', (size, size))
    px = im.load()
    for y in range(size):
        band = rng.randint(-28, 28) if rng.random() < .15 else 0
        for x in range(size):
            v = max(12, min(240, rng.randint(25, 195) + band))
            px[x, y] = (v - 8, v, min(255, v + 12))
    return _nearest(im)


def analog_face(kind='hollow', size=64):
    """Minimal stark PS1/analog horror face decal ('hollow', 'stare', 'smile', 'blank')."""
    im = Image.new('RGBA', (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    if kind == 'blank':
        return _nearest(im)
    if kind == 'hollow':
        for x in (19, 45):
            d.ellipse((x - 7, 17, x + 7, 31), fill=(8, 8, 12, 255))
            d.point((x, 24), fill=(248, 250, 255, 255))
        d.ellipse((24, 39, 40, 56), fill=(6, 6, 10, 255))
    elif kind == 'smile':
        for x in (19, 45):
            d.ellipse((x - 6, 18, x + 6, 30), fill=(10, 10, 14, 255))
            d.rectangle((x - 1, 22, x + 1, 25), fill=(250, 252, 255, 255))
        d.arc((12, 24, 52, 54), 10, 170, fill=(10, 10, 14, 255), width=4)
        for tx in range(18, 47, 5):
            d.rectangle((tx, 41, tx + 2, 46), fill=(235, 232, 218, 255))
    else:
        for x in (20, 44):
            d.rectangle((x - 5, 20, x + 5, 28), fill=(245, 248, 255, 255))
            d.rectangle((x - 1, 23, x + 1, 26), fill=(8, 8, 12, 255))
        d.line((23, 44, 41, 44), fill=(12, 12, 16, 255), width=3)
    return _nearest(im)


def vhs_hud(label='PLAY >', timestamp='OCT 31 1994  02:14', rec=True):
    """Transparent camcorder / VHS overlay card keeping central 9:16 subject clear."""
    im = Image.new('RGBA', (768, 768), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    hud = font(62, 850)
    d.text((48, 38), label, font=hud, fill=(238, 246, 238, 240))
    if rec:
        d.ellipse((538, 44, 574, 80), fill=(228, 38, 42, 245))
        d.text((588, 36), 'REC', font=hud, fill=(238, 244, 238, 240))
    d.text((48, 668), timestamp, font=font(48, 850), fill=(228, 236, 228, 230))
    return im


def warning_sign(top='DO NOT ENTER', bottom='PAST DUSK'):
    """Weathered low-res steel road/town warning placard."""
    im = Image.new('RGB', (96, 64), '#d2a23b')
    d = ImageDraw.Draw(im)
    d.rectangle((3, 3, 92, 60), outline='#1b1814', width=3)
    d.text((48, 21), top, font=font(11, 850), fill='#1b1814', anchor='mm')
    d.text((48, 42), bottom, font=font(11, 850), fill='#7b1818', anchor='mm')
    return im.resize((768, 768), Image.Resampling.NEAREST)


def lowpoly_images():
    """Return a starter texture dictionary usable by any PS1 / analog horror scene."""
    return {
        'lp_planks': pixel_planks(),
        'lp_concrete': pixel_concrete(),
        'lp_grass': pixel_grass(),
        'lp_bark': pixel_bark(),
        'vhs_static': vhs_static(),
        'vhs_hud': vhs_hud(),
        'analog_stare': analog_face('stare'),
        'analog_hollow': analog_face('hollow'),
        'analog_smile': analog_face('smile'),
        'analog_blank': analog_face('blank'),
        'lp_sign': warning_sign(),
    }


def pine_tree(d, root, height=7.5, tint='#1a3022', bark='#342419'):
    """Stacked 6-sided faceted cone pine tree for PS1 forests."""
    trunk_h = height * .28
    d.box(root, (0, trunk_h * .5, 0), (.45, trunk_h, .45), bark, radius=0., rough=.9)
    for idx, (y_frac, w_frac, h_frac) in enumerate(((.40, .44, .34), (.62, .34, .32), (.82, .24, .30))):
        d.cone(root, (0, height * y_frac, 0), (height * w_frac, height * h_frac, height * w_frac), tint, rough=.9)


def street_lamp(d, root, color='#ffd88a', glow=1.9):
    """Low-poly metal street pole with glowing lamp housing."""
    d.box(root, (0, 3.6, 0), (.22, 7.2, .22), '#242932', radius=0., rough=.7, metal=.4)
    d.box(root, (.55, 7.05, 0), (1.15, .18, .18), '#242932', radius=0., rough=.7, metal=.4)
    d.box(root, (1.02, 6.82, 0), (.48, .28, .48), color, radius=0., glow=glow)
    world_bulb = (root @ transform((1.02, 6.2, 0)))[:3, 3]
    d.light(tuple(world_bulb), color, 10.5, 1.85)


def crt_tv(d, root, screen_tex='vhs_static', glow=1.7):
    """Chunky low-poly CRT television set showing a static or analog screen texture."""
    d.box(root, (0, .65, 0), (1.85, 1.32, 1.45), '#2b2d34', radius=0., rough=.8)
    d.box(root, (0, .65, .74), (1.66, 1.12, .06), '#111318', radius=0., rough=.4)
    d.card(root, (0, .65, .78), (1.36, .94), screen_tex, glow=glow)
    for side in (-1, 1):
        d.box(root, (side * .28, 1.56, -.10), (.04, .65, .04), '#6b7280', radius=0., rot=(0, 0, side * 26))


def analog_cabin(d, root, lit=True, wall='#382c24', roof='#201c1a'):
    """Low-poly sharp-edged cabin/house with faceted wedge roof and warm window glow."""
    d.box(root, (0, 2.2, 0), (7.6, 4.4, 6.2), wall, radius=0., rough=.9)
    d.wedge(root, (0, 5.4, 0), (7.9, 2.1, 6.4), roof, rough=.9)
    d.box(root, (-1.8, 2.1, 3.13), (1.4, 2.8, .10), '#1f1916', radius=0.)
    win_col = '#ffcf78' if lit else '#182230'
    d.box(root, (1.65, 2.4, 3.13), (1.55, 1.35, .10), win_col, radius=0., glow=1.6 if lit else .15)
    d.box(root, (1.65, 2.4, 3.19), (.10, 1.35, .06), '#1b1614', radius=0.)
    d.box(root, (1.65, 2.4, 3.19), (1.55, .10, .06), '#1b1614', radius=0.)


def lowpoly_figure(d, root, *, coat='#1c212b', skin='#c4b4a2', pants='#14171f',
                   face_tex='analog_stare', head=(0, 0, 0), arms=(0, 0), stride=0.):
    """Sharp-edged PS1-proportion gaunt figure (zero rounded Roblox bevels)."""
    for i, s in enumerate((-1, 1)):
        leg = root @ transform((s * .28, 1.55, 0), (s * stride, 0, 0))
        d.box(leg, (0, -.76, 0), (.46, 1.52, .48), pants, radius=0., rough=.85)
        arm = root @ transform((s * .76, 2.95, 0), (-arms[i], 0, s * 6))
        d.box(arm, (0, -.68, 0), (.36, 1.36, .36), coat, radius=0., rough=.85)
        d.box(arm, (0, -1.48, 0), (.34, .28, .34), skin, radius=0., rough=.8)
    d.box(root, (0, 2.32, 0), (1.06, 1.48, .58), coat, radius=0., rough=.85)
    skull = root @ transform((0, 3.55, 0), head)
    d.box(skull, (0, 0, 0), (.78, .88, .82), skin, radius=0., rough=.8)
    d.card(skull, (0, 0, .42), (.68, .72), face_tex, glow=.25)
    # Sharp dark low-poly hair cap
    d.box(skull, (0, .42, -.04), (.82, .22, .86), '#161418', radius=0., rough=.9)

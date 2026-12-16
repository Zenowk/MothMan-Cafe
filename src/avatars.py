"""Pose block avatars using a scene's own palette, decals, accessories, and 8 3D hairstyles."""
from dataclasses import dataclass

from faces import face
from stage import transform

SHOULDER = 1.12
SHOULDER_Y = 2.495
CUFF = .743
HAIR_STYLES = ('spiky', 'parted', 'bun', 'bob', 'long', 'pigtails', 'buzz', 'curly')


@dataclass(frozen=True)
class Avatar:
    skin: str
    hair_shadow: str
    hair: str
    hair_light: str
    shirt: str
    trim: str
    feminine: bool = False
    long_hair: bool = False
    hair_style: str = ''
    sleeves: str = '#fff8e4'
    pants: str = '#233248'
    shoes: str = '#132036'
    soles: str = '#d8e6e9'
    laces: str = '#455470'


def shoulder(root, side, angle, tilt):
    return root @ transform((side * SHOULDER, SHOULDER_Y, 0), (-angle, 0, side * tilt))


def block_arm_closeup(draw, root, palette: Avatar, *, scale=1.0):
    """Place the flat end at root, with the sleeve extending along local -Y."""
    s = scale
    b = draw.box
    b(root, (0, -.1755 * s, 0), (.731 * s, .351 * s, .741 * s), palette.skin, .025 * s)
    b(root, (0, -.438 * s, 0), (.736 * s, .196 * s, .745 * s), palette.trim, .01 * s)
    b(root, (0, -.438 * s, 0), (.746 * s, .051 * s, .755 * s), palette.sleeves, .004 * s)
    b(root, (0, -1.0225 * s, 0), (.735 * s, .985 * s, .745 * s), palette.sleeves, .014 * s)


def _hair(d, m, c):
    style = c.hair_style or ('long' if c.long_hair else 'spiky')
    if style not in HAIR_STYLES:
        raise ValueError(f'Unknown hair_style {style!r}; choose from {HAIR_STYLES}')
    b = d.box

    # Keep the temple above the ear. Longer locks fall behind it, not over it.
    for s in (-1, 1):
        b(m, (s * .551, -.065, -.035), (.123, .205, .16), c.skin, .058)
        if style not in ('buzz', 'curly'):
            b(m, (s * .49, .318, -.055), (.176, .224, .838), c.hair, .083)
            b(m, (s * .523, .216, .215), (.103, .20, .119), c.hair, .05, rot=(-18, 0, 0))

    if style == 'spiky':
        b(m, (0, .43, -.06), (1.18, .28, 1.10), c.hair, .10)
        b(m, (0, .10, -.44), (1.16, .78, .32), c.hair_shadow, .10)
        spikes = (
            (-.36, .35, .44, .32, .22, .28, (14, 0, 18), c.hair_shadow),
            (-.12, .38, .47, .34, .24, .30, (18, 0, 8), c.hair),
            (.14, .40, .48, .36, .26, .30, (20, 0, -10), c.hair_light),
            (.38, .35, .43, .30, .22, .28, (14, 0, -20), c.hair),
            (0.0, .54, .10, .44, .24, .46, (18, 0, -6), c.hair_light),
        )
        for x, y, z, sx, sy, sz, rot, col in spikes:
            b(m, (x, y, z), (sx, sy, sz), col, .06, rot=rot)

    elif style == 'parted':
        b(m, (.012, .43, -.04), (1.18, .28, 1.10), c.hair, .11)
        b(m, (0, .12, -.44), (1.16, .74, .30), c.hair_shadow, .10)
        b(m, (.18, .38, .38), (.82, .20, .34), c.hair_light, .08, rot=(8, 0, -10))
        b(m, (-.38, .36, .40), (.36, .18, .30), c.hair, .07, rot=(6, 0, 14))

    elif style == 'bun':
        b(m, (0, .40, -.05), (1.18, .28, 1.10), c.hair, .11)
        b(m, (0, .12, -.44), (1.16, .72, .30), c.hair_shadow, .10)
        for s in (-1, 1):
            b(m, (s * .30, .37, .40), (.52, .18, .32), c.hair_light, .08, rot=(8, 0, -s * 14))
        b(m, (0, .56, -.12), (.38, .12, .38), c.trim, .05)
        d.ball(m, (0, .70, -.12), (.54, .38, .54), c.hair_light)

    elif style == 'bob':
        b(m, (0, .43, -.05), (1.20, .28, 1.12), c.hair, .11)
        b(m, (0, .36, .45), (1.16, .20, .24), c.hair_light, .07)
        b(m, (0, -.06, -.43), (1.22, 1.02, .34), c.hair_shadow, .10)
        for s in (-1, 1):
            b(m, (s * .514, -.08, -.27), (.19, .94, .39), c.hair, .082, rot=(8, 0, s * 3))

    elif style == 'long':
        b(m, (0, .43, -.05), (1.20, .28, 1.12), c.hair, .11)
        b(m, (0, -.36, -.43), (1.22, 1.38, .34), c.hair_shadow, .10)
        for s in (-1, 1):
            b(m, (s * .32, .35, .44), (.54, .20, .26), c.hair_light, .08, rot=(8, 0, -s * 14))
            b(m, (s * .51, -.36, -.30), (.20, 1.38, .43), c.hair, .08, rot=(8, 0, s * 3))

    elif style == 'pigtails':
        b(m, (0, .43, -.05), (1.18, .28, 1.10), c.hair, .11)
        b(m, (0, .36, .45), (1.16, .20, .24), c.hair_light, .07)
        b(m, (0, .14, -.44), (1.16, .66, .28), c.hair_shadow, .09)
        for s in (-1, 1):
            b(m, (s * .61, .32, -.33), (.18, .18, .22), c.trim, .06)
            b(m, (s * .84, .02, -.40), (.29, .82, .29), c.hair, .10, rot=(10, 0, s * 26))
            d.ball(m, (s * 1.01, -.32, -.47), (.26, .28, .26), c.hair_light)

    elif style == 'buzz':
        b(m, (0, .42, -.03), (1.14, .20, 1.06), c.hair, .08)
        b(m, (0, .40, .38), (1.08, .14, .24), c.hair_light, .06)
        b(m, (0, .18, -.45), (1.12, .56, .22), c.hair_shadow, .07)

    elif style == 'curly':
        b(m, (0, .38, -.06), (1.16, .26, 1.08), c.hair_shadow, .10)
        b(m, (0, .10, -.46), (1.16, .74, .28), c.hair_shadow, .10)
        puffs = (
            (-.36, .50, .12, .44, .34, .44, c.hair),
            (0.0, .54, .14, .46, .36, .46, c.hair_light),
            (.36, .50, .12, .44, .34, .44, c.hair),
            (-.24, .50, -.26, .46, .34, .44, c.hair_shadow),
            (.24, .50, -.26, .46, .34, .44, c.hair_shadow),
            (-.32, .36, .42, .38, .26, .32, c.hair),
            (.02, .38, .45, .40, .28, .34, c.hair_light),
            (.34, .35, .42, .38, .26, .32, c.hair),
        )
        for x, y, z, sx, sy, sz, col in puffs:
            d.ball(m, (x, y, z), (sx, sy, sz), col)
        for s in (-1, 1):
            for j in range(3):
                d.ball(m, (s * .49, .32 - j * .081, .19 - j * .26), (.244, .27, .34), c.hair if j % 2 == 0 else c.hair_shadow)


class Avatars:
    """Map role names to Avatar palettes. Build textures once before drawing.

    Optional uniform(palette) returns a torso image. Optional
    headwear(draw, skull, who, palette) adds details in head-local space.
    """
    def __init__(self, palette, *, uniform=None, headwear=None):
        self.palette = palette
        self.uniform = uniform
        self.headwear = headwear

    def build_faces(self, moods=('smile', 'grin', 'sad', 'shock', 'fear', 'plead', 'blink',
                                 'rest', 'focus', 'smirk', 'gasp', 'cry', 'angry')):
        textures = {}
        if self.uniform is not None:
            for name, c in self.palette.items():
                textures[name + '_uniform'] = self.uniform(c)
        styles = sorted({c.feminine for c in self.palette.values()}, reverse=True)
        for mood in moods:
            for feminine in styles:
                textures[f'{mood}_{feminine}'] = face(mood, feminine)
        return textures

    def actor(self, draw, root, who, *, mood='smile', blink=False, head=(0, 0, 0),
              arms=(0, 0), stride=0, sit=False, tilt=(0, 0), hands=(1, 1),
              torso=(0, 0, 0), hip_y=0., pose=None):
        leg_angles = None
        if pose is not None:
            hip_y = pose.hip_y
            torso = pose.torso
            head = pose.head
            arms = (pose.l_arm[0], pose.r_arm[0])
            tilt = (pose.l_arm[2], pose.r_arm[2])
            leg_angles = (pose.l_leg, pose.r_leg)
            if mood == 'smile' and pose.expression != 'rest':
                mood = pose.expression
        c = self.palette[who]
        b = draw.box
        upper_root = root @ transform((0, 1.39 + hip_y, 0), torso) @ transform((0, -1.39, 0))
        for i, s in enumerate((-1, 1)):
            leg_rot = (-90, 0, 0) if sit else (leg_angles[i] if leg_angles is not None else (s * stride, 0, 0))
            leg = root @ transform((s * .369, 1.39 + hip_y, 0), leg_rot)
            if sit:
                b(leg, (0, -.407, 0), (.72, 1.01, .722), c.pants, .016)
                leg = leg @ transform((0, -.841, 0), (90, 0, 0))
            length = .8 if sit else 1.39
            b(leg, (0, -(length - .19) / 2, 0), (.72, length - .18, .716), c.pants, .016)
            b(leg, (0, .114 - length, 0), (.72, .165, .716), c.shoes, .013)
            b(leg, (0, .027 - length, 0), (.72, .054, .716), c.soles, .007)
            for j in range(3):
                b(leg, (0, .39 - length - .061 * j, .36), (.64 - j * .07, .025, .012), c.laces, .001, rot=(0, 0, s * 4))
            arm = shoulder(upper_root, s, arms[i], tilt[i])
            b(arm, (0, -.158, 0), (.735, .985, .745), c.sleeves, .014)
            for y in (.095, -.013):
                b(arm, (0, y, 0), (.742, .058, .753), c.shirt, .005)
            b(arm, (0, -CUFF, 0), (.736, .196, .745), c.trim, .01)
            b(arm, (0, -CUFF, 0), (.746, .051, .755), c.shirt, .004)
            if hands[i]:
                palm = arm @ transform((0, -.833, 0))
                palm[:3, :3] *= hands[i]
                b(palm, (0, -.175, 0), (.731, .351, .741), c.skin, .025)
        b(upper_root, (0, 2.103, 0), (1.477, 1.463, .758), c.shirt, .015)
        if self.uniform is not None:
            draw.card(upper_root, (0, 2.103, .384), (1.47, 1.456), who + '_uniform')
        skull = upper_root @ transform((0, 3.305, 0), head)
        b(skull, (0, 0, 0), (1.117, .969, 1.024), c.skin, .221)
        expression = 'blink' if blink else mood
        draw.card(skull, (0, -.047, .517), (.799, .573), f'{expression}_{c.feminine}', glow=.44)
        _hair(draw, skull, c)
        if self.headwear is not None:
            self.headwear(draw, skull, who, c)

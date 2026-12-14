"""Pose block avatars using a scene's own palette, decals and accessories."""
from dataclasses import dataclass
from math import cos, pi, sin

from PIL import Image, ImageDraw

from faces import face
from stage import transform

SHOULDER = 1.12
SHOULDER_Y = 2.495
CUFF = .743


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
    sleeves: str = '#fff8e4'
    pants: str = '#233248'
    shoes: str = '#132036'
    soles: str = '#d8e6e9'
    laces: str = '#455470'


def shoulder(root, side, angle, tilt):
    return root @ transform((side*SHOULDER, SHOULDER_Y, 0), (-angle, 0, side*tilt))


def _sweep(c):
    # Layered tapered tufts wrap around three sides of the hairline.
    im = Image.new('RGBA', (768, 512))
    d = ImageDraw.Draw(im)
    layers = ((1, 0, c.hair_shadow), (.79, -5, c.hair), (.16, -27, c.hair_light))
    for j, (x0, y0, x1, y1) in enumerate([
        (360,20,707,480), (350,18,602,492), (311,51,468,455),
        (365,29,39,469), (332,89,137,491), (298,51,286,426),
        (365,42,27,251), (332,42,737,340), (394,68,559,433),
        (325,65,191,341), (353,32,32,181), (309,16,662,138),
    ]):
        for w, dy, tint in layers:
            pts = []
            for k in range(51):
                t = k/50
                x = x0 + (x1-x0)*t
                y = y0 + (y1-y0)*t*t + dy
                r = (100+j%3*14)*sin((.35+.65*t)*pi)*w
                pts.append((x, y, r))
            d.polygon([(x,y-r) for x,y,r in pts] + [(x,y+r) for x,y,r in reversed(pts)], fill=tint)
    return im


def _hair(d, m, who, c):
    d.box(m, (0,.395,-.071), (1.19,.458,1.122), c.hair, .191)
    d.box(m, (0,.13,-.41), (1.165,.79,.499), c.hair_shadow, .17)
    for side in (-1, 1):
        for j in range(6):
            d.ball(m, (side*(.49+.031*cos(j)),.29+.033*sin(j),-.381+j*.143),
                   (.28,.714+.104*cos(j),.414), c.hair if j%2 else c.hair_shadow, rot=(8+8*j,0,side*16))
        d.card(m, (side*.593,.259,-.003), (1.174,.797), who+'_bangs', rot=(0,side*86,side*5))
        if c.long_hair:
            d.box(m, (.572*side,.011,.131), (.181,1.07,.717), c.hair, .08, rot=(0,0,side*6))
    d.card(m, (0,.399,.536), (1.455,.693), who+'_bangs', glow=.18)
    d.card(m, (0,.51,.314), (1.38,.63), who+'_bangs', rot=(-18,0,-12), glow=.19)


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
                                 'rest', 'focus', 'smirk', 'gasp', 'cry')):
        textures = {}
        for name, c in self.palette.items():
            if self.uniform is not None:
                textures[name+'_uniform'] = self.uniform(c)
            textures[name+'_bangs'] = _sweep(c)
        styles = sorted({c.feminine for c in self.palette.values()}, reverse=True)
        for mood in moods:
            for feminine in styles:
                textures[f'{mood}_{feminine}'] = face(mood, feminine)
        return textures

    def actor(self, draw, root, who, *, mood='smile', blink=False, head=(0,0,0),
              arms=(0,0), stride=0, sit=False, tilt=(0,0), hands=(1,1)):
        c = self.palette[who]
        b = draw.box
        for i, s in enumerate((-1, 1)):
            leg = root @ transform((s*.369,1.39,0), (-90 if sit else s*stride,0,0))
            if sit:
                b(leg, (0,-.407,0), (.72,1.01,.722), c.pants, .016)
                leg = leg @ transform((0,-.841,0), (90,0,0))
            length = .8 if sit else 1.39
            b(leg, (0,-(length-.19)/2,0), (.72,length-.18,.716), c.pants, .016)
            b(leg, (0,.114-length,0), (.72,.165,.716), c.shoes, .013)
            b(leg, (0,.027-length,0), (.72,.054,.716), c.soles, .007)
            for j in range(3):
                b(leg, (0,.39-length-.061*j,.36), (.64-j*.07,.025,.012), c.laces, .001, rot=(0,0,s*4))
            arm = shoulder(root, s, arms[i], tilt[i])
            b(arm, (0,-.158,0), (.735,.985,.745), c.sleeves, .014)
            for y in (.095, -.013):
                b(arm, (0,y,0), (.742,.058,.753), c.shirt, .005)
            b(arm, (0,-CUFF,0), (.736,.196,.745), c.trim, .01)
            b(arm, (0,-CUFF,0), (.746,.051,.755), c.shirt, .004)
            if hands[i]:
                palm = arm @ transform((0,-.833,0))
                palm[:3,:3] *= hands[i]
                b(palm, (0,-.175,0), (.731,.351,.741), c.skin, .025)
        b(root, (0,2.103,0), (1.477,1.463,.758), c.shirt, .015)
        if self.uniform is not None:
            draw.card(root, (0,2.103,.384), (1.47,1.456), who+'_uniform')
        skull = root @ transform((0,3.305,0), head)
        b(skull, (0,0,0), (1.117,.969,1.024), c.skin, .221)
        expression = 'blink' if blink else mood
        draw.card(skull, (0,-.047,.517), (.799,.573), f'{expression}_{c.feminine}', glow=.44)
        _hair(draw, skull, who, c)
        if self.headwear is not None:
            self.headwear(draw, skull, who, c)

"""Character designs: everyone outside the cast is modelled for its own story, then kept for reuse.

    studio.cmd src/designs.py cast SLUG          who this story needs, and what is still missing
    studio.cmd src/designs.py new NAME --who "one sentence" --size 2.1 --voice NPC_Female --pitch -3 [--base person]      an empty design file to fill in
    studio.cmd src/designs.py concept NAME       the brief for the artist who draws its reference sheet. --run sends it to Astra through Codex
    studio.cmd src/designs.py sheet NAME [NAME]  films each design from every side, beside the lead and your references (about 15 seconds)
    studio.cmd src/designs.py look NAME --reader D1 --sees "..." --score 4 --fix "..."     a fresh pair of eyes records what it sees, once per version
    studio.cmd src/designs.py list               every finished design, ready to use again
    studio.cmd src/designs.py help               how to write a design
"""
import argparse
import json
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'work' / 'designs'
BASES = ('person', 'brute', 'beast', 'serpent', 'floater', 'crawler', 'blob')
LEAST, KINDS, PASS = 14, 3, 4      # different shapes on a finished model, different materials, and the score it needs

# What the plain body of each base measures, in studs, from creatures.py. The guide and the artist's brief both read it.
BUILT = {
    'person': dict(head=1.4, legs=2, arms=2, tall=5.3, shape='R6: cylindrical head 1.2 high, block torso 2 wide x 1 deep x 2 high, block arms and legs 1 x 1 x 2, no fingers'),
    'brute': dict(head=2., legs=2, arms=2, tall=5.4, shape='hunched torso 4 wide x 2.1 deep x 3.1 high, head 1.7 high set low in front of the shoulders, arms 1.1 thick that reach almost to the floor, legs 1.4 long and 1.1 thick'),
    'beast': dict(head=1.9, legs=4, arms=0, tall=5.2, shape='body 2.3 wide x 4.5 long x 1.9 high, head 1.6 high with a snout 1 long, held up in front on a short neck, legs 2.1 long and 0.7 thick, one tail'),
    'serpent': dict(head=1.7, legs=0, arms=0, tall=5.6, shape='coils on the floor 4 wide and 2.1 high, an upright neck 1.3 thick and 3 long, head 2.1 long and 1.1 high'),
    'floater': dict(head=3.7, legs=0, arms=0, tall=5.6, shape='head and body are one ball 3.7 wide, 1.9 above the floor, with six thin tendrils below it'),
    'crawler': dict(head=2.4, legs=8, arms=0, tall=5., shape='round belly 3.6 wide x 4.2 long x 3.2 high, head 2 high, low in front of it, thin legs that rise, bend and reach down far outside the body'),
    'blob': dict(head=5.5, legs=0, arms=0, tall=4.7, shape='head and body are one dome 5.5 wide x 5.1 deep x 4.7 high, flat on the floor, with the face on its front'),
}


def limbs_of(base):
    """The legs and arms of a base in words."""
    words = {0: 'no', 2: 'two', 4: 'four', 8: 'eight'}
    return f'{words[BUILT[base]["legs"]]} legs and {words[BUILT[base]["arms"]]} arms'


GUIDE = '''A design is one JSON file. Make the thing in the story, not a recoloured toy. Aim for the best models in a big Roblox game:
still blocky, and covered in sculpted hair, clothes, armour, straps, buttons, trims and gear.

{
 "who": "ticket inspector from a moon that has no buses", "based_on": "", "references": ["C:/.../picture.png"],
 "base": "person",                      person, brute, beast, serpent, floater, crawler or blob. Use person for anything with two arms and two legs
 "size": 1.9,                           metres. The lead is 1.8
 "body": {"head": {"color": [.3,.8,.5], "material": "skin"}, "torso": {...}, "arms": {...}, "hands": {...}, "legs": {...}, "feet": {...}},
                                        the other bases take all paint from torso. "belly" adds a colour on brute, beast, serpent and blob, "trim" on beast and crawler
 "hide": ["torso"],                     leave out a plain part the base has (head, torso, arms, hands, legs or tail) and sculpt your own. Do this on every base but person
                                        Paint in "body" that no plain part shows any more is refused, so paint your shapes instead
 "hair": {"style": "spiky", "color": [.9,.7,.1]},       HAIR. Person only
 "face": {"style": "drawn"}             the cast's drawn face, person only. "ink", "white" and "glow" recolour it: glowing ink on a dark head is a robot screen
      or {"style": "sculpted", "eyes": 2, "mouth": "plain", "wide": 1.25, "at": [0,0,0], "trim": tusks colour,
          "eye": {"shape": "round", "size": 1.2, "white": [..], "iris": [..], "pupil": "round"}}
                                        real eyes for aliens, monsters and cartoons, on every base. eyes 1-8, mouth plain, fangs, tusks, beak or none. "wide" and "tall" in studs
                                        "row": true lines three eyes up. "round": false flattens a face on a blocky head. "brow" a colour, "brow_size" 1.3 thicker (or one per eye, null skips). Inside "eye", "lid" 0 to 0.9 is a heavy upper lid; "size" and "lid" also take one value per eye (null skips)
                                        shape round, almond, tall or narrow, pupil round, slit, big or none, "glow": true for shining eyes
 "voice": "NPC_Male", "pitch": 2,
 "maps": true, "relief": false,         optional PBR map sets (on by default) and parallax relief (off by default, large flat faces only)
 "shapes": [ ... ]                      at least LEAST different ones, in at least KINDS materials. Good ones use 30 to 80.
                                        Copies of one shape count once, also when moved, turned or recoloured. Hidden parts count for nothing
}

SHAPES. Every shape has "on" (head, torso, hips, arm, forearm, hand, leg, shin, foot), "kind", "color" and "material".
A picture has no "color". `designs.py sheet` refuses anything the model would ignore and says what to do.
Sizes are in studs. A person: head 1.4 wide and 1.2 high, torso 2 x 1 x 2, each arm and leg 1 x 1 x 2. Each part's origin is its middle, +x right of picture,
-y front, +z up. So the chest surface is y = -0.5, the face surface y = -0.7, the top of the head z = 0.63.
On limbs +x points away from the body and one shape dresses both sides, unless it has "side": "L" or "R". "L" is the right of the picture.
Anything held goes on "hand" with "side": "R" and points to -y, so it points up when the arm is raised.

    box     size [x,y,z], taper [top x, top y], lean [x,y]            ball   size [x,y,z], cut [0.5,1] keeps the upper half
    cone    r, r2 (top), high, sides (4 makes a pyramid, 6 a bolt)     ring   r, thick, tall
    tube    path [[x,y,z],...], r or [r,r,...], flat                   horns, tails, tentacles, hoses, straps, locks of hair
    plate   points [[x,z],...], thick, smooth 0-3                      any flat outline: armour, emblems, fins, blades, collars, leaves
    loft    sections [{"z","w","d","x","y","round"},...] bottom to top  helmets, boots, snouts, bodies, hats, vehicles
    cloth   wide, wide2, high, folds, depth, flare, ragged             capes and banners. skirt  r, r2, high, folds, flat    robes and coats
    letters text, size, thick
    picture file, size [w,h]                                          painted art from the concept folder, such as "zib/torso-front.png" at y -0.505 on a
                                                                      torso with size [1.98,1.98]. Turn it 180 around z for the back. wrap bends it round a head, with y 0
                                                                      Companion -normal.png, -rough.png and -height.png beside the file are picked up automatically

    at [x,y,z]   turn [x,y,z] degrees   bevel   scale                  wrap 0.74 bends a box or plate around a head and sets it 0.74 from the middle, so leave y at 0
                                                                       on a flat chest use wrap 1.3 with y 0.8, which curves it against the front at -0.5
    mirror true  adds the other side    around 8 (with arc, from) repeats in a ring around the part    copies {"n":4,"step":[0,0,.2],"turn":[..],"scale":.9}
    sway 20      swings from "at" by that many degrees: capes, tails, antennae, ponytails, lanterns. Each copy has its own hinge
    jaw 30       on the head only: opens down by that many degrees when the character talks or gapes. -10 lifts an upper bill. It turns at "at", or at
                 "hinge" [x,y,z]. Give a bill, its teeth and its tongue the same hinge, and set "mouth": "none" in face so no second mouth floats there
    material     MATERIALS
    pattern      PATTERNS, with color2 and pattern_size (studs). "fade" runs to color2 at the bottom
    glow 2       shines. Use it on one or two things only

THE OTHER BASES give you joints that walk, look and talk. Their plain parts are only a guide, so hide them and loft your own over the same space.
Studs from each part's origin. Hips is the same as torso, except on a serpent.
PLAINBODIES
The eyes and mouth stay where they are unless "face" has "at" [x,y,z] to move them.
    beast    torso x +-1.15, y -2.1 to 2.4, z -1 to 0.9. Head x +-0.9, y -1 to 0.7, z -0.8 to 0.8, eyes y -1.05 z 0.2, mouth y -2 z -0.55. The neck joins torso
             y -2 z 0.5 to head y 0.3 z -0.6 and belongs on the torso. Four legs 2.1 long and 0.7 thick, foot origin 0.2 above the floor
    brute    torso x +-2, y -1 to 1.1, z -2.1 to 1. Head x +-1, y -0.9 to 0.8, z -0.9 to 0.9, eyes y -1. Arms 1.05 thick, forearm and hand on the elbow
    serpent  torso is the neck, radius 0.65, z -1 to 2. Hips is the coils on the floor, x and y +-2, z -1.05 to 1.05. Hiding torso removes both
             Head x +-0.85, y -1.7 to 0.45, z -0.6 to 0.5, eyes y -1.7
    floater  head and torso are one ball of radius 1.85, eyes y -1.8. Tendrils count as tail
    crawler  torso is the belly ball, radius 1.8 at y 0.5. Head x +-1.2, y and z +-1, eyes y -1. Leg, shin and foot sit along each leg, +x outward
             The plain leg reaches the floor. The foot origin is on it, 0.4 above the floor, so build a foot down to z -0.4
    blob     torso x +-2.75, y +-2.5, z -1.6 to 3.1. The head's origin is 1.15 above the torso's. From there eyes y -2.2 z 0.5, mouth y -2.6 z -0.4

BUILD FROM THE REFERENCE SHEET. Every design has a folder beside its file with sheet.png, drawn by an artist. Open it first and keep it open.
- Write down every separate piece you see, from head to foot. Each becomes one or more shapes. Miss none.
- Measure. The head's width is your ruler, in studs: HEADWIDTHS.
- Put the painted torso art on the torso, then sculpt the pieces that stick out over it: lapels, belts, pouches, armour, collars.
- After each `designs.py sheet`, put the model next to the drawing and list the five biggest differences. Fix those. Do this at least three times.

WHAT MAKES IT GOOD
- Silhouette first: one huge piece, about twice as wide as the head, that nobody else has: a hat, crown, wings, pack or collar. Then clothing, armour and hair. Then buttons, rivets and straps.
- Layer a star six deep: shirt, vest, collar, belt, buckle and badge, each standing out a little from the one below. A passer-by needs a print and two raised pieces.
- Pipe the edges. Put a thin strip in a lighter colour along hems, cuffs, collars and lapels. Cloth has a weave of its own, and "stitches" sews a row of thread, in color2, along the top and bottom of a piece.
- Two or three colours and one accent. Match materials to things: cloth is not plastic, and metal is not grey paint.
- One thing about them that tells the joke before they speak.
- Copy what makes a reference recognisable: its outline, hair, colours, emblem placement and gear. Put the picture beside the sheet and compare.
'''
GUIDE = GUIDE.replace('HEADWIDTHS', ', '.join(f'{base} {b["head"]:g}' for base, b in BUILT.items()))
GUIDE = GUIDE.replace('PLAINBODIES', '\n'.join(f'    {base:<8} {limbs_of(base)}, {BUILT[base]["tall"]:g} tall: {BUILT[base]["shape"]}' for base in BASES[1:]))

NEED = {'box': ('size',), 'ball': ('size',), 'cone': ('r', 'high'), 'tube': ('path',), 'plate': ('points',), 'loft': ('sections',), 'ring': ('r',),
        'cloth': ('wide', 'high'), 'skirt': ('r', 'high'), 'letters': ('text',), 'picture': ('file', 'size')}
VIEWS = ('sheet.png', 'face.png', 'notes.md')      # what the artist must deliver. torso-front.png, torso-front-normal.png, torso-front-rough.png and torso-back.png help
REGIONS = ('head', 'torso', 'arms', 'hands', 'legs', 'feet', 'belly', 'trim')
# What gives each kind its form, with the values sculpt.py uses when a design leaves them out.
FORM = {'box': {'size': None, 'taper': (1, 1), 'lean': (0, 0)}, 'ball': {'size': None, 'cut': (0, 1)}, 'cone': {'r': None, 'r2': 0, 'high': None, 'sides': 24},
        'tube': {'path': None, 'r': .1, 'flat': 1, 'sides': 14}, 'plate': {'points': None, 'thick': .1, 'smooth': 0}, 'loft': {'sections': None, 'smooth': True},
        'ring': {'r': None, 'thick': .08, 'tall': None}, 'cloth': {'wide': None, 'wide2': None, 'high': None, 'folds': 5, 'depth': .09, 'flare': .25, 'ragged': 0},
        'skirt': {'r': None, 'r2': None, 'high': None, 'folds': 5, 'depth': .09, 'flat': .7, 'ragged': 0}, 'letters': {'text': None, 'size': .5, 'thick': .06},
        'picture': {'file': None, 'size': None}}
ARMS, LEGS = ('arm', 'forearm', 'hand'), ('leg', 'shin', 'foot')
# The plain parts each base draws until `hide` removes them. A limb shape on a base without that limb is never drawn.
PLAIN = {'person': {'head', 'torso', 'arms', 'hands', 'legs', 'feet'}, 'brute': {'head', 'torso', 'arms', 'legs'}, 'beast': {'head', 'torso', 'legs', 'tail'},
         'serpent': {'head', 'torso'}, 'floater': {'torso', 'tail'}, 'crawler': {'head', 'torso', 'legs'}, 'blob': {'torso'}}
SECOND = {'brute': ('belly',), 'beast': ('belly', 'trim'), 'serpent': ('belly',), 'floater': (), 'crawler': ('trim',), 'blob': ('belly',)}      # extra colours each plain body shows
# The plain parts that show each extra colour. A serpent's torso is its neck and its coils.
SHOWS = {('brute', 'belly'): {'head', 'torso', 'arms'}, ('beast', 'belly'): {'head', 'torso'}, ('beast', 'trim'): {'tail'}, ('serpent', 'belly'): {'torso'},
         ('crawler', 'trim'): {'torso'}, ('blob', 'belly'): {'torso'}}
PAINT = ('color', 'material', 'color2', 'pattern', 'pattern_size', 'glow', 'maps', 'relief')
PLACE = ('on', 'kind', 'name', 'note', 'at', 'turn', 'scale', 'wrap', 'mirror', 'around', 'arc', 'from', 'copies', 'sway', 'side', 'jaw', 'hinge')
# Options that take one number, lowest to highest. The OPTIONAL ones may also be null.
LIMITS = {'scale': (.01, 50), 'bevel': (0, 5), 'wrap': (0, 50), 'sway': (-90, 90), 'jaw': (-90, 90), 'arc': (-360, 360), 'from': (-360, 360), 'pattern_size': (.05, 50), 'glow': (0, 100),
          'r': (0, 50), 'r2': (0, 50), 'high': (.001, 50), 'thick': (.001, 50), 'tall': (.001, 50), 'flat': (.01, 20), 'wide': (.001, 50), 'wide2': (.001, 50),
          'folds': (0, 60), 'depth': (-5, 5), 'flare': (-20, 20), 'ragged': (0, 1)}
OPTIONAL = ('wrap', 'sway')


def folder():
    import story
    return story.KIT / 'designs'


def path(name):
    if not re.fullmatch(r'[a-z0-9][a-z0-9-]{1,40}', str(name)):
        raise ValueError(f'design {name!r}: use small letters, numbers and dashes')
    return folder() / f'{name}.json'


def load(name):
    p = path(name)
    if not p.is_file():
        raise ValueError(f'no design called {name}. Make it with: studio.cmd src/designs.py new {name} --who "..." --size METRES --voice VOICE --pitch NUMBER')
    try:
        d = json.loads(p.read_text(encoding='utf-8'))
    except ValueError as error:
        raise ValueError(f'{p.name} is not valid JSON: {error}')
    if not isinstance(d, dict):
        raise ValueError(f'{p.name} must be one JSON object')
    return d


def art(file):
    """A painted picture in the designs folder. Nothing outside it can be used."""
    home = folder().resolve()
    p = (home / str(file)).resolve()
    if home not in p.parents or p.suffix.lower() not in ('.png', '.jpg', '.jpeg', '.webp') or not p.is_file():
        raise ValueError(f'no picture {file} in {home.name}/. Use a path like "zib/torso-front.png"')
    return p


def concept(name):
    """The artist's reference sheet, or None."""
    p = folder() / name / VIEWS[0]
    return p if p.is_file() else None


def undrawn(name):
    """The files the modeller needs that the artist has not delivered."""
    home = folder() / name
    return [v for v in VIEWS if not (home / v).is_file() or not (home / v).stat().st_size]


def artist_brief(name):
    """Everything an image model needs to draw the blueprint the modeller builds from."""
    d = load(name)
    refs = ''.join(f'\n- {p}' for p in _pictures(d))
    home = folder() / name
    base = d.get('base', 'person')
    built, person = BUILT[base], base == 'person'
    fixed = '' if person else ' Use chunky rounded blocks, like the cast. Keep these proportions and this number of limbs, because the joints that move them are fixed.'
    still = ('arms at the sides' if built['arms'] else 'standing still') + ('' if person else ', mouth closed')
    third = ('torso-front.png and torso-back.png: flat painted clothing art that fills the whole square, straight on, no background, perspective or cast shadow, as if painted on the front and back of the torso block. Show the weave or knit of the cloth, rows of stitches, soft folds, lapels and light trim on the hems, large enough to see on a phone, in the colours of the sheet. Also make torso-front-normal.png (tangent-space normal map, lilac base, raised folds, stitches and trim) and torso-front-rough.png (greyscale roughness map, dark where glossy and light where matte cloth), aligned pixel for pixel with torso-front.png.'
             if built['arms'] else 'mouth.png: the head straight on from the side, with its bill, snout or jaws wide open. Skip it if nothing opens.')
    return f"""You are the character designer for a comedy action animation made with blocky Roblox R6 style 3D characters. Another agent builds your design in Blender, so your pictures are the blueprint. Use your image generation tool. Do not write 3D code, edit source files or run git.

CHARACTER: {d.get('who', '')}. Height {d.get('size', 1.8)} m. The hero is 1.8 m.{' Based on: ' + d['based_on'] + '. The creator has the rights. A fan must recognise it at once, so match its outline, hair, colours, emblem and gear.' if d.get('based_on') else ''}
BODY: {base}, with {limbs_of(base)}. In studs, the head is {built['head']:g} wide and the whole body {built['tall']:g} high. {built['shape'][0].upper() + built['shape'][1:]}.{fixed}
LOOK AT FIRST: {ROOT / 'work' / 'cast' / 'cast-lineup.png'} shows the main cast it stands beside.{chr(10) + 'THE CREATOR SENT THESE. Open every one and follow them:' + refs if refs else ''}

Make it look like a premium character from a top Roblox game: one huge piece nobody else has, about twice as wide as the head, such as a hat, crown, wings or pack. Layered sculpted clothes and gear, light piping on every hem and edge, rich materials, two or three colours and an accent, an appealing face with a mouth that can open wide and read on a phone. Comic, never grim. One detail tells the joke before it speaks.

MAKE THESE in {home}:
1. sheet.png: one wide landscape reference sheet. The same character four times at the same scale, {still}: front, three-quarter, side, back. Front, side and back are straight on views from a level camera without perspective, like a technical drawing, so they can be measured. Even light, plain light grey background, whole body in frame, all on one floor line, no text.
2. face.png: square close-up of the head, straight on from the front, without perspective.
3. {third}
4. notes.md, under 250 words: palette as RGB 0 to 1 for each material, the three things that make the silhouette, every separate piece from head to foot with its size in studs (the head is {built['head']:g} wide) and material, {'' if person else 'where a bill or jaw hinges, '}and the detail that carries the joke.

Look at your pictures. Redo the sheet once if the views show different characters or the body is not blocky. Reply with the file paths."""


def draw(name):
    """Send the brief to Astra through the Codex command line, for runs without T3 Code."""
    import shutil
    import subprocess
    tool = shutil.which('codex')
    if not tool:
        raise ValueError('Codex is not installed. Give the brief from `designs.py concept` to any agent that can make images.')
    (folder() / name).mkdir(parents=True, exist_ok=True)
    pictures = [q for p in _pictures(load(name))[:6] for q in ('-i', str(p))]
    subprocess.run([tool, 'exec', '-m', 'gpt-6.3-astra', '-s', 'workspace-write', '-C', str(ROOT), *pictures, '-'], input=artist_brief(name), text=True, encoding='utf-8', timeout=1500)
    if undrawn(name):
        raise ValueError(f'Astra finished without {", ".join(undrawn(name))}. Read its reply above.')
    return concept(name)


def fingerprint(d, *, plain=False):
    """What the model looks like. Notes, references and the voice do not change the picture."""
    import hashlib
    from review_store import digest
    import sculpt
    design_maps = False if plain else bool(d.get('maps', sculpt.DEFAULT_MAPS))
    design_relief = False if plain else bool(d.get('relief', sculpt.DEFAULT_RELIEF) and design_maps)
    painted, mapped, rel_kinds = [], set(), set()
    for s in d.get('shapes') or []:
        if not isinstance(s, dict):
            continue
        s_maps = False if plain else bool(s.get('maps', design_maps))
        s_relief = bool(s_maps and (False if plain else bool(s.get('relief', design_relief))) and sculpt.shape_allows_relief(s))
        if s.get('kind') == 'picture':
            p = folder() / str(s.get('file'))
            if p.is_file():
                entry = [hashlib.sha1(p.read_bytes()).hexdigest()]
                comp = sculpt.picture_map_hashes(p, maps=s_maps, relief=s_relief)
                if comp:
                    entry.append(comp)
                painted.append(entry[0] if len(entry) == 1 else entry)
        elif s_maps:
            mat = s.get('material', 'plastic')
            (rel_kinds if s_relief else mapped).add(mat)
    if not plain:
        base, hide = d.get('base', 'person'), set(d.get('hide') or [])
        body = d.get('body') if isinstance(d.get('body'), dict) else {}
        left = PLAIN.get(base, set()) - hide
        if base == 'person':
            defaults = {'head': 'skin', 'torso': 'cloth', 'arms': 'cloth', 'hands': 'skin', 'legs': 'cloth', 'feet': 'rubber'}
            for key in left:
                part = body.get(key) if isinstance(body.get(key), dict) else {}
                p_maps = bool(part.get('maps', design_maps))
                if p_maps:
                    mat = part.get('material', defaults[key])
                    p_relief = bool(part.get('relief', design_relief) and sculpt.body_part_allows_relief(key))
                    (rel_kinds if p_relief else mapped).add(mat)
            if (d.get('hair') or {}).get('style') == 'ponytail' and design_maps:
                mapped.add('cloth')
        else:
            if base == 'floater' and 'head' in hide:
                left = left - {'torso'}
            if left:
                main = {**(body.get('torso') if isinstance(body.get('torso'), dict) else {}),
                        **(body.get('head') if isinstance(body.get('head'), dict) else {})}
                if main.get('maps', design_maps):
                    mapped.add(main.get('material', 'skin'))
    surface_digests = {}
    if mapped - rel_kinds:
        surface_digests.update(sculpt.map_hashes(mapped - rel_kinds, for_set=False, relief=False))
    if rel_kinds:
        surface_digests.update(sculpt.map_hashes(rel_kinds, for_set=False, relief=True))
    extra = {'surfaces': surface_digests} if surface_digests else {}
    return digest({'painted': painted, **extra, **{k: v for k, v in d.items() if k not in ('who', 'based_on', 'references', 'voice', 'pitch')}})


def version(name):
    """What a reader judged: the model, the drawing it was built from and the creator's pictures. A change to any of them needs a new look."""
    import hashlib
    from review_store import digest
    d = load(name)
    files = [concept(name), *(Path(p) for p in d.get('references') or [])]
    return digest([fingerprint(d), *(hashlib.sha1(p.read_bytes()).hexdigest() if p and p.is_file() else None for p in files)])


def _number(v, low=-1000, high=1000):
    return isinstance(v, (int, float)) and not isinstance(v, bool) and low <= v <= high


def _numbers(v, n=None, low=-1000, high=1000):
    return isinstance(v, (list, tuple)) and (n is None or len(v) == n) and all(_number(q, low, high) for q in v)


def _one(v, options):
    return isinstance(v, str) and v in options


def _voices():
    """Names with a recorded voice, in small letters. Empty on a computer without the registry."""
    from review_store import read_json
    known = read_json(ROOT / 'work' / 'cast' / 'cast_voices.json', {}) or {}
    return {k.lower() for k in known.get('characters', known)}


def check(d):
    """Everything wrong with a design, before Blender starts. Anything the model would ignore is named here, with what to do instead."""
    import sculpt
    bad = []

    def want(ok, text):
        if not ok:
            bad.append(text)
        return bool(ok)

    def table(v, what):
        """An object, or an empty one after saying it is not."""
        return v if want(isinstance(v, dict), f'{what} must be an object, such as {{"color": [.3, .8, .5]}}') else {}

    def known(v, keys, what):
        for key in v:
            want(key in keys, f'{what} does not use "{key}", so it would do nothing. Remove it or fix the spelling. It can have {", ".join(keys)}')

    def colour(v, what):
        want(_numbers(v, 3, 0, 1), f'{what} is [r, g, b] from 0 to 1')

    def paint(v, what):
        for key in ('color', 'color2'):
            if v.get(key) is not None:
                colour(v[key], f'{what}: {key}')
        want(_one(v.get('material', 'plastic'), sculpt.SURFACES), f'{what}: material is {", ".join(sculpt.SURFACES)}')
        pattern = v.get('pattern')
        want(pattern is None or _one(pattern, sculpt.PATTERNS), f'{what}: pattern is {", ".join(sculpt.PATTERNS)}')
        want(pattern or v.get('color2') is None, f'{what}: color2 only shows in a pattern. Add "pattern" or remove color2')
        want('pattern_size' not in v or pattern and pattern != 'fade', f'{what}: pattern_size needs a pattern that repeats. Add one or remove pattern_size')
        for key in ('pattern_size', 'glow'):
            want(key not in v or _number(v[key], *LIMITS[key]), f'{what}: {key} is a number from {LIMITS[key][0]} to {LIMITS[key][1]}')
        for key in ('maps', 'relief'):
            want(key not in v or isinstance(v[key], bool), f'{what}: {key} is true or false')

    base, person = d.get('base', 'person'), d.get('base', 'person') == 'person'
    if not want(_one(base, BASES), f'base is {", ".join(BASES)}'):
        return bad      # every rule below depends on the base
    known(d, ('who', 'based_on', 'references', 'base', 'size', 'body', 'hide', 'hair', 'face', 'voice', 'pitch', 'shapes', 'note', 'maps', 'relief', *(('girth',) if person else ())), 'a design' if person else f'a {base} design')
    for key in ('maps', 'relief'):
        want(key not in d or isinstance(d[key], bool), f'{key} is true or false')
    want(str(d.get('who') or '').strip(), 'say who it is in `who`')
    want(_number(d.get('size', 1.8), .5, 6), 'size is 0.5 to 6 metres')
    want(_number(d.get('girth', .31), .1, 3), 'girth is half the width on the floor, 0.1 to 3')
    want(_number(d.get('pitch', 0), -8, 8), 'pitch is -8 to 8')
    want(isinstance(d.get('references') or [], list) and all(isinstance(p, str) for p in d.get('references') or []), 'references is a list of picture paths')
    if d.get('voice'):
        names = _voices()
        want(isinstance(d['voice'], str) and (not names or d['voice'].strip().lower() in names or d['voice'].lower().startswith('npc_')), f'voice is NPC_Male, NPC_Female or one of {", ".join(sorted(names))}')

    hide = d.get('hide') or []
    can = [p for p in ('head', 'torso', 'arms', 'hands', 'legs', 'tail') if p in PLAIN[base] or (base, p) == ('floater', 'head')]
    if not want(isinstance(hide, list) and all(isinstance(p, str) for p in hide), 'hide is a list, such as ["torso"]'):
        hide = []
    for part in hide:
        want(part in can, f'hide: a {base} has no separate plain {part} to leave out. It can hide {", ".join(can)}')

    for key, part in table(d.get('body') or {}, 'body').items():
        what = f'body.{key}'
        if person and key in ('belly', 'trim'):
            want(False, f'{what}: a person has no {key} colour. Dress it with shapes, and paint {", ".join(REGIONS[:6])}')
            continue
        if not want(key in REGIONS, f'{what}: use {", ".join(REGIONS[:6] if person else ("torso", *SECOND[base]))}'):
            continue
        if not person and key not in ('torso', *SECOND[base]):
            want(False, f'{what}: a {base} does not use it. Its whole body takes its paint from torso' + (f', with {" and ".join(SECOND[base])} as extra colour' if SECOND[base] else '') + '. Use shapes for the rest')
            continue
        part = table(part, what)
        if key in ('belly', 'trim'):
            known(part, ('color',), what)
        else:
            known(part, PAINT, what)
        paint(part, what)
        lost = [k for k in part if k in PAINT and k not in _seen(d, base, key, hide)]
        want(not lost, f'{what}: `hide` leaves out every plain part that shows {" and ".join(lost)}, so it would do nothing. Remove it and paint your shapes instead')

    hair = table(d.get('hair') or {}, 'hair')
    if person:
        known(hair, ('style', 'color'), 'hair')
        want(not hair or _one(hair.get('style'), sculpt.HAIR), f'hair.style: use {", ".join(sculpt.HAIR)}')
        if 'color' in hair:
            colour(hair['color'], 'hair.color')
            want(hair.get('style') != 'none', 'hair.color: style none has no hair to colour. Pick a style or remove the color')
    else:
        want(hair.get('style', 'none') == 'none' and 'color' not in hair, f'hair only fits a person. On a {base}, sculpt it on the head with tubes in the hair material')
    _check_face(d.get('face') or {}, base, hide, want, known, colour)

    shapes = d.get('shapes') or []
    if not want(isinstance(shapes, list), 'shapes is a list'):
        shapes = []
    limbs = (ARMS if 'arms' in PLAIN[base] else ()) + (LEGS if 'legs' in PLAIN[base] else ())
    for i, s in enumerate(shapes):
        at = f'shape {i}' + (f' ({s["name"]})' if isinstance(s, dict) and s.get('name') else '')
        if not isinstance(s, dict) or not _one(s.get('kind'), sculpt.SHAPES):
            bad.append(f'{at}: kind is {", ".join(sculpt.SHAPES)}')
            continue
        kind, on = s['kind'], s.get('on')
        known(s, (*PLACE, *FORM[kind], *(('material', 'glow', 'maps', 'relief') if kind == 'picture' else ('bevel', *PAINT))), f'{at}: a {kind}')
        if want(_one(on, sculpt.PARTS), f'{at}: on is {", ".join(sculpt.PARTS)}'):
            want(on not in sculpt.LIMBS or on in limbs, f'{at}: a {base} has no {on}, so this would not be drawn. Put it on {", ".join(("head", "torso", "hips", *limbs))}')
            want(s.get('side') is None or on in sculpt.LIMBS, f'{at}: side only works on arms and legs. On the {on}, move it with "at": +x is the right of the picture')
        want(s.get('side') is None or _one(s['side'], ('L', 'R')), f'{at}: side is L or R')
        paint(s, at)
        for key in NEED[kind]:
            want(s.get(key) not in (None, [], ''), f'{at}: a {kind} needs "{key}"')
        if kind == 'picture' and s.get('file'):
            try:
                art(s['file'])
            except ValueError as error:
                want(False, f'{at}: {error}')
        for key, n in (('at', 3), ('turn', 3), ('taper', 2), ('lean', 2), ('cut', 2), ('hinge', 3)):
            want(key not in s or _numbers(s[key], n), f'{at}: {key} is {n} numbers')
        if s.get('size') is not None and kind != 'letters':
            n = 2 if kind == 'picture' else 3
            want(_numbers(s['size'], n, .001), f'{at}: size is {n} numbers above 0')
        want(not _numbers(s.get('taper'), 2) or min(s['taper']) >= 0, f'{at}: taper is 0 or more')
        want(not _numbers(s.get('cut'), 2) or 0 <= s['cut'][0] < s['cut'][1] <= 1, f'{at}: cut is [low, high] from 0 to 1, such as [0.5, 1] for the upper half')
        for key, (low, high) in LIMITS.items():
            if key in s and key not in ('pattern_size', 'glow') and not (kind == 'tube' and key == 'r') and not (key in OPTIONAL and s[key] is None):
                want(_number(s[key], low, high), f'{at}: {key} is one number from {low} to {high}')
        want(kind != 'letters' or 'size' not in s or _number(s['size'], .01, 50), f'{at}: size is one number for letters')
        want(kind != 'letters' or str(s.get('text') or 'x').strip(), f'{at}: text has nothing to draw')
        want(kind != 'tube' or 'r' not in s or _number(s['r'], 0, 50) or s['r'] and _numbers(s['r'], None, 0, 50), f'{at}: r is one number, or a list of them from start to end')
        want(kind != 'ring' and kind != 'skirt' or s.get('r') != 0, f'{at}: r must be above 0')
        want('mirror' not in s or s['mirror'] in (True, False, None), f'{at}: mirror is true or false')
        if 'smooth' in s:
            want(isinstance(s['smooth'], bool) if kind == 'loft' else s['smooth'] in (0, 1, 2, 3), f'{at}: smooth is ' + ('true or false' if kind == 'loft' else '0, 1, 2 or 3'))
        want('sides' not in s or _number(s['sides'], 3, 64) and s['sides'] == int(s['sides']), f'{at}: sides is a whole number from 3 to 64')
        rows = lambda key, n, least: isinstance(s.get(key), list) and len(s[key]) >= least and all(_numbers(q, n) for q in s[key])
        want(kind != 'tube' or rows('path', 3, 2), f'{at}: path is two or more [x, y, z]')
        want(kind != 'plate' or rows('points', 2, 3), f'{at}: points is three or more [x, z]')
        if kind == 'loft':
            rings = s.get('sections') if isinstance(s.get('sections'), list) else []
            want(len(rings) >= 2 and all(isinstance(q, dict) and {'z', 'w', 'd'} <= set(q) and all(_number(v) for v in q.values()) for q in rings), f'{at}: sections is two or more, and each section needs z, w and d as numbers')
            for key in sorted({k for q in rings if isinstance(q, dict) for k in q} - {'z', 'w', 'd', 'x', 'y', 'round'}):
                want(False, f'{at}: a section does not use "{key}". It can have z, w, d, x, y and round')
        if 'jaw' in s:
            want(on == 'head', f'{at}: jaw only opens shapes on the head. Put it on the head, or use sway')
            want(s['jaw'] != 0, f'{at}: jaw 0 never opens. Use degrees, such as 30 for a lower jaw or -10 for an upper one')
            want(not s.get('sway'), f'{at}: a shape can have jaw or sway, not both. Remove one')
        want('hinge' not in s or 'jaw' in s, f'{at}: hinge is where a jaw turns. Add "jaw": 30 or remove it')
        _check_copies(s, at, want, known)
        # A wrapped shape already stands `wrap` studs out from the middle. Moving it out again leaves it floating.
        if base in ('person', 'brute') and on in ('head', 'torso', 'hips') and _number(s.get('wrap'), .5) and _numbers(s.get('at', (0, 0, 0)), 3) and _numbers(s.get('turn', (0, 0, 0)), 3):
            from math import cos, radians, sin
            (x, y, _), (tip, roll, yaw) = s.get('at', (0, 0, 0)), s.get('turn', (0, 0, 0))
            out = (x * sin(radians(yaw)) - y * cos(radians(yaw))) / s['wrap']
            want(abs(tip) > 45 or abs(roll) > 45 or not .7 <= out <= 1.3, f'{at}: wrap {s["wrap"]} already puts it {s["wrap"]} studs out from the middle, so "at" moves it out twice. Set x and y of "at" to 0')
    face = d.get('face') if isinstance(d.get('face'), dict) else {}
    real = not person or 'head' in hide or face.get('style') == 'sculpted'
    jaws = any(isinstance(s, dict) and 'jaw' in s for s in shapes)
    want(not (real and jaws) or 'mouth' in face, 'face: a shape has a jaw, and the face would add a plain mouth beside it. Set "mouth": "none", or name a mouth to keep both')
    return bad


def _seen(d, base, key, hide):
    """The paint options of one body part that still show somewhere after `hide`."""
    left = PLAIN[base] - set(hide)
    if base == 'floater' and 'head' in hide:      # its head and torso are one ball
        left -= {'torso'}
    table = lambda v: v if isinstance(v, dict) else {}
    face, body = table(d.get('face')), table(d.get('body'))
    real = base != 'person' or face.get('style', 'sculpted' if 'head' in hide else 'drawn') == 'sculpted'
    lid = table(face.get('eye')).get('lid')
    lids = real and (any(v is not None for v in lid) if isinstance(lid, (list, tuple)) else lid is not None)
    bs = face.get('brow_size')
    has_brow = face.get('eyes', 2) != 1 and (any(v is not None for v in bs) if isinstance(bs, (list, tuple)) else True)
    flesh = lids or real and has_brow and not face.get('brow')      # lids and plain brows take the colour of the skin
    bare = lambda part: part in left and not table(body.get(part)).get('color')      # a part without its own colour borrows one
    if base != 'person':
        if key != 'torso':
            tusks = key == 'trim' and face.get('mouth') == 'tusks' and not face.get('trim')
            return PAINT if SHOWS[base, key] & left or tusks else ()
        return PAINT if left else ('color',) if flesh else ()
    if key in left or key == 'head' and 'torso' in left:      # the neck comes with the torso and wears the head's paint
        return PAINT
    if key == 'head':
        return (*(('color',) if flesh or bare('hands') else ()), *(('material',) if lids else ()))
    return ('color',) if key == 'torso' and bare('arms') else ()


def _check_face(face, base, hide, want, known, colour):
    person = base == 'person'
    if not want(isinstance(face, dict), f'face is an object. Write "face": {{"style": {json.dumps(face if _one(face, ("drawn", "sculpted")) else "sculpted")}}}'):
        return
    painted = person and 'head' not in hide
    style = face.get('style', 'drawn' if painted else 'sculpted')
    if not want(_one(style, ('drawn', 'sculpted')), 'face.style is drawn or sculpted'):
        return
    if style == 'drawn' and not want(painted, 'face: the drawn face ' + ('is painted on the plain head, and `hide` removes that. Show the head or use "style": "sculpted"' if person else f'only fits a person. Use "style": "sculpted" on a {base}')):
        return
    want('glow' not in face or isinstance(face['glow'], bool) or _number(face['glow'], 0, 100), 'face.glow is true or a number from 0 to 100')
    drawn, real = ('style', 'ink', 'white', 'glow', 'note'), ('style', 'eyes', 'mouth', 'wide', 'tall', 'at', 'trim', 'eye', 'brow', 'brow_size', 'row', 'glow', 'note', 'round')
    if style == 'drawn':
        for key in face:
            want(key in drawn or key not in real, f'face.{key} only works on a sculpted face. Add "style": "sculpted" or remove it')
        known({k: 0 for k in face if k not in real}, drawn, 'a drawn face')
        for key in ('ink', 'white'):
            if key in face:
                colour(face[key], f'face.{key}')
        return
    for key in ('ink', 'white'):
        want(key not in face, f'face.{key} only recolours a drawn face. Use eye.white, eye.iris and brow on a sculpted one')
    known({k: 0 for k in face if k not in ('ink', 'white')}, real, 'a sculpted face')
    want(_one(face.get('mouth', 'plain'), ('plain', 'fangs', 'tusks', 'beak', 'none')), 'face.mouth is plain, fangs, tusks, beak or none')
    eyes = face.get('eyes', 2)
    want(isinstance(eyes, int) and _number(eyes, 1, 8), 'face.eyes is a whole number from 1 to 8')
    want('at' not in face or _numbers(face['at'], 3), 'face.at is 3 numbers')
    want('round' not in face or isinstance(face['round'], bool), 'face.round is true or false')
    for key in ('wide', 'tall'):
        want(key not in face or _number(face[key], .1, 20), f'face.{key} is a number from 0.1 to 20')
    bs = face.get('brow_size')
    bs_ok = bs is None or _number(bs, .1, 20) or (isinstance(eyes, int) and isinstance(bs, (list, tuple)) and len(bs) == eyes and all(v is None or _number(v, .1, 20) for v in bs))
    want(bs_ok, 'face.brow_size is a number from 0.1 to 20, or one per eye (null skips a brow)')
    for key in ('trim', 'brow'):
        if key in face:
            colour(face[key], f'face.{key}')
    want('trim' not in face or face.get('mouth') == 'tusks', 'face.trim is the colour of tusks. Add "mouth": "tusks" or remove it')
    want(eyes != 1 or not {'brow', 'brow_size'} & set(face), 'face.brow: one big eye has no brow. Use eye.lid, or sculpt a brow as a shape')
    want(not face.get('row') or eyes == 3, 'face.row lines up three eyes. Use "eyes": 3 or remove it')
    eye = face.get('eye') or {}
    if not want(isinstance(eye, dict), 'face.eye is an object, such as {"shape": "round"}'):
        return
    for key in ('brow', 'brow_size'):
        want(key not in eye, f'face.eye.{key}: move {key} out of eye, into face')
    known({k: 0 for k in eye if k not in ('brow', 'brow_size')}, ('shape', 'size', 'white', 'iris', 'pupil', 'lid'), 'face.eye')
    want(_one(eye.get('shape', 'round'), ('round', 'almond', 'tall', 'narrow')) and _one(eye.get('pupil', 'round'), ('round', 'slit', 'big', 'none')), 'face.eye: shape is round, almond, tall or narrow, pupil is round, slit, big or none')
    size_ok = _number(eye.get('size', 1), .1, 10) or (isinstance(eyes, int) and _numbers(eye.get('size'), eyes, .1, 10))
    want(size_ok, 'face.eye.size is a number from 0.1 to 10, or one per eye')
    lid = eye.get('lid')
    lid_ok = lid is None or _number(lid, 0, .9) or (isinstance(eyes, int) and isinstance(lid, (list, tuple)) and len(lid) == eyes and all(v is None or _number(v, 0, .9) for v in lid))
    want(lid_ok, 'face.eye.lid is 0 to 0.9, or one per eye (null skips a lid)')
    for key in ('white', 'iris'):
        if key in eye:
            colour(eye[key], f'face.eye.{key}')
    want('iris' not in eye or eye.get('pupil') != 'none', 'face.eye.iris is not drawn when pupil is none. Remove one of them')


def _check_copies(s, at, want, known):
    whole = lambda v: _number(v, 1) and v == int(v)
    around, copies, many = s.get('around'), s.get('copies'), 1
    if around is not None and want(whole(around), f'{at}: around is how many to place in the ring, a whole number from 1'):
        many *= int(around)
    for key in ('arc', 'from'):
        want(key not in s or around is not None, f'{at}: {key} only works with around. Add "around": 8 or remove it')
    if copies is not None and want(isinstance(copies, dict), f'{at}: copies is an object, such as {{"n": 4, "step": [0, 0, 0.2]}}'):
        known(copies, ('n', 'step', 'turn', 'scale'), f'{at}: copies')
        if want(whole(copies.get('n')), f'{at}: copies needs "n", how many to make, a whole number from 1'):
            many *= int(copies['n'])
        for key in ('step', 'turn'):
            want(key not in copies or _numbers(copies[key], 3), f'{at}: copies.{key} is 3 numbers')
        want('scale' not in copies or _number(copies['scale'], .01, 10), f'{at}: copies.scale is one number above 0, such as 0.9 to shrink each copy')
    want(many <= 80, f'{at}: at most 80 copies')


def _form(s):
    """The outline of a shape, without its place, angle, scale or paint. Sizes closer than about 0.05 studs are the same."""
    def plain(v):
        if isinstance(v, dict):
            return tuple(sorted((k, plain(q)) for k, q in v.items()))
        if isinstance(v, (list, tuple)):
            return tuple(plain(q) for q in v)
        return round(v * 20) if isinstance(v, (int, float)) else str(v)
    got = {k: s.get(k, was) for k, was in FORM[s['kind']].items()}
    if s['kind'] in ('tube', 'plate'):       # measured from its first point, so moving every point is not a new shape
        key = 'path' if s['kind'] == 'tube' else 'points'
        got[key] = [[q - o for q, o in zip(p, got[key][0])] for p in got[key]]
    if s['kind'] == 'loft':
        first = got['sections'][0]
        got['sections'] = [{'w': q['w'], 'd': q['d'], 'round': q.get('round', .5), **{k: q.get(k, 0) - first.get(k, 0) for k in 'xyz'}} for q in got['sections']]
    return s['kind'], plain(got), plain(s.get('wrap') or 0)


def drawn(d):
    """(different shapes, materials) that end up on the model. Give it a design that passed `check`."""
    base, hide = d.get('base', 'person'), set(d.get('hide') or [])
    body = {key: p.get('material') for key, p in (d.get('body') or {}).items() if isinstance(p, dict)}
    left = PLAIN[base] - hide
    shapes = [s for s in d.get('shapes') or [] if not (s['on'] in ARMS and 'arms' not in PLAIN[base] or s['on'] in LEGS and 'legs' not in PLAIN[base])]
    grain = {s.get('material', 'cloth' if s['kind'] == 'picture' else 'plastic') for s in shapes}
    if base == 'person':
        grain |= {m for key, m in body.items() if key in left}
    else:       # one material covers the whole body, and the head's wins
        if base == 'floater' and 'head' in hide:
            left = left - {'torso'}
        grain |= {body.get('head') or body.get('torso')} if left else set()
    return {_form(s) for s in shapes}, grain - {None}


def size_up(d):
    """Why a design that builds is still too plain to film."""
    (forms, grain), out = drawn(d), []
    if len(forms) < LEAST:
        out.append(f'{len(forms)} different shape(s) will be drawn. It needs at least {LEAST}: one big silhouette shape, then clothes or armour, then small details. Copies and recoloured ones count once.')
    if len(grain) < KINDS:
        out.append(f'{len(grain)} material(s) will be drawn. Use at least {KINDS}, so cloth, metal and skin look different.')
    return out


def record(name):
    from review_store import read_json
    return read_json(OUT / name / 'looks.json', {}) or {}


def state(name):
    """What still stands between a design and the film, as (problems, waiting). Waiting means the work is not done yet."""
    d = load(name)
    bad = [f'{name}: {p}' for p in check(d) or size_up(d)]
    if bad:
        return bad, []
    print_, seen = version(name), record(name)
    if seen.get('sheet') != print_:
        return [], [f'{name} has no sheet for this version. Run: studio.cmd src/designs.py sheet {name}']
    looks = [v for v in seen.get('looks') or [] if v['of'] == print_]
    if not looks:
        return [], [f'{name}: give work/designs/{name}/sheet.jpg to a fresh pair of eyes, then record it with designs.py look']
    worst = min(looks, key=lambda v: v['score'])      # a kinder reader later does not erase a low vote
    return ([] if worst['score'] >= PASS else [f'{name} scored {worst["score"]} of 5. They saw "{worst["sees"]}". Fix: {worst["fix"]}']), []


def needed(data):
    """(who, design or None) for everyone outside the cast, then the crowd."""
    who = [(n, c.get('design') if isinstance(c, dict) else None) for n, c in (data.get('creatures') or {}).items()]
    return who + [(f'crowd {i + 1}', n) for i, n in enumerate(crowd(data)['designs'])]


def crowd(data):
    c = (data.get('place') or {}).get('crowd') or {}
    c = c if isinstance(c, dict) else {'designs': c}
    return {'designs': c['designs'] if isinstance(c.get('designs'), list) else [], 'at': c.get('at')}      # crowd_flaws names anything else


def crowd_flaws(data):
    c = (data.get('place') or {}).get('crowd')
    names = c.get('designs', []) if isinstance(c, dict) else c
    if c is None or isinstance(names, list) and all(isinstance(n, str) for n in names):
        return []
    return ['place.crowd is a list of design names, such as ["design-name"], or an empty list if nobody is there.']


def look(name, reader, sees, score, fix=''):
    from review_store import write_json
    seen, who = record(name), lambda text: re.sub(r'[\W_]+', '', str(text)).casefold()
    if seen.get('sheet') != version(name):
        raise ValueError(f'The design, its drawing or its references changed after the sheet was made. Run: studio.cmd src/designs.py sheet {name}')
    if not who(reader):
        raise ValueError('--reader needs a name, such as D1')
    if any(v['of'] == seen['sheet'] and who(v['reader']) == who(reader) for v in seen.get('looks') or []):
        raise ValueError(f'{reader} already judged this version. Improve the model and film a new sheet. The lowest score counts.')
    if len(sees.split()) < 4:
        raise ValueError('--sees describes who or what it is, in four or more words, from the picture alone')
    if score < PASS and len(fix.split()) < 4:
        raise ValueError('A score under 4 needs --fix, naming what to change')
    seen.setdefault('looks', []).append({'reader': reader, 'sees': ' '.join(sees.split())[:300], 'score': score, 'fix': ' '.join(fix.split())[:600], 'of': seen['sheet']})
    write_json(OUT / name / 'looks.json', seen)
    return seen['looks'][-1]


def _pictures(d):
    return [Path(p) for p in d.get('references') or [] if Path(p).is_file()]


def sheet(names, width=420):
    """Film the designs and lay each one out beside its references."""
    from PIL import Image, ImageDraw
    from review_store import write_json
    import stage
    import story
    jobs = []
    for name in names:
        d = load(name)
        bad = check(d)
        if bad:
            raise ValueError(f'{name}:\n- ' + '\n- '.join(bad))
        home = OUT / name
        home.mkdir(parents=True, exist_ok=True)
        lead = story.series()['lead'] or 'Nora'
        size, base = float(d.get('size', 1.8)), d.get('base', 'person')
        gap = .75 + .5 * size * (.45 if base == 'person' else .8)
        line = lambda **k: {'who': 'It', 'say': '', 'see': 'design sheet', 'shot': 'two', 'hold': 2., **k}
        film = {'id': 'design-sheet', 'title': 'Design sheet', 'place': {'kind': 'open'}, 'mood': 'sitcom', 'cast': {lead: [-gap, 0, 12]},
                'creatures': {'It': {'design': name, 'at': [gap * .6, 0, -8]}}, 'lines': [line(), line(do='power', face='angry'), line(do='explain', face='happy')]}
        (home / 'sheet.json').write_text(json.dumps(film), encoding='utf-8')
        jobs.append([name, home, version(name)])      # taken before filming, so an edit made meanwhile needs a new sheet
    stage.blender([width, *(str(h) for _, h, _ in jobs)], __file__)
    made = []
    for name, home, judged in jobs:
        d, tiles = load(name), ['front', 'side', 'back', 'face', 'power', 'shape']
        high, refs, drawn, tall = round(width * 4 / 3), _pictures(d), None, 0
        if concept(name):
            drawn = Image.open(concept(name)).convert('RGB')
            drawn = drawn.resize((width * 3, round(drawn.height * width * 3 / drawn.width)), Image.Resampling.LANCZOS)
            tall = drawn.height + 30
        out = Image.new('RGB', (width * 3, high * 2 + tall + (460 if refs else 0) + 4), '#10141a')
        pen = ImageDraw.Draw(out)
        if drawn:
            pen.text((8, high * 2 + 10), 'THE DRAWING IT WAS BUILT FROM', fill='#ffd46b')
            out.paste(drawn, (0, high * 2 + 30))
        for i, key in enumerate(tiles):
            with Image.open(home / f'{key}.png') as im:
                if key == 'shape':
                    flat = Image.new('RGB', im.size, '#e9edf2')
                    flat.paste('#10141a', mask=im.convert('RGBA').getchannel('A'))
                    im = flat
                out.paste(im.convert('RGB'), (i % 3 * width, i // 3 * high))
        x = 8
        for p in refs[:6]:
            try:
                with Image.open(p) as im:
                    im = im.convert('RGB')
                    im.thumbnail((400, 420))
                    out.paste(im, (x, high * 2 + tall + 30))
                    x += im.width + 12
            except OSError:
                print(f'Cannot open the reference {p}')
        if refs:
            pen.text((8, high * 2 + tall + 10), 'PICTURES FROM THE CREATOR', fill='#ffd46b')
        out.save(home / 'sheet.jpg', quality=92)
        write_json(home / 'looks.json', {**record(name), 'sheet': judged})
        made.append(home / 'sheet.jpg')
    return made


def _face_frame(body, base_scale):
    """Height in metres for the sheet's face close-up so wide heads (floater, blob, beast) stay in frame."""
    return max(.5, base_scale * max(.95, min(3.2, BUILT.get(body, {}).get('head', 1.4) * .68)))


def _inside(width, *homes):
    """Blender side of `sheet`."""
    from math import cos, radians, sin
    import bpy
    from mathutils import Vector
    from stage import LENS, SENSOR, Film
    for home in map(Path, homes):
        bpy.ops.wm.read_factory_settings(use_empty=True)
        scene = bpy.context.scene
        scene.render.engine = 'BLENDER_EEVEE'
        scene.render.resolution_x, scene.render.resolution_y = int(width), round(int(width) * 4 / 3)
        scene.eevee.taa_render_samples = 24
        film = Film(scene, home / 'sheet.json')
        p, lead = film.players['It'], next(n for n in film.players if n != 'It')
        x, y = p.place(1.)[:2]
        tall, wide = p.tall(1.), max(p.wide * p.size(1.), .5)
        boxes = [ob.matrix_world @ Vector(c) for ob in film.bodies['It'] if ob.type == 'MESH' for c in ob.bound_box]
        top, span = max(q.z for q in boxes), max(abs(q.x - x) for q in boxes) * 2
        whole = max(top * 1.16, span * 4 / 3 * 1.06, 1.)
        left, right = film.players[lead].place(1.)[0] - .75, x + span / 2 + .1
        mates = max(whole, 2.2, (right - left) * 4 / 3)
        head = Vector(p.head(1.))
        views = {'front': (.9, ((left + right) / 2, y, mates * .46), mates, 0, 3), 'side': (1., (x, y, whole * .45), whole, 42, 6), 'back': (1.1, (x, y, whole * .45), whole, 200, 10),
                 'face': (4.9, (head.x, head.y, head.z), _face_frame(p.spec['body'], p.base), -14, 2), 'power': (3., (x, y, whole * .45), whole * 1.05, -24, -4), 'shape': (.9, (x, y, whole * .47), whole, 0, 2)}
        for key, (t, focus, high, turn, rise) in views.items():
            film.frame(t)
            cam, far = scene.camera, high * LENS / SENSOR
            a, e = radians(turn), radians(rise)
            at = Vector(focus) + Vector((far * sin(a) * cos(e), -far * cos(a) * cos(e), far * sin(e)))
            at.z = max(.15, at.z)
            cam.location, cam.rotation_euler = at, (Vector(focus) - at).to_track_quat('-Z', 'Y').to_euler()
            film.rig.aim(focus, at, min(high, 3.2), 1)
            for ob in film.bodies[lead]:
                ob.hide_render = key != 'front'
            for ob in film.bodies['It']:
                ob.hide_render = False
            if key == 'shape':
                scene.render.film_transparent = True
                for ob in film.world.coll.objects:
                    ob.hide_render = True
            scene.render.filepath = str(home / f'{key}.png')
            bpy.ops.render.render(write_still=True)


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest='cmd', required=True)
    sub.add_parser('cast').add_argument('slug')
    q = sub.add_parser('new')
    q.add_argument('name'), q.add_argument('--who', required=True), q.add_argument('--base', default='person', choices=BASES), q.add_argument('--based-on', default='')
    q.add_argument('--size', type=float, required=True, help='height in metres, 0.5 to 6. The lead is 1.8')
    q.add_argument('--voice', required=True, help='NPC_Male, NPC_Female or a cast name'), q.add_argument('--pitch', type=float, required=True, help='semitones, -8 (huge) to 8 (tiny)')
    q = sub.add_parser('concept')
    q.add_argument('name'), q.add_argument('--run', action='store_true', help='Draw it now with Astra through Codex')
    sub.add_parser('sheet').add_argument('names', nargs='+')
    q = sub.add_parser('look')
    q.add_argument('name'), q.add_argument('--reader', required=True), q.add_argument('--sees', required=True)
    q.add_argument('--score', type=int, required=True, choices=range(1, 6)), q.add_argument('--fix', default='')
    sub.add_parser('list', help='finished characters a story may reuse. Names starting with sample- are tests and stay out'), sub.add_parser('help')
    a = p.parse_args(argv)
    try:
        if a.cmd == 'help':
            import sculpt
            print(GUIDE.replace('LEAST', str(LEAST)).replace('KINDS', str(KINDS)).replace('       HAIR', '       ' + ', '.join(sculpt.HAIR)).replace('MATERIALS', ', '.join(sculpt.SURFACES)).replace('PATTERNS', ', '.join(sculpt.PATTERNS)))
        elif a.cmd == 'list':
            for f in sorted(folder().glob('*.json')) if folder().is_dir() else []:
                if f.stem.startswith('sample-'):
                    continue
                d = load(f.stem)
                bad, waiting = state(f.stem)
                print(f"{f.stem}  {'ready' if not bad and not waiting else 'unfinished'}  {d.get('base', 'person')}, {d.get('size', 1.8)} m: {d.get('who', '')}")
        elif a.cmd == 'new':
            target = path(a.name)
            if target.exists():
                raise ValueError(f'{a.name} already exists')
            d = {'who': a.who, 'based_on': a.based_on, 'references': [], 'base': a.base, 'size': a.size, 'voice': a.voice, 'pitch': a.pitch,
                 'body': {}, 'hair': {'style': 'none'}, 'face': {'style': 'sculpted'}, 'shapes': []}
            if check(d):
                raise ValueError(' '.join(check(d)))
            target.parent.mkdir(parents=True, exist_ok=True)
            (folder() / a.name).mkdir(exist_ok=True)
            target.write_text(json.dumps(d, indent=1), encoding='utf-8')
            print(f'{target.relative_to(ROOT).as_posix()}\nRead `studio.cmd src/designs.py help` before you fill it in.')
        elif a.cmd == 'concept':
            print(draw(a.name) if a.run else artist_brief(a.name))
        elif a.cmd == 'sheet':
            for name in a.names:
                for p in load(name).get('references') or []:
                    if not Path(str(p)).is_file():
                        print(f'NOTE  {name}: no reference picture at {p}')
            for made in sheet(a.names):
                print(made.relative_to(ROOT).as_posix())
            for name in a.names:
                for line in size_up(load(name)):
                    print(f'FIX  {name}: {line}')
        elif a.cmd == 'look':
            look(a.name, a.reader, a.sees, a.score, a.fix)
            print('PASS' if state(a.name) == ([], []) else 'NOT YET')
        else:
            import story
            for who, name in needed(story.load(a.slug)):
                bad, waiting = state(name) if name else ([f'{who} has no design'], [])
                print(f"{who}: {name or '-'}  " + ('ready' if not bad + waiting else (bad + waiting)[0]))
    except (ValueError, RuntimeError, OSError) as error:
        print(error)
        return 1
    return 0


if __name__ == '__main__':
    if '--' in sys.argv and sys.argv[0].lower().endswith(('blender.exe', 'blender')):
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        _inside(*sys.argv[sys.argv.index('--') + 1:])
    else:
        raise SystemExit(main())

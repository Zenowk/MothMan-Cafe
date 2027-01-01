"""Character designs: everyone outside the cast is modelled for its own story, then kept for reuse.

    studio.cmd src/designs.py cast SLUG          who this story needs, and what is still missing
    studio.cmd src/designs.py new NAME --who "one sentence" [--base person]      an empty design file to fill in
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

GUIDE = '''A design is one JSON file. Make the thing in the story, not a recoloured toy. Aim for the best models in a big Roblox game:
still blocky, and covered in sculpted hair, clothes, armour, straps, buttons, trims and gear.

{
 "who": "ticket inspector from a moon that has no buses", "based_on": "", "references": ["C:/.../picture.png"],
 "base": "person",                      person, brute, beast, serpent, floater, crawler or blob. Use person for anything with two arms and two legs
 "size": 1.9,                           metres. The lead is 1.8
 "body": {"head": {"color": [.3,.8,.5], "material": "skin"}, "torso": {...}, "arms": {...}, "hands": {...}, "legs": {...}, "feet": {...}},
                                        on the other bases only torso counts, with "belly" and "trim" as its second and third colours
 "hide": ["torso"],                     leave out a plain part (head, torso, arms, hands, legs or tail) and sculpt your own. Do this on every base but person
 "hair": {"style": "spiky", "color": [.9,.7,.1]},       HAIR
 "face": {"style": "drawn"}             the cast's drawn face. "ink", "white" and "glow" recolour it: glowing ink on a dark head is a robot screen
      or {"style": "sculpted", "eyes": 2, "mouth": "plain", "wide": 1.25, "at": [0,0,0], "trim": tusks colour,
          "eye": {"shape": "round", "size": 1.2, "white": [..], "iris": [..], "pupil": "round"}}
                                        real eyes for aliens, monsters and cartoons. eyes 1-8, mouth plain, fangs, tusks or beak,
                                        "row": true lines three eyes up. eye "lid" 0 to 0.9 is a heavy upper lid, "brow" a colour, "brow_size" 1.3 thicker
                                        shape round, almond, tall or narrow, pupil round, slit, big or none, "glow": true for shining eyes
 "voice": "NPC_Male", "pitch": 2,
 "shapes": [ ... ]                      at least LEAST different ones, in at least KINDS materials. Good ones use 30 to 80.
                                        Copies of one shape count once, also when moved, turned or recoloured. Hidden parts count for nothing
}

SHAPES. Every shape has "on" (head, torso, hips, arm, forearm, hand, leg, shin, foot), "kind", "color" and "material".
Sizes are in studs: head 1.4 wide and 1.2 high, torso 2 x 1 x 2, each arm and leg 1 x 1 x 2. Each part's origin is its middle, +x right of picture,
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
                                                                      torso with size [1.98,1.98]. Turn it 180 around z for the back. wrap bends it round a head

    at [x,y,z]   turn [x,y,z] degrees   bevel   scale                  wrap 0.74 bends a box or plate around a head, 1.3 around a chest
    mirror true  adds the other side    around 8 (with arc, from) repeats in a ring around the part    copies {"n":4,"step":[0,0,.2],"turn":[..],"scale":.9}
    sway 20      hangs and swings by that many degrees: capes, tails, antennae, ponytails, lanterns
    material     MATERIALS
    pattern      PATTERNS, with color2 and pattern_size (studs). "fade" runs to color2 at the bottom
    glow 2       shines. Use it on one or two things only

THE OTHER BASES give you joints that walk, look and talk. Their plain parts are only a guide, so hide them and loft your own over the same space.
Studs from each part's origin. The eyes and mouth stay where they are unless "face" has "at" [x,y,z] to move them.
    beast    torso x +-1.15, y -2.1 to 2.4, z -1 to 0.9. Head x +-0.9, y -1 to 0.7, z -0.8 to 0.8, eyes y -1.05 z 0.2, mouth y -2 z -0.55. The neck joins torso
             y -2 z 0.5 to head y 0.3 z -0.6 and belongs on the torso. Four legs 2.1 long and 0.7 thick, foot origin 0.2 above the floor
    brute    torso x +-2, y -1 to 1.1, z -2.1 to 1. Head x +-1, y -0.9 to 0.8, z -0.9 to 0.9, eyes y -1. Arms 1.05 thick, forearm and hand on the elbow
    serpent  torso is the neck's third ring, radius 0.65. Head x +-0.85, y -1.7 to 0.45, z -0.6 to 0.5, eyes y -1.7
    floater  head and torso are one ball of radius 1.85, eyes y -1.8. Tendrils count as tail
    crawler  torso is the belly ball, radius 1.8 at y 0.5. Head ball radius 1.1, eyes y -1. Eight legs
    blob     torso x +-2.75, y +-2.5, z -1.6 to 3.1. Eyes y -2.3, 1.35 above the torso's origin

BUILD FROM THE REFERENCE SHEET. Every design has a folder beside its file with sheet.png, drawn by an artist. Open it first and keep it open.
- Write down every separate piece you see, from head to foot. Each becomes one or more shapes. Miss none.
- Measure. The head in the sheet is 1.4 studs wide, so everything else can be measured against it.
- Put the painted torso art on the torso, then sculpt the pieces that stick out over it: lapels, belts, pouches, armour, collars.
- After each `designs.py sheet`, put the model next to the drawing and list the five biggest differences. Fix those. Do this at least three times.

WHAT MAKES IT GOOD
- Silhouette first: one big shape nobody else has. Then middle shapes: clothing, armour, hair. Then small ones: buttons, rivets, stitches, straps.
- Layer things. A chest is a shirt, then a vest, then a collar, a belt, a buckle and a badge, each standing out a little from the one below.
- Three colours and one accent. Match materials to things: cloth is not plastic, and metal is not grey paint.
- One thing about them that tells the joke before they speak.
- Copy what makes a reference recognisable: its outline, hair, colours, emblem placement and gear. Put the picture beside the sheet and compare.
'''

NEED = {'box': ('size',), 'ball': ('size',), 'cone': ('r', 'high'), 'tube': ('path',), 'plate': ('points',), 'loft': ('sections',), 'ring': ('r',),
        'cloth': ('wide', 'high'), 'skirt': ('r', 'high'), 'letters': ('text',), 'picture': ('file', 'size')}
VIEWS = ('sheet.png',)      # what the artist must deliver. face.png, torso-front.png, torso-back.png and notes.md help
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
         'serpent': {'head', 'torso', 'coils'}, 'floater': {'torso', 'tail'}, 'crawler': {'head', 'torso', 'legs'}, 'blob': {'torso'}}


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
        raise ValueError(f'no design called {name}. Make it with: studio.cmd src/designs.py new {name} --who "..."')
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


def artist_brief(name):
    """Everything an image model needs to draw the blueprint the modeller builds from."""
    d = load(name)
    refs = ''.join(f'\n- {p}' for p in _pictures(d))
    home = folder() / name
    return f"""You are the character designer for a comedy action animation made with blocky Roblox R6 style 3D characters. Another agent builds your design in Blender, so your pictures are the blueprint. Use your image generation tool. Do not write 3D code, edit source files or run git.

CHARACTER: {d.get('who', '')}. Height {d.get('size', 1.8)} m. The hero is 1.8 m.{' Based on: ' + d['based_on'] + '. The creator has the rights. A fan must recognise it at once, so match its outline, hair, colours, emblem and gear.' if d.get('based_on') else ''}
BODY: {'R6: cylindrical head, block torso 2 wide x 1 deep x 2 high, block arms and legs 1 x 1 x 2, no fingers' if d.get('base', 'person') == 'person' else d['base'] + ', built from the same kind of chunky rounded blocks'}.
LOOK AT FIRST: {ROOT / 'work' / 'cast' / 'cast-lineup.png'} shows the main cast it stands beside.{chr(10) + 'THE CREATOR SENT THESE. Open every one and follow them:' + refs if refs else ''}

Make it look like a premium character from a top Roblox game: one big silhouette idea nobody else has, layered sculpted clothes and gear, rich materials, three colours and an accent, an appealing face that reads on a phone. Comic, never grim. One detail tells the joke before it speaks.

MAKE THESE in {home}:
1. sheet.png: one wide landscape reference sheet. The same character four times at the same scale, arms at the sides: front, three-quarter, side, back. Even light, plain light grey background, whole body in frame, feet on one line, no text.
2. face.png: square close-up of the head from the front.
3. torso-front.png and torso-back.png (two arms and two legs only): flat painted clothing art that fills the whole square, straight on, no background, perspective or cast shadow, as if painted on the front and back of the torso block. Seams, lapels, folds and trim, in the colours of the sheet.
4. notes.md, under 250 words: palette as RGB 0 to 1 for each material, the three things that make the silhouette, every separate piece from head to foot with its size in studs (the head is 1.4 wide) and material, and the detail that carries the joke.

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
    if not concept(name):
        raise ValueError('Astra finished without a sheet.png. Read its reply above.')
    return concept(name)


def fingerprint(d):
    """What the model looks like. Notes, references and the voice do not change the picture."""
    import hashlib
    from review_store import digest
    painted = [hashlib.sha1(p.read_bytes()).hexdigest() for s in d.get('shapes') or [] if isinstance(s, dict) and s.get('kind') == 'picture'
               for p in [folder() / str(s.get('file'))] if p.is_file()]
    return digest({'painted': painted, **{k: v for k, v in d.items() if k not in ('who', 'based_on', 'references', 'voice', 'pitch')}})


def version(name):
    """What a reader judged: the model, the drawing it was built from and the creator's pictures. A change to any of them needs a new look."""
    import hashlib
    from review_store import digest
    d = load(name)
    files = [concept(name), *(Path(p) for p in d.get('references') or [])]
    return digest([fingerprint(d), *(hashlib.sha1(p.read_bytes()).hexdigest() if p and p.is_file() else None for p in files)])


def _numbers(v, n=None):
    return isinstance(v, (list, tuple)) and (n is None or len(v) in (n if isinstance(n, tuple) else (n,))) and all(isinstance(q, (int, float)) and not isinstance(q, bool) for q in v)


def check(d):
    """Everything wrong with a design, before Blender starts."""
    import sculpt
    bad = []

    def want(ok, text):
        if not ok:
            bad.append(text)

    def colour(v, what):
        want(_numbers(v, 3) and all(0 <= q <= 1 for q in v), f'{what} is [r, g, b] from 0 to 1')
    want(d.get('base', 'person') in BASES, f'base is {", ".join(BASES)}')
    want(str(d.get('who') or '').strip(), 'say who it is in `who`')
    want(isinstance(d.get('size', 1.8), (int, float)) and .5 <= d.get('size', 1.8) <= 6, 'size is 0.5 to 6 metres')
    for key, part in (d.get('body') or {}).items():
        want(key in REGIONS, f'body.{key}: use {", ".join(REGIONS)}')
        if isinstance(part, dict):
            colour(part.get('color', [0, 0, 0]), f'body.{key}.color')
            want(part.get('material', 'skin') in sculpt.SURFACES, f'body.{key}.material: use {", ".join(sculpt.SURFACES)}')
            want(part.get('pattern') in (None, *sculpt.PATTERNS), f'body.{key}.pattern: use {", ".join(sculpt.PATTERNS)}')
    want(set(d.get('hide') or []) <= {'head', 'torso', 'arms', 'hands', 'legs', 'tail'}, 'hide can hold head, torso, arms, hands, legs and tail')
    want((d.get('hair') or {}).get('style', 'none') in sculpt.HAIR, f'hair.style: use {", ".join(sculpt.HAIR)}')
    face = d.get('face') or {}
    want(face.get('style', 'drawn') in ('drawn', 'sculpted'), 'face.style is drawn or sculpted')
    want(face.get('mouth', 'plain') in ('plain', 'fangs', 'tusks', 'beak'), 'face.mouth is plain, fangs, tusks or beak')
    want(isinstance(face.get('eyes', 2), int) and 1 <= face.get('eyes', 2) <= 8, 'face.eyes is 1 to 8')
    eye = face.get('eye') or {}
    want(eye.get('shape', 'round') in ('round', 'almond', 'tall', 'narrow') and eye.get('pupil', 'round') in ('round', 'slit', 'big', 'none'), 'face.eye: shape is round, almond, tall or narrow, pupil is round, slit, big or none')
    for i, s in enumerate(d.get('shapes') or []):
        at = f'shape {i}' + (f' ({s["name"]})' if isinstance(s, dict) and s.get('name') else '')
        if not isinstance(s, dict) or s.get('kind') not in sculpt.SHAPES:
            bad.append(f'{at}: kind is {", ".join(sculpt.SHAPES)}')
            continue
        want(s.get('on') in sculpt.PARTS, f'{at}: on is {", ".join(sculpt.PARTS)}')
        for key in NEED[s['kind']]:
            want(s.get(key) not in (None, [], ''), f'{at}: a {s["kind"]} needs "{key}"')
        want(s.get('material', 'plastic') in sculpt.SURFACES, f'{at}: material is {", ".join(sculpt.SURFACES)}')
        want(s.get('pattern') in (None, *sculpt.PATTERNS), f'{at}: pattern is {", ".join(sculpt.PATTERNS)}')
        colour(s.get('color', [0, 0, 0]), f'{at}: color')
        want(s.get('side') in (None, 'L', 'R'), f'{at}: side is L or R')
        if s['kind'] == 'picture' and s.get('file'):
            try:
                art(s['file'])
            except ValueError as error:
                want(False, f'{at}: {error}')
        for key, n in (('at', 3), ('turn', 3), ('size', 2 if s['kind'] == 'picture' else 3), ('taper', 2), ('lean', 2), ('cut', 2)):
            want(key not in s or s['kind'] == 'letters' and key == 'size' or _numbers(s[key], n), f'{at}: {key} is {n} numbers')
        want(s['kind'] != 'tube' or len(s.get('path') or []) >= 2 and all(_numbers(q, 3) for q in s['path']), f'{at}: path is two or more [x, y, z]')
        want(s['kind'] != 'plate' or len(s.get('points') or []) >= 3 and all(_numbers(q, 2) for q in s['points']), f'{at}: points is three or more [x, z]')
        want(s['kind'] != 'loft' or len(s.get('sections') or []) >= 2 and all(isinstance(q, dict) and {'z', 'w', 'd'} <= set(q) for q in s['sections']), f'{at}: each section needs z, w and d')
        many = int(s.get('around') or 1) * int((s.get('copies') or {}).get('n') or 1)
        want(1 <= many <= 80, f'{at}: at most 80 copies')
    return bad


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
    return {'designs': c, 'at': None} if isinstance(c, list) else {'designs': c.get('designs') or [], 'at': c.get('at')}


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
                 'face': (4.9, (head.x, head.y, head.z), max(.5, p.base * (1.15 if p.spec['body'] != 'person' else .95)), -14, 2), 'power': (3., (x, y, whole * .45), whole * 1.05, -24, -4), 'shape': (.9, (x, y, whole * .47), whole, 0, 2)}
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
            target.parent.mkdir(parents=True, exist_ok=True)
            (folder() / a.name).mkdir(exist_ok=True)
            target.write_text(json.dumps({'who': a.who, 'based_on': a.based_on, 'references': [], 'base': a.base, 'size': 1.8, 'body': {}, 'hair': {'style': 'none'}, 'face': {'style': 'sculpted'}, 'shapes': []}, indent=1), encoding='utf-8')
            print(f'{target.relative_to(ROOT).as_posix()}\nRead `studio.cmd src/designs.py help` before you fill it in.')
        elif a.cmd == 'concept':
            print(draw(a.name) if a.run else artist_brief(a.name))
        elif a.cmd == 'sheet':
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

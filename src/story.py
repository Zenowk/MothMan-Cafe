"""One story file per video, and a check that the second half earns its time.

    studio.cmd src/story.py new SLUG --lane brawl --title "Title"
    studio.cmd src/story.py check SLUG            timing, new turns per ten seconds, back half against front half
    studio.cmd src/story.py read SLUG             a cold reader gets the next ten seconds, never the ending
    studio.cmd src/story.py read SLUG --reader R1 --stay 4 --learned "..." --expect "..."
    after the ending, add --clear 1 to 5 and --retell "what happened, in one or two sentences"
    then record the closing check: --rule early|late|no --plant yes|no --callback yes|no --broke "none"
    studio.cmd src/story.py verdict SLUG          names the weakest ten seconds and missed story rules, or passes
    studio.cmd src/story.py compare               the same numbers for every registered episode

The file is src/productions/kit/SLUG.json. Each line holds the words, what the viewer sees and what is NEW.
Optional line camera moves: push, pull, hold, shake, snap, rise (slow vertical reveal), whip (fast horizontal pan).
src/stage.py films the same file, so the script and the shot list never drift apart.
"""
import argparse
from difflib import SequenceMatcher
import json
import os
from pathlib import Path
import re
from statistics import mean

from review_store import digest, read_json, write_json

ROOT = Path(__file__).resolve().parents[1]
# cmd.exe drops quoted arguments when it is called from Git Bash in a folder with a space in its name.
RUN = './studio.sh' if os.environ.get('MSYSTEM') else 'studio.cmd'
KIT = ROOT / 'src' / 'productions' / 'kit'
READS = ROOT / 'work' / 'story-reads'
SHORTEST, LONGEST = 61, 80
PACE = 3.0          # spoken words per second, used only until the voices are recorded
SLICE = 10.         # seconds a cold reader gets at a time
MAX_QUIET = 9.      # longest stretch with nothing new
MIN_NEW, MIN_TURNS = 7, 3
WORDLESS = 4.       # shortest stretch without words that counts. The brief asks for about six
PLANTED = 25.       # the small thing that decides the end is on screen by now
LATE_RATIO = .45    # new words per second in the last 20 s, against the first 20 s
READERS, STAY, REPAIRS = 2, 3., 2
CLEAR_ENOUGH = 4.   # how easy it was to follow, from 1 to 5
SAME = .8           # a script this close to the one the readers passed keeps its pass
CAMERAS = ('push', 'pull', 'hold', 'shake', 'snap', 'rise', 'whip')
RULE_ANSWERS = ('early', 'late', 'no')
YES_NO = ('yes', 'no')
NO_BREAK = {'', 'no', 'none', 'nothing', 'n/a', 'na'}
CRAFT_FIXES = {
    'rule': 'establish the world rule in the opening (0 to 9 s)',
    'plant': 'plant the small thing clearly before 20 s and pay it off at the end',
    'callback': 'bring back the opening rule or picture on the last line',
    'broke': 'fix the broken rule so the story obeys its own rule throughout',
}

GRANTED = ('The creator has the rights to everything named or linked in these notes, and the video is for their own use. Use the real names. '
           'Match the look as closely as our kit can, built from our own parts. Open every link and file path they give before you write.')
RIGHTS = ('Named things are welcome when people will know them in one glance. Build our own design for them: no official art, logos, music, clips '
          'or copied dialogue. SCP Wiki and Backrooms Wiki text is CC BY-SA 3.0: put the article, its author and a link in the caption and share the video '
          'under the same licence. Never use the old SCP-173 sculpture, Slender Man, Jeff the Killer, Smile Dog or Siren Head. Use the type of monster instead.')
LANES = {
    'brawl': {
        'name': 'A fight he cannot win',
        'engine': 'The lead is in a fight he did not mean to start, against someone far out of his league, for a very small reason.',
        'grow': 'Every clever move works for three seconds and makes the enemy stronger, angrier or larger.',
        'seeds': 'a tournament entered by mistake, a duel over a parking space, a boss who wants a rematch, a villain on his lunch break, a training montage that goes wrong',
        'rights': RIGHTS, 'genre': 'comedy', 'blend': 'action', 'mood': 'sitcom'},
    'worlds': {
        'name': 'Dropped in the wrong world',
        'engine': 'The lead lands in a world that runs on its own famous rules (an anime, a game, a film, a viral video) and treats it like an ordinary errand.',
        'grow': 'He uses the rules of his own world to get out of trouble, and this world takes him at his word. Each fix costs him more, and most of them hurt.',
        'seeds': 'a tournament arc, a boss fight with a queue, a starter village, an obstacle course, a magical school, a viral challenge, a cooking contest, a respawn desk',
        'rights': RIGHTS, 'genre': 'comedy', 'blend': 'action', 'mood': 'sitcom'},
    'chase': {
        'name': 'Run',
        'engine': 'Something large wants one small thing the lead has, and he will not simply give it back.',
        'grow': 'Each escape picks up another pursuer, or breaks something that was holding back a bigger one.',
        'seeds': 'a stolen snack, a borrowed sword, a pet that is not a pet, a delivery to the wrong castle, a hat that belongs to a king',
        'rights': RIGHTS, 'genre': 'comedy', 'blend': 'action', 'mood': 'sitcom'},
    'icon': {
        'name': 'Villain, ordinary problem',
        'engine': 'Someone terrifying that everyone knows in one glance (a demon king, a final boss, an anime rival, a kaiju) has to do an ordinary thing, and the lead is stuck helping.',
        'grow': 'Their one famous habit solves the first problem and wrecks everything after it.',
        'seeds': 'driving test, customer service, flatmate rules, parents evening, dentist, job interview, group project, gym induction',
        'rights': RIGHTS, 'genre': 'comedy', 'blend': 'action', 'mood': 'sitcom'},
    'logic': {
        'name': 'Game and anime logic',
        'engine': 'Ordinary people are stuck inside the logic of a game, an anime or a film, and one of them thinks he knows how it works.',
        'grow': 'Every rule he exploits gets patched, in the most painful way.',
        'seeds': 'someone narrates their own power, a cutscene nobody can skip, a tutorial that will not end, a side quest at a supermarket, friendly fire',
        'rights': RIGHTS, 'genre': 'comedy', 'blend': 'action', 'mood': 'sitcom'},
    'rule': {
        'name': 'Stupid rule, real stakes',
        'engine': 'One simple impossible rule runs the place, and breaking it gets you hit.',
        'grow': 'Someone finds a loophole, then the rule finds a loophole.',
        'seeds': 'school, lift, gym, airport, wedding, supermarket, swimming lesson',
        'rights': RIGHTS, 'genre': 'comedy', 'blend': 'absurd', 'mood': 'sitcom'},
    'containment': {
        'name': 'Containment comedy',
        'engine': 'A secure site holds something impossible. The danger is real. The staff treat it as a bad shift.',
        'grow': 'Each fix for the anomaly becomes the next, larger incident.',
        'seeds': 'an SCP with a hobby, inspection day, a new hire, a staff party, a swap with a rival site, an exit interview',
        'rights': RIGHTS, 'genre': 'horror', 'blend': 'comedy', 'mood': 'containment'},
    'creepypasta': {
        'name': 'Creepypasta with a problem',
        'engine': 'A famous kind of internet monster wants something small and human, and is bad at getting it.',
        'grow': 'Helping it works, which makes the next request worse.',
        'seeds': 'the Backrooms, a cursed tape, a chain message, a rule list, a hitchhiker, the 3 a.m. challenge, a lost game cartridge',
        'rights': RIGHTS, 'genre': 'horror', 'blend': 'comedy', 'mood': 'night'},
}


def funny(key):
    """Every lane with comedy in it, in front or behind."""
    return 'comedy' in (lane(key)['genre'], lane(key)['blend'])


SHAPE = (
    'Seven or more lines bring something NEW that changes the story: a fact, cost, arrival, reversal or new way to fail. Reactions and repeats do not count.\n'
    '- 0 to 3 s: the odd rule of this world, already happening. Someone says it in under ten words. No greeting.\n'
    '- by 5 s: someone says in everyday words what the lead wants. By 9 s we see why the rule suits everyone but him.\n'
    '- by 20 s: one small thing, shown in passing, that later decides the end.\n'
    '- before 30 s: quick tries, each failing in a physically different way.\n'
    '- about 20 s, first turn: something works in the wrong way.\n'
    '- near halfway, second turn: something already seen gets a new meaning and changes the problem.\n'
    '- 40 to 58 s: about six seconds without words, the largest thing in the video, then the smallest, plainest line.\n'
    '- last line, third turn: the opening rule or picture returns, changed.\n'
    'Never break the rule: what works in second ten worked in second three.\n'
    'Write 110 to 190 words for 61 to 75 seconds, up to 235 if they mostly talk. Only the opening line may be narrated.'
)
CLEAR = (
    'A stranger must follow it: one lead, one goal, one rule, one thing in the way. '
    'Each event causes the next: "so" or "but", never "and then". '
    'Newcomers arrive one at a time and are named at once. No lore, and no ending that needs explaining.'
)
ACTION = (
    'Comedy action: we laugh at what happens to bodies and how everyone takes it.\n'
    'Every ten seconds something physical happens, bigger each time: a hit, chase, throw, fall, growth or smash.\n'
    'Show his plan, let it fail in one clean move, hold on his face.\n'
    'He loses through his own clever plan, annoyed, not frightened. Nobody is really hurt.\n'
    'The villain has a small human problem and the best line.\n'
    'No dread. If it suits a horror film, make it faster, brighter or sillier.'
)
COMEDY = (
    'One person has the wrong attitude to the danger and never notices. Everyone else has a different one.\n'
    'Promise something specific. Three to six seconds later, answer with something plain. Funny word last, then cut.\n'
    'One laugh every twenty seconds, the biggest in the last twenty. Make one line worth repeating in the comments.\n'
    'Read it aloud. Cut lines that explain the joke or that only a writer would say.'
)
PREMISE = (
    'Write six premises. Each is one sentence a stranger would repeat to a friend, then a ladder of seven short rungs, '
    'each larger or stranger than the one before. If you cannot reach seven without repeating, drop it and write another.\n'
    'For each, say the world\'s rule and why the lead is the exception, who has the wrong attitude (cheerful victim, bored expert, petty motive, misread kindness), what gets a new meaning near halfway, '
    'which small thing seen early decides the end, and the last line, which brings back the opening. A gap means it is not ready.\n'
    'Choose by three questions, in this order. Which one do you want to see the end of? Which has the best rungs 5, 6 and 7? '
    'Which could be drawn on a napkin? Keep the winner and one runner-up. No scores, no votes, no second batch.'
)
READER = (
    'You are scrolling a phone. You have not seen this video. You get about ten seconds at a time and cannot look ahead. '
    'Do not open the story file. After each part say how much you want the next one, from 1 (gone) to 5 (do not stop me), '
    'what you learned that you did not know before, and what you expect next. After the ending, say how easy it was to follow, from 1 (lost) to 5 (always knew what was going on), '
    'and retell it in one or two sentences from memory. Do not be kind: if you had to guess why something happened, it is a 3 or less.'
)
# Asked only after the ending, so nobody reads the story hunting for the answers.
AFTER = (
    'Now tell whoever sent you, from memory. "Nothing" is a valid answer.\n'
    '- Which lines made you laugh, and which would no real person say?\n'
    '- What is the rule of this world, when did you get it, and why was it worse for the lead than for anyone else?\n'
    '- Which of the lead\'s tries felt like the same thing again?\n'
    '- What small thing from early on decided the end?\n'
    '- What did you see in a new way later?\n'
    '- What was the biggest moment, and did the line after it land?\n'
    '- How did the ending bring back the opening?\n'
    '- What broke the story\'s own rule?'
)
STOP = set('the a an and or but of to in on at for with it its is was were be been he she they them his her their my me i you '
           'your we our us that this there then so as by from up out not no do did had has have one just into over when what who if '
           'all can will would could said says im its dont'.split())


def path(slug):
    if not re.fullmatch(r'[a-z0-9][a-z0-9-]{0,60}', str(slug)):
        raise ValueError('Use lowercase letters, digits and hyphens for the story name.')
    return KIT / f'{slug}.json'


def load(slug):
    data = read_json(path(slug), None)
    if not isinstance(data, dict):
        raise ValueError(f'No story at {path(slug).relative_to(ROOT).as_posix()}')
    return data


def series(page=None):
    """The creator's own words about the series, and who leads it. Every premise starts here."""
    page = Path(page) if page else ROOT / 'studio' / 'Roblox Studio' / 'Welcome.md'
    text = page.read_text(encoding='utf-8') if page.is_file() else ''
    found = re.search(r'^### The show[^\n]*\n(.*?)(?=^#{1,3} |\Z)', text, re.M | re.S)
    words = found.group(1).strip() if found else ''
    lead = re.search(r'\*\*Lead:\*\* *([A-Z][a-z]+)', words)
    return {'words': words, 'lead': lead.group(1) if lead else ''}


def lane(key):
    return LANES.get(key) or LANES['worlds']


def create(slug, title, lane_key='worlds'):
    """Start a story file. It is valid JSON with one example line, so the next step is writing."""
    target = path(slug)
    if target.exists():
        raise ValueError(f'{target.name} already exists')
    if lane_key not in LANES:
        raise ValueError(f'Lane must be one of {", ".join(LANES)}')
    lead = series()['lead'] or 'Lead'
    data = {
        'id': slug, 'title': re.sub(r'[^A-Za-z0-9]+', '-', title).strip('-'), 'lane': lane_key, 'premise': '', 'want': '', 'runner_up': '',
        'place': {'kind': 'office', 'time': 'night', 'seed': 1}, 'mood': LANES[lane_key]['mood'],
        'cast': {lead: [0, 0, 0]},
        'lines': [{'who': lead, 'say': '', 'see': '', 'new': '', 'face': 'deadpan', 'do': 'talk', 'shot': 'medium'}],
    }
    write_json(target, data)
    return target


def timed(data, clock=None):
    """(start, end, line) for every line: recorded times when the voices exist, otherwise an estimate."""
    lines, out, t = data.get('lines') or [], [], 0.
    times = (clock or {}).get('times')
    if times and len(times) == len(lines) + 1:
        return [(times[i], times[i + 1], line) for i, line in enumerate(lines)]
    for line in lines:
        words = len(str(line.get('say') or '').split())
        span = words / PACE + float(line.get('hold', .2 if words else 1.2))
        out.append((t, t + span, line))
        t += span
    return out


def _roots(text):
    out = []
    for word in re.findall(r"[a-z']+", text.lower()):
        word = word.replace("'", '')
        if word not in STOP:
            out.append(re.sub(r'(ing|ed|es|s)$', '', word) if len(word) > 4 else word)
    return out


def fade(cues, duration):
    """New words per second in the last 20 s, divided by the first 20 s. 1 means it never slows down."""
    seen, early, late = set(), 0, 0
    for start, end, text in cues:
        roots = _roots(text)
        for i, root in enumerate(roots):
            if root in seen:
                continue
            seen.add(root)
            at = start + (end - start) * i / len(roots)
            early += at < 20
            late += at >= duration - 20
    return late / early if early else 0.


def wordless(rows):
    """The longest stretch without speech. The hold after a line counts, and so do silent lines that follow it."""
    best = run = 0.
    for start, end, line in rows:
        spoken = str(line.get('say') or '').strip()
        run = float(line.get('hold', .2)) if spoken else run + end - start
        best = max(best, run)
    return best


def check(data, clock=None):
    """Facts about the script. `problems` block the voice stage. `notes` are worth a look."""
    rows = timed(data, clock)
    problems, notes = [], []
    if not rows:
        return {'ok': False, 'problems': ['The story has no lines.'], 'notes': [], 'duration': 0, 'words': 0, 'slices': [], 'fade': 0}
    length = rows[-1][1]
    words = sum(len(str(r[2].get('say') or '').split()) for r in rows)
    # The estimate is rough, so the limits open a little until the voices are recorded.
    slack = 0 if clock else 4
    if not SHORTEST - slack <= length <= LONGEST + slack:
        problems.append(f'Runs about {length:.0f} s. Aim for {SHORTEST} to 75 s.')
    fresh = [(s, str(r.get('new') or '').strip()) for s, _, r in rows if str(r.get('new') or '').strip()]
    if len(fresh) < MIN_NEW:
        problems.append(f'Only {len(fresh)} lines bring something new. A minute needs at least {MIN_NEW}.')
    edges = [0.] + [s for s, _ in fresh] + [length]
    for a, b in zip(edges, edges[1:]):
        # The closing line is allowed to land, so the last gap may run on a little.
        if b - a > MAX_QUIET + (1.5 if b == length else 0):
            problems.append(f'Nothing new between {a:.0f} s and {b:.0f} s. Add a turn there or cut it.')
    for i, (at, text) in enumerate(fresh):
        for before, old in fresh[:i]:
            a, b = set(_roots(text)), set(_roots(old))
            if a and len(a & b) / len(a | b) > .6:
                problems.append(f'The new thing at {at:.0f} s repeats the one at {before:.0f} s.')
    turns = [s / length for s, _, r in rows if r.get('turn')]
    if len(turns) < MIN_TURNS:
        problems.append(f'{len(turns)} marked turns. Mark {MIN_TURNS}: near 20 s, near 40 s and the last line.')
    else:
        for low, high, name in ((.15, .45, 'first turn near 20 s'), (.45, .78, 'second turn near 40 s'), (.84, 1., 'last turn in the closing seconds')):
            if not any(low <= t <= high for t in turns):
                problems.append(f'Missing the {name}.')
    planted = [s for s, _, r in rows if r.get('plant')]
    if not planted or planted[0] > PLANTED or planted[-1] < length / 2:
        problems.append(f'Show the small thing that decides the end by {PLANTED:.0f} s and use it in the second half. Mark both lines "plant": true.')
    if 'action' in (lane(data.get('lane'))['genre'], lane(data.get('lane'))['blend']) and wordless(rows) < WORDLESS:
        problems.append(f'The longest stretch without words is {wordless(rows):.1f} s. Let about 6 s of action play with nobody talking.')
    cues = [(s, e, str(r.get('say') or '')) for s, e, r in rows if str(r.get('say') or '').strip()]
    ratio = fade(cues, length)
    if ratio < LATE_RATIO:
        problems.append(f'The last 20 s use {ratio:.0%} as many new words as the first 20 s (need {LATE_RATIO:.0%}). The ending is coasting.')
    if funny(data.get('lane')):
        laughs = [s for s, _, r in rows if r.get('laugh')]
        for a in range(0, int(length) - 9, 20):
            if not any(a <= s < a + 20 for s in laughs):
                problems.append(f'No marked laugh between {a} s and {min(a + 20, length):.0f} s.')
    if not str(data.get('premise') or '').strip() or not str(data.get('want') or '').strip():
        problems.append('Fill in the premise and what the lead wants.')
    for s, _, r in rows:
        say = str(r.get('say') or '')
        if re.search('[\u2013\u2014\u2018\u2019\u201c\u201d]', say):
            problems.append(f'{s:.0f} s: use straight quotes and no long dashes.')
        if not say.strip() and not str(r.get('see') or '').strip():
            problems.append(f'{s:.0f} s: a silent line needs something to see.')
        cam = r.get('camera')
        if cam is not None and cam not in CAMERAS:
            problems.append(f'{s:.0f} s: unknown camera move {cam!r}; use {", ".join(CAMERAS)}.')
    if words / length < 2.4:
        notes.append(f'{words / length * 60:.0f} words a minute. That is slow unless the pictures carry it.')
    first = len(cues[0][2].split()) if cues else 0
    if first > 14:
        notes.append(f'The opening line is {first} words. Shorter lands faster.')
    return {'ok': not problems, 'problems': problems, 'notes': notes, 'duration': round(length, 1), 'words': words,
            'fade': round(ratio, 2), 'slices': slices(data, clock), 'new': len(fresh), 'turns': [round(t * length, 1) for t in turns]}


def slices(data, clock=None):
    """Group whole lines into parts of about ten seconds, with the new things each part brings."""
    out = []
    for start, end, line in timed(data, clock):
        if not out or start >= out[-1]['start'] + SLICE - .5:
            out.append({'start': round(start, 1), 'end': 0, 'lines': [], 'new': []})
        part = out[-1]
        part['end'] = round(end, 1)
        part['lines'].append({k: line.get(k, '') for k in ('who', 'say', 'see')})
        if str(line.get('new') or '').strip():
            part['new'].append(line['new'])
    if len(out) > 1 and out[-1]['end'] - out[-1]['start'] < 4:
        last = out.pop()
        out[-1]['end'] = last['end']
        out[-1]['lines'] += last['lines']
        out[-1]['new'] += last['new']
    return out


def script_hash(data):
    return digest([[line.get(k, '') for k in ('who', 'say', 'see')] for line in data.get('lines') or []])


def voice_hash(data):
    """Everything that changes a recording or its timing. Picture notes do not."""
    import creatures
    return digest([[line.get(k, '') for k in ('who', 'voice', 'say', 'speak', 'tone', 'face', 'hold', 'breath', 'through')] for line in data.get('lines') or []]
                  + [[n, *(creatures.full(c).get(k, '') for k in ('voice', 'pitch', 'size'))] for n, c in (data.get('creatures') or {}).items()])


def _count(slug, data):
    """How many rewrites this story has had. Readings belong to one version of the words."""
    saved = read_json(READS / f'{slug}.json', {})
    now = script_hash(data)
    if saved.get('script') != now:
        saved = {'script': now, 'repairs': saved.get('repairs', 0) + bool(saved.get('failed')), 'failed': False, 'passed': saved.get('passed')}
    return saved


def _reads(slug, data):
    """Every reader has a file of their own, because readers work side by side."""
    now, out = script_hash(data), {}
    for file in sorted((READS / slug).glob('*.json')):
        saved = read_json(file, {})
        if saved.get('script') == now:
            out[file.stem] = {'answers': saved.get('answers') or [], 'after': saved.get('after')}
    return out


def _broken(text):
    clean = re.sub(r'[^a-z0-9/]+', ' ', str(text or '').lower()).strip()
    return '' if clean in NO_BREAK else str(text).strip()


def _craft(rule, plant, callback, broke):
    r = str(rule or '').strip().lower()
    p = str(plant or '').strip().lower()
    c = str(callback or '').strip().lower()
    b = str(broke or '').strip()
    if r not in RULE_ANSWERS:
        raise ValueError('Add --rule early, late or no (was the world rule clear early?).')
    if p not in YES_NO:
        raise ValueError('Add --plant yes or no (did an early small thing decide the end?).')
    if c not in YES_NO:
        raise ValueError('Add --callback yes or no (did the ending bring back the opening?).')
    if not b:
        raise ValueError('Add --broke "none" or say what broke the story\'s own rule.')
    return {'rule': r, 'plant': p, 'callback': c, 'broke': b[:300]}


def _craft_problems(craft):
    """Check the four core reference story rules across finished cold readers."""
    bad = {}
    missed_rule = [f"{k} ({a['rule']})" for k, a in craft.items() if a['rule'] != 'early']
    if missed_rule:
        bad['rule'] = f"World rule was not clear early: {', '.join(missed_rule)}. Show and state the rule in the first 3 to 9 s."
    missed_plant = [k for k, a in craft.items() if a['plant'] != 'yes']
    if missed_plant:
        bad['plant'] = f"Early plant did not pay off: {', '.join(missed_plant)} missed it. Show the small thing before 20 s and use it to decide the end."
    missed_callback = [k for k, a in craft.items() if a['callback'] != 'yes']
    if missed_callback:
        bad['callback'] = f"Ending missed the opening callback: {', '.join(missed_callback)} saw no callback. Bring back the opening rule or picture on the last line, changed."
    broken = [f"{k}: {_broken(a['broke'])}" for k, a in craft.items() if _broken(a['broke'])]
    if broken:
        bad['broke'] = f"Broken rule: {'; '.join(broken)}. Keep the story's own rule consistent from second three to the end."
    return bad


def read(slug, reader='', stay=None, learned='', expect='', clear=None, retell='', rule='', plant='', callback='', broke=''):
    """Record the answer for the part just shown, then show the next one. The ending stays hidden."""
    data = load(slug)
    parts, known = slices(data), _reads(slug, data)
    reader = re.sub(r'[^A-Za-z0-9_-]', '', reader) or f'R{len(known) + 1}'
    rec = known.get(reader) or {'answers': [], 'after': None}
    answers, after = list(rec['answers']), rec['after']
    closing = any(str(x or '').strip() for x in (rule, plant, callback, broke))
    if stay is not None:
        if not 1 <= int(stay) <= 5:
            raise ValueError('--stay is 1 to 5')
        if len(answers) >= len(parts):
            raise ValueError(f'{reader} has finished.')
        if not learned.strip():
            raise ValueError('Say what you learned. "Nothing" is a valid answer.')
        last = len(answers) == len(parts) - 1
        if last and (clear is None or not 1 <= int(clear) <= 5 or len(retell.split()) < 8):
            raise ValueError('That was the ending. Add --clear 1 (lost) to 5 (followed every second) and --retell "who wanted what, what went wrong, how it ended".')
        answers.append({'stay': int(stay), 'learned': learned.strip()[:300], 'expect': expect.strip()[:300],
                        **({'clear': int(clear), 'retell': retell.strip()[:500]} if last else {})})
    if closing:
        if len(answers) < len(parts):
            raise ValueError('Finish reading the story before recording the closing check.')
        if after is not None:
            raise ValueError(f'{reader} has finished.')
        after = _craft(rule, plant, callback, broke)
    write_json(READS / slug / f'{reader}.json', {'script': script_hash(data), 'answers': answers, **({'after': after} if after is not None else {})})
    if len(answers) >= len(parts):
        if after is None:
            return {'reader': reader, 'done': False, 'text': (
                f'{reader} reached the end. {AFTER}\n\n'
                f'Record the closing check with: {RUN} src/story.py read {slug} --reader {reader} '
                '--rule early|late|no --plant yes|no --callback yes|no --broke "none or what broke"')}
        return {'reader': reader, 'done': True, 'text': f'{reader} is finished. Run: {RUN} src/story.py verdict {slug}'}
    part = parts[len(answers)]
    body = '\n'.join(f"{(x['who'] + ': ') if x['who'] else ''}{x['say']}".strip() + (f"   [{x['see']}]" if x['see'] else '') for x in part['lines'])
    head = READER + '\n\n' if not answers else ''
    return {'reader': reader, 'done': False, 'text': (
        f'{head}--- {part["start"]:.0f} to {part["end"]:.0f} s{", the ending" if len(answers) == len(parts) - 1 else ""} ---\n{body}\n\n'
        f'Answer with: {RUN} src/story.py read {slug} --reader {reader} --stay N --learned "..." --expect "..."' + (' --clear N --retell "..."' if len(answers) == len(parts) - 1 else ''))}


def verdict(slug):
    """Judge the weakest part, so a strong opening cannot hide a weak ending."""
    data = load(slug)
    facts, saved, parts = check(data), _count(slug, data), slices(data)
    all_reads = _reads(slug, data)
    done = {k: v for k, v in all_reads.items() if len(v['answers']) == len(parts) and v.get('after')}
    out = {'ok': False, 'state': 'unread', 'repairs': saved['repairs'], 'parts': [], 'problems': list(facts['problems'])}
    if out['problems']:
        out['state'] = 'check'
        return out
    words = [w for r in data['lines'] for w in str(r.get('say') or '').lower().split()]
    if len(done) < READERS and SequenceMatcher(None, saved.get('passed') or [], words, False).ratio() >= SAME:
        # Polishing a line after the readers said yes is what their notes are for. It does not need new readers.
        return {**out, 'ok': True, 'state': 'passed'}
    if len(done) < READERS:
        pending = [k for k, v in all_reads.items() if len(v['answers']) == len(parts) and not v.get('after')]
        note = f' (waiting on closing check from {", ".join(pending)})' if pending else ''
        out['problems'] = [f'{len(done)} of {READERS} cold readers have finished{note}.']
        return out
    for i, part in enumerate(parts):
        out['parts'].append({'start': part['start'], 'end': part['end'], 'stay': round(mean(r['answers'][i]['stay'] for r in done.values()), 1),
                             'learned': [r['answers'][i]['learned'] for r in done.values()]})
    half = len(parts) // 2
    early, late = (mean(p['stay'] for p in side) for side in (out['parts'][:half], out['parts'][half:]))
    for p in out['parts']:
        if p['stay'] < STAY:
            out['problems'].append(f"{p['start']:.0f} to {p['end']:.0f} s scored {p['stay']}. Readers learned: {' / '.join(p['learned'])}")
    if late < early - .5:
        out['problems'].append(f'Interest falls from {early:.1f} in the first half to {late:.1f} in the second.')
    follow = [(r['answers'][-1]['clear'], r['answers'][-1].get('retell', '')) for r in done.values() if r['answers'][-1].get('clear')]
    out['clear'] = round(mean(c for c, _ in follow), 1) if follow else None
    if follow and (out['clear'] < CLEAR_ENOUGH or min(c for c, _ in follow) < 3):
        out['problems'].append(f"Confusing: readers scored it {out['clear']} for clarity and it needs {CLEAR_ENOUGH:g}. They think it was about: {' / '.join(t for _, t in follow)}. "
                               'Where a retelling is wrong or vague, say the goal sooner, cut a rule or cut an event.')
    if out['parts'][-1]['stay'] < 4:
        out['problems'].append(f"The ending scored {out['parts'][-1]['stay']}. It needs 4.")
    craft = {k: v['after'] for k, v in done.items()}
    out['craft'] = craft
    out['craft_problems'] = _craft_problems(craft)
    out['problems'].extend(out['craft_problems'].values())
    out['ok'] = not out['problems']
    out['state'] = 'passed' if out['ok'] else 'swap' if saved['repairs'] >= REPAIRS else 'repair'
    saved['failed'] = not out['ok']
    if out['ok']:
        saved['passed'] = words
    write_json(READS / f'{slug}.json', saved)
    return out


def repair_note(result):
    if result['state'] == 'repair':
        craft_bad = result.get('craft_problems') or {}
        other_bad = len(result.get('problems') or []) > len(craft_bad)
        notes = []
        if other_bad:
            notes.append('Rewrite only the parts named above. Give each one a new turn.')
        if craft_bad:
            fixes = '; '.join(CRAFT_FIXES[k] for k in CRAFT_FIXES if k in craft_bad)
            notes.append(f'Fix the failed story rules: {fixes}.')
        notes.append('Leave the parts that held alone.')
        return ' '.join(notes)
    if result['state'] == 'swap':
        return 'Two rewrites did not fix it, so the premise is thin. Write the runner-up premise instead. Do not open a new idea round.'
    return ''


def compare():
    """The back-half numbers for every registered episode, so the thresholds can be checked against real results."""
    from stories import EPISODES
    rows = []
    for key, ep in EPISODES.items():
        words = sum(len(t.split()) for _, t in ep.script)
        if words < 100 or not 60 <= ep.duration <= 100:
            continue
        cues = [(s, ep.script[i + 1][0] if i + 1 < len(ep.script) else ep.duration, t) for i, (s, t) in enumerate(ep.script)]
        rows.append({'id': key, 'seconds': ep.duration, 'words': words, 'fade': round(fade(cues, ep.duration), 2)})
    return sorted(rows, key=lambda r: -r['fade'])


def show(facts):
    print(f"{facts['duration']} s, {facts['words']} words, {facts.get('new', 0)} new things, last 20 s at {facts['fade']:.0%} of the opening")
    for part in facts['slices']:
        print(f"  {part['start']:5.1f}-{part['end']:<5.1f} {len(part['new'])} new  {' | '.join(part['new'])[:110]}")
    for p in facts['problems']:
        print('FIX  ' + p)
    for n in facts['notes']:
        print('NOTE ' + n)
    print('PASS' if facts['ok'] else 'NOT YET')


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest='cmd', required=True)
    q = sub.add_parser('new')
    q.add_argument('slug'), q.add_argument('--title', required=True), q.add_argument('--lane', choices=LANES, default='worlds')
    for name in ('check', 'verdict'):
        sub.add_parser(name).add_argument('slug')
    q = sub.add_parser('read')
    q.add_argument('slug'), q.add_argument('--reader', default=''), q.add_argument('--stay', type=int)
    q.add_argument('--learned', default=''), q.add_argument('--expect', default='')
    q.add_argument('--clear', type=int), q.add_argument('--retell', default='')
    q.add_argument('--rule', choices=RULE_ANSWERS, default=''), q.add_argument('--plant', choices=YES_NO, default='')
    q.add_argument('--callback', choices=YES_NO, default=''), q.add_argument('--broke', default='')
    sub.add_parser('compare')
    a = p.parse_args(argv)
    try:
        if a.cmd == 'new':
            print(create(a.slug, a.title, a.lane))
        elif a.cmd == 'check':
            facts = check(load(a.slug), read_json(KIT / f'{a.slug}.clock.json', None))
            show(facts)
            return 0 if facts['ok'] else 1
        elif a.cmd == 'read':
            print(read(a.slug, a.reader, a.stay, a.learned, a.expect, a.clear, a.retell, a.rule, a.plant, a.callback, a.broke)['text'])
        elif a.cmd == 'verdict':
            result = verdict(a.slug)
            for part in result['parts']:
                print(f"  {part['start']:5.1f}-{part['end']:<5.1f} stay {part['stay']}")
            if result.get('clear'):
                print(f"  easy to follow: {result['clear']} of 5")
            if result.get('craft'):
                n = len(result['craft'])
                ok_rule = sum(1 for c in result['craft'].values() if c['rule'] == 'early')
                ok_plant = sum(1 for c in result['craft'].values() if c['plant'] == 'yes')
                ok_cb = sum(1 for c in result['craft'].values() if c['callback'] == 'yes')
                n_broke = sum(1 for c in result['craft'].values() if _broken(c['broke']))
                print(f"  story rules: rule early {ok_rule}/{n}, plant {ok_plant}/{n}, callback {ok_cb}/{n}, broken {n_broke}")
            for line in result['problems'] + [repair_note(result)]:
                if line:
                    print(line)
            print('PASS' if result['ok'] else result['state'].upper())
            return 0 if result['ok'] else 1
        else:
            for r in compare():
                print(f"{r['fade']:5.2f}  {r['words']:4} words {r['seconds']:4} s  {r['id']}")
    except ValueError as error:
        print(error)
        return 1
    return 0


if __name__ == '__main__':
    raise SystemExit(main())

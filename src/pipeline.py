"""The whole production line: nine stages, one at a time, each with a time budget and a real finish test.

    studio.cmd src/pipeline.py start SLUG --title "Title" [--lane brawl] [--idea "..."]
    studio.cmd src/pipeline.py next SLUG        prints this stage's brief and starts its clock
    studio.cmd src/pipeline.py done SLUG        runs this stage's test, then moves on or says what to fix
    studio.cmd src/pipeline.py stuck SLUG --why "..."     stop here and show the creator
    studio.cmd src/pipeline.py park SLUG             the creator does not want it. Nothing picks it up again
    studio.cmd src/pipeline.py status [SLUG]

An agent sees only the brief for the stage it is on. Nothing here approves or publishes.
"""
import argparse
from datetime import datetime, timezone
from pathlib import Path
import re

from review_store import read_json, write_json
import story

ROOT = Path(__file__).resolve().parents[1]
RUNS = ROOT / 'work' / 'pipeline'
REFERENCES = ROOT / 'work' / 'references'
# name, label, minutes, tries, who should do it
STAGES = (
    ('premise', 'Pick the premise', 10, 2, 'writer'),
    ('script', 'Write the minute', 25, 4, 'writer'),
    ('concept', 'Draw the characters', 15, 3, 'artist'),
    ('model', 'Build the characters', 45, 5, 'modeller'),
    ('voice', 'Record the voices', 10, 3, 'producer'),
    ('film', 'Direct every shot', 40, 5, 'director'),
    ('scene', 'Prove ten seconds', 20, 3, 'director'),
    ('render', 'Render the film', 45, 3, 'producer'),
    ('package', 'Cover and upload text', 10, 3, 'producer'),
)
NAMES = tuple(s[0] for s in STAGES)
RULES = (
    'Stop at review/<title>/. Only the creator approves or publishes.\n'
    'Fix what the test names, then run `done` again. Do not add gates, votes, score sheets or extra drafts.\n'
    'Over the time budget: finish with what you have. Out of tries: run `stuck` and say why in one sentence.\n'
    'One Blender job at a time. Long renders run in the background and resume if they stop.'
)

BRIEFS = {
    'premise': (
        'Lane: {lane_name}. {engine}\nIt grows like this: {grow}\nPlaces to start: {seeds}.\nRights: {rights}\n\n{premise_rule}\n\n'
        '{clear}\n\n{action}\n\n{examples}Borrow a structure, never a plot. Skip anything close to: {recent}.\n'
        'Set `title` to two to four words that fit it. Write `premise`, `want`, `runner_up` and a `ladder` list of seven rungs into {file}.'),
    'script': (
        'Turn the ladder into `lines` in {file}. Each line is one person speaking, or one silent action.\n\n{clear}\n\n{action}\n\n{shape}\n\n{comedy}\n'
        'Fill in who, say, see, new, face, do and shot as you write, so every line is already a picture. '
        'Leave `new` empty when a line brings nothing new. Add "turn": true to the three turns and "laugh": true where people should laugh. '
        'Cast from: {cast}. Use two or three. Everyone else goes in `creatures` and speaks like anyone else: {{"Name": {{"design": "short-name", "at": [x, y, yaw]}}}}. Pick who this world would really hold. An artist designs them next.\n\n'
        '1. `studio.cmd src/story.py check {slug}` until it passes.\n'
        '2. Give two fresh readers only this command: `studio.cmd src/story.py read {slug} --reader R1` (then R2). '
        'They get ten seconds at a time and never see the ending coming. Ask each for the lines that made them laugh, the lines no real person would say, '
        'whether it was ever confusing, and whether the ending obeys the story\'s own rule.\n'
        '3. `studio.cmd src/story.py verdict {slug}` names the weakest ten seconds. Rewrite that part only. Fix any hole both readers found, even when the scores pass.'),
    'concept': (
        'Everyone outside the main cast gets a reference sheet before anyone models them. The story decides who they are and they belong to its world: whoever would live, work or fight there. Never default to a kind of character from an earlier video or from these examples.\n'
        'You need an image tool. Astra (codex/gpt-6.3-astra) has one. Without it, `studio.cmd src/designs.py concept NAME --run` sends the work to Astra through Codex.\n\n'
        '1. Read {file}. `studio.cmd src/designs.py cast {slug}` lists who is missing. `studio.cmd src/designs.py list` shows finished ones. Reuse one only if it is the same character.\n'
        '2. Decide who lives in this world. For an anime or game place, set `place.kind` and add two or three locals as `"crowd": ["design-name", ...]` inside `place`. Indoors, say where they stand: `{{"designs": [...], "at": [[x, y, yaw], ...]}}`. Use an empty list only if the joke is that nobody is there.\n'
        '3. Before drawing, choose a size, voice and pitch that suit each new one. Spread the sizes out: the lead is 1.8 m, people run 1.2 to 2.3, monsters 0.5 to 6, and indoors stops at 2.4. '
        'Voice is NPC_Male, NPC_Female or a cast name nobody in this story uses. Pitch is -8 (huge) to 8 (tiny). No two speakers share both. A voice that does not fit the body can be the joke.\n'
        '4. For each: `studio.cmd src/designs.py new NAME --who "who they are and what is funny about them" --size METRES --voice VOICE --pitch NUMBER [--based-on "..."] [--base person]`. '
        'Put the creator\'s pictures for it in `references`. `studio.cmd src/designs.py concept NAME` prints the artist\'s brief. Follow it.\n'
        '5. Look at all the sheets together with the lead. Everyone needs a different outline, size and colour. Redraw the weakest one.'),
    'model': (
        'Build every character from its drawing. `studio.cmd src/designs.py help` explains the file. `studio.cmd src/designs.py cast {slug}` says what is left. Start with the villain.\n\n'
        'For each one:\n'
        '1. Open src/productions/kit/designs/NAME/sheet.png, face.png and notes.md. List every piece from head to foot before you write anything.\n'
        '2. Fill in src/productions/kit/designs/NAME.json. Big shapes first, then clothes and gear, then small details. Use the painted torso art.\n'
        '3. `studio.cmd src/designs.py sheet NAME` films it in about 15 seconds and puts it above the drawing. Look at it, list the five biggest differences, fix them. Go round at least three times.\n'
        '4. Show work/designs/NAME/sheet.jpg to one fresh pair of eyes that has not seen the file or the script. Ask: who or what is this, does the model match the drawing, and would it pass in a top Roblox game? '
        'They record it: `studio.cmd src/designs.py look NAME --reader D1 --sees "..." --score 1-5 --fix "..."`. 5 matches the drawing, 4 is ready to film, 3 or less goes back to you. '
        'Never vote on your own model. Each reader votes once per version and the lowest score counts. A new drawing or reference needs a new sheet and a new look.\n'
        'People in the crowd need the same care with fewer small details.'),
    'voice': (
        'Run `studio.cmd src/stage.py voice {slug}`. It records each line with the locked cast voices{engine_note}, trims dead air and times the film to the takes. '
        'It also writes down what each take says. On a CHECK line, listen, then change the `tone` if the voice skipped a word or read the note aloud.\n'
        'Then `studio.cmd src/audio.py {slug} --recordings-only` mixes the track. Listen to all of it. '
        'Re-record a flat line by changing its `tone`, never by adding words. The voice acts on it, so name a feeling and a volume: "panicking, half whispering". '
        'For a line cut off mid word, put the whole sentence in `speak`.\n'
        'Sound effects that carry a joke belong in the mix. Silence before a turn is a sound effect too.'),
    'film': (
        'Direct the film in {file}. `studio.cmd src/stage.py options` lists every pose, face, shot, mood, place and prop. '
        'The top of src/stage.py explains each field. Do not write a new set, light rig or camera.\n\n'
        '- The listener always reacts. Use `react` on every turn and every laugh. On a line over two seconds, use `beats` so the speaker moves with the thought.\n'
        '- Change shot size on a new thought. Keep close-ups for faces that change. Use one wide shot every fifteen seconds.\n'
        '- Give each stretch of twenty seconds something physical: an arrival, a prop, a mood change, someone growing, snatched through the door or coming back, the door banging or opening.\n'
        '- Put the fight in the picture. Hits, chases (`move` with "run": true), throws and landings get `two` or `wide` shots, lit by day unless the story needs night. At least four lines need something physical, and the first comes before 15 s.\n'
        '- Everyone in `creatures` already has a finished model. Show it off: a full-body shot when it arrives, and a close one for its best line. They hit, get hit, grow, talk and react like people.\n'
        '- Anime and game places are ready made: arena, academy, blocks, village, dungeon and obby, or `open` for bare ground. To make one read as a particular place, add a `look` (colours of everything) and two to five `landmarks` behind the actors. Let their rules show: `bar` for health, `pop` for damage or LEVEL UP, `aura` for a power-up, `lines` for speed.\n'
        '- Losing should look funny. `hit` knocks someone flat, trips, flings, launches, squashes or spins them, thrown by a person or a prop. '
        'Hit in a `two` or `wide` shot so we see who did it, then go `close` on the face on the floor. Hold a beat of silence before anyone speaks.\n'
        '- The face matches the voice from the first word. When someone changes their mind or realises something, give that its own silent half second before they speak.\n'
        '- `wear` puts a mask, paper bag, horns, crown or shadow body on anyone, and can change in the cut.\n'
        '- Indoors, two or three wall `signs` with the rule or a joke make the story readable with the sound off.\n'
        '- Spend real effort on one thing nobody has seen, near 50 seconds. If the kit cannot do it, write only that in a `module`.\n\n'
        'Run `studio.cmd src/stage.py proof {slug}` (about 25 seconds). It films one still per shot and measures faces, feet and spacing. '
        'Fix what it names, then look at work/stage/{slug}/proof.jpg yourself and fix what a viewer would notice.'),
    'scene': (
        'Render the hardest ten seconds with final voices: `studio.cmd src/scene_gate.py render {slug} --at SECONDS`. Pick the second turn or the biggest moment.\n'
        'Give `studio.cmd src/scene_gate.py prompt {slug}` to one fresh critic who can hear audio. '
        'While the critic works, run `studio.cmd src/stage.py draft {slug}` in the background (about two minutes, and seconds after a small change). It is the whole film, small, with sound. '
        'Watch it for dead stretches after 30 seconds. They are cheap to fix here and expensive after the render.\n'
        'One critic can pass the scene. If the critic fails it, give the same prompt to a second fresh critic under another name, and never mention the first. '
        'If both fail it, fix what they name and render the scene again.'),
    'render': (
        'Render in the background: `studio.cmd src/render.py {slug} --resume --fps {fps}`. About ten minutes the first time. Frames from the passed scene are reused.\n'
        'Then watch the whole film once with sound. Fix at most three moments in the story file and run the same command again. It knows which frames changed and films only those, so a small fix takes a minute or two.'),
    'package': (
        'Make thumbnail.png and thumbnail-grid-check.png with src/thumbnail.py, then tiktok-upload.txt and upload-package.json in {review}. '
        'The cover is one face and one impossible thing. The caption is one line someone would say out loud, plus 3 or 4 hashtags. '
        'Name one fitting TikTok sound and a backup in tiktok.sound_search_hint. Finish with `studio.cmd src/publish.py sync`.'),
}

IMPACT = {
    'big': 'IMPACT FRAMES are on. Mark the two to four biggest hits exactly like this: "hit": {"Name": {"how": "flat", "impact": true}}. The film stops there on three bold black, white and colour drawings. Shoot them `two` or `wide` with both fighters clear of each other, at least three seconds apart, and never waste one on a small hit.',
    'all': 'IMPACT FRAMES are on for every hit, with nothing to mark. Keep hits at least three seconds apart, in `two` or `wide` shots with both fighters clear of each other.',
}


def _now():
    return datetime.now(timezone.utc).replace(microsecond=0)


def _path(slug):
    story.path(slug)     # validates the name
    return RUNS / f'{slug}.json'


def load(slug):
    run = read_json(_path(slug), None)
    if not isinstance(run, dict):
        raise ValueError(f'No run called {slug}. Start one with: studio.cmd src/pipeline.py start {slug} --title "..."')
    return run


def pick_lane(presets=None):
    """The creator's lane, or the one in the chosen genre that has rested longest."""
    p = presets or {}
    if p.get('lane') in story.LANES:
        return p['lane']
    want = {p.get('genre_primary', 'auto'), p.get('genre_blend', 'none')} - {'auto', 'none'}
    primary = p.get('genre_primary', 'auto')
    fits = [k for k, v in story.LANES.items() if v['genre'] == primary] or [k for k, v in story.LANES.items() if v['genre'] == 'comedy']
    if 'comedy' in want and primary == 'horror':
        fits = [k for k, v in story.LANES.items() if 'horror' in (v['genre'], v['blend'])]
    used = [r.get('lane') for r in runs() if r.get('state') != 'parked']
    return max(fits, key=lambda k: (used.index(k) if k in used else 99))


def runs(folder=None):
    folder = Path(folder) if folder else RUNS
    found = [read_json(p, None) for p in folder.glob('*.json')] if folder.is_dir() else []
    return sorted((r for r in found if isinstance(r, dict) and r.get('slug')), key=lambda r: r.get('updated_at', ''), reverse=True)


def _save(run):
    run['updated_at'] = _now().isoformat()
    write_json(_path(run['slug']), run)
    return run


def start(slug, title, lane='worlds', idea='', settings=None):
    if _path(slug).exists():
        raise ValueError(f'{slug} already exists. Continue it with: studio.cmd src/pipeline.py next {slug}')
    target = story.path(slug)
    if target.exists():      # a story written before its run joins where it is
        kept = story.load(slug)
        title, lane = kept.get('title', title), kept.get('lane', lane)
    else:
        story.create(slug, title, lane)
    if (settings or {}).get('audio_mix') == 'scored_tiktok':
        write_json(target, {**read_json(target, {}), 'music_in_tiktok': True})
    if (settings or {}).get('impact_frames', 'off') != 'off':
        write_json(target, {**read_json(target, {}), 'impact_frames': settings['impact_frames']})
    return _save({'slug': slug, 'title': title, 'lane': lane, 'idea': ' '.join(idea.split())[:1200], 'settings': settings or {},
                  'stage': NAMES[0], 'state': 'ready', 'started_at': _now().isoformat(), 'log': {}})


def start_saved(slug, title, lane='', idea='', loop_dir=None):
    """Start a video from the creator's saved settings. Its notes and pictures move into the run, so the next video never gets them."""
    import daily_loop
    loop_dir = loop_dir or daily_loop.DEFAULT_LOOP_DIR
    presets = daily_loop.load_schedule(loop_dir)['presets']
    run = start(slug, title, lane if lane in story.LANES else pick_lane(presets), idea.strip() or presets['idea_seed'], presets)
    daily_loop.use_notes(presets, loop_dir)
    return run


def _info(run):
    return next(s for s in STAGES if s[0] == run['stage'])


def _recent(run):
    titles = [r['title'] for r in runs() if r['slug'] != run['slug'] and r['state'] != 'parked'][:6]
    return ', '.join(titles) or 'nothing yet'


def _cast():
    try:
        import daily_loop
        return ', '.join(f"{m['name']} ({m['role']})" for m in daily_loop._load_recurring_cast_summary()['cast']) or 'the local cast'
    except Exception:
        return 'the local cast'


def _notes(stage, settings):
    """What the creator asked for about the world and its monsters, and what this stage must do with it."""
    world, monsters = settings.get('world_note'), settings.get('creature_note')
    out = []
    if world:
        out += ['', 'THE WORLD. The creator wants it based on this:', world, {
            'premise': 'Write `world` into the story file: {"based_on": "...", "signs": ["...", "...", "..."]}. Signs are three to six things anyone who knows it would spot in one second: a colour, a building, a rule, an enemy, an item, a sound. The premise must use one of its rules.',
            'script': 'Use at least two of the `signs` as things that happen, not as references people mention. Someone who does not know it must still follow.',
            'concept': 'The crowd and every stranger belong to this world. Use its signs in their clothes.', 'model': 'A fan should name the world from its people.',
            'film': 'Pick the nearest `place`, then bring the `signs` in with `look`, `landmarks`, `sign`, colours, `pop`, `bar` and sounds. Look at the proof: would a fan name it with the sound off?'}[stage]]
    if monsters:
        out += ['', 'CREATURES, MONSTERS AND VILLAINS. The creator asked for these:', monsters, {
            'premise': 'At least one of them drives the trouble. Give it a small human problem.',
            'script': 'Add each one to `creatures` with a name and a `design` name, so it can speak and act.',
            'concept': 'Draw exactly these. Keep every detail the creator named.', 'model': 'Check each finished model against these words.',
            'film': 'Every one of them must be on screen as a `creature` and match the description: shape, colour, size, face and weapon. Compare the proof with the words above.'}[stage]]
    shown = [r for r in settings.get('references') or [] if stage in ('concept', 'model') or r['kind'] in (('world', 'style') if stage == 'film' else ('world', 'character'))]
    if shown:
        out += ['', "THE CREATOR'S PICTURES. Open and look at every one before you start. Match what they show:"]
        out += [f"- {(REFERENCES / r['file']).as_posix()} ({r['kind']}){': ' + r['note'] if r.get('note') else ''}" for r in shown]
    return out + ['', story.GRANTED] if out else []


def _fps(settings):
    return settings.get('render_fps') if str(settings.get('render_fps')).isdigit() else 24


def brief(run):
    """The words an agent reads for this stage, and nothing about the other six."""
    stage, label, minutes, tries, who = _info(run)
    lane, settings = story.lane(run['lane']), run.get('settings') or {}
    where = f"review/{(read_json(story.path(run['slug']), {}) or {}).get('title', run['title'])}/"
    text = BRIEFS[stage].format(
        lane_name=lane['name'], engine=lane['engine'], grow=lane['grow'], seeds=lane['seeds'], rights=lane['rights'],
        premise_rule=story.PREMISE, shape=story.SHAPE, comedy=story.COMEDY if story.funny(run['lane']) else '',
        clear=story.CLEAR, action=story.ACTION if 'action' in (lane['genre'], lane['blend']) else '',
        examples='Real examples with timestamps are in studio/Roblox Studio/research/Comedy-horror-playbook.md, if you want them. ' if 'horror' in (lane['genre'], lane['blend']) else '',
        recent=_recent(run), cast=_cast(), slug=run['slug'], file=story.path(run['slug']).relative_to(ROOT).as_posix(), review=where,
        fps=_fps(settings),
        engine_note='' if settings.get('voice_source', 'auto') in ('auto', 'elevenlabs') else ' (add --draft for the free local voices)')
    log = run['log'].get(stage, {})
    lines = [f"# {(read_json(story.path(run['slug']), {}) or {}).get('title', run['title'])}: {label} ({NAMES.index(stage) + 1} of {len(STAGES)})", f'Time budget: {minutes} minutes. Role: {who}.', '', text]
    if stage in ('premise', 'script') and story.series()['words']:
        lines += ['', "The show, in the creator's words. It outranks the lane:", story.series()['words']]
    if run.get('idea') and stage in ('premise', 'script'):
        lines += ['', "The creator's idea comes first. Keep its premise, turn and limits:", run['idea']]
    if stage in ('premise', 'script', 'concept', 'model', 'film'):
        lines += _notes(stage, settings)
    if stage == 'film' and settings.get('impact_frames', 'off') != 'off':
        lines += ['', IMPACT[settings['impact_frames']]]
    if settings.get('direction_note'):
        lines += ['', f"Creator's direction: {settings['direction_note']}"]
    if stage == 'render' and settings.get('aspect') == 'both':
        lines += ['', f"Also render the wide cut: `studio.cmd src/render.py {run['slug']} --aspect 16:9 --resume`."]
    if log.get('problems'):
        lines += ['', 'Last test said:', *(f'- {p}' for p in log['problems'][:8])]
    lines += ['', RULES, '', f"Finish with: studio.cmd src/pipeline.py done {run['slug']}"]
    return '\n'.join(lines)


def begin(slug):
    run = load(slug)
    if run['state'] in ('finished', 'stuck', 'parked'):
        return run
    log = run['log'].setdefault(run['stage'], {'tries': 0, 'started_at': _now().isoformat()})
    log.setdefault('started_at', _now().isoformat())
    run['state'] = 'working'
    _beat(run, 'running')
    return _save(run)


# ------------------------------------------------------------- finish tests
class NotYet(ValueError):
    """The work has not been done, so there is nothing to judge. This never uses up a try."""


def _asked(slug):
    return load(slug).get('settings') or {} if _path(slug).is_file() else {}


def _test_premise(slug, data):
    out = [f'Fill in `{k}`.' for k in ('premise', 'want', 'runner_up') if not str(data.get(k) or '').strip()]
    rungs = [str(r).strip() for r in data.get('ladder') or [] if str(r).strip()]
    if len(rungs) < 7:
        out.append(f'The ladder has {len(rungs)} rungs. It needs seven, each bigger than the last.')
    if len({r.lower() for r in rungs}) < len(rungs):
        out.append('Two rungs are the same.')
    if len(str(data.get('premise') or '').split()) > 35:
        out.append('The premise is longer than one breath. Use 35 words or fewer.')
    world = data.get('world') if isinstance(data.get('world'), dict) else {}
    if _asked(slug).get('world_note') and (not world.get('based_on') or len(world.get('signs') or []) < 3):
        out.append('The creator named a world. Fill in `world` with `based_on` and at least three `signs` people would spot.')
    return out


def _test_script(slug, data):
    lead = story.series()['lead']
    if lead and not any(line.get('who') == lead and str(line.get('say') or '').strip() for line in data.get('lines') or []):
        return [f'{lead} leads every video and has no line in this one. Put {lead} in the middle of the trouble.']
    if _asked(slug).get('creature_note') and not data.get('creatures'):
        return ['The creator asked for creatures or villains and the story has none. Add them to `creatures`.']
    plain = [n for n, c in (data.get('creatures') or {}).items() if not isinstance(c, dict) or not c.get('design')]
    if plain:
        return [f'Give {", ".join(plain)} a `design` name, such as "{re.sub(r"[^a-z0-9]+", "-", plain[0].lower()).strip("-")}". An artist draws it next.']
    import designs
    tests = [name for _, name in designs.needed(data) if str(name).startswith('sample-')]
    if tests:
        return [f'{", ".join(tests)} is a test character. Name a new design that belongs to this world.']
    result = story.verdict(slug)
    if result['state'] == 'unread':
        raise NotYet(result['problems'][0])
    return [] if result['ok'] else result['problems'] + [n for n in [story.repair_note(result)] if n]


def _test_concept(slug, data):
    import creatures
    import designs
    import stage
    import worlds
    out, missing = worlds.crowd_misplaced(data, stage.ROOMS), []
    place = data.get('place') or {}
    if designs.crowd_flaws(data):
        return designs.crowd_flaws(data)
    if place.get('kind') in stage.WORLDS and place.get('crowd') is None:
        out.append('Say who lives in this world: add "crowd": ["design-name", ...] to `place`, or an empty list if nobody does.')
    for who, name in designs.needed(data):
        try:
            if not name:
                out.append(f'{who} has no design.')
            elif designs.load(name) and designs.undrawn(name):
                missing.append(f'{name} ({", ".join(designs.undrawn(name))})')
        except ValueError as error:
            missing.append(f'{name} ({error})')
    out += creatures.voice_flaws(data)
    if missing:
        raise NotYet(' '.join([f'The artist still owes: {"; ".join(missing)}. Files go in src/productions/kit/designs/NAME/.', *out]))
    return out


def _test_model(slug, data):
    import designs
    bad, waiting = [], []
    for who, name in designs.needed(data):
        b, w = designs.state(name) if name else ([f'{who} has no design. Give it a `design` name, then have it drawn and built.'], [])
        bad, waiting = bad + b, waiting + w
    if waiting and not bad:
        raise NotYet(' '.join(waiting[:4]))
    return bad


def _clock(slug, data):
    clock = read_json(story.path(slug).with_suffix('.clock.json'), None)
    return clock if clock and clock.get('script') == story.voice_hash(data) else None


def _test_voice(slug, data):
    clock = _clock(slug, data)
    if not clock:
        raise NotYet(f'No recording matches these words. Run: studio.cmd src/stage.py voice {slug}')
    out = story.check(data, clock)['problems']
    from stories import audio_dir
    made = ROOT / audio_dir(slug) / 'captions.json'
    if not made.is_file() or made.stat().st_mtime < story.path(slug).with_suffix('.clock.json').stat().st_mtime:
        out.append(f'The mix is older than the takes. Run: studio.cmd src/audio.py {slug} --recordings-only')
    return out


def _unseen(data):
    """A creature nobody films is a creature the creator never gets."""
    seen = {n for line in data.get('lines') or [] for n in (line.get('on') or line.get('who'), *(line.get('hit') or {}), *(line.get('react') or {}), *(line.get('move') or {}), *(line.get('appear') or {}))}
    lost = [n for n in data.get('creatures') or {} if n not in seen]
    return [f'{", ".join(lost)} never does anything. Give each creature a line, a hit or a move, or take it out.'] if lost else []


PHYSICAL = ('hit', 'snatch', 'grow')


def _still(data):
    """Comedy action needs things to happen to people, early and often."""
    lane = story.lane(data.get('lane'))
    if 'action' not in (lane['genre'], lane['blend']):
        return []
    at = [start for start, _, line in story.timed(data) if any(line.get(k) for k in PHYSICAL) or line.get('run') and line.get('move')]
    if len(at) < 4:
        return [f'Only {len(at)} lines have a hit, a chase, a grab or a change of size. Comedy action needs at least four.']
    return [] if at[0] <= 15 else [f'The first physical thing happens at {at[0]:.0f} s. Bring one in before 15 s.']


def _test_film(slug, data):
    import stage
    report = read_json(stage.OUT / slug / 'proof.json', None)
    if not report or report.get('source') != stage.source_hash(slug):
        raise NotYet(f'No proof for this version. Run: studio.cmd src/stage.py proof {slug}')
    import slapstick
    plain = []
    if data.get('impact_frames') in ('big', 'all') and len(slapstick.impacts(data, story.timed(data, _clock(slug, data)))) < 2:
        plain = ['The creator turned impact frames on and fewer than two hits have one. ' + (
            'Mark the biggest like this: "hit": {"Name": {"how": "flat", "impact": true}}.' if data['impact_frames'] == 'big' else 'Add another hit at least three seconds from the others.')]
    return report['problems'] + _unseen(data) + _still(data) + _test_model(slug, data) + plain


def _test_scene(slug, data):
    import scene_gate
    import stage
    from stories import get_episode
    local = (load(slug).get('settings') or {}).get('voice_source') not in (None, 'auto', 'elevenlabs')
    if (_clock(slug, data) or {}).get('draft') and not local:
        raise NotYet(f'These are draft voices. Record the real ones first: studio.cmd src/stage.py voice {slug}')
    result = scene_gate.evaluate(get_episode(slug))
    take = result['take']
    if take and result['state'] != 'blocked' and take.get('source') != stage.source_hash(slug):
        raise NotYet(f'The story, a character or the kit changed after this scene was filmed. {_voices_first(slug, data)}Film only what changed: '
                     f"studio.cmd src/scene_gate.py render {slug} --at {take['start']:g} --seconds {take['end'] - take['start']:g}. An identical scene keeps its pass.")
    if result['state'] in ('missing', 'stale', 'waiting'):
        raise NotYet(result['reason'])
    return [] if result['ok'] else [result['reason']]


def _voices_first(slug, data):
    """New words, or a character whose new size changes its voice, are recorded before they are filmed."""
    return '' if _clock(slug, data) else f'Record the changed voices first: studio.cmd src/stage.py voice {slug}, then studio.cmd src/audio.py {slug} --recordings-only. '


def _current(slug, data):
    """The cut, once every cut in review shows the story, characters and kit as they are now. An old one costs no try."""
    import publish
    import stage
    from stories import review_dir
    home, now, old = ROOT / review_dir(slug), stage.source_hash(slug), {}
    made = (read_json(home / 'manifest.json', {}) or {}).get('files') or {}
    for name, extra in (('TikTok.mp4', ''), ('Scored.mp4', ' --scored'), ('YouTube.mp4', ' --aspect 16:9')):
        command, info = f'studio.cmd src/render.py {slug}{extra} --resume --fps {_fps(_asked(slug))}', made.get(name) or {}
        if not (home / name).is_file():
            if name == 'TikTok.mp4':
                raise NotYet(f'No cut yet. Run: {command}')
        elif info.get('source') != now or info.get('sha256') != publish._sha256(home / name):
            old[name] = command
    if old:
        raise NotYet(f"{', '.join(old)} may not show the latest story, characters and kit. {_voices_first(slug, data)}Film only what changed: {' and '.join(old.values())}")
    return home / 'TikTok.mp4'


def _test_render(slug, data):
    import daily_loop
    cut = _current(slug, data)
    return daily_loop.run_quality_gate(episode_id=slug, video_path=cut, require_video=True)['blockers']


def _test_package(slug, data):
    import daily_loop
    bad = [b for b in daily_loop.run_quality_gate(episode_id=slug, video_path=_current(slug, data), require_release=True)['blockers']
           if b.startswith('release')]
    if bad and all('Missing ' in b for b in bad):
        raise NotYet('; '.join(bad))
    return bad


TESTS = {'premise': _test_premise, 'script': _test_script, 'concept': _test_concept, 'model': _test_model, 'voice': _test_voice, 'film': _test_film,
         'scene': _test_scene, 'render': _test_render, 'package': _test_package}


def _minutes(log):
    began = datetime.fromisoformat(log['started_at'])
    return round((_now() - began).total_seconds() / 60, 1)


def finish(slug):
    """Run the stage's own test. A pass moves on. Too many fails stops the run for the creator."""
    run = load(slug)
    if run['state'] in ('finished', 'stuck', 'parked'):
        return run
    stage, _, budget, tries, _ = _info(run)
    log = run['log'].setdefault(stage, {'tries': 0, 'started_at': _now().isoformat()})
    try:
        log['problems'], judged = TESTS[stage](slug, story.load(slug)), True
    except NotYet as error:
        log['problems'], judged = [str(error)], False
    log['minutes'], log['budget'] = _minutes(log), budget
    if log['problems']:
        log['tries'] += judged
        if log['tries'] >= tries:
            run['state'], run['why'] = 'stuck', f'{stage} failed {tries} times: {log["problems"][0]}'
            _beat(run, 'blocked')
        return _save(run)
    log['done_at'] = _now().isoformat()
    at = NAMES.index(stage) + 1
    if at == len(STAGES):
        run['state'] = 'finished'
        _beat(run, 'done')
    else:
        run['stage'], run['state'] = NAMES[at], 'ready'
        _beat(run, 'waiting')
    return _save(run)


def stop(slug, why):
    run = load(slug)
    run['state'], run['why'] = 'stuck', ' '.join(why.split())[:300] or 'No reason given'
    _beat(run, 'blocked')
    return _save(run)


def park(slug):
    """The creator has moved on. It stays on disk, but no agent continues it and no writer is steered by it."""
    run = load(slug)
    run['state'], run['why'] = 'parked', 'Parked by the creator.'
    return _save(run)


def reopen(slug, stage=''):
    """The creator sends a run back to work, at this stage or an earlier one."""
    run = load(slug)
    stage = stage or run['stage']
    if stage not in NAMES:
        raise ValueError(f'Stage must be one of {", ".join(NAMES)}')
    for name in NAMES[NAMES.index(stage):]:
        run['log'].pop(name, None)
    run['stage'], run['state'] = stage, 'ready'
    run.pop('why', None)
    return _save(run)


def _beat(run, status):
    """Show progress in the Review App. A display problem never stops a production."""
    if RUNS != ROOT / 'work' / 'pipeline':
        return
    try:
        import review_studio
        review_studio.emit_heartbeat('Pipeline', _info(run)[1], status, episode=run['slug'], note=run.get('why', ''))
    except Exception:
        pass


def summary(run):
    """Small, display-ready state for the Review App and the terminal."""
    rows = []
    for name, label, budget, tries, _ in STAGES:
        log = run['log'].get(name, {})
        state = ('done' if log.get('done_at') else run['state'] if name == run['stage'] else 'later')
        rows.append({'id': name, 'label': label, 'state': state, 'budget': budget, 'minutes': log.get('minutes'), 'tries': log.get('tries', 0),
                     'problems': log.get('problems', [])})
    return {'slug': run['slug'], 'title': run['title'], 'lane': story.lane(run['lane'])['name'], 'stage': run['stage'], 'state': run['state'],
            'why': run.get('why', ''), 'updated_at': run.get('updated_at', ''), 'stages': rows,
            'minutes': round(sum(r['minutes'] or 0 for r in rows), 1), 'budget': sum(r['budget'] for r in rows)}


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest='cmd', required=True)
    q = sub.add_parser('start')
    q.add_argument('slug'), q.add_argument('--title', default=''), q.add_argument('--lane', choices=story.LANES, default='')
    q.add_argument('--idea', default='')
    for name in ('next', 'done'):
        sub.add_parser(name).add_argument('slug')
    q = sub.add_parser('stuck')
    q.add_argument('slug'), q.add_argument('--why', required=True)
    q = sub.add_parser('reopen')
    q.add_argument('slug'), q.add_argument('--stage', default='')
    sub.add_parser('park').add_argument('slug')
    sub.add_parser('status').add_argument('slug', nargs='?')
    a = p.parse_args(argv)
    try:
        if a.cmd == 'start':
            start_saved(a.slug, a.title or a.slug.replace('-', ' ').title(), a.lane, a.idea)
            print(brief(begin(a.slug)))
        elif a.cmd == 'next':
            run = begin(a.slug)
            print(brief(run) if run['state'] == 'working' else f"{run['slug']} is {run['state']}. {run.get('why', 'The film is in review.')}")
        elif a.cmd == 'done':
            before = load(a.slug)['stage']
            run = finish(a.slug)
            if run['state'] == 'finished':
                print('FINISHED. The film is in review. Stop here.')
            elif run['stage'] != before:
                print(f"PASS {before}. Next: studio.cmd src/pipeline.py next {a.slug}")
            else:
                for line in run['log'][before].get('problems', []):
                    print('FIX  ' + line)
                print(f"STUCK. {run['why']}" if run['state'] == 'stuck' else 'NOT YET')
                return 1
        elif a.cmd == 'stuck':
            print(stop(a.slug, a.why)['why'])
        elif a.cmd == 'park':
            print(f"{park(a.slug)['slug']} is parked")
        elif a.cmd == 'reopen':
            print(f"{a.slug} is back at {reopen(a.slug, a.stage)['stage']}")
        else:
            for run in [load(a.slug)] if a.slug else [r for r in runs() if r['state'] != 'parked']:
                s = summary(run)
                print(f"{s['slug']} ({s['lane']}): {s['stage']}, {s['state']}, {s['minutes']} of {s['budget']} min. {s['why']}")
                for r in s['stages']:
                    print(f"   {r['state']:8} {r['label']:24} {r['minutes'] if r['minutes'] is not None else '-':>6} / {r['budget']} min, {r['tries']} failed")
    except ValueError as error:
        print(error)
        return 1
    return 0


if __name__ == '__main__':
    raise SystemExit(main())

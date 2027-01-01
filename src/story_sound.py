"""Sound for story films: room tone, footsteps, effects and music, all placed from the story file.

A line can carry "sound": "knocks" or {"name": "thud", "at": 0.6} (seconds into the line), or a list of them.
Footsteps, arrivals, alarms and prop landings are added without being asked. Music stops for every turn,
because the quiet is what makes the next word land. A blow holds the picture, and every effect waits with it.
"""
import numpy as np

RATE = 48000
# Root note, tempo and room tone per mood. Comedy moods bounce, danger moods hold back.
BEDS = {'sitcom': (43, 112, 'air'), 'day': (43, 108, 'air'), 'golden': (41, 92, 'air'), 'night': (38, 92, 'wind'),
        'containment': (40, 104, 'hum'), 'alarm': (38, 104, 'hum'), 'neon': (38, 100, 'hum')}


def _t(seconds):
    return np.arange(round(RATE * seconds), dtype=np.float32) / RATE


def _noise(rng, t, lo, hi):
    from soundtrack import _noise as noise
    return noise(rng, t, lo, hi)


def _tone(t, hz, drop):
    return np.sin(2 * np.pi * hz * t) * np.exp(-drop * t)


def step(rng):
    t = _t(.16)
    return _tone(t, 82, 42) + .5 * _noise(rng, t, 300, 2600) * np.exp(-70 * t)


def thud(rng):
    t = _t(.7)
    return np.sin(2 * np.pi * (48 * t + 3 * (1 - np.exp(-22 * t)))) * np.exp(-8 * t) + .3 * _noise(rng, t, 90, 1400) * np.exp(-24 * t)


def pop(rng):
    t = _t(.16)
    return np.sin(2 * np.pi * (420 * t + 900 * t * t * 4)) * np.exp(-26 * t)


def ding(rng):
    t = _t(1.4)
    return _tone(t, 1318, 4) + .5 * _tone(t, 2637, 7) + .25 * _tone(t, 3951, 12)


def knocks(rng):
    out = np.zeros(round(RATE * 1.5), np.float32)
    for at in (0., .34, .68):
        t = _t(.2)
        hit = _tone(t, 168, 30) + .6 * _noise(rng, t, 200, 1500) * np.exp(-60 * t)
        i = round(at * RATE)
        out[i:i + len(hit)] += hit
    return out


def alarm(rng):
    t = _t(2.4)
    hz = np.where((t * 1.7) % 1 < .5, 620., 470.)
    x = np.tanh(2.2 * np.sin(2 * np.pi * np.cumsum(hz) / RATE))
    return (x * np.clip(t / .05, 0, 1) * np.clip((2.4 - t) / .8, 0, 1)).astype(np.float32)


def boom(rng):
    t = _t(2.2)
    return np.sin(2 * np.pi * (34 * t + 4 * (1 - np.exp(-9 * t)))) * np.exp(-2.4 * t) + .5 * _noise(rng, t, 40, 420) * np.exp(-3.4 * t)


def whoosh(rng):
    t = _t(.5)
    return _noise(rng, t, 500, 4200) * np.sin(np.pi * t / .5) ** 2


def rise(rng):
    t = _t(1.6)
    return _noise(rng, t, 700, 6000) * (t / 1.6) ** 3 + .5 * np.sin(2 * np.pi * (160 * t + 130 * t * t)) * (t / 1.6) ** 2


def sting(rng):
    t = _t(1.3)
    return sum(np.sin(2 * np.pi * hz * t + .3 * np.sin(34 * t)) for hz in (233, 247, 349, 494)) * np.exp(-3 * t)


def door(rng):
    t = _t(1.2)
    creak = np.sin(2 * np.pi * np.cumsum(170 + 60 * np.sin(7 * t) + 25 * np.sin(31 * t)) / RATE) * (np.sin(np.pi * t / 1.2) ** 2)
    return creak * .5 + .5 * _noise(rng, t, 200, 1600) * np.exp(-3 * t)


def glass(rng):
    t = _t(.9)
    x = .7 * _noise(rng, t, 2500, 11000) * np.exp(-16 * t)
    for hz in (2210, 3130, 4480, 5320, 6710):
        x += .3 * _tone(t, hz, rng.uniform(6, 16))
    return x


def splat(rng):
    t = _t(.35)
    return _noise(rng, t, 120, 1900) * np.exp(-15 * t) * (1 + .6 * np.sin(120 * t))


def phone(rng):
    t = _t(.9)
    return np.sin(2 * np.pi * 1480 * t) * (np.sin(2 * np.pi * 21 * t) > 0) * np.clip((.9 - t) / .1, 0, 1)


def crowd(rng):
    t = _t(2.2)
    wobble = 1 + .5 * np.sin(11 * t) * np.sin(3.7 * t)
    return _noise(rng, t, 320, 1900) * wobble * np.clip(t / .25, 0, 1) * np.clip((2.2 - t) / .9, 0, 1)


def punch(rng):
    t = _t(.45)
    return np.tanh(2.5 * np.sin(2 * np.pi * (62 * t + 5 * (1 - np.exp(-34 * t))))) * np.exp(-12 * t) + .9 * _noise(rng, t, 700, 5200) * np.exp(-46 * t)


def bonk(rng):
    t = _t(.4)
    return np.sin(2 * np.pi * (430 * t + 6 * (1 - np.exp(-20 * t)))) * np.exp(-14 * t) + .5 * _tone(t, 980, 24) + .3 * _noise(rng, t, 300, 2400) * np.exp(-60 * t)


def boing(rng):
    t = _t(.7)
    return np.sin(2 * np.pi * np.cumsum(190 + 190 * t + 46 * np.exp(-3 * t) * np.sin(2 * np.pi * 15 * t)) / RATE) * np.exp(-5 * t)


def squish(rng):
    t = _t(.5)
    return np.sin(2 * np.pi * np.cumsum(90 + 520 * np.exp(-9 * t)) / RATE) * np.exp(-8 * t) + .6 * _noise(rng, t, 150, 1700) * np.exp(-16 * t)


def whistle(rng):
    t = _t(.85)
    return np.sin(2 * np.pi * np.cumsum(620 + 1500 * (t / .85) ** 1.4 + 18 * np.sin(2 * np.pi * 9 * t)) / RATE) * np.clip(t / .04, 0, 1) * np.clip((.85 - t) / .15, 0, 1)


def twinkle(rng):
    t = _t(.9)
    return _tone(t, 2093, 6) + .6 * _tone(t, 3136, 8) + .4 * np.roll(_tone(t, 4186, 9), round(.07 * RATE)) * (t > .07)


def coin(rng):
    t = _t(.55)
    return np.where(t < .07, np.sin(2 * np.pi * 1100 * t), np.sin(2 * np.pi * 1650 * t)) * np.exp(-6 * np.maximum(0, t - .07)) * np.clip((.55 - t) / .05, 0, 1)


def levelup(rng):
    out = np.zeros(round(RATE * 1.1), np.float32)
    for i, hz in enumerate((523, 659, 784, 1047)):
        t, k = _t(.6 if i == 3 else .25), round(i * .09 * RATE)
        out[k:k + len(t)] += np.tanh(1.6 * np.sin(2 * np.pi * hz * t)) * np.exp(-(4 if i == 3 else 9) * t)
    return out


def charge(rng):
    t = _t(1.5)
    return (np.sin(2 * np.pi * np.cumsum(70 + 150 * (t / 1.5) ** 2) / RATE) * .8 + .8 * _noise(rng, t, 300, 3800) * (.6 + .4 * np.sin(2 * np.pi * 19 * t))) * np.clip(t / .12, 0, 1) * np.clip((1.5 - t) / .6, 0, 1)


def stomp(rng):
    t = _t(.45)
    return np.sin(2 * np.pi * (40 * t + 3 * (1 - np.exp(-26 * t)))) * np.exp(-9 * t) + .35 * _noise(rng, t, 60, 700) * np.exp(-20 * t)


def _throat(rng, span, hz, rough, lo, hi):
    """A buzzing voice box pushed through a mouth that opens and closes."""
    t = _t(span)
    u = t / span
    wobble = np.cumsum(hz * (1 + .25 * np.sin(np.pi * u)) * (1 + rough * _noise(rng, t, 8, 40))) / RATE
    buzz = np.tanh(3 * np.sin(2 * np.pi * wobble) + 1.2 * np.sin(4 * np.pi * wobble + .6))
    return (buzz * (.55 + .45 * np.sin(2 * np.pi * 23 * t)) + 1.1 * _noise(rng, t, lo, hi)) * np.clip(t / .07, 0, 1) * np.clip((span - t) / (.45 * span), 0, 1)


def roar(rng):
    return _throat(rng, 1.5, 78, .5, 180, 2300)


def growl(rng):
    return _throat(rng, 1.1, 52, .3, 90, 900)


def clang(rng):
    t = _t(.9)
    return sum(a * _tone(t, hz, d) for hz, a, d in ((1180, 1., 6), (1873, .7, 8), (2790, .5, 11), (4105, .35, 15))) + .5 * _noise(rng, t, 2000, 9000) * np.exp(-60 * t)


# name: (maker, loudest 40 ms in dB)
SOUNDS = {'step': (step, -31), 'thud': (thud, -18), 'pop': (pop, -25), 'ding': (ding, -25), 'knocks': (knocks, -18), 'alarm': (alarm, -27),
          'boom': (boom, -14), 'whoosh': (whoosh, -26), 'rise': (rise, -25), 'sting': (sting, -22), 'door': (door, -24), 'glass': (glass, -20),
          'splat': (splat, -20), 'phone': (phone, -27), 'crowd': (crowd, -25),
          'punch': (punch, -15), 'bonk': (bonk, -18), 'boing': (boing, -23), 'squish': (squish, -19), 'whistle': (whistle, -25), 'twinkle': (twinkle, -27),
          'coin': (coin, -26), 'levelup': (levelup, -24), 'charge': (charge, -22),
          'stomp': (stomp, -21), 'roar': (roar, -17), 'growl': (growl, -22), 'clang': (clang, -21)}


def asked(line):
    """The line's own sounds as (name, seconds into the line)."""
    got = line.get('sound') or []
    for one in got if isinstance(got, list) else [got]:
        yield (one, 0.) if isinstance(one, str) else (one.get('name'), float(one.get('at', 0)))


def cues(story, rows):
    """Every effect in the film as (seconds, name, pan)."""
    from math import hypot
    import creatures
    import slapstick
    import stage
    out, mood = [], story.get('mood')
    where = {n: tuple((*m, 0)[:3]) for n, m in (story.get('cast') or {}).items()}
    where.update({n: tuple((*c['at'], 0)[:3]) for n, c in (story.get('creatures') or {}).items()})
    heavy = {n for n, c in (story.get('creatures') or {}).items() if float(creatures.full(c).get('size', 1.8)) >= 2.3}
    sizes = {p.get('name'): float(p.get('size', 1)) for p in story.get('props') or []}
    blows, stops = slapstick.impacts(story, rows), slapstick.stops(story, rows)
    for at in blows:
        out.append((at, 'boom', 0.))
    for start, end, line in rows:
        for name, to in (line.get('move') or {}).items():
            if name not in where:
                continue
            a, b = where[name], tuple((*to, where[name][2])[:3])
            far = hypot(b[0] - a[0], b[1] - a[1])
            span = stage.walk_time(end - start - .05, far, bool(line.get('run')))
            n = max(1, round(far / (.7 if name in heavy else .29)))
            out += [(start + span * (i + .6) / n, 'stomp' if name in heavy else 'step', max(-.7, min(.7, (a[0] + (b[0] - a[0]) * i / n) / 3))) for i in range(n)]
            where[name] = b
        for item, at in (line.get('put') or {}).items():
            # Below the floor means the prop vanished.
            out.append((start, 'pop' if at[2] < -1 or sizes.get(item, 1) < 1.4 else 'thud', max(-.7, min(.7, at[0] / 3))))
        if line.get('door'):
            out += {'bang': [(start + b, 'thud', -.5) for b in stage.BANGS], 'slam': [(start + .12, 'door', -.5), (start + .14, 'thud', -.5)]}.get(
                line['door'], [(start, 'door', -.5)])
        if line.get('snatch'):
            out.append((end - float(line.get('hold', .2)) + .1, 'whoosh', -.3))      # lands as the feet leave the floor
        now = line.get('mood', mood)
        if now == 'alarm' and mood != 'alarm':
            out += [(start, 'alarm', 0.), (start, 'boom', 0.)]
        mood = now
        out += [(at, name, 0.) for at, name in slapstick.sounds(line, start, end)]
        out += [(start + at, name, 0.) for name, at in asked(line)]
    return sorted((slapstick.shown(at, blows, stops), name, pan) for at, name, pan in out)


def rests(rows):
    """Music drops away just before a turn and comes back after the line has landed."""
    return tuple((max(.2, start - .35), min(end, start + 2.4), .06) for start, end, line in rows if line.get('turn') and start > 1)


def mark(story, clock):
    """Fingerprint of everything here that reaches the mix, kept beside it. A different one means the film needs a new mix."""
    import story as words
    from review_store import digest
    rows = words.timed(story, clock)
    return digest([story.get('mood'), cues(story, rows), rests(rows)])


def _bed(bus, rng, mood):
    t = _t(len(bus) / RATE)[:len(bus)]
    tone = BEDS.get(mood, BEDS['sitcom'])[2]
    if tone == 'hum':
        x = .5 * np.sin(2 * np.pi * 60 * t) + .3 * np.sin(2 * np.pi * 120.3 * t) + .5 * _noise(rng, t, 90, 700)
    else:
        x = _noise(rng, t, 120, 900 if tone == 'air' else 520) * (1 if tone == 'air' else .7 + .3 * np.sin(.5 * t))
    bus += (x * 10 ** (-46 / 20))[:, None]


def spec(story, rows):
    """A SoundSpec for the shared mixer."""
    from soundtrack import SoundSpec, _lute, _place
    root, tempo, _ = BEDS.get(story.get('mood'), BEDS['sitcom'])
    plan = cues(story, rows)

    def foley(bus, rng):
        _bed(bus, rng, story.get('mood'))
        for at, name, pan in plan:
            make, db = SOUNDS[name]
            _place(bus, at, np.asarray(make(rng), np.float32), db + (rng.uniform(-2, 1) if name == 'step' else 0), pan)

    def bar(shift, chord, hook):
        return root + shift - 4, tuple(root + shift + 12 + c for c in chord), tuple((b, root + shift + 24 + n) for b, n in hook)
    # A sneaking minor walk: plucked, off the beat, with room for people to talk over it.
    return SoundSpec(
        changes=(bar(0, (0, 3, 7, 10), ((0, 0), (1.5, 3), (2.5, 7), (3.5, 6))), bar(5, (0, 3, 7, 10), ((.5, 3), (1.5, 0), (3, 3))),
                 bar(-2, (0, 4, 7, 10), ((0, 4), (1.5, 7), (2.5, 4), (3.5, 2))), bar(-5, (0, 4, 7, 10), ((.5, 7), (2, 4), (3, 1)))),
        lead=_lute, foley=foley, cuts=rests(rows), ghosts=(), room_decay=.9, beat_seconds=60 / tempo)

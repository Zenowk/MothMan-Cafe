"""Sound for story films: room tone, footsteps, effects and music, all placed from the story file.

A line can carry "sound": "knocks" or {"name": "thud", "at": 0.6} (seconds into the line), or a list of them.
Footsteps, arrivals, alarms and prop landings are added without being asked. Music stops for every turn and drops before punchlines and blows, because the quiet is what makes the next beat land. A blow holds the picture, and every effect waits with it.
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


def _env(t, attack, decay):
    return np.clip(t / max(attack, 1e-4), 0, 1) * np.exp(-decay * t)


def _sweep(t, f0, f1, drop):
    return 2 * np.pi * (f1 * t + (f0 - f1) * (1 - np.exp(-drop * t)) / drop)


def _add(out, at, wave, gain=1.):
    i = round(at * RATE)
    n = min(len(wave), len(out) - i)
    if n > 0:
        out[i:i + n] += wave[:n] * gain


def step(rng):
    t = _t(.16)
    return _tone(t, 86, 40) * np.clip(t / .003, 0, 1) + .65 * _noise(rng, t, 280, 3200) * _env(t, .002, 62)


def thud(rng):
    out = np.zeros(round(RATE * .75), np.float32)
    t = _t(.75)
    body = np.tanh(1.8 * np.sin(_sweep(t, 88, 38, 18))) * _env(t, .004, 7.5)
    knock = np.sin(_sweep(t, 190, 74, 28)) * _env(t, .002, 24)
    slap = _noise(rng, t, 450, 3600) * _env(t, .002, 52) + .45 * _noise(rng, t, 90, 900) * _env(t, .004, 16)
    out += body + .45 * knock + .55 * slap
    b = _t(.22)
    _add(out, .13, np.sin(_sweep(b, 72, 42, 22)) * _env(b, .004, 18) + .35 * _noise(rng, b, 180, 1800) * _env(b, .003, 38), .32)
    return out


def pop(rng):
    t = _t(.18)
    chirp = np.sin(_sweep(t, 280, 880, 36)) * _env(t, .002, 24)
    click = _noise(rng, t, 1400, 6200) * _env(t, .001, 110)
    return chirp + .45 * click


def ding(rng):
    t = _t(1.4)
    return (_tone(t, 1318, 4) + .5 * _tone(t, 2637, 7) + .25 * _tone(t, 3951, 12)) * np.clip(t / .002, 0, 1) + .18 * _noise(rng, t, 2800, 9000) * _env(t, .001, 95)


def knocks(rng):
    out = np.zeros(round(RATE * 1.5), np.float32)
    for at in (0., .34, .68):
        t = _t(.22)
        hit = np.sin(_sweep(t, 210, 135, 34)) * _env(t, .002, 28) + .45 * _tone(t, 420, 44) + .65 * _noise(rng, t, 320, 2600) * _env(t, .001, 64)
        _add(out, at, hit)
    return out


def alarm(rng):
    t = _t(2.4)
    hz = np.where((t * 1.7) % 1 < .5, 620., 470.)
    x = np.tanh(2.2 * np.sin(2 * np.pi * np.cumsum(hz) / RATE))
    return (x * np.clip(t / .05, 0, 1) * np.clip((2.4 - t) / .8, 0, 1)).astype(np.float32)


def boom(rng):
    t = _t(2.2)
    sub = np.sin(_sweep(t, 56, 26, 7)) * _env(t, .005, 1.9)
    punch_mid = np.tanh(2.2 * np.sin(_sweep(t, 150, 42, 12))) * _env(t, .003, 5.2)
    crack = _noise(rng, t, 1200, 7600) * _env(t, .002, 28)
    rumble = _noise(rng, t, 35, 320) * _env(t, .012, 2.3) + .38 * _noise(rng, t, 380, 2400) * _env(t, .018, 6.2)
    return (sub + .75 * punch_mid + .65 * crack + .6 * rumble) * np.clip((2.2 - t) / .18, 0, 1)


def whoosh(rng):
    t = _t(.52)
    u = t / .52
    shape = np.sin(np.pi * np.power(u, .8)) ** 2.2
    air_body = _noise(rng, t, 140, 950) * shape
    whip = _noise(rng, t, 1100, 5200) * (np.sin(np.pi * np.power(u, .72)) ** 2.6)
    doppler = np.sin(2 * np.pi * np.cumsum(130 + 300 * np.sin(np.pi * u) ** 1.4) / RATE) * shape
    return .75 * air_body + .8 * whip + .32 * doppler


def rise(rng):
    t = _t(1.6)
    u = t / 1.6
    return _noise(rng, t, 700, 6200) * u ** 3 + .65 * np.tanh(1.5 * np.sin(2 * np.pi * (150 * t + 145 * t * t))) * u ** 2


def sting(rng):
    t = _t(1.35)
    hit = np.sin(_sweep(t, 78, 44, 16)) * _env(t, .003, 5.5)
    chord = sum(a * np.sin(2 * np.pi * hz * t + .28 * np.sin(32 * t)) for hz, a in ((233, 1.), (247, .95), (330, .8), (466, .75), (698, .5)))
    brass = np.tanh(1.9 * chord) * _env(t, .006, 2.7)
    bite = _noise(rng, t, 1200, 6400) * _env(t, .002, 26)
    return .85 * hit + brass + .55 * bite


def door(rng):
    t = _t(1.2)
    creak = np.sin(2 * np.pi * np.cumsum(170 + 60 * np.sin(7 * t) + 25 * np.sin(31 * t)) / RATE) * (np.sin(np.pi * t / 1.2) ** 2)
    return creak * .55 + .55 * _noise(rng, t, 200, 2200) * _env(t, .01, 3.2)


def glass(rng):
    t = _t(.9)
    x = .85 * _noise(rng, t, 2400, 11000) * _env(t, .001, 16)
    for hz in (2210, 3130, 4480, 5320, 6710):
        x += .32 * _tone(t, hz, rng.uniform(6, 16)) * np.clip(t / .002, 0, 1)
    return x


def splat(rng):
    out = np.zeros(round(RATE * .42), np.float32)
    t = _t(.42)
    slap = _noise(rng, t, 900, 5200) * _env(t, .002, 54)
    bubble = np.sin(_sweep(t, 420, 85, 19)) * _env(t, .003, 14)
    wet = _noise(rng, t, 140, 1900) * _env(t, .004, 13) * (1 + .65 * np.sin(110 * t))
    out += .75 * slap + .65 * bubble + .8 * wet
    b = _t(.12)
    _add(out, .09, _noise(rng, b, 300, 2400) * _env(b, .003, 32), .4)
    return out


def phone(rng):
    t = _t(.9)
    return np.sin(2 * np.pi * 1480 * t) * (np.sin(2 * np.pi * 21 * t) > 0) * np.clip((.9 - t) / .1, 0, 1)


def crowd(rng):
    t = _t(2.2)
    env = np.clip(t / .14, 0, 1) * np.clip((2.2 - t) / .75, 0, 1)
    low = _noise(rng, t, 260, 680) * (1 + .4 * np.sin(9.5 * t) * np.sin(3.1 * t))
    mid = _noise(rng, t, 700, 1650) * (1 + .55 * np.sin(13.2 * t + .7) * np.sin(4.3 * t))
    air = _noise(rng, t, 1800, 3900) * (1 + .45 * np.sin(17.1 * t + 1.4))
    return (.7 * low + .85 * mid + .45 * air) * env


def punch(rng):
    t = _t(.55)
    crack = _noise(rng, t, 1400, 6800) * _env(t, .002, 68) + .45 * _tone(t, 1950, 110) * np.clip(t / .001, 0, 1)
    body = np.tanh(2.4 * np.sin(_sweep(t, 260, 78, 28))) * _env(t, .003, 12.5) + .55 * _noise(rng, t, 240, 1300) * _env(t, .003, 32)
    sub = np.sin(_sweep(t, 95, 36, 12)) * _env(t, .006, 5.2)
    return .95 * crack + body + .9 * sub


def bonk(rng):
    t = _t(.45)
    hz = 340 + 220 * np.exp(-16 * t) * np.sin(np.pi * np.clip(t / .09, 0, 1)) + 120 * (1 - np.exp(-20 * t))
    hollow = np.sin(2 * np.pi * np.cumsum(hz) / RATE) * _env(t, .002, 11)
    wood = .52 * _tone(t, 980, 22) * np.clip(t / .002, 0, 1) + .45 * np.sin(_sweep(t, 165, 88, 30)) * _env(t, .002, 26)
    tap = .55 * _noise(rng, t, 900, 4500) * _env(t, .001, 82)
    return hollow + wood + tap


def boing(rng):
    t = _t(.75)
    phase = 2 * np.pi * np.cumsum(170 + 220 * t + 58 * np.exp(-3.2 * t) * np.sin(2 * np.pi * 16 * t)) / RATE
    spring = (np.sin(phase) + .42 * np.sin(2 * phase) + .18 * np.sin(3 * phase)) * _env(t, .003, 4.6)
    pluck = .4 * _noise(rng, t, 600, 3500) * _env(t, .001, 65)
    return spring + pluck


def squish(rng):
    t = _t(.52)
    phase = 2 * np.pi * np.cumsum(110 + 470 * np.exp(-10 * t) + 60 * np.clip(t / .4, 0, 1)) / RATE
    rubber = np.tanh(1.6 * np.sin(phase)) * _env(t, .003, 7.5)
    wet = .7 * _noise(rng, t, 220, 2500) * _env(t, .003, 15) * (1 + .45 * np.sin(85 * t))
    return rubber + wet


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
    t = _t(.5)
    sub = np.tanh(1.6 * np.sin(_sweep(t, 72, 32, 20))) * _env(t, .004, 7.5)
    grit = .5 * _noise(rng, t, 300, 2400) * _env(t, .002, 38) + .45 * _noise(rng, t, 45, 360) * _env(t, .005, 11)
    return sub + grit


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
    t = _t(.95)
    body = .45 * np.sin(_sweep(t, 210, 165, 18)) * _env(t, .002, 14)
    bell = sum(a * _tone(t, hz, d) for hz, a, d in ((920, .85, 5.5), (1480, .75, 7), (2310, .6, 9), (3490, .42, 12), (4820, .3, 15))) * np.clip(t / .002, 0, 1)
    strike = .7 * _noise(rng, t, 2200, 9500) * _env(t, .001, 75)
    return body + bell + strike


# name: (maker, loudest 40 ms in dB). Impacts sit +5 to +8 dB over speech RMS (~-17 dBFS); accents match speech.
SOUNDS = {'step': (step, -27), 'thud': (thud, -13), 'pop': (pop, -19), 'ding': (ding, -19), 'knocks': (knocks, -14), 'alarm': (alarm, -20),
          'boom': (boom, -9), 'whoosh': (whoosh, -19), 'rise': (rise, -18), 'sting': (sting, -15), 'door': (door, -18), 'glass': (glass, -14),
          'splat': (splat, -14), 'phone': (phone, -21), 'crowd': (crowd, -19),
          'punch': (punch, -10), 'bonk': (bonk, -13), 'boing': (boing, -17), 'squish': (squish, -14), 'whistle': (whistle, -19), 'twinkle': (twinkle, -21),
          'coin': (coin, -20), 'levelup': (levelup, -19), 'charge': (charge, -18),
          'stomp': (stomp, -15), 'roar': (roar, -12), 'growl': (growl, -17), 'clang': (clang, -14)}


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
    return tuple((max(.2, start - .35), min(end, start + 2.4), .015) for start, end, line in rows if line.get('turn') and start > 1)


def drops(story, rows):
    """Short silence drops before punchlines (0.30 s hard cut) and impacts (0.16 s pre-dip)."""
    import slapstick
    blows, stops = slapstick.impacts(story, rows), slapstick.stops(story, rows)
    out = []
    for start, end, line in rows:
        if line.get('laugh') and not line.get('turn') and start > 1:
            out.append((max(.2, start - .30), min(end, start + .12), .0))
        for what in (line.get('hit') or {}).values():
            at = slapstick.shown(slapstick.moment(line, start, end, slapstick.spec(what)), blows, stops)
            if at > .5:
                out.append((max(.2, at - .16), at, .02))
    return tuple(sorted(out))


def mark(story, clock):
    """Fingerprint of everything here that reaches the mix, kept beside it. A different one means the film needs a new mix."""
    import story as words
    from review_store import digest
    rows = words.timed(story, clock)
    return digest([story.get('mood'), cues(story, rows), rests(rows), drops(story, rows)])


def _bed(bus, rng, mood, cuts=()):
    t = _t(len(bus) / RATE)[:len(bus)]
    tone = BEDS.get(mood, BEDS['sitcom'])[2]
    if tone == 'hum':
        x = .5 * np.sin(2 * np.pi * 60 * t) + .3 * np.sin(2 * np.pi * 120.3 * t) + .5 * _noise(rng, t, 90, 700)
    else:
        x = _noise(rng, t, 120, 900 if tone == 'air' else 520) * (1 if tone == 'air' else .7 + .3 * np.sin(.5 * t))
    bed = (x * 10 ** (-48 / 20))[:, None]
    for start, end, gain in cuts:
        a, b = round(start * RATE), round(min(end, len(bus) / RATE) * RATE)
        if b > a:
            bed[a:b] *= gain
    bus += bed


def spec(story, rows):
    """A SoundSpec for the shared mixer."""
    from soundtrack import SoundSpec, _lute, _place
    root, tempo, _ = BEDS.get(story.get('mood'), BEDS['sitcom'])
    plan = cues(story, rows)
    cuts = tuple(sorted((*rests(rows), *drops(story, rows))))

    def foley(bus, rng):
        _bed(bus, rng, story.get('mood'), cuts)
        for at, name, pan in plan:
            make, db = SOUNDS[name]
            _place(bus, at, np.asarray(make(rng), np.float32), db + (rng.uniform(-2, 1) if name == 'step' else 0), pan)

    def bar(shift, chord, hook):
        return root + shift - 4, tuple(root + shift + 12 + c for c in chord), tuple((b, root + shift + 24 + n) for b, n in hook)
    # A sneaking minor walk: plucked, off the beat, with room for people to talk over it.
    return SoundSpec(
        changes=(bar(0, (0, 3, 7, 10), ((0, 0), (1.5, 3), (2.5, 7), (3.5, 6))), bar(5, (0, 3, 7, 10), ((.5, 3), (1.5, 0), (3, 3))),
                 bar(-2, (0, 4, 7, 10), ((0, 4), (1.5, 7), (2.5, 4), (3.5, 2))), bar(-5, (0, 4, 7, 10), ((.5, 7), (2, 4), (3, 1)))),
        lead=_lute, foley=foley, cuts=cuts, ghosts=(), room_decay=.9, beat_seconds=60 / tempo)

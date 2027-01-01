"""Synthesize instrumental beds and mix dialogue, foley and music."""
from dataclasses import dataclass
from math import ceil, sqrt, tau
from pathlib import Path
from typing import Callable

import numpy as np
from scipy import signal
from scipy.ndimage import gaussian_filter1d

from stories import get_episode

RATE = 48000


def _time(seconds):
    return np.arange(round(RATE * seconds), dtype=np.float32) / RATE


def _filter(x, cut, kind='bandpass'):
    sos = signal.butter(2, cut, btype=kind, fs=RATE, output='sos')
    return signal.sosfilt(sos, x).astype(np.float32)


def _noise(rng, t, lo, hi):
    x = _filter(rng.standard_normal(len(t), dtype=np.float32), (lo, hi))
    x /= np.sqrt(np.mean(x * x))
    return x


def _fade(x, attack, release):
    a, b = round(attack * RATE), round(release * RATE)
    x[:a] *= np.linspace(0, 1, a, dtype=np.float32)
    x[-b:] *= np.linspace(1, 0, b, dtype=np.float32)
    return x


def _place(bus, start, x, db, pan=0):
    # Set level by the loudest 40 ms, independently of the length of the tail.
    pos = round(start * RATE)
    n = min(len(x), len(bus) - pos)
    if n <= 0:
        return
    step = round(.04 * RATE)
    power = np.add.reduceat(x * x, np.arange(0, len(x), step)) / step
    gain = 10 ** (db / 20) / sqrt(power.max())
    bus[pos:pos + n, 0] += x[:n] * (gain * sqrt(1 - pan))
    bus[pos:pos + n, 1] += x[:n] * (gain * sqrt(1 + pan))


def _room(bus, dry, rng, decay, send):
    # Independent early reflections and diffuse tails with faster HF absorption.
    t = _time(decay)
    for channel in range(2):
        ir = (_noise(rng, t, 190, 4200) * np.exp(-8 * t / decay)
              + _noise(rng, t, 140, 1300) * np.exp(-5.4 * t / decay))
        ir *= np.clip((t - .021) / .023, 0, 1)
        ir /= np.linalg.norm(ir)
        for delay, gain in ((.016, .53), (.034, -.41), (.056, .32), (.087, .21)):
            ir[round((delay + rng.uniform(-.004, .004)) * RATE)] += gain
        wet = signal.oaconvolve(dry, ir * send)
        n = min(len(wet), len(bus))
        bus[:n, channel] += wet[:n]


def _hz(note):
    return 440 * 2 ** ((note - 69) / 12)


def _keys(note, length):
    # Soft electric piano: a struck tine that settles into a slightly flat reed.
    t = _time(length)
    phase = tau * _hz(note) * t + .105 * np.sin(10.3 * t)
    x = np.sin(phase + .76 * np.exp(-4.8 * t) * np.sin(2.001 * phase))
    x += .48 * np.sin(.9982 * phase) + .18 * np.sin(2 * phase) * np.exp(-1.4 * t)
    x *= np.exp(-.68 * t) * (1 + .085 * np.sin(22 * t))
    return _fade(x, .009, .62)


def _bass(note, seconds):
    t = _time(seconds)
    phase = tau * _hz(note) * t - .19 * np.exp(-34 * t)
    x = np.sin(phase) + .55 * np.sin(2 * phase) + .23 * np.sin(3 * phase)
    x += np.exp(-16 * t) * (.22 * np.sin(4 * phase) + .16 * np.sin(7 * phase))
    return _fade(np.tanh(1.24 * x) * np.exp(-.99 * t), .012, .105)


def _box(rng, freq):
    # Steel tine, separate flexural modes and a wooden escapement tick.
    t = _time(2.2)
    x = .29 * _noise(rng, t, 690, 6300) * np.exp(-165 * t)
    for ratio, gain, damping in ((1, 1, 2.9), (2.002, .22, 6), (2.76, .28, 13), (5.39, .15, 24)):
        x += gain * np.sin(tau * freq * ratio * t) * np.exp(-damping * t)
    return _fade(x, .001, .07)


def _lute(rng, freq):
    t = _time(1.48)
    phase = tau * freq * t - .48 * np.exp(-17 * t)
    x = .28 * _noise(rng, t, 340, 3900) * np.exp(-85 * t)
    for h in range(1, 9):
        x += np.sin((h + .00019 * h ** 3) * phase) * np.sin(.81 * h) / h * np.exp(-(2 + .91 * h) * t)
    return _fade(x, .002, .1)


def _flute(rng, freq):
    t = _time(1.26)
    phase = tau * freq * t + 1.1 * np.exp(-21 * t) + .33 * t * np.sin(32 * t)
    x = np.sin(phase) + .17 * np.sin(2 * phase) + .08 * np.sin(3 * phase)
    x += _noise(rng, t, 1250, 4700) * (.058 + .27 * np.exp(-14 * t))
    return _fade(x * np.exp(-.63 * t), .11, .38)


def _synth(rng, freq):
    # Twin oscillators glide up together; the bright pulse softens into a pad.
    t = _time(1.86)
    phase = tau * freq * t + 1.8 * np.exp(-34 * t)
    drift = rng.uniform(0, tau) + .29 * np.sin(26 * t)
    x = np.sin(phase) + .63 * np.sin(1.003 * phase + drift)
    x += (.4 * np.sin(2 * phase) + .28 * np.sin(3 * phase)) * np.exp(-3.7 * t)
    return _fade(x * np.exp(-1.85 * t), .026, .36)


def _kit(rng):
    t = _time(.5)
    phase = tau * (54 * t - 1.62 * np.exp(-40 * t))
    kick = np.sin(phase) + .42 * np.sin(2 * phase) + .24 * np.sin(3 * phase)
    kick += .14 * _noise(rng, t, 270, 2300) * np.exp(-79 * t)
    rim = np.sin(tau * 207 * t) + .46 * np.sin(tau * 428 * t)
    rim += .41 * np.sin(tau * 1230 * t) * np.exp(-95 * t)
    rim *= np.exp(-28 * t)
    for delay in (0, .012, .023):
        rim += .42 * _noise(rng, t, 950, 6300) * np.exp(-22 * abs(t - delay))
    hat = _noise(rng, t, 5300, 12100)
    return (_fade(kick * np.exp(-9 * t), .002, .08), _fade(rim, .001, .05),
            _fade(hat * np.exp(-52 * t), .002, .02), _fade(hat * np.exp(-17 * t), .005, .08))


@dataclass(frozen=True)
class SoundSpec:
    """Each bar in changes holds a MIDI root, chord notes and (beat, pitch) pairs."""
    changes: tuple
    lead: Callable
    foley: Callable[[np.ndarray, np.random.Generator], None] | None
    cuts: tuple[tuple[float, float, float], ...]
    ghosts: tuple[tuple[float, float], ...]
    room_decay: float = 1.5
    pickup_bar3: int = 7
    reverse_bars_from: int | None = None
    reverse_swells: tuple[tuple[float, int], ...] = ()
    alt_lead: tuple[Callable, Callable[[int, int], bool]] | None = None
    octave_drop_phrase: int | None = None
    voice_lowpass_from: float | None = None
    beat_seconds: float = 60 / 90
    dry: bool = False
    instrumental: Callable | None = None


def standard_score(foley: Callable[[np.ndarray, np.random.Generator], None] | None = None) -> SoundSpec:
    """Build a neutral four-bar bed. Optional foley(bus, rng) adds to the stereo bus in place."""
    return SoundSpec(
        changes=(
            (36, (52, 55, 59, 62), ((0, 67), (2, 71))),
            (41, (53, 57, 60, 64), ((0, 69), (2, 67))),
            (38, (53, 57, 60, 62), ((0, 65), (2, 69))),
            (43, (53, 55, 59, 62), ((0, 67), (2, 62))),
        ),
        lead=_synth,
        foley=foley,
        cuts=(),
        ghosts=(),
    )


def _score(spec: SoundSpec, duration: float, rng):
    length = int(duration * RATE)
    beat_seconds = spec.beat_seconds
    bars = ceil(duration / (4 * beat_seconds))
    bus = np.zeros((length, 2), np.float32)
    changes, lead = spec.changes, spec.lead
    keys = {n: _keys(n, 3.25) for n in {note for _, chord, _ in changes for note in chord}}
    stabs = {n: _keys(n, 1) for n in {note for _, chord, _ in changes for note in chord[2:]}}
    for bar in range(bars):
        phrase = bar // 4
        start = bar * 4 * beat_seconds
        root, chord, hook = changes[bar % 4]
        for i, note in enumerate(chord):
            pan = (-.42, .32, -.23, .51)[i]
            _place(bus, start + i * .017, keys[note], -25 - i * .6, pan)
            if i >= 2 and phrase not in (1, 3):
                _place(bus, start + 2.56 * beat_seconds + i * .012, stabs[note], -30, -pan)
        pitches = [note for _, note in hook]
        if spec.reverse_bars_from is not None and bar >= spec.reverse_bars_from:
            pitches.reverse()
        for i, ((beat, _), note) in enumerate(zip(hook, pitches)):
            if phrase in (1, 3) and i % 2:
                continue
            if phrase == 2 and i == 3:
                note = root + 36
            play = spec.alt_lead[0] if spec.alt_lead and spec.alt_lead[1](phrase, i) else lead
            if spec.octave_drop_phrase is not None and phrase == spec.octave_drop_phrase:
                note -= 12
            x = play(rng, _hz(note))
            at = start + beat * beat_seconds + .013
            pan = -.26 if bar % 2 else .31
            _place(bus, at, x, -22 - i % 2 * 2, pan)
            if at + .75 * beat_seconds < duration:
                _place(bus, at + .75 * beat_seconds, x, -35, -pan * 2)
    for end, note in spec.reverse_swells:
        _place(bus, end - 2.2, lead(rng, _hz(note))[::-1], -30, -.46)
    _room(bus, bus.mean(axis=1), rng, 1.75, .095)

    kick, rim, hat, open_hat = _kit(rng)
    for bar in range(bars):
        start = bar * 4 * beat_seconds
        root = changes[bar % 4][0]
        pickup = 12 if bar % 4 != 3 else spec.pickup_bar3
        for beat, interval, length_beats, db in ((0, 0, 1.34, -20), (1.56, 7, .38, -24),
                                                 (2, 0, .92, -21), (3.56, pickup, .41, -25)):
            _place(bus, start + beat * beat_seconds + .017, _bass(root + interval, length_beats * beat_seconds), db)
        for beat in ((0, 1.56, 2.56) if bar % 2 else (0, 2, 2.78)):
            _place(bus, start + beat * beat_seconds, kick, -19 if beat == 0 else -22)
        for beat in (1, 3):
            _place(bus, start + beat * beat_seconds + .029, rim, -24.5, -.08)
        if bar % 4 == 3:
            _place(bus, start + 3.78 * beat_seconds, rim, -33, .19)
        for beat in range(4):
            at = start + beat * beat_seconds
            _place(bus, at, hat, -34.5, .21)
            _place(bus, at + .56 * beat_seconds, open_hat if beat == 3 else hat, -30.5, -.29)

    for start, end, gain in spec.cuts:
        a, b = round(start * RATE), round(min(end, duration) * RATE)
        if b <= a:
            continue
        n = min(a, 4800)
        bus[a - n:a] *= np.linspace(1, gain, n, dtype=np.float32)[:, None]
        bus[a:b] *= gain
        n = min(length - b, 9600)
        bus[b:b + n] *= np.linspace(gain, 1, 9600, dtype=np.float32)[:n, None]
    return bus


SOUND_SPECS: dict[str, SoundSpec] = {}
if (Path(__file__).with_name('productions') / 'scores.py').is_file():
    from productions.scores import build_scores

    SOUND_SPECS.update(build_scores())


def _spec(ep):
    """Hand-written scores win. A story file brings its own sound plan."""
    if ep.sound_key in SOUND_SPECS or not str(ep.scene_module).endswith('.json'):
        return SOUND_SPECS[ep.sound_key]
    import story as words
    import story_sound
    from review_store import read_json
    data = words.load(ep.id)
    return story_sound.spec(data, words.timed(data, read_json(words.path(ep.id).with_suffix('.clock.json'), None)))


def mix(story, stem, bed_gain=None, hits=None):
    """Return (with original instrumental, speech and foley only), 48 kHz stereo.

    bed_gain (one value per sample) scales foley and score but not speech; hits are added to both cuts.
    """
    ep = get_episode(story)
    spec = _spec(ep)
    length = int(ep.duration * RATE)
    rng = np.random.default_rng(4675)
    clean = np.zeros((length, 2), np.float32)
    if spec.foley is not None:
        spec.foley(clean, rng)
        if not spec.dry:
            _room(clean, clean.mean(axis=1), rng, spec.room_decay, .098)
    if bed_gain is not None:
        clean *= bed_gain[:, None]

    if not spec.dry:
        _room(clean, stem, rng, .65, .027)
    for start, end in spec.ghosts:
        a, b = round(start * RATE), round(min(end, ep.duration) * RATE)
        _room(clean[a:], _fade(stem[a:b].copy(), .02, .04), rng, 1.65, .078)
    if spec.voice_lowpass_from is not None:
        swap = round(spec.voice_lowpass_from * RATE)
        clean[:swap] += stem[:swap, None]
        clean[swap:] += _filter(stem[swap:], 5800, 'lowpass')[:, None]
    else:
        clean += stem[:, None]

    if spec.instrumental:
        scored = np.zeros_like(clean)
        spec.instrumental(scored, stem, rng)
    else:
        scored = _score(spec, ep.duration, rng)
        hop = RATE // 200
        blocks = stem.reshape(-1, hop)
        power = np.einsum('ij,ij->i', blocks, blocks) / hop
        duck = np.minimum(np.sqrt(gaussian_filter1d(power, 19)) / .092, 1)
        scored.reshape(-1, hop, 2)[:] *= (1 - .29 * duck)[:, None, None]
    if bed_gain is not None:
        scored *= bed_gain[:, None]
    if hits is not None:
        clean += hits
    scored += clean
    for bus in (scored, clean):
        bus[-6000:] *= np.linspace(1, 0, 6000, dtype=np.float32)[:, None]
        bus *= 1.12
        np.tanh(bus, out=bus)
        bus *= .89
    return scored, clean

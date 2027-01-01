"""Mix a story from accepted speech takes, recorded dialogue and offline Kokoro voices."""
import argparse
from difflib import SequenceMatcher
import json
from pathlib import Path

import numpy as np
import soundfile as sf
from scipy import signal
from scipy.ndimage import gaussian_filter1d

from narration import Narrator, PROFILES
from stories import EPISODES, audio_dir, get_episode, spoken_prefix, validate_opening

RATE = 48000
TRANSLATE = str.maketrans({'’': "'", '“': '', '”': ''})


def _master(x):
    def band(low, high):
        sos = signal.butter(2, [low, high], btype='bandpass', fs=RATE, output='sos')
        return signal.sosfilt(sos, x).astype('f4')
    # Near-mic presence, light de-essing and syllable-level compression.
    x = signal.sosfilt(signal.butter(2, 76, btype='highpass', fs=RATE, output='sos'), x).astype('f4')
    x += .19 * band(1450, 4000) - .12 * band(5800, 9500)
    hop = RATE // 200
    energy = np.add.reduceat(x * x, np.arange(0, len(x), hop)) / hop
    levels = np.sqrt(gaussian_filter1d(energy, 7))
    env = np.interp(np.arange(len(x)), np.arange(len(levels)) * hop + hop / 2, levels).astype('f4')
    x *= (.10 / np.maximum(.048, env)) ** .54
    x = .76 * np.tanh(x * (.18 / np.sqrt(np.mean(x * x))))
    x[:480] *= np.linspace(0, 1, min(len(x), 480))
    x[-1440:] *= np.linspace(1, 0, min(len(x), 1440))
    return x


def _groups(words):
    # Keep articles with their nouns and never run across a punctuation pause.
    start = 0
    for i, word in enumerate(words):
        total = i - start + 1
        if (word[-1] in ',.!?:;' or i + 1 == len(words) or total == 3
                or len(' '.join(words[start:i + 2])) > 16
                or (total == 2 and words[i + 1].lower() in ('the', 'a', 'an', 'my', 'your', 'our', 'her', 'his', 'their', 'and'))):
            yield start, ' '.join(words[start:i + 1]).upper()
            start = i + 1


def _offsets(tokenizer, phones, words, reading=None):
    # Kokoro filters phonemes through the token vocabulary before returning them.
    # Word linking can remove a space (e.g. "out of"). Align captions to phonemes.
    groups = list(_groups(words))
    positions = [0] + [i + 1 for i, c in enumerate(phones) if c == ' ']
    if len(positions) == len(words):
        return [(positions[i], label) for i, label in groups]
    if reading is not None:
        words = reading.split()
    parts = [tokenizer.phonemize(' '.join(words[a:b])) for (a, _), b in
             zip(groups, [idx for idx, _ in groups[1:]] + [len(words)])]
    joined = ' '.join(parts)
    blocks = SequenceMatcher(None, joined, phones, autojunk=False).get_matching_blocks()
    offsets = []
    cursor = 0
    for part, (_, label) in zip(parts, groups):
        match = next(block for block in blocks if block.a + block.size > cursor)
        offsets.append((max(0, match.b + cursor - match.a), label))
        cursor += len(part) + 1
    return offsets


def _clip(narrator, spoken, speed=1.0):
    """Return the mastered cue and phone edges on the final playback clock."""
    phones = narrator.tokenizer.phonemize(spoken)
    waveform, durations, offsets = narrator.take(spoken, phones, speed)
    waveform = waveform.ravel()
    if not np.isfinite(waveform).all() or not (np.abs(waveform) > .005).any():
        raise ValueError('Kokoro returned silent or invalid audio')
    samples_per_frame = len(waveform) / durations.sum()
    on, off = np.flatnonzero(np.abs(waveform) > .005)[[0, -1]]
    first = max(0, on - 840)
    trimmed = waveform[first:off + 1680]
    # Single resample from 24 to 48 kHz; classic (130) raises speed and pitch together.
    x = signal.resample_poly(trimmed, 200, narrator.playback)
    edges = (durations.ravel().cumsum() * samples_per_frame - first) * (len(x) / RATE / len(trimmed))
    return _master(x), phones, edges, offsets


def _mono(x, rate):
    x = x.mean(1)
    if rate == RATE:
        return x
    step = np.gcd(rate, RATE)
    return signal.resample_poly(x, RATE // step, rate // step)


def _recorded(path, spoken):
    """Load a performed take at the level of the synthesized ones, with a start time for every caption word."""
    path = Path(path)
    x, rate = sf.read(path, dtype='float32', always_2d=True)
    x = _mono(x, rate)
    if not np.isfinite(x).all() or len(x) < 960 or np.max(np.abs(x)) < .0001:
        raise ValueError('Recording is silent, too short or invalid')
    x = signal.sosfilt(signal.butter(2, 70, btype='highpass', fs=RATE, output='sos'), x)
    x = .76 * np.tanh(x * (.17 / np.sqrt(np.mean(x * x)))).astype('f4')
    x[:240] *= np.linspace(0, 1, 240)
    x[-960:] *= np.linspace(1, 0, 960)
    words, sidecar = spoken.split(), path.with_suffix('.json')
    heard = json.loads(sidecar.read_text(encoding='utf-8')) if sidecar.is_file() else []
    if len(heard) == len(words):
        starts = [w[0] for w in heard]
    else:
        reach = np.cumsum([0] + [len(w) + 1 for w in words])
        starts = list(reach[:-1] / reach[-1] * len(x) / RATE)
    return x, starts


def _available(start, end, duration):
    available = end - start - (.42 if end == duration else .16)
    if available <= 0:
        raise ValueError(f'Not enough time for cue at {start}s')
    return available


def _fit(x, start, available):
    length = len(x) / RATE
    if length > available + 1e-9:
        raise ValueError(f'Cue at {start}s needs {length:.3f}s of speech, has {available:.3f}s. '
                         'Shorten the line, speed up the delivery or move the cut.')
    return length


def _phone_captions(voice, spoken, reading, phones, edges, offsets, start, length):
    captions = []
    for group, (offset, label) in enumerate(_offsets(voice.tokenizer, phones, spoken.split(), reading)):
        cue = start if not group else start + edges[offsets[offset]] - .035
        cue = round(float(cue), 3)
        if group:
            captions[-1][1] = cue
        captions.append([cue, round(start + length, 3), label])
    return captions


def _speech(narrator, lines, duration, cast=None, arrangements=None, pronunciations=None, recordings=None,
            selected=None):
    """`cast` maps a cue index to another Narrator for dialogue lines."""
    stem = np.zeros(round(duration * RATE), 'f4')
    captions = []
    for i, (start, text) in enumerate(lines):
        voice = (cast or {}).get(i, narrator)
        end = lines[i + 1][0] if i + 1 < len(lines) else duration
        spoken = text.translate(TRANSLATE)
        available = _available(start, end, duration)
        reading = (pronunciations or {}).get(i, spoken)
        if reading != spoken and len(reading.split()) != len(spoken.split()):
            raise ValueError(f'Pronunciation at {start}s changes the word count')
        take = (recordings or {}).get(i)
        if selected and i in selected:
            x, groups = selected[i]
        elif take:
            x, starts = _recorded(take, spoken)
        else:
            x, phones, edges, offsets = _clip(voice, reading)
        length = _fit(x, start, available)
        pos = round(start * RATE)
        stem[pos:pos + len(x)] = x
        if selected and i in selected:
            captions.extend(groups)
            continue
        if take:
            for group, (first, label) in enumerate(_groups(spoken.split())):
                cue = round(float(start + starts[first] - .035), 3) if group else start
                if group:
                    captions[-1][1] = cue
                captions.append([cue, round(start + length, 3), label])
            continue
        if arrangements and i in arrangements:
            times = arrangements[i](stem, phones, edges, offsets)
            groups = list(_groups(spoken.split()))
            if times[0] != start or times[-1] > end or len(times) != len(groups) + 1:
                raise ValueError(f'Invalid arranged phrase at {start}s')
            captions.extend([times[j], times[j + 1], label] for j, (_, label) in enumerate(groups))
            continue
        captions.extend(_phone_captions(voice, spoken, reading, phones, edges, offsets, start, length))
    if any(not 0 <= a < b <= duration for a, b, _ in captions):
        raise ValueError('Caption outside spoken phrase')
    return stem, captions


def impact_tracks(times, length, rate=RATE):
    """Return (bed gain, stereo hits) for impact cues: a 65 ms duck, then sub drop, thump and crack on the cue."""
    gain = np.ones(length, np.float32)
    hits = np.zeros((length, 2), np.float32)
    t = np.arange(round(.5 * rate), dtype=np.float32) / rate
    phase = 2 * np.pi * (34 * t + (96 - 34) * (1 - np.exp(-11 * t)) / 11)
    sfx = .42 * np.sin(phase) * np.exp(-6 * t) + .2 * np.sin(2 * np.pi * 118 * t) * np.exp(-38 * t)
    crack = np.random.default_rng(917).standard_normal(len(t)).astype('f4')
    crack = signal.sosfilt(signal.butter(2, (1400, 7200), btype='bandpass', fs=rate, output='sos'), crack)
    sfx += .16 * crack * np.exp(-85 * t)
    sfx[:48] *= np.linspace(0, 1, 48)
    sfx[-960:] *= np.linspace(1, 0, 960)
    duck, fall, rise = round(.065 * rate), round(.008 * rate), round(.003 * rate)
    shape = np.concatenate([np.linspace(1, .12, fall), np.full(duck - fall - rise, .12),
                            np.linspace(.12, 1, rise)]).astype('f4')
    for seconds in times:
        at = round(seconds * rate)
        start = max(0, at - duck)
        if at > start:
            gain[start:at] = np.minimum(gain[start:at], shape[-(at - start):])
        n = min(len(sfx), length - at)
        if n > 0:
            hits[at:at + n] += sfx[:n, None].astype('f4')
    return gain, hits


def _local_voices(ep, selected, recordings_only):
    missing = [i for i in range(len(ep.script)) if i not in selected and not ep.recordings.get(i)]
    if missing and recordings_only:
        raise ValueError(f'Recordings required for cue indices {missing}. Local speech disabled.')
    profiles = {ep.cast.get(i, ep.voice) for i in missing}
    unknown = profiles.difference(PROFILES)
    if unknown:
        raise ValueError(f'Missing recordings for {missing}. No local voice for {sorted(unknown)}')
    return {profile: Narrator(profile) for profile in profiles}


def produce(story, *, recordings_only=False):
    from check import check_captions, check_script
    from review_speech import accepted
    from soundtrack import mix
    ep = get_episode(story)
    sounds = ''
    if str(ep.scene_module).endswith('.json'):
        import story as words
        import story_sound
        from review_store import read_json
        sounds = story_sound.mark(words.load(ep.id), read_json(words.path(ep.id).with_suffix('.clock.json'), None))      # before mixing, so an edit made meanwhile still counts
    labels, _ = check_script(ep)
    selected = accepted(ep)
    voices = _local_voices(ep, selected, recordings_only)
    narrator = voices.get(ep.voice)
    cast = {i: voices[profile] for i, profile in ep.cast.items() if profile in voices}
    stem, cues = _speech(narrator, ep.script, ep.duration, cast, ep.arrangements, ep.pronunciations,
                         ep.recordings, selected)
    check_captions(ep, cues, labels)
    if ep.voice_fx:
        ep.voice_fx(stem, ep.script, ep.cast)
    impacts = []
    if ep.impact_cues:
        from vfx import audio_signature, parse_cues
        impacts = parse_cues(ep.impact_cues, ep.duration)
    if impacts:
        gain, hits = impact_tracks([c.time for c in impacts], len(stem))
        scored, clean = mix(story, stem, bed_gain=gain, hits=hits)
    else:
        scored, clean = mix(story, stem)
    for name, track in [('narration', stem), ('mix', scored), ('clean', clean)]:
        peak = np.max(np.abs(track))
        if not np.isfinite(peak) or peak >= .99999 or peak < .005:
            raise ValueError(f'{name}: silent, clipped or invalid samples. Check gain and effects before mixing.')
    folder = audio_dir(story)
    folder.mkdir(parents=True, exist_ok=True)
    for name, data in [('narration', stem), ('mix', scored), ('clean', clean)]:
        sf.write(folder / f'{name}.wav', data, RATE, subtype='PCM_24')
    (folder / 'captions.json').write_text(json.dumps(cues, indent=1), encoding='utf-8')
    if sounds:
        (folder / 'sounds.json').write_text(json.dumps(sounds), encoding='utf-8')
    # Lets the encoder refuse stems whose hits no longer match the cue list.
    if impacts:
        from vfx import write_marker
        write_marker(folder, {'audio': audio_signature(impacts)})
    else:
        (folder / 'impact.json').unlink(missing_ok=True)
    hits = sum(v.hits for v in voices.values())
    print(f'{story}: {ep.voice}, {len(selected)} selected, {hits} Kokoro cache hits, {len(cues)} captions -> {folder}')


def audition(path, profiles, *, opening='default', prefix='', episode=None):
    """Compare local voices, using either a registered episode's opening or an explicit policy."""
    texts = [s.strip() for s in path.read_text(encoding='utf-8-sig').splitlines() if s.strip()]
    if episode is not None:
        if opening != 'default' or prefix:
            raise ValueError('Use the episode opening or an explicit policy, not both')
        required = get_episode(episode).spoken_prefix
    else:
        required = spoken_prefix(opening, prefix)
    validate_opening(texts[0] if texts else '', required)
    words = sum(len(text.split()) for text in texts)
    folder = Path('work/auditions') / f'{path.stem}-playback'
    folder.mkdir(parents=True, exist_ok=True)
    with sf.SoundFile(folder / 'comparison.wav', 'w', RATE, 1, subtype='PCM_16') as reel:
        for i, name in enumerate(profiles):
            narrator = Narrator(name)
            stem = np.concatenate([_clip(narrator, text.translate(TRANSLATE))[0] for text in texts])
            sf.write(folder / f'{name}.wav', stem, RATE, subtype='PCM_16')
            if i:
                reel.write(np.zeros(round(.8 * RATE), dtype='f4'))
            print(f'{reel.tell()/RATE:5.1f}s  {name}: {len(stem)/RATE:.2f}s, '
                  f'{words*60*RATE/len(stem):.0f} WPM, {narrator.hits}/{len(texts)} cached takes')
            reel.write(stem)
    print(folder / 'comparison.wav')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument('story', nargs='?', choices=EPISODES)
    mode.add_argument('--audition', type=Path, metavar='TEXT_FILE')
    parser.add_argument('--recordings-only', action='store_true', help='Require recorded or accepted takes for every cue')
    parser.add_argument('--voices', nargs='+', choices=PROFILES, help='Audition voices in playback order')
    parser.add_argument('--episode', choices=EPISODES, help='Apply this episode opening to an audition')
    parser.add_argument('--opening', choices=('default', 'exact', 'free'), default='default')
    parser.add_argument('--prefix', default='', help='Phrase required by --opening exact')
    args = parser.parse_args()
    if args.audition:
        if args.recordings_only:
            parser.error('--recordings-only requires an episode mix')
        if args.prefix and args.opening != 'exact':
            parser.error('--prefix needs --opening exact')
        audition(args.audition, args.voices or list(PROFILES), opening=args.opening, prefix=args.prefix,
                 episode=args.episode)
    else:
        if args.episode or args.prefix or args.opening != 'default':
            parser.error('Use --episode or --opening with --audition only')
        produce(args.story, recordings_only=args.recordings_only)

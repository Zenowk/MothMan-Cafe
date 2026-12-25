"""Private voice cards, one-cue auditions and explicitly chosen narration takes."""
from hashlib import sha256
from io import BytesIO
import math
from pathlib import Path
import re
import secrets
from tempfile import NamedTemporaryFile
from threading import Event, Lock
from time import monotonic

import numpy as np
from scipy import signal
import soundfile as sf

import audio
import check
from narration import Narrator, PLAYBACK, PROFILES
from review_store import ROOT, digest, read_json, write_json
from stories import get_episode

DIRECTIONS = ('emotion', 'emphasis', 'pitch', 'pace', 'pauses', 'cadence')
_lock = Lock()
_previews = {}
_pending = {}


def _folder(ep):
    return ROOT / 'speech' / digest(ep.id)


def revision_path(ep):
    return _folder(ep) / 'accepted.json'


def _cache(key):
    if not isinstance(key, str) or not re.fullmatch('[a-f0-9]{64}', key):
        raise ValueError('Invalid speech take ID')
    return ROOT / 'speech' / 'cache' / key


def preview_path(key):
    path = _cache(key).with_suffix('.preview.wav')
    if not path.is_file():
        raise ValueError('Audition unavailable. Preview this line again.')
    return path


def _source(ep, i):
    start, text = ep.script[i]
    end = ep.script[i + 1][0] if i + 1 < len(ep.script) else ep.duration
    recording = ep.recordings.get(i)
    stamp = None
    if recording:
        path = Path(recording)
        try:
            info = path.stat()
            stamp = (info.st_size, info.st_mtime_ns)
        except FileNotFoundError:
            pass
    return dict(start=start, text=text, available=audio._available(start, end, ep.duration),
                speaker=ep.cast.get(i, ep.voice), spelling=ep.pronunciations.get(i, ''),
                direction=ep.voice_directions.get(i, ''), opening='' if i else ep.spoken_prefix,
                recording=digest([str(recording), stamp]) if recording else '', arranged=i in ep.arrangements)


def _peak(x):
    peak = float(np.max(np.abs(x))) if len(x) else 0
    if not math.isfinite(peak) or peak < .005:
        raise ValueError('Silent or invalid speech. Check voice, spelling and gain.')
    if peak >= .99996:
        raise ValueError('Speech clips. Lower the gain or choose another voice.')
    return peak


def _validate(x, captions, src):
    peak = _peak(x)
    length = audio._fit(x, src['start'], src['available'])
    labels = [label for _, label in audio._groups(src['text'].translate(audio.TRANSLATE).split())]
    previous = 0
    if not labels or [label for _, _, label in captions] != labels:
        raise ValueError('Spoken cue and caption text differ. Review this line again.')
    for a, b, _ in captions:
        if a != previous or not 0 <= a < b <= length + .001:
            raise ValueError('Caption timing falls outside this take. Adjust the delivery.')
        previous = b
    if abs(previous - length) > .001:
        raise ValueError('The last caption does not reach the end of the take.')
    return peak


def _wav(path, x, subtype):
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=path.parent, delete=False) as f:
        tmp = Path(f.name)
    try:
        sf.write(tmp, x, audio.RATE, format='WAV', subtype=subtype)
        tmp.replace(path)
    finally:
        tmp.unlink(missing_ok=True)


def _load(take, src):
    if take['source'] != digest(src):
        raise ValueError('The source changed. Re-audition this cue or restore its original voice.')
    try:
        x, rate = sf.read(_cache(take['key']).with_suffix('.wav'), dtype='float32')
    except (OSError, sf.LibsndfileError):
        raise ValueError('Cached speech is unavailable. Restore the take before mixing.') from None
    if rate != audio.RATE or x.ndim != 1 or sha256(x).hexdigest() != take['hash']:
        raise ValueError('Cached speech changed. Review the source before mixing.')
    return _apply(x, take, src)


def _apply(x, take, src):
    if 'captions' not in take:
        take['captions'] = _estimate(x, src['text'].translate(audio.TRANSLATE))
    x *= 10 ** (take['gain'] / 20)
    _validate(x, take['captions'], src)
    return x


def accepted(ep):
    """Read only the human selections. Never contact a provider or re-master accepted audio."""
    selected = {}
    for index, take in read_json(revision_path(ep), {}).items():
        i = int(index)
        if i >= len(ep.script):
            continue
        src = _source(ep, i)
        if src['recording'] and not take.get('replace_recording'):
            raise ValueError(f'Cue {i + 1} has a recording. Confirm its replacement first.')
        x = _load(take, src)
        captions = [[round(src['start'] + a, 3), round(src['start'] + b, 3), label]
                    for a, b, label in take['captions']]
        selected[i] = (x, captions)
    return selected


def _pronounce(text, spelling, rules):
    """Replace single words once. Keep the script punctuation and caption spelling."""
    table = {}
    for line in rules.splitlines():
        if not line.strip():
            continue
        word, _, sound = line.partition('=')
        word, sound = word.strip().casefold(), sound.strip()
        if (not re.fullmatch(r"[\w'-]+", word) or not re.fullmatch(r"[\w'-]+", sound)
                or word in table or max(len(word), len(sound)) > 80):
            raise ValueError('Use one distinct word=respelling per line, without spaces inside a word.')
        table[word] = sound
    words = text.split()
    result = spelling.split() if spelling else words.copy()
    if len(words) != len(result):
        raise ValueError('Pronunciation must keep the script word count.')
    for j, word in enumerate(words):
        token = word.strip('.,:;!?()"[]')
        if token.casefold() in table:
            result[j] = word.replace(token, table[token.casefold()])
    return ' '.join(result)


def _text(value, limit):
    if not isinstance(value, str) or len(value) > limit or '\x00' in value:
        raise ValueError(f'Use plain text up to {limit} characters.')
    return value.strip()


def _number(value, low, high):
    if type(value) not in (int, float) or not low <= value <= high:
        raise ValueError(f'Choose a value from {low} to {high}.')
    return float(value)


def _profile(profile_id, version):
    if profile_id == 'kokoro':
        return dict(provider='kokoro', format='ONNX', destination='This computer', model='Kokoro v1.0',
                    controls=['speed'], voices=list(PROFILES), version='local')
    from review_providers import profile
    p = profile(profile_id, 'speech')
    if p['version'] != version:
        raise ValueError('The speech profile changed. Reopen this cue and preview it again.')
    return p


def _plan(body, src):
    options = body.get('settings')
    if not isinstance(options, dict) or options.keys() - {'profile', 'voice', 'gain', 'speed', 'pronunciation', *DIRECTIONS}:
        raise ValueError('Choose supported voice settings.')
    profile_id = _text(options.get('profile'), 128)
    p = _profile(profile_id, body.get('profile_version'))
    voice = _text(options.get('voice'), 128)
    if not voice or (p['voices'] and voice not in p['voices']):
        raise ValueError('Choose a voice for this profile.')
    local = profile_id == 'kokoro'
    card = dict(profile=profile_id, voice=voice, gain=_number(options.get('gain', 0), -18, 12),
                pronunciation=_text(options.get('pronunciation', ''), 2000))
    spoken = src['text'].translate(audio.TRANSLATE)
    text = _pronounce(spoken, src['spelling'], card['pronunciation'])
    if not text or len(text) > 4096:
        raise ValueError('Use a speakable cue of at most 4096 characters.')
    request = {k: p[k] for k in ('provider', 'model', 'format', 'destination')}
    request.update(text=text, voice=voice)
    if 'speed' in p['controls']:
        limits = (.5, 2) if local else (.25, 4)
        card['speed'] = request['speed'] = _number(options.get('speed', 1), *limits)
    elif 'speed' in options:
        raise ValueError('This model does not support numeric speed.')
    instructions = ''
    if 'instructions' in p['controls']:
        notes = [src['direction']] if src['direction'] else []
        for k in DIRECTIONS:
            card[k] = _text(options.get(k, ''), 240)
            if card[k]:
                notes.append(f'{k.title()}: {card[k]}')
        instructions = '\n'.join(notes)
        request['instructions'] = p.get('speech_prefix', '') + instructions
    elif any(k in options for k in DIRECTIONS):
        raise ValueError('This model does not support descriptive directions.')
    if local:
        request['playback_percent'] = PLAYBACK[voice]
    # Neither profile identity nor its credential/version is audio content.
    key = digest([1, request, spoken if local else None])
    return card, request, instructions, p['version'], key


def _remote(data):
    try:
        with sf.SoundFile(BytesIO(data)) as wav:
            if (wav.format not in ('WAV', 'WAVEX') or wav.channels not in (1, 2)
                    or wav.samplerate not in (8000, 16000, 22050, 24000, 32000, 44100, 48000, 96000)
                    or not .05 <= wav.frames / wav.samplerate <= 120):
                raise ValueError('Expected a mono or stereo speech WAV lasting 0.05 to 120 seconds.')
            samples = wav.read(dtype='float32', always_2d=True)
            _peak(samples)
            x = audio._mono(samples, wav.samplerate)
    except (sf.LibsndfileError, OSError):
        raise ValueError('The provider did not return a readable speech WAV.') from None
    _peak(x)
    return audio._master(x)


def _estimate(x, spoken):
    # No provider timestamps: estimate group edges, snapping to dips near the word-weighted clock.
    # These are not forced alignments. The director must check them against playback.
    hop = audio.RATE // 100
    energy = np.add.reduceat(x * x, np.arange(0, len(x), hop))
    words = spoken.split()
    weights = np.cumsum([0] + [len(w) + 1 for w in words])
    captions = []
    length = len(x) / audio.RATE
    for first, label in audio._groups(words):
        at = 0
        if captions:
            center = round(weights[first] / weights[-1] * len(energy))
            low = max(int(captions[-1][0] * 100) + 1, center - 8)
            high = min(len(energy), center + 9)
            if high <= low:
                raise ValueError('Speech is too short to align captions.')
            at = (low + int(np.argmin(energy[low:high]))) / 100
            captions[-1][1] = at
        captions.append([at, round(length, 3), label])
    return captions


def _loudness(x):
    """48 kHz mono BS.1770 K-weighted power, 400 ms blocks with absolute and relative gates."""
    y = signal.lfilter([1.5351248596, -2.6916961894, 1.1983928109], [1, -1.6906592932, .7324807742], x)
    y = signal.lfilter([1, -2, 1], [1, -1.9900474548, .9900722504], y)
    hop = audio.RATE // 10
    energy = np.add.reduceat(y * y, np.arange(0, len(y), hop)) / hop
    if len(y) >= 4 * hop:
        blocks = np.convolve(energy[:len(y) // hop], [.25] * 4, 'valid')
    else:
        blocks = np.array([np.mean(y * y)])
    blocks = blocks[blocks > 10 ** ((-70 + .691) / 10)]
    if not len(blocks):
        raise ValueError('Speech is too quiet to compare.')
    return -.691 + 10 * math.log10(blocks[blocks >= blocks.mean() / 10].mean())


def _generate(plan, src, cancel):
    card, request, instructions, version, key = plan
    spoken = src['text'].translate(audio.TRANSLATE)
    manifest = _cache(key).with_suffix('.json')
    meta = read_json(manifest, None)
    cached = meta is not None
    if not cached:
        if card['profile'] == 'kokoro':
            try:
                narrator = Narrator(card['voice'])
                x, phones, edges, offsets = audio._clip(narrator, request['text'], card['speed'])
                captions = audio._phone_captions(narrator, spoken, request['text'], phones, edges, offsets,
                                                 0, len(x) / audio.RATE)
            except (OSError, ValueError, IndexError, RuntimeError):
                raise ValueError('Check Kokoro installation, spelling and caption alignment.') from None
        else:
            from review_providers import speak
            data = speak(card['profile'], version, request['text'], voice=card['voice'], instructions=instructions,
                         speed=card.get('speed', 1.0), cancel=cancel)
            _profile(card['profile'], version)
            x = _remote(data)
        _peak(x)
        meta = dict(hash=sha256(x).hexdigest(), loudness=_loudness(x))
        if card['profile'] == 'kokoro':
            meta['captions'] = captions
        if cancel.is_set():
            raise ValueError('Audition stopped.')
        _wav(_cache(key).with_suffix('.wav'), x, 'FLOAT')
        write_json(manifest, meta)
    take = dict(**meta, key=key, source=digest(src), gain=card['gain'], settings=card, request=request)
    x = _load(take, src) if cached else _apply(x, take, src)
    take.update(length=len(x) / audio.RATE, peak_db=20 * math.log10(_peak(x)))
    return take


def _match(slots, src):
    # Apply a single feasible target to both previews, never to the selected mix.
    target = min(-20, *(t['loudness'] + t['gain'] - t['peak_db'] - 1 for t in slots.values()))
    for t in slots.values():
        level = target - t['loudness'] - t['gain']
        t['preview'] = digest([t['hash'], target])
        path = _cache(t['preview']).with_suffix('.preview.wav')
        if not path.is_file():
            x = _load(t, src)
            x *= 10 ** (level / 20)
            _wav(path, x, 'PCM_24')
        t['matched_lufs'] = round(target, 1)


class _Cue:
    def __init__(self, body):
        episode, i = body.get('episode'), body.get('cue')
        if not isinstance(episode, str) or type(i) is not int:
            raise ValueError('Choose an episode and cue.')
        try:
            self.ep = get_episode(episode)
        except KeyError:
            raise ValueError('Unknown episode.') from None
        if not 0 <= i < len(self.ep.script):
            raise ValueError('Choose a cue in this script.')
        self.index = str(i)
        self.src = _source(self.ep, i)
        self.path = _folder(self.ep) / 'voices.json'
        self.data = read_json(self.path, {'cards': {}, 'overrides': {}, 'slots': {}})
        self.chosen = read_json(revision_path(self.ep), {})
        self.source = digest(self.src)
        self.slots = {k: v for k, v in self.data['slots'].get(self.index, {}).items() if v['source'] == self.source}
        self.card = self.data['cards'].get(self.src['speaker'], dict(profile='kokoro', voice=self.src['speaker'],
                                                                    gain=0, speed=1, pronunciation=''))
        override = self.data['overrides'].get(self.index)
        self.override = override['settings'] if override and override['source'] == self.source else None
        self.selected = self.chosen.get(self.index)
        self.version = digest([episode, i, self.src, self.card, self.override, self.slots, self.selected])

    def state(self):
        return dict(source=self.src, version=self.version, card=self.card, override=self.override,
                    slots=self.slots, selected=self.selected,
                    stale=bool(self.selected and self.selected['source'] != self.source),
                    voices=list(PROFILES), playback=PLAYBACK)

    def check(self):
        try:
            check.check_script(self.ep)
        except (ValueError, KeyError, IndexError):
            raise ValueError('Script check failed. Fix the opening, timing or captions in Script Review first.') from None

    def save(self, body):
        scope = body.get('scope')
        if scope == 'inherit':
            self.data['overrides'].pop(self.index, None)
        else:
            card = _plan(body, self.src)[0]
            if scope == 'speaker':
                self.data['cards'][self.src['speaker']] = card
            elif scope == 'cue':
                self.data['overrides'][self.index] = dict(source=self.source, settings=card)
            else:
                raise ValueError('Choose speaker or cue.')
        write_json(self.path, self.data)

    def accept(self, body):
        if body.get('confirmed') is not True:
            raise ValueError('Confirm your take choice.')
        if 'slot' in body and body['slot'] is None:
            self.chosen.pop(self.index, None)
        else:
            self.check()
            slot = body.get('slot')
            if slot not in ('A', 'B') or slot not in self.slots:
                raise ValueError('Choose an audition for this line.')
            if body.get('reviewed') is not True:
                raise ValueError('Listen to this take and confirm every word and caption.')
            if self.src['recording'] and body.get('replace_recording') is not True:
                raise ValueError('This cue has a recording. Explicitly confirm replacement.')
            take = self.slots[slot]
            _load(take, self.src)
            self.chosen[self.index] = dict(take, replace_recording=bool(self.src['recording']))
        write_json(revision_path(self.ep), self.chosen)


def dispatch(action, body):
    """The app checks script approval for generate and accept before dispatch."""
    with _lock:
        cue = _Cue(body)
        if action == 'state':
            return cue.state()
        token = body.get('token', '')
        if not isinstance(token, str):
            raise ValueError('Invalid preview.')
        if action == 'cancel':
            _previews.pop(token, None)
            job = _pending.get(token)
            if job and job[:2] == (cue.ep.id, cue.index):
                job[-1].set()
                return {'stopping': True}
            return {'stopping': False}
        if body.get('version') != cue.version:
            raise ValueError('Cue or take changed. Reopen this line before continuing.')
        if action in ('save', 'accept'):
            if action == 'save':
                cue.save(body)
            else:
                cue.accept(body)
            return _Cue(body).state()
        slot = body.get('slot')
        if action not in ('preview', 'generate') or slot not in ('A', 'B'):
            raise ValueError('Choose an audition slot.')
        plan = _plan(body, cue.src)
        card, request, _, version, key = plan
        cached = _cache(key).with_suffix('.json').is_file()
        signature = digest([cue.version, slot, card, request, version, cached])
        if action == 'preview':
            token = secrets.token_hex(24)
            if len(_previews) >= 256:
                _previews.pop(next(iter(_previews)))
            _previews[token] = (signature, monotonic() + 300)
            return dict(token=token, request=request, cached=cached, gain=card['gain'],
                        remote=not cached and card['profile'] != 'kokoro')
        previous, expiry = _previews.pop(token, (None, 0))
        if body.get('confirmed') is not True or previous != signature or expiry < monotonic():
            raise ValueError('Preview the current line and confirm before generating.')
        if any(job[2] == key for job in _pending.values()):
            raise ValueError('This take is already running.')
        cancel = Event()
        _pending[token] = (cue.ep.id, cue.index, key, cancel)
    try:
        cue.check()
        if cancel.is_set():
            raise ValueError('Audition stopped.')
        take = _generate(plan, cue.src, cancel)
        slots = {**cue.slots, slot: take}
        _match(slots, cue.src)
        with _lock:
            current = _Cue(body)
            if cancel.is_set() or current.version != cue.version or _plan(body, current.src) != plan:
                raise ValueError('Audition stopped or source changed. No take replaced.')
            current.data['slots'][cue.index] = slots
            write_json(current.path, current.data)
            return _Cue(body).state()
    finally:
        with _lock:
            _pending.pop(token, None)

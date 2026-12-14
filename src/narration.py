"""Local English ONNX voices. Cache raw takes, not timing edits or mastered audio."""
from functools import cached_property
import hashlib
import json
import mmap
from pathlib import Path
import re
from tempfile import NamedTemporaryFile

from kokoro_onnx.tokenizer import Tokenizer
import numpy as np
import onnxruntime as ort

VOICES = Path('assets/voice')
CACHE = Path('work/voice-cache')
KOKORO = 'kokoro-v1.0.onnx'
KITTEN = 'kitten_tts_mini_v0_8.onnx'
# Model, style bank row name, pitch adjustment in semitones.
PROFILES = {
    'eric': (KOKORO, 'am_eric', 0),
    'fenrir': (KOKORO, 'am_fenrir', 1),
    'puck': (KOKORO, 'am_puck', 2),
    'jasper': (KITTEN, 'expr-voice-2-m', 0),
    'bruno': (KITTEN, 'expr-voice-3-m', 0),
    'adam': (KOKORO, 'am_adam', 0),
    'classic': (KOKORO, 'am_adam', 0),
}
# Percent of natural playback speed. Both use the same cached, unshifted take.
PLAYBACK = {'adam': 100, 'classic': 130}

# KittenTTS 0.8 TextCleaner indices, including the repeated punctuation slots.
_KITTEN_SYMBOLS = (
    '$;:,.!?¡¿—…"«»"" ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz'
    "ɑɐɒæɓʙβɔɕçɗɖðʤəɘɚɛɜɝɞɟʄɡɠɢʛɦɧħɥʜɨɪʝɭɬɫɮʟɱɯɰŋɳɲɴøɵɸθœɶʘɹɺɾɻʀʁɽʂʃʈʧʉʊʋⱱʌɣɤʍχʎʏʑʐʒʔʡʕʢǀǁǂǃˈˌːˑʼʴʰʱʲʷˠˤ˞↓↑→↗↘'̩'ᵻ"
)


def load_model(name):
    options = ort.SessionOptions()
    options.intra_op_num_threads = 4
    providers = ['CPUExecutionProvider']
    if name == KITTEN:
        return ort.InferenceSession(str(VOICES / name), options, providers=providers)
    # Kokoro v1.0 only publishes audio. Expose per-token durations in a private copy.
    with (VOICES / name).open('rb') as file, mmap.mmap(file.fileno(), 0, access=mmap.ACCESS_COPY) as graph:
        offset = graph.rfind(b'\x0a\x18/encoder/Gather_output_0') - 2
        if offset < 0 or graph[offset:offset + 2] != b'\x6a\x2e':
            raise ValueError('Expected Kokoro v1.0 with per-token encoder frame counts')
        graph[offset] = 0x62
        return ort.InferenceSession(graph[:], options, providers=providers)


class Narrator:
    def __init__(self, profile):
        self.name, self.style, self.pitch = PROFILES[profile]
        self.playback = PLAYBACK.get(profile)
        self.kitten = self.name == KITTEN
        self.bank = VOICES / ('voices.npz' if self.kitten else 'voices-v1.0.bin')
        if self.kitten and not all(p.is_file() for p in (self.bank, VOICES / self.name)):
            raise FileNotFoundError('Install optional KittenTTS voices with studio.cmd voices')
        vocab = {ch: i for i, ch in enumerate(_KITTEN_SYMBOLS)} if self.kitten else None
        self.tokenizer = Tokenizer(vocab=vocab)
        self.hits = 0

    @cached_property
    def model(self):
        return load_model(self.name)

    @cached_property
    def styles(self):
        with np.load(self.bank) as voices:
            return voices[self.style]

    def take(self, text, phones, speed):
        # Keep offsets in the original phonemes: Kitten adds spaces around IPA punctuation.
        if self.kitten:
            parts = list(re.finditer(r'\w+|[^\w\s]', phones))
            sequence = ' '.join(part[0] for part in parts)
            offsets = [0] * len(phones)
            pos = 0
            for part in parts:
                for i in range(part.start(), part.end()):
                    offsets[i] = pos
                    pos += 1
                pos += 1
        else:
            sequence = phones
            offsets = range(len(phones))
        tokens = self.tokenizer.tokenize(sequence)
        if not tokens:
            raise ValueError(f'No speakable tokens: {text!r}')
        style_index = len(text) if self.kitten else len(tokens) - 1
        ids = [0, *tokens, 10, 0] if self.kitten else [0, *tokens, 0]
        key = json.dumps([self.name, self.style, style_index, ids, float(speed)]).encode()
        path = CACHE / (hashlib.sha256(key).hexdigest() + '.npz')
        if path.exists():
            self.hits += 1
            with np.load(path) as data:
                return data['audio'], data['durations'], offsets
        style = self.styles[min(style_index, len(self.styles) - 1)].reshape(1, -1)
        audio, durations = self.model.run(None, {
            'input_ids' if self.kitten else 'tokens': np.array([ids], np.int64),
            'style': style, 'speed': np.array([speed], np.float32),
        })
        CACHE.mkdir(parents=True, exist_ok=True)
        with NamedTemporaryFile(dir=CACHE, delete=False) as tmp:
            np.savez(tmp, audio=audio, durations=durations)
        Path(tmp.name).replace(path)
        return audio, durations, offsets

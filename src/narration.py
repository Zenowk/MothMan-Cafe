"""Local English Kokoro ONNX voices (classic, adam, mom, girl, deep, gruff, soft). Cache raw takes, not timing edits."""
from functools import cached_property
import hashlib
import json
import mmap
from pathlib import Path
from tempfile import NamedTemporaryFile

from kokoro_onnx.tokenizer import Tokenizer
import numpy as np
import onnxruntime as ort

VOICES = Path('assets/voice')
CACHE = Path('work/voice-cache')
KOKORO = 'kokoro-v1.0.onnx'
# Model, style bank row name, pitch adjustment in semitones.
PROFILES = {
    'classic': (KOKORO, 'am_adam', 0),
    'adam': (KOKORO, 'am_adam', 0),
    # Character voices for dialogue lines (Episode.cast): an adult woman and a young girl.
    'mom': (KOKORO, 'af_bella', 0),
    'girl': (KOKORO, 'af_sky', 0),
    # Male character voices: a slowed, lowered giant; a clipped older man; a quiet young man.
    'deep': (KOKORO, 'am_onyx', 0),
    'gruff': (KOKORO, 'bm_george', 0),
    'soft': (KOKORO, 'am_echo', 0),
}
# Percent of natural playback speed; raising it raises pitch too. Profiles sharing a style share cached takes.
PLAYBACK = {'classic': 130, 'adam': 100, 'mom': 112, 'girl': 150, 'deep': 84, 'gruff': 112, 'soft': 104}


def load_model(name=KOKORO):
    options = ort.SessionOptions()
    options.intra_op_num_threads = 4
    providers = ['CPUExecutionProvider']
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
        self.playback = PLAYBACK[profile]
        self.bank = VOICES / 'voices-v1.0.bin'
        self.tokenizer = Tokenizer()
        self.hits = 0

    @cached_property
    def model(self):
        return load_model(self.name)

    @cached_property
    def styles(self):
        with np.load(self.bank) as voices:
            return voices[self.style]

    def take(self, text, phones, speed):
        tokens = self.tokenizer.tokenize(phones)
        if not tokens:
            raise ValueError(f'No speakable tokens: {text!r}')
        style_index = len(tokens) - 1
        ids = [0, *tokens, 0]
        key = json.dumps([self.name, self.style, style_index, ids, float(speed)]).encode()
        path = CACHE / (hashlib.sha256(key).hexdigest() + '.npz')
        if path.exists():
            self.hits += 1
            with np.load(path) as data:
                return data['audio'], data['durations'], range(len(phones))
        style = self.styles[min(style_index, len(self.styles) - 1)].reshape(1, -1)
        audio, durations = self.model.run(None, {
            'tokens': np.array([ids], np.int64),
            'style': style, 'speed': np.array([speed], np.float32),
        })
        CACHE.mkdir(parents=True, exist_ok=True)
        with NamedTemporaryFile(dir=CACHE, delete=False) as tmp:
            np.savez(tmp, audio=audio, durations=durations)
        Path(tmp.name).replace(path)
        return audio, durations, range(len(phones))

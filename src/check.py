"""Check a private script before synthesis, or verify the finished stems and captions."""
import argparse
import json

import numpy as np
import soundfile as sf

from audio import RATE, TRANSLATE, _groups
from narration import Narrator, PROFILES
from stories import EPISODES, audio_dir, get_episode, validate


def check_script(ep):
    validate(ep.script, ep.duration, require_town_hook=(ep.style == 'roblox'))
    if ep.voice not in PROFILES:
        raise ValueError(f'Choose a voice from {", ".join(PROFILES)}')
    tokenizer = Narrator(ep.voice).tokenizer
    labels = []
    count = 0
    for i, (start, text) in enumerate(ep.script):
        last = i + 1 == len(ep.script)
        end = ep.duration if last else ep.script[i + 1][0]
        if end - start <= (.42 if last else .16):
            raise ValueError(f'No speech time left at {start}s')
        spoken = text.translate(TRANSLATE)
        if not tokenizer.tokenize(tokenizer.phonemize(spoken)):
            raise ValueError(f'No speakable text at {start}s')
        words = spoken.split()
        count += len(words)
        for _, label in _groups(words):
            if len(label) > 16:
                raise ValueError(f'Caption exceeds 16 characters at {start}s: {label}')
            labels.append(label)
    return labels, count


def check_audio(ep, labels):
    folder = audio_dir(ep.id)
    cues = json.loads((folder / 'captions.json').read_text(encoding='utf-8'))
    if [label for _, _, label in cues] != labels:
        raise ValueError('Captions differ from the script. Regenerate audio.')
    index = 0
    total_gap = longest_gap = 0.
    for i, (start, text) in enumerate(ep.script):
        end = ep.duration if i + 1 == len(ep.script) else ep.script[i + 1][0]
        previous = start
        for _ in _groups(text.translate(TRANSLATE).split()):
            a, b, label = cues[index]
            if abs(a - previous) > .001 or not 0 <= a < b <= end:
                raise ValueError(f'Mistimed caption {label}: {a} to {b}s')
            previous = b
            index += 1
        if i + 1 < len(ep.script):
            gap = end - previous
            total_gap += gap
            longest_gap = max(longest_gap, gap)
    for name, channels in [('narration', 1), ('clean', 2), ('mix', 2)]:
        with sf.SoundFile(folder / f'{name}.wav') as wav:
            if (wav.samplerate, wav.channels, len(wav)) != (RATE, channels, RATE * ep.duration):
                raise ValueError(f'{name}: expected {ep.duration}s at {RATE} Hz, {channels} channels')
            peak = 0.
            for block in wav.blocks(RATE, dtype='float32'):
                level = np.max(np.abs(block))
                if not np.isfinite(level) or level >= .99999:
                    raise ValueError(f'{name}: invalid or clipped samples')
                peak = max(peak, level)
            if peak < .005:
                raise ValueError(f'{name}: silent track')
    return total_gap, longest_gap


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('story', choices=EPISODES)
    parser.add_argument('--audio', action='store_true', help='Also inspect generated audio and caption timing')
    args = parser.parse_args()
    ep = get_episode(args.story)
    try:
        labels, count = check_script(ep)
        if args.audio:
            total, longest = check_audio(ep, labels)
    except (ValueError, OSError, sf.LibsndfileError) as error:
        parser.error(str(error))
    print(f'PASS {ep.id}: {ep.voice}, {count} words, {count*60/ep.duration:.0f} WPM, '
          f'{len(labels)} captions' + (f', timing and 3 WAVs, gaps between lines: '
                                     f'{total:.2f}s total, {longest:.2f}s longest' if args.audio else ''))

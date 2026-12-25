"""Check a private script before synthesis, or verify the finished stems and captions."""
import argparse
import json

import numpy as np
import soundfile as sf

from audio import RATE, TRANSLATE, _groups
from narration import Narrator, PROFILES
from stories import EPISODES, audio_dir, get_episode


def check_script(ep):
    ep.validate_script()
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


def check_pacing(ep) -> dict:
    """Check Option 3 retention heuristics: Frame-1 hook brevity, 10-15s beat resets, and cut lengths."""
    warnings: list[str] = []
    if not ep.script:
        return {
            'warnings': ['No timed cues found.'],
            'first_cue_sec': 0.0,
            'first_cue_words': 0,
            'max_beat_span_sec': float(ep.duration),
            'tiktok_61s_ok': ep.duration >= 61,
            'youtube_midroll_ok': ep.duration >= 480,
        }

    first_start, first_text = ep.script[0]
    first_end = ep.duration if len(ep.script) == 1 else ep.script[1][0]
    first_sec = round(float(first_end - first_start), 2)
    first_words = len(first_text.split())
    if first_sec > 4.5 or first_words > 14:
        warnings.append(
            f'First cue takes {first_sec:.2f}s ({first_words} words); tighten under ~4.5s / 14 words '
            'and ensure Frame 1 (0.0s) stops the scroll muted.'
        )

    max_span = 0.0
    max_at = 0.0
    for i, (start, _) in enumerate(ep.script):
        end = ep.duration if i + 1 == len(ep.script) else ep.script[i + 1][0]
        span = float(end - start)
        if span > max_span:
            max_span = span
            max_at = float(start)
    if max_span > 15.0:
        warnings.append(
            f'Long cue span {max_span:.2f}s at {max_at:.2f}s (>15s); break up beats every 10-15s '
            'to protect retention.'
        )
    elif max_span > 12.0:
        warnings.append(
            f'Cue span {max_span:.2f}s at {max_at:.2f}s (>12s); verify a visual change or beat shift occurs within 10-15s.'
        )

    if ep.duration < 61:
        warnings.append(
            f'Duration {ep.duration}s is under 61s (ineligible for TikTok 61s+ Creator Rewards; raise to >=61s for TikTok monetization).'
        )

    return {
        'warnings': warnings,
        'first_cue_sec': first_sec,
        'first_cue_words': first_words,
        'max_beat_span_sec': round(max_span, 2),
        'tiktok_61s_ok': ep.duration >= 61,
        'youtube_midroll_ok': ep.duration >= 480,
    }


def check_captions(ep, cues, labels=None):
    """Validate each aligned group, even when the opening spans several captions."""
    ep.validate_script()
    if labels is None:
        labels = [label for _, text in ep.script for _, label in _groups(text.translate(TRANSLATE).split())]
    if not cues or cues[0][0] != 0 or [label for _, _, label in cues] != labels:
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
    return total_gap, longest_gap


def check_audio(ep, labels):
    folder = audio_dir(ep.id)
    cues = json.loads((folder / 'captions.json').read_text(encoding='utf-8'))
    total_gap, longest_gap = check_captions(ep, cues, labels)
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
    parser.add_argument('--strict-pacing', action='store_true', help='Fail if retention/duration heuristics emit warnings')
    args = parser.parse_args()
    ep = get_episode(args.story)
    try:
        labels, count = check_script(ep)
        pacing = check_pacing(ep)
        if args.strict_pacing and pacing['warnings']:
            raise ValueError('Pacing check failed: ' + ' | '.join(pacing['warnings']))
        if args.audio:
            total, longest = check_audio(ep, labels)
    except (ValueError, OSError, sf.LibsndfileError) as error:
        parser.error(str(error))
    print(f'PASS {ep.id}: {ep.voice}, {count} words, {count*60/ep.duration:.0f} WPM, '
          f'{len(labels)} captions' + (f', timing and 3 WAVs, gaps between lines: '
                                     f'{total:.2f}s total, {longest:.2f}s longest' if args.audio else ''))
    print(
        f"PACING: hook {pacing['first_cue_sec']:.2f}s ({pacing['first_cue_words']}w), "
        f"max beat span {pacing['max_beat_span_sec']:.2f}s, "
        f"TikTok 61s+={'YES' if pacing['tiktok_61s_ok'] else 'NO'}"
    )
    for note in pacing['warnings']:
        print(f'NOTE: {note}')

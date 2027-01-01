"""Check a private script before synthesis, or verify the finished stems and captions."""
import argparse
import json
import re

import numpy as np
import soundfile as sf

from audio import RATE, TRANSLATE, _groups
from narration import Narrator, PROFILES
from stories import EPISODES, audio_dir, get_episode


RULE8_PUNCT = (
    ('\u2014', 'em dash'),
    ('\u2013', 'en dash'),
    ('\u201c', 'curly double quote'),
    ('\u201d', 'curly double quote'),
    ('\u2018', 'curly single quote'),
    ('\u2019', 'curly single quote'),
)

FILTER_VERB_RE = re.compile(
    r'\b(noticed|realized|seemed to|felt terrified|felt a chill|felt cold|could tell that|knew immediately|suddenly)\b',
    re.IGNORECASE,
)
BINARY_CONTRAST_RE = re.compile(
    r"\b(wasn't|were not|weren't|not just|isn't)\b[^.!?]{2,60},\s*(it was|they were|it's|but)\b",
    re.IGNORECASE,
)
MORAL_ENDING_RE = re.compile(
    r"\b(and that's why|never ignore|that night i learned|from that day on|some doors|some things are better left|and i never went back)\b",
    re.IGNORECASE,
)
TIKTOK_MOD_RE = re.compile(
    r"\b(took off (his|her|their|its) face|ripped off (his|her|their|its) (face|skin|head)|skinned (alive|him|her)|beheaded|decapitated|slit (his|her|their) throat|suicide|killed (himself|herself|themselves))\b",
    re.IGNORECASE,
)


def check_prose(ep) -> dict:
    """Lint narration for common AI-prose tells, moral endings, hook moderation flags, and flat sentence cadence."""
    warnings: list[str] = []
    filter_hits: list[str] = []
    contrast_hits: list[str] = []
    moral_hits: list[str] = []
    mod_hits: list[str] = []
    flat_cadence = False

    script = list(getattr(ep, 'script', None) or [])
    for start, text in script[:2]:
        for m in TIKTOK_MOD_RE.finditer(text):
            mod_hits.append(f'{m.group(0)}@{start}s')
            warnings.append(
                f'TikTok moderation trigger phrase "{m.group(0)}" in opening hook at {start}s; '
                'graphic gore wording triggers slow review queues (imply dread clinically instead).'
            )
    for start, text in script:
        for m in FILTER_VERB_RE.finditer(text):
            hit = f'{m.group(0)}@{start}s'
            filter_hits.append(hit)
            warnings.append(f'Filter verb or filler "{m.group(0)}" at {start}s; show the physical cue directly.')
        for m in BINARY_CONTRAST_RE.finditer(text):
            snippet = m.group(0)
            contrast_hits.append(f'{snippet}@{start}s')
            warnings.append(f'Binary negation contrast "{snippet}" at {start}s; state what happened directly.')

    tail = script[-2:] if script else []
    for start, text in tail:
        for m in MORAL_ENDING_RE.finditer(text):
            moral_hits.append(f'{m.group(0)}@{start}s')
            warnings.append(f'Summary moral ending "{m.group(0)}" at {start}s; end cold on the image or twist.')

    full_text = ' '.join(text for _, text in script)
    lengths = [len(s.split()) for s in re.split(r'[.!?]+', full_text) if s.strip() and len(s.split()) >= 1]
    if len(lengths) >= 6:
        for i in range(len(lengths) - 4):
            win = lengths[i:i + 5]
            if min(win) >= 7 and max(win) - min(win) <= 2:
                flat_cadence = True
                warnings.append(
                    f'Flat sentence cadence across 5 consecutive lines ({win} words); '
                    'mix short 3-6 word punches with longer beats.'
                )
                break

    return {
        'warnings': warnings,
        'filter_verbs': filter_hits,
        'binary_contrasts': contrast_hits,
        'moral_endings': moral_hits,
        'moderation_flags': mod_hits,
        'flat_cadence': flat_cadence,
    }


def check_script(ep):
    ep.validate_script()
    recs = getattr(ep, 'recordings', None) or {}
    cues_covered = bool(ep.script) and all(recs.get(i) for i in range(len(ep.script)))
    if ep.voice in PROFILES:
        tok_voice = ep.voice
    elif ep.voice == 'auto' or cues_covered:
        tok_voice = 'classic'
    else:
        raise ValueError(f'Choose a voice from {", ".join(PROFILES)} (or "auto" / supply recordings for all cues)')
    tokenizer = Narrator(tok_voice).tokenizer
    labels = []
    count = 0
    for i, (start, text) in enumerate(ep.script):
        last = i + 1 == len(ep.script)
        end = ep.duration if last else ep.script[i + 1][0]
        if end - start <= (.42 if last else .16):
            raise ValueError(f'No speech time left at {start}s')
        for char, label in RULE8_PUNCT:
            if char in text:
                raise ValueError(f'Rule 8 violation at {start}s: replace {label} with straight ASCII punctuation')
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
    parser.add_argument('--strict-prose', action='store_true', help='Fail if AI-prose slop lint emits warnings')
    args = parser.parse_args()
    ep = get_episode(args.story)
    try:
        labels, count = check_script(ep)
        pacing = check_pacing(ep)
        prose = check_prose(ep)
        if args.strict_pacing and pacing['warnings']:
            raise ValueError('Pacing check failed: ' + ' | '.join(pacing['warnings']))
        if args.strict_prose and prose['warnings']:
            raise ValueError('Prose check failed: ' + ' | '.join(prose['warnings']))
        if args.audio:
            total, longest = check_audio(ep, labels)
    except (ValueError, OSError, sf.LibsndfileError) as error:
        parser.error(str(error))
    if ep.impact_cues:
        from vfx import cue_warnings, parse_cues
        cues = parse_cues(ep.impact_cues, ep.duration)
        print(f'IMPACT: {len(cues)} cue(s) at ' + ', '.join(f'{c.time:.2f}s' for c in cues))
        for note in cue_warnings(cues):
            print(f'IMPACT NOTE: {note}')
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
    if prose['warnings']:
        print(f"PROSE: {len(prose['warnings'])} warning(s)")
        for note in prose['warnings']:
            print(f'PROSE NOTE: {note}')
    else:
        print('PROSE: OK')

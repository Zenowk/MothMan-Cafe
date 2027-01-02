"""Ten-second scene gate: one finished scene must pass before any full render.

    studio.cmd src/scene_gate.py render ID --at 12.5        final voice, faces, motion and set, about 10 s
    studio.cmd src/scene_gate.py prompt ID                  brief for a fresh critic
    studio.cmd src/scene_gate.py verdict ID --reviewer NAME --heard --faces 4 --voice 4 --acting 4 --motion 4 --world 4 --hook 4 --note "..."
    studio.cmd src/scene_gate.py approve ID --note "..."    the creator's own yes
    studio.cmd src/scene_gate.py status ID

`render.py` calls require() before a full render, so skipping this file is not an option for an agent.
One critic can pass a take. Failing it takes two, because single scores wobble by a point.
A pass belongs to one clip. Changing the clip or the voice inside its window makes the pass stale.
Filming an identical clip again keeps the pass.
"""
import argparse
from datetime import datetime, timezone
import hashlib
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

import numpy as np
import soundfile as sf
from PIL import Image

from review_store import read_json, write_json
from stories import FPS, audio_dir, get_episode, publish_dir, published_dir, review_dir

ROOT = Path(__file__).resolve().parents[1]
GATE_DIR = ROOT / 'work' / 'scene-gate'
SHORTEST, LONGEST, DEFAULT = 8., 15., 10.
PASS_SCORE, MAX_TAKES, CRITICS = 4, 3, 2
# Frames an agent may cache before the gate, for 2-5 s motion tests.
FREE_SECONDS = 15
CRITERIA = {
    'faces': 'The face shows what the line means at that moment, and changes when the situation changes.',
    'voice': 'The delivery sounds like a person in this situation. No flat reading, no wrong stress.',
    'acting': 'The listener reacts before replying. Pose, gaze and voice carry the same feeling.',
    'motion': 'Weight, contact and timing hold up. No sliding, popping, clipping or floating.',
    'world': 'The place continues past the set: sky, depth and signs of life. Interiors show what lies outside.',
    'hook': 'A stranger would keep watching after these ten seconds.',
}


class GateClosed(RuntimeError):
    """A full render was requested before the scene passed."""


def folder(ep) -> Path:
    return GATE_DIR / ep.slug


def load(ep) -> dict:
    data = read_json(folder(ep) / 'gate.json', {})
    return data if isinstance(data, dict) and isinstance(data.get('takes'), list) else {'takes': []}


def _now():
    return datetime.now(timezone.utc).isoformat(timespec='seconds')


def _file_hash(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest() if Path(path).is_file() else ''


def _stem(ep) -> Path:
    return audio_dir(ep.id) / ('mix.wav' if ep.music_in_tiktok else 'clean.wav')


def voice_hash(ep, start, end) -> str:
    """Identity of the sound inside the window. A recast or remix elsewhere does not matter."""
    path = _stem(ep)
    if not path.is_file():
        return ''
    with sf.SoundFile(path) as wav:
        wav.seek(min(len(wav), round(start * wav.samplerate)))
        return hashlib.sha256(wav.read(round((end - start) * wav.samplerate), dtype='int16').tobytes()).hexdigest()


def window(ep, at, seconds=DEFAULT):
    """Check the chosen scene before spending a render on it."""
    if not SHORTEST <= seconds <= LONGEST:
        raise ValueError(f'The scene must run {SHORTEST:.0f}-{LONGEST:.0f} s')
    at = max(0., min(at, ep.duration - seconds))      # asking for the last words means the last ten seconds
    if seconds > ep.duration:
        raise ValueError(f'The scene must fit inside 0-{ep.duration} s')
    starts = [cue[0] for cue in ep.script]
    spoken = [s for s in starts if at <= s < at + seconds]
    if len(spoken) < 2:
        raise ValueError('Pick a window with at least two spoken lines, so a reaction can be judged')
    path = _stem(ep)
    if not path.is_file():
        raise ValueError(f'{path} is missing. The scene needs its final voice: run studio.cmd src/audio.py {ep.id}')
    with sf.SoundFile(path) as wav:
        wav.seek(round(at * wav.samplerate))
        if np.abs(wav.read(round(seconds * wav.samplerate))).max(initial=0) < .01:
            raise ValueError('The chosen window is silent')
    return at, at + seconds


def evaluate(ep) -> dict:
    """Decide the gate from disk. Nothing stored can claim a pass its clip no longer earns."""
    takes = load(ep)['takes']
    if not takes:
        return {'ok': False, 'state': 'missing', 'reason': 'No scene has been rendered yet', 'takes': 0, 'take': None}
    take = takes[-1]
    out = {'ok': False, 'takes': len(takes), 'take': take}
    if len(takes) >= MAX_TAKES and all((x.get('verdict') or {}).get('ok') is False for x in takes):
        return {**out, 'state': 'blocked', 'reason': f'{len(takes)} takes failed. Stop and show the creator: change the scene, the voice or the story'}
    clip = Path(take['clip'])
    if not clip.is_absolute():
        clip = ROOT / clip
    if _file_hash(clip) != take['clip_hash']:
        return {**out, 'state': 'stale', 'reason': 'The scene clip changed or is missing. Render it again'}
    if voice_hash(ep, take['start'], take['end']) != take['voice_hash']:
        return {**out, 'state': 'stale', 'reason': 'The voice in this scene changed after the clip was made. Render it again'}
    verdict = take.get('verdict')
    if not verdict:
        votes = take.get('votes') or []
        reason = f"{votes[-1]['reviewer']} failed it. A second fresh critic must judge it, without seeing these scores" if votes else 'The scene is waiting for a verdict'
        return {**out, 'state': 'waiting', 'reason': reason}
    if verdict['ok']:
        return {**out, 'ok': True, 'state': 'passed', 'reason': f"Passed by {verdict['reviewer']}"}
    return {**out, 'state': 'failed', 'reason': 'Fix first: ' + '; '.join(verdict['fixes'])}


def has_final_cut(ep) -> bool:
    """Cuts finished before this gate existed may still be polished."""
    return any((home(ep.id) / name).is_file() for home in (review_dir, publish_dir, published_dir)
               for name in ('TikTok.mp4', 'Scored.mp4', 'YouTube.mp4'))


def require(story, *, frames_dir=None, ranges=None, fps=FPS):
    """Raise GateClosed unless this render is allowed. Short range tests stay free."""
    ep = get_episode(story)
    gate = evaluate(ep)
    if gate['ok'] or (gate['state'] == 'missing' and has_final_cut(ep)):
        return gate
    if ranges and ranges != [None]:
        # Count what is already cached, so many short ranges cannot add up to a full render.
        cached = {int(p.stem[6:]) for p in Path(frames_dir).glob('frame_*.png')} if frames_dir and Path(frames_dir).is_dir() else set()
        cached.update(i for a, b in ranges for i in range(a, b))
        if len(cached) <= FREE_SECONDS * fps:
            return gate
    raise GateClosed(
        f"{story}: full render refused. {gate['reason']}.\n"
        f'  1. studio.cmd src/scene_gate.py render {story} --at SECONDS\n'
        f'  2. studio.cmd src/scene_gate.py prompt {story}   (give it to a fresh critic who can hear audio)\n'
        f'  3. Record the verdict, or ask the creator to watch the clip.')


def render(story, at, seconds=DEFAULT, *, width=1080, fps=24) -> dict:
    """Render the window with captions and final sound, the way the viewer will get it."""
    import imageio_ffmpeg
    from editor import load_captions
    from eevee_render import render_session
    import motion_qa
    from three_render import ThreeSession
    ep = get_episode(story)
    kit = str(getattr(ep, 'scene_module', '')).endswith('.json')
    if kit:
        import stage
        stage.remix(story)      # a sound effect may have moved since the mix
    start, end = window(ep, at, seconds)
    gate = evaluate(ep)
    if gate['state'] == 'blocked':
        raise GateClosed(f"{story}: {gate['reason']}. The creator can reopen it with: studio.cmd src/scene_gate.py reopen {story} --note \"...\"")
    data = load(ep)
    voted = gate['state'] == 'waiting' and gate['take'].get('votes')
    if voted and len(data['takes']) >= MAX_TAKES:
        raise GateClosed(f"{story}: {gate['reason']}. This was the last take")
    home = folder(ep)
    home.mkdir(parents=True, exist_ok=True)
    number = data.get('made', len(data['takes'])) + 1
    clip, sheet = home / f'take-{number}.mp4', home / f'take-{number}.jpg'
    size = (width, round(width * 16 / 9 / 2) * 2)
    source = ''
    if kit:
        source = stage.source_hash(story)      # before filming, so an edit made meanwhile still counts as an edit
    first, last = round(start * fps), round(end * fps)
    capture = {'eevee': render_session, 'three': ThreeSession}[ep.renderer]
    with TemporaryDirectory(dir=home) as temp:
        frames = Path(temp)
        if kit:
            # These are the film's own frames, so passing the gate also finishes this part of the film.
            from eevee_render import film_frames
            bank = ROOT / 'work' / 'frames' / f'{story}-9x16'
            film_frames(ep.scene_module, size, range(first, last), bank, fps, captions_data=load_captions(story), style=ep.style)
            for i, frame in enumerate(range(first, last)):
                os.link(bank / f'frame_{frame:06d}.png', frames / f'frame_{i:06d}.png')
        else:
            with capture(ep.scene_module, *size, style=ep.style, captions_data=load_captions(story)) as session:
                for i, frame in enumerate(range(first, last)):
                    session.render_image(frame / fps).save(frames / f'frame_{i:06d}.png', compress_level=1)
        motion = motion_qa.analyze_frames(frames)
        count = last - first
        tiles = [round(i * (count - 1) / 9) for i in range(10)]
        board = Image.new('RGB', (5 * 288, 2 * 512))
        for i, k in enumerate(tiles):
            with Image.open(frames / f'frame_{k:06d}.png') as im:
                board.paste(im.convert('RGB').resize((288, 512), Image.Resampling.LANCZOS), (i % 5 * 288, i // 5 * 512))
        board.save(sheet, quality=92)
        subprocess.run([
            imageio_ffmpeg.get_ffmpeg_exe(), '-y', '-v', 'error', '-framerate', str(fps), '-i', str(frames / 'frame_%06d.png'),
            '-ss', str(start), '-t', str(end - start), '-i', str(_stem(ep)), '-c:v', 'libx264', '-crf', '17', '-pix_fmt', 'yuv420p',
            '-c:a', 'aac', '-b:a', '192k', '-t', str(end - start), '-movflags', '+faststart', str(clip)], check=True)
    take = {
        'number': number, 'source': source, 'start': start, 'end': end, 'made_at': _now(), 'clip': clip.relative_to(ROOT).as_posix(),
        'sheet': sheet.relative_to(ROOT).as_posix(), 'clip_hash': _file_hash(clip), 'voice_hash': voice_hash(ep, start, end),
        'motion': {'ok': bool(motion.get('ok')), 'findings': [
            f"{f.get('kind')}: {f.get('detail', '')}" for f in motion.get('findings', []) if f.get('severity') == 'error'][:6]},
    }
    last = data['takes'][-1] if data['takes'] else {}
    if (last.get('verdict') or {}).get('ok') and all(last.get(k) == take[k] for k in ('start', 'end', 'clip_hash', 'voice_hash')):
        take.update({k: last[k] for k in ('verdict', 'votes') if k in last})      # the same picture and sound keep their pass
    # An unjudged or stale take is replaced. A failed one counts, and so does one dropped after a critic failed it.
    if voted:
        data['takes'][-1]['verdict'] = _decide(voted)
    elif data['takes'] and not ((data['takes'][-1].get('verdict') or {}).get('ok') is False):
        data['takes'].pop()
    data['takes'].append(take)
    data['made'] = number
    write_json(home / 'gate.json', data)
    kept = 'verdict' in take
    _checkpoint(ep, 'done' if kept else 'running', f'take {number} ' + ('is identical to the one that passed' if kept else 'waiting for a verdict'))
    return take


def _decide(votes) -> dict:
    """One verdict from the critics who judged a take."""
    last = votes[-1]
    return {**last, 'reviewer': ' and '.join(dict.fromkeys(v['reviewer'] for v in votes)) if not last['ok'] else last['reviewer'],
            'fixes': [] if last['ok'] else list(dict.fromkeys(f for v in votes for f in v['fixes']))}


def record_verdict(story, reviewer, scores, *, heard, note='', fixes=()) -> dict:
    """A pass needs every score at 4 or 5, a critic who heard the audio, and clean motion checks.

    The first failing critic asks for a second one. Measured motion errors fail at once: nobody can vote them away.
    """
    ep = get_episode(story)
    gate = evaluate(ep)
    if gate['state'] != 'waiting':
        raise ValueError(f"{story}: {gate['reason']}. This take is already decided")
    if set(scores) != set(CRITERIA) or any(type(v) is not int or not 1 <= v <= 5 for v in scores.values()):
        raise ValueError(f'Score each of {", ".join(CRITERIA)} from 1 to 5')
    if not reviewer.strip() or len(note.split()) < 6:
        raise ValueError('Name the reviewer and write a note that cites what happened at which second')
    if not heard:
        raise ValueError('This take needs a reviewer who can hear the clip')
    votes = gate['take'].get('votes') or []
    if reviewer.strip().lower() in {v['reviewer'].lower() for v in votes}:
        raise ValueError(f'{reviewer.strip()} already judged this take. Use a different fresh critic')
    low = [k for k, v in scores.items() if v < PASS_SCORE]
    fixes = [f.strip() for f in fixes if f.strip()]
    motion = gate['take'].get('motion') or {}
    if not motion.get('ok', True):
        fixes += motion.get('findings') or ['motion QA errors']
    clean = motion.get('ok', True)
    votes = [*votes, {
        'ok': not low and clean, 'reviewer': reviewer.strip(), 'scores': scores, 'heard': True,
        'note': note.strip(), 'fixes': [*(f'{k} scored {scores[k]}' for k in low), *fixes], 'at': _now()}]
    decided = votes[-1]['ok'] or not clean or len(votes) >= CRITICS
    return _store(ep, _decide(votes) if decided else None, votes)


def approve(story, note='') -> dict:
    """The creator watched it and said yes. This outranks every automatic score."""
    ep = get_episode(story)
    gate = evaluate(ep)
    if gate['state'] in ('missing', 'stale'):
        raise ValueError(f"{story}: {gate['reason']}")
    return _store(ep, {'ok': True, 'reviewer': 'creator', 'scores': {}, 'heard': True, 'note': note.strip(), 'fixes': [], 'at': _now()})


def reopen(story, note) -> dict:
    """Start the count again after the creator chose a new direction. Old takes stay on record."""
    ep = get_episode(story)
    if not note.strip():
        raise ValueError('Say what the creator decided to change')
    data = load(ep)
    data.setdefault('history', []).append({'takes': data['takes'], 'note': note.strip(), 'at': _now()})
    data['takes'] = []
    write_json(folder(ep) / 'gate.json', data)
    return evaluate(ep)


def _store(ep, verdict, votes=None):
    data = load(ep)
    if votes:
        data['takes'][-1]['votes'] = votes
    if verdict:
        data['takes'][-1]['verdict'] = verdict
    write_json(folder(ep) / 'gate.json', data)
    gate = evaluate(ep)
    _checkpoint(ep, {'passed': 'done', 'blocked': 'blocked', 'waiting': 'running'}.get(gate['state'], 'failed'), gate['reason'])
    return gate


def _checkpoint(ep, status, note):
    import daily_loop
    daily_loop.update_pipeline_stage(ep.slug, 'scene_gate', status, note)


def prompt(story) -> str:
    ep = get_episode(story)
    gate = evaluate(ep)
    if gate['state'] in ('missing', 'stale'):
        raise ValueError(f"{story}: {gate['reason']}")
    take = gate['take']
    lines = [f'- {t - take["start"]:.1f}s: {text}' for t, text in ((c[0], c[1]) for c in ep.script) if take['start'] <= t < take['end']]
    flags = ' '.join(f'--{k} N' for k in CRITERIA)
    return '\n'.join([
        f'Watch and listen to this scene: {ROOT / take["clip"]}', f'Stills: {ROOT / take["sheet"]}', '',
        'You did not make it. Judge only what you can see and hear. Ignore the plan, earlier scores and effort spent.',
        'Play it three times: muted, sound only, then together. If you cannot hear audio, say so and stop. Do not read gate.json or any earlier verdict.', '',
        'Lines, timed from the start of the clip:', *lines, '',
        'Score each from 1 to 5. 3 means a viewer would notice something off. 4 means it would hold up on a good channel.',
        *(f'- {k}: {v}' for k, v in CRITERIA.items()), '',
        'Name the weakest second and the one change that would help most. Then record it:',
        f'studio.cmd src/scene_gate.py verdict {story} --reviewer YOUR_NAME --heard {flags} --note "what happened at which second" --fix "one change"'])


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest='cmd', required=True)
    for name in ('render', 'prompt', 'verdict', 'approve', 'reopen', 'status'):
        c = sub.add_parser(name)
        c.add_argument('story')
        if name == 'render':
            c.add_argument('--at', type=float, required=True, help='scene start in seconds')
            c.add_argument('--seconds', type=float, default=DEFAULT)
            c.add_argument('--width', type=int, default=1080)
        elif name == 'verdict':
            c.add_argument('--reviewer', required=True)
            c.add_argument('--heard', action='store_true', help='the reviewer listened to the audio')
            for k, text in CRITERIA.items():
                c.add_argument('--' + k, type=int, required=True, help=text)
            c.add_argument('--note', required=True)
            c.add_argument('--fix', action='append', default=[])
        elif name in ('approve', 'reopen'):
            c.add_argument('--note', default='', required=name == 'reopen')
    a = p.parse_args(argv)
    try:
        if a.cmd == 'render':
            take = render(a.story, a.at, a.seconds, width=a.width)
            print(f"Scene take {take['number']}: {ROOT / take['clip']}\nStills: {ROOT / take['sheet']}")
            if 'verdict' in take:
                print('Nothing in this scene changed, so its pass still counts. No critic is needed.')
            print('Motion QA:', 'clean' if take['motion']['ok'] else '; '.join(take['motion']['findings']))
            return 0
        if a.cmd == 'prompt':
            print(prompt(a.story))
            return 0
        gate = {'verdict': lambda: record_verdict(a.story, a.reviewer, {k: getattr(a, k) for k in CRITERIA}, heard=a.heard, note=a.note, fixes=a.fix),
                'approve': lambda: approve(a.story, a.note), 'reopen': lambda: reopen(a.story, a.note),
                'status': lambda: evaluate(get_episode(a.story))}[a.cmd]()
    except (ValueError, GateClosed) as exc:
        print(exc)
        return 1
    print(f"SCENE GATE [{a.story}]: {gate['state'].upper()} ({gate['takes']} take(s)). {gate['reason']}")
    return 0 if gate['ok'] or a.cmd == 'reopen' else 1


if __name__ == '__main__':
    raise SystemExit(main())

"""Caption cue loader and streaming RGB-to-MP4 FFmpeg encoder."""
from contextlib import contextmanager
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

import imageio_ffmpeg
import soundfile as sf

from stories import FPS, audio_dir, get_episode, review_dir


def load_captions(story: str) -> list:
    ep = get_episode(story)
    path = audio_dir(story) / 'captions.json'
    cues = json.loads(path.read_text(encoding='utf-8'))
    if ep.style == 'roblox' and (not cues or cues[0][0] != 0 or cues[0][2] != 'IN THIS TOWN,'):
        raise ValueError(f'{path} must open with "IN THIS TOWN," at 0s')
    return cues


@contextmanager
def movie(story, width, height, scored=False, aspect='9:16', clean_only=False):
    """Encode top-down RGB24 frames cleanly into TikTok.mp4 / Scored.mp4 (9:16) or YouTube.mp4 (16:9)."""
    ep = get_episode(story)
    duration = ep.duration
    if duration < 60:
        raise ValueError('Episodes must run at least one minute')
    source = audio_dir(story)
    mix, clean = source / 'mix.wav', source / 'clean.wav'
    if aspect == '16:9':
        stems = (clean if clean_only else mix,)
    else:
        stems = (mix, clean) if scored else (mix if ep.music_in_tiktok else clean,)
    for stem in stems:
        info = sf.info(stem)
        expected_samples = duration * info.samplerate
        if info.frames != expected_samples:
            raise ValueError(f'{stem}: expected {expected_samples} sample frames, got {info.frames}')

    target = review_dir(story)
    target.mkdir(parents=True, exist_ok=True)
    frame_size = width * height * 3
    expected = duration * FPS
    count = 0
    ffmpeg = [imageio_ffmpeg.get_ffmpeg_exe(), '-hide_banner', '-loglevel', 'error', '-xerror']
    mux = [
        '-map', '0:v:0', '-map', '1:a:0',
        '-c:a', 'aac', '-b:a', '192k', '-ac', '2', '-ar', '48000',
        '-movflags', '+faststart',
    ]
    with TemporaryDirectory(dir=target) as temp:
        scored_out = Path(temp) / 'Scored.mp4'
        tiktok_out = Path(temp) / 'TikTok.mp4'
        youtube_out = Path(temp) / 'YouTube.mp4'
        if aspect == '16:9':
            primary = youtube_out
            primary_audio = clean if clean_only else mix
        else:
            primary = scored_out if scored else tiktok_out
            primary_audio = mix if scored or ep.music_in_tiktok else clean
        command = [
            *ffmpeg, '-f', 'rawvideo', '-pixel_format', 'rgb24', '-video_size', f'{width}x{height}',
            '-framerate', str(FPS), '-i', 'pipe:0', '-i', str(primary_audio),
            '-vf', 'scale=in_range=full:out_range=tv:out_color_matrix=bt709',
            '-c:v', 'libx264', '-preset', 'medium', '-crf', '16', '-pix_fmt', 'yuv420p',
            '-color_range', 'tv', '-colorspace', 'bt709', '-color_primaries', 'bt709', '-color_trc', 'bt709',
            *mux, str(primary),
        ]
        with subprocess.Popen(command, stdin=subprocess.PIPE) as encoder:
            def write(frame_bytes):
                nonlocal count
                if len(frame_bytes) != frame_size:
                    raise ValueError(f'Expected {frame_size} RGB bytes, got {len(frame_bytes)}')
                encoder.stdin.write(frame_bytes)
                count += 1

            yield write
            encoder.stdin.close()
            status = encoder.wait()
            if status:
                raise subprocess.CalledProcessError(status, command)
            if count != expected:
                raise ValueError(f'Expected {expected} frames, got {count}')
        if aspect == '9:16' and scored:
            tiktok_audio = mix if ep.music_in_tiktok else clean
            subprocess.run([
                *ffmpeg, '-nostdin', '-i', str(scored_out), '-i', str(tiktok_audio),
                '-c:v', 'copy', *mux, str(tiktok_out),
            ], check=True)
        outputs = (youtube_out,) if aspect == '16:9' else ((scored_out, tiktok_out) if scored else (tiktok_out,))
        for cut in outputs:
            cut.replace(target / cut.name)

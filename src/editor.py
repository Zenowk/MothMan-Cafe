"""Caption cue loader and streaming RGB-to-MP4 FFmpeg encoder."""
from contextlib import contextmanager
from functools import lru_cache
import json
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

import imageio_ffmpeg
import soundfile as sf

from check import check_captions
from stories import FPS, audio_dir, get_episode, review_dir

_CPU_H264 = ('-c:v', 'libx264', '-preset', 'fast', '-crf', '16')
_HW_PROBES = (
    ('h264_nvenc', ('-c:v', 'h264_nvenc', '-preset', 'p4', '-cq', '18')),
    ('h264_amf', ('-c:v', 'h264_amf', '-quality', 'balanced', '-rc', 'cqp', '-qp_i', '18', '-qp_p', '18')),
    ('h264_qsv', ('-c:v', 'h264_qsv', '-global_quality', '18')),
)


@lru_cache(maxsize=8)
def select_video_encoder(ffmpeg_exe: str, mode: str = 'auto') -> list[str]:
    """Pick a working hardware H.264 encoder when available, falling back cleanly to libx264."""
    pref = (mode or os.environ.get('STUDIO_VIDEO_ENCODER', 'auto')).strip().lower()
    if pref == 'cpu':
        return list(_CPU_H264)
    for name, args in _HW_PROBES:
        if pref not in ('auto', name):
            continue
        cmd = [
            ffmpeg_exe, '-hide_banner', '-loglevel', 'error',
            '-f', 'lavfi', '-i', 'color=c=black:s=64x64:d=0.1',
            '-frames:v', '1', *args, '-pix_fmt', 'yuv420p', '-f', 'null', '-',
        ]
        try:
            proc = subprocess.run(cmd, capture_output=True, timeout=5, check=False)
            if proc.returncode == 0:
                return list(args)
        except (OSError, subprocess.TimeoutExpired):
            continue
    return list(_CPU_H264)


def load_captions(story: str) -> list:
    ep = get_episode(story)
    path = audio_dir(story) / 'captions.json'
    cues = json.loads(path.read_text(encoding='utf-8'))
    check_captions(ep, cues)
    if ep.caption_y:
        # The midpoint picks the height, so a caption never moves while it is on screen.
        return [[a, b, label, [y for s, y in ep.caption_y if s <= (a + b) / 2][-1]] for a, b, label in cues]
    return cues


def _validate_stems(story: str, duration: int, scored: bool, aspect: str, clean_only: bool):
    ep = get_episode(story)
    source = audio_dir(story)
    mix, clean = source / 'mix.wav', source / 'clean.wav'
    if aspect == '16:9':
        stems = (clean if clean_only else mix,)
    else:
        stems = (mix, clean) if scored else (mix if ep.music_in_tiktok else clean,)
    expected_hits = ''
    if ep.impact_cues:
        from vfx import audio_signature, parse_cues
        expected_hits = audio_signature(parse_cues(ep.impact_cues, ep.duration))
    marker = source / 'impact.json'
    baked = json.loads(marker.read_text(encoding='utf-8'))['audio'] if marker.is_file() else ''
    if baked != expected_hits:
        raise ValueError(f'{story}: impact cues changed since the mix. Run studio.cmd src/audio.py {story}')
    for stem in stems:
        info = sf.info(stem)
        expected_samples = int(duration * info.samplerate)
        if info.frames != expected_samples:
            raise ValueError(f'{stem}: expected {expected_samples} sample frames, got {info.frames}')
    return ep, mix, clean


@contextmanager
def movie(story, width, height, scored=False, aspect='9:16', clean_only=False, fps: int | None = None):
    """Encode top-down RGB24 frames cleanly into TikTok.mp4 / Scored.mp4 (9:16) or YouTube.mp4 (16:9)."""
    ep = get_episode(story)
    duration = ep.duration
    if duration < 60:
        raise ValueError('Episodes must run at least one minute')
    ep, mix, clean = _validate_stems(story, duration, scored, aspect, clean_only)
    use_fps = int(fps or os.environ.get('STUDIO_FPS', str(FPS)))

    target = review_dir(story)
    target.mkdir(parents=True, exist_ok=True)
    frame_size = width * height * 3
    expected = int(duration * use_fps)
    count = 0
    ffmpeg_exe = imageio_ffmpeg.get_ffmpeg_exe()
    ffmpeg = [ffmpeg_exe, '-hide_banner', '-loglevel', 'error', '-xerror']
    vcodec = select_video_encoder(ffmpeg_exe)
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
            '-framerate', str(use_fps), '-i', 'pipe:0', '-i', str(primary_audio),
            '-vf', 'scale=in_range=full:out_range=tv:out_color_matrix=bt709',
            *vcodec, '-pix_fmt', 'yuv420p',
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


def encode_sequence(
    story: str,
    frames_dir: Path,
    width: int,
    height: int,
    *,
    fps: int | None = None,
    scored: bool = False,
    aspect: str = '9:16',
    clean_only: bool = False,
) -> None:
    """Feed a PNG frame sequence directly into FFmpeg (zero PIL decode/re-encode loop)."""
    ep = get_episode(story)
    duration = ep.duration
    if duration < 60:
        raise ValueError('Episodes must run at least one minute')
    ep, mix, clean = _validate_stems(story, duration, scored, aspect, clean_only)
    use_fps = int(fps or os.environ.get('STUDIO_FPS', str(FPS)))
    expected = int(duration * use_fps)
    frames_dir = Path(frames_dir)
    missing = [i for i in range(expected) if not (frames_dir / f'frame_{i:06d}.png').is_file()]
    if missing:
        raise FileNotFoundError(
            f'{frames_dir}: missing {len(missing)} frame(s) (first missing: {missing[0]:06d}).'
        )
    target = review_dir(story)
    target.mkdir(parents=True, exist_ok=True)
    ffmpeg_exe = imageio_ffmpeg.get_ffmpeg_exe()
    ffmpeg = [ffmpeg_exe, '-hide_banner', '-loglevel', 'error', '-xerror']
    vcodec = select_video_encoder(ffmpeg_exe)
    mux = [
        '-map', '0:v:0', '-map', '1:a:0',
        '-c:a', 'aac', '-b:a', '192k', '-ac', '2', '-ar', '48000',
        '-movflags', '+faststart',
    ]
    pattern = str(frames_dir / 'frame_%06d.png')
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
            *ffmpeg, '-nostdin', '-framerate', str(use_fps), '-start_number', '0',
            '-i', pattern, '-i', str(primary_audio),
            '-frames:v', str(expected),
            '-vf', f'scale={width}:{height}:in_range=full:out_range=tv:out_color_matrix=bt709',
            *vcodec, '-pix_fmt', 'yuv420p',
            '-color_range', 'tv', '-colorspace', 'bt709', '-color_primaries', 'bt709', '-color_trc', 'bt709',
            *mux, str(primary),
        ]
        subprocess.run(command, check=True)
        if aspect == '9:16' and scored:
            tiktok_audio = mix if ep.music_in_tiktok else clean
            subprocess.run([
                *ffmpeg, '-nostdin', '-i', str(scored_out), '-i', str(tiktok_audio),
                '-c:v', 'copy', *mux, str(tiktok_out),
            ], check=True)
        outputs = (youtube_out,) if aspect == '16:9' else ((scored_out, tiktok_out) if scored else (tiktok_out,))
        for cut in outputs:
            cut.replace(target / cut.name)

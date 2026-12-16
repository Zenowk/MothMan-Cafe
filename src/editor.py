"""Timed punch captions and a streaming, bottom-up RGB to MP4 edit."""
from bisect import bisect_right
from contextlib import contextmanager
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

import imageio_ffmpeg
from PIL import Image, ImageDraw, ImageFont
import soundfile as sf

from stories import FPS, audio_dir, get_episode, review_dir

FONT = Path(__file__).resolve().parents[1] / 'assets' / 'font' / 'Montserrat.ttf'


class Captions:
    def __init__(self, story):
        ep = get_episode(story)
        path = audio_dir(story) / 'captions.json'
        self.cues = json.loads(path.read_text(encoding='utf-8'))
        if ep.style == 'roblox' and (not self.cues or self.cues[0][0] != 0 or self.cues[0][2] != 'IN THIS TOWN,'):
            raise ValueError(f'{path} must open with "IN THIS TOWN," at 0s')
        self.starts = [start for start, _, _ in self.cues]
        self.font = ImageFont.truetype(FONT, 90)
        self.font.set_variation_by_axes([900])
        self.texture = self.text = None

    def _label(self, text):
        # Only shrink lines that exceed the title-safe box, never enlarge short words.
        font = self.font
        left, top, right, bottom = font.getbbox(text)
        fit = min(960 / max(1, right - left), 100 / max(1, bottom - top))
        if fit < 1:
            font = font.font_variant(size=int(font.size * fit))
            font.set_variation_by_axes([900])
            left, top, right, bottom = font.getbbox(text)

        image = Image.new('RGBA', (1024, 128))
        draw = ImageDraw.Draw(image)
        x = (1024 - left - right) // 2
        y = (128 - top - bottom) // 2
        draw.rectangle((x + left - 14, y + top - 10, x + right + 13, y + bottom + 9), fill='black')
        draw.text((x, y), text, font=font, fill='white')
        return image

    def apply(self, stage, t):
        index = bisect_right(self.starts, t) - 1
        if index < 0 or t >= self.cues[index][1]:
            stage.caption = (0., 0.)
            return
        start, _, text = self.cues[index]
        if stage.label is not self.texture or text != self.text:
            image = self._label(text)
            stage.label.write(image.tobytes())
            self.texture, self.text = stage.label, text

        # 90 px Montserrat Black at this texture scale has a ~54 px cap height at 1080p.
        u = min((t - start) / .15, 1.) - 1.
        pop = 1. + u * u * (.38 * u + .28)
        base_scale = .44 if stage.size[0] > stage.size[1] else .79
        stage.caption = (base_scale * pop, min(1., .92 + 2.4 * (t - start)))


@contextmanager
def movie(story, width, height, scored=False, aspect='9:16', clean_only=False):
    """Encode the picture cleanly, defaulting to TikTok.mp4 (9:16) or YouTube.mp4 (16:9)."""
    ep = get_episode(story)
    duration = ep.duration
    if duration < 60:
        raise ValueError('Episodes must run at least one minute')
    source = audio_dir(story)
    mix, clean = source / 'mix.wav', source / 'clean.wav'
    if aspect == '16:9':
        stems = (clean if clean_only else mix,)
    else:
        stems = (mix, clean) if scored else (clean,)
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
            primary_audio = mix if scored else clean
        command = [
            *ffmpeg, '-f', 'rawvideo', '-pixel_format', 'rgb24', '-video_size', f'{width}x{height}',
            '-framerate', str(FPS), '-i', 'pipe:0', '-i', str(primary_audio),
            '-vf', 'vflip,scale=in_range=full:out_range=tv:out_color_matrix=bt709',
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
            subprocess.run([
                *ffmpeg, '-nostdin', '-i', str(scored_out), '-i', str(clean),
                '-c:v', 'copy', *mux, str(tiktok_out),
            ], check=True)
        outputs = (youtube_out,) if aspect == '16:9' else ((scored_out, tiktok_out) if scored else (tiktok_out,))
        for cut in outputs:
            cut.replace(target / cut.name)

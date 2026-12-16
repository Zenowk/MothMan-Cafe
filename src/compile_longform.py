"""Compile 16:9 episodes or local MP4s into an 8-10+ min YouTube Long-Form video with chapters."""
from __future__ import annotations

import argparse
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory

import imageio_ffmpeg
from PIL import Image, ImageDraw, ImageFont

import render as episode_render
from stories import FPS, get_episode, review_dir

FONT_PATH = Path(__file__).resolve().parents[1] / 'assets' / 'font' / 'Montserrat.ttf'


def _load_font(size: int, weight: int = 800):
    if FONT_PATH.is_file():
        f = ImageFont.truetype(FONT_PATH, size)
        f.set_variation_by_axes([weight])
        return f
    return ImageFont.load_default()


def format_timestamp(seconds: float) -> str:
    total = max(0, int(round(seconds)))
    hrs, rem = divmod(total, 3600)
    mins, secs = divmod(rem, 60)
    if hrs > 0:
        return f'{hrs}:{mins:02d}:{secs:02d}'
    return f'{mins}:{secs:02d}'


def probe_media(ffmpeg_exe: str, path: Path) -> dict:
    proc = subprocess.run(
        [ffmpeg_exe, '-hide_banner', '-i', str(path)],
        capture_output=True,
        text=True,
        encoding='utf-8',
        errors='replace',
    )
    info = proc.stderr or ''
    m_dur = re.search(r'Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)', info)
    if not m_dur:
        raise RuntimeError(f'Could not determine duration for {path}\n{info}')
    duration = int(m_dur.group(1)) * 3600 + int(m_dur.group(2)) * 60 + float(m_dur.group(3))
    has_audio = bool(re.search(r'Stream\s+#\d+:\d+.*:\s*Audio:', info))
    return {'duration': duration, 'has_audio': has_audio}


def _render_card_png(path: Path, badge: str, heading: str, subheading: str = '') -> None:
    im = Image.new('RGB', (1920, 1080), (11, 14, 22))
    draw = ImageDraw.Draw(im)

    # Subtle radial-like vignette framing bars
    draw.rectangle((64, 64, 1856, 1016), outline=(36, 44, 62), width=2)

    y = 395
    if badge:
        bf = _load_font(34, 800)
        l, t, r, b = bf.getbbox(badge.upper())
        pw, ph = (r - l) + 54, (b - t) + 22
        x0, y0 = 960 - pw // 2, y - ph // 2
        draw.rounded_rectangle((x0, y0, x0 + pw, y0 + ph), 18, fill=(196, 36, 42))
        draw.text((960, y - 2), badge.upper(), font=bf, fill=(255, 255, 255), anchor='mm')
        y += ph // 2 + 78

    tf = _load_font(84, 900)
    words = heading.upper().split()
    lines: list[str] = []
    cur = ''
    for w in words:
        trial = f'{cur} {w}'.strip()
        if tf.getlength(trial) <= 1560 or not cur:
            cur = trial
        else:
            lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)

    for line in lines[:3]:
        draw.text((960, y), line, font=tf, fill=(244, 246, 250), anchor='mm')
        y += 98

    if subheading:
        sf = _load_font(36, 600)
        draw.text((960, y + 18), subheading, font=sf, fill=(176, 186, 206), anchor='mm')

    im.save(path, quality=95)


def _encode_card_clip(ffmpeg_exe: str, png_path: Path, out_mp4: Path, duration: float) -> float:
    cmd = [
        ffmpeg_exe, '-hide_banner', '-loglevel', 'error', '-y',
        '-loop', '1', '-t', f'{duration:.3f}', '-i', str(png_path),
        '-f', 'lavfi', '-t', f'{duration:.3f}', '-i', 'anullsrc=channel_layout=stereo:sample_rate=48000',
        '-vf', f'fps={FPS},format=yuv420p',
        '-c:v', 'libx264', '-preset', 'medium', '-crf', '16', '-pix_fmt', 'yuv420p',
        '-color_range', 'tv', '-colorspace', 'bt709', '-color_primaries', 'bt709', '-color_trc', 'bt709',
        '-c:a', 'aac', '-b:a', '192k', '-ac', '2', '-ar', '48000',
        '-shortest', str(out_mp4),
    ]
    subprocess.run(cmd, check=True)
    return probe_media(ffmpeg_exe, out_mp4)['duration']


def _normalize_segment(ffmpeg_exe: str, src_mp4: Path, out_mp4: Path, *, normalize_audio: bool) -> float:
    meta = probe_media(ffmpeg_exe, src_mp4)
    vf = (
        f'scale=1920:1080:force_original_aspect_ratio=decrease,'
        f'pad=1920:1080:(ow-iw)/2:(oh-ih)/2:color=#0b0e16,'
        f'fps={FPS},setsar=1,format=yuv420p'
    )
    cmd = [ffmpeg_exe, '-hide_banner', '-loglevel', 'error', '-y', '-i', str(src_mp4)]
    if not meta['has_audio']:
        cmd.extend(['-f', 'lavfi', '-t', f"{meta['duration']:.3f}", '-i', 'anullsrc=channel_layout=stereo:sample_rate=48000'])
    cmd.extend([
        '-map', '0:v:0',
        '-map', '0:a:0' if meta['has_audio'] else '1:a:0',
        '-vf', vf,
    ])
    if normalize_audio and meta['has_audio']:
        cmd.extend(['-af', 'loudnorm=I=-16:TP=-1.5:LRA=11'])
    cmd.extend([
        '-c:v', 'libx264', '-preset', 'medium', '-crf', '16', '-pix_fmt', 'yuv420p',
        '-color_range', 'tv', '-colorspace', 'bt709', '-color_primaries', 'bt709', '-color_trc', 'bt709',
        '-c:a', 'aac', '-b:a', '192k', '-ac', '2', '-ar', '48000',
        '-shortest', str(out_mp4),
    ])
    subprocess.run(cmd, check=True)
    return probe_media(ffmpeg_exe, out_mp4)['duration']


def compile_longform(
    sources: list[tuple[Path, str]],
    out_path: Path,
    *,
    anthology_title: str = '',
    card_sec: float = 1.6,
    normalize_audio: bool = True,
) -> dict:
    if not sources:
        raise ValueError('Provide at least one episode ID or video file.')

    ffmpeg_exe = imageio_ffmpeg.get_ffmpeg_exe()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    chapters_path = out_path.parent / 'youtube-chapters.txt'

    segments: list[Path] = []
    chapters: list[tuple[float, str]] = []
    cursor = 0.0

    with TemporaryDirectory(dir=out_path.parent) as tmp:
        tmp_dir = Path(tmp)
        for idx, (src_mp4, title) in enumerate(sources, start=1):
            if not src_mp4.is_file():
                raise FileNotFoundError(f'Missing input video: {src_mp4}')

            chapter_start = cursor
            if card_sec > 0:
                png = tmp_dir / f'card_{idx:02d}.png'
                card_mp4 = tmp_dir / f'card_{idx:02d}.mp4'
                sub = anthology_title if idx == 1 and anthology_title else ''
                _render_card_png(png, f'CHAPTER {idx}', title, sub)
                card_dur = _encode_card_clip(ffmpeg_exe, png, card_mp4, card_sec)
                segments.append(card_mp4)
                cursor += card_dur

            seg_mp4 = tmp_dir / f'seg_{idx:02d}.mp4'
            seg_dur = _normalize_segment(ffmpeg_exe, src_mp4, seg_mp4, normalize_audio=normalize_audio)
            segments.append(seg_mp4)
            chapters.append((chapter_start, title))
            cursor += seg_dur

        concat_txt = tmp_dir / 'concat.txt'
        concat_lines = [f"file '{seg.resolve().as_posix()}'" for seg in segments]
        concat_txt.write_text('\n'.join(concat_lines) + '\n', encoding='utf-8')

        tmp_out = tmp_dir / out_path.name
        subprocess.run([
            ffmpeg_exe, '-hide_banner', '-loglevel', 'error', '-y',
            '-f', 'concat', '-safe', '0', '-i', str(concat_txt),
            '-c', 'copy', '-movflags', '+faststart', str(tmp_out),
        ], check=True)
        tmp_out.replace(out_path)

    total_sec = probe_media(ffmpeg_exe, out_path)['duration']
    chapter_lines = [f'{format_timestamp(ts)} {label}' for ts, label in chapters]
    chapters_path.write_text('\n'.join(chapter_lines) + '\n', encoding='utf-8')
    return {
        'out': str(out_path),
        'chapters_file': str(chapters_path),
        'chapters': chapter_lines,
        'duration_sec': round(total_sec, 2),
        'duration_formatted': format_timestamp(total_sec),
        'midroll_eligible': total_sec >= 480.0,
    }


def _resolve_inputs(args) -> list[tuple[Path, str]]:
    items: list[tuple[Path, str]] = []
    if args.episodes:
        for ep_id in args.episodes:
            ep = get_episode(ep_id)
            yt_mp4 = review_dir(ep_id) / 'YouTube.mp4'
            if not yt_mp4.is_file():
                if args.render_missing:
                    episode_render.run(ep_id, preview=False, aspect='16:9', no_captions=args.no_captions)
                else:
                    raise FileNotFoundError(
                        f'Missing {yt_mp4}. Render 16:9 first with `studio.cmd src/render.py {ep_id} --aspect 16:9` '
                        'or pass --render-missing.'
                    )
            items.append((yt_mp4, ep.title))
    if args.files:
        custom_titles = args.titles or []
        for idx, fpath in enumerate(args.files):
            title = custom_titles[idx] if idx < len(custom_titles) else fpath.stem.replace('-', ' ').replace('_', ' ')
            items.append((fpath, title))
    return items


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--episodes', nargs='+', help='Registered episode IDs to include in order')
    parser.add_argument('--files', nargs='+', type=Path, help='Local 16:9 MP4 files to include in order')
    parser.add_argument('--titles', nargs='+', help='Optional chapter titles matching --files')
    parser.add_argument('--out', required=True, type=Path, help='Output compilation MP4 path')
    parser.add_argument('--title', default='', help='Optional anthology subtitle shown on Chapter 1 card')
    parser.add_argument('--card-sec', type=float, default=1.6, help='Chapter title card duration in seconds (0 to skip)')
    parser.add_argument('--render-missing', action='store_true', help='Render missing 16:9 YouTube.mp4 cuts automatically')
    parser.add_argument('--no-captions', action='store_true', help='With --render-missing, render clean caption-free 16:9 masters')
    parser.add_argument('--no-normalize', action='store_true', help='Skip per-chapter EBU R128 loudness normalization')
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if not args.episodes and not args.files:
        parser.error('Specify --episodes ID [ID ...] and/or --files PATH [PATH ...].')
    try:
        sources = _resolve_inputs(args)
        result = compile_longform(
            sources,
            args.out,
            anthology_title=args.title,
            card_sec=args.card_sec,
            normalize_audio=not args.no_normalize,
        )
    except Exception as exc:
        print(f'ERROR: {exc}')
        return 1

    print(f"Compiled YouTube Long-Form -> {result['out']}")
    print(f"Chapters saved             -> {result['chapters_file']}")
    for line in result['chapters']:
        print(f'  {line}')
    if result['midroll_eligible']:
        print(f"PASS: {result['duration_formatted']} (>= 8:00 YouTube mid-roll eligible)")
    else:
        print(f"NOTE: {result['duration_formatted']} (under 8:00 mid-roll threshold; add 1-2 chapters to unlock mid-roll ads)")
    return 0


if __name__ == '__main__':
    raise SystemExit(main())

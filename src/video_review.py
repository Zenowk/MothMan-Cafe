"""Extract media specs, audio telemetry, visual anomaly flags, and timeline sheets from any rendered video."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys

import imageio_ffmpeg
import numpy as np
from PIL import Image, ImageDraw, ImageFont
import lighting

ROOT = Path(__file__).resolve().parent.parent
FONT_PATH = ROOT / 'assets' / 'font' / 'Montserrat.ttf'


def _load_font(size: int = 16):
    if FONT_PATH.is_file():
        f = ImageFont.truetype(FONT_PATH, size)
        f.set_variation_by_axes([800])
        return f
    return ImageFont.load_default()


def probe_video(ffmpeg_exe: str, video_path: Path) -> dict:
    proc = subprocess.run(
        [ffmpeg_exe, '-hide_banner', '-i', str(video_path)],
        capture_output=True,
        text=True,
        encoding='utf-8',
        errors='replace',
    )
    info = proc.stderr or ''
    m_dur = re.search(r'Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)', info)
    duration = 0.0
    if m_dur:
        duration = int(m_dur.group(1)) * 3600 + int(m_dur.group(2)) * 60 + float(m_dur.group(3))

    m_vid = re.search(r'Stream\s+#\d+:\d+.*Video:\s*([^,\n]+).*?(\d{3,4})x(\d{3,4})', info)
    codec = m_vid.group(1).strip() if m_vid else 'unknown'
    width = int(m_vid.group(2)) if m_vid else 0
    height = int(m_vid.group(3)) if m_vid else 0
    m_fps = re.search(r'(\d+(?:\.\d+)?)\s*fps', info)
    fps = float(m_fps.group(1)) if m_fps else 0.0

    m_aud = re.search(r'Stream\s+#\d+:\d+.*Audio:\s*([^\n]+)', info)
    audio_stream = m_aud.group(1).strip() if m_aud else None

    if width and height:
        aspect = '16:9' if width > height else ('9:16' if height > width else '1:1')
    else:
        aspect = 'unknown'

    return {
        'duration_sec': round(duration, 2),
        'width': width,
        'height': height,
        'aspect': aspect,
        'fps': fps,
        'video_codec': codec,
        'audio_stream': audio_stream,
        'tiktok_61s_eligible': duration >= 61.0,
        'youtube_midroll_eligible': duration >= 480.0,
    }


def analyze_audio(ffmpeg_exe: str, video_path: Path, has_audio: bool, duration_sec: float) -> dict:
    if not has_audio:
        return {
            'mean_volume_db': None,
            'max_volume_db': None,
            'silences': [],
            'flags': ['missing_audio_stream'],
        }
    proc = subprocess.run(
        [
            ffmpeg_exe, '-hide_banner', '-i', str(video_path),
            '-af', 'volumedetect,silencedetect=noise=-45dB:d=1.2',
            '-f', 'null', '-',
        ],
        capture_output=True,
        text=True,
        encoding='utf-8',
        errors='replace',
    )
    err = proc.stderr or ''
    m_mean = re.search(r'mean_volume:\s*(-?\d+(?:\.\d+)?)\s*dB', err)
    m_max = re.search(r'max_volume:\s*(-?\d+(?:\.\d+)?)\s*dB', err)
    mean_db = float(m_mean.group(1)) if m_mean else None
    max_db = float(m_max.group(1)) if m_max else None

    silences: list[dict] = []
    open_start: float | None = None
    for line in err.splitlines():
        ms = re.search(r'silence_start:\s*(\d+(?:\.\d+)?)', line)
        if ms:
            open_start = float(ms.group(1))
        me = re.search(r'silence_end:\s*(\d+(?:\.\d+)?)\s*\|\s*silence_duration:\s*(\d+(?:\.\d+)?)', line)
        if me:
            end_t = float(me.group(1))
            dur_t = float(me.group(2))
            silences.append({
                'start': round(open_start if open_start is not None else max(0.0, end_t - dur_t), 2),
                'end': round(end_t, 2),
                'duration': round(dur_t, 2),
                'trailing': duration_sec > 0 and end_t >= duration_sec - 0.15,
            })
            open_start = None

    flags: list[str] = []
    if max_db is not None and max_db >= -0.5:
        flags.append(f'audio_clipping_risk (max_volume={max_db:.1f} dB)')
    if mean_db is not None and mean_db < -28.0:
        flags.append(f'audio_too_quiet (mean_volume={mean_db:.1f} dB)')
    for s in silences:
        tag = 'trailing_silence' if s['trailing'] else 'mid_video_silence'
        flags.append(f"{tag} ({s['start']:.2f}s-{s['end']:.2f}s, {s['duration']:.2f}s)")

    return {
        'mean_volume_db': mean_db,
        'max_volume_db': max_db,
        'silences': silences,
        'flags': flags,
    }


def _extract_timeline_frames(ffmpeg_exe: str, video_path: Path, frames_dir: Path, fps: float, scale_w: int) -> list[Path]:
    frames_dir.mkdir(parents=True, exist_ok=True)
    for old in frames_dir.glob('f_*.png'):
        old.unlink()
    subprocess.run(
        [
            ffmpeg_exe, '-hide_banner', '-loglevel', 'error', '-y',
            '-i', str(video_path),
            '-vf', f'fps={fps}:round=up,scale={scale_w}:-2',
            str(frames_dir / 'f_%04d.png'),
        ],
        check=True,
    )
    return sorted(frames_dir.glob('f_*.png'))


def _analyze_frame_metrics(paths: list[Path], fps: float) -> list[dict]:
    records: list[dict] = []
    prev_arr: np.ndarray | None = None
    for idx, p in enumerate(paths):
        im = Image.open(p).convert('RGB')
        arr = np.asarray(im, dtype=np.float32)
        h = arr.shape[0]
        luma_arr = 0.299 * arr[:, :, 0] + 0.587 * arr[:, :, 1] + 0.114 * arr[:, :, 2]
        mean_luma = float(np.mean(luma_arr))

        clipped_white = (arr[:, :, 0] >= 248) & (arr[:, :, 1] >= 248) & (arr[:, :, 2] >= 248)
        clipped_white_pct = float(np.mean(clipped_white) * 100.0)

        upper = luma_arr[: max(2, int(h * 0.6)), :]
        gx = np.abs(np.diff(upper, axis=1, prepend=upper[:, :1]))
        gy = np.abs(np.diff(upper, axis=0, prepend=upper[:1, :]))
        flat_upper_pct = float(np.mean((gx + gy) < 4.0) * 100.0)

        diff = float(np.mean(np.abs(arr - prev_arr))) if prev_arr is not None else None
        prev_arr = arr

        t_sec = round(idx / fps, 2)
        flags: list[str] = []
        if mean_luma < 18.0:
            flags.append('too_dark')
        if clipped_white_pct > 6.0:
            flags.append('blown_out_highlights')
        if flat_upper_pct > 68.0 and mean_luma >= 18.0 and clipped_white_pct <= 6.0:
            flags.append('possible_missing_set_or_void')
        if diff is not None and diff < 0.8:
            flags.append('near_frozen_frame')

        records.append({
            'index': idx,
            't': t_sec,
            'path': str(p),
            'mean_luma': round(mean_luma, 1),
            'clipped_white_pct': round(clipped_white_pct, 2),
            'flat_upper_pct': round(flat_upper_pct, 1),
            'frame_diff': round(diff, 2) if diff is not None else None,
            'flags': flags,
        })
    return records


def _build_sheets(records: list[dict], out_dir: Path, aspect: str) -> list[str]:
    if not records:
        return []
    cols = 6
    per_sheet = 36
    tw, th = (320, 180) if aspect == '16:9' else (240, 426)
    font = _load_font(15)
    sheet_paths: list[str] = []

    for s_idx in range(0, len(records), per_sheet):
        chunk = records[s_idx : s_idx + per_sheet]
        rows = (len(chunk) + cols - 1) // cols
        sheet = Image.new('RGB', (cols * tw, rows * th), (12, 15, 22))
        draw = ImageDraw.Draw(sheet)
        for i, rec in enumerate(chunk):
            r, c = divmod(i, cols)
            x0, y0 = c * tw, r * th
            im = Image.open(rec['path']).convert('RGB').resize((tw, th), Image.Resampling.LANCZOS)
            sheet.paste(im, (x0, y0))

            non_freeze_flags = [f for f in rec['flags'] if f != 'near_frozen_frame']
            badge_col = (210, 44, 44) if non_freeze_flags else ((210, 130, 30) if rec['flags'] else (12, 15, 22))
            text_col = (255, 255, 255) if rec['flags'] else (255, 226, 118)
            label = f"t={rec['t']:.0f}s" if rec['t'] == int(rec['t']) else f"t={rec['t']:.1f}s"
            draw.rectangle((x0, y0, x0 + 82, y0 + 26), fill=badge_col)
            draw.text((x0 + 8, y0 + 13), label, font=font, fill=text_col, anchor='lm')
            if non_freeze_flags:
                draw.rectangle((x0, y0, x0 + tw - 1, y0 + th - 1), outline=(220, 50, 50), width=2)

        sheet_num = s_idx // per_sheet + 1
        out_path = out_dir / f'sheet_{sheet_num}.jpg'
        sheet.save(out_path, quality=92)
        sheet_paths.append(str(out_path))
    return sheet_paths


def _capture_full_still(ffmpeg_exe: str, video_path: Path, t_sec: float, out_path: Path) -> str | None:
    subprocess.run(
        [
            ffmpeg_exe, '-hide_banner', '-loglevel', 'error', '-y',
            '-ss', f'{max(0.0, t_sec):.2f}', '-i', str(video_path),
            '-frames:v', '1', str(out_path),
        ],
        check=True,
    )
    return str(out_path) if out_path.is_file() else None


def _review_key(video_path, fps, inspect_times, ffmpeg):
    # A retake can replace the same filename and preserve its duration and timestamps.
    digest = hashlib.sha256()
    for path in (video_path, Path(__file__), Path(lighting.__file__)):
        with path.open('rb') as stream:
            for block in iter(lambda: stream.read(1024 * 1024), b''):
                digest.update(block)
    digest.update(repr((str(video_path.resolve()), float(fps), inspect_times or [],
                        ffmpeg, Path(ffmpeg).stat().st_mtime_ns if Path(ffmpeg).is_file() else None)).encode())
    return digest.hexdigest()


def _cached_review(folder, key):
    try:
        report = json.loads((folder / 'report.json').read_text(encoding='utf-8'))
        if report['review_key'] != key or Path(report['out_dir']).resolve() != folder.resolve():
            return None
        files = [*report['sheets'], *report['key_stills'].values(), report['lighting_sheet']]
        count = report['visual_summary']['samples']
        if count < 1 or not report['sheets'] or 'frame1_0.0s' not in report['key_stills']:
            return None
        files.extend(folder / 'frames' / f'f_{i:04d}.png' for i in range(1, count + 1))
        if all(Path(p).is_file() and Path(p).stat().st_size for p in files):
            return report
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return None


def review_video(
    video_path: Path,
    *,
    out_dir: Path | None = None,
    fps: float = 1.0,
    inspect_times: list[float] | None = None,
    refresh: bool = False,
) -> dict:
    if not video_path.is_file():
        raise FileNotFoundError(f'Video not found: {video_path}')

    ffmpeg_exe = imageio_ffmpeg.get_ffmpeg_exe()
    if out_dir is None:
        safe_slug = f'{video_path.parent.name}_{video_path.stem}'.replace(' ', '_')
        out_dir = ROOT / 'work' / 'video-review' / safe_slug
    out_dir.mkdir(parents=True, exist_ok=True)
    key = _review_key(video_path, fps, inspect_times, ffmpeg_exe)
    if not refresh:
        cached = _cached_review(out_dir, key)
        if cached:
            return cached
    # An interrupted rebuild must never validate an older report against partial new sheets.
    report_path = out_dir / 'report.json'
    report_path.unlink(missing_ok=True)

    meta = probe_video(ffmpeg_exe, video_path)
    aud = analyze_audio(ffmpeg_exe, video_path, meta['audio_stream'] is not None, meta['duration_sec'])

    scale_w = 480 if meta['aspect'] == '16:9' else 360
    frame_paths = _extract_timeline_frames(ffmpeg_exe, video_path, out_dir / 'frames', fps, scale_w)
    records = _analyze_frame_metrics(frame_paths, fps)
    sheets = _build_sheets(records, out_dir, meta['aspect'])
    if not records:
        raise ValueError('No timeline frames decoded')
    picks = np.linspace(0, len(records)-1, min(12, len(records)), dtype=int)
    proof = []
    for i in picks:
        with Image.open(records[i]['path']) as im:
            proof.append((records[i]['t'], im.convert('RGB')))
    light_path = out_dir / 'lighting.jpg'
    lighting.light_sheet(proof, meta['aspect']).save(light_path, quality=94)

    # Aggregate visual findings
    too_dark = [r['t'] for r in records if 'too_dark' in r['flags']]
    blown_white = [r['t'] for r in records if 'blown_out_highlights' in r['flags']]
    void_suspects = [r['t'] for r in records if 'possible_missing_set_or_void' in r['flags']]

    frozen_runs: list[tuple[float, float]] = []
    run_start: float | None = None
    last_t: float | None = None
    for r in records:
        if 'near_frozen_frame' in r['flags']:
            if run_start is None:
                run_start = r['t']
            last_t = r['t']
        else:
            if run_start is not None and last_t is not None and last_t > run_start:
                frozen_runs.append((run_start, last_t))
            run_start = None
    if run_start is not None and last_t is not None and last_t > run_start:
        frozen_runs.append((run_start, last_t))

    # Extract full-res Frame 1, 1.0s hook, worst anomalies, and ending frame
    key_stills: dict[str, str] = {}
    targets: list[tuple[str, float]] = [('frame1_0.0s', 0.0)]
    if meta['duration_sec'] > 1.2:
        targets.append(('hook_1.0s', 1.0))
    if too_dark:
        worst_dark = min((r for r in records if 'too_dark' in r['flags']), key=lambda r: r['mean_luma'])
        targets.append((f"worst_dark_{worst_dark['t']:.1f}s", worst_dark['t']))
    if blown_white:
        worst_bright = max((r for r in records if 'blown_out_highlights' in r['flags']), key=lambda r: r['clipped_white_pct'])
        targets.append((f"worst_clipped_{worst_bright['t']:.1f}s", worst_bright['t']))
    if void_suspects:
        worst_void = max((r for r in records if 'possible_missing_set_or_void' in r['flags']), key=lambda r: r['flat_upper_pct'])
        targets.append((f"worst_void_{worst_void['t']:.1f}s", worst_void['t']))
    if meta['duration_sec'] > 2.5:
        end_t = max(0.0, meta['duration_sec'] - 1.5)
        targets.append((f'ending_{end_t:.1f}s', end_t))
    for t_extra in inspect_times or []:
        targets.append((f'inspect_{t_extra:.1f}s', t_extra))

    seen_t: set[float] = set()
    for name, t_val in targets:
        rt = round(float(t_val), 2)
        if rt in seen_t and name not in ('frame1_0.0s', 'hook_1.0s'):
            continue
        seen_t.add(rt)
        saved = _capture_full_still(ffmpeg_exe, video_path, rt, out_dir / f'{name}.png')
        if saved:
            key_stills[name] = saved

    report = {
        'review_key': key,
        'lighting_sheet': str(light_path),
        'video': str(video_path),
        'out_dir': str(out_dir),
        'media': meta,
        'audio': aud,
        'visual_summary': {
            'samples': len(records),
            'luma_min': min((r['mean_luma'] for r in records), default=0.0),
            'luma_max': max((r['mean_luma'] for r in records), default=0.0),
            'too_dark_timestamps': too_dark,
            'blown_out_timestamps': blown_white,
            'void_suspect_timestamps': void_suspects,
            'frozen_runs': frozen_runs,
        },
        'sheets': sheets,
        'key_stills': key_stills,
    }
    report_path.write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
    return report


def _print_summary(report: dict) -> None:
    m = report['media']
    a = report['audio']
    v = report['visual_summary']
    print(f"Video   : {report['video']}")
    print(
        f"Stream  : {m['width']}x{m['height']} ({m['aspect']}), {m['fps']:.2f} fps, "
        f"{m['duration_sec']:.2f}s, {m['video_codec']}"
    )
    if m['aspect'] == '9:16':
        print(f"TikTok  : 61s+ Creator Rewards={'YES' if m['tiktok_61s_eligible'] else 'NO'}")
    elif m['aspect'] == '16:9':
        print(f"YouTube : 8+ min Mid-Roll={'YES' if m['youtube_midroll_eligible'] else 'NO'}")
    print(f"Audio   : mean={a['mean_volume_db']} dB, max={a['max_volume_db']} dB, flags={a['flags'] or 'none'}")
    print(
        f"Visuals : {v['samples']} frames @ luma {v['luma_min']:.1f}..{v['luma_max']:.1f} | "
        f"dark={v['too_dark_timestamps'] or 'none'} | "
        f"clipped_white={v['blown_out_timestamps'] or 'none'} | "
        f"void_suspects={v['void_suspect_timestamps'] or 'none'} | "
        f"frozen_runs={v['frozen_runs'] or 'none'}"
    )
    print('Lighting:', report['lighting_sheet'])
    print('Sheets  :')
    for s in report['sheets']:
        print(f'  {s}')
    print('Key stills:')
    for k, path in report['key_stills'].items():
        print(f'  {k}: {path}')
    print(f"Report  : {Path(report['out_dir']) / 'report.json'}")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('video', type=Path, help='Path to MP4/MOV video to review')
    parser.add_argument('--out-dir', type=Path, default=None, help='Output directory (default work/video-review/<slug>)')
    parser.add_argument('--fps', type=float, default=1.0, help='Contact sheet sample rate in fps (default 1.0)')
    parser.add_argument('--refresh', action='store_true', help='Rebuild even if video and review settings are unchanged')
    parser.add_argument('--inspect-times', nargs='*', type=float, default=[], help='Extra timestamps (seconds) to extract full-res')
    parser.add_argument('--json', action='store_true', dest='as_json', help='Print raw JSON report')
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        report = review_video(
            args.video,
            out_dir=args.out_dir,
            fps=args.fps,
            inspect_times=args.inspect_times,
            refresh=args.refresh,
        )
    except Exception as exc:
        print(f'ERROR: {exc}', file=sys.stderr)
        return 1
    if args.as_json:
        print(json.dumps(report, indent=2))
    else:
        _print_summary(report)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())

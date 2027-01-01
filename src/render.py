"""Render an EEVEE storyboard or vertical / widescreen MP4 into review/."""
import argparse
from dataclasses import asdict
import hashlib
import json
import os
from pathlib import Path
from time import perf_counter

from PIL import Image, ImageDraw, ImageFont

from editor import encode_sequence, load_captions, movie
from publish import record_render
from stories import EPISODES, FPS, get_episode, review_dir
from three_render import ThreeSession
from eevee_render import render_session
from lighting import light_sheet

FONT_PATH = Path(__file__).resolve().parents[1] / 'assets' / 'font' / 'Montserrat.ttf'


def _load_ui_font(size: int):
    if FONT_PATH.is_file():
        f = ImageFont.truetype(FONT_PATH, size)
        f.set_variation_by_axes([800])
        return f
    return ImageFont.load_default()


def storyboard_samples(ep):
    starts = [cue[0] for cue in ep.script] + [ep.duration]
    requested = ep.storyboard_times or [a + .46 * (b - a) for a, b in zip(starts, starts[1:])]
    times = sorted(set(requested))
    if len(times) > 20:
        return [times[round(i * (len(times) - 1) / 19)] for i in range(20)]
    if len(times) < 20:
        times = sorted(set([0., *times]))
    if len(times) < 20:
        times = sorted(set([*times, max(ep.duration * .9, ep.duration - .6)]))
    while len(times) < 20:
        gap = max(range(len(times) - 1), key=lambda i: times[i + 1] - times[i])
        times.insert(gap + 1, .5 * (times[gap] + times[gap + 1]))
    return times


def build_storyboard_sheet(capture_fn, ep, *, aspect: str = '9:16', lighting_path=None) -> tuple[Image.Image, Image.Image]:
    """Build 20-panel storyboard with a top Frame-1 (0.0s) & 1.0s Muted Scroll-Stop Hook strip."""
    tile_w, tile_h = (320, 180) if aspect == '16:9' else (252, 448)
    grid_w, grid_h = 5 * tile_w, 4 * tile_h

    frame0 = capture_fn(0.0)
    hook_t = min(1.0, max(0.0, ep.duration - 0.1))
    frame1 = capture_fn(hook_t) if hook_t else frame0

    banner_h = 44
    hook_pad = 16
    hook_row_h = banner_h + tile_h + hook_pad + 26
    sheet = Image.new('RGB', (grid_w, hook_row_h + grid_h), (13, 17, 24))
    draw = ImageDraw.Draw(sheet)
    title_font = _load_ui_font(20)
    label_font = _load_ui_font(15)

    draw.rectangle((0, 0, grid_w, banner_h), fill=(22, 28, 40))
    draw.text(
        (18, banner_h // 2),
        f'FRAME 1 (0.00s) & 1.00s  |  MUTED HOOK CHECK ({aspect}) - DOES THIS STOP THE SCROLL WITH SOUND OFF?',
        font=title_font,
        fill=(255, 223, 122),
        anchor='lm',
    )

    pair_gap = 28
    pair_total_w = tile_w * 2 + pair_gap
    start_x = (grid_w - pair_total_w) // 2
    y_tile = banner_h + 10
    for idx, (label, img) in enumerate((
        ('0.00s - FRAME 1 HOOK (MUST SHOW STRANGE/TENSE VISUAL)', frame0),
        ('1.00s - HOOK ACTION / RULE REVEAL', frame1),
    )):
        x = start_x + idx * (tile_w + pair_gap)
        sheet.paste(img.resize((tile_w, tile_h), Image.Resampling.LANCZOS), (x, y_tile))
        draw.rectangle((x - 1, y_tile - 1, x + tile_w, y_tile + tile_h), outline=(217, 38, 38) if idx == 0 else (72, 94, 130), width=2)
        draw.text((x + tile_w // 2, y_tile + tile_h + 14), label, font=label_font, fill=(228, 232, 240), anchor='mm')

    draw.rectangle((0, hook_row_h - 6, grid_w, hook_row_h), fill=(28, 35, 48))

    hooks = {0.: frame0, hook_t: frame1}
    proof = {t: img.resize((tile_w, tile_h)) for t, img in hooks.items()}
    for n, t in enumerate(storyboard_samples(ep)):
        im = hooks[t] if t in hooks else capture_fn(t)
        tile = im.resize((tile_w, tile_h), Image.Resampling.LANCZOS)
        sheet.paste(tile, (n % 5 * tile_w, hook_row_h + n // 5 * tile_h))
        proof[t] = tile
    if lighting_path:
        light_sheet(sorted(proof.items()), aspect).save(lighting_path, quality=94)

    return sheet, frame0


def _resolve_fps(fps: int | None = None) -> int:
    raw = fps if fps is not None else os.environ.get('STUDIO_FPS', str(FPS))
    try:
        val = int(raw)
    except (TypeError, ValueError):
        return FPS
    return val if 1 <= val <= 120 else FPS


def _retake_ranges(frame_range, total):
    if frame_range is None:
        return [None]
    pairs = [frame_range] if isinstance(frame_range[0], int) else frame_range
    merged = []
    for start, end in sorted(pairs):
        if not 0 <= start < end <= total:
            raise ValueError(f'Invalid frame range [{start}, {end}) for {total} frames')
        if merged and start <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(end, merged[-1][1]))
        else:
            merged.append((start, end))
    return merged


def render_frame_sequence(
    session,
    frames_dir: Path,
    total: int,
    *,
    fps: int | None = None,
    resume: bool = False,
    frame_range: tuple[int, int] | None = None,
) -> int:
    """Render frames atomically as PNGs, supporting --resume and targeted [start, end) retakes."""
    use_fps = _resolve_fps(fps)
    frames_dir = Path(frames_dir)
    frames_dir.mkdir(parents=True, exist_ok=True)
    if frame_range is not None:
        start_idx = max(0, int(frame_range[0]))
        end_idx = min(int(total), int(frame_range[1]))
    else:
        start_idx, end_idx = 0, int(total)
    rendered = 0
    frames = range(start_idx, end_idx)
    for frame in frames:
        target_path = frames_dir / f'frame_{frame:06d}.png'
        if resume and frame_range is None and target_path.is_file() and target_path.stat().st_size > 0:
            continue
        if hasattr(session, 'save_png') and not getattr(session, 'captions', None):
            session.save_png(frame / use_fps, target_path)
        else:
            img = session.render_image(frame / use_fps)
            tmp_path = target_path.with_suffix(f'.{os.getpid()}.tmp')
            img.save(tmp_path, format='PNG', compress_level=0)
            tmp_path.replace(target_path)
        rendered += 1
        if (frame + 1) % 300 == 0:
            print(f'{frame + 1}/{total}', flush=True)
    return rendered


def encode_frame_sequence(
    story: str,
    frames_dir: Path,
    size: tuple[int, int],
    total: int,
    *,
    fps: int | None = None,
    scored: bool = False,
    aspect: str = '9:16',
    clean_only: bool = False,
) -> None:
    """Encode a complete PNG frame sequence directly via FFmpeg (no PIL round-trip)."""
    encode_sequence(
        story, frames_dir, size[0], size[1],
        fps=_resolve_fps(fps), scored=scored, aspect=aspect, clean_only=clean_only,
    )


def prepare_fx(ep, aspect: str, fps: int, *, regen: bool = False, fallback: bool = False):
    """Parse opt-in cues and generate their cards. Runs before the renderer takes the GPU."""
    import impact_art
    import vfx

    cues = vfx.parse_cues(ep.impact_cues, ep.duration)
    style = vfx.check_frame_style(ep.frame_style)
    cards = impact_art.ensure_cards(ep.id, cues, impact_art.orientation(aspect, style),
                                    regen=regen, fallback=fallback)
    images, notes, digests = {}, {}, {}
    for i, card in cards.items():
        with Image.open(card['path']) as im:
            images[i] = im.convert('RGB')
        digests[i] = hashlib.sha256(card['path'].read_bytes()).hexdigest()
        notes[i] = f"{'PLACEHOLDER ART' if card['source'] == 'fallback' else card['source']}  seed {card['seed']}"
    signature = hashlib.sha256(json.dumps([[asdict(c) for c in cues], style, digests, fps],
                                          sort_keys=True).encode()).hexdigest()
    return {'cues': cues, 'style': style, 'cards': images, 'notes': notes, 'signature': signature}


def run(
    story,
    preview,
    scored=False,
    aspect='9:16',
    no_captions=False,
    clean_only=False,
    resume=False,
    frames_dir=None,
    frame_range=None,
    no_encode=False,
    encode_only=False,
    fps=None,
    regen_impact=False,
    impact_fallback=False,
):
    ep = get_episode(story)
    ep.validate_script()
    target = review_dir(story)
    target.mkdir(parents=True, exist_ok=True)
    start = perf_counter()
    if aspect == '16:9':
        size = (960, 540) if preview else (1920, 1080)
    else:
        size = (720, 1280) if preview else (1080, 1920)

    use_fps = _resolve_fps(fps)
    total = int(ep.duration * use_fps)
    ranges = _retake_ranges(frame_range, total)
    use_sequence = bool(resume or frames_dir is not None or frame_range is not None or no_encode or encode_only)
    seq_dir = Path(frames_dir) if frames_dir is not None else (
        Path(__file__).resolve().parents[1] / 'work' / 'frames' / f"{story}-{aspect.replace(':', 'x')}"
    )

    kit = not preview and str(getattr(ep, 'scene_module', '')).endswith('.json')
    if kit:
        import stage
        stage.remix(story)      # before the gate, which listens to the mix
    if not preview:
        import scene_gate
        scene_gate.require(story, frames_dir=seq_dir, ranges=ranges, fps=use_fps)

    source = ''
    if kit:
        source = stage.source_hash(story)      # before filming, so an edit made meanwhile still counts as an edit
    cuts = ('YouTube.mp4',) if aspect == '16:9' else ('TikTok.mp4', 'Scored.mp4') if scored else ('TikTok.mp4',)
    # Only a run that looks at every frame can say which version the cut shows.
    filmed = {name: source for name in cuts} if source and frame_range is None else None

    fx_on = bool(ep.impact_cues) or ep.frame_style != 'full'
    marker = seq_dir / 'impact.json'
    if encode_only:
        if fx_on and not marker.is_file():
            raise ValueError(f'{seq_dir}: frames were rendered without impact effects. Render them again.')
        encode_frame_sequence(story, seq_dir, size, total, fps=use_fps, scored=scored, aspect=aspect, clean_only=clean_only)
        record_render(story, preview=False)
        print(f'{story} ({aspect}, {use_fps}fps) encoded from {seq_dir} in {perf_counter() - start:.1f}s')
        return

    captions_data = None if no_captions else load_captions(story)
    if use_sequence and not preview and not fx_on and str(ep.scene_module).endswith('.json'):
        # Story films know which frames changed, so a resume films only those.
        from eevee_render import film_frames
        wanted = [i for a, b in (x or (0, total) for x in ranges) for i in range(a, b)]
        if not resume:
            for i in wanted:
                (seq_dir / f'frame_{i:06d}.mark').unlink(missing_ok=True)
        made = film_frames(ep.scene_module, size, wanted, seq_dir, use_fps, captions_data=captions_data, style=ep.style)
        print(f'{story} ({aspect}, {use_fps}fps) filmed {made} of {len(wanted)} frames, {len(wanted) - made} were already right. {perf_counter() - start:.0f} s', flush=True)
        if not no_encode:
            encode_frame_sequence(story, seq_dir, size, total, fps=use_fps, scored=scored, aspect=aspect, clean_only=clean_only)
            record_render(story, preview=False, filmed=filmed)
        print(f'{story} ({aspect}, {use_fps}fps) completed in {perf_counter() - start:.1f}s')
        return
    fx = prepare_fx(ep, aspect, use_fps, regen=regen_impact, fallback=impact_fallback) if fx_on else None
    # Cached frames from a different effect setup must not be resumed.
    if use_sequence and not preview and (fx or marker.is_file()):
        import vfx
        signature = fx['signature'] if fx else ''
        if resume and vfx.read_marker(seq_dir).get('signature', '') != signature:
            print('Impact settings changed: re-rendering cached frames', flush=True)
            resume = False
        vfx.write_marker(seq_dir, fx and {
            'signature': signature, 'windows': vfx.active_windows(fx['cues'], use_fps),
        })
    if resume and not preview and frame_range is None and seq_dir.is_dir():
        available = {p.name for p in seq_dir.glob('frame_*.png') if p.is_file() and p.stat().st_size}
        if all(f'frame_{i:06d}.png' in available for i in range(total)):
            if not no_encode:
                encode_frame_sequence(story, seq_dir, size, total, fps=use_fps, scored=scored, aspect=aspect, clean_only=clean_only)
                record_render(story, preview=False)
            print(f'{story}: complete frame cache, skipped renderer startup', flush=True)
            return
    capture = {'eevee': render_session, 'three': ThreeSession}[ep.renderer]
    with capture(ep.scene_module, *size, style=ep.style, captions_data=captions_data) as session:
        if fx:
            import vfx
            session = vfx.FxSession(session, fx['cues'], fx['style'], fx['cards'], use_fps)
        if preview:
            strips = target / 'impact-strips.jpg'
            if fx and fx['cues']:
                vfx.strip_sheet(session, ep.duration, fx['notes']).save(strips, quality=95, subsampling=0)
            else:
                strips.unlink(missing_ok=True)
            light_name = 'lighting-16x9.jpg' if aspect == '16:9' else 'lighting.jpg'
            sheet, frame0 = build_storyboard_sheet(session.render_image, ep, aspect=aspect, lighting_path=target / light_name)
            hook_name = 'frame1-hook-16x9.png' if aspect == '16:9' else 'frame1-hook.png'
            board_name = 'storyboard-16x9.jpg' if aspect == '16:9' else 'storyboard.jpg'
            frame0.save(target / hook_name)
            sheet.save(target / board_name, quality=95, subsampling=0)
        elif use_sequence:
            rendered = sum(render_frame_sequence(
                session, seq_dir, total, fps=use_fps, resume=resume, frame_range=interval,
            ) for interval in ranges)
            print(f'{story} ({aspect}, {use_fps}fps) rendered {rendered} frame(s) into {seq_dir}', flush=True)
        else:
            with movie(story, *size, scored=scored, aspect=aspect, clean_only=clean_only, fps=use_fps) as write:
                for frame in range(total):
                    write(session.render_rgb_bytes(frame / use_fps))
                    if (frame + 1) % 300 == 0:
                        print(f'{frame + 1}/{total}', flush=True)

    if not preview and use_sequence and not no_encode:
        encode_frame_sequence(story, seq_dir, size, total, fps=use_fps, scored=scored, aspect=aspect, clean_only=clean_only)
    if not no_encode or preview:
        record_render(story, preview=preview, filmed=None if resume else filmed)
    print(f'{story} ({aspect}, {use_fps}fps) completed in {perf_counter() - start:.1f}s')


if __name__ == '__main__':
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument('story', choices=EPISODES)
    args.add_argument('--preview', action='store_true', help='render Frame-1 hook + 20-panel storyboard instead of MP4s')
    args.add_argument('--scored', action='store_true', help='in 9:16 mode, also render Scored.mp4 with background music')
    args.add_argument('--aspect', choices=('9:16', '16:9'), default='9:16', help='output aspect ratio (default 9:16)')
    args.add_argument('--no-captions', action='store_true', help='omit burned-in punch captions (useful for 16:9 masters)')
    args.add_argument('--clean', action='store_true', help='in 16:9 mode, use voice+foley clean.wav instead of mix.wav')
    args.add_argument('--resume', action='store_true', help='render to resumable PNG sequence and skip completed frames')
    args.add_argument('--frames-dir', type=Path, default=None, help='override PNG frame cache directory')
    args.add_argument('--range', dest='frame_range', nargs=2, type=int, metavar=('START', 'END'), action='append',
                      help='re-render frame indices [START, END). Repeat for multiple shots in one session')
    args.add_argument('--no-encode', action='store_true', help='write PNG frames only without encoding MP4')
    args.add_argument('--encode-only', action='store_true', help='encode existing PNG frame cache into MP4 without Blender')
    args.add_argument('--fps', type=int, default=None, help='output frame rate override (e.g. 24 or 30; default STUDIO_FPS or 30)')
    args.add_argument('--regen-impact', action='store_true', help='regenerate cached impact cards')
    args.add_argument('--impact-fallback', action='store_true',
                      help='allow procedural placeholder cards when no local image backend is ready')
    cli = args.parse_args()
    from scene_gate import GateClosed
    try:
        run(cli.story, cli.preview, scored=cli.scored, aspect=cli.aspect,
            no_captions=cli.no_captions, clean_only=cli.clean,
            resume=cli.resume, frames_dir=cli.frames_dir, frame_range=cli.frame_range,
            no_encode=cli.no_encode, encode_only=cli.encode_only, fps=cli.fps,
            regen_impact=cli.regen_impact, impact_fallback=cli.impact_fallback)
    except GateClosed as closed:
        raise SystemExit(str(closed))

"""Render a storyboard or vertical (9:16) / YouTube widescreen (16:9) MP4s into review/."""
import argparse
import importlib
from pathlib import Path
from time import perf_counter

from PIL import Image, ImageDraw, ImageFont

from editor import Captions, movie
from publish import record_render
from stage import Stage
from stories import EPISODES, FPS, get_episode, review_dir, validate

FONT_PATH = Path(__file__).resolve().parents[1] / 'assets' / 'font' / 'Montserrat.ttf'


def _load_ui_font(size: int):
    if FONT_PATH.is_file():
        f = ImageFont.truetype(FONT_PATH, size)
        f.set_variation_by_axes([800])
        return f
    return ImageFont.load_default()


def build_storyboard_sheet(shot_fn, size: tuple[int, int], ep, *, aspect: str = '9:16') -> tuple[Image.Image, Image.Image]:
    """Build 20-panel storyboard with a top Frame-1 (0.0s) & 1.0s Muted Scroll-Stop Hook strip."""
    tile_w, tile_h = (320, 180) if aspect == '16:9' else (252, 448)
    grid_w, grid_h = 5 * tile_w, 4 * tile_h

    def capture(t: float) -> Image.Image:
        return Image.frombytes('RGB', size, shot_fn(t)).transpose(Image.Transpose.FLIP_TOP_BOTTOM)

    frame0 = capture(0.0)
    frame1 = capture(min(1.0, max(0.0, ep.duration - 0.1)))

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

    starts = [cue[0] for cue in ep.script] + [ep.duration]
    samples = [a + .46 * (b - a) for a, b in zip(starts, starts[1:])]
    if len(samples) < 20:
        samples.insert(0, 0)
    if len(samples) < 20:
        samples.append(ep.duration - .6)
    while len(samples) < 20:
        gap = max(range(len(samples) - 1), key=lambda i: samples[i + 1] - samples[i])
        samples.insert(gap + 1, .5 * (samples[gap] + samples[gap + 1]))

    for n, t in enumerate(samples):
        im = capture(t)
        sheet.paste(im.resize((tile_w, tile_h), Image.Resampling.LANCZOS), (n % 5 * tile_w, hook_row_h + n // 5 * tile_h))

    return sheet, frame0


def run(story, preview, scored=False, aspect='9:16', no_captions=False, clean_only=False):
    ep = get_episode(story)
    validate(ep.script, ep.duration, require_town_hook=(ep.style == 'roblox'))
    target = review_dir(story)
    target.mkdir(parents=True, exist_ok=True)
    start = perf_counter()
    if aspect == '16:9':
        size = (960, 540) if preview else (1920, 1080)
    else:
        size = (720, 1280) if preview else (1080, 1920)
    mod = importlib.import_module(ep.scene_module)
    stage = Stage(*size, mod.images(), extra_textures=ep.extra_textures)
    stage.default_style = ep.style
    if hasattr(mod, 'prepare'):
        mod.prepare(stage)
    captions = None if no_captions else Captions(story)

    def shot(t):
        mod.direct(stage, t)
        if captions is not None:
            captions.apply(stage, t)
        else:
            stage.caption = (0., 0.)
        return stage.render()

    if preview:
        sheet, frame0 = build_storyboard_sheet(shot, stage.size, ep, aspect=aspect)
        hook_name = 'frame1-hook-16x9.png' if aspect == '16:9' else 'frame1-hook.png'
        board_name = 'storyboard-16x9.jpg' if aspect == '16:9' else 'storyboard.jpg'
        frame0.save(target / hook_name)
        sheet.save(target / board_name, quality=95, subsampling=0)
    else:
        total = ep.duration * FPS
        with movie(story, *stage.size, scored=scored, aspect=aspect, clean_only=clean_only) as write:
            for frame in range(total):
                write(shot(frame / FPS))
                if (frame + 1) % 510 == 0:
                    print(f'{frame + 1}/{total}', flush=True)
    record_render(story)
    print(f'{story} ({aspect}) completed in {perf_counter() - start:.1f}s')


if __name__ == '__main__':
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument('story', choices=EPISODES)
    args.add_argument('--preview', action='store_true', help='render Frame-1 hook + 20-panel storyboard instead of MP4s')
    args.add_argument('--scored', action='store_true', help='in 9:16 mode, also render Scored.mp4 with background music')
    args.add_argument('--aspect', choices=('9:16', '16:9'), default='9:16', help='output aspect ratio (default 9:16)')
    args.add_argument('--no-captions', action='store_true', help='omit burned-in punch captions (useful for 16:9 masters)')
    args.add_argument('--clean', action='store_true', help='in 16:9 mode, use voice+foley clean.wav instead of mix.wav')
    cli = args.parse_args()
    run(cli.story, cli.preview, scored=cli.scored, aspect=cli.aspect,
        no_captions=cli.no_captions, clean_only=cli.clean)

"""Generate high-impact 9:16 (1080x1920) or 16:9 YouTube (1920x1080) thumbnails.

Built around three profile-grid rules:
  1. Readable in half a second at tiny phone-grid sizes (huge stroked text + contrast scrim).
  2. One huge focal subject, one readable face (--zoom / --focus), and 3 words max.
  3. Matches the video's visual lane (roblox punch vs. analog VHS/CRT dread) from real frames.

Supports EEVEE and retro episode IDs, rendered MP4s (--video), or existing stills (--image), and
auto-generates a mobile profile grid check image (<name>-grid-check.png) so you can verify
half-second readability at real phone tile scale.
"""
import argparse
import shutil
import subprocess
import tempfile
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageEnhance, ImageFilter, ImageFont

from stories import EPISODES, get_episode, publish_dir, review_dir
from eevee_render import render_session

FONT = Path(__file__).resolve().parents[1] / 'assets' / 'font' / 'Montserrat.ttf'


def _load_font(size: int) -> ImageFont.FreeTypeFont:
    f = ImageFont.truetype(FONT, int(size))
    f.set_variation_by_axes([900])
    return f


def _ffmpeg_bin() -> str:
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        exe = shutil.which('ffmpeg')
        if exe:
            return exe
        raise RuntimeError('FFmpeg not found. Run `studio.cmd bootstrap` or install ffmpeg.')


def _extract_video_frame(video_path: Path, time_sec: float) -> Image.Image:
    if not video_path.exists():
        raise FileNotFoundError(f'Video not found: {video_path}')
    with tempfile.NamedTemporaryFile(suffix='.png', delete=False) as tmp:
        tmp_path = Path(tmp.name)
    try:
        cmd = [
            _ffmpeg_bin(), '-y', '-hide_banner', '-loglevel', 'error',
            '-ss', f'{max(0.0, float(time_sec)):.3f}',
            '-i', str(video_path),
            '-frames:v', '1',
            str(tmp_path),
        ]
        subprocess.run(cmd, check=True)
        with Image.open(tmp_path) as frame:
            return frame.convert('RGB')
    finally:
        tmp_path.unlink(missing_ok=True)


def _crop_and_zoom(im: Image.Image, target_size: tuple[int, int],
                   zoom: float = 1.0, focus: tuple[float, float] = (0.5, 0.45)) -> Image.Image:
    """Cover-fit image to target_size, then punch in by `zoom` around normalized `focus` (x, y)."""
    tw, th = target_size
    sw, sh = im.size
    zoom = max(1.0, float(zoom))
    fx = min(1.0, max(0.0, float(focus[0])))
    fy = min(1.0, max(0.0, float(focus[1])))

    # Base crop that matches target aspect ratio without stretching
    target_ar = tw / th
    src_ar = sw / sh
    if src_ar > target_ar:
        base_h = sh
        base_w = sh * target_ar
    else:
        base_w = sw
        base_h = sw / target_ar

    crop_w = base_w / zoom
    crop_h = base_h / zoom
    cx = sw * fx
    cy = sh * fy
    x0 = min(max(0.0, cx - crop_w * 0.5), sw - crop_w)
    y0 = min(max(0.0, cy - crop_h * 0.5), sh - crop_h)
    box = (int(round(x0)), int(round(y0)), int(round(x0 + crop_w)), int(round(y0 + crop_h)))
    return im.crop(box).resize((tw, th), Image.Resampling.LANCZOS)


def _grade_frame(im: Image.Image, style: str) -> Image.Image:
    """Apply lane-matched visual punch so faces and threats pop on dark mobile grids."""
    rgb = im.convert('RGB')
    if style == 'analog':
        # Eerie VHS/CRT dread: cooler desaturated tone, stark contrast, slight RGB fringe + scanlines
        rgb = ImageEnhance.Color(rgb).enhance(0.76)
        rgb = ImageEnhance.Contrast(rgb).enhance(1.26)
        rgb = ImageEnhance.Brightness(rgb).enhance(1.04)
        r, g, b = rgb.split()
        r = ImageChops.offset(r, 3, 0)
        b = ImageChops.offset(b, -3, 0)
        rgb = Image.merge('RGB', (r, g, b))
        rgba = rgb.convert('RGBA')
        scan = Image.new('RGBA', rgba.size, (0, 0, 0, 0))
        sd = ImageDraw.Draw(scan)
        w, h = rgba.size
        for y in range(0, h, 4):
            sd.line((0, y, w, y), fill=(0, 0, 0, 46))
        rgba.alpha_composite(scan)
        return rgba

    # Default 'roblox' / 'lowpoly' horror pop: lift dark shadows slightly, punch contrast + clarity
    rgb = ImageEnhance.Brightness(rgb).enhance(1.06)
    rgb = ImageEnhance.Contrast(rgb).enhance(1.16)
    rgb = ImageEnhance.Color(rgb).enhance(1.14)
    rgb = ImageEnhance.Sharpness(rgb).enhance(1.25)
    return rgb.convert('RGBA')


def _scrim_vertical(size: tuple[int, int], text_pos: str) -> Image.Image:
    """Dark gradient behind the text zone + subtle opposite edge vignette."""
    w, h = size
    mask = Image.new('RGBA', (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(mask)
    top_depth = 760 if text_pos == 'top' else 360
    top_alpha = 205 if text_pos == 'top' else 115
    for y in range(top_depth):
        t = 1.0 - y / top_depth
        a = int(top_alpha * (t ** 1.35))
        d.line((0, y, w, y), fill=(5, 7, 13, a))

    bot_depth = 720 if text_pos == 'bottom' else 340
    bot_alpha = 215 if text_pos == 'bottom' else 115
    for y in range(h - bot_depth, h):
        t = (y - (h - bot_depth)) / bot_depth
        a = int(bot_alpha * (t ** 1.35))
        d.line((0, y, w, y), fill=(5, 7, 13, a))
    return mask


def _scrim_wide(size: tuple[int, int]) -> Image.Image:
    w, h = size
    mask = Image.new('RGBA', (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(mask)
    fade_w = int(w * 0.58)
    for x in range(fade_w):
        t = 1.0 - x / fade_w
        a = int(215 * (t ** 1.25))
        d.line((x, 0, x, h), fill=(5, 7, 13, a))
    for y in range(h - 220, h):
        t = (y - (h - 220)) / 220
        a = int(115 * (t ** 1.4))
        d.line((0, y, w, y), fill=(5, 7, 13, a))
    return mask


def _split_lines(text: str, max_width: int, start_size: int, min_size: int = 72):
    raw_lines = [line.strip() for line in text.split('\\n') if line.strip()]
    if len(raw_lines) > 1:
        size = start_size
        while size > min_size and max(_load_font(size).getlength(line) for line in raw_lines) > max_width:
            size -= 2
        return raw_lines, _load_font(size), size

    words = text.split()
    if len(words) <= 1:
        size = start_size
        while size > min_size and _load_font(size).getlength(text) > max_width:
            size -= 2
        return [text], _load_font(size), size

    # Prefer 2 stacked giant lines for 2-3 word mobile hooks so letters stay huge at 180px wide
    candidates = [[text]]
    for idx in range(1, len(words)):
        candidates.append([' '.join(words[:idx]), ' '.join(words[idx:])])

    best = None
    for cand in candidates:
        size = start_size
        while size > min_size and max(_load_font(size).getlength(line) for line in cand) > max_width:
            size -= 2
        # Reward larger font size, then balanced line widths
        widths = [_load_font(size).getlength(line) for line in cand]
        balance_penalty = (max(widths) - min(widths)) * 0.04 if len(widths) > 1 else 0.0
        score = size - balance_penalty
        if best is None or score > best[0]:
            best = (score, cand, _load_font(size), size)
    return best[1], best[2], best[3]


def _draw_styled_line(base: Image.Image, cx: int, cy: int, line: str, font: ImageFont.FreeTypeFont,
                      *, main_color: str, accent_color: str, accent_target: str | None,
                      stroke_w: int, align: str = 'center') -> None:
    words = line.split()
    space_w = font.getlength(' ')
    word_widths = [font.getlength(w) for w in words]
    total_w = sum(word_widths) + space_w * max(0, len(words) - 1)
    x = cx - total_w * 0.5 if align == 'center' else float(cx)

    shadow = Image.new('RGBA', base.size, (0, 0, 0, 0))
    sd = ImageDraw.Draw(shadow)
    d = ImageDraw.Draw(base)

    cursor = x
    for w_text, w_px in zip(words, word_widths):
        clean = w_text.strip('.,!?:;\'"').upper()
        is_accent = accent_target is not None and clean == accent_target
        fill = accent_color if is_accent else main_color
        sd.text((cursor, cy + 10), w_text, font=font, fill=(0, 0, 0, 235), anchor='lm',
                stroke_width=stroke_w + 3, stroke_fill=(0, 0, 0, 235))
        cursor += w_px + space_w

    shadow = shadow.filter(ImageFilter.GaussianBlur(9))
    base.alpha_composite(shadow)

    cursor = x
    for w_text, w_px in zip(words, word_widths):
        clean = w_text.strip('.,!?:;\'"').upper()
        is_accent = accent_target is not None and clean == accent_target
        fill = accent_color if is_accent else main_color
        d.text((cursor, cy), w_text, font=font, fill=fill, anchor='lm',
               stroke_width=stroke_w, stroke_fill='#06080d')
        cursor += w_px + space_w


def _save_grid_check(im: Image.Image, out_path: Path, aspect: str) -> Path:
    """Save a realistic dark-mode phone profile grid preview to verify 0.5-second readability."""
    grid_path = out_path.with_name(f'{out_path.stem}-grid-check.png')
    label_font = _load_font(15)
    sub_font = _load_font(12)

    if aspect == '16:9':
        canvas = Image.new('RGB', (600, 260), (15, 17, 23))
        d = ImageDraw.Draw(canvas)
        d.text((24, 16), 'HALF-SECOND MOBILE CHECK (16:9 YOUTUBE)', font=label_font, fill='#e6edf7')
        tile_main = im.convert('RGB').resize((320, 180), Image.Resampling.LANCZOS)
        tile_mini = im.convert('RGB').resize((180, 101), Image.Resampling.LANCZOS)
        canvas.paste(tile_main, (24, 48))
        canvas.paste(tile_mini, (372, 48))
        d.text((24, 234), 'Mobile Home (320px)', font=sub_font, fill='#9aa4b2')
        d.text((372, 158), 'Watch Next (180px)', font=sub_font, fill='#9aa4b2')
    else:
        # TikTok/IG profile grid crops 9:16 (1080x1920) center to 3:4 (1080x1440 -> y=240..1680)
        canvas = Image.new('RGB', (440, 405), (15, 17, 23))
        d = ImageDraw.Draw(canvas)
        d.text((20, 14), 'HALF-SECOND PHONE GRID CHECK', font=label_font, fill='#e6edf7')

        rgb = im.convert('RGB')
        w, h = rgb.size
        crop_h = int(round(w * 4 / 3))
        top = max(0, (h - crop_h) // 2)
        tile_3x4 = rgb.crop((0, top, w, top + crop_h)).resize((180, 240), Image.Resampling.LANCZOS)
        tile_9x16 = rgb.resize((180, 320), Image.Resampling.LANCZOS)

        canvas.paste(tile_3x4, (24, 48))
        canvas.paste(tile_9x16, (232, 48))
        d.text((24, 298), 'TikTok / IG Grid (3:4)', font=sub_font, fill='#9aa4b2')
        d.text((24, 316), '180x240 actual tile', font=sub_font, fill='#6d7787')
        d.text((232, 376), 'YT Shorts Tile (9:16)', font=sub_font, fill='#9aa4b2')

    canvas.save(grid_path, quality=95)
    return grid_path


def render_thumbnail(
    story: str | None = None,
    time_sec: float = 0.0,
    *,
    video_path: str | Path | None = None,
    image_path: str | Path | None = None,
    style: str | None = None,
    badge: str = '',
    title: str = '',
    subtitle: str = '',
    accent: str = '#ffe047',
    accent_word: str = 'last',
    badge_color: str = '#d92626',
    sub_color: str = '#ffdf7a',
    aspect: str = '9:16',
    zoom: float = 1.0,
    focus: tuple[float, float] = (0.5, 0.45),
    text_pos: str = 'top',
    allow_long: bool = False,
    grid_check: bool = True,
    out_path: str | Path | None = None,
) -> Path:
    words = title.replace('\\n', ' ').split()
    if len(words) > 3 and not allow_long:
        raise ValueError(
            f'Rule #2: thumbnail titles must be 3 words max for half-second mobile readability '
            f'(got {len(words)} words: "{title}"). Shorten to 1-3 punchy words or pass --allow-long.'
        )

    size = (1920, 1080) if aspect == '16:9' else (1080, 1920)
    resolved_style = style or 'roblox'

    if image_path:
        with Image.open(image_path) as src:
            raw = src.convert('RGB')
    elif video_path:
        raw = _extract_video_frame(Path(video_path), time_sec)
    elif story:
        ep = get_episode(story)
        resolved_style = style or getattr(ep, 'style', 'roblox')
        with render_session(ep.scene_module, *size, style=resolved_style, captions_data=None) as session:
            raw = session.render_image(time_sec)
    else:
        raise ValueError('Provide an episode ID, --video <mp4>, or --image <png/jpg>.')

    framed = _crop_and_zoom(raw, size, zoom=zoom, focus=focus)
    im = _grade_frame(framed, resolved_style)
    im.alpha_composite(_scrim_wide(im.size) if aspect == '16:9' else _scrim_vertical(im.size, text_pos))

    # Determine which word gets the high-contrast accent color
    accent_target = None
    if words and accent_word.lower() != 'none':
        if accent_word.lower() == 'last':
            accent_target = words[-1].strip('.,!?:;\'"').upper()
        elif accent_word.lower() == 'first':
            accent_target = words[0].strip('.,!?:;\'"').upper()
        else:
            accent_target = accent_word.strip('.,!?:;\'"').upper()

    main_text_color = '#f4f6fb' if resolved_style == 'analog' else '#ffffff'

    if aspect == '16:9':
        left_x = 100
        y = 210
        if badge:
            bf = _load_font(36)
            l, t, r, b = bf.getbbox(badge.upper())
            pw, ph = (r - l) + 56, (b - t) + 22
            x0, y0, x1, y1 = left_x, y, left_x + pw, y + ph
            shadow = Image.new('RGBA', im.size, (0, 0, 0, 0))
            ImageDraw.Draw(shadow).rounded_rectangle((x0, y0 + 6, x1, y1 + 6), 16, fill=(0, 0, 0, 195))
            im.alpha_composite(shadow.filter(ImageFilter.GaussianBlur(6)))
            d = ImageDraw.Draw(im)
            d.rounded_rectangle((x0, y0, x1, y1), 16, fill=badge_color, outline='#06080d', width=4)
            d.text(((x0 + x1) // 2, (y0 + y1) // 2 - 2), badge.upper(), font=bf, fill='#ffffff', anchor='mm')
            y += ph + 86

        if title:
            lines, tf, tsize = _split_lines(title.upper(), 900, 168, min_size=84)
            step = round(tsize * 1.04)
            for line in lines:
                _draw_styled_line(
                    im, left_x, y, line, tf,
                    main_color=main_text_color, accent_color=accent,
                    accent_target=accent_target, stroke_w=14, align='left',
                )
                y += step
            y += 18

        if subtitle:
            slines, sf, ssize = _split_lines(subtitle.upper(), 860, 52, min_size=34)
            step = round(ssize * 1.12)
            for line in slines:
                _draw_styled_line(
                    im, left_x, y, line, sf,
                    main_color=sub_color, accent_color=sub_color,
                    accent_target=None, stroke_w=8, align='left',
                )
                y += step
    else:
        # Keep text inside TikTok 3:4 center-safe crop (y=240..1680)
        if title:
            lines, tf, tsize = _split_lines(title.upper(), 940, 158, min_size=84)
            step = round(tsize * 1.02)
        else:
            lines, tf, tsize, step = [], None, 0, 0

        if text_pos == 'bottom':
            total_h = step * max(0, len(lines) - 1) + (tsize if lines else 0)
            y = 1565 - total_h + (tsize // 2 if lines else 0)
        else:
            y = 355 if not badge else 420

        if badge:
            bf = _load_font(36)
            l, t, r, b = bf.getbbox(badge.upper())
            pw, ph = (r - l) + 58, (b - t) + 22
            by = 305 if text_pos == 'top' else y - (tsize // 2) - 56
            x0, y0, x1, y1 = 540 - pw // 2, by - ph // 2, 540 + pw // 2, by + ph // 2
            shadow = Image.new('RGBA', im.size, (0, 0, 0, 0))
            ImageDraw.Draw(shadow).rounded_rectangle((x0, y0 + 6, x1, y1 + 6), 16, fill=(0, 0, 0, 195))
            im.alpha_composite(shadow.filter(ImageFilter.GaussianBlur(6)))
            d = ImageDraw.Draw(im)
            d.rounded_rectangle((x0, y0, x1, y1), 16, fill=badge_color, outline='#06080d', width=4)
            d.text((540, by - 2), badge.upper(), font=bf, fill='#ffffff', anchor='mm')

        for line in lines:
            _draw_styled_line(
                im, 540, y, line, tf,
                main_color=main_text_color, accent_color=accent,
                accent_target=accent_target, stroke_w=14, align='center',
            )
            y += step

        if subtitle:
            slines, sf, ssize = _split_lines(subtitle.upper(), 900, 48, min_size=32)
            sstep = round(ssize * 1.1)
            for line in slines:
                _draw_styled_line(
                    im, 540, y + 6, line, sf,
                    main_color=sub_color, accent_color=sub_color,
                    accent_target=None, stroke_w=8, align='center',
                )
                y += sstep

    if out_path is None:
        if story:
            pub = publish_dir(story)
            folder = pub if pub.exists() else review_dir(story)
        elif video_path:
            folder = Path(video_path).parent
        else:
            folder = Path(image_path).parent
        default_name = 'thumbnail-youtube.png' if aspect == '16:9' else 'thumbnail.png'
        out = folder / default_name
    else:
        out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    im.convert('RGB').save(out, quality=95)

    if grid_check:
        _save_grid_check(im, out, aspect)
    return out


def _parse_focus(raw: str) -> tuple[float, float]:
    parts = [p.strip() for p in raw.split(',')]
    if len(parts) != 2:
        raise argparse.ArgumentTypeError('--focus must be X,Y (e.g. 0.5,0.4)')
    return float(parts[0]), float(parts[1])


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('story', nargs='?', default=None, choices=list(EPISODES) or None,
                     help='Registered episode ID (omit when using --video or --image)')
    cli.add_argument('--video', default=None, help='Source MP4 path (captures frame at --time via FFmpeg)')
    cli.add_argument('--image', default=None, help='Source PNG/JPG still path')
    cli.add_argument('--time', type=float, default=0.0, help='Timestamp in seconds to capture')
    cli.add_argument('--title', default='', help='Punchy cover hook (3 words max by default)')
    cli.add_argument('--accent', default='#ffe047', help='Highlight word hex color (default #ffe047 yellow)')
    cli.add_argument('--accent-word', default='last',
                     help='Word to highlight in --accent color: last, first, none, or an exact word')
    cli.add_argument('--style', choices=('roblox', 'lowpoly', 'analog'), default=None,
                     help='Visual grade preset matching the video lane')
    cli.add_argument('--zoom', type=float, default=1.0, help='Punch-in zoom on focal face/subject (e.g. 1.35)')
    cli.add_argument('--focus', type=_parse_focus, default=(0.5, 0.45),
                     help='Normalized X,Y focal point for --zoom (default 0.5,0.45)')
    cli.add_argument('--text-pos', choices=('top', 'bottom'), default='top',
                     help='Text zone for 9:16 covers inside the TikTok 3:4 safe crop (default top)')
    cli.add_argument('--badge', default='', help='Optional small pill badge (off by default for cleaner grid reads)')
    cli.add_argument('--badge-color', default='#d92626', help='Optional pill badge hex color')
    cli.add_argument('--subtitle', default='', help='Optional secondary line (off by default)')
    cli.add_argument('--sub-color', default='#ffdf7a', help='Subtitle hex color')
    cli.add_argument('--aspect', choices=('9:16', '16:9'), default='9:16', help='Cover dimensions (default 9:16)')
    cli.add_argument('--allow-long', action='store_true', help='Bypass the 3-word max rule')
    cli.add_argument('--no-grid-check', action='store_true', help='Skip saving <name>-grid-check.png')
    cli.add_argument('--out', default=None, help='Optional output PNG path')
    args = cli.parse_args()
    path = render_thumbnail(
        args.story,
        args.time,
        video_path=args.video,
        image_path=args.image,
        style=args.style,
        badge=args.badge,
        title=args.title,
        subtitle=args.subtitle,
        accent=args.accent,
        accent_word=args.accent_word,
        badge_color=args.badge_color,
        sub_color=args.sub_color,
        aspect=args.aspect,
        zoom=args.zoom,
        focus=args.focus,
        text_pos=args.text_pos,
        allow_long=args.allow_long,
        grid_check=not args.no_grid_check,
        out_path=args.out,
    )
    print(f'Saved thumbnail: {path}')
    if not args.no_grid_check:
        print(f'Saved grid check: {path.with_name(path.stem + "-grid-check.png")}')

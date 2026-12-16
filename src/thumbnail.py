"""Generate clean 9:16 (1080x1920) or 16:9 YouTube (1920x1080) thumbnails from any episode scene."""
import argparse
import importlib
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

from stage import Stage
from stories import EPISODES, get_episode, publish_dir, review_dir

FONT = Path(__file__).resolve().parents[1] / 'assets' / 'font' / 'Montserrat.ttf'


def _load_font(size):
    f = ImageFont.truetype(FONT, size)
    f.set_variation_by_axes([900])
    return f


def _split_balanced(text, max_width, target_size):
    words = text.split()
    f = _load_font(target_size)
    if len(words) <= 1 or f.getlength(text) <= max_width:
        return [text]
    best = None
    for idx in range(1, len(words)):
        a, b = ' '.join(words[:idx]), ' '.join(words[idx:])
        wa, wb = f.getlength(a), f.getlength(b)
        if max(wa, wb) <= max_width:
            score = abs(wa - wb)
            if best is None or score < best[0]:
                best = (score, [a, b])
    if best is not None:
        return best[1]
    mid = len(words) // 2
    return [' '.join(words[:mid]), ' '.join(words[mid:])]


def _fit_lines(text, max_width, start_size, min_size=44):
    raw_lines = [line.strip() for line in text.split('\\n') if line.strip()]
    if len(raw_lines) > 1:
        size = start_size
        while size > min_size and max(_load_font(size).getlength(line) for line in raw_lines) > max_width:
            size -= 2
        return raw_lines, _load_font(size), size

    single_fit = start_size
    while single_fit > min_size and _load_font(single_fit).getlength(text) > max_width:
        single_fit -= 2
    if single_fit >= 82 or ' ' not in text:
        return [text], _load_font(single_fit), single_fit

    lines = _split_balanced(text, max_width, start_size)
    size = start_size
    while size > min_size and max(_load_font(size).getlength(line) for line in lines) > max_width:
        size -= 2
    return lines, _load_font(size), size


def _vignette(size):
    w, h = size
    mask = Image.new('RGBA', (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(mask)
    for y in range(660):
        t = 1 - y / 660
        alpha = int(165 * (t ** 1.35))
        d.line((0, y, w, y), fill=(6, 8, 15, alpha))
    for y in range(h - 320, h):
        t = (y - (h - 320)) / 320
        alpha = int(115 * (t ** 1.4))
        d.line((0, y, w, y), fill=(6, 8, 15, alpha))
    return mask


def _draw_outlined_text(base, pos, text, f, fill, stroke_w=8, anchor='mm'):
    shadow = Image.new('RGBA', base.size, (0, 0, 0, 0))
    sd = ImageDraw.Draw(shadow)
    sd.text((pos[0], pos[1] + 7), text, font=f, fill=(0, 0, 0, 215), anchor=anchor,
            stroke_width=stroke_w, stroke_fill=(0, 0, 0, 215))
    shadow = shadow.filter(ImageFilter.GaussianBlur(7))
    base.alpha_composite(shadow)
    d = ImageDraw.Draw(base)
    d.text(pos, text, font=f, fill=fill, anchor=anchor, stroke_width=stroke_w, stroke_fill='#090b10')


def _vignette_wide(size):
    w, h = size
    mask = Image.new('RGBA', (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(mask)
    fade_w = int(w * 0.56)
    for x in range(fade_w):
        t = 1 - x / fade_w
        alpha = int(205 * (t ** 1.25))
        d.line((x, 0, x, h), fill=(6, 8, 15, alpha))
    for y in range(h - 220, h):
        t = (y - (h - 220)) / 220
        alpha = int(115 * (t ** 1.4))
        d.line((0, y, w, y), fill=(6, 8, 15, alpha))
    return mask


def render_thumbnail(story, time_sec, *, badge='', title='', subtitle='',
                     accent='#d92626', sub_color='#ffdf7a', aspect='9:16', out_path=None):
    ep = get_episode(story)
    mod = importlib.import_module(ep.scene_module)
    size = (1920, 1080) if aspect == '16:9' else (1080, 1920)
    stage = Stage(*size, mod.images(), extra_textures=ep.extra_textures)
    stage.default_style = ep.style
    if hasattr(mod, 'prepare'):
        mod.prepare(stage)
    mod.direct(stage, time_sec)
    raw = Image.frombytes('RGB', stage.size, stage.render()).transpose(Image.Transpose.FLIP_TOP_BOTTOM)
    im = raw.convert('RGBA')
    im.alpha_composite(_vignette_wide(im.size) if aspect == '16:9' else _vignette(im.size))

    if aspect == '16:9':
        left_x = 110
        y = 175
        if badge:
            bf = _load_font(36)
            l, t, r, b = bf.getbbox(badge.upper())
            pw, ph = (r - l) + 56, (b - t) + 22
            x0, y0, x1, y1 = left_x, y, left_x + pw, y + ph
            shadow = Image.new('RGBA', im.size, (0, 0, 0, 0))
            ImageDraw.Draw(shadow).rounded_rectangle((x0, y0 + 6, x1, y1 + 6), 18, fill=(0, 0, 0, 190))
            im.alpha_composite(shadow.filter(ImageFilter.GaussianBlur(6)))
            d = ImageDraw.Draw(im)
            d.rounded_rectangle((x0, y0, x1, y1), 18, fill=accent, outline='#090b10', width=4)
            d.text(((x0 + x1) // 2, (y0 + y1) // 2 - 2), badge.upper(), font=bf, fill='#ffffff', anchor='mm')
            y += ph + 66

        if title:
            lines, tf, tsize = _fit_lines(title.upper(), 860, 108, min_size=56)
            step = round(tsize * 1.04)
            for line in lines:
                _draw_outlined_text(im, (left_x, y), line, tf, '#ffffff', stroke_w=10, anchor='lm')
                y += step
            y += 12

        if subtitle:
            slines, sf, ssize = _fit_lines(subtitle.upper(), 840, 50, min_size=34)
            step = round(ssize * 1.12)
            for line in slines:
                _draw_outlined_text(im, (left_x, y), line, sf, sub_color, stroke_w=7, anchor='lm')
                y += step
    else:
        y = 276
        if badge:
            bf = _load_font(38)
            l, t, r, b = bf.getbbox(badge.upper())
            pw, ph = (r - l) + 64, (b - t) + 24
            x0, y0, x1, y1 = 540 - pw // 2, y - ph // 2, 540 + pw // 2, y + ph // 2
            shadow = Image.new('RGBA', im.size, (0, 0, 0, 0))
            ImageDraw.Draw(shadow).rounded_rectangle((x0, y0 + 6, x1, y1 + 6), 20, fill=(0, 0, 0, 190))
            im.alpha_composite(shadow.filter(ImageFilter.GaussianBlur(6)))
            d = ImageDraw.Draw(im)
            d.rounded_rectangle((x0, y0, x1, y1), 20, fill=accent, outline='#090b10', width=4)
            d.text((540, y - 2), badge.upper(), font=bf, fill='#ffffff', anchor='mm')
            y += ph // 2 + 44

        if title:
            lines, tf, tsize = _fit_lines(title.upper(), 920, 82, min_size=50)
            step = round(tsize * 1.00)
            for line in lines:
                _draw_outlined_text(im, (540, y), line, tf, '#ffffff', stroke_w=9)
                y += step
            y += 2

        if subtitle:
            slines, sf, ssize = _fit_lines(subtitle.upper(), 900, 46, min_size=32)
            step = round(ssize * 1.08)
            for line in slines:
                _draw_outlined_text(im, (540, y), line, sf, sub_color, stroke_w=7)
                y += step

    if out_path is None:
        pub = publish_dir(story)
        folder = pub if pub.exists() else review_dir(story)
        default_name = 'thumbnail-youtube.png' if aspect == '16:9' else 'thumbnail.png'
        out = folder / default_name
    else:
        out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    im.convert('RGB').save(out, quality=95)
    return out


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('story', choices=EPISODES)
    cli.add_argument('--time', type=float, required=True, help='Timestamp in seconds to capture')
    cli.add_argument('--badge', default='', help='Optional top pill badge (e.g. PART 1)')
    cli.add_argument('--title', default='', help='Main series or episode cover title')
    cli.add_argument('--subtitle', default='', help='Episode hook line under the title')
    cli.add_argument('--accent', default='#d92626', help='Pill badge hex color')
    cli.add_argument('--sub-color', default='#ffdf7a', help='Subtitle hex color')
    cli.add_argument('--aspect', choices=('9:16', '16:9'), default='9:16', help='Cover dimensions (default 9:16)')
    cli.add_argument('--out', default=None, help='Optional output PNG path')
    args = cli.parse_args()
    path = render_thumbnail(
        args.story, args.time, badge=args.badge, title=args.title,
        subtitle=args.subtitle, accent=args.accent, sub_color=args.sub_color,
        aspect=args.aspect, out_path=args.out,
    )
    print(f'Saved thumbnail: {path}')

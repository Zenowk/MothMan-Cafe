"""Cached variable fonts and centered lettering for scene textures."""
from functools import lru_cache

from PIL import Image, ImageDraw, ImageFont


@lru_cache(maxsize=48)
def font(size, weight=900):
    f = ImageFont.truetype('assets/font/Montserrat.ttf', size)
    f.set_variation_by_axes([weight])
    return f


def lettering(text, color, bg=None, size=(900,190), weight=900):
    im = Image.new('RGBA', size, bg)
    d = ImageDraw.Draw(im)
    w, h = size
    f = font(min(int(h*.87), int(w*.91/font(100, weight).getlength(text)*100)), weight)
    d.text((w/2,h/2), text, font=f, fill=color, anchor='mm')
    return im


def pill_badge(text, border='#52d9ff', fill='#11151f', ink='#fff9e2', size=(768, 256)):
    """Rounded glowing floating pill label for locations, status tags, and signs."""
    im = Image.new('RGBA', size, '#00000000')
    d = ImageDraw.Draw(im)
    w, h = size
    d.rounded_rectangle((28, 24, w - 28, h - 24), 42, fill=fill, outline=border, width=14)
    f = font(min(96, int(h * 0.42)), 900)
    left, top, right, bottom = f.getbbox(text)
    fit = min((w - 128) / max(1, right - left), (h - 110) / max(1, bottom - top))
    if fit < 1:
        f = font(max(12, int(f.size * fit)), 900)
    d.text((w / 2, h / 2), text, font=f, fill=ink, anchor='mm')
    return im

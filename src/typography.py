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

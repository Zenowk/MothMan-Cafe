"""Opt-in mixed-media impact frames and letterbox: cue schema, frame timeline and post-FX.

Nothing here runs unless an Episode sets `impact_cues` or a non-default `frame_style`.
Effects replace frames around a cue and never add any, so picture and audio stay the same length.
"""
from collections import OrderedDict
from dataclasses import asdict, dataclass
import hashlib
import json
import math
import os
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageOps
from scipy import ndimage

ROOT = Path(__file__).resolve().parents[1]
TYPES = ('silhouette_impact', 'insert_card')
FRAME_STYLES = {'full': None, 'letterbox': (1, 1), 'letterbox-4:3': (4, 3)}
PUNCH_FRAMES = 5
MIN_GAP = 1.0
RECOMMENDED_CUES = 3
STRIPS_NAME = 'impact-strips.jpg'
MARKER_NAME = 'impact.json'


@dataclass(frozen=True)
class ImpactCue:
    time: float
    type: str
    prompt: str = ''
    style: str = 'ink_sketch'
    hitstop_frames: int = 2
    impact_frames: int = 2
    subliminal_text: str = ''
    seed: int | None = None
    shake_intensity: float = .6


def parse_cues(raw, duration: float | None = None) -> list[ImpactCue]:
    """Validate a production's impact_cues list and return it sorted by time."""
    cues = []
    for n, item in enumerate(raw or (), 1):
        where = f'impact_cues[{n}]'
        if isinstance(item, ImpactCue):
            item = asdict(item)
        unknown = set(item) - set(ImpactCue.__dataclass_fields__)
        if unknown:
            raise ValueError(f'{where}: unknown key(s) {", ".join(sorted(unknown))}')
        if 'time' not in item or item.get('type') not in TYPES:
            raise ValueError(f'{where}: needs "time" and a "type" of {" or ".join(TYPES)}')
        cue = ImpactCue(**item)
        if not 0 <= cue.time or (duration is not None and cue.time >= duration):
            raise ValueError(f'{where}: time {cue.time}s is outside the episode')
        if cue.type == 'insert_card' and not str(cue.prompt).strip():
            raise ValueError(f'{where}: insert_card needs a "prompt" describing this moment')
        if not 0 <= cue.hitstop_frames <= 12 or not 1 <= cue.impact_frames <= 12:
            raise ValueError(f'{where}: hitstop_frames must be 0-12 and impact_frames 1-12')
        if len(cue.subliminal_text.split()) > 5:
            raise ValueError(f'{where}: subliminal_text is limited to 5 words')
        if not 0 <= cue.shake_intensity <= 1:
            raise ValueError(f'{where}: shake_intensity must be 0.0-1.0')
        cues.append(cue)
    cues.sort(key=lambda c: c.time)
    for a, b in zip(cues, cues[1:]):
        if b.time - a.time < MIN_GAP:
            raise ValueError(f'impact_cues at {a.time}s and {b.time}s are closer than {MIN_GAP}s')
    return cues


def check_frame_style(style: str) -> str:
    if style not in FRAME_STYLES:
        raise ValueError(f'frame_style must be one of {", ".join(FRAME_STYLES)}')
    return style


def enabled(ep) -> bool:
    return bool(ep.impact_cues) or ep.frame_style != 'full'


def cue_warnings(cues: list[ImpactCue]) -> list[str]:
    if len(cues) > RECOMMENDED_CUES:
        return [f'{len(cues)} impact cues; keep it to {RECOMMENDED_CUES} or fewer so they stay punchy']
    return []


def audio_signature(cues: list[ImpactCue]) -> str:
    """Identifies the hits baked into the WAV stems. Empty when there are none."""
    return ','.join(f'{c.time:.3f}' for c in cues)


def read_marker(folder: Path) -> dict:
    path = Path(folder) / MARKER_NAME
    return json.loads(path.read_text(encoding='utf-8')) if path.is_file() else {}


def write_marker(folder: Path, data: dict | None) -> None:
    path = Path(folder) / MARKER_NAME
    if data:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(data) + '\n', encoding='utf-8')
    elif path.is_file():
        path.unlink()


def plan(frame: int, fps: int, cues: list[ImpactCue]):
    """Return (mode, source_frame, cue_index, k) for one output frame.

    'impact' starts on the cue time, 'hold' freezes the frames just before it, 'punch' follows it.
    """
    found = ('none', frame, None, 0)
    for i, cue in enumerate(cues):
        hit = round(cue.time * fps)
        end = hit + cue.impact_frames
        if hit <= frame < end:
            return 'impact', hit, i, frame - hit
        if hit - cue.hitstop_frames <= frame < hit:
            found = ('hold', max(0, hit - cue.hitstop_frames - 1), i, 0)
        elif end <= frame < end + PUNCH_FRAMES and found[0] == 'none':
            found = ('punch', frame, i, frame - end)
    return found


def active_windows(cues: list[ImpactCue], fps: int) -> list[list[int]]:
    """Frame ranges [start, end) that effects touch, for motion QA."""
    return [[max(0, round(c.time * fps) - c.hitstop_frames), round(c.time * fps) + c.impact_frames + PUNCH_FRAMES]
            for c in cues]


def box_for(size: tuple[int, int], style: str) -> tuple[int, int, int, int]:
    """Visible picture area. Letterbox applies to vertical renders only."""
    w, h = size
    ratio = FRAME_STYLES[style]
    if ratio is None or w >= h:
        return 0, 0, w, h
    bh = min(h, round(w * ratio[1] / ratio[0]))
    top = (h - bh) // 2
    return 0, top, w, top + bh


def cover(image: Image.Image, size: tuple[int, int]) -> Image.Image:
    return ImageOps.fit(image.convert('RGB'), size, Image.Resampling.LANCZOS)


def _otsu(gray: np.ndarray) -> float:
    hist = np.bincount(gray.ravel(), minlength=256).astype('f8')
    count = hist.cumsum()
    total = (hist * np.arange(256)).cumsum()
    rest = count[-1] - count
    with np.errstate(divide='ignore', invalid='ignore'):
        between = (total[-1] * count - total * count[-1]) ** 2 / (count * rest)
    return float(np.nanargmax(np.where(np.isfinite(between), between, 0)))


def silhouette(image: Image.Image, *, invert: bool = False) -> Image.Image:
    """Two-tone ink version of a frame: black shapes on a white field, with contrasting outlines."""
    soft = ImageOps.autocontrast(image.convert('L'), cutoff=1).filter(ImageFilter.GaussianBlur(image.width / 700))
    gray = np.asarray(soft)
    light = gray > _otsu(gray)
    if light.mean() < .5:
        light = ~light
    f = gray.astype('f4')
    mag = np.hypot(ndimage.sobel(f, 0), ndimage.sobel(f, 1))
    edges = ndimage.binary_dilation(mag > max(80., float(np.percentile(mag, 93))))
    out = light ^ edges
    if invert:
        out = ~out
    return Image.fromarray((out * 255).astype('u1'), 'L').convert('RGB')


def starburst(image: Image.Image, seed: int, *, focus=(.5, .45)) -> Image.Image:
    """Radial speed lines that leave the subject clear."""
    w, h = image.size
    cx, cy = w * focus[0], h * focus[1]
    far = math.hypot(w, h)
    rng = np.random.default_rng(seed)
    mask = Image.new('L', (w, h), 0)
    draw = ImageDraw.Draw(mask)
    for angle in np.linspace(0, math.tau, 90, endpoint=False):
        a = angle + rng.uniform(-.03, .03)
        half = rng.uniform(.004, .018)
        inner = rng.uniform(.34, .58) * w
        draw.polygon(
            [(cx + inner * math.cos(a), cy + inner * 1.15 * math.sin(a)),
             (cx + far * math.cos(a - half), cy + far * math.sin(a - half)),
             (cx + far * math.cos(a + half), cy + far * math.sin(a + half))],
            fill=int(rng.uniform(170, 245)),
        )
    # Inverting under each ray keeps the burst visible over both black and white areas.
    base = image.convert('RGB')
    return Image.composite(ImageOps.invert(base), base, mask)


def _font(size: int):
    """Thin handwritten face, overridable with STUDIO_IMPACT_FONT."""
    windows = Path(os.environ.get('WINDIR', 'C:/Windows')) / 'Fonts'
    for path in (os.environ.get('STUDIO_IMPACT_FONT'), ROOT / 'assets/font/impact.ttf',
                 windows / 'Inkfree.ttf', windows / 'segoepr.ttf'):
        if path and Path(path).is_file():
            return ImageFont.truetype(str(path), size)
    font = ImageFont.truetype(str(ROOT / 'assets/font/Montserrat.ttf'), size)
    font.set_variation_by_axes([300])
    return font


def draw_text(image: Image.Image, text: str) -> Image.Image:
    """Set the short line in the upper third, above the captions and inside the phone safe area."""
    if not text.strip():
        return image
    out = image.copy()
    w, h = out.size
    size = max(18, round(min(w, h) * .095))
    font = _font(size)
    limit = w * .72
    if font.getlength(text) > limit:
        size = max(14, int(size * limit / font.getlength(text)))
        font = _font(size)
    xy = (w * .48, h * .2)
    band = out.convert('L').crop((int(w * .14), int(xy[1] - size), int(w * .82), int(xy[1] + size)))
    dark = np.asarray(band).mean() < 127
    ink, edge = ('white', 'black') if dark else ('black', 'white')
    # A soft halo lifts the thin strokes off busy linework.
    halo = Image.new('L', out.size, 0)
    ImageDraw.Draw(halo).text(xy, text, font=font, anchor='mm', fill=255, stroke_width=max(4, size // 4),
                              stroke_fill=255)
    halo = halo.filter(ImageFilter.GaussianBlur(size / 8))
    out.paste(Image.new('RGB', out.size, edge), mask=halo)
    ImageDraw.Draw(out).text(xy, text, font=font, anchor='mm', fill=ink,
                             stroke_width=max(1, size // 36), stroke_fill=ink)
    return out


def punch(image: Image.Image, k: int, intensity: float, seed: int) -> Image.Image:
    """Decaying micro-zoom (3-5%), damped shake and RGB split after a hit."""
    w, h = image.size
    decay = (1 - k / PUNCH_FRAMES) ** 2
    zoom = 1 + (.03 + .02 * intensity) * decay
    cw, ch = w / zoom, h / zoom
    phase = (seed % 628) / 100 + k * 2.4
    amp = .018 * w * intensity * decay
    left = min(max((w - cw) / 2 + amp * math.cos(phase), 0), w - cw)
    top = min(max((h - ch) / 2 + amp * math.sin(phase * 1.7), 0), h - ch)
    out = image.resize((w, h), Image.Resampling.BICUBIC, box=(left, top, left + cw, top + ch))
    split = round(.008 * w * intensity * decay)
    if split:
        px = np.asarray(out).copy()
        px[:, :-split, 0] = px[:, split:, 0]
        px[:, split:, 2] = px[:, :-split, 2]
        out = Image.fromarray(px, 'RGB')
    return out


def _seed(cue: ImpactCue) -> int:
    if cue.seed is not None:
        return cue.seed
    return int(hashlib.sha256(f'{cue.time}|{cue.type}|{cue.prompt}'.encode()).hexdigest()[:8], 16)


class FxSession:
    """Wrap a render session so render_image(t) returns the finished, effected frame.

    Python captions are lifted off the source frame and drawn last, so zoom, shake, threshold and
    letterbox never distort them. Scenes that draw captions in the browser keep them in the source.
    """

    def __init__(self, base, cues, style: str, cards: dict, fps: int):
        self.base, self.cues, self.style, self.cards, self.fps = base, cues, check_frame_style(style), cards, fps
        self.captions = getattr(base, 'captions', None)
        if self.captions:
            base.captions = None
        self._source: OrderedDict[int, Image.Image] = OrderedDict()

    def _frame(self, index: int) -> Image.Image:
        if index in self._source:
            self._source.move_to_end(index)
        else:
            self._source[index] = self.base.render_image(index / self.fps)
            if len(self._source) > 3:
                self._source.popitem(last=False)
        return self._source[index]

    def render_image(self, t: float) -> Image.Image:
        index = round(t * self.fps)
        mode, source, i, k = plan(index, self.fps, self.cues)
        # The source is needed for its size even when a card replaces the picture.
        full = self._frame(source)
        box = box_for(full.size, self.style)
        picture = full.crop(box)
        if i is not None:
            cue = self.cues[i]
            if mode == 'impact':
                if cue.type == 'insert_card':
                    picture = cover(self.cards[i], picture.size)
                else:
                    picture = starburst(silhouette(picture, invert=k % 2 == 1), _seed(cue))
                picture = draw_text(picture, cue.subliminal_text)
            elif mode == 'punch':
                picture = punch(picture, k, cue.shake_intensity, _seed(cue))
        out = Image.new('RGB', full.size, 'black')
        out.paste(picture, box[:2])
        if self.captions:
            from eevee_render import caption
            caption(out, self.captions, t)
        return out

    def render_rgb_bytes(self, t: float) -> bytes:
        return self.render_image(t).tobytes()


def strip_sheet(session: FxSession, duration: float, notes: dict[int, str] | None = None) -> Image.Image:
    """One PRE / IMPACT / POST row per cue for the review folder."""
    fps, last = session.fps, round(duration * session.fps) - 1
    rows = []
    for i, cue in enumerate(session.cues):
        hit = round(cue.time * fps)
        picks = (('PRE', hit - cue.hitstop_frames - 1), ('IMPACT', hit), ('POST', hit + cue.impact_frames))
        tiles = []
        for label, frame in picks:
            frame = min(max(frame, 0), last)
            image = session.render_image(frame / fps)
            scale = 640 / max(image.size)
            tiles.append((label, frame, image.resize((round(image.width * scale), round(image.height * scale)),
                                                     Image.Resampling.LANCZOS)))
        rows.append((i, cue, tiles))
    tw, th = rows[0][2][0][2].size
    banner, foot = 40, 26
    sheet = Image.new('RGB', (tw * 3 + 16, len(rows) * (banner + th + foot)), (28, 32, 42))
    draw = ImageDraw.Draw(sheet)
    font = ImageFont.load_default(17)
    for row, (i, cue, tiles) in enumerate(rows):
        y = row * (banner + th + foot)
        note = (notes or {}).get(i, '')
        draw.text((8, y + 10), f'CUE {i + 1}  {cue.time:.2f}s  {cue.type}  {note}', font=font, fill=(255, 223, 122))
        for n, (label, frame, tile) in enumerate(tiles):
            x = n * (tw + 8)
            sheet.paste(tile, (x, y + banner))
            draw.text((x + 8, y + banner + th + 4), f'{label}  frame {frame}', font=font, fill=(228, 232, 240))
    return sheet

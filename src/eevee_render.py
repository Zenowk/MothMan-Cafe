"""One headless Blender process per cut, with native .blend or directed JS scenes."""
from bisect import bisect_right
from contextlib import ExitStack, contextmanager
from functools import lru_cache
import json
import os
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]


def blender_binary():
    configured = os.environ.get('BLENDER_BIN') or shutil.which('blender')
    if configured:
        return configured
    folder = Path(os.environ.get('ProgramFiles', 'C:/Program Files')) / 'Blender Foundation'
    candidates = sorted(folder.glob('Blender 5.*/blender.exe'))
    if not candidates:
        raise FileNotFoundError('Install Blender 5 or set BLENDER_BIN to its executable')
    return str(candidates[-1])


@lru_cache(maxsize=64)
def _font(size):
    font = ImageFont.truetype(str(ROOT / 'assets/font/Montserrat.ttf'), size)
    font.set_variation_by_axes([900])
    return font


def caption(image, cues, t):
    i = bisect_right(cues, t, key=lambda cue: cue[0]) - 1
    if i < 0 or t >= cues[i][1]:
        return
    start, _, label = cues[i]
    w, h = image.size
    wide = w > h
    u = min((t-start)/.15, 1) - 1
    size = max(24, round((h*.068 if wide else w*.072) * (1 + u*u*(.38*u+.28))))
    font = _font(size)
    limit = w * (.56 if wide else .84)
    if font.getlength(label) > limit:
        font = _font(max(20, int(size*limit/font.getlength(label))))
    x, y = (w*.5,h*.86) if wide else (w*.48,h*.685)
    dx, dy = font.getlength(label)/2 + size*.28, size*.70
    draw = ImageDraw.Draw(image)
    draw.rectangle((x-dx,y-dy,x+dx,y+dy),fill='#050608')
    draw.text((x,y),label,font=font,anchor='mm',fill='white')


class EeveeFrames:
    def __init__(self, process, path, page, captions):
        self.process, self.path, self.page, self.captions = process, path, page, captions

    def render_image(self, t):
        data = self.page.evaluate('t => window.__STUDIO__.sampleEevee(t)', float(t)) if self.page else json.dumps({'t':t})
        self.process.stdin.write(data + '\n')
        self.process.stdin.flush()
        for line in self.process.stdout:
            if line.strip() == 'EEVEE_FRAME_READY':
                with Image.open(self.path) as im:
                    image = im.convert('RGB')
                if self.captions:
                    caption(image,self.captions,t)
                return image
            if 'Saved:' not in line:
                print(line.rstrip(), flush=True)
        raise RuntimeError(f'Blender stopped at {t:.3f}s (exit {self.process.wait()})')

    def render_rgb_bytes(self,t):
        return self.render_image(t).tobytes()


@contextmanager
def render_session(scene_module, width, height, *, style='roblox', captions_data=None):
    from three_render import ThreeSession, resolve_scene_file
    if style in ('analog','lowpoly') and not scene_module.endswith('.blend'):
        with ThreeSession(scene_module,width,height,style=style,captions_data=captions_data) as retro:
            yield retro
        return
    native = scene_module.endswith('.blend')
    scene = ROOT / scene_module if native else resolve_scene_file(scene_module)
    if not scene.is_file():
        raise FileNotFoundError(scene)
    with ExitStack() as stack:
        page = None
        if not native:
            stage = stack.enter_context(ThreeSession(scene_module,width,height,style=style))
            page = stage._page
        folder = Path(stack.enter_context(TemporaryDirectory()))
        worker = Path(__file__).with_name('eevee_worker.py')
        command = [blender_binary(), '-b', '--factory-startup', '--disable-autoexec', '--python-exit-code', '1',
                   '-P', str(worker), '--', str(scene), str(folder), str(width), str(height)]
        print('Production renderer: Blender EEVEE', flush=True)
        with subprocess.Popen(command,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,
                              text=True,encoding='utf-8',errors='replace') as process:
            try:
                yield EeveeFrames(process,folder/'frame.png',page,captions_data)
            finally:
                process.stdin.close()
                process.stdout.read()

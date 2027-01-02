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
import time

if os.name == 'nt':
    import msvcrt
else:
    import fcntl

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]


def _lock_nonblocking(fh) -> bool:
    if os.name == 'nt':
        fh.seek(0)
        try:
            msvcrt.locking(fh.fileno(), msvcrt.LK_NBLCK, 1)
            return True
        except OSError:
            return False
    try:
        fcntl.flock(fh.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        return True
    except OSError:
        return False


def _unlock(fh) -> None:
    if os.name == 'nt':
        fh.seek(0)
        msvcrt.locking(fh.fileno(), msvcrt.LK_UNLCK, 1)
    else:
        fcntl.flock(fh.fileno(), fcntl.LOCK_UN)


@contextmanager
def blender_slot(max_workers: int | None = None, lock_dir: Path | None = None, poll_interval: float = 0.25):
    """Acquire one cross-process Blender render slot (default max 2 via STUDIO_MAX_BLENDER)."""
    cap = max(1, int(max_workers if max_workers is not None else os.environ.get('STUDIO_MAX_BLENDER', '2')))
    directory = Path(lock_dir) if lock_dir is not None else (ROOT / 'work' / '.locks')
    directory.mkdir(parents=True, exist_ok=True)
    waiting_logged = False
    while True:
        for slot in range(cap):
            lock_path = directory / f'blender-slot-{slot}.lock'
            fh = open(lock_path, 'a+b')
            try:
                # Never write here: Windows refuses a write to a byte another render has locked, and an empty file locks just as well.
                if _lock_nonblocking(fh):
                    try:
                        yield slot
                    finally:
                        try:
                            _unlock(fh)
                        finally:
                            fh.close()
                    return
                fh.close()
            except Exception:
                fh.close()
                raise
        if not waiting_logged:
            print(f'[eevee_render] All {cap} Blender slot(s) busy; waiting...', flush=True)
            waiting_logged = True
        time.sleep(poll_interval)


def _blender_popen_kwargs() -> dict:
    """Keep headless Blender below normal priority on Windows so the desktop stays responsive."""
    if os.name == 'nt' and hasattr(subprocess, 'BELOW_NORMAL_PRIORITY_CLASS'):
        return {'creationflags': subprocess.BELOW_NORMAL_PRIORITY_CLASS}
    return {}


def blender_binary():
    if os.environ.get('STUDIO_RENDER') == 'off':
        raise RuntimeError('Renders are off for this session. Check the work by reading and with the code tests.')
    configured = os.environ.get('BLENDER_BIN') or shutil.which('blender')
    if configured:
        return configured
    folder = Path(os.environ.get('ProgramFiles', 'C:/Program Files')) / 'Blender Foundation'
    candidates = sorted(folder.glob('Blender 5.*/blender.exe'))
    if not candidates:
        raise FileNotFoundError('Install Blender 5 or set BLENDER_BIN to its executable')
    return str(candidates[-1])


def gpu_mode():
    """OpenGL drew story films a quarter faster than Vulkan on Windows, with the same pixels. Set STUDIO_GPU_BACKEND to change it."""
    mode = os.environ.get('STUDIO_GPU_BACKEND', 'opengl' if os.name == 'nt' else '').strip()
    return ['--gpu-backend', mode] if mode else []


@lru_cache(maxsize=64)
def _font(size):
    font = ImageFont.truetype(str(ROOT / 'assets/font/Montserrat.ttf'), size)
    font.set_variation_by_axes([900])
    return font


def caption(image, cues, t, fill='white'):
    i = bisect_right(cues, t, key=lambda cue: cue[0]) - 1
    if i < 0 or t >= cues[i][1]:
        return
    start, _, label, *place = cues[i]
    w, h = image.size
    wide = w > h
    u = min((t-start)/.15, 1) - 1
    size = max(24, round((h*.068 if wide else w*.072) * (1 + u*u*(.38*u+.28))))
    font = _font(size)
    limit = w * (.56 if wide else .84)
    if font.getlength(label) > limit:
        font = _font(max(20, int(size*limit/font.getlength(label))))
    x, y = (w*.5,h*.86) if wide else (w*.48,h*(place[0] if place else .685))
    dx, dy = font.getlength(label)/2 + size*.28, size*.70
    draw = ImageDraw.Draw(image)
    draw.rectangle((x-dx,y-dy,x+dx,y+dy),fill='#050608')
    draw.text((x,y),label,font=font,anchor='mm',fill=fill)


class EeveeFrames:
    def __init__(self, process, path, page, captions):
        self.process, self.path, self.page, self.captions = process, path, page, captions

    def _render_to_path(self, t, out_path: Path | None = None) -> Path:
        if self.page:
            data = self.page.evaluate('t => window.__STUDIO__.sampleEevee(t)', float(t))
            target = self.path
        elif out_path is not None:
            target = Path(out_path)
            data = json.dumps({'t': float(t), 'out': str(target)})
        else:
            target = self.path
            data = json.dumps({'t': float(t)})
        self.process.stdin.write(data + '\n')
        self.process.stdin.flush()
        for line in self.process.stdout:
            if line.strip() == 'EEVEE_FRAME_READY':
                return target
            if 'Saved:' not in line:
                print(line.rstrip(), flush=True)
        raise RuntimeError(f'Blender stopped at {t:.3f}s (exit {self.process.wait()})')

    def film(self, t, out_path, have=''):
        """Film one moment of a story file. Returns its fingerprint, and whether a picture was made. The same fingerprint as `have` makes none."""
        self.process.stdin.write(json.dumps({'t': float(t), 'out': str(out_path), 'have': have}) + '\n')
        self.process.stdin.flush()
        mark = ''
        for line in self.process.stdout:
            line = line.strip()
            if line.startswith('EEVEE_MARK '):
                mark = line.split()[1]
            elif line in ('EEVEE_FRAME_READY', 'EEVEE_FRAME_SAME'):
                return mark, line == 'EEVEE_FRAME_READY'
            elif 'Saved:' not in line and not line.startswith('Time:') and line:
                print(line, flush=True)
        raise RuntimeError(f'Blender stopped at {t:.3f}s (exit {self.process.wait()})')

    def render_image(self, t):
        path = self._render_to_path(t)
        with Image.open(path) as im:
            image = im.convert('RGB')
        if self.captions:
            caption(image,self.captions,t)
        return image

    def save_png(self, t, target_path: Path) -> None:
        """Write frame PNG atomically, writing straight from Blender for native .blend scenes."""
        target_path = Path(target_path)
        tmp_path = target_path.with_suffix('.png.tmp')
        if self.captions:
            self.render_image(t).save(tmp_path, format='PNG', compress_level=0)
        else:
            src_path = self._render_to_path(t, out_path=tmp_path)
            if src_path != tmp_path:
                shutil.copyfile(src_path, tmp_path)
        tmp_path.replace(target_path)

    def render_rgb_bytes(self,t):
        return self.render_image(t).tobytes()


def _caption_mark(cues, t):
    """What the caption looks like at this moment, so a changed word is filmed again."""
    i = bisect_right(cues or [], t, key=lambda cue: cue[0]) - 1
    if i < 0 or t >= cues[i][1]:
        return '-'
    return f"{min((t - cues[i][0]) / .15, 1):.3f} {'|'.join(map(str, cues[i][2:]))}"


def film_frames(scene_module, size, frames, folder, fps, *, captions_data=None, style='roblox', workers=None, samples=None):
    """Film these frame numbers of a story file into `folder`, two Blenders at a time. Returns how many needed filming.

    Every picture keeps its fingerprint beside it. A frame whose fingerprint still matches is left alone, so a small
    edit costs a small render. Captions are drawn in the background while Blender is already on the next frame.
    """
    from collections import deque
    from concurrent.futures import ThreadPoolExecutor
    from threading import Lock, Semaphore, Thread
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    todo, lock, made, errors, room = deque(frames), Lock(), [0], [], Semaphore(6)
    total = len(todo)
    workers = workers or min(2, max(1, int(os.environ.get('STUDIO_MAX_BLENDER', '2'))))
    if total < 48:
        workers = 1      # opening a second Blender costs more than it saves

    def finish(raw, target, t, mark, words, stamp):
        try:
            with Image.open(raw) as im:
                image = im.convert('RGB')
            if captions_data and words != '-':
                caption(image, captions_data, t)
            # Raw frames are 6 MB each and the project may sit on a slow drive, so only the packed picture goes there.
            packed = target.with_suffix('.new.png')
            image.save(packed, format='PNG', compress_level=2)
            packed.replace(target)
            raw.unlink()
            target.with_suffix('.mark').write_text(f'{mark}\n{stamp}', encoding='utf-8')
        except Exception as error:
            errors.append(error)
        finally:
            room.release()

    def work(side, pool):
        frame = None
        try:
            with render_session(scene_module, *size, style=style, samples=samples) as session:
                while not errors:
                    with lock:
                        if not todo:
                            return
                        frame = todo.pop() if side else todo.popleft()      # one from each end until they meet
                        left = len(todo)
                    t, target = frame / fps, folder / f'frame_{frame:06d}.png'
                    note, words, have = target.with_suffix('.mark'), _caption_mark(captions_data, t), ''
                    stamp = f'{size[0]}x{size[1]} {words}'
                    if note.is_file() and target.is_file() and target.stat().st_size:
                        mark, _, said = note.read_text(encoding='utf-8').partition('\n')
                        have = mark if said == stamp else ''
                    raw = Path(fast) / f'frame_{frame:06d}.png'
                    mark, new = session.film(t, raw, have)
                    frame = None
                    if new:
                        note.unlink(missing_ok=True)
                        room.acquire()
                        pool.submit(finish, raw, target, t, mark, words, stamp)
                        made[0] += 1
                    if left and left % 300 == 0:
                        print(f'{total - left}/{total}', flush=True)
        except Exception as error:
            if frame is not None:
                with lock:
                    (todo.append if side else todo.appendleft)(frame)
            failed.append(error)

    failed = []
    with TemporaryDirectory(prefix='studio-frames-') as fast, ThreadPoolExecutor(3) as pool:
        crew = [Thread(target=work, args=(side, pool)) for side in range(workers)]
        for one in crew:
            one.start()
        for one in crew:
            one.join()
    if errors or todo:
        raise RuntimeError(f'{len(todo)} frames were not filmed') from (errors + failed + [None])[0]
    return made[0]


@contextmanager
def render_session(scene_module, width, height, *, style='roblox', captions_data=None, samples=None):
    from three_render import ThreeSession, resolve_scene_file
    if style in ('analog','lowpoly') and not scene_module.endswith('.blend'):
        with ThreeSession(scene_module,width,height,style=style,captions_data=captions_data) as retro:
            yield retro
        return
    native = scene_module.endswith(('.blend', '.json'))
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
        command = [blender_binary(), '-b', '--factory-startup', '--disable-autoexec', '--python-exit-code', '1']
        raw_threads = str(os.environ.get('STUDIO_BLENDER_THREADS', '')).strip()
        if raw_threads.isdigit() and int(raw_threads) > 0:
            command.extend(['-t', str(int(raw_threads))])
        if scene_module.endswith('.json'):
            command[2:2] = gpu_mode()
        command.extend(['-P', str(worker), '--', str(scene), str(folder), str(width), str(height)])
        print('Production renderer: Blender EEVEE', flush=True)
        stack.enter_context(blender_slot())
        env = {**os.environ, 'BLENDER_EEVEE_SAMPLES': str(samples)} if samples else None      # rough cuts need fewer passes
        with subprocess.Popen(command,env=env,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,
                              text=True,encoding='utf-8',errors='replace',**_blender_popen_kwargs()) as process:
            try:
                yield EeveeFrames(process,folder/'frame.png',page,captions_data)
            finally:
                process.stdin.close()
                process.stdout.read()

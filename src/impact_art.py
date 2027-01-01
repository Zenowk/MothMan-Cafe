"""Generate 2D impact cards with an image model on this machine, cached per production and cue.

Backends (all local): ComfyUI API, Automatic1111/Forge API, stable-diffusion.cpp CLI, or diffusers
run by a separate Python. Configure work/impact-backend.json or STUDIO_IMPACT_* variables.
Cards are generated before the renderer starts and the backend is told to free VRAM afterwards.
"""
import argparse
import base64
from contextlib import contextmanager
import hashlib
from io import BytesIO
import json
import math
import os
from pathlib import Path
import random
import subprocess
from tempfile import TemporaryDirectory
import time
from urllib import error, parse, request
import uuid

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageOps

import vfx

ROOT = Path(__file__).resolve().parents[1]
CONFIG_PATH = ROOT / 'work' / 'impact-backend.json'
CACHE_DIR = ROOT / 'work' / 'impact-cache'
TEMPLATE_VERSION = 1
SIZES = {'portrait': (832, 1216), 'square': (1024, 1024), 'box43': (1152, 896), 'landscape': (1216, 832)}
STYLES = {
    'ink_sketch': 'raw black and white ink sketch of {prompt}, pure white background, harsh black brush strokes, '
                  'heavy crosshatching, radial speed lines, extreme contrast, one clear subject, no text',
    'bw_manga': 'black and white manga impact panel of {prompt}, solid black shadows, screentone, radial speed '
                'lines, dramatic foreshortening, extreme contrast, no speech bubbles, no text',
    'retro_ui': 'monochrome 1-bit retro computer screen graphic of {prompt}, pure black background, white pixel '
                'linework, scanlines, extreme contrast, no text',
}
NEGATIVE = ('text, letters, words, watermark, signature, logo, caption, colour, photograph, 3d render, '
            'soft gradient, blurry, low contrast, frame border')
DEFAULTS = {'backend': '', 'url': '', 'binary': '', 'model': '', 'checkpoint': '', 'workflow': '', 'python': '',
            'args': [], 'steps': 24, 'cfg': 7.0, 'sampler': '', 'timeout': 600, 'sizes': {}}
ENV = {'backend': 'STUDIO_IMPACT_BACKEND', 'url': 'STUDIO_IMPACT_URL', 'model': 'STUDIO_IMPACT_MODEL',
       'binary': 'STUDIO_IMPACT_BIN', 'python': 'STUDIO_IMPACT_PYTHON', 'checkpoint': 'STUDIO_IMPACT_CHECKPOINT'}
DEFAULT_URLS = {'comfyui': 'http://127.0.0.1:8188', 'a1111': 'http://127.0.0.1:7860'}
SETUP = f'''No local image backend is ready for insert_card art.
Configure one in {CONFIG_PATH} (see templates/production.md, "Impact frames"):
  {{"backend": "comfyui", "checkpoint": "<model>.safetensors"}}       ComfyUI on 127.0.0.1:8188
  {{"backend": "a1111"}}                                              Automatic1111 or Forge started with --api
  {{"backend": "sdcpp", "binary": "<path>/sd-cli.exe", "model": "<model>.safetensors"}}
  {{"backend": "diffusers", "python": "<venv>/Scripts/python.exe", "model": "<local model folder>"}}
Check it with: studio.cmd src/impact_art.py --check
Or pass --impact-fallback to preview layout with procedural placeholder art.'''


class ImpactArtError(RuntimeError):
    pass


def load_config(path: Path | None = None) -> dict:
    path = Path(path or CONFIG_PATH)
    config = dict(DEFAULTS)
    if path.is_file():
        config.update(json.loads(path.read_text(encoding='utf-8')))
    for key, name in ENV.items():
        if os.environ.get(name):
            config[key] = os.environ[name]
    config['backend'] = str(config['backend']).strip().lower()
    return config


# --- HTTP backends ---------------------------------------------------------

def _base_url(config: dict) -> str:
    url = (config['url'] or DEFAULT_URLS[config['backend']]).rstrip('/')
    if parse.urlparse(url).hostname not in ('127.0.0.1', 'localhost', '::1'):
        raise ImpactArtError(f'Impact art is local only; {url} is not a loopback address')
    return url


def _http(url: str, payload=None, timeout: float = 30) -> bytes:
    opener = request.build_opener(request.ProxyHandler({}))
    data = None if payload is None else json.dumps(payload).encode()
    req = request.Request(url, data=data, headers={'Content-Type': 'application/json'})
    try:
        with opener.open(req, timeout=timeout) as response:
            return response.read()
    except (error.URLError, TimeoutError, ConnectionError) as exc:
        detail = exc.read().decode(errors='replace')[:400] if isinstance(exc, error.HTTPError) else exc
        raise ImpactArtError(f'{url}: {detail}') from None


class A1111:
    def __init__(self, config):
        self.config, self.url = config, _base_url(config)

    def probe(self):
        _http(self.url + '/sdapi/v1/sd-models', timeout=5)

    def prepare(self):
        self.probe()
        self._quiet('/sdapi/v1/reload-checkpoint')

    def generate(self, prompt, negative, size, seed):
        body = {'prompt': prompt, 'negative_prompt': negative, 'width': size[0], 'height': size[1], 'seed': seed,
                'steps': self.config['steps'], 'cfg_scale': self.config['cfg'],
                'sampler_name': self.config['sampler'] or 'DPM++ 2M'}
        if self.config['checkpoint']:
            body['override_settings'] = {'sd_model_checkpoint': self.config['checkpoint']}
        reply = json.loads(_http(self.url + '/sdapi/v1/txt2img', body, self.config['timeout']))
        return Image.open(BytesIO(base64.b64decode(reply['images'][0].split(',')[-1])))

    def _quiet(self, path, payload={}):
        try:
            _http(self.url + path, payload, 60)
        except ImpactArtError as exc:
            print(f'[impact_art] note: {exc}')

    def unload(self):
        self._quiet('/sdapi/v1/unload-checkpoint')


class ComfyUI:
    def __init__(self, config):
        self.config, self.url = config, _base_url(config)

    def probe(self):
        _http(self.url + '/system_stats', timeout=5)
        if not (self.config['checkpoint'] or self.config['workflow']):
            raise ImpactArtError('ComfyUI needs "checkpoint" or an API-format "workflow" file in the config')

    prepare = probe

    def _workflow(self, values: dict) -> dict:
        if self.config['workflow']:
            graph = json.loads(Path(self.config['workflow']).read_text(encoding='utf-8'))

            def fill(node):
                if isinstance(node, dict):
                    return {k: fill(v) for k, v in node.items()}
                if isinstance(node, list):
                    return [fill(v) for v in node]
                if isinstance(node, str) and node.startswith('{') and node[1:-1] in values:
                    return values[node[1:-1]]
                return node

            return fill(graph)
        return {
            '1': {'class_type': 'CheckpointLoaderSimple', 'inputs': {'ckpt_name': self.config['checkpoint']}},
            '2': {'class_type': 'CLIPTextEncode', 'inputs': {'text': values['prompt'], 'clip': ['1', 1]}},
            '3': {'class_type': 'CLIPTextEncode', 'inputs': {'text': values['negative'], 'clip': ['1', 1]}},
            '4': {'class_type': 'EmptyLatentImage',
                  'inputs': {'width': values['width'], 'height': values['height'], 'batch_size': 1}},
            '5': {'class_type': 'KSampler', 'inputs': {
                'model': ['1', 0], 'positive': ['2', 0], 'negative': ['3', 0], 'latent_image': ['4', 0],
                'seed': values['seed'], 'steps': self.config['steps'], 'cfg': self.config['cfg'],
                'sampler_name': self.config['sampler'] or 'euler_ancestral', 'scheduler': 'normal', 'denoise': 1.0}},
            '6': {'class_type': 'VAEDecode', 'inputs': {'samples': ['5', 0], 'vae': ['1', 2]}},
            '7': {'class_type': 'SaveImage', 'inputs': {'images': ['6', 0], 'filename_prefix': 'impact'}},
        }

    def generate(self, prompt, negative, size, seed):
        graph = self._workflow({'prompt': prompt, 'negative': negative, 'width': size[0], 'height': size[1],
                                'seed': seed})
        job = json.loads(_http(self.url + '/prompt', {'prompt': graph, 'client_id': uuid.uuid4().hex}))['prompt_id']
        deadline = time.monotonic() + self.config['timeout']
        while time.monotonic() < deadline:
            history = json.loads(_http(f'{self.url}/history/{job}')).get(job)
            if history:
                for node in history.get('outputs', {}).values():
                    for item in node.get('images', ()):
                        query = parse.urlencode({k: item.get(k, '') for k in ('filename', 'subfolder', 'type')})
                        return Image.open(BytesIO(_http(f'{self.url}/view?{query}', timeout=60)))
                raise ImpactArtError(f'ComfyUI produced no image: {history.get("status")}')
            time.sleep(1)
        raise ImpactArtError('ComfyUI timed out')

    def unload(self):
        try:
            _http(self.url + '/free', {'unload_models': True, 'free_memory': True})
        except ImpactArtError as exc:
            print(f'[impact_art] could not free ComfyUI memory: {exc}')


# --- Process backends (VRAM is released when the process exits) -------------

def _run(command, config, env=None):
    try:
        done = subprocess.run(command, capture_output=True, text=True, errors='replace',
                              timeout=config['timeout'], env=env, check=False)
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise ImpactArtError(f'{command[0]}: {exc}') from None
    if done.returncode:
        raise ImpactArtError(f'{command[0]} failed: {(done.stderr or done.stdout)[-600:]}')


class SdCpp:
    def __init__(self, config):
        self.config = config

    def probe(self):
        if not Path(self.config['binary']).is_file():
            raise ImpactArtError(f'sd.cpp binary not found: {self.config["binary"] or "(unset)"}')
        if self.config['model'] and not Path(self.config['model']).is_file():
            raise ImpactArtError(f'sd.cpp model not found: {self.config["model"]}')

    prepare = probe

    def command(self, prompt, negative, size, seed, out):
        c = self.config
        command = [c['binary'], *(['-m', c['model']] if c['model'] else []), '-p', prompt, '-n', negative,
                   '-W', str(size[0]), '-H', str(size[1]), '--steps', str(c['steps']),
                   '--cfg-scale', str(c['cfg']), '--seed', str(seed), '-o', str(out)]
        if c['sampler']:
            command += ['--sampling-method', c['sampler']]
        return command + [str(a) for a in c['args']]

    def generate(self, prompt, negative, size, seed):
        with TemporaryDirectory() as temp:
            out = Path(temp) / 'card.png'
            _run(self.command(prompt, negative, size, seed, out), self.config)
            with Image.open(out) as image:
                return image.convert('RGB')

    def unload(self):
        pass


_DIFFUSERS_WORKER = '''
import json, sys, torch
from pathlib import Path
from diffusers import AutoPipelineForText2Image, StableDiffusionPipeline, StableDiffusionXLPipeline
job = json.loads(sys.argv[1])
device = "cuda" if torch.cuda.is_available() else "cpu"
kind = torch.float16 if device == "cuda" else torch.float32
model = job["model"]
if Path(model).is_file():
    cls = StableDiffusionXLPipeline if "xl" in Path(model).name.lower() else StableDiffusionPipeline
    pipe = cls.from_single_file(model, torch_dtype=kind, local_files_only=True)
else:
    pipe = AutoPipelineForText2Image.from_pretrained(model, torch_dtype=kind, local_files_only=True)
if device == "cuda":
    pipe.enable_model_cpu_offload()
pipe(prompt=job["prompt"], negative_prompt=job["negative"], width=job["width"], height=job["height"],
     num_inference_steps=job["steps"], guidance_scale=job["cfg"],
     generator=torch.Generator("cpu").manual_seed(job["seed"])).images[0].save(job["out"])
'''


class Diffusers:
    def __init__(self, config):
        self.config = config

    def probe(self):
        if not Path(self.config['python']).is_file():
            raise ImpactArtError('diffusers backend needs "python": an interpreter with torch and diffusers')
        if not self.config['model'] or not Path(self.config['model']).exists():
            raise ImpactArtError('diffusers backend needs "model": a local model file or folder')

    prepare = probe

    def generate(self, prompt, negative, size, seed):
        env = os.environ.copy()
        for key in ('USERPROFILE', 'APPDATA', 'LOCALAPPDATA', 'HOME', 'TEMP', 'TMP'):
            if env.get('STUDIO_ORIG_' + key):
                env[key] = env['STUDIO_ORIG_' + key]
        env.pop('PYTHONNOUSERSITE', None)
        env['HF_HUB_OFFLINE'] = '1'
        with TemporaryDirectory() as temp:
            job = {'model': self.config['model'], 'prompt': prompt, 'negative': negative, 'width': size[0],
                   'height': size[1], 'steps': self.config['steps'], 'cfg': self.config['cfg'], 'seed': seed,
                   'out': str(Path(temp) / 'card.png')}
            _run([self.config['python'], '-c', _DIFFUSERS_WORKER, json.dumps(job)], self.config, env)
            with Image.open(job['out']) as image:
                return image.convert('RGB')

    def unload(self):
        pass


BACKENDS = {'comfyui': ComfyUI, 'a1111': A1111, 'forge': A1111, 'sdcpp': SdCpp, 'diffusers': Diffusers}


def make_backend(config: dict):
    name = config['backend']
    if not name:
        raise ImpactArtError('No backend configured')
    if name not in BACKENDS:
        raise ImpactArtError(f'Unknown backend "{name}". Choose {", ".join(sorted(BACKENDS))}')
    if name == 'forge':
        config = {**config, 'backend': 'a1111'}
    return BACKENDS[name](config)


# --- Image treatment and cache ----------------------------------------------

def build_prompt(cue: vfx.ImpactCue) -> str:
    if cue.style not in STYLES:
        raise ValueError(f'Unknown impact style "{cue.style}". Choose {", ".join(STYLES)}')
    return STYLES[cue.style].format(prompt=cue.prompt.strip().rstrip('.'))


def crush(image: Image.Image, style: str) -> Image.Image:
    """Force the crisp two-tone print look: despeckle, stretch, then a narrow soft threshold."""
    gray = ImageOps.autocontrast(image.convert('L'), cutoff=2)
    if style != 'retro_ui':
        gray = gray.filter(ImageFilter.MedianFilter(3))
    mid = vfx._otsu(np.asarray(gray))
    lut = [int(np.clip((v - mid) * 6 + 128, 0, 255)) for v in range(256)]
    return gray.point(lut).convert('RGB')


def placeholder(cue: vfx.ImpactCue, size: tuple[int, int], seed: int) -> Image.Image:
    """Procedural stand-in (no model): a figure-shaped ink blot with speed lines and hatching."""
    w, h = size
    rng = random.Random(seed)
    image = Image.new('RGB', size, 'white')
    draw = ImageDraw.Draw(image)
    for _ in range(140):
        x, y = rng.uniform(0, w), rng.uniform(h * .5, h)
        draw.line((x, y, x + w * .09, y - h * .06), fill='black', width=2)
    cx, cy = w * .5, h * .48
    blot = []
    for i in range(48):
        a = math.tau * i / 48
        r = w * (.2 + rng.uniform(-.03, .06))
        blot.append((cx + r * math.cos(a), cy + r * 1.35 * math.sin(a)))
    draw.polygon(blot, fill='black')
    for dx in (-.07, .07):
        draw.ellipse((cx + w * dx - w * .035, cy - h * .09, cx + w * dx + w * .035, cy - h * .05), fill='white')
    draw.ellipse((cx - w * .06, cy, cx + w * .06, cy + h * .1), fill='white')
    return vfx.starburst(image, seed)


def cue_key(cue: vfx.ImpactCue, size: tuple[int, int]) -> str:
    raw = json.dumps([TEMPLATE_VERSION, build_prompt(cue), cue.seed, list(size)])
    return hashlib.sha256(raw.encode()).hexdigest()[:20]


def orientation(aspect: str, frame_style: str) -> str:
    if aspect == '16:9':
        return 'landscape'
    return {'letterbox': 'square', 'letterbox-4:3': 'box43'}.get(frame_style, 'portrait')


def _save(image, path: Path, meta: dict):
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix('.tmp.png')
    image.save(temp, format='PNG')
    temp.replace(path)
    path.with_suffix('.json').write_text(json.dumps(meta, indent=2) + '\n', encoding='utf-8')


@contextmanager
def _session(config):
    backend = make_backend(config)
    backend.prepare()
    try:
        yield backend
    finally:
        backend.unload()


def ensure_cards(production: str, cues, shape: str = 'portrait', *, regen: bool = False, fallback: bool = False,
                 config: dict | None = None, cache_dir: Path | None = None) -> dict[int, dict]:
    """Return {cue index: {'path', 'source', 'seed'}} for every insert_card, generating what is missing."""
    config = config or load_config()
    fallback = fallback or os.environ.get('STUDIO_IMPACT_FALLBACK') == '1'
    size = tuple(config['sizes'].get(shape) or SIZES[shape])
    folder = Path(cache_dir or CACHE_DIR) / production
    cards, missing = {}, []
    for i, cue in enumerate(cues):
        if cue.type != 'insert_card':
            continue
        path = folder / f'{cue_key(cue, size)}.png'
        meta_path = path.with_suffix('.json')
        if not regen and path.is_file() and meta_path.is_file():
            meta = json.loads(meta_path.read_text(encoding='utf-8'))
            # A placeholder is never final: replace it once a backend is configured.
            if meta['source'] != 'fallback' or (fallback and not config['backend']):
                cards[i] = {'path': path, 'source': meta['source'], 'seed': meta['seed']}
                continue
        missing.append((i, cue, path))
    if not missing:
        return cards

    def seed_for(cue):
        return cue.seed if cue.seed is not None else random.randrange(2 ** 31)

    def keep(i, cue, path, image, source, seed):
        _save(image, path, {'source': source, 'seed': seed, 'prompt': build_prompt(cue), 'size': size})
        cards[i] = {'path': path, 'source': source, 'seed': seed}
        print(f'[impact_art] cue {cue.time:.2f}s: {source} card, seed {seed} -> {path}', flush=True)

    try:
        with _session(config) as backend:
            for i, cue, path in missing:
                seed = seed_for(cue)
                image = backend.generate(build_prompt(cue), NEGATIVE, size, seed)
                keep(i, cue, path, crush(image, cue.style), config['backend'], seed)
    except ImpactArtError as exc:
        if not fallback:
            raise ImpactArtError(f'{exc}\n\n{SETUP}') from None
        print(f'[impact_art] {exc}. Using procedural PLACEHOLDER art; do not ship it.', flush=True)
        for i, cue, path in missing:
            if i not in cards:
                seed = seed_for(cue)
                keep(i, cue, path, placeholder(cue, size, seed), 'fallback', seed)
    return cards


def doctor(config: dict) -> str:
    """Report the configured backend and any local server already listening."""
    lines = []
    try:
        make_backend(config).probe()
        lines.append(f'READY: {config["backend"]}')
    except ImpactArtError as exc:
        lines.append(f'NOT READY ({config["backend"] or "no backend configured"}): {exc}')
        for name, path in (('comfyui', '/system_stats'), ('a1111', '/sdapi/v1/sd-models')):
            try:
                _http(DEFAULT_URLS[name] + path, timeout=2)
                lines.append(f'Found a running {name} server at {DEFAULT_URLS[name]}; set "backend": "{name}".')
            except ImpactArtError:
                pass
        lines.append('\n' + SETUP)
    return '\n'.join(lines)


def main(argv=None) -> int:
    from stories import EPISODES, get_episode

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('story', nargs='?', choices=EPISODES)
    parser.add_argument('--check', action='store_true', help='report whether a local backend is ready')
    parser.add_argument('--aspect', choices=('9:16', '16:9'), default='9:16')
    parser.add_argument('--regen-impact', action='store_true', help='ignore cached cards')
    parser.add_argument('--impact-fallback', action='store_true', help='allow procedural placeholder art')
    args = parser.parse_args(argv)
    if args.check:
        report = doctor(load_config())
        print(report)
        return 0 if report.startswith('READY') else 1
    if not args.story:
        parser.error('Pass an episode ID or --check')
    ep = get_episode(args.story)
    cues = vfx.parse_cues(ep.impact_cues, ep.duration)
    try:
        cards = ensure_cards(ep.id, cues, orientation(args.aspect, ep.frame_style),
                             regen=args.regen_impact, fallback=args.impact_fallback)
    except ImpactArtError as exc:
        print(exc)
        return 1
    for i, card in sorted(cards.items()):
        print(f'{cues[i].time:.2f}s {card["source"]} seed={card["seed"]} {card["path"]}')
    print(f'{len(cards)} insert card(s) ready')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())

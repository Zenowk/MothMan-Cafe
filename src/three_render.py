"""Headless Three.js (WebGL2) frame renderer powered by Playwright and local Edge/Chromium GPU."""
from __future__ import annotations

from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from io import BytesIO
import os
from pathlib import Path
import threading

from PIL import Image
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent


class _SilentModuleHandler(SimpleHTTPRequestHandler):
    protocol_version = 'HTTP/1.1'  # keep one connection open; a new one per frame drops at random in long renders
    extensions_map = {
        **SimpleHTTPRequestHandler.extensions_map,
        '.js': 'application/javascript; charset=utf-8',
        '.mjs': 'application/javascript; charset=utf-8',
        '.wasm': 'application/wasm',
        '.glb': 'model/gltf-binary',
        '.gltf': 'model/gltf+json',
        '.ttf': 'font/ttf',
    }

    def log_message(self, format, *args):
        return

    def do_POST(self):
        # The stage posts raw RGBA frame pixels here; binary over localhost avoids the
        # DevTools protocol's base64 string transfer, which dominated frame time.
        if self.path != '/__frame':
            self.send_error(404)
            return
        length = int(self.headers.get('Content-Length', 0))
        self.server.frame = self.rfile.read(length)
        self.send_response(204)
        self.end_headers()


def resolve_scene_url(scene_module: str) -> str:
    raw = scene_module.strip().replace('\\', '/')
    if raw.startswith('/'):
        return raw
    if raw.endswith('.js'):
        if raw.startswith('src/'):
            return '/' + raw
        return '/src/' + raw
    rel = raw.replace('.', '/') + '.js'
    if rel.startswith('src/'):
        return '/' + rel
    return '/src/' + rel


def resolve_scene_file(scene_module: str) -> Path:
    url_path = resolve_scene_url(scene_module).lstrip('/')
    return ROOT / url_path


def _real_env() -> dict[str, str]:
    """Restore original Windows profile env vars so Edge/Chrome PathService works inside studio.cmd."""
    env = os.environ.copy()
    for key in ('USERPROFILE', 'APPDATA', 'LOCALAPPDATA', 'HOME', 'TEMP', 'TMP'):
        orig = env.get('STUDIO_ORIG_' + key)
        if orig:
            env[key] = orig
    return env


def _launch_browser(pw):
    args = [
        '--use-gl=angle',
        '--use-angle=d3d11',
        '--enable-webgl',
        '--ignore-gpu-blocklist',
        '--disable-dev-shm-usage',
    ]
    env = _real_env()
    last_err = None
    for channel in ('msedge', 'chrome', None):
        try:
            kwargs = {'headless': True, 'args': args, 'env': env}
            if channel is not None:
                kwargs['channel'] = channel
            return pw.chromium.launch(**kwargs)
        except Exception as exc:
            last_err = exc
            continue
    raise RuntimeError(
        'Could not launch Edge, Chrome, or Chromium via Playwright. '
        f'Install Microsoft Edge or run `studio.cmd -m playwright install chromium`. Last error: {last_err}'
    )


class ThreeSession:
    """Context manager that hosts Three.js scenes locally and renders deterministic frames."""

    def __init__(
        self,
        scene_module: str,
        width: int,
        height: int,
        *,
        style: str = 'roblox',
        captions_data: list | None = None,
    ):
        self.scene_url = resolve_scene_url(scene_module)
        self.width = int(width)
        self.height = int(height)
        self.style = style
        self.captions_data = captions_data
        self.size = (self.width, self.height)
        self._server = None
        self._thread = None
        self._pw = None
        self._browser = None
        self._page = None
        self.gpu_renderer = ''

    def __enter__(self) -> 'ThreeSession':
        handler = partial(_SilentModuleHandler, directory=str(ROOT))
        self._server = ThreadingHTTPServer(('127.0.0.1', 0), handler)
        port = self._server.server_address[1]
        self._thread = threading.Thread(target=self._server.serve_forever, daemon=True)
        self._thread.start()

        self._pw = sync_playwright().start()
        self._browser = _launch_browser(self._pw)
        self._page = self._browser.new_page(viewport={'width': self.width, 'height': self.height})

        errors: list[str] = []
        self._page.on('pageerror', lambda err: errors.append(str(err)))
        self._page.on('console', lambda msg: errors.append(msg.text) if msg.type == 'error' else None)

        host_url = f'http://127.0.0.1:{port}/src/three_engine/stage_host.html'
        self._page.goto(host_url, wait_until='domcontentloaded')
        info = self._page.evaluate(
            'cfg => window.__STUDIO__.init(cfg)',
            {
                'sceneUrl': self.scene_url,
                'width': self.width,
                'height': self.height,
                'style': self.style,
                'captions': self.captions_data,
            },
        )
        if errors:
            raise RuntimeError('Three.js scene init failed:\n' + '\n'.join(errors))
        self.gpu_renderer = str((info or {}).get('renderer', ''))
        print('Three.js GPU:', self.gpu_renderer or 'WebGL2', flush=True)
        return self

    def render_image(self, t: float) -> Image.Image:
        assert self._page is not None and self._server is not None
        self._page.evaluate('t => window.__STUDIO__.renderFramePixels(t)', float(t))
        return Image.open(BytesIO(self._server.frame)).convert('RGB')

    def render_rgb_bytes(self, t: float) -> bytes:
        return self.render_image(t).tobytes()

    def __exit__(self, exc_type, exc, tb) -> None:
        try:
            if self._browser is not None:
                self._browser.close()
        finally:
            if self._pw is not None:
                self._pw.stop()
            if self._server is not None:
                self._server.shutdown()
                self._server.server_close()

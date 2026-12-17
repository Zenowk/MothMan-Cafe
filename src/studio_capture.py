"""Persistent StudioMCP client for scripted Roblox Studio shots.

Keeps one JSON-RPC session open so a shot loop can pose a frame with
`execute_luau` and grab it with `screen_capture` without spawning a process
per call. Images come back as PNG bytes.

    from studio_capture import Studio
    with Studio() as s:
        s.luau("return 1+1")
        png = s.shot(cam=(6, 4, -6), look=(0, 3, 0))
"""
import base64
import json
import queue
import subprocess
import threading
from pathlib import Path

from roblox_studio_mcp import _real_env, discover_roblox_studio


class StudioError(RuntimeError):
    pass


class Studio:
    def __init__(self, studio_id: str | None = None, timeout: float = 120.0):
        found = discover_roblox_studio()
        target = found['mcp_bat'] or found['mcp_exe']
        if target is None:
            raise StudioError('StudioMCP not found; open Roblox Studio and enable the MCP server.')
        cmd = ['cmd.exe', '/d', '/c', str(target)] if Path(target).suffix.lower() in ('.cmd', '.bat') else [str(target)]
        self.proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                     stderr=subprocess.DEVNULL, text=True, encoding='utf-8', env=_real_env())
        self.timeout = timeout
        self._id = 0
        self._lines: queue.Queue[str | None] = queue.Queue()
        threading.Thread(target=self._pump, daemon=True).start()
        self._rpc('initialize', {'protocolVersion': '2025-03-26', 'capabilities': {},
                                 'clientInfo': {'name': 'studio-capture', 'version': '1.0'}})
        self._send({'jsonrpc': '2.0', 'method': 'notifications/initialized'})
        if studio_id is None:
            studios = json.loads(self.tool('list_roblox_studios')[0]).get('studios', [])
            if not studios:
                raise StudioError('No Roblox Studio window is connected to StudioMCP.')
            studio_id = studios[0]['id']
        self.studio_id = studio_id
        self._shots = 0

    def _pump(self):
        assert self.proc.stdout is not None
        for line in self.proc.stdout:
            if line.strip():
                self._lines.put(line)
        self._lines.put(None)

    def _send(self, msg: dict):
        assert self.proc.stdin is not None
        self.proc.stdin.write(json.dumps(msg) + '\n')
        self.proc.stdin.flush()

    def _rpc(self, method: str, params: dict) -> dict:
        self._id += 1
        rid = self._id
        self._send({'jsonrpc': '2.0', 'id': rid, 'method': method, 'params': params})
        while True:
            try:
                line = self._lines.get(timeout=self.timeout)
            except queue.Empty as exc:
                raise StudioError(f'{method}: no reply within {self.timeout:.0f}s') from exc
            if line is None:
                raise StudioError('StudioMCP exited')
            msg = json.loads(line)
            if msg.get('id') == rid:
                if 'error' in msg:
                    raise StudioError(f"{method}: {msg['error']}")
                return msg.get('result', {})

    def tool(self, name: str, **args) -> list:
        """Call an MCP tool; return text items as str and images as PNG/JPEG bytes."""
        res = self._rpc('tools/call', {'name': name, 'arguments': args})
        items = []
        for c in res.get('content', []):
            if c.get('type') == 'image':
                items.append(base64.b64decode(c['data']))
            elif c.get('type') == 'text':
                items.append(c['text'])
        if res.get('isError'):
            raise StudioError(f"{name}: {' '.join(i for i in items if isinstance(i, str))[:800]}")
        return items

    def luau(self, code: str, datamodel: str = 'Edit') -> str:
        out = self.tool('execute_luau', code=code, datamodel_type=datamodel, studio_id=self.studio_id)
        text = '\n'.join(i for i in out if isinstance(i, str))
        return text

    def install(self, name: str, source: str | Path) -> str:
        """Load Luau source as a fresh ModuleScript and expose `_G[name] = require(it)`.

        A new instance each call sidesteps require() caching, so edits reload."""
        text = Path(source).read_text(encoding='utf-8') if isinstance(source, Path) else source
        eq = '=' * 6
        while f']{eq}]' in text:
            eq += '='
        return self.luau(
            'local SS = game:GetService("ServerStorage")\n'
            'local f = SS:FindFirstChild("StudioShot") or Instance.new("Folder", SS)\n'
            'f.Name = "StudioShot"\n'
            f'local old = f:FindFirstChild("{name}") if old then old:Destroy() end\n'
            'local m = Instance.new("ModuleScript")\n'
            f'm.Name = "{name}"\n'
            f'm.Source = [{eq}[{text}]{eq}]\n'
            'm.Parent = f\n'
            f'local ok, res = pcall(require, m) if not ok then return "ERROR " .. tostring(res) end _G["{name}"] = res\n'
            'return "ok"')

    def shot(self, cam=None, look=None) -> bytes:
        """Capture the Edit viewport; clears Selection first so no gizmo lines leak in."""
        self.luau('game:GetService("Selection"):Set({}) return 1')
        self._shots += 1
        args = {'capture_id': f'ScreenCapture_{self._shots}', 'studio_id': self.studio_id}
        if cam is not None:
            args['camera_position'] = list(cam)
            args['look_at_position'] = list(look)
        for item in self.tool('screen_capture', **args):
            if isinstance(item, bytes):
                return item
        raise StudioError('screen_capture returned no image')

    def close(self):
        self.proc.terminate()
        try:
            self.proc.wait(timeout=2.0)
        except subprocess.TimeoutExpired:
            self.proc.kill()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()

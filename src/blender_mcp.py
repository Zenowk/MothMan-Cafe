"""Locate, check, and configure optional Blender MCP (blender-mcp) for creature modeling."""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import shutil
import socket

ROOT = Path(__file__).resolve().parent.parent
PORTABLE_UV = ROOT / '.tools' / 'uv.exe'


def _real_userprofile() -> Path:
    val = os.environ.get('STUDIO_ORIG_USERPROFILE') or os.environ.get('USERPROFILE') or str(Path.home())
    return Path(val)


def _global_path_only() -> str:
    """Return PATH without studio.cmd's injected workspace .venv/.tools entries."""
    parts = (os.environ.get('PATH') or '').split(os.pathsep)
    root_prefix = str(ROOT).lower()
    kept = [p for p in parts if not p.lower().startswith(root_prefix)]
    return os.pathsep.join(kept)


def discover_blender() -> dict[str, Path | str | None]:
    blender_exe: Path | None = None
    on_path = shutil.which('blender')
    if on_path:
        blender_exe = Path(on_path)
    if blender_exe is None and os.name == 'nt':
        program_files = Path(os.environ.get('ProgramFiles', r'C:\Program Files'))
        foundation = program_files / 'Blender Foundation'
        if foundation.is_dir():
            candidates = sorted(
                (p for p in foundation.glob('Blender *') if (p / 'blender.exe').is_file()),
                key=lambda p: p.stat().st_mtime,
                reverse=True,
            )
            if candidates:
                blender_exe = candidates[0] / 'blender.exe'

    global_path = _global_path_only()
    uvx_path = shutil.which('uvx', path=global_path)
    uv_path = shutil.which('uv', path=global_path)
    portable_uv = str(PORTABLE_UV) if PORTABLE_UV.is_file() else None
    return {
        'blender_exe': blender_exe,
        'blender_dir': blender_exe.parent.name if blender_exe else None,
        'uvx': uvx_path,
        'uv': uv_path,
        'portable_uv': portable_uv,
    }


def probe_blender_socket(host: str = '127.0.0.1', port: int = 9876, timeout: float = 1.0) -> bool:
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.settimeout(timeout)
    try:
        sock.connect((host, port))
        return True
    except OSError:
        return False
    finally:
        sock.close()


def mcp_server_entry(info: dict | None = None, *, include_type: bool = False) -> dict:
    info = info or discover_blender()
    if info.get('uvx'):
        entry = {'command': 'uvx', 'args': ['blender-mcp']}
    elif info.get('uv'):
        entry = {'command': 'uv', 'args': ['tool', 'run', 'blender-mcp']}
    elif info.get('portable_uv'):
        entry = {'command': str(info['portable_uv']), 'args': ['tool', 'run', 'blender-mcp']}
    else:
        entry = {'command': 'uvx', 'args': ['blender-mcp']}
    if include_type:
        return {'type': 'stdio', **entry}
    return entry


def antigravity_config_path() -> Path:
    return _real_userprofile() / '.gemini' / 'config' / 'mcp_config.json'


def omp_config_path() -> Path:
    return _real_userprofile() / '.omp' / 'agent' / 'mcp.json'


def _has_server(path: Path, key: str = 'Blender') -> bool:
    if not path.is_file():
        return False
    try:
        raw = path.read_text(encoding='utf-8').strip()
        if not raw:
            return False
        data = json.loads(raw)
        return key in (data.get('mcpServers') or {})
    except Exception:
        return False


def _merge_server_json(path: Path, entry: dict, key: str = 'Blender') -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    data: dict = {}
    if path.exists():
        raw = path.read_text(encoding='utf-8').strip()
        if raw:
            data = json.loads(raw)
    servers = data.setdefault('mcpServers', {})
    servers[key] = entry
    path.write_text(json.dumps(data, indent=2) + '\n', encoding='utf-8')
    return path


def cmd_check(host: str, port: int) -> int:
    info = discover_blender()
    listening = probe_blender_socket(host=host, port=port)
    print(f"Blender executable   : {info['blender_exe'] or 'NOT FOUND'}")
    if info['blender_dir']:
        print(f"Blender installation : {info['blender_dir']}")
    print(f"Global uvx           : {info['uvx'] or 'not on PATH'}")
    print(f"Global uv            : {info['uv'] or 'not on PATH'}")
    print(f"Workspace portable uv: {info['portable_uv'] or 'not found'}")
    print(
        f"Blender addon socket : {host}:{port} "
        f"({'LISTENING' if listening else 'not listening - open Blender and click Connect to MCP server'})"
    )
    ag_path = antigravity_config_path()
    omp_path = omp_config_path()
    print(f"Antigravity config   : {ag_path} ({'Blender configured' if _has_server(ag_path) else 'not configured'})")
    print(f"OMP config           : {omp_path} ({'Blender configured' if _has_server(omp_path) else 'not configured'})")
    print('\nTo enable Blender MCP (optional):')
    print('  1. Install the blender-mcp addon (addon.py from ahujasid/blender-mcp) in Blender Preferences > Add-ons.')
    print('  2. Open Blender, open the sidebar (N) -> BlenderMCP -> click Connect to MCP server.')
    print('  3. Register MCP in your harness via --write-omp, --write-antigravity, or --print-config.')
    if not info['blender_exe']:
        print('\nWARNING: Blender executable was not found automatically.')
        return 1
    return 0


def cmd_print_config() -> int:
    info = discover_blender()
    std_entry = mcp_server_entry(info, include_type=False)
    omp_entry = mcp_server_entry(info, include_type=True)
    print('=== OMP (~/.omp/agent/mcp.json) ===')
    print(json.dumps({'mcpServers': {'Blender': omp_entry}}, indent=2))
    print('\n=== Antigravity / Claude / Cursor (mcp_config.json) ===')
    print(json.dumps({'mcpServers': {'Blender': std_entry}}, indent=2))
    cmd_str = std_entry['command'].replace('\\', '\\\\')
    args_str = ', '.join(f'"{a}"' for a in std_entry['args'])
    print('\n=== Codex (~/.codex/config.toml) ===')
    print('[mcp_servers.Blender]')
    print(f'command = "{cmd_str}"')
    print(f'args = [{args_str}]')
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check', action='store_true', help='Locate Blender, uv/uvx, and probe blender-mcp socket')
    parser.add_argument('--print-config', action='store_true', help='Print JSON and TOML MCP config snippets')
    parser.add_argument('--write-antigravity', action='store_true', help='Register Blender in ~/.gemini/config/mcp_config.json')
    parser.add_argument('--write-omp', action='store_true', help='Register Blender in ~/.omp/agent/mcp.json')
    parser.add_argument('--host', default='127.0.0.1', help='BlenderMCP addon host (default 127.0.0.1)')
    parser.add_argument('--port', type=int, default=9876, help='BlenderMCP addon port (default 9876)')
    args = parser.parse_args(argv)
    if not (args.check or args.print_config or args.write_antigravity or args.write_omp):
        args.check = True
    rc = 0
    info = discover_blender()
    if args.write_antigravity:
        written = _merge_server_json(antigravity_config_path(), mcp_server_entry(info, include_type=False))
        print(f'Wrote Blender MCP config to {written}')
    if args.write_omp:
        written = _merge_server_json(omp_config_path(), mcp_server_entry(info, include_type=True))
        print(f'Wrote Blender MCP config to {written}')
    if args.check:
        rc = cmd_check(args.host, args.port)
    if args.print_config:
        rc = cmd_print_config() or rc
    return rc


if __name__ == '__main__':
    raise SystemExit(main())

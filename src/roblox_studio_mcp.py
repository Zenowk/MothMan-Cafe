"""Locate, check, and configure Roblox Studio's built-in StudioMCP server."""
import argparse
import json
import os
from pathlib import Path
import queue
import subprocess
import sys
import threading

ROOT = Path(__file__).resolve().parent.parent
CMD_LAUNCHER = ROOT / 'src' / 'roblox_studio_mcp.cmd'


def _real_userprofile() -> Path:
    val = os.environ.get('STUDIO_ORIG_USERPROFILE') or os.environ.get('USERPROFILE') or str(Path.home())
    return Path(val)


def _real_localappdata() -> Path:
    val = os.environ.get('STUDIO_ORIG_LOCALAPPDATA') or os.environ.get('LOCALAPPDATA')
    return Path(val) if val else _real_userprofile() / 'AppData' / 'Local'


def _real_env() -> dict[str, str]:
    """Restore real Windows profile env when invoked inside studio.cmd's sandbox."""
    env = os.environ.copy()
    for key in ('USERPROFILE', 'APPDATA', 'LOCALAPPDATA', 'HOME', 'TEMP', 'TMP'):
        orig = env.get('STUDIO_ORIG_' + key)
        if orig:
            env[key] = orig
    return env


def discover_roblox_studio() -> dict[str, Path | None]:
    local = _real_localappdata() / 'Roblox'
    versions_root = local / 'Versions'
    mcp_bat = local / 'mcp.bat'
    studio_exe = None
    mcp_exe = None
    if versions_root.is_dir():
        candidates = sorted(
            (p for p in versions_root.glob('version-*') if p.is_dir()),
            key=lambda p: p.stat().st_mtime,
            reverse=True,
        )
        for folder in candidates:
            if studio_exe is None and (folder / 'RobloxStudioBeta.exe').is_file():
                studio_exe = folder / 'RobloxStudioBeta.exe'
            if mcp_exe is None and (folder / 'StudioMCP.exe').is_file():
                mcp_exe = folder / 'StudioMCP.exe'
            if studio_exe and mcp_exe:
                break
    return {
        'studio_exe': studio_exe,
        'mcp_bat': mcp_bat if mcp_bat.is_file() else None,
        'mcp_exe': mcp_exe,
        'launcher': CMD_LAUNCHER if CMD_LAUNCHER.is_file() else None,
    }


def _read_json_line(proc: subprocess.Popen[str], timeout: float = 5.0) -> dict:
    q: queue.Queue[str | None] = queue.Queue()

    def _reader():
        assert proc.stdout is not None
        while True:
            line = proc.stdout.readline()
            if not line:
                q.put(None)
                return
            if line.strip():
                q.put(line)
                return

    threading.Thread(target=_reader, daemon=True).start()
    try:
        line = q.get(timeout=timeout)
    except queue.Empty as exc:
        raise TimeoutError(f'No JSON-RPC response from StudioMCP within {timeout:.1f}s') from exc
    if line is None:
        stderr = proc.stderr.read() if proc.stderr else ''
        raise RuntimeError(f'StudioMCP exited without output. {stderr.strip()}')
    return json.loads(line)


def probe_mcp(target: Path, timeout: float = 6.0) -> dict:
    cmd = ['cmd.exe', '/d', '/c', str(target)] if target.suffix.lower() in ('.cmd', '.bat') else [str(target)]
    proc = subprocess.Popen(
        cmd,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding='utf-8',
        env=_real_env(),
    )
    assert proc.stdin is not None
    req_id = 0

    def call(method: str, params: dict) -> dict:
        nonlocal req_id
        req_id += 1
        msg = {'jsonrpc': '2.0', 'id': req_id, 'method': method, 'params': params}
        proc.stdin.write(json.dumps(msg) + '\n')
        proc.stdin.flush()
        while True:
            reply = _read_json_line(proc, timeout=timeout)
            if reply.get('id') == req_id:
                return reply

    try:
        init_res = call(
            'initialize',
            {
                'protocolVersion': '2025-03-26',
                'capabilities': {},
                'clientInfo': {'name': 'mothman-cafe-check', 'version': '1.0'},
            },
        )
        proc.stdin.write(json.dumps({'jsonrpc': '2.0', 'method': 'notifications/initialized'}) + '\n')
        proc.stdin.flush()
        tools: list[str] = []
        studios_res = None
        waiting_for_studio = False
        try:
            tools_res = call('tools/list', {})
            tools = [t.get('name') for t in tools_res.get('result', {}).get('tools', [])]
            if 'list_roblox_studios' in tools:
                studios_res = call('tools/call', {'name': 'list_roblox_studios', 'arguments': {}})
        except TimeoutError:
            waiting_for_studio = True
        return {
            'server_info': init_res.get('result', {}).get('serverInfo', {}),
            'tools': tools,
            'studios_result': studios_res,
            'waiting_for_studio': waiting_for_studio,
        }
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=2.0)
        except subprocess.TimeoutExpired:
            proc.kill()


def mcp_server_entry(*, include_type: bool = False) -> dict:
    entry = {
        'command': 'cmd.exe',
        'args': ['/d', '/c', str(CMD_LAUNCHER)],
    }
    if include_type:
        return {'type': 'stdio', **entry}
    return entry


def antigravity_config_path() -> Path:
    return _real_userprofile() / '.gemini' / 'config' / 'mcp_config.json'


def omp_config_path() -> Path:
    return _real_userprofile() / '.omp' / 'agent' / 'mcp.json'


def _merge_server_json(path: Path, entry: dict) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    data: dict = {}
    if path.exists():
        raw = path.read_text(encoding='utf-8').strip()
        if raw:
            data = json.loads(raw)
    servers = data.setdefault('mcpServers', {})
    servers['Roblox_Studio'] = entry
    path.write_text(json.dumps(data, indent=2) + '\n', encoding='utf-8')
    return path


def write_antigravity_config() -> Path:
    return _merge_server_json(antigravity_config_path(), mcp_server_entry())


def write_omp_config() -> Path:
    return _merge_server_json(omp_config_path(), mcp_server_entry(include_type=True))


def cmd_check() -> int:
    info = discover_roblox_studio()
    print(f"RobloxStudioBeta.exe : {info['studio_exe'] or 'NOT FOUND'}")
    print(f"Roblox mcp.bat       : {info['mcp_bat'] or 'not present (using StudioMCP.exe auto-discovery)'}")
    print(f"StudioMCP.exe        : {info['mcp_exe'] or 'NOT FOUND'}")
    print(f"Workspace launcher   : {info['launcher'] or 'MISSING'}")
    target = info['launcher'] or info['mcp_bat'] or info['mcp_exe']
    if not target:
        print('ERROR: Roblox Studio StudioMCP binary not found. Open or install Roblox Studio first.')
        return 1
    try:
        res = probe_mcp(target)
    except Exception as exc:
        print(f'ERROR: StudioMCP handshake failed: {exc}')
        return 1
    srv = res.get('server_info') or {}
    tools = res.get('tools') or []
    print(f"MCP handshake OK     : {srv.get('name', 'StudioMCP')} {srv.get('version', '')}".strip())
    if res.get('waiting_for_studio'):
        print('Live Studio status   : waiting for Roblox Studio (no cached tools or open Studio instance yet)')
    else:
        print(f"Exposed tools ({len(tools)})   : {', '.join(tools) if tools else '(none)'}")
        studios_res = res.get('studios_result') or {}
        if studios_res:
            is_err = studios_res.get('result', {}).get('isError', False)
            content = studios_res.get('result', {}).get('content', [])
            text = ' '.join(c.get('text', '') for c in content if isinstance(c, dict)).strip()
            status = 'error' if is_err else 'ok'
            print(f"list_roblox_studios  : [{status}] {text or '(empty response)'}")
    cfg_path = antigravity_config_path()
    omp_path = omp_config_path()
    print(f"Antigravity config   : {cfg_path} ({'present' if cfg_path.exists() and cfg_path.stat().st_size > 0 else 'not configured'})")
    print(f"OMP config           : {omp_path} ({'present' if omp_path.exists() and omp_path.stat().st_size > 0 else 'not configured'})")
    print('\nTo accept live MCP calls in Roblox Studio:')
    print('  1. Open Roblox Studio and open a place file.')
    print('  2. Click Assistant (top-right) -> ... -> Manage MCP Servers.')
    print('  3. Turn ON "Enable Studio as MCP Server".')
    return 0


def cmd_print_config() -> int:
    json_cfg = {'mcpServers': {'Roblox_Studio': mcp_server_entry()}}
    omp_cfg = {'mcpServers': {'Roblox_Studio': mcp_server_entry(include_type=True)}}
    escaped = str(CMD_LAUNCHER).replace('\\', '\\\\')
    print('=== OMP (~/.omp/agent/mcp.json) ===')
    print(json.dumps(omp_cfg, indent=2))
    print('\n=== Antigravity / Claude / Cursor (mcp_config.json) ===')
    print(json.dumps(json_cfg, indent=2))
    print('\n=== Codex (~/.codex/config.toml) ===')
    print('[mcp_servers.Roblox_Studio]')
    print('command = "cmd.exe"')
    print(f'args = ["/d", "/c", "{escaped}"]')
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check', action='store_true', help='Locate binaries and test StudioMCP JSON-RPC handshake')
    parser.add_argument('--print-config', action='store_true', help='Print JSON and TOML MCP config snippets')
    parser.add_argument('--write-antigravity', action='store_true', help='Register Roblox_Studio in ~/.gemini/config/mcp_config.json')
    parser.add_argument('--write-omp', action='store_true', help='Register Roblox_Studio in ~/.omp/agent/mcp.json')
    args = parser.parse_args(argv)
    if not (args.check or args.print_config or args.write_antigravity or args.write_omp):
        args.check = True
    rc = 0
    if args.write_antigravity:
        written = write_antigravity_config()
        print(f'Wrote Roblox_Studio MCP config to {written}')
    if args.write_omp:
        written = write_omp_config()
        print(f'Wrote Roblox_Studio MCP config to {written}')
    if args.check:
        rc = cmd_check()
    if args.print_config:
        rc = cmd_print_config() or rc
    return rc


if __name__ == '__main__':
    raise SystemExit(main())

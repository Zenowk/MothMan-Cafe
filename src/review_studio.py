"""Review App backend for channels, daily loop, viral niche radar, harnesses, and delegated prompts."""
from __future__ import annotations

import argparse
import base64
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import threading
from uuid import uuid4

import creative_guidance
import channel_metrics
import channel_sync
import daily_loop
import review_skills
from review_store import read_json, write_json
import pipeline

ROOT = Path(__file__).resolve().parent.parent
RADAR_FILE = ROOT / 'work' / 'viral-radar.json'
ACTIVITY_FILE = ROOT / 'work' / 'harness-activity.json'
ROUTING_FILE = ROOT / 'work' / 'agent-routing.json'
HANDOFF_FILE = ROOT / 'work' / 'script-handoff.json'
OMP_LOG_FILE = daily_loop.DEFAULT_LOOP_DIR / 'omp-run.log'
METRICS_LOG_FILE = daily_loop.DEFAULT_LOOP_DIR / 'run-metrics.jsonl'
STALE_HEARTBEAT_MINUTES = 20

DEFAULT_OMP_RUNNER = 'omp'
VALID_RUNNERS = ('omp', 'codex', 'freehand', 't3')
DEFAULT_OMP_MODEL = 'auto'
DEFAULT_OMP_THINKING = 'medium'
VALID_OMP_THINKING = ('off', 'minimal', 'low', 'medium', 'high', 'xhigh', 'max', 'auto')
DEFAULT_TIER_MODELS = dict(daily_loop.TIER_MODEL_DEFAULTS)

_OMP_LOCK = threading.Lock()
_OMP_PROC = None
_OMP_LOG_FH = None
_OMP_LAST_EXIT: int | None = None
_OMP_MODE: str = 'console'
_OMP_RUNNER: str = DEFAULT_OMP_RUNNER
_OMP_MODEL: str = DEFAULT_OMP_MODEL
_OMP_THINKING: str = DEFAULT_OMP_THINKING
_T3_ACTIVITY = ACTIVITY_FILE

KNOWN_HARNESSES = ('Antigravity', 'Claude', 'OMP', 'Freehand', 'T3 Code')
VALID_STATUSES = ('idle', 'running', 'waiting', 'blocked', 'done')
VALID_TIERS = ('lightweight', 'balanced', 'heavy')
IDEA_STATUSES = ('watch', 'queued', 'tested')
DEFAULT_NICHES = ('comedy', 'action', 'horror')

DEFAULT_ROUTING = {
    'research_radar': {
        'harness': 'OMP',
        'tier': 'lightweight',
        'goal': 'Six premises, one winner, a ladder of seven rungs.',
    },
    'script': {
        'harness': 'OMP',
        'tier': 'balanced',
        'goal': 'A minute that keeps bringing something new.',
    },
    'prose_doctor': {
        'harness': 'OMP',
        'tier': 'heavy',
        'goal': 'Read ten seconds at a time and say when you would leave.',
    },
    'concept_art': {
        'harness': 'OMP',
        'tier': 'balanced',
        'goal': 'Draw a reference sheet for everyone outside the cast. Needs an image tool.',
    },
    'sculptor': {
        'harness': 'OMP',
        'tier': 'heavy',
        'goal': 'Build each drawing as a model and compare until they match.',
    },
    'model_rig': {
        'harness': 'OMP',
        'tier': 'balanced',
        'goal': 'Record the voices, direct every shot, pass the proof sheet.',
    },
    'animation_qa': {
        'harness': 'OMP',
        'tier': 'balanced',
        'goal': 'Judge the hardest ten seconds with sound.',
    },
    'render_critic': {
        'harness': 'OMP',
        'tier': 'balanced',
        'goal': 'Render, fix three moments at most, make the cover and upload text.',
    },
}


def _tail_text(path: Path, max_bytes: int = 8000) -> str:
    if not path.is_file():
        return ''
    try:
        raw = path.read_bytes()
        if len(raw) > max_bytes:
            raw = raw[-max_bytes:]
        return raw.decode('utf-8', errors='replace')
    except OSError:
        return ''


def _user_env(base_env: dict[str, str] | None = None) -> dict[str, str]:
    """Restore the user's real profile env vars so external CLIs find existing logins."""
    env = dict(os.environ if base_env is None else base_env)
    for k, v in list(env.items()):
        if k.startswith('STUDIO_ORIG_') and v:
            env[k.removeprefix('STUDIO_ORIG_')] = v
    if env.get('STUDIO_ORIG_USERPROFILE') and not env.get('STUDIO_ORIG_HOME'):
        env['HOME'] = env['USERPROFILE']
    xdg = env.get('XDG_CACHE_HOME', '')
    if xdg:
        tools_root = (ROOT / '.tools').resolve()
        try:
            xdg_path = Path(xdg).resolve()
            if xdg_path == tools_root or tools_root in xdg_path.parents:
                env.pop('XDG_CACHE_HOME', None)
        except OSError:
            pass
    return env


def _find_runner_bin(runner: str) -> str | None:
    """Locate an installed CLI or desktop automation harness on this machine."""
    key = str(runner or '').strip().lower()
    if key == 'omp':
        return shutil.which('omp')
    if key == 'codex':
        return shutil.which('codex.cmd') or shutil.which('codex')
    if key == 't3':
        found = shutil.which('t3') or shutil.which('t3.cmd')
        if found:
            return found
        home = _user_env().get('USERPROFILE') or _user_env().get('HOME')
        if home:
            launcher = Path(home) / '.t3' / 'bin' / ('t3.cmd' if os.name == 'nt' else 't3')
            if launcher.is_file():
                return str(launcher)
    if key == 'freehand':
        found = shutil.which('freehand')
        if found:
            return found
        local_app = _user_env().get('LOCALAPPDATA', '')
        if local_app:
            exe = Path(local_app) / 'Programs' / 'freehand-desktop' / 'Freehand.exe'
            if exe.is_file():
                return str(exe)
    return None


def detect_installed_runners() -> list[dict]:
    """Return available automation harnesses with install detection and default models."""
    specs = (
        ('omp', 'OMP (CLI)', 'cli', 'auto'),
        ('codex', 'Codex CLI (Astra/Sol)', 'cli', 'gpt-6.3-astra'),
        ('freehand', 'Freehand Desktop (Astra)', 'gui', 'gpt-6.3-astra'),
        ('t3', 'T3 Code (multi-agent)', 'cli', 'auto'),
    )
    out = []
    for rid, label, kind, default_model in specs:
        path = _find_runner_bin(rid)
        out.append({
            'id': rid,
            'label': label,
            'kind': kind,
            'default_model': default_model,
            'installed': bool(path),
            'path': path or '',
        })
    return out


def _omp_status(log_path: Path = OMP_LOG_FILE) -> dict:
    global _OMP_PROC, _OMP_LOG_FH, _OMP_LAST_EXIT
    with _OMP_LOCK:
        running = False
        pid = None
        exit_code = _OMP_LAST_EXIT
        if _OMP_PROC is not None:
            rc = _OMP_PROC.poll()
            if rc is None:
                running = True
                pid = getattr(_OMP_PROC, 'pid', None)
                exit_code = None
            else:
                exit_code = rc
                _OMP_LAST_EXIT = rc
                _OMP_PROC = None
                if _OMP_RUNNER == 't3':
                    status, note = {
                        0: ('done', 'T3 Code returned a result'),
                        2: ('waiting', 'Answer the question in T3 Code'),
                    }.get(rc, ('blocked', 'Check the T3 Code log'))
                    _update_harness(_T3_ACTIVITY, harness='T3 Code', stage='autonomous_loop',
                                    status=status, note=note)
                if _OMP_LOG_FH is not None:
                    try:
                        _OMP_LOG_FH.close()
                    except OSError:
                        pass
                    _OMP_LOG_FH = None
        mode = _OMP_MODE
        runner = _OMP_RUNNER
        model = _OMP_MODEL
        thinking = _OMP_THINKING
    return {
        'running': running,
        'pid': pid,
        'exit_code': exit_code,
        'mode': mode,
        'runner': runner,
        'model': model,
        'thinking': thinking,
        'log_file': str(log_path),
        'log_tail': '' if mode == 'console' else _tail_text(log_path),
    }


def _t3_team(raw) -> dict[str, str]:
    """Validate provider/model pairs before passing any IDs to a Windows command shim."""
    if raw is None:
        return {}
    allowed = {'lead', *_STAGE_ORDER, *(f'backup_{s}' for s in _STAGE_ORDER)}
    if not isinstance(raw, dict) or set(raw) - allowed:
        raise ValueError('Invalid T3 Code team or stage.')
    team = {}
    for stage, value in raw.items():
        if not isinstance(value, str):
            raise ValueError(f'Invalid T3 Code model for {stage}.')
        target = value.strip()
        if target:
            if not re.fullmatch(r'[a-zA-Z0-9_][a-zA-Z0-9_.:-]{0,79}/[a-zA-Z0-9_][a-zA-Z0-9_.:/-]{0,127}', target):
                raise ValueError(f'Use provider/model for {stage}, for example codex/gpt-6.3-astra.')
            team[stage] = target
        elif stage in _ROLE_DEFAULTS:
            team[stage] = ''        # the creator chose "Same as lead"
    return team


def _fill_team(team: dict) -> dict[str, str]:
    """Give roles that are newer than a saved team their recommended model. A saved choice stays."""
    return {**_ROLE_DEFAULTS, **team}


def _t3_prompt(prompt: str, team: dict, env: dict) -> str:
    team = _fill_team(team)
    routes = '\n'.join(
        f'- {stage} ({_STAGE_LABELS[stage]}): {team.get(stage) or "inherit lead"}'
        + (f' | backup: {team["backup_" + stage]}' if f'backup_{stage}' in team else '')
        for stage in _STAGE_ORDER)
    # A server-side thread does not inherit the CLI client's render environment.
    render_env = {k: env[k] for k in ('STUDIO_EEVEE_FRAME_SLEEP_MS', 'STUDIO_FPS') if k in env}
    header = (
        'Coordinate this run in T3 Code. Check orchestrator_capabilities first. '
        'Use delegate_task for each stage in the shared project, respecting dependencies. '
        'For explicit provider/model pairs set target.providerInstanceId and target.model '
        'by splitting on the first slash. Leave inherited targets unset. '
        'If a stage fails or stalls on a usage limit, rate limit or unavailable model and lists a backup, '
        'task_cancel the first task so it cannot resume later, then delegate that stage once to the backup, '
        'continuing from any files already written, and say in your reply which model ran it. '
        'If it has no backup or the backup also fails, report the blocked stage. Never pick any other model. '
        'Each role covers these pipeline.py stages: ' + '; '.join(f'{r} = {", ".join(s)}' for r, s in _ROLE_STAGES.items()) + '. '
        'concept_art must run on a model with an image tool. If it inherits a lead without one, use codex/gpt-6.3-astra for it. '
        'Give a role only its own brief. Use fresh readers and critics, separate from the makers. Wait for results before advancing. '
        'Report each stage via studio.cmd src/review_studio.py heartbeat --harness "T3 Code" '
        '--stage STAGE --status running|done|blocked --episode ID.\n'
        f'Render environment for the agents: {json.dumps(render_env)}\n{routes}\n\n'
    )
    return header + re.sub(r'^- \*\*Per-stage model/effort routing:\*\*.*\n?', '', prompt, flags=re.M)


def start_omp(
    prompt_file: Path,
    *,
    model: str = DEFAULT_OMP_MODEL,
    thinking: str = DEFAULT_OMP_THINKING,
    runner: str = DEFAULT_OMP_RUNNER,
    t3_team: dict | None = None,
    gpu_yield_ms: str | int | None = None,
    render_fps: str | int | None = None,
    prewalk: bool = True,
    new_console: bool = True,
    log_path: Path = OMP_LOG_FILE,
    activity_path: Path = ACTIVITY_FILE,
    popen=subprocess.Popen,
) -> dict:
    """Launch the selected automation harness on prompt_file."""
    global _OMP_PROC, _OMP_LOG_FH, _OMP_LAST_EXIT, _OMP_MODE, _OMP_RUNNER, _OMP_MODEL, _OMP_THINKING
    global _T3_ACTIVITY
    clean_runner = _clean_text(runner, 20).lower() or DEFAULT_OMP_RUNNER
    if clean_runner not in VALID_RUNNERS:
        raise ValueError(f"Runner must be one of: {', '.join(VALID_RUNNERS)}")
    clean_model = _clean_text(model, 80) or DEFAULT_OMP_MODEL
    clean_thinking = _clean_text(thinking, 20).lower() or DEFAULT_OMP_THINKING
    if clean_thinking not in VALID_OMP_THINKING:
        raise ValueError(f"Thinking level must be one of: {', '.join(VALID_OMP_THINKING)}")
    env = _user_env()
    if gpu_yield_ms is not None:
        raw_yield = str(gpu_yield_ms).strip()
        if raw_yield in daily_loop.PRESET_CHOICES['gpu_yield_ms']:
            env['STUDIO_EEVEE_FRAME_SLEEP_MS'] = raw_yield
    if render_fps is not None:
        raw_fps = str(render_fps).strip()
        if raw_fps in daily_loop.PRESET_CHOICES['render_fps']:
            env['STUDIO_FPS'] = raw_fps

    if clean_runner == 'freehand':
        fh_bin = _find_runner_bin('freehand')
        if not fh_bin:
            raise ValueError('Freehand Desktop (Freehand.exe) was not found. Install Freehand or add it to PATH first.')
        proc = popen([fh_bin], cwd=str(ROOT), env=env)
        _update_harness(
            activity_path,
            harness='Freehand',
            stage='autonomous_loop',
            status='waiting',
            tier='balanced',
            note=f'Opened Freehand Desktop ({clean_model}); paste prompt to run',
        )
        return {
            **_omp_status(log_path),
            'runner': 'freehand',
            'mode': 'gui',
            'model': clean_model,
            'pid': getattr(proc, 'pid', None),
            'prompt_file': str(prompt_file),
        }

    status = _omp_status(log_path)
    if status['running']:
        raise ValueError(f"{status.get('runner', 'omp').upper()} is already running (PID {status['pid']}). Stop it before starting another run.")

    if clean_runner == 't3':
        launcher = _find_runner_bin('t3')
        if not launcher:
            raise ValueError('T3 Code CLI not found. Enable the t3 command in T3 Code and reopen Review.')
        team = _t3_team(t3_team)
        clean_model = team.get('lead', 'auto')
        clean_thinking = 'auto'
        harness_label = 'T3 Code'
        cmd = [launcher, 'thread', 'start', '--wait', '--json', '--title', 'Studio production']
        if clean_model != 'auto':
            provider, slug = clean_model.split('/', 1)
            cmd.extend(['--provider', provider, '--model', slug])
        cmd.extend(['.', '-'])
        new_console = False
    elif clean_runner == 'codex':
        codex_bin = _find_runner_bin('codex')
        if not codex_bin:
            raise ValueError('codex.cmd was not found on PATH. Install Codex CLI or add it to PATH first.')
        cmd = [codex_bin]
        if clean_model.lower() != 'auto':
            cmd.extend(['-m', clean_model])
        cmd.append(f'Read and execute {prompt_file} end-to-end.')
        harness_label = 'Codex'
    else:
        omp_bin = _find_runner_bin('omp')
        if not omp_bin:
            raise ValueError('omp.exe was not found on PATH. Install OMP or add it to PATH first.')
        cmd = [omp_bin]
        if clean_model.lower() != 'auto':
            cmd.extend(['--model', clean_model])
        cmd.extend(['--thinking', clean_thinking])
        if prewalk:
            cmd.append('--prewalk')
        cmd.append(f'@{prompt_file}')
        harness_label = 'OMP'

    if new_console and os.name == 'nt':
        mode = 'console'
        log_fh = None
        proc = popen(
            cmd,
            cwd=str(ROOT),
            env=env,
            creationflags=subprocess.CREATE_NEW_CONSOLE,
        )
    else:
        mode = 'log'
        log_path.parent.mkdir(parents=True, exist_ok=True)
        log_fh = log_path.open('w', encoding='utf-8', errors='replace')
        try:
            kwargs = dict(cwd=str(ROOT), env=env, stdout=log_fh, stderr=subprocess.STDOUT)
            if clean_runner == 't3':
                with tempfile.TemporaryFile() as message:
                    message.write(_t3_prompt(prompt_file.read_text(encoding='utf-8'), team, env).encode())
                    message.seek(0)
                    proc = popen(cmd, stdin=message, creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0), **kwargs)
            else:
                proc = popen(cmd, stdin=subprocess.DEVNULL, **kwargs)
        except Exception:
            log_fh.close()
            raise
    with _OMP_LOCK:
        _OMP_PROC = proc
        _OMP_LOG_FH = log_fh
        _OMP_LAST_EXIT = None
        _OMP_MODE = mode
        _OMP_RUNNER = clean_runner
        if clean_runner == 't3':
            _T3_ACTIVITY = activity_path
        _OMP_MODEL = clean_model
        _OMP_THINKING = clean_thinking
    _update_harness(
        activity_path,
        harness=harness_label,
        stage='autonomous_loop',
        status='running',
        tier='balanced',
        note=f'Running {clean_model} ({clean_thinking}, PID {getattr(proc, "pid", "?")})',
    )
    return _omp_status(log_path)


def stop_omp(*, log_path: Path = OMP_LOG_FILE, activity_path: Path = ACTIVITY_FILE) -> dict:
    """Stop the active OMP background process cleanly."""
    global _OMP_PROC, _OMP_LOG_FH, _OMP_LAST_EXIT
    with _OMP_LOCK:
        proc = _OMP_PROC
        if _OMP_RUNNER == 't3' and proc is not None and proc.poll() is None:
            raise ValueError('Stop the active thread in T3 Code. Closing its CLI would leave the agents running.')
        fh = _OMP_LOG_FH
        _OMP_PROC = None
        _OMP_LOG_FH = None
    if proc is not None and proc.poll() is None:
        pid = getattr(proc, 'pid', None)
        if os.name == 'nt' and isinstance(pid, int):
            subprocess.run(['taskkill', '/PID', str(pid), '/T', '/F'], check=False, capture_output=True)
        else:
            proc.terminate()
        with _OMP_LOCK:
            _OMP_LAST_EXIT = proc.poll()
    if fh is not None:
        try:
            fh.close()
        except OSError:
            pass
    _update_harness(
        activity_path,
        harness='OMP',
        stage='idle',
        status='idle',
        note='Stopped by creator',
    )
    return _omp_status(log_path)


def set_auto_chain(
    enabled: bool,
    *,
    runner: str | None = None,
    t3_team: dict | None = None,
    model: str | None = None,
    thinking: str | None = None,
    experiment_level: int | None = None,
    loop_dir: Path = daily_loop.DEFAULT_LOOP_DIR,
) -> dict:
    """Persist whether approving a video automatically launches the next CLI runner run."""
    sched = daily_loop.load_schedule(loop_dir)
    sched['auto_next_on_approve'] = bool(enabled)
    if runner is not None:
        clean_runner = _clean_text(runner, 20).lower() or DEFAULT_OMP_RUNNER
        if clean_runner in VALID_RUNNERS:
            sched['omp_runner'] = clean_runner
            if clean_runner == 't3' and t3_team is not None:
                sched['t3_team'] = _t3_team(t3_team)
    if model is not None:
        sched['omp_model'] = _clean_text(model, 80) or DEFAULT_OMP_MODEL
    if thinking is not None:
        clean_thinking = _clean_text(thinking, 20).lower() or DEFAULT_OMP_THINKING
        if clean_thinking not in VALID_OMP_THINKING:
            raise ValueError(f"Thinking level must be one of: {', '.join(VALID_OMP_THINKING)}")
        sched['omp_thinking'] = clean_thinking
    if experiment_level is not None:
        sched['experiment_level'] = daily_loop.experiment_profile(experiment_level)['level']
    daily_loop.save_schedule(sched, loop_dir)
    return sched


def set_experiment_level(
    level: int | float,
    *,
    niche: str = '',
    loop_dir: Path = daily_loop.DEFAULT_LOOP_DIR,
) -> dict:
    """Persist the 0-100 experimentation slider value in schedule.json."""
    sched = daily_loop.load_schedule(loop_dir)
    profile = daily_loop.experiment_profile(level, niche=niche)
    sched['experiment_level'] = profile['level']
    daily_loop.save_schedule(sched, loop_dir)
    return {'schedule': sched, 'experiment': profile}


def set_auto_presets(
    presets: dict | None,
    *,
    loop_dir: Path = daily_loop.DEFAULT_LOOP_DIR,
) -> dict:
    """Persist normalized Automation Presets (voice, style, audio mix, format, etc.)."""
    sched = daily_loop.load_schedule(loop_dir)
    normalized = daily_loop.normalize_presets(presets)
    current = sched['presets']['notes_id']
    if 'notes_id' in (presets or {}) and normalized['notes_id'] != current:     # a page opened before the last video started
        for used in sched.get('used_notes') or []:
            normalized = daily_loop.drop_notes(normalized, used)
    normalized['notes_id'] = current
    sched['presets'] = normalized
    daily_loop.save_schedule(sched, loop_dir)
    return normalized


def maybe_auto_start_next(
    approved_slug: str = '',
    *,
    channels_path: Path = channel_sync.DEFAULT_CHANNELS,
    profile_path: Path = channel_metrics.DEFAULT_PROFILE,
    history_path: Path = channel_sync.DEFAULT_HISTORY,
    loop_dir: Path = daily_loop.DEFAULT_LOOP_DIR,
    activity_path: Path = ACTIVITY_FILE,
    popen=subprocess.Popen,
) -> dict:
    """Kick off the next autonomous OMP run when auto-chaining is enabled and OMP is idle."""
    sched = daily_loop.load_schedule(loop_dir)
    if not sched.get('auto_next_on_approve'):
        return {'triggered': False, 'reason': 'disabled'}
    runner = _clean_text(sched.get('omp_runner') or DEFAULT_OMP_RUNNER, 20).lower() or DEFAULT_OMP_RUNNER
    if runner == 'freehand':
        return {'triggered': False, 'reason': 'gui_runner_manual'}
    status = _omp_status(loop_dir / 'omp-run.log')
    if status['running']:
        return {'triggered': False, 'reason': 'already_running', 'pid': status['pid']}
    brief = daily_loop.prepare_daily_brief(
        channels_path=channels_path,
        profile_path=profile_path,
        history_path=history_path,
        loop_dir=loop_dir,
        skip_pull=True,
        previous_approved=approved_slug,
    )
    prompt_path = Path(brief['files']['agent_prompt'])
    presets = daily_loop.normalize_presets(sched.get('presets'))
    omp_info = start_omp(
        prompt_path,
        model=sched.get('omp_model') or DEFAULT_OMP_MODEL,
        thinking=sched.get('omp_thinking') or DEFAULT_OMP_THINKING,
        runner=runner,
        t3_team=sched.get('t3_team'),
        gpu_yield_ms=presets.get('gpu_yield_ms', '60'),
        render_fps=presets.get('render_fps', '24'),
        prewalk=True,
        new_console=True,
        log_path=loop_dir / 'omp-run.log',
        activity_path=activity_path,
        popen=popen,
    )
    sched = daily_loop.load_schedule(loop_dir)      # the creator may have saved a note while the agent was starting
    sched['last_run_at'] = _now_iso()
    sched['last_run_status'] = 'auto_chained'
    daily_loop.save_schedule(sched, loop_dir)
    return {'triggered': True, 'approved_slug': approved_slug, 'omp': omp_info, 'brief': brief}

_STAGE_ORDER = ('research_radar', 'script', 'prose_doctor', 'concept_art', 'sculptor', 'model_rig', 'animation_qa', 'render_critic')
_STAGE_LABELS = {
    'research_radar': 'Premise',
    'script': 'Script',
    'prose_doctor': 'Cold readers',
    'concept_art': 'Character drawings',
    'sculptor': 'Character models',
    'model_rig': 'Voices and shots',
    'animation_qa': 'Ten-second critic',
    'render_critic': 'Render and package',
}
# Used when a saved team has no entry for the role at all.
_ROLE_DEFAULTS = {'concept_art': 'codex/gpt-6.3-astra', 'sculptor': 'claudeAgent/claude-opus-5-6'}
# Saved teams use these role keys. Each role covers these pipeline stages.
_ROLE_STAGES = {'research_radar': ('premise',), 'script': ('script',), 'prose_doctor': ('script',),
                'concept_art': ('concept',), 'sculptor': ('model',), 'model_rig': ('voice', 'film'), 'animation_qa': ('scene',), 'render_critic': ('render', 'package')}
_ROLE_NOTES = {
    'prose_doctor': 'You are the cold reader, not the writer. Run `studio.cmd src/story.py read <ID> --reader R1` and answer part by part. Never open the story file.',
    'animation_qa': 'You judge the ten-second scene. Run `studio.cmd src/scene_gate.py prompt <ID>`, watch and listen to the clip, and record your verdict. Do not judge a scene you made.',
}


def _now_iso() -> str:
    return datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')


def _clean_niche(raw: str | None) -> str:
    val = re.sub(r'[^a-z0-9_-]+', '-', str(raw or 'horror').strip().lower()).strip('-')
    return val or 'horror'


def _default_niche(channels_path: Path) -> str:
    """Derive the default niche from configured private channels, falling back to 'horror'."""
    channels = channel_sync.load_channels(channels_path).get('channels') or []
    for ch in channels:
        val = str(ch.get('niche') or '').strip()
        if val:
            return _clean_niche(val)
    return 'horror'


def _clean_text(raw: str | None, limit: int = 240) -> str:
    return ' '.join(str(raw or '').split())[:limit]


def _load_radar(path: Path) -> dict:
    data = read_json(path, {'version': 1, 'channels': [], 'ideas': [], 'sounds': []})
    if not isinstance(data, dict):
        data = {'version': 1, 'channels': [], 'ideas': [], 'sounds': []}
    data.setdefault('channels', [])
    data.setdefault('ideas', [])
    data.setdefault('sounds', [])
    return data


def _load_activity(path: Path) -> dict:
    data = read_json(path, {'version': 1, 'harnesses': {}})
    if not isinstance(data, dict) or not isinstance(data.get('harnesses'), dict):
        return {'version': 1, 'harnesses': {}}
    return data


def _load_routing(path: Path) -> dict:
    saved = read_json(path, {})
    merged = {}
    for stage in _STAGE_ORDER:
        base = dict(DEFAULT_ROUTING[stage])
        cur = saved.get(stage) if isinstance(saved, dict) else None
        if isinstance(cur, dict):
            if cur.get('harness'):
                base['harness'] = _clean_text(cur['harness'], 40)
            if cur.get('tier') in VALID_TIERS:
                base['tier'] = cur['tier']
            if cur.get('goal'):
                base['goal'] = _clean_text(cur['goal'], 200)
        base['label'] = _STAGE_LABELS[stage]
        merged[stage] = base
    return merged


def _latest_brief(loop_dir: Path) -> dict | None:
    if not loop_dir.is_dir():
        return None
    briefs = sorted(loop_dir.glob('brief-*.json'))
    if not briefs:
        return None
    try:
        return json.loads(briefs[-1].read_text(encoding='utf-8'))
    except (OSError, json.JSONDecodeError):
        return None


def _last_sync_history(history_path: Path, limit: int = 5) -> list[dict]:
    if not history_path.is_file():
        return []
    lines = [ln for ln in history_path.read_text(encoding='utf-8').splitlines() if ln.strip()]
    out = []
    for ln in reversed(lines[-limit:]):
        try:
            out.append(json.loads(ln))
        except json.JSONDecodeError:
            continue
    return out


def _parse_iso_age_minutes(ts: str) -> float | None:
    if not ts:
        return None
    try:
        dt = datetime.fromisoformat(str(ts).replace('Z', '+00:00'))
        return (datetime.now(timezone.utc) - dt).total_seconds() / 60.0
    except ValueError:
        return None


def _harness_snapshot(activity_path: Path, *, omp_running: bool | None = None, stale_minutes: float = STALE_HEARTBEAT_MINUTES) -> list[dict]:
    raw = _load_activity(activity_path)['harnesses']
    names = list(KNOWN_HARNESSES) + [k for k in sorted(raw) if k not in KNOWN_HARNESSES]
    out = []
    for name in names:
        rec = raw.get(name) if isinstance(raw.get(name), dict) else {}
        status = rec.get('status', 'idle') if rec.get('status') in VALID_STATUSES else 'idle'
        updated_at = rec.get('updated_at', '')
        stale = False
        if status == 'running':
            age = _parse_iso_age_minutes(updated_at)
            if age is not None and age >= stale_minutes:
                status = 'stale'
                stale = True
            elif name == 'OMP' and omp_running is False and age is not None and age >= 1.0:
                status = 'stale'
                stale = True
        out.append({
            'harness': name,
            'stage': rec.get('stage', 'idle'),
            'episode': rec.get('episode', ''),
            'status': status,
            'stale': stale,
            'tier': rec.get('tier', '') if rec.get('tier') in ('', *VALID_TIERS) else '',
            'note': rec.get('note', ''),
            'updated_at': updated_at,
        })
    return out


def build_scorecard(metrics_path: Path = METRICS_LOG_FILE) -> list[dict]:
    """Aggregate per-model/thinking QA gate metrics into a compact scorecard."""
    if not metrics_path.is_file():
        return []
    buckets: dict[tuple[str, str], dict] = {}
    for line in metrics_path.read_text(encoding='utf-8').splitlines():
        if not line.strip():
            continue
        try:
            row = json.loads(line)
        except json.JSONDecodeError:
            continue
        model = str(row.get('model') or 'unknown').strip()
        thinking = str(row.get('thinking') or 'medium').strip()
        key = (model, thinking)
        b = buckets.setdefault(key, {
            'model': model,
            'thinking': thinking,
            'runs': 0,
            'passed': 0,
            'circuit_breakers': 0,
            'total_retakes': 0,
        })
        b['runs'] += 1
        if row.get('ok'):
            b['passed'] += 1
        if row.get('circuit_breaker'):
            b['circuit_breakers'] += 1
        b['total_retakes'] += sum(int(v) for v in (row.get('retake_counts') or {}).values())
    out = []
    for b in buckets.values():
        runs = max(1, b['runs'])
        out.append({
            **b,
            'pass_rate_pct': round((b['passed'] / runs) * 100, 1),
            'avg_retakes': round(b['total_retakes'] / runs, 2),
        })
    out.sort(key=lambda r: (r['pass_rate_pct'], -r['avg_retakes'], r['runs']), reverse=True)
    return out


def emit_heartbeat(
    harness: str,
    stage: str,
    status: str,
    *,
    episode: str = '',
    tier: str = '',
    note: str = '',
    activity_path: Path = ACTIVITY_FILE,
) -> None:
    """Best-effort CLI heartbeat writer that never interrupts production runs."""
    try:
        _update_harness(activity_path, harness=harness, stage=stage, status=status, episode=episode, tier=tier, note=note)
    except Exception:
        pass


def _speech_voices_catalog() -> dict:
    """Return safe, secret-free voice options per speech engine (including any saved profile voices)."""
    out: dict[str, list[dict[str, str]]] = {}
    try:
        import review_providers
        speech = review_providers._public_catalog().get('speech') or []
        for entry in speech:
            sid = str(entry.get('id') or '').strip()
            if not sid:
                continue
            labels = entry.get('voice_labels') or {}
            items = [{'id': vid, 'label': str(labels.get(vid) or vid)} for vid in (entry.get('voices') or [])]
            out[sid] = items
        for prof in review_providers.profiles():
            settings = prof.get('settings') or {}
            if settings.get('purpose') != 'speech':
                continue
            prov = str(settings.get('provider') or '').strip()
            voice_id = str(settings.get('voice') or '').strip()
            if prov and voice_id and prov in out and not any(v['id'] == voice_id for v in out[prov]):
                out[prov].insert(0, {'id': voice_id, 'label': f"{prof.get('name') or 'Saved'} ({voice_id[:8]})"})
    except Exception:
        pass
    return out


def build_state(
    *,
    channels_path: Path = channel_sync.DEFAULT_CHANNELS,
    profile_path: Path = channel_metrics.DEFAULT_PROFILE,
    history_path: Path = channel_sync.DEFAULT_HISTORY,
    loop_dir: Path = daily_loop.DEFAULT_LOOP_DIR,
    radar_path: Path = RADAR_FILE,
    activity_path: Path = ACTIVITY_FILE,
    routing_path: Path = ROUTING_FILE,
    handoff_path: Path = HANDOFF_FILE,
    pipeline_dir: Path | None = None,
) -> dict:
    channels = [dict(c) for c in (channel_sync.load_channels(channels_path).get('channels') or [])]
    history = _last_sync_history(history_path)
    last_by_url = {}
    if history:
        for ch_res in history[0].get('channels') or []:
            if ch_res.get('url'):
                last_by_url[ch_res['url']] = ch_res
    for c in channels:
        c.setdefault('niche', 'horror')
        sync_info = last_by_url.get(c.get('url', ''))
        if sync_info:
            c['last_status'] = sync_info.get('status', 'unknown')
            c['last_count'] = int(sync_info.get('count', 0))
            c['last_message'] = sync_info.get('message', '')
        else:
            c['last_status'] = 'pending'
            c['last_count'] = 0
            c['last_message'] = 'Not pulled yet'
    sched_saved = daily_loop.load_schedule(loop_dir)
    profile = channel_metrics.load_profile(profile_path)
    metrics = channel_metrics.generate_report(profile)
    radar = _load_radar(radar_path)
    pipeline_runs = [pipeline.summary(r) for r in [r for r in pipeline.runs(pipeline_dir) if r.get('state') != 'parked'][:12]]
    niches = sorted({
        *DEFAULT_NICHES,
        *(c.get('niche', 'horror') for c in channels),
        *(r.get('niche', 'horror') for r in radar['channels']),
        *(i.get('niche', 'horror') for i in radar['ideas']),
    })
    handoff = read_json(handoff_path, None)
    omp_info = _omp_status(loop_dir / 'omp-run.log')
    return {
        'niches': niches,
        'channels': channels,
        'metrics': metrics,
        'daily_overview': profile.get('daily_overview') if isinstance(profile.get('daily_overview'), dict) else {},
        'sync_history': history,
        'latest_brief': _latest_brief(loop_dir),
        'radar': radar,
        'pipeline_runs': pipeline_runs,
        'lanes': {k: {n: v[n] for n in ('name', 'engine', 'genre', 'blend')} for k, v in pipeline.story.LANES.items()},
        'harnesses': _harness_snapshot(activity_path, omp_running=omp_info['running']),
        'routing': _load_routing(routing_path),
        'tier_models': daily_loop.resolve_tier_models(sched_saved.get('omp_model', 'auto')),
        'scorecard': build_scorecard(loop_dir / 'run-metrics.jsonl'),
        'stage_order': list(_STAGE_ORDER),
        'stage_labels': _STAGE_LABELS,
        'role_defaults': _ROLE_DEFAULTS,
        'known_harnesses': list(KNOWN_HARNESSES),
        'schedule': daily_loop.schedule_command(
            sched_saved.get('time', '08:00'),
            sched_saved.get('agent_cmd', ''),
            apply=False,
            loop_dir=loop_dir,
        ),
        'omp': omp_info,
        'installed_runners': detect_installed_runners(),
        'speech_voices': _speech_voices_catalog(),
        'handoff': handoff,
    }


def _update_harness(
    activity_path: Path,
    *,
    harness: str,
    stage: str = 'idle',
    status: str = 'running',
    episode: str = '',
    tier: str = '',
    note: str = '',
) -> dict:
    name = _clean_text(harness, 40)
    if not name:
        raise ValueError('Harness name is required.')
    clean_status = status.strip().lower()
    if clean_status not in VALID_STATUSES:
        raise ValueError(f'Status must be one of: {", ".join(VALID_STATUSES)}')
    clean_tier = tier.strip().lower()
    if clean_tier and clean_tier not in VALID_TIERS:
        raise ValueError(f'Tier must be one of: {", ".join(VALID_TIERS)}')
    data = _load_activity(activity_path)
    entry = {
        'stage': _clean_text(stage, 60) or 'idle',
        'status': clean_status,
        'episode': _clean_text(episode, 80),
        'tier': clean_tier,
        'note': _clean_text(note, 220),
        'updated_at': _now_iso(),
    }
    data['harnesses'][name] = entry
    write_json(activity_path, data)
    return {'harness': name, **entry}


def build_stage_prompt(
    stage: str,
    *,
    niche: str = 'horror',
    episode_id: str = '',
    idea: dict | None = None,
    routing_path: Path = ROUTING_FILE,
    loop_dir: Path = daily_loop.DEFAULT_LOOP_DIR,
) -> dict:
    if stage == 'radar_research':
        clean_niche = _clean_niche(niche)
        text = (
            f"Run Viral Niche Radar research for niche `{clean_niche}`.\n"
            "Token budget: lightweight. Return concise findings only (<=20 lines). Do not script or render.\n\n"
            f"1. Hunt specifically for **up-and-coming creators with `10k+` followers** (sweet spot `10k-500k`, active in the last 30 days, recent `>= 3x` breakout videos) on TikTok, Instagram Reels, and YouTube Shorts in `{clean_niche}` (skip giant 5M+ legacy brands).\n"
            "2. For each channel record: platform, handle/URL, approximate follower count (`10k+`), and why it performs (hook speed, visual style, series format).\n"
            "3. For each breakout video/idea record: title, hook pattern (first 3s), estimated view tier, TikTok song/sound (title + artist + exact search phrase), **story engine** (what the viewer learns first and what remains unresolved), **comment bait** (why people commented/rewatched), and source URL.\n"
            "4. Auto-cache 1-3 channels and 2-4 breakout videos directly into `work/viral-radar.json`:\n"
            f"   - `studio.cmd src/review_studio.py add-radar-channel --platform tiktok --handle \"@creator\" --niche \"{clean_niche}\" --followers \"45K\" --url \"https://...\" --why \"...\"`\n"
            f"   - `studio.cmd src/review_studio.py add-radar-idea --platform tiktok --niche \"{clean_niche}\" --title \"...\" --hook \"...\" --views \"320K\" --sound \"Track - Artist\" --story-engine \"...\" --comment-bait \"...\" --url \"https://...\"`\n"
            "5. Return the compact summary list when finished.\n"
            + creative_guidance.EVIDENCE
            + '\n' + creative_guidance.RESEARCH
        )
        return {'stage': stage, 'harness': 'Antigravity', 'tier': 'lightweight', 'text': text}

    if stage not in _STAGE_ORDER:
        raise ValueError(f'Unknown stage {stage!r}.')
    routing = _load_routing(routing_path)[stage]
    schedule = daily_loop.load_schedule(loop_dir)
    selected_model = schedule.get('omp_model', 'auto')
    tier_map = daily_loop.resolve_tier_models(selected_model)
    tier_cfg = tier_map.get(routing['tier'], tier_map['balanced'])
    if routing['harness'] == 'T3 Code':
        team = _fill_team(_t3_team(schedule.get('t3_team')))
        model = team.get(stage) or team.get('lead', 'project default')
        if f'backup_{stage}' in team:
            model += f' (backup if out of usage: {team["backup_" + stage]})'
        tier_cfg = {'model': model, 'thinking': 'auto'}
    clean_niche = _clean_niche(niche)
    ep = _clean_text(episode_id, 80) or '<ID>'
    brief = _latest_brief(loop_dir)
    lines = [
        f"# Delegated Stage: {_STAGE_LABELS[stage]} ({routing['harness']} | tier: {routing['tier']} -> {tier_cfg['model']} / {tier_cfg['thinking']})",
        f"Niche: `{clean_niche}` | Episode: `{ep}`",
        '',
        '## Live status heartbeat (run at start & finish)',
        f"`studio.cmd src/review_studio.py heartbeat --harness \"{routing['harness']}\" --stage {stage} --status running --episode \"{ep}\" --tier {routing['tier']}`",
        f"`studio.cmd src/review_studio.py heartbeat --harness \"{routing['harness']}\" --stage {stage} --status done --episode \"{ep}\" --tier {routing['tier']}`",
        '',
        '## Your job',
    ]
    run = None
    if episode_id:
        try:
            run = pipeline.load(ep)
        except ValueError:
            pass
    if stage in _ROLE_NOTES:
        lines.append(_ROLE_NOTES[stage].replace('<ID>', ep))
    elif run and run['stage'] in _ROLE_STAGES[stage]:
        lines.append(pipeline.brief(run))
    else:
        names = ' and '.join(f'`{s}`' for s in _ROLE_STAGES[stage])
        if stage == 'research_radar' and not run:
            lane = pipeline.pick_lane(schedule.get('presets'))
            lines.append(f'Start with `studio.cmd src/pipeline.py start {ep} --title "Two To Four Words" --lane {lane}`.')
        lines.append(f'You own {names}. `studio.cmd src/pipeline.py next {ep}` prints the brief. Do it, then run `studio.cmd src/pipeline.py done {ep}`. '
                     'If the run is on another stage, stop and say so.')
    try:
        disabled = review_skills.disabled_skill_ids()
        if disabled:
            lines.extend(['', f"Disabled skills (do NOT load or use): `{', '.join(disabled)}`."])
    except Exception:
        pass
    if idea and stage != 'render_critic':
        lines.extend([
            '',
            '## Selected Viral Idea',
            f"- Title: {idea.get('title', '')}",
            f"- Platform: {idea.get('platform', '')} | Hook pattern: {idea.get('hook_pattern', '')}",
            f"- Views note: {idea.get('views_note', '')}",
            f"- Source: {idea.get('source_url') or 'unavailable'}",
        ])
        if idea.get('sound'):
            lines.append(f"- TikTok sound: {idea['sound']}")
        if idea.get('story_engine'):
            lines.append(f"- Story engine: {idea['story_engine']}")
        if idea.get('comment_bait'):
            lines.append(f"- Comment bait: {idea['comment_bait']} (hypothesis until checked against comments)")
    lines.extend([
        '',
        'Reply in six lines or fewer: what changed, what the test said, what blocks the next stage. Stop at review/. Never approve or publish.',
    ])
    return {'stage': stage, 'harness': routing['harness'], 'tier': routing['tier'], 'text': '\n'.join(lines)}


def add_radar_channel(
    platform: str,
    handle: str = '',
    *,
    url: str = '',
    niche: str = '',
    followers: str = '',
    why_viral: str = '',
    radar_path: Path = RADAR_FILE,
    channels_path: Path = channel_sync.DEFAULT_CHANNELS,
) -> dict:
    """Add or update a discovered viral reference channel in work/viral-radar.json (deduplicated)."""
    plat = str(platform or 'tiktok').strip().lower()
    if plat not in channel_sync.VALID_PLATFORMS:
        raise ValueError(f'Unsupported platform: {plat}')
    clean_handle = _clean_text(handle, 120)
    clean_url = _clean_text(url, 300)
    if not clean_handle and not clean_url:
        raise ValueError('Provide a handle or URL for the viral channel.')
    display_handle = clean_handle or clean_url
    match_key = display_handle.lstrip('@').lower()
    clean_niche_val = _clean_niche(niche or _default_niche(channels_path))
    clean_followers = _clean_text(followers, 40)
    clean_why = _clean_text(why_viral, 300)

    radar = _load_radar(radar_path)
    for existing in radar['channels']:
        ex_key = str(existing.get('handle') or '').lstrip('@').lower()
        if str(existing.get('platform') or '').lower() == plat and ex_key == match_key:
            existing['url'] = clean_url or existing.get('url', '')
            existing['niche'] = clean_niche_val
            if clean_followers:
                existing['followers'] = clean_followers
            if clean_why:
                existing['why_viral'] = clean_why
            existing['updated_at'] = _now_iso()
            write_json(radar_path, radar)
            return existing

    entry = {
        'id': uuid4().hex[:10],
        'platform': plat,
        'handle': display_handle,
        'url': clean_url,
        'niche': clean_niche_val,
        'followers': clean_followers,
        'why_viral': clean_why,
        'added_at': _now_iso(),
    }
    radar['channels'].append(entry)
    write_json(radar_path, radar)
    return entry


def add_radar_idea(
    platform: str,
    title: str,
    *,
    niche: str = '',
    hook_pattern: str = '',
    source_url: str = '',
    views_note: str = '',
    sound: str = '',
    story_engine: str = '',
    comment_bait: str = '',
    status: str = 'watch',
    radar_path: Path = RADAR_FILE,
    channels_path: Path = channel_sync.DEFAULT_CHANNELS,
) -> dict:
    """Add or update a cached viral video/idea in work/viral-radar.json (deduplicated)."""
    clean_title = _clean_text(title, 160)
    if not clean_title:
        raise ValueError('Idea title is required.')
    plat = str(platform or 'tiktok').strip().lower()
    if plat not in channel_sync.VALID_PLATFORMS:
        raise ValueError(f'Unsupported platform: {plat}')
    clean_status = str(status or 'watch').strip().lower()
    if clean_status not in IDEA_STATUSES:
        clean_status = 'watch'
    clean_niche_val = _clean_niche(niche or _default_niche(channels_path))
    clean_hook = _clean_text(hook_pattern, 240)
    clean_url = _clean_text(source_url, 300)
    clean_views = _clean_text(views_note, 80)
    clean_sound = _clean_text(sound, 160)
    clean_engine = _clean_text(story_engine, 220)
    clean_bait = _clean_text(comment_bait, 220)

    radar = _load_radar(radar_path)
    for existing in radar['ideas']:
        if str(existing.get('platform') or '').lower() == plat and str(existing.get('title') or '').strip().lower() == clean_title.lower():
            existing['niche'] = clean_niche_val
            if clean_hook:
                existing['hook_pattern'] = clean_hook
            if clean_url:
                existing['source_url'] = clean_url
            if clean_views:
                existing['views_note'] = clean_views
            if clean_sound:
                existing['sound'] = clean_sound
            if clean_engine:
                existing['story_engine'] = clean_engine
            if clean_bait:
                existing['comment_bait'] = clean_bait
            existing['updated_at'] = _now_iso()
            write_json(radar_path, radar)
            return existing

    entry = {
        'id': uuid4().hex[:10],
        'niche': clean_niche_val,
        'title': clean_title,
        'platform': plat,
        'hook_pattern': clean_hook,
        'source_url': clean_url,
        'views_note': clean_views,
        'sound': clean_sound,
        'story_engine': clean_engine,
        'comment_bait': clean_bait,
        'status': clean_status,
        'added_at': _now_iso(),
    }
    radar['ideas'].append(entry)
    write_json(radar_path, radar)
    return entry


def dispatch(
    action: str,
    body: dict,
    *,
    channels_path: Path = channel_sync.DEFAULT_CHANNELS,
    profile_path: Path = channel_metrics.DEFAULT_PROFILE,
    history_path: Path = channel_sync.DEFAULT_HISTORY,
    loop_dir: Path = daily_loop.DEFAULT_LOOP_DIR,
    radar_path: Path = RADAR_FILE,
    activity_path: Path = ACTIVITY_FILE,
    routing_path: Path = ROUTING_FILE,
    handoff_path: Path = HANDOFF_FILE,
    pipeline_dir: Path | None = None,
    fetcher=None,
) -> dict:
    def _state():
        return build_state(
            channels_path=channels_path,
            profile_path=profile_path,
            history_path=history_path,
            loop_dir=loop_dir,
            radar_path=radar_path,
            activity_path=activity_path,
            routing_path=routing_path,
            handoff_path=handoff_path,
            pipeline_dir=pipeline_dir,
        )

    if action == 'state':
        return _state()

    if action == 'channel_add':
        channel_sync.upsert_channel(
            str(body.get('platform', '')),
            str(body.get('url', '')),
            str(body.get('series_format', 'default')),
            niche=_clean_niche(body.get('niche') or _default_niche(channels_path)),
            channels_path=channels_path,
        )
        return _state()

    if action == 'channel_remove':
        channel_sync.remove_channel(
            str(body.get('platform', '')),
            str(body.get('url', '')),
            channels_path=channels_path,
        )
        return _state()

    if action == 'channel_import_file':
        plat = str(body.get('platform', 'tiktok')).strip().lower()
        filename = str(body.get('filename', 'export.csv')).strip() or 'export.csv'
        raw_b64 = str(body.get('data_b64', '') or '')
        if not raw_b64:
            raise ValueError('Choose a CSV, ZIP, or JSON export file first.')
        raw_bytes = base64.b64decode(raw_b64.encode('ascii'), validate=True)
        if len(raw_bytes) > 10 * 1024 * 1024:
            raise ValueError('Export file must be under 10 MB.')
        fmt = _clean_text(body.get('series_format', 'default'), 60) or 'default'
        info = channel_sync.import_bytes(plat, filename, raw_bytes, fmt, profile_path=profile_path)
        return {'imported': info, 'state': _state()}

    if action == 'channel_log_post':
        plat = str(body.get('platform', '')).strip().lower()
        if plat not in channel_sync.VALID_PLATFORMS:
            raise ValueError(f'Unsupported platform: {plat}')
        fmt = _clean_text(body.get('series_format', 'default'), 60) or 'default'
        bulk = str(body.get('bulk_text', '') or '').strip()
        logged = 0
        if bulk:
            for line in bulk.splitlines():
                raw = line.strip()
                if not raw:
                    continue
                parts = [p.strip() for p in raw.split(',')]
                if len(parts) < 2 or not parts[0]:
                    continue
                title = parts[0]
                views = channel_sync._parse_compact_count(parts[1])
                dur = float(parts[2]) if len(parts) >= 3 and parts[2] else 0.0
                dt = parts[3] if len(parts) >= 4 else ''
                channel_metrics.log_post(
                    platform=plat, title=title, views=views, series_format=fmt,
                    duration=dur, post_date=dt, profile_path=profile_path,
                )
                logged += 1
        else:
            title = _clean_text(body.get('title', ''), 160)
            if not title:
                raise ValueError('Provide a post title or paste one or more "Title, views" lines.')
            channel_metrics.log_post(
                platform=plat,
                title=title,
                views=channel_sync._parse_compact_count(body.get('views', 0)),
                series_format=fmt,
                duration=float(body.get('duration') or 0.0),
                post_date=str(body.get('date') or '').strip(),
                profile_path=profile_path,
            )
            logged = 1
        return {'logged': logged, 'state': _state()}

    if action == 'channel_pull':
        plat = str(body.get('platform', 'all')).strip().lower() or 'all'
        pull = channel_sync.pull_all(
            channels_path=channels_path,
            profile_path=profile_path,
            history_path=history_path,
            platform=plat,
            fetcher=fetcher,
        )
        try:
            prof_after = channel_metrics.load_profile(profile_path)
            rep_after = channel_metrics.generate_report(prof_after)
            pb_target = (
                daily_loop.DEFAULT_PLAYBOOK
                if profile_path == channel_metrics.DEFAULT_PROFILE
                else (loop_dir / 'scroll-judge-playbook.md')
            )
            daily_loop.sync_playbook_outcomes(rep_after, playbook_path=pb_target)
        except Exception:
            pass
        return {'pull': pull, 'state': _state()}

    if action == 'loop_prepare':
        brief = daily_loop.prepare_daily_brief(
            channels_path=channels_path,
            profile_path=profile_path,
            history_path=history_path,
            loop_dir=loop_dir,
            skip_pull=bool(body.get('skip_pull', False)),
            fetcher=fetcher,
        )
        return {'brief': brief, 'state': _state()}

    if action == 't3_save':
        sched = daily_loop.load_schedule(loop_dir)
        set_auto_chain(sched.get('auto_next_on_approve', False), runner='t3',
                       t3_team=_t3_team(body.get('t3_team')), loop_dir=loop_dir)
        return _state()

    if action == 'omp_start':
        runner = _clean_text(body.get('runner', DEFAULT_OMP_RUNNER), 20).lower() or DEFAULT_OMP_RUNNER
        team = None
        if runner == 't3':
            team = _t3_team(body.get('t3_team', daily_loop.load_schedule(loop_dir).get('t3_team')))
            if not _find_runner_bin('t3'):
                raise ValueError('T3 Code CLI not found. Enable the t3 command and reopen Review.')
        if body.get('experiment_level') is not None:
            set_experiment_level(body.get('experiment_level'), niche=str(body.get('niche') or ''), loop_dir=loop_dir)
        if isinstance(body.get('presets'), dict):
            incoming = dict(body.get('presets'))
            if body.get('idea_seed') is not None and 'idea_seed' not in incoming:
                incoming['idea_seed'] = body.get('idea_seed', '')
            set_auto_presets(incoming, loop_dir=loop_dir)
        elif body.get('idea_seed') is not None:
            cur_presets = daily_loop.load_schedule(loop_dir).get('presets') or {}
            set_auto_presets({**cur_presets, 'idea_seed': body.get('idea_seed', '')}, loop_dir=loop_dir)
        brief = daily_loop.prepare_daily_brief(
            channels_path=channels_path,
            profile_path=profile_path,
            history_path=history_path,
            loop_dir=loop_dir,
            skip_pull=bool(body.get('skip_pull', False)),
            fetcher=fetcher,
            niche=str(body.get('niche') or ''),
        )
        prompt_path = Path(brief['files']['agent_prompt'])
        model = _clean_text(body.get('model', DEFAULT_OMP_MODEL), 80) or DEFAULT_OMP_MODEL
        thinking = _clean_text(body.get('thinking', DEFAULT_OMP_THINKING), 20) or DEFAULT_OMP_THINKING
        prewalk = bool(body.get('prewalk', True))
        new_console = bool(body.get('new_console', True))
        saved_presets = daily_loop.normalize_presets(daily_loop.load_schedule(loop_dir).get('presets'))
        omp_info = start_omp(
            prompt_path,
            model=model,
            thinking=thinking,
            runner=runner,
            t3_team=team,
            gpu_yield_ms=saved_presets.get('gpu_yield_ms', '60'),
            render_fps=saved_presets.get('render_fps', '24'),
            prewalk=prewalk,
            new_console=new_console,
            log_path=loop_dir / 'omp-run.log',
            activity_path=activity_path,
            popen=body.get('_popen', subprocess.Popen),
        )
        if runner == 't3':
            set_auto_chain(bool(body.get('auto_next_on_approve', False)), runner=runner,
                           t3_team=team, loop_dir=loop_dir)
        elif body.get('auto_next_on_approve', True) and runner != 'freehand':
            set_auto_chain(True, runner=runner, model=model, thinking=thinking, loop_dir=loop_dir)
        prompt_text = prompt_path.read_text(encoding='utf-8') if prompt_path.is_file() else ''
        return {'omp': omp_info, 'brief': brief, 'prompt': prompt_text, 'state': _state()}

    if action == 'omp_stop':
        omp_info = stop_omp(log_path=loop_dir / 'omp-run.log', activity_path=activity_path)
        set_auto_chain(False, loop_dir=loop_dir)
        return {'omp': omp_info, 'state': _state()}

    if action == 'auto_chain':
        sched = set_auto_chain(
            bool(body.get('enabled', False)),
            runner=body.get('runner'),
            t3_team=body.get('t3_team'),
            model=body.get('model'),
            thinking=body.get('thinking'),
            loop_dir=loop_dir,
        )
        return {'schedule': sched, 'state': _state()}

    if action == 'experiment_level':
        raw_niche = str(body.get('niche') or '').strip()
        if not raw_niche:
            configured = channel_sync.load_channels(channels_path).get('channels') or []
            raw_niche = ', '.join(sorted({str(c.get('niche') or '').strip().lower() for c in configured if str(c.get('niche') or '').strip()}))
        res = set_experiment_level(body.get('level', 50), niche=raw_niche, loop_dir=loop_dir)
        return {**res, 'state': _state()}

    if action == 'auto_presets':
        raw_presets = body.get('presets') if isinstance(body.get('presets'), dict) else body
        saved = set_auto_presets(raw_presets, loop_dir=loop_dir)
        return {'presets': saved, 'state': _state()}

    if action == 'omp_log':
        info = _omp_status(loop_dir / 'omp-run.log')
        return {'omp': info, 'harnesses': _harness_snapshot(activity_path, omp_running=info['running'])}

    if action == 'loop_run_now':
        if isinstance(body.get('presets'), dict):
            incoming = dict(body.get('presets'))
            if body.get('idea_seed') is not None and 'idea_seed' not in incoming:
                incoming['idea_seed'] = body.get('idea_seed', '')
            set_auto_presets(incoming, loop_dir=loop_dir)
        elif body.get('idea_seed') is not None:
            cur_presets = daily_loop.load_schedule(loop_dir).get('presets') or {}
            set_auto_presets({**cur_presets, 'idea_seed': body.get('idea_seed', '')}, loop_dir=loop_dir)
        brief = daily_loop.prepare_daily_brief(
            channels_path=channels_path,
            profile_path=profile_path,
            history_path=history_path,
            loop_dir=loop_dir,
            skip_pull=bool(body.get('skip_pull', False)),
            fetcher=fetcher,
        )
        sched = daily_loop.load_schedule(loop_dir)
        sched['last_run_at'] = _now_iso()
        sched['last_run_status'] = 'needs_setup' if brief.get('sync', {}).get('needs_setup') else 'ready'
        daily_loop.save_schedule(sched, loop_dir)
        prompt_path = Path(brief['files']['agent_prompt'])
        prompt_text = prompt_path.read_text(encoding='utf-8') if prompt_path.is_file() else ''
        return {'brief': brief, 'prompt': prompt_text, 'state': _state()}

    if action == 'loop_schedule':
        time_hhmm = _clean_text(body.get('time', '08:00'), 5) or '08:00'
        if not re.fullmatch(r'(?:[01]\d|2[0-3]):[0-5]\d', time_hhmm):
            raise ValueError('Use 24-hour HH:MM time (for example 08:00).')
        agent_cmd = _clean_text(body.get('agent_cmd', ''), 240)
        info = daily_loop.schedule_command(
            time_hhmm,
            agent_cmd,
            apply=bool(body.get('apply', False)),
            disable=bool(body.get('disable', False)),
            loop_dir=loop_dir,
        )
        return {'schedule': info, 'state': _state()}

    if action == 'radar_add_channel':
        add_radar_channel(
            str(body.get('platform', 'youtube')),
            str(body.get('handle', '')),
            url=str(body.get('url', '')),
            niche=str(body.get('niche', '')),
            followers=str(body.get('followers', '')),
            why_viral=str(body.get('why_viral', '')),
            radar_path=radar_path,
            channels_path=channels_path,
        )
        return _state()

    if action == 'radar_remove_channel':
        cid = str(body.get('id', ''))
        radar = _load_radar(radar_path)
        radar['channels'] = [c for c in radar['channels'] if c.get('id') != cid]
        write_json(radar_path, radar)
        return _state()

    if action == 'radar_add_idea':
        add_radar_idea(
            str(body.get('platform', 'tiktok')),
            str(body.get('title', '')),
            niche=str(body.get('niche', '')),
            hook_pattern=str(body.get('hook_pattern', '')),
            source_url=str(body.get('source_url', '')),
            views_note=str(body.get('views_note', '')),
            sound=str(body.get('sound', '')),
            story_engine=str(body.get('story_engine', '')),
            comment_bait=str(body.get('comment_bait', '')),
            status=str(body.get('status', 'watch')),
            radar_path=radar_path,
            channels_path=channels_path,
        )
        return _state()

    if action == 'radar_update_idea':
        iid = str(body.get('id', ''))
        status = str(body.get('status', '')).strip().lower()
        if status not in IDEA_STATUSES:
            raise ValueError(f'Status must be one of: {", ".join(IDEA_STATUSES)}')
        radar = _load_radar(radar_path)
        for idea in radar['ideas']:
            if idea.get('id') == iid:
                idea['status'] = status
                break
        write_json(radar_path, radar)
        return _state()

    if action == 'radar_remove_idea':
        iid = str(body.get('id', ''))
        radar = _load_radar(radar_path)
        radar['ideas'] = [i for i in radar['ideas'] if i.get('id') != iid]
        write_json(radar_path, radar)
        return _state()

    if action == 'harness_update':
        _update_harness(
            activity_path,
            harness=str(body.get('harness', '')),
            stage=str(body.get('stage', 'idle')),
            status=str(body.get('status', 'idle')),
            episode=str(body.get('episode', '')),
            tier=str(body.get('tier', '')),
            note=str(body.get('note', '')),
        )
        return _state()

    if action == 'harness_clear':
        name = _clean_text(body.get('harness', ''), 40)
        data = _load_activity(activity_path)
        data['harnesses'].pop(name, None)
        write_json(activity_path, data)
        return _state()

    if action == 'routing_save':
        incoming = body.get('routing')
        if not isinstance(incoming, dict):
            raise ValueError('Expected a routing object.')
        saved = {}
        for stage in _STAGE_ORDER:
            raw = incoming.get(stage)
            if not isinstance(raw, dict):
                saved[stage] = dict(DEFAULT_ROUTING[stage])
                continue
            tier = str(raw.get('tier', DEFAULT_ROUTING[stage]['tier'])).strip().lower()
            if tier not in VALID_TIERS:
                raise ValueError(f'Invalid tier {tier!r} for {stage}.')
            harness = _clean_text(raw.get('harness') or DEFAULT_ROUTING[stage]['harness'], 40)
            goal = _clean_text(raw.get('goal') or DEFAULT_ROUTING[stage]['goal'], 200)
            saved[stage] = {'harness': harness, 'tier': tier, 'goal': goal}
        write_json(routing_path, saved)
        if body.get('sync_handoff'):
            producer = _clean_text(body.get('producer') or saved['model_rig']['harness'], 40)
            writer = _clean_text(body.get('writer') or saved['script']['harness'], 40)
            write_json(handoff_path, {'producer': producer, 'writer': writer})
        return _state()

    if action == 'stage_prompt':
        stage = str(body.get('stage', '')).strip()
        idea = None
        idea_id = str(body.get('idea_id', '')).strip()
        if idea_id:
            radar = _load_radar(radar_path)
            idea = next((i for i in radar['ideas'] if i.get('id') == idea_id), None)
        return build_stage_prompt(
            stage,
            niche=str(body.get('niche') or _default_niche(channels_path)),
            episode_id=str(body.get('episode_id', '')),
            idea=idea,
            routing_path=routing_path,
            loop_dir=loop_dir,
        )

    if action == 'reference_add':
        import hashlib
        raw = base64.b64decode(str(body['data']).split(',', 1)[-1], validate=True)
        kind = 'jpg' if raw[:3] == b'\xff\xd8\xff' else 'png' if raw[:8] == b'\x89PNG\r\n\x1a\n' else 'webp' if raw[:4] == b'RIFF' and raw[8:12] == b'WEBP' else ''
        if not kind:
            raise ValueError('Use a PNG, JPG or WebP picture.')
        presets = daily_loop.normalize_presets(daily_loop.load_schedule(loop_dir).get('presets'))
        if len(presets['references']) >= 12:
            raise ValueError('Twelve pictures is the limit. Remove one first.')
        name = f'{hashlib.sha256(raw).hexdigest()[:16]}.{kind}'
        if all(r['file'] != name for r in presets['references']):
            pipeline.REFERENCES.mkdir(parents=True, exist_ok=True)
            (pipeline.REFERENCES / name).write_bytes(raw)
            presets['references'].append({'file': name, 'kind': str(body.get('kind', 'character')), 'note': ''})
        return {'presets': set_auto_presets(presets, loop_dir=loop_dir), 'state': _state()}

    if action == 'reference_view':
        name = str(body['file'])
        if not re.fullmatch(r'[a-f0-9]{16}\.(jpg|png|webp)', name) or not (pipeline.REFERENCES / name).is_file():
            raise ValueError('That picture is gone.')
        return {'data': f"data:image/{name[-3:].replace('jpg', 'jpeg').replace('ebp', 'webp')};base64," + base64.b64encode((pipeline.REFERENCES / name).read_bytes()).decode()}

    if action == 'pipeline_start':
        title = str(body.get('title', '')).strip()
        slug = str(body.get('slug', '')).strip() or re.sub(r'[^a-z0-9]+', '-', title.lower()).strip('-')
        if not title:
            raise ValueError('Give the video a title.')
        pipeline.start_saved(slug, title, str(body.get('lane', 'auto')), str(body.get('idea', '')), loop_dir)
        return _state()

    if action == 'pipeline_park':
        pipeline.park(str(body.get('slug', '')))
        return _state()

    if action == 'pipeline_reopen':
        pipeline.reopen(str(body.get('slug', '')), str(body.get('stage', '')))
        return _state()

    if action == 'postmortem_prompt':
        res = daily_loop.build_postmortem_prompt(
            profile_path=profile_path,
            playbook_path=(
                daily_loop.DEFAULT_PLAYBOOK
                if profile_path == channel_metrics.DEFAULT_PROFILE
                else (loop_dir / 'scroll-judge-playbook.md')
            ),
            loop_dir=loop_dir,
        )
        return {
            'stage': 'hits_vs_flops',
            'harness': 'OMP',
            'tier': 'lightweight',
            'text': res['prompt'],
            'hits': len(res['hits']),
            'flops': len(res['flops']),
            'file': res['file'],
        }

    if action == 'pipeline_prompt':
        run = pipeline.load(str(body.get('slug', '')).strip())
        return {'stage': run['stage'], 'harness': 'Any agent', 'tier': 'balanced', 'text': pipeline.brief(run)}

    raise ValueError(f'Unknown studio action: {action}')


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command')

    p_hb = sub.add_parser('heartbeat', help='Record live harness activity for the Review App')
    p_hb.add_argument('--harness', required=True, help='Harness name (e.g. Antigravity, Claude, OMP, Freehand)')
    p_hb.add_argument('--stage', required=True, help='Stage or task label')
    p_hb.add_argument('--status', required=True, choices=VALID_STATUSES)
    p_hb.add_argument('--episode', default='')
    p_hb.add_argument('--tier', default='', choices=('', *VALID_TIERS))
    p_hb.add_argument('--note', default='')

    p_rc = sub.add_parser('add-radar-channel', help='Cache an up-and-coming 10k+ reference channel in work/viral-radar.json')
    p_rc.add_argument('--platform', required=True, choices=channel_sync.VALID_PLATFORMS)
    p_rc.add_argument('--handle', required=True)
    p_rc.add_argument('--niche', default='')
    p_rc.add_argument('--followers', default='')
    p_rc.add_argument('--url', default='')
    p_rc.add_argument('--why', default='', dest='why_viral')

    p_ri = sub.add_parser('add-radar-idea', help='Cache a viral breakout video/hook in work/viral-radar.json')
    p_ri.add_argument('--platform', required=True, choices=channel_sync.VALID_PLATFORMS)
    p_ri.add_argument('--title', required=True)
    p_ri.add_argument('--niche', default='')
    p_ri.add_argument('--hook', default='', dest='hook_pattern')
    p_ri.add_argument('--views', default='', dest='views_note')
    p_ri.add_argument('--sound', default='')
    p_ri.add_argument('--story-engine', default='', dest='story_engine')
    p_ri.add_argument('--comment-bait', default='', dest='comment_bait')
    p_ri.add_argument('--url', default='', dest='source_url')
    p_ri.add_argument('--status', default='watch', choices=IDEA_STATUSES)

    sub.add_parser('status', help='Print configured harnesses, routing, and radar counts')
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    cmd = args.command or 'status'
    if cmd == 'heartbeat':
        entry = _update_harness(
            ACTIVITY_FILE,
            harness=args.harness,
            stage=args.stage,
            status=args.status,
            episode=args.episode,
            tier=args.tier,
            note=args.note,
        )
        print(f"[{entry['harness']}] {entry['stage']} -> {entry['status']} ({entry['episode'] or 'no episode'})")
        return 0
    if cmd == 'add-radar-channel':
        entry = add_radar_channel(
            args.platform, args.handle, url=args.url, niche=args.niche,
            followers=args.followers, why_viral=args.why_viral,
        )
        print(f"Cached radar channel [{entry['platform']}] {entry['handle']} ({entry.get('followers') or 'followers n/a'})")
        return 0
    if cmd == 'add-radar-idea':
        entry = add_radar_idea(
            args.platform, args.title, niche=args.niche, hook_pattern=args.hook_pattern,
            source_url=args.source_url, views_note=args.views_note, sound=args.sound,
            story_engine=args.story_engine, comment_bait=args.comment_bait, status=args.status,
        )
        print(f"Cached radar idea [{entry['platform']}] {entry['title']}")
        return 0
    if cmd == 'status':
        st = build_state()
        print(f"Channels: {len(st['channels'])} | Niches: {', '.join(st['niches'])}")
        print(f"Radar: {len(st['radar']['channels'])} channel(s), {len(st['radar']['ideas'])} idea(s)")
        print('Harnesses:')
        for h in st['harnesses']:
            print(f"  {h['harness']:14} status={h['status']:8} stage={h['stage']:16} ep={h['episode'] or '-'}")
        print('Routing:')
        for s in st['stage_order']:
            r = st['routing'][s]
            print(f"  {s:16} -> {r['harness']:12} ({r['tier']})")
        return 0
    return 1


if __name__ == '__main__':
    raise SystemExit(main())

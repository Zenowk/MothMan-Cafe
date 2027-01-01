"""Daily viral-experiment production loop orchestrator with hard model and animation QA gates."""
from __future__ import annotations

import argparse
import ast
from datetime import date, datetime, timezone
import json
from pathlib import Path
import re
import subprocess
import sys
import uuid

import creative_guidance
import channel_metrics
import channel_sync
import check
import monsters
import motion_qa
import review_skills
from review_store import read_json, write_json
import stories
import story
import video_review

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_LOOP_DIR = ROOT / 'work' / 'daily-loop'
SCHEDULE_FILE = DEFAULT_LOOP_DIR / 'schedule.json'
METRICS_LOG_FILE = DEFAULT_LOOP_DIR / 'run-metrics.jsonl'
DEFAULT_PLAYBOOK = ROOT / 'studio' / 'Roblox Studio' / 'research' / 'scroll-judge-playbook.md'
OUTCOMES_START = '<!-- OUTCOMES_START -->'
OUTCOMES_END = '<!-- OUTCOMES_END -->'
POSTMORTEM_START = '<!-- POSTMORTEM_START -->'
POSTMORTEM_END = '<!-- POSTMORTEM_END -->'
MAX_AUTO_RETAKES = 2
MAX_RENDER_POLISH_PASSES = 3
PIPELINE_STAGES = ('research', 'idea_pick', 'scripts_top3', 'prose_doctor', 'script_95', 'winner_81', 'audio', 'model', 'motion', 'scene_gate', 'render', 'release')
TIER_MODEL_DEFAULTS = {
    'lightweight': {'model': 'fast/lightweight model (selected provider)', 'thinking': 'low'},
    'balanced': {'model': 'selected model', 'thinking': 'medium'},
    'heavy': {'model': 'selected model', 'thinking': 'high'},
}


def resolve_tier_models(selected_model: str = '') -> dict[str, dict[str, str]]:
    """Derive lightweight/balanced/heavy tier routing from whichever model the user selected."""
    m = str(selected_model or '').strip()
    low = m.lower()
    if not m or low == 'auto':
        return {k: dict(v) for k, v in TIER_MODEL_DEFAULTS.items()}
    if 'claude' in low or low in ('opus', 'sonnet', 'haiku'):
        lite = m if 'sonnet' in low or 'haiku' in low else 'claude-sonnet-5-6'
    elif any(k in low for k in ('gpt-', 'astra', 'sol', 'o3', 'o4')):
        lite = m if 'sol' in low else 'gpt-6.2-sol'
    elif any(k in low for k in ('gemini', 'neon', 'helium')):
        lite = m if 'flash' in low else 'gemini-2.5-flash'
    else:
        lite = m
    return {
        'lightweight': {'model': lite, 'thinking': 'low'},
        'balanced': {'model': m, 'thinking': 'medium'},
        'heavy': {'model': m, 'thinking': 'high'},
    }


def _emit_hb(harness: str, stage: str, status: str, episode: str = '', tier: str = '', note: str = '') -> None:
    try:
        import review_studio
        review_studio.emit_heartbeat(harness, stage, status, episode=episode, tier=tier, note=note)
    except Exception:
        pass


def _log_metric(entry: dict, metrics_path: Path | None = None) -> None:
    try:
        target = metrics_path if metrics_path is not None else METRICS_LOG_FILE
        target.parent.mkdir(parents=True, exist_ok=True)
        with target.open('a', encoding='utf-8') as fh:
            fh.write(json.dumps(entry) + '\n')
    except Exception:
        pass


def load_pipeline_state(slug: str, loop_dir: Path = DEFAULT_LOOP_DIR) -> dict:
    """Load resumable checkpoint state and per-stage retake counts for an episode slug."""
    path = loop_dir / f'state-{slug}.json'
    default = {
        'slug': slug,
        'updated_at': '',
        'stages': {s: {'status': 'pending', 'note': '', 'updated_at': ''} for s in PIPELINE_STAGES},
        'retake_counts': {},
        'circuit_breaker': False,
        'blocked_stages': [],
    }
    data = read_json(path, default)
    if not isinstance(data, dict):
        return default
    stages = dict(default['stages'])
    if isinstance(data.get('stages'), dict):
        for k, v in data['stages'].items():
            if k in stages and isinstance(v, dict):
                stages[k] = {**stages[k], **v}
    return {
        **default,
        **data,
        'slug': slug,
        'stages': stages,
        'retake_counts': dict(data.get('retake_counts') or {}),
        'blocked_stages': list(data.get('blocked_stages') or []),
    }


def update_pipeline_stage(
    slug: str,
    stage: str,
    status: str,
    note: str = '',
    *,
    loop_dir: Path = DEFAULT_LOOP_DIR,
) -> dict:
    """Persist a single pipeline stage checkpoint atomically."""
    if stage not in PIPELINE_STAGES:
        raise ValueError(f'Unknown pipeline stage {stage!r}; expected one of {", ".join(PIPELINE_STAGES)}.')
    now = _now_iso()
    st = load_pipeline_state(slug, loop_dir)
    st['stages'][stage] = {'status': str(status).strip().lower(), 'note': str(note or '')[:240], 'updated_at': now}
    st['updated_at'] = now
    write_json(loop_dir / f'state-{slug}.json', st)
    return st

PRESET_CHOICES = {
    'lane': ('auto', *story.LANES),
    'genre_primary': ('auto', 'action', 'horror', 'comedy', 'sci-fi', 'mystery', 'thriller', 'anime', 'litrpg', 'wuxia', 'true-story'),
    'genre_blend': ('none', 'action', 'comedy', 'horror', 'deadpan', 'absurd', 'sci-fi', 'mystery', 'thriller', 'cosmic', 'anime', 'wuxia'),
    'genre_ratio': ('70/30', '80/20', '50/50', '30/70'),
    'style': ('auto', 'roblox', 'analog', 'lowpoly'),
    'renderer': ('auto', 'eevee', 'three'),
    'opening_policy': ('free', 'default'),
    'voice_source': ('auto', 'kokoro', 'elevenlabs', 'provider_speech', 'none'),
    'voice': ('auto', 'classic', 'adam', 'deep', 'gruff', 'soft', 'mom', 'girl'),
    'cast_mode': ('auto', 'solo', 'dialogue', 'diegetic_only'),
    'voice_fx': ('auto', 'clean', 'radio', 'phone', 'vhs_mic', 'room', 'intercom'),
    'audio_mix': ('clean_tiktok', 'scored_tiktok', 'no_score'),
    'format': ('standalone', 'series'),
    'aspect': ('9:16', 'both'),
    'monster_mode': ('auto', 'reuse_vault', 'new_rigged', 'human_cast'),
    'recurring_cast': ('auto', 'on', 'off'),
    'gpu_yield_ms': ('0', '60', '120', '200'),
    'render_fps': ('24', '30'),
    'impact_frames': ('off', 'big', 'all'),
}
DEFAULT_AUTO_PRESETS = {
    'lane': 'auto',
    'genre_primary': 'auto',
    'genre_blend': 'none',
    'genre_ratio': '70/30',
    'style': 'auto',
    'renderer': 'auto',
    'opening_policy': 'free',
    'voice_source': 'auto',
    'voice': 'auto',
    'cast_mode': 'auto',
    'voice_fx': 'auto',
    'audio_mix': 'clean_tiktok',
    'format': 'standalone',
    'aspect': '9:16',
    'monster_mode': 'auto',
    'recurring_cast': 'auto',
    'gpu_yield_ms': '60',
    'render_fps': '24',
    'direction_note': '',
    'idea_seed': '',
    'world_note': '',
    'creature_note': '',
    'impact_frames': 'off',
    'references': [],
    'notes_id': '',
}
NOTE_KEYS = ('idea_seed', 'world_note', 'creature_note')     # these and the pictures belong to one video


def _load_recurring_cast_summary(root: Path | None = None) -> dict:
    """Safely read private recurring R6 cast metadata via AST without importing Blender or PIL."""
    path = (root or ROOT) / 'src' / 'productions' / 'recurring_cast.py'
    if not path.is_file():
        return {'available': False, 'cast': [], 'npcs': [], 'path': ''}
    cast: list[dict[str, str]] = []
    npcs: list[str] = []
    try:
        tree = ast.parse(path.read_text(encoding='utf-8'))
        for node in tree.body:
            if not isinstance(node, ast.Assign):
                continue
            for tgt in node.targets:
                if isinstance(tgt, ast.Name) and tgt.id == 'CAST_SPECS':
                    raw = ast.literal_eval(node.value)
                    if isinstance(raw, dict):
                        for name, spec in raw.items():
                            role = str(spec.get('role') or '') if isinstance(spec, dict) else ''
                            cast.append({'name': str(name), 'role': role})
                elif isinstance(tgt, ast.Name) and tgt.id == 'NPC_SPECS':
                    raw = ast.literal_eval(node.value)
                    if isinstance(raw, dict):
                        npcs = [str(k) for k in raw.keys()]
    except (OSError, SyntaxError, ValueError):
        return {'available': False, 'cast': [], 'npcs': [], 'path': ''}
    return {'available': bool(cast), 'cast': cast, 'npcs': npcs, 'path': 'src/productions/recurring_cast.py'}


def format_genre_blend(presets: dict | None) -> str:
    """Return a concise label for the configured manual genre blend, or '' when fully auto."""
    p = normalize_presets(presets)
    primary = p.get('genre_primary', 'auto')
    blend = p.get('genre_blend', 'none')
    ratio = p.get('genre_ratio', '70/30')
    if primary == 'auto' and blend == 'none':
        return ''
    lead = 'channel niche' if primary == 'auto' else primary
    if blend != 'none' and blend != primary:
        return f'{lead} + {blend} ({ratio})'
    return lead


def normalize_presets(raw: dict | None) -> dict:
    """Validate and normalize Automation Presets with safe defaults."""
    out = dict(DEFAULT_AUTO_PRESETS)
    if not isinstance(raw, dict):
        return out
    for key, allowed in PRESET_CHOICES.items():
        if key == 'voice':
            continue
        val = str(raw.get(key, '') or '').strip().lower()
        if val in allowed:
            out[key] = val
    raw_voice = str(raw.get('voice', '') or '').strip()
    voice_source = out['voice_source']
    if voice_source == 'none':
        out['voice'] = 'auto'
    elif voice_source == 'elevenlabs':
        if raw_voice.lower() == 'auto' or not raw_voice:
            out['voice'] = 'auto'
        elif re.fullmatch(r'[A-Za-z0-9_-]{12,64}', raw_voice):
            out['voice'] = raw_voice
        else:
            out['voice'] = 'auto'
    elif voice_source == 'provider_speech':
        if raw_voice.lower() == 'auto' or not raw_voice:
            out['voice'] = 'auto'
        elif re.fullmatch(r'[A-Za-z0-9._-]{2,128}', raw_voice) and '..' not in raw_voice:
            out['voice'] = raw_voice
        else:
            out['voice'] = 'auto'
    else:
        val = raw_voice.lower()
        out['voice'] = val if val in PRESET_CHOICES['voice'] else 'auto'
    out['direction_note'] = ' '.join(str(raw.get('direction_note', '') or '').split())[:240]
    for key in NOTE_KEYS:
        out[key] = '\n'.join(' '.join(ln.split()) for ln in str(raw.get(key, '') or '').splitlines()).strip()[:1200]
    out['references'] = [{'file': r['file'], 'kind': r.get('kind') if r.get('kind') in ('character', 'world', 'style') else 'character', 'note': ' '.join(str(r.get('note') or '').split())[:200]}
                         for r in raw.get('references') or [] if isinstance(r, dict) and re.fullmatch(r'[a-f0-9]{16}\.(jpg|png|webp)', str(r.get('file')))][:12]
    notes_id = str(raw.get('notes_id') or '')
    out['notes_id'] = notes_id if re.fullmatch(r'[a-f0-9]{8}', notes_id) else ''
    return out


def experiment_profile(level: int | float | None = 50, *, niche: str = '') -> dict:
    """Turn the 0-100 risk slider into one plain instruction for the writer."""
    try:
        raw = int(round(float(50 if level is None else level)))
    except (TypeError, ValueError):
        raw = 50
    val = max(0, min(100, raw))
    niches = sorted({p.strip().lower() for p in str(niche or '').split(',') if p.strip()})
    clean_niche = ', '.join(niches) if niches else 'your channel niche'
    band, guidance = next((b, g) for top, b, g in (
        (25, 'Safe / Proven', 'Stay close to what has worked in {}.'),
        (60, 'Balanced', 'Try one thing this channel has not done in {}.'),
        (85, 'Bold', 'Use a premise nobody expects from {}.'),
        (100, 'Wild Lab', 'Swing for something nobody has seen in {}.')) if val <= top)
    return {'level': val, 'band': band, 'niche': clean_niche, 'guidance': guidance.format(clean_niche)}


def load_schedule(loop_dir: Path = DEFAULT_LOOP_DIR) -> dict:
    path = loop_dir / 'schedule.json'
    defaults = {
        'enabled': False,
        'time': '08:00',
        'agent_cmd': '',
        'last_run_at': '',
        'last_run_status': '',
        'auto_next_on_approve': False,
        'omp_runner': 'omp',
        'omp_model': 'auto',
        'omp_thinking': 'medium',
        'experiment_level': 50,
        'presets': dict(DEFAULT_AUTO_PRESETS),
    }
    if not path.is_file():
        return defaults
    try:
        raw = json.loads(path.read_text(encoding='utf-8'))
        if not isinstance(raw, dict):
            return defaults
        merged = {**defaults, **raw}
        merged['presets'] = normalize_presets(raw.get('presets'))
        return merged
    except (OSError, json.JSONDecodeError):
        return defaults


def save_schedule(data: dict, loop_dir: Path = DEFAULT_LOOP_DIR) -> Path:
    path = loop_dir / 'schedule.json'
    write_json(path, data)
    return path


def drop_notes(presets: dict, used: dict) -> dict:
    """The presets without the notes and pictures a video has already used. Anything newer stays."""
    left = dict(presets)
    left.update({key: '' for key in NOTE_KEYS if left[key] == used.get(key)})
    left['references'] = [r for r in left['references'] if r['file'] not in (used.get('references') or [])]
    return left


def use_notes(taken: dict, loop_dir: Path = DEFAULT_LOOP_DIR) -> None:
    """A video now holds these notes, so the next one starts without them. The new notes_id tells an open page that its copy is old."""
    sched = load_schedule(loop_dir)
    used = {**{key: taken.get(key, '') for key in NOTE_KEYS}, 'references': [r['file'] for r in taken.get('references') or []]}
    left = drop_notes(sched['presets'], used)
    if left == sched['presets']:
        return
    sched['presets'] = {**left, 'notes_id': uuid.uuid4().hex[:8]}
    sched['used_notes'] = [*(sched.get('used_notes') or []), used][-5:]
    save_schedule(sched, loop_dir)


def _now_iso() -> str:
    return datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')


def sync_playbook_outcomes(report: dict, *, playbook_path: Path = DEFAULT_PLAYBOOK) -> Path | None:
    """Sync real channel hits (>=3x median) and flops (<0.5x median) into scroll-judge-playbook.md without erasing agent lessons."""
    posts = []
    for plat, info in (report.get('platforms') or {}).items():
        for post in info.get('recent') or []:
            posts.append({
                'platform': plat,
                'title': str(post.get('title') or '').strip(),
                'views': int(post.get('views', 0)),
                'ratio': float(post.get('ratio', 0.0)),
                'date': str(post.get('date') or ''),
            })
    if not posts:
        return None
    hits = sorted([p for p in posts if p['ratio'] >= 3.0], key=lambda p: (p['ratio'], p['views']), reverse=True)
    flops = sorted([p for p in posts if 0.0 < p['ratio'] < 0.5], key=lambda p: (p['ratio'], p['views']))
    lines = [
        OUTCOMES_START,
        '## Live Channel Outcomes (auto-synced)',
        f"_Updated: {_now_iso()} | Logged posts: {len(posts)}_",
        '',
        '### REAL HITS (>=3x median)',
    ]
    if hits:
        lines.extend(f"- [{p['platform']}] {p['ratio']:.2f}x ({p['views']} views) | {p['title']}" for p in hits)
    else:
        lines.append('- None logged yet.')
    lines.extend(['', '### REAL FLOPS (<0.5x median)'])
    if flops:
        lines.extend(f"- [{p['platform']}] {p['ratio']:.2f}x ({p['views']} views) | {p['title']}" for p in flops)
    else:
        lines.append('- None logged yet.')
    lines.append(OUTCOMES_END)
    block = '\n'.join(lines)

    playbook_path.parent.mkdir(parents=True, exist_ok=True)
    if playbook_path.is_file():
        existing = playbook_path.read_text(encoding='utf-8')
        if OUTCOMES_START in existing and OUTCOMES_END in existing:
            head, rest = existing.split(OUTCOMES_START, 1)
            _, tail = rest.split(OUTCOMES_END, 1)
            updated = head.rstrip() + '\n\n' + block + '\n' + tail.lstrip('\n')
        else:
            updated = existing.rstrip() + '\n\n' + block + '\n'
    else:
        updated = (
            '# Scroll Judge Retention Playbook\n\n'
            'Treat WIN/SWIPE as predictions. Check repeated audience results before favoring a hook or format.\n\n'
            + block
            + '\n\n## Agent Lessons (WIN / SWIPE)\n'
            '- Add 1-2 concrete WIN or SWIPE lessons after each judged run.\n'
        )
    playbook_path.write_text(updated, encoding='utf-8')
    return playbook_path


def _match_local_episode(post: dict) -> dict:
    """Best-effort match of a logged post against local Episode scripts/media without guessing."""
    slug_hint = str(post.get('slug') or '').strip().lower()
    title_low = str(post.get('title') or '').strip().lower()
    matched = None
    for ep in getattr(stories, 'EPISODES', {}).values():
        ep_slug = str(ep.slug or '').lower()
        ep_title = str(ep.title or '').replace('-', ' ').lower()
        if (slug_hint and slug_hint in (str(ep.id).lower(), ep_slug)) or (ep_title and ep_title in title_low):
            matched = ep
            break
    if not matched:
        return {}
    info: dict = {
        'episode_id': matched.id,
        'slug': matched.slug,
        'duration': matched.duration,
        'style': getattr(matched, 'style', ''),
        'opening_hook': matched.script[0][1] if matched.script else '',
    }
    for bucket in ('published-videos', 'ready-to-publish', 'review'):
        folder = ROOT / bucket / matched.slug
        if folder.is_dir():
            if (folder / 'thumbnail.png').is_file():
                info['thumbnail'] = str(folder / 'thumbnail.png')
            if (folder / 'tiktok-upload.txt').is_file():
                info['upload_sheet'] = str(folder / 'tiktok-upload.txt')
            break
    return info


def build_postmortem_prompt(
    *,
    profile_path: Path = channel_metrics.DEFAULT_PROFILE,
    playbook_path: Path = DEFAULT_PLAYBOOK,
    loop_dir: Path = DEFAULT_LOOP_DIR,
) -> dict:
    """Build a fresh-context lightweight Hits vs. Flops Post-Mortem analyst prompt."""
    profile = channel_metrics.load_profile(profile_path)
    report = channel_metrics.generate_report(profile)
    posts = []
    for plat, info in (report.get('platforms') or {}).items():
        for post in info.get('recent') or []:
            posts.append({
                'platform': plat,
                'title': str(post.get('title') or '').strip(),
                'views': int(post.get('views', 0)),
                'ratio': float(post.get('ratio', 0.0)),
                'duration': float(post.get('duration', 0.0) or 0.0),
                'date': str(post.get('date') or ''),
                'slug': str(post.get('slug') or ''),
                'local': _match_local_episode(post),
            })
    hits = sorted([p for p in posts if p['ratio'] >= 3.0], key=lambda p: (p['ratio'], p['views']), reverse=True)
    flops = sorted([p for p in posts if 0.0 < p['ratio'] < 0.5], key=lambda p: (p['ratio'], p['views']))

    def _fmt(item: dict) -> str:
        loc = item['local']
        extra = []
        if item['duration'] > 0:
            extra.append(f"{int(round(item['duration']))}s")
        if loc.get('style'):
            extra.append(f"style={loc['style']}")
        if loc.get('opening_hook'):
            extra.append(f"hook={loc['opening_hook']!r}")
        if loc.get('thumbnail'):
            extra.append(f"thumb=`{loc['thumbnail']}`")
        if loc.get('upload_sheet'):
            extra.append(f"sheet=`{loc['upload_sheet']}`")
        suffix = (' | ' + ' | '.join(extra)) if extra else ' | (no local files matched; analyze title/stats only)'
        return f"- [{item['platform']}] **{item['ratio']:.2f}x** ({item['views']} views) | {item['title']}{suffix}"

    lines = [
        '# Hits vs. Flops Post-Mortem Analyst (fresh context | tier: lightweight)',
        '**Isolation rule:** Inspect ONLY the real outcomes and matched local artifacts listed below. Never invent unseen frames, audio, or metrics for unmatched posts.',
        '',
        f"## Real Hits (>= 3x median): {len(hits)}",
        *([_fmt(h) for h in hits] if hits else ['- None logged yet.']),
        '',
        f"## Real Flops (< 0.5x median): {len(flops)}",
        *([_fmt(f) for f in flops] if flops else ['- None logged yet.']),
        '',
        'Compare within each platform. Group sequels and reposts before counting independent examples. '
        'Check whether the same motif also appears in misses. Flag sparse samples and missing controls.',
        '## Compare Hits vs. Flops on 5 concrete axes',
        '1. **Opening hook / title curiosity gap:** What question, taboo, or stake stops the thumb immediately in Hits vs. falls flat in Flops?',
        '2. **Frame-1 visual (when `thumb` is present):** Subject clarity, scale, brightness, and emotion on a muted phone screen.',
        '3. **Topic & series pattern:** Shared lore, sequel momentum, or familiar-vs-uncanny tension driving 3x+ multipliers.',
        '4. **Runtime & pacing:** Length differences (`61s+` vs shorter) and beat density.',
        creative_guidance.EVIDENCE,
        '5. **One concrete next experiment:** Propose one matched comparison for the next batch. Keep it optional and name the uncertainty.',
        '',
        '## Save findings into the shared playbook (required)',
        'Write a crisp Markdown summary (max 10 bullets: `Why Hits Won`, `Why Flops Died`, `Next Test`) to `work/daily-loop/postmortem.md`, then run:',
        '`studio.cmd src/daily_loop.py save-postmortem --file work/daily-loop/postmortem.md`',
        f"This updates `{playbook_path.as_posix()}` without erasing Live Channel Outcomes or Agent Lessons.",
    ]
    prompt = '\n'.join(lines) + '\n'
    loop_dir.mkdir(parents=True, exist_ok=True)
    out_file = loop_dir / 'postmortem-prompt.md'
    out_file.write_text(prompt, encoding='utf-8')
    return {'prompt': prompt, 'hits': hits, 'flops': flops, 'file': str(out_file)}


def save_postmortem_findings(markdown_text: str, *, playbook_path: Path = DEFAULT_PLAYBOOK) -> Path:
    """Persist Hits vs. Flops analysis inside POSTMORTEM markers without erasing outcomes or agent lessons."""
    body = str(markdown_text or '').strip()
    if not body:
        raise ValueError('Post-mortem markdown text cannot be empty.')
    block = '\n'.join([
        POSTMORTEM_START,
        '## Hits vs. Flops Post-Mortem (analyst)',
        f'_Updated: {_now_iso()}_',
        '',
        body,
        POSTMORTEM_END,
    ])
    playbook_path.parent.mkdir(parents=True, exist_ok=True)
    if playbook_path.is_file():
        existing = playbook_path.read_text(encoding='utf-8')
        if POSTMORTEM_START in existing and POSTMORTEM_END in existing:
            head, rest = existing.split(POSTMORTEM_START, 1)
            _, tail = rest.split(POSTMORTEM_END, 1)
            updated = head.rstrip() + '\n\n' + block + '\n' + tail.lstrip('\n')
        elif OUTCOMES_END in existing:
            head, tail = existing.split(OUTCOMES_END, 1)
            updated = head + OUTCOMES_END + '\n\n' + block + '\n' + tail.lstrip('\n')
        else:
            updated = existing.rstrip() + '\n\n' + block + '\n'
    else:
        updated = (
            '# Scroll Judge Retention Playbook\n\n'
            'Treat WIN/SWIPE as predictions. Check repeated audience results before favoring a hook or format.\n\n'
            + block + '\n'
        )
    playbook_path.write_text(updated, encoding='utf-8')
    return playbook_path


def _top_performers(report: dict, limit: int = 5) -> list[dict]:
    items = []
    for plat, info in (report.get('platforms') or {}).items():
        for post in info.get('recent') or []:
            items.append({
                'platform': plat,
                'title': post.get('title', ''),
                'views': int(post.get('views', 0)),
                'ratio': float(post.get('ratio', 0.0)),
                'tier': post.get('tier', 'NORMAL'),
                'series_format': post.get('series_format', ''),
                'date': post.get('date', ''),
            })
    items.sort(key=lambda p: (p['ratio'], p['views']), reverse=True)
    return items[:limit]


def _scan_review_slugs(review_root: Path) -> list[str]:
    if not review_root.is_dir():
        return []
    return sorted(p.name for p in review_root.iterdir() if p.is_dir())


def _scan_existing_slugs(*roots: Path) -> list[str]:
    slugs = set()
    for root in roots:
        if root.is_dir():
            for p in root.iterdir():
                if p.is_dir():
                    slugs.add(p.name)
    return sorted(slugs)


def _approved_monsters(catalog_path: Path) -> list[dict]:
    data = monsters.load_catalog(catalog_path)
    out = []
    for m in data.get('monsters') or []:
        if m.get('status') == 'approved':
            out.append({
                'slug': m.get('slug', ''),
                'name': m.get('name', ''),
                'rig': m.get('rig', ''),
                'engine': m.get('engine', ''),
            })
    return out


def prepare_daily_brief(
    *,
    channels_path: Path = channel_sync.DEFAULT_CHANNELS,
    profile_path: Path = channel_metrics.DEFAULT_PROFILE,
    history_path: Path = channel_sync.DEFAULT_HISTORY,
    monsters_path: Path = monsters.DEFAULT_CATALOG,
    review_root: Path | None = None,
    loop_dir: Path = DEFAULT_LOOP_DIR,
    skip_pull: bool = False,
    fetcher=None,
    today: str | None = None,
    previous_approved: str = '',
    experiment_level: int | None = None,
    niche: str = '',
    presets: dict | None = None,
    playbook_path: Path | None = None,
) -> dict:
    """Pull daily stats (unless skipped) and emit private brief + autonomous agent prompt files."""
    day = today or date.today().isoformat()
    rev_root = review_root if review_root is not None else (ROOT / 'review')
    if skip_pull:
        sync_summary = {'skipped': True, 'needs_setup': False, 'updated': 0, 'warnings': [], 'channels': []}
    else:
        sync_summary = channel_sync.pull_all(
            channels_path=channels_path,
            profile_path=profile_path,
            history_path=history_path,
            fetcher=fetcher,
        )

    profile_data = channel_metrics.load_profile(profile_path)
    report = channel_metrics.generate_report(profile_data)
    top = _top_performers(report, limit=5)
    streaks = [
        {'platform': plat, 'signal': info['streak_signal']}
        for plat, info in (report.get('platforms') or {}).items()
        if info.get('streak_signal')
    ]
    switches = [
        {'platform': plat, 'signals': info['switch_signals']}
        for plat, info in (report.get('platforms') or {}).items()
        if info.get('switch_signals')
    ]

    if streaks:
        directive = {
            'mode': 'streak_plus_viral_experiment',
            'summary': (
                'An active >=3x median hit streak is running. Pitch an original experiment that keeps the '
                'winning format mechanics while testing a fresh hook or visual twist inspired by recent '
                'viral TikTok, Instagram Reels, and YouTube Shorts videos.'
            ),
        }
    else:
        directive = {
            'mode': 'viral_experiment',
            'summary': (
                'No active >=3x median streak detected. Choose today\'s topic as a focused experiment '
                'grounded in recent viral videos on TikTok, Instagram Reels, and YouTube Shorts, '
                'informed by the top performers logged below.'
            ),
        }

    sched_cfg = load_schedule(loop_dir)
    active_niche = niche.strip()
    if not active_niche:
        configured = channel_sync.load_channels(channels_path).get('channels') or []
        active_niche = ', '.join(sorted({str(c.get('niche') or '').strip().lower() for c in configured if str(c.get('niche') or '').strip()}))
    active_presets = normalize_presets(sched_cfg.get('presets') if presets is None else presets)
    if active_presets['genre_primary'] != 'auto' or active_presets['genre_blend'] != 'none':
        parts = []
        if active_presets['genre_primary'] != 'auto':
            parts.append(active_presets['genre_primary'])
        elif active_niche:
            parts.append(active_niche)
        if active_presets['genre_blend'] != 'none':
            parts.append(active_presets['genre_blend'])
        if parts:
            active_niche = ', '.join(dict.fromkeys(parts))
    exp = experiment_profile(sched_cfg.get('experiment_level', 50) if experiment_level is None else experiment_level, niche=active_niche)
    vault = _approved_monsters(monsters_path)
    in_review = _scan_review_slugs(rev_root)
    completed = _scan_existing_slugs(ROOT / 'ready-to-publish', ROOT / 'published-videos') if review_root is None else []
    recent_titles = [
        str(p.get('title') or '').strip()
        for p in sorted(
            profile_data.get('posts') or [],
            key=lambda x: str(x.get('date') or ''),
            reverse=True,
        )
        if str(p.get('title') or '').strip()
    ][:5]
    brief = {
        'date': day,
        'generated_at': _now_iso(),
        'sync': sync_summary,
        'total_logged_posts': report.get('total_logged', 0),
        'directive': directive,
        'experiment': exp,
        'presets': active_presets,
        'selected_model': sched_cfg.get('omp_model', 'auto'),
        'streaks': streaks,
        'switches': switches,
        'top_performers': top,
        'recent_titles': recent_titles,
        'approved_monsters': vault,
        'existing_review_slugs': in_review,
        'completed_slugs': completed,
        'previous_approved': previous_approved.strip(),
        'max_auto_retakes': MAX_AUTO_RETAKES,
        'stop_boundary': 'review_only_never_publish',
    }

    loop_dir.mkdir(parents=True, exist_ok=True)
    json_path = loop_dir / f'brief-{day}.json'
    md_path = loop_dir / f'brief-{day}.md'
    prompt_path = loop_dir / 'agent-prompt.md'

    target_playbook = playbook_path
    if target_playbook is None:
        live = review_root is None and profile_path == channel_metrics.DEFAULT_PROFILE and loop_dir == DEFAULT_LOOP_DIR
        target_playbook = DEFAULT_PLAYBOOK if live else loop_dir / 'scroll-judge-playbook.md'
    synced_playbook = sync_playbook_outcomes(report, playbook_path=target_playbook)
    write_json(json_path, brief)
    md_path.write_text(_render_brief_md(brief), encoding='utf-8')
    prompt_path.write_text(_render_agent_prompt(brief, md_path), encoding='utf-8')
    brief['files'] = {
        'json': str(json_path),
        'markdown': str(md_path),
        'agent_prompt': str(prompt_path),
        'playbook': str(synced_playbook) if synced_playbook else '',
    }
    return brief


def _render_brief_md(brief: dict) -> str:
    exp = brief.get('experiment') or experiment_profile(50)
    lines = [
        f"# Daily Production Loop Brief ({brief['date']})",
        '',
        f"- Mode: `{brief['directive']['mode']}`",
        f"- Directive: {brief['directive']['summary']}",
        f"- Experimentation: **{exp['level']}% ({exp['band']})** - {exp['guidance']}",
        f"- Logged posts in channel profile: {brief['total_logged_posts']}",
        f"- Max auto-retakes per gate: {brief['max_auto_retakes']}",
        '- Stop boundary: `review/<slug>/` only (never auto-approve or auto-publish).',
        '',
        '## Daily Sync',
    ]
    sync = brief['sync']
    if sync.get('skipped'):
        lines.append('- Pull skipped (`--skip-pull`).')
    elif sync.get('needs_setup'):
        lines.append('- Needs private channel setup: run `studio.cmd src/channel_sync.py setup`.')
    else:
        lines.append(f"- Updated: {sync.get('updated', 0)} post(s), skipped: {sync.get('skipped', 0)}.")
        for w in sync.get('warnings') or []:
            lines.append(f"- Warning: {w}")

    lines.extend(['', '## Active Streaks'])
    if brief['streaks']:
        for s in brief['streaks']:
            lines.append(f"- [{s['platform']}] {s['signal']}")
    else:
        lines.append('- None.')

    lines.extend(['', '## Top Performers'])
    if brief['top_performers']:
        for p in brief['top_performers']:
            lines.append(
                f"- [{p['platform']}] `{p['tier']}` {p['ratio']:.2f}x ({p['views']} views) "
                f"| `{p['series_format']}` | {p['title']}"
            )
    else:
        lines.append('- No posts logged yet. Base today\'s experiment on recent viral TikTok/Reels/Shorts research.')

    if brief.get('recent_titles'):
        lines.extend(['', '## Recent Published Openers (do NOT repeat back-to-back)'])
        lines.extend(f'- {t}' for t in brief['recent_titles'])

    lines.extend(['', '## Approved Monster Vault (reuse ONLY if it genuinely fits the story)'])
    if brief['approved_monsters']:
        lines.append('- Do not recycle the same recurring creature into unrelated concepts; create a fresh rigged asset or human cast when the story calls for something new.')
        for m in brief['approved_monsters']:
            lines.append(f"- `{m['slug']}` ({m['name']}, rig={m['rig']}, engine={m['engine']})")
    else:
        lines.append('- None approved in Monster Vault yet. Source/validate a rigged model before animating.')

    lines.extend(['', '## Already In `review/` (avoid duplicates)'])
    if brief['existing_review_slugs']:
        lines.extend(f'- `{s}`' for s in brief['existing_review_slugs'])
    else:
        lines.append('- None.')

    lines.extend(['', '## Already Approved / Published (avoid duplicates)'])
    if brief.get('completed_slugs'):
        lines.extend(f'- `{s}`' for s in brief['completed_slugs'])
    else:
        lines.append('- None.')

    p = normalize_presets(brief.get('presets'))
    genre_label = format_genre_blend(p)
    lines.extend([
        '',
        '## Automation Presets',
        f"- Style: `{p['style']}` | Renderer: `{p['renderer']}` | Opening: `{p['opening_policy']}` | Format: `{p['format']}` | Aspect: `{p['aspect']}` | Assets: `{p['monster_mode']}`",
        f"- Voice engine: `{p['voice_source']}` | Voice profile: `{p['voice']}` | Cast: `{p['cast_mode']}` | FX: `{p['voice_fx']}` | Mix: `{p['audio_mix']}`",
    ])
    if genre_label:
        lines.append(f'- Genre Blend: `{genre_label}`')
    if p['direction_note']:
        lines.append(f"- Direction note: {p['direction_note']}")
    if p['idea_seed']:
        lines.extend(['', '## Creator Idea & Notes (Priority Seed)', p['idea_seed']])
    if p['world_note']:
        lines.extend(['', '## World it is based on', p['world_note']])
    if p['creature_note']:
        lines.extend(['', '## Creatures, monsters and villains', p['creature_note']])
    if p['recurring_cast'] == 'on':
        cast_info = _load_recurring_cast_summary()
        lines.extend(['', '## Recurring R6 Cast & Background NPCs'])
        if cast_info['cast']:
            for member in cast_info['cast']:
                role_txt = f" ({member['role']})" if member['role'] else ''
                lines.append(f"- **{member['name']}**{role_txt}")
        else:
            lines.append('- Use the local stylized Roblox R6 cast in `src/productions/recurring_cast.py` (`work/cast/recurring_cast.blend`).')
        if cast_info['npcs']:
            lines.append(f"- Background NPCs (`build_npc` / `build_crowd`): {', '.join(cast_info['npcs'])}")
        lines.append('- Source module: `src/productions/recurring_cast.py` (`build_character`, `set_expression`, `build_npc`, `build_crowd`).')
    return '\n'.join(lines) + '\n'


def _render_agent_prompt(brief: dict, md_path: Path) -> str:
    """One page. The pipeline hands out each stage's brief when that stage starts."""
    import pipeline
    p = normalize_presets(brief.get('presets'))
    exp = brief.get('experiment') or experiment_profile(50)
    lane = pipeline.pick_lane(p)
    hits = '; '.join(f"{x['title']} ({x['views']:,} views, {x['ratio']:.1f}x median)" for x in brief['top_performers'][:3])
    lines = [
        f"# Make one video ({brief['date']})",
        '',
        f'Lane: **{pipeline.story.lane(lane)["name"]}** (`{lane}`).',
    ]
    genre = format_genre_blend(p)
    if genre:
        lines.append(f'Genre: {genre}.')
    if p['idea_seed']:
        lines += ['', '## The creator\'s idea (start here, keep its premise and turn)', p['idea_seed'], '']
    if p['world_note']:
        lines += ['', '## The world it is based on', p['world_note'], '']
    if p['creature_note']:
        lines += ['', '## Creatures, monsters and villains to use', p['creature_note'], '']
    if p['references']:
        lines += ['', f"The creator sent {len(p['references'])} picture(s). The stage briefs say which to open.", '']
    if p['world_note'] or p['creature_note'] or p['references']:
        lines += [pipeline.story.GRANTED, '']
    lines += [
        f"Channel facts: {hits or 'no results logged yet'}.",
        f"Recent titles to stay away from: {', '.join(brief['recent_titles']) or 'none'}.",
        f"Risk: {exp['level']}% ({exp['band']}). {exp['guidance']}",
        *([f"Just approved: {brief['previous_approved']}. Make something clearly different."] if brief.get('previous_approved') else []),
        '',
        '## How to run',
        '1. If `.data-git/` exists, run `studio.cmd src/data_sync.py sync`.',
        f'2. `studio.cmd src/pipeline.py start SLUG --title "Two To Four Words" --lane {lane}` (pick a short slug). It prints the first brief.',
        '3. Do what the brief says, then `studio.cmd src/pipeline.py done SLUG`. It tests the work and either moves on or names what to fix.',
        '4. `studio.cmd src/pipeline.py next SLUG` prints the next brief. Repeat until it says FINISHED or STUCK.',
        '5. Sync again. Reply with the review path, the minutes each stage took, and anything a viewer would notice.',
        '',
        'The briefs are complete. Do not read other workflow documents, old episodes or skills unless a brief names them.',
        'An unfinished run comes first: check `studio.cmd src/pipeline.py status`.',
        'Stop at `review/`. Never approve or publish.',
    ]
    if p['style'] in ('analog', 'lowpoly') or p['renderer'] == 'three':
        lines += ['', f"The creator locked style `{p['style']}` and renderer `{p['renderer']}`. The shared kit films Roblox-style Blender scenes only. "
                  'Build this one by hand from `templates/production.md` after the voice stage, and expect it to take hours.']
    try:
        disabled = review_skills.disabled_skill_ids()
    except Exception:
        disabled = ()
    if disabled:
        lines += ['', f"Disabled skills (do not use): {', '.join(disabled)}."]
    lines += ['', f'Full channel numbers, only if you need them: `{md_path.as_posix()}`.']
    return '\n'.join(lines) + '\n'


def run_quality_gate(
    *,
    episode_id: str,
    monster_slug: str = '',
    frames_dir: Path | None = None,
    telemetry_path: Path | None = None,
    video_path: Path | None = None,
    require_video: bool = False,
    require_release: bool = False,
    model_stills: list[Path] | None = None,
    monsters_path: Path = monsters.DEFAULT_CATALOG,
    out_path: Path | None = None,
    loop_dir: Path | None = None,
    metrics_path: Path | None = None,
) -> dict:
    """Run deterministic script, model/rig, motion, and final-cut QA gates for an episode."""
    ep = stories.get_episode(episode_id)
    checks: dict[str, dict] = {}
    blockers: list[str] = []

    # 1. Script & pacing gate
    try:
        labels, word_count = check.check_script(ep)
        pacing = check.check_pacing(ep)
        prose = check.check_prose(ep)
        checks['script'] = {
            'ok': True,
            'word_count': word_count,
            'caption_count': len(labels),
            'pacing': pacing,
            'prose': prose,
        }
    except Exception as exc:
        checks['script'] = {'ok': False, 'error': str(exc)}
        blockers.append(f'script: {exc}')

    # 2. Model & rig gate
    model_errors: list[str] = []
    scene_path = ROOT / ep.scene_module
    scene_ok = scene_path.is_file()
    if not scene_ok:
        model_errors.append(f'Missing scene module: {ep.scene_module}')
    monster_info = None
    if monster_slug:
        vault = monsters.load_catalog(monsters_path).get('monsters') or []
        match = next((m for m in vault if m.get('slug') == monster_slug), None)
        if not match:
            model_errors.append(f'Monster slug {monster_slug!r} not found in Monster Vault.')
        elif match.get('status') != 'approved':
            model_errors.append(f"Monster {monster_slug!r} status is {match.get('status')!r}, expected 'approved'.")
        else:
            monster_info = {'slug': match['slug'], 'rig': match.get('rig', ''), 'engine': match.get('engine', '')}
    still_reports: list[dict] = []
    if model_stills:
        for sp in model_stills:
            s_path = Path(sp)
            if not s_path.is_file():
                model_errors.append(f'Missing model still: {s_path}')
                continue
            s_rep = motion_qa.analyze_silhouette(s_path)
            still_reports.append(s_rep)
            if not s_rep['ok']:
                details = '; '.join(f"{f['kind']} ({f['detail']})" for f in s_rep['findings'] if f['severity'] == 'error')
                model_errors.append(f'Unreadable model still {s_path.name}: {details}')
    checks['model'] = {
        'ok': len(model_errors) == 0,
        'scene_module': ep.scene_module,
        'scene_exists': scene_ok,
        'monster': monster_info,
        'stills': still_reports,
        'errors': model_errors,
    }
    blockers.extend(f'model: {e}' for e in model_errors)

    # 3. Animation / motion QA gate
    motion_res: dict = {'ok': True, 'skipped': True}
    if telemetry_path is not None or frames_dir is not None:
        motion_res = {'ok': True, 'skipped': False}
        if telemetry_path is not None:
            data = json.loads(telemetry_path.read_text(encoding='utf-8'))
            t_rep = motion_qa.analyze_telemetry(data)
            motion_res['telemetry'] = t_rep
            if not t_rep['ok']:
                motion_res['ok'] = False
                blockers.append(f"motion_telemetry: {t_rep['error_count']} error(s)")
        if frames_dir is not None:
            f_rep = motion_qa.analyze_frames(frames_dir)
            motion_res['frames'] = f_rep
            if not f_rep['ok']:
                motion_res['ok'] = False
                blockers.append(f"motion_frames: {f_rep.get('error_count', 1)} error(s)")
    checks['motion'] = motion_res

    # 4. Final cut video gate
    target_video = video_path
    if target_video is None:
        candidate = stories.review_dir(ep.id) / 'TikTok.mp4'
        if candidate.is_file():
            target_video = candidate

    if target_video is None or not target_video.is_file():
        if require_video:
            checks['video'] = {'ok': False, 'error': 'Final cut video not found.'}
            blockers.append('video: missing final cut MP4')
        else:
            checks['video'] = {'ok': True, 'skipped': True}
    else:
        v_rep = video_review.review_video(target_video)
        v_errors = []
        media = v_rep['media']
        aud = v_rep['audio']
        vis = v_rep['visual_summary']
        if media['duration_sec'] <= 0:
            v_errors.append('Zero video duration')
        if not media['audio_stream']:
            v_errors.append('Missing audio stream')
        if 'silent' in (aud.get('flags') or []):
            v_errors.append('Silent audio track')
        if any(str(f).startswith('audio_clipping_risk') for f in (aud.get('flags') or [])):
            v_errors.append('Audio clipping detected (max_volume >= -0.5 dB)')
        too_dark_ts = vis.get('too_dark_timestamps') or []
        if any(float(t) <= 0.5 for t in too_dark_ts):
            v_errors.append('Frame 1 (0.0s) is too dark - brighten foreground face/subject for scroll-stop')
        if len(too_dark_ts) > max(2, int(vis.get('samples', 1) * 0.2)):
            v_errors.append(f"Excessive dark frames: {too_dark_ts[:5]}")
        if vis.get('frozen_runs'):
            long_frozen = [r for r in vis['frozen_runs'] if (r[1] - r[0]) > 3.0]
            if long_frozen:
                v_errors.append(f'Long frozen stretches (>3s): {long_frozen}')
        checks['video'] = {
            'ok': len(v_errors) == 0,
            'path': str(target_video),
            'media': media,
            'audio_flags': aud.get('flags') or [],
            'errors': v_errors,
            'report_dir': v_rep['out_dir'],
            'lighting_sheet': v_rep.get('lighting_sheet'),
        }
        blockers.extend(f'video: {e}' for e in v_errors)

    # A cut whose ten-second scene failed or went stale cannot pass, whatever the full film scores.
    import scene_gate
    scene = scene_gate.evaluate(ep)
    checks['scene_gate'] = {'ok': scene['ok'] or scene['state'] == 'missing', 'state': scene['state'], 'reason': scene['reason']}
    if scene['state'] == 'missing':
        checks['scene_gate']['skipped'] = True
    elif not scene['ok']:
        blockers.append(f"scene_gate: {scene['reason']}")

    # 5. Release package gate (covers + upload sheet + researched TikTok sound)
    rev_dir = video_path.parent if video_path is not None else stories.review_dir(ep.id)
    release_errors: list[str] = []
    release_files: dict[str, bool] = {}
    if require_release or rev_dir.is_dir():
        for fname in ('thumbnail.png', 'thumbnail-grid-check.png', 'tiktok-upload.txt', 'upload-package.json'):
            exists = (rev_dir / fname).is_file()
            release_files[fname] = exists
            if not exists:
                release_errors.append(f'Missing {fname}')
        pkg_path = rev_dir / 'upload-package.json'
        if pkg_path.is_file() and not getattr(ep, 'music_in_tiktok', False):
            try:
                pkg = json.loads(pkg_path.read_text(encoding='utf-8'))
                hint = str(((pkg.get('tiktok') or {}).get('sound_search_hint') or '')).strip()
                if not hint:
                    release_errors.append('upload-package.json missing tiktok.sound_search_hint')
            except (OSError, json.JSONDecodeError) as exc:
                release_errors.append(f'Invalid upload-package.json: {exc}')
        checks['release'] = {
            'ok': len(release_errors) == 0,
            'required': require_release,
            'dir': str(rev_dir),
            'files': release_files,
            'errors': release_errors,
        }
        if require_release:
            blockers.extend(f'release: {e}' for e in release_errors)
    else:
        checks['release'] = {'ok': True, 'skipped': True}

    ok = len(blockers) == 0
    active_loop_dir = loop_dir if loop_dir is not None else DEFAULT_LOOP_DIR
    st = load_pipeline_state(ep.slug, active_loop_dir)
    retake_counts = dict(st.get('retake_counts') or {})
    now = _now_iso()
    for gate_name, stage_key in (
        ('script', None),
        ('model', 'model'),
        ('motion', 'motion'),
        ('video', 'render'),
        ('release', 'release'),
    ):
        if gate_name == 'release' and not require_release:
            continue
        chk = checks.get(gate_name) or {}
        if chk.get('skipped'):
            continue
        if chk.get('ok'):
            if stage_key:
                st['stages'][stage_key] = {'status': 'done', 'note': 'gate pass', 'updated_at': now}
        else:
            # A file nobody has made yet is the next job, not a failed attempt at it.
            missing_only = gate_name == 'release' and all(str(e).startswith('Missing ') for e in chk.get('errors') or [''])
            retake_counts[gate_name] = int(retake_counts.get(gate_name, 0)) + (not missing_only)
            if stage_key:
                st['stages'][stage_key] = {'status': 'failed', 'note': f"attempt {retake_counts[gate_name]}", 'updated_at': now}

    blocked_stages = [k for k, cnt in retake_counts.items() if cnt > MAX_AUTO_RETAKES and not (checks.get(k) or {}).get('ok')]
    circuit_breaker = bool(blocked_stages)
    st['retake_counts'] = retake_counts
    st['circuit_breaker'] = circuit_breaker
    st['blocked_stages'] = blocked_stages
    st['updated_at'] = now
    escalation_file = ''
    if circuit_breaker:
        esc_path = active_loop_dir / f'escalation-{ep.slug}.md'
        esc_path.parent.mkdir(parents=True, exist_ok=True)
        esc_lines = [
            f'# Human Escalation Card: {ep.slug}',
            f'- Checked: {now}',
            f"- Circuit breaker tripped after >{MAX_AUTO_RETAKES} failed attempts on: {', '.join(blocked_stages)}",
            '- Blockers:',
            *[f'  - {b}' for b in blockers[:8]],
            '- Next step: inspect contact sheets / `loop-qa.json`, fix manually or adjust prompt, then reset `retake_counts`.',
        ]
        esc_path.write_text('\n'.join(esc_lines) + '\n', encoding='utf-8')
        escalation_file = str(esc_path)
    if loop_dir is not None or out_path is None:
        write_json(active_loop_dir / f'state-{ep.slug}.json', st)

    result = {
        'checked_at': now,
        'episode_id': ep.id,
        'slug': ep.slug,
        'ok': ok,
        'checks': checks,
        'blockers': blockers,
        'retake_counts': retake_counts,
        'circuit_breaker': circuit_breaker,
        'blocked_stages': blocked_stages,
        'escalation_file': escalation_file,
        'retake_recommended': not ok and not circuit_breaker,
        'max_auto_retakes': MAX_AUTO_RETAKES,
    }
    save_to = out_path if out_path is not None else (stories.review_dir(ep.id) / 'loop-qa.json')
    write_json(save_to, result)
    result['saved_to'] = str(save_to)
    if loop_dir is None and out_path is None:
        _emit_hb(
            'OMP',
            'render_critic' if require_release else 'gate',
            'blocked' if circuit_breaker else ('done' if ok else 'waiting'),
            episode=ep.id,
            note=f"circuit breaker: {','.join(blocked_stages)}" if circuit_breaker else ('QA pass' if ok else f'{len(blockers)} blocker(s)'),
        )
    if metrics_path is not None or (loop_dir is None and out_path is None):
        sched = load_schedule(active_loop_dir)
        _log_metric({
            'timestamp': now,
            'episode_id': ep.id,
            'slug': ep.slug,
            'model': sched.get('omp_model', 'auto'),
            'thinking': sched.get('omp_thinking', 'medium'),
            'ok': ok,
            'circuit_breaker': circuit_breaker,
            'retake_counts': retake_counts,
            'blocker_count': len(blockers),
        }, metrics_path=metrics_path)
    return result


def schedule_command(
    time_hhmm: str = '08:00',
    agent_cmd: str = '',
    *,
    apply: bool = False,
    disable: bool = False,
    loop_dir: Path = DEFAULT_LOOP_DIR,
) -> dict:
    """Build, register, or pause a daily Windows Task Scheduler job and persist state locally."""
    task_name = 'Studio-DailyLoop'
    saved = load_schedule(loop_dir)
    time_val = (time_hhmm or saved.get('time') or '08:00').strip()
    cmd_val = agent_cmd if agent_cmd is not None else saved.get('agent_cmd', '')
    studio_cmd = str((ROOT / 'studio.cmd').resolve())
    action = f'cmd /c ""{studio_cmd}" src/daily_loop.py prepare"'
    if cmd_val.strip():
        action = f'cmd /c ""{studio_cmd}" src/daily_loop.py prepare && {cmd_val.strip()}"'
    cmd = ['schtasks', '/Create', '/F', '/SC', 'DAILY', '/TN', task_name, '/TR', action, '/ST', time_val]
    applied = False
    if disable:
        subprocess.run(['schtasks', '/Delete', '/TN', task_name, '/F'], check=False, capture_output=True)
        saved.update({'enabled': False, 'time': time_val, 'agent_cmd': cmd_val.strip()})
        save_schedule(saved, loop_dir)
    elif apply:
        subprocess.run(cmd, check=True)
        applied = True
        saved.update({'enabled': True, 'time': time_val, 'agent_cmd': cmd_val.strip()})
        save_schedule(saved, loop_dir)
    return {
        'task_name': task_name,
        'enabled': bool(saved.get('enabled', False)),
        'time': time_val,
        'agent_cmd': cmd_val.strip(),
        'last_run_at': saved.get('last_run_at', ''),
        'last_run_status': saved.get('last_run_status', ''),
        'auto_next_on_approve': bool(saved.get('auto_next_on_approve', False)),
        'omp_runner': saved.get('omp_runner', 'omp'),
        't3_team': saved.get('t3_team', {}),
        'omp_model': saved.get('omp_model', 'auto'),
        'omp_thinking': saved.get('omp_thinking', 'medium'),
        'experiment_level': experiment_profile(saved.get('experiment_level', 50))['level'],
        'presets': normalize_presets(saved.get('presets')),
        'used_notes': saved.get('used_notes') or [],
        'schtasks_command': subprocess.list2cmdline(cmd),
        'applied': applied,
        'slash_schedule_prompt': (
            f'Every day at {time_val}, run `studio.cmd src/daily_loop.py prepare`, read '
            '`work/daily-loop/agent-prompt.md`, and execute `.agents/skills/daily-autonomous-loop/SKILL.md` '
            'stopping at `review/<slug>/`.'
        ),
    }


def _print_status(loop_dir: Path, channels_path: Path, history_path: Path) -> None:
    channels = channel_sync.load_channels(channels_path).get('channels') or []
    print(f'Configured private channels: {len(channels)} ({channels_path})')
    if history_path.exists():
        lines = [ln for ln in history_path.read_text(encoding='utf-8').splitlines() if ln.strip()]
        if lines:
            last = json.loads(lines[-1])
            print(f"Last sync: {last.get('timestamp')} | updated={last.get('updated', 0)} | warnings={len(last.get('warnings') or [])}")
    else:
        print('Last sync: never')
    briefs = sorted(loop_dir.glob('brief-*.json')) if loop_dir.is_dir() else []
    if briefs:
        latest = json.loads(briefs[-1].read_text(encoding='utf-8'))
        print(f"Latest brief: {briefs[-1].name} | mode={latest['directive']['mode']} | top={len(latest.get('top_performers') or [])}")
    else:
        print('Latest brief: none')


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command')

    p_prep = sub.add_parser('prepare', help='Pull daily stats and generate today\'s private loop brief + agent prompt')
    p_prep.add_argument('--skip-pull', action='store_true', help='Reuse existing channel-profile.json without network fetch')
    p_prep.add_argument('--json', action='store_true', dest='as_json')

    p_gate = sub.add_parser('gate', help='Run deterministic script, model/rig, motion, and video QA gates')
    p_gate.add_argument('--episode', required=True, help='Episode ID in src/productions/catalog.py')
    p_gate.add_argument('--monster', default='', help='Optional Monster Vault slug to enforce approved status')
    p_gate.add_argument('--frames-dir', type=Path, default=None, help='Preview frames folder for motion_qa')
    p_gate.add_argument('--telemetry', type=Path, default=None, help='Motion telemetry JSON for motion_qa')
    p_gate.add_argument('--video', type=Path, default=None, help='Rendered MP4 to inspect')
    p_gate.add_argument('--require-video', action='store_true', help='Fail if no rendered MP4 is present')
    p_gate.add_argument('--require-release', action='store_true', help='Fail if thumbnails or upload package assets are missing')
    p_gate.add_argument('--model-still', type=Path, action='append', default=[], dest='model_stills', help='Optional model turnaround / Frame-1 PNG for Sobel silhouette QA')
    p_gate.add_argument('--out', type=Path, default=None, help='Override output loop-qa.json path')

    sub.add_parser('status', help='Show private channel sync and daily brief status')

    p_resume = sub.add_parser('resume', help='Show resumable checkpoint state for an episode slug')
    p_resume.add_argument('--slug', required=True, help='Episode slug')
    p_resume.add_argument('--json', action='store_true', dest='as_json')

    p_pm = sub.add_parser('postmortem', help='Generate fresh-context Hits vs. Flops Post-Mortem analyst prompt')
    p_pm.add_argument('--json', action='store_true', dest='as_json')

    p_spm = sub.add_parser('save-postmortem', help='Save Hits vs. Flops Post-Mortem findings into scroll-judge-playbook.md')
    p_spm.add_argument('--file', type=Path, default=None, dest='pm_file', help='Markdown file containing findings')
    p_spm.add_argument('--text', default='', dest='pm_text', help='Inline markdown text')

    p_sched = sub.add_parser('schedule', help='Show or register daily Windows Task Scheduler trigger')
    p_sched.add_argument('--time', default='08:00', dest='time_hhmm', help='Daily start time HH:MM (24h)')
    p_sched.add_argument('--agent-cmd', default='', help='Optional headless agent CLI command to chain after prepare')
    p_sched.add_argument('--apply', action='store_true', help='Actually create the Windows Task Scheduler job')
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    cmd = args.command or 'status'

    if cmd == 'prepare':
        brief = prepare_daily_brief(skip_pull=args.skip_pull)
        _emit_hb('OMP', 'research_radar', 'waiting', note=f"Prepared brief {brief['date']}. Evidence review pending.")
        if args.as_json:
            print(json.dumps(brief, indent=2))
        else:
            print(f"Prepared daily brief ({brief['date']}): {brief['files']['markdown']}")
            print(f"Agent prompt: {brief['files']['agent_prompt']}")
            print(f"Mode: {brief['directive']['mode']}")
            for w in brief['sync'].get('warnings') or []:
                print(f'Warning: {w}')
        return 0
    if cmd == 'gate':
        res = run_quality_gate(
            episode_id=args.episode,
            monster_slug=args.monster,
            frames_dir=args.frames_dir,
            telemetry_path=args.telemetry,
            video_path=args.video,
            require_video=args.require_video,
            require_release=args.require_release,
            model_stills=args.model_stills or None,
            out_path=args.out,
        )
        print(f"GATE [{res['episode_id']}]: {'PASS' if res['ok'] else 'FAIL'} -> {res['saved_to']}")
        for b in res['blockers']:
            print(f'  BLOCKER: {b}')
        return 0 if res['ok'] else 1
    if cmd == 'resume':
        st = load_pipeline_state(args.slug)
        if args.as_json:
            print(json.dumps(st, indent=2))
        else:
            print(f"Pipeline state for {st['slug']} (circuit_breaker={st['circuit_breaker']}):")
            for stage in PIPELINE_STAGES:
                info = st['stages'][stage]
                print(f"  {stage:14} {info['status']:8} {info.get('note', '')}")
            if st['retake_counts']:
                print(f"Retake counts: {st['retake_counts']}")
        return 0
    if cmd == 'postmortem':
        res = build_postmortem_prompt()
        if args.as_json:
            print(json.dumps(res, indent=2))
        else:
            print(f"Post-mortem prompt saved: {res['file']} (hits={len(res['hits'])}, flops={len(res['flops'])})")
            print(res['prompt'])
        return 0
    if cmd == 'save-postmortem':
        content = args.pm_file.read_text(encoding='utf-8') if args.pm_file else args.pm_text
        saved = save_postmortem_findings(content)
        print(f'Saved Hits vs. Flops post-mortem -> {saved}')
        return 0
    if cmd == 'status':
        _print_status(DEFAULT_LOOP_DIR, channel_sync.DEFAULT_CHANNELS, channel_sync.DEFAULT_HISTORY)
        return 0
    if cmd == 'schedule':
        info = schedule_command(args.time_hhmm, args.agent_cmd, apply=args.apply)
        print(f"Task: {info['task_name']} at {info['time']} ({'registered' if info['applied'] else 'preview only'})")
        print(f"Windows command:\n  {info['schtasks_command']}")
        print(f"\nAntigravity /schedule prompt:\n  {info['slash_schedule_prompt']}")
        return 0
    return 1


if __name__ == '__main__':
    raise SystemExit(main())

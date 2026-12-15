"""Local human-in-the-loop dailies, script, and thumbnail review gate (127.0.0.1)."""
import argparse
from datetime import datetime, timezone
import hashlib
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import mimetypes
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import threading
import time
import urllib.error
from urllib.parse import unquote
import urllib.request
import webbrowser

import check
import publish
import stories

NOTES_DIR = Path('work/review-notes')
SCRAPPED_DIR = Path('work/scrapped')
RESEARCH_DIR = Path('studio/Roblox Studio/research')
PITCHES_FILE = Path('work/pitch-options.json')
HANDOFF_FILE = Path('work/script-handoff.json')
REVIEW_BLOCK_START = '<!-- REVIEW_NOTES_START -->'
REVIEW_BLOCK_END = '<!-- REVIEW_NOTES_END -->'
_STATE_LOCK = threading.Lock()
_INITIAL_EPISODES_OBJ = stories.EPISODES


def _compute_app_fingerprint() -> str:
    h = hashlib.sha256()
    root = Path(__file__).resolve().parent
    for name in ('review_app.py', 'publish.py', 'stories.py'):
        target = root / name
        if target.is_file():
            h.update(target.read_bytes())
    return h.hexdigest()[:16]


APP_FINGERPRINT = _compute_app_fingerprint()


def _maybe_reload_catalog() -> None:
    if stories.EPISODES is _INITIAL_EPISODES_OBJ:
        stories.reload_episodes()


def _bucket_root(bucket: str) -> Path:
    dir_fn = {'review': stories.review_dir, 'ready-to-publish': stories.publish_dir, 'published-videos': stories.published_dir}[bucket]
    if stories.EPISODES:
        return dir_fn(next(iter(stories.EPISODES))).parent
    return Path(bucket)

_BANNED_FILLER = (
    'delve', 'tapestry', 'vibrant', 'symphony', 'realm', 'testament',
    'pivotal', 'unwavering', 'seamless', 'meticulous', 'whispered promise',
    'silent sentinel', 'sentinel', 'echoing void',
)
_CURLY_QUOTES = re.compile(r'[\u2018\u2019\u201c\u201d]')
_DASHES = re.compile(r'[\u2014\u2013]|--| - ')
_FILLER_RE = re.compile(r'\b(?:' + '|'.join(re.escape(w) for w in _BANNED_FILLER) + r')\b', re.I)
_TRAILING_ING_RE = re.compile(r',\s+[a-z]{3,}ing\b')
_RANGE_RE = re.compile(r'^bytes=(\d*)-(\d*)$')

_MIME_TYPES = {
    '.mp4': 'video/mp4',
    '.png': 'image/png',
    '.jpg': 'image/jpeg',
    '.jpeg': 'image/jpeg',
    '.txt': 'text/plain; charset=utf-8',
    '.json': 'application/json; charset=utf-8',
}


def _now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace('+00:00', 'Z')


def script_sha256(script) -> str:
    payload = json.dumps([[round(float(start), 3), text] for start, text in script],
                         ensure_ascii=True, separators=(',', ':')).encode('utf-8')
    return hashlib.sha256(payload).hexdigest()


def unslop_lint(script) -> list[dict]:
    """Return cue-indexed prose issues matching /unslop rules."""
    issues = []
    for idx, (start, text) in enumerate(script):
        sec = round(float(start), 2)
        if _DASHES.search(text):
            issues.append({'cue_index': idx, 'time': sec, 'severity': 'error',
                           'rule': 'no_dashes', 'message': 'Remove em, en, or spaced hyphen dashes.'})
        if _CURLY_QUOTES.search(text):
            issues.append({'cue_index': idx, 'time': sec, 'severity': 'error',
                           'rule': 'straight_quotes', 'message': 'Replace curly quotes with straight ASCII quotes.'})
        filler = _FILLER_RE.search(text)
        if filler:
            issues.append({'cue_index': idx, 'time': sec, 'severity': 'error',
                           'rule': 'ai_filler', 'message': f'Cut AI filler phrase: {filler.group(0)!r}.'})
        ing = _TRAILING_ING_RE.search(text)
        if ing:
            issues.append({'cue_index': idx, 'time': sec, 'severity': 'warning',
                           'rule': 'trailing_ing', 'message': f'Check trailing -ing clause ({ing.group(0).strip()}).'})
    return issues


def _note_file(slug: str) -> Path:
    return NOTES_DIR / f'{slug}.json'


def _load_notes(slug: str) -> list[dict]:
    path = _note_file(slug)
    if not path.exists():
        return []
    data = json.loads(path.read_text(encoding='utf-8'))
    return data if isinstance(data, list) else []


def _mirror_notes_to_vault(slug: str, notes: list[dict]) -> None:
    md_path = publish._note_path_for_slug(slug)
    if not md_path.exists():
        return
    lines = ['## Review notes', '', REVIEW_BLOCK_START]
    if not notes:
        lines.append('- No logged edit notes.')
    else:
        for note in notes:
            mark = 'x' if note.get('status') == 'resolved' else ' '
            kind = note.get('kind', 'review').upper()
            anchor = note.get('anchor', 'General')
            lines.append(f"- [{mark}] [{kind}] ({anchor}) {note.get('text', '')}")
    lines.append(REVIEW_BLOCK_END)
    block = '\n'.join(lines)

    raw = md_path.read_text(encoding='utf-8')
    pattern = re.compile(r'(?:## Review notes\s*\n+)?' + re.escape(REVIEW_BLOCK_START) + r'.*?' + re.escape(REVIEW_BLOCK_END), re.S)
    if pattern.search(raw):
        updated = pattern.sub(block, raw)
    else:
        updated = raw.rstrip() + '\n\n' + block + '\n'
    md_path.write_text(updated, encoding='utf-8')


def _save_notes(slug: str, notes: list[dict]) -> None:
    NOTES_DIR.mkdir(parents=True, exist_ok=True)
    _note_file(slug).write_text(json.dumps(notes, indent=2) + '\n', encoding='utf-8')
    _mirror_notes_to_vault(slug, notes)


def _append_note(slug: str, kind: str, anchor: str, text: str, *, cue_index=None, seconds=None) -> dict:
    notes = _load_notes(slug)
    entry = {
        'id': hashlib.sha1(f'{_now_iso()}-{len(notes)}-{text}'.encode('utf-8')).hexdigest()[:10],
        'kind': kind,
        'anchor': anchor,
        'cue_index': cue_index,
        'seconds': seconds,
        'text': text.strip(),
        'status': 'open',
        'created_at': _now_iso(),
    }
    notes.append(entry)
    _save_notes(slug, notes)
    return entry


def _read_vault_frontmatter(slug: str) -> dict[str, str]:
    md_path = publish._note_path_for_slug(slug)
    if not md_path.exists():
        return {}
    fm, _ = publish._parse_frontmatter(md_path.read_text(encoding='utf-8'))
    return fm


def _media_url(bucket: str, slug: str, filename: str) -> str:
    return f'/media/{bucket}/{slug}/{filename}'


def _collect_bucket_files(folder: Path, bucket: str, slug: str) -> dict:
    if not folder.exists():
        return {}
    out = {}
    for name in ('TikTok.mp4', 'Scored.mp4', 'storyboard.jpg', 'thumbnail.png', 'tiktok-upload.txt'):
        path = folder / name
        if path.is_file():
            key = name.split('.')[0].lower().replace('-', '_')
            out[key] = {'name': name, 'url': _media_url(bucket, slug, name), 'size': path.stat().st_size}
    upload_txt = folder / 'tiktok-upload.txt'
    if upload_txt.is_file():
        out['upload_text'] = upload_txt.read_text(encoding='utf-8')
    if 'tiktok' not in out and 'scored' not in out:
        extra_mp4 = sorted(p for p in folder.glob('*.mp4') if p.is_file())
        if extra_mp4:
            mp4 = extra_mp4[0]
            out['tiktok'] = {'name': mp4.name, 'url': _media_url(bucket, slug, mp4.name), 'size': mp4.stat().st_size}
    return out


def _verify_manifest_hashes(folder: Path, manifest: dict | None) -> tuple[bool, list[str]]:
    if not manifest:
        return False, ['Missing manifest.json']
    bad = []
    for name, info in manifest.get('files', {}).items():
        target = folder / name
        if not target.is_file():
            bad.append(f'Missing {name}')
            continue
        expected = info.get('sha256')
        if expected and publish._sha256(target) != expected:
            bad.append(f'SHA-256 mismatch: {name}')
    return len(bad) == 0, bad


def _episode_payload(ep) -> dict:
    fm = _read_vault_frontmatter(ep.slug)
    cur_sha = script_sha256(ep.script)
    raw_script_status = fm.get('script_status', 'wfa')
    recorded_sha = fm.get('script_sha256', '')
    script_stale = raw_script_status == 'approved' and bool(recorded_sha) and recorded_sha != cur_sha
    script_status = 'wfa' if script_stale else raw_script_status

    labels, word_count, check_error = [], 0, ''
    try:
        labels, word_count = check.check_script(ep)
        check_ok = True
    except Exception as exc:
        check_ok = False
        check_error = str(exc)

    audio_ok, audio_error = False, ''
    aud_dir = stories.audio_dir(ep.id)
    if (aud_dir / 'captions.json').is_file() and (aud_dir / 'clean.wav').is_file():
        if check_ok:
            try:
                check.check_audio(ep, labels)
                audio_ok = True
            except Exception as exc:
                audio_error = str(exc)
        else:
            audio_error = 'Fix script check first.'
    else:
        audio_error = 'Audio not generated yet.'

    issues = unslop_lint(ep.script)
    rev_dir = stories.review_dir(ep.id)
    pub_dir = stories.publish_dir(ep.id)
    done_dir = stories.published_dir(ep.id)
    rev_manifest = publish._read_manifest(rev_dir)
    pub_manifest = publish._read_manifest(pub_dir)
    done_manifest = publish._read_manifest(done_dir)
    stale_sources = publish._is_stale(ep, rev_manifest) if rev_manifest else []
    rev_files = _collect_bucket_files(rev_dir, 'review', ep.slug)
    pub_files = _collect_bucket_files(pub_dir, 'ready-to-publish', ep.slug)
    done_files = _collect_bucket_files(done_dir, 'published-videos', ep.slug)
    pub_hashes_ok, pub_hash_errors = _verify_manifest_hashes(pub_dir, pub_manifest) if pub_manifest else (False, [])

    has_review_media = any(k in rev_files for k in ('tiktok', 'scored', 'storyboard', 'thumbnail'))
    has_pub_media = any(k in pub_files for k in ('tiktok', 'scored'))
    done_has_mp4 = any(k in done_files for k in ('tiktok', 'scored'))
    is_published = bool(done_manifest is not None or done_has_mp4)
    done_media_bytes = sum(p.stat().st_size for p in done_dir.glob('*.mp4') if p.is_file()) if done_dir.is_dir() else 0
    done_total_bytes = sum(p.stat().st_size for p in done_dir.rglob('*') if p.is_file()) if done_dir.is_dir() else 0

    review_status = fm.get('review_status', 'wfa')
    if stale_sources and review_status == 'approved':
        review_status = 'wfa'
    scrapped_archives = sorted(p.name for p in SCRAPPED_DIR.glob(f'{ep.slug}-*')) if SCRAPPED_DIR.is_dir() else []
    is_scrapped = script_status == 'scrapped' or review_status == 'scrapped' or bool(scrapped_archives)

    return {
        'id': ep.id,
        'slug': ep.slug,
        'title': ep.title,
        'part': ep.part,
        'type': f'series (part {ep.part})' if ep.part is not None else 'standalone',
        'duration': ep.duration,
        'voice': ep.voice,
        'cues': [{'index': i, 'start': round(float(s), 2), 'text': t} for i, (s, t) in enumerate(ep.script)],
        'word_count': word_count,
        'wpm': round(word_count * 60 / ep.duration) if ep.duration else 0,
        'caption_count': len(labels),
        'script_sha256': cur_sha,
        'script_status': script_status,
        'script_stale': script_stale,
        'check_ok': check_ok,
        'check_error': check_error,
        'audio_ok': audio_ok,
        'audio_error': audio_error,
        'unslop_issues': issues,
        'unslop_errors': sum(1 for item in issues if item['severity'] == 'error'),
        'unslop_warnings': sum(1 for item in issues if item['severity'] == 'warning'),
        'notes': _load_notes(ep.slug),
        'has_review': has_review_media,
        'review_status': review_status,
        'stale_sources': stale_sources,
        'review_files': rev_files,
        'review_rendered_at': rev_manifest.get('rendered_at') if rev_manifest else None,
        'has_ready': has_pub_media,
        'ready_files': pub_files,
        'ready_approved_at': pub_manifest.get('approved_at') if pub_manifest else None,
        'ready_folder': str(pub_dir.resolve()),
        'ready_hashes_ok': pub_hashes_ok,
        'ready_hash_errors': pub_hash_errors,
        'is_published': is_published,
        'published_at': done_manifest.get('published_at') if done_manifest else None,
        'published_url': (done_manifest.get('tiktok_url') or '') if done_manifest else '',
        'published_folder': str(done_dir.resolve()),
        'published_files': done_files,
        'published_has_mp4': done_has_mp4,
        'published_media_purged': bool(done_manifest.get('media_purged')) if done_manifest else False,
        'published_media_bytes': done_media_bytes,
        'published_total_bytes': done_total_bytes,
        'scrapped_archives': scrapped_archives,
        'is_scrapped': is_scrapped,
    }


def _unregistered_folder_payload(slug: str) -> dict:
    fm = _read_vault_frontmatter(slug)
    rev_dir = _bucket_root('review') / slug
    pub_dir = _bucket_root('ready-to-publish') / slug
    done_dir = _bucket_root('published-videos') / slug
    rev_manifest = publish._read_manifest(rev_dir)
    pub_manifest = publish._read_manifest(pub_dir)
    done_manifest = publish._read_manifest(done_dir)
    rev_files = _collect_bucket_files(rev_dir, 'review', slug)
    pub_files = _collect_bucket_files(pub_dir, 'ready-to-publish', slug)
    done_files = _collect_bucket_files(done_dir, 'published-videos', slug)
    pub_hashes_ok, pub_hash_errors = _verify_manifest_hashes(pub_dir, pub_manifest) if pub_manifest else (False, [])
    has_review_media = any(k in rev_files for k in ('tiktok', 'scored', 'storyboard', 'thumbnail'))
    has_pub_media = any(k in pub_files for k in ('tiktok', 'scored'))
    done_has_mp4 = any(k in done_files for k in ('tiktok', 'scored'))
    is_published = bool(done_manifest is not None or done_has_mp4)
    done_media_bytes = sum(p.stat().st_size for p in done_dir.glob('*.mp4') if p.is_file()) if done_dir.is_dir() else 0
    done_total_bytes = sum(p.stat().st_size for p in done_dir.rglob('*') if p.is_file()) if done_dir.is_dir() else 0
    scrapped_archives = sorted(p.name for p in SCRAPPED_DIR.glob(f'{slug}-*')) if SCRAPPED_DIR.is_dir() else []
    script_status = fm.get('script_status', 'wfa')
    review_status = fm.get('review_status', 'wfa')
    is_scrapped = script_status == 'scrapped' or review_status == 'scrapped' or bool(scrapped_archives)
    return {
        'id': f'folder:{slug}',
        'slug': slug,
        'title': slug,
        'part': None,
        'type': 'folder',
        'unregistered': True,
        'duration': (done_manifest or pub_manifest or rev_manifest or {}).get('duration', 0),
        'voice': '-',
        'cues': [],
        'word_count': 0,
        'wpm': 0,
        'caption_count': 0,
        'script_sha256': '',
        'script_status': script_status,
        'script_stale': False,
        'check_ok': False,
        'check_error': 'Folder found on disk (not registered in src/productions/catalog.py).',
        'audio_ok': False,
        'audio_error': 'Folder found on disk.',
        'unslop_issues': [],
        'unslop_errors': 0,
        'unslop_warnings': 0,
        'notes': _load_notes(slug),
        'has_review': has_review_media,
        'review_status': review_status,
        'stale_sources': [],
        'review_files': rev_files,
        'review_rendered_at': rev_manifest.get('rendered_at') if rev_manifest else None,
        'has_ready': has_pub_media,
        'ready_files': pub_files,
        'ready_approved_at': pub_manifest.get('approved_at') if pub_manifest else None,
        'ready_folder': str(pub_dir.resolve()),
        'ready_hashes_ok': pub_hashes_ok,
        'ready_hash_errors': pub_hash_errors,
        'is_published': is_published,
        'published_at': done_manifest.get('published_at') if done_manifest else None,
        'published_url': (done_manifest.get('tiktok_url') or '') if done_manifest else '',
        'published_folder': str(done_dir.resolve()),
        'published_files': done_files,
        'published_has_mp4': done_has_mp4,
        'published_media_purged': bool(done_manifest.get('media_purged')) if done_manifest else False,
        'published_media_bytes': done_media_bytes,
        'published_total_bytes': done_total_bytes,
        'scrapped_archives': scrapped_archives,
        'is_scrapped': is_scrapped,
    }


def build_snapshot() -> dict:
    _maybe_reload_catalog()
    episodes = [_episode_payload(ep) for ep in stories.EPISODES.values()]
    seen_slugs = {ep.slug for ep in stories.EPISODES.values()}
    extra_slugs: list[str] = []
    for bucket in ('review', 'ready-to-publish', 'published-videos'):
        root = _bucket_root(bucket)
        if not root.is_dir():
            continue
        for entry in sorted(root.iterdir()):
            if not entry.is_dir() or entry.name in seen_slugs:
                continue
            has_artifacts = (
                any(entry.glob('*.mp4'))
                or (entry / 'storyboard.jpg').is_file()
                or (entry / 'thumbnail.png').is_file()
                or (entry / 'manifest.json').is_file()
            )
            if has_artifacts:
                seen_slugs.add(entry.name)
                extra_slugs.append(entry.name)
    for slug in extra_slugs:
        episodes.append(_unregistered_folder_payload(slug))
    return {'generated_at': _now_iso(), 'app_fingerprint': APP_FINGERPRINT, 'episodes': episodes}


def build_inbox() -> dict:
    """Summarize actionable approvals, open retake notes, and scrapped items for any AI harness."""
    episodes = build_snapshot()['episodes']
    scripts_approved = []
    scripts_retake = []
    videos_retake = []
    scrapped = []

    for ep in episodes:
        if ep['is_scrapped']:
            scrapped.append({
                'id': ep['id'],
                'slug': ep['slug'],
                'script_status': ep['script_status'],
                'review_status': ep['review_status'],
                'scrapped_archives': ep['scrapped_archives'],
            })
            continue
        if ep['script_status'] == 'approved' and not ep['has_ready'] and not ep['is_published']:
            scripts_approved.append({
                'id': ep['id'],
                'slug': ep['slug'],
                'duration': ep['duration'],
                'voice': ep['voice'],
                'has_review': ep['has_review'],
                'audio_ok': ep['audio_ok'],
            })
        if ep['script_status'] == 'retake':
            open_script_notes = [n for n in ep['notes'] if n.get('kind') == 'script' and n.get('status') == 'open']
            scripts_retake.append({'id': ep['id'], 'slug': ep['slug'], 'notes': open_script_notes})
        if ep['review_status'] == 'retake':
            open_video_notes = [n for n in ep['notes'] if n.get('kind') == 'video' and n.get('status') == 'open']
            videos_retake.append({'id': ep['id'], 'slug': ep['slug'], 'notes': open_video_notes})

    return {
        'generated_at': _now_iso(),
        'scripts_approved': scripts_approved,
        'scripts_retake': scripts_retake,
        'videos_retake': videos_retake,
        'scrapped': scrapped,
    }


def format_inbox(inbox: dict) -> str:
    lines = ['Studio Review Inbox:']
    if not any(inbox[k] for k in ('scripts_approved', 'scripts_retake', 'videos_retake', 'scrapped')):
        lines.append('- No pending script approvals, retakes, or scrapped items.')
        return '\n'.join(lines)
    if inbox['scripts_approved']:
        lines.append('Approved scripts ready for audio/scene build:')
        for item in inbox['scripts_approved']:
            lines.append(f"  - {item['id']} ({item['slug']}, {item['duration']}s, {item['voice']}, audio_ok={item['audio_ok']})")
    if inbox['scripts_retake']:
        lines.append('Scripts needing edits:')
        for item in inbox['scripts_retake']:
            lines.append(f"  - {item['id']} ({item['slug']})")
            for n in item['notes']:
                lines.append(f"      * [{n['anchor']}] {n['text']}")
    if inbox['videos_retake']:
        lines.append('Videos needing edits:')
        for item in inbox['videos_retake']:
            lines.append(f"  - {item['id']} ({item['slug']})")
            for n in item['notes']:
                lines.append(f"      * [{n['anchor']}] {n['text']}")
    if inbox['scrapped']:
        lines.append('Scrapped (skip unless explicitly restored):')
        for item in inbox['scrapped']:
            lines.append(f"  - {item['id']} ({item['slug']})")
    return '\n'.join(lines)


def _list_research() -> list[dict]:
    if not RESEARCH_DIR.is_dir():
        return []
    out = []
    for path in sorted(RESEARCH_DIR.glob('*.md')):
        raw = path.read_text(encoding='utf-8')
        title = path.stem.replace('-', ' ')
        summary_parts = []
        for line in raw.splitlines():
            stripped = line.strip()
            if not stripped:
                continue
            if stripped.startswith('# ') and title == path.stem.replace('-', ' '):
                title = stripped[2:].strip()
                continue
            if not stripped.startswith('#'):
                summary_parts.append(stripped)
            if sum(len(x) for x in summary_parts) >= 240:
                break
        summary = ' '.join(summary_parts)[:240]
        try:
            rel = path.relative_to(Path.cwd()).as_posix()
        except ValueError:
            rel = path.as_posix()
        out.append({'name': path.name, 'rel_path': rel, 'title': title, 'summary': summary})
    return out


def _load_pitches() -> list[dict]:
    if not PITCHES_FILE.is_file():
        return []
    data = json.loads(PITCHES_FILE.read_text(encoding='utf-8'))
    return data if isinstance(data, list) else []


def _script_handoff() -> dict | None:
    """A missing local preference means one agent owns the whole workflow."""
    if not HANDOFF_FILE.is_file():
        return None
    roles = json.loads(HANDOFF_FILE.read_text(encoding='utf-8-sig'))
    if not isinstance(roles, dict) or not all(
        isinstance(roles.get(key), str) and re.fullmatch(r'[A-Za-z0-9_-]+', roles[key])
        for key in ('writer', 'producer')
    ):
        raise ValueError(f'{HANDOFF_FILE} needs writer and producer labels using letters, digits, _ or -.')
    writer, producer = roles['writer'], roles['producer']
    return {
        'writer': writer, 'producer': producer,
        'brief': f'work/{writer.upper()}-SCRIPTS.md',
        'instructions': (
            f'{writer}: write or revise narration only. Start each part at zero with "In this town,". '
            'Establish the rule in five seconds. Use short first-person lines, clear choices and a visible '
            'clue before halfway. Pay it off in the same part. Use original characters, scenes and dialogue. '
            'Aim for at least 60 seconds per part without filler or long pauses. Plan for Classic 1.3x unless specified. '
            'Return each title, estimated duration, word count and a table of increasing start seconds and spoken words. '
            'Separate continuity notes, clue, payoff and any sequel question from narration. '
            f'Stop at the draft. {producer} handles cold reads, registration, checks, studio records and production. '
            'Do not edit code or vault notes, generate media or approve anything.'
        ),
    }


def _write_script_brief(ids: list[str]) -> Path:
    handoff = _script_handoff()
    if not handoff:
        raise ValueError(f'Single-agent mode. Configure {HANDOFF_FILE} to enable script handoffs.')
    if len(ids) < 5 or len(set(ids)) != len(ids):
        raise ValueError('Supply at least five distinct pitch IDs, in presentation order.')
    cards = {p['id']: p for p in _load_pitches()}
    sections = []
    for number, pid in enumerate(ids, 1):
        if pid not in cards or not re.fullmatch(r'[a-z0-9-]+', pid):
            raise ValueError(f'Unknown or invalid pitch ID: {pid}')
        card = cards[pid]
        for field in ('title', 'genre', 'hook', 'one_sentence_rule', 'beats', 'twist', 'notes'):
            if not isinstance(card.get(field), str) or not card[field].strip():
                raise ValueError(f'{pid}: missing {field}')
        if not card['hook'].startswith('In this town,'):
            raise ValueError(f'{pid}: start the hook with "In this town,"')
        sections.append(
            f"## {number}. {card['title']}\n\nID: {pid} | {card['genre']}\n\n"
            f"**Hook:** {card['hook']}\n\n**Rule:** {card['one_sentence_rule']}\n\n"
            f"{card['beats']}\n\n**Payoff:** {card['twist']}\n\n"
            f"**Series plan and mood:** {card['notes']}"
        )
    brief = Path(handoff['brief'])
    content = '\n\n'.join([
        f"# Private script handoff: {handoff['producer']} to {handoff['writer']}",
        'These are candidates, not assignments. If the owner has not selected a title or number, '
        'list the options and ask which to draft. A shortlist is not a selection. '
        'Write only the chosen story and requested parts. Research is complete.',
        handoff['instructions'],
        f"Save the draft to work/{handoff['writer'].lower()}-<pitch-id>-scripts.md or return Markdown in chat. "
        'Do not overwrite this brief. The owner must approve the script before production.',
        *sections,
    ])
    temp = brief.with_suffix('.md.tmp')
    temp.write_text(content + '\n', encoding='utf-8')
    temp.replace(brief)
    return brief


def _save_pitches(pitches: list[dict]) -> None:
    PITCHES_FILE.parent.mkdir(parents=True, exist_ok=True)
    PITCHES_FILE.write_text(json.dumps(pitches, indent=2) + '\n', encoding='utf-8')


def handle_upsert_pitch(body: dict) -> tuple[int, dict]:
    title = str(body.get('title', '')).strip()
    if not title:
        return _json_error(400, 'Pitch title is required.')
    pitches = _load_pitches()
    pid = str(body.get('id', '')).strip() or hashlib.sha1(f'{_now_iso()}-{title}'.encode('utf-8')).hexdigest()[:8]
    entry = {
        'id': pid,
        'title': title,
        'hook': str(body.get('hook', '')).strip(),
        'genre': str(body.get('genre', '')).strip(),
        'source_mode': str(body.get('source_mode', 'original')).strip(),
        'media_refs': str(body.get('media_refs', '')).strip(),
        'one_sentence_rule': str(body.get('one_sentence_rule', '')).strip(),
        'beats': str(body.get('beats', '')).strip(),
        'twist': str(body.get('twist', '')).strip(),
        'research_file': str(body.get('research_file', '')).strip(),
        'notes': str(body.get('notes', '')).strip(),
        'updated_at': _now_iso(),
    }
    replaced = False
    for idx, cur in enumerate(pitches):
        if cur.get('id') == pid:
            pitches[idx] = entry
            replaced = True
            break
    if not replaced:
        pitches.append(entry)
    _save_pitches(pitches)
    return 200, {'ok': True, 'pitch': entry, 'pitches': pitches}


def handle_delete_pitch(pitch_id: str) -> tuple[int, dict]:
    pitches = _load_pitches()
    kept = [p for p in pitches if p.get('id') != pitch_id]
    if len(kept) == len(pitches):
        return _json_error(404, f'Unknown pitch id: {pitch_id}')
    _save_pitches(kept)
    return 200, {'ok': True, 'pitches': kept}


def _json_error(status: int, message: str, **extra) -> tuple[int, dict]:
    return status, {'ok': False, 'error': message, **extra}


def handle_script_decision(ep_id: str, body: dict) -> tuple[int, dict]:
    ep = stories.get_episode(ep_id)
    decision = body.get('decision', '').strip().lower()
    if decision not in ('approved', 'retake', 'wfa', 'scrapped'):
        return _json_error(400, f'Unsupported script decision: {decision!r}')

    allow_warnings = bool(body.get('allow_warnings', False))
    issues = unslop_lint(ep.script)
    errors = [x for x in issues if x['severity'] == 'error']
    warnings = [x for x in issues if x['severity'] == 'warning']

    if decision == 'approved':
        try:
            check.check_script(ep)
        except Exception as exc:
            return _json_error(409, f'check.py failed: {exc}')
        if errors:
            return _json_error(409, f'Fix {len(errors)} /unslop errors before approving.')
        if warnings and not allow_warnings:
            return _json_error(409, f'{len(warnings)} /unslop warnings found. Confirm override to approve.',
                               warnings_only=True, warnings=warnings)

    note_text = str(body.get('note', '')).strip()
    cue_index = body.get('cue_index')
    if decision == 'scrapped' or note_text:
        if isinstance(cue_index, int) and 0 <= cue_index < len(ep.script):
            cue_sec = round(float(ep.script[cue_index][0]), 2)
            anchor = f'Cue #{cue_index + 1} ({cue_sec:.2f}s)'
        elif decision == 'scrapped':
            anchor = 'Scrapped'
            cue_index = None
        else:
            anchor = 'Script'
            cue_index = None
        msg = f'Scrapped script: {note_text}' if decision == 'scrapped' and note_text else (
            'Scrapped script.' if decision == 'scrapped' else note_text
        )
        _append_note(ep.slug, 'script', anchor, msg, cue_index=cue_index)

    updates = {'script_status': decision}
    if decision == 'approved':
        updates['script_sha256'] = script_sha256(ep.script)
    elif decision == 'scrapped':
        updates['status'] = 'scrapped'
    publish._update_note_frontmatter(ep.slug, updates)
    publish.sync_vault()
    return 200, {'ok': True, 'episode': _episode_payload(ep)}


def handle_video_scrap(ep_id: str, body: dict) -> tuple[int, dict]:
    ep = stories.get_episode(ep_id)
    reason = str(body.get('reason', '')).strip()
    scrap_script = bool(body.get('scrap_script', False))
    rev_dir = stories.review_dir(ep_id)
    archived_name = ''
    if rev_dir.is_dir() and any(rev_dir.iterdir()):
        SCRAPPED_DIR.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')
        dest = SCRAPPED_DIR / f'{ep.slug}-{stamp}'
        suffix = 2
        while dest.exists():
            dest = SCRAPPED_DIR / f'{ep.slug}-{stamp}-{suffix}'
            suffix += 1
        shutil.move(str(rev_dir), str(dest))
        archived_name = dest.name

    updates = {'review_status': 'scrapped'}
    if scrap_script:
        updates['script_status'] = 'scrapped'
        updates['status'] = 'scrapped'
    msg = reason or ('Scrapped video cut and script.' if scrap_script else 'Scrapped video cut.')
    if archived_name:
        msg = f'{msg} (archived {archived_name})'
    _append_note(ep.slug, 'video', 'Scrapped', msg)
    publish._update_note_frontmatter(ep.slug, updates)
    publish.sync_vault()
    return 200, {'ok': True, 'episode': _episode_payload(ep)}


def handle_restore(ep_id: str, body: dict) -> tuple[int, dict]:
    ep = stories.get_episode(ep_id)
    restore_video = bool(body.get('restore_video', True))
    restore_script = bool(body.get('restore_script', True))
    fm = _read_vault_frontmatter(ep.slug)
    rev_dir = stories.review_dir(ep_id)
    restored_parts = []

    if restore_video:
        archives = sorted(p for p in SCRAPPED_DIR.glob(f'{ep.slug}-*') if p.is_dir()) if SCRAPPED_DIR.is_dir() else []
        if archives and not (rev_dir.is_dir() and any(rev_dir.iterdir())):
            rev_dir.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(archives[-1]), str(rev_dir))
            restored_parts.append(f'video from {archives[-1].name}')
        if fm.get('review_status') == 'scrapped' or restored_parts:
            publish._update_note_frontmatter(ep.slug, {'review_status': 'wfa'})

    if restore_script and fm.get('script_status') == 'scrapped':
        updates = {'script_status': 'wfa'}
        if not (rev_dir.is_dir() and any(rev_dir.iterdir())) and not stories.publish_dir(ep_id).is_dir():
            updates['status'] = 'script'
        publish._update_note_frontmatter(ep.slug, updates)
        restored_parts.append('script')

    note_msg = 'Restored ' + (' and '.join(restored_parts) if restored_parts else 'episode to active queue.')
    _append_note(ep.slug, 'review', 'Restored', note_msg)
    publish.sync_vault()
    return 200, {'ok': True, 'episode': _episode_payload(ep)}


def handle_video_retake(ep_id: str, body: dict) -> tuple[int, dict]:
    ep = stories.get_episode(ep_id)
    text = str(body.get('text', '')).strip()
    if not text:
        return _json_error(400, 'Enter an edit note before marking changes needed.')
    try:
        seconds = max(0.0, float(body.get('seconds', 0.0)))
    except (TypeError, ValueError):
        seconds = 0.0
    mins, rem = divmod(seconds, 60.0)
    anchor = f'{int(mins):02d}:{rem:05.2f}'
    _append_note(ep.slug, 'video', anchor, text, seconds=round(seconds, 2))
    publish._update_note_frontmatter(ep.slug, {'review_status': 'retake'})
    publish.sync_vault()
    return 200, {'ok': True, 'episode': _episode_payload(ep)}


def handle_clear_retake(ep_id: str) -> tuple[int, dict]:
    ep = stories.get_episode(ep_id)
    publish._update_note_frontmatter(ep.slug, {'review_status': 'wfa'})
    publish.sync_vault()
    return 200, {'ok': True, 'episode': _episode_payload(ep)}


def handle_toggle_note(ep_id: str, note_id: str) -> tuple[int, dict]:
    ep = stories.get_episode(ep_id)
    notes = _load_notes(ep.slug)
    found = False
    for item in notes:
        if item.get('id') == note_id:
            item['status'] = 'open' if item.get('status') == 'resolved' else 'resolved'
            found = True
            break
    if not found:
        return _json_error(404, f'Unknown note id: {note_id}')
    _save_notes(ep.slug, notes)
    return 200, {'ok': True, 'episode': _episode_payload(ep)}


def handle_video_approve(ep_id: str, body: dict) -> tuple[int, dict]:
    ep = stories.get_episode(ep_id)
    fm = _read_vault_frontmatter(ep.slug)
    if fm.get('review_status') == 'retake':
        return _json_error(409, 'Active retake flag blocks approval. Clear retake status after edits.')
    if fm.get('review_status') == 'scrapped' or fm.get('script_status') == 'scrapped':
        return _json_error(409, 'Scrapped episode cannot be promoted. Restore it first.')
    cut = body.get('cut', 'tiktok')
    if cut not in publish.CUT_FILES:
        return _json_error(400, f'Unsupported cut: {cut!r}')
    copy_mode = bool(body.get('copy', True))
    try:
        publish.approve(ep_id, cut=cut, copy_mode=copy_mode, force=False)
    except (FileNotFoundError, RuntimeError, ValueError) as exc:
        return _json_error(409, str(exc))
    publish._update_note_frontmatter(ep.slug, {'review_status': 'approved'})
    publish.sync_vault()
    return 200, {'ok': True, 'episode': _episode_payload(ep)}


def handle_video_publish(ep_id: str, body: dict) -> tuple[int, dict]:
    ep = stories.get_episode(ep_id)
    clean_review = bool(body.get('clean_review', False))
    url = str(body.get('url', '')).strip()
    try:
        publish.mark_published(ep_id, clean_review=clean_review, url=url)
    except (FileNotFoundError, RuntimeError, OSError) as exc:
        return _json_error(409, str(exc))
    note_msg = f'Moved to published-videos/{ep.slug}' + (f' ({url})' if url else '')
    _append_note(ep.slug, 'publish', 'Published', note_msg)
    return 200, {'ok': True, 'episode': _episode_payload(ep)}


def handle_video_purge(ep_id: str, body: dict) -> tuple[int, dict]:
    ep = stories.get_episode(ep_id)
    clean_review = bool(body.get('clean_review', True))
    clean_audio = bool(body.get('clean_audio', False))
    try:
        res = publish.purge_published_media(ep_id, clean_review=clean_review, clean_audio=clean_audio)
    except (FileNotFoundError, OSError) as exc:
        return _json_error(409, str(exc))
    _append_note(ep.slug, 'publish', 'Storage Cleanup', f'Freed {res["freed_bytes"]} bytes of local media.')
    return 200, {'ok': True, 'freed_bytes': res['freed_bytes'], 'deleted': res['deleted'], 'episode': _episode_payload(ep)}


def _resolve_media_path(bucket: str, slug: str, filename: str) -> Path | None:
    if bucket not in ('review', 'ready-to-publish', 'published-videos'):
        return None
    base = _bucket_root(bucket)
    root = base.resolve()
    candidate = (base / slug / filename).resolve()
    if not candidate.is_relative_to(root) or not candidate.is_file():
        return None
    return candidate


_HTML = r"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Studio Review Gate</title>
<style>
:root{
  color-scheme:dark;
  --bg:#09090b;
  --panel:#111114;
  --panel2:#18181d;
  --panel3:#222229;
  --line:#27272f;
  --line2:#383844;
  --text:#f4f4f5;
  --muted:#a1a1aa;
  --accent:#f59e0b;
  --accent-ink:#09090b;
  --accent-soft:rgba(245,158,11,.14);
  --accent-line:rgba(245,158,11,.45);
  --ok:#22c55e;
  --ok-soft:rgba(34,197,94,.14);
  --ok-line:rgba(34,197,94,.42);
  --warn:#eab308;
  --warn-soft:rgba(234,179,8,.14);
  --warn-line:rgba(234,179,8,.42);
  --bad:#f87171;
  --bad-soft:rgba(248,113,113,.13);
  --bad-line:rgba(248,113,113,.4);
  --shadow-float:0 18px 40px -10px rgba(0,0,0,.68);
  --r-lg:12px;
  --r-md:9px;
  --r-sm:7px;
  --font:-apple-system,BlinkMacSystemFont,"Segoe UI",Inter,system-ui,sans-serif;
  --mono:"Cascadia Code","JetBrains Mono",ui-monospace,SFMono-Regular,Consolas,monospace;
}
*{box-sizing:border-box}
::selection{background:var(--accent-soft);color:var(--text)}
body{
  margin:0;background:var(--bg);color:var(--text);font-family:var(--font);
  font-size:14px;line-height:1.5;-webkit-font-smoothing:antialiased;
}
:focus-visible{outline:2px solid var(--accent);outline-offset:2px}
button,input,select,textarea{font-family:inherit}
@media(prefers-reduced-motion:reduce){*,*::before,*::after{transition:none!important;animation:none!important}}

/* Top bar */
header{
  position:sticky;top:0;z-index:30;
  display:flex;align-items:center;justify-content:space-between;gap:12px;
  padding:10px 18px;background:var(--panel);border-bottom:1px solid var(--line);
}
.brand{
  display:flex;align-items:center;gap:9px;font-weight:700;font-size:14px;
  letter-spacing:-.01em;white-space:nowrap;flex-shrink:0;
}
.brand-mark{
  width:26px;height:26px;border-radius:7px;background:var(--accent-soft);
  border:1px solid var(--accent-line);color:var(--accent);
  display:inline-flex;align-items:center;justify-content:center;flex-shrink:0;
}
.tabs{
  display:flex;align-items:center;gap:4px;overflow-x:auto;scrollbar-width:none;
  padding:3px;background:var(--bg);border:1px solid var(--line);border-radius:10px;
  max-width:100%;
}
header .actions{flex-wrap:nowrap;flex-shrink:0}
@media(max-width:1320px){
  header{flex-wrap:wrap;row-gap:10px}
  .tabs{order:3;width:100%}
}
.tabs::-webkit-scrollbar{display:none}
.tab{
  display:inline-flex;align-items:center;gap:7px;padding:6px 11px;
  border-radius:7px;border:1px solid transparent;background:transparent;
  color:var(--muted);cursor:pointer;font-size:13px;font-weight:600;
  white-space:nowrap;transition:color .15s ease,background-color .15s ease;
}
.tab:hover{color:var(--text);background:var(--panel2)}
.tab.active{background:var(--panel2);border-color:var(--line2);color:var(--text)}
.tab.active .badge{background:var(--accent);color:var(--accent-ink)}
.badge{
  display:inline-flex;align-items:center;justify-content:center;min-width:20px;height:18px;
  padding:0 6px;border-radius:999px;font-size:12px;font-weight:700;
  font-variant-numeric:tabular-nums;background:var(--panel3);color:var(--muted);
}

/* Workspace shell */
.shell{display:grid;grid-template-columns:296px minmax(0,1fr);min-height:calc(100vh - 55px)}
@media(max-width:920px){.shell{grid-template-columns:1fr}}
.rail{
  background:var(--panel);border-right:1px solid var(--line);padding:14px 12px;
  display:flex;flex-direction:column;gap:8px;position:sticky;top:55px;
  max-height:calc(100vh - 55px);overflow-y:auto;
}
@media(max-width:920px){.rail{position:static;max-height:none;border-right:0;border-bottom:1px solid var(--line)}}
.rail-head{
  font-size:12px;font-weight:600;color:var(--muted);padding:0 4px 6px;
  border-bottom:1px solid var(--line);margin-bottom:2px;
  display:flex;align-items:center;justify-content:space-between;
}
.card-item{
  width:100%;text-align:left;padding:11px 12px;border-radius:var(--r-md);
  border:1px solid var(--line);background:var(--panel2);color:var(--text);
  cursor:pointer;display:flex;flex-direction:column;gap:6px;
  transition:border-color .15s ease,background-color .15s ease;
}
.card-item:hover{border-color:var(--line2);background:var(--panel3)}
.card-item.active{border-color:var(--accent-line);background:var(--accent-soft)}
.card-title{font-size:13px;font-weight:600;line-height:1.35;word-break:break-word}
.mono-meta{font-family:var(--mono);font-size:12px;font-variant-numeric:tabular-nums;color:var(--muted)}

/* Main content */
.main{padding:18px 22px;display:flex;flex-direction:column;gap:14px;min-width:0}
@media(max-width:640px){header{padding:10px 12px}.main{padding:12px}}
.row{display:flex;align-items:center;justify-content:space-between;gap:8px;flex-wrap:wrap}
.actions{display:flex;align-items:center;gap:8px;flex-wrap:wrap}
.toolbar{
  display:flex;align-items:center;justify-content:space-between;gap:12px;flex-wrap:wrap;
  padding:12px 15px;background:var(--panel);border:1px solid var(--line);border-radius:var(--r-lg);
}
.title-lg{font-size:16px;font-weight:700;letter-spacing:-.015em}
.section-h{font-size:13px;font-weight:700;margin:0;color:var(--text)}
.divider{border:0;border-top:1px solid var(--line);margin:14px 0}

/* Pills & status */
.pill{
  display:inline-flex;align-items:center;gap:5px;padding:3px 9px;border-radius:999px;
  font-size:12px;font-weight:600;line-height:1.35;white-space:nowrap;
  border:1px solid transparent;font-variant-numeric:tabular-nums;
}
.pill.approved{background:var(--ok-soft);border-color:var(--ok-line);color:var(--ok)}
.pill.retake{background:var(--bad-soft);border-color:var(--bad-line);color:var(--bad)}
.pill.wfa{background:var(--warn-soft);border-color:var(--warn-line);color:var(--warn)}
.pill.stale{background:var(--accent-soft);border-color:var(--accent-line);color:var(--accent)}
.pill.info{background:var(--panel2);border-color:var(--line);color:var(--muted)}

/* Buttons & overflow menu */
.btn{
  display:inline-flex;align-items:center;justify-content:center;gap:6px;
  min-height:34px;padding:6px 12px;border-radius:var(--r-sm);
  border:1px solid var(--line2);background:var(--panel2);color:var(--text);
  cursor:pointer;font-size:13px;font-weight:600;white-space:nowrap;
  transition:background-color .15s ease,border-color .15s ease,color .15s ease;
}
.btn:hover{background:var(--panel3);border-color:var(--muted)}
.btn:disabled{opacity:.42;cursor:not-allowed;pointer-events:none}
.btn.primary,.btn.primary:hover{background:var(--accent);border-color:var(--accent);color:var(--accent-ink)}
.btn.primary:hover{filter:brightness(1.08)}
.btn.ok,.btn.ok:hover{background:var(--ok);border-color:var(--ok);color:#052e16}
.btn.ok:hover{filter:brightness(1.08)}
.btn.warn,.btn.warn:hover{background:var(--warn-soft);border-color:var(--warn-line);color:var(--warn)}
.btn.warn:hover{background:rgba(234,179,8,.22)}
.btn.bad,.btn.bad:hover{background:var(--bad-soft);border-color:var(--bad-line);color:var(--bad)}
.btn.bad:hover{background:rgba(248,113,113,.22)}
.btn.ghost{background:transparent;border-color:var(--line);color:var(--muted)}
.btn.ghost:hover{background:var(--panel2);color:var(--text);border-color:var(--line2)}
.btn.ghost-bad{background:transparent;border-color:var(--line);color:var(--bad)}
.btn.ghost-bad:hover{background:var(--bad-soft);border-color:var(--bad-line)}

details.menu{position:relative;display:inline-block}
details.menu>summary{list-style:none}
details.menu>summary::-webkit-details-marker{display:none}
.menu-pop{
  position:absolute;right:0;top:calc(100% + 6px);min-width:205px;padding:6px;
  background:var(--panel2);border:1px solid var(--line2);border-radius:var(--r-md);
  box-shadow:var(--shadow-float);z-index:45;display:flex;flex-direction:column;gap:3px;
}
.menu-item{
  width:100%;text-align:left;padding:8px 10px;border:0;border-radius:var(--r-sm);
  background:transparent;color:var(--text);font-size:13px;font-weight:500;
  cursor:pointer;display:flex;align-items:center;gap:8px;
}
.menu-item:hover{background:var(--panel3)}
.menu-item.danger{color:var(--bad)}
.menu-item.danger:hover{background:var(--bad-soft)}

/* Grids & containers (border elevation only; no double shadow) */
.split{display:grid;grid-template-columns:minmax(290px,370px) minmax(0,1fr);gap:16px;align-items:start}
.split-wide{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1.12fr);gap:16px;align-items:start}
.stacked{display:flex;flex-direction:column;gap:16px}
@media(max-width:1060px){.split,.split-wide{grid-template-columns:1fr}}
.box{
  background:var(--panel);border:1px solid var(--line);border-radius:var(--r-lg);
  padding:15px;min-width:0;
}
.subpanel{
  background:var(--panel2);border:1px solid var(--line);border-radius:var(--r-md);
  padding:12px;
}

/* Video player & Safe Zones */
.player-wrap{
  position:relative;width:100%;max-width:340px;margin:0 auto;aspect-ratio:9/16;
  background:#000;border-radius:var(--r-md);overflow:hidden;border:1px solid var(--line);
}
.player-wrap video,.player-wrap img{width:100%;height:100%;object-fit:contain;display:block}
.transport{
  max-width:340px;margin:10px auto 0;padding:8px 10px;background:var(--panel2);
  border:1px solid var(--line);border-radius:var(--r-sm);
  display:flex;align-items:center;justify-content:space-between;gap:8px;flex-wrap:wrap;
}
kbd{
  display:inline-flex;align-items:center;justify-content:center;min-width:22px;height:20px;
  padding:0 5px;border-radius:5px;background:var(--bg);border:1px solid var(--line2);
  color:var(--muted);font-family:var(--mono);font-size:12px;
}
.safe-overlay{position:absolute;inset:0;pointer-events:none;display:none}
.safe-overlay.on{display:block}
.crop-bar{position:absolute;left:0;right:0;height:12.5%;background:rgba(0,0,0,.48)}
.crop-bar.top{top:0;border-bottom:2px dashed rgba(245,158,11,.9)}
.crop-bar.bot{bottom:0;border-top:2px dashed rgba(245,158,11,.9)}
.ui-rail{
  position:absolute;right:8px;bottom:18%;width:52px;height:42%;
  border:2px dashed rgba(248,113,113,.88);border-radius:8px;background:rgba(248,113,113,.1);
}
.ui-caption{
  position:absolute;left:10px;right:70px;bottom:14%;height:12%;
  border:2px dashed rgba(96,165,250,.88);border-radius:8px;background:rgba(96,165,250,.1);
}
.thumb-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(175px,1fr));gap:14px}
.thumb-box{
  position:relative;aspect-ratio:9/16;max-width:240px;background:#050507;
  border:1px solid var(--line);border-radius:var(--r-md);overflow:hidden;
}
.thumb-box img{width:100%;height:100%;object-fit:contain;display:block}
.board-img{
  width:100%;border-radius:var(--r-md);border:1px solid var(--line);cursor:zoom-in;display:block;
}
.board-img:hover{border-color:var(--accent-line)}

/* Script cues table */
.cue-scroll{overflow:auto;max-height:74vh;padding:0}
.cue-table{width:100%;border-collapse:collapse;font-size:14px}
.cue-table th{
  position:sticky;top:0;z-index:2;background:var(--panel2);color:var(--muted);
  font-size:12px;font-weight:600;padding:10px 12px;border-bottom:1px solid var(--line);text-align:left;
}
.cue-table td{padding:11px 12px;border-bottom:1px solid var(--line);text-align:left;vertical-align:top}
.cue-row{cursor:pointer;transition:background-color .12s ease}
.cue-row:hover{background:var(--panel2)}
.cue-row.sel{background:var(--accent-soft)}
.cue-row.sel td:first-child{color:var(--accent);font-weight:700}

/* Issues & Notes */
.issue{
  padding:9px 12px;border-radius:var(--r-sm);font-size:13px;border:1px solid var(--line);
  margin-bottom:6px;line-height:1.45;
}
.issue.error{border-color:var(--bad-line);background:var(--bad-soft);color:#fecaca}
.issue.warning{border-color:var(--warn-line);background:var(--warn-soft);color:#fef08a}
.note-item{
  display:flex;gap:10px;align-items:flex-start;padding:9px 11px;
  border:1px solid var(--line);border-radius:var(--r-sm);background:var(--panel2);
  margin-bottom:6px;font-size:13px;line-height:1.45;
}
.note-item.resolved{opacity:.55;text-decoration:line-through}

/* Forms & prompt creator */
textarea,input[type=text],select{
  width:100%;background:var(--bg);border:1px solid var(--line2);color:var(--text);
  border-radius:var(--r-sm);padding:8px 10px;font-size:13px;line-height:1.45;
  transition:border-color .15s ease;
}
textarea:hover,input[type=text]:hover,select:hover{border-color:var(--muted)}
textarea:focus,input[type=text]:focus,select:focus{border-color:var(--accent);outline:none}
textarea.prompt-out{font-family:var(--mono);font-size:12.5px;background:var(--bg);color:var(--text)}
.pitch-card textarea{field-sizing:content;min-height:3em}
.muted{color:var(--muted);font-size:12px}
.chips{display:flex;gap:6px;flex-wrap:wrap;margin:6px 0}
.chip{
  background:var(--panel2);border:1px solid var(--line2);color:var(--muted);
  padding:6px 11px;border-radius:999px;cursor:pointer;font-size:12px;font-weight:600;
  transition:all .15s ease;
}
.chip:hover{color:var(--text);border-color:var(--muted)}
.chip.on{background:var(--accent);border-color:var(--accent);color:var(--accent-ink)}
.field{margin-bottom:12px}
.field label{display:block;font-size:12px;color:var(--muted);margin-bottom:5px;font-weight:600}
pre.upload-pre{
  white-space:pre-wrap;background:var(--bg);padding:12px;border-radius:var(--r-sm);
  border:1px solid var(--line);font-family:var(--mono);font-size:12.5px;line-height:1.55;margin:0;
}

/* Floating toast & modal */
.toast{
  position:fixed;right:18px;bottom:18px;background:var(--panel2);color:var(--text);
  border:1px solid var(--accent);padding:10px 14px;border-radius:var(--r-md);
  font-size:13px;font-weight:600;box-shadow:var(--shadow-float);z-index:60;display:none;
}
.modal{
  position:fixed;inset:0;background:rgba(0,0,0,.88);display:none;
  align-items:center;justify-content:center;z-index:70;padding:24px;
}
.modal img{max-width:95vw;max-height:92vh;border-radius:var(--r-md);box-shadow:var(--shadow-float)}
</style>
</head>
<body>
<header>
  <div class="brand">
    <span class="brand-mark" aria-hidden="true">
      <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect x="2" y="4" width="20" height="16" rx="2"/><path d="m10 9 5 3-5 3z"/></svg>
    </span>
    <span>Studio Review Gate</span>
  </div>
  <nav class="tabs" aria-label="Workspace views">
    <button class="tab active" data-tab="scripts">Script Review <span class="badge" id="cnt-scripts">0</span></button>
    <button class="tab" data-tab="review">Dailies Review <span class="badge" id="cnt-review">0</span></button>
    <button class="tab" data-tab="ready">Ready to Publish <span class="badge" id="cnt-ready">0</span></button>
    <button class="tab" data-tab="published">Published <span class="badge" id="cnt-published">0</span></button>
    <button class="tab" data-tab="scrapped">Scrapped <span class="badge" id="cnt-scrapped">0</span></button>
    <button class="tab" data-tab="creator">Prompt Creator <span class="badge" id="cnt-creator">0</span></button>
  </nav>
  <div class="actions">
    <button class="btn ghost" id="btn-refresh">
      <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M3 12a9 9 0 0 1 15-6.7L21 8"/><path d="M21 3v5h-5"/><path d="M21 12a9 9 0 0 1-15 6.7L3 16"/><path d="M8 16H3v5"/></svg>
      <span>Refresh</span>
    </button>
    <button class="btn ghost-bad" id="btn-stop" onclick="stopServer()">
      <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M12 2v10"/><path d="M18.4 6.6a9 9 0 1 1-12.77.04"/></svg>
      <span>Stop Server</span>
    </button>
  </div>
</header>
<div class="shell">
  <aside class="rail" id="rail"></aside>
  <main class="main" id="main"></main>
</div>
<div class="toast" id="toast" role="status" aria-live="polite"></div>
<div class="modal" id="modal" onclick="this.style.display='none'"><img id="modal-img" alt="Preview"></div>
<script>
const S={
  tab:'scripts',id:null,data:{episodes:[]},research:[],pitches:[],pitchId:null,
  layout:'side-by-side',safe:false,cue:null,sec:0,
  pc:{
    starter:'In this town,',customStarter:'',premise:'',format:'standalone',parts:3,voice:'classic',
    genres:['Horror anthology'],customGenre:'',sourceMode:'original',
    mediaTypes:['Video games','Creepypastas'],mediaTitles:'',manualIdea:'',attachedResearch:[],
    draftPitch:null
  }
};
const GENRE_OPTS=['Horror anthology','Creepypasta','Psychological dread','Wuxia','Xianxia','Cultivation / Martial arts','LitRPG / Progression fantasy','Anime','Manga','Manhwa','Sci-fi mystery'];
const MEDIA_OPTS=['Video games','Creepypastas','Books / Novels','TV shows','Anime','Manga','Manhwa','Movies'];
const el=id=>document.getElementById(id);
function toast(msg,err){const t=el('toast');t.textContent=msg;t.style.borderColor=err?'var(--bad)':'var(--accent)';t.style.display='block';clearTimeout(t._id);t._id=setTimeout(()=>t.style.display='none',3600);}
async function api(url,body){
  const r=await fetch(url,{method:body?'POST':'GET',headers:body?{'Content-Type':'application/json'}:{},body:body?JSON.stringify(body):undefined});
  const j=await r.json();
  if(!r.ok){const e=new Error(j.error||'Request failed');e.data=j;e.status=r.status;throw e;}
  return j;
}
function listForTab(){
  const all=S.data.episodes||[];
  if(S.tab==='review') return all.filter(e=>e.has_review && e.review_status!=='scrapped');
  if(S.tab==='ready') return all.filter(e=>e.has_ready);
  if(S.tab==='published') return all.filter(e=>e.is_published);
  if(S.tab==='scrapped') return all.filter(e=>e.is_scrapped);
  if(S.tab==='creator') return [];
  return all.filter(e=>e.script_status!=='scrapped');
}
function pill(cls,txt){return `<span class="pill ${cls}">${txt}</span>`;}
function fmtSec(s){const m=Math.floor(s/60),r=(s%60).toFixed(2).padStart(5,'0');return `${String(m).padStart(2,'0')}:${r}`;}
function fmtBytes(b){
  if(!b||b<=0)return '0 B';
  const u=['B','KB','MB','GB'];let i=0,n=b;
  while(n>=1024&&i<u.length-1){n/=1024;i++;}
  return `${n.toFixed(i?1:0)} ${u[i]}`;
}
function esc(s){return String(s).replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));}
function updateTc(){const tc=el('vid-tc');if(tc)tc.textContent=fmtSec(S.sec);}

async function load(keepId=true){
  const [epRes,resList,pitchRes]=await Promise.all([api('/api/episodes'),api('/api/research'),api('/api/pitches')]);
  S.data=epRes;
  S.research=resList.research||[];
  S.pitches=pitchRes.pitches||[];
  S.handoff=pitchRes.handoff;
  if(!keepId || !S.pitches.some(p=>p.id===S.pitchId)){
    S.pitchId=null;
    S.pc.draftPitch=null;
  }
  const all=S.data.episodes||[];
  el('cnt-scripts').textContent=all.filter(e=>e.script_status!=='scrapped').length;
  el('cnt-review').textContent=all.filter(e=>e.has_review && e.review_status!=='scrapped').length;
  el('cnt-ready').textContent=all.filter(e=>e.has_ready).length;
  el('cnt-published').textContent=all.filter(e=>e.is_published).length;
  el('cnt-scrapped').textContent=all.filter(e=>e.is_scrapped).length;
  el('cnt-creator').textContent=S.pitches.length;
  const list=listForTab();
  if(!keepId || !list.some(e=>e.id===S.id)) S.id=list[0]?.id||null;
  render();
}

function renderRail(){
  const rail=el('rail');
  if(S.tab==='creator'){
    const head=`<div class="rail-head"><span>Saved Research</span><span>${S.research.length}</span></div>`;
    if(!S.research.length){rail.innerHTML=head+'<div class="muted" style="padding:8px 4px">No files in studio/Roblox Studio/research/ yet. Run a Stage 1 prompt to populate notes.</div>';return;}
    rail.innerHTML=head+S.research.map(r=>`
      <div class="card-item" style="cursor:default">
        <div class="card-title">${esc(r.title)}</div>
        <div class="mono-meta">${esc(r.name)}</div>
        <div class="muted">${esc(r.summary)}</div>
      </div>`).join('');
    return;
  }
  const list=listForTab();
  const labels={scripts:'Scripts Queue',review:'Dailies Queue',ready:'Approved Cuts',published:'Published Archive',scrapped:'Scrapped Archive'};
  const head=`<div class="rail-head"><span>${labels[S.tab]||'Episodes'}</span><span>${list.length}</span></div>`;
  if(!list.length){rail.innerHTML=head+'<div class="muted" style="padding:8px 4px">No items in this queue yet.</div>';return;}
  rail.innerHTML=head+list.map(ep=>{
    let st='approved', lbl='Approved';
    if(S.tab==='scripts'){st=ep.script_status;lbl=st==='retake'?'Needs Edits':(st==='wfa'?'Waiting':'Approved');}
    else if(S.tab==='review'){st=ep.review_status;lbl=st==='retake'?'Needs Edits':(st==='wfa'?'Waiting':'Approved');}
    else if(S.tab==='published'){st=ep.published_has_mp4?'approved':'info';lbl=ep.published_has_mp4?'Backup Ready':'Cloud Only';}
    else if(S.tab==='scrapped'){st='retake';lbl='Scrapped';}
    const stale=(S.tab==='scripts'&&ep.script_stale)||(S.tab==='review'&&ep.stale_sources.length);
    const meta=S.tab==='published'
      ?(ep.published_has_mp4?`${ep.duration}s | ${fmtBytes(ep.published_media_bytes)} local`:`${ep.duration}s | Cloud hosted`)
      :`${ep.duration}s | ${ep.wpm} WPM | ${ep.voice}`;
    return `<button type="button" class="card-item ${ep.id===S.id?'active':''}" onclick="selectEp('${ep.id}')">
      <div class="row"><span class="card-title">${esc(ep.slug)}</span>${pill(st,lbl)}</div>
      <div class="row mono-meta"><span>${meta}</span>${stale?pill('stale','Stale'):''}</div>
    </button>`;
  }).join('');
}

function renderNotes(ep,kind){
  const notes=(ep.notes||[]).filter(n=>!kind||n.kind===kind);
  if(!notes.length) return '<div class="muted">No logged notes yet.</div>';
  return notes.map(n=>`<div class="note-item ${n.status}">
    <input type="checkbox" ${n.status==='resolved'?'checked':''} onchange="toggleNote('${ep.id}','${n.id}')" aria-label="Mark note resolved">
    <div style="flex:1"><strong>${esc(n.anchor)}</strong>: ${esc(n.text)} <span class="muted">(${esc(n.created_at)})</span></div>
  </div>`).join('');
}

function safeOverlayHtml(cropOnly=false){
  return `<div class="safe-overlay ${S.safe?'on':''}">
    <div class="crop-bar top"></div><div class="crop-bar bot"></div>
    ${cropOnly?'':'<div class="ui-rail"></div><div class="ui-caption"></div>'}
  </div>`;
}

function needsWriter(ep){
  return ep.script_status==='retake'||ep.notes.some(n=>n.kind==='script'&&n.status==='open');
}

function renderScriptTab(ep){
  const checkBadge=ep.check_ok?pill('approved',`check.py PASS (${ep.word_count}w, ${ep.caption_count} caps)`):pill('retake','check.py FAIL');
  const unslopBadge=(ep.unslop_errors===0&&ep.unslop_warnings===0)?pill('approved','unslop PASS'):
    (ep.unslop_errors?pill('retake',`${ep.unslop_errors} unslop error(s)`):pill('wfa',`${ep.unslop_warnings} warning(s)`));
  const stLabel=ep.script_status==='retake'?'Needs Edits':(ep.script_status==='wfa'?'Waiting':'Approved');
  const issueMap=new Map();
  (ep.unslop_issues||[]).forEach(x=>{if(!issueMap.has(x.cue_index))issueMap.set(x.cue_index,[]);issueMap.get(x.cue_index).push(x);});
  return `
  <div class="toolbar">
    <div class="actions">
      <span class="title-lg">${esc(ep.slug)}</span>
      <span class="pill info mono-meta">SHA ${ep.script_sha256.slice(0,10)}</span>
      ${checkBadge}${unslopBadge}${pill(ep.script_status,stLabel)}
    </div>
    <div class="actions">
      <button class="btn warn" onclick="decideScript('${ep.id}','retake')">Mark Needs Edits</button>
      <button class="btn ok" onclick="decideScript('${ep.id}','approved')">Approve Script</button>
      <button class="btn primary" onclick="copyScriptPrompt('${ep.id}')">Copy ${S.handoff?(needsWriter(ep)?S.handoff.writer:S.handoff.producer):'Agent'} Prompt</button>
      <details class="menu">
        <summary class="btn ghost" aria-label="More script actions">More &#8943;</summary>
        <div class="menu-pop">
          <button type="button" class="menu-item" onclick="decideScript('${ep.id}','wfa')">Reset to Waiting</button>
          <button type="button" class="menu-item danger" onclick="scrapScript('${ep.id}')">Scrap Script</button>
        </div>
      </details>
    </div>
  </div>
  ${ep.check_ok?'':`<div class="issue error">${esc(ep.check_error)}</div>`}
  ${(ep.unslop_issues||[]).map(x=>`<div class="issue ${x.severity}">Cue #${x.cue_index+1} (${x.time.toFixed(2)}s): ${esc(x.message)}</div>`).join('')}
  <div class="split">
    <div class="box">
      <div class="row" style="margin-bottom:8px">
        <h3 class="section-h">Cue Feedback</h3>
        <span class="pill info">${S.cue!==null?`Pinned Cue #${S.cue+1}`:'Click any cue row to pin'}</span>
      </div>
      <textarea id="script-note" rows="3" placeholder="Optional note for the script editor agent..."></textarea>
      <hr class="divider">
      <h4 class="section-h" style="margin-bottom:8px">Script Notes</h4>
      ${renderNotes(ep,'script')}
    </div>
    <div class="box cue-scroll">
      <table class="cue-table"><thead><tr><th style="width:52px">#</th><th style="width:84px">Time</th><th>Narration Cue</th></tr></thead><tbody>
      ${ep.cues.map(c=>`<tr class="cue-row ${S.cue===c.index?'sel':''}" onclick="pinCue(${c.index})">
        <td class="mono-meta">${c.index+1}</td>
        <td class="mono-meta">${c.start.toFixed(2)}s</td>
        <td>${esc(c.text)}${(issueMap.get(c.index)||[]).map(x=>`<div class="issue ${x.severity}" style="margin-top:6px">${esc(x.message)}</div>`).join('')}</td>
      </tr>`).join('')}
      </tbody></table>
    </div>
  </div>`;
}

function renderDailiesTab(ep){
  const f=ep.review_files||{};
  const vUrl=(f.tiktok&&f.tiktok.url)||(f.scored&&f.scored.url)||'';
  const wrapCls=S.layout==='stacked'?'stacked':'split';
  const hasTikTok=Boolean(f.tiktok), hasScored=Boolean(f.scored);
  const stLabel=ep.review_status==='retake'?'Needs Edits':(ep.review_status==='wfa'?'Waiting':'Approved');
  return `
  <div class="toolbar">
    <div class="actions">
      <span class="title-lg">${esc(ep.slug)}</span>
      ${ep.review_rendered_at?`<span class="mono-meta">${esc(ep.review_rendered_at)}</span>`:''}
      ${ep.stale_sources.length?pill('stale',`Stale: ${ep.stale_sources.join(', ')}`):pill('approved','Manifest Fresh')}
      ${pill(ep.review_status,stLabel)}
    </div>
    <div class="actions">
      <button class="btn ${S.layout==='side-by-side'?'primary':'ghost'}" onclick="setLayout('side-by-side')">Side-by-side</button>
      <button class="btn ${S.layout==='stacked'?'primary':'ghost'}" onclick="setLayout('stacked')">Stacked</button>
      <button class="btn ${S.safe?'primary':'ghost'}" id="btn-safe" onclick="toggleSafe()">TikTok Safe Zones</button>
      <details class="menu">
        <summary class="btn ghost" aria-label="More dailies actions">Scrap &#8943;</summary>
        <div class="menu-pop">
          <button type="button" class="menu-item danger" onclick="scrapVideo('${ep.id}',false)">Scrap Video Cut Only</button>
          <button type="button" class="menu-item danger" onclick="scrapVideo('${ep.id}',true)">Scrap Video &amp; Script</button>
        </div>
      </details>
    </div>
  </div>
  <div class="${wrapCls}">
    <div class="box">
      <div class="player-wrap">${vUrl?`<video id="vid" controls playsinline preload="metadata" src="${vUrl}" ontimeupdate="S.sec=this.currentTime;updateTc()"></video>`:'<div class="muted" style="padding:24px">No MP4 in review/</div>'}${safeOverlayHtml()}</div>
      <div class="transport">
        <div class="actions" style="gap:5px"><kbd>Space</kbd><kbd>J</kbd><kbd>L</kbd><span class="muted">Play / Seek 2s</span></div>
        <span class="mono-meta" style="color:var(--text);font-weight:700" id="vid-tc">${fmtSec(S.sec)}</span>
      </div>
      ${f.thumbnail?`<hr class="divider"><h4 class="section-h" style="margin-bottom:8px">Cover Thumbnail</h4><div class="thumb-box" style="margin:0 auto"><img src="${f.thumbnail.url}" onclick="zoomImg('${f.thumbnail.url}')" style="cursor:zoom-in" alt="Thumbnail">${safeOverlayHtml(true)}</div>`:`<div class="muted" style="margin-top:12px">No thumbnail.png yet (run studio.cmd src/thumbnail.py ${ep.id}).</div>`}
    </div>
    <div class="stacked">
      <div class="box">
        <div class="row" style="margin-bottom:10px">
          <h3 class="section-h">Timecode Retake &amp; Approval</h3>
          <button class="btn" onclick="pinTime()">Pin @ Current Time</button>
        </div>
        <div class="row field" style="align-items:flex-end">
          <div style="width:112px"><label>Timestamp (s)</label><input type="text" id="retake-sec" value="${S.sec.toFixed(2)}" placeholder="42.50"></div>
          <div style="flex:1;min-width:200px"><label>Edit Note</label><input type="text" id="video-note" placeholder="Retake note at this timecode..."></div>
        </div>
        <div class="actions">
          <button class="btn warn" onclick="markRetake('${ep.id}')">Mark Needs Edits</button>
          ${ep.review_status==='retake'?`<button class="btn" onclick="clearRetake('${ep.id}')">Clear Retake</button>`:''}
          <button class="btn primary" onclick="copyVideoPrompt('${ep.id}')">Copy ${S.handoff?.producer||'Agent'} Prompt</button>
        </div>
        <hr class="divider">
        <div class="row">
          <div class="actions">
            <select id="cut-sel" style="width:auto">
              <option value="tiktok" ${hasTikTok?'':'disabled'}>TikTok.mp4</option>
              <option value="scored" ${hasScored?'':'disabled'}>Scored.mp4</option>
              <option value="both" ${hasTikTok&&hasScored?'':'disabled'}>Both cuts</option>
            </select>
            <label class="muted" style="display:flex;align-items:center;gap:6px;cursor:pointer"><input type="checkbox" id="copy-mode" checked> Keep copy in review/</label>
          </div>
          <button class="btn ok" onclick="approveVideo('${ep.id}')" ${ep.review_status==='retake'||ep.stale_sources.length?'disabled':''}>Approve to Ready-to-Publish</button>
        </div>
        <hr class="divider">
        <h4 class="section-h" style="margin-bottom:8px">Video Notes</h4>
        ${renderNotes(ep,'video')}
      </div>
      ${f.storyboard?`<div class="box"><div class="row" style="margin-bottom:8px"><h4 class="section-h">20-Panel Storyboard</h4><span class="muted">Click to inspect full size</span></div><img class="board-img" src="${f.storyboard.url}" onclick="zoomImg('${f.storyboard.url}')" alt="Storyboard"></div>`:''}
    </div>
  </div>`;
}

function renderReadyTab(ep){
  const f=ep.ready_files||{};
  const vUrl=(f.tiktok&&f.tiktok.url)||(f.scored&&f.scored.url)||'';
  return `
  <div class="toolbar">
    <div class="actions">
      <span class="title-lg">${esc(ep.slug)}</span>
      <span class="mono-meta">Approved ${esc(ep.ready_approved_at||'')}</span>
      ${ep.ready_hashes_ok?pill('approved','SHA-256 Verified'):pill('retake',ep.ready_hash_errors.join(', ')||'Unverified')}
    </div>
    <div class="actions">
      <button class="btn ${S.safe?'primary':'ghost'}" id="btn-safe" onclick="toggleSafe()">3:4 Crop Guide</button>
      <button class="btn primary" onclick="copyText('${esc(ep.ready_folder)}')">Copy Folder Path</button>
    </div>
  </div>
  <div class="split">
    <div class="box">
      <div class="player-wrap">${vUrl?`<video id="vid" controls playsinline preload="metadata" src="${vUrl}"></video>`:'<div class="muted" style="padding:24px">No MP4</div>'}${safeOverlayHtml()}</div>
    </div>
    <div class="stacked">
      <div class="box">
        <div class="thumb-grid">
          <div><h4 class="section-h" style="margin-bottom:8px">Cover Thumbnail</h4>${f.thumbnail?`<div class="thumb-box"><img src="${f.thumbnail.url}" onclick="zoomImg('${f.thumbnail.url}')" style="cursor:zoom-in" alt="Cover">${safeOverlayHtml(true)}</div>`:'<div class="muted">No thumbnail.png</div>'}</div>
          <div><h4 class="section-h" style="margin-bottom:8px">Storyboard</h4>${f.storyboard?`<img class="board-img" src="${f.storyboard.url}" onclick="zoomImg('${f.storyboard.url}')" alt="Storyboard">`:'<div class="muted">No storyboard.jpg</div>'}</div>
        </div>
      </div>
      <div class="box">
        <div class="row" style="margin-bottom:8px"><h4 class="section-h">Mark as Published</h4><span class="muted">Moves files to published-videos/</span></div>
        <div class="field"><label>TikTok URL (optional)</label><input type="text" id="pub-url" placeholder="https://www.tiktok.com/@.../video/..."></div>
        <div class="row">
          <label class="muted" style="display:flex;align-items:center;gap:6px;cursor:pointer"><input type="checkbox" id="pub-clean-review"> Also remove duplicate copy in review/</label>
          <button class="btn primary" onclick="markPublished('${ep.id}')">Mark as Published</button>
        </div>
      </div>
      <div class="box">
        <div class="row" style="margin-bottom:8px"><h4 class="section-h">Upload Caption &amp; Notes</h4><button class="btn ghost" onclick="copyText(el('upload-txt-pre').textContent,'Copied upload caption')">Copy Text</button></div>
        <pre class="upload-pre" id="upload-txt-pre">${esc(f.upload_text||'No tiktok-upload.txt')}</pre>
      </div>
    </div>
  </div>`;
}

function renderPublishedTab(ep){
  const f=ep.published_files||{};
  const vUrl=(f.tiktok&&f.tiktok.url)||(f.scored&&f.scored.url)||'';
  return `
  <div class="toolbar">
    <div class="actions">
      <span class="title-lg">${esc(ep.slug)}</span>
      ${ep.published_at?`<span class="mono-meta">Published ${esc(ep.published_at)}</span>`:''}
      ${ep.published_has_mp4?pill('approved',`Local MP4 · ${fmtBytes(ep.published_media_bytes)}`):pill('info','Cloud Only · Local MP4 Cleared')}
    </div>
    <div class="actions">
      ${ep.published_url?`<a class="btn ghost" href="${esc(ep.published_url)}" target="_blank" rel="noopener">Open TikTok URL</a>`:''}
      <button class="btn primary" onclick="copyText('${esc(ep.published_folder)}')">Copy Folder Path</button>
    </div>
  </div>
  <div class="split">
    <div class="box">
      ${vUrl
        ?`<div class="player-wrap"><video id="vid" controls playsinline preload="metadata" src="${vUrl}"></video></div>`
        :`<div class="subpanel" style="text-align:center;padding:24px 16px">
            <div class="pill info" style="margin-bottom:10px">Cloud Archived</div>
            <div style="font-weight:600;margin-bottom:6px">Local MP4 files cleared</div>
            <div class="muted">TikTok holds your video. Manifest and upload receipt remain saved locally.</div>
          </div>`}
    </div>
    <div class="stacked">
      <div class="box">
        <div class="row" style="margin-bottom:8px">
          <h4 class="section-h">Google Drive Backup &amp; Storage Cleanup</h4>
          <span class="mono-meta">${ep.published_has_mp4?`${fmtBytes(ep.published_media_bytes)} MP4 + receipts`:'0 B MP4 · Receipts kept'}</span>
        </div>
        <div class="muted" style="margin-bottom:10px">Copy the <code class="mono-meta">published-videos/${esc(ep.slug)}</code> folder to Google Drive if you want an offline backup, or clear heavy local MP4s once uploaded to TikTok.</div>
        <div class="row" style="margin-bottom:10px">
          <label class="muted" style="display:flex;align-items:center;gap:6px;cursor:pointer"><input type="checkbox" id="purge-review" ${ep.has_review?'checked':''}> Also delete duplicate review/ folder</label>
          <label class="muted" style="display:flex;align-items:center;gap:6px;cursor:pointer"><input type="checkbox" id="purge-audio"> Also clear work/audio/ cache</label>
        </div>
        <div class="actions">
          <button class="btn ghost" onclick="copyText('${esc(ep.published_folder)}')">Copy published-videos Path</button>
          <button class="btn bad" onclick="purgePublished('${ep.id}',${ep.published_media_bytes})" ${ep.published_has_mp4||ep.has_review?'':'disabled'}>Delete Local Media</button>
        </div>
      </div>
      <div class="box">
        <div class="thumb-grid">
          <div><h4 class="section-h" style="margin-bottom:8px">Cover Thumbnail</h4>${f.thumbnail?`<div class="thumb-box"><img src="${f.thumbnail.url}" onclick="zoomImg('${f.thumbnail.url}')" style="cursor:zoom-in" alt="Cover"></div>`:'<div class="muted">No thumbnail.png</div>'}</div>
          <div><h4 class="section-h" style="margin-bottom:8px">Storyboard</h4>${f.storyboard?`<img class="board-img" src="${f.storyboard.url}" onclick="zoomImg('${f.storyboard.url}')" alt="Storyboard">`:'<div class="muted">No storyboard.jpg</div>'}</div>
        </div>
      </div>
      <div class="box">
        <div class="row" style="margin-bottom:8px"><h4 class="section-h">Upload Caption &amp; Receipt</h4><button class="btn ghost" onclick="copyText(el('upload-txt-pre').textContent,'Copied upload caption')">Copy Text</button></div>
        <pre class="upload-pre" id="upload-txt-pre">${esc(f.upload_text||'No tiktok-upload.txt')}</pre>
      </div>
    </div>
  </div>`;
}

function renderScrappedTab(ep){
  const archives=ep.scrapped_archives||[];
  return `
  <div class="toolbar">
    <div class="actions">
      <span class="title-lg">${esc(ep.slug)}</span>
      ${pill('retake','Scrapped')}
      ${pill('info',`Script: ${ep.script_status}`)}
      ${pill('info',`${archives.length} archived cut(s)`)}
    </div>
    <button class="btn ok" onclick="restoreEp('${ep.id}')">Restore Script &amp; Video</button>
  </div>
  <div class="split">
    <div class="box">
      <h4 class="section-h" style="margin-bottom:8px">Archived Review Folders (work/scrapped/)</h4>
      ${archives.length?archives.map(a=>`<div class="note-item"><span class="mono-meta">${esc(a)}</span></div>`).join(''):'<div class="muted">No archived review renders for this episode.</div>'}
      <hr class="divider">
      <h4 class="section-h" style="margin-bottom:8px">All Logged Notes</h4>
      ${renderNotes(ep,'')}
    </div>
    <div class="box cue-scroll">
      <table class="cue-table"><thead><tr><th style="width:52px">#</th><th style="width:84px">Time</th><th>Scrapped Script Lines</th></tr></thead><tbody>
      ${ep.cues.map(c=>`<tr><td class="mono-meta">${c.index+1}</td><td class="mono-meta">${c.start.toFixed(2)}s</td><td>${esc(c.text)}</td></tr>`).join('')}
      </tbody></table>
    </div>
  </div>`;
}

function buildResearchPrompt(){
  const pc=S.pc;
  const starter=pc.starter==='Custom...'?(pc.customStarter.trim()||'In this town,'):pc.starter;
  const hookLine=pc.premise.trim()?`${starter} ${pc.premise.trim()}`:`${starter} <core premise>`;
  const genres=[...pc.genres,pc.customGenre.trim()].filter(Boolean).join(', ')||'Open genre';
  const formatTxt=pc.format==='series'?`${pc.parts}-part series (60 to 89 seconds per part, each with its own payoff)`:'Standalone video (60 to 85 seconds)';
  const sourceDesc=pc.sourceMode==='original'?'Original idea only (no borrowed characters or lore)':
    (pc.sourceMode==='media'?`Based on mechanics from existing media (${pc.mediaTypes.join(', ')}${pc.mediaTitles.trim()?': '+pc.mediaTitles.trim():''})`:
    `Hybrid combining my concept with mechanics from existing media (${pc.mediaTypes.join(', ')}${pc.mediaTitles.trim()?': '+pc.mediaTitles.trim():''})`);
  const attachTxt=pc.attachedResearch.length?`Attached existing research: ${pc.attachedResearch.join(', ')}`:'No prior research files attached yet.';
  const manualTxt=pc.manualIdea.trim()?`Creator idea / constraints: ${pc.manualIdea.trim()}`:'';
  return [
    S.handoff?`${S.handoff.producer}: research and pitch only. ${S.handoff.writer} handles the selected script.`:'',
    'Read AGENTS.md, STATUS.md, and .agents/skills/media-researcher/SKILL.md. Run studio.cmd src/review_app.py --inbox first.',
    `Concept seed: "${hookLine}"`,
    `Format and voice: ${formatTxt}; voice='${pc.voice}'.`,
    `Genre focus: ${genres}.`,
    `Idea source: ${sourceDesc}.`,
    manualTxt,
    attachTxt,
    'Tasks:',
    '1. Research the requested genre online once for the batch. Save citations and story mechanics in studio/Roblox Studio/research/<slug>-research.md.',
    '2. Present at least five distinct original pitches. Keep the broad premise recognizable, but invent the cast, world, rule details, choices, scenes and endings. Reject renamed retellings.',
    '3. Append cards to the JSON array in work/pitch-options.json (create if absent). Follow the media researcher schema: id, title, hook starting with "In this town,", genre, source_mode, media_refs, one_sentence_rule, beats (four visual beats including a choice), twist (pay off a clue), research_file, notes (part plan, atmosphere and music suggestion).',
    S.handoff?`Export only this batch to ${S.handoff.brief}: run studio.cmd src/review_app.py --script-brief followed by all new pitch IDs in presentation order. Give me the file for ${S.handoff.writer}.`:'',
    '4. Recommend one and explain why. Stop for my shortlist or selection. No scripts or production until I choose.'
  ].filter(Boolean).join('\n');
}

function buildFinalPrompt(){
  const pc=S.pc;
  const d=pc.draftPitch;
  const formatTxt=pc.format==='series'?`${pc.parts}-part series (60 to 89 seconds per part, each with its own payoff)`:'Standalone episode (60 to 85 seconds)';
  const attach=new Set(pc.attachedResearch);
  if(d.research_file) attach.add(d.research_file);
  const resList=[...attach];
  return [
    S.handoff?S.handoff.instructions:'Read AGENTS.md, STATUS.md, and Creative direction in studio/Roblox Studio/Welcome.md. Run studio.cmd src/review_app.py --inbox first.',
    `Build scripts only for the selected pitch (${formatTxt}, voice='${pc.voice}'):`,
    `Title: ${d.title}`,
    d.genre?`Genre: ${d.genre}`:'',
    `Open narration at zero with "In this town,". Hook idea: ${d.hook||pc.premise}`,
    d.one_sentence_rule?`One-sentence rule: ${d.one_sentence_rule}`:'',
    d.beats?`Cause-and-effect beats:\n${d.beats}`:'',
    d.twist?`Payoff / twist: ${d.twist}`:'',
    d.notes?`Part plan, atmosphere and music suggestions: ${d.notes}\nUse the selected format and part count above. Save any extra sequel ideas for later.`:'',
    pc.manualIdea.trim() && pc.manualIdea.trim()!==d.notes?`Additional creator notes: ${pc.manualIdea.trim()}`:'',
    'Use only the broad premise of any reference. Invent the cast, world, scenes, dialogue and payoff.',
    resList.length?`Reference research notes: ${resList.join(', ')}`:'',
    ...(S.handoff?[
      d.id?`Save the draft to ${draftPath(d.id)} or return Markdown in chat.`:'Return the draft in chat as Markdown.',
      `Return it to ${S.handoff.producer} for review. Selection is not script approval.`
    ]:[
      'Pass the 5-point Story Clarity Audit and an independent cold read on narration alone (.agents/skills/media-researcher/SKILL.md). Remove filler with /unslop if available.',
      'Register the script in src/productions/catalog.py. Run studio.cmd src/check.py <id>, update the private episode note and run studio.cmd src/publish.py sync.',
      'Stop for Script Review. No audio or scene production before owner approval.'
    ])
  ].filter(Boolean).join('\n\n');
}

function draftPath(id){
  return `work/${S.handoff.writer.toLowerCase()}-${id}-scripts.md`;
}

function copyIntakePrompt(){
  const d=S.pc.draftPitch;
  window.copyText([
    `${S.handoff.producer}: review ${S.handoff.writer}'s draft of "${d.title}" from ${d.id?draftPath(d.id)+' or ':''}the attached Markdown. Read AGENTS.md and STATUS.md.`,
    `Use the existing research. Check story logic and timing with voice='${S.pc.voice}'. Run the clarity audit and a narration-only cold read. Return wording fixes to ${S.handoff.writer}.`,
    'Register the script in src/productions/catalog.py, update the episode note and run studio.cmd src/check.py <id> and studio.cmd src/publish.py sync.',
    'Stop for owner script approval before audio or scene production. A finished cut needs separate approval.'
  ].join('\n'),'Copied draft review prompt');
}

function renderCreatorTab(){
  const pc=S.pc, d=pc.draftPitch;
  const starterOpts=['In this town,','In this world,','In this school,','Custom...'];
  const showMedia=pc.sourceMode!=='original';
  return `
  <div class="toolbar">
    <div class="actions">
      <span class="title-lg">Prompt Creator</span>
      <span class="muted">${S.handoff?`${S.handoff.producer} prepares ${S.handoff.brief}. ${S.handoff.writer} writes scripts only.`:'Single agent: research, script and produce.'} Compare at least five pitches before choosing.</span>
    </div>
    <div class="actions">
      <button class="btn primary" onclick="newPitchCard()">+ New Idea Card</button>
      <button class="btn ghost" onclick="load(true)">Refresh Pitches</button>
    </div>
  </div>
  <div class="split-wide">
    <div class="box">
      <h4 class="section-h" style="margin-bottom:10px">Stage 1 · ${S.handoff?S.handoff.producer+' · ':''}Research &amp; pitches</h4>
      <div class="field">
        <label>Concept Seed &amp; Premise</label>
        <div class="row">
          <select style="width:155px" onchange="pcSet('starter',this.value)">
            ${starterOpts.map(o=>`<option value="${esc(o)}" ${pc.starter===o?'selected':''}>${esc(o)}</option>`).join('')}
          </select>
          <input type="text" style="flex:1;min-width:210px" value="${esc(pc.premise)}" placeholder="e.g. no one opens their curtains after the siren..." oninput="pcInput('premise',this.value)">
        </div>
        ${pc.starter==='Custom...'?`<input type="text" style="margin-top:6px" value="${esc(pc.customStarter)}" placeholder="Custom starter (e.g. In this city,)" oninput="pcInput('customStarter',this.value)">`:''}
        ${pc.starter!=='In this town,'?'<div class="muted" style="margin-top:5px">The seed can vary. Finished hooks still start with "In this town,".</div>':''}
      </div>
      <div class="row field">
        <div style="flex:1">
          <label>Format</label>
          <select onchange="pcSet('format',this.value)">
            <option value="standalone" ${pc.format==='standalone'?'selected':''}>Standalone (60-85s)</option>
            <option value="series" ${pc.format==='series'?'selected':''}>Series (60-89s each)</option>
          </select>
        </div>
        ${pc.format==='series'?`<div style="width:110px"><label>Parts</label><select onchange="pcSet('parts',Number(this.value))">${[2,3,4].map(n=>`<option value="${n}" ${pc.parts===n?'selected':''}>${n} parts</option>`).join('')}</select></div>`:''}
        <div style="width:145px">
          <label>Voice</label>
          <select onchange="pcSet('voice',this.value)">
            <option value="classic" ${pc.voice==='classic'?'selected':''}>classic (1.3x)</option>
            <option value="adam" ${pc.voice==='adam'?'selected':''}>adam (1.0x)</option>
          </select>
        </div>
      </div>
      <div class="field">
        <label>Genres</label>
        <div class="chips">${GENRE_OPTS.map(g=>`<button type="button" class="chip ${pc.genres.includes(g)?'on':''}" onclick="toggleChip('genres','${esc(g)}')">${esc(g)}</button>`).join('')}</div>
        <input type="text" value="${esc(pc.customGenre)}" placeholder="Optional extra genre or tone..." oninput="pcInput('customGenre',this.value)">
      </div>
      <div class="field">
        <label>Idea Source</label>
        <div class="chips">
          ${[['original','Original idea'],['media','Based on existing media'],['hybrid','My idea + media research']].map(([k,lbl])=>
            `<button type="button" class="chip ${pc.sourceMode===k?'on':''}" onclick="pcSet('sourceMode','${k}')">${lbl}</button>`
          ).join('')}
        </div>
      </div>
      ${showMedia?`
      <div class="field">
        <label>Media Types &amp; Specific Works</label>
        <div class="chips">${MEDIA_OPTS.map(m=>`<button type="button" class="chip ${pc.mediaTypes.includes(m)?'on':''}" onclick="toggleChip('mediaTypes','${esc(m)}')">${esc(m)}</button>`).join('')}</div>
        <input type="text" value="${esc(pc.mediaTitles)}" placeholder="Specific games, creepypastas, books, shows, anime..." oninput="pcInput('mediaTitles',this.value)">
      </div>`:''}
      <div class="field">
        <label>Manual Idea, Rules, or Constraints</label>
        <textarea rows="3" placeholder="Enter your own premise, key props, or visual rules..." oninput="pcInput('manualIdea',this.value)">${esc(pc.manualIdea)}</textarea>
      </div>
      ${S.research.length?`<div class="field"><label>Attach Saved Research Notes</label>
        ${S.research.map(r=>`<label style="display:flex;align-items:flex-start;gap:8px;font-weight:400;margin:4px 0;color:var(--text)"><input type="checkbox" style="margin-top:3px" ${pc.attachedResearch.includes(r.rel_path)?'checked':''} onchange="toggleResearch('${esc(r.rel_path)}')"><span>${esc(r.name)} <span class="muted">(${esc(r.title)})</span></span></label>`).join('')}
      </div>`:''}
      <hr class="divider">
      <div class="row" style="margin-bottom:8px"><h4 class="section-h">Research &amp; Pitch Prompt</h4>
        <button class="btn primary" onclick="copyText(el('research-prompt-box').value,'Copied research prompt')">Copy Research Prompt</button>
      </div>
      <textarea id="research-prompt-box" class="prompt-out" rows="7" readonly>${esc(buildResearchPrompt())}</textarea>
    </div>
    <div class="box">
      <h4 class="section-h" style="margin-bottom:8px">Stage 2 · ${S.handoff?S.handoff.writer+' · ':''}Choose a pitch for scripting</h4>
      <div class="chips" style="margin-bottom:12px">
        ${S.pitches.length?S.pitches.map(p=>`<button type="button" class="chip ${p.id===S.pitchId?'on':''}" onclick="selectPitch('${p.id}')">${esc(p.title)}</button>`).join(''):'<span class="muted">No saved pitches yet. Run Stage 1 with /media-researcher or click + New Idea Card.</span>'}
      </div>
      ${d?`
      <div class="subpanel pitch-card" style="margin-bottom:14px">
        <div class="row field"><div style="flex:1"><label>Pitch Title</label><input type="text" value="${esc(d.title)}" oninput="editPitch('title',this.value)"></div>
          <div style="flex:1"><label>Genre</label><input type="text" value="${esc(d.genre||'')}" oninput="editPitch('genre',this.value)"></div></div>
        <div class="field"><label>Opening Hook</label><textarea rows="2" oninput="editPitch('hook',this.value)">${esc(d.hook||'')}</textarea></div>
        <div class="field"><label>One-Sentence Rule</label><textarea rows="2" oninput="editPitch('one_sentence_rule',this.value)">${esc(d.one_sentence_rule||'')}</textarea></div>
        <div class="field"><label>Cause-and-Effect Beats</label><textarea rows="5" oninput="editPitch('beats',this.value)">${esc(d.beats||'')}</textarea></div>
        <div class="field"><label>Payoff / Twist</label><textarea rows="2" oninput="editPitch('twist',this.value)">${esc(d.twist||'')}</textarea></div>
        <div class="field"><label>Research Note Path</label><input type="text" value="${esc(d.research_file||'')}" oninput="editPitch('research_file',this.value)"></div>
        <div class="field"><label>Part Plan, Atmosphere &amp; Music</label><textarea rows="3" oninput="editPitch('notes',this.value)">${esc(d.notes||'')}</textarea></div>
        <div class="actions">
          <button class="btn ok" onclick="savePitch()">Save Pitch Changes</button>
          ${d._unsaved?'':`<button class="btn ghost-bad" onclick="deletePitch('${d.id}')">Delete Card</button>`}
        </div>
      </div>
      <div class="row" style="margin-bottom:8px"><h4 class="section-h">Script prompt</h4>
        <button class="btn ok" onclick="copyText(el('final-prompt-box').value,'Copied script prompt')">Copy ${S.handoff?.writer||'Script'} Prompt</button>
      </div>
      <textarea id="final-prompt-box" class="prompt-out" rows="11" readonly>${esc(buildFinalPrompt())}</textarea>
      ${S.handoff?`<div class="row" style="margin-top:10px"><span>After ${S.handoff.writer} returns the draft</span>
        <button class="btn ghost" onclick="copyIntakePrompt()">Copy ${S.handoff.producer} Review Prompt</button></div>`:''}`
      :S.pitches.length?'<p class="muted">Choose a card to see its story, part plan and music suggestions. Nothing is selected yet.</p>':''}
    </div>
  </div>`;
}

function render(){
  renderRail();
  const main=el('main');
  if(S.tab==='creator'){main.innerHTML=renderCreatorTab();return;}
  const ep=listForTab().find(e=>e.id===S.id);
  if(!ep){main.innerHTML='<div class="box muted">Select an item from the left queue, or switch tabs above to inspect another stage.</div>';return;}
  if(S.tab==='scripts') main.innerHTML=renderScriptTab(ep);
  else if(S.tab==='review') main.innerHTML=renderDailiesTab(ep);
  else if(S.tab==='published') main.innerHTML=renderPublishedTab(ep);
  else if(S.tab==='scrapped') main.innerHTML=renderScrappedTab(ep);
  else main.innerHTML=renderReadyTab(ep);
}

window.selectEp=id=>{S.id=id;S.cue=null;S.sec=0;render();};
window.pinCue=i=>{S.cue=i;render();el('script-note')?.focus();};
window.setLayout=l=>{S.layout=l;render();};
window.toggleSafe=()=>{
  S.safe=!S.safe;
  document.querySelectorAll('.safe-overlay').forEach(x=>x.classList.toggle('on',S.safe));
  const b=el('btn-safe');
  if(b){b.classList.toggle('primary',S.safe);b.classList.toggle('ghost',!S.safe);}
};
window.zoomImg=u=>{el('modal-img').src=u;el('modal').style.display='flex';};
window.copyText=async(t,msg='Copied folder path')=>{try{await navigator.clipboard.writeText(t);toast(msg);}catch{toast(t);}};
window.copyScriptPrompt=id=>{
  const ep=(S.data.episodes||[]).find(e=>e.id===id);if(!ep)return;
  const open=(ep.notes||[]).filter(n=>n.kind==='script'&&n.status==='open');
  if(S.handoff&&needsWriter(ep)){
    const revision=[
      S.handoff.instructions,
      `Revise only the requested lines for ${ep.slug} (${ep.duration}s, voice='${ep.voice}'). Preserve unaffected cues.`,
      ...ep.cues.map(c=>`${c.index+1}. ${c.start}s: ${c.text}`),
      ...open.map(n=>`[${n.anchor}] ${n.text}`),
      open.length?'':'Ask for the intended changes before rewriting.',
      `Return the revised draft in Markdown to ${S.handoff.producer} for a new script review.`
    ];
    return window.copyText(revision.join('\n'),'Copied script revision prompt');
  }
  const lines=[
    'Read AGENTS.md and run studio.cmd src/review_app.py --inbox.',
    ...(S.handoff?[`${S.handoff.producer}: handle script checks and production. Send any wording changes to ${S.handoff.writer}.`]:[]),
    `Episode: ${ep.id} (${ep.slug}) | Script status: ${ep.script_status}`,
    `Files: src/productions/catalog.py and studio/Roblox Studio/episodes/${ep.slug}.md`,
    open.length?'Open script edit notes:\n'+open.map(n=>`- [${n.anchor}] ${n.text}`).join('\n'):
      (ep.has_ready||ep.is_published?'This cut is already approved. Do not rebuild without a new request.':
        ep.script_status==='approved'?'Script is APPROVED. Build missing audio and scenes, verify and leave the cut in review/.':
        'Check clarity and timing. Stop for owner script approval before audio or scene work.'),
    `After changes, run studio.cmd src/check.py ${ep.id} and sync.`
  ];
  window.copyText(lines.join('\n'),'Copied script agent prompt');
};
window.copyVideoPrompt=id=>{
  const ep=(S.data.episodes||[]).find(e=>e.id===id);if(!ep)return;
  const open=(ep.notes||[]).filter(n=>n.kind==='video'&&n.status==='open');
  const lines=[
    'Read AGENTS.md and run studio.cmd src/review_app.py --inbox.',
    ...(S.handoff?[`${S.handoff.producer}: handle video retakes. Return script changes to ${S.handoff.writer} for fresh script approval.`]:[]),
    `Episode: ${ep.id} (${ep.slug}) | Review status: ${ep.review_status}`,
    open.length?'Fix these timestamped video retakes:\n'+open.map(n=>`- [${n.anchor}] ${n.text}`).join('\n'):'No open video retake notes logged.',
    'Keep Roblox block arms only. Verify preview storyboard, render TikTok.mp4, run FFmpeg check, and leave in review/ for Dailies Review.'
  ];
  window.copyText(lines.join('\n'),'Copied dailies agent prompt');
};
window.pcSet=(k,v)=>{S.pc[k]=v;render();};
window.pcInput=(k,v)=>{
  S.pc[k]=v;
  const r=el('research-prompt-box'),f=el('final-prompt-box');
  if(r)r.value=buildResearchPrompt();
  if(f)f.value=buildFinalPrompt();
};
window.toggleChip=(k,v)=>{
  const arr=S.pc[k], i=arr.indexOf(v);
  if(i>=0)arr.splice(i,1);else arr.push(v);
  render();
};
window.toggleResearch=p=>{
  const arr=S.pc.attachedResearch, i=arr.indexOf(p);
  if(i>=0)arr.splice(i,1);else arr.push(p);
  render();
};
window.selectPitch=pid=>{
  S.pitchId=pid;
  const found=S.pitches.find(p=>p.id===pid);
  S.pc.draftPitch=found?{...found}:null;
  render();
};
window.editPitch=(k,v)=>{
  if(!S.pc.draftPitch)return;
  S.pc.draftPitch[k]=v;
  const f=el('final-prompt-box');
  if(f)f.value=buildFinalPrompt();
};
window.newPitchCard=()=>{
  const pc=S.pc, starter=pc.starter==='Custom...'?(pc.customStarter.trim()||'In this town,'):pc.starter;
  const hook=pc.premise.trim()?`${starter} ${pc.premise.trim()}`:`${starter} ...`;
  S.pitchId='new-draft';
  S.pc.draftPitch={
    id:'',title:pc.premise.trim()?pc.premise.trim().slice(0,40):'New Episode Concept',
    hook,genre:[...pc.genres,...(pc.customGenre.trim()?[pc.customGenre.trim()]:[])].join(', '),
    source_mode:pc.sourceMode,media_refs:pc.mediaTitles,
    one_sentence_rule:hook,beats:'',twist:'',research_file:pc.attachedResearch[0]||'',notes:pc.manualIdea,_unsaved:true
  };
  render();
};
window.savePitch=async()=>{
  if(!S.pc.draftPitch)return;
  try{
    const res=await api('/api/pitches',S.pc.draftPitch);
    S.pitchId=res.pitch.id;S.pc.draftPitch={...res.pitch};
    toast('Saved pitch card to work/pitch-options.json');
    await load(true);
  }catch(e){toast(e.message,true);}
};
window.deletePitch=async pid=>{
  try{
    await api(`/api/pitches/${pid}/delete`,{});
    toast('Deleted pitch card');S.pitchId=null;S.pc.draftPitch=null;
    await load(false);
  }catch(e){toast(e.message,true);}
};
window.pinTime=()=>{const v=el('vid');if(v){S.sec=v.currentTime||0;}const inp=el('retake-sec');if(inp)inp.value=S.sec.toFixed(2);updateTc();el('video-note')?.focus();};

window.decideScript=async(id,decision)=>{
  const note=el('script-note')?.value||'';
  try{
    await api(`/api/script/${id}/decision`,{decision,cue_index:S.cue,note});
    toast(`Script marked ${decision}`);await load(true);
  }catch(e){
    if(e.data?.warnings_only && confirm(e.message+'\n\nApprove anyway?')){
      await api(`/api/script/${id}/decision`,{decision,cue_index:S.cue,note,allow_warnings:true});
      toast('Script approved with warnings');await load(true);
    }else toast(e.message,true);
  }
};
window.markRetake=async id=>{
  const text=el('video-note')?.value||'';
  const seconds=parseFloat(el('retake-sec')?.value||S.sec||0);
  try{await api(`/api/video/${id}/retake`,{seconds,text});toast('Retake logged and approval gated');await load(true);}
  catch(e){toast(e.message,true);}
};
window.clearRetake=async id=>{
  try{await api(`/api/video/${id}/clear-retake`,{});toast('Retake cleared');await load(true);}
  catch(e){toast(e.message,true);}
};
window.toggleNote=async(id,nid)=>{
  try{await api(`/api/notes/${id}/${nid}/toggle`,{});await load(true);}
  catch(e){toast(e.message,true);}
};
window.approveVideo=async id=>{
  const cut=el('cut-sel')?.value||'tiktok';
  const copy=Boolean(el('copy-mode')?.checked);
  try{await api(`/api/video/${id}/approve`,{cut,copy});toast('Promoted to ready-to-publish');await load(true);}
  catch(e){toast(e.message,true);}
};
window.scrapScript=async id=>{
  const note=el('script-note')?.value||'';
  if(!confirm('Scrap this script and move it to the Scrapped tab?'))return;
  try{await api(`/api/script/${id}/decision`,{decision:'scrapped',cue_index:S.cue,note});toast('Script moved to Scrapped');await load(false);}
  catch(e){toast(e.message,true);}
};
window.scrapVideo=async(id,withScript)=>{
  const msg=withScript?'Scrap this video cut AND its script (archived cleanly under work/scrapped/)?':'Scrap this video cut (moved safely to work/scrapped/)?';
  if(!confirm(msg))return;
  const reason=el('video-note')?.value||'';
  const v=el('vid');if(v){v.pause();v.removeAttribute('src');v.load();}
  try{await api(`/api/video/${id}/scrap`,{reason,scrap_script:withScript});toast('Archived to work/scrapped/');await load(false);}
  catch(e){toast(e.message,true);}
};
window.restoreEp=async id=>{
  try{await api(`/api/episode/${id}/restore`,{restore_video:true,restore_script:true});toast('Restored to active queue');await load(false);}
  catch(e){toast(e.message,true);}
};
async function releaseVideoLock(){
  const v=el('vid');
  if(v){v.pause();v.removeAttribute('src');v.load();await new Promise(r=>setTimeout(r,80));}
}
window.markPublished=async id=>{
  const url=el('pub-url')?.value||'';
  const clean_review=Boolean(el('pub-clean-review')?.checked);
  await releaseVideoLock();
  try{await api(`/api/video/${id}/publish`,{url,clean_review});toast('Moved to published-videos/');await load(false);}
  catch(e){toast(e.message,true);}
};
window.purgePublished=async(id,mp4Bytes)=>{
  const clean_review=Boolean(el('purge-review')?.checked);
  const clean_audio=Boolean(el('purge-audio')?.checked);
  if(!confirm(`Delete local MP4 files (${fmtBytes(mp4Bytes)} + selected caches)?\n\nmanifest.json, tiktok-upload.txt, and Obsidian status ("published") will remain intact.`))return;
  await releaseVideoLock();
  try{const res=await api(`/api/video/${id}/purge-media`,{clean_review,clean_audio});toast(`Freed ${fmtBytes(res.freed_bytes)} of local storage`);await load(true);}
  catch(e){toast(e.message,true);}
};

document.querySelectorAll('.tab').forEach(b=>b.onclick=()=>{
  document.querySelectorAll('.tab').forEach(x=>x.classList.remove('active'));
  b.classList.add('active');S.tab=b.dataset.tab;S.cue=null;
  const list=listForTab();if(!list.some(e=>e.id===S.id))S.id=list[0]?.id||null;
  render();load(true);
});
el('btn-refresh').onclick=async()=>{
  try{await api('/api/sync',{});await load(true);toast('Synced folders, catalog, and vault');}
  catch(e){toast(e.message,true);}
};
window.stopServer=async()=>{
  if(!confirm('Stop the local review server?'))return;
  try{
    await api('/api/shutdown',{});
    document.body.innerHTML='<div style="padding:48px;font-family:var(--font);color:var(--text)"><h2>Server stopped</h2><p style="color:var(--muted)">You can close this browser tab, or double-click Open-Review-App.cmd again anytime.</p></div>';
  }catch(e){toast(e.message,true);}
};
document.addEventListener('click',ev=>{
  document.querySelectorAll('details.menu[open]').forEach(d=>{if(!d.contains(ev.target))d.open=false;});
});
document.addEventListener('keydown',ev=>{
  if(ev.key==='Escape'){
    el('modal').style.display='none';
    document.querySelectorAll('details.menu[open]').forEach(d=>{d.open=false;});
    return;
  }
  if(['INPUT','TEXTAREA','SELECT'].includes(document.activeElement?.tagName))return;
  const v=el('vid');if(!v)return;
  if(ev.code==='Space'){ev.preventDefault();v.paused?v.play():v.pause();}
  else if(ev.key==='j'||ev.key==='J'){v.currentTime=Math.max(0,v.currentTime-2);}
  else if(ev.key==='l'||ev.key==='L'){v.currentTime=Math.min(v.duration||999,v.currentTime+2);}
});
load();
</script>
</body>
</html>
"""


class ReviewHandler(BaseHTTPRequestHandler):
    protocol_version = 'HTTP/1.1'

    def log_message(self, fmt, *args):
        return

    def _send_json(self, status: int, payload: dict) -> None:
        raw = json.dumps(payload).encode('utf-8')
        self.send_response(status)
        self.send_header('Content-Type', 'application/json; charset=utf-8')
        self.send_header('Content-Length', str(len(raw)))
        self.send_header('Cache-Control', 'no-store')
        self.end_headers()
        self.wfile.write(raw)

    def _send_media(self, path: Path) -> None:
        size = path.stat().st_size
        ctype = _MIME_TYPES.get(path.suffix.lower()) or mimetypes.guess_type(str(path))[0] or 'application/octet-stream'
        range_hdr = self.headers.get('Range')
        start, end = 0, size - 1
        status = HTTPStatus.OK
        if range_hdr:
            m = _RANGE_RE.match(range_hdr.strip())
            if not m:
                self.send_response(HTTPStatus.REQUESTED_RANGE_NOT_SATISFIABLE)
                self.send_header('Content-Range', f'bytes */{size}')
                self.send_header('Content-Length', '0')
                self.end_headers()
                return
            a, b = m.group(1), m.group(2)
            if not a and b:
                suffix = min(int(b), size)
                start, end = max(0, size - suffix), size - 1
            elif a:
                start = int(a)
                end = min(int(b), size - 1) if b else size - 1
            if start >= size or start > end:
                self.send_response(HTTPStatus.REQUESTED_RANGE_NOT_SATISFIABLE)
                self.send_header('Content-Range', f'bytes */{size}')
                self.send_header('Content-Length', '0')
                self.end_headers()
                return
            status = HTTPStatus.PARTIAL_CONTENT

        length = end - start + 1
        self.send_response(status)
        self.send_header('Content-Type', ctype)
        self.send_header('Accept-Ranges', 'bytes')
        self.send_header('Content-Length', str(length))
        if status == HTTPStatus.PARTIAL_CONTENT:
            self.send_header('Content-Range', f'bytes {start}-{end}/{size}')
        self.end_headers()

        remaining = length
        try:
            with path.open('rb') as f:
                f.seek(start)
                while remaining > 0:
                    chunk = f.read(min(65536, remaining))
                    if not chunk:
                        break
                    self.wfile.write(chunk)
                    remaining -= len(chunk)
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            pass

    def do_GET(self):
        route = unquote(self.path.split('?', 1)[0])
        if route == '/':
            raw = _HTML.encode('utf-8')
            self.send_response(200)
            self.send_header('Content-Type', 'text/html; charset=utf-8')
            self.send_header('Content-Length', str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)
            return
        if route == '/api/episodes':
            with _STATE_LOCK:
                self._send_json(200, build_snapshot())
            return
        if route == '/api/inbox':
            with _STATE_LOCK:
                self._send_json(200, build_inbox())
            return
        if route == '/api/research':
            self._send_json(200, {'research': _list_research()})
            return
        if route == '/api/pitches':
            try:
                handoff = _script_handoff()
            except (ValueError, OSError) as exc:
                self._send_json(400, {'error': f'Check {HANDOFF_FILE}: {exc}'})
                return
            with _STATE_LOCK:
                self._send_json(200, {'pitches': _load_pitches(), 'handoff': handoff})
            return
        if route.startswith('/media/'):
            parts = route[len('/media/'):].split('/', 2)
            if len(parts) != 3:
                self._send_json(404, {'error': 'Not found'})
                return
            media_path = _resolve_media_path(*parts)
            if media_path is None:
                self._send_json(404, {'error': 'Media not found'})
                return
            self._send_media(media_path)
            return
        self._send_json(404, {'error': 'Not found'})

    def do_POST(self):
        route = unquote(self.path.split('?', 1)[0])
        length = int(self.headers.get('Content-Length', '0') or '0')
        raw = self.rfile.read(length) if length > 0 else b'{}'
        try:
            body = json.loads(raw.decode('utf-8')) if raw.strip() else {}
        except json.JSONDecodeError:
            self._send_json(400, {'ok': False, 'error': 'Invalid JSON'})
            return

        with _STATE_LOCK:
            try:
                if route.startswith('/api/script/') and route.endswith('/decision'):
                    ep_id = route[len('/api/script/'):-len('/decision')].strip('/')
                    status, payload = handle_script_decision(ep_id, body)
                elif route.startswith('/api/video/') and route.endswith('/retake'):
                    ep_id = route[len('/api/video/'):-len('/retake')].strip('/')
                    status, payload = handle_video_retake(ep_id, body)
                elif route.startswith('/api/video/') and route.endswith('/clear-retake'):
                    ep_id = route[len('/api/video/'):-len('/clear-retake')].strip('/')
                    status, payload = handle_clear_retake(ep_id)
                elif route.startswith('/api/video/') and route.endswith('/approve'):
                    ep_id = route[len('/api/video/'):-len('/approve')].strip('/')
                    status, payload = handle_video_approve(ep_id, body)
                elif route.startswith('/api/video/') and route.endswith('/publish'):
                    ep_id = route[len('/api/video/'):-len('/publish')].strip('/')
                    status, payload = handle_video_publish(ep_id, body)
                elif route.startswith('/api/video/') and route.endswith('/purge-media'):
                    ep_id = route[len('/api/video/'):-len('/purge-media')].strip('/')
                    status, payload = handle_video_purge(ep_id, body)
                elif route.startswith('/api/video/') and route.endswith('/scrap'):
                    ep_id = route[len('/api/video/'):-len('/scrap')].strip('/')
                    status, payload = handle_video_scrap(ep_id, body)
                elif route.startswith('/api/episode/') and route.endswith('/restore'):
                    ep_id = route[len('/api/episode/'):-len('/restore')].strip('/')
                    status, payload = handle_restore(ep_id, body)
                elif route == '/api/pitches':
                    status, payload = handle_upsert_pitch(body)
                elif route.startswith('/api/pitches/') and route.endswith('/delete'):
                    pid = route[len('/api/pitches/'):-len('/delete')].strip('/')
                    status, payload = handle_delete_pitch(pid)
                elif route.startswith('/api/notes/') and route.endswith('/toggle'):
                    inner = route[len('/api/notes/'):-len('/toggle')].strip('/').split('/', 1)
                    if len(inner) != 2:
                        status, payload = _json_error(404, 'Not found')
                    else:
                        status, payload = handle_toggle_note(inner[0], inner[1])
                elif route == '/api/sync':
                    _maybe_reload_catalog()
                    publish.sync_vault()
                    status, payload = 200, {'ok': True, 'snapshot': build_snapshot()}
                elif route == '/api/shutdown':
                    threading.Timer(0.15, self.server.shutdown).start()
                    status, payload = 200, {'ok': True, 'message': 'Shutting down review server'}
                else:
                    status, payload = _json_error(404, 'Unknown route')
            except KeyError as exc:
                status, payload = _json_error(404, str(exc))
            self._send_json(status, payload)


def _clean_browser_env() -> dict[str, str]:
    clean_env = os.environ.copy()
    for orig_key, target_key in (
        ('STUDIO_ORIG_USERPROFILE', 'USERPROFILE'),
        ('STUDIO_ORIG_APPDATA', 'APPDATA'),
        ('STUDIO_ORIG_LOCALAPPDATA', 'LOCALAPPDATA'),
        ('STUDIO_ORIG_TEMP', 'TEMP'),
        ('STUDIO_ORIG_TMP', 'TMP'),
    ):
        val = clean_env.get(orig_key)
        if val:
            clean_env[target_key] = val
    orig_home = clean_env.get('STUDIO_ORIG_HOME')
    if orig_home:
        clean_env['HOME'] = orig_home
    elif '.tools' in clean_env.get('HOME', '').lower():
        clean_env.pop('HOME', None)
    if '.tools' in clean_env.get('XDG_CACHE_HOME', '').lower():
        clean_env.pop('XDG_CACHE_HOME', None)
    return clean_env


def _open_browser(url: str) -> None:
    if sys.platform == 'win32':
        try:
            subprocess.Popen(
                ['cmd', '/c', 'start', '', url],
                env=_clean_browser_env(),
                creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0),
            )
            return
        except OSError:
            pass
    webbrowser.open(url)


def _probe_existing_server(url: str) -> tuple[bool, str]:
    try:
        with urllib.request.urlopen(f'{url}api/episodes', timeout=0.8) as resp:
            if resp.status != 200:
                return False, ''
            data = json.loads(resp.read().decode('utf-8'))
            return True, str(data.get('app_fingerprint', ''))
    except (OSError, urllib.error.URLError, ValueError):
        return False, ''


def _upgrade_or_reuse_existing(existing_url: str, open_browser: bool) -> bool:
    """Return True if an up-to-date instance was reused (caller should exit), False if replaced/upgraded."""
    alive, fp = _probe_existing_server(existing_url)
    if not alive:
        return False
    if fp == APP_FINGERPRINT:
        print(f'Review app is already running on {existing_url}', flush=True)
        if open_browser:
            _open_browser(existing_url)
        return True
    try:
        req = urllib.request.Request(
            f'{existing_url}api/shutdown', data=b'{}',
            headers={'Content-Type': 'application/json'}, method='POST',
        )
        with urllib.request.urlopen(req, timeout=1.0):
            pass
    except (OSError, urllib.error.URLError, ValueError):
        pass
    for _ in range(25):
        time.sleep(0.1)
        if not _probe_existing_server(existing_url)[0]:
            break
    print('Upgraded running review app to latest version.', flush=True)
    return False


def serve(port: int = 8765, open_browser: bool = True) -> ThreadingHTTPServer | None:
    if port != 0 and _upgrade_or_reuse_existing(f'http://127.0.0.1:{port}/', open_browser):
        return None
    try:
        server = ThreadingHTTPServer(('127.0.0.1', port), ReviewHandler)
    except OSError:
        if port != 0 and _upgrade_or_reuse_existing(f'http://127.0.0.1:{port}/', open_browser):
            return None
        raise
    actual_port = server.server_address[1]
    url = f'http://127.0.0.1:{actual_port}/'
    print(f'Review app listening on {url}', flush=True)
    if open_browser:
        threading.Timer(0.4, lambda: _open_browser(url)).start()
    return server


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--port', type=int, default=8765, help='Port on 127.0.0.1 (0 picks a free port)')
    cli.add_argument('--no-browser', action='store_true', help='Do not open browser automatically')
    mode = cli.add_mutually_exclusive_group()
    mode.add_argument('--inbox', action='store_true', help='Print actionable agent inbox and exit')
    mode.add_argument('--script-brief', nargs='+', metavar='ID', help='Export this pitch batch for the configured writer')
    cli.add_argument('--json', action='store_true', help='Output JSON when combined with --inbox')
    args = cli.parse_args()
    if args.script_brief:
        try:
            print(f'Wrote {_write_script_brief(args.script_brief)}')
        except (ValueError, OSError) as exc:
            cli.error(str(exc))
    elif args.inbox:
        inbox = build_inbox()
        print(json.dumps(inbox, indent=2) if args.json else format_inbox(inbox))
    else:
        httpd = serve(port=args.port, open_browser=not args.no_browser)
        if httpd is not None:
            try:
                httpd.serve_forever()
            except KeyboardInterrupt:
                httpd.shutdown()

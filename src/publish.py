"""Review staging, hash verification, and human approval promotion for TikTok uploads."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
import shutil
import sys

from stories import CATALOG, EPISODES, Episode, audio_dir, draft_path, get_episode, publish_dir, published_dir, review_dir
from review_store import digest, read_json

VAULT_ROOT = Path('studio/Roblox Studio')
EPISODE_NOTES_DIR = VAULT_ROOT / 'episodes'
STATUS_FILE = Path('STATUS.md')
TRACKED_ARTIFACTS = (
    'Scored.mp4',
    'TikTok.mp4',
    'YouTube.mp4',
    'storyboard.jpg',
    'storyboard-16x9.jpg',
    'frame1-hook.png',
    'impact-strips.jpg',
    'thumbnail.png',
    'thumbnail-youtube.png',
    'youtube-chapters.txt',
    'upload-package.json',
)
CUT_FILES = {
    'tiktok': ('TikTok.mp4',),
    'scored': ('Scored.mp4',),
    'youtube': ('YouTube.mp4',),
    'both': ('TikTok.mp4', 'Scored.mp4'),
    'all': ('TikTok.mp4', 'Scored.mp4', 'YouTube.mp4'),
}
TABLE_START = '<!-- STATUS_TABLE_START -->'
TABLE_END = '<!-- STATUS_TABLE_END -->'


def _now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace('+00:00', 'Z')


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open('rb') as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b''):
            h.update(chunk)
    return h.hexdigest()


def _rel(path: Path) -> str:
    try:
        return path.resolve().relative_to(Path.cwd().resolve()).as_posix()
    except ValueError:
        return path.as_posix()


def _scene_file(ep: Episode) -> Path | None:
    raw = ep.scene_module.strip().replace('\\', '/')
    candidates = [
        Path(raw),
        Path('src', raw),
        Path('src', *raw.split('.')).with_suffix('.js'),
        Path('src', *raw.split('.')).with_suffix('.py'),
    ]
    return next((p for p in candidates if p.is_file()), None)


def _source_files(ep: Episode) -> dict[str, float]:
    scene = _scene_file(ep)
    files = [CATALOG]
    if scene is not None:
        files.append(scene)
        if scene.suffix == '.json':
            data = read_json(scene, None)
            if isinstance(data, dict):
                if isinstance(data.get('module'), str) and data['module'].strip():
                    mod = Path('src', *data['module'].strip().split('.')).with_suffix('.py')
                    if mod.is_file():
                        files.append(mod)
                import designs
                seen: set[str] = set()
                for _, name in designs.needed(data):
                    if not name or name in seen:
                        continue
                    seen.add(name)
                    try:
                        design_path = designs.path(name)
                    except ValueError:
                        continue
                    if design_path.is_file():
                        files.append(design_path)
                        spec = read_json(design_path, None)
                        if isinstance(spec, dict):
                            for shape in spec.get('shapes') or []:
                                if isinstance(shape, dict) and shape.get('kind') == 'picture' and shape.get('file'):
                                    art = designs.folder() / str(shape['file'])
                                    if art.is_file():
                                        files.append(art)
                                        for kind in ('normal', 'rough', 'height'):
                                            comp = art.with_name(f'{art.stem}-{kind}.png')
                                            if comp.is_file():
                                                files.append(comp)
    return {_rel(p): p.stat().st_mtime for p in files if p.exists()}


def _design_hashes(ep: Episode) -> dict[str, str]:
    scene = _scene_file(ep)
    if scene is None or scene.suffix != '.json':
        return {}
    data = read_json(scene, None)
    if not isinstance(data, dict):
        return {}
    import designs
    out: dict[str, str] = {}
    for who, name in designs.needed(data):
        if not name or name in out:
            continue
        try:
            out[name] = designs.fingerprint(designs.load(name), plain=who.startswith('crowd '))
        except ValueError:
            continue
    return out


def _workspace_revision(ep):
    from review_speech import revision_path
    draft = read_json(draft_path(ep.id), None)
    takes = read_json(revision_path(ep), {})
    return digest([draft, takes]) if draft or takes else ''


def _is_stale(ep: Episode, manifest: dict) -> list[str]:
    recorded = manifest.get('source_mtimes', {})
    # Existing review manifests predate extraction of the local catalog.
    if 'src/stories.py' in recorded:
        recorded = {_rel(CATALOG): recorded['src/stories.py'], **recorded}
    rendered_at = None
    if manifest.get('rendered_at'):
        try:
            rendered_at = datetime.fromisoformat(str(manifest['rendered_at']).replace('Z', '+00:00')).timestamp()
        except ValueError:
            rendered_at = None
    stale = []
    if manifest.get('workspace_revision', '') != _workspace_revision(ep):
        stale.append('review draft or voice takes')
    for rel, mtime in _source_files(ep).items():
        prev = recorded.get(rel)
        if prev is not None:
            if mtime > prev + 1e-6:
                stale.append(rel)
        elif rendered_at is not None and rel.endswith(('.json', '.png', '.jpg', '.jpeg', '.webp')) and mtime > rendered_at + 1.0:
            stale.append(rel)
    recorded_designs = manifest.get('design_hashes')
    if isinstance(recorded_designs, dict):
        current_designs = _design_hashes(ep)
        for name in sorted(set(recorded_designs) | set(current_designs)):
            if recorded_designs.get(name) != current_designs.get(name):
                tag = f'design {name}'
                if not any(s.endswith(f'/{name}.json') or f'/{name}/' in s for s in stale):
                    stale.append(tag)
    return stale


def _read_manifest(folder: Path) -> dict | None:
    path = folder / 'manifest.json'
    if not path.exists():
        return None
    return json.loads(path.read_text(encoding='utf-8'))


def verify_manifest_hashes(folder: Path, manifest: dict | None) -> tuple[bool, list[str]]:
    """Verify all files recorded in manifest.json exist in folder and match SHA-256."""
    if not manifest:
        return False, ['Missing manifest.json']
    files = manifest.get('files')
    if not isinstance(files, dict):
        return False, ['Invalid manifest files map']
    bad: list[str] = []
    for name, info in files.items():
        target = folder / name
        if not target.is_file():
            bad.append(f'Missing {name}')
            continue
        expected = info.get('sha256') if isinstance(info, dict) else None
        if expected and _sha256(target) != expected:
            bad.append(f'SHA-256 mismatch: {name}')
    return len(bad) == 0, bad


def _note_path_for_slug(slug: str) -> Path:
    return EPISODE_NOTES_DIR / f'{slug}.md'


def _parse_frontmatter(text: str) -> tuple[dict[str, str], str]:
    m = re.match(r'^---\s*\n(.*?)\n---\s*\n(.*)$', text, re.S)
    if not m:
        return {}, text
    fm: dict[str, str] = {}
    for line in m.group(1).splitlines():
        if ':' in line:
            k, v = line.split(':', 1)
            fm[k.strip()] = v.strip()
    return fm, m.group(2)


def _update_note_frontmatter(slug: str, updates: dict[str, str]) -> None:
    path = _note_path_for_slug(slug)
    if not path.exists():
        return
    raw = path.read_text(encoding='utf-8')
    fm, body = _parse_frontmatter(raw)
    if not fm:
        return
    fm.update(updates)
    fm_lines = [f'{k}: {v}' for k, v in fm.items()]
    path.write_text('---\n' + '\n'.join(fm_lines) + '\n---\n' + body, encoding='utf-8')


def record_render(story: str, *, preview=False, filmed: dict | None = None) -> Path:
    """Hash present review artifacts for a story, write manifest.json, and sync vault.

    `filmed` maps a cut to the story version it shows. A cut whose bytes did not change keeps the version it had."""
    ep = get_episode(story)
    rev = review_dir(story)
    rev.mkdir(parents=True, exist_ok=True)
    files, before = {}, _read_manifest(rev) or {}
    for name in TRACKED_ARTIFACTS:
        target = rev / name
        if target.exists():
            files[name] = {
                'size': target.stat().st_size,
                'sha256': _sha256(target),
            }
            old = (before.get('files') or {}).get(name) or {}
            source = (filmed or {}).get(name) or (old.get('source') if old.get('sha256') == files[name]['sha256'] else '')
            if source:
                files[name]['source'] = source
    manifest = {
        'id': ep.id,
        'slug': ep.slug,
        'title': ep.title,
        'part': ep.part,
        'type': 'series' if ep.part is not None else 'standalone',
        'duration': ep.duration,
        'status': 'pending',
        'rendered_at': _now_iso(),
        'source_mtimes': _source_files(ep),
        'files': files,
    }
    design_hashes = _design_hashes(ep)
    if design_hashes:
        manifest['design_hashes'] = design_hashes
    # A storyboard refresh is not a new cut. Do not bless older MP4s against a newer draft.
    previous = before if preview else None
    if previous and any(name.endswith('.mp4') for name in files):
        manifest['source_mtimes'] = previous.get('source_mtimes', {})
        manifest['workspace_revision'] = previous.get('workspace_revision', '')
        if 'design_hashes' in previous:
            manifest['design_hashes'] = previous['design_hashes']
        else:
            manifest.pop('design_hashes', None)
        for name in files:
            if name.endswith('.mp4') and name in previous.get('files', {}):
                files[name] = previous['files'][name]
    else:
        manifest['workspace_revision'] = _workspace_revision(ep)
    manifest_path = rev / 'manifest.json'
    manifest_path.write_text(json.dumps(manifest, indent=2) + '\n', encoding='utf-8')
    _update_note_frontmatter(ep.slug, {'status': 'review'})
    sync_vault()
    return manifest_path


def _episode_rows() -> list[dict[str, str]]:
    rows: list[dict[str, str]] = []
    seen_slugs: set[str] = set()

    for ep_id, ep in EPISODES.items():
        seen_slugs.add(ep.slug)
        rev = review_dir(ep_id)
        pub = publish_dir(ep_id)
        done = published_dir(ep_id)
        rev_m = _read_manifest(rev)
        pub_m = _read_manifest(pub)
        done_m = _read_manifest(done)
        cuts = []
        for folder in (pub, done, rev):
            for name in ('TikTok.mp4', 'Scored.mp4', 'YouTube.mp4'):
                if (folder / name).exists() and name not in cuts:
                    cuts.append(name)

        if pub_m and any((pub / name).exists() for name in ('TikTok.mp4', 'Scored.mp4', 'YouTube.mp4')):
            stage = 'ready-to-publish'
        elif done_m:
            stage = 'published'
            if not any((done / name).exists() for name in ('TikTok.mp4', 'Scored.mp4', 'YouTube.mp4')) and not cuts:
                cuts = ['cloud only (purged)']
        elif rev_m and _is_stale(ep, rev_m):
            stage = 'stale'
        elif any((rev / name).exists() for name in ('TikTok.mp4', 'Scored.mp4', 'YouTube.mp4', 'storyboard.jpg', 'storyboard-16x9.jpg')):
            stage = 'in-review'
        else:
            stage = 'script'

        rows.append({
            'id': ep.id,
            'slug': ep.slug,
            'type': f'series (part {ep.part})' if ep.part is not None else 'standalone',
            'stage': stage,
            'cuts': ', '.join(cuts) if cuts else 'none',
            'note': f'studio/Roblox Studio/episodes/{ep.slug}.md',
        })

    if EPISODE_NOTES_DIR.exists():
        for note in sorted(EPISODE_NOTES_DIR.glob('*.md')):
            slug = note.stem
            if slug in seen_slugs:
                continue
            fm, _ = _parse_frontmatter(note.read_text(encoding='utf-8'))
            part = fm.get('part', 'null')
            kind = fm.get('type', 'standalone')
            type_label = f'series (part {part})' if kind == 'series' and part != 'null' else 'standalone'
            rows.append({
                'id': fm.get('id', slug),
                'slug': slug,
                'type': type_label,
                'stage': fm.get('status', 'idea'),
                'cuts': 'none',
                'note': f'studio/Roblox Studio/episodes/{slug}.md',
            })
    return rows


def sync_vault() -> None:
    """Update episode note frontmatter statuses and refresh STATUS.md table."""
    rows = _episode_rows()
    for row in rows:
        stage = row['stage']
        if stage == 'ready-to-publish':
            _update_note_frontmatter(row['slug'], {'status': 'ready-to-publish'})
        elif stage == 'published':
            _update_note_frontmatter(row['slug'], {'status': 'published'})
        elif stage in ('in-review', 'stale'):
            _update_note_frontmatter(row['slug'], {'status': 'review'})

    table_lines = [
        TABLE_START,
        '| ID | Episode | Type | Stage | Cuts present | Note |',
        '| --- | --- | --- | --- | --- | --- |',
    ]
    # Old drafts stay in the vault. This page shows what someone could act on today.
    live = [r for r in rows if r['stage'] in ('in-review', 'ready-to-publish') and r['cuts'] not in ('', 'none')]
    for r in live:
        table_lines.append(
            f"| `{r['id']}` | {r['slug']} | {r['type']} | `{r['stage']}` | {r['cuts']} | [{r['slug']}.md]({r['note'].replace(' ', '%20')}) |"
        )
    table_lines += ['', f'{len(rows) - len(live)} other drafts and published episodes are in the vault.', TABLE_END]
    block = '\n'.join(table_lines)

    if STATUS_FILE.exists():
        content = STATUS_FILE.read_text(encoding='utf-8')
        if TABLE_START in content and TABLE_END in content:
            updated = re.sub(
                re.escape(TABLE_START) + r'.*?' + re.escape(TABLE_END),
                block,
                content,
                flags=re.S,
            )
            STATUS_FILE.write_text(updated, encoding='utf-8')
            return
    STATUS_FILE.write_text(
        '# Mothman Cafe Studio Status\n\n' + block + '\n\n## Active handoff\n',
        encoding='utf-8',
    )


def approve(story: str, cut: str, copy_mode: bool, force: bool) -> None:
    """Verify review hashes and promote approved cut(s) into ready-to-publish/."""
    ep = get_episode(story)
    rev = review_dir(story)
    pub = publish_dir(story)
    manifest = _read_manifest(rev)
    if manifest is None:
        raise FileNotFoundError(f'Missing {rev / "manifest.json"}. Render or run init-manifest first.')

    if not force:
        stale = _is_stale(ep, manifest)
        if stale:
            raise RuntimeError(
                f'Review render for {ep.slug} is stale (modified source: {", ".join(stale)}). '
                'Re-render or pass --force.'
            )

    wanted = CUT_FILES[cut]
    recorded_files = manifest.get('files', {})
    for name in wanted:
        src = rev / name
        if not src.exists():
            raise FileNotFoundError(f'Missing {src}. Run studio.cmd src/render.py {story} first.')
        expected_hash = recorded_files.get(name, {}).get('sha256')
        if expected_hash and _sha256(src) != expected_hash:
            raise ValueError(f'SHA-256 mismatch on {src}. Re-run init-manifest or re-render.')

    pub.mkdir(parents=True, exist_ok=True)
    promoted = {}
    for name in wanted:
        src = rev / name
        dst = pub / name
        if copy_mode:
            shutil.copy2(src, dst)
        else:
            shutil.move(str(src), str(dst))
        promoted[name] = {'size': dst.stat().st_size, 'sha256': _sha256(dst)}

    board = rev / 'storyboard.jpg'
    if board.exists():
        shutil.copy2(board, pub / 'storyboard.jpg')

    for extra_name in ('thumbnail.png', 'thumbnail-youtube.png', 'youtube-chapters.txt', 'upload-package.json', 'tiktok-upload.txt'):
        extra_src = rev / extra_name
        if extra_src.is_file():
            shutil.copy2(extra_src, pub / extra_name)

    pkg_path = pub / 'upload-package.json'
    if not pkg_path.is_file():
        import social_upload
        social_upload.save_package(pub, social_upload.default_package(ep, pub))

    for extra_name in ('thumbnail.png', 'thumbnail-youtube.png', 'youtube-chapters.txt', 'upload-package.json'):
        extra_dst = pub / extra_name
        if extra_dst.is_file():
            promoted[extra_name] = {'size': extra_dst.stat().st_size, 'sha256': _sha256(extra_dst)}

    approved_at = _now_iso()
    upload_sheet = pub / 'tiktok-upload.txt'
    if not upload_sheet.is_file():
        hook = ep.script[0][1] if ep.script else ''
        sound_hint = ''
        try:
            pkg_data = json.loads(pkg_path.read_text(encoding='utf-8')) if pkg_path.is_file() else {}
            sound_hint = str(((pkg_data.get('tiktok') or {}).get('sound_search_hint') or '')).strip()
        except (OSError, json.JSONDecodeError):
            sound_hint = ''
        upload_notes = [
            f'Episode: {ep.slug}',
            f'Runtime: {ep.duration}s (30 fps, 1080x1920)',
            f'Opening hook: {hook}',
            f'Approved cuts: {", ".join(wanted)}',
            f'Approved at: {approved_at}',
            '',
        ]
        if 'TikTok.mp4' in wanted and ep.music_in_tiktok:
            upload_notes.extend(['TikTok.mp4 already has its own music. Post it without adding a sound.', ''])
        elif 'TikTok.mp4' in wanted:
            if sound_hint:
                tip = f'Use TikTok.mp4 and search "{sound_hint}" in TikTok Add sound (8 to 15% volume, keep narration clear).'
            else:
                tip = 'Use TikTok.mp4 when adding your researched TikTok sound in Add sound (8 to 15% volume, keep narration clear).'
            upload_notes.extend([
                'TikTok audio tip:',
                tip,
                'If the track is unavailable in your region, use Scored.mp4 directly.',
                '',
            ])
        upload_sheet.write_text('\n'.join(upload_notes), encoding='utf-8')

    pub_manifest = {
        'id': ep.id,
        'slug': ep.slug,
        'status': 'ready-to-publish',
        'approved_at': approved_at,
        'mode': 'copied' if copy_mode else 'moved',
        'files': promoted,
    }
    (pub / 'manifest.json').write_text(json.dumps(pub_manifest, indent=2) + '\n', encoding='utf-8')

    manifest['status'] = 'approved'
    manifest['approved_at'] = approved_at
    (rev / 'manifest.json').write_text(json.dumps(manifest, indent=2) + '\n', encoding='utf-8')

    _update_note_frontmatter(
        ep.slug,
        {'status': 'ready-to-publish', 'approved_at': approved_at},
    )
    sync_vault()
    print(f'Approved {ep.slug} -> {pub} ({", ".join(wanted)}, {pub_manifest["mode"]})')


def record_upload(story: str, platform: str, receipt: dict) -> dict:
    """Record a platform upload receipt inside ready-to-publish/<slug>/manifest.json."""
    pub = publish_dir(story)
    pub_m = _read_manifest(pub)
    if pub_m is None:
        raise FileNotFoundError(f'Missing {pub / "manifest.json"}. Approve into ready-to-publish/ first.')
    pubs = dict(pub_m.get('publications') or {})
    pubs[platform] = dict(receipt)
    pub_m['publications'] = pubs
    if platform == 'tiktok' and isinstance(receipt, dict) and receipt.get('url'):
        pub_m['tiktok_url'] = str(receipt['url']).strip()
    (pub / 'manifest.json').write_text(json.dumps(pub_m, indent=2) + '\n', encoding='utf-8')
    return pub_m


def mark_published(story: str, clean_review: bool = False, url: str = '') -> Path:
    """Move an approved ready-to-publish episode into published-videos/."""
    ep = get_episode(story)
    pub = publish_dir(story)
    pub_m = _read_manifest(pub)
    if pub_m is None or not any((pub / name).is_file() for name in ('TikTok.mp4', 'Scored.mp4', 'YouTube.mp4')):
        raise FileNotFoundError(f'No approved MP4 found in {pub}. Approve into ready-to-publish/ first.')

    done = published_dir(story)
    done.mkdir(parents=True, exist_ok=True)
    for item in list(pub.iterdir()):
        dst = done / item.name
        if dst.is_file() or dst.is_symlink():
            dst.unlink()
        elif dst.is_dir():
            shutil.rmtree(dst)
        shutil.move(str(item), str(dst))
    shutil.rmtree(pub, ignore_errors=True)

    published_at = _now_iso()
    clean_url = url.strip()
    done_manifest = dict(pub_m)
    done_manifest['status'] = 'published'
    done_manifest['published_at'] = published_at
    done_manifest['media_purged'] = False

    fm_updates = {'status': 'published', 'published_at': published_at}
    pubs = done_manifest.get('publications') if isinstance(done_manifest.get('publications'), dict) else {}
    for plat, fm_key in (('youtube', 'youtube_url'), ('instagram', 'instagram_url'), ('tiktok', 'tiktok_url')):
        rec = pubs.get(plat)
        rec_url = str(rec.get('url') or '').strip() if isinstance(rec, dict) else ''
        if rec_url:
            fm_updates[fm_key] = rec_url
    if clean_url:
        done_manifest['tiktok_url'] = clean_url
        fm_updates['tiktok_url'] = clean_url
    elif not done_manifest.get('tiktok_url'):
        done_manifest['tiktok_url'] = fm_updates.get('tiktok_url', '')
    (done / 'manifest.json').write_text(json.dumps(done_manifest, indent=2) + '\n', encoding='utf-8')

    if clean_review:
        rev = review_dir(story)
        if rev.is_dir():
            shutil.rmtree(rev)

    _update_note_frontmatter(ep.slug, fm_updates)
    sync_vault()
    print(f'Published {ep.slug} -> {done}')
    return done


def purge_published_media(story: str, clean_review: bool = True, clean_audio: bool = False) -> dict:
    """Delete heavy MP4 (and optional review/audio caches) while keeping published metadata receipts."""
    ep = get_episode(story)
    done = published_dir(story)
    done_m = _read_manifest(done)
    if done_m is None:
        raise FileNotFoundError(f'Missing {done / "manifest.json"}. Mark episode as published first.')

    total_freed = 0
    deleted: list[str] = []
    for mp4 in sorted(done.glob('*.mp4')):
        if mp4.is_file():
            total_freed += mp4.stat().st_size
            mp4.unlink()
            deleted.append(f'published-videos/{ep.slug}/{mp4.name}')

    if clean_review:
        rev = review_dir(story)
        if rev.is_dir():
            rev_bytes = sum(p.stat().st_size for p in rev.rglob('*') if p.is_file())
            shutil.rmtree(rev)
            total_freed += rev_bytes
            deleted.append(f'review/{ep.slug}/')

    if clean_audio:
        aud = audio_dir(story)
        if aud.is_dir():
            aud_bytes = sum(p.stat().st_size for p in aud.rglob('*') if p.is_file())
            shutil.rmtree(aud)
            total_freed += aud_bytes
            deleted.append(f'work/audio/{ep.id}/')

    purged_at = _now_iso()
    done_m['media_purged'] = True
    done_m['media_purged_at'] = purged_at
    done_m['freed_bytes'] = int(done_m.get('freed_bytes', 0)) + total_freed
    (done / 'manifest.json').write_text(json.dumps(done_m, indent=2) + '\n', encoding='utf-8')
    sync_vault()
    print(f'Purged local media for {ep.slug}: freed {total_freed} bytes')
    return {'freed_bytes': total_freed, 'deleted': deleted}


def cmd_list() -> None:
    rows = _episode_rows()
    if not rows:
        print('No local episodes. Start with the prompts and templates in README.md.')
    for r in rows:
        print(f"{r['id']:16s} | {r['slug']:26s} | {r['type']:17s} | {r['stage']:16s} | {r['cuts']}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='cmd', required=True)

    sub.add_parser('list', help='List episode pipeline stages')
    sub.add_parser('sync', help='Sync Obsidian notes and STATUS.md')

    init_p = sub.add_parser('init-manifest', help='Record SHA-256 manifest for an existing review folder')
    init_p.add_argument('story', help='Registered story ID')

    app_p = sub.add_parser('approve', help='Promote verified review MP4(s) to ready-to-publish/')
    app_p.add_argument('story', help='Registered story ID')
    app_p.add_argument('--cut', choices=CUT_FILES, default='both', help='Which cut(s) to promote (default: both)')
    app_p.add_argument('--copy', action='store_true', help='Copy instead of moving out of review/')
    app_p.add_argument('--force', action='store_true', help='Allow approval even if source files are newer than render')

    pub_p = sub.add_parser('published', help='Move approved episode from ready-to-publish/ to published-videos/')
    pub_p.add_argument('story', help='Registered story ID')
    pub_p.add_argument('--clean-review', action='store_true', help='Also remove duplicate review/<slug>/ copy')
    pub_p.add_argument('--url', default='', help='Optional TikTok video URL')

    purge_p = sub.add_parser('purge', help='Delete heavy local MP4 files for a published episode while keeping receipts')
    purge_p.add_argument('story', help='Registered story ID')
    purge_p.add_argument('--keep-review', action='store_true', help='Keep duplicate review/<slug>/ copy')
    purge_p.add_argument('--clean-audio', action='store_true', help='Also delete work/audio/<id>/ cache')

    args = parser.parse_args()
    try:
        if args.cmd == 'list':
            cmd_list()
        elif args.cmd == 'sync':
            sync_vault()
            print('Synced Obsidian episode notes and STATUS.md')
        elif args.cmd == 'init-manifest':
            path = record_render(args.story)
            print(f'Recorded {path}')
        elif args.cmd == 'approve':
            approve(args.story, args.cut, args.copy, args.force)
        elif args.cmd == 'published':
            mark_published(args.story, clean_review=args.clean_review, url=args.url)
        elif args.cmd == 'purge':
            purge_published_media(args.story, clean_review=not args.keep_review, clean_audio=args.clean_audio)
    except Exception as exc:
        print(f'ERROR: {exc}', file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    raise SystemExit(main())

"""Manage the local private Monster Vault (`work/monsters/catalog.json` + Obsidian notes)."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_CATALOG = ROOT / 'work' / 'monsters' / 'catalog.json'
DEFAULT_VAULT_DIR = ROOT / 'studio' / 'Roblox Studio' / 'monsters'

VALID_ENGINES = ('roblox-studio', 'opengl', 'blender', 'hybrid')
VALID_RIGS = ('r15', 'r6', 'custom-motor6d', 'skinned-bone', 'lowpoly-mesh')
VALID_STATUSES = ('draft', 'approved', 'archived')


def _now_iso() -> str:
    return datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')


def _parse_csv(raw: str | None) -> list[str]:
    if not raw:
        return []
    seen: list[str] = []
    for item in raw.split(','):
        val = item.strip()
        if val and val not in seen:
            seen.append(val)
    return seen


def _yaml_quote(value: str) -> str:
    escaped = value.replace('\\', '\\\\').replace('"', '\\"')
    return f'"{escaped}"'


def _yaml_list(items: list[str]) -> str:
    if not items:
        return '[]'
    return '[' + ', '.join(_yaml_quote(item) for item in items) + ']'


def validate_slug(slug: str) -> str:
    cleaned = slug.strip().lower()
    if not re.fullmatch(r'[a-z0-9][a-z0-9-]{0,63}', cleaned):
        raise ValueError(
            f'Invalid slug {slug!r}: use lowercase letters, digits, and hyphens only.'
        )
    return cleaned


def load_catalog(catalog_path: Path = DEFAULT_CATALOG) -> dict:
    if not catalog_path.exists():
        return {'version': 1, 'monsters': []}
    raw = catalog_path.read_text(encoding='utf-8').strip()
    if not raw:
        return {'version': 1, 'monsters': []}
    data = json.loads(raw)
    if not isinstance(data, dict) or not isinstance(data.get('monsters'), list):
        raise ValueError(f'Corrupt monster catalog at {catalog_path}')
    return data


def save_catalog(data: dict, catalog_path: Path = DEFAULT_CATALOG) -> Path:
    catalog_path.parent.mkdir(parents=True, exist_ok=True)
    monsters = sorted(data.get('monsters', []), key=lambda m: str(m.get('slug', '')))
    payload = {'version': 1, 'monsters': monsters}
    catalog_path.write_text(json.dumps(payload, indent=2) + '\n', encoding='utf-8')
    return catalog_path


def render_monster_note(entry: dict) -> str:
    joints_str = ', '.join(entry.get('joints') or []) or 'Verify with Rig.inspect()'
    episodes = entry.get('episodes') or []
    tags = entry.get('tags') or []
    notes = entry.get('notes') or ''
    lines = [
        '---',
        f"status: {entry.get('status', 'draft')}",
        f"slug: {entry['slug']}",
        f"name: {_yaml_quote(entry['name'])}",
        f"engine: {entry['engine']}",
        f"rig_type: {entry['rig_type']}",
        f"asset_id: {_yaml_quote(entry.get('asset_id') or '')}",
        f"source_file: {_yaml_quote(entry.get('source_file') or '')}",
        f"preview: {_yaml_quote(entry.get('preview') or '')}",
        f"scale: {entry.get('scale', 1.0)}",
        f"episodes: {_yaml_list(episodes)}",
        f"tags: {_yaml_list(tags)}",
        '---',
        f"# {entry['name']}",
        '',
        '## Rig Contract & Joints',
        f"- **Engine / Rig:** `{entry['engine']}` / `{entry['rig_type']}` (scale `{entry.get('scale', 1.0)}x`)",
        f"- **Asset ID:** `{entry.get('asset_id') or 'none'}`",
        f"- **Source file:** `{entry.get('source_file') or 'none'}`",
        f"- **Preview image:** `{entry.get('preview') or 'none'}`",
        f"- **Verified joints:** {joints_str}",
        '',
        '## Notes',
        notes or '- Add anatomy, contrast, lighting, or posing notes here.',
        '',
        '## Appearance History',
    ]
    if episodes:
        lines.extend(f'- `{ep}`' for ep in episodes)
    else:
        lines.append('- `(none yet)`')
    return '\n'.join(lines) + '\n'


def write_monster_note(entry: dict, vault_dir: Path = DEFAULT_VAULT_DIR) -> Path:
    vault_dir.mkdir(parents=True, exist_ok=True)
    note_path = vault_dir / f"{entry['slug']}.md"
    note_path.write_text(render_monster_note(entry), encoding='utf-8')
    return note_path


def add_monster(
    slug: str,
    *,
    name: str,
    engine: str,
    rig_type: str,
    asset_id: str = '',
    source_file: str = '',
    preview: str = '',
    scale: float = 1.0,
    joints: list[str] | None = None,
    tags: list[str] | None = None,
    episodes: list[str] | None = None,
    notes: str = '',
    status: str = 'draft',
    catalog_path: Path = DEFAULT_CATALOG,
    vault_dir: Path = DEFAULT_VAULT_DIR,
) -> tuple[dict, Path, Path]:
    clean_slug = validate_slug(slug)
    data = load_catalog(catalog_path)
    existing = next((m for m in data['monsters'] if m.get('slug') == clean_slug), None)
    entry = {
        'slug': clean_slug,
        'name': name.strip(),
        'engine': engine,
        'rig_type': rig_type,
        'asset_id': asset_id.strip(),
        'source_file': source_file.strip(),
        'preview': preview.strip(),
        'scale': round(float(scale), 4),
        'joints': joints if joints is not None else [],
        'tags': tags if tags is not None else [],
        'episodes': episodes if episodes is not None else [],
        'notes': notes.strip(),
        'status': status,
        'created_at': existing.get('created_at', _now_iso()) if existing else _now_iso(),
        'updated_at': _now_iso(),
    }
    remaining = [m for m in data['monsters'] if m.get('slug') != clean_slug]
    remaining.append(entry)
    data['monsters'] = remaining
    saved_catalog = save_catalog(data, catalog_path)
    saved_note = write_monster_note(entry, vault_dir)
    return entry, saved_catalog, saved_note


def remove_monster(
    slug: str,
    *,
    catalog_path: Path = DEFAULT_CATALOG,
) -> dict | None:
    clean_slug = validate_slug(slug)
    data = load_catalog(catalog_path)
    target = next((m for m in data['monsters'] if m.get('slug') == clean_slug), None)
    if target is None:
        return None
    data['monsters'] = [m for m in data['monsters'] if m.get('slug') != clean_slug]
    save_catalog(data, catalog_path)
    return target


def _print_table(entries: list[dict]) -> None:
    if not entries:
        print('No monsters registered in the local Monster Vault yet.')
        print('Add one with: studio.cmd src/monsters.py add <slug> --name "..." --engine roblox-studio --rig r15')
        return
    headers = ('SLUG', 'NAME', 'ENGINE', 'RIG', 'STATUS', 'SOURCE / ASSET', 'TAGS')
    rows: list[tuple[str, ...]] = []
    for item in entries:
        src = item.get('asset_id') or item.get('source_file') or '-'
        tags = ','.join(item.get('tags') or []) or '-'
        rows.append((
            str(item.get('slug', '')),
            str(item.get('name', '')),
            str(item.get('engine', '')),
            str(item.get('rig_type', '')),
            str(item.get('status', 'draft')),
            src,
            tags,
        ))
    widths = [max(len(headers[i]), *(len(r[i]) for r in rows)) for i in range(len(headers))]
    fmt = '  '.join(f'{{:{w}}}' for w in widths)
    print(fmt.format(*headers))
    print(fmt.format(*('-' * w for w in widths)))
    for row in rows:
        print(fmt.format(*row))


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        '--catalog',
        type=Path,
        default=DEFAULT_CATALOG,
        help='Override path to work/monsters/catalog.json',
    )
    parser.add_argument(
        '--vault-dir',
        type=Path,
        default=DEFAULT_VAULT_DIR,
        help='Override path to Obsidian monster notes folder',
    )
    sub = parser.add_subparsers(dest='command')

    p_list = sub.add_parser('list', help='List registered monsters')
    p_list.add_argument('--json', action='store_true', dest='as_json', help='Print JSON array')
    p_list.add_argument('--tag', help='Filter by tag')
    p_list.add_argument('--engine', choices=VALID_ENGINES, help='Filter by engine')

    p_add = sub.add_parser('add', help='Register or update a monster in the local vault')
    p_add.add_argument('slug', help='Lowercase slug ID (e.g., shadow-guardian)')
    p_add.add_argument('--name', required=True, help='Display name')
    p_add.add_argument('--engine', required=True, choices=VALID_ENGINES, help='Primary renderer/tool')
    p_add.add_argument('--rig', required=True, choices=VALID_RIGS, dest='rig_type', help='Rig contract')
    p_add.add_argument('--asset-id', default='', help='Roblox asset ID or URI')
    p_add.add_argument('--source-file', default='', help='Local .rbxm/.fbx/.glb/.blend path')
    p_add.add_argument('--preview', default='', help='Local preview image path')
    p_add.add_argument('--scale', type=float, default=1.0, help='Height/size scale multiplier')
    p_add.add_argument('--joints', default='', help='Comma-separated verified Motor6D/Bone names')
    p_add.add_argument('--tags', default='', help='Comma-separated style/archetype tags')
    p_add.add_argument('--episodes', default='', help='Comma-separated episode IDs')
    p_add.add_argument('--notes', default='', help='Concise usage or contrast notes')
    p_add.add_argument('--status', choices=VALID_STATUSES, default='draft', help='Approval state')

    p_show = sub.add_parser('show', help='Inspect one monster entry')
    p_show.add_argument('slug', help='Monster slug')
    p_show.add_argument('--json', action='store_true', dest='as_json', help='Print raw JSON')

    p_rm = sub.add_parser('remove', help='Remove a monster entry from catalog.json')
    p_rm.add_argument('slug', help='Monster slug')

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    cmd = args.command or 'list'

    if cmd == 'list':
        data = load_catalog(args.catalog)
        entries = list(data.get('monsters', []))
        tag_filter = getattr(args, 'tag', None)
        engine_filter = getattr(args, 'engine', None)
        if tag_filter:
            wanted = tag_filter.strip().lower()
            entries = [e for e in entries if wanted in [t.lower() for t in (e.get('tags') or [])]]
        if engine_filter:
            entries = [e for e in entries if e.get('engine') == engine_filter]
        if getattr(args, 'as_json', False):
            print(json.dumps(entries, indent=2))
        else:
            _print_table(entries)
        return 0

    if cmd == 'add':
        try:
            entry, saved_cat, saved_note = add_monster(
                args.slug,
                name=args.name,
                engine=args.engine,
                rig_type=args.rig_type,
                asset_id=args.asset_id,
                source_file=args.source_file,
                preview=args.preview,
                scale=args.scale,
                joints=_parse_csv(args.joints),
                tags=_parse_csv(args.tags),
                episodes=_parse_csv(args.episodes),
                notes=args.notes,
                status=args.status,
                catalog_path=args.catalog,
                vault_dir=args.vault_dir,
            )
        except ValueError as exc:
            print(f'ERROR: {exc}', file=sys.stderr)
            return 2
        print(f"Saved monster '{entry['slug']}' -> {saved_cat}")
        print(f'Obsidian note -> {saved_note}')
        return 0

    if cmd == 'show':
        clean = validate_slug(args.slug)
        data = load_catalog(args.catalog)
        entry = next((m for m in data.get('monsters', []) if m.get('slug') == clean), None)
        if entry is None:
            print(f"ERROR: Monster '{clean}' not found in {args.catalog}", file=sys.stderr)
            return 1
        if args.as_json:
            print(json.dumps(entry, indent=2))
        else:
            print(render_monster_note(entry), end='')
        return 0

    if cmd == 'remove':
        clean = validate_slug(args.slug)
        removed = remove_monster(clean, catalog_path=args.catalog)
        if removed is None:
            print(f"ERROR: Monster '{clean}' not found in {args.catalog}", file=sys.stderr)
            return 1
        print(f"Removed '{clean}' from {args.catalog} (local asset and Obsidian files left untouched).")
        return 0

    parser.print_help()
    return 1


if __name__ == '__main__':
    raise SystemExit(main())

"""Share private production data with collaborators through a second Git repo.

The data repo lives in .data-git/ and uses this folder as its work tree, so files stay where
the studio reads them. Videos, renders, caches and tools are never added.

  studio.cmd src/data_sync.py init <private repo url>   once per machine
  studio.cmd src/data_sync.py sync                      commit, merge and push
  studio.cmd src/data_sync.py sync --allow-deletes      the same, when many files were removed on purpose
  studio.cmd src/data_sync.py pause | resume            stop or allow sharing from this computer

Other people share this repo. A sync that would delete many of their files stops and asks first.
"""
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
GIT_DIR = ROOT / '.data-git'
PAUSED = GIT_DIR / 'PAUSED'
MAX_DELETES = 25
PATHS = (
    'src/productions',
    'work/cast/cast_voices.json',
    'studio/Roblox Studio',
    'work/voice-cache',
    'work/audio/*/captions.json',
    'work/shared-narration',
    'work/monsters',
    'work/blender',
    'work/review-notes',
    'work/refs/urls.txt',
    'work/refs/analysis.json',
    'work/refs/sheets',
    'work/ref-hkc/fixtures/paint.png',
    'work/ref-hkc/city/screen_windows.json',
    'work/*.md',
    'work/pitch-options.json',
)
EXCLUDE = (':(exclude,glob)**/__pycache__/**', ':(exclude,glob)**/.obsidian/**',
           ':(exclude,glob)**/*.mp4', ':(exclude,glob)**/*.blend1')


# studio.cmd points HOME and friends inside the project; Git needs the real ones for config and sign-in.
ENV = {**os.environ, **{name.removeprefix('STUDIO_ORIG_'): value
                        for name, value in os.environ.items() if name.startswith('STUDIO_ORIG_')}}


def git(*args, check=True, quiet=False):
    return subprocess.run(
        ['git', f'--git-dir={GIT_DIR}', f'--work-tree={ROOT}', *args],
        cwd=ROOT, env=ENV, check=check, text=True, encoding='utf-8', errors='replace',
        capture_output=quiet,
    )


def toolkit_config(key):
    """Value the toolkit clone uses, including settings stored only in its own .git/config."""
    return subprocess.run(['git', 'config', key], cwd=ROOT, env=ENV, text=True,
                          capture_output=True).stdout.strip()


def init(url):
    if GIT_DIR.exists():
        raise SystemExit(f'{GIT_DIR.name} already exists')
    identity = {key: toolkit_config(key) for key in ('user.name', 'user.email')}
    if not all(identity.values()):
        raise SystemExit('Set git user.name and user.email first')
    git('init', '--initial-branch=main')
    for key, value in identity.items():
        git('config', key, value)
    git('config', 'core.autocrlf', 'false')
    git('remote', 'add', 'origin', url)


def unmerged():
    return git('diff', '--name-only', '--diff-filter=U', quiet=True).stdout.splitlines()


def sync(allow_deletes=False):
    if PAUSED.is_file():
        print('Shared sync is paused by the creator. Nothing was sent or fetched. Carry on without it.')
        return
    if not GIT_DIR.exists():
        raise SystemExit('Run: studio.cmd src/data_sync.py init <private repo url>')
    marked = [name for name in unmerged()
              if (ROOT / name).is_file() and b'\n<<<<<<< ' in b'\n' + (ROOT / name).read_bytes()]
    if marked:
        raise SystemExit('Resolve the conflict markers, then sync again:\n  ' + '\n  '.join(marked))

    gone = git('ls-files', '--deleted', quiet=True).stdout.splitlines()
    if len(gone) > MAX_DELETES and not allow_deletes:
        raise SystemExit(f'Stopped. This would delete {len(gone)} shared files for everyone who uses the private repo.\n'
                         'Nothing was committed or pushed. If the creator has agreed to that, run sync --allow-deletes.')
    git('add', '-u')
    for path in PATHS:
        if next(ROOT.glob(path), None) is not None:
            git('add', '-f', '-A', '--', path, *EXCLUDE)
    staged = git('diff', '--cached', '--quiet', check=False).returncode
    if staged or (GIT_DIR / 'MERGE_HEAD').exists():
        git('commit', '-q', '-m', 'Sync production data')

    git('fetch', '-q', 'origin')
    if git('rev-parse', '-q', '--verify', 'origin/main', check=False, quiet=True).returncode == 0:
        if git('merge', '--no-edit', '--allow-unrelated-histories', 'origin/main', check=False).returncode:
            raise SystemExit('Merge conflicts. Edit these files, then sync again:\n  ' + '\n  '.join(unmerged()))
    git('push', '-q', '-u', 'origin', 'main')
    print('Production data synced')


if __name__ == '__main__':
    match sys.argv[1:]:
        case ['init', url]:
            init(url)
        case ['pause']:
            PAUSED.write_text('Paused by the creator.\n', encoding='utf-8')
            print('Shared sync is paused on this computer')
        case ['resume']:
            PAUSED.unlink(missing_ok=True)
            print('Shared sync is on')
        case ['sync']:
            sync()
        case ['sync', '--allow-deletes']:
            sync(allow_deletes=True)
        case _:
            raise SystemExit(__doc__)

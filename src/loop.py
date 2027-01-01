"""The improvement loop. Fresh agent sessions work through a roadmap, one task each, and this script checks their work.

    studio.cmd src/loop.py status                    what is done, next, stuck or waiting for the creator
    studio.cmd src/loop.py run [--sessions 6] [--hours 6] [--renders]
    studio.cmd src/loop.py stop                      finish the current session, then stop
    studio.cmd src/loop.py add ID "Title" --what "..." --done "..." [--needs a,b] [--picture] [--model NAME] [--effort LEVEL]
    studio.cmd src/loop.py retry ID                  give a stuck task three new tries
    studio.cmd src/loop.py prompt                    print what the next session would be told

work/loop/roadmap.md holds the tasks and may be edited by hand. work/loop/progress.md holds what each session did.
A session never marks its own work as done. This script runs every test, checks the guarded files and asks a fresh reviewer,
then commits on this computer. It never pushes, approves, publishes or syncs. Renders stay off unless --renders is given."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from datetime import datetime
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
HOME = ROOT / 'work' / 'loop'
TRIES, RECENT, MINUTES = 3, 10, 60
MAKER, READER = 'gemini-4-neon', 'gemini-4-neon'
EFFORTS, EFFORT = ('low', 'medium', 'high', 'xhigh', 'max'), 'medium'      # a task may ask for another level
GUARDED = ('src/loop.py', 'tests/test_loop.py', '.gitignore')      # a session cannot change what judges it
SEALED = ('ready-to-publish', 'studio/Roblox Studio/.obsidian')
AWAY = ('usage limit', 'rate limit', 'limit reached', 'overloaded', 'log in', 'login', 'authentication', 'credit', 'hit your limit', 'quota', 'resource_exhausted', 'exhausted')
RULES = """- Improve the kit for every character and world. Anything named sample- is only a test subject: never tune the kit to suit it, and try a change on at least two unlike cases.
- Do this one task only. Leave other faults alone and name them under `found`.
- Read AGENTS.md, but skip its start and finish steps, the script does those. Run Python only through studio.cmd (or ./studio.sh in Git Bash), and the tests as studio.cmd test (or ./studio.sh test).
- Add or update a test for what you change. Never weaken or delete a test to get past it.
- Do not commit, push, sync, approve, publish, start a video or edit src/loop.py, tests/test_loop.py, .gitignore or work/loop/. The script does the saving.
- Keep story details and cast names out of every tracked file. Straight quotes, no em or en dashes.
- Keep docs and briefs short. If code and a doc disagree after your change, fix the doc too.
- Say plainly what you did not check. A half done task reported honestly is worth more than a false done."""
MADE = {'type': 'object', 'required': ['finished', 'did', 'checked', 'next'], 'properties': {
    'finished': {'type': 'boolean'}, 'did': {'type': 'string', 'description': 'What changed, in at most 80 words'},
    'checked': {'type': 'string', 'description': 'What you checked and what you did not, in at most 60 words'},
    'next': {'type': 'string', 'description': 'What the next session must know, in at most 60 words, or nothing'},
    'found': {'type': 'array', 'maxItems': 3, 'items': {'type': 'string'}, 'description': 'Other faults you proved but did not fix'}}}
JUDGED = {'type': 'object', 'required': ['passed', 'why'], 'properties': {
    'passed': {'type': 'boolean'}, 'why': {'type': 'string', 'description': 'At most 100 words. When it fails, what exactly is missing, with file and line'}}}
PLANNED = {'type': 'object', 'required': ['tasks', 'why'], 'properties': {'why': {'type': 'string'}, 'tasks': {'type': 'array', 'maxItems': 4, 'items': {
    'type': 'object', 'required': ['id', 'title', 'what', 'done', 'picture'], 'properties': {
        'id': {'type': 'string', 'pattern': '^[a-z0-9][a-z0-9-]{2,40}$'}, 'title': {'type': 'string'}, 'what': {'type': 'string'},
        'done': {'type': 'string', 'description': 'A result that a stranger can check'}, 'needs': {'type': 'array', 'items': {'type': 'string'}},
        'picture': {'type': 'boolean', 'description': 'True when it cannot be judged without a render or a drawing'}}}}}}


class Halt(Exception):
    """The loop cannot go on without the creator."""


def say(text):
    print(f'{datetime.now():%H:%M}  {text}', flush=True)


# ------------------------------------------------------------ the roadmap
def tasks():
    """Every task in the roadmap, in order. Each is a `### id: title` heading, `- key: value` lines, then text."""
    text = (HOME / 'roadmap.md').read_text(encoding='utf-8') if (HOME / 'roadmap.md').is_file() else ''
    out = []
    for block in re.split(r'(?m)^(?=### )', text)[1:]:
        block = re.split(r'(?m)^## ', block)[0]
        head = re.match(r'### ([a-z0-9-]+): (.+)', block)
        if not head:
            raise Halt(f'roadmap.md has a heading I cannot read: {block.splitlines()[0]}')
        keys = dict(re.findall(r'(?m)^- (status|tries|needs|picture|model|effort): *(.*)$', block))
        effort = keys.get('effort', '').strip() or EFFORT
        if effort not in EFFORTS:
            raise Halt(f'{head[1]} asks for effort {effort!r}. Use one of: {", ".join(EFFORTS)}')
        body = re.sub(r'(?m)^(### .*|- (status|tries|needs|picture|model|effort):.*)\n?', '', block).strip()
        out.append({'id': head[1], 'title': head[2].strip(), 'status': keys.get('status', 'todo').strip(), 'tries': int(keys.get('tries') or 0),
                    'needs': [n.strip() for n in keys.get('needs', '').split(',') if n.strip()], 'picture': keys.get('picture', '').strip() == 'yes',
                    'model': keys.get('model', '').strip(), 'effort': effort, 'body': body})
    names = [t['id'] for t in out]
    if len(set(names)) < len(names):
        raise Halt('roadmap.md uses one id twice')
    return out


def mark(name, **keys):
    """Change a task's status or tries and leave every other word of the file alone."""
    path = HOME / 'roadmap.md'
    parts = re.split(r'(?m)^(?=### )', path.read_text(encoding='utf-8'))
    for i, block in enumerate(parts):
        if block.startswith(f'### {name}: '):
            for key, value in keys.items():
                line = f'- {key}: {value}'
                block, n = re.subn(rf'(?m)^- {key}:.*$', line, block, count=1)
                if not n:
                    block = block.replace('\n', f'\n{line}\n', 1)
            parts[i] = block
            path.write_text(''.join(parts), encoding='utf-8', newline='\n')
            return
    raise ValueError(f'no task called {name}')


def add(name, title, what, done, needs=(), picture=False, model='', effort=''):
    """Put a task at the end of the roadmap."""
    if not re.fullmatch(r'[a-z0-9][a-z0-9-]{2,40}', name) or name in [t['id'] for t in tasks()]:
        raise ValueError(f'{name!r} is already used or is not small letters, numbers and dashes')
    if effort and effort not in EFFORTS:
        raise ValueError(f'effort is one of: {", ".join(EFFORTS)}')
    flat = lambda s: ' '.join(str(s).split())
    lines = [f'### {name}: {flat(title)}', '- status: todo', '- tries: 0', *([f'- needs: {", ".join(needs)}'] if needs else []),
             *(['- picture: yes'] if picture else []), *([f'- model: {model}'] if model else []), *([f'- effort: {effort}'] if effort else []), '', flat(what), '', f'Done when: {flat(done)}', '']
    path = HOME / 'roadmap.md'
    HOME.mkdir(parents=True, exist_ok=True)
    was = path.read_text(encoding='utf-8').rstrip() + '\n\n' if path.is_file() else '# Roadmap\n\n'
    path.write_text(was + '\n'.join(lines), encoding='utf-8', newline='\n')


def ready(renders):
    """The next task a session may take, or None."""
    every = tasks()
    done = {t['id'] for t in every if t['status'] == 'done'}
    return next((t for t in every if t['status'] in ('todo', 'doing') and set(t['needs']) <= done and (renders or not t['picture'])), None)


def show():
    every = tasks()
    done = {t['id'] for t in every if t['status'] == 'done'}
    for t in every:
        wait = [n for n in t['needs'] if n not in done]
        note = f'after {", ".join(wait)}' if wait else 'needs --renders' if t['picture'] else f'try {t["tries"] + 1}' if t['tries'] else ''
        print(f'{t["status"]:6} {t["id"]:24} {t["title"]}' + (f'  ({note})' if note and t['status'] != 'done' else ''))
    print(f'\n{len(done)} of {len(every)} done.' + (f' Unfinished work is open on {state()["open"]}.' if state().get('open') else ''))


# ------------------------------------------------------------ progress
def state():
    from review_store import read_json
    return read_json(HOME / 'state.json', {})


def keep(**new):
    from review_store import write_json
    write_json(HOME / 'state.json', {**state(), **new})


def note(number, task, result, lines):
    """Newest first. Older entries move to the archive, so the page a session reads stays short."""
    path, old = HOME / 'progress.md', HOME / 'progress-archive.md'
    had = re.split(r'(?m)^(?=## )', path.read_text(encoding='utf-8'))[1:] if path.is_file() else []
    one = f'## {number}. {task}: {result}\n{datetime.now():%Y-%m-%d %H:%M}\n\n' + '\n'.join(f'- **{k}:** {" ".join(str(v).split())}' for k, v in lines if v) + '\n\n'
    every = [one, *had]
    path.write_text('# Progress\n\nWritten by the loop, newest first. Older entries are in progress-archive.md.\n\n' + ''.join(every[:RECENT]), encoding='utf-8', newline='\n')
    if every[RECENT:]:
        old.write_text(''.join(every[RECENT:]) + (old.read_text(encoding='utf-8') if old.is_file() else ''), encoding='utf-8', newline='\n')


def recall(name):
    """The last two sessions, and the last two on this task."""
    path = HOME / 'progress.md'
    had = re.split(r'(?m)^(?=## )', path.read_text(encoding='utf-8'))[1:] if path.is_file() else []
    mine = [e for e in had if re.match(rf'## \d+\. {re.escape(name)}: ', e)][:2]
    return ''.join(dict.fromkeys([*mine, *had[:2]])).strip() or 'Nothing yet. You are the first.'


# ------------------------------------------------------------ what a session is told
def library():
    from review_store import read_json
    return read_json(HOME / 'references.json', [])


def goal():
    path = HOME / 'goal.md'
    return path.read_text(encoding='utf-8').strip() if path.is_file() else 'Make the pipeline produce better videos.'


def prompt(task, renders):
    look = ('You may render stills and short clips for this task, one Blender at a time. Look at every picture you make.' if renders and task['picture'] else
            'Renders are off. Blender will refuse to start. Work from code, saved frames and tests.')
    return f"""You are one session in a loop that improves this video pipeline. You start with a clean context and end after one task.

GOAL
{goal()}

YOUR TASK: {task['id']}, {task['title']} (try {task['tries'] + 1} of {TRIES})
{task['body']}

WHAT EARLIER SESSIONS LEFT
{recall(task['id'])}

More is in work/loop/progress.md and work/loop/roadmap.md. The creator's reference videos are listed in work/loop/references.json, each with a folder in work/reference-cache/.
{'Uncommitted changes in the folder are from the last try at this task. Build on them or undo them.' if task['tries'] else ''}
RULES
{RULES}
- {look}

Your last message is the report. A script and a fresh reviewer check the work after you."""


def judging(task, made, patch):
    return f"""You are a fresh reviewer. Another agent did the task below. Decide whether it is really done. Read only, change nothing.

TASK: {task['title']}
{task['body']}

THE MAKER SAYS: {made['did']} Checked: {made['checked']}

All code tests pass. The change is in {patch.relative_to(ROOT).as_posix()}. Read it, then the code around it. Files outside Git that the task names, such as designs and notes, you must open yourself.
Pass it only if every part of "Done when" is true, nothing unrelated changed, no test was weakened, and it would not break another stage of src/pipeline.py.
{'Open the pictures it made and put them beside the reference frames. Judge what you see, not what the maker says.' if task['picture'] else ''}Do not fail it for style or for work outside the task."""


def planning():
    refs = '\n'.join(f'- {r["url"]} ({r["take"]})' for r in library())
    lines = '\n'.join(f'- {t["id"]} [{t["status"]}]: {t["title"]}' for t in tasks())
    return f"""You plan the next work for a loop that improves this video pipeline. Read only, change nothing.

GOAL
{goal()}

THE CREATOR'S REFERENCE VIDEOS, each in work/reference-cache/POST_ID/ with frames.jpg, source.mp4 and evidence.json
{refs}

ROADMAP SO FAR
{lines}

Read work/loop/progress.md, the newest study notes and the parts of the pipeline they name. Find the largest gaps between our videos and the references in story, animation, models, faces, light, camera and sound.
Suggest at most four tasks, each small enough for one session of under an hour, biggest gain for the viewer first. Each needs a result a stranger can check.
Spread the tasks over different areas. At most one may be about the same area as the last three finished tasks, and none may be about perfecting one test character.
Repair a stuck task's cause before you build on it. Do not repeat a finished task or invent tidying work. An empty list is the right answer when nothing worth doing is left."""


# ------------------------------------------------------------ running an agent
def is_agy(model):
    return str(model).startswith('gemini-')


def agy_model(model, effort):
    if re.search(r'-(low|medium|high|xhigh)$', model):
        return model
    return f'{model}-{"xhigh" if effort == "max" else effort}'


def agy_settings(write):
    allow = ['command(*)', 'read_file(*)'] + (['write_file(*)'] if write else [])
    deny = [f'command(regex:.*{p}.*)' for p in (
        r'publish\.py', r'data_sync\.py', r'loop\.py', r'social_upload\.py',
        r'pipeline\.py\s+start', r'pipeline\.py\s+done',
        r'git\s+push', r'git\s+commit', r'git\s+reset', r'git\s+checkout', r'git\s+clean',
    )] + ['mcp(*)']
    if not write:
        deny.append('write_file(*)')
    return {'permissions': {'allow': allow, 'deny': deny}}


def claude():
    """Claude Code. A double-clicked file does not get its folder in PATH, so look where the installers put it too."""
    home = Path(os.environ.get('STUDIO_ORIG_USERPROFILE') or os.environ.get('STUDIO_ORIG_HOME') or Path.home())
    places = [home / '.local' / 'bin' / 'claude.exe', home / '.local' / 'bin' / 'claude', home / 'AppData' / 'Roaming' / 'npm' / 'claude.cmd']
    found = shutil.which('claude') or next((str(p) for p in places if p.is_file()), None)
    if not found:
        raise Halt(f'Claude Code was not found in PATH or in {places[0].parent}')
    return found


def agy():
    """Antigravity CLI. Look in PATH and its default installer folder."""
    home = Path(os.environ.get('STUDIO_ORIG_USERPROFILE') or os.environ.get('STUDIO_ORIG_HOME') or Path.home())
    places = [home / 'AppData' / 'Local' / 'agy' / 'bin' / 'agy.exe', home / '.local' / 'bin' / 'agy']
    found = shutil.which('agy') or next((str(p) for p in places if p.is_file()), None)
    if not found:
        raise Halt(f'Antigravity CLI (agy) was not found in PATH or in {places[0].parent}')
    return found


def agent_env(renders):
    """studio.cmd moves HOME into the project. The agent needs the real one for its sign-in."""
    env = {**os.environ, **{k.removeprefix('STUDIO_ORIG_'): v for k, v in os.environ.items() if k.startswith('STUDIO_ORIG_')}}
    for k in [k for k in env if k.startswith(('STUDIO_ORIG_', 'ANTIGRAVITY_', 'AGY_', 'SSH_')) or k in ('PYTHONPATH', 'GEMINI_HOME')
              or k.startswith('CLAUDE') and k not in ('CLAUDE_CONFIG_DIR', 'CLAUDE_CODE_OAUTH_TOKEN', 'CLAUDE_CODE_GIT_BASH_PATH')]:
        del env[k]
    env['STUDIO_RENDER'], env['STUDIO_MAX_BLENDER'] = 'on' if renders else 'off', '1'
    return env


def session(text, shape, *, model, number, kind, write=False, renders=False, minutes=MINUTES, effort=EFFORT):
    """One fresh agent. Returns its report. Raises Halt when the account or the program is the problem."""
    if is_agy(model):
        args = [agy(), '--no-server', '--disable-slash-commands', '--model', agy_model(model, effort), '--mode', 'accept-edits',
                '--settings', json.dumps(agy_settings(write)), '--output-format', 'json', '--json-schema', json.dumps(shape),
                '--print-timeout', f'{minutes * 60}s', '-p', text]
        stdin_text = None
    else:
        look = ['Read', 'Grep', 'Glob', 'Bash(git diff *)', 'Bash(git log *)', 'Bash(git show *)', 'Bash(git grep *)', 'Bash(git status *)', 'Bash(ls *)']
        tools = [*look, 'Edit', 'Write', 'Bash(./studio.sh *)'] if write else look
        never = [f'Bash(./studio.sh src/{f} *)' for f in ('publish.py', 'data_sync.py', 'loop.py', 'social_upload.py', 'pipeline.py start', 'pipeline.py done')] + ['Bash(git push *)', 'Bash(git commit *)', 'Bash(git reset *)', 'Bash(git checkout *)', 'Bash(git clean *)', 'Agent']
        if not write:
            never += ['Edit', 'Write', 'NotebookEdit']
        args = [claude(), '-p', '--model', model, '--effort', effort, '--output-format', 'json', '--json-schema', json.dumps(shape), '--permission-mode', 'acceptEdits' if write else 'manual',
                '--strict-mcp-config', '--setting-sources', 'project', '--disable-slash-commands', '--allowedTools', *tools, '--disallowedTools', *never]
        stdin_text = text
    flags = {'creationflags': subprocess.CREATE_NO_WINDOW} if os.name == 'nt' else {'start_new_session': True}
    job = subprocess.Popen(args, cwd=ROOT, env=agent_env(renders), stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding='utf-8', errors='replace', **flags)
    try:
        out, err = job.communicate(stdin_text, timeout=minutes * 60)
    except (subprocess.TimeoutExpired, KeyboardInterrupt) as stopped:
        if os.name == 'nt':
            subprocess.run(['taskkill', '/T', '/F', '/PID', str(job.pid)], capture_output=True)
        else:
            os.killpg(job.pid, 9)
        job.communicate()
        if isinstance(stopped, KeyboardInterrupt):
            raise
        return None, f'The session ran past {minutes} minutes and was stopped.', 0.
    (HOME / 'sessions').mkdir(parents=True, exist_ok=True)      # the raw reply, for when something looks wrong
    (HOME / 'sessions' / f'{number:04d}-{kind}.json').write_text(out or err, encoding='utf-8')
    return read_report(out, err)


def read_report(out, err=''):
    """(report or None, trouble, cost)."""
    try:
        got = json.loads(out)
    except ValueError:
        got = {'is_error': True, 'result': (out or err)[-600:]}
    report, cost = got.get('structured_output'), float(got.get('total_cost_usd') or 0)
    failed = got.get('is_error') or str(got.get('status') or '').upper() == 'ERROR'
    if isinstance(report, dict) and not failed:
        return report, '', cost
    text = str(got.get('error') or got.get('result') or got.get('subtype') or got.get('denied_actions') or err)[-600:]
    if got.get('api_error_status') in (401, 402, 403, 429, 529) or any(w in text.lower() for w in AWAY):
        raise Halt(f'The agent could not run: {text}')
    return None, f'The session ended without a report: {text}', cost


# ------------------------------------------------------------ checking
def tests():
    """Every test file at once. Returns (how many ran, what failed)."""
    env = {**os.environ, 'PYTHONPATH': os.pathsep.join((str(ROOT / 'src'), str(ROOT / 'tests'))), 'STUDIO_RENDER': 'off'}

    def one(path):
        try:
            done = subprocess.run([sys.executable, '-m', 'unittest', 'discover', '-s', 'tests', '-p', path.name], cwd=ROOT, env=env, capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=420)
        except subprocess.TimeoutExpired:
            return 0, f'{path.name} ran for seven minutes and was stopped'
        ran = re.search(r'^Ran (\d+) test', done.stderr, re.M)
        names = re.findall(r'^(?:FAIL|ERROR): (.+)$|^(\w*Error: .+)$', done.stderr, re.M)
        return int(ran[1]) if ran else 0, '' if not done.returncode else f'{path.name}: ' + '; '.join(a or b for a, b in names[:5])[:600]
    with ThreadPoolExecutor(6) as pool:
        got = list(pool.map(one, sorted((ROOT / 'tests').glob('test_*.py'))))
    return sum(n for n, _ in got), [bad for _, bad in got if bad]


def git(*args, check=True):
    done = subprocess.run(['git', *args], cwd=ROOT, capture_output=True, text=True, encoding='utf-8', errors='replace')
    if check and done.returncode:
        raise Halt(f'git {args[0]} failed: {done.stderr.strip()[-400:]}')
    return done.stdout


def changed():
    return [line[3:].strip('"') for line in git('status', '--porcelain', '--untracked-files=all').splitlines()]


def seal():
    """What no session may touch: the judges, finished videos, and the creator's reference videos."""
    out = {f: hashlib.sha1((ROOT / f).read_bytes()).hexdigest() for f in GUARDED if (ROOT / f).is_file()}
    for folder in SEALED:
        out[folder] = sorted((p.relative_to(ROOT).as_posix(), p.stat().st_size) for p in (ROOT / folder).rglob('*') if p.is_file())
    for r in library():
        for f in ('source.mp4', 'frames.jpg', 'evidence.json'):
            p = ROOT / 'work' / 'reference-cache' / r['id'] / f
            out[f'{r["id"]}/{f}'] = p.stat().st_size if p.is_file() else None
    return out


def leaks(patch):
    """Private words or banned punctuation in lines this change adds."""
    path = HOME / 'private-words.txt'
    words = [w.strip() for w in path.read_text(encoding='utf-8').splitlines() if w.strip()] if path.is_file() else []
    out, file = [], ''
    for line in patch.splitlines():
        if line.startswith('+++ '):
            file = line[6:]
        elif line.startswith('+'):
            hit = [w for w in words if re.search(rf'\b{re.escape(w)}\b', line)]
            if hit:
                out.append(f'{file}: the private word {hit[0]!r} is in a public file')
            if re.search('[\u2013\u2014\u2018\u2019\u201c\u201d]', line):
                out.append(f'{file}: use straight quotes and no long dashes: {line[1:80].strip()}')
    return list(dict.fromkeys(out))[:6]


def diff():
    """Everything uncommitted as one patch, with new files."""
    git('add', '-A')
    text = git('diff', '--cached', '--binary', 'HEAD')
    git('reset', '-q')
    return text


def snapshot(number):
    """Stories and designs are not in Git, so copy them before anyone edits. The last ten copies stay."""
    source, shelf = ROOT / 'src' / 'productions', HOME / 'snapshots'
    if source.is_dir():
        shutil.copytree(source, shelf / f'{number:04d}', ignore=shutil.ignore_patterns('__pycache__'), dirs_exist_ok=True)
    for old in sorted(p for p in shelf.glob('[0-9]*') if p.is_dir())[:-10]:
        shutil.rmtree(old)


@contextmanager
def alone():
    """One loop at a time."""
    HOME.mkdir(parents=True, exist_ok=True)
    path = HOME / 'running.lock'
    f = open(path, 'a+')
    try:
        if os.name == 'nt':
            import msvcrt
            f.seek(0)
            msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        f.close()
        raise Halt('The loop is already running')
    try:
        yield
    finally:
        f.close()


# ------------------------------------------------------------ one turn of the loop
def give_up(task, number):
    """Three tries failed. Keep the work as a patch, and put the code back exactly as it was."""
    text = diff()
    patch = HOME / 'stuck' / f'{number:04d}-{task["id"]}.patch'
    patch.parent.mkdir(parents=True, exist_ok=True)
    patch.write_text(text, encoding='utf-8', newline='\n')
    if text.strip():
        git('apply', '-R', '--binary', str(patch))
    if changed():
        raise Halt(f'{task["id"]} failed and its changes did not come out cleanly. They are saved in {patch}')
    mark(task['id'], status='stuck')
    keep(open='')
    return patch


def turn(task, number, renders):
    """One task, one session, one verdict. Returns done, again or stuck."""
    snapshot(number)
    before, count = seal(), state().get('tests', 0)
    mark(task['id'], status='doing')
    keep(open=task['id'])
    say(f'{number}. {task["id"]}: {task["title"]} (try {task["tries"] + 1})')
    made, trouble, cost = session(prompt(task, renders), MADE, model=task['model'] or MAKER, effort=task['effort'], number=number, kind=task['id'], write=True, renders=renders and task['picture'])
    faults, verdict = [trouble] if trouble else [], ''
    if made and not made['finished']:
        faults.append('The maker says it is not finished.')
    after = seal()
    faults += [f'{k} was changed or removed, and it is protected' for k in before if before[k] != after.get(k)]
    if any(before[k] != after.get(k) for k in before if k not in GUARDED):
        keep(open=task['id'])
        raise Halt('A session touched protected files: ' + '; '.join(faults))
    for k in GUARDED:
        if before.get(k) != after.get(k):
            git('checkout', 'HEAD', '--', k)
    text, ran = diff(), count
    faults += leaks(text)
    if not faults:
        say('   testing')
        ran, bad = tests()
        faults += bad + ([f'{count - ran} tests disappeared'] if ran < count else [])
    if not faults:
        say('   a fresh reviewer is reading it')
        patch = HOME / 'review.patch'
        patch.write_text(text or 'No tracked file changed.', encoding='utf-8')
        seen, trouble, more = session(judging(task, made, patch), JUDGED, model=READER, number=number, kind=task['id'] + '-review', minutes=20)
        cost += more
        if not seen:
            raise Halt(f'The reviewer could not finish: {trouble}')
        verdict = seen['why']
        faults += [] if seen['passed'] else [f'Reviewer: {seen["why"]}']
    made = made or {}
    lines = [('Did', made.get('did')), ('Checked', made.get('checked')), ('Next', made.get('next')), ('Found', ' | '.join(made.get('found') or [])), ('Cost', f'{cost:.2f} dollars at API prices' if cost else '')]
    if not faults:
        if text.strip():
            message = f'Loop: {task["title"]}\n\n{made["did"]}'
            if leaks('+' + message.replace('\n', '\n+')):
                message = f'Loop: {task["id"]}'
            git('add', '-A')
            author = 'Gemini Neon <noreply@google.com>' if is_agy(task['model'] or MAKER) else 'Claude Opus 5.6 <noreply@anthropic.com>'
            git('commit', '-q', '-m', f'{message}\n\nCo-Authored-By: {author}')
        mark(task['id'], status='done')
        keep(open='', tests=ran)
        note(number, task['id'], 'done', [*lines, ('Reviewer', verdict), ('Commit', git('rev-parse', '--short', 'HEAD').strip() if text.strip() else 'private files only')])
        say(f'   done. {made["did"]}')
        return 'done'
    mark(task['id'], tries=task['tries'] + 1, status='todo')
    last = task['tries'] + 1 >= TRIES
    note(number, task['id'], 'stuck' if last else 'not yet', [*lines, ('Failed on', ' | '.join(faults))])
    say('   not yet: ' + faults[0][:200])
    if last:
        say(f'   three tries failed. Put back, and saved as {give_up(task, number).name}')
    return 'stuck' if last else 'again'


def plan(number):
    """The roadmap is empty, so ask for the next best improvements. Returns how many were added."""
    say(f'{number}. planning the next tasks from the reference videos')
    got, trouble, _ = session(planning(), PLANNED, model=MAKER, number=number, kind='plan', minutes=30)
    if not got:
        raise Halt(f'Planning failed: {trouble}')
    had, added = {t['id'] for t in tasks()}, []
    for t in got['tasks'][:4]:
        if t['id'] not in had:
            add(t['id'], t['title'], t['what'], t['done'], [n for n in t.get('needs') or [] if n in had | set(added)], t['picture'])
            added.append(t['id'])
    note(number, 'plan', f'{len(added)} new tasks', [('Added', ', '.join(added)), ('Why', got['why'])])
    return len(added)


def run(sessions=6, hours=6., renders=False):
    with alone():
        (HOME / 'stop').unlink(missing_ok=True)
        (agy if is_agy(MAKER) else claude)()      # before any task is opened
        if git('branch', '--show-current').strip() in ('main', 'master', ''):
            raise Halt('Make a work branch first. The loop commits, and main is for finished work.')
        opened = state().get('open')
        if changed() and not opened:
            raise Halt(f'There are uncommitted changes the loop did not make: {", ".join(changed()[:5])}. Commit them first, so the loop cannot mix them into its own work.')
        say('checking that the tests pass before anyone starts')
        if not opened:
            ran, bad = tests()
            if bad:
                raise Halt('The tests already fail: ' + ' | '.join(bad))
            keep(tests=ran)
        end, planned = time.time() + hours * 3600, False
        for _ in range(sessions):
            if (HOME / 'stop').exists():
                say('stopped, as asked')
                break
            if time.time() > end:
                say('the time is up')
                break
            number = state().get('number', 0) + 1
            keep(number=number)
            opened = state().get('open')
            task = next((t for t in tasks() if t['id'] == opened and t['status'] != 'done'), None) if opened else ready(renders)
            if opened and not task:
                raise Halt(f'The unfinished work in the folder belongs to {opened}, which the roadmap no longer lists as open.')
            if opened and task['picture'] and not renders:
                raise Halt(f'{opened} is half done and needs pictures. Start again with --renders.')
            if task:
                turn(task, number, renders)
            elif planned or not plan(number):
                say('nothing is left that the loop can do alone')
                break
            else:
                planned = True
        show()


def main(argv=None):
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    s = p.add_subparsers(dest='do', required=True)
    for name in ('status', 'stop'):
        s.add_parser(name)
    for name in ('run', 'prompt'):
        one = s.add_parser(name)
        one.add_argument('--renders', action='store_true', help='allow tasks that need pictures')
        if name == 'run':
            one.add_argument('--sessions', type=int, default=6)
            one.add_argument('--hours', type=float, default=6.)
    s.add_parser('retry').add_argument('id')
    one = s.add_parser('add')
    one.add_argument('id'), one.add_argument('title'), one.add_argument('--what', required=True), one.add_argument('--done', required=True)
    one.add_argument('--needs', default=''), one.add_argument('--picture', action='store_true'), one.add_argument('--model', default=''), one.add_argument('--effort', default='', choices=EFFORTS)
    a = p.parse_args(argv)
    try:
        if a.do == 'status':
            show()
        elif a.do == 'stop':
            HOME.mkdir(parents=True, exist_ok=True)
            (HOME / 'stop').write_text('stop', encoding='utf-8')
            print('The loop stops after the current session.')
        elif a.do == 'retry':
            mark(a.id, status='todo', tries=0)
        elif a.do == 'add':
            add(a.id, a.title, a.what, a.done, [n.strip() for n in a.needs.split(',') if n.strip()], a.picture, a.model, a.effort)
        elif a.do == 'prompt':
            task = ready(a.renders)
            print(prompt(task, a.renders) if task else planning())
        else:
            run(a.sessions, a.hours, a.renders)
    except KeyboardInterrupt:
        print('Stopped. Unfinished work stays in the folder and the next run picks it up.')
        return 1
    except (Halt, ValueError) as error:
        print(f'Stopped: {error}')
        return 1
    return 0


if __name__ == '__main__':
    raise SystemExit(main())

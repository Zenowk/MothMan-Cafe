"""The improvement loop, with a throwaway repository and a pretend agent."""
import contextlib
import io
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import unittest
from unittest import mock

import loop

REAL_SESSION = loop.session
GOOD = {'finished': True, 'did': 'Fixed it.', 'checked': 'The tests.', 'next': ''}


class LoopTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.said, self.asked, self.failing = [], [], []
        (self.root / 'src').mkdir()
        (self.root / 'src' / 'tool.py').write_text('a = 1\n', encoding='utf-8')
        (self.root / 'src' / 'loop.py').write_text('judge\n', encoding='utf-8')
        (self.root / '.gitignore').write_text('work/\nready-to-publish/\n', encoding='utf-8')
        for args in (['init', '-q', '-b', 'improve'], ['config', 'user.email', 't@example.com'], ['config', 'user.name', 'T'], ['config', 'core.autocrlf', 'true'], ['add', '-A'], ['commit', '-q', '-m', 'start']):
            subprocess.run(['git', *args], cwd=self.root, check=True, capture_output=True)
        for name, value in (('ROOT', self.root), ('HOME', self.root / 'work' / 'loop'), ('session', self.session), ('tests', lambda: (5, list(self.failing)))):
            p = mock.patch.object(loop, name, value)
            p.start()
            self.addCleanup(p.stop)
        quiet = contextlib.redirect_stdout(io.StringIO())
        quiet.__enter__()
        self.addCleanup(quiet.__exit__, None, None, None)
        loop.add('first', 'First job', 'Change the tool.', 'a is 2')
        self.work = lambda: (self.root / 'src' / 'tool.py').write_text('a = 2\n', encoding='utf-8')
        self.made, self.seen = GOOD, {'passed': True, 'why': 'It is.'}

    def session(self, text, shape, *, kind, **how):
        self.asked.append((kind, text, how))
        if kind == 'plan':
            return {'tasks': self.said, 'why': 'gaps'}, '', 0.
        if kind.endswith('-review'):
            return self.seen, '', 0.
        self.work()
        return self.made, '', 0.

    def status(self):
        return {t['id']: (t['status'], t['tries']) for t in loop.tasks()}

    def log(self):
        return subprocess.run(['git', 'log', '--format=%s'], cwd=self.root, capture_output=True, text=True).stdout.split('\n')[0]

    def test_a_good_task_is_checked_saved_and_written_down(self):
        loop.run(sessions=1)
        self.assertEqual(self.status(), {'first': ('done', 0)})
        self.assertEqual(self.log(), 'Loop: First job')
        self.assertIn('## 1. first: done', (loop.HOME / 'progress.md').read_text(encoding='utf-8'))
        self.assertEqual([k for k, *_ in self.asked], ['first', 'first-review'])
        self.assertNotIn('Edit', self.asked[1][2])
        self.assertEqual(loop.changed(), [])

    def test_effort_is_medium_unless_the_task_asks(self):
        loop.add('second', 'Hard job', 'x', 'y', effort='high')
        loop.run(sessions=1)
        self.work = lambda: None
        loop.run(sessions=1)
        asked = {k: how.get('effort') for k, _, how in self.asked}
        self.assertEqual((asked['first'], asked['second'], asked['second-review']), ('medium', 'high', None))
        self.assertNotIn('effort', loop.tasks()[1]['body'])
        with self.assertRaises(ValueError):
            loop.add('third', 'Typo', 'x', 'y', effort='hihg')
        loop.mark('second', effort='hihg')
        with self.assertRaisesRegex(loop.Halt, 'hihg'):
            loop.tasks()

    def test_every_agent_is_started_with_its_effort(self):
        job = mock.Mock(returncode=0)
        job.communicate.return_value = (json.dumps({'structured_output': GOOD}), '')
        with mock.patch.object(loop, 'claude', return_value='claude'), mock.patch.object(loop.subprocess, 'Popen', return_value=job) as start:
            for how, level in (({}, 'medium'), ({'effort': 'high'}, 'high')):
                REAL_SESSION('hello', loop.MADE, model='m', number=1, kind='x', **how)
                args = start.call_args[0][0]
                self.assertEqual(args[args.index('--effort') + 1], level)

    def test_the_maker_cannot_pass_its_own_work(self):
        self.seen = {'passed': False, 'why': 'a is still wrong'}
        loop.run(sessions=1)
        self.assertEqual(self.status()['first'], ('todo', 1))
        self.assertIn('a is still wrong', loop.prompt(loop.tasks()[0], False))
        self.assertEqual(self.log(), 'start')

    def test_three_bad_tries_put_the_code_back_and_keep_the_patch(self):
        self.failing = []
        self.work = lambda: ((self.root / 'src' / 'tool.py').write_text('a = 3\n', encoding='utf-8'), (self.root / 'src' / 'new.py').write_text('b = 1\n', encoding='utf-8'))
        self.seen = {'passed': False, 'why': 'no'}
        loop.add('second', 'Waits', 'x', 'y', needs=['first'])
        loop.run(sessions=3)
        self.assertEqual(self.status(), {'first': ('stuck', 3), 'second': ('todo', 0)})
        self.assertEqual((self.root / 'src' / 'tool.py').read_text(encoding='utf-8'), 'a = 1\n')
        self.assertFalse((self.root / 'src' / 'new.py').exists())
        self.assertEqual(len(list((loop.HOME / 'stuck').glob('*.patch'))), 1)

    def test_failing_or_missing_tests_stop_a_task(self):
        def work():
            self.failing = ['test_tool.py: broken']
        self.work = work
        loop.run(sessions=1)
        self.assertEqual(self.status()['first'], ('todo', 1))
        self.assertEqual([k for k, *_ in self.asked], ['first'])      # no reviewer is paid for broken work

    def test_it_never_mixes_in_work_that_is_not_its_own(self):
        (self.root / 'src' / 'tool.py').write_text('a = 9\n', encoding='utf-8')
        with self.assertRaisesRegex(loop.Halt, 'did not make'):
            loop.run(sessions=1)
        self.assertEqual(self.asked, [])

    def test_a_session_cannot_edit_its_judge_or_lose_a_reference(self):
        self.work = lambda: (self.root / 'src' / 'loop.py').write_text('pass everything\n', encoding='utf-8')
        loop.run(sessions=1)
        self.assertEqual(self.status()['first'], ('todo', 1))
        self.assertEqual((self.root / 'src' / 'loop.py').read_text(encoding='utf-8'), 'judge\n')
        video = self.root / 'work' / 'reference-cache' / '7' / 'source.mp4'
        video.parent.mkdir(parents=True)
        video.write_bytes(b'film')
        (loop.HOME / 'references.json').write_text(json.dumps([{'id': '7', 'url': 'u', 'take': 'pace'}]), encoding='utf-8')
        self.work = video.unlink
        with self.assertRaisesRegex(loop.Halt, '7/source.mp4'):
            loop.run(sessions=1)

    def test_private_words_stay_out_of_public_files(self):
        (loop.HOME / 'private-words.txt').write_text('Zorblax\n', encoding='utf-8')
        self.work = lambda: (self.root / 'src' / 'tool.py').write_text('hero = "Zorblax"\n', encoding='utf-8')
        loop.run(sessions=1)
        self.assertIn('private word', (loop.HOME / 'progress.md').read_text(encoding='utf-8'))
        self.assertEqual(self.log(), 'start')

    def test_pictures_wait_for_permission(self):
        loop.mark('first', status='done')
        loop.add('see-it', 'Look at it', 'Render.', 'It looks right', picture=True)
        self.assertIsNone(loop.ready(False))
        self.assertEqual(loop.ready(True)['id'], 'see-it')
        self.assertEqual(loop.agent_env(False)['STUDIO_RENDER'], 'off')

    def test_an_empty_roadmap_is_refilled_once_and_an_empty_plan_ends_the_run(self):
        loop.mark('first', status='done')
        loop.run(sessions=5)
        self.assertEqual([k for k, *_ in self.asked], ['plan'])
        self.said = [{'id': 'better-walk', 'title': 'Better walk', 'what': 'x', 'done': 'y', 'picture': False}]
        loop.run(sessions=5)
        self.assertEqual(self.status()['better-walk'][0], 'done')

    def test_a_used_up_plan_stops_the_loop_and_costs_no_try(self):
        with self.assertRaisesRegex(loop.Halt, 'usage limit'):
            loop.read_report(json.dumps({'is_error': True, 'result': 'Claude usage limit reached'}))
        with self.assertRaisesRegex(loop.Halt, '5-hour limit'):
            loop.read_report(json.dumps({'is_error': True, 'api_error_status': 429, 'result': "You've hit your 5-hour limit"}))
        report, trouble, _ = loop.read_report(json.dumps({'structured_output': GOOD, 'total_cost_usd': 1}))
        self.assertEqual((report, trouble), (GOOD, ''))

    def test_claude_is_found_without_its_folder_in_path(self):
        exe = self.root / '.local' / 'bin' / 'claude.exe'
        exe.parent.mkdir(parents=True)
        exe.write_bytes(b'')
        with mock.patch.object(loop.shutil, 'which', return_value=None), mock.patch.dict(loop.os.environ, {'STUDIO_ORIG_USERPROFILE': str(self.root)}):
            self.assertEqual(loop.claude(), str(exe))
            exe.unlink()
            with self.assertRaisesRegex(loop.Halt, 'not found'):
                loop.run(sessions=1)
        self.assertEqual(self.status()['first'], ('todo', 0))

    def test_gemini_neon_runs_through_agy_with_effort_and_guards(self):
        exe = self.root / 'AppData' / 'Local' / 'agy' / 'bin' / 'agy.exe'
        exe.parent.mkdir(parents=True)
        exe.write_bytes(b'')
        with mock.patch.object(loop.shutil, 'which', return_value=None), mock.patch.dict(loop.os.environ, {'STUDIO_ORIG_USERPROFILE': str(self.root)}):
            self.assertEqual(loop.agy(), str(exe))
        job = mock.Mock(returncode=0)
        job.communicate.return_value = (json.dumps({'status': 'SUCCESS', 'structured_output': GOOD}), '')
        with mock.patch.object(loop, 'agy', return_value='agy'), mock.patch.object(loop.subprocess, 'Popen', return_value=job) as start:
            for how, expected in (({'write': True}, 'gemini-4-neon-medium'), ({'write': True, 'effort': 'high'}, 'gemini-4-neon-high'), ({'write': False, 'effort': 'max'}, 'gemini-4-neon-xhigh')):
                REAL_SESSION('hello', loop.MADE, model='gemini-4-neon', number=1, kind='x', **how)
                args = start.call_args[0][0]
                self.assertEqual(args[0], 'agy')
                self.assertEqual(args[args.index('--model') + 1], expected)
                perms = json.loads(args[args.index('--settings') + 1])['permissions']
                self.assertEqual(perms['allow'], ['command(*)', 'read_file(*)', 'write_file(*)'] if how['write'] else ['command(*)', 'read_file(*)'])
                self.assertTrue(any('publish' in d for d in perms['deny']))
                self.assertEqual('write_file(*)' in perms['deny'], not how['write'])
        with mock.patch.dict(loop.os.environ, {'SSH_CONNECTION': '1 2 3 4', 'GEMINI_HOME': 'x', 'ANTIGRAVITY_AGENT': '1'}):
            env = loop.agent_env(False)
            self.assertFalse(any(k in env for k in ('SSH_CONNECTION', 'GEMINI_HOME', 'ANTIGRAVITY_AGENT')))
        with self.assertRaisesRegex(loop.Halt, 'authentication'):
            loop.read_report(json.dumps({'status': 'ERROR', 'error': 'authentication failed or timed out'}))
        with self.assertRaisesRegex(loop.Halt, 'quota'):
            loop.read_report(json.dumps({'status': 'ERROR', 'error': 'quota exhausted'}))

    def test_old_progress_moves_to_the_archive(self):
        for i in range(13):
            loop.note(i, 'first', 'done', [('Did', f'thing {i}')])
        page = (loop.HOME / 'progress.md').read_text(encoding='utf-8')
        self.assertEqual(page.count('\n## '), loop.RECENT)
        self.assertLess(page.index('thing 12'), page.index('thing 11'))
        self.assertIn('thing 0', (loop.HOME / 'progress-archive.md').read_text(encoding='utf-8'))


if __name__ == '__main__':
    unittest.main()

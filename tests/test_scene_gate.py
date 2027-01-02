from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest import mock

import numpy as np
import soundfile as sf

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))

import daily_loop
import render
import scene_gate

GOOD = dict.fromkeys(scene_gate.CRITERIA, 4)
NOTE = 'Her eyes drop at 3.2s before she answers him'


class SceneGateTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.ep = SimpleNamespace(
            id='fixture', slug='Fixture', duration=62, music_in_tiktok=False, impact_cues=(), frame_style='full', renderer='eevee',
            script=[(0, 'One.'), (4, 'Two.'), (9, 'Three.'), (40, 'Four.')], validate_script=lambda: None)
        places = {n: (lambda _s, n=n: self.root / n) for n in ('audio_dir', 'review_dir', 'publish_dir', 'published_dir')}
        for target, values in ((scene_gate, {**places, 'GATE_DIR': self.root / 'gate', 'get_episode': lambda _s: self.ep}),
                               (render, {'get_episode': lambda _s: self.ep, 'review_dir': places['review_dir']})):
            for name, value in values.items():
                p = mock.patch.object(target, name, value)
                p.start()
                self.addCleanup(p.stop)
        p = mock.patch.object(daily_loop, 'update_pipeline_stage')
        self.stage = p.start()
        self.addCleanup(p.stop)
        self.voice()

    def voice(self, gain=.3, at=0, seconds=62):
        path = self.root / 'audio_dir' / 'clean.wav'
        path.parent.mkdir(exist_ok=True)
        wav = sf.read(path, dtype='float32')[0] if path.is_file() else np.zeros(62 * 8000, 'float32')
        t = np.arange(seconds * 8000) / 8000
        wav[at * 8000:(at + seconds) * 8000] = gain * np.sin(t * 900)
        sf.write(path, wav, 8000)

    def take(self, ok=True):
        """A rendered scene without Blender."""
        data = scene_gate.load(self.ep)
        clip = self.root / f"take-{len(data['takes'])}.mp4"
        clip.write_bytes(b'clip%d' % len(data['takes']))
        data['takes'].append({'number': 1, 'start': 0., 'end': 10., 'clip': str(clip), 'sheet': 's.jpg', 'clip_hash': scene_gate._file_hash(clip),
                              'voice_hash': scene_gate.voice_hash(self.ep, 0, 10), 'motion': {'ok': ok, 'findings': [] if ok else ['single_frame_flash']}})
        scene_gate.write_json(scene_gate.folder(self.ep) / 'gate.json', data)
        return clip

    def verdict(self, heard=True, by='critic', **low):
        return scene_gate.record_verdict('fixture', by, {**GOOD, **low}, heard=heard, note=NOTE)

    def fail(self, **low):
        self.assertEqual(self.verdict(**low)['state'], 'waiting')
        return self.verdict(by='second', **low)

    def test_full_render_refused_until_the_scene_passes(self):
        with mock.patch.object(render, 'render_session') as blender:
            for options in ({}, {'resume': True}, {'encode_only': True}, {'no_encode': True}, {'frame_range': (0, 1400)}):
                with self.subTest(options=options), self.assertRaises(scene_gate.GateClosed):
                    render.run('fixture', False, fps=24, frames_dir=self.root / 'frames', **options)
            blender.assert_not_called()
        self.take()
        with self.assertRaises(scene_gate.GateClosed):
            scene_gate.require('fixture')
        self.assertTrue(self.verdict()['ok'])
        self.assertEqual(scene_gate.require('fixture')['state'], 'passed')

    def test_short_ranges_are_free_but_cannot_add_up_to_a_film(self):
        frames = self.root / 'frames'
        frames.mkdir()
        scene_gate.require('fixture', frames_dir=frames, ranges=[(0, 120)], fps=24)
        for i in range(300):
            (frames / f'frame_{i:06d}.png').touch()
        scene_gate.require('fixture', frames_dir=frames, ranges=[(100, 200)], fps=24)
        with self.assertRaises(scene_gate.GateClosed):
            scene_gate.require('fixture', frames_dir=frames, ranges=[(300, 420)], fps=24)

    def test_every_score_sound_and_motion_must_hold(self):
        self.take()
        with self.assertRaisesRegex(ValueError, 'hear'):
            self.verdict(heard=False)
        self.assertIn('voice scored 3', self.fail(voice=3)['reason'])
        self.take(ok=False)
        self.assertIn('single_frame_flash', self.verdict()['reason'])
        self.take()
        with self.assertRaises(ValueError):
            scene_gate.record_verdict('fixture', 'critic', GOOD, heard=True, note='looks good')

    def test_two_critics_must_agree_before_a_take_fails(self):
        self.take()
        self.assertEqual(self.verdict(motion=3)['state'], 'waiting')
        with self.assertRaises(scene_gate.GateClosed):
            scene_gate.require('fixture')
        with self.assertRaisesRegex(ValueError, 'already judged'):
            self.verdict()
        self.assertEqual(self.verdict(by='second')['state'], 'passed')
        self.take()
        self.verdict(motion=3)
        gate = self.verdict(by='second', world=2)
        self.assertEqual(gate['state'], 'failed')
        self.assertTrue('motion scored 3' in gate['reason'] and 'world scored 2' in gate['reason'])
        with self.assertRaisesRegex(ValueError, 'already decided'):
            self.verdict(by='third')

    def test_last_take_cannot_be_replaced_while_it_waits_for_the_second_critic(self):
        for _ in range(2):
            self.take()
            self.fail(faces=2)
        self.take()
        self.verdict(faces=2)
        with self.assertRaisesRegex(scene_gate.GateClosed, 'last take'):
            scene_gate.render('fixture', 0)

    def test_pass_goes_stale_when_its_clip_or_voice_changes(self):
        clip = self.take()
        self.verdict()
        self.voice(.5, at=30, seconds=5)
        self.assertTrue(scene_gate.evaluate(self.ep)['ok'], 'sound outside the scene does not matter')
        self.voice(.5, at=3, seconds=2)
        self.assertEqual(scene_gate.evaluate(self.ep)['state'], 'stale')
        self.take()
        self.verdict()
        clip = Path(scene_gate.load(self.ep)['takes'][-1]['clip'])
        clip.write_bytes(b'swapped')
        self.assertEqual(scene_gate.evaluate(self.ep)['state'], 'stale')

    def test_three_failures_stop_until_the_creator_decides(self):
        for _ in range(3):
            self.take()
            gate = self.fail(faces=2)
        self.assertEqual(gate['state'], 'blocked')
        self.voice(.5, at=3, seconds=2)
        self.assertEqual(scene_gate.evaluate(self.ep)['state'], 'blocked', 'a new voice does not buy new tries')
        with self.assertRaises(scene_gate.GateClosed):
            scene_gate.render('fixture', 0)
        self.assertEqual(scene_gate.reopen('fixture', 'new voice')['state'], 'missing')
        self.assertEqual(len(scene_gate.load(self.ep)['history'][0]['takes']), 3)
        self.take()
        self.assertTrue(scene_gate.approve('fixture')['ok'])

    def test_finished_cuts_keep_working_unless_their_scene_failed(self):
        (self.root / 'review_dir').mkdir()
        (self.root / 'review_dir' / 'TikTok.mp4').touch()
        scene_gate.require('fixture')
        self.take()
        self.fail(world=1)
        with self.assertRaises(scene_gate.GateClosed):
            scene_gate.require('fixture')

    def test_window_needs_dialogue_and_sound(self):
        self.assertEqual(scene_gate.window(self.ep, 0), (0, 10))
        for at, seconds in ((39, 10), (0, 4), (58, 10), (0, 30)):
            with self.subTest(at=at), self.assertRaises(ValueError):
                scene_gate.window(self.ep, at, seconds)
        self.voice(0.)
        with self.assertRaises(ValueError):
            scene_gate.window(self.ep, 0)

    def test_cli_render_defaults_to_full_film_width(self):
        fake_take = {'number': 1, 'clip': 'take-1.mp4', 'sheet': 'take-1.jpg', 'motion': {'ok': True, 'findings': []}}
        with mock.patch.object(scene_gate, 'render', return_value=fake_take) as mocked, mock.patch('builtins.print'):
            rc = scene_gate.main(['render', 'fixture', '--at', '0'])
        self.assertEqual(rc, 0)
        mocked.assert_called_once_with('fixture', 0.0, scene_gate.DEFAULT, width=1080)


if __name__ == '__main__':
    unittest.main()

from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest import mock

import numpy as np
from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))

import impact_art
import motion_qa
import vfx
from audio import RATE, impact_tracks

INSERT = {'time': 2.0, 'type': 'insert_card', 'prompt': 'a figure trapped in a subway door, screaming',
          'subliminal_text': 'LET ME OUT'}
HIT = {'time': 4.0, 'type': 'silhouette_impact', 'seed': 7}


def no_backend():
    return dict(impact_art.DEFAULTS)


class Scene:
    """Stand-in render session: a moving block, with deterministic random access by time."""
    captions = None

    def render_image(self, t):
        image = Image.new('RGB', (270, 480), (30, 34, 48))
        x = 40 + int(t * 30) % 150
        ImageDraw.Draw(image).rectangle((x, 160, x + 60, 340), fill=(225, 190, 160))
        return image


class SchemaTests(unittest.TestCase):
    def test_defaults_and_sorting(self):
        self.assertEqual(vfx.parse_cues([]), [])
        cues = vfx.parse_cues([HIT, INSERT], 60)
        self.assertEqual([c.time for c in cues], [2.0, 4.0])
        self.assertEqual((cues[0].style, cues[0].hitstop_frames, cues[0].impact_frames, cues[0].shake_intensity),
                         ('ink_sketch', 2, 2, .6))

    def test_rejects_bad_cues(self):
        for bad in ([{'time': 1, 'type': 'insert_card'}], [{**HIT, 'time': 99}], [{**HIT, 'shake_intensity': 2}],
                    [{**HIT, 'subliminal_text': 'one two three four five six'}], [{**HIT, 'typo': 1}],
                    [HIT, {**HIT, 'time': 4.5}]):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                vfx.parse_cues(bad, 60)

    def test_more_than_three_cues_warns(self):
        cues = vfx.parse_cues([{**HIT, 'time': n * 3} for n in range(4)], 60)
        self.assertTrue(vfx.cue_warnings(cues))


class TimelineTests(unittest.TestCase):
    def test_hitstop_impact_and_punch_replace_frames(self):
        cues = vfx.parse_cues([INSERT])
        modes = [vfx.plan(f, 30, cues)[:2] for f in range(56, 68)]
        self.assertEqual(modes[:2], [('none', 56), ('none', 57)])
        self.assertEqual(modes[2:4], [('hold', 57)] * 2)
        self.assertEqual(modes[4:6], [('impact', 60)] * 2)
        self.assertEqual([m for m, _ in modes[6:11]], ['punch'] * 5)
        self.assertEqual(modes[11], ('none', 67))

    def test_cue_at_zero_has_no_negative_frames(self):
        cues = vfx.parse_cues([{**INSERT, 'time': 0}])
        self.assertEqual(vfx.plan(0, 30, cues)[:2], ('impact', 0))


class PostFxTests(unittest.TestCase):
    def test_session_effects_and_letterbox(self):
        cues = vfx.parse_cues([INSERT, HIT])
        card = Image.new('RGB', (83, 121), 'white')
        session = vfx.FxSession(Scene(), cues, 'letterbox', {0: card}, 30)
        plain = session.render_image(1.0)
        self.assertEqual(plain.size, (270, 480))
        self.assertEqual(plain.getpixel((5, 5)), (0, 0, 0))
        self.assertEqual(plain.crop((0, 105, 270, 375)).tobytes(),
                         Scene().render_image(1.0).crop((0, 105, 270, 375)).tobytes())
        impact = session.render_image(2.0)
        self.assertGreater(np.asarray(impact.crop((0, 105, 270, 375))).mean(), 180)
        self.assertEqual(impact.getpixel((5, 5)), (0, 0, 0))
        silhouette = np.asarray(session.render_image(4.0).crop((0, 105, 270, 375)).convert('L'))
        self.assertGreater(((silhouette < 40) | (silhouette > 215)).mean(), .85)

    def test_full_frame_without_an_active_cue_is_untouched(self):
        session = vfx.FxSession(Scene(), vfx.parse_cues([HIT]), 'full', {}, 30)
        self.assertEqual(session.render_image(1.0).tobytes(), Scene().render_image(1.0).tobytes())
        self.assertNotEqual(session.render_image(4.1).tobytes(), Scene().render_image(4.1).tobytes())

    def test_python_captions_are_drawn_after_effects(self):
        scene = Scene()
        scene.captions = [[0, 5, 'HELLO']]
        session = vfx.FxSession(scene, [], 'letterbox', {}, 30)
        self.assertIsNone(scene.captions)
        self.assertEqual(session.captions, [[0, 5, 'HELLO']])

    def test_preview_strip(self):
        session = vfx.FxSession(Scene(), vfx.parse_cues([HIT]), 'full', {}, 30)
        sheet = vfx.strip_sheet(session, 60)
        self.assertGreater(sheet.width, sheet.height // 2)

    def test_motion_qa_accepts_marked_impact_frames(self):
        session = vfx.FxSession(Scene(), vfx.parse_cues([{**INSERT, 'time': .2, 'impact_frames': 1}]), 'full',
                                {0: Image.new('RGB', (270, 480), 'white')}, 30)
        with TemporaryDirectory() as temp:
            folder = Path(temp)
            for f in range(14):
                session.render_image(f / 30).save(folder / f'frame_{f:06d}.png')
            kinds = {x['kind'] for x in motion_qa.analyze_frames(folder)['findings']}
            self.assertIn('single_frame_flash', kinds)
            vfx.write_marker(folder, {'windows': vfx.active_windows(session.cues, 30)})
            kinds = {x['kind'] for x in motion_qa.analyze_frames(folder)['findings']}
            self.assertNotIn('single_frame_flash', kinds)


class ArtTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.cache = Path(temp.name)
        patcher = mock.patch.dict('os.environ', {'STUDIO_IMPACT_FALLBACK': ''})
        patcher.start()
        self.addCleanup(patcher.stop)

    def cards(self, config=None, **kwargs):
        return impact_art.ensure_cards('demo', vfx.parse_cues([INSERT]), config=config or no_backend(),
                                       cache_dir=self.cache, **kwargs)

    def test_missing_backend_explains_setup(self):
        with self.assertRaisesRegex(impact_art.ImpactArtError, 'impact-backend.json'):
            self.cards()

    def test_fallback_is_cached_then_replaced_by_a_real_backend(self):
        first = self.cards(fallback=True)[0]
        self.assertEqual(first['source'], 'fallback')
        stamp = first['path'].stat().st_mtime_ns
        self.assertEqual(self.cards(fallback=True)[0]['path'].stat().st_mtime_ns, stamp)

        calls = []

        class Fake:
            def __init__(self, config):
                pass

            def prepare(self):
                calls.append('prepare')

            def generate(self, prompt, negative, size, seed):
                calls.append(prompt)
                return Image.new('RGB', size, (90, 90, 90))

            def unload(self):
                calls.append('unload')

        config = {**no_backend(), 'backend': 'fake'}
        with mock.patch.dict(impact_art.BACKENDS, {'fake': Fake}):
            real = self.cards(config)[0]
            self.assertEqual(real['source'], 'fake')
            self.assertIn('subway door', calls[1])
            self.assertEqual(calls[-1], 'unload')
            done = len(calls)
            self.assertEqual(self.cards(config)[0]['seed'], real['seed'])
            self.assertEqual(len(calls), done, 'cache hit must not touch the backend')
            self.cards(config, regen=True)
            self.assertGreater(len(calls), done)
        # Cached real art is reused even when the backend is gone.
        self.assertEqual(self.cards()[0]['source'], 'fake')

    def test_remote_urls_are_refused(self):
        with self.assertRaisesRegex(impact_art.ImpactArtError, 'local only'):
            impact_art.make_backend({**no_backend(), 'backend': 'a1111', 'url': 'http://example.com:7860'})

    def test_no_insert_cards_needs_no_backend(self):
        self.assertEqual(impact_art.ensure_cards('demo', vfx.parse_cues([HIT]), config=no_backend(),
                                                 cache_dir=self.cache), {})

    def test_unknown_style(self):
        with self.assertRaisesRegex(ValueError, 'Unknown impact style'):
            impact_art.build_prompt(vfx.parse_cues([{**INSERT, 'style': 'oil'}])[0])


class AudioTests(unittest.TestCase):
    def test_duck_ends_on_the_cue_and_hit_starts_on_it(self):
        gain, hits = impact_tracks([1.0], RATE * 2)
        at = RATE
        self.assertAlmostEqual(float(gain[at - RATE // 20]), .12, places=2)
        self.assertEqual(float(gain[at - round(.07 * RATE)]), 1.0)
        self.assertEqual(float(gain[at]), 1.0)
        self.assertFalse(hits[:at].any())
        self.assertGreater(np.abs(hits[at:at + RATE // 10]).max(), .2)

    def test_no_cues_and_edges(self):
        gain, hits = impact_tracks([], RATE)
        self.assertTrue((gain == 1).all() and not hits.any())
        impact_tracks([0.0, .99], RATE)

    def test_mix_is_unchanged_by_default_and_ducks_the_bed_only(self):
        import soundtrack
        import stories

        def foley(bus, rng):
            bus += .05

        spec = soundtrack.standard_score(foley=foley)
        ep = stories.Episode(id='x', title='X', part=None, duration=4, script=[(0, 'hi')], scene_module='x.js',
                             sound_key='x')
        stem = np.zeros(RATE * 4, np.float32)
        with mock.patch.object(soundtrack, 'get_episode', lambda _: ep), \
                mock.patch.dict(soundtrack.SOUND_SPECS, {'x': spec}):
            scored, clean = soundtrack.mix('x', stem)
            again = soundtrack.mix('x', stem, bed_gain=None, hits=None)
            gain, hits = impact_tracks([2.0], len(stem))
            ducked_scored, ducked_clean = soundtrack.mix('x', stem, bed_gain=gain, hits=hits)
        self.assertTrue(np.array_equal(scored, again[0]) and np.array_equal(clean, again[1]))
        at = RATE * 2
        window = slice(at - round(.05 * RATE), at - round(.01 * RATE))
        for loud, quiet in ((scored, ducked_scored), (clean, ducked_clean)):
            self.assertLess(np.abs(quiet[window]).mean(), np.abs(loud[window]).mean() * .4)
        self.assertGreater(np.abs(ducked_clean[at:at + 4800]).max(), np.abs(clean[at:at + 4800]).max() + .1)


if __name__ == '__main__':
    unittest.main()

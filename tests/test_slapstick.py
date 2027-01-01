"""Cartoon falls, the anime and game worlds, and filming only what changed."""
from contextlib import contextmanager
from math import hypot
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
import eevee_render
import slapstick
import stage
import story_sound


def story(**line):
    return {'place': {'kind': 'arena'}, 'mood': 'sitcom', 'cast': {'Ann': [0, 0], 'Bob': [1, 0]}, 'props': [{'name': 'pie', 'kind': 'cake'}],
            'lines': [{'who': 'Ann', 'say': 'Hello there.', 'hold': 1., **line}]}


class FallTests(unittest.TestCase):
    def test_every_fall_starts_standing_and_ends_on_the_floor_without_jumping(self):
        for how in ('flat', 'trip', 'fly'):
            f = slapstick.Fall(1., how, (0, 0), 0., by=(-1, 0))
            self.assertIsNone(f.state(.99))
            self.assertAlmostEqual(slapstick.feet(f.state(1.))[2], 0., places=5)
            self.assertAlmostEqual(f.state(f.land + 2)['at'][2], slapstick.THICK, places=5)
            last = None
            for i in range(240):
                now = f.state(1. + i / 100)['at']
                if last:
                    self.assertLess(hypot(now[0] - last[0], now[1] - last[1], now[2] - last[2]), .16, how)
                last = now

    def test_getting_up_ends_exactly_where_he_stands(self):
        f = slapstick.Fall(1., 'fly', (0, 0), 20., to=(2, .5), by=(-1, 0))
        f.up = 4.
        end = f.state(4. + slapstick.RISE - 1e-6)
        x, y, z = slapstick.feet(end)
        self.assertAlmostEqual(x, 2., places=3), self.assertAlmostEqual(y, .5, places=3), self.assertAlmostEqual(z, 0., places=2)
        self.assertAlmostEqual((end['yaw'] - 20 + 180) % 360 - 180, 0., places=2)
        self.assertIsNone(f.state(4. + slapstick.RISE))

    def test_a_punch_sends_him_away_from_the_fist(self):
        self.assertGreater(slapstick.Fall(0, 'fly', (0, 0), 0., by=(-1, 0)).end[0], 1)
        self.assertLess(slapstick.Fall(0, 'fly', (0, 0), 0., by=(1, 0)).end[0], -1)

    def test_bad_hits_are_named_before_blender_starts(self):
        def bad(*lines):
            s = story()
            s['lines'] = [{'who': 'Ann', 'say': 'Hi.', 'hold': 1., **l} for l in lines]
            return ' '.join(stage.validate(s))
        self.assertEqual(bad({'hit': {'Ann': {'how': 'fly', 'by': 'Bob'}}}, {'up': ['Ann']}, {'move': {'Ann': [1, 1, 0]}}), '')
        self.assertEqual(bad({'hit': {'Ann': {'by': 'pie'}}, 'pop': {'Ann': '-99'}, 'bar': {'Ann': 5}, 'aura': {'Bob': 'gold'}}), '')
        self.assertIn('how is', bad({'hit': {'Ann': 'sideways'}}))
        self.assertIn('on the floor', bad({'hit': {'Ann': 'flat'}}, {'move': {'Ann': [1, 1, 0]}}))
        self.assertIn('not on the floor', bad({'up': ['Ann']}))
        self.assertIn('see it land', bad({'hit': {'Ann': 'flat'}, 'hold': .2}))

    def test_hits_bring_their_own_sound(self):
        line = {'hit': {'Ann': {'how': 'fly', 'by': 'Bob'}}, 'hold': 1.2}
        got = [name for _, name in slapstick.sounds(line, 0., 3.)]
        self.assertEqual(got, ['whoosh', 'punch', 'thud'])
        self.assertTrue({n for how in slapstick.HOW for _, n in slapstick.sounds({'hit': {'Ann': how}, 'up': ['Ann'], 'pop': {'Ann': {'text': 'UP', 'color': 'gold'}}, 'aura': {'Ann': 'red'}}, 0., 3.)} <= set(story_sound.SOUNDS))


class WorldTests(unittest.TestCase):
    def test_every_world_has_places_to_look_at_and_needs_no_hour(self):
        for kind in stage.WORLDS:
            s = story(to=next(iter(stage.anchors(kind))))
            s['place'] = {'kind': kind}
            s['mood'] = 'night' if kind == 'dungeon' else 'golden'
            self.assertEqual(stage.validate(s), [], kind)
        self.assertIn('cannot look at', ' '.join(stage.validate(story(to='throne'))))


class FilmFramesTests(unittest.TestCase):
    def film(self, folder, looks, frames=range(60), cues=None, fail=()):
        from PIL import Image
        filmed = []

        class Session:
            def film(self, t, out, have=''):
                i = round(t * 10)
                if i in fail:
                    raise RuntimeError('gone')
                if have == looks(i):
                    return have, False
                filmed.append(i)
                Image.new('RGB', (54, 96), (i, 0, 0)).save(out)
                return looks(i), True

        @contextmanager
        def session(*a, **k):
            yield Session()
        with mock.patch.object(eevee_render, 'render_session', session):
            count = eevee_render.film_frames('x.json', (54, 96), frames, folder, 10, captions_data=cues, workers=2)
        return sorted(filmed), count

    def test_only_changed_frames_are_filmed_again(self):
        with TemporaryDirectory() as temp:
            first, count = self.film(temp, str)
            self.assertEqual((first, count), (list(range(60)), 60))
            self.assertEqual(self.film(temp, str), ([], 0))
            self.assertEqual(self.film(temp, lambda i: 'new' if i in (7, 41) else str(i))[0], [7, 41])
            self.assertEqual(len(list(Path(temp).glob('frame_*.png'))), 60)

    def test_a_changed_caption_is_filmed_again(self):
        with TemporaryDirectory() as temp:
            self.film(temp, str, cues=[(1., 2., 'OLD WORD')])
            again, _ = self.film(temp, str, cues=[(1., 2., 'NEW WORD')])
            self.assertEqual(again, list(range(10, 20)))

    def test_missing_frames_are_an_error(self):
        with TemporaryDirectory() as temp, self.assertRaises(RuntimeError):
            self.film(temp, str, fail=(30, 31))

    def test_notes_in_the_kit_do_not_cost_a_render_but_the_set_does(self):
        a = stage.picture_hash(story())
        self.assertTrue(all(callable(getattr(stage, name)) for name in stage.OFF_CAMERA))
        self.assertEqual(a, stage.picture_hash(story(say='Other words.')))
        self.assertNotEqual(a, stage.picture_hash({**story(), 'place': {'kind': 'obby'}}))


if __name__ == '__main__':
    unittest.main()

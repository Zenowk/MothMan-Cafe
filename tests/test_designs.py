"""The gate between a model and the film. Blender is never started here."""
import io
import json
from contextlib import redirect_stdout
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest import mock

from PIL import Image

import designs
import pipeline
import stage
import story

BOX = {'on': 'torso', 'kind': 'box', 'size': [1, 1, 1], 'color': [.5, .5, .5]}


def rich(**more):
    """Fourteen different shapes in three materials."""
    shapes = [{**BOX, 'size': [.3 + .1 * i, .4, .5], 'material': ('cloth', 'metal', 'leather')[i % 3]} for i in range(14)]
    return {'who': 'a test subject', 'base': 'person', 'shapes': shapes, **more}


class PlainTests(unittest.TestCase):
    def count(self, shapes, **more):
        d = {'who': 'a test subject', 'shapes': shapes, **more}
        self.assertEqual(designs.check(d), [])
        return len(designs.drawn(d)[0])

    def test_equal_boxes_are_one_shape(self):
        d = rich(shapes=[{**BOX, 'material': m} for m in ('cloth', 'metal', 'leather', 'skin', 'wood', 'bone', 'gold') * 2])
        self.assertEqual(designs.check(d), [])
        self.assertIn('1 different shape(s)', designs.size_up(d)[0])
        self.assertEqual(designs.size_up(rich()), [])

    def test_moving_turning_or_painting_a_copy_does_not_make_it_new(self):
        changes = ({'at': [0, 0, 1]}, {'turn': [0, 0, 45]}, {'color': [1, 0, 0]}, {'material': 'gold'}, {'on': 'head'}, {'side': 'L', 'on': 'hand'}, {'scale': 2},
                   {'name': 'belt'}, {'mirror': True}, {'around': 6}, {'taper': [1, 1]}, {'size': [1.01, 1, 1]}, {'note': 'new'})
        self.assertEqual(self.count([BOX, *({**BOX, **c} for c in changes)]), 1)
        self.assertEqual(self.count([BOX, {**BOX, 'taper': [.5, .5]}, {**BOX, 'size': [1, 1, 2]}, {**BOX, 'wrap': .74}]), 4)

    def test_shapes_made_of_points_are_compared_from_their_first_point(self):
        tube = lambda x: {'on': 'head', 'kind': 'tube', 'path': [[x, 0, 0], [x, 0, 1]]}
        plate = lambda x: {'on': 'head', 'kind': 'plate', 'points': [[x, 0], [x + 1, 0], [x, 1]]}
        loft = lambda z: {'on': 'head', 'kind': 'loft', 'sections': [{'z': z, 'w': 1, 'd': 1}, {'z': z + 1, 'w': .5, 'd': 1}]}
        self.assertEqual(self.count([make(k * .3) for make in (tube, plate, loft) for k in range(5)]), 3)

    def test_every_kind_of_shape_can_be_compared(self):
        import sculpt
        self.assertEqual(set(designs.FORM), set(sculpt.SHAPES))
        self.assertEqual(set(designs.PLAIN), set(designs.BASES))

    def test_only_materials_on_screen_count(self):
        body = {'torso': {'material': 'metal'}, 'belly': {'material': 'gold'}}
        grain = lambda **more: designs.drawn(rich(shapes=[BOX], body=body, **more))[1]
        self.assertEqual(grain(), {'plastic', 'metal'})
        self.assertEqual(grain(hide=['torso']), {'plastic'})
        self.assertEqual(grain(base='beast'), {'plastic', 'metal'})
        self.assertEqual(grain(base='beast', hide=['head', 'torso', 'legs', 'tail']), {'plastic'})
        self.assertEqual(designs.drawn(rich(base='beast', shapes=[BOX], body={**body, 'head': {'material': 'fur'}}))[1], {'plastic', 'fur'})

    def test_a_limb_the_body_does_not_have_draws_nothing(self):
        hat = {**BOX, 'on': 'hand', 'material': 'gold'}
        for base, seen in (('person', 1), ('brute', 1), ('beast', 0), ('blob', 0)):
            self.assertEqual(len(designs.drawn(rich(base=base, shapes=[hat]))[0]), seen, base)
        self.assertEqual(len(designs.drawn(rich(base='crawler', shapes=[{**hat, 'on': 'shin'}]))[0]), 1)


class LookTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        for target, name, value in ((story, 'KIT', self.root / 'kit'), (designs, 'OUT', self.root / 'out')):
            p = mock.patch.object(target, name, value)
            p.start()
            self.addCleanup(p.stop)
        self.art, self.ref = self.root / 'kit' / 'designs' / 'guard' / 'sheet.png', self.root / 'ref.png'
        self.art.parent.mkdir(parents=True)
        self.paint(self.art, 'red'), self.paint(self.ref, 'green')
        self.save(rich(references=[str(self.ref)]))

    def paint(self, path, colour):
        Image.new('RGB', (8, 4), colour).save(path)

    def save(self, d):
        designs.path('guard').write_text(json.dumps(d), encoding='utf-8')

    def film(self, during=None):
        """Run the real sheet command with the Blender pictures faked."""
        def blender(args, source):
            for key in ('front', 'side', 'back', 'face', 'power', 'shape'):
                Image.new('RGBA', (40, 53), 'blue').save(Path(args[1]) / f'{key}.png')
            if during:
                during()
        with mock.patch.object(stage, 'blender', blender), mock.patch.object(story, 'series', return_value={'lead': 'Nora'}):
            designs.sheet(['guard'], 40)

    def look(self, reader, score):
        return designs.look('guard', reader, 'a guard in heavy armour', score, 'make the helmet much bigger')

    def test_a_reader_votes_once_per_version(self):
        self.film()
        self.look('D1', 3)
        for name in ('D1', ' d1 ', 'D-1'):
            with self.assertRaisesRegex(ValueError, 'already judged'):
                self.look(name, 5)
        self.film()      # filming the same version again is not a new round
        with self.assertRaisesRegex(ValueError, 'already judged'):
            self.look('D1', 5)
        with self.assertRaisesRegex(ValueError, 'needs a name'):
            self.look(' - ', 5)
        self.assertEqual(len(designs.record('guard')['looks']), 1)

    def test_a_low_vote_stays_until_the_model_changes(self):
        self.film()
        self.look('D1', 5)
        self.assertEqual(designs.state('guard'), ([], []))
        self.look('D2', 2)
        said = io.StringIO()
        with redirect_stdout(said):
            designs.main(['look', 'guard', '--reader', 'D3', '--sees', 'a guard in heavy armour', '--score', '5'])
        self.assertEqual(said.getvalue().strip(), 'NOT YET')
        self.assertIn('scored 2 of 5', designs.state('guard')[0][0])
        self.save(rich(size=2.2, references=[str(self.ref)]))
        self.film()
        self.look('D1', 4)      # the same reader may judge the new version
        self.assertEqual(designs.state('guard'), ([], []))

    def test_a_new_drawing_or_reference_needs_a_new_look(self):
        data = {'creatures': {'Guard': {'design': 'guard'}}}
        picture = designs.fingerprint(designs.load('guard'))
        for n, change in enumerate((lambda: self.paint(self.art, 'white'), lambda: self.paint(self.ref, 'black'), lambda: self.save(rich(references=[])))):
            self.film()
            self.look(f'D{n}', 4)
            self.assertEqual(pipeline._test_model('x', data), [])
            change()
            with self.assertRaisesRegex(pipeline.NotYet, 'no sheet for this version'):
                pipeline._test_model('x', data)
            with self.assertRaisesRegex(ValueError, 'changed after the sheet'):
                self.look('D9', 5)
            self.film()
            with self.assertRaisesRegex(pipeline.NotYet, 'fresh pair of eyes'):
                pipeline._test_model('x', data)
        self.assertEqual(designs.fingerprint(designs.load('guard')), picture)      # the film does not render again for this

    def test_an_edit_during_filming_needs_another_sheet(self):
        self.film(lambda: self.save(rich(size=2.5)))
        self.assertIn('no sheet for this version', designs.state('guard')[1][0])


if __name__ == '__main__':
    unittest.main()

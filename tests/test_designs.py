"""The gate between a model and the film. Blender is never started here."""
import io
import json
from contextlib import redirect_stdout
from pathlib import Path
from tempfile import TemporaryDirectory
from types import ModuleType, SimpleNamespace
import unittest
from unittest import mock

import numpy as np
from PIL import Image

import creatures
import designs
import pipeline
import sculpt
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


class OptionTests(unittest.TestCase):
    """Whatever a builder writes works, or `check` says what to do about it."""
    def said(self, **more):
        return ' | '.join(designs.check({'who': 'a test subject', **more}))

    def shape(self, base='person', **more):
        return self.said(base=base, shapes=[{**BOX, **more}])

    def test_copies_and_scale_are_checked(self):
        for copies in ({'step': [0, 0, 1]}, {'n': 'four'}, {'n': 2.5}, {'n': 0}):
            self.assertIn('copies needs "n"', self.shape(copies=copies), copies)
        self.assertIn('copies is an object', self.shape(copies=4))
        for scale in ([1, 1, 2], 'big', 0, -1):
            self.assertIn('scale is one number', self.shape(scale=scale), scale)
            self.assertIn('copies.scale is one number', self.shape(copies={'n': 2, 'scale': scale}), scale)
        self.assertIn('around is how many', self.shape(around='ring'))
        self.assertIn('at most 80', self.shape(around=20, copies={'n': 5}))
        self.assertEqual(self.shape(scale=.5, around=8, arc=180, copies={'n': 4, 'step': [0, 0, .2], 'turn': [0, 0, 5], 'scale': .9}), '')

    def test_a_face_written_as_text_is_refused_and_stops_nothing_else(self):
        self.assertIn('"face": {"style": "drawn"}', self.said(face='drawn'))
        self.assertIn('hair must be an object', self.said(hair='spiky'))
        self.assertIn('body.head must be an object', self.said(body={'head': 'green'}))
        with TemporaryDirectory() as tmp, mock.patch.object(story, 'KIT', Path(tmp)):
            (Path(tmp) / 'designs').mkdir()
            designs.path('guard').write_text(json.dumps({'who': 'a guard', 'base': 'blob', 'face': 'drawn', 'body': 'green'}), encoding='utf-8')
            self.assertEqual(creatures.full({'design': 'guard'})['body'], 'blob')
            bad = creatures.check({'creatures': {'Guard': {'design': 'guard', 'at': [0, 0, 0]}}}, ())
            self.assertIn('creature Guard: face is an object', ' '.join(bad))

    def test_a_shape_on_a_limb_the_body_lacks_is_refused(self):
        has = {'person': sculpt.LIMBS, 'brute': sculpt.LIMBS, 'beast': designs.LEGS, 'crawler': designs.LEGS}
        for base in designs.BASES:
            for on in sculpt.PARTS:
                said = self.shape(base, on=on)
                self.assertEqual(said == '', on not in sculpt.LIMBS or on in has.get(base, ()), (base, on, said))
        self.assertIn('a blob has no hand, so this would not be drawn. Put it on head, torso, hips', self.shape('blob', on='hand'))
        self.assertIn('side only works on arms and legs', self.shape(side='L'))

    def test_person_only_options_are_refused_elsewhere(self):
        for base in designs.BASES[1:]:
            self.assertIn('hair only fits a person', self.said(base=base, hair={'style': 'spiky'}), base)
            self.assertIn('only fits a person', self.said(base=base, face={'style': 'drawn'}), base)
            self.assertIn('only recolours a drawn face', self.said(base=base, face={'ink': [1, 0, 0]}), base)
            self.assertIn('does not use it', self.said(base=base, body={'arms': {'color': [1, 0, 0]}}), base)
            self.assertIn('does not use "girth"', self.said(base=base, girth=.5), base)
            real = {'style': 'sculpted', 'eyes': 3, 'row': True, 'mouth': 'tusks', 'trim': [1, 1, 1], 'wide': 2, 'tall': 1, 'at': [0, 0, .1], 'brow': [0, 0, 0], 'brow_size': 1.3,
                    'glow': True, 'eye': {'shape': 'tall', 'size': 1.2, 'white': [1, 1, 1], 'iris': [0, 0, 1], 'pupil': 'slit', 'lid': .4}}
            self.assertEqual(self.said(base=base, face=real, hair={'style': 'none'}), '', base)
        self.assertEqual(self.said(face={'style': 'drawn', 'ink': [1, 0, 0], 'white': [0, 0, 0], 'glow': 3}, hair={'style': 'bob', 'color': [0, 0, 0]}), '')

    def test_face_options_that_do_nothing_together_are_refused(self):
        for face, words in (({'eyes': 3}, 'Add "style": "sculpted"'), ({'style': 'sculpted', 'trim': [1, 1, 1]}, 'colour of tusks'), ({'style': 'sculpted', 'row': True}, 'lines up three'),
                            ({'style': 'sculpted', 'eyes': 1, 'brow': [0, 0, 0]}, 'one big eye'), ({'style': 'sculpted', 'eye': {'brow': [0, 0, 0]}}, 'out of eye, into face'),
                            ({'style': 'sculpted', 'eye': {'iris': [0, 0, 1], 'pupil': 'none'}}, 'not drawn'), ({'style': 'sculpted', 'lashes': 2}, 'does not use "lashes"')):
            self.assertIn(words, self.said(face=face), face)
        self.assertIn('`hide` removes that', self.said(hide=['head'], face={'style': 'drawn'}))

    def test_hide_and_second_colours_follow_the_base(self):
        for base, part in (('person', 'tail'), ('brute', 'hands'), ('blob', 'head'), ('serpent', 'legs')):
            self.assertIn(f'a {base} has no separate plain {part}', self.said(base=base, hide=[part]))
        for base in designs.BASES:
            for key in ('belly', 'trim'):
                self.assertEqual(self.said(base=base, body={key: {'color': [1, 0, 0]}}) == '', key in designs.SECOND.get(base, ()), (base, key))
        self.assertIn('does not use "material"', self.said(base='beast', body={'belly': {'material': 'fur'}}))

    def test_paint_that_hide_removes_is_refused(self):
        red, fur = {'color': [1, 0, 0]}, {'material': 'fur'}
        plain, lid = {'style': 'sculpted', 'brow': [0, 0, 0]}, {'style': 'sculpted', 'brow': [0, 0, 0], 'eye': {'lid': .4}}
        gone = (('blob', ['torso'], 'belly', red), ('crawler', ['torso'], 'trim', red), ('beast', ['tail'], 'trim', red), ('beast', ['head', 'torso'], 'belly', red),
                ('brute', ['head', 'torso', 'arms'], 'belly', red), ('blob', ['torso'], 'torso', red), ('floater', ['head', 'tail'], 'torso', fur), ('beast', ['head', 'torso', 'legs', 'tail'], 'torso', fur),
                ('person', ['arms'], 'arms', red), ('person', ['hands'], 'hands', fur), ('person', ['legs'], 'legs', red), ('person', ['torso'], 'torso', fur),
                ('person', ['torso', 'arms'], 'torso', red), ('person', ['head', 'torso'], 'head', fur), ('person', ['head', 'torso', 'hands'], 'head', red))
        for base, hide, key, paint in gone:
            said = self.said(base=base, hide=hide, body={key: paint}, face=plain)
            self.assertIn(f'body.{key}: `hide` leaves out every plain part that shows {next(iter(paint))}', said, (base, hide, key))
            self.assertIn('paint your shapes instead', said)
        seen = (('brute', ['head', 'torso'], 'belly', red, plain), ('beast', ['torso'], 'belly', red, plain), ('serpent', ['head', 'torso'], 'belly', red, plain), ('crawler', ['head', 'legs'], 'trim', red, plain),
                ('beast', ['tail'], 'trim', red, {'mouth': 'tusks'}), ('floater', ['head'], 'torso', fur, plain), ('blob', ['torso'], 'torso', red, {}), ('blob', ['torso'], 'torso', red, lid),
                ('person', ['torso'], 'torso', red, plain), ('person', ['head'], 'head', fur, plain), ('person', ['head', 'torso'], 'head', red, plain),
                ('person', ['head', 'torso', 'hands'], 'head', {**red, **fur}, lid), ('person', ['legs'], 'feet', red, plain))
        for base, hide, key, paint, face in seen:
            self.assertEqual(self.said(base=base, hide=hide, body={key: paint}, face=face), '', (base, hide, key))
        self.assertIn('shows color', self.said(hide=['torso'], body={'torso': red, 'arms': red}))      # the arms no longer borrow it
        self.assertIn('no hair to colour', self.said(hair={'style': 'none', **red}))

    def test_misspelt_and_lonely_options_are_refused(self):
        for more, words in (({'colour': [1, 0, 0]}, 'does not use "colour"'), ({'r': 1}, 'does not use "r"'), ({'color2': [1, 0, 0]}, 'color2 only shows in a pattern'),
                            ({'pattern_size': 1}, 'pattern_size needs'), ({'arc': 90}, 'arc only works with around'), ({'sway': 'lots'}, 'sway is one number'), ({'glow': 'red'}, 'glow is a number')):
            self.assertIn(words, self.shape(**more), more)
        self.assertIn('does not use "shape"', self.said(shape=[]))
        self.assertIn('a section does not use "width"', self.said(shapes=[{'on': 'head', 'kind': 'loft', 'sections': [{'z': 0, 'w': 1, 'd': 1, 'width': 2}, {'z': 1, 'w': 1, 'd': 1}]}]))
        self.assertIn('does not use "bevel"', self.said(shapes=[{'on': 'head', 'kind': 'picture', 'size': [1, 1], 'bevel': .1}]))

    def test_wrap_is_not_moved_out_twice(self):
        for more in ({'at': [0, -.74, 0]}, {'at': [0, .74, 0], 'turn': [0, 0, 180]}, {'at': [.74, 0, 0], 'turn': [0, 0, 90]}):
            self.assertIn('moves it out twice', self.shape(on='head', wrap=.74, **more), more)
        for more in ({}, {'at': [0, -.05, .3]}, {'at': [0, .74, 0]}):
            self.assertEqual(self.shape(on='head', wrap=.74, **more), '', more)
        self.assertIn('leave y at 0', designs.GUIDE)

    def test_odd_values_are_named_and_never_crash_the_check(self):
        odd = (None, 'x', 3, -1, [], [1], {}, {'a': 1}, True, float('nan'))
        for key in ('base', 'size', 'body', 'hide', 'hair', 'face', 'voice', 'pitch', 'references', 'shapes', 'girth'):
            for v in odd:
                self.assertIsInstance(designs.check({'who': 'x', key: v}), list)
        for kind in sculpt.SHAPES:
            for key in {*designs.PLACE, *designs.PAINT, *designs.FORM[kind], 'bevel'} - {'kind'}:
                for v in odd:
                    self.assertIsInstance(designs.check({'who': 'x', 'shapes': [{'on': 'head', 'kind': kind, key: v}]}), list)
        for key in ('style', 'eyes', 'mouth', 'wide', 'tall', 'at', 'trim', 'eye', 'brow', 'brow_size', 'row', 'glow'):
            for v in odd:
                self.assertIsInstance(designs.check({'who': 'x', 'face': {'style': 'sculpted', key: v}}), list)


class Vec(np.ndarray):
    def __new__(cls, v):
        return np.asarray(v, float).view(cls)

    x = property(lambda self: self[0])


class Mat:
    """The few parts of Blender's matrices that copies and hinges use."""
    def __init__(self, m):
        self.m = np.asarray(m, float)

    def __matmul__(self, other):
        return Mat(self.m @ other.m) if isinstance(other, Mat) else Vec((self.m @ [*other, 1])[:3])

    def inverted(self):
        return Mat(np.linalg.inv(self.m))

    def to_4x4(self):
        return self

    translation = property(lambda self: Vec(self.m[:3, 3]))
    Identity = staticmethod(lambda n: Mat(np.eye(n)))
    Diagonal = staticmethod(lambda v: Mat(np.diag(v)))
    Scale = staticmethod(lambda k, n: Mat(np.diag([k, k, k, 1])))

    @staticmethod
    def Translation(v):
        m = np.eye(4)
        m[:3, 3] = v
        return Mat(m)

    @staticmethod
    def Rotation(a, n, axis):
        i, j = {'X': (1, 2), 'Y': (2, 0), 'Z': (0, 1)}[axis]
        m = np.eye(4)
        m[i, i] = m[j, j] = np.cos(a)
        m[i, j], m[j, i] = -np.sin(a), np.sin(a)
        return Mat(m)


class Euler:
    def __init__(self, v):
        self.v = v

    def to_matrix(self):
        return Mat.Rotation(self.v[2], 4, 'Z') @ Mat.Rotation(self.v[1], 4, 'Y') @ Mat.Rotation(self.v[0], 4, 'X')


class SwayTests(unittest.TestCase):
    """Swinging shapes on both kinds of body, with Blender's objects faked and the maths real."""
    def setUp(self):
        maths, bpy = ModuleType('mathutils'), ModuleType('bpy')
        maths.Matrix, maths.Vector, maths.Euler = Mat, Vec, Euler
        bpy.data = SimpleNamespace(objects=SimpleNamespace(new=lambda name, me: SimpleNamespace(name=name, data=me, location=None, parent=None, modifiers=mock.MagicMock())))

        def mesh(s, mirrored=False, extra=None):      # one point, where the middle of the shape lands
            move = (extra or Mat.Identity(4)) @ Mat.Translation(s.get('at', (0, 0, 0)))
            if mirrored:
                move = Mat.Diagonal((-1, 1, 1, 1)) @ move
            me = SimpleNamespace(name='M', materials=[], spot=move.translation)
            me.transform = lambda m: setattr(me, 'spot', m @ me.spot)
            return me
        for p in (mock.patch.dict('sys.modules', mathutils=maths, bpy=bpy), mock.patch.object(sculpt, 'mesh', mesh), mock.patch.object(sculpt, 'paint', lambda s, f: 'paint')):
            p.start()
            self.addCleanup(p.stop)

    def person(self, s, side=''):
        made = []
        kit = SimpleNamespace(name='It', bone='', attach=made.append, col=SimpleNamespace(objects=SimpleNamespace(link=made.append)))
        actor = SimpleNamespace(kit=kit, sway=[], shoes={'.L': [], '.R': []})
        sculpt._mount(actor, s, side)
        where = np.array(sculpt.PARTS[s['on']][0]) * (-1 if side == 'R' else 1, 1, 1)
        return actor.sway, self.places([ob for ob in made if ob.data], where, 1)

    def other(self, s, kind='brute'):
        head, body = (SimpleNamespace(name=n, location=Vec((0, 0, 0))) for n in ('head', 'body'))
        legs = [(SimpleNamespace(name='hip', location=Vec((x, 0, 1))), 0., 0.) for x in (-1, 1)]
        made = []

        def add(name, me, at, parent):
            made.append(SimpleNamespace(data=me, parent=parent, modifiers=mock.MagicMock()))
            return made[-1]
        b = SimpleNamespace(kind=kind, head=head, body=body, top=0., loose=[], lids=[], brows=[], jaws=[], mouth=None, arms=[], legs=legs, segments=[], sway=[], coll=SimpleNamespace(objects=[]),
                            b=SimpleNamespace(add=add), joint=lambda name, parent, at: SimpleNamespace(name=name, parent=parent, location=Vec(at)))
        sculpt.cover(b, {'shapes': [s]})
        return b.sway, self.places(made, (0, 0, 0), 1.8 / 5.75)

    def places(self, made, origin, k):
        """Where each piece stands, in studs from the middle of its body part."""
        out = []
        for ob in made:
            hinge = ob.parent.location if getattr(ob.parent, 'name', '').lower() == 'sway' else (0, 0, 0)
            out.append(tuple(np.round((ob.data.spot + hinge - np.array(origin)) / k, 3) + 0.))
        return sorted(out)

    def test_every_copy_swings_where_the_still_one_stands(self):
        for more, count in (({}, 1), ({'mirror': True}, 2), ({'around': 6}, 6), ({'copies': {'n': 3, 'step': [0, 0, .5], 'scale': .9}}, 3), ({'mirror': True, 'around': 2, 'copies': {'n': 2, 'step': [0, .2, 0]}}, 8)):
            s = {'on': 'head', 'kind': 'ball', 'at': [.4, -.6, .5], **more}
            for make in (self.person, self.other):
                _, still = make(s)
                sway, moving = make({**s, 'sway': 10})
                self.assertEqual(len(sway), count, more)
                self.assertEqual(moving, still, more)
                self.assertEqual(len(set(moving)), count, more)

    def test_a_mirrored_pair_hangs_on_both_sides(self):
        pair = {'on': 'head', 'kind': 'cone', 'at': [.4, 0, .6], 'mirror': True, 'sway': 10}
        for make in (self.person, self.other):
            self.assertEqual(make(pair)[1], [(-.4, 0, .6), (.4, 0, .6)])

    def test_a_limb_shape_swings_on_its_own_side(self):
        s = {'on': 'hand', 'kind': 'ball', 'at': [.3, 0, 0], 'sway': 10}
        self.assertEqual(self.person(s, 'L')[1], [(.3, 0, 0)])
        self.assertEqual(self.person(s, 'R')[1], [(-.3, 0, 0)])

    def test_each_part_of_a_crawler_leg_has_its_own_place(self):
        spots = [self.other({'on': on, 'kind': 'ball'}, 'crawler')[1] for on in ('leg', 'shin', 'foot')]
        self.assertEqual(len({tuple(q) for q in spots}), 3)
        for left, right in spots:
            self.assertEqual(left[0], -right[0])


class SculptedFaceTests(unittest.TestCase):
    def test_wide_and_tall_work_on_the_other_bases_in_studs(self):
        body, stud = creatures.Body.__new__(creatures.Body), 1.8 / 5.75
        with mock.patch.object(creatures.Face, 'face') as made:
            for spec, wide, tall in (({}, .56, .56), ({'wide': 2.}, 2 * stud, .56), ({'wide': 2., 'tall': 1.}, 2 * stud, stud)):
                body.spec = spec
                body.face('head', .56, .27, -.318)
                self.assertEqual(made.call_args.args[1:5], (wide, .27, -.318, tall), spec)

    def test_tusks_take_their_colour_and_follow_the_mouth(self):
        face, mouth, spikes = creatures.Face.__new__(creatures.Face), mock.MagicMock(), []
        face.prepare({'mouth': 'tusks', 'trim': [1, 0, 0], 'accent': [0, 1, 0]}, (.5, .5, .5))
        face.b = SimpleNamespace(add=lambda *a: mouth)
        face.spike = lambda *a: spikes.append(a)
        with mock.patch.dict('sys.modules', bpy=mock.MagicMock()), mock.patch.object(stage, 'material'):
            face._mouth('head', .3, .1, -.3)
        self.assertEqual([(a[3], a[4]) for a in spikes], [((1, 0, 0), mouth)] * 2)
        self.assertEqual(spikes[0][0][0], -spikes[1][0][0])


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

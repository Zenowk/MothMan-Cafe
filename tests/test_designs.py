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
                ('serpent', ['torso'], 'belly', red), ('serpent', ['head', 'torso'], 'torso', fur), ('brute', ['head', 'torso', 'arms'], 'belly', red), ('blob', ['torso'], 'torso', red), ('floater', ['head', 'tail'], 'torso', fur), ('beast', ['head', 'torso', 'legs', 'tail'], 'torso', fur),
                ('person', ['arms'], 'arms', red), ('person', ['hands'], 'hands', fur), ('person', ['legs'], 'legs', red), ('person', ['torso'], 'torso', fur),
                ('person', ['torso', 'arms'], 'torso', red), ('person', ['head', 'torso'], 'head', fur), ('person', ['head', 'torso', 'hands'], 'head', red))
        for base, hide, key, paint in gone:
            said = self.said(base=base, hide=hide, body={key: paint}, face=plain)
            self.assertIn(f'body.{key}: `hide` leaves out every plain part that shows {next(iter(paint))}', said, (base, hide, key))
            self.assertIn('paint your shapes instead', said)
        seen = (('brute', ['head', 'torso'], 'belly', red, plain), ('beast', ['torso'], 'belly', red, plain), ('serpent', ['head'], 'belly', red, plain), ('crawler', ['head', 'legs'], 'trim', red, plain),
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

    x, y, z = (property(lambda self, i=i: self[i], lambda self, v, i=i: self.__setitem__(i, v)) for i in range(3))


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

    def to_euler(self):
        return SimpleNamespace(x=0., y=0., z=0.)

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
        actor = SimpleNamespace(kit=kit, sway=[], hinged=[], shoes={'.L': [], '.R': []})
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
            hinge = ob.parent.location if getattr(ob.parent, 'name', '').lower() in ('sway', 'jaw') else (0, 0, 0)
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

    def test_a_shut_jaw_sits_where_the_still_shape_stands_on_a_person(self):
        for more in ({}, {'mirror': True}, {'hinge': [0, -.2, -.1], 'copies': {'n': 3, 'step': [.2, 0, 0]}}):
            s = {'on': 'head', 'kind': 'ball', 'at': [.1, -.8, -.2], **more}
            self.assertEqual(self.person({**s, 'jaw': 30})[1], self.person(s)[1], more)

    def test_a_limb_shape_swings_on_its_own_side(self):
        s = {'on': 'hand', 'kind': 'ball', 'at': [.3, 0, 0], 'sway': 10}
        self.assertEqual(self.person(s, 'L')[1], [(.3, 0, 0)])
        self.assertEqual(self.person(s, 'R')[1], [(-.3, 0, 0)])

    def test_each_part_of_a_crawler_leg_has_its_own_place(self):
        spots = [self.other({'on': on, 'kind': 'ball'}, 'crawler')[1] for on in ('leg', 'shin', 'foot')]
        self.assertEqual(len({tuple(q) for q in spots}), 3)
        for left, right in spots:
            self.assertEqual(left[0], -right[0])


class Thing:
    """A Blender object, as far as the bodies use one."""
    def __init__(self, name, data, at, parent):
        self.name, self.data, self.location, self.parent, self.children = name, data, at, parent, []
        self.type, self.material_slots, self.modifiers = 'MESH' if data else 'EMPTY', (), mock.MagicMock()
        self.rotation_euler, self.scale = SimpleNamespace(x=0., y=0., z=0.), (1, 1, 1)
        if parent:
            parent.children.append(self)

    location = property(lambda self: self._at, lambda self, v: setattr(self, '_at', Vec(list(v))))
    children_recursive = property(lambda self: [q for c in self.children for q in (c, *c.children_recursive)])

    def spot(self):
        """Where it stands in the body, with every joint at rest."""
        return self.location + (self.parent.spot() if self.parent else 0)

    def reach(self):
        """Its lowest and highest corner."""
        v = np.array(self.data.verts) + self.spot()
        return v.min(0), v.max(0)


class Mesh:
    def __init__(self, name):
        self.name, self.materials, self.polygons, self.vertices, self.verts = name, [], [], mock.MagicMock(), []

    def from_pydata(self, v, e, f):
        self.verts = v

    def update(self):
        pass

    def transform(self, m):
        self.verts = [m @ v for v in self.verts]


class Builder:
    def add(self, name, data, at=(0, 0, 0), parent=None):
        self.coll.objects.append(Thing(name, data, at, parent))
        return self.coll.objects[-1]

    def box(self, lo, hi, rgb, bevel=0, parent=None, **more):
        me, half = Mesh('Box'), (np.array(hi) - lo) / 2
        me.verts = [half * (x, y, z) for x in (-1, 1) for y in (-1, 1) for z in (-1, 1)]
        return self.add('Box', me, (np.array(hi) + lo) / 2, parent)

    def round(self, at, r, height, rgb, top=None, parent=None, n=28, glow=0., name='Round'):
        me = Mesh(name)
        me.verts = [(-r, -r, 0), (r, r, height)]
        return self.add(name, me, at, parent)


STUD = 1.8 / 5.75
ANIMALS = designs.BASES[1:]


class BodyTests(unittest.TestCase):
    """The real bodies and the real `cover`, built out of the plain objects above."""
    def setUp(self):
        maths, bpy = ModuleType('mathutils'), mock.MagicMock()
        maths.Matrix, maths.Vector, maths.Euler = Mat, Vec, Euler
        bpy.data.meshes.new = Mesh
        bpy.data.collections.new = lambda name: SimpleNamespace(objects=[])
        bpy.data.objects.remove = lambda ob: self.home.remove(ob)

        def mesh(s, mirrored=False, extra=None):      # one point, where the middle of the shape lands
            me = Mesh('Made')
            me.verts = [(extra or Mat.Identity(4)) @ Vec(s.get('at', (0, 0, 0)))]
            return me
        for p in (mock.patch.dict('sys.modules', mathutils=maths, bpy=bpy), mock.patch.object(stage, 'Builder', Builder), mock.patch.object(stage, 'weld'), mock.patch.object(stage, 'material'),
                  mock.patch.object(sculpt, 'mesh', mesh), mock.patch.object(sculpt, 'mark'), mock.patch.object(sculpt, 'paint', lambda s, f: 'paint')):
            p.start()
            self.addCleanup(p.stop)

    def build(self, base, **design):
        design = {'who': 'a test subject', 'base': base, **design}
        self.assertEqual(designs.check(design), [])
        cover = sculpt.cover

        def watch(body, d):
            self.home = body.coll.objects
            cover(body, d)
        with mock.patch.object(sculpt, 'cover', watch):
            return creatures.Body('It', {'body': base, **design.get('face', {})}, mock.MagicMock(), design)

    def meshes(self, body, name=''):
        return [ob for ob in body.coll.objects if ob.type == 'MESH' and ob.name.startswith(name)]

    def test_the_guide_and_the_brief_have_the_real_measurements(self):
        for base in ANIMALS:
            body, said = self.build(base), designs.BUILT[base]
            head = [ob.reach() for ob in self.meshes(body) if ob.parent is (body.head if base != 'blob' else body.body)]
            self.assertAlmostEqual(max(hi[0] - lo[0] for lo, hi in head) / STUD, said['head'], delta=.06, msg=base)
            top = max(ob.reach()[1][2] for ob in self.meshes(body) if ob.parent in (body.head, body.body))
            self.assertAlmostEqual(top / STUD, said['tall'], delta=.1, msg=base)
            self.assertEqual((len(body.legs), len(body.arms)), (said['legs'], said['arms']), base)
            self.assertIn(f'{base} {said["head"]:g}', designs.GUIDE)
            self.assertIn(f'{designs.limbs_of(base)}, {said["tall"]:g} tall: {said["shape"]}', designs.GUIDE)
        self.assertEqual(set(designs.BUILT), set(designs.BASES))

    def test_the_guide_has_the_real_place_of_a_blobs_face(self):
        body = self.build('blob')
        self.assertIn("The head's origin is 1.15 above the torso's. From there eyes y -2.2 z 0.5, mouth y -2.6 z -0.4", designs.GUIDE)
        for real, said in ((body.head.spot()[2] - .5, 1.15), (body.lids[0].location[1], -2.2), (body.lids[0].location[2], .5), (body.mouth.location[1], -2.6), (body.mouth.location[2], -.4)):
            self.assertAlmostEqual(real / STUD, said, delta=.06)

    def test_tusks_and_eyes_survive_a_hidden_head(self):
        for base in ('brute', 'beast', 'serpent', 'crawler'):
            whole, bare = (self.build(base, hide=hide, face={'mouth': 'tusks'}) for hide in ([], ['head']))
            self.assertLess(len(self.meshes(bare)), len(self.meshes(whole)), base)
            self.assertEqual(len([ob for ob in self.meshes(bare, 'Round') if ob.parent is bare.mouth]), 2, base)
            self.assertEqual(len([ob for ob in self.meshes(bare) if ob.parent in bare.lids]), 4, base)
            self.assertFalse([ob for ob in self.meshes(bare) if ob.parent is bare.head and ob is not bare.mouth], base)

    def test_hiding_a_serpents_torso_hides_every_ring_and_coil(self):
        body = self.build('serpent', hide=['torso'])
        self.assertEqual({ob.parent for ob in self.meshes(body) if ob.parent in (body.arm, *body.segments)}, set())
        self.assertTrue([ob for ob in self.meshes(body) if ob.parent is body.head])      # the head stays
        self.assertEqual(len([ob for ob in self.meshes(self.build('serpent')) if ob.name == 'Ring']), 3)
        new = self.build('serpent', hide=['torso'], shapes=[{**BOX, 'on': 'hips'}, BOX])
        coils, neck = self.meshes(new, 'Made')
        self.assertEqual((coils.parent, neck.parent), (new.arm, new.segments[2]))      # new coils stay on the floor while the neck sways

    def test_leg_parts_run_from_the_hip_to_the_floor(self):
        for base in ('brute', 'beast', 'crawler'):
            body = self.build(base, shapes=[{**BOX, 'on': on} for on in designs.LEGS])
            made = self.meshes(body, 'Made')
            for hip, *_ in body.legs:
                leg, shin, foot = (ob.reach()[0] - hip.spot() for ob in made if ob.parent is hip)
                self.assertTrue(leg[2] > shin[2] > foot[2], base)
                plain = [ob for ob in self.meshes(body, 'Box') if ob.parent is hip]
                if base == 'crawler':      # the plain shin leans out, so the foot has to lie on its line
                    low, half = plain[1], max(v[2] for v in plain[1].data.verts)
                    a, side = low.rotation_euler[1], np.sign(hip.location[0])
                    down = -np.array((np.sin(a), 0, np.cos(a)))
                    along = float(np.dot(foot - low.location, down))
                    self.assertLess(np.linalg.norm(shin - low.location), .02)
                    self.assertLess(np.linalg.norm(foot - (low.location + along * down)), .02)
                    self.assertTrue(half * .5 < along < half)
                    self.assertGreater(foot[0] * side, shin[0] * side)
                    self.assertAlmostEqual((hip.location[2] + foot[2]) / STUD, .4, delta=.05)      # what the guide says
                else:
                    self.assertAlmostEqual((hip.location[2] + foot[2]) / STUD, .2, delta=.05)

    def test_every_plain_leg_stands_on_the_floor(self):
        for base in ('brute', 'beast', 'crawler'):
            body = self.build(base)
            for hip, *_ in body.legs:
                lows = []
                for ob in self.meshes(body):
                    if ob.parent is hip:
                        turn = ob.rotation_euler
                        a = turn[1] if isinstance(turn, tuple) else turn.y
                        lows += [hip.spot()[2] + ob.location[2] - v[0] * np.sin(a) + v[2] * np.cos(a) for v in ob.data.verts]
                self.assertAlmostEqual(min(lows), 0, delta=.02, msg=base)

    def test_a_jaw_opens_around_its_hinge_on_every_base(self):
        bill = {'on': 'head', 'kind': 'box', 'size': [1, 1, .2], 'at': [0, -1.4, -.4], 'jaw': 30, 'hinge': [0, -.8, -.3]}
        for base in ANIMALS:
            still = self.build(base, face={'mouth': 'none'}, shapes=[{k: v for k, v in bill.items() if k not in ('jaw', 'hinge')}])
            body = self.build(base, face={'mouth': 'none'}, shapes=[bill, {**bill, 'at': [.3, -1.2, -.2], 'mirror': True}, {**bill, 'jaw': -10}])
            made = self.meshes(body, 'Made')
            np.testing.assert_allclose(made[0].reach()[0], self.meshes(still, 'Made')[0].reach()[0], atol=1e-9)      # shut, it sits where it was put
            self.assertEqual((len(body.hinged), len(made)), (3, 4), base)
            self.assertEqual(len({tuple(np.round(j.spot(), 6)) for j, _ in body.hinged}), 1)      # bill and teeth share the hinge
            creatures.open_jaws(body.hinged, 1.)
            self.assertEqual([round(np.degrees(j.rotation_euler.x)) for j, _ in body.hinged], [30, 30, -10])
            self.assertLess((Mat.Rotation(body.hinged[0][0].rotation_euler.x, 4, 'X') @ Vec(made[0].data.verts[0]))[2], made[0].data.verts[0][2])      # down, not up

    def test_no_mouth_means_no_mouth_and_the_face_still_acts(self):
        for base in ANIMALS:
            body = self.build(base, face={'mouth': 'none'})
            self.assertEqual((body.mouth, body.jaws, body.loose, self.meshes(body, 'Mouth')), (None, [], [], []), base)
            self.assertGreater(body.emote(1., 0., 'neutral', 'shock', 1., 1.)[1], .8)
            self.assertEqual(len(self.meshes(self.build(base), 'Mouth')), 1)

    def test_two_animals_open_their_jaws_when_they_talk(self):
        for base, hide in (('beast', ['head', 'tail']), ('blob', ['torso'])):
            bill = {**BOX, 'on': 'head', 'at': [0, -1, -.4], 'jaw': 30}
            d = {'who': 'a test subject', 'base': base, 'hide': hide, 'face': {'style': 'sculpted', 'mouth': 'none'}, 'shapes': [bill]}
            self.home = []
            with mock.patch.object(designs, 'load', return_value=d):
                cover = sculpt.cover
                with mock.patch.object(sculpt, 'cover', lambda body, design: (setattr(self, 'home', body.coll.objects), cover(body, design))):
                    one = creatures.make('It', {'design': 'guard', 'at': [0, 0, 0]}, mock.MagicMock())
            self.assertEqual(self.meshes(one.actor, 'Mouth'), [], base)
            open_ = []
            for loud in (0., .5, 1.):
                with mock.patch.object(one, 'level', return_value=loud):
                    one.pose(1., {})
                open_.append(np.degrees(one.actor.hinged[0][0].rotation_euler.x))
            self.assertEqual(open_[0], 0)
            self.assertTrue(10 < open_[1] < open_[2] <= 30, open_)

    def test_animals_hit_and_react_on_the_same_clock_as_people(self):
        for base in ('beast', 'blob'):
            with mock.patch.object(designs, 'load', return_value={'who': 'a test subject', 'base': base}), mock.patch.object(sculpt, 'cover'):
                one = creatures.make('It', {'design': 'guard', 'at': [0, 0, 0]}, mock.MagicMock())
            one.direct(1., 'wind_up', 'angry'), one.direct(2. - stage.PUNCH, 'punch', 'angry')
            one.direct(4., 'recoil', 'shock', None, stage.FACE_LEADS)
            bend, face = [], []
            for t in (1.9, 2., 3.9, 4.15, 4.6):
                one.pose(t, {})
                bend.append(np.degrees(one.actor.body.rotation_euler[0])), face.append(one.drawn[0])
            self.assertLess(bend[0], -5, base)
            self.assertGreater(bend[1], 15, base)      # the whole lunge is there at the blow
            self.assertAlmostEqual(bend[1], bend[2], delta=2, msg=base)
            self.assertAlmostEqual(bend[2], bend[3], delta=2, msg=base)      # the face is shocked and the body has not moved yet
            self.assertLess(bend[4], -4, base)
            self.assertEqual(face[2:4], ['angry', 'shock'])
            one.pose(4., {})
            self.assertEqual(one.drawn[-1], 1.)      # eyes shut as the face changes
            self.assertLess(one.actor.lids[0].scale[2], .15)

    def test_a_person_with_a_bill_opens_it_with_either_face(self):
        for mask in (None, creatures.Face.__new__(creatures.Face)):
            jaw = SimpleNamespace(rotation_euler=SimpleNamespace(x=0.))
            if mask:
                mask.prepare({'mouth': 'none'}, (.5, .5, .5))
            actor = SimpleNamespace(hinged=[(jaw, 30.)], mask=mask, sway=[], arm=mock.MagicMock())
            with mock.patch.object(sculpt, 'figure', return_value=actor), mock.patch.object(designs, 'load', return_value={'who': 'x'}), mock.patch.object(stage.Player, 'pose'):
                one = creatures.make('It', {'design': 'guard', 'at': [0, 0, 0]}, None)
                one.drawn = 'neutral', 0., 0.
                for loud, low, high in ((0., 0, 0), (1., 20, 30)):
                    with mock.patch.object(one, 'level', return_value=loud):
                        one.pose(1., {})
                    self.assertTrue(low <= np.degrees(jaw.rotation_euler.x) <= high, (mask, loud))


class JawTests(unittest.TestCase):
    """What `check` and the artist's brief say about jaws and animal bodies."""
    said, shape = OptionTests.said, OptionTests.shape

    def test_a_jaw_needs_a_head_degrees_and_a_decided_mouth(self):
        none = {'style': 'sculpted', 'mouth': 'none'}
        jaw = lambda face=none, base='beast', **more: self.said(base=base, face=face, shapes=[{**BOX, 'on': 'head', 'jaw': 30, **more}])
        for base in designs.BASES:
            self.assertEqual(jaw(base=base), '', base)
            self.assertIn('Set "mouth": "none"', jaw({'style': 'sculpted'}, base))
        self.assertEqual(jaw({'style': 'sculpted', 'mouth': 'tusks'}), '')
        self.assertEqual(jaw(hinge=[0, -.8, 0], mirror=True), '')
        for more, words in (({'on': 'torso'}, 'only opens shapes on the head'), ({'jaw': 0}, 'never opens'), ({'jaw': 'wide'}, 'jaw is one number'), ({'sway': 5}, 'not both'), ({'hinge': 3}, 'hinge is 3 numbers')):
            self.assertIn(words, jaw(**more), more)
        self.assertIn('hinge is where a jaw turns', self.shape(on='head', hinge=[0, 0, 0]))
        self.assertIn('colour of tusks', self.said(base='beast', face={**none, 'trim': [1, 1, 1]}))

    def brief(self, **d):
        with TemporaryDirectory() as tmp, mock.patch.object(story, 'KIT', Path(tmp)):
            (Path(tmp) / 'designs').mkdir()
            designs.path('guard').write_text(json.dumps({'who': 'a guard', **d}), encoding='utf-8')
            return designs.artist_brief('guard')

    def test_the_brief_states_legs_head_width_and_views(self):
        for base in designs.BASES:
            said = self.brief(base=base)
            self.assertIn(f'BODY: {base}, with {designs.limbs_of(base)}. In studs, the head is {designs.BUILT[base]["head"]:g} wide', said)
            self.assertIn(f'(the head is {designs.BUILT[base]["head"]:g} wide)', said)
            self.assertIn('Front, side and back are straight on views from a level camera without perspective', said)
            self.assertEqual('arms at the sides' in said, designs.BUILT[base]['arms'] > 0, base)
            self.assertEqual('torso-front.png' in said, designs.BUILT[base]['arms'] > 0, base)
        self.assertIn('with four legs and no arms. In studs, the head is 1.9 wide', self.brief(base='beast'))
        self.assertIn('with two legs and two arms', self.brief())


class NewTests(unittest.TestCase):
    def test_a_new_design_starts_with_its_own_size_voice_and_pitch(self):
        with TemporaryDirectory() as tmp, mock.patch.object(story, 'KIT', Path(tmp)), mock.patch.object(designs, 'ROOT', Path(tmp)), redirect_stdout(io.StringIO()):
            for base in designs.BASES:
                self.assertEqual(designs.main(['new', base, '--who', 'a test subject', '--base', base, '--size', '2.4', '--voice', 'NPC_Female', '--pitch', '-3']), 0, base)
                made = designs.load(base)
                self.assertEqual((made['size'], made['voice'], made['pitch']), (2.4, 'NPC_Female', -3))
            self.assertEqual(designs.main(['new', 'giant', '--who', 'x', '--size', '60', '--voice', 'NPC_Male', '--pitch', '0']), 1)
            self.assertFalse(designs.path('giant').exists())
            with mock.patch('sys.stderr', io.StringIO()), self.assertRaises(SystemExit):
                designs.main(['new', 'plain', '--who', 'x'])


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


class ReferenceLooksTests(unittest.TestCase):
    def test_cloth_weave_and_stitches_work_on_two_unlike_bases(self):
        self.assertLessEqual(sculpt.SURFACES['cloth'][3], 12)
        self.assertIn('stitches', sculpt.PATTERNS)
        for base in ('person', 'brute'):
            d = {'who': 'a test subject', 'base': base, 'shapes': [{**BOX, 'material': 'cloth', 'pattern': 'stitches', 'color2': [.9, .9, .9]}]}
            self.assertEqual(designs.check(d), [], base)

    def test_hair_locks_are_flat_layered_and_less_glossy(self):
        rough, *_, extras = sculpt.SURFACES['hair']
        self.assertGreaterEqual(rough, .6)
        self.assertLessEqual(extras.get('Coat Weight', 0.), .08)
        for style, least, max_flat in (('spiky', 45, .45), ('swept', 40, .30), ('long', 45, .30), ('mohawk', 12, .52)):
            locks = [s for s in sculpt.hair(style, (.2, .15, .1)) if s['kind'] == 'tube']
            self.assertGreaterEqual(len(locks), least, style)
            self.assertTrue(all(s['flat'] <= max_flat and len(s.get('out', ())) == 3 for s in locks), style)

    def test_guide_and_brief_ask_for_big_silhouette_piped_edges_and_cloth_art(self):
        for phrase in ('twice as wide as the head', 'Pipe the edges', 'stitches'):
            self.assertIn(phrase, designs.GUIDE)
        with TemporaryDirectory() as tmp, mock.patch.object(story, 'KIT', Path(tmp)):
            (Path(tmp) / 'designs').mkdir()
            for name, base in (('hero', 'person'), ('hound', 'beast')):
                designs.path(name).write_text(json.dumps({'who': 'a test subject', 'base': base, 'size': 2.}), encoding='utf-8')
                brief = designs.artist_brief(name)
                self.assertIn('twice as wide as the head', brief, base)
                self.assertIn('light piping on every hem', brief, base)
                if base == 'person':
                    self.assertIn('weave or knit of the cloth', brief)
                    self.assertIn('rows of stitches', brief)
                    self.assertIn('torso-front-normal.png', brief)
                    self.assertIn('torso-front-rough.png', brief)
                else:
                    self.assertNotIn('torso-front-normal.png', brief)


class FakeSocket:
    def __init__(self, name, is_output=False):
        self.name, self.is_output, self.default_value = name, is_output, (0., 0., 0., 1.)


class FakeSockets(list):
    def __init__(self, names=(), is_output=False):
        super().__init__(FakeSocket(n, is_output) for n in names)
        self._is_output = is_output

    def __getitem__(self, key):
        if isinstance(key, int):
            while len(self) <= key:
                self.append(FakeSocket(str(len(self)), self._is_output))
            return super().__getitem__(key)
        for s in self:
            if s.name == key:
                return s
        s = FakeSocket(key, self._is_output)
        self.append(s)
        return s


class FakeNode:
    def __init__(self, kind):
        self.bl_idname = kind
        self.type = kind.replace('ShaderNode', '').upper()
        self.inputs = FakeSockets(is_output=False)
        self.outputs = FakeSockets(('Out', 'X', 'Y', 'Z') if 'Separate' in kind else (), is_output=True)
        self.image = self.node_tree = None
        if kind == 'ShaderNodeSeparateXYZ':
            self.outputs = FakeSockets(('X', 'Y', 'Z'), is_output=True)
        elif kind == 'ShaderNodeTexCoord':
            self.outputs = FakeSockets(('Generated', 'Normal', 'UV', 'Object'), is_output=True)
        elif kind == 'ShaderNodeNewGeometry':
            self.outputs = FakeSockets(('Position', 'Normal', 'Tangent', 'True Normal', 'Incoming'), is_output=True)
        elif kind == 'ShaderNodeVectorMath':
            self.outputs = FakeSockets(('Vector', 'Value'), is_output=True)
        elif kind == 'ShaderNodeBsdfPrincipled':
            self.inputs = FakeSockets(('Base Color', 'Roughness', 'Metallic', 'Normal', 'Alpha', 'Emission Color', 'Emission Strength', 'Subsurface Weight', 'Coat Weight', 'Sheen Weight'), is_output=False)


class FakeTree:
    def __init__(self, name='', with_bsdf=False):
        self.name = name
        self._nodes = []
        self.links = SimpleNamespace(items=[], new=lambda a, b: self.links.items.append((a, b)))
        self.interface = SimpleNamespace(sockets=[], new_socket=lambda name, in_out='INPUT', socket_type='NodeSocketFloat': self.interface.sockets.append((name, in_out, socket_type)))
        if with_bsdf:
            self._nodes.append(FakeNode('ShaderNodeBsdfPrincipled'))
            self._nodes[-1].name = 'Principled BSDF'
            self._nodes.append(FakeNode('ShaderNodeOutputMaterial'))
            self._nodes[-1].name = 'Material Output'

        class Nodes(list):
            def new(nodes_self, kind):
                n = FakeNode(kind)
                nodes_self.append(n)
                return n

            def __getitem__(nodes_self, key):
                if isinstance(key, str):
                    for n in nodes_self:
                        if getattr(n, 'name', '') == key:
                            return n
                    raise KeyError(key)
                return super().__getitem__(key)

        self.nodes = Nodes(self._nodes)


def fake_bpy():
    mats, groups, imgs = {}, {}, {}

    def new_mat(name):
        m = SimpleNamespace(name=name, use_nodes=False, node_tree=FakeTree(name, with_bsdf=True), surface_render_method='OPAQUE')
        mats[name] = m
        return m

    def new_group(name, kind):
        g = FakeTree(name)
        groups[name] = g
        return g

    def load_img(path, check_existing=True):
        if path not in imgs:
            imgs[path] = SimpleNamespace(filepath=path, channels=3, depth=24, colorspace_settings=SimpleNamespace(name='sRGB'))
        return imgs[path]

    bpy = ModuleType('bpy')
    bpy.types = SimpleNamespace(NodeSocket=FakeSocket)
    bpy.data = SimpleNamespace(
        materials=SimpleNamespace(get=mats.get, new=new_mat, items=mats),
        node_groups=SimpleNamespace(get=groups.get, new=new_group, items=groups),
        images=SimpleNamespace(load=load_img, items=imgs),
    )
    return bpy


class PbrSurfaceTests(unittest.TestCase):
    def test_relief_is_chosen_for_large_flat_faces_only(self):
        large_plate = {'on': 'torso', 'kind': 'plate', 'points': [[-.7, -.7], [.7, -.7], [.7, .7], [-.7, .7]], 'thick': .12, 'material': 'metal'}
        small_badge = {'on': 'torso', 'kind': 'plate', 'points': [[-.15, -.15], [.15, -.15], [.15, .15], [-.15, .15]], 'thick': .06, 'material': 'metal'}
        wrapped_plate = {**large_plate, 'wrap': 1.2}
        armour_box = {'on': 'torso', 'kind': 'box', 'size': [1.6, .2, 1.4], 'material': 'metal'}
        thin_strap = {'on': 'torso', 'kind': 'box', 'size': [1.8, .1, .14], 'material': 'leather'}
        button = {'on': 'torso', 'kind': 'box', 'size': [.18, .08, .18], 'material': 'metal'}
        pyramid = {'on': 'torso', 'kind': 'box', 'size': [1.5, 1.5, 1.5], 'taper': [0, 0], 'material': 'stone'}
        torso_art = {'on': 'torso', 'kind': 'picture', 'file': 'zib/torso-front.png', 'size': [1.98, 1.98]}
        small_art = {'on': 'torso', 'kind': 'picture', 'file': 'zib/torso-front.png', 'size': [.4, .4]}
        wrapped_art = {'on': 'head', 'kind': 'picture', 'file': 'zib/torso-front.png', 'size': [1.98, 1.98], 'wrap': .74}
        for s in (large_plate, armour_box, torso_art):
            self.assertTrue(sculpt.shape_allows_relief(s), s)
        for s in (small_badge, wrapped_plate, thin_strap, button, pyramid, small_art, wrapped_art):
            self.assertFalse(sculpt.shape_allows_relief(s), s)
        for kind in ('ball', 'cone', 'tube', 'loft', 'ring', 'cloth', 'skirt', 'letters'):
            self.assertFalse(sculpt.shape_allows_relief({'on': 'torso', 'kind': kind, 'size': [2, 2, 2]}), kind)
        self.assertTrue(sculpt.body_part_allows_relief('torso'))
        for part in ('head', 'arms', 'hands', 'legs', 'feet'):
            self.assertFalse(sculpt.body_part_allows_relief(part), part)
        # Set boxes: large walls and floors qualify; beams, notes and props do not.
        self.assertTrue(sculpt.box_allows_relief((-3.4, -13, -.12), (3.4, 2.9, 0)))
        self.assertTrue(sculpt.box_allows_relief((-3.4, 2.9, 0), (-1.2, 3.05, 3.1)))
        self.assertFalse(sculpt.box_allows_relief((-3.4, .1, 2.93), (3.4, .28, 3.1)))
        self.assertFalse(sculpt.box_allows_relief((0, 0, 0), (.32, .32, .30)))

    def test_design_options_allow_maps_and_relief_toggles(self):
        for base in ('person', 'brute'):
            d = {'who': 'a test subject', 'base': base, 'maps': False, 'relief': False,
                 'body': {'torso': {'color': [.3, .4, .5], 'material': 'cloth', 'maps': True, 'relief': False}},
                 'shapes': [{**BOX, 'material': 'metal', 'maps': True, 'relief': True}]}
            self.assertEqual(designs.check(d), [], base)
        self.assertIn('maps is true or false', ' '.join(designs.check({'who': 'x', 'maps': 'yes'})))
        self.assertIn('relief is true or false', ' '.join(designs.check({'who': 'x', 'relief': 1})))
        self.assertIn('relief is true or false', ' '.join(designs.check({'who': 'x', 'shapes': [{**BOX, 'relief': 'high'}]})))

    def test_surface_maps_triplanar_pom_and_missing_map_fallback(self):
        with TemporaryDirectory() as tmp:
            sdir, pdir = Path(tmp) / 'surfaces', Path(tmp) / 'polyhaven'
            made = sculpt.make_maps(sdir, pdir, size=64)
            self.assertEqual(len(made), len(sculpt.STYLISED) * 4)
            for kind in sculpt.STYLISED:
                found = sculpt.surface_maps(kind, surface_dir=sdir, polyhaven_dir=pdir)
                self.assertEqual(set(found), {'color', 'rough', 'normal', 'height'}, kind)
                nor = np.asarray(Image.open(found['normal']), float) / 255.
                self.assertGreater(nor[..., 2].mean(), .7, kind)      # valid OpenGL normal map facing +Z
            bpy = fake_bpy()
            with mock.patch.dict('sys.modules', bpy=bpy), mock.patch.object(sculpt, 'SURFACE_DIR', sdir), mock.patch.object(sculpt, 'POLYHAVEN_DIR', pdir):
                m_default = sculpt.surface('metal', (.7, .7, .75))
                m_relief = sculpt.surface('metal', (.7, .7, .75), maps=True, relief=True)
                m_relief2 = sculpt.surface('metal', (.3, .3, .35), maps=True, relief=True)
                m_maps = sculpt.surface('metal', (.7, .7, .75), maps=True, relief=False)
                m_plain = sculpt.surface('metal', (.7, .7, .75), maps=False, relief=True)
            node_types = lambda m: [n.bl_idname for n in m.node_tree.nodes]
            # surface() defaults relief=False so callers without a flat-face check never get POM.
            self.assertIn('ShaderNodeTexImage', node_types(m_default))
            self.assertNotIn('ShaderNodeGroup', node_types(m_default))
            self.assertIs(m_default, m_maps)
            self.assertLessEqual(len(m_relief.name), 63)
            self.assertIn('ShaderNodeTexImage', node_types(m_relief))
            self.assertIn('ShaderNodeGroup', node_types(m_relief))
            self.assertIn(sculpt.POM_STEP_GROUP, bpy.data.node_groups.items)
            # Both metal materials reuse the exact same shared POM node group.
            g1 = next(n.node_tree for n in m_relief.node_tree.nodes if n.bl_idname == 'ShaderNodeGroup')
            g2 = next(n.node_tree for n in m_relief2.node_tree.nodes if n.bl_idname == 'ShaderNodeGroup')
            self.assertIs(g1, g2)
            # Color and rough use three-side BOX projection; normal uses Non-Color + VectorTransform.
            texs = [n for n in m_maps.node_tree.nodes if n.bl_idname == 'ShaderNodeTexImage']
            self.assertTrue(any(n.projection == 'BOX' for n in texs))
            self.assertIn('ShaderNodeVectorTransform', node_types(m_maps))
            self.assertNotIn('ShaderNodeGroup', node_types(m_maps))
            self.assertNotIn('ShaderNodeTexImage', node_types(m_plain))
            self.assertNotIn('ShaderNodeGroup', node_types(m_plain))
            # Missing maps fall back to the present procedural look even with maps=True, relief=True.
            bpy2 = fake_bpy()
            empty = Path(tmp) / 'empty'
            with mock.patch.dict('sys.modules', bpy=bpy2), mock.patch.object(sculpt, 'SURFACE_DIR', empty), mock.patch.object(sculpt, 'POLYHAVEN_DIR', empty):
                m_fallback = sculpt.surface('cloth', (.4, .2, .2), maps=True, relief=True)
            self.assertNotIn('ShaderNodeTexImage', node_types(m_fallback))
            self.assertNotIn('ShaderNodeGroup', node_types(m_fallback))
            self.assertIn('ShaderNodeBump', node_types(m_fallback))

    def test_picture_picks_up_companion_maps_and_falls_back_when_missing(self):
        with TemporaryDirectory() as tmp:
            art_dir = Path(tmp) / 'zib'
            art_dir.mkdir()
            front = art_dir / 'torso-front.png'
            Image.new('RGB', (16, 16), (120, 40, 40)).save(front)
            bpy = fake_bpy()
            with mock.patch.dict('sys.modules', bpy=bpy):
                m_missing = sculpt.picture(front, 'cloth', maps=True, relief=True)
            self.assertNotIn('ShaderNodeNormalMap', [n.bl_idname for n in m_missing.node_tree.nodes])
            self.assertNotIn('ShaderNodeGroup', [n.bl_idname for n in m_missing.node_tree.nodes])
            # Add torso-front-normal.png, torso-front-rough.png and torso-front-height.png.
            Image.new('RGB', (16, 16), (128, 128, 255)).save(art_dir / 'torso-front-normal.png')
            Image.new('L', (16, 16), 180).save(art_dir / 'torso-front-rough.png')
            Image.new('L', (16, 16), 128).save(art_dir / 'torso-front-height.png')
            bpy2 = fake_bpy()
            with mock.patch.dict('sys.modules', bpy=bpy2):
                m_default = sculpt.picture(front, 'cloth')
                m_full = sculpt.picture(front, 'cloth', maps=True, relief=True)
                m_off = sculpt.picture(front, 'cloth', maps=False, relief=True)
            types_full = [n.bl_idname for n in m_full.node_tree.nodes]
            # picture() also defaults relief=False so wrapped/small art never gets POM by accident.
            self.assertIn('ShaderNodeNormalMap', [n.bl_idname for n in m_default.node_tree.nodes])
            self.assertNotIn('ShaderNodeGroup', [n.bl_idname for n in m_default.node_tree.nodes])
            self.assertIn('ShaderNodeNormalMap', types_full)
            self.assertIn('ShaderNodeGroup', types_full)
            self.assertEqual(bpy2.data.images.items[str(art_dir / 'torso-front-normal.png')].colorspace_settings.name, 'Non-Color')
            self.assertEqual(bpy2.data.images.items[str(art_dir / 'torso-front-rough.png')].colorspace_settings.name, 'Non-Color')
            self.assertNotIn('ShaderNodeNormalMap', [n.bl_idname for n in m_off.node_tree.nodes])
            self.assertNotIn('ShaderNodeGroup', [n.bl_idname for n in m_off.node_tree.nodes])

    def test_two_characters_with_same_height_filename_do_not_collide_in_pom_group(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            fronts = []
            for who, shade in (('alpha', 60), ('beta', 210)):
                d = root / who
                d.mkdir()
                f = d / 'torso-front.png'
                Image.new('RGB', (16, 16), (shade, 40, 40)).save(f)
                Image.new('L', (16, 16), shade).save(d / 'torso-front-height.png')
                fronts.append((f, d / 'torso-front-height.png'))
            bpy = fake_bpy()
            with mock.patch.dict('sys.modules', bpy=bpy):
                m_a = sculpt.picture(fronts[0][0], 'cloth', maps=True, relief=True)
                m_a2 = sculpt.picture(fronts[0][0], 'cloth', maps=True, relief=True)
                m_b = sculpt.picture(fronts[1][0], 'cloth', maps=True, relief=True)
            self.assertIs(m_a, m_a2)
            self.assertIsNot(m_a, m_b)
            g_a = next(n.node_tree for n in m_a.node_tree.nodes if n.bl_idname == 'ShaderNodeGroup')
            g_b = next(n.node_tree for n in m_b.node_tree.nodes if n.bl_idname == 'ShaderNodeGroup')
            self.assertIsNot(g_a, g_b)
            self.assertLessEqual(len(g_a.name), 63)
            self.assertLessEqual(len(g_b.name), 63)
            img_a = next(n.image.filepath for n in g_a.nodes if n.bl_idname == 'ShaderNodeTexImage')
            img_b = next(n.image.filepath for n in g_b.nodes if n.bl_idname == 'ShaderNodeTexImage')
            self.assertEqual(Path(img_a).resolve(), fronts[0][1].resolve())
            self.assertEqual(Path(img_b).resolve(), fronts[1][1].resolve())

    def test_paint_and_plain_crowd_gate_maps_and_relief(self):
        calls = []

        def watch_surface(kind, rgb, *a, **k):
            calls.append((kind, k.get('maps'), k.get('relief')))
            return 'mat'

        large_box = {'on': 'torso', 'kind': 'box', 'size': [1.6, .2, 1.4], 'material': 'metal', 'color': [.7, .7, .7]}
        round_ball = {'on': 'torso', 'kind': 'ball', 'size': [1.6, 1.6, 1.6], 'material': 'metal', 'color': [.7, .7, .7]}
        with mock.patch.object(sculpt, 'surface', side_effect=watch_surface):
            sculpt.paint(large_box, (.5, .5, .5), maps=True, relief=True)
            sculpt.paint(round_ball, (.5, .5, .5), maps=True, relief=True)
            sculpt.paint({**large_box, 'relief': False}, (.5, .5, .5), maps=True, relief=True)
        self.assertEqual(calls, [('metal', True, True), ('metal', True, False), ('metal', True, False)])
        # Crowd plain mode overrides design maps=True, relief=True on non-person bases via cover.
        seen = []
        body = SimpleNamespace(kind='brute', head=SimpleNamespace(name='h', location=Vec((0, 0, 0))), body=SimpleNamespace(name='b', location=Vec((0, 0, 0))),
                               top=0., loose=[], lids=[], brows=[], jaws=[], mouth=None, arms=[], legs=[], segments=[], sway=[], coll=SimpleNamespace(objects=[]),
                               b=SimpleNamespace(add=lambda n, m, at, p: SimpleNamespace(modifiers=mock.MagicMock())), joint=lambda *a: SimpleNamespace(location=Vec((0, 0, 0))))
        maths = ModuleType('mathutils')
        maths.Matrix, maths.Vector, maths.Euler = Mat, Vec, Euler
        with mock.patch.dict('sys.modules', mathutils=maths, bpy=mock.MagicMock()), \
                mock.patch.object(sculpt, 'mesh', lambda s, m, e: SimpleNamespace(name='M', materials=[], transform=lambda x: None)), \
                mock.patch.object(sculpt, 'surface', side_effect=lambda k, rgb, *a, **kw: seen.append((kw.get('maps'), kw.get('relief')))):
            sculpt.cover(body, {'maps': True, 'relief': True, 'shapes': [large_box]}, plain=True)
            sculpt.cover(body, {'maps': True, 'relief': True, 'shapes': [large_box]}, plain=False)
        self.assertEqual(seen, [(False, False), (True, True)])

    def test_figure_plain_crowd_and_non_flat_accessories_skip_pbr_and_pom(self):
        class StubKit:
            def __init__(self, name, spec):
                self.name, self.spec, self.m = name, spec, {}
                self.arm, self.bone = mock.MagicMock(), 'Head'
                self.col = SimpleNamespace(objects=[])
                for key, grain in (('shirt', 'cloth'), ('accent', 'cloth'), ('band', 'cloth'), ('hair', None)):
                    self.material(key, spec['accent'], .65, grain=grain)

            def material(self, key, rgb, rough, metal=0, grain=None, thread=None):
                if grain:
                    self.m[key] = sculpt.surface(grain, rgb, real=(rough, metal))
                    return
                self.m[key] = ('plain_mat', key)

            def face(self, expr):
                pass

            def hair(self):
                pass

            def box(self, *a, **k):
                pass

            def attach(self, ob):
                pass

        class StubActor:
            def __init__(self, name, arm):
                self.name, self.arm = name, arm
                self._face = SimpleNamespace(mesh=SimpleNamespace(materials=[]))
                self.shoes = {'.L': [], '.R': []}

        cast_mod = ModuleType('productions.recurring_cast')
        cast_mod._Kit = StubKit
        cast_mod.CAST_SPECS = {'First': {}, 'Second': {}}
        wall_mod = ModuleType('productions.wall_cast')
        wall_mod.Actor = StubActor
        prod_pkg = ModuleType('productions')
        prod_pkg.recurring_cast = cast_mod
        prod_pkg.wall_cast = wall_mod
        maths = ModuleType('mathutils')
        maths.Matrix, maths.Vector, maths.Euler = Mat, Vec, Euler

        large_box = {'on': 'torso', 'kind': 'box', 'size': [1.6, .2, 1.4], 'material': 'metal', 'color': [.7, .7, .7]}
        round_ball = {'on': 'head', 'kind': 'ball', 'size': [.6, .6, .6], 'material': 'cloth', 'color': [.5, .2, .2]}
        design = {'who': 'hero', 'base': 'person', 'maps': True, 'relief': True,
                  'hair': {'style': 'ponytail', 'color': [.2, .1, .1]},
                  'body': {'torso': {'color': [.3, .4, .5], 'material': 'cloth', 'maps': True, 'relief': True}},
                  'shapes': [large_box, round_ball]}

        def run(d, plain):
            calls = []
            with mock.patch.dict('sys.modules', {'productions': prod_pkg, 'productions.recurring_cast': cast_mod, 'productions.wall_cast': wall_mod,
                                                 'mathutils': maths, 'bpy': mock.MagicMock()}), \
                    mock.patch.object(sculpt, 'mesh', lambda s, m, e: SimpleNamespace(name='M', materials=[], transform=lambda x: None)), \
                    mock.patch.object(sculpt, 'surface', side_effect=lambda k, rgb, *a, **kw: (calls.append((k, kw.get('maps'), kw.get('relief'))), (k, kw.get('maps'), kw.get('relief')))[1]):
                actor = sculpt.figure('Crowd 0' if plain else 'Hero', d, plain=plain)
            return actor, calls

        plain_actor, plain_calls = run(design, plain=True)
        # Crowd plain mode disables maps and relief everywhere, including inherited accent/band and torso/shapes.
        self.assertTrue(plain_calls)
        self.assertTrue(all(m is False and r is False for _, m, r in plain_calls), plain_calls)
        self.assertEqual(plain_actor.kit.m['accent'], ('cloth', False, False))
        self.assertEqual(plain_actor.kit.m['band'], ('cloth', False, False))
        self.assertEqual(plain_actor.kit.m['torso'], ('cloth', False, False))

        hero_actor, hero_calls = run(design, plain=False)
        # Non-crowd person: curved/inherited accent & band get maps without relief; flat torso gets relief; narrow arms do not.
        self.assertEqual(hero_actor.kit.m['accent'], ('cloth', True, False))
        self.assertEqual(hero_actor.kit.m['band'], ('cloth', True, False))
        self.assertEqual(hero_actor.kit.m['torso'], ('cloth', True, True))
        self.assertEqual(hero_actor.kit.m['arms'], ('cloth', True, False))
        self.assertIn(('metal', True, True), hero_calls)
        self.assertIn(('cloth', True, False), hero_calls)

        off_actor, off_calls = run({**design, 'maps': False, 'body': {}}, plain=False)
        self.assertEqual(off_actor.kit.m['accent'], ('cloth', False, False))
        self.assertEqual(off_actor.kit.m['band'], ('cloth', False, False))
        self.assertTrue(all(m is False and r is False for _, m, r in off_calls), off_calls)

    def test_fingerprint_changes_when_surface_or_torso_map_changes(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            sdir, pdir, kit = root / 'surfaces', root / 'polyhaven', root / 'kit'
            (kit / 'designs' / 'zib').mkdir(parents=True)
            sculpt.make_maps(sdir, pdir, size=32)
            front = kit / 'designs' / 'zib' / 'torso-front.png'
            nor = kit / 'designs' / 'zib' / 'torso-front-normal.png'
            rough = kit / 'designs' / 'zib' / 'torso-front-rough.png'
            Image.new('RGB', (8, 8), 'red').save(front)
            Image.new('RGB', (8, 8), (128, 128, 255)).save(nor)
            Image.new('L', (8, 8), 180).save(rough)
            d = {'who': 'hero', 'base': 'person', 'maps': True, 'relief': True,
                 'shapes': [{'on': 'torso', 'kind': 'picture', 'file': 'zib/torso-front.png', 'size': [1.98, 1.98]},
                            {'on': 'torso', 'kind': 'box', 'size': [1.5, .2, 1.2], 'material': 'metal', 'color': [.7, .7, .7]}]}
            with mock.patch.object(story, 'KIT', kit), mock.patch.object(sculpt, 'SURFACE_DIR', sdir), mock.patch.object(sculpt, 'POLYHAVEN_DIR', pdir):
                h0 = designs.fingerprint(d)
                h_off = designs.fingerprint({**d, 'maps': False})
                h_plain = designs.fingerprint(d, plain=True)
                Image.new('RGB', (8, 8), (140, 120, 255)).save(nor)
                h1 = designs.fingerprint(d)
                self.assertNotEqual(h0, h1)
                Image.new('L', (8, 8), 90).save(rough)
                h2 = designs.fingerprint(d)
                self.assertNotEqual(h1, h2)
                Image.new('L', (32, 32), 200).save(sdir / 'metal_height.png')
                h3 = designs.fingerprint(d)
                self.assertNotEqual(h2, h3)
                # Changing maps does not change a plain crowd fingerprint or a design with maps=False.
                self.assertEqual(h_off, designs.fingerprint({**d, 'maps': False}))
                self.assertEqual(h_plain, designs.fingerprint(d, plain=True))

    def test_world_and_realm_use_polyhaven_maps_and_fall_back_when_missing_or_off(self):
        import world_gen
        import worlds
        with TemporaryDirectory() as tmp:
            sdir, pdir = Path(tmp) / 'surfaces', Path(tmp) / 'polyhaven'
            sdir.mkdir(), pdir.mkdir()
            for prefix in ('brick', 'plaster', 'asphalt', 'rock_boulder_cracked'):
                Image.new('RGB', (16, 16), (120, 110, 100)).save(pdir / f'{prefix}_Diffuse.jpg')
                Image.new('RGB', (16, 16), (128, 128, 255)).save(pdir / f'{prefix}_nor_gl.jpg')
                Image.new('L', (16, 16), 190).save(pdir / f'{prefix}_Rough.jpg')
            for kind in ('brick', 'plaster', 'asphalt', 'rock'):
                Image.new('L', (16, 16), 140).save(sdir / f'{kind}_height.png')
            bpy = fake_bpy()
            w = world_gen.World.__new__(world_gen.World)
            w.mats, w.look, w.scale, w.time, w.use_maps, w.use_relief = {}, world_gen.TIMES['day'], 1., 'day', True, True
            r = worlds.Realm.__new__(worlds.Realm)
            r.mats, r.look, r.scale, r.time, r.kind, r.paint, r.use_maps, r.use_relief = {}, world_gen.TIMES['day'], 1., 'day', 'dungeon', None, True, True
            with mock.patch.dict('sys.modules', bpy=bpy), mock.patch.object(world_gen, 'bpy', bpy, create=True), \
                    mock.patch.object(sculpt, 'SURFACE_DIR', sdir), mock.patch.object(sculpt, 'POLYHAVEN_DIR', pdir):
                m_road = w.mat('road')          # flat -> PBR maps + shared POM
                m_rock = w.mat('rock')          # curved -> PBR maps, NO POM
                m_dun = r.mat((.2, .2, .25, 0., .86, 'rock'))       # flat dungeon wall -> PBR + POM
                m_blob = r.mat((.4, .4, .4, 0., .86, ('rock', False)))  # curved rock blob -> PBR, NO POM
            types = lambda m: [n.bl_idname for n in m.node_tree.nodes]
            self.assertIn('ShaderNodeTexImage', types(m_road))
            self.assertIn('ShaderNodeGroup', types(m_road))
            self.assertIn('ShaderNodeTexImage', types(m_rock))
            self.assertNotIn('ShaderNodeGroup', types(m_rock))
            self.assertIn('ShaderNodeGroup', types(m_dun))
            self.assertNotIn('ShaderNodeGroup', types(m_blob))
            # Missing maps or maps=False fall back cleanly to procedural shading.
            bpy2 = fake_bpy()
            w2 = world_gen.World.__new__(world_gen.World)
            w2.mats, w2.look, w2.scale, w2.time, w2.use_maps, w2.use_relief = {}, world_gen.TIMES['day'], 1., 'day', True, True
            empty = Path(tmp) / 'empty'
            with mock.patch.dict('sys.modules', bpy=bpy2), mock.patch.object(world_gen, 'bpy', bpy2, create=True), \
                    mock.patch.object(sculpt, 'SURFACE_DIR', empty), mock.patch.object(sculpt, 'POLYHAVEN_DIR', empty):
                m_fb = w2.mat('road')
            self.assertNotIn('ShaderNodeTexImage', types(m_fb))
            self.assertIn('ShaderNodeTexNoise', types(m_fb))

    def test_pbr_maps_are_default_and_relief_is_opt_in(self):
        # Winning defaults from pbr-compare: PBR maps on, POM relief off by default (opt-in only).
        self.assertTrue(sculpt.DEFAULT_MAPS)
        self.assertFalse(sculpt.DEFAULT_RELIEF)
        # Cloth (matte), leather (satin) and metal (glossy metallic) stay clearly separated.
        c_rough, c_metal = sculpt.SURFACES['cloth'][:2]
        l_rough, l_metal = sculpt.SURFACES['leather'][:2]
        m_rough, m_metal = sculpt.SURFACES['metal'][:2]
        self.assertGreater(c_rough - l_rough, .30)
        self.assertGreater(l_rough - m_rough, .10)
        self.assertEqual((c_metal, l_metal), (0, 0))
        self.assertGreater(m_metal, .80)
        # Calling paint() and apply_set_pbr() with default flags uses PBR maps without POM relief.
        calls = []
        large_box = {'on': 'torso', 'kind': 'box', 'size': [1.6, .2, 1.4], 'material': 'metal', 'color': [.7, .7, .7]}
        with mock.patch.object(sculpt, 'surface', side_effect=lambda k, rgb, *a, **kw: calls.append((k, kw.get('maps'), kw.get('relief')))):
            sculpt.paint(large_box, (.5, .5, .5))
        self.assertEqual(calls, [('metal', True, False)])
        with TemporaryDirectory() as tmp:
            sdir, pdir = Path(tmp) / 'surfaces', Path(tmp) / 'polyhaven'
            sculpt.make_maps(sdir, pdir, size=32)
            bpy = fake_bpy()
            mat = bpy.data.materials.new('SetWall')
            bsdf = mat.node_tree.nodes['Principled BSDF']
            with mock.patch.dict('sys.modules', bpy=bpy), mock.patch.object(sculpt, 'SURFACE_DIR', sdir), mock.patch.object(sculpt, 'POLYHAVEN_DIR', pdir):
                ok = sculpt.apply_set_pbr(mat.node_tree, bsdf, 'wood', (.4, .28, .18), flat=True)
            self.assertTrue(ok)
            types = [n.bl_idname for n in mat.node_tree.nodes]
            self.assertIn('ShaderNodeTexImage', types)
            self.assertNotIn('ShaderNodeGroup', types)

    def test_picture_uses_uvmap_node_and_weld_activates_uv_layers(self):
        with TemporaryDirectory() as tmp:
            front = Path(tmp) / 'torso-front.png'
            Image.new('RGB', (16, 16), (40, 50, 90)).save(front)
            bpy = fake_bpy()
            with mock.patch.dict('sys.modules', bpy=bpy):
                m = sculpt.picture(front, 'cloth')
            uv_nodes = [n for n in m.node_tree.nodes if n.bl_idname == 'ShaderNodeUVMap']
            self.assertEqual(len(uv_nodes), 1)
            self.assertEqual(uv_nodes[0].uv_map, 'UVMap')
            tex = next(n for n in m.node_tree.nodes if n.bl_idname == 'ShaderNodeTexImage')
            self.assertIn((uv_nodes[0].outputs['UV'], tex.inputs['Vector']), m.node_tree.links.items)
        # stage.weld() must reactivate UVMap when joining a UV-mapped mesh into a non-UV active object.
        uv = SimpleNamespace(name='UVMap', active=False, active_render=False)
        torso_mesh = SimpleNamespace(uv_layers=[])
        pic_mesh = SimpleNamespace(uv_layers=[uv])

        def fake_join():
            torso_mesh.uv_layers = [uv]      # mirrors Blender 5.x leaving joined UVMap inactive

        def make_ob(name, me):
            ob = SimpleNamespace(name=name, type='MESH', hide_render=False, children=[], modifiers=[], parent=None,
                                 parent_type='OBJECT', parent_bone='Torso', visible_shadow=True, material_slots=[], data=me)
            ob.evaluated_get = lambda deps: ob
            return ob

        torso, pic = make_ob('Torso', torso_mesh), make_ob('Coat', pic_mesh)
        fake_ctx = SimpleNamespace(view_layer=SimpleNamespace(update=lambda: None), evaluated_depsgraph_get=lambda: None,
                                   temp_override=lambda **kw: mock.MagicMock(__enter__=lambda s: None, __exit__=lambda s, *a: None))
        fake_b = SimpleNamespace(context=fake_ctx, data=SimpleNamespace(meshes=SimpleNamespace(new_from_object=lambda ob: ob.data)),
                                 ops=SimpleNamespace(object=SimpleNamespace(join=fake_join)))
        with mock.patch.object(stage, 'bpy', fake_b, create=True):
            gone = stage.weld([torso, pic])
        self.assertEqual(gone, {'Coat'})
        self.assertTrue(uv.active)
        self.assertTrue(uv.active_render)

    def test_per_eye_size_lid_brow_and_flat_face_round_option(self):
        for base in ('beast', 'floater', 'person'):
            d = {'who': 'a test subject', 'base': base, 'hide': ['head'] if base != 'person' else [],
                 'body': {'torso': {'color': [.4, .8, .7]}},
                 'face': {'style': 'sculpted', 'eyes': 2, 'round': False, 'brow': [.1, .1, .1], 'brow_size': [.95, None],
                          'eye': {'size': [.78, 1.5], 'lid': [.54, None]}}}
            self.assertEqual(designs.check(d), [], base)
        self.assertIn('one per eye', ' '.join(designs.check({'who': 'x', 'base': 'floater', 'face': {'style': 'sculpted', 'eyes': 2, 'eye': {'size': [1.0]}}})))
        self.assertIn('one per eye', ' '.join(designs.check({'who': 'x', 'base': 'floater', 'face': {'style': 'sculpted', 'eyes': 2, 'eye': {'lid': [.4, .5, .6]}}})))
        self.assertIn('one per eye', ' '.join(designs.check({'who': 'x', 'base': 'floater', 'face': {'style': 'sculpted', 'eyes': 2, 'brow_size': [1.0]}})))
        self.assertIn('true or false', ' '.join(designs.check({'who': 'x', 'base': 'floater', 'face': {'style': 'sculpted', 'round': 'no'}})))
        # Creatures Face builds per-eye size, skips None lid/brow, scales brow above large eyes, and respects round=False.
        body = creatures.Body.__new__(creatures.Body)
        body.b = SimpleNamespace(add=lambda *a, **k: SimpleNamespace(name=a[0], location=Vec((0, 0, 0)), rotation_euler=SimpleNamespace(x=0., y=0., z=0.), scale=(1, 1, 1)))
        body.spec = {'eyes': 2, 'round': False, 'brow': [.1, .1, .1], 'brow_size': [.95, None], 'eye': {'size': [.8, 1.5], 'lid': [.5, None]}}
        body.prepare(body.spec, (.4, .8, .7))
        with mock.patch.dict('sys.modules', bpy=mock.MagicMock()), mock.patch.object(stage, 'material'), \
                mock.patch.object(creatures.Face, 'ball', return_value=SimpleNamespace(name='B')), \
                mock.patch.object(creatures.Face, 'box', return_value=SimpleNamespace(name='Box')), \
                mock.patch.object(creatures.Face, '_mouth'):
            body.face('head', 1., 0., -.5, 1., round_=True)
        self.assertEqual(body.round, 0.)                 # round=False overrode floater/blob default round_=True
        self.assertEqual(len(body.caps), 1)              # second eye lid=None skipped
        self.assertEqual(len(body.brows), 1)             # second eye brow_size=None skipped
        # Enlarged eye lifts its brow cleanly above the eyeball.
        body2 = creatures.Body.__new__(creatures.Body)
        body2.b = body.b
        body2.spec = {'eyes': 2, 'brow': [.1, .1, .1], 'eye': {'size': [1.0, 1.6]}}
        body2.prepare(body2.spec, (.4, .8, .7))
        with mock.patch.dict('sys.modules', bpy=mock.MagicMock()), mock.patch.object(stage, 'material'), \
                mock.patch.object(creatures.Face, 'ball', return_value=SimpleNamespace(name='B')), \
                mock.patch.object(creatures.Face, 'box', return_value=SimpleNamespace(name='Box')), \
                mock.patch.object(creatures.Face, '_mouth'):
            body2.face('head', 1., 0., -.5, 1., round_=False)
        self.assertGreater(body2.brows[1][2], body2.brows[0][2])

    def test_face_frame_scales_for_wide_heads_and_fur_slime_stay_clean(self):
        self.assertAlmostEqual(designs._face_frame('person', 1.), .952, places=3)
        self.assertGreater(designs._face_frame('beast', 1.), designs._face_frame('person', 1.))
        self.assertGreater(designs._face_frame('floater', 1.), 2.2)
        self.assertLessEqual(sculpt.SURFACES['fur'][4], .25)
        self.assertLessEqual(sculpt.SURFACES['slime'][5], .08)

    def test_mesh_updates_normals_before_beveling_boxes(self):
        # _shape builds boxes at z=0 then lifts verts; mesh() must call bm.normal_update() before calc_face_angle.
        events = []

        class FakeEdge:
            def __init__(self, updated):
                self.link_faces = [1, 2]
                self._updated = updated

            def calc_face_angle(self, default=0.):
                return np.pi / 2 if self._updated[0] else 0.

        updated = [False]

        class FakeVerts(list):
            def __init__(self):
                super().__init__([type('V', (), {'co': Vec((0, 0, z)), '__setitem__': lambda s, k, v: None})() for z in (-1, 1)])
                self.layers = SimpleNamespace(float=SimpleNamespace(new=lambda n: n), float_vector=SimpleNamespace(new=lambda n: n))

        class FakeBM:
            def __init__(self):
                self.verts = FakeVerts()
                self.edges = [FakeEdge(updated)]
                self.faces = []

            def normal_update(self):
                updated[0] = True
                events.append('normal_update')

            def transform(self, m):
                pass

            def to_mesh(self, me):
                pass

            def free(self):
                pass

        bmesh_mod = ModuleType('bmesh')
        bmesh_mod.new = FakeBM
        bmesh_mod.ops = SimpleNamespace(bevel=lambda bm, **k: (events.append(('bevel', len(k['geom']))), {'faces': []})[1])
        maths, bpy_mod = ModuleType('mathutils'), ModuleType('bpy')
        maths.Matrix, maths.Vector, maths.Euler = Mat, Vec, Euler
        bpy_mod.data = SimpleNamespace(meshes=SimpleNamespace(new=lambda n: SimpleNamespace(polygons=[], set_sharp_from_angle=lambda **k: None)))
        with mock.patch.dict('sys.modules', bmesh=bmesh_mod, mathutils=maths, bpy=bpy_mod), mock.patch.object(sculpt, '_shape', return_value=.1):
            sculpt.mesh({'kind': 'box', 'size': [2, 2, 2], 'bevel': .2})
        self.assertEqual(events, ['normal_update', ('bevel', 1)])


if __name__ == '__main__':
    unittest.main()

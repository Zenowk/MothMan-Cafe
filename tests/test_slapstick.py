"""Cartoon falls, the anime and game worlds, and filming only what changed."""
from contextlib import contextmanager
from math import hypot
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from types import ModuleType, SimpleNamespace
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

    def test_every_sound_waits_for_the_picture_an_impact_frame_holds(self):
        sound = {'flat': 'thud', 'trip': 'thud', 'fly': 'thud', 'launch': 'twinkle', 'spin': 'punch', 'squash': 'squish'}
        for how in slapstick.HOW:
            for cast, victim in (({'cast': {'Ann': [0, 0], 'Bob': [1, 0]}}, 'Ann'), ({'cast': {'Ann': [0, 0]}, 'creatures': {'Blob': {'body': 'blob', 'at': [2, 0, 0], 'size': 3}}}, 'Blob')):
                line = {'hit': {victim: {'how': how, 'impact': True, 'at': 1.3}}, 'sound': {'name': 'glass', 'at': 1.5}, 'hold': 2.}
                data = {**story(), **cast, 'impact_frames': 'big', 'lines': [line, {'who': 'Ann', 'say': 'Ow.'}]}
                rows = [(0., 3.5, line), (3.5, 5., data['lines'][1])]
                plan, blows = story_sound.cues(data, rows), slapstick.impacts(data, rows)
                self.assertEqual(blows, [1.3])
                seen = lambda film: next(i / 240 for i in range(1200) if slapstick.held(i / 240, blows)[0] >= film)      # when a viewer first sees it
                heard = lambda name: [t for t, n, _ in plan if n == name][-1]
                land = 1.3 + {'launch': slapstick.HOW[how] + .1, 'spin': 0., 'squash': 0.}.get(how, slapstick.HOW[how])
                for name, film in ((sound[how], land), ('boom', 1.3), ('glass', 1.5)):
                    self.assertLess(abs(heard(name) - seen(film)), .05, (how, victim, name))
                self.assertGreater(heard('glass'), 1.7)      # it really waited
                self.assertIn((1.5, 'glass', 0.), story_sound.cues({**data, 'impact_frames': 'off'}, rows))
        times = [slapstick.shown(i / 100, [1.3]) for i in range(400)]
        self.assertEqual(times, sorted(times))

    def test_lips_stay_on_the_voice_while_the_body_catches_up(self):
        levels, said = [round(i / 200, 3) for i in range(200)], []
        p = stage.Player.__new__(stage.Player)
        p.voice, p.name, p.falls = [(0., 8., levels)], 'Ann', []
        p.here = p.head = lambda t: (0, 0, 1)
        p.pose = lambda t, heads: said.append((t, p.level(t)))
        film = mock.MagicMock(players={'Ann': p}, blows=[1.], held=[], flying={}, folk=[], start={}, anchors={}, hidden=[], ink=None, extra=None)
        film.shot_at.return_value = {'on': 'Ann', 'facing': 0., 'mood': film.rig.mood}
        film.lens.return_value = (0, 0, 0), (0, 0, 0), (0, 0, 0), 1., 1
        maths, extras = ModuleType('mathutils'), ModuleType('bpy_extras.object_utils')
        maths.Vector, extras.world_to_camera_view = mock.MagicMock(), lambda *a: (.5, .5)
        times = .5, 1.5, 1.7, 2.5, 1.1
        with mock.patch.dict('sys.modules', {'mathutils': maths, 'bpy_extras': ModuleType('bpy_extras'), 'bpy_extras.object_utils': extras}), \
                mock.patch.object(stage, 'bpy', mock.MagicMock()), mock.patch.object(slapstick, 'Ink', mock.MagicMock()):
            for t in times:
                stage.Film.frame(film, t)
        for t, (body, mouth) in zip(times[:4], said):
            self.assertAlmostEqual(mouth, levels[int(t * stage.RATE + 1e-6)], delta=.006)
            self.assertEqual(body < t - .05, t in (1.5, 1.7))
        self.assertEqual(said[4][1], levels[int(1.03 * stage.RATE)])      # the drawing itself stays still
        self.assertEqual(p.lag, 0.)


def thing(name, *paints, parent=None, **more):
    """A stand in for a Blender object."""
    return SimpleNamespace(name=name, type='MESH', data=object(), parent=parent, hide_render=False, children_recursive=[], material_slots=[SimpleNamespace(material=p) for p in paints], **more)


class Home:
    """A stand in for a collection, which refuses what Blender refuses."""
    def __init__(self):
        self.hide_render, self.inside, self.objects = False, [], self

    def link(self, ob):
        if ob in self.inside:
            raise RuntimeError('already in collection')
        self.inside.append(ob)

    def unlink(self, ob):
        self.inside.remove(ob)


class InkTests(unittest.TestCase):
    def setUp(self):
        person, beast = thing('Torso', 'red', 'blue'), thing('Hide', 'fur')
        self.face, self.mouth, self.eye = thing('FacePlane', 'face'), thing('Mouth', 'gums'), thing('Ball', 'white', parent=thing('eye.001'))
        self.mask, self.hole, self.crown = thing('Mask', 'bone'), thing('eye or mouth.002', 'black'), thing('Round', 'gold')
        self.pie, self.pan, self.chair = (thing(n) for n in ('Prop pie', 'Prop pan', 'Prop chair'))
        self.crust, self.steel, self.wood = thing('Crust', 'brown', 'cream'), thing('Steel', 'grey'), thing('Wood', 'oak')
        for root, part in ((self.pie, self.crust), (self.pan, self.steel), (self.chair, self.wood)):
            root.children_recursive = [part]
        self.guest, self.spare = thing('Guest', 'green'), thing('Spare', 'green')
        self.spare.hide_render = True      # hidden before the blow, so it stays hidden after
        camera = SimpleNamespace(matrix_basis=mock.MagicMock())
        self.film = SimpleNamespace(
            players={'Ann': SimpleNamespace(actor=SimpleNamespace(loose=[self.mouth], _face=SimpleNamespace(mesh=self.face.data))), 'Ogre': SimpleNamespace(actor=SimpleNamespace())},
            bodies={'Ann': [person, self.face, self.mouth], 'Ogre': [beast, self.eye]}, costume={'Ann': {'mask': [self.mask, self.hole], 'crown': [self.crown]}, 'Ogre': {}},
            props={'pie': self.pie, 'pan': self.pan, 'chair': self.chair}, extras=[self.guest, self.spare], world=SimpleNamespace(coll=Home()), b=SimpleNamespace(coll=Home()),
            scene=SimpleNamespace(camera=camera, view_settings=SimpleNamespace(view_transform='Khronos', look='Punchy', exposure=.3, use_curve_mapping=True)))
        self.inked = [person, beast, self.mask, self.crown, self.crust, self.steel]
        self.kept = [self.face, self.mouth, self.eye, self.hole, self.wood, self.guest]
        self.ink = ink = slapstick.Ink.__new__(slapstick.Ink)
        ink.film, ink.up, ink.was, ink.away, ink.guests, ink.coll, ink.back = self.film, None, [], [], [], Home(), SimpleNamespace()
        ink.coll.hide_render = True
        sockets = lambda: SimpleNamespace(inputs=[SimpleNamespace() for _ in range(8)])
        ink.burst, ink.body = ('burst', sockets(), [sockets(), sockets()], sockets()), ('ink', sockets(), sockets())
        maths = ModuleType('mathutils')
        maths.Vector = tuple
        patch = mock.patch.dict('sys.modules', mathutils=maths)
        patch.start(), self.addCleanup(patch.stop)

    def paint(self, obs):
        return [[s.material for s in ob.material_slots] for ob in obs]

    def test_people_costumes_and_the_hitting_prop_turn_to_ink_and_all_of_it_comes_back(self):
        before, kept = self.paint(self.inked), self.paint(self.kept)
        for _ in range(2):      # two blows in one film
            for drawing in (0, 1, 2):
                self.ink.show(drawing, (.5, .5), ['pie', 'pan'])
                self.assertEqual({p for paints in self.paint(self.inked) for p in paints}, {'ink'})
                self.assertEqual(self.paint(self.kept), kept)
                self.assertTrue(self.film.b.coll.hide_render and self.film.world.coll.hide_render and self.guest.hide_render)
                self.assertFalse(self.ink.coll.hide_render)
                self.assertEqual(self.ink.coll.inside, [self.pie, self.crust, self.pan, self.steel])      # the chair stays hidden with the set
            self.ink.show(None, None)
            self.assertEqual((self.paint(self.inked), self.paint(self.kept)), (before, kept))
            self.assertFalse(self.film.b.coll.hide_render or self.film.world.coll.hide_render or self.guest.hide_render)
            self.assertTrue(self.ink.coll.hide_render and self.spare.hide_render)
            self.assertEqual(self.ink.coll.inside, [])
            self.assertEqual(self.film.scene.view_settings.view_transform, 'Khronos')

    def test_only_props_in_the_blow_or_in_a_hand_are_drawn(self):
        flying = {'pie': [(5., (0, 0, 2), (1, 0, 1), (2, 0, 0))]}
        held = [(0., 'pan', 'Ann', None), (1., 'mug', 'Bob', None), (2., 'cup', 'Ann', None), (3., 'cup', None, (0, 0, 0)), (0., 'pie', 'Ann', None), (9., 'bat', 'Ann', None)]
        self.assertEqual(slapstick.in_play(5.03, flying, held, ['Bob']), ['pie', 'pan'])
        self.assertEqual(slapstick.in_play(4., flying, held, ['Bob']), ['pan', 'pie'])      # still in the hand
        self.assertEqual(slapstick.in_play(8., flying, held, ['Bob']), ['pan'])             # long since on the floor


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

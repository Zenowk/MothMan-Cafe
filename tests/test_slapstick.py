"""Cartoon falls, acting and cutting on the clock of the references, the anime and game worlds, and filming only what changed."""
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
                plain = [t for t, n, _ in story_sound.cues({**data, 'impact_frames': 'off'}, rows) if n == 'glass']
                self.assertEqual(plain, [slapstick.shown(1.5, [], [1.3])])      # no drawing, so it only waits for the short stop
                self.assertTrue(1.5 < plain[0] < 1.56)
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

    def test_impact_frames_hide_bystanders_ink_heavy_lids_and_keep_contrast(self):
        lid = thing('Lid', 'skin', parent=thing('eye.002'))
        bystander = thing('BystanderBody', 'teal')
        bystander_hat = thing('BystanderHat', 'purple')
        self.film.players['Cy'] = SimpleNamespace(actor=SimpleNamespace())
        self.film.bodies['Cy'] = [bystander]
        self.film.costume['Cy'] = {'hat': [bystander_hat]}
        self.film.bodies['Ogre'].append(lid)
        for burst, outer, light, dark, _ in slapstick.Ink.DRAWN:
            self.assertNotEqual(burst, outer)
            self.assertNotEqual(light, dark)
        self.ink.show(0, (.5, .5), ['pie'], hide=['Cy'])
        self.assertEqual(lid.material_slots[0].material, 'ink')
        self.assertEqual(self.eye.material_slots[0].material, 'white')
        self.assertTrue(bystander.hide_render and bystander_hat.hide_render)
        self.assertEqual(bystander.material_slots[0].material, 'teal')      # hidden, not inked
        self.ink.show(None, None)
        self.assertEqual(lid.material_slots[0].material, 'skin')
        self.assertFalse(bystander.hide_render or bystander_hat.hide_render)
        self.assertTrue(self.spare.hide_render)


class WorldTests(unittest.TestCase):
    def test_every_world_has_places_to_look_at_and_needs_no_hour(self):
        for kind in stage.WORLDS:
            s = story(to=next(iter(stage.anchors(kind))))
            s['place'] = {'kind': kind}
            s['mood'] = 'night' if kind == 'dungeon' else 'golden'
            self.assertEqual(stage.validate(s), [], kind)
        self.assertIn('cannot look at', ' '.join(stage.validate(story(to='throne'))))


class FilmFramesTests(unittest.TestCase):
    def film(self, folder, looks, frames=range(60), cues=None, fail=(), size=(54, 96)):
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
                Image.new('RGB', size, (i, 0, 0)).save(out)
                return looks(i), True

        @contextmanager
        def session(*a, **k):
            yield Session()
        with mock.patch.object(eevee_render, 'render_session', session):
            count = eevee_render.film_frames('x.json', size, frames, folder, 10, captions_data=cues, workers=2)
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

    def test_a_different_frame_size_is_filmed_again(self):
        from PIL import Image
        with TemporaryDirectory() as temp:
            self.film(temp, str, frames=range(6), size=(54, 96))
            again, count = self.film(temp, str, frames=range(6), size=(108, 192))
            self.assertEqual((again, count), (list(range(6)), 6))
            with Image.open(Path(temp) / 'frame_000000.png') as im:
                self.assertEqual(im.size, (108, 192))
            self.assertEqual(self.film(temp, str, frames=range(6), size=(108, 192)), ([], 0))
            # A legacy mark without size must also be re-filmed rather than reused blindly.
            (Path(temp) / 'frame_000000.mark').write_text('0\n-', encoding='utf-8')
            self.assertEqual(self.film(temp, str, frames=range(6), size=(108, 192)), ([0], 1))

    def test_missing_frames_are_an_error(self):
        with TemporaryDirectory() as temp, self.assertRaises(RuntimeError):
            self.film(temp, str, fail=(30, 31))

    def test_notes_in_the_kit_do_not_cost_a_render_but_the_set_does(self):
        a = stage.picture_hash(story())
        self.assertTrue(all(callable(getattr(stage, name)) for name in stage.OFF_CAMERA))
        self.assertEqual(a, stage.picture_hash(story(say='Other words.')))
        self.assertNotEqual(a, stage.picture_hash({**story(), 'place': {'kind': 'obby'}}))


# ---- the timings measured in the references
class Scale:
    x = y = z = 1.

    def __mul__(self, k):
        return Scale()


def person(name='Ann', at=(0, 0), events=()):
    """A player on a stand in rig. Everything he is asked to do lands in `seen`."""
    p = stage.Player.__new__(stage.Player)
    p.name, p.seen = name, []
    p.actor = SimpleNamespace(height=1.8, stride=.6, arm=SimpleNamespace(scale=mock.MagicMock(), rotation_euler=SimpleNamespace(x=0.)),
                              pose=lambda t, xyz, yaw, **k: p.seen.append(k))
    p.start(at)
    p.scale, p.offset = Scale(), 0.
    for e in events:
        p.direct(*e)
    return p


def acted(p, t):
    p.pose(t, {})
    return p.seen[-1]


def film(lines, cast=None, **more):
    """The story half of a film: who does what when, and which shots, with no set and no lights."""
    f = stage.Film.__new__(stage.Film)
    f.story = {'mood': 'sitcom', 'lines': [l for _, _, l in lines], **more}
    f.players = {n: person(n, at) for n, at in (cast or {'Ann': (0, 0), 'Bob': (1, 0), 'Cy': (-2, 1)}).items()}
    f.rows, f.fx, f.props, f.beasts, f.anchors, f.inside = lines, mock.MagicMock(), {}, {}, {}, False
    f.held, f.door, f.flying = [], [], {}
    for i, (start, end, line) in enumerate(lines):
        f._line(i, start, end, line, None)
    for p in f.players.values():
        p.events.sort(key=lambda e: e[0])
    f._shots()
    return f


def changes(p, face):
    return next(e for e in p.events if e[2] == face)


PUNCH = {'hit': {'Ann': {'how': 'fly', 'by': 'Bob'}}, 'hold': 1.2, 'shot': 'two', 'who': ''}


class BlowTests(unittest.TestCase):
    def test_the_arm_is_all_the_way_out_when_the_punch_lands(self):
        f = film([(0., 3., {**PUNCH})])
        at, reach = 3. - 1.2, stage.POSES['punch']['right'][0]
        arm = lambda t: acted(f.players['Bob'], t)['right'][0]
        self.assertAlmostEqual(arm(at), reach, delta=3)
        self.assertLess(arm(at - stage.PUNCH - .01), 0)      # still drawn back just before
        self.assertAlmostEqual(arm(at + 8 / 30), reach, delta=3)      # and it stays out

    def test_flights_and_falls_are_as_short_as_the_references(self):
        self.assertTrue(7 <= slapstick.HOW['fly'] * 30 <= 14)
        for how in ('flat', 'trip'):
            self.assertTrue(8 <= slapstick.HOW[how] * 30 <= 11, how)

    def test_every_plain_blow_stops_the_film_for_four_frames(self):
        rows = [(0., 3., {**PUNCH}), (3., 6., {'hit': {'Bob': 'trip'}, 'hold': 1.})]
        for mode, inked, plain in (('off', [], [1.8, 5.]), ('all', [1.8, 5.], [])):
            tale = {'impact_frames': mode}
            self.assertEqual((slapstick.impacts(tale, rows), slapstick.stops(tale, rows)), (inked, plain), mode)
        still = {round(slapstick.held(1.8 + i / 30, [], [1.8])[0], 6) for i in range(4)}
        self.assertEqual(len(still), 1)
        self.assertIsNone(slapstick.held(1.85, [], [1.8])[1])      # no drawing
        self.assertEqual(slapstick.held(1.8 + slapstick.STOP + slapstick.RUSH, [], [1.8])[0], 1.8 + slapstick.STOP + slapstick.RUSH)
        film_time = [slapstick.held(i / 240, [], [1.8])[0] for i in range(900)]
        self.assertEqual(film_time, sorted(film_time))
        for i in range(500):      # `shown` really is `held` the other way round
            t = i / 100
            self.assertTrue(abs(slapstick.held(slapstick.shown(t, [], [1.8]), [], [1.8])[0] - t) <= .0301, t)

    def test_two_stops_never_overlap(self):
        rows = [(0., 4., {'hit': {'A': {'at': 1.}, 'B': {'at': 1.}, 'C': {'at': 1.2}, 'D': {'how': 'flat', 'at': 2.9}, 'E': {'at': 3., 'impact': True}}})]
        self.assertEqual(slapstick.stops({'impact_frames': 'big'}, rows), [1.])
        self.assertEqual(slapstick.stops({}, rows), [1., 2.9])

    def test_the_thud_waits_with_the_picture(self):
        line = {'hit': {'Ann': {'how': 'flat', 'at': 1.}}, 'hold': 1.}
        heard = [t for t, name, _ in story_sound.cues({'cast': {'Ann': [0, 0]}}, [(0., 3., line)]) if name == 'thud']
        self.assertEqual(heard, [slapstick.shown(1. + slapstick.HOW['flat'], [], [1.])])
        self.assertGreater(heard[0], 1. + slapstick.HOW['flat'])

    def test_dust_hangs_for_a_second_and_thins_out_instead_of_shrinking(self):
        sizes, solid = zip(*(slapstick.dust(i / 30) for i in range(31)))
        self.assertEqual(list(sizes), sorted(sizes))
        self.assertEqual(list(solid), sorted(solid, reverse=True))
        self.assertEqual((solid[0], solid[-1]), (1., 0.))
        self.assertGreater(slapstick.dust(20 / 30)[1], .3)      # still there after the 20 frames the references show

    def test_pop_waits_for_the_blow_on_the_same_character(self):
        for who in ('Ann', 'Beast'):
            line = {'hit': {who: {'how': 'fly', 'at': 1.2}}, 'pop': {who: {'text': '-95', 'color': 'red'}}, 'hold': 1.5}
            self.assertAlmostEqual(slapstick.pop_at(line, 5., 8., who, line['pop'][who]), 6.2)
            pop_t = [t for t, n in slapstick.sounds(line, 5., 8.) if n == 'pop']
            self.assertEqual(pop_t, [6.2])
        plain = {'pop': {'Ann': {'text': 'NICE', 'color': 'gold'}}, 'hold': .5}
        self.assertAlmostEqual(slapstick.pop_at(plain, 2., 4., 'Ann', plain['pop']['Ann']), 2.1)
        explicit = {'hit': {'Ann': {'how': 'flat', 'at': 1.2}}, 'pop': {'Ann': {'text': 'POW', 'at': .5}}, 'hold': 1.5}
        self.assertAlmostEqual(slapstick.pop_at(explicit, 2., 5., 'Ann', explicit['pop']['Ann']), 2.5)

    def test_dizzy_stars_move_past_the_crown_when_lying_down(self):
        stand = slapstick.dizzy_center(None, (1., 2., 1.6), 1.)
        self.assertEqual(stand, (1., 2., 2.02))
        for how, size in (('fly', 1.), ('trip', 1.6)):
            fall = slapstick.Fall(0., how, (0., 0.), 0., by=(1., 0.))
            state = fall.state(fall.land + .5, size)
            hp = slapstick.head(state, size)
            c = slapstick.dizzy_center(state, hp, size)
            self.assertGreater(hypot(c[0] - hp[0], c[1] - hp[1]), .25 * size, (how, size))
            self.assertLess(abs(c[2] - hp[2]), .25 * size, (how, size))

    def test_dash_leaves_room_to_turn_and_two_shot_stays_tight_on_fighters(self):
        for beasts in (set(), {'Bob'}):
            f = film([(0., 4., {'who': 'Bob', 'say': 'Take this!', 'shot': 'two', 'on': 'Bob', 'to': 'Ann', 'hold': 1.5,
                                'hit': {'Ann': {'how': 'fly', 'by': 'Bob', 'to': [-3.6, 1.0]}}})],
                     {'Ann': (-1.4, .2, 24), 'Bob': (1.4, .2, -26)})
            f.beasts = beasts
            if 'Bob' in beasts:
                f.players['Bob'].girth, f.players['Bob'].base = .5, 1.2
            at = 2.5
            # Bob turns and runs smoothly without teleporting in a single frame.
            xs = [f.players['Bob'].place(at - .7 + i / 30)[0] for i in range(22)]
            self.assertLess(max(abs(a - b) for a, b in zip(xs, xs[1:])), .35, beasts)
            self.assertLess(f.players['Bob'].place(at)[0], .2, beasts)
            # Two-shot centers on the fighters at the blow (not dragged by far landing or stale midpoint), then pans with flight.
            shot = f.shots[0]
            shot.update(facing=-26., sink=0.)
            _, _, focus_hit, high_hit, _ = f.lens(shot, at + .03)
            _, _, focus_fly, _, _ = f.lens(shot, at + slapstick.HOW['fly'])
            bob_x = f.players['Bob'].place(at + .03)[0]
            mid_x = (-1.4 + bob_x) / 2
            self.assertAlmostEqual(focus_hit[0], mid_x, delta=.35, msg=beasts)
            self.assertLess(high_hit, 4.5, beasts)
            self.assertLess(focus_fly[0], focus_hit[0] - 1.0, beasts)


class ReactionTests(unittest.TestCase):
    def test_a_witness_reacts_to_the_blow_and_not_to_the_line(self):
        for who in ('Ann', ''):
            f = film([(0., 4., {**PUNCH, 'who': who, 'react': {'Cy': {'face': 'shock', 'do': 'recoil'}}})])
            at, *_, look, late = changes(f.players['Cy'], 'shock')
            self.assertTrue(5 <= (at - 2.8) * 30 <= 11, at)
            self.assertEqual(look, 'Ann')      # the one who was hit
            self.assertEqual(late, stage.FACE_LEADS)
        calm = film([(0., 4., {'who': 'Ann', 'say': 'Hi.', 'react': {'Cy': 'shock'}})])
        self.assertLess(changes(calm.players['Cy'], 'shock')[0], .4)      # no blow, so the words are the news

    def test_a_late_blow_still_gets_its_reaction_inside_the_line(self):
        f = film([(0., 2., {'who': 'Ann', 'say': 'Hi.', 'hit': {'Ann': {'how': 'flat', 'at': 1.7}}, 'react': {'Cy': 'shock'}})])
        self.assertTrue(1.7 < changes(f.players['Cy'], 'shock')[0] < 2.)

    def test_the_face_changes_before_the_arms_move(self):
        for pose in ('recoil', 'hands_up'):
            p = person(events=[(1., pose, 'shock', None, stage.FACE_LEADS)])
            before, face, arms = acted(p, .99), acted(p, 1.01), acted(p, 1. + stage.FACE_LEADS + stage.ARRIVE)
            self.assertEqual((before['face'], face['face']), ('neutral', 'shock'))
            self.assertAlmostEqual(acted(p, 1.19)['left'][0], before['left'][0], delta=.01)
            self.assertAlmostEqual(arms['left'][0], stage.POSES[pose]['left'][0], delta=.01)

    def test_a_beat_with_a_new_face_leads_with_the_face(self):
        f = film([(0., 3., {'who': 'Ann', 'say': 'Oh no.', 'beats': [{'at': 1., 'do': 'recoil', 'face': 'shock'}, {'at': 2., 'do': 'brace'}]})])
        self.assertEqual([e[4] for e in f.players['Ann'].events if e[0] in (1., 2.)], [stage.FACE_LEADS, 0.])

    def test_an_interrupted_pose_never_jumps(self):
        p = person(events=[(1., 'cheer', 'happy'), (1.1, 'cower', 'shock', None, .2), (1.2, 'point_up', 'angry'), (3., 'crossed', 'smug')])
        arm = [p.part(t / 240, lambda e: e.get('right', (0,))[0], max(0, sum(e[0] <= t / 240 for e in p.events) - 1), .13) for t in range(900)]
        self.assertLess(max(abs(a - b) for a, b in zip(arm, arm[1:])), 9)      # `spring` sets off at 5% of the way per step, and the longest way is 164 degrees

    def test_the_eyes_are_shut_for_three_frames_while_the_face_changes(self):
        p = person(events=[(1., 'idle', 'shock'), (2., 'idle', 'shock')])
        shut = [i / 100 for i in range(300) if acted(p, i / 100)['shut'] > .99]
        self.assertAlmostEqual(shut[-1] - shut[0], stage.BLINK, delta=.011)
        self.assertTrue(shut[0] < 1. < shut[-1])      # and not when the face stays the same
        self.assertEqual(acted(p, 1.1)['shut'], 0)
        self.assertEqual(p.drawn[3], 0)      # part of the fingerprint, or an old frame would be kept

    def test_a_blow_lands_on_open_eyes(self):
        f = film([(0., 4., {**PUNCH})])
        self.assertEqual(acted(f.players['Ann'], 2.8)['shut'], 0)

    def test_a_laugh_beats_one_arm_and_rocks_the_body(self):
        p = person(events=[(0., 'laugh', 'happy')])
        arm = [acted(p, 2 + i / 100)['right'][0] for i in range(240)]      # a little over four beats
        tops = [i for i in range(1, 239) if arm[i - 1] < arm[i] >= arm[i + 1]]
        self.assertEqual(len(tops), 4)
        self.assertAlmostEqual((tops[-1] - tops[0]) / 300, stage.LAUGH, delta=.01)
        lean = [acted(p, 2 + i / 100)['lean'] for i in range(57)]
        self.assertGreater(max(lean) - min(lean), 10)
        self.assertEqual(stage.validate({'id': 'x', 'mood': 'sitcom', 'place': {'kind': 'office'}, 'cast': {'Ann': [0, 0]}, 'lines': [{'who': 'Ann', 'say': 'Ha.', 'do': 'laugh'}]}), [])


class CutTests(unittest.TestCase):
    def shots(self, line, then=None, end=3.):
        return [(round(s['start'], 2), round(s['end'], 2), s['shot'], s['on']) for s in film([(0., end, line), (end, end + 2, then or {'who': 'Bob', 'say': 'Ha.'})]).shots]

    def test_a_wide_hit_cuts_to_the_floor_after_he_has_landed(self):
        self.assertTrue(.4 <= stage.CUT <= .6)
        for how in ('fly', 'flat', 'trip'):
            self.assertLessEqual(slapstick.HOW[how], stage.CUT)
            line = {**PUNCH, 'hit': {'Ann': {'how': how, 'by': 'Bob'}}}
            self.assertEqual(self.shots(line)[:2], [(0., 2.3, 'two', 'Ann'), (2.3, 3., 'medium', 'Ann')], how)

    def test_the_next_look_at_him_is_the_same_shot(self):
        self.assertEqual(self.shots(PUNCH, {'who': 'Ann', 'say': 'Ow.', 'shot': 'close'}), [(0., 2.3, 'two', 'Ann'), (2.3, 5., 'close', 'Ann')])
        self.assertEqual(self.shots(PUNCH, {'who': 'Ann', 'say': 'Ow.', 'camera': 'snap'}), [(0., 2.3, 'two', 'Ann'), (2.3, 5., 'medium', 'Ann')])

    def test_some_hits_keep_their_shot(self):
        for line in ({**PUNCH, 'camera': 'hold'}, {**PUNCH, 'hold': .7}, {**PUNCH, 'hit': {'Ann': 'launch'}}, {**PUNCH, 'shot': 'medium'},
                     {'who': 'Bob', 'say': 'A long speech.', 'shot': 'two', 'hit': {'Ann': {'how': 'flat', 'at': .3}}}):
            self.assertEqual(len([s for s in self.shots(line) if s[0] < 3.]), 1, line)

    def test_a_snap_comes_half_again_closer_in_five_frames_then_stops(self):
        f = film([(0., 3., {'who': 'Ann', 'say': 'What?', 'camera': 'snap', 'beats': [{'at': 1., 'face': 'shock'}]})], {'Ann': (0, 0)})
        f.shots[0].update(facing=0., sink=0.)
        high = lambda t: f.lens(f.shots[0], t)[3]
        self.assertEqual(high(.2), high(.99))
        self.assertAlmostEqual(high(.99) / high(1. + stage.SNAP), stage.CLOSER, places=5)
        self.assertEqual(high(1. + stage.SNAP), high(2.9))
        self.assertTrue(4 <= stage.SNAP * 30 <= 6)
        far = lambda t: -f.lens(f.shots[0], t)[0][1]
        self.assertAlmostEqual(far(.5) / far(2.), stage.CLOSER, places=5)
        said = lambda shot: ' '.join(stage.validate({'id': 'x', 'mood': 'sitcom', 'place': {'kind': 'office'}, 'cast': {'Ann': [0, 0]}, 'lines': [{'who': 'Ann', 'say': 'What?', 'shot': shot, 'camera': 'snap'}]}))
        self.assertEqual(said('medium'), ''), self.assertIn('needs room', said('close'))
        self.assertIn('needs room', said('tight'))

    def test_rise_and_whip_camera_moves_validate_document_and_move(self):
        import pipeline
        import story as story_mod
        for move in ('rise', 'whip'):
            self.assertIn(move, stage.MOVES)
            self.assertIn(move, story_mod.CAMERAS)
            self.assertIn(move, stage.__doc__)
            self.assertIn(move, story_mod.__doc__)
            self.assertIn(move, pipeline.BRIEFS['film'])
            self.assertEqual(stage.validate(story(camera=move)), [])
        self.assertIn('unknown camera move', ' '.join(stage.validate(story(camera='barrel'))))
        bad_script = {'premise': 'p', 'want': 'w', 'lane': 'brawl', 'lines': [{'who': 'Ann', 'say': 'Hi.', 'camera': 'barrel'}]}
        self.assertIn('unknown camera move', ' '.join(story_mod.check(bad_script)['problems']))
        good_script = {'premise': 'p', 'want': 'w', 'lane': 'brawl', 'lines': [{'who': 'Ann', 'say': 'Hi.', 'camera': 'rise'}, {'who': 'Bob', 'say': 'Yo.', 'camera': 'whip'}]}
        self.assertNotIn('unknown camera move', ' '.join(story_mod.check(good_script)['problems']))
        # Rise starts lower and climbs smoothly onto the normal framing.
        f_rise = film([(0., 2., {'who': 'Ann', 'say': 'Behold.', 'shot': 'medium', 'camera': 'rise'}),
                       (2., 4., {'who': 'Ann', 'say': 'Behold.', 'shot': 'medium', 'camera': 'hold'})], {'Ann': (0, 0)})
        for s in f_rise.shots:
            s.update(facing=0., sink=0.)
        at0, aim0 = f_rise.lens(f_rise.shots[0], 0.)[:2]
        at1, aim1 = f_rise.lens(f_rise.shots[0], stage.RISE_SPAN)[:2]
        at_ref, aim_ref = f_rise.lens(f_rise.shots[1], 3.)[:2]
        self.assertLess(aim0[2], aim1[2] - .5)
        self.assertLess(at0[2], at1[2] - .35)
        zs = [f_rise.lens(f_rise.shots[0], stage.RISE_SPAN * i / 10)[1][2] for i in range(11)]
        self.assertEqual(zs, sorted(zs))
        self.assertAlmostEqual(aim1[2], aim_ref[2], delta=.03)
        # Whip pans horizontally from the previous subject onto the new subject in WHIP seconds.
        f_whip = film([(0., 2., {'who': 'Ann', 'say': 'Wait.', 'shot': 'medium', 'camera': 'hold'}),
                       (2., 4., {'who': 'Bob', 'say': 'Too late.', 'shot': 'medium', 'camera': 'whip'})], {'Ann': (-2., 0), 'Bob': (2., 0)})
        for s in f_whip.shots:
            s.update(facing=0., sink=0.)
        self.assertEqual(f_whip.shots[1].get('from'), 'Ann')
        xs = [f_whip.lens(f_whip.shots[1], 2. + stage.WHIP * i / 10)[1][0] for i in range(11)]
        self.assertEqual(xs, sorted(xs))
        self.assertAlmostEqual(xs[0], -2., delta=.05)
        self.assertAlmostEqual(xs[-1], 2., delta=.05)
        # Standalone whip still sweeps horizontally and lands on target.
        f_solo = film([(0., 2., {'who': 'Bob', 'say': 'Hey!', 'shot': 'medium', 'camera': 'whip'})], {'Bob': (0., 0)})
        f_solo.shots[0].update(facing=0., sink=0.)
        x_start = f_solo.lens(f_solo.shots[0], 0.)[1][0]
        x_end = f_solo.lens(f_solo.shots[0], stage.WHIP)[1][0]
        self.assertGreater(abs(x_end - x_start), 1.3)
        self.assertAlmostEqual(x_end, 0., delta=.05)

    def test_wider_head_turn_tighter_wind_and_billowing_dust_specs(self):
        self.assertTrue(5 <= slapstick.WIND * 30 <= 7)
        p = person('Ann', (0, 0))
        heads = {'Side': (5., 0., 1.58), 'Other': (-5., 0., 1.58)}
        self.assertAlmostEqual(p._aim(('Side',), heads, 0., 0., 0.)[0], 80., delta=.1)
        self.assertAlmostEqual(p._aim(('Other',), heads, 0., 0., 0.)[0], -80., delta=.1)
        self.assertAlmostEqual(p._aim('Side', heads, 0., 0., 0.)[0], 60., delta=.1)
        # Multi-lobe billowing dust cloud and ballistic debris chips.
        self.assertGreaterEqual(len(slapstick.CLOUD_LOBES), 5)
        self.assertGreaterEqual(len(slapstick.DUST_TONES), 2)
        self.assertGreaterEqual(len(slapstick.CHIP_TONES), 2)
        p0 = slapstick.chip_arc(0., 0., 1., 2.)
        p_mid = slapstick.chip_arc(.2, 0., 1., 2.)
        p_end = slapstick.chip_arc(1., 0., 1., 2.)
        self.assertGreater(p_mid[2], p0[2])
        self.assertGreater(p_end[0], p_mid[0])
        self.assertGreaterEqual(p_end[2], .03)


class LooksTests(unittest.TestCase):
    def test_stepped_back_shots_tight_and_scream(self):
        self.assertTrue(1.6 <= stage.SHOTS['close'] <= 1.75)
        self.assertGreater(stage.SHOTS['medium'], stage.SHOTS['close'])
        self.assertLess(stage.SHOTS['tight'], stage.SHOTS['close'])
        self.assertIn('scream', stage.FACES)
        import creatures
        import pipeline
        import story as story_mod
        self.assertIn('scream', creatures.LOOKS)
        self.assertLess(creatures.LOOKS['scream'][2], .2)
        self.assertEqual(creatures.LOOKS['scream'][5], 1.)
        self.assertIn('medium', pipeline.BRIEFS['film'])
        self.assertIn('tight', pipeline.BRIEFS['film'])
        self.assertIn('scream', pipeline.BRIEFS['film'])
        with TemporaryDirectory() as tmp, mock.patch.object(story_mod, 'KIT', Path(tmp)):
            made = story_mod.load(story_mod.create('blank-one', 'Blank One').stem)
            self.assertEqual(made['lines'][0]['shot'], 'medium')
        # Both a person and a non-person creature can scream in a tight shot.
        tale = {'place': {'kind': 'arena'}, 'mood': 'sitcom', 'cast': {'Ann': [0, 0]},
                'creatures': {'Rexy': {'body': 'beast', 'size': 2.5, 'at': [2, 0, 0]}},
                'lines': [{'who': 'Ann', 'say': 'No!', 'face': 'scream', 'shot': 'tight', 'react': {'Rexy': 'scream'}}]}
        self.assertEqual(stage.validate(tale), [])

    def test_softer_light_and_gentler_curve(self):
        import light_kit
        self.assertTrue(26 <= light_kit.KEY_WATTS <= 32)
        (x0, y0), (x1, y1) = light_kit.CURVE
        self.assertEqual((x0, x1), (.25, .72))
        self.assertTrue(.20 <= y0 <= .23)
        self.assertTrue(.74 <= y1 <= .76)
        pts = []
        bg = SimpleNamespace(inputs=[None, SimpleNamespace(default_value=1.)])
        nt = SimpleNamespace(nodes={'Background': bg}, links=mock.MagicMock())
        nt.nodes = mock.MagicMock()
        nt.nodes.__getitem__.side_effect = {'Background': bg}.__getitem__
        curve = SimpleNamespace(points=SimpleNamespace(new=lambda x, y: pts.append((x, y))))
        scene = SimpleNamespace(world=SimpleNamespace(node_tree=nt, probe_resolution=''),
                                view_settings=SimpleNamespace(use_curve_mapping=False, curve_mapping=SimpleNamespace(curves=[None, None, None, curve], update=lambda: None)))
        light_kit.grade(scene)
        self.assertEqual(pts, list(light_kit.CURVE))

    def test_every_room_surface_has_valid_grain_and_mark_uses_world_studs(self):
        import numpy as np
        import sculpt
        for kind in stage.ROOMS:
            self.assertEqual(len(stage.GRAIN[kind]), 3, kind)
            for g in stage.GRAIN[kind]:
                self.assertIn(g, sculpt.SURFACES, (kind, g))
        self.assertIsNone(stage.grain_of((1., 1., 1.), .6, 0., glow=1.))
        self.assertIsNone(stage.grain_of((.5, .5, .5), .2, 0., glow=0.))
        self.assertEqual(stage.grain_of((.5, .5, .5), .5, .5), 'metal')
        self.assertEqual(stage.grain_of((.35, .20, .10), .7, 0.), 'wood')
        self.assertEqual(stage.grain_of((.6, .6, .58), .8, 0.), 'plaster')
        saved = {}

        class Attr:
            def __init__(self, name):
                self.data = SimpleNamespace(foreach_set=lambda k, v: saved.__setitem__(name, np.asarray(v, float)))

        class Attrs(dict):
            def new(self, name, *_):
                self[name] = Attr(name)
                return self[name]

        class Verts:
            def __len__(self):
                return 2

            def foreach_get(self, k, buf):
                buf[:] = verts

        verts = np.array([0., 0., 0., 1., 0., 2.], np.float32)
        me = SimpleNamespace(attributes=Attrs(), vertices=Verts())
        sculpt.mark(SimpleNamespace(data=me), at=(2., 0., 0.), stud=.5)
        self.assertTrue(np.allclose(saved['Spot'], [4., 0., 0., 6., 0., 4.]))
        self.assertTrue(np.allclose(saved['Low'], [1., 0.]))

    def test_back_wall_hangings_fill_every_room_without_overlapping(self):
        for kind in stage.ROOMS:
            for extra in ({}, {'sign': 'NO RUNNING', 'signs': [{'text': 'RULE 1', 'x': -.9, 'z': 1.9}]}):
                place = {'kind': kind, 'seed': 1, **extra}
                items = stage.hangings(place)
                self.assertGreaterEqual(len(items), 11, (kind, extra))
                boxes = [(x - w, x + w, z - h, z + h) for _, x, z, w, h in items]
                for i, (a0, a1, az0, az1) in enumerate(boxes):
                    self.assertGreaterEqual(a0, -1.61, (kind, i))
                    self.assertLessEqual(a1, 3.29, (kind, i))
                    self.assertTrue(1.09 <= az0 and az1 <= 2.87, (kind, i))
                    self.assertFalse(a1 > .45 and a0 < 2.35 and az1 > 1. and az0 < 2.45, (kind, i))      # never covers window
                    for j, (b0, b1, bz0, bz1) in enumerate(boxes[:i]):
                        self.assertTrue(a1 < b0 or a0 > b1 or az1 < bz0 or az0 > bz1, (kind, i, j))
        self.assertNotEqual(stage.hangings({'kind': 'office', 'seed': 1}), stage.hangings({'kind': 'office', 'seed': 2}))

    def test_homely_rooms_build_wood_beams_and_hanging_lamp(self):
        self.assertTrue(set(stage.HOMELY) < set(stage.ROOMS))
        self.assertEqual(set(stage.HOMELY), {'bedroom', 'kitchen', 'diner', 'shop'})

        def built_room(kind):
            boxes, rounds = [], []
            b = SimpleNamespace(
                textured=False,
                box=lambda lo, hi, rgb, *a, **k: (boxes.append((k.get('name', 'Box'), k.get('grain'), k.get('glow', 0.))), SimpleNamespace(location=(0, 0, 0), rotation_euler=(0, 0, 0)))[1],
                round=lambda at, r, h, rgb, *a, **k: (rounds.append((at, k.get('glow', 0.))), SimpleNamespace(rotation_euler=SimpleNamespace(x=0., y=0., z=0.)))[1],
                text=lambda *a, **k: None,
                add=lambda *a, **k: SimpleNamespace(location=(0, 0, 0)),
            )
            class Vec(tuple):
                def __sub__(self, o):
                    return Vec(a - b for a, b in zip(self, o))

            maths = ModuleType('mathutils')
            maths.Vector = Vec
            with mock.patch.dict('sys.modules', mathutils=maths):
                stage.room(b, {'kind': kind, 'seed': 1}, 1.)
            return boxes, rounds, b.textured

        homely_boxes, homely_rounds, after_h = built_room('diner')
        office_boxes, _, after_o = built_room('office')
        self.assertFalse(after_h or after_o)      # room turns textured back off when done
        self.assertIn(('Ceiling', 'wood', 0.), homely_boxes)
        self.assertGreaterEqual(sum(1 for n, g, _ in homely_boxes if n == 'Beam' and g == 'wood'), 4)
        self.assertTrue(any(glow > 1. and at[2] > 2.3 for at, glow in homely_rounds))
        self.assertIn(('Ceiling', 'tile', 0.), office_boxes)
        self.assertEqual(sum(1 for n, _, _ in office_boxes if n == 'Beam'), 0)

    def test_set_maps_relief_toggles_polyhaven_hash_and_plain_crowd(self):
        from PIL import Image
        import sculpt
        import world_gen
        import worlds
        # Validate place.maps and place.relief options.
        self.assertEqual(stage.validate({**story(), 'place': {'kind': 'office', 'maps': False, 'relief': False}}), [])
        self.assertIn('place.maps is true or false', ' '.join(stage.validate({**story(), 'place': {'kind': 'office', 'maps': 'on'}})))
        self.assertIn('place.relief is true or false', ' '.join(stage.validate({**story(), 'place': {'kind': 'office', 'relief': 2}})))
        # Polyhaven set map change updates picture_hash when maps are on, and not when place.maps is off.
        with TemporaryDirectory() as tmp:
            sdir, pdir = Path(tmp) / 'surfaces', Path(tmp) / 'polyhaven'
            sdir.mkdir(), pdir.mkdir()
            plaster_nor = pdir / 'plaster_nor_gl.jpg'
            plaster_h = sdir / 'plaster_height.png'
            Image.new('RGB', (16, 16), (128, 128, 255)).save(plaster_nor)
            Image.new('L', (16, 16), 120).save(plaster_h)
            room_on = {**story(), 'cast': {}, 'place': {'kind': 'office', 'maps': True, 'relief': True}}
            room_no_rel = {**story(), 'cast': {}, 'place': {'kind': 'office', 'maps': True, 'relief': False}}
            room_off = {**story(), 'cast': {}, 'place': {'kind': 'office', 'maps': False, 'relief': False}}
            with mock.patch.object(sculpt, 'SURFACE_DIR', sdir), mock.patch.object(sculpt, 'POLYHAVEN_DIR', pdir):
                a_on, a_nr, a_off = stage.picture_hash(room_on), stage.picture_hash(room_no_rel), stage.picture_hash(room_off)
                Image.new('L', (16, 16), 240).save(plaster_h)
                self.assertNotEqual(a_on, stage.picture_hash(room_on))      # height change updates relief hash
                self.assertEqual(a_nr, stage.picture_hash(room_no_rel))     # relief off ignores height map
                self.assertEqual(a_off, stage.picture_hash(room_off))       # maps off ignores set maps
                Image.new('RGB', (16, 16), (150, 128, 255)).save(plaster_nor)
                self.assertNotEqual(a_nr, stage.picture_hash(room_no_rel))  # normal map change updates mapped hash
                self.assertEqual(a_off, stage.picture_hash(room_off))       # maps off still unchanged
                # Polyhaven maps are found for sets when present and fall back cleanly when missing.
                self.assertIn('normal', sculpt.surface_maps('plaster', for_set=True, surface_dir=sdir, polyhaven_dir=pdir))
                self.assertEqual(sculpt.surface_maps('plaster', for_set=True, surface_dir=Path(tmp) / 'none', polyhaven_dir=Path(tmp) / 'none'), {})
                self.assertFalse(sculpt.apply_set_pbr(None, None, 'plaster', (.5, .5, .5), maps=False))
        # Set surface relief is only enabled on large flat surfaces in world_gen.
        self.assertTrue(all(world_gen.SET_SURFACE[k][1] for k in ('road', 'concrete', 'brick', 'masonry', 'wall')))
        self.assertTrue(all(not world_gen.SET_SURFACE[k][1] for k in ('kerb', 'wood', 'rock')))
        # Film._crowd builds crowd figures with plain=True.
        film = stage.Film.__new__(stage.Film)
        film.story, film.inside, film.scene = {**story(), 'place': {'kind': 'open', 'crowd': ['fan']}}, False, None
        film.world = mock.MagicMock(spec=['coll'])
        film._ground, film._seen = (lambda x, y, high=0: 0.), (lambda x, y, z: True)
        body = mock.MagicMock(girth=.31, **{'size.return_value': 1.})
        with mock.patch.object(stage, 'bpy', mock.MagicMock()), mock.patch.object(stage.creatures, 'make', return_value=body) as mk, \
                mock.patch.dict('sys.modules', sculpt=mock.MagicMock()):
            film._crowd(film.story['place'])
        self.assertTrue(mk.call_args.kwargs.get('plain'))
        # Room Builder passes relief=True for walls/floors and relief=False for beams/small props.
        calls = []
        b = stage.Builder.__new__(stage.Builder)
        b.coll, b.textured, b.use_maps, b.use_relief = mock.MagicMock(), True, True, True
        bpy = mock.MagicMock()
        bpy.data.meshes.new.return_value = SimpleNamespace(from_pydata=lambda *a: None, materials=[])
        with mock.patch.object(stage, 'bpy', bpy), mock.patch.object(sculpt, 'mark'), \
                mock.patch.object(sculpt, 'surface', side_effect=lambda *a, **k: (calls.append((k.get('maps'), k.get('relief'), k.get('for_set'))), 'm')[1]):
            b.box((-3.4, -13, -.12), (3.4, 2.9, 0), (.3, .3, .3), 0, .5, grain='wood')       # floor -> relief True
            b.box((-3.4, .1, 2.93), (3.4, .28, 3.1), (.3, .2, .1), .015, .8, grain='wood')   # narrow beam -> relief False
        self.assertEqual(calls, [(True, True, True), (True, False, True)])
        self.assertEqual(worlds.Realm.mat.__name__, 'mat')


if __name__ == '__main__':
    unittest.main()

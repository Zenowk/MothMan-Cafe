from math import atan2, hypot
from pathlib import Path
import random
import sys
from types import SimpleNamespace
import unittest
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))

import stage
import world_gen
import worlds

KEEP = (-15, -32, 15, 33)


class WorldPlanTests(unittest.TestCase):
    def test_seed_repeats_and_varies(self):
        a, b, c = (world_gen.plan(s, 'suburb', KEEP)['items'] for s in (7, 7, 8))
        self.assertEqual(a, b)
        self.assertNotEqual(a, c)

    def test_hero_area_stays_empty_unless_dressed(self):
        for place in world_gen.PLACES:
            with self.subTest(place=place):
                items = world_gen.plan(3, place, KEEP)['items']
                self.assertFalse([i for i in items if world_gen.overlaps(KEEP, i['x'], i['y'], 0)])
        dressed = world_gen.plan(3, 'suburb', KEEP, dress=[(12.5, 1), (-12.5, -1)])['items']
        inside = {i['kind'] for i in dressed if world_gen.overlaps(KEEP, i['x'], i['y'], 0)}
        self.assertIn('mailbox', inside)
        self.assertNotIn('house', inside)

    def test_street_continues_both_ways_and_looks_lived_in(self):
        for place in world_gen.PLACES:
            with self.subTest(place=place):
                items = world_gen.plan(5, place, KEEP)['items']
                homes = [i for i in items if i['kind'] in ('house', 'shop', 'block')]
                self.assertLess(min(i['y'] for i in homes), KEEP[1] - 60)
                self.assertGreater(max(i['y'] for i in homes), KEEP[3] + 60)
                self.assertGreaterEqual(len({i['kind'] for i in items} - {'house', 'shop', 'block', 'tree', 'lamp'}), 6)

    def test_buildings_stand_clear_of_the_road_even_on_the_bend(self):
        plan = world_gen.plan(9, 'suburb', KEEP)
        for i in plan['items']:
            if i['kind'] in ('house', 'tree', 'bin'):
                nearest = min(((i['x'] - plan['road'].x(y)) ** 2 + (i['y'] - y) ** 2) ** .5 for y in range(-215, 216))
                self.assertGreater(nearest, 2.8, i)

    def test_unknown_place(self):
        with self.assertRaises(ValueError):
            world_gen.plan(1, 'moon', None)

    def test_bigger_moon_and_low_cloud_towers(self):
        _, moon = world_gen.TIMES['night']['disk']
        self.assertTrue(.045 <= moon <= .065, moon)
        spots = world_gen.cloud_spots(random.Random(4))
        self.assertEqual(spots, world_gen.cloud_spots(random.Random(4)))
        towers = [s for s in spots if s[5][2] > 2.5]
        high = [s for s in spots if s[5][2] <= 1.3]
        self.assertGreaterEqual(len(towers), len(spots) // 4)
        self.assertGreater(len(high), len(towers))
        self.assertTrue(all(s[3] < 75 for s in towers))
        self.assertTrue(all(s[3] >= 85 for s in high))

    def test_day_lighting_and_sky_stay_balanced(self):
        import light_kit
        self.assertLess(light_kit.MOODS['day']['exposure'], 0.)
        self.assertLessEqual(world_gen.TIMES['day']['key'][2], 2.7)
        self.assertLessEqual(max(world_gen.TIMES['day']['lit']), 1.15)

    def test_arena_village_and_academy_use_textured_surfaces_and_ridged_peaks(self):
        for kind, want_surfs in (('arena', {'concrete', 'stone', 'wood', 'cloth', 'brick'}),
                                 ('village', {'stone', 'plaster', 'wood', 'brick', 'cloth'}),
                                 ('academy', {'concrete', 'stone', 'plaster', 'brick', 'wood'})):
            r = worlds.Realm.__new__(worlds.Realm)
            r.kind, r.words, r.crowd, r.live, r.rng = kind, None, ['x'], [], random.Random(2)
            r.look = dict(world_gen.TIMES['day'])
            seen = set()

            def record(key):
                if isinstance(key, tuple) and len(key) >= 6 and key[5]:
                    seen.add(key[5][0] if isinstance(key[5], tuple) else key[5])

            for name in ('put', 'write', '_ground', '_hills', '_peaks'):
                setattr(r, name, mock.MagicMock())
            with mock.patch.object(world_gen.Mesh, 'span', lambda self, a, b, k: record(k)), \
                    mock.patch.object(world_gen.Mesh, 'poly', lambda self, v, f, k, *a, **kw: record(k)), \
                    mock.patch.object(world_gen.Mesh, 'tube', lambda self, a, b, r0, r1, k, *ar, **kw: record(k)), \
                    mock.patch.object(world_gen.Mesh, 'blob', lambda self, c, rad, k, *ar, **kw: record(k)), \
                    mock.patch.object(world_gen.Mesh, 'bake'):
                getattr(r, '_' + kind)()
            self.assertTrue(want_surfs <= seen, (kind, want_surfs - seen))
        # _peaks builds multi-ridge massifs with textured rock and snow, not bare single cones.
        r = worlds.Realm.__new__(worlds.Realm)
        r.rng, r.put = random.Random(1), mock.MagicMock()
        polys = []
        with mock.patch.object(world_gen.Mesh, 'poly', lambda self, v, f, k, *a, **kw: polys.append((len(f), k))):
            r._peaks((.3, .4, .5), (.9, .9, 1.), 200, 4, 60)
        self.assertGreater(len(polys), 12)      # 4 main massifs (3 tiers each) + shoulder sub-peaks
        surfs = {k[5][0] for _, k in polys if isinstance(k, tuple) and len(k) >= 6 and isinstance(k[5], tuple)}
        self.assertEqual(surfs, {'rock', 'plaster'})


STORY = {'cast': {'Ann': [0, 0, 0], 'Bob': [1.5, .5, 0]}, 'creatures': {'Big': {'body': 'brute', 'size': 4, 'at': [-2.5, 2.5, 0]}},
         'lines': [{'move': {'Bob': [2, 6, 0]}}, {'hit': {'Ann': {'how': 'fly', 'by': 'Big'}}}, {'appear': {'Ann': [3, 1, 0]}}]}
MARKS = [(0, 0), (1.5, .5), (-2.5, 2.5), (2, 6), (3, 1), (1.75, 3.25)]      # the last is half way along the walk


def built(kind):
    """The boxes, prisms and stands of a real set, with the round shapes left out because they need Blender's maths."""
    r = worlds.Realm.__new__(worlds.Realm)
    r.kind, r.words, r.crowd, r.live, r.rng, boxes = kind, None, ['x'], [], random.Random(1), []
    for name in ('put', 'write', '_ground', '_hills', '_peaks'):
        setattr(r, name, mock.MagicMock())

    def span(self, a, b, key):
        boxes.append((*a, *b))
    with mock.patch.object(world_gen.Mesh, 'span', span), mock.patch.object(world_gen.Mesh, 'tube'), mock.patch.object(world_gen.Mesh, 'blob'), \
            mock.patch.object(world_gen.Mesh, 'bake'):
        getattr(r, '_' + kind)()
    return r, boxes


class CrowdTests(unittest.TestCase):
    def clear(self, got, used, wide=.31):
        self.assertTrue(got)
        self.assertEqual(len(got), len({q[:2] for q in got}), 'two people in one place')
        for x, y, *_ in got:
            self.assertFalse(worlds.touches(x, y, used, wide), (x, y))
            self.assertFalse(worlds.hides(x, y, used, wide), (x, y))
            self.assertGreater(min(hypot(x - a, y - b) for a, b in MARKS), .31 + wide + worlds.GAP - .01)

    def test_the_floor_the_story_uses_holds_every_mark_walk_and_fall(self):
        used = worlds.floor_used(STORY)
        for x, y in MARKS:
            self.assertTrue(worlds.touches(x, y, used), (x, y))
        self.assertFalse(worlds.touches(-6, 9, used))
        far = {'cast': {'Ann': [0, 0, 0]}, 'lines': [{'hit': {'Ann': {'how': 'fly', 'to': [-5, 6]}}}, {'put': {'mug': [5, 8, 0]}}],
               'props': [{'name': 'cone', 'kind': 'cone', 'at': [5, 5, 0]}], 'extras': [['NPC', -5, 10, 0]]}
        for x, y in ((-5, 6), (-2.5, 3), (5, 8), (5, 5), (-5, 10)):
            self.assertTrue(worlds.touches(x, y, worlds.floor_used(far)), (x, y))
        self.assertTrue(worlds.hides(0, 3, [(0, 6, 0, 6, .3, True)]))      # between an actor and the lens
        self.assertFalse(worlds.hides(0, 8, [(0, 6, 0, 6, .3, True)]))

    def test_nobody_on_the_obstacle_course_stands_over_lava(self):
        boxes = built('obby')[1]
        for used in (worlds.floor_used(STORY), worlds.floor_used({'cast': {'Ann': [0, 0, 0]}})):
            got = worlds.crowd_places('obby', used)
            self.clear(got, used)
            self.assertGreater(len(got), 10)
            for x, y, z, _ in got:
                for dx, dy in ((0, 0), (.3, 0), (-.3, 0), (0, .3), (0, -.3)):      # the pads as they are really built
                    self.assertTrue(any(a[0] <= x + dx <= a[3] and a[1] <= y + dy <= a[4] and abs(a[5] - z) < .02 for a in boxes), (x, y, z))
                self.assertFalse(any(a[0] <= x <= a[3] and a[1] <= y <= a[4] and z + .1 < a[2] < z + 1.8 for a in boxes), 'a pad overhead')
                self.assertGreater(hypot(x, y - 8.6), 2.4 + .31, 'the bar sweeps here')
        self.assertIsNone(worlds.obby_top(6.5, 3))
        self.assertEqual(worlds.obby_top(0, 19), 2.2)

    def test_the_arena_crowd_fills_every_stand(self):
        realm = built('arena')[0]
        self.assertGreater(len(realm.seats), 200)
        for seed in range(8):
            used = worlds.floor_used(STORY)
            got = worlds.crowd_places('arena', used, seed, realm.seats)
            self.clear(got, used)
            self.assertEqual(len(got), worlds.SEATED)
            self.assertTrue({q[:3] for q in got} <= set(realm.seats))
            stands = [round(atan2(x, y) / .42) for x, y, *_ in got]
            self.assertTrue(all(stands.count(k) >= 8 for k in range(-3, 4)), stands)
            self.assertEqual(len({z for _, _, z, _ in got}), 6)      # every row
        self.assertEqual(worlds.crowd_places('arena', [], 1, []), [])

    def test_people_on_a_street_keep_off_houses_cars_and_the_walkers(self):
        size = {'house': 4., 'shop': 4.5, 'block': 5., 'car': 2., 'tree': 1.}
        for place in stage.STREETS:
            solid = [(i['x'], i['y'], size.get(i['kind'], .5)) for i in world_gen.plan(3, place, (-3, -4, 3, 6))['items'] if i['kind'] not in ('path', 'drive', 'side_street')]

            def ground(x, y):
                return 3. if any(hypot(x - a, y - b) < r for a, b, r in solid) else .12 if abs(x) > 2.8 else 0.
            used = worlds.floor_used(STORY)
            got = worlds.crowd_places(place, used, 3, None, ground, lane=3.36)
            self.clear(got, used)
            for x, y, z, _ in got:
                self.assertEqual(z, ground(x, y))
                self.assertTrue(y < 6 or abs(abs(x) - 3.36) > .6, (x, y))

    def test_open_ground_needs_floor_under_it_and_no_wall_in_front(self):
        used = worlds.floor_used(STORY)
        for wide in (.31, 1.1):
            got = worlds.crowd_places('open', used, 1, None, lambda x, y: 0. if x < 5 else None, lambda x, y, z: x > -4, wide)
            self.clear(got, used, wide)
            self.assertTrue(all(-4 < x < 5 - .5 for x, *_ in got))      # a ray that meets nothing is not ground
            self.assertTrue(all(hypot(p[0] - q[0], p[1] - q[1]) >= max(1.5, 2.6 * wide) for i, p in enumerate(got) for q in got[:i]))
        for floor in (None, lambda x, y: None, lambda x, y: -5., lambda x, y: 9.4):      # nothing, nothing, a cliff, the top of a wall
            self.assertEqual(worlds.crowd_places('dungeon', used, 1, None, floor), [])

    def test_a_room_takes_a_crowd_only_with_places(self):
        def flaws(crowd, kind='office'):
            return ' '.join(worlds.crowd_misplaced(dict(STORY, place={'kind': kind, 'crowd': crowd}), stage.ROOMS))
        for kind in stage.ROOMS:
            self.assertIn('Give each one a place', flaws(['fan'], kind))
            self.assertIn('Give each one a place', flaws({'designs': ['fan'], 'at': []}, kind))
        self.assertEqual(flaws([]), '')
        self.assertEqual(flaws({'designs': ['fan'], 'at': [[-2.8, -2.5, 90]]}), '')
        self.assertIn('behind a wall', flaws({'designs': ['fan'], 'at': [[0, 4, 0]]}))
        self.assertIn('where the cast', flaws({'designs': ['fan'], 'at': [[0, .4, 0]]}))
        self.assertIn('over lava', flaws({'designs': ['fan'], 'at': [[6.5, 3, 0]]}, 'obby'))
        self.assertIn('list of places', flaws({'designs': ['fan'], 'at': 'by the door'}))
        self.assertEqual(worlds.crowd_places('office', worlds.floor_used(STORY)), [])
        story = dict(STORY, place={'kind': 'office', 'crowd': ['fan']}, mood='sitcom')
        self.assertIn('Give each one a place', ' '.join(stage.validate(story)))

    def test_every_crowd_moves_and_streets_are_not_left_out(self):
        for cheering in (True, False):
            seen = [worlds.crowd_motion(t / 10, 1.3, cheering) for t in range(80)]
            self.assertGreater(max(s[0] for s in seen), .08)
            self.assertGreater(max(s[1] for s in seen) - min(s[1] for s in seen), 2)
            self.assertTrue(all(0 <= s[0] <= .2 for s in seen))
        self.assertNotEqual(worlds.crowd_motion(1., 0.), worlds.crowd_motion(1., 3.))
        film, made = stage.Film.__new__(stage.Film), []
        film.story, film.inside, film.scene = dict(STORY, place={'kind': 'town', 'crowd': ['fan']}), False, None
        film.world = mock.MagicMock(spec=['coll', 'verge'], verge=3.72)      # a street has no list of moving things of its own
        film._ground, film._seen = (lambda x, y, high=0: .12), (lambda x, y, z: True)

        def new(name, me):
            made.append(SimpleNamespace(name=name, location=None, rotation_euler=None, scale=None))
            return made[-1]
        bpy = mock.MagicMock()
        bpy.data.objects.new = new
        body = mock.MagicMock(girth=.31, **{'size.return_value': 1.})
        with mock.patch.object(stage, 'bpy', bpy), mock.patch.object(stage.creatures, 'make', return_value=body), mock.patch.dict('sys.modules', sculpt=mock.MagicMock()):
            film._crowd(film.story['place'])
        self.assertEqual(len(film.folk), len(made))
        self.assertGreater(len(made), 5)
        turns = []
        for t in (0., 1.):
            for ob, live in zip(made, film.folk):
                ob.location = SimpleNamespace(z=0.)
                live(t)
            turns.append([ob.rotation_euler for ob in made])
        self.assertTrue(all(a != b for a, b in zip(*turns)))


if __name__ == '__main__':
    unittest.main()

from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))

import world_gen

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


if __name__ == '__main__':
    unittest.main()

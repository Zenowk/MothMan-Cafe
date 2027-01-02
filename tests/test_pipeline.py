"""The story file, its checks, its sound plan and the nine-stage line. Blender is never started here."""
import json
from pathlib import Path
import re
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest import mock

import numpy as np

import daily_loop
import light_kit
import pipeline
import review_studio
import scene_gate
import stage
import stories
import story
import story_sound


def good_story(slug='lift-test'):
    """Fourteen lines, each with its own words, something new most of the time, and three turns."""
    topics = ['penguin auditor wearing badge', 'elevator charging rent monthly', 'basement full of managers', 'moon landed on parking garage',
              'grandmother leading resistance choir', 'volcano wants refund receipt', 'invisible horse failed inspection', 'lighthouse swallowed our accountant',
              'thunder apologised through speakers', 'seventeen clones demand lunch', 'mayor became small trumpet', 'ocean signed employment contract',
              'gravity resigned this morning', 'penguin owned everything already']
    lines = []
    for i, text in enumerate(topics):
        lines.append({'who': 'Nora' if i % 2 else 'Finn', 'say': f'{text} so nobody breathe near number {i} button please thanks okay listen',
                      'see': text, 'new': text, 'face': 'shock', 'do': 'talk', 'shot': 'close' if i % 2 else 'two',
                      'turn': i in (4, 8, 13), 'plant': i in (2, 12), 'laugh': i % 3 == 0, 'react': {'Finn' if i % 2 else 'Nora': 'shock'}})
    return {'id': slug, 'title': 'Lift-Test', 'lane': 'containment', 'premise': 'A lift charges rent and someone has to pay it.', 'want': 'Get home.', 'plant': 'The penguin badge.',
            'runner_up': 'A vampire runs a blood drive.', 'ladder': topics[:7], 'place': {'kind': 'office', 'time': 'night', 'seed': 1}, 'mood': 'sitcom',
            'cast': {'Nora': [0, 0, 0], 'Finn': [1, 0, 0]}, 'lines': lines}


class Bench(unittest.TestCase):
    """Every path points at a temporary folder, so no private story is read or written."""
    def setUp(self):
        self.tmp = TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        root = Path(self.tmp.name)
        for target, name, value in ((story, 'ROOT', root), (story, 'KIT', root / 'kit'), (story, 'READS', root / 'reads'),
                                    (pipeline, 'ROOT', root), (pipeline, 'RUNS', root / 'runs'), (stage, 'ROOT', root), (stage, 'OUT', root / 'stage')):
            p = mock.patch.object(target, name, value)
            p.start()
            self.addCleanup(p.stop)
        self.root = root

    def write(self, data):
        story.KIT.mkdir(parents=True, exist_ok=True)
        story.path(data['id']).write_text(json.dumps(data), encoding='utf-8')
        return data


class StoryTests(Bench):
    def test_a_full_minute_passes(self):
        got = story.check(good_story())
        self.assertEqual(got['problems'], [])

    def test_a_script_that_runs_out_of_ideas_fails(self):
        data = good_story()
        for line in data['lines'][7:]:
            line['new'], line['say'] = '', data['lines'][2]['say']
        problems = ' '.join(story.check(data)['problems'])
        self.assertIn('Nothing new between', problems)

    def test_the_small_thing_is_shown_early_and_used_late(self):
        for where in ((), (2,), (12,), (9, 12), (1, 3)):
            data = good_story()
            for i, line in enumerate(data['lines']):
                line['plant'] = i in where
            self.assertIn('decides the end', ' '.join(story.check(data)['problems']), where)

    def test_comedy_action_plays_a_stretch_without_words(self):
        data = good_story()
        for lane, asked in (('brawl', True), ('worlds', True), ('containment', False)):      # talking lanes may keep talking
            self.assertEqual('without words' in ' '.join(story.check({**data, 'lane': lane})['problems']), asked, lane)
        data['lines'][9]['hold'] = 1.
        data['lines'][10:10] = [{'who': '', 'say': '', 'see': 'It falls.', 'hold': 1.5}, {'who': '', 'say': '', 'see': 'It lands.', 'hold': 2.}]
        self.assertAlmostEqual(story.wordless(story.timed(data)), 4.5)
        self.assertNotIn('without words', ' '.join(story.check({**data, 'lane': 'brawl'})['problems']))
        times = [0.]
        for start, end, _ in story.timed(data):
            times.append(times[-1] + (end - start) * .9)      # recorded voices keep their own clock
        self.assertAlmostEqual(story.wordless(story.timed(data, {'times': times})), 1 + 3.5 * .9)

    def test_readers_never_see_ahead(self):
        data = self.write(good_story())
        first = story.slices(data)[0]
        self.assertNotIn('gravity', json.dumps(first))

    def test_names_cannot_leave_the_folder(self):
        for bad in ('../x', 'A b', '', 'x/y'):
            with self.assertRaises(ValueError):
                story.path(bad)


class SoundTests(Bench):
    def test_turns_silence_the_music_and_sounds_land_on_their_line(self):
        data = good_story()
        data['lines'][3]['sound'] = [{'name': 'boom', 'at': .5}]
        data['lines'][5]['mood'] = 'alarm'
        data['lines'][6]['move'] = {'Nora': [2, 0, 0]}
        rows = story.timed(data)
        plan = story_sound.cues(data, rows)
        self.assertIn((rows[3][0] + .5, 'boom', 0.), plan)
        self.assertTrue(any(n == 'alarm' for _, n, _ in plan))
        steps = [t for t, n, _ in plan if n == 'step']
        self.assertGreater(len(steps), 4)
        self.assertGreaterEqual(min(steps), rows[6][0])
        self.assertEqual(len(story_sound.rests(rows)), 3)

    def test_every_sound_is_finite_and_audible(self):
        rng = np.random.default_rng(1)
        for name, (make, _) in story_sound.SOUNDS.items():
            x = np.asarray(make(rng))
            self.assertTrue(np.isfinite(x).all() and np.abs(x).max() > .05, name)

    def test_cue_levels_and_layered_impacts(self):
        from scipy import signal
        db = {name: level for name, (_, level) in story_sound.SOUNDS.items()}
        for hero in ('boom', 'punch', 'thud', 'bonk'):
            self.assertGreaterEqual(db[hero], -13, hero)
            self.assertGreaterEqual(db[hero] - db['whoosh'], 5, hero)
            self.assertGreaterEqual(db[hero] - db['step'], 14, hero)
        self.assertGreaterEqual(db['sting'], -16)

        def band_share(x, lo, hi):
            sos = signal.butter(2, (lo, hi), btype='bandpass', fs=story_sound.RATE, output='sos')
            y = signal.sosfilt(sos, x)
            return float(np.sqrt(np.mean(y * y)) / (np.sqrt(np.mean(x * x)) + 1e-9))

        rng = np.random.default_rng(7)
        for name in ('punch', 'boom', 'sting'):
            x = np.asarray(story_sound.SOUNDS[name][0](rng), np.float32)
            self.assertGreater(band_share(x, 1200, 8000), .15, name)
            self.assertGreater(band_share(x, 25, 120), .25, name)
        whoosh = np.asarray(story_sound.SOUNDS['whoosh'][0](rng), np.float32)
        self.assertGreater(band_share(whoosh, 25, 120), .05)
        self.assertGreater(band_share(whoosh, 120, 1200), .40)

    def test_pre_punchline_and_pre_impact_silence_drops(self):
        data = good_story()
        data['lines'][5]['hit'] = {'Nora': {'how': 'flat', 'by': 'Finn', 'at': .6}}
        rows = story.timed(data)
        found = story_sound.drops(data, rows)
        laugh_starts = [start for start, _, line in rows if line.get('laugh') and not line.get('turn') and start > 1]
        self.assertGreaterEqual(len(laugh_starts), 3)
        for start in laugh_starts:
            self.assertTrue(any(abs(a - (start - .30)) < .02 and b > start and g == 0. for a, b, g in found), start)
        hit_at = rows[5][0] + .6
        self.assertTrue(any(abs(a - (hit_at - .16)) < .02 and abs(b - hit_at) < .02 and g <= .03 for a, b, g in found))
        spec = story_sound.spec(data, rows)
        self.assertEqual(len(spec.cuts), len(story_sound.rests(rows)) + len(found))
        self.assertTrue(all(g <= .02 for _, _, g in story_sound.rests(rows)))
        before = story_sound.mark(data, None)
        data['lines'][3]['laugh'] = False
        self.assertNotEqual(before, story_sound.mark(data, None))
        # Room bed drops to zero during a hard pre-punchline cut when no SFX overlaps.
        quiet_story = {'id': 'drop-bed', 'mood': 'sitcom', 'cast': {'Nora': [0, 0, 0]},
                       'lines': [{'who': 'Nora', 'say': 'setup line one two three', 'hold': .4},
                                 {'who': 'Nora', 'say': 'punchline lands now', 'laugh': True}]}
        qrows = story.timed(quiet_story)
        qspec = story_sound.spec(quiet_story, qrows)
        bus = np.zeros((round((qrows[-1][1] + .5) * story_sound.RATE), 2), np.float32)
        qspec.foley(bus, np.random.default_rng(3))
        drop_a, drop_b, _ = story_sound.drops(quiet_story, qrows)[0]
        sl = bus[round((drop_a + .02) * story_sound.RATE):round((drop_b - .02) * story_sound.RATE)]
        self.assertAlmostEqual(float(np.max(np.abs(sl))), 0., places=6)

    def test_unknown_directions_are_named(self):
        data = good_story()
        data['lines'][0].update(sound='kazoo', do='levitate')
        problems = ' '.join(stage.validate(data))
        self.assertIn('kazoo', problems)
        self.assertIn('levitate', problems)
        self.assertEqual(stage.validate(good_story()), [])

    def test_a_night_mood_under_a_day_sky_is_named(self):
        data = good_story()
        data['place'], data['mood'] = {'kind': 'suburb', 'time': 'day', 'seed': 1}, 'day'
        for line in data['lines']:
            line.pop('mood', None)
        self.assertEqual(stage.validate(data), [])
        data['lines'][1]['mood'] = 'night'
        self.assertIn('line 1: mood night under a day sky', ' '.join(stage.validate(data)))


class StageTests(unittest.TestCase):
    def test_people_walk_the_way_they_face(self):
        path = stage.Player._curve((3, 0), (0, 1), -80, -30)
        self.assertAlmostEqual(path[-1][1], 0)
        self.assertAlmostEqual(path[-1][2], 1)
        for a, b in zip(path, path[1:]):
            moved = np.array([b[1] - a[1], b[2] - a[2]])
            faced = np.array([np.sin(np.radians(b[3])), -np.cos(np.radians(b[3]))])
            self.assertGreater(moved @ faced / np.linalg.norm(moved), .98)

    def test_walks_never_outrun_a_jog(self):
        for far in (.5, 2, 6):
            self.assertLessEqual(far / stage.walk_time(.3, far), 2.11)

    def test_face_light_is_judged_against_the_wall_and_not_the_shirt(self):
        from PIL import Image, ImageDraw
        im = Image.new('RGB', (200, 300), (70, 74, 80))
        d = ImageDraw.Draw(im)
        d.rectangle((0, 170, 200, 300), fill=(240, 205, 165))
        d.ellipse((60, 80, 140, 170), fill=(240, 205, 165))
        box = (.3, .27, .7, .57)
        self.assertEqual(light_kit.problems(light_kit.measure(im, box)), [])
        d.rectangle((0, 0, 200, 300), fill=(240, 205, 165))
        self.assertIn('melts', ' '.join(light_kit.problems(light_kit.measure(im, box))))


class Scale:
    """Stands in for Blender's vector."""
    x = y = z = 1.

    def __mul__(self, k):
        return Scale()


class LineTests(Bench):
    def read_all(self, slug, data, reader, clear=5, rule='early', plant='yes', callback='yes', broke='none', close=True):
        parts = story.slices(data)
        for i in range(len(parts)):
            last = dict(clear=clear, retell='A lift wants rent and the man inside has to pay it.') if i == len(parts) - 1 else {}
            story.read(slug, reader, stay=5, learned='a thing', expect='more', **last)
        if close:
            story.read(slug, reader, rule=rule, plant=plant, callback=callback, broke=broke)

    def test_a_confusing_story_fails_even_when_people_stay(self):
        self.start()
        data = self.write(good_story())
        self.read_all('lift-test', data, 'R1', clear=4), self.read_all('lift-test', data, 'R2', clear=2)
        result = story.verdict('lift-test')
        self.assertFalse(result['ok'])
        self.assertIn('Confusing', result['problems'][0])

    def test_verdict_gates_reference_story_rules_in_reader_checks(self):
        self.start()
        data = self.write(good_story())
        # Waiting on closing check keeps the story unread rather than passing.
        self.read_all('lift-test', data, 'R1', close=False), self.read_all('lift-test', data, 'R2', close=False)
        waiting = story.verdict('lift-test')
        self.assertEqual(waiting['state'], 'unread')
        self.assertIn('closing check', waiting['problems'][0])

        # Each core reference rule failure fails verdict() and is named in problems and repair_note().
        cases = (
            ({'rule': 'no'}, 'World rule was not clear early', 'world rule in the opening'),
            ({'rule': 'late'}, 'World rule was not clear early', 'world rule in the opening'),
            ({'plant': 'no'}, 'Early plant did not pay off', 'plant the small thing'),
            ({'callback': 'no'}, 'Ending missed the opening callback', 'opening rule or picture'),
            ({'broke': 'Lift opened for free'}, 'Broken rule: R2: Lift opened for free', 'broken rule'),
        )
        for idx, (bad, problem_text, note_text) in enumerate(cases):
            slug = f'rule-case-{idx}'
            case_data = self.write(good_story(slug))
            self.read_all(slug, case_data, 'R1')
            self.read_all(slug, case_data, 'R2', **bad)
            result = story.verdict(slug)
            self.assertFalse(result['ok'], bad)
            self.assertEqual(result['state'], 'repair', bad)
            self.assertIn(problem_text, ' '.join(result['problems']), bad)
            self.assertIn(note_text, story.repair_note(result), bad)

        # Passes when both readers confirm all four rules (including "Nothing." for broke).
        ok_data = self.write(good_story('rule-pass'))
        self.read_all('rule-pass', ok_data, 'R1', broke='none')
        self.read_all('rule-pass', ok_data, 'R2', broke='Nothing.')
        passed = story.verdict('rule-pass')
        self.assertTrue(passed['ok'], passed)
        self.assertEqual(passed['state'], 'passed')
        self.assertEqual(passed['problems'], [])
        self.assertEqual(story.repair_note(passed), '')

    def test_closing_check_requires_finishing_story_and_all_fields(self):
        self.start()
        data = self.write(good_story())
        with self.assertRaisesRegex(ValueError, 'Finish reading'):
            story.read('lift-test', 'R1', rule='early', plant='yes', callback='yes', broke='none')
        self.read_all('lift-test', data, 'R1', close=False)
        with self.assertRaisesRegex(ValueError, '--plant'):
            story.read('lift-test', 'R1', rule='early')
        done = story.read('lift-test', 'R1', rule='early', plant='yes', callback='yes', broke='none')
        self.assertTrue(done['done'])
        with self.assertRaisesRegex(ValueError, 'finished'):
            story.read('lift-test', 'R1', rule='early', plant='yes', callback='yes', broke='none')
        self.read_all('lift-test', data, 'R2', close=False)
        with mock.patch('builtins.print'):
            self.assertEqual(story.main(['read', 'lift-test', '--reader', 'R2', '--rule', 'early', '--plant', 'yes', '--callback', 'yes', '--broke', 'none']), 0)
            self.assertEqual(story.main(['verdict', 'lift-test']), 0)

    def test_readers_are_asked_about_the_craft_only_after_the_ending(self):
        self.start()
        data = self.write(good_story())
        parts, shown = story.slices(data), [story.read('lift-test', 'R1')['text']]
        for i in range(len(parts)):
            last = dict(clear=5, retell='A lift wants rent and the man inside has to pay it.') if i == len(parts) - 1 else {}
            shown.append(story.read('lift-test', 'R1', stay=5, learned='a thing', **last)['text'])
        for question in ('rule of this world', 'tries', 'small thing', 'new way', 'line after', 'bring back the opening'):
            self.assertIn(question, shown[-1])
            self.assertNotIn(question, ' '.join(shown[:-1]))

    def test_the_ending_needs_a_retelling(self):
        self.start()
        data = self.write(good_story())
        for _ in story.slices(data)[:-1]:
            story.read('lift-test', 'R1', stay=5, learned='a thing')
        with self.assertRaisesRegex(ValueError, 'retell'):
            story.read('lift-test', 'R1', stay=5, learned='a thing')

    def test_the_creators_notes_reach_the_stages_that_use_them(self):
        run = self.start(world_note='A ninja village exam arc', creature_note='A demon king who fears geese')
        for name in ('premise', 'script', 'film'):
            text = pipeline.brief({**run, 'stage': name})
            self.assertIn('ninja village', text), self.assertIn('fears geese', text), self.assertIn('rights to everything', text)
        self.assertNotIn('ninja village', pipeline.brief({**run, 'stage': 'voice'}))
        self.assertIn('named a world', ' '.join(pipeline._test_premise('lift-test', good_story())))
        self.assertIn('asked for creatures', pipeline._test_script('lift-test', good_story())[0])

    def test_the_film_brief_shows_how_to_mark_an_impact_frame(self):
        import json
        import slapstick
        form = '"hit": {"Name": {"how": "flat", "impact": true}}'
        text = pipeline.brief({**self.start(impact_frames='big'), 'stage': 'film'})
        self.assertIn(form, text)
        line = {**json.loads('{' + form + '}'), 'hold': 1.}
        self.assertEqual(slapstick.impacts({'impact_frames': 'big'}, [(0., 3., line)]), [2.])      # the kit takes the form as printed
        run = pipeline.load('lift-test')
        every = pipeline.brief({**run, 'settings': {'impact_frames': 'all'}, 'stage': 'film'})
        self.assertIn('IMPACT FRAMES', every), self.assertNotIn('"impact"', every)
        self.assertNotIn('IMPACT FRAMES', pipeline.brief({**run, 'settings': {}, 'stage': 'film'}))

    def test_a_parked_video_is_left_alone(self):
        self.start()
        pipeline.park('lift-test')
        self.assertEqual(pipeline.begin('lift-test')['state'], 'parked')
        self.assertEqual(pipeline.finish('lift-test')['state'], 'parked')
        self.assertNotIn('Lift Test', pipeline._recent({'slug': 'other'}))

    def test_comedy_action_needs_things_to_happen(self):
        data = {**good_story(), 'lane': 'brawl'}
        self.assertIn('at least four', pipeline._still(data)[0])
        for i in (1, 4, 7, 10):
            data['lines'][i]['hit'] = {'Nora': 'flat'}
        self.assertEqual(pipeline._still(data), [])

    def start(self, **settings):
        return pipeline.start('lift-test', 'Lift Test', 'containment', settings=settings)

    def test_an_agent_sees_one_stage_at_a_time(self):
        run = self.start()
        text = pipeline.brief(run)
        self.assertIn('six premises', text)
        for later in ('proof', 'scene_gate', 'render.py', 'thumbnail'):
            self.assertNotIn(later, text)
        show = {'lead': 'Robin', 'words': 'word ' * 100}      # the creator's note on the show is part of what a writer reads
        with mock.patch.object(story, 'series', return_value=show):
            for lane in story.LANES:
                for name in pipeline.NAMES:
                    self.assertLess(len(pipeline.brief({**run, 'lane': lane, 'stage': name}).split()), 750, (lane, name))

    def test_empty_work_cannot_move_on_and_too_many_fails_stops_for_the_creator(self):
        self.start()
        run = pipeline.finish('lift-test')
        self.assertEqual((run['stage'], run['state']), ('premise', 'ready'))
        self.assertIn('Fill in `premise`', ' '.join(run['log']['premise']['problems']))
        self.assertIn('Last test said', pipeline.brief(run))
        run = pipeline.finish('lift-test')
        self.assertEqual(run['state'], 'stuck')
        self.assertEqual(pipeline.finish('lift-test')['state'], 'stuck')
        self.assertEqual(pipeline.reopen('lift-test')['state'], 'ready')

    def test_each_stage_reads_the_real_files(self):
        self.start()
        data = self.write(good_story())
        self.assertEqual(pipeline.finish('lift-test')['stage'], 'script')
        run = pipeline.finish('lift-test')
        self.assertEqual((run['stage'], run['log']['script']['tries']), ('script', 0))     # no reader yet is not a failed try
        for reader in ('R1', 'R2'):
            self.read_all('lift-test', data, reader)
        run = pipeline.finish('lift-test')
        self.assertEqual(run['stage'], 'concept', run['log'].get('script'))
        self.assertEqual([pipeline.finish('lift-test')['stage'] for _ in range(2)], ['model', 'voice'])      # nobody to draw or build
        self.assertIn('No recording matches', pipeline.finish('lift-test')['log']['voice']['problems'][0])

    def test_test_characters_never_reach_a_video(self):
        with mock.patch.object(story, 'series', return_value={'lead': ''}), mock.patch.object(pipeline, '_asked', return_value={}):
            for data in ({'creatures': {'Bo': {'design': 'sample-thing'}}}, {'place': {'kind': 'arena', 'crowd': ['sample-thing']}}):
                self.assertIn('test character', pipeline._test_script('x', data)[0])

    def test_a_proof_belongs_to_one_version(self):
        self.write(good_story())
        home = stage.OUT / 'lift-test'
        home.mkdir(parents=True)
        (home / 'proof.json').write_text(json.dumps({'source': 'old', 'problems': []}), encoding='utf-8')
        with self.assertRaisesRegex(pipeline.NotYet, 'No proof for this version'):
            pipeline._test_film('lift-test', good_story())
        (home / 'proof.json').write_text(json.dumps({'source': stage.source_hash('lift-test'), 'problems': []}), encoding='utf-8')
        self.assertEqual(pipeline._test_film('lift-test', good_story()), [])

    def test_the_film_test_knows_the_body_of_a_designed_creature(self):
        from PIL import Image
        self.write(dict(good_story(), creatures={'Bo': {'design': 'bo', 'at': [2, 0, 0]}}))
        home = stage.OUT / 'lift-test'

        def film(args, source):
            Image.new('RGB', (90, 160), (150, 150, 150)).save(home / 'shot_000.png')      # the face and all around it are one colour
            (home / 'shots.json').write_text(json.dumps({'audit': [], 'seconds': {}, 'shots': [{'t': 1., 'shot': 'close', 'on': 'Bo', 'faces': {'Bo': [.35, .2, .65, .35]}}]}), encoding='utf-8')
        for base, fair in (('blob', True), ('serpent', True), ('beast', False), ('person', False)):
            with mock.patch.object(stage, 'validate', return_value=[]), mock.patch.object(stage, 'quiet', return_value=[]), mock.patch.object(stage, 'retime'), \
                    mock.patch.object(stage, 'blender', film), mock.patch('designs.load', return_value={'base': base}):
                self.assertEqual([p for p in stage.proof('lift-test', 90)['problems'] if 'melts' in p] == [], fair, base)

    def test_a_proof_still_waits_for_an_impact_frame_to_end(self):
        import slapstick
        shots = [(0., 4., 1.), (4., 5.2, 4.5), (6., 6.9, 6.5), (8., 8.6, 8.3), (10., 14., 10.1)]      # start, end, blow
        film = mock.Mock(shots=[{'start': a, 'end': b, 'shot': 'two', 'on': 'Nora'} for a, b, _ in shots], blows=[at for _, _, at in shots])
        film.audit.return_value, film.faces.return_value = [], {}
        with mock.patch.object(stage, 'bpy', mock.MagicMock()), mock.patch.object(stage, 'Film', return_value=film):
            stage._inside('x', self.root, 90)
        times = [c.args[0] for c in film.frame.call_args_list]
        self.assertEqual(len(times), len(shots))
        for t, (a, b, at) in zip(times, shots):
            self.assertTrue(a <= t < b, (t, a, b))
            self.assertIsNone(slapstick.held(t, film.blows)[1], t)
        self.assertAlmostEqual(times[4], 12.4)      # a still clear of the blow stays where it was
        self.assertEqual([c.args[0] for c in film.faces.call_args_list], times)
        self.assertGreaterEqual(slapstick.clear_of(1.5, 0., 4., [1.4]), 1.4 + slapstick.INKED + slapstick.CATCH)

    def test_an_empty_crowd_leaves_the_stands_empty(self):
        import random
        import worlds
        for crowd, blocks, seats in ((None, True, False), ([], False, True), (['fan'], False, True), ({'designs': []}, False, True)):
            realm = worlds.Realm.__new__(worlds.Realm)
            realm.crowd, realm.rng, realm.live, realm.put = crowd, random.Random(1), [], mock.Mock()
            realm._folk([(0, 8, 1), (1, 8, 1)])
            self.assertEqual((realm.put.called, hasattr(realm, 'seats')), (blocks, seats), crowd)

    def test_a_crowd_given_as_text_is_named(self):
        for crowd in ('a packed stadium', {'designs': 'fans'}, 12, [3]):
            data = dict(good_story(), place={'kind': 'arena', 'crowd': crowd})
            self.assertIn('place.crowd is a list', ' '.join(stage.validate(data)), crowd)
            self.assertIn('place.crowd is a list', pipeline._test_concept('x', data)[0], crowd)
        for crowd in ([], {'designs': [], 'at': []}):
            data = dict(good_story(), place={'kind': 'arena', 'crowd': crowd})
            self.assertNotIn('crowd', ' '.join(stage.validate(data) + pipeline._test_concept('x', data)))

    def designed(self, files=('sheet.png', 'face.png', 'notes.md'), **made):
        """A story where Nora and every design speak once, with these artist files on disk."""
        for name, d in made.items():
            home = story.KIT / 'designs' / name
            home.mkdir(parents=True, exist_ok=True)
            home.with_suffix('.json').write_text(json.dumps({'who': 'a test subject', **d}), encoding='utf-8')
            for file in files:
                (home / file).write_text('x', encoding='utf-8')
        return {'creatures': {n.title(): {'design': n, 'at': [0, 0, 0]} for n in made}, 'cast': {'Nora': [0, 0, 0]},
                'lines': [{'who': n.title(), 'say': 'Hello there.'} for n in ('nora', *made)]}

    def test_speakers_who_sound_the_same_are_named(self):
        same = {'voice': 'NPC_Male', 'pitch': -3}
        for twin in (same, {**same, 'voice': 'npc_guard'}):      # every other NPC name plays the same recording
            bad = pipeline._test_concept('x', self.designed(ogre=same, baker=twin))
            self.assertEqual(len(bad), 1, bad)
            self.assertIn('Ogre and Baker share', bad[0])
        for other in ({**same, 'pitch': 3}, {**same, 'voice': 'NPC_Female'}):
            self.assertEqual(pipeline._test_concept('x', self.designed(ogre=same, baker=other)), [], other)
        self.assertIn('Nora and Ogre share', pipeline._test_concept('x', self.designed(ogre={'voice': 'nora', 'pitch': 0}))[0])
        data = self.designed(ogre=same, baker=same)
        data['creatures']['Baker']['pitch'] = 4      # a story may change a shared design
        self.assertEqual(pipeline._test_concept('x', data), [])

    def test_a_speaker_nobody_chose_a_voice_for_is_named(self):
        data = self.designed(ogre={'size': 3}, baker={})
        bad = pipeline._test_concept('x', data)
        self.assertEqual(len(bad), 1, bad)
        self.assertIn('Nobody chose a voice for Ogre, Baker', bad[0])
        data['lines'] = [{'who': 'Ogre', 'say': '', 'see': 'It waves.'}]      # silent ones need no voice
        self.assertEqual(pipeline._test_concept('x', data), [])

    def test_the_artist_delivers_the_face_and_the_notes(self):
        with self.assertRaisesRegex(pipeline.NotYet, r'ogre \(face.png, notes.md\)'):
            pipeline._test_concept('x', self.designed(('sheet.png',), ogre={'voice': 'NPC_Male', 'pitch': 2}))

    def test_the_concept_brief_asks_for_size_voice_and_pitch_before_drawing(self):
        text = pipeline.brief({**self.start(), 'stage': 'concept'})
        for word in ('--size', '--voice', '--pitch'):
            self.assertLess(text.index('choose a size, voice and pitch'), text.index(word))
            self.assertLess(text.index(word), text.index('designs.py concept NAME` prints'))

    def test_a_creature_without_a_design_is_named(self):
        bad = pipeline._test_model('x', {'creatures': {'Bo': {'body': 'blob', 'at': [0, 0]}, 'Cy': 'big'}})
        self.assertEqual([b.split(' has no design')[0] for b in bad], ['Bo', 'Cy'])
        self.assertNotIn('None', ' '.join(bad))

    def filmed(self, **ep):
        """A recorded story with a designed character. Filming is faked, and everything that records or judges the cut is real."""
        import publish
        import render
        data = {**good_story(), **self.designed(ogre={'size': 3, 'voice': 'NPC_Male', 'pitch': -3}), 'lines': good_story()['lines']}
        self.write(data)
        story.path('lift-test').with_suffix('.clock.json').write_text(json.dumps({'script': story.voice_hash(data)}), encoding='utf-8')
        review = self.root / 'review'
        review.mkdir()
        fields = dict(id='lift-test', slug='lift-test', title='Lift', part=None, duration=1, scene_module='kit/lift-test.json', style='roblox', renderer='eevee',
                      music_in_tiktok=False, impact_cues=(), frame_style='full', validate_script=lambda: None)
        ep = SimpleNamespace(**{**fields, **ep})
        self.picture = b'first picture'

        def encode(slug, frames, size, total, *, scored, aspect, **_):
            for name in ('YouTube.mp4',) if aspect == '16:9' else ('TikTok.mp4', 'Scored.mp4') if scored else ('TikTok.mp4',):
                (review / name).write_bytes(self.picture)
        self.gate = mock.Mock(return_value={'blockers': []})
        for target, name, value in ((stories, 'review_dir', lambda _: review), (publish, 'review_dir', lambda _: review), (render, 'review_dir', lambda _: review),
                                    (publish, 'get_episode', lambda _: ep), (render, 'get_episode', lambda _: ep), (stories, 'get_episode', lambda _: ep),
                                    (publish, '_source_files', lambda _: {}), (publish, '_workspace_revision', lambda _: ''), (publish, 'sync_vault', mock.Mock()),
                                    (publish, '_update_note_frontmatter', mock.Mock()), (stage, 'remix', mock.Mock()), (render, 'load_captions', lambda _: []), (render, 'encode_frame_sequence', encode),
                                    (scene_gate, 'require', mock.Mock()), (daily_loop, 'run_quality_gate', self.gate)):
            p = mock.patch.object(target, name, value)
            p.start()
            self.addCleanup(p.stop)
        p = mock.patch('eevee_render.film_frames', return_value=0)
        self.camera = p.start()
        self.addCleanup(p.stop)
        return data, lambda **k: render.run('lift-test', False, **{'resume': True, 'fps': 24, 'frames_dir': self.root / 'frames', **k})

    def redesign(self, **change):
        file = story.KIT / 'designs' / 'ogre.json'
        file.write_text(json.dumps({**json.loads(file.read_text(encoding='utf-8')), **change}), encoding='utf-8')

    def at(self, stage_name):
        pipeline.start('lift-test', 'Lift', 'containment')
        run = pipeline.load('lift-test')
        run['stage'] = stage_name
        pipeline._save(run)

    def test_a_changed_character_or_story_needs_a_new_cut(self):
        data, film = self.filmed()
        film()
        stage.remix.assert_called_once_with('lift-test')      # a moved sound reaches the cut
        self.at('render')
        self.assertEqual(pipeline.finish('lift-test')['stage'], 'package')
        self.assertEqual(pipeline._test_package('lift-test', data), [])      # nothing changed
        self.redesign(skin=[.2, .7, .3])
        self.gate.reset_mock()
        run = pipeline.finish('lift-test')
        said = run['log']['package']['problems'][0]
        self.assertEqual((run['stage'], run['state'], run['log']['package']['tries']), ('package', 'ready', 0))
        self.assertIn('studio.cmd src/render.py lift-test --resume --fps 24', said)
        self.assertNotIn('Record the changed voices', said)
        self.gate.assert_not_called()
        with self.assertRaisesRegex(pipeline.NotYet, 'Film only what changed'):
            pipeline._test_render('lift-test', data)
        film()
        self.assertEqual(pipeline._test_render('lift-test', data), [])
        data['lines'][0]['say'] += ' again'
        self.write(data)
        with self.assertRaisesRegex(pipeline.NotYet, 'Record the changed voices first.*Film only what changed'):
            pipeline._test_package('lift-test', data)
        data['lines'][0]['say'] = data['lines'][0]['say'][:-6]
        self.write(data)
        self.assertEqual(pipeline.finish('lift-test')['state'], 'finished')      # the edit was undone, so the cut is right again

    def test_package_keeps_video_quality_blockers(self):
        data, film = self.filmed()
        film()
        video_bad = [
            'video: Silent audio track',
            'video: Frame 1 (0.0s) is too dark - brighten foreground face/subject for scroll-stop',
            'video: Long frozen stretches (>3s): [(1.0, 5.0)]',
        ]
        self.gate.return_value = {'blockers': video_bad}
        self.assertEqual(pipeline._test_package('lift-test', data), video_bad)
        self.gate.return_value = {'blockers': ['video: Silent audio track', 'release: Missing thumbnail.png']}
        self.assertEqual(pipeline._test_package('lift-test', data), ['video: Silent audio track', 'release: Missing thumbnail.png'])
        self.gate.return_value = {'blockers': ['video: Missing audio stream']}
        self.assertEqual(pipeline._test_package('lift-test', data), ['video: Missing audio stream'])
        self.gate.return_value = {'blockers': ['release: Missing thumbnail.png']}
        with self.assertRaisesRegex(pipeline.NotYet, 'Missing thumbnail.png'):
            pipeline._test_package('lift-test', data)

    def test_approve_warns_when_a_design_changes_after_render(self):
        import os
        from PIL import Image
        import publish
        story_data = {
            **good_story(),
            **self.designed(
                ogre={'size': 3, 'voice': 'NPC_Male', 'pitch': -3, 'shapes': [{'on': 'torso', 'kind': 'picture', 'file': 'ogre/torso-front.png', 'size': [1.9, 1.9]}]},
                fan={'size': 1.8, 'voice': 'NPC_Female', 'pitch': 1},
            ),
            'place': {'kind': 'arena', 'time': 'day', 'seed': 1, 'crowd': ['fan']},
            'lines': good_story()['lines'],
        }
        art = story.KIT / 'designs' / 'ogre' / 'torso-front.png'
        Image.new('RGB', (16, 16), (20, 40, 60)).save(art)
        self.write(story_data)
        rev, pub = self.root / 'review', self.root / 'publish'
        rev.mkdir()
        (rev / 'TikTok.mp4').write_bytes(b'cut')
        (rev / 'upload-package.json').write_text('{}', encoding='utf-8')
        (rev / 'tiktok-upload.txt').write_text('caption', encoding='utf-8')
        scene_path = story.path('lift-test')
        ep = SimpleNamespace(
            id='lift-test', slug='lift-test', title='Lift', part=None, duration=60,
            scene_module=str(scene_path), script=[(0, 'Hi.')], music_in_tiktok=False,
        )
        with mock.patch.object(publish, 'get_episode', return_value=ep), \
                mock.patch.object(publish, 'review_dir', return_value=rev), \
                mock.patch.object(publish, 'publish_dir', return_value=pub), \
                mock.patch.object(publish, '_workspace_revision', return_value=''), \
                mock.patch.object(publish, 'sync_vault'), \
                mock.patch.object(publish, '_update_note_frontmatter'), \
                mock.patch('builtins.print'):
            publish.record_render('lift-test')
            publish.approve('lift-test', 'tiktok', copy_mode=True, force=False)

            # Editing a character design must warn and block approve without --force.
            self.redesign(size=4)
            with self.assertRaisesRegex(RuntimeError, 'stale'):
                publish.approve('lift-test', 'tiktok', copy_mode=True, force=False)

            # Editing a crowd design must also block approve.
            publish.record_render('lift-test')
            fan_file = story.KIT / 'designs' / 'fan.json'
            fan_file.write_text(json.dumps({**json.loads(fan_file.read_text(encoding='utf-8')), 'size': 2.1}), encoding='utf-8')
            with self.assertRaisesRegex(RuntimeError, 'stale'):
                publish.approve('lift-test', 'tiktok', copy_mode=True, force=False)

            # Editing painted art referenced by a design must also block approve.
            publish.record_render('lift-test')
            Image.new('RGB', (16, 16), (200, 10, 10)).save(art)
            with self.assertRaisesRegex(RuntimeError, 'stale'):
                publish.approve('lift-test', 'tiktok', copy_mode=True, force=False)

            # An older manifest without design entries still catches a design edited after rendered_at.
            publish.record_render('lift-test')
            manifest_path = rev / 'manifest.json'
            manifest = json.loads(manifest_path.read_text(encoding='utf-8'))
            manifest.pop('design_hashes', None)
            manifest['source_mtimes'] = {k: v for k, v in manifest['source_mtimes'].items() if 'designs' not in k}
            manifest_path.write_text(json.dumps(manifest), encoding='utf-8')
            ogre_file = story.KIT / 'designs' / 'ogre.json'
            future = ogre_file.stat().st_mtime + 120
            os.utime(ogre_file, (future, future))
            with self.assertRaisesRegex(RuntimeError, 'stale'):
                publish.approve('lift-test', 'tiktok', copy_mode=True, force=False)

            # --force still overrides the warning.
            publish.approve('lift-test', 'tiktok', copy_mode=True, force=True)

    def test_only_a_whole_render_makes_a_cut_current(self):
        data, film = self.filmed()
        film()
        self.redesign(size=4)
        self.picture = b'part old, part new'
        for partly in ({'frame_range': [(0, 5)]}, {'encode_only': True}):
            film(**partly)
            with self.assertRaises(pipeline.NotYet):
                pipeline._test_package('lift-test', data)
        self.camera.side_effect = lambda *a, **k: self.redesign(size=5) or 1      # edited while it films
        film()
        with self.assertRaises(pipeline.NotYet):
            pipeline._test_package('lift-test', data)
        self.camera.side_effect = None
        film()
        film(encode_only=True)      # the same bytes stay current
        self.assertEqual(pipeline._test_package('lift-test', data), [])
        (self.root / 'review' / 'TikTok.mp4').write_bytes(b'swapped by hand')
        with self.assertRaises(pipeline.NotYet):
            pipeline._test_package('lift-test', data)

    def test_the_wide_cut_is_checked_on_its_own(self):
        data, film = self.filmed()
        film(), film(aspect='16:9')
        self.assertEqual(pipeline._test_package('lift-test', data), [])
        self.redesign(size=4)
        film(aspect='16:9')
        with self.assertRaisesRegex(pipeline.NotYet, '^TikTok.mp4 may not'):
            pipeline._test_package('lift-test', data)
        self.redesign(size=5)
        film()
        with self.assertRaisesRegex(pipeline.NotYet, '^YouTube.mp4 may not.*--aspect 16:9 --resume'):
            pipeline._test_package('lift-test', data)

    def test_a_changed_character_needs_the_scene_again_and_an_identical_scene_keeps_its_pass(self):
        from PIL import Image
        import motion_qa
        data, _ = self.filmed(duration=62)

        def shoot(module, size, frames, bank, fps, **_):
            bank.mkdir(parents=True, exist_ok=True)
            for i in frames:
                Image.new('RGB', (54, 96)).save(bank / f'frame_{i:06d}.png')

        def encode(command, **_):
            Path(command[-1]).write_bytes(self.picture)
        self.camera.side_effect = shoot
        for target, name, value in ((scene_gate, 'ROOT', self.root), (scene_gate, 'GATE_DIR', self.root / 'gate'), (scene_gate, 'get_episode', stories.get_episode),
                                    (scene_gate, 'window', lambda ep, at, seconds: (at, at + seconds)), (scene_gate, 'voice_hash', lambda *a: 'voice'),
                                    (scene_gate, '_stem', lambda ep: self.root / 'clean.wav'), (scene_gate, '_checkpoint', mock.Mock()), (scene_gate.subprocess, 'run', encode),
                                    (motion_qa, 'analyze_frames', lambda _: {'ok': True}), (stories, 'get_episode', stories.get_episode)):
            p = mock.patch.object(target, name, value)
            p.start()
            self.addCleanup(p.stop)
        p = mock.patch('editor.load_captions', return_value=[])
        p.start()
        self.addCleanup(p.stop)
        self.at('scene')
        good = dict.fromkeys(scene_gate.CRITERIA, 4)
        scene_gate.render('lift-test', 12., 8., width=54)
        stage.remix.assert_called_once_with('lift-test')
        scene_gate.record_verdict('lift-test', 'critic', good, heard=True, note='The fall at three seconds lands hard')
        self.assertEqual(pipeline._test_scene('lift-test', data), [])
        self.redesign(size=4)
        with self.assertRaisesRegex(pipeline.NotYet, 'render lift-test --at 12 --seconds 8'):
            pipeline._test_scene('lift-test', data)
        scene_gate.render('lift-test', 12., 8., width=54)
        self.assertEqual(pipeline._test_scene('lift-test', data), [])      # the same picture came back
        self.redesign(size=5)
        self.picture = b'another picture'
        scene_gate.render('lift-test', 12., 8., width=54)
        with self.assertRaisesRegex(pipeline.NotYet, 'waiting for a verdict'):
            pipeline._test_scene('lift-test', data)

    def test_lanes_take_turns_and_obey_a_lock(self):
        self.assertEqual(pipeline.pick_lane({'lane': 'icon'}), 'icon')
        first = pipeline.pick_lane({'genre_primary': 'comedy'})
        pipeline.start('one', 'One', first)
        self.assertNotEqual(pipeline.pick_lane({'genre_primary': 'comedy'}), first)
        self.assertEqual(pipeline.pick_lane({'genre_primary': 'horror', 'genre_blend': 'none'}) in story.LANES, True)

    def test_the_app_starts_a_video_and_hands_out_its_brief(self):
        kw = {k: self.root / v for k, v in dict(channels_path='c.json', profile_path='p.json', history_path='h.jsonl', loop_dir='loop',
              radar_path='r.json', activity_path='a.json', routing_path='rt.json', handoff_path='hd.json').items()}
        state = review_studio.dispatch('pipeline_start', {'title': 'Night Shift!', 'lane': 'icon', 'idea': 'A vampire dentist.'}, **kw)
        self.assertEqual(state['pipeline_runs'][0]['slug'], 'night-shift')
        self.assertEqual(len(state['pipeline_runs'][0]['stages']), len(pipeline.NAMES))
        self.assertIn('A vampire dentist.', review_studio.dispatch('pipeline_prompt', {'slug': 'night-shift'}, **kw)['text'])
        self.assertIn('six premises', review_studio.build_stage_prompt('research_radar', episode_id='night-shift', routing_path=kw['routing_path'], loop_dir=kw['loop_dir'])['text'])
        with self.assertRaises(ValueError):
            review_studio.dispatch('pipeline_start', {'title': 'Night Shift!'}, **kw)

    def test_notes_and_pictures_belong_to_one_video(self):
        loop = self.root / 'loop'
        kw = {k: self.root / v for k, v in dict(channels_path='c.json', profile_path='p.json', history_path='h.jsonl', loop_dir='loop',
              radar_path='r.json', activity_path='a.json', routing_path='rt.json', handoff_path='hd.json').items()}
        kept = {'render_fps': '30', 'direction_note': 'snappy pacing'}
        notes = {'idea_seed': 'A bakery on the moon', 'world_note': 'A space colony', 'creature_note': 'A yeast giant',
                 'references': [{'file': 'a' * 16 + '.png', 'kind': 'world', 'note': ''}]}
        empty = {'idea_seed': '', 'world_note': '', 'creature_note': '', 'references': []}

        def pick(presets, want):
            return {k: presets[k] for k in want}
        page = review_studio.dispatch('auto_presets', {'presets': {**kept, **notes}}, **kw)['presets']      # a page that stays open
        with mock.patch.object(daily_loop, 'DEFAULT_LOOP_DIR', loop), mock.patch('builtins.print'):
            self.assertEqual(pipeline.main(['start', 'one', '--lane', 'icon']), 0)
            self.assertEqual(pick(pipeline.load('one')['settings'], notes), notes)
            self.assertEqual(pipeline.load('one')['idea'], notes['idea_seed'])
            self.assertEqual(pipeline.main(['start', 'two', '--lane', 'icon']), 0)
            two = pipeline.load('two')
            self.assertEqual((pick(two['settings'], notes), two['idea']), (empty, ''))
            self.assertEqual(pick(two['settings'], kept), kept)     # settings are not notes

            # The open page still holds the first video's notes and sends them with a new one.
            review_studio.dispatch('auto_presets', {'presets': {**page, 'world_note': 'A flooded castle'}}, **kw)
            self.assertEqual(pipeline.main(['start', 'two', '--lane', 'icon']), 1)      # a start that fails uses nothing
            review_studio.dispatch('pipeline_start', {'title': 'Three', 'lane': 'icon'}, **kw)
        three = pipeline.load('three')
        self.assertEqual(pick(three['settings'], notes), {**empty, 'world_note': 'A flooded castle'})
        self.assertEqual(pick(daily_loop.load_schedule(loop)['presets'], notes), empty)
        self.assertEqual(pick(pipeline.load('one')['settings'], notes), notes)

        # The same words typed again on a fresh page are a real choice.
        fresh = review_studio.dispatch('state', {}, **kw)['schedule']['presets']
        again = review_studio.dispatch('auto_presets', {'presets': {**fresh, **notes}}, **kw)['presets']
        self.assertEqual(pick(again, notes), notes)

    def test_a_note_saved_while_a_video_starts_is_not_lost(self):
        loop = self.root / 'loop'
        daily_loop.save_schedule({'presets': {'idea_seed': 'Old idea', 'world_note': 'Old world'}}, loop)
        taken = daily_loop.load_schedule(loop)['presets']
        daily_loop.save_schedule({'presets': {**taken, 'idea_seed': 'New idea'}}, loop)
        daily_loop.use_notes(taken, loop)
        left = daily_loop.load_schedule(loop)['presets']
        self.assertEqual((left['idea_seed'], left['world_note']), ('New idea', ''))

    def test_new_directions_are_checked(self):
        import stage
        base = {'id': 'x', 'title': 'X', 'mood': 'sitcom', 'place': {'kind': 'office'}, 'cast': {'Nora': [0, 0, 0], 'Finn': [1, 0, 0]}}
        good = [{'who': 'Nora', 'say': "I can expl-", 'speak': "I can explain everything!", 'snatch': ['Nora'], 'hold': .75, 'beats': [{'at': .4, 'look': 'door'}], 'wear': {'Finn': 'mask'}, 'to': 'door'},
                {'who': '', 'say': '', 'see': 'Door', 'on': 'door'}, {'who': 'Nora', 'say': 'Hi.', 'appear': {'Nora': [0, 1, 0]}}]
        self.assertEqual(stage.validate({**base, 'lines': good}), [])
        bad = [{'who': 'Nora', 'say': 'Hello', 'speak': 'Goodbye', 'wear': {'Finn': 'hat'}, 'snatch': ['Nora']}, {'who': 'Nora', 'say': 'Still here?'}]
        text = ' '.join(stage.validate({**base, 'lines': bad}))
        for part in ('speak', 'wear Finn', 'snatch', 'has vanished'):
            self.assertIn(part, text)

    def test_no_frozen_picture_after_the_last_joke(self):
        import stage
        self.assertEqual([stage.run_time(x) for x in (59.2, 82.1, 82.26, 82.5, 82.9)], [60, 82, 82.5, 82.5, 83])
        for x in (70.01, 71.3, 72.77):
            self.assertLess(stage.run_time(x) - x, .36)
            self.assertEqual(stage.run_time(x) * 24 % 1, 0)
        import numpy as np
        import soundtrack
        scored = soundtrack._score(soundtrack.standard_score(), 60.5, np.random.default_rng(1))
        self.assertEqual(len(scored), 60.5 * soundtrack.RATE)

    def test_a_new_direction_does_not_whip_the_head(self):
        import stage
        seen = []
        player = stage.Player.__new__(stage.Player)
        bones = SimpleNamespace(pose=lambda t, at, yaw, **k: seen.append(k['look'][0]), height=1.8,
                                arm=SimpleNamespace(scale=Scale(), rotation_euler=SimpleNamespace(x=0.)))
        player.actor, player.scale, player.offset, player.voice = bones, Scale(), 0., []
        player.events = [(-9., {}, 'neutral', ('door',)), (1., {'lean': 5}, 'shock', ('door',))]
        player.walks = [(-9., -8., (0, 0), (0, 0), 0, 0, [(0., 0, 0, 0)])]
        player.sizes, player.gone, player.stress, player.snatches, player.tucks = [(-9., 1.)], [], [], [], []
        for i in range(30):
            player.pose(.8 + i / 24, {'door': (3., -1., 1.6)})
        self.assertGreater(min(map(abs, seen)), 50)
        self.assertLess(max(abs(a - b) for a, b in zip(seen, seen[1:])), 4)

    def test_a_cut_line_stops_inside_the_word(self):
        import json
        import numpy as np
        import stage
        with TemporaryDirectory() as tmp:
            times = Path(tmp) / 't.json'
            text = '[panicking] Do not eat'
            times.write_text(json.dumps({'text': text, 'ends': [i / 10 for i in range(1, len(text) + 1)]}), encoding='utf-8')
            wave = stage.cut_off(np.ones(4000, 'float32'), 1000, 'Do not eat', 'Do not ea-', times)
        self.assertEqual(len(wave), 2100)
        self.assertAlmostEqual(float(wave[-1]), 0)

    def test_timing_follows_tone_and_hold_but_not_picture_notes(self):
        import story
        line = {'who': 'Nora', 'say': 'Hi.', 'see': 'a', 'hold': .2}
        now = story.voice_hash({'lines': [line]})
        self.assertEqual(now, story.voice_hash({'lines': [{**line, 'see': 'b', 'shot': 'close'}]}))
        for change in ({'hold': .5}, {'tone': 'whispering'}, {'say': 'Hey.'}):
            self.assertNotEqual(now, story.voice_hash({'lines': [{**line, **change}]}))

    def test_music_can_rest_right_at_the_end(self):
        from dataclasses import replace
        import numpy as np
        import soundtrack
        spec = replace(soundtrack.standard_score(), cuts=((3.9, 3.95, .1), (.02, 1., .1)))
        self.assertEqual(soundtrack._score(spec, 4, np.random.default_rng(1)).shape, (4 * soundtrack.RATE, 2))

    def test_a_spoken_acting_note_is_caught(self):
        import stage
        self.assertEqual(stage.misheard('Fine! It is very polite!', '[angry] Exasperated, raised voice. Fine, it is very polite.'), 'extra words')
        self.assertEqual(stage.misheard("I'm six foot five!", "I'm 6.5!"), '')
        self.assertEqual(stage.misheard('Nothing is behind that door', 'Banana'), 'wrong words')
        self.assertEqual(stage.misheard('Yep.', 'Yep yep'), 'repeated words')
        self.assertEqual(stage.misheard("Say it's not in here! Say it's not in here!", "Say it's not in here, say it's not in here!"), '')

    def test_quiet_turns_are_named_by_their_words(self):
        import stage
        data = {'cast': {'Nora': [], 'Finn': []}, 'lines': [{'say': 'Boo.', 'laugh': True}, {'say': 'Mug.', 'laugh': True, 'shot': 'insert'}]}
        self.assertIn('Boo.', stage.quiet(data)[0])
        self.assertNotIn('Mug.', stage.quiet(data)[0])


class RetimeTests(unittest.TestCase):
    def test_recordings_made_by_hand_still_reach_the_mix(self):
        """Recording alone once left old captions behind, and the next render refused to start."""
        import os
        from tempfile import TemporaryDirectory
        import stories
        import story as words
        with TemporaryDirectory() as temp:
            home = Path(temp)
            source, captions = home / 'x.json', home / 'captions.json'
            clock = source.with_suffix('.clock.json')
            clock.write_text('{"script": "same"}', encoding='utf-8')
            captions.write_text('[]', encoding='utf-8')
            (home / 'sounds.json').write_text(json.dumps(story_sound.mark({}, {'script': 'same'})), encoding='utf-8')
            with mock.patch.object(stage, '_paths', return_value=(source, home)), mock.patch.object(stories, 'audio_dir', return_value=home), \
                    mock.patch.object(words, 'load', return_value={}), mock.patch.object(words, 'voice_hash', return_value='same'), \
                    mock.patch.object(stage, 'voice') as record, mock.patch('subprocess.run', return_value=mock.Mock(returncode=0)) as mixed:
                os.utime(clock, (1000, 1000))
                stage.retime('x')
                mixed.assert_not_called()
                os.utime(clock, (captions.stat().st_mtime + 60,) * 2)
                stage.retime('x')
                mixed.assert_called_once()
                record.assert_not_called()

    def test_an_impact_added_after_the_mix_causes_one_new_mix_and_leaves_the_voice_alone(self):
        import audio
        import soundfile as sf
        import soundtrack
        with TemporaryDirectory() as temp:
            home = Path(temp)
            source, take = home / 'x.json', home / 'take.wav'
            sf.write(take, .3 * np.sin(np.arange(24000) * .05), 24000)
            line = {'who': 'Ann', 'say': 'Watch this.', 'hit': {'Ann': {'how': 'fly', 'at': 1.2}}, 'hold': 2.}
            data = {'id': 'x', 'mood': 'sitcom', 'cast': {'Ann': [0, 0]}, 'impact_frames': 'big', 'lines': [line]}
            write = lambda: source.write_text(json.dumps(data), encoding='utf-8')
            files = lambda: [(home / n).read_bytes() for n in ('narration.wav', 'captions.json', 'clean.wav')]
            write()
            source.with_suffix('.clock.json').write_text(json.dumps({'script': story.voice_hash(data), 'times': [0., 3.]}), encoding='utf-8')
            ep = stories.Episode(id='x', title='X', part=None, duration=4, script=[(0, line['say'])], scene_module='x.json', sound_key='x', recordings={0: str(take)})

            def mix(*a, **k):
                audio.produce('x', recordings_only=True)
                return mock.Mock(returncode=0)
            with mock.patch.object(stage, '_paths', return_value=(source, home)), mock.patch.object(stories, 'audio_dir', return_value=home), \
                    mock.patch.object(audio, 'audio_dir', return_value=home), mock.patch.object(story, 'path', return_value=source), \
                    mock.patch.object(audio, 'get_episode', return_value=ep), mock.patch.object(soundtrack, 'get_episode', return_value=ep), \
                    mock.patch('check.check_script', return_value=({}, 0)), mock.patch('check.check_captions'), mock.patch('review_speech.accepted', return_value={}), \
                    mock.patch.object(stage, 'voice') as record, mock.patch('subprocess.run', side_effect=mix) as mixed:
                stage.retime('x'), stage.retime('x')
                self.assertEqual(mixed.call_count, 1)
                before = files()
                line['see'] = 'A picture note.'
                write()
                stage.retime('x')
                self.assertEqual(mixed.call_count, 1)      # a picture note moves no sound
                line['hit']['Ann']['impact'] = True
                write()
                self.assertTrue(stage.stale_mix('x'))
                stage.retime('x'), stage.retime('x'), stage.remix('x')
                self.assertEqual(mixed.call_count, 2)
                after = files()
                self.assertEqual(after[:2], before[:2])      # lips and captions stay on the voice
                self.assertNotEqual(after[2], before[2])
                record.assert_not_called()


class DocsTests(unittest.TestCase):
    ROOT = Path(__file__).resolve().parents[1]
    PAGES = ('AGENTS.md', 'README.md', '.agents/skills/story-film/SKILL.md')

    def test_every_command_in_the_pages_exists(self):
        for page in self.PAGES:
            text = (self.ROOT / page).read_text(encoding='utf-8')
            for script, word in re.findall(r'src/(\w+\.py)(?: ([a-z][a-z-]*))?', text):
                source = self.ROOT / 'src' / script
                self.assertTrue(source.is_file(), f'{page}: src/{script}')
                if word:
                    self.assertRegex(source.read_text(encoding='utf-8'), f'[\'"]{word}[\'"]', f'{page}: {script} {word}')

    def test_the_pages_count_the_stages_there_are(self):
        readme = (self.ROOT / 'README.md').read_text(encoding='utf-8')
        agents = (self.ROOT / 'AGENTS.md').read_text(encoding='utf-8')
        table = readme.split('| Stage | Budget |')[1].split('\n\n')[0]
        self.assertEqual(re.findall(r'^\| (\w+) \| (\d+) min', table, re.M),
                         [(name.title(), str(minutes)) for name, _, minutes, _, _ in pipeline.STAGES])
        self.assertIn(', '.join(pipeline.NAMES), agents)
        for text in (readme, agents, pipeline.brief.__doc__):
            self.assertNotRegex(text.lower(), r'(seven|six) stages|other six')


class ShowTests(unittest.TestCase):
    def test_the_creators_show_note_reaches_the_writer(self):
        with TemporaryDirectory() as temp:
            page = Path(temp) / 'Welcome.md'
            page.write_text('## Creative direction\n\n### The show (set today)\n\n- **Lead:** Robin. In every video.\n- Loses well.\n\n### People\n\n- Others.\n', encoding='utf-8')
            note = story.series(page)
            self.assertEqual(note['lead'], 'Robin')
            self.assertIn('Loses well', note['words'])
            self.assertNotIn('Others', note['words'])
            self.assertEqual(story.series(Path(temp) / 'missing.md'), {'words': '', 'lead': ''})
        with mock.patch.object(story, 'series', return_value=note):
            run = {'slug': 'x', 'title': 'X', 'lane': 'worlds', 'stage': 'premise', 'log': {}}
            self.assertIn('Loses well', pipeline.brief(run))
            self.assertIn('Robin', pipeline._test_script('x', {'lines': [{'who': 'Sam', 'say': 'Hi.'}]})[0])


if __name__ == '__main__':
    unittest.main()

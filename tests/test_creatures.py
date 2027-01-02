"""Monsters, looks and landmarks, as far as they can be checked without Blender."""
from pathlib import Path
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
import creatures
import daily_loop
import data_sync
import stage
import story
import story_sound
import worlds


def tale(**more):
    return {'place': {'kind': 'arena'}, 'mood': 'sitcom', 'cast': {'Nora': [-1, 0, 20]},
            'creatures': {'Grub': {'body': 'brute', 'size': 2.8, 'at': [1.4, 0, -30], 'parts': ['horns'], 'hold': 'club'}},
            'lines': [{'who': 'Grub', 'say': 'Mine.', 'face': 'angry', 'do': 'hips', 'shot': 'two', 'hold': 1., 'hit': {'Nora': {'how': 'fly', 'by': 'Grub'}}, 'move': {'Grub': [1, 0, 0]}}], **more}


class CreatureTests(unittest.TestCase):
    def test_a_creature_takes_the_directions_a_person_takes(self):
        self.assertEqual(stage.validate(tale()), [])

    def test_bad_creatures_are_named_before_blender_starts(self):
        for change, word in (({'body': 'dragon'}, 'body'), ({'size': 9}, 'size'), ({'parts': ['laser']}, 'parts'), ({'body': 'blob'}, 'hold'), ({'at': 3}, 'at'), ({'color': [2, 0, 0]}, 'color'), ({'eyes': 0}, 'eyes')):
            data = tale()
            data['creatures']['Grub'].update(change)
            self.assertIn(word, ' '.join(stage.validate(data)), change)
        self.assertIn('indoors', ' '.join(stage.validate(tale(place={'kind': 'office'}))))
        self.assertIn('already in the cast', ' '.join(stage.validate(tale(cast={'Grub': [0, 0, 0]}))))
        data = tale()
        data['lines'][0]['wear'] = {'Grub': 'crown'}
        self.assertIn('wear Grub', ' '.join(stage.validate(data)))

    def test_a_hidden_creature_must_appear_first(self):
        data = tale()
        data['creatures']['Grub']['hidden'] = True
        self.assertIn('has vanished', ' '.join(stage.validate(data)))
        data['lines'][0]['appear'] = {'Grub': [1, 0, 0]}
        self.assertEqual(stage.validate(data), [])

    def test_size_decides_the_voice_unless_the_story_does(self):
        self.assertLess(creatures.pitch({'size': 3.5}), creatures.pitch({'size': 2.4}))
        self.assertGreater(creatures.pitch({'size': .8}), 0)
        self.assertEqual(creatures.voice_of({'creatures': {'Grub': {'size': 4, 'pitch': 6}}}, 'Grub'), ('NPC_Male', 6.))
        self.assertIsNone(creatures.voice_of(tale(), 'Nora'))
        import numpy as np
        wave = np.zeros(1000, 'float32')
        self.assertGreater(len(creatures.shifted(wave, -4)), 1000)
        self.assertLess(len(creatures.shifted(wave, 4)), 1000)

    def test_a_new_voice_means_a_new_recording_only_for_stories_with_creatures(self):
        a, b = tale(), tale()
        b['creatures']['Grub']['pitch'] = 5
        self.assertNotEqual(story.voice_hash(a), story.voice_hash(b))

    def test_heavy_things_stomp(self):
        data = tale()
        data['lines'][0]['move'] = {'Grub': [-2, 0, 0], 'Nora': [-2, 1, 0]}
        names = [n for _, n, _ in story_sound.cues(data, [(0., 3., data['lines'][0])])]
        self.assertIn('stomp', names), self.assertIn('step', names)

    def test_every_creature_sound_can_be_heard(self):
        import numpy as np
        for name in ('stomp', 'roar', 'growl', 'clang'):
            self.assertGreater(float(np.abs(story_sound.SOUNDS[name][0](np.random.default_rng(1))).max()), .1, name)

    def test_heavy_lids_snap_open_on_shock_and_terror(self):
        for face in ('shock', 'terrified'):
            wide = creatures.LOOKS[face][2]
            self.assertLess(creatures.lid_cover(.46, wide), .06, face)
        self.assertAlmostEqual(creatures.lid_cover(.46, creatures.LOOKS['neutral'][2]), .46)
        self.assertGreater(creatures.lid_cover(.46, creatures.LOOKS['deadpan'][2]), .6)
        self.assertLessEqual(creatures.lid_cover(.8, .1), .9)

    def test_mouth_shapes_separate_smile_shock_gasp_and_angry_frown(self):
        us, w_happy, top_h, _, teeth_h, tongue_h = creatures.mouth_shape(1., .35, .4)
        _, w_shock, _, _, teeth_s, _ = creatures.mouth_shape(-.2, .75, .4)
        _, w_angry, top_a, _, teeth_a, _ = creatures.mouth_shape(-.8, .5, .4)
        mid = len(us) // 2
        self.assertAlmostEqual(w_happy, .4)
        self.assertGreater(top_h[0], top_h[mid])      # corners lift on a smile
        self.assertGreater(teeth_h, .7)
        self.assertGreater(tongue_h, .2)
        self.assertLess(w_shock, .4 * .7)             # shock pulls inward into an O-gasp
        self.assertEqual(teeth_s, 0.)                 # no bright smile teeth on shock
        self.assertAlmostEqual(w_angry, .4)
        self.assertLess(top_a[0], top_a[mid])         # corners drop on an angry frown
        self.assertTrue(.1 < teeth_a < .6)            # gritted upper teeth without a full grin
        # Talking keeps an angry frown intact instead of washing it out.
        face = creatures.Face.__new__(creatures.Face)
        face.lids, face.pupils, face.caps, face.brows, face.mouth = [], [], [], [], None
        face.spec = {'mouth': 'plain'}
        curve_angry, _ = face.emote(0., 0., 'angry', 'angry', 1., 1.)
        curve_happy, _ = face.emote(0., 0., 'happy', 'happy', 1., 1.)
        self.assertLess(curve_angry, -.6)
        self.assertAlmostEqual(curve_happy, .55, places=3)


class WorldTests(unittest.TestCase):
    def test_looks_and_landmarks_are_checked(self):
        place = {'kind': 'open', 'look': 'candy', 'landmarks': [{'kind': 'castle', 'x': 0, 'y': 30, 'size': 20}]}
        self.assertEqual(stage.validate(tale(place=place)), [])
        self.assertIn('castle', stage.anchors('open', place))
        self.assertIn('behind the actors', ' '.join(worlds.check({'landmarks': [{'kind': 'castle', 'x': 0, 'y': 1}]})))
        self.assertIn('place.look', ' '.join(stage.validate(tale(place={'kind': 'open', 'look': 'mud'}))))
        self.assertIn('anime or game place', ' '.join(stage.validate(tale(place={'kind': 'town', 'look': 'candy'}))))

    def test_a_look_keeps_light_and_dark_apart(self):
        for look in worlds.LOOKS:
            dark, light = (sum(worlds._tinted((v,) * 3, look)) for v in (.1, .8))
            self.assertGreater(light, dark * 2, look)

    def test_running_is_faster_than_walking(self):
        self.assertLess(stage.walk_time(1., 6., True), stage.walk_time(1., 6.))


class NoteTests(unittest.TestCase):
    def test_notes_are_kept_and_trimmed(self):
        kept = daily_loop.normalize_presets({'world_note': ' ninja   village \n exam arc ', 'creature_note': 'x' * 2000, 'genre_blend': 'action'})
        self.assertEqual((kept['world_note'], len(kept['creature_note']), kept['genre_blend']), ('ninja village\nexam arc', 1200, 'action'))

    def test_a_paused_sync_sends_nothing(self):
        with tempfile.TemporaryDirectory() as folder, mock.patch.object(data_sync, 'PAUSED', Path(folder) / 'PAUSED'), mock.patch.object(data_sync, 'git') as git:
            data_sync.PAUSED.write_text('x')
            data_sync.sync()
            git.assert_not_called()


if __name__ == '__main__':
    unittest.main()

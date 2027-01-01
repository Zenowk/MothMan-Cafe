"""Disposable speech fixtures: no connections, models, project takes or credential store."""
from dataclasses import replace
from io import BytesIO
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

import numpy as np
import soundfile as sf

import audio
import check
import review_speech as speech
from stories import Episode


def tone(seconds=.8, freq=440, level=.18):
    t = np.arange(round(24000 * seconds)) / 24000
    f = BytesIO()
    sf.write(f, level * np.sin(2 * np.pi * freq * t), 24000, format='WAV', subtype='PCM_16')
    return f.getvalue()


class SpeechTests(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.line = 'Look up, the sign says stop.'
        self.ep = Episode('fixture', 'Speech test', None, 61, [(0, self.line), (2, 'We stop.')], '', '',
                          voice_directions={0: 'Read quietly.'})
        self.profile = dict(provider='custom', destination='https://example.invalid/voice', model='fixture-tts',
                            format='speech', voices=['alto'], controls=['instructions', 'speed'],
                            speech_prefix='Only the transcript. ', version='version-one')
        self.speak = Mock(return_value=tone())
        module = SimpleNamespace(speak=self.speak, profile=lambda name, purpose: self.profile)
        self.enterContext(patch.dict(sys.modules, review_providers=module))
        self.enterContext(patch.object(speech, 'ROOT', self.root))
        self.enterContext(patch.object(speech, '_previews', {}))
        self.enterContext(patch.object(speech, 'get_episode', lambda _: self.ep))
        self.card = {'profile':'speech-fixture', 'voice':'alto', 'emotion':'calm', 'speed':1.1,
                     'pronunciation':'sign=sine'}

    def call(self, action, **data):
        return speech.dispatch(action, {'episode':self.ep.id, 'cue':0, **data})

    def preview(self, slot='A', **changes):
        state = self.call('state')
        params = dict(slot=slot, settings={**self.card, **changes}, version=state['version'],
                      profile_version=self.profile['version'])
        view = self.call('preview', **params)
        return view, dict(**params, token=view['token'], confirmed=True)

    def generate(self, slot='A', **changes):
        return self.call('generate', **self.preview(slot, **changes)[1])

    def accept(self, **changes):
        return self.call('accept', **{'slot':'A', 'version':self.call('state')['version'],
                                       'confirmed':True, 'reviewed':True, **changes})

    def test_confirmation_bound_to_exact_request_and_source(self):
        view, params = self.preview()
        self.assertEqual(view['request']['text'], 'Look up, the sine says stop.')
        self.assertEqual(view['request']['instructions'], 'Only the transcript. Read quietly.\nEmotion: calm')
        self.assertTrue(view['remote'])
        self.assertFalse(speech.revision_path(self.ep).exists())
        with self.assertRaisesRegex(ValueError, 'confirm'):
            self.call('generate', **{**params, 'confirmed': False})
        with self.assertRaisesRegex(ValueError, 'confirm'):
            self.call('generate', **{**self.preview()[1], 'settings': {**self.card, 'emotion':'sad'}})
        params = self.preview()[1]
        self.profile['destination'] = 'https://example.invalid/other'
        with self.assertRaisesRegex(ValueError, 'confirm'):
            self.call('generate', **params)
        params = self.preview()[1]
        self.profile['version'] = 'new'
        with self.assertRaisesRegex(ValueError, 'profile'):
            self.call('generate', **params)
        params = self.preview()[1]
        self.ep = replace(self.ep, voice_directions={0:'Different note.'})
        with self.assertRaisesRegex(ValueError, 'changed'):
            self.call('generate', **params)
        self.ep = replace(self.ep, opening_policy='exact', opening_prefix='A different prefix')
        with self.assertRaisesRegex(ValueError, 'Script check failed'):
            self.generate()
        self.speak.assert_not_called()

    def test_matched_audio_selection_and_cache_do_not_depend_on_credentials(self):
        view, params = self.preview()
        state = self.call('generate', **params)
        self.assertEqual(self.speak.call_args.args[2], view['request']['text'])
        self.assertEqual(self.speak.call_args.kwargs['instructions'], 'Read quietly.\nEmotion: calm')
        self.assertEqual(self.speak.call_args.kwargs['speed'], 1.1)
        with self.assertRaises(ValueError):
            self.call('generate', **params)
        self.profile['version'] = 'version-two'
        view, params = self.preview('B', gain=-6)
        self.assertTrue(view['cached'])
        self.assertFalse(view['remote'])
        state = self.call('generate', **params)
        self.speak.assert_called_once()
        for p in self.root.rglob('*.json'):
            self.assertNotIn('version-', p.read_text(encoding='utf8'))
        with self.assertRaisesRegex(ValueError, 'Listen'):
            self.accept(reviewed=False)
        self.accept()
        a, cues = speech.accepted(self.ep)[0]
        self.assertEqual(' '.join(c[2] for c in cues), self.line.upper())
        self.accept(slot='B')
        b, _ = speech.accepted(self.ep)[0]
        self.assertAlmostEqual(float(abs(a).max() / abs(b).max()), 10**.3, places=5)
        self.speak.return_value = tone(.9, 150)
        slots = self.generate('A', emotion='brisk')['slots']
        self.assertEqual(self.speak.call_count, 2)
        levels = []
        for take in slots.values():
            wav, rate = sf.read(speech.preview_path(take['preview']))
            self.assertEqual(rate, 48000)
            levels.append(speech._loudness(wav))
        self.assertAlmostEqual(*levels, places=3)
        with self.assertRaises(ValueError):
            speech.preview_path('../anything')
        with patch.object(audio, '_clip', side_effect=AssertionError('selected take regenerated')):
            stem, cues = audio._speech(None, [(0, self.line)], 2, selected=speech.accepted(self.ep))
        np.testing.assert_array_equal(stem[:len(b)], b)
        self.assertEqual(cues[0][0], 0)

    def test_failed_or_late_response_never_replaces_a_good_take(self):
        good = self.generate()['slots']['A']
        self.accept()
        before = speech.revision_path(self.ep).read_bytes()
        for voice, data, error in [('slow', tone(2), 'needs'), ('loud', tone(level=1), 'clips'),
                                   ('quiet', tone(level=0), 'Silent'), ('bad', b'bad', 'WAV')]:
            self.speak.return_value = data
            with self.assertRaisesRegex(ValueError, error):
                self.generate(emotion=voice)
            self.assertEqual(self.call('state')['slots']['A'], good)
        def late(*args, **kwargs):
            self.profile['version'] = 'changed'
            return tone(.7)
        self.speak.side_effect = late
        with self.assertRaisesRegex(ValueError, 'profile'):
            self.generate(emotion='late')
        self.assertEqual(self.call('state')['slots']['A'], good)
        self.assertEqual(speech.revision_path(self.ep).read_bytes(), before)
        path = speech._cache(good['key']).with_suffix('.wav')
        path.write_bytes(tone())
        with self.assertRaisesRegex(ValueError, 'changed'):
            speech.accepted(self.ep)

    def test_offline_kokoro_uses_native_speed_and_keeps_notes_out_of_spoken_text(self):
        self.card = {'profile':'kokoro', 'voice':'adam', 'speed':1.25}
        def perform(text, phones, speed):
            self.assertEqual((text, speed), (self.line, 1.25))
            x = sf.read(BytesIO(tone()), dtype='float32')[0]
            return x, np.ones(len(phones) + 2), range(len(phones))
        with patch.object(audio.Narrator, 'take', side_effect=perform) as local:
            a = self.generate()['slots']['A']
            b = self.generate('B', gain=-3)['slots']['B']
            self.assertEqual(a['key'], b['key'])
            local.assert_called_once()
        self.accept()
        self.assertEqual(' '.join(c[2] for c in speech.accepted(self.ep)[0][1]), self.line.upper())
        self.speak.assert_not_called()

    def test_cancel_during_synthesis_does_not_install_or_cache_late_reply(self):
        view, params = self.preview()
        def delayed(*args, **kwargs):
            self.call('cancel', token=view['token'])
            return tone()
        self.speak.side_effect = delayed
        with self.assertRaisesRegex(ValueError, 'stopped'):
            self.call('generate', **params)
        self.assertFalse(self.call('state')['slots'])
        self.assertFalse(self.preview()[0]['cached'])

    def test_recorded_performance_requires_explicit_replacement_and_can_be_restored(self):
        path = self.root / 'human.wav'
        original = tone(.6)
        path.write_bytes(original)
        self.ep = replace(self.ep, recordings={0: str(path)})
        self.generate()
        with self.assertRaisesRegex(ValueError, 'recording'):
            self.accept()
        self.assertFalse(speech.accepted(self.ep))
        self.accept(replace_recording=True)
        self.assertEqual(len(speech.accepted(self.ep)[0][0]), int(.8 * audio.RATE))
        self.assertEqual(path.read_bytes(), original)
        path.write_bytes(tone(.5))
        with self.assertRaisesRegex(ValueError, 'changed'):
            speech.accepted(self.ep)
        self.accept(slot=None)
        self.assertFalse(speech.accepted(self.ep))
        stem, _ = audio._speech(None, [(0,self.line)], 2, recordings=self.ep.recordings)
        self.assertFalse(stem[audio.RATE//2:].any())
        self.assertTrue(stem[:audio.RATE//2].any())

    def test_speaker_defaults_and_cue_overrides_remain_separate(self):
        version = self.call('state')['version']
        state = self.call('save', version=version, scope='speaker', settings=self.card,
                          profile_version=self.profile['version'])
        local = dict(profile='kokoro', voice='mom', speed=.95, gain=-3)
        override = self.call('save', version=state['version'], scope='cue', settings=local)
        self.assertEqual(override['override']['voice'], 'mom')
        second = self.call('state', cue=1)
        self.assertEqual(second['card']['emotion'], 'calm')
        self.assertIsNone(second['override'])
        self.profile['controls'] = []
        with self.assertRaisesRegex(ValueError, 'speed'):
            self.preview()
        with self.assertRaisesRegex(ValueError, 'directions'):
            self.call('preview', version=override['version'], slot='A', settings={**local, 'pitch':'high'})
        self.speak.assert_not_called()

    def test_audition_policy_and_multi_group_alignment(self):
        prefix = 'The green light turns red before'
        text = f'{prefix} noon.'
        path = self.root / 'line.txt'
        path.write_text(text, encoding='utf8')
        self.ep = replace(self.ep, opening_policy='exact', opening_prefix=prefix, script=[(0, text)])
        with self.assertRaises(ValueError):
            audio.audition(path, ['classic'], opening='exact', prefix='Another phrase')
        with self.assertRaises(ValueError):
            audio.audition(path, ['classic'], opening='exact', prefix='')
        x = np.full(4800, .1, 'f4')
        with patch.object(audio, 'Path', return_value=self.root), patch.object(audio, 'get_episode', return_value=self.ep), \
                patch.object(audio, '_clip', return_value=(x, None, None, None)):
            audio.audition(path, ['classic'], opening='free')
            audio.audition(path, ['classic'], episode=self.ep.id)
        self.generate()
        self.accept()
        _, captions = speech.accepted(self.ep)[0]
        self.assertLess(len(captions[0][2]), len(prefix))
        self.assertEqual(check.check_captions(self.ep, captions), (0, 0))


    def test_remote_synthesis_with_new_tts_providers_and_custom_voices(self):
        # ElevenLabs: preset voices plus custom voice ID and resolved destination preview.
        self.profile = dict(
            provider='elevenlabs',
            destination='https://api.elevenlabs.io/v1/text-to-speech/{voice}?output_format=pcm_24000',
            model='eleven_multilingual_v2',
            format='elevenlabs',
            voices=['21m00Tcm4TlvDq8ikWAM'],
            custom_voice=True,
            controls=['speed'],
            speech_prefix='',
            version='el-v1',
        )
        self.card = {'profile': 'el-profile', 'voice': 'customClonedVoice99', 'speed': 1.05}
        view, params = self.preview()
        self.assertEqual(
            view['request']['destination'],
            'https://api.elevenlabs.io/v1/text-to-speech/customClonedVoice99?output_format=pcm_24000',
        )
        state = self.call('generate', **params)
        self.assertEqual(state['slots']['A']['request']['voice'], 'customClonedVoice99')
        self.assertEqual(self.speak.call_args.kwargs['voice'], 'customClonedVoice99')
        self.assertEqual(self.speak.call_args.kwargs['speed'], 1.05)
        with self.assertRaisesRegex(ValueError, 'voice ID'):
            self.preview(voice='../bad?x=1')

        # OpenAI HTTP TTS (gpt-4o-mini-tts): fixed voice list with instructions and speed.
        self.profile = dict(
            provider='openai',
            destination='https://api.openai.com/v1/audio/speech',
            model='gpt-4o-mini-tts',
            format='speech',
            voices=['alloy', 'nova', 'onyx'],
            custom_voice=False,
            controls=['instructions', 'speed'],
            speech_prefix='',
            version='oa-v1',
        )
        self.card = {'profile': 'oa-tts', 'voice': 'nova', 'emotion': 'tense', 'speed': 0.95}
        state = self.generate(slot='B')
        self.assertEqual(state['slots']['B']['request']['format'], 'speech')
        self.assertEqual(self.speak.call_args.kwargs['voice'], 'nova')
        self.assertEqual(self.speak.call_args.kwargs['instructions'], 'Read quietly.\nEmotion: tense')
        self.assertEqual(self.speak.call_args.kwargs['speed'], 0.95)
        with self.assertRaisesRegex(ValueError, 'voice'):
            self.preview(voice='not-an-openai-voice')

        # Azure Speech SSML: custom voice ID and speed without instructions.
        self.profile = dict(
            provider='azure_speech',
            destination='https://eastus.tts.speech.microsoft.com/cognitiveservices/v1',
            model='neural',
            format='azure_ssml',
            voices=['en-US-AriaNeural'],
            custom_voice=True,
            controls=['speed'],
            speech_prefix='',
            version='az-v1',
        )
        self.card = {'profile': 'az-tts', 'voice': 'en-GB-RyanNeural', 'speed': 1.15}
        state = self.generate(slot='A')
        self.assertEqual(state['slots']['A']['request']['format'], 'azure_ssml')
        self.assertEqual(self.speak.call_args.kwargs['voice'], 'en-GB-RyanNeural')
        self.assertEqual(self.speak.call_args.kwargs['speed'], 1.15)
        self.accept(slot='A')
        self.assertIn(0, speech.accepted(self.ep))

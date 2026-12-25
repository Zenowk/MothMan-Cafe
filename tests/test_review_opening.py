"""Spoken openings are not seed starters or single-caption literals."""
from dataclasses import replace
from pathlib import Path
import unittest

import numpy as np
import soundfile as sf

import audio
import check
import editor
import review_app as app
from review_fixture import studio
import review_prompts as prompts
from review_store import write_json
import stories


class OpeningTests(unittest.TestCase):
    def test_card_to_writer_script_recording_and_render_captions(self):
        cases = [('default', '', 'In this town, start here.'), ('exact', 'Today,', 'Today, start here.'),
                 ('exact', 'For this test start with the yellow key,', 'For this test start with the yellow key, now.'),
                 ('free', '', 'Start here.'), ('default', '', 'In this town, look.')]
        with studio(split=True) as base:
            take = Path('reference.wav')
            sf.write(take, .18 * np.sin(np.arange(24000)*.05), 24000)
            ids = []
            for i, (policy, prefix, hook) in enumerate(cases):
                with self.subTest(opening=policy, prefix=prefix):
                    pid = f'card-{i}'
                    ids.append(pid)
                    card = dict.fromkeys(prompts.PITCH_FIELDS, 'Sample')
                    card.update(id=pid, title=pid, opening_policy=policy, opening_prefix=prefix,
                                hook=hook, intro_seed='A different starter,')
                    status, result = app.handle_upsert_pitch(card)
                    self.assertEqual(status, 200, result)
                    reloaded = app._load_pitches()[-1]
                    self.assertEqual(reloaded['opening_policy'], policy)
                    self.assertEqual(reloaded['hook'], hook)
                    code, changed = app.handle_upsert_pitch({**reloaded, 'notes':'changed'})
                    self.assertEqual(code, 200)
                    pc = {'draftPitch':changed['pitch'],'starter':card['intro_seed'],'premise':'start here.',
                          'opening_policy':policy,'opening_prefix':prefix}
                    unselected = app._post_workspace('prompts','creator',{'pc':pc})
                    self.assertNotIn('final',unselected)
                    self.assertNotIn('intake',unselected)
                    with self.assertRaisesRegex(ValueError,'changed'):
                        app._post_workspace('prompts','creator',{'pc':pc,'selection':result['pitch']['revision']})
                    outcome = app._post_workspace('prompts','creator',{'pc':pc,'selection':changed['pitch']['revision']})
                    self.assertIn('Producer',outcome['intake'])
                    self.assertIn(hook, outcome['final'])
                    self.assertIn(prompts.opener(card), outcome['research'])
                    self.assertIn(prompts.opener(card), outcome['final'])
                    ep = replace(base, script=[(0, hook)], opening_policy=policy, opening_prefix=prefix)
                    stories.EPISODES[ep.id] = ep
                    labels, _ = check.check_script(ep)
                    stem, cues = audio._speech(None, ep.script, ep.duration, recordings={0:str(take)})
                    check.check_captions(ep, cues, labels)
                    self.assertEqual(' '.join(c[2] for c in cues), hook.upper())
                    path = stories.audio_dir(ep.id) / 'captions.json'
                    write_json(path, cues)
                    self.assertEqual(editor.load_captions(ep.id), cues)
                    self.assertGreater(np.max(stem), .01)
                    if len(prefix)>16:
                        self.assertNotIn(prefix.upper(), cues[0][2])
                        cues[1][2]='WRONG'
                        write_json(path,cues)
                        with self.assertRaisesRegex(ValueError,'Captions differ'):
                            editor.load_captions(ep.id)
                    self.assertIn(prompts.opener(card),prompts.review_prompt(ep,'script',[],app._script_handoff(),'retake',0))
            brief = app._write_script_brief(ids).read_text()
            for policy, prefix, line in cases:
                self.assertIn(line, brief)
            self.assertIn('A shortlist is not',brief)
            self.assertIn('Writer',brief)
            self.assertIn('Producer',brief)
            self.assertNotIn('Start each part at zero with "In this town,"',brief)
            with self.assertRaisesRegex(ValueError,'five distinct'):
                app._write_script_brief(ids[:4])

    def test_legacy_and_invalid_policy_and_zero_start(self):
        with studio() as ep:
            data = {'id':'original','title':'Test','hook':'In this town, begin.'}
            write_json(app.PITCHES_FILE,[data])
            self.assertEqual(prompts.opening(data)['opening_prefix'],'In this town,')
            self.assertEqual(app.handle_upsert_pitch({**data,'opening_policy':'exact','opening_prefix':' '})[0],400)
            self.assertEqual(app._load_pitches(),[data])
            self.assertEqual(app.handle_upsert_pitch({**data,'opening_policy':'free','hook':'Begin.'})[0],200)
            for style, override, expected in [('roblox',None,'In this town,'),('roblox',False,''),
                                               ('lowpoly',None,''),('analog',True,'In this town,')]:
                story=replace(ep, opening_policy='default',style=style,require_town_hook=override)
                self.assertEqual(story.spoken_prefix,expected)
            for story in [replace(ep,opening_policy='exact',opening_prefix=''),
                          replace(ep,opening_policy='exact',opening_prefix='Missing,'),
                          replace(ep,script=[(.01,'Spoken')]), replace(ep,script=[(0,'One'),(0,'Two')]),
                          replace(ep,script=[(0,'')]), replace(ep,duration=59)]:
                with self.assertRaises(ValueError):
                    check.check_script(story)
            with self.assertRaises(ValueError):
                audio.audition(_textfile(), [], opening='exact',prefix='')
            with self.assertRaises(ValueError):
                prompts.creator_prompts({'starter':'Not a phrase','opening_policy':'exact','opening_prefix':''},None,[])
            self.assertFalse(app._script_handoff())
            with self.assertRaisesRegex(ValueError, 'Single-agent'):
                app._write_script_brief([])

    def test_draft_reloads_without_mutating_the_catalog_or_renewing_approval(self):
        with studio() as ep:
            call=app._WORKSPACE.dispatch
            draft=call('opening',{'episode':ep.id,'source':stories.source_revision(ep),'opening_policy':'exact',
                     'opening_prefix':'This is a long opening with', 'intro_seed':'Start,',
                     'text':'This is a long opening with a mark.'})
            effective=stories.get_episode(ep.id)
            self.assertEqual(effective.spoken_prefix,'This is a long opening with')
            self.assertNotEqual(effective.script[0],ep.script[0])
            self.assertEqual(app.build_snapshot()['episodes'][0]['script_status'],'wfa')
            call('undo-draft',{'episode':ep.id,'source':stories.source_revision(effective),**draft})
            self.assertEqual(stories.get_episode(ep.id).script,ep.script)
            self.assertEqual(app._read_vault_frontmatter(ep.slug)['script_status'],'wfa')
            stories.EPISODES[ep.id]=replace(ep,script=[(0,'Catalog changed.')])
            self.assertEqual(stories.get_episode(ep.id).script[0][1],'Catalog changed.')
            self.assertTrue(app.build_snapshot()['episodes'][0]['detached'])


def _textfile():
    path=Path('audition.txt')
    path.write_text('Test.')
    return path

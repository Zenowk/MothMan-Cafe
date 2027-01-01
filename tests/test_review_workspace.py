"""Run against temporary work, vault and review folders. No billable inference."""
from base64 import b64encode, b64decode
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from http.client import HTTPConnection
import json
from pathlib import Path
from threading import Event, Thread
import unittest
from unittest.mock import patch

import check
import publish
import review_app as app
from review_fixture import studio, selection, retakes
import review_media as media
import review_prompts as prompts
import review_providers as providers
import review_skills as skills
import stories


class Conversation:
    def __init__(self, ep=None, skill='script-review', pitch=''):
        self.scope={'episode':ep.id if ep else '', 'pitch':pitch}
        self.thread=app._WORKSPACE.dispatch('open',{**self.scope,'skill':skill})['thread']

    def call(self,action,**fields):
        body={**self.scope, 'thread':self.thread['id'],'version':self.thread['version'],**fields}
        result=app._WORKSPACE.dispatch(action,body)
        if 'thread' in result:
            self.thread=result['thread']
        return result

    def prepare(self,**fields):
        draft={**self.thread['draft'], **fields}
        self.call('save',draft=draft)
        return self.call('preview')

    def accept_reply(self,data,preview=None):
        ticket=(preview or self.call('preview'))['ticket']
        self.call('import',ticket=ticket,response=json.dumps(data))
        return self.thread['turns'][-1]


def cue(ep,i):
    return {'kind':'cue','index':i,'revision':stories.source_revision(ep)}


def proposal(kind,target,after):
    return {'title':'Revision','evidence':f'{target} needs a clearer stress.', 'check':'Compare the same cue.',
            'preserve':'timing','decision':'Choose the wording.',
            'changes':[{'target':target,'type':kind,'after':after}]}


class WorkspaceTests(unittest.TestCase):
    def test_offline_directed_retake_stays_a_note_in_both_role_modes(self):
        for split in (False,True):
            with self.subTest(split=split),studio(cut=True,split=split) as ep:
                folder=stories.review_dir(ep.id)
                clip=folder/'TikTok.mp4'
                original={f:publish._sha256(f) for f in folder.iterdir()}
                before=app._read_vault_frontmatter(ep.slug)
                notes=app._load_notes(ep.slug)
                c=Conversation(ep,'targeted-retake')
                with patch.object(providers,'generate',side_effect=AssertionError('Offline')):
                    preview=c.prepare(items=selection(ep),request='Make @F1 clearer muted. {{audio}}',
                                      protected=['dialogue','music'])
                    self.assertEqual([i['ref'] for i in preview['manifest']],['R1','F1','A1'])
                    for token in ('00:12.400','00:15.000','[F1]','[A1]','{{audio}}','dialogue','music'):
                        self.assertIn(token,preview['prompt'])
                    for token in (ep.script[0][1],notes[0]['text'],str(clip),'base64','work/'):
                        self.assertNotIn(token,preview['prompt'])
                    self.assertEqual('Producer' in preview['prompt'],split)
                    self.assertEqual('Writer' in preview['prompt'],split)
                    self.assertEqual(Conversation(ep).thread['draft'],c.thread['draft'])
                    turn=c.accept_reply(retakes(),preview)
                    c.call('apply',turn=turn['id'],option=1,checked=[0])
                    reopened=Conversation(ep)
                    self.assertEqual(reopened.thread['turns'][0]['status'],'applied')
                    actual=app._load_notes(ep.slug)
                    self.assertEqual(actual[:-1],notes)
                    self.assertEqual(actual[-1]['anchor'],'00:12.400 to 00:15.000')
                    self.assertEqual(actual[-1]['text'],retakes()['proposals'][1]['changes'][0]['after'])
                    self.assertEqual(app.build_inbox()['videos_retake'][0]['id'],ep.id)
                    self.assertEqual(app._read_vault_frontmatter(ep.slug),before)
                    self.assertEqual({f:publish._sha256(f) for f in folder.iterdir()},original)
                    self.assertFalse(stories.publish_dir(ep.id).exists())
                    app._append_note(ep.slug,'video','Later','Keep me')
                    reopened.call('undo',turn=turn['id'])
                    self.assertEqual([n['text'] for n in app._load_notes(ep.slug)],[notes[0]['text'],'Keep me'])
                    other=reopened.accept_reply(retakes())
                    reopened.call('reject',turn=other['id'])
                    with self.assertRaisesRegex(ValueError,'pending'):
                        reopened.call('apply',turn=other['id'],option=0,checked=[0])
                    stale=reopened.accept_reply(retakes())
                    clip.write_bytes(b'new revision')
                    with self.assertRaisesRegex(ValueError,'changed'):
                        reopened.call('apply',turn=stale['id'],option=0,checked=[0])
                    self.assertEqual(app._read_vault_frontmatter(ep.slug),before)

    def test_checked_cue_diff_undo_and_independent_gates(self):
        with studio(cut=True) as ep:
            c=Conversation(ep)
            plan=c.prepare(items=[cue(ep,1),cue(ep,2)], request='Simplify these lines.', mode='revise')
            self.assertNotIn(ep.script[0][1],plan['prompt'])
            p=proposal('cue','C1','Count slowly.')
            p['changes'].append({'type':'cue','target':'C2','after':'Check again.'})
            turn=c.accept_reply({'proposals':[p]},plan)
            self.assertEqual(turn['proposals'][0]['changes'][0]['before'],ep.script[1][1])
            with self.assertRaises(ValueError):
                c.call('apply',turn=turn['id'],option=0,checked=[])
            c.call('apply',turn=turn['id'],option=0,checked=[1])
            current=stories.get_episode(ep.id)
            self.assertEqual(current.script[1],ep.script[1])
            self.assertEqual(current.script[2],(12.4,'Check again.'))
            self.assertEqual(app._episode_payload(current)['gates'],{'script':False,'storyboard':False,'motion':False})
            self.assertEqual(app.handle_video_approve(ep.id,{})[0],409)
            self.assertIn('review draft or voice takes',app._episode_payload(current)['stale_sources'])
            c.call('undo',turn=turn['id'])
            self.assertEqual(stories.get_episode(ep.id).script,ep.script)
            self.assertEqual(app._read_vault_frontmatter(ep.slug)['script_status'],'wfa')
            self.assertEqual(app.handle_script_decision(ep.id,{'decision':'approved'})[0],200)
            gate={'confirmed':True,'source':stories.source_revision(ep)}
            with self.assertRaises(ValueError):
                app._gate_decision(ep, {**gate,'stage':'motion'})
            app._gate_decision(ep,{**gate,'stage':'storyboard'})
            self.assertFalse(app._episode_payload(ep)['gates']['motion'])
            app._gate_decision(ep,{**gate,'stage':'motion'})
            self.assertTrue(app._episode_payload(ep)['gates']['motion'])
            (stories.review_dir(ep.id)/'storyboard.jpg').write_bytes(b'changed')
            self.assertFalse(app._episode_payload(ep)['gates']['motion'])
            self.assertFalse(stories.publish_dir(ep.id).exists())

    def test_ask_and_tools_are_scoped_and_cannot_escalate(self):
        with studio() as ep:
            c=Conversation(ep)
            plan=c.prepare(items=[cue(ep,1)],request='Check @C1.',mode='ask')
            with self.assertRaisesRegex(ValueError,'Read-only'):
                c.accept_reply({'proposals':[proposal('cue','C1','New text')]},plan)
            for tool in ('shell','approve','publish','scrap','delete'):
                with self.assertRaises(ValueError):
                    c.call('tool',tool=tool,target='C1')
            with self.assertRaises(ValueError):
                c.call('tool',tool='transcript',target='C2')
            c.call('tool',tool='transcript',target='C1')
            self.assertIn(ep.script[1][1],c.thread['events'][-1]['result'])
            self.assertNotIn(ep.script[2][1],c.thread['events'][-1]['result'])
            t=c.accept_reply({'answer':'Read it slowly.'})
            with self.assertRaisesRegex(ValueError,'pending'):
                c.call('apply',turn=t['id'],option=0,checked=[0])
            old=c.thread['id']
            c.call('branch',turn=t['id'])
            self.assertNotEqual(c.thread['id'],old)
            c.call('rename',name='Timing')
            follow=c.prepare(request='Why?',pinned=[t['id']])
            self.assertIn('Read it slowly.',follow['prompt'])
            c.call('restore',turn=t['id'])
            self.assertEqual(c.thread['draft']['request'],'Check @C1.')
            c.call('delete')
            self.assertEqual(c.thread['id'],old)
            with self.assertRaisesRegex(ValueError,'not in this tray'):
                c.prepare(request='Use @C2')

    def test_stale_draft_cannot_touch_other_cues_or_approvals(self):
        with studio() as ep:
            c=Conversation(ep)
            with self.assertRaisesRegex(ValueError,'locks'):
                c.prepare(request='Rewrite it.',items=[cue(ep,1)],protected=['dialogue'])
            c.prepare(protected=[])
            with self.assertRaisesRegex(ValueError,'evidence'):
                c.accept_reply({'proposals':[proposal('cue','C2','Other text')]})
            with self.assertRaisesRegex(ValueError,'out-of-scope'):
                c.accept_reply({'proposals':[{**proposal('cue','C2','Other text'),'evidence':'C1 needs tightening.'}]})
            turn=c.accept_reply({'proposals':[proposal('cue','C1','New text')]})
            stories.EPISODES[ep.id]=replace(ep,script=[(0,'New opening.')])
            with self.assertRaisesRegex(ValueError,'source changed'):
                c.call('apply',turn=turn['id'],option=0,checked=[0])
            self.assertFalse(stories.draft_path(ep.id).exists())
            self.assertEqual(app._read_vault_frontmatter(ep.slug)['script_status'],'approved')

    def test_private_skills_can_be_versioned_without_rewriting_bundle(self):
        with studio():
            catalog=skills.dispatch('list',{})
            original=skills.get('targeted-retake')
            copy={**original,'name':'Tight framing', 'defaults':{**original['defaults'],'tone':'calm'}}
            created=skills.dispatch('save',{'skill':copy,'revision':catalog['revision']})
            key=created['id']
            with self.assertRaisesRegex(ValueError,'changed'):
                skills.dispatch('save',{'skill':original,'revision':catalog['revision']})
            edited=skills.dispatch('save',{'id':key,'skill':{**copy,'enabled':False},'revision':created['revision']})
            with self.assertRaisesRegex(ValueError,'enabled'):
                skills.get(key)
            restored=skills.dispatch('reset',{'id':key,'revision':edited['revision']})
            order=[s['id'] for s in restored['skills']][::-1]
            result=skills.dispatch('order',{'order':order,'revision':restored['revision']})
            self.assertEqual(result['skills'][0]['id'],key)
            self.assertEqual(skills.get(key)['defaults']['tone'],'calm')
            self.assertEqual(skills.get('targeted-retake'),original)
            self.assertFalse(skills.dispatch('history',{'id':key})['versions'][1]['enabled'])

    def test_template_combinations_and_nonrecursive_literals(self):
        skill=skills.get('targeted-retake')
        for frame in (True,False):
            for audio in (True,False):
                values={'selection.start':0,'selection.end':15,'episode.title':'Test',
                        'creator.request':'Keep {{creator.locks}} and {{#if x}} literal.', 'creator.locks':'Sound'}
                if frame:values.update(frames='[F1]',region='center')
                if audio:values['audio']='[A1]'
                output=skills.render(skill,values)
                self.assertIn('00:00.000',output)
                self.assertIn('Keep {{creator.locks}} and {{#if x}} literal.',output)
                self.assertEqual('[F1]' in output,frame)
                self.assertEqual('[A1]' in output,audio)
        for template in ('{{path}}','{{#if audio}}{{#if frames}}{{/if}}{{/if}}','{{a.b()}}','{{/if}}','{{cue.text'):
            with self.assertRaises(ValueError):skills.expand(template,{})
        with self.assertRaisesRegex(ValueError,'region'):
            skills.render(skill,{**values,'frames':'[F1]'})
        with self.assertRaises(ValueError):skills.expand('{{selection.start}}',{'selection.start':'0'})
        self.assertEqual(skills.timecode(59.9998),'01:00.000')

    def test_partial_out_of_bounds_and_wrong_types_rejected_without_writes(self):
        with studio(cut=True) as ep:
            c=Conversation(ep,'targeted-retake')
            items=selection(ep)
            plan=c.prepare(items=items,request='Fix this.',locks='dialogue and music')
            for change in ({'type':'approve'},{'end':15.01},{'start':12.399},{'start':15},
                           {'start':True},{'target':'R2'},{'target':' R1 '},{'after':''},{'publish':True}):
                bad=retakes()
                bad['proposals'][1]['changes'][0].update(change)
                with self.assertRaises(ValueError):c.accept_reply(bad)
            for fields in ({'evidence':'F10 is small.'},{'preserve':'dialogue and musical score'}):
                bad=retakes();bad['proposals'][0].update(fields)
                with self.assertRaises(ValueError):c.accept_reply(bad)
            with self.assertRaisesRegex(ValueError,'duplicate'):
                prompts.validate_response('{"question":"First?","question":"Second?"}',plan)
            with self.assertRaisesRegex(ValueError,'outside'):
                c.accept_reply({'tool':'frame','target':'A1'})
            self.assertEqual(c.accept_reply({'tool':'frame','target':'R1'})['target'],'R1')
            bad=retakes();bad['proposals'][1].pop('evidence')
            with self.assertRaises(ValueError):c.accept_reply(bad)
            with self.assertRaises(ValueError):c.accept_reply({'proposals':[bad['proposals'][0]]*2})
            self.assertEqual([t['status'] for t in Conversation(ep).thread['turns']],['read'])
            self.assertEqual(len(app._load_notes(ep.slug)),1)
            self.assertNotIn('approval_state',plan['prompt'])

    def test_pins_use_decoded_cut_length_not_script_duration(self):
        with studio(cut=True) as ep:
            scope={'episode':ep.id,'track':'tiktok'}
            timeline=media.dispatch('timeline',scope)
            bound=timeline['duration']
            self.assertLess(bound,ep.duration)
            scope['revision']=timeline['revision']
            pin=media.dispatch('select',{**scope,'kinds':['pin'],'start':12.4})['items'][0]
            c=Conversation(ep,'video-critic')
            c.prepare(items=[pin],request='Check the last few seconds.')
            change=proposal('retake','P1','Hold the key in frame.')
            edit=change['changes'][0]
            for start,end in [(12.401,15),(12.4,bound+.001)]:
                edit.update(start=start,end=end)
                with self.assertRaisesRegex(ValueError,'time bounds'):c.accept_reply({'proposals':[change]})
            edit.update(start=12.4,end=bound)
            turn=c.accept_reply({'proposals':[change]})
            self.assertEqual(turn['proposals'][0]['changes'][0]['end'],bound)
            before=app._load_notes(ep.slug)
            body={**scope,'text':'Hold still.'}
            for seconds in (-1,bound,True,None,'1junk',float('nan')):
                self.assertEqual(app.handle_video_retake(ep.id,{**body,'seconds':seconds})[0],400)
            self.assertEqual(app.handle_video_retake(ep.id,{**body,'seconds':1,'revision':'old'})[0],409)
            self.assertEqual(app._load_notes(ep.slug),before)
            self.assertEqual(app.handle_video_retake(ep.id,{**body,'seconds':12.437})[0],200)
            self.assertEqual(app._load_notes(ep.slug)[-1]['anchor'],'00:12.437')

    def test_pitch_and_voice_are_distinct_typed_changes(self):
        with studio() as ep:
            app.handle_upsert_pitch({'id':'a','title':'Old','hook':'Listen to this.'})
            c=Conversation(skill='pitch-revision',pitch='a')
            preview=c.prepare(request='Rename the idea.')
            turn=c.accept_reply({'proposals':[proposal('pitch','title','New')]},preview)
            c.call('apply',turn=turn['id'],option=0,checked=[0])
            self.assertEqual(app._load_pitches()[0]['title'],'New')
            c.call('undo',turn=turn['id'])
            self.assertEqual(app._load_pitches()[0]['title'],'Old')
            c=Conversation(ep,'voice-direction')
            preview=c.prepare(request='Stress the noun.',items=[cue(ep,0)])
            turn=c.accept_reply({'proposals':[proposal('voice','C1','Stress the noun.')]},preview)
            c.call('apply',turn=turn['id'],option=0,checked=[0])
            current=stories.get_episode(ep.id)
            self.assertEqual(current.voice_directions,{0:'Stress the noun.'})
            self.assertEqual(current.script,ep.script)
            self.assertEqual(app._read_vault_frontmatter(ep.slug)['script_status'],'approved')

    def test_brainstorm_minimums_and_pending_citations(self):
        with studio():
            c=Conversation(skill='media-researcher')
            c.prepare(request='A calibration exercise.',intro={'opening_policy':'free','intro_seed':'Inspiration',
                      'source_mode':'hybrid','media_refs':'Reference work'})
            batch={'brief':'One lane','research':'pending','sounds':['loud','quiet','muted'],
                   'hooks':[{'spoken':f'First {i}.','muted':'Prop'} for i in range(3)],
                   'cards':[{k:f'{k} {i}' for k in [*prompts.PITCH_FIELDS,'dilemma']} for i in range(5)]}
            for change in ({'sounds':[]},{'research':['https://unseen.example']},{'cards':batch['cards'][:4]},
                           {'cards':[batch['cards'][0]]*5},{'hooks':[]}):
                with self.assertRaises(ValueError):c.accept_reply({**batch,**change})
            t=c.accept_reply(batch)
            c.call('apply',turn=t['id'],option=0,checked=[1,3])
            self.assertEqual([p['title'] for p in app._load_pitches()],['title 1','title 3'])
            self.assertTrue(all(p['opening_policy']=='free' for p in app._load_pitches()))
            self.assertTrue(all(p['source_mode']=='hybrid' and p['media_refs']=='Reference work' for p in app._load_pitches()))
            self.assertFalse(Path('src/productions').exists())

    def test_text_only_and_unsupported_media_never_silently_drop(self):
        with studio(cut=True) as ep:
            c=Conversation(ep,'targeted-retake')
            items=selection(ep)
            text=media.dispatch('upload',{'episode':ep.id,'kind':'text','data':b64encode(b'Reviewed note').decode()})['item']
            profile={'id':'local','version':'v','model':'fixture','purpose':'agent','controls':[], 'media':[], 'usable':True}
            with patch.object(providers,'profiles',return_value=[profile]),patch.object(providers,'generate') as send:
                plan=c.prepare(profile='local',items=items,request='Check it.',locks='music')
                with self.assertRaisesRegex(ValueError,'cannot receive'):
                    c.call('run',ticket=plan['ticket'],confirmed=True)
                send.assert_not_called()
                plan=c.prepare(items=[items[0],text])
                self.assertFalse(plan['blocked'])
                self.assertIn('Reviewed note',plan['prompt'])
                self.assertNotIn('[F1]',plan['prompt'])
                self.assertNotIn('[A1]',plan['prompt'])
                profile['version']='v2'
                with self.assertRaisesRegex(ValueError,'Preview changed'):
                    c.call('run',ticket=plan['ticket'],confirmed=True)
                send.assert_not_called()

    def test_run_binds_ordered_bytes_consent_and_one_budgeted_repair(self):
        with studio(cut=True) as ep:
            c=Conversation(ep,'targeted-retake')
            items=selection(ep)
            bodies=[]
            def transport(config,key,payload,check):
                bodies.append(payload)
                output='Reply' if len(bodies)==1 else ('{' if len(bodies)==2 else json.dumps(retakes()))
                return json.dumps({'choices':[{'finish_reason':'stop','message':{'content':output}}],
                                   'usage':{'total_tokens':42}}).encode()
            with patch.object(providers,'_http',side_effect=transport):
                profile=providers.dispatch('save',dict(purpose='agent',provider='custom',model='fixture',name='Fixture',
                    base='http://127.0.0.1:9370',anonymous=True,local=True,media=['image','audio']))['profile']
                self.assertEqual(bodies,[])
                providers.dispatch('connect',{'id':profile['id'],'version':profile['version'],'consent':True})
                plan=c.prepare(items=items,request='Read muted.',locks='dialogue, music',profile=profile['id'],
                               settings={**c.thread['draft']['settings'],'calls':2,'tokens':2000})
                self.assertEqual(len(bodies),1)
                with self.assertRaisesRegex(ValueError,'confirmation'):
                    c.call('run',ticket=plan['ticket'])
                c.call('run',ticket=plan['ticket'],confirmed=True)
                self.assertEqual(len(bodies),3)
                blocks=bodies[-1]['messages'][0]['content']
                self.assertEqual(blocks[0]['text'],plan['prompt'])
                self.assertEqual(b64decode(blocks[1]['image_url']['url'].split(',')[1]),media.resolve(ep.id,items[1],True)[1])
                self.assertEqual(b64decode(blocks[2]['input_audio']['data']),media.resolve(ep.id,items[2],True)[1])
                self.assertEqual(sum(p['max_tokens'] for p in bodies[1:]),2000)
                self.assertEqual(c.thread['turns'][0]['usage'],[{'total_tokens':42}]*2)
                with self.assertRaises(ValueError):c.call('run',ticket=plan['ticket'],confirmed=True)
                self.assertEqual(len(bodies),3)

    def test_repair_cannot_resend_after_context_change(self):
        with studio() as ep:
            c=Conversation(ep)
            profile={'id':'p','version':'v','purpose':'agent','model':'test','controls':[],'media':[],'usable':True}
            def edit_during_call(*args,**kwargs):
                changed=Conversation(ep)
                changed.call('save',draft={**changed.thread['draft'],'request':'Use a different cue.'})
                return {'text':'{','usage':{}}
            with patch.object(providers,'profiles',return_value=[profile]),patch.object(providers,'generate',side_effect=edit_during_call) as send:
                plan=c.prepare(request='How long?',mode='ask',profile='p',items=[cue(ep,0)],
                               settings={**c.thread['draft']['settings'],'calls':2})
                with self.assertRaisesRegex(ValueError,'discarded'):
                    c.call('run',ticket=plan['ticket'],confirmed=True)
                self.assertEqual(send.call_count,1)
                self.assertFalse(Conversation(ep).thread['turns'])

    def test_stop_and_duplicate_submission_cannot_install_late_turn(self):
        with studio() as ep:
            started, finish=Event(),Event()
            def delayed(*args,**kwargs):
                started.set();finish.wait(3)
                return {'text':'{"answer":"Late"}','usage':{}}
            c=Conversation(ep)
            p={'id':'p','version':'v','purpose':'agent','model':'test','controls':[],'media':[],'usable':True}
            with patch.object(providers,'profiles',return_value=[p]),patch.object(providers,'generate',side_effect=delayed) as send:
                plan=c.prepare(request='How long?',mode='ask',profile='p',items=[cue(ep,0)])
                with ThreadPoolExecutor(max_workers=1) as pool:
                    job=pool.submit(c.call,'run',ticket=plan['ticket'],confirmed=True)
                    self.assertTrue(started.wait(2))
                    try:
                        with self.assertRaises(ValueError):c.call('run',ticket=plan['ticket'],confirmed=True)
                        c.call('stop')
                    finally:finish.set()
                    with self.assertRaisesRegex(ValueError,'discarded'):job.result(2)
                self.assertEqual(send.call_count,1)
                self.assertFalse(Conversation(ep).thread['turns'])

    def test_http_boundary_and_human_gates(self):
        with studio() as ep:
            server=app.serve(0,False)
            worker=Thread(target=server.serve_forever,kwargs={'poll_interval':.01},daemon=True)
            worker.start()
            try:
                host,port=server.server_address
                for headers in ({},{'Origin':'https://outside.example','X-Review-Token':app._LOCAL_TOKEN},
                                {'Host':'outside.example','X-Review-Token':app._LOCAL_TOKEN}):
                    conn=HTTPConnection(host,port,timeout=2)
                    conn.request('POST','/api/pitches',b'{"title":"untrusted"}',{'Content-Type':'application/json',**headers})
                    response=conn.getresponse();response.read();conn.close()
                    self.assertEqual(response.status,403)
                self.assertFalse(app.PITCHES_FILE.exists())
                app.handle_script_decision(ep.id,{'decision':'wfa'})
                for action in ('generate','accept'):
                    with self.assertRaisesRegex(ValueError,'Approve'):
                        app._post_workspace('speech',action,{'episode':ep.id})
            finally:
                server.shutdown();server.server_close();worker.join()

    def test_depth0_turn_gate_follows_context_and_attachments(self):
        values = {
            'creator.locks': 'Keep the opening prefix verbatim.',
            'creator.request': 'Tighten cue two.',
            'context': 'Pinned context marker.',
            'attachments': '[C1] Cue two (cue)',
        }
        story_prompt = prompts.compile_prompt('script', values, template='Revise {{creator.request}}')
        ctx_pos = story_prompt.index('Pinned context marker.')
        att_pos = story_prompt.index('[C1] Cue two (cue)')
        gate_pos = story_prompt.index('Turn gate:')
        self.assertLess(ctx_pos, att_pos)
        self.assertLess(att_pos, gate_pos)
        gate = story_prompt[gate_pos:]
        for token in ('hard creator locks', 'attached sources', 'Rule 8', 'concrete visible actions', 'human decision gate'):
            self.assertIn(token, gate)

        dailies_prompt = prompts.compile_prompt('dailies', values, template='Check {{creator.request}}')
        self.assertGreater(dailies_prompt.index('Turn gate:'), dailies_prompt.index('[C1] Cue two (cue)'))
        self.assertNotIn('Rule 8', dailies_prompt[dailies_prompt.index('Turn gate:'):])

    def test_validate_response_rejects_rule8_punctuation_in_cues_and_pitches(self):
        bad_chars = ('\u2014', '\u2013', '\u201c', '\u201d', '\u2018', '\u2019')
        with studio() as ep:
            c = Conversation(ep, 'script-review')
            c.prepare(items=[cue(ep, 1)], request='Tighten line.', mode='revise')
            for ch in bad_chars:
                with self.subTest(kind='cue', ch=repr(ch)):
                    bad = {'proposals': [proposal('cue', 'C1', f'Count{ch}slowly.')]}
                    with self.assertRaisesRegex(ValueError, 'Rule 8'):
                        c.accept_reply(bad)

            app.handle_upsert_pitch({'id': 'r8', 'title': 'Old', 'hook': 'Listen to this.'})
            pc = Conversation(skill='pitch-revision', pitch='r8')
            pc.prepare(request='Sharpen title.')
            for ch in bad_chars:
                with self.subTest(kind='pitch', ch=repr(ch)):
                    bad = {'proposals': [proposal('pitch', 'title', f'New{ch}Title')]}
                    with self.assertRaisesRegex(ValueError, 'Rule 8'):
                        pc.accept_reply(bad)

            bc = Conversation(skill='media-researcher')
            bc.prepare(request='Pitch five stories.', intro={'opening_policy': 'free'})
            batch = {'brief': 'One lane', 'research': 'pending', 'sounds': ['a', 'b', 'c'],
                     'hooks': [{'spoken': f'Hook {i}.', 'muted': 'Prop'} for i in range(3)],
                     'cards': [{k: f'{k} {i}' for k in [*prompts.PITCH_FIELDS, 'dilemma']} for i in range(5)]}
            bad_card = {**batch, 'cards': [{**batch['cards'][0], 'twist': 'Bad \u2014 twist'}, *batch['cards'][1:]]}
            with self.assertRaisesRegex(ValueError, 'Rule 8'):
                bc.accept_reply(bad_card)

    def test_check_script_catches_rule8_punctuation_defects(self):
        with studio() as ep:
            for ch in ('\u2014', '\u2013', '\u201c', '\u201d', '\u2018', '\u2019'):
                with self.subTest(ch=repr(ch)):
                    bad_ep = replace(ep, script=[(0.0, f'Look up, stop{ch}now.')])
                    with self.assertRaisesRegex(ValueError, 'Rule 8'):
                        check.check_script(bad_ep)
            clean_ep = replace(ep, script=[(0.0, "Look up, don't blink.")])
            labels, count = check.check_script(clean_ep)
            self.assertGreater(count, 0)
            self.assertTrue(labels)

    def test_check_prose_flags_ai_slop_and_passes_clean_speech(self):
        with studio() as ep:
            slop_ep = replace(ep, script=[
                (0.0, 'I noticed the door sat ajar inside the hallway downstairs.'),
                (4.0, "It wasn't a raccoon, it was my own brother standing still."),
                (8.0, 'Then the radiator clicked twice inside the dark empty kitchen.'),
                (12.0, 'Suddenly a pale hand pressed flat against the frosted glass.'),
                (16.0, 'My keys slipped from my thumb onto the wet tiled floor.'),
                (20.0, 'I bolted up the stairs without checking the back lock.'),
                (24.0, 'The hinges groaned softly above the second floor landing rails.'),
                (28.0, 'Some doors are better left locked after midnight forever.'),
            ])
            res = check.check_prose(slop_ep)
            self.assertTrue(res['filter_verbs'])
            self.assertTrue(res['binary_contrasts'])
            self.assertTrue(res['moral_endings'])
            self.assertTrue(res['flat_cadence'])
            self.assertGreaterEqual(len(res['warnings']), 4)

            clean_ep = replace(ep, script=[
                (0.0, 'My kettle boiled at 3 AM. I live alone.'),
                (4.0, 'The hallway light clicked on, humming loud enough to rattle the spice rack above the sink.'),
                (10.0, 'Nobody touched the mug.'),
                (13.0, 'Two teabags floated on top. One had my name on the tag.'),
            ])
            clean_res = check.check_prose(clean_ep)
            self.assertEqual(clean_res['warnings'], [])
            self.assertFalse(clean_res['flat_cadence'])
            self.assertEqual(clean_res['moderation_flags'], [])

            mod_ep = replace(ep, script=[(0.0, 'Tonight he took off his face in the hallway.')])
            mod_res = check.check_prose(mod_ep)
            self.assertTrue(mod_res['moderation_flags'])

    def test_bundled_studio_skills_and_frontmatter_parsing(self):
        expected = {
            'media-researcher': ('brainstorm', 'never a plot'),
            'channel-growth': ('brainstorm', 'too early to tell'),
            'directing-craft': ('dailies', 'Anti-Wallpaper Staging'),
            'video-critic': ('dailies', 'One-Shot Scope'),
            'upload-package': ('dailies', 'upload-package.json'),
        }
        for key, (stage, marker) in expected.items():
            with self.subTest(skill=key):
                skill = skills.BUNDLED[key]
                self.assertEqual(skill['stage'], stage)
                self.assertIn(marker, skill['prompt'])
                self.assertNotEqual(skill['prompt'], skills._BASE)
                validated = skills.validate(skill)
                rendered = skills.render(validated, {'creator.request': 'Check this.'})
                self.assertIn(marker, rendered)
        self.assertEqual(skills.BUNDLED['upload-package']['tools'], [])
        self.assertIn('ready-to-publish', skills.BUNDLED['upload-package']['stop'])
        self.assertIn('speaker objective', skills.BUNDLED['voice-direction']['prompt'])
        self.assertIn('Rule 8', skills.BUNDLED['script-review']['prompt'])

        folded = "---\nname: demo\ndescription: >-\n  First line of copy\n  and second line.\n---\n# Body"
        self.assertEqual(skills._frontmatter_description(folded, 'fallback'), 'First line of copy and second line.')
        quoted = "---\nname: demo\ndescription: \"Quoted: \\\"value\\\" across\n  two lines\"\n---\n# Body"
        self.assertEqual(skills._frontmatter_description(quoted, 'fallback'), 'Quoted: "value" across two lines')

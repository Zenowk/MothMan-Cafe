"""Isolated tests for the Review App Channels & Agents control center and audio-check caching."""
from __future__ import annotations

import http.client
import json
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import threading
import unittest
from unittest import mock

import review_app
import review_prompts
import review_skills
import review_studio
import stories


class ReviewStudioTests(unittest.TestCase):
    def test_channels_radar_harnesses_routing_and_prompts(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            kw = dict(
                channels_path=root / 'channels.json',
                profile_path=root / 'profile.json',
                history_path=root / 'history.jsonl',
                loop_dir=root / 'loop',
                radar_path=root / 'radar.json',
                activity_path=root / 'activity.json',
                routing_path=root / 'routing.json',
                handoff_path=root / 'handoff.json',
            )

            st = review_studio.dispatch('channel_add', {
                'platform': 'youtube',
                'url': '@HorrorDemo',
                'niche': 'horror',
                'series_format': 'horror-comedy',
            }, **kw)
            self.assertEqual(len(st['channels']), 1)
            self.assertEqual(st['channels'][0]['niche'], 'horror')

            st = review_studio.dispatch('channel_add', {
                'platform': 'tiktok',
                'url': '@ComedyDemo',
                'niche': 'comedy',
                'series_format': 'skit',
            }, **kw)
            self.assertIn('horror', st['niches'])
            self.assertIn('comedy', st['niches'])

            st = review_studio.dispatch('radar_add_channel', {
                'platform': 'tiktok',
                'handle': '@RefHorror',
                'url': 'https://www.tiktok.com/@RefHorror',
                'niche': 'horror',
                'why_viral': 'Fast 1.2s muted hook',
            }, **kw)
            rc_id = st['radar']['channels'][0]['id']
            self.assertEqual(st['radar']['channels'][0]['niche'], 'horror')

            st = review_studio.dispatch('radar_add_idea', {
                'platform': 'youtube',
                'niche': 'comedy',
                'title': 'Office Printer Union',
                'hook_pattern': 'Printer jams on payday',
                'views_note': '1.4M in 2d',
                'sound': 'Quiet Alarm by Demo Artist (search: quiet alarm slowed)',
            }, **kw)
            idea_id = st['radar']['ideas'][0]['id']
            self.assertEqual(st['radar']['ideas'][0]['status'], 'watch')
            self.assertEqual(st['radar']['ideas'][0]['sound'], 'Quiet Alarm by Demo Artist (search: quiet alarm slowed)')

            st = review_studio.dispatch('radar_update_idea', {'id': idea_id, 'status': 'queued'}, **kw)
            self.assertEqual(st['radar']['ideas'][0]['status'], 'queued')

            prompt = review_studio.dispatch('stage_prompt', {
                'stage': 'script',
                'niche': 'comedy',
                'episode_id': 'printer-1',
                'idea_id': idea_id,
            }, **kw)
            self.assertIn('Office Printer Union', prompt['text'])
            self.assertIn('Quiet Alarm by Demo Artist', prompt['text'])
            self.assertIn('heartbeat', prompt['text'])
            self.assertIn('comedy', prompt['text'])

            radar_prompt = review_studio.dispatch('stage_prompt', {'stage': 'radar_research', 'niche': 'comedy'}, **kw)
            self.assertIn('comedy', radar_prompt['text'])
            self.assertIn('TikTok song/sound', radar_prompt['text'])

            st = review_studio.dispatch('harness_update', {
                'harness': 'Freehand',
                'stage': 'model_rig',
                'status': 'running',
                'episode': 'ep-01',
                'tier': 'balanced',
                'note': 'Testing rig',
            }, **kw)
            freehand = next(h for h in st['harnesses'] if h['harness'] == 'Freehand')
            self.assertEqual(freehand['status'], 'running')
            self.assertEqual(freehand['episode'], 'ep-01')

            st = review_studio.dispatch('harness_clear', {'harness': 'Freehand'}, **kw)
            freehand = next(h for h in st['harnesses'] if h['harness'] == 'Freehand')
            self.assertEqual(freehand['status'], 'idle')

            routing = {s: {'harness': 'Claude', 'tier': 'lightweight', 'goal': 'Keep lean'} for s in st['stage_order']}
            routing['script']['harness'] = 'Antigravity'
            st = review_studio.dispatch('routing_save', {'routing': routing, 'sync_handoff': True}, **kw)
            self.assertEqual(st['routing']['script']['harness'], 'Antigravity')
            self.assertEqual(st['handoff'], {'producer': 'Claude', 'writer': 'Antigravity'})

            st = review_studio.dispatch('radar_remove_idea', {'id': idea_id}, **kw)
            st = review_studio.dispatch('radar_remove_channel', {'id': rc_id}, **kw)
            st = review_studio.dispatch('channel_remove', {'platform': 'tiktok', 'url': '@ComedyDemo'}, **kw)
            self.assertEqual(len(st['radar']['ideas']), 0)
            self.assertEqual(len(st['radar']['channels']), 0)
            self.assertEqual(st['radar']['sounds'], [])
            self.assertEqual(len(st['channels']), 1)

    def test_episode_payload_caches_audio_check(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            aud = root / 'audio'
            aud.mkdir()
            for name in ('captions.json', 'narration.wav', 'clean.wav', 'mix.wav'):
                (aud / name).write_bytes(b'x')
            ep = stories.Episode(
                id='cache-test-ep',
                title='Cache-Test',
                part=None,
                duration=65,
                script=[(0, 'The signal started.')],
                scene_module='scene.py',
                sound_key='cache-test-ep',
                style='analog',
            )
            review_app._AUDIO_CHECK_CACHE.pop(ep.id, None)
            with (
                mock.patch.object(stories, 'audio_dir', return_value=aud),
                mock.patch.object(stories, 'review_dir', return_value=root / 'rev'),
                mock.patch.object(stories, 'publish_dir', return_value=root / 'pub'),
                mock.patch.object(stories, 'published_dir', return_value=root / 'done'),
                mock.patch.object(review_app, '_read_vault_frontmatter', return_value={}),
                mock.patch.object(review_app.check, 'check_script', return_value=(['SIGNAL'], 4)),
                mock.patch.object(review_app.check, 'check_audio', return_value=(0.0, 0.0)) as mock_audio,
            ):
                p1 = review_app._episode_payload(ep)
                p2 = review_app._episode_payload(ep)
                self.assertTrue(p1['audio_ok'])
                self.assertTrue(p2['audio_ok'])
                self.assertEqual(mock_audio.call_count, 1)
                (aud / 'mix.wav').write_bytes(b'changed-payload')
                review_app._episode_payload(ep)
                self.assertEqual(mock_audio.call_count, 2)
            review_app._AUDIO_CHECK_CACHE.pop(ep.id, None)

    def test_http_serves_studio_ui_and_state_endpoint(self):
        server = review_app.serve(port=0, open_browser=False)
        self.assertIsNotNone(server)
        port = server.server_address[1]
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            conn = http.client.HTTPConnection('127.0.0.1', port, timeout=10)
            conn.request('GET', '/ui/studio.js')
            resp = conn.getresponse()
            js = resp.read().decode('utf-8')
            self.assertEqual(resp.status, 200)
            self.assertIn('StudioHub', js)
            for marker in ('gpt-6.3-astra', 'gpt-6.2-sol', 'claude-sonnet-5-6', 'gemini-4-neon', 'gemini-helium-high', 'st-omp-model-custom', 'st-exp-slider', 'st-presets-form', 'name="renderer"', 'name="recurring_cast"', 'name="gpu_yield_ms"', 'name="render_fps"', 'fit story; fresh if needed', 'st-voice-select', 'data-lane', 'viewPipeline'):
                self.assertIn(marker, js)
            conn.close()

            conn = http.client.HTTPConnection('127.0.0.1', port, timeout=10)
            conn.request('POST', '/api/studio/state', body=b'{}', headers={
                'Content-Type': 'application/json',
                'X-Review-Token': review_app._LOCAL_TOKEN,
            })
            resp = conn.getresponse()
            data = json.loads(resp.read().decode('utf-8'))
            self.assertEqual(resp.status, 200)
            self.assertIn('harnesses', data)
            self.assertIn('routing', data)
            self.assertIn('radar', data)
            self.assertIn('speech_voices', data)
            self.assertTrue(any(v['label'] == 'Rachel' for v in data['speech_voices'].get('elevenlabs', [])))
            conn.close()
        finally:
            server.shutdown()
            server.server_close()

    def test_creator_prompts_voice_and_pipeline_options(self):
        base = review_prompts.creator_prompts({
            'starter': 'Custom...', 'customStarter': 'Every morning,', 'premise': 'the sign is wrong', 'format': 'standalone',
            'voice': 'classic', 'opening_policy': 'default', 'style': 'roblox',
            'genres': ['Horror'], 'sourceMode': 'original',
        }, None, [])
        self.assertIn('voice=classic', base['research'])
        self.assertIn('Stop separately for script, storyboard, motion', base['research'])
        self.assertNotIn('voice_direction', base['research'])

        card = {
            'id': 'sample-card', 'title': 'Sample Card', 'genre': 'Analog horror',
            'hook': 'The sign blinks first.', 'one_sentence_rule': 'Read the sign aloud.',
            'beats': '1. Radio\n2. Blackout\n3. Footstep\n4. Reveal', 'twist': 'The sign answers.',
            'notes': 'Found footage VHS.', 'opening_policy': 'free', 'opening_prefix': '',
        }
        rich = review_prompts.creator_prompts({
            'starter': 'None (cold open)', 'premise': 'Found footage of the sign.',
            'format': 'standalone', 'voice': 'auto', 'voice_source': 'elevenlabs',
            'cast_mode': 'diegetic_only', 'voice_fx': 'radio',
            'voice_direction': 'clipped radio read', 'audio_mix': 'no_score',
            'renderer_mode': 'eevee_vhs', 'aspect': 'both', 'pipeline_mode': 'auto_review_3x',
            'monster_mode': 'new_rigged', 'target_harness': 'Claude',
            'opening_policy': 'free', 'style': 'analog',
            'genres': ['Found footage'], 'sourceMode': 'original',
            'draftPitch': card,
        }, None, [], selected=card)
        for key in ('research', 'final'):
            self.assertIn('voice=auto', rich[key])
            self.assertIn('voice_source=elevenlabs', rich[key])
            self.assertIn('voice_fx=radio', rich[key])
            self.assertIn('clipped radio read', rich[key])
            self.assertIn('No continuous narrator', rich[key])
            self.assertIn('no_score', rich[key])
            self.assertIn('eevee_vhs', rich[key])
            self.assertIn('src/pipeline.py start', rich[key])
            self.assertIn('heartbeat --harness "Claude"', rich[key])
            self.assertIn('without pausing to ask the creator', rich[key])
            self.assertIn('implement them yourself', rich[key])
            self.assertNotIn('Stop separately for script, storyboard, motion', rich[key])
            self.assertNotIn('without approving, rendering or publishing', rich[key])
            self.assertEqual(rich['seed'], 'Found footage of the sign.')

    def test_stale_watchdog_and_scorecard_and_disabled_skills_prompt(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            act_path = root / 'activity.json'
            act_path.write_text(json.dumps({
                'version': 1,
                'harnesses': {
                    'Claude': {
                        'stage': 'animation_qa',
                        'status': 'running',
                        'episode': 'ep-1',
                        'tier': 'balanced',
                        'note': 'Old run',
                        'updated_at': '2020-01-01T00:00:00Z',
                    }
                },
            }), encoding='utf-8')
            snap = review_studio._harness_snapshot(act_path, stale_minutes=20)
            claude = next(h for h in snap if h['harness'] == 'Claude')
            self.assertEqual(claude['status'], 'stale')
            self.assertTrue(claude['stale'])

            metrics_path = root / 'run-metrics.jsonl'
            metrics_path.write_text('\n'.join([
                json.dumps({'model': 'claude-opus-5-6', 'thinking': 'medium', 'ok': True, 'circuit_breaker': False, 'retake_counts': {}}),
                json.dumps({'model': 'claude-opus-5-6', 'thinking': 'medium', 'ok': False, 'circuit_breaker': True, 'retake_counts': {'motion': 3}}),
                json.dumps({'model': 'claude-sonnet-5-6', 'thinking': 'low', 'ok': True, 'circuit_breaker': False, 'retake_counts': {}}),
            ]) + '\n', encoding='utf-8')
            card = review_studio.build_scorecard(metrics_path)
            self.assertEqual(card[0]['model'], 'claude-sonnet-5-6')
            self.assertEqual(card[0]['pass_rate_pct'], 100.0)
            opus = next(r for r in card if r['model'] == 'claude-opus-5-6')
            self.assertEqual(opus['runs'], 2)
            self.assertEqual(opus['circuit_breakers'], 1)
            self.assertEqual(opus['avg_retakes'], 1.5)

            prompt = review_studio.build_stage_prompt('model_rig', episode_id='ep-1', routing_path=root / 'routing.json', loop_dir=root / 'loop')
            self.assertIn('Disabled skills (do NOT load or use):', prompt['text'])
            self.assertIn('roblox-studio-engine', prompt['text'])
            self.assertIn('selected model / medium', prompt['text'])
            self.assertNotIn('claude-opus', prompt['text'].lower())

            # Up-and-coming 10k+ radar helpers deduplicate and update followers/views in place
            radar_path = root / 'viral-radar.json'
            c1 = review_studio.add_radar_channel('tiktok', '@risinghorror', niche='horror', followers='28K', why_viral='Fast mute hook', radar_path=radar_path, channels_path=root / 'ch.json')
            c2 = review_studio.add_radar_channel('tiktok', 'risinghorror', niche='horror', followers='42K', why_viral='Tighter twists', radar_path=radar_path, channels_path=root / 'ch.json')
            self.assertEqual(c1['id'], c2['id'])
            self.assertEqual(c2['followers'], '42K')
            self.assertEqual(len(review_studio._load_radar(radar_path)['channels']), 1)
            i1 = review_studio.add_radar_idea(
                'tiktok', 'Wrong Sample Title', niche='horror', views_note='180K',
                story_engine='Domestic betrayal loop', comment_bait='Debate on floor 4 clue',
                radar_path=radar_path, channels_path=root / 'ch.json',
            )
            i2 = review_studio.add_radar_idea(
                'tiktok', 'wrong sample title', niche='horror', views_note='340K',
                sound='Test Track - Artist', comment_bait='Part 2 cliffhanger',
                radar_path=radar_path, channels_path=root / 'ch.json',
            )
            self.assertEqual(i1['id'], i2['id'])
            self.assertEqual(i2['views_note'], '340K')
            self.assertEqual(i2['story_engine'], 'Domestic betrayal loop')
            self.assertEqual(i2['comment_bait'], 'Part 2 cliffhanger')
            self.assertEqual(len(review_studio._load_radar(radar_path)['ideas']), 1)
            rp = review_studio.build_stage_prompt('radar_research', niche='horror', routing_path=root / 'routing.json', loop_dir=root / 'loop')
            self.assertIn('10k+', rp['text'])
            self.assertIn('add-radar-channel', rp['text'])
            self.assertIn('--story-engine', rp['text'])
            self.assertIn('--comment-bait', rp['text'])
            self.assertIn('prose_doctor', review_studio.DEFAULT_ROUTING)
            self.assertEqual(review_studio.DEFAULT_ROUTING['prose_doctor']['tier'], 'heavy')
            self.assertEqual(review_studio.DEFAULT_ROUTING['render_critic']['tier'], 'balanced')
            dp = review_studio.build_stage_prompt('prose_doctor', niche='horror', idea=i2, routing_path=root / 'routing.json', loop_dir=root / 'loop')
            self.assertEqual(dp['tier'], 'heavy')
            self.assertIn('src/story.py read', dp['text'])
            self.assertIn('Domestic betrayal loop', dp['text'])
            self.assertIn('Part 2 cliffhanger', dp['text'])
            mp = review_studio.build_stage_prompt('model_rig', niche='horror', routing_path=root / 'routing.json', loop_dir=root / 'loop')
            self.assertIn('pipeline.py next', mp['text'])

    def test_skills_one_click_toggle(self):
        with TemporaryDirectory() as tmp:
            presets_file = Path(tmp) / 'presets.json'
            with mock.patch.object(review_skills, 'PRESETS', presets_file):
                listed = review_skills.dispatch('list', {})
                target = next(s for s in listed['skills'] if s['id'] == 'roblox-studio-engine')
                self.assertFalse(target['enabled'])
                self.assertIn('roblox-studio-engine', review_skills.disabled_skill_ids(presets_file))
                self.assertIn('roblox-rigging', review_skills.disabled_skill_ids(presets_file))

                on = review_skills.dispatch('toggle', {'id': 'roblox-studio-engine', 'revision': listed['revision']})
                updated = next(s for s in on['skills'] if s['id'] == 'roblox-studio-engine')
                self.assertTrue(updated['enabled'])
                self.assertTrue(review_skills.get('roblox-studio-engine')['enabled'])

                with self.assertRaises(ValueError):
                    review_skills.dispatch('toggle', {'id': 'roblox-studio-engine', 'revision': listed['revision']})

                off = review_skills.dispatch('toggle', {'id': 'roblox-studio-engine', 'revision': on['revision']})
                restored = next(s for s in off['skills'] if s['id'] == 'roblox-studio-engine')
                self.assertFalse(restored['enabled'])
                with self.assertRaises(ValueError):
                    review_skills.get('roblox-studio-engine')

    def test_loop_run_now_and_schedule_state(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            kw = dict(
                channels_path=root / 'channels.json',
                profile_path=root / 'profile.json',
                history_path=root / 'history.jsonl',
                loop_dir=root / 'loop',
                radar_path=root / 'radar.json',
                activity_path=root / 'activity.json',
                routing_path=root / 'routing.json',
                handoff_path=root / 'handoff.json',
                pipeline_dir=root / 'pipeline',
            )
            review_studio.dispatch('channel_add', {
                'platform': 'youtube',
                'url': 'https://www.youtube.com/channel/UC1234567890123456789012',
                'niche': 'horror',
                'series_format': 'horror-comedy',
            }, **kw)
            rss = '''<?xml version="1.0" encoding="UTF-8"?>
<feed xmlns:yt="http://www.youtube.com/xml/schemas/2015" xmlns:media="http://search.yahoo.com/mrss/" xmlns="http://www.w3.org/2005/Atom">
  <entry><yt:videoId>v1</yt:videoId><title>Pier Signal</title><link rel="alternate" href="https://www.youtube.com/shorts/v1"/><published>2026-12-29T08:00:00+00:00</published><media:group><media:community><media:statistics views="9900"/></media:community></media:group></entry>
</feed>'''
            res = review_studio.dispatch(
                'loop_run_now',
                {'skip_pull': False, 'idea_seed': 'A sample idea for this run.'},
                fetcher=lambda _u: rss,
                **kw,
            )
            self.assertIn('Make one video', res['prompt'])
            self.assertIn("The creator's idea", res['prompt'])
            self.assertIn('A sample idea for this run.', res['prompt'])
            self.assertEqual(res['state']['schedule']['presets']['idea_seed'], 'A sample idea for this run.')
            ch = res['state']['channels'][0]
            self.assertEqual(ch['last_status'], 'ok')
            self.assertEqual(ch['last_count'], 1)
            self.assertTrue(res['state']['schedule']['last_run_at'])
            self.assertEqual(res['state']['schedule']['last_run_status'], 'ready')

            sched = review_studio.dispatch('loop_schedule', {'time': '09:30', 'apply': False, 'disable': False}, **kw)
            self.assertEqual(sched['schedule']['time'], '09:30')
            self.assertFalse(sched['schedule']['enabled'])

            with mock.patch('daily_loop.subprocess.run') as mock_run:
                paused = review_studio.dispatch('loop_schedule', {'time': '09:30', 'disable': True}, **kw)
                self.assertFalse(paused['schedule']['enabled'])
                self.assertTrue(mock_run.called)

            logged = review_studio.dispatch('channel_log_post', {
                'platform': 'tiktok',
                'series_format': 'horror-comedy',
                'bulk_text': 'Sample Part 1, 14.5K, 68\nSample Part 2, 2200, 64\n',
            }, **kw)
            self.assertEqual(logged['logged'], 2)
            self.assertEqual(logged['state']['metrics']['platforms']['tiktok']['total_posts'], 2)

            import base64, io, zipfile
            buf = io.BytesIO()
            with zipfile.ZipFile(buf, 'w') as zf:
                zf.writestr('Overview.csv', '"Date","Video Views","Profile Views","Likes","Comments","Shares"\n"December 2","5000","200","400","10","25"\n')
            imp = review_studio.dispatch('channel_import_file', {
                'platform': 'tiktok',
                'filename': 'Overview_test.zip',
                'data_b64': base64.b64encode(buf.getvalue()).decode('ascii'),
            }, **kw)
            self.assertEqual(imp['imported']['kind'], 'overview')
            self.assertEqual(imp['state']['daily_overview']['tiktok']['total_views'], 5000)

    def test_user_env_restores_studio_orig_vars(self):
        tools_cache = str(review_studio.ROOT / '.tools' / 'cache')
        base = {
            'HOME': str(review_studio.ROOT / '.tools' / 'home'),
            'USERPROFILE': str(review_studio.ROOT / '.tools' / 'home'),
            'APPDATA': str(review_studio.ROOT / '.tools' / 'home' / 'Roaming'),
            'LOCALAPPDATA': str(review_studio.ROOT / '.tools' / 'home' / 'Local'),
            'XDG_CACHE_HOME': tools_cache,
            'STUDIO_ORIG_USERPROFILE': r'C:\Users\tester',
            'STUDIO_ORIG_APPDATA': r'C:\Users\tester\AppData\Roaming',
            'STUDIO_ORIG_LOCALAPPDATA': r'C:\Users\tester\AppData\Local',
        }
        env = review_studio._user_env(base)
        self.assertEqual(env['USERPROFILE'], r'C:\Users\tester')
        self.assertEqual(env['HOME'], r'C:\Users\tester')
        self.assertEqual(env['APPDATA'], r'C:\Users\tester\AppData\Roaming')
        self.assertEqual(env['LOCALAPPDATA'], r'C:\Users\tester\AppData\Local')
        self.assertNotIn('XDG_CACHE_HOME', env)

        with_home = dict(base, STUDIO_ORIG_HOME=r'C:\Users\custom-home')
        env2 = review_studio._user_env(with_home)
        self.assertEqual(env2['HOME'], r'C:\Users\custom-home')

    def test_t3_team_launch_and_completion(self):
        team = {'lead': 'codex/gpt-6.3-astra', 'script': 'claudeAgent/claude-sonnet-5-6',
                'render_critic': 'antigravity/gemini-4-neon', 'backup_script': 'codex/gpt-6.2-sol'}
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            kw = dict(loop_dir=root, activity_path=root / 'activity.json',
                      channels_path=root / 'channels.json', profile_path=root / 'profile.json',
                      history_path=root / 'history.jsonl', pipeline_dir=root / 'pipeline',
                      radar_path=root / 'radar.json', routing_path=root / 'routing.json',
                      handoff_path=root / 'handoff.json')
            proc = mock.Mock(pid=991)
            proc.poll.return_value = None
            calls = []

            def launch(cmd, **opts):
                calls.append((cmd, opts['stdin'].read().decode(), opts['env']))
                return proc

            with mock.patch.object(review_studio, '_find_runner_bin', return_value='t3.cmd'), \
                 mock.patch.multiple(review_studio, _OMP_PROC=None, _OMP_LOG_FH=None, _OMP_LAST_EXIT=None,
                                     _OMP_RUNNER='omp', _OMP_MODEL='auto', _OMP_MODE='console',
                                     _OMP_THINKING='medium', _T3_ACTIVITY=kw['activity_path']):
                for invalid in ['model', 'codex/--x & echo bad', 'codex/model%PATH%', 'x/a\nb']:
                    with self.assertRaises(ValueError):
                        review_studio.dispatch('t3_save', {'t3_team': {'lead': invalid}}, **kw)
                state = review_studio.dispatch('t3_save', {'t3_team': team}, **kw)
                self.assertEqual(state['schedule']['omp_runner'], 't3')
                self.assertEqual(state['schedule']['t3_team'], team)
                self.assertFalse(state['schedule']['auto_next_on_approve'])
                res = review_studio.dispatch('omp_start', {
                    'runner': 't3', 'skip_pull': True, '_popen': launch, 'auto_next_on_approve': True,
                }, **kw)
                self.assertTrue(res['omp']['running'])
                cmd, message, env = calls[0]
                self.assertEqual(cmd, ['t3.cmd', 'thread', 'start', '--wait', '--json', '--title',
                                       'Studio production', '--provider', 'codex', '--model',
                                       'gpt-6.3-astra', '.', '-'])
                self.assertIn('Make one video', message)
                self.assertNotIn('Per-stage model/effort routing:', message)
                self.assertIn('delegate_task', message)
                self.assertIn(team['script'], message)
                self.assertIn(team['render_critic'], message)
                self.assertIn(f"backup: {team['backup_script']}", message)
                self.assertIn('inherit lead', message)
                self.assertIn(env['STUDIO_FPS'], message)
                with self.assertRaisesRegex(ValueError, 'T3 Code'):
                    review_studio.dispatch('omp_stop', {}, **kw)
                proc.poll.return_value = 2
                self.assertEqual(review_studio.dispatch('omp_log', {}, **kw)['omp']['exit_code'], 2)
                activity = json.loads(kw['activity_path'].read_text())['harnesses']
                self.assertEqual(activity['T3 Code']['status'], 'waiting')
                proc.poll.return_value = 0
                res = review_studio.maybe_auto_start_next(popen=launch, **{
                    k: kw[k] for k in ('loop_dir', 'channels_path', 'profile_path', 'history_path', 'activity_path')
                })
                self.assertTrue(res['triggered'])
                self.assertEqual(calls[1][0], cmd)
                self.assertIn(team['script'], calls[1][1])
                review_studio.dispatch('omp_start', {
                    'runner': 't3', 't3_team': {}, 'skip_pull': True, '_popen': launch,
                }, **kw)
                self.assertNotIn('--provider', calls[2][0])
                self.assertNotIn('--model', calls[2][0])

    def test_a_note_saved_while_the_next_run_starts_is_kept(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            review_studio.set_auto_chain(True, runner='omp', loop_dir=root)

            def start(*args, **kwargs):      # the creator saves a note while the agent is starting
                review_studio.set_auto_presets({'idea_seed': 'A late note'}, loop_dir=root)
                return {'pid': 1}
            with mock.patch.object(review_studio, '_omp_status', return_value={'running': False}), \
                    mock.patch.object(review_studio.daily_loop, 'prepare_daily_brief', return_value={'files': {'agent_prompt': root / 'prompt.md'}}), \
                    mock.patch.object(review_studio, 'start_omp', start):
                self.assertTrue(review_studio.maybe_auto_start_next(loop_dir=root)['triggered'])
            saved = review_studio.daily_loop.load_schedule(root)
            self.assertEqual(saved['presets']['idea_seed'], 'A late note')
            self.assertEqual(saved['last_run_status'], 'auto_chained')
            self.assertTrue(saved['last_run_at'])

    def test_old_team_gets_artist_and_builder_models(self):
        artist, builder = 'codex/gpt-6.3-astra', 'claudeAgent/claude-opus-5-6'
        lead = 'claudeAgent/claude-sonnet-5-6'
        cases = [   # saved team, then the artist and builder it must end up with
            ({'lead': lead, 'script': 'codex/gpt-6.2-sol'}, artist, builder),
            ({'lead': lead, 'concept_art': 'antigravity/gemini-4-neon'}, 'antigravity/gemini-4-neon', builder),
            ({'lead': lead, 'sculptor': 'codex/gpt-6.2-sol'}, artist, 'codex/gpt-6.2-sol'),
            ({'lead': lead, 'sculptor': ''}, artist, None),      # "Same as lead" is a choice too
        ]
        for saved, drawn_by, built_by in cases:
            with self.subTest(saved=saved), TemporaryDirectory() as tmp:
                root = Path(tmp)
                review_studio.set_auto_chain(False, runner='t3', t3_team=saved, loop_dir=root)
                stored = review_studio.daily_loop.load_schedule(root)['t3_team']
                self.assertEqual(stored, saved)
                prompt = review_studio._t3_prompt('Make one video', review_studio._t3_team(stored), {})
                self.assertIn(f'- concept_art (Character drawings): {drawn_by}\n', prompt)
                self.assertIn(f'- sculptor (Character models): {built_by or "inherit lead"}\n', prompt)
                self.assertIn('- model_rig (Voices and shots): inherit lead\n', prompt)
                routing = root / 'routing.json'
                routing.write_text(json.dumps({s: {'harness': 'T3 Code', 'tier': 'balanced'} for s in review_studio._STAGE_ORDER}))
                for role, model in (('concept_art', drawn_by), ('sculptor', built_by or lead)):
                    text = review_studio.build_stage_prompt(role, loop_dir=root, routing_path=routing)['text']
                    self.assertIn(f'-> {model} / auto', text)

    def test_omp_start_log_stop_lifecycle(self):
        class FakeProc:
            def __init__(self, cmd, **kwargs):
                self.cmd = cmd
                self.kwargs = kwargs
                self.pid = 42424
                self._rc = None
                if kwargs.get('stdout'):
                    kwargs['stdout'].write('OMP fake started\n')
                    kwargs['stdout'].flush()

            def poll(self):
                return self._rc

            def terminate(self):
                self._rc = 0

        captured = []

        def fake_popen(cmd, **kwargs):
            p = FakeProc(cmd, **kwargs)
            captured.append(p)
            return p

        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            kw = dict(
                channels_path=root / 'channels.json',
                profile_path=root / 'profile.json',
                history_path=root / 'history.jsonl',
                loop_dir=root / 'loop',
                radar_path=root / 'radar.json',
                activity_path=root / 'activity.json',
                routing_path=root / 'routing.json',
                handoff_path=root / 'handoff.json',
                pipeline_dir=root / 'pipeline',
            )
            fake_env = {
                'HOME': str(review_studio.ROOT / '.tools' / 'home'),
                'USERPROFILE': str(review_studio.ROOT / '.tools' / 'home'),
                'STUDIO_ORIG_USERPROFILE': r'C:\Users\tester',
                'STUDIO_ORIG_HOME': '',  # Git Bash sets its own HOME
                'XDG_CACHE_HOME': str(review_studio.ROOT / '.tools' / 'cache'),
            }
            with (
                mock.patch('review_studio.shutil.which', return_value='C:/bin/omp.exe'),
                mock.patch.dict('review_studio.os.environ', fake_env, clear=False),
            ):
                # Default console launch ('auto' lets the harness use its own configured model)
                res = review_studio.dispatch('omp_start', {'skip_pull': True, '_popen': fake_popen}, **kw)
                self.assertTrue(res['omp']['running'])
                self.assertEqual(res['omp']['pid'], 42424)
                self.assertEqual(res['omp']['model'], 'auto')
                self.assertEqual(res['omp']['thinking'], 'medium')
                p0 = captured[0]
                self.assertNotIn('--model', p0.cmd)
                self.assertIn('--thinking', p0.cmd)
                self.assertIn('medium', p0.cmd)
                self.assertIn('--prewalk', p0.cmd)
                self.assertEqual(p0.kwargs['env']['USERPROFILE'], r'C:\Users\tester')
                self.assertEqual(p0.kwargs['env']['HOME'], r'C:\Users\tester')
                self.assertNotIn('XDG_CACHE_HOME', p0.kwargs['env'])
                if os.name == 'nt':
                    self.assertEqual(res['omp']['mode'], 'console')
                    self.assertEqual(p0.kwargs.get('creationflags'), subprocess.CREATE_NEW_CONSOLE)
                    self.assertNotIn('stdout', p0.kwargs)
                    self.assertEqual(res['omp']['log_tail'], '')
                omp_h = next(h for h in res['state']['harnesses'] if h['harness'] == 'OMP')
                self.assertEqual(omp_h['status'], 'running')
                self.assertIn('auto', omp_h['note'])
                self.assertIn('medium', omp_h['note'])

                with self.assertRaisesRegex(ValueError, 'already running'):
                    review_studio.dispatch('omp_start', {'skip_pull': True, '_popen': fake_popen}, **kw)

                with mock.patch('review_studio.subprocess.run') as mock_kill:
                    stopped = review_studio.dispatch('omp_stop', {}, **kw)
                    self.assertFalse(stopped['omp']['running'])
                    if mock_kill.called:
                        self.assertIn('42424', mock_kill.call_args[0][0])
                    omp_h2 = next(h for h in stopped['state']['harnesses'] if h['harness'] == 'OMP')
                    self.assertEqual(omp_h2['status'], 'idle')

                # Headless log-capture fallback when new_console=False (also verify alternate model + xhigh)
                res_log = review_studio.dispatch('omp_start', {
                    'skip_pull': True,
                    'model': 'gpt-6.3-astra',
                    'thinking': 'xhigh',
                    'new_console': False,
                    '_popen': fake_popen,
                }, **kw)
                self.assertTrue(res_log['omp']['running'])
                self.assertEqual(res_log['omp']['mode'], 'log')
                self.assertEqual(res_log['omp']['model'], 'gpt-6.3-astra')
                self.assertEqual(res_log['omp']['thinking'], 'xhigh')
                self.assertIn('gpt-6.3-astra', captured[-1].cmd)
                self.assertIn('xhigh', captured[-1].cmd)
                self.assertIn('OMP fake started', res_log['omp']['log_tail'])
                with mock.patch('review_studio.subprocess.run'):
                    review_studio.dispatch('omp_stop', {}, **kw)
            review_studio._OMP_PROC = None
            review_studio._OMP_LOG_FH = None

    def test_auto_chain_on_approve(self):
        class FakeProc:
            def __init__(self, cmd, **kwargs):
                self.cmd = cmd
                self.kwargs = kwargs
                self.pid = 51515
                self._rc = None

            def poll(self):
                return self._rc

            def terminate(self):
                self._rc = 0

        captured = []

        def fake_popen(cmd, **kwargs):
            p = FakeProc(cmd, **kwargs)
            captured.append(p)
            return p

        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            kw = dict(
                channels_path=root / 'channels.json',
                profile_path=root / 'profile.json',
                history_path=root / 'history.jsonl',
                loop_dir=root / 'loop',
                radar_path=root / 'radar.json',
                activity_path=root / 'activity.json',
                routing_path=root / 'routing.json',
                handoff_path=root / 'handoff.json',
                pipeline_dir=root / 'pipeline',
            )
            with mock.patch('review_studio.shutil.which', return_value='C:/bin/omp.exe'):
                off = review_studio.maybe_auto_start_next(
                    approved_slug='Ep-One',
                    channels_path=kw['channels_path'],
                    profile_path=kw['profile_path'],
                    history_path=kw['history_path'],
                    loop_dir=kw['loop_dir'],
                    activity_path=kw['activity_path'],
                    popen=fake_popen,
                )
                self.assertFalse(off['triggered'])
                self.assertEqual(off['reason'], 'disabled')

                toggled = review_studio.dispatch('auto_chain', {
                    'enabled': True,
                    'model': 'claude-opus-5-6',
                    'thinking': 'medium',
                }, **kw)
                self.assertTrue(toggled['schedule']['auto_next_on_approve'])
                self.assertEqual(toggled['schedule']['omp_model'], 'claude-opus-5-6')
                self.assertEqual(toggled['schedule']['omp_thinking'], 'medium')
                self.assertTrue(toggled['state']['schedule']['auto_next_on_approve'])

                res = review_studio.maybe_auto_start_next(
                    approved_slug='Ep-One',
                    channels_path=kw['channels_path'],
                    profile_path=kw['profile_path'],
                    history_path=kw['history_path'],
                    loop_dir=kw['loop_dir'],
                    activity_path=kw['activity_path'],
                    popen=fake_popen,
                )
                self.assertTrue(res['triggered'])
                self.assertEqual(res['approved_slug'], 'Ep-One')
                self.assertEqual(res['omp']['pid'], 51515)
                prompt_text = Path(res['brief']['files']['agent_prompt']).read_text(encoding='utf-8')
                self.assertIn('Ep-One', prompt_text)
                self.assertIn('claude-opus-5-6', captured[0].cmd)
                self.assertIn('medium', captured[0].cmd)

                dup = review_studio.maybe_auto_start_next(
                    approved_slug='Ep-Two',
                    channels_path=kw['channels_path'],
                    profile_path=kw['profile_path'],
                    history_path=kw['history_path'],
                    loop_dir=kw['loop_dir'],
                    activity_path=kw['activity_path'],
                    popen=fake_popen,
                )
                self.assertFalse(dup['triggered'])
                self.assertEqual(dup['reason'], 'already_running')

                with mock.patch('review_studio.subprocess.run'):
                    stopped = review_studio.dispatch('omp_stop', {}, **kw)
                self.assertFalse(stopped['state']['schedule']['auto_next_on_approve'])

                after_stop = review_studio.maybe_auto_start_next(
                    approved_slug='Ep-Three',
                    channels_path=kw['channels_path'],
                    profile_path=kw['profile_path'],
                    history_path=kw['history_path'],
                    loop_dir=kw['loop_dir'],
                    activity_path=kw['activity_path'],
                    popen=fake_popen,
                )
                self.assertFalse(after_stop['triggered'])
                self.assertEqual(after_stop['reason'], 'disabled')

                exp_res = review_studio.dispatch('experiment_level', {'level': 80, 'niche': 'comedy'}, **kw)
                self.assertEqual(exp_res['experiment']['level'], 80)
                self.assertEqual(exp_res['experiment']['band'], 'Bold')
                self.assertEqual(exp_res['experiment']['niche'], 'comedy')
                self.assertEqual(exp_res['state']['schedule']['experiment_level'], 80)

                pre_res = review_studio.dispatch('auto_presets', {
                    'presets': {
                        'style': 'roblox',
                        'renderer': 'eevee',
                        'voice_source': 'elevenlabs',
                        'voice': 'auto',
                        'cast_mode': 'dialogue',
                        'audio_mix': 'clean_tiktok',
                        'direction_note': 'snappy pacing',
                    },
                }, **kw)
                self.assertEqual(pre_res['presets']['voice_source'], 'elevenlabs')
                self.assertEqual(pre_res['presets']['renderer'], 'eevee')
                self.assertEqual(pre_res['presets']['cast_mode'], 'dialogue')
                self.assertEqual(pre_res['state']['schedule']['presets']['direction_note'], 'snappy pacing')
            review_studio._OMP_PROC = None
            review_studio._OMP_LOG_FH = None

    def test_detect_runners_and_codex_freehand_launch(self):
        class FakeProc:
            def __init__(self, cmd, **kwargs):
                self.cmd = cmd
                self.kwargs = kwargs
                self.pid = 51515
                self._rc = None

            def poll(self):
                return self._rc

            def terminate(self):
                self._rc = 0

        launched = []

        def fake_popen(cmd, **kwargs):
            p = FakeProc(cmd, **kwargs)
            launched.append(p)
            return p

        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            prompt_file = root / 'loop' / 'agent-prompt.md'
            prompt_file.parent.mkdir(parents=True, exist_ok=True)
            prompt_file.write_text('# Test Prompt\nRun automation.', encoding='utf-8')
            kw = dict(
                channels_path=root / 'channels.json',
                profile_path=root / 'profile.json',
                history_path=root / 'history.jsonl',
                loop_dir=root / 'loop',
                radar_path=root / 'radar.json',
                activity_path=root / 'activity.json',
                routing_path=root / 'routing.json',
                handoff_path=root / 'handoff.json',
                pipeline_dir=root / 'pipeline',
            )
            fake_bins = {'omp': r'C:\bin\omp.exe', 'codex': r'C:\bin\codex.cmd', 'freehand': r'C:\bin\Freehand.exe', 't3': r'C:\bin\t3.cmd'}
            with mock.patch.object(review_studio, '_find_runner_bin', side_effect=lambda r: fake_bins.get(r)):
                runners = review_studio.detect_installed_runners()
                ids = [r['id'] for r in runners]
                self.assertEqual(ids, ['omp', 'codex', 'freehand', 't3'])
                self.assertTrue(all(r['installed'] for r in runners))

                # Freehand GUI launch returns prompt and does not lock _OMP_PROC
                review_studio._OMP_PROC = None
                fh_res = review_studio.dispatch(
                    'omp_start',
                    {'runner': 'freehand', 'model': 'gpt-6.3-astra', 'skip_pull': True, '_popen': fake_popen},
                    **kw,
                )
                self.assertEqual(fh_res['omp']['runner'], 'freehand')
                self.assertEqual(fh_res['omp']['mode'], 'gui')
                self.assertIn('Make one video', fh_res['prompt'])
                self.assertEqual(launched[-1].cmd, [r'C:\bin\Freehand.exe'])
                self.assertIsNone(review_studio._OMP_PROC)

                # Codex CLI launch passes -m gpt-6.3-astra and tracks runner='codex'
                codex_info = review_studio.start_omp(
                    prompt_file,
                    runner='codex',
                    model='gpt-6.3-astra',
                    thinking='high',
                    gpu_yield_ms='120',
                    render_fps='24',
                    new_console=False,
                    log_path=root / 'loop' / 'omp-run.log',
                    activity_path=root / 'activity.json',
                    popen=fake_popen,
                )
                self.assertEqual(codex_info['runner'], 'codex')
                self.assertEqual(launched[-1].cmd[:3], [r'C:\bin\codex.cmd', '-m', 'gpt-6.3-astra'])
                self.assertEqual(launched[-1].kwargs['env']['STUDIO_EEVEE_FRAME_SLEEP_MS'], '120')
                self.assertEqual(launched[-1].kwargs['env']['STUDIO_FPS'], '24')
                with mock.patch('review_studio.subprocess.run'):
                    review_studio.stop_omp(log_path=root / 'loop' / 'omp-run.log', activity_path=root / 'activity.json')
            review_studio._OMP_PROC = None
            review_studio._OMP_LOG_FH = None
            review_studio._OMP_RUNNER = review_studio.DEFAULT_OMP_RUNNER


if __name__ == '__main__':
    unittest.main()

"""Isolated unit tests for private daily channel sync and autonomous loop orchestration."""
from __future__ import annotations

import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest import mock

import channel_metrics
import channel_sync
import daily_loop
import monsters
import stories

YT_RSS = """<?xml version="1.0" encoding="UTF-8"?>
<feed xmlns:yt="http://www.youtube.com/xml/schemas/2015"
      xmlns:media="http://search.yahoo.com/mrss/"
      xmlns="http://www.w3.org/2005/Atom">
  <entry>
    <yt:videoId>vid123</yt:videoId>
    <title>Signal Under The Pier</title>
    <link rel="alternate" href="https://www.youtube.com/shorts/vid123"/>
    <published>2026-12-28T10:00:00+00:00</published>
    <media:group>
      <media:community>
        <media:statistics views="14200"/>
      </media:community>
    </media:group>
  </entry>
</feed>
"""

YT_HTML = """<html><script>var ytInitialData = {"contents":{"videoRenderer":{"videoId":"abc999","title":{"simpleText":"Sample One"},"viewCountText":{"simpleText":"1.2K views"},"lengthText":{"simpleText":"1:12"}}}};</script>"externalId":"UC1234567890123456789012"</html>"""

TT_HTML = """<html><script id="__UNIVERSAL_DATA_FOR_REHYDRATION__" type="application/json">{"__DEFAULT_SCOPE__":{"webapp.user-detail":{"itemList":[{"id":"777","desc":"Sample Two","createTime":1766880000,"stats":{"playCount":8500},"video":{"duration":68}}]}}}</script></html>"""

IG_HTML = '<html><script>window._sharedData = ' + json.dumps({
    'entry_data': {
        'ProfilePage': [{
            'graphql': {
                'user': {
                    'edge_owner_to_timeline_media': {
                        'edges': [{
                            'node': {
                                'shortcode': 'IG001',
                                'is_video': True,
                                'video_view_count': 5400,
                                'video_duration': 64,
                                'taken_at_timestamp': 1766880000,
                                'edge_media_to_caption': {'edges': [{'node': {'text': 'Sample Three\n#horror'}}]},
                            }
                        }]
                    }
                }
            }
        }]
    }
}) + ';</script></html>'


class ChannelSyncTests(unittest.TestCase):
    def test_normalize_handles_and_urls(self):
        yt = channel_sync.normalize_channel('youtube', '@SampleChannel', 'horror-comedy')
        self.assertEqual(yt['url'], 'https://www.youtube.com/@SampleChannel')
        self.assertEqual(yt['handle'], '@SampleChannel')

        yt_cid = channel_sync.normalize_channel('youtube', 'https://www.youtube.com/channel/UC1234567890123456789012')
        self.assertEqual(yt_cid['channel_id'], 'UC1234567890123456789012')

        tt = channel_sync.normalize_channel('tiktok', 'demo_creator', 'skit')
        self.assertEqual(tt['url'], 'https://www.tiktok.com/@demo_creator')

        ig = channel_sync.normalize_channel('instagram', 'https://www.instagram.com/demo.reels/')
        self.assertEqual(ig['handle'], 'demo.reels')

        with self.assertRaises(ValueError):
            channel_sync.normalize_channel('youtube', 'http://www.youtube.com/@insecure')
        with self.assertRaises(ValueError):
            channel_sync.normalize_channel('tiktok', 'https://example.com/@wrong')

    def test_setup_list_remove_and_parsers(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            ch_path = root / 'channels.json'
            answers = iter(['horror', 'horror-comedy', '@TestYT', '', '@TestTT', 'skit', ''])
            printed = []
            data = channel_sync.setup_channels_interactive(
                channels_path=ch_path,
                input_fn=lambda _p: next(answers),
                print_fn=printed.append,
            )
            self.assertEqual(len(data['channels']), 2)
            self.assertTrue(any('git-ignored' in line for line in printed))
            removed = channel_sync.remove_channel('tiktok', '@TestTT', channels_path=ch_path)
            self.assertEqual(removed, 1)
            self.assertEqual(len(channel_sync.load_channels(ch_path)['channels']), 1)

        self.assertEqual(channel_sync.parse_youtube_channel_id(YT_HTML), 'UC1234567890123456789012')
        self.assertEqual(channel_sync._parse_compact_count('1.2 thousand views'), 1200)
        self.assertEqual(channel_sync._parse_compact_count('3.4 million views'), 3_400_000)

        lockup_html = '<html><script>var ytInitialData = ' + json.dumps({
            'contents': {
                'shortsLockupViewModel': {
                    'entityId': 'shorts-shelf-item-SH01',
                    'accessibilityText': 'Night Train Warning, 2.5 thousand views - play Short',
                    'onTap': {'innertubeCommand': {'reelWatchEndpoint': {'videoId': 'SH01'}}},
                }
            }
        }) + ';</script></html>'
        sh_posts = channel_sync.parse_youtube_initial_data(lockup_html)
        self.assertEqual(len(sh_posts), 1)
        self.assertEqual(sh_posts[0]['video_id'], 'SH01')
        self.assertEqual(sh_posts[0]['title'], 'Night Train Warning')
        self.assertEqual(sh_posts[0]['views'], 2500)

        # RSS 503 falls back cleanly to /shorts ytInitialData
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            ch_path = root / 'channels.json'
            channel_sync.upsert_channel('youtube', 'https://www.youtube.com/channel/UC1234567890123456789012', 'analog', channels_path=ch_path)

            def rss_503_fetch(u: str) -> str:
                if 'feeds/videos.xml' in u:
                    raise RuntimeError('503 Server Error')
                if u.endswith('/shorts'):
                    return lockup_html
                return '<html></html>'

            res = channel_sync.pull_all(
                channels_path=ch_path,
                profile_path=root / 'profile.json',
                history_path=root / 'history.jsonl',
                fetcher=rss_503_fetch,
            )
            self.assertEqual(res['updated'], 1)
            self.assertEqual(res['channels'][0]['status'], 'ok')
        rss_posts = channel_sync.parse_youtube_rss(YT_RSS)
        self.assertEqual(len(rss_posts), 1)
        self.assertEqual(rss_posts[0]['views'], 14200)
        self.assertEqual(rss_posts[0]['title'], 'Signal Under The Pier')

        init_posts = channel_sync.parse_youtube_initial_data(YT_HTML)
        self.assertEqual(init_posts[0]['views'], 1200)
        self.assertEqual(init_posts[0]['duration'], 72.0)

        tt_posts, tt_status = channel_sync.parse_tiktok_profile_html(TT_HTML)
        self.assertEqual(tt_status, 'ok')
        self.assertEqual(tt_posts[0]['views'], 8500)
        self.assertEqual(tt_posts[0]['duration'], 68.0)

        ig_posts, ig_status = channel_sync.parse_instagram_profile_html(IG_HTML)
        self.assertEqual(ig_status, 'ok')
        self.assertEqual(ig_posts[0]['views'], 5400)
        self.assertEqual(ig_posts[0]['title'], 'Sample Three')

        gated_tt, g_status = channel_sync.parse_tiktok_profile_html('<html>Verify you are human captcha</html>')
        self.assertEqual(gated_tt, [])
        self.assertEqual(g_status, 'gated')

        gated_ig, ig_g_status = channel_sync.parse_instagram_profile_html('<html>Please log in accounts/login</html>')
        self.assertEqual(gated_ig, [])
        self.assertEqual(ig_g_status, 'gated')

    def test_pull_all_and_import_csv_json(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            ch_path = root / 'channels.json'
            prof_path = root / 'profile.json'
            hist_path = root / 'history.jsonl'

            empty = channel_sync.pull_all(
                channels_path=ch_path,
                profile_path=prof_path,
                history_path=hist_path,
                fetcher=lambda _u: '',
            )
            self.assertTrue(empty['needs_setup'])

            channel_sync.upsert_channel('youtube', '@TestYT', 'horror-comedy', channels_path=ch_path)
            channel_sync.upsert_channel('tiktok', '@TestTT', 'horror-comedy', channels_path=ch_path)
            channel_sync.upsert_channel('instagram', '@TestIG', 'horror-comedy', channels_path=ch_path)

            def fake_fetch(url: str) -> str:
                if 'feeds/videos.xml' in url:
                    return YT_RSS
                if 'youtube.com' in url:
                    return YT_HTML
                if 'tiktok.com' in url:
                    return '<html>captcha verify you are human</html>'
                if 'instagram.com' in url:
                    return '<html>accounts/login</html>'
                raise AssertionError(url)

            summary = channel_sync.pull_all(
                channels_path=ch_path,
                profile_path=prof_path,
                history_path=hist_path,
                fetcher=fake_fetch,
            )
            self.assertFalse(summary['needs_setup'])
            self.assertEqual(summary['updated'], 1)
            self.assertEqual(len(summary['warnings']), 2)
            self.assertTrue(hist_path.is_file())
            self.assertEqual(len(channel_metrics.load_profile(prof_path)['posts']), 1)

            csv_path = root / 'tt.csv'
            csv_path.write_text('title,views,date,duration\nExported Reel,9100,2026-12-27,65\n', encoding='utf-8')
            self.assertEqual(channel_sync.import_posts('tiktok', csv_path, 'horror-comedy', profile_path=prof_path), 1)

            json_path = root / 'ig.json'
            json_path.write_text(json.dumps([{'title': 'Exported IG', 'views': 4400, 'duration': 62}]), encoding='utf-8')
            self.assertEqual(channel_sync.import_posts('instagram', json_path, 'horror-comedy', profile_path=prof_path), 1)
            self.assertEqual(len(channel_metrics.load_profile(prof_path)['posts']), 3)

            # TikTok Studio Content CSV with header aliases
            tt_content = root / 'content.csv'
            tt_content.write_text('"Video title","Total views","Date posted"\n"Night Train","18.5K","2026-12-28"\n', encoding='utf-8')
            self.assertEqual(channel_sync.import_posts('tiktok', tt_content, 'horror-comedy', profile_path=prof_path), 1)
            self.assertEqual(len(channel_metrics.load_profile(prof_path)['posts']), 4)

            # TikTok Studio Overview ZIP
            import zipfile
            zip_path = root / 'Overview_demo.zip'
            with zipfile.ZipFile(zip_path, 'w') as zf:
                zf.writestr('Overview.csv', '"Date","Video Views","Profile Views","Likes","Comments","Shares"\n"December 1","0","0","0","0","0"\n"December 2","1000","50","100","5","10"\n')
            self.assertEqual(channel_sync.import_posts('tiktok', zip_path, 'horror-comedy', profile_path=prof_path), 2)
            ov = channel_metrics.load_profile(prof_path)['daily_overview']['tiktok']
            self.assertEqual(ov['total_views'], 1000)
            self.assertEqual(ov['active_days'], 1)
            self.assertEqual(ov['like_rate_pct'], 10.0)

    def test_official_tiktok_and_instagram_api_pullers(self):
        fake_lookup = lambda plat, _h: ({'id': f'{plat}-1', 'account_id': 'ig_123', 'extra': {'ig_user_id': 'ig_123'}}, {'access_token': 'tok'})

        def tt_req(method, url, platform, **_kw):
            self.assertEqual(method, 'POST')
            self.assertIn('video/list', url)
            self.assertEqual(platform, 'tiktok')
            payload = {
                'data': {
                    'videos': [{
                        'id': 'v999',
                        'title': 'Dock Signal',
                        'create_time': 1766880000,
                        'duration': 67,
                        'view_count': 42000,
                        'like_count': 3100,
                        'comment_count': 88,
                        'share_count': 240,
                    }]
                }
            }
            return 200, {}, json.dumps(payload).encode('utf-8')

        tt_posts, tt_status, tt_msg = channel_sync._pull_tiktok_api('@demo', requester=tt_req, account_lookup=fake_lookup)
        self.assertEqual(tt_status, 'ok')
        self.assertIn('Display API', tt_msg)
        self.assertEqual(len(tt_posts), 1)
        self.assertEqual(tt_posts[0]['views'], 42000)
        self.assertEqual(tt_posts[0]['duration'], 67.0)
        self.assertEqual(tt_posts[0]['title'], 'Dock Signal')

        def ig_req(method, url, platform, **_kw):
            self.assertEqual(method, 'GET')
            self.assertEqual(platform, 'instagram')
            if '/insights' in url:
                return 200, {}, json.dumps({
                    'data': [
                        {'name': 'views', 'values': [{'value': 15800}]},
                        {'name': 'shares', 'values': [{'value': 120}]},
                    ]
                }).encode('utf-8')
            return 200, {}, json.dumps({
                'data': [{
                    'id': 'ig_m1',
                    'caption': 'Sample Four\n#horror',
                    'timestamp': '2026-12-29T12:00:00+0000',
                    'like_count': 950,
                    'comments_count': 44,
                    'media_type': 'REELS',
                }]
            }).encode('utf-8')

        ig_posts, ig_status, ig_msg = channel_sync._pull_instagram_api('demo', requester=ig_req, account_lookup=fake_lookup)
        self.assertEqual(ig_status, 'ok')
        self.assertIn('Graph API', ig_msg)
        self.assertEqual(len(ig_posts), 1)
        self.assertEqual(ig_posts[0]['views'], 15800)
        self.assertEqual(ig_posts[0]['shares'], 120)
        self.assertEqual(ig_posts[0]['title'], 'Sample Four')
        self.assertEqual(ig_posts[0]['date'], '2026-12-29')


class DailyLoopTests(unittest.TestCase):
    def test_playbook_keeps_hits_beyond_the_top_series(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / 'outcomes.md'
            series = [{'title': f'Part {i}', 'ratio': 10, 'views': 100} for i in range(6)]
            other = {'title': 'Different format', 'ratio': 4, 'views': 40}
            report = {'platforms': {'tiktok': {'recent': series + [other]}}}
            daily_loop.sync_playbook_outcomes(report, playbook_path=path)
            self.assertIn('Different format', path.read_text(encoding='utf-8'))

    def test_prepare_brief_experiment_and_streak_modes(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            ch_path = root / 'channels.json'
            prof_path = root / 'profile.json'
            hist_path = root / 'history.jsonl'
            vault_path = root / 'monsters.json'
            rev_dir = root / 'review'
            loop_dir = root / 'loop'
            (rev_dir / 'Existing-Cut').mkdir(parents=True)
            vault_path.write_text(json.dumps({
                'version': 1,
                'monsters': [{'slug': 'sea-stalker', 'name': 'Sea Stalker', 'rig': 'skinned-bone', 'engine': 'blender', 'status': 'approved'}],
            }), encoding='utf-8')

            b1 = daily_loop.prepare_daily_brief(
                channels_path=ch_path,
                profile_path=prof_path,
                history_path=hist_path,
                monsters_path=vault_path,
                review_root=rev_dir,
                loop_dir=loop_dir,
                skip_pull=True,
                today='2026-12-29',
            )
            self.assertEqual(b1['directive']['mode'], 'viral_experiment')
            self.assertEqual(b1['existing_review_slugs'], ['Existing-Cut'])
            self.assertEqual(len(b1['approved_monsters']), 1)
            self.assertTrue(Path(b1['files']['markdown']).is_file())
            prompt_text = Path(b1['files']['agent_prompt']).read_text(encoding='utf-8')
            # One page: everything else arrives stage by stage.
            self.assertLess(len(prompt_text.split()), 400)
            self.assertIn('src/pipeline.py start', prompt_text)
            self.assertIn('Never approve or publish', prompt_text)
            self.assertEqual(daily_loop.DEFAULT_AUTO_PRESETS['monster_mode'], 'auto')
            self.assertEqual(daily_loop.DEFAULT_AUTO_PRESETS['opening_policy'], 'free')
            self.assertIn('## Approved Monster Vault (reuse ONLY if it genuinely fits the story)', Path(b1['files']['markdown']).read_text(encoding='utf-8'))
            self.assertIn('Risk: 50% (Balanced)', prompt_text)

            self.assertEqual(daily_loop.experiment_profile(-10)['level'], 0)
            self.assertEqual(daily_loop.experiment_profile(15)['band'], 'Safe / Proven')
            comedy_exp = daily_loop.experiment_profile(75, niche='comedy')
            self.assertEqual(comedy_exp['band'], 'Bold')
            self.assertEqual(comedy_exp['niche'], 'comedy')
            self.assertNotIn('comedy-horror', comedy_exp['guidance'])
            self.assertIn('comedy', comedy_exp['guidance'])
            scifi_exp = daily_loop.experiment_profile(75, niche='sci-fi')
            self.assertIn('sci-fi', scifi_exp['guidance'])
            self.assertNotIn('comedy-horror', scifi_exp['guidance'])
            self.assertEqual(daily_loop.experiment_profile(120)['band'], 'Wild Lab')
            self.assertEqual(daily_loop.experiment_profile(120)['level'], 100)

            channel_sync.save_channels({'version': 1, 'channels': [{'platform': 'youtube', 'url': 'https://www.youtube.com/@SciFiDemo', 'handle': '@SciFiDemo', 'niche': 'sci-fi'}]}, ch_path)
            b_wild = daily_loop.prepare_daily_brief(
                channels_path=ch_path,
                profile_path=prof_path,
                history_path=hist_path,
                monsters_path=vault_path,
                review_root=rev_dir,
                loop_dir=loop_dir,
                skip_pull=True,
                today='2026-12-31',
                experiment_level=95,
            )
            self.assertEqual(b_wild['experiment']['band'], 'Wild Lab')
            self.assertEqual(b_wild['experiment']['niche'], 'sci-fi')
            self.assertIn('95% (Wild Lab)', Path(b_wild['files']['agent_prompt']).read_text(encoding='utf-8'))
            self.assertIn('95% (Wild Lab)', Path(b_wild['files']['markdown']).read_text(encoding='utf-8'))

            norm = daily_loop.normalize_presets({
                'style': 'analog',
                'renderer': 'three',
                'voice_source': 'elevenlabs',
                'voice': 'invalid',
                'direction_note': '  crisp   deadpan  ',
                'idea_seed': '  Laundromat dryer #4   returns warm keys. \n Twist: the keys open your childhood room. ',
            })
            self.assertEqual(norm['style'], 'analog')
            self.assertEqual(norm['renderer'], 'three')
            self.assertEqual(norm['voice_source'], 'elevenlabs')
            self.assertEqual(norm['voice'], 'auto')
            self.assertEqual(norm['direction_note'], 'crisp deadpan')
            self.assertEqual(norm['idea_seed'], 'Laundromat dryer #4 returns warm keys.\nTwist: the keys open your childhood room.')
            norm_el = daily_loop.normalize_presets({'voice_source': 'elevenlabs', 'voice': '21m00Tcm4TlvDq8ikWAM'})
            self.assertEqual(norm_el['voice'], '21m00Tcm4TlvDq8ikWAM')
            norm_el_kokoro = daily_loop.normalize_presets({'voice_source': 'elevenlabs', 'voice': 'classic'})
            self.assertEqual(norm_el_kokoro['voice'], 'auto')
            norm_none = daily_loop.normalize_presets({'voice_source': 'none', 'voice': 'classic'})
            self.assertEqual(norm_none['voice'], 'auto')
            self.assertEqual(daily_loop.DEFAULT_AUTO_PRESETS['gpu_yield_ms'], '60')
            self.assertEqual(daily_loop.normalize_presets({'gpu_yield_ms': '120'})['gpu_yield_ms'], '120')
            self.assertEqual(daily_loop.normalize_presets({'gpu_yield_ms': '999'})['gpu_yield_ms'], '60')
            self.assertEqual(daily_loop.DEFAULT_AUTO_PRESETS['render_fps'], '24')
            self.assertEqual(daily_loop.normalize_presets({'render_fps': '30'})['render_fps'], '30')
            self.assertEqual(daily_loop.normalize_presets({'render_fps': '99'})['render_fps'], '24')
            self.assertEqual(daily_loop.DEFAULT_AUTO_PRESETS['recurring_cast'], 'auto')
            self.assertEqual(daily_loop.normalize_presets({'recurring_cast': 'on'})['recurring_cast'], 'on')
            self.assertEqual(daily_loop.normalize_presets({'recurring_cast': 'off'})['recurring_cast'], 'off')
            self.assertEqual(daily_loop.normalize_presets({'recurring_cast': 'bogus'})['recurring_cast'], 'auto')

            # Verify recurring_cast='on' injects cast block and 'off' suppresses it
            fake_cast_root = root / 'fake_cast'
            (fake_cast_root / 'src' / 'productions').mkdir(parents=True, exist_ok=True)
            (fake_cast_root / 'src' / 'productions' / 'recurring_cast.py').write_text(
                "CAST_SPECS = {'Alpha': {'role': 'Lead'}}\nNPC_SPECS = {'NPC_One': {}}\n",
                encoding='utf-8',
            )
            with mock.patch.object(daily_loop, 'ROOT', fake_cast_root):
                b_on = daily_loop.prepare_daily_brief(
                    channels_path=ch_path, profile_path=prof_path, history_path=hist_path,
                    monsters_path=vault_path, review_root=rev_dir, loop_dir=loop_dir,
                    skip_pull=True, today='2027-01-02', presets={'recurring_cast': 'on'},
                )
                on_prompt = Path(b_on['files']['agent_prompt']).read_text(encoding='utf-8')
                on_md = Path(b_on['files']['markdown']).read_text(encoding='utf-8')
                self.assertIn('NPC_One', on_md)
                b_auto = daily_loop.prepare_daily_brief(
                    channels_path=ch_path, profile_path=prof_path, history_path=hist_path,
                    monsters_path=vault_path, review_root=rev_dir, loop_dir=loop_dir,
                    skip_pull=True, today='2027-01-04', presets={'recurring_cast': 'auto'},
                )
                for key in ('agent_prompt', 'markdown'):
                    self.assertNotIn('Alpha', Path(b_auto['files'][key]).read_text(encoding='utf-8'))
                b_off = daily_loop.prepare_daily_brief(
                    channels_path=ch_path, profile_path=prof_path, history_path=hist_path,
                    monsters_path=vault_path, review_root=rev_dir, loop_dir=loop_dir,
                    skip_pull=True, today='2027-01-03', presets={'recurring_cast': 'off'},
                )
                off_prompt = Path(b_off['files']['agent_prompt']).read_text(encoding='utf-8')
                self.assertNotIn('recurring_cast.py', off_prompt)

            b_pre = daily_loop.prepare_daily_brief(
                channels_path=ch_path,
                profile_path=prof_path,
                history_path=hist_path,
                monsters_path=vault_path,
                review_root=rev_dir,
                loop_dir=loop_dir,
                skip_pull=True,
                today='2027-01-01',
                experiment_level=95,
                presets=norm,
            )
            self.assertEqual(b_pre['presets']['voice_source'], 'elevenlabs')
            self.assertEqual(b_pre['presets']['renderer'], 'three')
            pre_prompt = Path(b_pre['files']['agent_prompt']).read_text(encoding='utf-8')
            pre_md = Path(b_pre['files']['markdown']).read_text(encoding='utf-8')
            self.assertIn('Creator Idea & Notes', pre_md)
            self.assertIn('Laundromat dryer #4 returns warm keys.', pre_md)
            self.assertIn('Laundromat dryer #4 returns warm keys.', pre_prompt)
            self.assertIn('Twist: the keys open your childhood room.', pre_prompt)
            self.assertIn('locked style `analog`', pre_prompt)
            self.assertIn('renderer `three`', pre_prompt)
            self.assertIn('crisp deadpan', pre_md)
            self.assertIn('## Automation Presets', Path(b_pre['files']['markdown']).read_text(encoding='utf-8'))

            for idx, v in enumerate((1000, 1100, 900, 1000, 1050, 950, 1000, 1100, 900, 6200)):      # no streak before ten posts
                channel_metrics.log_post(
                    platform='youtube',
                    title=f'Ep {idx}',
                    views=v,
                    series_format='horror-comedy',
                    duration=68,
                    post_date=f'2026-12-2{idx}',
                    profile_path=prof_path,
                )

            b2 = daily_loop.prepare_daily_brief(
                channels_path=ch_path,
                profile_path=prof_path,
                history_path=hist_path,
                monsters_path=vault_path,
                review_root=rev_dir,
                loop_dir=loop_dir,
                skip_pull=True,
                today='2026-12-30',
            )
            self.assertEqual(b2['directive']['mode'], 'streak_plus_viral_experiment')
            self.assertEqual(len(b2['streaks']), 1)

            pb_path = Path(b2['files']['playbook'])
            self.assertTrue(pb_path.is_file())
            pb_text = pb_path.read_text(encoding='utf-8')
            self.assertIn('REAL HITS (>=3x median)', pb_text)
            self.assertIn('Ep 9', pb_text)

            # A custom profile without a review override must never replace live outcomes.
            daily_loop.save_schedule({'presets': {'idea_seed': 'One episode only', 'recurring_cast': 'off'}}, loop_dir)
            with mock.patch.object(daily_loop, 'DEFAULT_PLAYBOOK', root / 'live.md'):
                chained = daily_loop.prepare_daily_brief(
                    channels_path=ch_path, profile_path=prof_path, history_path=hist_path,
                    monsters_path=vault_path, loop_dir=loop_dir, skip_pull=True,
                    previous_approved='previous', today='2027-01-05',
                )
                self.assertEqual(Path(chained['files']['playbook']), pb_path)
                self.assertFalse((root / 'live.md').exists())
                # No video has used this idea, so it is for the next one. pipeline.start_saved clears it.
                self.assertEqual(chained['presets']['idea_seed'], 'One episode only')
                self.assertIn('One episode only', Path(chained['files']['agent_prompt']).read_text(encoding='utf-8'))
                self.assertEqual(chained['presets']['recurring_cast'], 'off')
                self.assertEqual(daily_loop.load_schedule(loop_dir)['presets']['idea_seed'], 'One episode only')
            daily_loop.save_schedule({}, loop_dir)

            # Re-sync preserves manual WIN/SWIPE lessons outside the marker block
            pb_path.write_text(pb_text + '- WIN: Close-up timer on 0.0s held viewers.\n', encoding='utf-8')
            channel_metrics.log_post(
                platform='youtube',
                title='Flop Cut',
                views=200,
                series_format='horror-comedy',
                duration=68,
                post_date='2026-12-31',
                profile_path=prof_path,
            )
            b3 = daily_loop.prepare_daily_brief(
                channels_path=ch_path,
                profile_path=prof_path,
                history_path=hist_path,
                monsters_path=vault_path,
                review_root=rev_dir,
                loop_dir=loop_dir,
                skip_pull=True,
                today='2026-12-31',
            )
            pb_after = pb_path.read_text(encoding='utf-8')
            self.assertIn('Close-up timer on 0.0s held viewers.', pb_after)
            self.assertIn('Flop Cut', pb_after)
            self.assertIn('REAL FLOPS (<0.5x median)', pb_after)
            p3_text = Path(b3['files']['agent_prompt']).read_text(encoding='utf-8')
            self.assertIn('Flop Cut', b3['recent_titles'])
            self.assertIn('Flop Cut', p3_text)

            blend_pre = daily_loop.normalize_presets({
                'genre_primary': 'horror',
                'genre_blend': 'comedy',
                'genre_ratio': '70/30',
            })
            self.assertEqual(daily_loop.format_genre_blend(blend_pre), 'horror + comedy (70/30)')
            b_blend = daily_loop.prepare_daily_brief(
                channels_path=ch_path,
                profile_path=prof_path,
                history_path=hist_path,
                monsters_path=vault_path,
                review_root=rev_dir,
                loop_dir=loop_dir,
                skip_pull=True,
                today='2027-01-02',
                presets=blend_pre,
            )
            self.assertIn('horror + comedy (70/30)', Path(b_blend['files']['markdown']).read_text(encoding='utf-8'))
            self.assertIn('Genre: horror + comedy', Path(b_blend['files']['agent_prompt']).read_text(encoding='utf-8'))
            self.assertIn('horror + comedy (70/30)', Path(b_blend['files']['agent_prompt']).read_text(encoding='utf-8'))

            auto_tiers = daily_loop.resolve_tier_models('auto')
            self.assertNotIn('claude', str(auto_tiers).lower())
            astra_tiers = daily_loop.resolve_tier_models('gpt-6.3-astra')
            self.assertEqual(astra_tiers['balanced']['model'], 'gpt-6.3-astra')
            self.assertEqual(astra_tiers['lightweight']['model'], 'gpt-6.2-sol')
            self.assertNotIn('claude', str(astra_tiers).lower())
            neon_tiers = daily_loop.resolve_tier_models('gemini-4-neon')
            self.assertEqual(neon_tiers['balanced']['model'], 'gemini-4-neon')
            self.assertEqual(neon_tiers['lightweight']['model'], 'gemini-2.5-flash')
            self.assertNotIn('claude', str(neon_tiers).lower())
            opus_tiers = daily_loop.resolve_tier_models('claude-opus-5-6')
            self.assertEqual(opus_tiers['balanced']['model'], 'claude-opus-5-6')
            self.assertEqual(opus_tiers['lightweight']['model'], 'claude-sonnet-5-6')

    def test_quality_gate_pass_and_fail(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            scene_file = root / 'scene.py'
            scene_file.write_text('# stub', encoding='utf-8')
            vault_path = root / 'monsters.json'
            vault_path.write_text(json.dumps({
                'version': 1,
                'monsters': [{'slug': 'kaiju-rig', 'name': 'Kaiju', 'rig': 'skinned-bone', 'engine': 'blender', 'status': 'approved'}],
            }), encoding='utf-8')
            good_tel = root / 'good_tel.json'
            good_tel.write_text(json.dumps({
                'rig_name': 'kaiju-rig',
                'rig_height': 4.0,
                'floor_y': 0.0,
                'samples': [
                    {'t': 0.0, 'root_pos': [0, 0, 0], 'root_rot': [0, 0, 0], 'joints': {'hip': 0}},
                    {'t': 0.5, 'root_pos': [0, 0, 0.2], 'root_rot': [0, 5, 0], 'joints': {'hip': 10}},
                ],
            }), encoding='utf-8')
            bad_tel = root / 'bad_tel.json'
            bad_tel.write_text(json.dumps({
                'rig_name': 'kaiju-rig',
                'rig_height': 4.0,
                'floor_y': 0.0,
                'samples': [
                    {'t': 0.0, 'root_pos': [0, 0, 0], 'root_rot': [0, 0, 0], 'joints': {'hip': 0}},
                    {'t': 0.1, 'root_pos': [0, 0, 10.0], 'root_rot': [0, 0, 0], 'joints': {'hip': 0}},
                ],
            }), encoding='utf-8')

            ep = stories.Episode(
                id='loop-test',
                title='Loop-Test',
                part=None,
                duration=65,
                script=[
                    (0, 'A horn rang twice.'),
                    (12, 'The dock stayed empty.'),
                    (24, 'Water rose past steel.'),
                    (36, 'Two lights blinked back.'),
                    (48, 'I killed the radio.'),
                    (58, 'The line kept ringing.'),
                ],
                scene_module='scene.py',
                sound_key='loop-test',
                style='analog',
            )

            with (
                mock.patch.object(daily_loop, 'ROOT', root),
                mock.patch.object(stories, 'get_episode', return_value=ep),
                mock.patch.object(stories, 'review_dir', return_value=root / 'review' / 'Loop-Test'),
                mock.patch('check.check_script', return_value=(['A HORN RANG'], 22)),
            ):
                ok_res = daily_loop.run_quality_gate(
                    episode_id='loop-test',
                    monster_slug='kaiju-rig',
                    telemetry_path=good_tel,
                    monsters_path=vault_path,
                    loop_dir=root / 'loop',
                    metrics_path=root / 'metrics.jsonl',
                )
                self.assertTrue(ok_res['ok'])
                self.assertEqual(ok_res['blockers'], [])
                self.assertTrue(Path(ok_res['saved_to']).is_file())

                bad_res = daily_loop.run_quality_gate(
                    episode_id='loop-test',
                    monster_slug='missing-rig',
                    telemetry_path=bad_tel,
                    monsters_path=vault_path,
                    loop_dir=root / 'loop',
                    metrics_path=root / 'metrics.jsonl',
                )
                self.assertFalse(bad_res['ok'])
                self.assertTrue(bad_res['retake_recommended'])
                self.assertTrue(any('model:' in b for b in bad_res['blockers']))
                self.assertTrue(any('motion_telemetry:' in b for b in bad_res['blockers']))

                fake_mp4 = root / 'review' / 'Loop-Test' / 'TikTok.mp4'
                fake_mp4.parent.mkdir(parents=True, exist_ok=True)
                fake_mp4.write_bytes(b'mp4')
                fake_vrep = {
                    'media': {'duration_sec': 65.0, 'audio_stream': 'aac'},
                    'audio': {'flags': ['audio_clipping_risk (max_volume=0.0 dB)']},
                    'visual_summary': {'samples': 20, 'too_dark_timestamps': [0.0], 'frozen_runs': []},
                    'out_dir': str(root / 'vrev'),
                }
                with mock.patch('video_review.review_video', return_value=fake_vrep):
                    vbad = daily_loop.run_quality_gate(
                        episode_id='loop-test',
                        video_path=fake_mp4,
                        monsters_path=vault_path,
                        loop_dir=root / 'loop',
                        metrics_path=root / 'metrics.jsonl',
                    )
                self.assertFalse(vbad['ok'])
                self.assertTrue(any('Frame 1 (0.0s) is too dark' in b for b in vbad['blockers']))
                self.assertTrue(any('Audio clipping detected' in b for b in vbad['blockers']))

    def test_schedule_command_preview(self):
        info = daily_loop.schedule_command('07:30', '', apply=False)
        self.assertFalse(info['applied'])
        self.assertIn('schtasks', info['schtasks_command'])
        self.assertIn('07:30', info['schtasks_command'])
        self.assertIn('daily_loop.py prepare', info['slash_schedule_prompt'])

    def test_release_gate_and_non_kokoro_check(self):
        import check as check_mod
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / 'scene.py').write_text('# stub\n', encoding='utf-8')
            rev_dir = root / 'review' / 'Release-Test'
            rev_dir.mkdir(parents=True)
            ep = stories.Episode(
                id='release-test',
                title='Release-Test',
                part=None,
                duration=65,
                script=[
                    (0, 'A horn rang twice.'),
                    (12, 'The dock stayed empty.'),
                    (24, 'Water rose past steel.'),
                    (36, 'Two lights blinked back.'),
                    (48, 'I killed the radio.'),
                    (58, 'The line kept ringing.'),
                ],
                scene_module='scene.py',
                sound_key='release-test',
                style='analog',
                voice='auto',
                opening_policy='free',
            )
            with (
                mock.patch.object(daily_loop, 'ROOT', root),
                mock.patch.object(stories, 'get_episode', return_value=ep),
                mock.patch.object(stories, 'review_dir', return_value=rev_dir),
                mock.patch('check.check_script', return_value=(['A HORN'], 22)),
            ):
                for _ in range(3):
                    preview = daily_loop.run_quality_gate(
                        episode_id='release-test', loop_dir=root / 'loop',
                        metrics_path=root / 'metrics.jsonl',
                    )
                    self.assertNotIn('release', preview['retake_counts'])
                    self.assertFalse(preview['circuit_breaker'])
                missing_res = daily_loop.run_quality_gate(
                    episode_id='release-test',
                    require_release=True,
                    loop_dir=root / 'loop',
                    metrics_path=root / 'metrics.jsonl',
                )
                self.assertFalse(missing_res['ok'])
                # A cover nobody has made yet is the next job, not a failed attempt.
                self.assertEqual(missing_res["retake_counts"]["release"], 0)
                self.assertTrue(any('release:' in b for b in missing_res['blockers']))

                (rev_dir / 'thumbnail.png').write_bytes(b'png')
                (rev_dir / 'thumbnail-grid-check.png').write_bytes(b'png')
                (rev_dir / 'tiktok-upload.txt').write_text('Sound: Demo Track\n', encoding='utf-8')
                (rev_dir / 'upload-package.json').write_text(
                    json.dumps({'tiktok': {'sound_search_hint': 'Demo Track Artist'}}),
                    encoding='utf-8',
                )
                ok_res = daily_loop.run_quality_gate(
                    episode_id='release-test',
                    require_release=True,
                    loop_dir=root / 'loop',
                    metrics_path=root / 'metrics.jsonl',
                )
                self.assertTrue(ok_res['ok'])
                self.assertTrue(ok_res['checks']['release']['ok'])

            class _FakeTokenizer:
                def phonemize(self, s):
                    return s
                def tokenize(self, s):
                    return s.split()

            class _FakeNarrator:
                def __init__(self, voice):
                    self.voice = voice
                    self.tokenizer = _FakeTokenizer()

            with mock.patch.object(check_mod, 'Narrator', _FakeNarrator):
                labels, count = check_mod.check_script(ep)
                self.assertGreater(count, 0)
                self.assertGreater(len(labels), 0)

                bad_ep = stories.Episode(
                    id='bad-voice', title='Bad', part=None, duration=65,
                    script=[(0, 'Hello there.')], scene_module='scene.py',
                    sound_key='bad', voice='not-a-real-voice', opening_policy='free',
                )
                with self.assertRaisesRegex(ValueError, 'Choose a voice'):
                    check_mod.check_script(bad_ep)

                rec_ep = stories.Episode(
                    id='rec-voice', title='Rec', part=None, duration=65,
                    script=[(0, 'Hello there.')], scene_module='scene.py',
                    sound_key='rec', voice='elevenlabs-custom',
                    recordings={0: 'take0.wav', 1: 'take1.wav'}, opening_policy='free',
                )
                rec_ep.script.append((13.5, 'Wait.'))
                rec_labels, rec_count = check_mod.check_script(rec_ep)
                self.assertEqual(rec_count, 3)
                import audio
                with mock.patch.object(audio, 'Narrator') as local:
                    self.assertEqual(audio._local_voices(rec_ep, {}, True), {})
                    rec_ep.recordings.pop(1)
                    with self.assertRaisesRegex(ValueError, 'cue indices'):
                        audio._local_voices(rec_ep, {}, True)
                    local.assert_not_called()
                self.assertTrue(rec_labels)

    def test_circuit_breaker_and_resumable_state(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            loop_dir = root / 'loop'
            metrics_path = root / 'metrics.jsonl'
            ep = stories.Episode(
                id='cb-test', title='CB-Test', part=None, duration=65,
                script=[(0, 'Line one.'), (20, 'Line two.'), (40, 'Line three.')],
                scene_module='missing_scene.py', sound_key='cb-test', style='analog',
                opening_policy='free',
            )
            with (
                mock.patch.object(daily_loop, 'ROOT', root),
                mock.patch.object(stories, 'get_episode', return_value=ep),
                mock.patch.object(stories, 'review_dir', return_value=root / 'review' / 'CB-Test'),
                mock.patch('check.check_script', return_value=(['LINE ONE'], 6)),
            ):
                r1 = daily_loop.run_quality_gate(episode_id='cb-test', loop_dir=loop_dir, metrics_path=metrics_path)
                self.assertIn('prose', r1['checks']['script'])
                self.assertFalse(r1['circuit_breaker'])
                self.assertTrue(r1['retake_recommended'])
                r2 = daily_loop.run_quality_gate(episode_id='cb-test', loop_dir=loop_dir, metrics_path=metrics_path)
                self.assertFalse(r2['circuit_breaker'])
                r3 = daily_loop.run_quality_gate(episode_id='cb-test', loop_dir=loop_dir, metrics_path=metrics_path)
                self.assertTrue(r3['circuit_breaker'])
                self.assertFalse(r3['retake_recommended'])
                self.assertIn('model', r3['blocked_stages'])
                self.assertTrue(Path(r3['escalation_file']).is_file())

            st = daily_loop.load_pipeline_state('CB-Test', loop_dir)
            self.assertEqual(st['retake_counts']['model'], 3)
            self.assertTrue(st['circuit_breaker'])
            daily_loop.update_pipeline_stage('CB-Test', 'scripts_top3', 'done', 'A,C,H', loop_dir=loop_dir)
            self.assertIn('idea_pick', daily_loop.PIPELINE_STAGES)
            self.assertIn('script_95', daily_loop.PIPELINE_STAGES)
            self.assertIn('prose_doctor', daily_loop.PIPELINE_STAGES)
            self.assertLess(daily_loop.PIPELINE_STAGES.index('idea_pick'), daily_loop.PIPELINE_STAGES.index('scripts_top3'))
            self.assertLess(daily_loop.PIPELINE_STAGES.index('scripts_top3'), daily_loop.PIPELINE_STAGES.index('prose_doctor'))
            self.assertLess(daily_loop.PIPELINE_STAGES.index('prose_doctor'), daily_loop.PIPELINE_STAGES.index('script_95'))
            self.assertLess(daily_loop.PIPELINE_STAGES.index('script_95'), daily_loop.PIPELINE_STAGES.index('winner_81'))
            daily_loop.update_pipeline_stage('CB-Test', 'prose_doctor', 'done', 'Punched up Top 3', loop_dir=loop_dir)
            reloaded = daily_loop.load_pipeline_state('CB-Test', loop_dir)
            self.assertEqual(reloaded['stages']['scripts_top3']['status'], 'done')
            self.assertEqual(reloaded['stages']['prose_doctor']['status'], 'done')
            self.assertTrue(metrics_path.is_file())
            self.assertEqual(len(metrics_path.read_text(encoding='utf-8').splitlines()), 3)

    def test_postmortem_prompt_and_save_preserves_outcomes_and_lessons(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            prof_path = root / 'profile.json'
            loop_dir = root / 'loop'
            pb_path = root / 'scroll-judge-playbook.md'
            channel_metrics.save_profile({
                'posts': [
                    {'platform': 'tiktok', 'title': 'Hit One', 'views': 9000, 'duration': 68, 'date': '2026-12-20', 'series_format': 'default'},
                    {'platform': 'tiktok', 'title': 'Mid One', 'views': 1000, 'duration': 65, 'date': '2026-12-21', 'series_format': 'default'},
                    {'platform': 'tiktok', 'title': 'Mid Two', 'views': 1000, 'duration': 65, 'date': '2026-12-22', 'series_format': 'default'},
                    {'platform': 'tiktok', 'title': 'Flop One', 'views': 120, 'duration': 45, 'date': '2026-12-23', 'series_format': 'default'},
                ]
            }, prof_path)
            rep = channel_metrics.generate_report(channel_metrics.load_profile(prof_path))
            daily_loop.sync_playbook_outcomes(rep, playbook_path=pb_path)
            pb_path.write_text(pb_path.read_text(encoding='utf-8') + '\n- WIN | Existing lesson stays intact.\n', encoding='utf-8')

            pm = daily_loop.build_postmortem_prompt(profile_path=prof_path, playbook_path=pb_path, loop_dir=loop_dir)
            self.assertEqual(len(pm['hits']), 1)
            self.assertEqual(len(pm['flops']), 1)
            self.assertIn('Hit One', pm['prompt'])
            self.assertIn('Flop One', pm['prompt'])
            self.assertIn('save-postmortem', pm['prompt'])
            self.assertTrue(Path(pm['file']).is_file())

            daily_loop.save_postmortem_findings('- Why Hits Won: clear taboo question in first 2s.', playbook_path=pb_path)
            txt = pb_path.read_text(encoding='utf-8')
            self.assertIn('<!-- OUTCOMES_START -->', txt)
            self.assertIn('<!-- POSTMORTEM_START -->', txt)
            self.assertIn('Why Hits Won: clear taboo question', txt)
            self.assertIn('WIN | Existing lesson stays intact.', txt)

            # Updating replaces only the POSTMORTEM block
            daily_loop.save_postmortem_findings('- Why Hits Won: sharper Frame-1 silhouette.', playbook_path=pb_path)
            txt2 = pb_path.read_text(encoding='utf-8')
            self.assertNotIn('clear taboo question', txt2)
            self.assertIn('sharper Frame-1 silhouette', txt2)
            self.assertIn('WIN | Existing lesson stays intact.', txt2)

            import review_studio
            res = review_studio.dispatch('postmortem_prompt', {}, profile_path=prof_path, loop_dir=loop_dir)
            self.assertEqual(res['stage'], 'hits_vs_flops')
            self.assertEqual(res['hits'], 1)
            self.assertEqual(res['flops'], 1)

    def test_follower_growth_and_silhouette_and_jitter_qa(self):
        from PIL import Image, ImageDraw
        import motion_qa
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            prof_path = root / 'profile.json'
            channel_metrics.log_follower_snapshot('tiktok', 1000, snapshot_date='2026-12-01', likes_total=5000, profile_path=prof_path)
            channel_metrics.log_follower_snapshot('tiktok', 1120, snapshot_date='2026-12-23', profile_path=prof_path)
            channel_metrics.log_follower_snapshot('tiktok', 1150, snapshot_date='2026-12-29', profile_path=prof_path)
            channel_metrics.log_follower_snapshot('tiktok', 1142, snapshot_date='2026-12-30', profile_path=prof_path)
            rep = channel_metrics.generate_report(channel_metrics.load_profile(prof_path))
            tt = rep['followers']['tiktok']
            self.assertEqual(tt['current'], 1142)
            self.assertEqual(tt['net_daily'], -8)
            self.assertEqual(tt['net_7d'], 22)
            self.assertEqual(tt['net_30d'], 142)

            # Followers.csv import
            csv_bytes = b'Date,Followers\n2026-12-31,1205\n'
            imp = channel_sync.import_bytes('tiktok', 'Followers.csv', csv_bytes, profile_path=prof_path)
            self.assertEqual(imp['kind'], 'followers')
            self.assertEqual(imp['count'], 1)
            rep2 = channel_metrics.generate_report(channel_metrics.load_profile(prof_path))
            self.assertEqual(rep2['followers']['tiktok']['current'], 1205)
            self.assertEqual(rep2['followers']['tiktok']['net_daily'], 63)

            # TikTok API user.info.stats best-effort snapshot
            fake_lookup = lambda plat, _h: ({'id': 'tt-1', 'account_id': 'open1', 'extra': {}}, {'access_token': 'tok'})
            def fake_req(method, url, platform, **_kw):
                if 'video/list' in url:
                    return 200, {}, json.dumps({'data': {'videos': []}}).encode('utf-8')
                return 200, {}, json.dumps({'data': {'user': {'follower_count': 1300, 'likes_count': 9999, 'video_count': 42}}}).encode('utf-8')
            _, st, msg = channel_sync._pull_tiktok_api('@demo', requester=fake_req, account_lookup=fake_lookup, profile_path=prof_path)
            self.assertEqual(st, 'ok')
            self.assertIn('1,300', msg)

            # Silhouette readability gate: dark still fails, crisp high-contrast silhouette passes
            dark_path = root / 'dark.png'
            Image.new('RGB', (200, 200), (4, 4, 6)).save(dark_path)
            bad_s = motion_qa.analyze_silhouette(dark_path)
            self.assertFalse(bad_s['ok'])
            self.assertEqual(bad_s['findings'][0]['kind'], 'pitch_black_still')

            good_path = root / 'good.png'
            im = Image.new('RGB', (200, 200), (24, 28, 36))
            d = ImageDraw.Draw(im)
            d.rectangle((65, 40, 135, 165), fill=(240, 210, 120), outline=(255, 255, 255), width=4)
            im.save(good_path)
            ok_s = motion_qa.analyze_silhouette(good_path)
            self.assertTrue(ok_s['ok'])

            # Model Gate blocks unreadable still via model_stills
            (root / 'scene.py').write_text('# stub\n', encoding='utf-8')
            ep = stories.Episode(
                id='still-test', title='Still-Test', part=None, duration=65,
                script=[(0, 'Line one.'), (20, 'Line two.'), (40, 'Line three.')],
                scene_module='scene.py', sound_key='still-test', style='analog',
                opening_policy='free',
            )
            with (
                mock.patch.object(daily_loop, 'ROOT', root),
                mock.patch.object(stories, 'get_episode', return_value=ep),
                mock.patch.object(stories, 'review_dir', return_value=root / 'review' / 'Still-Test'),
                mock.patch('check.check_script', return_value=(['LINE ONE'], 6)),
            ):
                gate_bad = daily_loop.run_quality_gate(episode_id='still-test', model_stills=[dark_path], loop_dir=root / 'loop', metrics_path=root / 'm.jsonl')
                self.assertFalse(gate_bad['ok'])
                self.assertTrue(any('Unreadable model still dark.png' in b for b in gate_bad['blockers']))
                gate_ok = daily_loop.run_quality_gate(episode_id='still-test', model_stills=[good_path], loop_dir=root / 'loop', metrics_path=root / 'm.jsonl')
                self.assertTrue(gate_ok['ok'])


if __name__ == '__main__':
    unittest.main()

"""Drive the real loopback app in Chromium. Screenshots are opt-in, synthetic and private."""
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import threading
import unittest
from unittest.mock import patch

from playwright.sync_api import sync_playwright, expect

import narration
import publish
import review_app as app
from review_fixture import retakes, studio
import review_speech
import stories

SHOTS = Path(os.environ['REVIEW_SHOTS']).resolve() if os.environ.get('REVIEW_SHOTS') else None
VOICE = narration.VOICES.resolve()


@contextmanager
def running(server):
    worker=threading.Thread(target=server.serve_forever,kwargs={'poll_interval':.01},daemon=True)
    worker.start()
    try:
        yield 'http://%s:%s/' % server.server_address
    finally:
        server.shutdown();server.server_close();worker.join()


class FixtureProvider(BaseHTTPRequestHandler):
    def log_message(self,*args):
        pass

    def do_POST(self):
        payload=json.loads(self.rfile.read(int(self.headers['Content-Length'])))
        self.server.calls.append(payload)
        if len(self.server.calls)>1:
            self.server.started.set()
            self.server.release.wait(10)
        content='OK' if len(self.server.calls)==1 else json.dumps({'answer':'Review one cue.'})
        data=json.dumps({'choices':[{'finish_reason':'stop','message':{'content':content}}],
                         'usage':{'total_tokens':38}}).encode()
        self.send_response(200);self.send_header('Content-Length',str(len(data)));self.end_headers()
        self.wfile.write(data)


class BrowserReview(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pw=sync_playwright().start()
        cls.addClassCleanup(cls.pw.stop)
        options={'headless':True,'args':['--disable-background-networking']}
        if os.environ.get('REVIEW_CHROME'):
            options['executable_path']=os.environ['REVIEW_CHROME']
        elif os.name=='nt':
            options['channel']='msedge'
        cls.browser=cls.pw.chromium.launch(**options)
        cls.addClassCleanup(cls.browser.close)
        if SHOTS:SHOTS.mkdir(parents=True,exist_ok=True)

    def setUp(self):
        self.errors=[]
        self.calls=[]

    def tearDown(self):
        self.assertEqual(self.errors,[])

    def start(self,split=False):
        self.ep=self.enterContext(studio(cut=True,split=split))
        self.url=self.enterContext(running(app.serve(0,False)))

    def page(self,width=1440,touch=False,large=False):
        context=self.browser.new_context(viewport={'width':width,'height':940 if width>600 else 800},has_touch=touch,
                                         reduced_motion='reduce',permissions=['clipboard-read','clipboard-write'])
        self.addCleanup(context.close)
        page=context.new_page();page.set_default_timeout(5000)
        page.on('pageerror',lambda error:self.errors.append(str(error)))
        page.on('request',lambda request:self.calls.append(request.url))
        if large:
            session=context.new_cdp_session(page)
            session.send('Page.setFontSizes',{'fontSizes':{'standard':22,'fixed':18}})
        page.goto(self.url)
        expect(page.locator('.cue-row').first).to_be_visible()
        return page

    def shot(self,page,name):
        if SHOTS:page.screenshot(path=str(SHOTS/f'{name}.png'),animations='disabled')

    def tab(self,page,name,touch=False):
        tab=page.locator(f'[data-tab="{name}"]')
        if not tab.is_visible():
            menu=page.locator('#nav-button')
            menu.tap() if touch else menu.click()
        tab.tap() if touch else tab.click()

    def layout(self,page,layout):
        page.locator('#settings-button').click()
        choice=page.locator('#nav-choice')
        if choice.input_value()!=layout:
            choice.select_option(layout)
            expect(page.locator('body')).to_have_attribute('data-layout',layout)
        page.keyboard.press('Escape')
        expect(page.locator('#settings')).not_to_be_visible()

    def assert_fit(self,page):
        bad=page.evaluate('''() => [...document.querySelectorAll('body,#app-header,#stage,#main,.toolbar,.box,.dialog-body,.agent-content,.media-line,.drawer[open]')]
          .filter(n=>n.clientWidth && n.scrollWidth > n.clientWidth+2).map(n=>[n.id||n.className,n.clientWidth,n.scrollWidth])''')
        self.assertEqual(bad,[])

    def test_t3_runner_settings(self):
        self.start()
        dispatch = app.review_studio.dispatch
        loop = Path.cwd() / 'loop'
        self.enterContext(patch.object(app.review_studio, '_find_runner_bin', return_value='t3.cmd'))
        self.enterContext(patch.object(app.review_studio, 'dispatch',
                                      lambda action, body: dispatch(action, body, loop_dir=loop)))
        page = self.page()
        self.tab(page, 'studio')
        runner = page.locator('#st-omp-runner')
        runner.select_option('t3')
        expect(page.locator('[data-t3-stage]')).to_have_count(17)
        expect(page.locator('#st-omp-model')).to_have_count(0)
        expect(page.locator('#st-omp-start')).to_have_text('Start T3 Code')
        page.locator('[data-t3-stage=lead]').select_option('codex/gpt-6.3-astra')
        script = page.locator('[data-t3-stage=script]')
        script.select_option('claudeAgent/claude-sonnet-5-6')
        with page.expect_response('**/api/studio/t3_save') as saved:
            page.locator('#st-t3-save').click()
        self.assertTrue(saved.value.ok)
        page.reload()
        self.tab(page, 'studio')
        expect(runner).to_have_value('t3')
        expect(script).to_have_value('claudeAgent/claude-sonnet-5-6')
        runner.select_option('omp')
        expect(page.locator('[data-t3-stage]')).to_have_count(0)
        expect(page.locator('#st-omp-model')).to_be_visible()

    def test_old_team_and_half_typed_notes_survive_a_running_repaint(self):
        self.start()
        dispatch, loop = app.review_studio.dispatch, Path.cwd() / 'loop'
        sched = app.review_studio.daily_loop.load_schedule(loop)
        sched.update(omp_runner='t3', t3_team={'lead': 'claudeAgent/claude-sonnet-5-6'})
        sched['presets'] = {**sched['presets'], 'references': [
            {'file': letter * 16 + '.png', 'kind': 'world', 'note': ''} for letter in 'ab']}
        app.review_studio.daily_loop.save_schedule(sched, loop)

        busy = []

        def running_dispatch(action, body):
            res = dispatch(action, body, loop_dir=loop)
            for part in (res, res.get('state') or {}):
                if 'omp' in part:
                    part['omp'] = {**part['omp'], 'running': bool(busy)}
            return res

        self.enterContext(patch.object(app.review_studio, '_find_runner_bin', return_value='t3.cmd'))
        self.enterContext(patch.object(app.review_studio, 'dispatch', running_dispatch))
        page = self.page()
        self.tab(page, 'studio')
        expect(page.locator('[data-t3-stage=concept_art]')).to_have_value('codex/gpt-6.3-astra')
        expect(page.locator('[data-t3-stage=sculptor]')).to_have_value('claudeAgent/claude-opus-5-6')
        expect(page.locator('[data-t3-stage=model_rig]')).to_have_value('')

        busy.append(True)       # the team panel is hidden during a run
        page.reload()
        self.tab(page, 'studio')

        def wait_repaint():
            page.evaluate("document.querySelector('.studio-wrap').dataset.old = '1'")
            expect(page.locator('.studio-wrap[data-old]')).to_have_count(0, timeout=9000)

        def saved():
            return app.review_studio.daily_loop.load_schedule(loop)['presets']

        note, world = page.locator('[data-ref-note="1"]'), page.locator('#st-world-note')
        note.click()
        page.keyboard.type('the ')
        with page.expect_response('**/api/studio/state'):       # a redraw and a late load land mid-word
            page.evaluate("StudioHub.render(document.getElementById('main'))")
        page.keyboard.type('red ')
        wait_repaint()
        expect(note).to_have_value('the red ')
        expect(note).to_be_focused()
        page.keyboard.type('roof')
        wait_repaint()
        with page.expect_response('**/api/studio/auto_presets'):
            world.click()       # no key pressed since the repaint, and it still saves
        self.assertEqual([r['note'] for r in saved()['references']], ['', 'the red roof'])
        page.keyboard.type('a busy harbour')
        wait_repaint()
        expect(world).to_be_focused()
        with page.expect_response('**/api/studio/auto_presets'):
            note.click()
        self.assertEqual(saved()['world_note'], 'a busy harbour')

    def test_layout_switch_keyboard_touch_and_large_text(self):
        self.start()
        for width in (360,768,1440):
            page=self.page(width,True)
            self.tab(page,'review',True)
            expect(page.locator('.media-wave')).to_be_visible()
            page.locator('#video-note').fill('Keep this typed note.')
            player=page.locator('#vid')
            page.locator('.media-times input[name=In]').fill('12.400')
            page.locator('.media-times input[name=Out]').fill('15.000')
            page.wait_for_function('()=>Math.abs(document.getElementById("vid").currentTime-12.4)<0.01')
            for mode in ('tabs','tree'):
                with self.subTest(width=width,layout=mode):
                    self.layout(page,mode)
                    expect(page.locator('#video-note')).to_have_value('Keep this typed note.')
                    self.assertAlmostEqual(player.evaluate('v=>v.currentTime'),12.4,places=2)
                    self.assertEqual(float(page.locator('.media-times input[name=In]').input_value()),12.4)
                    self.assert_fit(page)
                    self.shot(page,f'dailies-{width}-{mode}')
                    if width<1000:
                        page.locator('#nav-button').tap()
                        expect(page.locator('#nav-drawer')).to_be_visible()
                        self.assert_fit(page)
                        self.shot(page,f'menu-{width}-{mode}')
                        page.keyboard.press('Escape')
                        expect(page.locator('#nav-button')).to_be_focused()
                    else:
                        expect(page.locator('#destinations')).to_be_visible()
                        if mode=='tree':
                            page.locator('[aria-controls=group-Create]').press('Enter')
                            expect(page.locator('[data-tab=skills]')).not_to_be_visible()
                            page.locator('[aria-controls=group-Create]').press('Space')
            self.tab(page,'scripts')
            page.locator('.cue-row').nth(1).get_by_text('Pin cue',exact=True).press('Enter')
            page.locator('#script-note').fill('Keep this cue.')
            self.tab(page,'review')
            expect(page.locator('#video-note')).to_have_value('Keep this typed note.')
            page.wait_for_function('()=>Math.abs(document.querySelector("#vid").currentTime-12.4)<0.01')
            self.tab(page,'scripts')
            expect(page.locator('#script-note')).to_have_value('Keep this cue.')
            expect(page.locator('.cue-row.sel')).to_contain_text('Count to three.')
            page.reload();expect(page.locator('body')).to_have_attribute('data-layout','tree')
            page.close()
            zoom=self.page(width,True,True)
            self.assertGreater(zoom.evaluate('()=>parseFloat(getComputedStyle(document.body).fontSize)'),16)
            for mode in ('tabs','tree'):
                self.layout(zoom,mode)
                self.tab(zoom,'creator',True);self.assert_fit(zoom)
                self.tab(zoom,'skills',True);self.assert_fit(zoom)
                self.tab(zoom,'review',True);self.assert_fit(zoom)
                zoom.locator('#agent-button').tap()
                expect(zoom.locator('#request')).to_be_visible()
                self.assert_fit(zoom)
                zoom.locator('[data-agent=close]').tap()
            zoom.close()

    def demo(self,split):
        self.start(split)
        p=self.page()
        folder=stories.review_dir(self.ep.id)
        original={f:publish._sha256(f) for f in folder.iterdir()}
        before=app._read_vault_frontmatter(self.ep.slug)
        self.tab(p,'review')
        root=p.locator('#timeline')
        root.locator('[name=In]').fill('12.400');root.locator('[name=Out]').fill('15.000')
        root.locator('[name=audio]').check()
        root.get_by_text('Mark first frame',exact=True).click()
        editor=p.locator('.media-editor')
        editor.get_by_text('Ellipse',exact=True).click()
        p.set_viewport_size({'width':1080,'height':780})
        canvas=editor.locator('canvas')
        canvas.scroll_into_view_if_needed()
        r=canvas.bounding_box()
        p.mouse.move(r['x']+.29*r['width'],r['y']+.41*r['height']);p.mouse.down()
        p.mouse.move(r['x']+.71*r['width'],r['y']+.55*r['height'],steps=8);p.mouse.up()
        editor.get_by_text('Undo',exact=True).click();editor.get_by_text('Redo',exact=True).click()
        self.shot(p,'marked-frame')
        editor.get_by_text('Save to prompt',exact=True).click()
        expect(editor).not_to_be_visible()
        p.set_viewport_size({'width':1440,'height':940})
        expect(p.locator('#agent-skill')).to_have_value('targeted-retake')
        p.locator('#request').fill('Make @F1 clearer with the sound muted.')
        p.locator('#locks').fill('dialogue, music')
        copy=p.locator('#copy-request');expect(copy).to_be_enabled();copy.click()
        text=p.evaluate('navigator.clipboard.readText()')
        self.assertEqual(text.replace('\r\n','\n'),p.locator('#preview-text').input_value())
        for word in ('00:12.400','00:15.000','[F1]','[A1]','region=', 'dialogue, music'):
            self.assertIn(word,text)
        self.assertNotIn('Unrelated reference.',text)
        self.assertEqual('Producer' in text,split)
        self.assertNotIn('base64',text)
        expect(p.locator('#run-request')).to_be_disabled()
        self.shot(p,'outbound-preview')
        p.locator('#manual-import summary').click()
        p.locator('#paste-response').fill(json.dumps(retakes()))
        p.locator('#import-reply').click()
        expect(p.locator('#turns .choice')).to_have_count(2)
        p.locator('[data-agent=compare]').click()
        expect(p.locator('.comparison-dialog')).to_contain_text('contrast behind the key')
        frames=p.locator('.comparison-dialog img')
        expect(frames).to_have_count(2)
        for frame in frames.all():
            self.assertTrue(frame.get_attribute('src').endswith('/annotated'))
            self.assertEqual(frame.evaluate('async i=>{await i.decode();return [i.naturalWidth,i.naturalHeight]}'),[270,480])
        self.assertEqual(frames.first.get_attribute('src'),frames.last.get_attribute('src'))
        self.shot(p,'compare-retakes');p.keyboard.press('Escape')
        option=p.locator('#turns .choice').nth(1)
        expect(option.locator('[data-agent=apply]')).to_be_disabled()
        option.locator('input[name=apply-change]').check();option.locator('[data-agent=apply]').click()
        expect(p.locator('#main .note-item').last).to_contain_text('00:12.400 to 00:15.000')
        p.reload();self.tab(p,'review')
        expect(p.locator('#main .note-item')).to_have_count(2)
        expect(p.locator('#main .note-item').last).to_contain_text('contrast behind the key')
        p.locator('#main .note-item').last.get_by_text('Go to time').click()
        p.wait_for_function('()=>Math.abs(document.querySelector("#vid").currentTime-12.4)<0.01')
        self.shot(p,'saved-note')
        p.locator('#agent-button').click()
        expect(p.locator('#request')).to_have_value('Make @F1 clearer with the sound muted.')
        expect(p.locator('#agent-tray .media-line')).to_have_count(3)
        p.locator('[data-agent=undo]').click()
        expect(p.locator('#main .note-item')).to_have_count(1)
        self.assertEqual(app._read_vault_frontmatter(self.ep.slug),before)
        self.assertEqual({f:publish._sha256(f) for f in folder.iterdir()},original)
        self.assertFalse(stories.publish_dir(self.ep.id).exists())
        self.assertFalse(any(not u.startswith((self.url,'blob:','data:')) for u in self.calls))

    def test_retake_solo(self):self.demo(False)
    def test_retake_split(self):self.demo(True)

    def test_creator_and_private_skill(self):
        self.start()
        p=self.page()
        self.tab(p,'creator')
        seed=p.locator('[data-opening=seed]')
        seed.locator('[data-open=opening_policy]').select_option('exact')
        expect(p.locator('#seed-line')).to_contain_text('Enter an exact spoken prefix')
        seed.locator('[data-open=opening_prefix]').fill('Check the colored panel,')
        p.locator('input[placeholder^="What happens"]').fill('then the key.')
        p.get_by_text('+ New Idea Card',exact=True).click()
        expect(p.locator('#card-hook')).to_have_value('Check the colored panel, then the key.')
        p.get_by_text('Save Pitch Changes').click()
        p.get_by_text('Shortlist',exact=True).click()
        expect(p.get_by_text('Copy Script Prompt')).to_be_disabled()
        expect(p.locator('#final-prompt-box')).to_have_value('')
        p.get_by_text('Select for scripting').click();p.get_by_text('Copy Script Prompt').click()
        expect(p.locator('#toast')).to_have_text('Prompt copied')
        self.assertIn('Check the colored panel, then the key.',p.evaluate('navigator.clipboard.readText()'))
        p.locator('#card-hook').fill('Check the colored panel, then look again.')
        expect(p.get_by_text('Copy Script Prompt')).to_be_disabled()
        expect(p.locator('#final-prompt-box')).to_have_value('')
        expect(p.locator('#select-script')).to_be_disabled()
        p.get_by_text('Save Pitch Changes').click()
        expect(p.locator('#select-script')).to_be_enabled()
        expect(p.get_by_text('Copy Script Prompt')).to_be_disabled()
        p.locator('select[onchange*="format"]').select_option('series')
        p.locator('select[onchange*="\'voice\'"]').select_option('adam')
        p.locator('summary:has-text("Genres, Media")').click()
        p.get_by_role('button', name='Hybrid', exact=True).click()
        p.locator('input[placeholder^="Specific games"]').fill('Sample title')
        p.get_by_text('Send to Agent',exact=True).click()
        expect(p.locator('#copy-request')).to_be_enabled()
        prompt=p.locator('#preview-text').input_value()
        for field in ('3 parts','voice=adam','Sample title','hybrid','then the key.'):
            self.assertIn(field,prompt)
        self.assertNotIn('then look again.',prompt)
        p.locator('[data-agent=close]').click()
        self.tab(p,'skills')
        p.get_by_text('Duplicate',exact=True).click()
        p.locator('#preset-form [name=name]').fill('Proof only')
        p.locator('#preset-form [name=prompt]').fill('Intent: {{creator.request}}')
        p.get_by_text('Test template',exact=True).click()
        expect(p.locator('.test-output')).to_have_text('Intent: Improve readability.')
        p.get_by_text('Save private version',exact=True).click()
        expect(p.locator('.skill-area')).to_contain_text('Private version 1')
        self.shot(p,'skill-editor')
        p.reload();self.tab(p,'skills');p.get_by_text('Proof only',exact=True).click()
        expect(p.locator('[name=prompt]')).to_have_value('Intent: {{creator.request}}')

    def test_consent_and_live_loopback_inference(self):
        self.start()
        service=ThreadingHTTPServer(('127.0.0.1',0),FixtureProvider);service.calls=[]
        service.started=threading.Event();service.release=threading.Event()
        endpoint=self.enterContext(running(service))
        page=self.page()
        page.locator('#settings-button').click()
        settings=page.locator('#settings')
        settings.locator('[data-c=name]').fill('Loopback')
        settings.locator('[data-c=provider]').select_option('custom')
        settings.locator('[data-c=base]').fill(endpoint+'proxy')
        settings.locator('[data-c=local]').check();settings.locator('[data-c=anonymous]').check()
        settings.locator('[data-c=model]').fill('calibration')
        settings.locator('[data-c=save]').click()
        expect(settings.locator('[data-c=destination]')).to_have_text(endpoint+'proxy/v1/chat/completions')
        expect(settings.locator('[data-c=connect]')).to_be_disabled()
        self.assertEqual(service.calls,[])
        settings.locator('[data-c=consent]').check();settings.locator('[data-c=connect]').click()
        expect(settings.locator('[data-c=state]')).to_have_text('Model verified')
        self.assertEqual(len(service.calls),1)
        self.shot(page,'loopback-settings')
        page.keyboard.press('Escape')
        page.locator('.cue-row').first.get_by_text('Use in prompt').click()
        page.locator('#agent-mode').select_option('ask')
        page.locator('#agent-profile').select_option(index=1)
        page.locator('#request').fill('How long is this cue?')
        page.locator('#run-request').click();expect(page.locator('#send')).to_be_disabled()
        self.assertEqual(len(service.calls),1)
        text=page.locator('#preview-text').input_value()
        page.locator('#consent').check();page.locator('#send').click()
        try:
            self.assertTrue(service.started.wait(3))
            page.locator('[data-agent=close]').click();page.locator('#agent-button').click()
            expect(page.locator('#progress')).to_be_visible()
            expect(page.locator('#run-request')).to_be_disabled()
        finally:
            service.release.set()
        expect(page.locator('#turns')).to_contain_text('Review one cue.')
        expect(page.locator('#progress')).not_to_be_visible()
        self.assertEqual([r['messages'][0]['content'] for r in service.calls],['Reply only OK.',text])
        self.assertNotIn(self.ep.script[1][1],text)
        expect(page.locator('#turns')).to_contain_text('total_tokens')

    def test_kokoro_same_line_two_speeds(self):
        self.start()
        self.enterContext(patch.object(narration,'VOICES',VOICE))
        page=self.page()
        page.locator('.cue-row').first.get_by_text('Voice audition').click()
        dialog=page.locator('.speech-dialog')
        for slot,speed in [('A','1'),('B','0.9')]:
            dialog.locator('[name=speed]').fill(speed)
            dialog.locator(f'[data-action=preview-{slot}]').click()
            expect(dialog.locator('[data-panel=preview]')).to_contain_text(self.ep.script[0][1])
            dialog.locator('[data-action=generate]').click()
            audio=dialog.locator(f'[data-slot={slot}] audio')
            expect(audio).to_be_visible(timeout=25000)
            duration=audio.evaluate('a=>a.readyState>=1?a.duration:new Promise(r=>a.addEventListener("loadedmetadata",()=>r(a.duration),{once:true}))')
            self.assertGreater(duration,0)
            played=audio.evaluate('''async a=>{await a.play();await new Promise(r=>{const f=()=>{if(a.currentTime>0.05||a.ended){a.removeEventListener('timeupdate',f);a.removeEventListener('ended',f);r();}};a.addEventListener('timeupdate',f);a.addEventListener('ended',f);f();});a.pause();return a.currentTime;}''')
            self.assertGreater(played,0.05)
            expect(dialog.locator(f'[data-action=accept-{slot}]')).to_be_disabled()
        takes=review_speech.dispatch('state',{'episode':self.ep.id,'cue':0})['slots']
        self.assertEqual(takes['A']['matched_lufs'],takes['B']['matched_lufs'])
        self.assertNotEqual(takes['A']['length'],takes['B']['length'])
        for slot,take in takes.items():
            if SHOTS:
                (SHOTS/f'calibration-{slot}.wav').write_bytes(review_speech.preview_path(take['preview']).read_bytes())
        self.shot(page,'audition')
        self.assertFalse(review_speech.revision_path(self.ep).exists())
        dialog.locator('[data-slot=B] input[name=reviewed]').check()
        expect(dialog.locator('[data-action=accept-B]')).to_be_enabled()
        dialog.locator('[data-action=accept-B]').click()
        expect(dialog.locator('[data-panel=takes]')).to_contain_text('B · classic (selected)')
        self.assertTrue(review_speech.revision_path(self.ep).exists())
        page.once('dialog',lambda d:d.accept())
        dialog.locator('[data-action=restore]').click()
        expect(dialog.locator('[data-panel=takes]')).not_to_contain_text('(selected)')

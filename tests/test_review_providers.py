"""Connection contracts and loopback-only provider fixtures. No live provider calls."""
import base64
import io
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from tempfile import TemporaryDirectory
import threading
import unittest
from unittest.mock import patch
import wave

import review_providers as p


KEY = 'fixture-credential-not-a-real-key'
CHAT = {'choices': [{'finish_reason': 'stop', 'message': {'content': 'OK'}}],
        'usage': {'prompt_tokens': 3, 'completion_tokens': 1, 'total_tokens': 4, 'debug': KEY}}
RESPONSE = {'status': 'completed', 'output': [{'type': 'reasoning', 'summary': 'not public'},
            {'type': 'message', 'phase': 'commentary', 'content': [{'type': 'output_text', 'text': 'working'}]},
            {'type': 'message', 'content': [{'type': 'output_text', 'text': 'OK'}]}]}
INTERACTION = {'status': 'completed', 'steps': [{'type': 'thought', 'text': 'not public'},
               {'type': 'model_output', 'content': [{'type': 'text', 'text': 'OK'}]}],
               'usage': {'total_input_tokens': 2, 'total_output_tokens': 1}}
GENERATED = {'candidates': [{'finishReason': 'STOP', 'content': {'parts': [
    {'text': 'not public', 'thought': True}, {'text': 'OK'}]}}]}


def sample():
    stream = io.BytesIO()
    with wave.open(stream, 'wb') as wav:
        wav.setparams((1, 2, 24000, 0, 'NONE', 'not compressed'))
        wav.writeframes(b'\0\0\x01\0')
    return stream.getvalue()


def ref(profile):
    return {'id': profile['id'], 'version': profile['version']}


class LocalService(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_HEAD(self):
        self.server.requests.append((self.path, self.headers, None))
        self.send_response(405)
        self.end_headers()

    def do_GET(self):
        self.server.requests.append((self.path, self.headers, None))
        status, reply = self.server.reply
        self.send_response(status)
        if status == 307:
            self.send_header('Location', '/never-send-here')
        data = reply if isinstance(reply, bytes) else json.dumps(reply).encode()
        self.send_header('Content-Length', str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_POST(self):
        body = self.rfile.read(int(self.headers['Content-Length']))
        ctype = (self.headers.get('Content-Type') or '').lower()
        parsed = json.loads(body) if ctype.startswith('application/json') else body.decode('utf-8')
        self.server.requests.append((self.path, self.headers, parsed))
        status, reply = self.server.reply
        self.send_response(status)
        if status == 307:
            self.send_header('Location', '/never-send-here')
        data = reply if isinstance(reply, bytes) else json.dumps(reply).encode()
        self.send_header('Content-Length', str(len(data)))
        self.end_headers()
        self.wfile.write(data)


class Providers(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = ThreadingHTTPServer(('127.0.0.1', 0), LocalService)
        cls.base = f'http://127.0.0.1:{cls.server.server_port}/proxy'
        cls.thread = threading.Thread(target=cls.server.serve_forever, args=(0.02,), daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join(2)

    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.enterContext(patch.object(p, 'ROOT', self.root))
        self.enterContext(patch.object(p, '_connections', None))
        self.server.requests = []
        self.server.reply = 200, CHAT
        self.connect = p._socket

        def local_only(url, local):
            self.assertEqual(url.hostname, '127.0.0.1')
            return self.connect(url, local)

        self.enterContext(patch.object(p, '_socket', local_only))

    def config(self, **changes):
        return {'name': 'Test profile', 'purpose': 'agent', 'provider': 'custom',
                'base': self.base, 'local': True, 'model': 'fixture', **changes}

    def save(self, **changes):
        return p.dispatch('save', self.config(key=KEY, **changes))['profile']

    def verify(self, profile):
        return p.dispatch('connect', {**ref(profile), 'consent': True})['profile']

    def test_auto_override_and_proxy_routes(self):
        for args, fmt, target in [
            ({'provider': 'openai', 'model': 'gpt-6.3-astra'}, 'responses', 'https://api.openai.com/v1/responses'),
            ({'provider': 'openai', 'model': 'gpt-4.1-mini', 'override': 'chat'}, 'chat', 'https://api.openai.com/v1/chat/completions'),
            ({'provider': 'openai', 'model': 'gpt-audio'}, 'chat', 'https://api.openai.com/v1/chat/completions'),
            ({'provider': 'google', 'model': 'gemini-3.8-flash'}, 'interactions', 'https://generativelanguage.googleapis.com/v1beta/interactions'),
            ({'provider': 'google', 'model': 'gemini-helium', 'override': 'generateContent'}, 'generateContent',
             'https://generativelanguage.googleapis.com/v1beta/models/gemini-helium:generateContent'),
            ({}, 'chat', self.base + '/v1/chat/completions'),
            ({'base': self.base + '/v1/'}, 'chat', self.base + '/v1/chat/completions'),
            ({'base': self.base + '/responses'}, 'responses', self.base + '/responses'),
            ({'compatibility': 'openai', 'override': 'responses'}, 'responses', self.base + '/v1/responses'),
            ({'base': self.base + '/v1beta/interactions'}, 'interactions', self.base + '/v1beta/interactions'),
            ({'compatibility': 'google', 'override': 'generateContent'}, 'generateContent', self.base + '/v1beta/models/fixture:generateContent'),
            ({'base': self.base + '/models/fixture:generateContent'}, 'generateContent', self.base + '/models/fixture:generateContent'),
            ({'purpose': 'speech', 'base': self.base + '/v1/audio/speech'}, 'speech', self.base + '/v1/audio/speech'),
        ]:
            with self.subTest(fmt=fmt, args=args):
                result = p.dispatch('resolve', self.config(**args))['profile']
                self.assertEqual((result['format'], result['destination']), (fmt, target))
        self.assertFalse(self.server.requests)

    def test_reject_conflicts_and_untrusted_urls(self):
        for settings in [
            {'override': 'responses'}, {'base': self.base + '/responses', 'override': 'chat'},
            {'base': self.base + '/v1beta/models/wrong:generateContent'}, {'base': self.base + '/v1/audio/speech'},
            {'provider': 'openai', 'model': 'gpt-audio', 'override': 'responses'},
            {'provider': 'openai', 'model': 'gpt-5.2-pro', 'override': 'chat'},
            {'provider': 'google', 'model': 'gemini-3.8-flash-tts'},
            {'provider': 'google', 'model': 'gemini-3.8-flash', 'purpose': 'speech'},
            {'provider': 'openai', 'model': 'gpt-6.3-astra', 'purpose': 'speech'},
            {'model': '../wrong'}, {'local': False}, {'local': 'false'}, {'base': 'http://example.com'},
            {'base': 'http://192.168.1.1'}, {'base': 'https://169.254.169.254'}, {'base': 'file:///etc/passwd'},
            {'base': f'https://{KEY}@example.com'}, {'base': f'https://example.com/?key={KEY}'},
            {'base': 'https://example.com/../api'}, {'base': 'https://example.com/%2F'},
            {'base': 'https://example.com/#ignored'}, {'base': 'https://localhost', 'local': False},
            {'base': 'http://[::1]', 'local': False}, {'base': 'https://[::ffff:127.0.0.1]', 'local': False},
            {'base': 'http://[::1]untrusted'}, {'base': 'https://example.com:0'},
            {'name': KEY}, {'base': self.base + '/' + KEY},
        ]:
            with self.subTest(case=settings):
                with self.assertRaises(ValueError) as exc:
                    self.save(**settings)
                self.assertNotIn(KEY, str(exc.exception))
        with patch('socket.getaddrinfo', return_value=[(2, 1, 6, '', ('127.0.0.1', 443))]):
            with self.assertRaisesRegex(ValueError, 'local server'):
                self.connect(p.urlsplit('https://example.com'), False)
        self.assertFalse(self.server.requests)

    def test_session_consent_reach_verification_and_restart(self):
        fresh = self.save()
        self.assertEqual(fresh['state'], 'untested')
        for action in ('connect', 'connect'):
            with self.assertRaisesRegex(ValueError, 'billable'):
                p.dispatch(action, ref(fresh))
        self.assertFalse(self.server.requests)
        reached = p.dispatch('reach', ref(fresh))['profile']
        self.assertEqual(reached['state'], 'reachable')
        self.assertNotIn('Authorization', self.server.requests[0][1])
        with self.assertRaises(ValueError):
            p.profile(reached['id'], 'agent')
        verified = self.verify(reached)
        self.assertTrue(p.profile(verified['id'], 'agent')['usable'])
        with self.assertRaises(ValueError):
            p.profile(verified['id'], 'speech')
        with self.assertRaises(ValueError):
            self.verify(reached)
        self.assertEqual(len(self.server.requests), 2)
        path, headers, payload = self.server.requests[1]
        self.assertEqual(path, '/proxy/v1/chat/completions')
        self.assertEqual(headers['Authorization'], 'Bearer ' + KEY)
        self.assertEqual(payload['messages'], [{'role': 'user', 'content': 'Reply only OK.'}])
        self.assertNotIn('Test profile', json.dumps(payload))
        self.assertNotIn(KEY, json.dumps(p.dispatch('list', {})))
        self.assertNotIn(KEY, (self.root / 'connections.json').read_text())
        p._connections = None
        restored, = p.profiles()
        self.assertFalse(restored['usable'] or restored['has_key'])
        self.assertNotEqual(restored['version'], verified['version'])
        with self.assertRaises(ValueError):
            self.verify(restored)
        self.assertEqual(len(self.server.requests), 2)

    def test_remember_recover_rotate_forget_and_delete(self):
        vault = {}

        def credential(action, target, key=''):
            if action == 'read':
                return vault[target]
            if action == 'write':
                vault[target] = key
            else:
                del vault[target]

        with patch.object(p, '_credential', credential):
            saved = self.save(remember=True)
            self.assertTrue(saved['remembered'])
            self.assertNotIn('credential', saved)
            self.assertNotIn(KEY, (self.root / 'connections.json').read_text())
            p._connections = None
            verified = self.verify(p.profiles()[0])
            self.assertEqual(self.server.requests[-1][1]['Authorization'], 'Bearer ' + KEY)
            with self.assertRaisesRegex(ValueError, 'Forget'):
                self.save(**ref(verified), base=self.base + '/other')
            rotated = p.dispatch('save', self.config(**ref(verified), key='new-' + KEY, remember=True))['profile']
            self.assertEqual(list(vault.values()), ['new-' + KEY])
            self.assertFalse(rotated['usable'])
            self.assertNotIn(KEY, (self.root / 'connections.json').read_text())
            reconnected = self.verify(rotated)
            self.assertEqual(self.server.requests[-1][1]['Authorization'], 'Bearer new-' + KEY)
            cleared = p.dispatch('forget', ref(reconnected))['profile']
            self.assertFalse(vault or cleared['has_key'] or cleared['usable'])
            again = self.save(**ref(cleared), remember=True)
            p.dispatch('delete', ref(again))
            self.assertFalse(vault or p.profiles())

    def test_unavailable_vault_never_falls_back_to_plaintext(self):
        with patch.object(p, '_credential', side_effect=ValueError(p._VAULT_ERROR)):
            with self.assertRaisesRegex(ValueError, 'session-only'):
                self.save(remember=True)
            self.assertFalse(p.profiles())
            local = self.save()
            self.assertFalse(local['remembered'])
            self.assertNotIn(KEY, (self.root / 'connections.json').read_text())

    def test_different_destination_drops_session_key_and_invalidates_run(self):
        verified = self.verify(self.save())
        changed = p.dispatch('save', self.config(**ref(verified), base=self.base + '/other'))['profile']
        self.assertFalse(changed['has_key'])
        with self.assertRaisesRegex(ValueError, 'changed'):
            p.generate(verified['id'], verified['version'], 'private', [], max_tokens=64)
        with self.assertRaises(ValueError):
            self.verify(changed)
        self.assertEqual(len(self.server.requests), 1)

    def test_redirect_errors_quota_timeout_and_provider_echo_are_private(self):
        profile = self.save()
        for status, message in [(307, 'Redirect'), (401, 'key'), (403, 'key'), (404, 'model'), (429, 'quota'),
                                (504, 'timed out'), (500, 'rejected')]:
            self.server.reply = status, {'message': 'Private: ' + KEY}
            with self.assertRaisesRegex(ValueError, message):
                self.verify(profile)
            profile, = p.profiles()
            self.assertEqual(profile['state'], 'failed')
            self.assertNotIn(KEY, json.dumps(profile))
        self.assertEqual(len(self.server.requests), 7)
        self.assertTrue(all(path.endswith('/chat/completions') for path, _, _ in self.server.requests))
        with patch.object(p, '_http', side_effect=TimeoutError(KEY)):
            with self.assertRaisesRegex(ValueError, 'timed out'):
                self.verify(profile)
        self.server.reply = 200, {'choices': [{'finish_reason': 'stop', 'message': {'content': KEY}}]}
        with self.assertRaises(ValueError):
            self.verify(p.profiles()[0])
        self.assertNotIn(KEY, json.dumps(p.profiles()))

    def test_probe_overlap_switch_and_cancellation(self):
        for switch in (True, False):
            fresh = self.save(name='Change' if switch else 'Stop')
            active, release = threading.Event(), threading.Event()
            errors = []

            def delayed(*args):
                active.set()
                release.wait(2)
                return json.dumps(CHAT)

            def verify():
                try:
                    self.verify(fresh)
                except ValueError as exc:
                    errors.append(str(exc))

            with patch.object(p, '_http', side_effect=delayed) as send:
                worker = threading.Thread(target=verify)
                worker.start()
                try:
                    self.assertTrue(active.wait(1))
                    with self.assertRaisesRegex(ValueError, 'already running'):
                        self.verify(fresh)
                    if switch:
                        p.dispatch('save', self.config(**ref(fresh), provider='google', model='gemini-3.8-flash'))
                    else:
                        p.dispatch('cancel', ref(fresh))
                finally:
                    release.set()
                    worker.join(2)
                self.assertEqual(send.call_count, 1)
            self.assertEqual(errors, [p._STALE])
            state = next(s for s in p.profiles() if s['id'] == fresh['id'])
            self.assertEqual(state['state'], 'untested' if switch else 'disconnected')
            self.assertFalse(state['usable'])

    def test_stale_and_cancelled_outputs_are_rejected(self):
        verified = self.verify(self.save())
        stop = threading.Event()
        stop.set()

        def run():
            p.generate(verified['id'], verified['version'], 'private', [], max_tokens=64, cancel=stop)

        with self.assertRaisesRegex(ValueError, 'cancelled'):
            run()
        self.assertEqual(len(self.server.requests), 1)
        stop.clear()

        def change(*args):
            p.dispatch('disconnect', ref(verified))
            return json.dumps(CHAT)

        with patch.object(p, '_http', side_effect=change):
            with self.assertRaisesRegex(ValueError, 'changed'):
                run()

    def test_ordered_multimodal_agent_requests_and_reported_usage(self):
        prompt = 'Review [F1] and [A1].'
        media = [{'id': 'F1', 'mime': 'image/png', 'data': b'frame'},
                 {'id': 'A1', 'mime': 'audio/wav', 'data': sample()}]
        for fmt, reply, service in [('responses', RESPONSE, 'openai'), ('chat', CHAT, 'openai'),
                                    ('interactions', INTERACTION, 'google'), ('generateContent', GENERATED, 'google')]:
            self.server.reply = 200, reply
            profile = self.verify(self.save(name=fmt, override=fmt, compatibility=service,
                                            media=['image', 'audio'], controls=['temperature']))
            result = p.generate(profile['id'], profile['version'], prompt, media, max_tokens=42, temperature=0.2)
            self.assertEqual(result['text'], 'OK')
            self.assertNotIn(KEY, json.dumps(result))
            _, headers, body = self.server.requests[-1]
            self.assertNotIn(KEY, json.dumps(body))
            if service == 'google':
                self.assertEqual(headers['x-goog-api-key'], KEY)
                self.assertNotIn('Authorization', headers)
            if fmt == 'chat':
                blocks = body['messages'][0]['content']
                self.assertEqual(result['usage'], {'input_tokens': 3, 'output_tokens': 1, 'total_tokens': 4})
                self.assertEqual(body['max_tokens'], 42)
            elif fmt == 'responses':
                blocks = body['input'][0]['content']
                self.assertFalse(body['store'])
                self.assertEqual(body['max_output_tokens'], 42)
            elif fmt == 'interactions':
                blocks = body['input']
                self.assertFalse(body['store'])
                self.assertEqual(body['generation_config']['max_output_tokens'], 42)
                self.assertEqual(result['usage'], {'input_tokens': 2, 'output_tokens': 1})
            else:
                blocks = body['contents'][0]['parts']
                self.assertEqual(body['generationConfig']['maxOutputTokens'], 42)
            self.assertEqual(blocks[0]['text'], prompt)
            self.assertEqual(len(blocks), 3)
            self.assertIn(base64.b64encode(b'frame').decode(), json.dumps(blocks[1]))
            self.assertIn(base64.b64encode(sample()).decode(), json.dumps(blocks[2]))
            with self.assertRaisesRegex(ValueError, 'Unsupported attachment'):
                p.generate(profile['id'], profile['version'], prompt,
                           [{'id': 'V1', 'mime': 'video/mp4', 'data': b'clip'}], max_tokens=42)
        self.assertEqual(len(self.server.requests), 8)

    def test_native_requests_have_no_unpreviewed_text_or_storage(self):
        for provider, fmt, model, reply in [('openai', 'responses', 'gpt-6.3-astra', RESPONSE),
                                            ('openai', 'chat', 'gpt-4.1-mini', CHAT),
                                            ('google', 'interactions', 'gemini-helium', INTERACTION)]:
            with patch.object(p, '_http', return_value=json.dumps(reply)) as send:
                saved = self.save(name=fmt, provider=provider, model=model, override=fmt)
                profile = self.verify(saved)
                p.generate(profile['id'], profile['version'], 'Visible prompt', [], max_tokens=512)
                self.assertEqual(send.call_count, 2)
                test, request = (call.args[2] for call in send.call_args_list)
                self.assertIn(saved['test']['text'], json.dumps(test))
                self.assertFalse(test['store'] or request['store'])
                self.assertNotIn(KEY, json.dumps(request))
                if fmt == 'chat':
                    self.assertEqual(request['messages'], [{'role': 'user', 'content': 'Visible prompt'}])
                    self.assertEqual(request['max_completion_tokens'], 512)
                elif fmt == 'responses':
                    self.assertEqual(request['input'], [{'role': 'user', 'content': [
                        {'type': 'input_text', 'text': 'Visible prompt'}]}])
                else:
                    self.assertEqual(request['input'], [{'type': 'text', 'text': 'Visible prompt'}])

    def test_incomplete_generations_not_accepted(self):
        for fmt, reply in [('chat', {'choices': [{'finish_reason': 'length', 'message': {'content': 'partial'}}]}),
                           ('responses', dict(RESPONSE, status='incomplete')),
                           ('interactions', dict(INTERACTION, status='failed')),
                           ('generateContent', {'candidates': [{'finishReason': 'MAX_TOKENS'}]})]:
            with self.assertRaises(ValueError):
                p._agent_response(fmt, reply, KEY)

    def test_custom_speech_controls_and_truncated_wave(self):
        self.server.reply = 200, sample()
        profile = self.verify(self.save(purpose='speech', controls=['instructions', 'speed'], probe_voice='demo'))
        self.assertEqual(self.server.requests[0][2]['input'], 'Hello.')
        args = profile['id'], profile['version'], 'Say this.'
        wav = p.speak(*args, voice='reader', instructions='quietly', speed=0.75)
        self.assertEqual(wav, sample())
        self.assertEqual(self.server.requests[-1][2], {'model': 'fixture', 'input': 'Say this.', 'voice': 'reader',
                                                        'instructions': 'quietly', 'speed': 0.75, 'response_format': 'wav'})
        self.server.reply = 200, sample()[:-1]
        with self.assertRaises(ValueError):
            p.speak(*args, voice='reader')
        with self.assertRaises(ValueError):
            p.speak(*args, voice='reader', speed=5)

    def test_google_speech_metadata_is_separate_from_transcript(self):
        reply = {'status': 'completed', 'steps': [{'type': 'model_output', 'content': [
            {'type': 'audio', 'data': base64.b64encode(sample()).decode()}]}]}
        with patch.object(p, '_http', return_value=json.dumps(reply)) as send:
            profile = self.verify(self.save(provider='google', purpose='speech', model='gemini-3.8-flash-tts'))
            args = profile['id'], profile['version'], 'Say this.'
            self.assertEqual(p.speak(*args, voice='Kore', instructions='whisper'), sample())
            body = send.call_args.args[2]
            self.assertFalse(body['store'])
            self.assertEqual(body['input'][0]['content'], [{'type': 'text', 'text': 'Say this.',
                'annotations': [{'type': 'speech_metadata', 'style': 'whisper'}]}])
            self.assertEqual(body['generation_config']['speech_config'], [{'voice': 'Kore'}])
            with self.assertRaises(ValueError):
                p.speak(*args, voice='Kore', speed=1.2)

    def test_openai_realtime_is_one_bound_socket_not_a_speech_post(self):
        pcm = b'\0\0\x01\0'
        events = [{'type': 'session.created'}, {'type': 'response.output_audio.delta', 'delta': base64.b64encode(pcm).decode()},
                  {'type': 'response.output_audio.done'}, {'type': 'response.done', 'response': {'status': 'completed'}}]
        from websockets.datastructures import Headers
        from websockets.exceptions import InvalidStatus
        from websockets.http11 import Response
        with patch.object(p, '_socket') as sock, patch('websockets.sync.client.reconnect.open_connection', autospec=True) as handshake:
            ws = handshake.return_value
            ws.recv.side_effect = [json.dumps(e) for e in events * 2]
            profile = self.verify(self.save(provider='openai', purpose='speech', model='gpt-realtime-2.1-mini'))
            args = profile['id'], profile['version'], 'Say this.'
            self.assertEqual(p.speak(*args, voice='marin', instructions='soft'), sample())
            self.assertEqual(ws.send.call_count, 2)
            response = json.loads(ws.send.call_args.args[0])['response']
            self.assertEqual(response['instructions'], profile['speech_prefix'] + 'soft')
            self.assertEqual(response['input'][0]['content'][0]['text'], 'Say this.')
            self.assertEqual(response['conversation'], 'none')
            client = handshake.call_args.args[0]
            self.assertIs(client.sock, sock.return_value.__enter__.return_value)
            self.assertNotIn(KEY, client.uri)
            self.assertIn('/v1/realtime?model=gpt-realtime-2.1-mini', client.uri)
            self.assertEqual(client.additional_headers['Authorization'], 'Bearer ' + KEY)
            headers = Headers({'Location': 'wss://example.com/' + KEY})
            handshake.side_effect = InvalidStatus(Response(307, 'Redirect', headers))
            with self.assertRaisesRegex(ValueError, 'Redirect') as exc:
                p.speak(*args, voice='marin')
            self.assertNotIn(KEY, str(exc.exception))
            self.assertEqual(handshake.call_count, 3)
            self.assertEqual(ws.send.call_count, 2)


    def _loopback_http(self):
        orig_http = p._http
        port = self.server.server_port

        def routed(config, key, payload, check):
            parts = p.urlsplit(config['destination'])
            dest = f'http://127.0.0.1:{port}{parts.path}'
            if parts.query:
                dest += '?' + parts.query
            return orig_http({**config, 'destination': dest, 'local': True}, key, payload, check)

        return patch.object(p, '_http', routed)

    def test_catalog_and_common_model_lists(self):
        listed = p.dispatch('list', {})
        self.assertIn('catalog', listed)
        self.assertIn('profiles', listed)
        self.assertIn('models', listed)
        self.assertIn('can_remember', listed)
        agent_ids = {entry['id'] for entry in listed['catalog']['agent']}
        speech_ids = {entry['id'] for entry in listed['catalog']['speech']}
        for name in ('openai', 'anthropic', 'google', 'openrouter', 'groq', 'deepseek',
                     'xai', 'mistral', 'together', 'fireworks', 'perplexity', 'ollama', 'lmstudio', 'custom'):
            self.assertIn(name, agent_ids)
        for name in ('openai', 'google', 'elevenlabs', 'cartesia', 'deepgram',
                     'fishaudio', 'google_tts', 'azure_speech', 'kokoro_api', 'custom'):
            self.assertIn(name, speech_ids)
        for model in ('gpt-4o', 'gpt-4o-mini', 'o3-mini'):
            self.assertIn(model, listed['models']['agent']['openai'])
        for model in ('gemini-2.5-flash', 'gemini-2.5-pro'):
            self.assertIn(model, listed['models']['agent']['google'])
        for model in ('gpt-4o-mini-tts', 'tts-1', 'tts-1-hd'):
            self.assertIn(model, listed['models']['speech']['openai'])
        ollama = next(e for e in listed['catalog']['agent'] if e['id'] == 'ollama')
        self.assertTrue(ollama['editable_base'] and ollama['default_local'] and ollama['default_anonymous'])
        self.assertEqual(ollama['default_base'], 'http://127.0.0.1:11434/v1')
        kokoro = next(e for e in listed['catalog']['speech'] if e['id'] == 'kokoro_api')
        self.assertTrue(kokoro['editable_base'] and kokoro['default_local'] and kokoro['default_anonymous'])
        self.assertEqual(kokoro['default_base'], 'http://127.0.0.1:8880/v1')

    def test_anthropic_messages_text_image_usage_and_stop_reason(self):
        reply = {
            'id': 'msg_1',
            'type': 'message',
            'role': 'assistant',
            'stop_reason': 'end_turn',
            'content': [{'type': 'thinking', 'thinking': 'private'}, {'type': 'text', 'text': 'OK'}],
            'usage': {'input_tokens': 11, 'output_tokens': 4},
        }
        self.server.reply = 200, reply
        resolved = p.dispatch('resolve', {'purpose': 'agent', 'provider': 'anthropic',
                                          'model': 'claude-sonnet-4-5'})['profile']
        self.assertEqual(resolved['format'], 'messages')
        self.assertEqual(resolved['destination'], 'https://api.anthropic.com/v1/messages')
        self.assertEqual(resolved['media'], ['image'])
        with self._loopback_http():
            profile = self.verify(self.save(name='Claude', provider='anthropic', model='claude-sonnet-4-5'))
            res = p.generate(profile['id'], profile['version'], 'Describe [F1].',
                             [{'id': 'F1', 'mime': 'image/png', 'data': b'pngbytes'}],
                             max_tokens=128, temperature=0.3)
        self.assertEqual(res['text'], 'OK')
        self.assertEqual(res['usage'], {'input_tokens': 11, 'output_tokens': 4})
        path, headers, body = self.server.requests[-1]
        self.assertEqual(path, '/v1/messages')
        self.assertEqual(headers['x-api-key'], KEY)
        self.assertEqual(headers['anthropic-version'], '2023-06-01')
        self.assertNotIn('Authorization', headers)
        self.assertEqual(body['max_tokens'], 128)
        self.assertEqual(body['temperature'], 0.3)
        self.assertEqual(body['messages'], [{'role': 'user', 'content': [
            {'type': 'text', 'text': 'Describe [F1].'},
            {'type': 'image', 'source': {'type': 'base64', 'media_type': 'image/png',
                                         'data': base64.b64encode(b'pngbytes').decode('ascii')}},
        ]}])
        for bad_reason in ('max_tokens', 'refusal', 'stop_sequence', 'tool_use', None):
            with self.assertRaises(ValueError):
                p._agent_response('messages', {**reply, 'stop_reason': bad_reason}, KEY)
        # Custom compatibility='anthropic' works over loopback directly.
        custom = self.verify(self.save(name='Custom Claude', compatibility='anthropic',
                                       model='claude-3-5-haiku-latest', media=['image']))
        self.assertEqual(custom['format'], 'messages')
        self.assertEqual(custom['destination'], self.base + '/v1/messages')
        p.generate(custom['id'], custom['version'], 'Ping', [], max_tokens=64)
        self.assertEqual(self.server.requests[-1][1]['x-api-key'], KEY)
        self.assertEqual(self.server.requests[-1][1]['anthropic-version'], '2023-06-01')

    def test_openai_compatible_cloud_and_local_agent_presets(self):
        cloud = [
            ('openrouter', 'anthropic/claude-sonnet-4-5', 'https://openrouter.ai/api/v1/chat/completions'),
            ('groq', 'llama-3.3-70b-versatile', 'https://api.groq.com/openai/v1/chat/completions'),
            ('deepseek', 'deepseek-chat', 'https://api.deepseek.com/v1/chat/completions'),
            ('xai', 'grok-3', 'https://api.x.ai/v1/chat/completions'),
            ('mistral', 'mistral-large-latest', 'https://api.mistral.ai/v1/chat/completions'),
            ('together', 'meta-llama/Llama-3.3-70B-Instruct-Turbo', 'https://api.together.xyz/v1/chat/completions'),
            ('fireworks', 'accounts/fireworks/models/llama-v3p3-70b-instruct',
             'https://api.fireworks.ai/inference/v1/chat/completions'),
            ('perplexity', 'sonar', 'https://api.perplexity.ai/chat/completions'),
        ]
        for prov, model, expected in cloud:
            with self.subTest(provider=prov):
                res = p.dispatch('resolve', {'purpose': 'agent', 'provider': prov, 'model': model})['profile']
                self.assertEqual((res['format'], res['destination']), ('chat', expected))
        self.server.reply = 200, CHAT
        with self._loopback_http():
            for prov, model, expected in cloud[:2]:
                profile = self.verify(self.save(name=prov, provider=prov, model=model))
                out = p.generate(profile['id'], profile['version'], 'Hi', [], max_tokens=64, temperature=0.5)
                self.assertEqual(out['text'], 'OK')
                path, headers, body = self.server.requests[-1]
                self.assertEqual(path, p.urlsplit(expected).path)
                self.assertEqual(headers['Authorization'], 'Bearer ' + KEY)
                self.assertEqual(body['max_tokens'], 64)
                self.assertNotIn('max_completion_tokens', body)
        # Local presets default to local=True, anonymous=True and editable base URL.
        for prov, default_dest in [
            ('ollama', 'http://127.0.0.1:11434/v1/chat/completions'),
            ('lmstudio', 'http://127.0.0.1:1234/v1/chat/completions'),
        ]:
            res = p.dispatch('resolve', {'purpose': 'agent', 'provider': prov, 'model': 'llama3.2'})['profile']
            self.assertEqual(res['destination'], default_dest)
            self.assertTrue(res['local'] and res['anonymous'])
        # Save and verify Ollama directly against our loopback server without a key.
        saved = p.dispatch('save', {'name': 'Local Ollama', 'purpose': 'agent', 'provider': 'ollama',
                                    'model': 'llama3.2', 'base': self.base + '/v1'})['profile']
        self.assertTrue(saved['local'] and saved['anonymous'])
        verified = self.verify(saved)
        out = p.generate(verified['id'], verified['version'], 'Local ping', [], max_tokens=32)
        self.assertEqual(out['text'], 'OK')
        self.assertNotIn('Authorization', self.server.requests[-1][1])
        self.assertEqual(self.server.requests[-1][0], '/proxy/v1/chat/completions')

    def test_openai_http_tts_alongside_realtime(self):
        self.server.reply = 200, sample()
        res = p.dispatch('resolve', {'purpose': 'speech', 'provider': 'openai', 'model': 'gpt-4o-mini-tts'})['profile']
        self.assertEqual((res['format'], res['destination']), ('speech', 'https://api.openai.com/v1/audio/speech'))
        self.assertEqual(res['controls'], ['instructions', 'speed'])
        for voice in ('alloy', 'ash', 'ballad', 'coral', 'echo', 'fable', 'nova', 'onyx', 'sage', 'shimmer', 'verse', 'marin', 'cedar'):
            self.assertIn(voice, res['voices'])
        with self._loopback_http():
            prof = self.verify(self.save(name='OpenAI HTTP TTS', purpose='speech', provider='openai', model='gpt-4o-mini-tts'))
            wav = p.speak(prof['id'], prof['version'], 'Speak softly.', voice='nova', instructions='calm', speed=0.9)
            self.assertEqual(wav, sample())
            path, headers, body = self.server.requests[-1]
            self.assertEqual(path, '/v1/audio/speech')
            self.assertEqual(headers['Authorization'], 'Bearer ' + KEY)
            self.assertEqual(body, {'model': 'gpt-4o-mini-tts', 'input': 'Speak softly.', 'voice': 'nova',
                                    'response_format': 'wav', 'instructions': 'calm', 'speed': 0.9})
            tts1 = self.verify(self.save(name='OpenAI TTS-1', purpose='speech', provider='openai', model='tts-1'))
            self.assertEqual(tts1['controls'], ['speed'])
            with self.assertRaises(ValueError):
                p.speak(tts1['id'], tts1['version'], 'Hi', voice='fable', instructions='not allowed')

    def test_eleven_v4_controls_and_payload(self):
        for model in ('eleven_v4', 'eleven_v4_turbo'):
            cfg = p._resolve(dict(purpose='speech', provider='elevenlabs', model=model))
            self.assertNotIn('speed', cfg['controls'])
            payload = p._speech_request(cfg, 'Wait.', cfg['probe_voice'], '', 1)
            self.assertEqual(payload['model_id'], model)
            self.assertEqual(set(payload['voice_settings']), {'stability', 'similarity_boost'})
            with self.assertRaises(ValueError):
                p._speech_request(cfg, 'Wait.', cfg['probe_voice'], '', 1.1)

    def test_elevenlabs_pcm_to_wav_and_template_binding(self):
        raw_pcm = b'\0\0\x01\0\x02\0\x03\0'
        expected_wav = p._pcm_to_wav(raw_pcm, 24000)
        self.server.reply = 200, raw_pcm
        resolved = p.dispatch('resolve', {'purpose': 'speech', 'provider': 'elevenlabs',
                                          'model': 'eleven_multilingual_v2'})['profile']
        self.assertEqual(resolved['destination'], 'https://api.elevenlabs.io/v1/text-to-speech/{voice}?output_format=pcm_24000')
        self.assertTrue(resolved['custom_voice'])
        with self._loopback_http():
            saved = self.save(name='ElevenLabs', purpose='speech', provider='elevenlabs', model='eleven_multilingual_v2')
            conn = p._all()[saved['id']]
            binding_before = conn.binding()
            prof = self.verify(saved)
            wav = p.speak(prof['id'], prof['version'], 'Night falls.', voice='customVoiceId123', speed=1.1)
            self.assertEqual(wav, expected_wav)
            self.assertEqual(conn.binding(), binding_before)
            path, headers, body = self.server.requests[-1]
            self.assertEqual(path, '/v1/text-to-speech/customVoiceId123?output_format=pcm_24000')
            self.assertEqual(headers['xi-api-key'], KEY)
            self.assertNotIn('Authorization', headers)
            self.assertEqual(body['text'], 'Night falls.')
            self.assertEqual(body['model_id'], 'eleven_multilingual_v2')
            self.assertEqual(body['voice_settings']['speed'], 1.1)
            # Also accepts direct WAV response.
            self.server.reply = 200, sample()
            self.assertEqual(p.speak(prof['id'], prof['version'], 'Direct wav.', voice='21m00Tcm4TlvDq8ikWAM'), sample())
            # Rejects path/query injection in voice ID.
            for bad_voice in ('../evil', 'voice?key=1', 'a/b', 'bad voice'):
                with self.assertRaises(ValueError):
                    p.speak(prof['id'], prof['version'], 'Hi', voice=bad_voice)

    def test_cartesia_deepgram_fishaudio_google_tts_azure_and_kokoro_api(self):
        # Cartesia
        self.server.reply = 200, sample()
        with self._loopback_http():
            cart = self.verify(self.save(name='Cartesia', purpose='speech', provider='cartesia', model='sonic-2'))
            self.assertEqual(cart['destination'], 'https://api.cartesia.ai/tts/bytes')
            self.assertEqual(p.speak(cart['id'], cart['version'], 'Step inside.', voice='a0e99841-438c-4a64-b679-ae501e7d6091'), sample())
            path, headers, body = self.server.requests[-1]
            self.assertEqual(path, '/tts/bytes')
            self.assertEqual(headers['X-API-Key'], KEY)
            self.assertEqual(headers['Cartesia-Version'], '2024-06-10')
            self.assertEqual(body, {
                'model_id': 'sonic-2',
                'transcript': 'Step inside.',
                'voice': {'mode': 'id', 'id': 'a0e99841-438c-4a64-b679-ae501e7d6091'},
                'output_format': {'container': 'wav', 'encoding': 'pcm_s16le', 'sample_rate': 24000},
            })

            # Deepgram Aura
            dg = self.verify(self.save(name='Deepgram', purpose='speech', provider='deepgram', model='aura-2'))
            self.assertEqual(dg['destination'],
                             'https://api.deepgram.com/v1/speak?model={voice}&encoding=linear16&container=wav&sample_rate=24000')
            self.assertEqual(p.speak(dg['id'], dg['version'], 'Listen closely.', voice='aura-2-apollo-en'), sample())
            path, headers, body = self.server.requests[-1]
            self.assertEqual(path, '/v1/speak?model=aura-2-apollo-en&encoding=linear16&container=wav&sample_rate=24000')
            self.assertEqual(headers['Authorization'], 'Token ' + KEY)
            self.assertEqual(body, {'text': 'Listen closely.'})

            # Fish Audio
            fish = self.verify(self.save(name='Fish', purpose='speech', provider='fishaudio', model='speech-1.6'))
            self.assertEqual(fish['destination'], 'https://api.fish.audio/v1/tts')
            self.assertEqual(p.speak(fish['id'], fish['version'], 'Stay quiet.', voice='ref-voice-99'), sample())
            path, headers, body = self.server.requests[-1]
            self.assertEqual(path, '/v1/tts')
            self.assertEqual(headers['Authorization'], 'Bearer ' + KEY)
            self.assertEqual(headers['model'], 'speech-1.6')
            self.assertEqual(body, {'text': 'Stay quiet.', 'reference_id': 'ref-voice-99', 'format': 'wav'})

            # Google Cloud TTS (base64 WAV)
            self.server.reply = 200, {'audioContent': base64.b64encode(sample()).decode('ascii')}
            gtts = self.verify(self.save(name='Google TTS', purpose='speech', provider='google_tts', model='neural2'))
            self.assertEqual(gtts['destination'], 'https://texttospeech.googleapis.com/v1/text:synthesize')
            self.assertEqual(p.speak(gtts['id'], gtts['version'], 'Door locked.', voice='en-GB-Neural2-B', speed=1.25), sample())
            path, headers, body = self.server.requests[-1]
            self.assertEqual(path, '/v1/text:synthesize')
            self.assertEqual(headers['x-goog-api-key'], KEY)
            self.assertEqual(body, {
                'input': {'text': 'Door locked.'},
                'voice': {'languageCode': 'en-GB', 'name': 'en-GB-Neural2-B'},
                'audioConfig': {'audioEncoding': 'LINEAR16', 'speakingRate': 1.25},
            })

        # Azure Speech: regional host + XML-escaped SSML over direct loopback
        azure_default = p.dispatch('resolve', {'purpose': 'speech', 'provider': 'azure_speech', 'model': 'neural'})['profile']
        self.assertEqual(azure_default['destination'], 'https://eastus.tts.speech.microsoft.com/cognitiveservices/v1')
        azure_west = p.dispatch('resolve', {'purpose': 'speech', 'provider': 'azure_speech', 'model': 'neural',
                                            'base': 'https://westus2.tts.speech.microsoft.com'})['profile']
        self.assertEqual(azure_west['destination'], 'https://westus2.tts.speech.microsoft.com/cognitiveservices/v1')
        self.server.reply = 200, sample()
        azure = self.verify(self.save(name='Azure Local', purpose='speech', provider='azure_speech',
                                      model='neural', base=self.base, local=True))
        self.assertEqual(azure['destination'], self.base + '/cognitiveservices/v1')
        self.assertEqual(p.speak(azure['id'], azure['version'], 'Tom & Jerry <loud>', voice='en-US-AriaNeural', speed=1.2), sample())
        path, headers, body = self.server.requests[-1]
        self.assertEqual(path, '/proxy/cognitiveservices/v1')
        self.assertEqual(headers['Ocp-Apim-Subscription-Key'], KEY)
        self.assertEqual(headers['X-Microsoft-OutputFormat'], 'riff-24khz-16bit-mono-pcm')
        self.assertEqual(headers['Content-Type'], 'application/ssml+xml')
        self.assertIn('Tom &amp; Jerry &lt;loud&gt;', body)
        self.assertIn('<prosody rate="+20%">', body)
        self.assertIn("name='en-US-AriaNeural'", body)

        # Kokoro API local OpenAI-compatible preset
        kokoro_default = p.dispatch('resolve', {'purpose': 'speech', 'provider': 'kokoro_api', 'model': 'kokoro'})['profile']
        self.assertEqual(kokoro_default['destination'], 'http://127.0.0.1:8880/v1/audio/speech')
        self.assertTrue(kokoro_default['local'] and kokoro_default['anonymous'])
        kokoro = self.verify(p.dispatch('save', {'name': 'Kokoro FastAPI', 'purpose': 'speech',
                                                 'provider': 'kokoro_api', 'model': 'kokoro',
                                                 'base': self.base + '/v1'})['profile'])
        self.assertEqual(p.speak(kokoro['id'], kokoro['version'], 'Local speech.', voice='af_heart', speed=0.95), sample())
        path, headers, body = self.server.requests[-1]
        self.assertEqual(path, '/proxy/v1/audio/speech')
        self.assertNotIn('Authorization', headers)
        self.assertEqual(body, {'model': 'kokoro', 'input': 'Local speech.', 'voice': 'af_heart',
                                'response_format': 'wav', 'speed': 0.95})


    def test_model_discovery_polling_across_providers_and_security(self):
        # Catalog marks live-pollable vs preset-only providers
        listed = p.dispatch('list', {})['catalog']
        agent_by_id = {entry['id']: entry for entry in listed['agent']}
        speech_by_id = {entry['id']: entry for entry in listed['speech']}
        self.assertTrue(agent_by_id['openai']['supports_model_poll'])
        self.assertTrue(agent_by_id['anthropic']['supports_model_poll'])
        self.assertTrue(agent_by_id['ollama']['supports_model_poll'])
        self.assertFalse(agent_by_id['perplexity']['supports_model_poll'])
        self.assertTrue(speech_by_id['elevenlabs']['supports_model_poll'])
        self.assertFalse(speech_by_id['azure_speech']['supports_model_poll'])

        # 1. Local anonymous OpenAI-compatible polling (Ollama / Custom / Kokoro API)
        self.server.reply = 200, {'data': [
            {'id': 'qwen2.5:14b', 'owned_by': 'library'},
            {'id': 'llama3.3', 'owned_by': 'meta'},
        ]}
        res = p.dispatch('models', {'purpose': 'agent', 'provider': 'ollama', 'base': self.base + '/v1'})
        self.assertEqual(res['source'], 'endpoint')
        self.assertEqual([m['id'] for m in res['models']], ['llama3.3', 'qwen2.5:14b'])
        path, headers, _ = self.server.requests[-1]
        self.assertEqual(path, '/proxy/v1/models')
        self.assertNotIn('Authorization', headers)

        # 2. Cloud providers via patched loopback transport (Anthropic, Google Gemini, OpenAI, ElevenLabs)
        def loopback_http(config, key, payload, check, method=None):
            url = p.urlsplit(config['destination'])
            suffix = url.path + (f'?{url.query}' if url.query else '')
            return real_http({**config, 'destination': self.base.rsplit('/proxy', 1)[0] + suffix, 'local': True}, key, payload, check, method=method)

        real_http = p._http
        with patch.object(p, '_http', side_effect=loopback_http):
            # Anthropic /v1/models with typed key before saving (blank model allowed)
            self.server.reply = 200, {'data': [
                {'id': 'claude-sonnet-4-5', 'display_name': 'Claude Sonnet 4.5'},
                {'id': 'claude-3-5-haiku-latest', 'display_name': 'Claude 3.5 Haiku'},
            ]}
            anth = p.dispatch('models', {'purpose': 'agent', 'provider': 'anthropic', 'model': '', 'key': KEY})
            self.assertEqual(anth['destination'], 'https://api.anthropic.com/v1/models')
            self.assertEqual([m['id'] for m in anth['models']], ['claude-3-5-haiku-latest', 'claude-sonnet-4-5'])
            self.assertEqual(anth['models'][1]['label'], 'Claude Sonnet 4.5')
            path, headers, _ = self.server.requests[-1]
            self.assertEqual(path, '/v1/models')
            self.assertEqual(headers['x-api-key'], KEY)
            self.assertEqual(headers['anthropic-version'], '2023-06-01')

            # Google Gemini /v1beta/models strips models/ prefix and filters compatible models per purpose
            self.server.reply = 200, {'models': [
                {'name': 'models/gemini-2.5-pro', 'displayName': 'Gemini 2.5 Pro'},
                {'name': 'models/gemini-3.8-flash-tts', 'displayName': 'Gemini Flash TTS'},
                {'name': 'models/text-embedding-004', 'displayName': 'Embedding'},
            ]}
            g_agent = p.dispatch('models', {'purpose': 'agent', 'provider': 'google', 'key': KEY})
            self.assertEqual([m['id'] for m in g_agent['models']], ['gemini-2.5-pro'])
            g_speech = p.dispatch('models', {'purpose': 'speech', 'provider': 'google', 'key': KEY})
            self.assertEqual([m['id'] for m in g_speech['models']], ['gemini-3.8-flash-tts'])
            self.assertEqual(self.server.requests[-1][1]['x-goog-api-key'], KEY)

            # ElevenLabs /v1/models parses top-level array with xi-api-key
            self.server.reply = 200, [
                {'model_id': 'eleven_multilingual_v2', 'name': 'Eleven Multilingual v2'},
                {'model_id': 'eleven_flash_v2_5', 'name': 'Eleven Flash v2.5'},
            ]
            el = p.dispatch('models', {'purpose': 'speech', 'provider': 'elevenlabs', 'key': KEY})
            self.assertEqual([m['id'] for m in el['models']], ['eleven_flash_v2_5', 'eleven_multilingual_v2'])
            self.assertEqual(self.server.requests[-1][1]['xi-api-key'], KEY)

        # 3. Saved profile reuses key ONLY on exact matching endpoint; swapped base must reject without new key
        saved = self.save(name='Saved Custom', base=self.base, local=True, model='m1')
        self.server.reply = 200, {'data': [{'id': 'm1'}, {'id': 'm2'}]}
        same = p.dispatch('models', {'id': saved['id'], 'purpose': 'agent', 'provider': 'custom',
                                     'base': self.base, 'local': True, 'model': 'm1'})
        self.assertEqual([m['id'] for m in same['models']], ['m1', 'm2'])
        self.assertEqual(self.server.requests[-1][1]['Authorization'], 'Bearer ' + KEY)

        with self.assertRaisesRegex(ValueError, 'Enter an API key'):
            p.dispatch('models', {'id': saved['id'], 'purpose': 'agent', 'provider': 'custom',
                                  'base': self.base.rsplit('/proxy', 1)[0] + '/other-host', 'local': True, 'model': 'm1'})

        # 4. Key echo in /models response is rejected
        self.server.reply = 200, {'data': [{'id': 'safe-model', 'owned_by': KEY}]}
        with self.assertRaisesRegex(ValueError, 'echoed credentials'):
            p.dispatch('models', {'purpose': 'agent', 'provider': 'custom', 'base': self.base,
                                  'local': True, 'key': KEY})

        # 5. Preset-only provider falls back cleanly without contacting network
        before = len(self.server.requests)
        pplx = p.dispatch('models', {'purpose': 'agent', 'provider': 'perplexity'})
        self.assertEqual(pplx['source'], 'preset')
        self.assertIn('sonar-pro', [m['id'] for m in pplx['models']])
        self.assertEqual(len(self.server.requests), before)

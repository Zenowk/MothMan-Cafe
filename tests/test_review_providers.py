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

    def do_POST(self):
        body = self.rfile.read(int(self.headers['Content-Length']))
        self.server.requests.append((self.path, self.headers, json.loads(body)))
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

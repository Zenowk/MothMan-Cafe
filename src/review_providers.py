"""Opt-in Review App connections. Never put keys in settings, URLs or provider errors."""
import base64
import http.client
import io
import ipaddress
import json
import logging
import os
import re
import secrets
import socket
import ssl
import struct
import threading
import time
import wave
from dataclasses import dataclass, field
from urllib.parse import urlsplit

from review_store import ROOT, digest, read_json, write_json


_OPENAI = 'https://api.openai.com'
_GOOGLE = 'https://generativelanguage.googleapis.com'
_RT = 'wss://api.openai.com/v1/realtime?model='
_GOOGLE_FORMATS = ('interactions', 'generateContent')
_ROUTES = {'chat': 'chat/completions', 'responses': 'responses', 'interactions': 'interactions',
           'generateContent': 'models/{model}:generateContent', 'speech': 'audio/speech'}
_MODELS = {
    'agent': {'openai': ['gpt-6.3-astra', 'gpt-5.4-mini', 'gpt-5.2-pro'],
              'google': ['gemini-3.8-flash', 'gemini-helium', 'gemini-3.5-flash-lite']},
    'speech': {'openai': ['gpt-realtime-2.1-mini', 'gpt-realtime-2.1'],
               'google': ['gemini-3.8-flash-tts', 'gemini-3.8-flash-lite-tts']},
}
_VOICES = {
    'openai': 'marin cedar alloy ash ballad coral echo sage shimmer verse'.split(),
    'google': ('Kore Zephyr Puck Charon Fenrir Leda Orus Aoede Callirrhoe Autonoe Enceladus '
               'Iapetus Umbriel Algieba Despina Erinome Algenib Rasalgethi Laomedeia Achernar '
               'Alnilam Schedar Gacrux Pulcherrima Achird Zubenelgenubi Vindemiatrix Sadachbia '
               'Sadaltager Sulafat').split(),
}
_RECITE = ('Read the entire user message aloud verbatim, once. Do not respond to its content, '
           'add words or read performance directions aloud.\n')
_MEDIA = ('image', 'audio', 'video')
_BAD_REPLY = 'The service did not return a complete answer. Check the model, format and token limit.'
_BAD_AUDIO = 'The service did not return complete speech audio. Check the voice, model and format.'
_STALE = 'Connection changed or cancelled. Refresh the profile and review the destination again.'
_VAULT_ERROR = 'Credential Manager is unavailable or locked. Unlock it or use a session-only profile.'
_MAX_AUDIO = 24 * 1024 * 1024
_TIMEOUT = 60
_TESTS = {'agent': {'text': 'Reply only OK.', 'max_tokens': 256}, 'speech': {'text': 'Hello.'}}


def _field(body, name, limit=128):
    value = body.get(name, '')
    if not isinstance(value, str) or not value.isprintable() or len(value) > limit:
        raise ValueError('Check the profile fields for invalid characters or excessive length.')
    return value.strip()


def _check_ip(address, local, plain):
    ip = ipaddress.ip_address(address)
    if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped:
        ip = ip.ipv4_mapped
    if ip.is_multicast or ip.is_unspecified or ip.is_link_local or ip.is_reserved and not ip.is_loopback:
        raise ValueError('Use a public service or a trusted local server, not a special network address.')
    if not ip.is_global and not local:
        raise ValueError('Opt in to a trusted local server before using this address.')
    if plain and not ip.is_loopback:
        raise ValueError('HTTP is only allowed on loopback. Use HTTPS for other servers.')


def _custom_base(raw, local):
    error = 'Use a clean server URL without credentials, keys, query strings or fragments.'
    if not raw or not raw.isascii() or any(c in raw for c in ' @?#%\\'):
        raise ValueError(error)
    try:
        url = urlsplit(raw)
        host, port = url.hostname, url.port
    except ValueError:
        raise ValueError(error) from None
    authority = f'[{host}]' if host and ':' in host else host
    if port:
        authority = f'{authority}:{port}'
    if not host or url.netloc.lower() != authority or url.scheme not in ('http', 'https'):
        raise ValueError(error)
    if not re.fullmatch(r'[a-zA-Z0-9._~:/-]*', url.path) or any(x in ('.', '..') for x in url.path.split('/')):
        raise ValueError(error)
    try:
        addr = ipaddress.ip_address(host)
    except ValueError:
        if not all(re.fullmatch(r'[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?', p) for p in host.split('.')):
            raise ValueError(error) from None
        if host == 'localhost':
            _check_ip('127.0.0.1', local, url.scheme == 'http')
        elif url.scheme != 'https':
            raise ValueError('Use HTTPS or opt in to a loopback server on localhost, 127.0.0.1 or ::1.')
    else:
        _check_ip(str(addr), local, url.scheme == 'http')
    return url.geturl().rstrip('/')


def _full_route(base, model):
    path = urlsplit(base).path
    for fmt, suffix in _ROUTES.items():
        if path.endswith('/' + suffix.format(model=model)):
            return fmt
    if path.endswith(':generateContent'):
        raise ValueError('The model ID must match the full generateContent route.')
    return None


def _formats(provider, purpose, model, base, service):
    if purpose == 'speech':
        if provider != 'custom' and model not in _MODELS[purpose][provider]:
            raise ValueError('Choose a supported speech model, not a chat or transcription model.')
        choices = [{'openai': 'realtime', 'google': 'interactions', 'custom': 'speech'}[provider]]
    elif provider == 'custom':
        choices = {'auto': ['chat'], 'openai': ['chat', 'responses'], 'google': list(_GOOGLE_FORMATS)}[service]
    elif provider == 'google':
        if not model.startswith(('gemini-', 'gemma-')) or any(
                tag in model for tag in ('tts', 'image', 'transcribe', 'live', 'embedding', 'omni', 'banana')):
            raise ValueError('Choose a Gemini text generation model for the Agent.')
        if model.startswith(('gemini-1.', 'gemini-2.0')):
            return ['generateContent']
        return list(_GOOGLE_FORMATS)
    else:
        if not model.startswith(('gpt-', 'o1', 'o3', 'o4', 'chatgpt-', 'codex-', 'ft:')) or any(
                tag in model for tag in ('tts', 'realtime', 'transcribe', 'image', 'gpt-live')):
            raise ValueError('Choose an OpenAI text generation model for the Agent.')
        if model.startswith(('gpt-audio', 'gpt-3.5-', 'chatgpt-')) or 'audio-preview' in model or 'search-preview' in model:
            return ['chat']
        if any(tag in model for tag in ('-pro', 'codex', 'deep-research')):
            return ['responses']
        return ['responses', 'chat']
    if provider == 'custom' and (route := _full_route(base, model)):
        # A full route itself is an explicit declaration, not a reason to try another API.
        if (purpose == 'speech') != (route == 'speech') or (service != 'auto' and route not in choices):
            raise ValueError('The full server route conflicts with the selected purpose or service.')
        return [route]
    return choices


def _subset(body, key, allowed):
    values = body.get(key, [])
    if not isinstance(values, list) or any(v not in allowed for v in values):
        raise ValueError('Remove capabilities that are not supported by this format.')
    return [v for v in allowed if v in values]


def _resolve(body):
    purpose, provider = _field(body, 'purpose'), _field(body, 'provider')
    if purpose not in _MODELS or provider not in ('custom', 'openai', 'google'):
        raise ValueError('Select a provider and purpose.')
    custom = provider == 'custom'
    speech = purpose == 'speech'
    model = _field(body, 'model', 160)
    if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.:/-]*', model) or '..' in model:
        raise ValueError('Enter a valid model ID.')
    local = custom and body.get('local') is True
    base = _custom_base(_field(body, 'base', 512), local) if custom else ''
    service = _field(body, 'compatibility') if custom and not speech else ''
    service = service or 'auto'
    if service not in ('openai', 'google', 'auto'):
        raise ValueError('Choose a compatible service.')
    choices = _formats(provider, purpose, model, base, service)
    override = _field(body, 'override') or 'auto'
    fmt = choices[0] if override == 'auto' else override
    if fmt not in choices:
        raise ValueError('Format conflicts with this model, provider or route. Choose Auto.')
    google = fmt in _GOOGLE_FORMATS
    if google and not re.fullmatch(r'[a-zA-Z0-9._-]+', model):
        raise ValueError('Use the Google model ID without a path or prefix.')
    destination = base or (_GOOGLE if google else _OPENAI)
    if fmt == 'realtime':
        destination = _RT + model
    elif not _full_route(destination, model):
        if not re.search(r'/v\d+(?:alpha|beta)?\Z', destination):
            destination += '/v1beta' if google else '/v1'
        destination += '/' + _ROUTES[fmt].format(model=model)
    media, controls, voices, probe_voice = [], [], [], ''
    if speech:
        if custom:
            controls = _subset(body, 'controls', ('speed', 'instructions'))
            probe_voice = _field(body, 'probe_voice') or 'alloy'
        else:
            voices, controls = _VOICES[provider], ['instructions']
            probe_voice = voices[0]
    elif custom:
        media = _subset(body, 'media', _MEDIA if google else ('image', 'audio'))
        controls = _subset(body, 'controls', ('temperature',))
    elif google:
        media = list(_MEDIA) if model.startswith('gemini-') else ['image']
        if model.startswith(('gemini-1.', 'gemini-2.')):
            controls = ['temperature']
    else:
        if model.startswith('gpt-audio') or 'audio-preview' in model:
            media = ['audio']
        elif model.startswith(('gpt-4o', 'gpt-4.', 'gpt-5', 'gpt-6', 'o3', 'o4')) and not model.startswith('o3-mini'):
            media = ['image']
            if fmt == 'responses' and model.startswith('gpt-6.3-astra'):
                media.append('audio')
        if model.startswith(('gpt-3.5-', 'gpt-4')) and 'search' not in model:
            controls = ['temperature']
    return dict(purpose=purpose, provider=provider, model=model, base=base, local=local,
                anonymous=custom and body.get('anonymous') is True, compatibility=service,
                override=override, choices=choices, format=fmt, destination=destination,
                media=media, controls=controls, voices=voices, probe_voice=probe_voice,
                speech_prefix=_RECITE if fmt == 'realtime' else '')


# CRED_TYPE_GENERIC + CRED_PERSIST_LOCAL_MACHINE: this Windows user on this PC.
# No fallback to a file, keyring backend of unknown provenance, or environment variable.
def _credential(action, target, secret=''):
    if os.name != 'nt':
        raise ValueError(_VAULT_ERROR)
    import ctypes as c
    from ctypes import wintypes as w

    class Credential(c.Structure):
        _fields_ = [('Flags', w.DWORD), ('Type', w.DWORD), ('TargetName', w.LPWSTR),
                    ('Comment', w.LPWSTR), ('LastWritten', w.FILETIME), ('CredentialBlobSize', w.DWORD),
                    ('CredentialBlob', c.c_void_p), ('Persist', w.DWORD), ('AttributeCount', w.DWORD),
                    ('Attributes', c.c_void_p), ('TargetAlias', w.LPWSTR), ('UserName', w.LPWSTR)]

    try:
        api = c.WinDLL('advapi32', use_last_error=True)
        api.CredWriteW.argtypes = (c.POINTER(Credential), w.DWORD)
        api.CredReadW.argtypes = (w.LPCWSTR, w.DWORD, w.DWORD, c.POINTER(c.POINTER(Credential)))
        api.CredDeleteW.argtypes = (w.LPCWSTR, w.DWORD, w.DWORD)
        api.CredFree.argtypes = (c.c_void_p,)
        api.CredFree.restype = None
        if action == 'write':
            data = secret.encode('ascii')
            blob = c.create_string_buffer(data)
            entry = Credential(Type=1, TargetName=target, CredentialBlobSize=len(data),
                               CredentialBlob=c.addressof(blob), Persist=2, UserName='Review App')
            if api.CredWriteW(c.byref(entry), 0):
                return
        elif action == 'delete':
            if api.CredDeleteW(target, 1, 0) or c.get_last_error() == 1168:  # ERROR_NOT_FOUND
                return
        else:
            ptr = c.POINTER(Credential)()
            if api.CredReadW(target, 1, 0, c.byref(ptr)):
                try:
                    entry = ptr.contents
                    return c.string_at(entry.CredentialBlob, entry.CredentialBlobSize).decode('ascii')
                finally:
                    api.CredFree(ptr)
            if c.get_last_error() == 1168:
                raise ValueError('Key not found in Credential Manager. Forget it and enter a new key.')
    except (OSError, UnicodeError):
        raise ValueError(_VAULT_ERROR) from None
    raise ValueError(_VAULT_ERROR)


def _token():
    return secrets.token_hex(16)


@dataclass
class _Connection:
    settings: dict
    ref: str = ''
    key: str = field(default='', repr=False)
    version: str = field(default_factory=_token)
    state: str = 'untested'
    error: str = ''

    def binding(self):
        return [self.settings[k] for k in ('id', 'purpose', 'provider', 'destination', 'format')]

    def target(self):
        return 'MothMan-Cafe/Review/' + digest([self.binding(), self.ref])

    def summary(self):
        return dict(self.settings, version=self.version, state=self.state, error=self.error,
                    test=_TESTS[self.settings['purpose']], usable=self.state == 'verified',
                    has_key=bool(self.ref or self.key), remembered=bool(self.ref))

    def record(self):
        config = {k: self.settings[k] for k in ('id', 'name', 'purpose', 'provider', 'base', 'local',
                  'model', 'compatibility', 'override', 'anonymous', 'media', 'controls', 'probe_voice')}
        if self.ref:
            config['credential'] = self.ref
        return config


_lock = threading.RLock()
_connections = None


def _all():
    global _connections
    if _connections is None:
        records = {}
        try:
            for row in read_json(ROOT / 'connections.json', []):
                config = _resolve(row)
                ident = row['id']
                config.update(name=_field(row, 'name', 64), id=ident)
                records[ident] = _Connection(config, _field(row, 'credential'))
        except (OSError, ValueError, KeyError, AttributeError, TypeError):
            raise ValueError('Cannot load connections. Check your private settings file.') from None
        _connections = records
    return _connections


def _persist(ident, conn):
    records = _all().copy()
    if conn is None:
        del records[ident]
    else:
        records[ident] = conn
    try:
        write_json(ROOT / 'connections.json', [c.record() for c in records.values()])
    except OSError:
        raise ValueError('Cannot save connections. Check workspace permissions and free space.') from None
    global _connections
    _connections = records


def profiles():
    with _lock:
        return [c.summary() for c in _all().values()]


def _get(ident, version):
    conn = _all().get(ident) if isinstance(ident, str) else None
    if conn is None or version != conn.version:
        raise ValueError(_STALE)
    return conn


def profile(profile_id, purpose):
    with _lock:
        conn = _all().get(profile_id) if isinstance(profile_id, str) else None
        if not conn or conn.settings['purpose'] != purpose or conn.state != 'verified':
            raise ValueError('Choose a verified profile for this task in Settings > Connections.')
        return conn.summary()


def _key(key):
    if not isinstance(key, str) or not re.fullmatch(r'[!-~]{1,2048}', key):
        raise ValueError('Enter an API key without spaces or line breaks.')
    return key


def _save(body):
    config = _resolve(body)
    name = _field(body, 'name', 64)
    if not name:
        raise ValueError('Name this profile.')
    ident = body.get('id') or _token()
    old = _get(ident, body.get('version')) if body.get('id') else None
    if any(c.settings['name'].casefold() == name.casefold() and c is not old for c in _all().values()):
        raise ValueError('Use a different profile name.')
    config.update(id=ident, name=name)
    conn = _Connection(config)
    if old and old.binding() == conn.binding():
        conn.key, conn.ref = old.key, old.ref
    elif old and old.ref:
        raise ValueError('Forget the remembered key before changing destination or purpose.')
    key = body.get('key')
    if key:
        conn.key = _key(key)
    if config['anonymous']:
        if key or conn.ref:
            raise ValueError('Forget the key before selecting a server without authentication.')
        conn.key = ''
    if conn.key and any(conn.key in config[k] for k in ('name', 'destination', 'model', 'probe_voice')):
        raise ValueError('Remove credentials from profile fields and URLs.')
    if conn.ref and body.get('remember') is False:
        raise ValueError('Use Forget key to remove the remembered credential first.')
    remember = body.get('remember') is True or bool(conn.ref)
    if remember and (key or not conn.ref):
        if not conn.key:
            raise ValueError('Enter a key to remember.')
        conn.ref = conn.ref or _token()
        _credential('write', conn.target(), conn.key)
    try:
        _persist(ident, conn)
    except ValueError:
        if conn.ref and not (old and old.ref):
            _credential('delete', conn.target())
        elif conn.ref and key:
            old.key = ''
            old.state, old.version = 'disconnected', _token()
        raise
    return conn.summary()


def _http_error(status):
    if 300 <= status < 400:
        return 'Redirect blocked. Enter the final server URL and confirm it before reconnecting.'
    if status in (401, 403):
        return 'Access denied. Check the key and its model permissions.'
    if status in (408, 504):
        return 'The service timed out. Check availability before trying again.'
    if status == 429:
        return 'Rate or quota limit reached. Check the account quota or wait before trying again.'
    if status in (400, 404, 405, 422):
        return 'The model, request or route is unsupported. Check the model ID, format and controls.'
    if status == 413:
        return 'Request too large. Trim the selection or remove attachments.'
    return 'The provider rejected the request. Check the service and connection settings.'


def _socket(url, local):
    # Resolve once and connect only to the checked address. No proxies, netrc, redirects or retries.
    port = url.port or (80 if url.scheme == 'http' else 443)
    addresses = socket.getaddrinfo(url.hostname, port, type=socket.SOCK_STREAM)
    for _, _, _, _, address in addresses:
        _check_ip(address[0], local, url.scheme == 'http')
    for family, kind, protocol, _, address in addresses:
        sock = socket.socket(family, kind, protocol)
        try:
            sock.settimeout(10)
            sock.connect(address)
            sock.settimeout(_TIMEOUT)
            return sock
        except OSError:
            sock.close()
    raise OSError('Unable to connect')


def _http(config, key, payload, check):
    url = urlsplit(config['destination'])
    head = payload is None
    headers = {'Content-Type': 'application/json'}
    if not head and key:
        if config['format'] in _GOOGLE_FORMATS:
            headers['x-goog-api-key'] = key
        else:
            headers['Authorization'] = 'Bearer ' + key
    if config['provider'] == 'google' and config['format'] == 'interactions' and config['purpose'] == 'agent':
        headers['Api-Revision'] = '2026-05-20'
    body = None if head else json.dumps(payload, separators=(',', ':'), allow_nan=False).encode()
    conn = http.client.HTTPConnection(url.hostname, url.port or (443 if url.scheme == 'https' else 80))
    conn.set_debuglevel(0)
    conn.auto_open = False
    try:
        conn.sock = _socket(url, config['local'])
        if url.scheme == 'https':
            conn.sock = ssl.create_default_context().wrap_socket(conn.sock, server_hostname=url.hostname)
            conn.default_port = 443
        check()
        deadline = time.monotonic() + _TIMEOUT
        conn.request('HEAD' if head else 'POST', url.path, body, headers)
        with conn.getresponse() as response:
            if head and response.status in (401, 403, 405):
                return
            if not 200 <= response.status < 300:
                raise ValueError(_http_error(response.status))
            if head:
                return
            limit = 2 * _MAX_AUDIO if config['purpose'] == 'speech' else 4 * 1024 * 1024
            expected = response.length
            data = bytearray()
            while True:
                check()
                if time.monotonic() >= deadline:
                    raise TimeoutError
                if len(data) > limit or (expected is not None and expected > limit):
                    raise ValueError('Response too large. Reduce the selection or output limit.')
                chunk = response.read1(65536)
                if not chunk:
                    break
                data.extend(chunk)
            if expected is not None and expected != len(data):
                raise ValueError('Incomplete provider response. Check the connection.')
            return data
    finally:
        conn.close()


def _json(data):
    try:
        value = json.loads(data)
    except (ValueError, UnicodeError, RecursionError):
        raise ValueError('Invalid provider response. Check the selected route and format.') from None
    if not isinstance(value, dict) or value.get('error'):
        error = value.get('error') if isinstance(value, dict) else None
        if isinstance(error, dict):
            code = error.get('code')
            if code in ('rate_limit_exceeded', 'insufficient_quota', 429):
                raise ValueError(_http_error(429))
            if code in ('invalid_api_key', 401, 403):
                raise ValueError(_http_error(401))
            if code in ('model_not_found', 400, 404):
                raise ValueError(_http_error(404))
        raise ValueError('Provider returned an error. Check the model and connection settings.')
    return value


def _content(fmt, prompt, parts, media):
    blocks = [{'text': prompt}]
    if fmt != 'generateContent':
        blocks[0]['type'] = 'input_text' if fmt == 'responses' else 'text'
    for part in parts:
        mime, data = part['mime'], part['data']
        kind = mime.partition('/')[0]
        if kind not in media or not data or mime not in (
                'image/png', 'image/jpeg', 'image/webp', 'audio/wav', 'audio/mpeg', 'video/mp4', 'video/webm'):
            raise ValueError('Unsupported attachment. Choose another model or replace it with text or a still.')
        encoded = base64.b64encode(data).decode('ascii')
        if fmt == 'generateContent':
            block = {'inlineData': {'mimeType': mime, 'data': encoded}}
        elif fmt == 'interactions':
            block = {'type': kind, 'mime_type': mime, 'data': encoded}
        elif fmt == 'responses':
            block = {'type': 'input_' + kind, kind + '_url': f'data:{mime};base64,{encoded}'}
        elif kind == 'audio':
            block = {'type': 'input_audio', 'input_audio': {'data': encoded, 'format': 'wav' if mime == 'audio/wav' else 'mp3'}}
        else:
            block = {'type': 'image_url', 'image_url': {'url': f'data:{mime};base64,{encoded}'}}
        blocks.append(block)
    return blocks


def _agent_request(config, prompt, parts, max_tokens, temperature):
    if not isinstance(prompt, str) or not prompt.strip() or type(max_tokens) != int or max_tokens <= 0:
        raise ValueError('Enter a prompt and a positive output token limit.')
    if temperature is not None and ('temperature' not in config['controls'] or
                                    type(temperature) not in (int, float) or not 0 <= temperature <= 2):
        raise ValueError('Temperature is unsupported or outside 0 to 2.')
    fmt, model = config['format'], config['model']
    blocks = _content(fmt, prompt, parts, config['media'])
    options = {} if temperature is None else {'temperature': temperature}
    if fmt == 'generateContent':
        return {'contents': [{'role': 'user', 'parts': blocks}],
                'generationConfig': dict(options, maxOutputTokens=max_tokens)}
    if fmt == 'interactions':
        return dict(model=model, input=blocks, store=False, generation_config=dict(options, max_output_tokens=max_tokens))
    messages = [{'role': 'user', 'content': blocks}]
    if fmt == 'responses':
        return dict(options, model=model, input=messages, store=False, max_output_tokens=max_tokens)
    if not parts:
        messages[0]['content'] = prompt
    if config['provider'] == 'custom':
        if config['compatibility'] == 'openai':
            options['store'] = False
        return dict(options, model=model, messages=messages, max_tokens=max_tokens)
    return dict(options, model=model, messages=messages, max_completion_tokens=max_tokens, store=False)


def _outputs(reply):
    if reply.get('status', 'completed') != 'completed':
        raise ValueError(_BAD_REPLY)
    if 'steps' in reply:
        return [item for step in reply['steps'] if step['type'] == 'model_output' for item in step['content']]
    # Earlier Google-compatible servers use a flat list of output blocks.
    return reply['outputs']


def _usage(reply):
    usage = reply.get('usage') or reply.get('usageMetadata') or {}
    result = {}
    for target, aliases in (('input_tokens', ('input_tokens', 'prompt_tokens', 'total_input_tokens', 'promptTokenCount')),
                            ('output_tokens', ('output_tokens', 'completion_tokens', 'total_output_tokens', 'candidatesTokenCount')),
                            ('total_tokens', ('total_tokens', 'totalTokenCount'))):
        for name in aliases:
            count = usage.get(name)
            if type(count) == int and count >= 0:
                result[target] = count
                break
    return result


def _agent_response(fmt, reply, key):
    try:
        if fmt == 'responses':
            if reply.get('status') != 'completed':
                raise ValueError(_BAD_REPLY)
            messages = [item for item in reply['output'] if item['type'] == 'message'
                        and item.get('phase') in (None, 'final_answer')]
            if any(item.get('role', 'assistant') != 'assistant' or item.get('status', 'completed') != 'completed'
                   for item in messages):
                raise ValueError(_BAD_REPLY)
            blocks = [block for item in messages for block in item['content']]
            if any(b['type'] != 'output_text' for b in blocks):
                raise ValueError(_BAD_REPLY)
            text = ''.join(b['text'] for b in blocks)
        elif fmt == 'chat':
            choice, = reply['choices']
            if choice['finish_reason'] != 'stop' or choice['message'].get('refusal'):
                raise ValueError(_BAD_REPLY)
            text = choice['message']['content']
        elif fmt == 'interactions':
            text = ''.join(b['text'] for b in _outputs(reply) if b['type'] == 'text' and not b.get('thought'))
        else:
            choice, = reply['candidates']
            if choice['finishReason'] != 'STOP':
                raise ValueError(_BAD_REPLY)
            text = ''.join(b['text'] for b in choice['content']['parts'] if not b.get('thought'))
        if not isinstance(text, str) or not text.strip() or (key and key in text):
            raise ValueError(_BAD_REPLY)
        text.encode('utf-8')
        return {'text': text, 'usage': _usage(reply)}
    except (KeyError, TypeError, AttributeError, ValueError):
        raise ValueError(_BAD_REPLY) from None


def _speech_request(config, text, voice, instructions, speed):
    if not isinstance(text, str) or not text.strip() or not isinstance(instructions, str):
        raise ValueError('Provide spoken text separately from performance instructions.')
    if not isinstance(voice, str) or not voice.strip() or len(voice) > 128 or config['voices'] and voice not in config['voices']:
        raise ValueError('Choose a supported voice for this model.')
    if instructions and 'instructions' not in config['controls']:
        raise ValueError('This model does not accept performance instructions.')
    if type(speed) not in (float, int) or not 0.25 <= speed <= 4 or (speed != 1 and 'speed' not in config['controls']):
        raise ValueError('This model does not support the selected speed.')
    if config['format'] == 'interactions':
        block = {'type': 'text', 'text': text}
        if instructions:
            block['annotations'] = [{'type': 'speech_metadata', 'style': instructions}]
        return dict(model=config['model'], input=[{'type': 'user_input', 'content': [block]}], store=False,
                    response_format={'type': 'audio', 'mime_type': 'audio/wav'},
                    generation_config={'speech_config': [{'voice': voice}]})
    if config['format'] == 'realtime':
        message = {'type': 'message', 'role': 'user', 'content': [{'type': 'input_text', 'text': text}]}
        output = {'voice': voice, 'format': {'type': 'audio/pcm', 'rate': 24000}}
        return {'type': 'response.create', 'response': {'conversation': 'none', 'input': [message],
                'instructions': config['speech_prefix'] + instructions, 'audio': {'output': output}, 'output_modalities': ['audio']}}
    req = dict(model=config['model'], input=text, voice=voice, response_format='wav')
    if instructions:
        req['instructions'] = instructions
    if speed != 1:
        req['speed'] = speed
    return req


def _wav(data):
    try:
        if not data or len(data) > _MAX_AUDIO:
            raise ValueError(_BAD_AUDIO)
        with wave.open(io.BytesIO(data), 'rb') as stream:
            frames = stream.getnframes()
            channels, width = stream.getnchannels(), stream.getsampwidth()
            if channels not in (1, 2) or not 1 <= width <= 4 or not 8000 <= stream.getframerate() <= 192000 or not frames:
                raise ValueError(_BAD_AUDIO)
            stream.setpos(frames - 1)
            if len(stream.readframes(1)) != width * channels:
                raise ValueError(_BAD_AUDIO)
        return bytes(data)
    except (wave.Error, EOFError, OSError, RuntimeError, struct.error, ValueError):
        raise ValueError(_BAD_AUDIO) from None


def _realtime(config, key, payload, check):
    try:
        from websockets.exceptions import InvalidStatus, WebSocketException
        from websockets.sync.client import connect
    except ImportError:
        raise ValueError('Install the project dependencies to enable OpenAI Realtime speech.') from None
    # Passing a preconnected socket prevents even same-origin redirect following.
    quiet = logging.Logger('review-realtime', logging.CRITICAL + 1)
    destination = config['destination']
    pcm = bytearray()
    deadline = time.monotonic() + _TIMEOUT
    try:
        with _socket(urlsplit(destination), False) as sock:
            check()
            try:
                ws = connect(destination, sock=sock, proxy=None, compression=None, logger=quiet,
                             open_timeout=10, close_timeout=1, legacy=True,
                             additional_headers={'Authorization': 'Bearer ' + key})
            except ValueError:
                # The WebSocket client's redirect error contains the untrusted Location header.
                raise ValueError(_http_error(307)) from None
            with ws:
                sent = False
                while True:
                    check()
                    if time.monotonic() >= deadline:
                        raise TimeoutError
                    try:
                        message = ws.recv(timeout=0.5)
                    except TimeoutError:
                        continue
                    event = _json(message)
                    kind = event.get('type')
                    if kind == 'session.created' and not sent:
                        check()
                        ws.send(json.dumps(payload))
                        sent = True
                    elif kind == 'response.output_audio.delta' and sent:
                        try:
                            pcm.extend(base64.b64decode(event['delta'], validate=True))
                        except ValueError:
                            raise ValueError(_BAD_AUDIO) from None
                        if len(pcm) > _MAX_AUDIO:
                            raise ValueError(_BAD_AUDIO)
                    elif kind == 'response.done':
                        if event['response']['status'] != 'completed' or not pcm or len(pcm) % 2:
                            raise ValueError(_BAD_AUDIO)
                        out = io.BytesIO()
                        with wave.open(out, 'wb') as wav:
                            wav.setparams((1, 2, 24000, 0, 'NONE', 'not compressed'))
                            wav.writeframes(pcm)
                        return out.getvalue()
    except InvalidStatus as exc:
        raise ValueError(_http_error(exc.response.status_code)) from None
    except (KeyError, TypeError, WebSocketException):
        raise ValueError(_BAD_AUDIO) from None


def _request(config, key, payload, check):
    check()
    try:
        if config['format'] == 'realtime':
            result = _realtime(config, key, payload, check)
        else:
            data = _http(config, key, payload, check)
            if payload is None:
                result = None
            elif config['purpose'] == 'agent':
                result = _agent_response(config['format'], _json(data), key)
            elif config['format'] == 'speech':
                result = _wav(data)
            else:
                try:
                    block, = [b for b in _outputs(_json(data)) if b['type'] == 'audio']
                    result = _wav(base64.b64decode(block['data'], validate=True))
                except (KeyError, TypeError, ValueError):
                    raise ValueError(_BAD_AUDIO) from None
    except TimeoutError:
        raise ValueError(_http_error(408)) from None
    except (OSError, http.client.HTTPException, UnicodeError):
        raise ValueError('Cannot reach the service securely. Check the host, TLS certificate and network.') from None
    if isinstance(result, bytes) and key and key.encode() in result:
        raise ValueError(_BAD_AUDIO)
    check()
    return result


def _run(profile_id, version, purpose, cancel, make_payload):
    def check():
        if cancel is not None and cancel.is_set():
            raise ValueError('Request cancelled. A sent request may still be billed.')
        with _lock:
            if _get(profile_id, version).state != 'verified':
                raise ValueError(_STALE)

    with _lock:
        check()
        conn = _get(profile_id, version)
        config, key = profile(profile_id, purpose), conn.key
    return _request(config, key, make_payload(config), check)


def generate(profile_id, version, prompt, parts, *, max_tokens, temperature=None, cancel=None):
    return _run(profile_id, version, 'agent', cancel,
                lambda config: _agent_request(config, prompt, parts, max_tokens, temperature))


def speak(profile_id, version, text, *, voice, instructions='', speed=1.0, cancel=None):
    return _run(profile_id, version, 'speech', cancel,
                lambda config: _speech_request(config, text, voice, instructions, speed))


def _probe(body, reach_only):
    ident, version = body.get('id'), body.get('version')

    def check():
        with _lock:
            if _get(ident, version).state != 'checking':
                raise ValueError(_STALE)

    with _lock:
        conn = _get(ident, version)
        config = conn.settings
        if conn.state == 'checking':
            raise ValueError('A connection check is already running.')
        if reach_only and config['format'] == 'realtime':
            raise ValueError('Realtime requires an authenticated connection test.')
        if not reach_only and body.get('consent') is not True:
            raise ValueError('Confirm the billable connection test first.')
        conn.state, conn.error = 'checking', ''
    try:
        key, payload = '', None
        if not reach_only:
            if not config['anonymous']:
                key = _key(_credential('read', conn.target()) if conn.ref else conn.key)
            sample = _TESTS[config['purpose']]
            if config['purpose'] == 'agent':
                payload = _agent_request(config, sample['text'], [], sample['max_tokens'], None)
            else:
                payload = _speech_request(config, sample['text'], config['probe_voice'], '', 1.0)
        _request(config, key, payload, check)
    except ValueError as exc:
        with _lock:
            check()
            conn.state, conn.error, conn.version = 'failed', str(exc), _token()
        raise
    with _lock:
        check()
        if not reach_only:
            conn.key = key
        conn.state, conn.version = ('reachable' if reach_only else 'verified'), _token()
        return conn.summary()


def dispatch(action, body):
    if action == 'list':
        return {'profiles': profiles(), 'models': _MODELS, 'can_remember': os.name == 'nt'}
    if action == 'resolve':
        return {'profile': _resolve(body)}
    if action in ('connect', 'reach'):
        return {'profile': _probe(body, action == 'reach')}
    with _lock:
        if action == 'save':
            return {'profile': _save(body)}
        ident = body.get('id')
        conn = _get(ident, body.get('version'))
        if action in ('delete', 'forget'):
            if conn.ref:
                _credential('delete', conn.target())
            conn.ref, conn.key = '', ''
            conn.state, conn.error, conn.version = 'disconnected', '', _token()
            _persist(ident, None if action == 'delete' else conn)
            if action == 'delete':
                return {'deleted': True}
        elif action in ('cancel', 'disconnect'):
            conn.state, conn.error, conn.version = 'disconnected', '', _token()
            if conn.ref:
                conn.key = ''
        else:
            raise ValueError('Unknown connection action.')
        return {'profile': conn.summary()}

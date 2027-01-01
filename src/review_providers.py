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
from xml.sax.saxutils import escape as xml_escape

from review_store import ROOT, digest, read_json, write_json


_OPENAI = 'https://api.openai.com'
_GOOGLE = 'https://generativelanguage.googleapis.com'
_RT = 'wss://api.openai.com/v1/realtime?model='
_GOOGLE_FORMATS = ('interactions', 'generateContent')
_ROUTES = {'chat': 'chat/completions', 'responses': 'responses', 'messages': 'messages',
           'interactions': 'interactions', 'generateContent': 'models/{model}:generateContent',
           'speech': 'audio/speech'}
_FORMATS = {
    'auto': 'Auto',
    'responses': 'Responses',
    'chat': 'Chat Completions',
    'messages': 'Anthropic Messages',
    'interactions': 'Interactions',
    'generateContent': 'generateContent',
    'speech': 'Audio Speech',
    'realtime': 'Realtime',
    'elevenlabs': 'ElevenLabs TTS',
    'cartesia': 'Cartesia Sonic',
    'deepgram': 'Deepgram Aura',
    'fishaudio': 'Fish Audio TTS',
    'google_tts': 'Google Cloud TTS',
    'azure_ssml': 'Azure Speech SSML',
}
_OPENAI_SPEECH_HTTP = ('gpt-4o-mini-tts', 'tts-1', 'tts-1-hd')
_OPENAI_SPEECH_RT = ('gpt-realtime-2.1-mini', 'gpt-realtime-2.1')
_VOICES = {
    'openai': 'marin cedar alloy ash ballad coral echo fable nova onyx sage shimmer verse'.split(),
    'google': ('Kore Zephyr Puck Charon Fenrir Leda Orus Aoede Callirrhoe Autonoe Enceladus '
               'Iapetus Umbriel Algieba Despina Erinome Algenib Rasalgethi Laomedeia Achernar '
               'Alnilam Schedar Gacrux Pulcherrima Achird Zubenelgenubi Vindemiatrix Sadachbia '
               'Sadaltager Sulafat').split(),
    'elevenlabs': ['21m00Tcm4TlvDq8ikWAM', 'EXAVITQu4vr4xnSDxMaL', 'ErXwobaYiN019PkySvjV',
                   'pNInz6obpgDQGcFmaJgB', 'TxGEqnHWrfWFTfGW9XjX', 'VR6AewLTigWG4xSOukaG'],
    'cartesia': ['a0e99841-438c-4a64-b679-ae501e7d6091', '79a125e8-cd45-4c13-8a67-188112f4dd22',
                 'f114a467-c40a-4db8-964d-aaba89cd08fa', '00a77add-48d5-4ef6-8157-71e5437b282d'],
    'deepgram': ['aura-2-thalia-en', 'aura-2-apollo-en', 'aura-asteria-en',
                 'aura-orion-en', 'aura-luna-en', 'aura-arcas-en'],
    'fishaudio': ['7f92f8afb8ec43bf81429cc1c9199cb1', '802e3bc2b27e49c2995d23ef70e6ac89'],
    'google_tts': ['en-US-Neural2-D', 'en-US-Neural2-F', 'en-US-Chirp3-HD-Charon', 'en-US-Chirp3-HD-Kore',
                   'en-US-Studio-O', 'en-US-Studio-Q', 'en-GB-Neural2-B', 'en-GB-Neural2-A'],
    'azure_speech': ['en-US-AriaNeural', 'en-US-GuyNeural', 'en-US-JennyNeural', 'en-US-DavisNeural',
                     'en-US-AndrewMultilingualNeural', 'en-GB-SoniaNeural', 'en-GB-RyanNeural'],
    'kokoro_api': ['af_heart', 'af_bella', 'af_nicole', 'af_sarah', 'am_adam', 'am_michael', 'bf_emma', 'bm_george'],
}
_VOICE_LABELS = {
    'elevenlabs': {'21m00Tcm4TlvDq8ikWAM': 'Rachel', 'EXAVITQu4vr4xnSDxMaL': 'Sarah',
                   'ErXwobaYiN019PkySvjV': 'Antoni', 'pNInz6obpgDQGcFmaJgB': 'Adam',
                   'TxGEqnHWrfWFTfGW9XjX': 'Josh', 'VR6AewLTigWG4xSOukaG': 'Arnold'},
    'cartesia': {'a0e99841-438c-4a64-b679-ae501e7d6091': 'Barbershop Man',
                 '79a125e8-cd45-4c13-8a67-188112f4dd22': 'British Lady',
                 'f114a467-c40a-4db8-964d-aaba89cd08fa': 'Reading Man',
                 '00a77add-48d5-4ef6-8157-71e5437b282d': 'Calm Lady'},
    'fishaudio': {'7f92f8afb8ec43bf81429cc1c9199cb1': 'Energetic Male',
                  '802e3bc2b27e49c2995d23ef70e6ac89': 'Narrative Female'},
}
_PRESETS = {
    'agent': {
        'openai': dict(label='OpenAI',
                       models=['gpt-6.3-astra', 'gpt-5.4-mini', 'gpt-5.2-pro', 'gpt-4o', 'gpt-4o-mini', 'o3-mini']),
        'anthropic': dict(label='Anthropic', format='messages',
                          destination='https://api.anthropic.com/v1/messages',
                          models=['claude-sonnet-4-5', 'claude-3-7-sonnet-latest', 'claude-3-5-haiku-latest'],
                          media=['image'], controls=['temperature']),
        'google': dict(label='Google Gemini',
                       models=['gemini-3.8-flash', 'gemini-helium', 'gemini-3.5-flash-lite',
                               'gemini-2.5-flash', 'gemini-2.5-pro']),
        'openrouter': dict(label='OpenRouter', format='chat',
                           destination='https://openrouter.ai/api/v1/chat/completions',
                           models=['anthropic/claude-sonnet-4-5', 'openai/gpt-4o-mini',
                                   'google/gemini-2.5-flash', 'meta-llama/llama-3.3-70b-instruct'],
                           media=['image'], controls=['temperature']),
        'groq': dict(label='Groq', format='chat',
                     destination='https://api.groq.com/openai/v1/chat/completions',
                     models=['llama-3.3-70b-versatile', 'llama-3.1-8b-instant', 'qwen-qwq-32b'],
                     media=['image'], controls=['temperature']),
        'deepseek': dict(label='DeepSeek', format='chat',
                         destination='https://api.deepseek.com/v1/chat/completions',
                         models=['deepseek-chat', 'deepseek-reasoner'],
                         media=[], controls=['temperature']),
        'xai': dict(label='xAI', format='chat',
                    destination='https://api.x.ai/v1/chat/completions',
                    models=['grok-3', 'grok-3-mini', 'grok-2-vision-1212'],
                    media=['image'], controls=['temperature']),
        'mistral': dict(label='Mistral', format='chat',
                        destination='https://api.mistral.ai/v1/chat/completions',
                        models=['mistral-large-latest', 'mistral-small-latest', 'pixtral-large-latest'],
                        media=['image'], controls=['temperature']),
        'together': dict(label='Together AI', format='chat',
                         destination='https://api.together.xyz/v1/chat/completions',
                         models=['meta-llama/Llama-3.3-70B-Instruct-Turbo', 'Qwen/Qwen2.5-72B-Instruct-Turbo'],
                         media=['image'], controls=['temperature']),
        'fireworks': dict(label='Fireworks AI', format='chat',
                          destination='https://api.fireworks.ai/inference/v1/chat/completions',
                          models=['accounts/fireworks/models/llama-v3p3-70b-instruct',
                                  'accounts/fireworks/models/deepseek-v3'],
                          media=['image'], controls=['temperature']),
        'perplexity': dict(label='Perplexity', format='chat',
                           destination='https://api.perplexity.ai/chat/completions',
                           models=['sonar', 'sonar-pro', 'sonar-reasoning-pro'],
                           media=[], controls=['temperature']),
        'ollama': dict(label='Ollama (local)', format='chat',
                       editable_base=True, default_base='http://127.0.0.1:11434/v1',
                       default_local=True, default_anonymous=True,
                       models=['llama3.2', 'qwen2.5', 'mistral', 'gemma3'],
                       media=['image'], controls=['temperature']),
        'lmstudio': dict(label='LM Studio (local)', format='chat',
                         editable_base=True, default_base='http://127.0.0.1:1234/v1',
                         default_local=True, default_anonymous=True,
                         models=['local-model'],
                         media=['image'], controls=['temperature']),
        'custom': dict(label='Custom', editable_base=True, models=[]),
    },
    'speech': {
        'openai': dict(label='OpenAI', models=[*_OPENAI_SPEECH_RT, *_OPENAI_SPEECH_HTTP],
                       voices=_VOICES['openai']),
        'google': dict(label='Google Gemini', models=['gemini-3.8-flash-tts', 'gemini-3.8-flash-lite-tts'],
                       voices=_VOICES['google']),
        'elevenlabs': dict(label='ElevenLabs', format='elevenlabs',
                           destination='https://api.elevenlabs.io/v1/text-to-speech/{voice}?output_format=pcm_24000',
                           models=['eleven_v4', 'eleven_multilingual_v2', 'eleven_turbo_v2_5', 'eleven_flash_v2_5'],
                           voices=_VOICES['elevenlabs'], voice_labels=_VOICE_LABELS['elevenlabs'],
                           custom_voice=True, controls=['speed']),
        'cartesia': dict(label='Cartesia', format='cartesia',
                         destination='https://api.cartesia.ai/tts/bytes',
                         models=['sonic-2', 'sonic-english'],
                         voices=_VOICES['cartesia'], voice_labels=_VOICE_LABELS['cartesia'],
                         custom_voice=True, controls=[]),
        'deepgram': dict(label='Deepgram Aura', format='deepgram',
                         destination='https://api.deepgram.com/v1/speak?model={voice}&encoding=linear16&container=wav&sample_rate=24000',
                         models=['aura-2', 'aura-1'],
                         voices=_VOICES['deepgram'], custom_voice=True, controls=[]),
        'fishaudio': dict(label='Fish Audio', format='fishaudio',
                          destination='https://api.fish.audio/v1/tts',
                          models=['speech-1.6', 'speech-1.5'],
                          voices=_VOICES['fishaudio'], voice_labels=_VOICE_LABELS['fishaudio'],
                          custom_voice=True, controls=[]),
        'google_tts': dict(label='Google Cloud TTS', format='google_tts',
                           destination='https://texttospeech.googleapis.com/v1/text:synthesize',
                           models=['neural2', 'chirp3-hd', 'studio', 'wavenet', 'standard'],
                           voices=_VOICES['google_tts'], custom_voice=True, controls=['speed']),
        'azure_speech': dict(label='Azure Speech', format='azure_ssml',
                             editable_base=True, default_base='https://eastus.tts.speech.microsoft.com',
                             models=['neural'],
                             voices=_VOICES['azure_speech'], custom_voice=True, controls=['speed']),
        'kokoro_api': dict(label='Kokoro / Local OpenAI TTS', format='speech',
                           editable_base=True, default_base='http://127.0.0.1:8880/v1',
                           default_local=True, default_anonymous=True,
                           models=['kokoro', 'tts-1', 'chatterbox', 'xtts'],
                           voices=_VOICES['kokoro_api'], custom_voice=True, controls=['speed']),
        'custom': dict(label='Custom', editable_base=True, custom_voice=True, models=[], voices=[]),
    },
}
_MODELS = {
    purpose: {name: list(spec['models']) for name, spec in group.items() if spec['models']}
    for purpose, group in _PRESETS.items()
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
_NO_MODEL_POLL = {'perplexity', 'cartesia', 'deepgram', 'fishaudio', 'google_tts', 'azure_speech'}


def _public_catalog():
    result = {'formats': dict(_FORMATS)}
    for purpose, group in _PRESETS.items():
        entries = []
        for ident, spec in group.items():
            entry = {
                'id': ident,
                'label': spec['label'],
                'models': list(spec['models']),
                'editable_base': bool(spec.get('editable_base')),
                'default_base': spec.get('default_base', ''),
                'default_local': bool(spec.get('default_local')),
                'default_anonymous': bool(spec.get('default_anonymous')),
                'supports_model_poll': ident not in _NO_MODEL_POLL,
            }
            if purpose == 'speech':
                entry['voices'] = list(spec.get('voices', ()))
                entry['custom_voice'] = bool(spec.get('custom_voice'))
                if spec.get('voice_labels'):
                    entry['voice_labels'] = dict(spec['voice_labels'])
            entries.append(entry)
        result[purpose] = entries
    return result


def _field(body, name, limit=128):
    value = body.get(name, '')
    if not isinstance(value, str) or not value.isprintable() or len(value) > limit:
        raise ValueError('Check the profile fields for invalid characters or excessive length.')
    return value.strip()


def _voice_token(voice):
    if not isinstance(voice, str) or not re.fullmatch(r'[A-Za-z0-9._-]+', voice) or '..' in voice or len(voice) > 128:
        raise ValueError('Choose a valid voice ID without spaces or URL characters.')
    return voice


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
    spec = _PRESETS[purpose][provider]
    if purpose == 'speech':
        if provider == 'openai':
            if model in _OPENAI_SPEECH_RT:
                return ['realtime']
            if model in _OPENAI_SPEECH_HTTP:
                return ['speech']
            raise ValueError('Choose a supported speech model, not a chat or transcription model.')
        if provider == 'google':
            if model not in spec['models']:
                raise ValueError('Choose a supported speech model, not a chat or transcription model.')
            return ['interactions']
        if provider != 'custom':
            return [spec['format']]
        choices = ['speech']
    elif provider == 'custom':
        choices = {'auto': ['chat'], 'openai': ['chat', 'responses'],
                   'google': list(_GOOGLE_FORMATS), 'anthropic': ['messages']}[service]
    elif provider == 'google':
        if not model.startswith(('gemini-', 'gemma-')) or any(
                tag in model for tag in ('tts', 'image', 'transcribe', 'live', 'embedding', 'omni', 'banana')):
            raise ValueError('Choose a Gemini text generation model for the Agent.')
        if model.startswith(('gemini-1.', 'gemini-2.0')):
            return ['generateContent']
        return list(_GOOGLE_FORMATS)
    elif provider == 'openai':
        if not model.startswith(('gpt-', 'o1', 'o3', 'o4', 'chatgpt-', 'codex-', 'ft:')) or any(
                tag in model for tag in ('tts', 'realtime', 'transcribe', 'image', 'gpt-live')):
            raise ValueError('Choose an OpenAI text generation model for the Agent.')
        if model.startswith(('gpt-audio', 'gpt-3.5-', 'chatgpt-')) or 'audio-preview' in model or 'search-preview' in model:
            return ['chat']
        if any(tag in model for tag in ('-pro', 'codex', 'deep-research')):
            return ['responses']
        return ['responses', 'chat']
    elif provider == 'anthropic':
        if not model.startswith('claude-'):
            raise ValueError('Choose a Claude text generation model for the Agent.')
        return ['messages']
    else:
        return [spec['format']]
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
    if purpose not in _PRESETS or provider not in _PRESETS[purpose]:
        raise ValueError('Select a provider and purpose.')
    spec = _PRESETS[purpose][provider]
    custom = provider == 'custom'
    editable = bool(spec.get('editable_base'))
    speech = purpose == 'speech'
    model = _field(body, 'model', 160)
    if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.:/-]*', model) or '..' in model:
        raise ValueError('Enter a valid model ID.')
    local = editable and (body['local'] is True if 'local' in body else bool(spec.get('default_local')))
    raw_base = _field(body, 'base', 512) if editable else ''
    if editable and not raw_base and spec.get('default_base'):
        raw_base = spec['default_base']
    base = _custom_base(raw_base, local) if editable else ''
    anonymous = editable and (body['anonymous'] is True if 'anonymous' in body else bool(spec.get('default_anonymous')))
    service = _field(body, 'compatibility') if custom and not speech else ''
    service = service or 'auto'
    if service not in ('openai', 'google', 'anthropic', 'auto'):
        raise ValueError('Choose a compatible service.')
    choices = _formats(provider, purpose, model, base, service)
    override = _field(body, 'override') or 'auto'
    fmt = choices[0] if override == 'auto' else override
    if fmt not in choices:
        raise ValueError('Format conflicts with this model, provider or route. Choose Auto.')
    google = fmt in _GOOGLE_FORMATS
    if google and not re.fullmatch(r'[a-zA-Z0-9._-]+', model):
        raise ValueError('Use the Google model ID without a path or prefix.')
    if fmt == 'realtime':
        destination = _RT + model
    elif spec.get('destination'):
        destination = spec['destination']
    elif fmt == 'azure_ssml':
        destination = base if base.endswith('/cognitiveservices/v1') else base + '/cognitiveservices/v1'
    else:
        destination = base or (_GOOGLE if google else _OPENAI)
        if not _full_route(destination, model):
            if not re.search(r'/v\d+(?:alpha|beta)?\Z', destination):
                destination += '/v1beta' if google else '/v1'
            destination += '/' + _ROUTES[fmt].format(model=model)
    media, controls, voices, voice_labels, probe_voice, custom_voice = [], [], [], {}, '', False
    if speech:
        if custom:
            controls = _subset(body, 'controls', ('speed', 'instructions'))
            probe_voice = _field(body, 'probe_voice') or 'alloy'
            custom_voice = True
        elif provider == 'openai':
            voices = list(spec['voices'])
            if fmt == 'realtime':
                controls, probe_voice = ['instructions'], voices[0]
            else:
                controls = ['instructions', 'speed'] if model == 'gpt-4o-mini-tts' else ['speed']
                probe_voice = 'alloy'
        elif provider == 'google':
            voices, controls = list(spec['voices']), ['instructions']
            probe_voice = voices[0]
        else:
            voices = list(spec.get('voices', ()))
            voice_labels = dict(spec.get('voice_labels', {}))
            controls = list(spec.get('controls', ()))
            if provider == 'elevenlabs' and model in ('eleven_v4', 'eleven_v4_turbo'):
                controls = []
            custom_voice = bool(spec.get('custom_voice'))
            probe_voice = _field(body, 'probe_voice') or (voices[0] if voices else 'alloy')
        if '{voice}' in destination:
            _voice_token(probe_voice)
    elif custom:
        allowed_media = _MEDIA if google else (('image',) if fmt == 'messages' else ('image', 'audio'))
        media = _subset(body, 'media', allowed_media)
        controls = _subset(body, 'controls', ('temperature',))
    elif google:
        media = list(_MEDIA) if model.startswith('gemini-') else ['image']
        if model.startswith(('gemini-1.', 'gemini-2.')):
            controls = ['temperature']
    elif provider == 'openai':
        if model.startswith('gpt-audio') or 'audio-preview' in model:
            media = ['audio']
        elif model.startswith(('gpt-4o', 'gpt-4.', 'gpt-5', 'gpt-6', 'o3', 'o4')) and not model.startswith('o3-mini'):
            media = ['image']
            if fmt == 'responses' and model.startswith('gpt-6.3-astra'):
                media.append('audio')
        if model.startswith(('gpt-3.5-', 'gpt-4')) and 'search' not in model:
            controls = ['temperature']
    else:
        media = list(spec.get('media', ()))
        controls = list(spec.get('controls', ()))
    return dict(purpose=purpose, provider=provider, model=model, base=base, local=local,
                anonymous=anonymous, compatibility=service, override=override, choices=choices,
                format=fmt, destination=destination, media=media, controls=controls,
                voices=voices, voice_labels=voice_labels, custom_voice=custom_voice,
                probe_voice=probe_voice, speech_prefix=_RECITE if fmt == 'realtime' else '')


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


def _http_headers(config, key, head):
    fmt = config['format']
    headers = {'Content-Type': 'application/ssml+xml' if fmt == 'azure_ssml' else 'application/json'}
    if not head:
        if fmt == 'messages':
            headers['anthropic-version'] = '2023-06-01'
        elif fmt == 'cartesia':
            headers['Cartesia-Version'] = '2024-06-10'
        elif fmt == 'fishaudio' and config.get('model'):
            headers['model'] = config['model']
        elif fmt == 'azure_ssml':
            headers['X-Microsoft-OutputFormat'] = 'riff-24khz-16bit-mono-pcm'
            headers['User-Agent'] = 'MothMan-Cafe'
        elif config['provider'] == 'google' and fmt == 'interactions' and config['purpose'] == 'agent':
            headers['Api-Revision'] = '2026-05-20'
    if not head and key:
        if fmt in _GOOGLE_FORMATS or fmt == 'google_tts':
            headers['x-goog-api-key'] = key
        elif fmt == 'messages':
            headers['x-api-key'] = key
        elif fmt == 'elevenlabs':
            headers['xi-api-key'] = key
        elif fmt == 'cartesia':
            headers['X-API-Key'] = key
        elif fmt == 'deepgram':
            headers['Authorization'] = 'Token ' + key
        elif fmt == 'azure_ssml':
            headers['Ocp-Apim-Subscription-Key'] = key
        else:
            headers['Authorization'] = 'Bearer ' + key
    return headers


def _http(config, key, payload, check, method=None):
    destination = config['destination']
    if key and key in destination:
        raise ValueError('Remove credentials from profile fields and URLs.')
    url = urlsplit(destination)
    verb = method or ('HEAD' if payload is None else 'POST')
    head = verb == 'HEAD'
    headers = _http_headers(config, key, head)
    if verb == 'GET':
        headers.pop('Content-Type', None)
        body = None
    elif head:
        body = None
    elif isinstance(payload, str):
        body = payload.encode('utf-8')
    else:
        body = json.dumps(payload, separators=(',', ':'), allow_nan=False).encode()
    target = url.path + (f'?{url.query}' if url.query else '')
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
        conn.request(verb, target, body, headers)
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
            code = error.get('code') or error.get('type')
            if code in ('rate_limit_exceeded', 'insufficient_quota', 'rate_limit_error', 429):
                raise ValueError(_http_error(429))
            if code in ('invalid_api_key', 'authentication_error', 401, 403):
                raise ValueError(_http_error(401))
            if code in ('model_not_found', 'not_found_error', 400, 404):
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
        elif fmt == 'messages':
            block = {'type': 'image', 'source': {'type': 'base64', 'media_type': mime, 'data': encoded}}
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
    if fmt == 'messages':
        return dict(options, model=model, max_tokens=max_tokens, messages=messages)
    if config['provider'] == 'openai':
        return dict(options, model=model, messages=messages, max_completion_tokens=max_tokens, store=False)
    if config['provider'] == 'custom' and config['compatibility'] == 'openai':
        options['store'] = False
    return dict(options, model=model, messages=messages, max_tokens=max_tokens)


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
        elif fmt == 'messages':
            if reply.get('stop_reason') != 'end_turn':
                raise ValueError(_BAD_REPLY)
            text = ''.join(b['text'] for b in reply['content'] if b['type'] == 'text')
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


def _bcp47(voice):
    match = re.match(r'^([a-z]{2,3}-[A-Z]{2})(?:-|$)', voice)
    return match.group(1) if match else 'en-US'


def _speech_request(config, text, voice, instructions, speed):
    if not isinstance(text, str) or not text.strip() or not isinstance(instructions, str):
        raise ValueError('Provide spoken text separately from performance instructions.')
    if (not isinstance(voice, str) or not voice.strip() or len(voice) > 128
            or (config['voices'] and not config.get('custom_voice') and voice not in config['voices'])):
        raise ValueError('Choose a supported voice for this model.')
    if '{voice}' in config['destination']:
        _voice_token(voice)
    if instructions and 'instructions' not in config['controls']:
        raise ValueError('This model does not accept performance instructions.')
    if type(speed) not in (float, int) or not 0.25 <= speed <= 4 or (speed != 1 and 'speed' not in config['controls']):
        raise ValueError('This model does not support the selected speed.')
    fmt = config['format']
    if fmt == 'interactions':
        block = {'type': 'text', 'text': text}
        if instructions:
            block['annotations'] = [{'type': 'speech_metadata', 'style': instructions}]
        return dict(model=config['model'], input=[{'type': 'user_input', 'content': [block]}], store=False,
                    response_format={'type': 'audio', 'mime_type': 'audio/wav'},
                    generation_config={'speech_config': [{'voice': voice}]})
    if fmt == 'realtime':
        message = {'type': 'message', 'role': 'user', 'content': [{'type': 'input_text', 'text': text}]}
        output = {'voice': voice, 'format': {'type': 'audio/pcm', 'rate': 24000}}
        return {'type': 'response.create', 'response': {'conversation': 'none', 'input': [message],
                'instructions': config['speech_prefix'] + instructions, 'audio': {'output': output}, 'output_modalities': ['audio']}}
    if fmt == 'elevenlabs':
        settings = {'stability': 0.5, 'similarity_boost': 0.75}
        if speed != 1 and config['model'] not in ('eleven_v4', 'eleven_v4_turbo'):
            settings['speed'] = speed
        return {'text': text, 'model_id': config['model'], 'voice_settings': settings}
    if fmt == 'cartesia':
        return {'model_id': config['model'], 'transcript': text,
                'voice': {'mode': 'id', 'id': voice},
                'output_format': {'container': 'wav', 'encoding': 'pcm_s16le', 'sample_rate': 24000}}
    if fmt == 'deepgram':
        return {'text': text}
    if fmt == 'fishaudio':
        return {'text': text, 'reference_id': voice, 'format': 'wav'}
    if fmt == 'google_tts':
        return {'input': {'text': text},
                'voice': {'languageCode': _bcp47(voice), 'name': voice},
                'audioConfig': {'audioEncoding': 'LINEAR16', 'speakingRate': speed}}
    if fmt == 'azure_ssml':
        lang = _bcp47(voice)
        esc_voice = xml_escape(voice, {"'": '&apos;', '"': '&quot;'})
        esc_text = xml_escape(text)
        inner = f'<prosody rate="{(speed - 1) * 100:+.0f}%">{esc_text}</prosody>' if speed != 1 else esc_text
        return f"<speak version='1.0' xml:lang='{lang}'><voice name='{esc_voice}'>{inner}</voice></speak>"
    req = dict(model=config['model'], input=text, voice=voice, response_format='wav')
    if instructions:
        req['instructions'] = instructions
    if speed != 1:
        req['speed'] = speed
    return req


def _pcm_to_wav(pcm, rate=24000):
    if not pcm or len(pcm) > _MAX_AUDIO or len(pcm) % 2:
        raise ValueError(_BAD_AUDIO)
    out = io.BytesIO()
    with wave.open(out, 'wb') as wav:
        wav.setparams((1, 2, rate, 0, 'NONE', 'not compressed'))
        wav.writeframes(pcm)
    return out.getvalue()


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
                        if event['response']['status'] != 'completed':
                            raise ValueError(_BAD_AUDIO)
                        return _pcm_to_wav(pcm)
    except InvalidStatus as exc:
        raise ValueError(_http_error(exc.response.status_code)) from None
    except (KeyError, TypeError, WebSocketException):
        raise ValueError(_BAD_AUDIO) from None


def _bind_destination(config, voice=''):
    destination = config['destination']
    if '{voice}' not in destination:
        return config
    token = _voice_token(voice or config['probe_voice'])
    return {**config, 'destination': destination.replace('{voice}', token)}


def _request(config, key, payload, check, voice=''):
    check()
    target_config = _bind_destination(config, voice)
    fmt = target_config['format']
    try:
        if fmt == 'realtime':
            result = _realtime(target_config, key, payload, check)
        else:
            data = _http(target_config, key, payload, check)
            if payload is None:
                result = None
            elif target_config['purpose'] == 'agent':
                result = _agent_response(fmt, _json(data), key)
            elif fmt in ('speech', 'cartesia', 'deepgram', 'fishaudio', 'azure_ssml'):
                result = _wav(data)
            elif fmt == 'elevenlabs':
                result = _wav(data) if bytes(data[:4]) == b'RIFF' else _wav(_pcm_to_wav(data, 24000))
            elif fmt == 'google_tts':
                try:
                    result = _wav(base64.b64decode(_json(data)['audioContent'], validate=True))
                except (KeyError, TypeError, ValueError):
                    raise ValueError(_BAD_AUDIO) from None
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


def _run(profile_id, version, purpose, cancel, make_payload, voice=''):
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
    return _request(config, key, make_payload(config), check, voice=voice)


def generate(profile_id, version, prompt, parts, *, max_tokens, temperature=None, cancel=None):
    return _run(profile_id, version, 'agent', cancel,
                lambda config: _agent_request(config, prompt, parts, max_tokens, temperature))


def speak(profile_id, version, text, *, voice, instructions='', speed=1.0, cancel=None):
    return _run(profile_id, version, 'speech', cancel,
                lambda config: _speech_request(config, text, voice, instructions, speed), voice=voice)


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
        _request(config, key, payload, check, voice=config.get('probe_voice', ''))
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



def _models_destination(config):
    provider = config['provider']
    if provider in _NO_MODEL_POLL:
        return None
    if provider == 'openai':
        return _OPENAI + '/v1/models'
    if provider == 'anthropic':
        return 'https://api.anthropic.com/v1/models'
    if provider == 'google':
        return _GOOGLE + '/v1beta/models'
    if provider == 'elevenlabs':
        return 'https://api.elevenlabs.io/v1/models'
    dest = config['destination'].split('?', 1)[0].rstrip('/')
    if config['format'] == 'generateContent':
        dest = re.sub(r'/models/[^/]+:generateContent\Z', '', dest)
    else:
        for suffix in ('/chat/completions', '/responses', '/messages', '/audio/speech', '/interactions'):
            if dest.endswith(suffix):
                dest = dest[:-len(suffix)]
                break
    return dest + '/models'


def _parse_models_payload(raw, config):
    try:
        value = json.loads(raw)
    except (ValueError, UnicodeError, RecursionError):
        raise ValueError('Invalid model list response from endpoint.') from None
    if isinstance(value, dict) and value.get('error'):
        _json(raw)
    if isinstance(value, list):
        entries = value
    elif isinstance(value, dict):
        entries = value.get('data') if isinstance(value.get('data'), list) else (
            value.get('models') if isinstance(value.get('models'), list) else None
        )
    else:
        entries = None
    if entries is None:
        raise ValueError('Endpoint did not return a recognized model list.')
    provider, purpose = config['provider'], config['purpose']
    seen = set()
    items = []
    for entry in entries:
        if isinstance(entry, str):
            raw_id, label, owner = entry, '', ''
        elif isinstance(entry, dict):
            raw_id = entry.get('id') or entry.get('model_id') or entry.get('name') or entry.get('model') or ''
            label = entry.get('display_name') or entry.get('displayName') or entry.get('name') or ''
            owner = entry.get('owned_by') or entry.get('owner') or ''
        else:
            continue
        if not isinstance(raw_id, str):
            continue
        mid = raw_id.strip()
        if mid.startswith('models/'):
            mid = mid[7:]
        if not mid or mid in seen or len(mid) > 160 or '..' in mid or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.:/-]*', mid):
            continue
        if provider in ('openai', 'google'):
            try:
                _formats(provider, purpose, mid, '', 'auto')
            except ValueError:
                continue
        seen.add(mid)
        clean_label = label.strip() if isinstance(label, str) and label.strip() and label.strip() != mid and label.strip() != raw_id else ''
        clean_owner = owner.strip() if isinstance(owner, str) and owner.strip() else ''
        items.append({'id': mid, 'label': clean_label, 'owner': clean_owner, 'source': 'endpoint'})
    items.sort(key=lambda item: item['id'].lower())
    return items


def _discover_models(body):
    purpose, provider = _field(body, 'purpose'), _field(body, 'provider')
    if purpose not in _PRESETS or provider not in _PRESETS[purpose]:
        raise ValueError('Select a provider and purpose.')
    spec = _PRESETS[purpose][provider]
    presets = list(spec.get('models', ()))
    probe_body = dict(body)
    if not _field(probe_body, 'model', 160):
        probe_body['model'] = presets[0] if presets else ('gemini-2.5-flash' if provider == 'google' else 'gpt-4o-mini')
    config = _resolve(probe_body)
    models_url = _models_destination(config)
    if not models_url:
        return {
            'source': 'preset',
            'destination': '',
            'models': [{'id': m, 'label': '', 'owner': '', 'source': 'preset'} for m in presets],
            'presets': presets,
            'note': 'This provider has no live /models route. Showing curated presets.',
        }
    key = ''
    raw_key = body.get('key')
    if raw_key:
        key = _key(raw_key)
    elif not config['anonymous']:
        ident = body.get('id')
        if ident:
            with _lock:
                conn = _all().get(ident) if isinstance(ident, str) else None
                if conn and conn.settings['purpose'] == purpose and conn.settings['provider'] == provider:
                    saved_url = _models_destination(conn.settings)
                    if saved_url == models_url and bool(conn.settings.get('local')) == bool(config.get('local')):
                        key = conn.key
                        if not key and conn.ref:
                            key = _credential('read', conn.target())
        if not key:
            raise ValueError('Enter an API key or save this profile before polling the endpoint for models.')
    req_config = dict(config, destination=models_url)
    try:
        raw = _http(req_config, key, None, lambda: None, method='GET')
    except TimeoutError:
        raise ValueError(_http_error(408)) from None
    except OSError:
        raise ValueError('Could not reach the endpoint to list models. Check the server address and network.') from None
    if key and key.encode('utf-8') in raw:
        raise ValueError('Endpoint response echoed credentials and was discarded.')
    items = _parse_models_payload(raw, config)
    return {
        'source': 'endpoint',
        'destination': models_url,
        'models': items,
        'presets': presets,
        'note': f'Loaded {len(items)} model' + ('' if len(items) == 1 else 's') + ' from endpoint.' if items else 'Endpoint returned no compatible models for this purpose. Showing presets.',
    }


def dispatch(action, body):
    if action == 'list':
        return {'profiles': profiles(), 'models': _MODELS, 'catalog': _public_catalog(),
                'can_remember': os.name == 'nt'}
    if action == 'resolve':
        return {'profile': _resolve(body)}
    if action == 'models':
        return _discover_models(body)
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

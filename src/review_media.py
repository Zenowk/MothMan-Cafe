"""Private, immutable prompt inputs. Only freshly rendered derivatives leave the media store."""
from __future__ import annotations

import base64
import binascii
import hashlib
import math
import re
import secrets
import threading
import wave
from bisect import bisect_right
from contextlib import contextmanager
from fractions import Fraction
from functools import lru_cache
from io import BytesIO
from pathlib import Path

import av
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageOps

import stories
from review_store import ROOT, read_json, write_json

_UPLOAD = 32 * 1024**2
_MAX_CUT = 512 * 1024**2
_MAX_DURATION = 300
_MAX_FRAMES = 18000
_MIME = {'image': 'image/png', 'audio': 'audio/wav', 'video': 'video/mp4', 'text': 'text/plain'}
_EXT = {'image': 'png', 'audio': 'wav', 'video': 'mp4', 'text': 'txt'}
_TRACKS = {'tiktok': 'TikTok.mp4', 'scored': 'Scored.mp4'}
_STALE = 'Media changed or missing. Select the source again.'
_INVALID = 'Unsupported or damaged media. Try PNG, JPEG, WebP, WAV, MP3, MP4 or WebM.'
_DECODE = threading.BoundedSemaphore(2)


class _Invalid(ValueError):
    pass


def _require(ok, message=_INVALID):
    if not ok:
        raise _Invalid(message)


def _number(value):
    return type(value) in (int, float) and math.isfinite(value)


def _label(label):
    _require(isinstance(label, str) and 0 < len(label.strip()) <= 100 and label.isprintable()
             and '/' not in label and '\\' not in label, 'Use a short label without file paths.')
    return label.strip()


def _file_hash(path):
    _require(not path.is_symlink() and path.is_file() and path.stat().st_size <= _MAX_CUT, _STALE)
    with path.open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


def _cut(episode, track):
    _require(episode in stories.EPISODES and track in _TRACKS, 'Choose a registered review cut.')
    folder = stories.review_dir(episode)
    _require(not folder.is_symlink() and folder.parent == Path('review') and not folder.parent.is_symlink(), _STALE)
    path = folder / _TRACKS[track]
    if track == 'tiktok' and not path.exists() and not (folder / _TRACKS['scored']).exists():
        path = next((p for p in sorted(folder.glob('*.mp4')) if p.is_file()), path)
    _require(path.is_file() and not path.is_symlink(), _STALE)
    _require(path.stat().st_size <= _MAX_CUT, 'Choose a review cut under 512 MiB.')
    return path


def _directory(asset_id):
    _require(isinstance(asset_id, str) and re.fullmatch('[0-9a-f]{32}', asset_id), _STALE)
    folder = ROOT / 'media' / asset_id
    _require(not folder.is_symlink() and not folder.parent.is_symlink(), _STALE)
    return folder


def _record(asset_id):
    path = _directory(asset_id) / 'item.json'
    _require(not path.is_symlink(), _STALE)
    record = read_json(path, None)
    _require(record and record['item']['id'] == asset_id, _STALE)
    return record


def _save(episode, fields, *, files=None, source=None, marks=None):
    """Publish metadata last. Concurrent edits never replace an existing asset or overlay."""
    asset_id = secrets.token_hex(16)
    folder = _directory(asset_id)
    folder.mkdir(mode=0o700, exist_ok=False, parents=True)
    files = files or {}
    hashes = {}
    for variant, data in files.items():
        _require(len(data) <= 64 * 1024**2, 'Selection exceeds 64 MiB. Trim it or use a smaller source.')
        name = variant + '.' + _EXT[fields['kind']]
        (folder / name).write_bytes(data)
        hashes[variant] = hashlib.sha256(data).hexdigest()
    if marks is not None:
        write_json(folder / 'overlay.json', marks)
    item = {**fields, 'id': asset_id}
    if files:
        item['variant'] = 'annotated' if marks else 'original'
    write_json(folder / 'item.json', dict(episode=episode, item=item, hashes=hashes, source=source))
    return item


def _source(record):
    item = record['item']
    if item['track'] in _TRACKS:
        path = _cut(record['episode'], item['track'])
    elif record['source']:
        path = _directory(record['source']) / 'source'
    else:
        return None
    _require(_file_hash(path) == item['revision'], _STALE)
    return path


def _check(episode, item):
    _require(isinstance(item, dict), _STALE)
    record = _record(item.get('id'))
    _require(record['episode'] == episode, 'Use a selection from this episode.')
    expected = record['item']
    for key in ('kind', 'revision', 'start', 'end', 'track', 'timestamp', 'width', 'height', 'region'):
        _require(item.get(key) == expected.get(key) and not isinstance(item.get(key), bool), _STALE)
    if record['hashes']:
        _require(isinstance(item.get('variant'), str) and item['variant'] in record['hashes'], _STALE)
    else:
        _require('variant' not in item, _STALE)
    return record, _source(record)


def _variant(record, variant):
    _require(variant in ('original', 'annotated', 'mask') and variant in record['hashes'], _STALE)
    item = record['item']
    path = _directory(item['id']) / (variant + '.' + _EXT[item['kind']])
    _require(_file_hash(path) == record['hashes'][variant], _STALE)
    return path


def asset_path(asset_id, variant):
    """Only serve decoded, canonical files. Never expose source bytes or a supplied path."""
    record = _record(asset_id)
    _source(record)
    return _variant(record, variant)


def resolve(episode_id, item, include_bytes=False):
    record, source = _check(episode_id, item)
    kind = item['kind']
    meta = dict(record['item'], label=_label(item.get('label')), mime=_MIME.get(kind, ''), size=0)
    if kind == 'pin':
        meta['limit'] = _index(source, meta['revision'])['duration']
    data = None
    if record['hashes']:
        variant = item['variant']
        path = _variant(record, variant)
        meta.update(variant=variant, size=path.stat().st_size, sha256=record['hashes'][variant])
        if variant == 'original':
            meta.pop('region', None)
        if kind == 'text':
            meta['text'] = path.read_text(encoding='utf-8')
        elif include_bytes:
            data = path.read_bytes()
            _require(hashlib.sha256(data).hexdigest() == meta['sha256'], _STALE)
    return meta, data


def _dimensions(width, height):
    _require(0 < width <= 8192 and 0 < height <= 8192 and width * height <= 9_000_000,
             'Use an image or video up to 9 megapixels and 8192 pixels per side.')


def _png(image):
    data = BytesIO()
    image.save(data, format='PNG')
    return data.getvalue()


def _image(data):
    with Image.open(BytesIO(data), formats=['PNG', 'JPEG', 'WEBP']) as image:
        _dimensions(*image.size)
        _require(not getattr(image, 'is_animated', False), 'Choose a still image or upload a video.')
        result = ImageOps.exif_transpose(image).convert('RGBA')
        result.info.clear()
        return result


def _demuxer(head):
    # Never auto-probe playlists, concat scripts, image sequences or other indirect formats.
    if head[4:8] in (b'ftyp', b'moov', b'mdat', b'wide'):
        return 'mov'
    if head.startswith(b'\x1aE\xdf\xa3'):
        return 'matroska'
    if head[:4] == b'RIFF' and head[8:12] == b'WAVE':
        return 'wav'
    if head.startswith(b'fLaC'):
        return 'flac'
    if head.startswith(b'OggS'):
        return 'ogg'
    if head.startswith(b'ID3') or (len(head) >= 2 and head[0] == 255 and head[1] & 0xe0 == 0xe0):
        return 'mp3'
    raise _Invalid(_INVALID)


def _deny_io(*_):
    raise _Invalid('External media references are not allowed.')


@contextmanager
def _open(path):
    with path.open('rb') as stream:
        fmt = _demuxer(stream.read(12))
        stream.seek(0)
        opts = {'protocol_whitelist': 'none', 'max_streams': '8', 'max_pixels': '9000000'}
        if fmt == 'mov':
            opts.update(enable_drefs='0', use_absolute_path='0')
        with av.open(stream, format=fmt, container_options=opts, io_open=_deny_io) as src:
            _require(src.duration is None or src.duration <= (_MAX_DURATION + 1) * av.time_base,
                     'Use a source up to five minutes long.')
            video = [v for v in src.streams.video if not v.disposition & av.stream.Disposition.attached_pic]
            audio = src.streams.audio
            _require(len(video) <= 1 and len(audio) <= 1 and (video or audio),
                     'Use one video track and at most one audio track.')
            if video:
                _dimensions(video[0].width, video[0].height)
                video[0].thread_count = 2
                video[0].codec_context.options = {'max_pixels': '9000000'}
            if audio:
                _require(8000 <= audio[0].rate <= 96000 and 1 <= audio[0].channels <= 2,
                         'Use mono or stereo sound at 8 to 96 kHz.')
            yield src, video[0] if video else None, audio[0] if audio else None


def _pts(frame, src):
    _require(frame.pts is not None and frame.time_base, 'Media has no playback timestamps.')
    t = frame.pts * frame.time_base - Fraction(src.start_time or 0, av.time_base)
    _require(-1 <= t <= _MAX_DURATION, 'Use a source up to five minutes long.')
    return t


def _samples(converter, frame):
    # Only change the sample format. Keep the source rate and channel count, including for trims.
    converted, = converter.resample(frame)
    return converted.to_ndarray().reshape(-1, len(converted.layout.channels))


def _converter(audio):
    return av.AudioResampler(format='s16', layout=audio.layout, rate=audio.rate)


@lru_cache(maxsize=12)
def _index(path, revision):
    """Cache a decoded presentation index by content, not by a file's mutable name."""
    frames = []
    peaks = np.zeros(_MAX_DURATION * 100, dtype=np.float32)
    audio_end = video_end = 0
    samples = 0
    with _open(path) as (src, video, audio):
        converter = _converter(audio) if audio else None
        for frame in src.decode(*[s for s in (video, audio) if s]):
            t = _pts(frame, src)
            if isinstance(frame, av.VideoFrame):
                _require((frame.width, frame.height) == (video.width, video.height))
                _require(len(frames) < _MAX_FRAMES and (not frames or t > frames[-1]),
                         'Use a video with increasing timestamps and at most 18,000 frames.')
                frames.append(t)
                video_end = t + frame.duration * frame.time_base
            else:
                samples += frame.samples
                _require(samples <= audio.rate * (_MAX_DURATION + 1), 'Use audio up to five minutes long.')
                pcm = _samples(converter, frame)
                first = round(t * audio.rate)
                audio_end = max(audio_end, (first + len(pcm)) / audio.rate)
                # Split at absolute 10 ms boundaries, not decoder packet boundaries. This also
                # handles gaps, partial windows and non-integral samples/window (e.g. 22050 Hz).
                last = first + len(pcm)
                left, right = max(0, first), min(last, _MAX_DURATION * audio.rate)
                if left < right:
                    lo = left * 100 // audio.rate
                    hi = (right - 1) * 100 // audio.rate + 1
                    edges = (np.arange(lo, hi) * audio.rate + 99) // 100 - first
                    edges[0] = left - first
                    samples_flat = pcm[:right - first].reshape(-1)
                    edges *= pcm.shape[1]
                    top = np.maximum.reduceat(samples_flat, edges)
                    bottom = np.minimum.reduceat(samples_flat, edges).astype(np.float32)
                    np.maximum(peaks[lo:hi], np.maximum(top, -bottom), out=peaks[lo:hi])
        _require((not video or frames) and (not audio or samples))
        if video:
            if video_end == frames[-1]:
                video_end += frames[-1] - frames[-2] if len(frames) > 1 else Fraction(1, video.average_rate)
            duration = float(video_end)
        else:
            duration = audio_end
        _require(0 < duration <= _MAX_DURATION, 'Use a source up to five minutes long.')
        if audio:
            series = peaks[:math.ceil(duration * 100)]
            step = max(1, math.ceil(len(series) / 1600))
            wave_peaks = np.maximum.reduceat(series, np.arange(0, len(series), step)) / 32768
        return dict(revision=revision, duration=duration, frames=[float(t) for t in frames],
                    peakInterval=step / 100 if audio else None, peaks=wave_peaks.round(4).tolist() if audio else [],
                    width=video.width if video else None, height=video.height if video else None)


def _audio(path, start, end):
    with _open(path) as (src, _, audio):
        _require(audio, 'This source has no audio.')
        rate = audio.rate
        # Round one floating point ULP down so a decoded boundary at exactly n/rate
        # stays on sample n after a JSON number round-trip.
        first, limit = (math.ceil(math.nextafter(t * rate, -math.inf)) for t in (start, end))
        _require(first < limit, 'Select at least one audio sample.')
        pcm = np.zeros((limit - first, audio.channels), dtype=np.int16)
        converter = _converter(audio)
        found = False
        for frame in src.decode(audio):
            pos = round(_pts(frame, src) * rate)
            if pos >= limit:
                break
            chunk = _samples(converter, frame)
            a, b = max(first, pos), min(limit, pos + len(chunk))
            if a < b:
                pcm[a - first:b - first] = chunk[a - pos:b - pos]
                found = True
        _require(found, 'No sound samples in this selection.')
        return pcm, rate


def _wav(pcm, rate):
    data = BytesIO()
    with wave.open(data, 'wb') as out:
        out.setparams((pcm.shape[1], 2, rate, 0, 'NONE', 'not compressed'))
        out.writeframes(memoryview(pcm))
    return data.getvalue()


def _video_frames(src, video, start, end):
    _require(video, 'Choose a source with video.')
    origin = Fraction(src.start_time or 0, av.time_base)
    if start > 0:
        src.seek(math.floor((Fraction(str(start)) + origin) / video.time_base), stream=video, backward=True)
    for frame in src.decode(video):
        t = float(_pts(frame, src))
        if t >= end:
            return
        if t >= start:
            yield t, frame


def _still(path, index, start):
    pos = bisect_right(index['frames'], start) - 1
    _require(pos >= 0, 'No displayed frame at that time.')
    stamp = index['frames'][pos]
    with _open(path) as (src, video, _):
        for t, frame in _video_frames(src, video, stamp, index['duration']):
            _require(t == stamp, _STALE)
            image = frame.to_image()
            if frame.rotation:
                image = image.rotate(frame.rotation, expand=True)
            return image, t
    raise _Invalid(_STALE)


def _mp4(path, index, start, end):
    """Re-encode only selected pictures/samples. Never copy a GOP, file metadata or extra tracks."""
    sound = _audio(path, start, end) if index['peaks'] else None
    buf = BytesIO()
    clock = Fraction(1, 1_000_000)
    with _open(path) as (src, video, _), av.open(buf, 'w', format='mp4') as out:
        _require(video, 'Choose a source with video.')
        width, height = video.width, video.height
        _require(width % 2 == height % 2 == 0, 'Use even video dimensions for MP4 clips.')
        v = out.add_stream('libx264', rate=video.average_rate or video.guessed_rate)
        v.width, v.height, v.pix_fmt = width, height, 'yuv420p'
        v.codec_context.time_base = v.time_base = clock
        v.options = {'preset': 'veryfast', 'crf': '19', 'bf': '0', 'threads': '2'}
        if sound:
            pcm, rate = sound
            a = out.add_stream('aac', rate=rate)
            a.layout = 'mono' if pcm.shape[1] == 1 else 'stereo'
        last = None
        for stamp, frame in _video_frames(src, video, start, end):
            frame.pts = round((stamp - start) / clock)
            frame.time_base = clock
            frame.pict_type = av.video.frame.PictureType.NONE
            for packet in v.encode(frame):
                out.mux(packet)
            last = frame.pts
            _require(buf.tell() <= 64 * 1024**2, 'Trim the video to a smaller selection.')
        _require(last is not None, 'Select an interval containing at least one video frame.')
        for packet in v.encode():
            if packet.pts == last:
                packet.duration = max(1, round((end - start) / clock) - last)
            out.mux(packet)
        if sound:
            for i in range(0, len(pcm), 1024):
                block = pcm[i:i + 1024].reshape(1, -1)
                audio_frame = av.AudioFrame.from_ndarray(block, format='s16', layout=a.layout.name)
                audio_frame.pts, audio_frame.sample_rate, audio_frame.time_base = i, rate, Fraction(1, rate)
                out.mux(a.encode(audio_frame))
            out.mux(a.encode())
    return buf.getvalue()


def _select(episode, body):
    kinds, start, end = body.get('kinds'), body.get('start'), body.get('end')
    _require(isinstance(kinds, list) and 0 < len(kinds) <= 5 and
             all(k in ('range', 'pin', 'image', 'audio', 'video') for k in kinds) and len(set(kinds)) == len(kinds),
             'Choose each prompt input once.')
    source = None
    if 'item' in body:
        record, path = _check(episode, body['item'])
        item = record['item']
        track, revision = item['track'], item['revision']
        source = record['source']
        _require(path and item['kind'] in ('audio', 'video', 'range'), 'Choose a timed clip to trim.')
        low, high = item['start'], item['end']
        _require(item['kind'] != 'audio' or kinds == ['audio'], 'This selection is audio only.')
    else:
        track, revision = body.get('track'), body.get('revision')
        path = _cut(episode, track)
        _require(_file_hash(path) == revision, _STALE)
        low, high = 0, _MAX_DURATION
    index = _index(path, revision)
    high = min(high, index['duration'])
    _require(_number(start) and low <= start < high, 'Set In inside the source.')
    timed = any(k in ('range', 'audio', 'video') for k in kinds)
    _require((not timed and end is None) or (_number(end) and start < end <= high),
             'Set Out after In and within the source.')
    items = []
    for kind in kinds:
        fields = dict(kind=kind, revision=revision, start=start, track=track,
                      label={'image': 'Frame', 'range': 'Selection', 'audio': 'Sound excerpt',
                             'video': 'Video excerpt', 'pin': 'Timecode pin'}[kind])
        if kind != 'pin' and end is not None:
            fields['end'] = end
        data = None
        if kind == 'image':
            image, stamp = _still(path, index, start)
            fields.update(timestamp=stamp, width=image.width, height=image.height)
            data = _png(image)
        elif kind == 'audio':
            data = _wav(*_audio(path, start, end))
        elif kind == 'video':
            data = _mp4(path, index, start, end)
            fields.update(width=index['width'], height=index['height'])
        items.append(_save(episode, fields, source=source, files={'original': data} if data else None))
    _require(_file_hash(path) == revision, _STALE)
    return {'items': items}


def _upload(episode, body):
    encoded = body.get('data')
    _require(isinstance(encoded, str) and len(encoded) <= 4 * ((_UPLOAD + 2) // 3), 'Upload up to 32 MiB.')
    raw = base64.b64decode(encoded, validate=True)
    _require(0 < len(raw) <= _UPLOAD, 'Choose a nonempty file up to 32 MiB.')
    fields = dict(track='upload', label=_label(body.get('label', 'Reference')),
                  revision=hashlib.sha256(raw).hexdigest())
    source = None
    if body.get('kind') == 'text':
        _require(len(raw) <= 65536, 'Keep text notes under 64 KiB.')
        text = raw.decode('utf-8-sig')
        _require(text.strip() and all(not (ord(c) < 32 and c not in '\r\n\t') for c in text),
                 'Choose a UTF-8 text note.')
        data = text.encode('utf-8')
        fields.update(kind='text')
    elif raw.startswith((b'\x89PNG', b'\xff\xd8', b'RIFF')) and raw[8:12] != b'WAVE':
        image = _image(raw)
        fields.update(kind='image', width=image.width, height=image.height)
        data = _png(image)
    else:
        _demuxer(raw[:12])
        source = secrets.token_hex(16)
        folder = _directory(source)
        folder.mkdir(mode=0o700, exist_ok=False, parents=True)
        path = folder / 'source'
        path.write_bytes(raw)
        try:
            index = _index(path, fields['revision'])
            end = index['duration']
            fields.update(start=0, end=end)
            if index['frames']:
                fields.update(kind='video', width=index['width'], height=index['height'])
                data = _mp4(path, index, 0, end)
            else:
                fields.update(kind='audio')
                data = _wav(*_audio(path, 0, end))
            _require(len(data) <= 64 * 1024**2, 'Use a shorter source or a lower resolution.')
        except (_Invalid, ValueError, OSError, RuntimeError, OverflowError, av.FFmpegError):
            path.unlink(missing_ok=True)
            folder.rmdir()
            raise
    return {'item': _save(episode, fields, source=source, files={'original': data})}


def _draw(image, marks):
    _require(isinstance(marks, list) and len(marks) <= 256, 'Keep up to 256 drawing operations.')
    w, h = image.size
    layer = Image.new('RGBA', (w, h))
    mask = Image.new('L', (w, h))
    explicit = any(isinstance(m, dict) and m.get('tool') == 'mask' for m in marks)
    count = 0
    for mark in marks:
        _require(isinstance(mark, dict) and set(mark) <= {'points', 'tool', 'size', 'color', 'text'})
        tool, points = mark.get('tool'), mark.get('points')
        color, size = mark.get('color', '#ff4400'), mark.get('size', .008)
        _require(tool in ('pen', 'arrow', 'box', 'ellipse', 'text', 'mask', 'erase') and
                 isinstance(color, str) and re.fullmatch('#[0-9a-fA-F]{6}', color) and
                 _number(size) and .0001 <= size <= .08 and isinstance(points, list) and points,
                 'Choose a valid drawing tool, color and size.')
        count += len(points)
        _require(count <= 30000 and all(isinstance(p, list) and len(p) == 2 and
                 all(_number(n) and 0 <= n <= 1 for n in p) for p in points), 'Keep marks inside the image.')
        coords = [(round(x * (w - 1)), round(y * (h - 1))) for x, y in points]
        stroke = max(1, round(size * min(w, h)))
        (x, y), (u, v) = coords[0], coords[-1]
        box = min(x, u), min(y, v), max(x, u), max(y, v)
        for target in (layer, mask):
            if target is mask and explicit and tool not in ('mask', 'erase'):
                continue
            ink = 255 if target is mask else color
            draw = ImageDraw.Draw(target)
            if tool in ('pen', 'erase'):
                if tool == 'erase':
                    ink = 0
                draw.line(coords, fill=ink, width=stroke, joint='curve')
                r = stroke // 2
                for a, b in (coords[0], coords[-1]):
                    draw.ellipse((a - r, b - r, a + r, b + r), fill=ink)
            elif tool == 'text':
                text = mark.get('text')
                _require(isinstance(text, str) and text.strip() and text.isprintable() and len(text) <= 100,
                         'Write up to 100 characters on one line.')
                font = ImageFont.load_default(size=min(256, max(8, stroke * 5)))
                draw.text((x, y), text, font=font, fill=ink, anchor='lt')
            elif tool == 'arrow':
                angle, length = math.atan2(v - y, u - x), stroke * 4
                draw.line([(x, y), (u, v)], fill=ink, width=stroke)
                draw.polygon([(u, v)] + [(u - length * math.cos(angle + d), v - length * math.sin(angle + d))
                                          for d in (-.5, .5)], fill=ink)
            else:
                shape = draw.ellipse if tool == 'ellipse' else draw.rectangle
                fill = 255 if target is mask else (color + '50' if tool == 'mask' else None)
                shape(box, outline=ink, width=stroke, fill=fill)
    bounds = mask.getbbox()
    _require(bounds, 'Draw a visible mark or reset the overlay.')
    x, y, right, bottom = bounds
    region = dict(x=x / w, y=y / h, width=(right - x) / w, height=(bottom - y) / h)
    return _png(Image.alpha_composite(image.convert('RGBA'), layer)), _png(mask), region


def _annotate(episode, body):
    item, marks = body.get('item'), body.get('marks')
    record, _ = _check(episode, item)
    _require(item['kind'] == 'image', 'Choose an image to mark.')
    original = _variant(record, 'original').read_bytes()
    files = {'original': original}
    fields = dict(record['item'], label=_label(item.get('label')))
    if marks == []:
        fields.pop('region', None)
    else:
        files['annotated'], files['mask'], fields['region'] = _draw(_image(original), marks)
    return {'item': _save(episode, fields, files=files, source=record['source'], marks=marks)}


def dispatch(action, body):
    _require(isinstance(body, dict) and isinstance(body.get('episode'), str), 'Choose a workspace.')
    episode = body['episode']
    with _DECODE:
        try:
            if action == 'upload':
                return _upload(episode, body)
            if action == 'timeline':
                path = _cut(episode, body.get('track'))
                return _index(path, _file_hash(path))
            if action == 'select':
                return _select(episode, body)
            if action == 'annotate':
                return _annotate(episode, body)
            if action == 'inspect':
                meta, _ = resolve(episode, body.get('item'))
                return {'metadata': meta, 'marks': read_json(_directory(meta['id']) / 'overlay.json', [])}
            raise _Invalid('Unknown media action.')
        except _Invalid:
            raise
        except (OSError, TypeError, ValueError, RuntimeError, ArithmeticError, binascii.Error,
                Image.DecompressionBombError, av.FFmpegError):
            raise _Invalid(_INVALID) from None

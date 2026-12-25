"""Exercise real decoders with disposable, synthetic media. Never open a project cut."""
from base64 import b64encode
from contextlib import chdir
from io import BytesIO
from fractions import Fraction
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch
import wave

import av
import numpy as np
from PIL import Image

import review_media as media


def video(path):
    # Nonuniform frame spacing makes frame/fps arithmetic observably wrong at the selection.
    clock = Fraction(1, 1000)
    with av.open(str(path), 'w') as out:
        v = out.add_stream('libx264', rate=10)
        v.width, v.height, v.pix_fmt = 96, 64, 'yuv420p'
        v.time_base = v.codec_context.time_base = clock
        v.options = {'bf': '0', 'threads': '1'}
        a = out.add_stream('aac', rate=48000)
        a.layout = 'mono'
        for ms in sorted([*range(0,16000,100),12437]):
            value = 215 if 12400 <= ms < 15000 else 12
            pixels = np.full((64,96,3), value, dtype=np.uint8)
            f = av.VideoFrame.from_ndarray(pixels, format='rgb24')
            f.pts, f.time_base = ms, clock
            out.mux(v.encode(f))
        out.mux(v.encode())
        for tick in range(16):
            tone = np.sin(np.arange(48000) * 2 * np.pi * 440 / 48000)
            data = (tone * (12000 if tick in (12,13,14) else 0)).astype(np.int16)
            frame = av.AudioFrame.from_ndarray(data[None,:], format='s16', layout='mono')
            frame.sample_rate, frame.time_base, frame.pts = 48000, Fraction(1,48000), tick * 48000
            out.mux(a.encode(frame))
        out.mux(a.encode())


def image(size=(80,60)):
    data = BytesIO()
    Image.new('RGB', size, 'navy').save(data, format='PNG')
    return data.getvalue()


class ReviewMediaTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(chdir(self.enterContext(TemporaryDirectory())))
        self.enterContext(patch.object(media, 'ROOT', Path('private')))
        self.enterContext(patch.object(media.stories, 'EPISODES', {'test': SimpleNamespace(slug='Demo')}))
        self.path = Path('review/Demo/TikTok.mp4')
        self.path.parent.mkdir(parents=True)
        self.scope = {'episode':'test', 'track':'tiktok'}

    def load(self):
        video(self.path)
        index = media.dispatch('timeline', self.scope)
        self.scope.update(revision=index['revision'])
        return index

    def upload(self, data, **fields):
        return media.dispatch('upload', {'episode':'test', 'data':b64encode(data).decode(), **fields})['item']

    def select(self, kinds, **span):
        return media.dispatch('select', {**self.scope, 'kinds':kinds, **span})['items']

    def test_opening_demo(self):
        index = self.load()
        self.assertIn(12.437, index['frames'])
        self.assertAlmostEqual(index['duration'], 16)
        self.assertGreater(max(index['peaks'][1200:1500]), .3)
        self.assertLess(max(index['peaks'][:1100]), .01)
        old = self.path.read_bytes()
        span, frame, sound = self.select(['range','image','audio'], start=12.4, end=15)
        self.assertIsNone(media.resolve('test', span, True)[1])
        self.assertEqual(frame['timestamp'], 12.4)
        self.assertEqual(self.select(['image'],start=12.49)[0]['timestamp'], 12.437)
        marked = media.dispatch('annotate', {'episode':'test', 'item':frame, 'marks':[
            {'tool':'ellipse', 'points':[[.2,.3],[.5,.7]], 'color':'#ff9900', 'size':.02}]})['item']
        meta, data = media.resolve('test', marked, True)
        self.assertEqual(meta['variant'], 'annotated')
        self.assertAlmostEqual(meta['region']['x'], .2, delta=.02)
        self.assertEqual(meta['start'],12.4)
        self.assertNotEqual(data, media.resolve('test', frame, True)[1])
        with wave.open(BytesIO(media.resolve('test', sound, True)[1])) as excerpt:
            self.assertEqual(excerpt.getnframes(), 124800)
            self.assertGreater(np.max(np.frombuffer(excerpt.readframes(1200),dtype=np.int16)), 9000)
        self.assertEqual(self.path.read_bytes(), old)

    def test_clip_keeps_exact_pts_and_does_not_include_outside_frames(self):
        self.load()
        clip, = self.select(['video'], start=12.4, end=12.5)
        _, data = media.resolve('test',clip,True)
        with av.open(BytesIO(data)) as src:
            self.assertEqual(len(src.streams.audio),1)
            frames = list(src.decode(video=0))
            self.assertEqual([f.time for f in frames], [0, .037])
            self.assertGreater(np.mean(frames[0].to_ndarray(format='rgb24')),200)
            v = src.streams.video[0]
            self.assertAlmostEqual(float(v.duration*v.time_base),.1,places=4)
        with self.assertRaises(ValueError):
            self.select(['video'], item=clip, start=0, end=15)

    def test_asset_and_source_validation(self):
        self.load()
        frame, pin = self.select(['image','pin'],start=0)
        for changed in [dict(start=5),dict(track='scored'),dict(revision='other'),dict(timestamp=.2),
                        dict(variant='../../source'),dict(kind='video'),dict(id='../outside')]:
            with self.subTest(changed=changed), self.assertRaises(ValueError):
                media.resolve('test',{**frame,**changed})
        with self.assertRaises(ValueError):
            media.resolve('other',frame)
        self.path.write_bytes(b'not the same source')
        for item in (frame, pin):
            with self.assertRaisesRegex(ValueError,'changed'):
                media.resolve('test',item)
        with self.assertRaisesRegex(ValueError,'changed'):
            self.select(['pin'],start=0)
        self.path.unlink()
        with self.assertRaises(ValueError):
            media.asset_path(frame['id'],'original')

    def test_boundaries(self):
        self.load()
        self.assertEqual(self.select(['range'], start=15, end=16)[0]['end'], 16)
        for start, end in ((-1,1),(0,0),(3,2),(15,16.001),(False,1),(0,None),(float('nan'),1)):
            with self.subTest(start=start, end=end), self.assertRaises(ValueError):
                self.select(['range'], start=start, end=end)
        with self.assertRaises(ValueError):
            self.select(['image'],start=16)

    def test_immutable_original_when_editing_and_sending_mask(self):
        first = self.upload(image())
        marks = [{'tool':'pen','points':[[.1,.1],[.9,.9]]},
                 {'tool':'mask','points':[[.2,.2],[.5,.5]]},
                 {'tool':'erase','points':[[.3,.3],[.4,.4]],'size':.05}]
        edited = media.dispatch('annotate',dict(episode='test',item=first,marks=marks))['item']
        self.assertNotEqual(first['id'],edited['id'])
        self.assertEqual(media.dispatch('inspect',dict(episode='test', item=edited))['marks'],marks)
        mask = {**edited,'variant':'mask'}
        meta, data = media.resolve('test',mask,True)
        self.assertLess(meta['region']['width'],.35)
        im = Image.open(BytesIO(data))
        self.assertEqual(im.getpixel((20,25)),255)
        self.assertEqual(im.getpixel((28,21)),0)
        original, raw = media.resolve('test',{**edited,'variant':'original'},True)
        self.assertNotIn('region',original)
        self.assertEqual(raw,media.resolve('test',first,True)[1])
        reset = media.dispatch('annotate',dict(episode='test',item=edited,marks=[]))['item']
        self.assertNotIn('region',reset)
        self.assertEqual(media.resolve('test',mask,True)[1],data)
        media.asset_path(first['id'],'original').write_bytes(b'tampered')
        with self.assertRaises(ValueError):
            media.resolve('test',first)
        with self.assertRaises(ValueError):
            media.dispatch('annotate',dict(episode='test',item=edited,marks=[dict(tool='box',points=[[0,2]])]))

    def test_uploaded_audio_uses_native_sample_grid(self):
        pcm = np.arange(44100, dtype=np.int16)[:,None]
        item = self.upload(media._wav(pcm,44100))
        clip, = self.select(['audio'],item=item, start=.001, end=.003)
        _, wav = media.resolve('test',clip,True)
        with wave.open(BytesIO(wav)) as sound:
            self.assertEqual(sound.getframerate(),44100)
            samples = np.frombuffer(sound.readframes(200),dtype='<i2')
            np.testing.assert_array_equal(samples, np.arange(45,133))
        with self.assertRaises(ValueError):
            self.select(['audio'],item=clip,start=.001,end=.005)

    def test_uploaded_video_frame_extraction_and_no_source_route(self):
        video(self.path)
        item = self.upload(self.path.read_bytes())
        self.assertEqual(item['kind'],'video')
        frame, = self.select(['image'],item=item,start=12.437)
        self.assertEqual(frame['timestamp'],12.437)
        with self.assertRaises(ValueError):
            media.asset_path(item['id'],'source')
        self.assertNotIn('source',media.resolve('test',item)[0])

    def test_silent_cut_and_single_frame_trim(self):
        with av.open(str(self.path), 'w') as out:
            stream = out.add_stream('libx264', rate=25)
            stream.width, stream.height = 64, 64
            for i in range(4):
                frame = av.VideoFrame.from_image(Image.new('RGB', (64, 64), 'blue'))
                frame.pts = i
                out.mux(stream.encode(frame))
            out.mux(stream.encode())
        index = media.dispatch('timeline', self.scope)
        self.assertEqual(index['peaks'], [])
        self.scope['revision'] = index['revision']
        clip, = self.select(['video'], start=.04, end=.08)
        with av.open(BytesIO(media.resolve('test',clip,True)[1])) as src:
            self.assertEqual([f.time for f in src.decode(video=0)], [0])
        with self.assertRaises(ValueError):
            self.select(['audio'], start=0, end=.08)

    def test_invalid_uploads_do_not_open_secondary_inputs(self):
        for data in [b'', b'ffconcat version 1.0\nfile /other', b'#EXTM3U\nhttps://example.invalid',
                     b'\x89PNGjunk', b'ID3invalid', image((8193,1))]:
            with self.subTest(head=data[:8]), self.assertRaises(ValueError):
                self.upload(data)
        with self.assertRaises(ValueError):
            self.upload(b'\x00',kind='text')
        item = self.upload(b'Keep {{intro.seed}}',kind='text')
        meta, data = media.resolve('test',item,True)
        self.assertEqual(meta['text'],'Keep {{intro.seed}}')
        self.assertIsNone(data)

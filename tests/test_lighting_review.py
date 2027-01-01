from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import subprocess
import unittest
from unittest.mock import patch, MagicMock

from PIL import Image
import imageio_ffmpeg
import render
import video_review


class LightingReview(unittest.TestCase):
    def test_storyboard_covers_last_cue_and_reuses_hook(self):
        for n in (3, 20, 31):
            ep = SimpleNamespace(script=[(i, '') for i in range(n)], duration=n, storyboard_times=())
            seen = []
            def capture(t):
                seen.append(t)
                return Image.new('RGB', (24, 42), (int(t), 10, 20))
            with TemporaryDirectory() as tmp:
                light = Path(tmp) / 'lighting.jpg'
                sheet, _ = render.build_storyboard_sheet(capture, ep, lighting_path=light)
                self.assertEqual(len(render.storyboard_samples(ep)), 20)
                self.assertLessEqual(len(seen), 22)
                self.assertEqual(len(seen), len(set(seen)))
                self.assertGreaterEqual(sheet.getpixel((sheet.width-5, sheet.height-5))[0], n-1)
                with Image.open(light) as proof:
                    proof.verify()

    def test_batch_and_completed_resume(self):
        ep = SimpleNamespace(duration=1, renderer='eevee', scene_module='fixture',
                             style='roblox', impact_cues=(), frame_style='full', validate_script=lambda: None)
        with TemporaryDirectory() as tmp, patch.object(render, 'get_episode', return_value=ep), \
                patch.object(render, 'review_dir', return_value=Path(tmp)), \
                patch.object(render, 'render_session') as start, patch.object(render, 'encode_frame_sequence') as encode, \
                patch.object(render, 'record_render'), patch('scene_gate.require'):
            session = MagicMock(spec=['render_image'])
            session.render_image.return_value = Image.new('RGB', (8, 8))
            start.return_value.__enter__.return_value = session
            opts = dict(resume=True, frames_dir=tmp, fps=10, no_captions=True)
            render.run('fixture', False, frame_range=[[8,10],[1,4],[2,5]], **opts)
            self.assertEqual([c.args[0] for c in session.render_image.call_args_list], [.1,.2,.3,.4,.8,.9])
            self.assertEqual((start.call_count, encode.call_count), (1, 1))
            render.run('fixture', False, **opts)
            self.assertEqual(session.render_image.call_count, 10)
            render.run('fixture', False, **opts)
            self.assertEqual((start.call_count, encode.call_count), (2, 3))
            with self.assertRaises(ValueError):
                render.run('fixture', False, frame_range=[[7, 6]], **opts)

    def test_decoded_frame_zero_review_cache_and_invalidation(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            path = root / 'test.mp4'
            def write_video(color):
                subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(), '-loglevel', 'error', '-y',
                                '-f', 'lavfi', '-i', 'color=black:s=180x320:r=10:d=2',
                                '-vf', f"drawbox=c={color}:t=fill:enable='gte(n,1)'", str(path)], check=True)
            write_video('white')
            with patch.object(video_review, 'probe_video', wraps=video_review.probe_video) as probe:
                def review(**kw):
                    return video_review.review_video(path, out_dir=root/'qa', **kw)
                first = review()
                self.assertEqual(first['visual_summary']['too_dark_timestamps'], [0.0])
                self.assertEqual(review()['review_key'], first['review_key'])
                self.assertEqual(probe.call_count, 1)
                Path(first['lighting_sheet']).unlink()
                review()
                review(refresh=True)
                review(inspect_times=[.3])
                review(fps=2)
                self.assertEqual(probe.call_count, 5)
                write_video('black')
                self.assertNotEqual(review(fps=2)['review_key'], first['review_key'])
                self.assertEqual(probe.call_count, 6)

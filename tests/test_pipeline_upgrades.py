"""Unit tests for Blender slot locking, resumable frame rendering, and 90+ standout banding."""
from __future__ import annotations

import json
from pathlib import Path
from tempfile import TemporaryDirectory
import threading
import time
import unittest

from PIL import Image

import eevee_render
import render


class _FakeSession:
    def __init__(self):
        self.calls: list[float] = []

    def render_image(self, t: float) -> Image.Image:
        self.calls.append(round(t, 4))
        shade = min(255, int(t * 20) % 256)
        return Image.new('RGB', (16, 16), (shade, shade, shade))


class PipelineUpgradeTests(unittest.TestCase):
    def test_blender_slot_enforces_concurrency_cap(self):
        with TemporaryDirectory() as tmp:
            lock_dir = Path(tmp) / 'locks'
            entered = threading.Event()
            release_first = threading.Event()
            third_acquired = threading.Event()
            active = 0
            peak = 0
            guard = threading.Lock()

            def holder(is_first: bool = False):
                nonlocal active, peak
                with eevee_render.blender_slot(max_workers=2, lock_dir=lock_dir, poll_interval=0.05):
                    with guard:
                        active += 1
                        peak = max(peak, active)
                        if active == 2:
                            entered.set()
                    if is_first:
                        release_first.wait(timeout=3)
                    else:
                        time.sleep(0.35)
                    with guard:
                        active -= 1

            def waiter():
                nonlocal active, peak
                with eevee_render.blender_slot(max_workers=2, lock_dir=lock_dir, poll_interval=0.05):
                    third_acquired.set()
                    with guard:
                        active += 1
                        peak = max(peak, active)
                    time.sleep(0.05)
                    with guard:
                        active -= 1

            t1 = threading.Thread(target=holder, kwargs={'is_first': True})
            t2 = threading.Thread(target=holder, kwargs={'is_first': False})
            t1.start()
            t2.start()
            self.assertTrue(entered.wait(timeout=2), 'First two slots should acquire immediately')

            t3 = threading.Thread(target=waiter)
            t3.start()
            self.assertFalse(third_acquired.wait(timeout=0.15), 'Third waiter must block while 2 slots are held')

            release_first.set()
            t1.join(timeout=3)
            t2.join(timeout=3)
            t3.join(timeout=3)
            self.assertTrue(third_acquired.is_set(), 'Third waiter should acquire after release')
            self.assertLessEqual(peak, 2)

    def test_a_slot_locked_while_its_file_is_still_empty_is_only_busy(self):
        """Two renders starting together: one locks the new file before the other has looked at it."""
        with TemporaryDirectory() as tmp:
            with open(Path(tmp) / 'blender-slot-0.lock', 'a+b') as other:
                self.assertTrue(eevee_render._lock_nonblocking(other))
                try:
                    with eevee_render.blender_slot(max_workers=2, lock_dir=Path(tmp), poll_interval=0.05) as slot:
                        self.assertEqual(slot, 1)
                finally:
                    eevee_render._unlock(other)

    def test_render_frame_sequence_resume_and_targeted_range(self):
        with TemporaryDirectory() as tmp:
            frames_dir = Path(tmp) / 'frames'
            s1 = _FakeSession()
            count1 = render.render_frame_sequence(s1, frames_dir, 6, resume=True, frame_range=(0, 3))
            self.assertEqual(count1, 3)
            self.assertEqual(len(s1.calls), 3)
            self.assertTrue((frames_dir / 'frame_000002.png').is_file())
            self.assertFalse((frames_dir / 'frame_000003.png').is_file())

            s2 = _FakeSession()
            count2 = render.render_frame_sequence(s2, frames_dir, 6, resume=True)
            self.assertEqual(count2, 3)
            self.assertEqual(s2.calls, [round(3 / render.FPS, 4), round(4 / render.FPS, 4), round(5 / render.FPS, 4)])

            s3 = _FakeSession()
            count3 = render.render_frame_sequence(s3, frames_dir, 6, resume=True, frame_range=(1, 3))
            self.assertEqual(count3, 2)
            self.assertEqual(s3.calls, [round(1 / render.FPS, 4), round(2 / render.FPS, 4)])

    def test_blender_popen_kwargs_uses_below_normal_on_windows(self):
        import os
        import subprocess
        kw = eevee_render._blender_popen_kwargs()
        if os.name == 'nt' and hasattr(subprocess, 'BELOW_NORMAL_PRIORITY_CLASS'):
            self.assertEqual(kw.get('creationflags'), subprocess.BELOW_NORMAL_PRIORITY_CLASS)
        else:
            self.assertEqual(kw, {})

    def test_render_frame_sequence_uses_save_png_fast_path_without_captions(self):
        class FastSession:
            def __init__(self, captions):
                self.captions = captions
                self.saved: list[float] = []
                self.rendered: list[float] = []

            def save_png(self, t: float, target_path: Path) -> None:
                self.saved.append(round(t, 4))
                Image.new('RGB', (8, 8), (10, 20, 30)).save(target_path, format='PNG')

            def render_image(self, t: float) -> Image.Image:
                self.rendered.append(round(t, 4))
                return Image.new('RGB', (8, 8), (40, 50, 60))

        with TemporaryDirectory() as tmp:
            fast = FastSession(captions=None)
            n1 = render.render_frame_sequence(fast, Path(tmp) / 'nocap', 3)
            self.assertEqual(n1, 3)
            self.assertEqual(len(fast.saved), 3)
            self.assertEqual(fast.rendered, [])

            slow = FastSession(captions=[(0.0, 1.0, 'HI')])
            n2 = render.render_frame_sequence(slow, Path(tmp) / 'cap', 2)
            self.assertEqual(n2, 2)
            self.assertEqual(slow.saved, [])
            self.assertEqual(len(slow.rendered), 2)

            s24 = FastSession(captions=None)
            render.render_frame_sequence(s24, Path(tmp) / 'fps24', 3, fps=24)
            self.assertEqual(s24.saved, [0.0, round(1 / 24, 4), round(2 / 24, 4)])

    def test_editor_select_video_encoder_hw_and_cpu_fallback(self):
        import editor
        from unittest import mock
        editor.select_video_encoder.cache_clear()
        self.assertEqual(editor.select_video_encoder('ffmpeg-fake', 'cpu')[0:2], ['-c:v', 'libx264'])

        def fake_run(cmd, **_kw):
            rc = 0 if 'h264_amf' in cmd else 1
            return mock.Mock(returncode=rc)

        with mock.patch.object(editor.subprocess, 'run', side_effect=fake_run):
            editor.select_video_encoder.cache_clear()
            chosen = editor.select_video_encoder('ffmpeg-probe', 'auto')
            self.assertEqual(chosen[0:2], ['-c:v', 'h264_amf'])
        editor.select_video_encoder.cache_clear()


if __name__ == '__main__':
    unittest.main()

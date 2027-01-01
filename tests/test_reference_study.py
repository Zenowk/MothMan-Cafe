import json
from contextlib import redirect_stdout
import io
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import imageio_ffmpeg
import numpy as np

import creative_guidance
import reference_study as ref
import pipeline
import review_studio


class ReferenceTests(unittest.TestCase):
    url = "https://www.tiktok.com/@example/video/1234567890123456789"

    def test_strip_tracking_and_reject_mismatches(self):
        url, post = ref.canonical(self.url + "?web_id=private")
        self.assertEqual(url, self.url)
        with self.assertRaises(ValueError):
            ref.canonical(self.url.replace("tiktok.com", "tiktok.com.example"))
        with self.assertRaises(ValueError):
            ref.parse_page(b"unavailable", post)
        raw = json.dumps({"comments": [{"aweme_id": post, "text": "yes"},
                                      {"aweme_id": "wrong", "text": "no"}]})
        self.assertEqual([r["text"] for r in ref.comments(raw, post)], ["yes"])

    def test_redirect_rechecks_host(self):
        with patch.object(ref.subprocess, "run") as run:
            run.return_value.returncode = 0
            run.return_value.stdout = b"\nhttps://example.org/"
            with self.assertRaises(ValueError):
                ref.fetch(self.url)
            self.assertEqual(run.call_count, 1)

    def test_audio_candidate_and_deduplication(self):
        v = {"bitrateInfo": [{"GearName": name, "PlayAddr": {"UrlList": [url]}}
                             for name, url in [("adapt", self.url+"a"), ("normal", self.url)]],
             "playAddr": self.url}
        self.assertEqual(ref.sources(v), [self.url, self.url+"a"])

    def test_handoff(self):
        with TemporaryDirectory() as tmp:
            def prompt(stage):
                return review_studio.build_stage_prompt(stage, idea={"source_url": self.url},
                    routing_path=Path(tmp)/"routing.json", loop_dir=Path(tmp))["text"]
            self.assertIn("reference_study.py", prompt("radar_research"))
            for lane in ("containment", "brawl"):
                self.assertIn("research/Reference-scripts.md", pipeline.brief({"slug": "x", "title": "X", "lane": lane, "stage": "premise", "log": {}}))
            self.assertIn("research/Reference-scripts.md", creative_guidance.REFERENCES)
            skill = Path(__file__).resolve().parents[1] / ".agents/skills/media-researcher/SKILL.md"
            self.assertIn("research/Reference-scripts.md", skill.read_text(encoding="utf-8"))
            self.assertIn(self.url, prompt("script"))
            self.assertIn("scene_gate.py prompt", prompt("animation_qa"))
            self.assertNotIn(self.url, prompt("render_critic"))


def clip(path, bars=False):
    """Six seconds: a still red room, a moving blue one with a one-frame flash, a still green one. Sound in the middle."""
    rng, frames = np.random.default_rng(1), []
    rooms = [rng.integers(0, 90, (16, 9, 3)) + np.array(c) for c in ((150, 20, 20), (20, 20, 150), (20, 150, 20))]
    for i in range(144):
        room = np.kron(rooms[i // 48], np.ones((20, 20, 1))).astype(np.uint8)
        if i // 48 == 1:
            x = (i - 48) * 2
            room[100:240, x:x + 60] = 250
        if i == 70:
            room[:] = 255
        if bars:
            room[:80] = room[240:] = 0
        frames.append(room)
    subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(), "-loglevel", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24",
                    "-s", "180x320", "-r", "24", "-i", "-", "-f", "lavfi", "-i",
                    "sine=frequency=440:duration=6,volume=enable='lt(t,2)+gt(t,4)':volume=0", "-shortest",
                    "-pix_fmt", "yuv420p", str(path)], input=np.stack(frames).tobytes(), check=True)


class MeasureTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = TemporaryDirectory()
        cls.root = Path(cls.tmp.name)
        clip(cls.root / "clip.mp4")
        cls.found = ref.measure(cls.root / "clip.mp4", [[0, 1, "ONE TWO"], [1.1, 2, "don't"], [3, 4, "[music]"], [5, 6, "FOUR"]])

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_cuts_ignore_a_flash(self):
        self.assertEqual(len(self.found["cuts"]), 2)
        for cut, real in zip(self.found["cuts"], (2, 4)):
            self.assertAlmostEqual(cut, real, delta=.1)
        self.assertAlmostEqual(self.found["first_cut"], 2, delta=.1)
        self.assertAlmostEqual(self.found["cuts_per_minute"], 20, delta=.5)

    def test_an_arm_that_pops_is_not_a_cut(self):
        room = np.full((24, 160, 90, 3), 120, np.uint8)
        room[12:, 40:100, 30:90] = 250
        self.assertEqual(ref.find_cuts(room), [])
        room[12:] = 20
        self.assertEqual(ref.find_cuts(room), [12])

    def test_movement_and_holds(self):
        by = self.found["moving_by_second"]
        self.assertLess(max(by[0], by[5]), 1)
        self.assertGreater(by[2], 3)
        self.assertEqual(len(self.found["holds"]), 2)
        self.assertAlmostEqual(self.found["held"], 66, delta=5)

    def test_words_pauses_and_sound(self):
        self.assertEqual(self.found["words_per_minute"], 40)
        self.assertEqual(self.found["pauses"], [[2, 5]])
        loud = self.found["loudness_by_second"]
        self.assertGreater(loud[3], loud[0] + 20)
        self.assertEqual(ref.spoken("WEBVTT\n\n\n00:00:01.500 --> 00:01:02.000\nHello\nthere\n\n"), [[1.5, 62, "Hello\nthere"]])
        self.assertIsNone(ref.speech([], 5)["words_per_minute"])

    def test_black_bars_are_not_dark_picture(self):
        clip(self.root / "bars.mp4", bars=True)
        barred = ref.measure(self.root / "bars.mp4")
        self.assertAlmostEqual(barred["brightness"], self.found["brightness"], delta=5)
        self.assertEqual(barred["cuts"], self.found["cuts"])

    def test_saved_once_and_art_left_out(self):
        posts = ["1" * 19, "2" * 19]
        for post in posts:
            (self.root / post).mkdir()
            (self.root / post / "source.mp4").write_bytes((self.root / "clip.mp4").read_bytes())
        takes = ["hook, timing, acting, models, voices, sound", "hook, timing. NOT the art style, models"]
        listed = self.root / "references.json"
        listed.write_text(json.dumps([{"id": p, "take": t} for p, t in zip(posts, takes)]), encoding="utf-8")
        with patch.object(ref, "CACHE", self.root), patch.object(ref, "REFERENCES", listed), redirect_stdout(io.StringIO()) as out:
            self.assertEqual(ref.measuring(["measure"]), 0)
            self.assertEqual(ref.measuring(["compare", str(self.root / "clip.mp4")]), 0)
            with patch.object(ref, "measure", side_effect=AssertionError("measured twice")):
                ref.measure_reference(posts[0])
        self.assertTrue((self.root / posts[1] / "measured.json").is_file())
        self.assertIn("Largest gaps:", out.getvalue())
        other = {**self.found, "brightness": 99.}
        rows = ref.gaps(self.found, [(takes[0], self.found), (takes[1], other)])
        self.assertEqual(next(r for r in rows if r[0] == "brightness")[4], self.found["brightness"])

    def test_a_strip_shows_every_frame_and_finds_the_camera_move(self):
        with redirect_stdout(io.StringIO()) as out:
            self.assertEqual(ref.measuring(["strip", str(self.root / "clip.mp4"), "1.5", "3", "--rate", "12"]), 0)
            self.assertEqual(ref.measuring(["strip", str(self.root / "clip.mp4"), "3", "1"]), 1)
            self.assertEqual(ref.measuring(["strip", str(self.root / "none.mp4"), "0", "1"]), 1)
        sheet, rows = ref.strip(self.root / "clip.mp4", 1.5, 3, 12)
        with ref.Image.open(sheet) as picture:
            self.assertEqual(picture.size, (1800, 2 * 334))
        large = ref.strip(self.root / "clip.mp4", 0, 1, 4, 600)[0]
        self.assertNotEqual(large, sheet)
        with ref.Image.open(large) as picture:
            self.assertEqual(picture.size, (1800, 2 * 1081))      # three across
        with self.assertRaises(ValueError):
            ref.strip(self.root / "clip.mp4", 0, 1, 4, 5000)
        self.assertIn(str(sheet), out.getvalue())
        self.assertEqual(len(rows), 18)
        self.assertLess(rows[3][0], 1)
        self.assertEqual(max(range(15), key=lambda n: rows[n][0]), 6)      # the cut at two seconds. The flash comes after these
        self.assertGreater(rows[6][0], 50)
        room = np.random.default_rng(2).integers(0, 255, (320, 180, 3), np.uint8)
        arm = room.copy()
        arm[100:180, 60:120] = 255
        moved = ref.travel(np.stack([room, np.roll(room, (-9, 18), (0, 1)), np.roll(room, (-9, 18), (0, 1))]))
        self.assertEqual([row[1:] for row in moved], [(0, 0), (10, -5), (0, 0)])
        self.assertEqual(ref.travel(np.stack([room, arm]))[1][1:], (0, 0))

    def test_three_gaps_are_three_problems(self):
        refs = [("hook, timing, acting, models, voices, sound", self.found)] * 3
        ours = {**self.found, "cuts_per_minute": 90, "shot_median": 9, "brightness": 1, "colour": 1}
        names = [r[0] for r in ref.largest(ref.gaps(ours, refs))]
        self.assertEqual(len(names), 3)
        self.assertEqual(len({ref.MEASURES[n][2] for n in names}), 3)
        self.assertLessEqual({"brightness", "colour"}, set(names))

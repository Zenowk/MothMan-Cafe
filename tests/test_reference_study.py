import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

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
            self.assertIn("Comedy-horror-playbook.md", pipeline.brief({"slug": "x", "title": "X", "lane": "containment", "stage": "premise", "log": {}}))
            self.assertIn(self.url, prompt("script"))
            self.assertIn("scene_gate.py prompt", prompt("animation_qa"))
            self.assertNotIn(self.url, prompt("render_critic"))

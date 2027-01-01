"""Unit tests for the poster-grade thumbnail generator."""
from __future__ import annotations

from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from PIL import Image, ImageDraw, ImageStat

import thumbnail


class ThumbnailTests(unittest.TestCase):
    def _make_sample_image(self, path: Path, size: tuple[int, int] = (1080, 1920)) -> Path:
        im = Image.new('RGB', size, (18, 28, 44))
        d = ImageDraw.Draw(im)
        cx, cy = size[0] // 2, size[1] // 2
        d.ellipse((cx - 220, cy - 260, cx + 220, cy + 180), fill=(195, 165, 140))
        d.ellipse((cx - 90, cy - 90, cx - 30, cy - 30), fill=(255, 220, 90))
        d.ellipse((cx + 30, cy - 90, cx + 90, cy - 30), fill=(255, 220, 90))
        d.rectangle((0, int(size[1] * 0.72), size[0], size[1]), fill=(40, 52, 70))
        im.save(path)
        return path

    def test_styles_aspects_and_compare_outputs(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            src_v = self._make_sample_image(root / 'src_v.png', (1080, 1920))
            src_w = self._make_sample_image(root / 'src_w.png', (1920, 1080))

            for style in ('roblox', 'lowpoly', 'analog'):
                out = root / f'cover_{style}.png'
                res = thumbnail.render_thumbnail(
                    image_path=src_v,
                    style=style,
                    title='COUNT THE LIGHTS',
                    badge='REC' if style == 'analog' else '',
                    compare=True,
                    out_path=out,
                )
                self.assertEqual(res, out)
                with Image.open(out) as im:
                    self.assertEqual(im.size, (1080, 1920))
                    self.assertGreater(ImageStat.Stat(im).stddev[0], 20.0)
                self.assertTrue((root / f'cover_{style}-grid-check.png').is_file())
                self.assertTrue((root / f'cover_{style}-variants.png').is_file())

            out_wide = root / 'cover_wide.png'
            thumbnail.render_thumbnail(
                image_path=src_w,
                aspect='16:9',
                style='analog',
                title='HIDE YOUR NAME',
                subtitle='DO NOT ANSWER',
                badge='CASE 04',
                out_path=out_wide,
            )
            with Image.open(out_wide) as im:
                self.assertEqual(im.size, (1920, 1080))
            self.assertTrue((root / 'cover_wide-grid-check.png').is_file())

    def test_three_word_rule_enforced(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            src = self._make_sample_image(root / 'src.png', (720, 1280))
            with self.assertRaises(ValueError):
                thumbnail.render_thumbnail(
                    image_path=src,
                    title='ONE TWO THREE FOUR',
                    out_path=root / 'bad.png',
                )
            ok_out = thumbnail.render_thumbnail(
                image_path=src,
                title='ONE TWO THREE FOUR',
                allow_long=True,
                out_path=root / 'ok.png',
            )
            self.assertTrue(ok_out.is_file())

    def test_score_frame_prefers_sharp_contrast(self):
        black = Image.new('RGB', (320, 320), (2, 2, 2))
        flat_gray = Image.new('RGB', (320, 320), (128, 128, 128))
        sharp = Image.new('RGB', (320, 320), (25, 30, 40))
        d = ImageDraw.Draw(sharp)
        for i in range(20, 300, 40):
            d.rectangle((i, 60, i + 22, 260), fill=(240, 210, 110))
        self.assertGreater(thumbnail._score_frame(sharp), thumbnail._score_frame(flat_gray))
        self.assertGreater(thumbnail._score_frame(sharp), thumbnail._score_frame(black))


if __name__ == '__main__':
    unittest.main()

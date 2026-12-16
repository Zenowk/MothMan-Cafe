"""Render a storyboard or a pair of finished vertical edits into review/."""
import argparse
import importlib
from time import perf_counter

from PIL import Image

from editor import Captions, movie
from publish import record_render
from stage import Stage
from stories import EPISODES, FPS, get_episode, review_dir, validate


def run(story, preview, scored=False):
    ep = get_episode(story)
    validate(ep.script, ep.duration, require_town_hook=(ep.style == 'roblox'))
    target = review_dir(story)
    target.mkdir(parents=True, exist_ok=True)
    start = perf_counter()
    size = (720, 1280) if preview else (1080, 1920)
    mod = importlib.import_module(ep.scene_module)
    stage = Stage(*size, mod.images(), extra_textures=ep.extra_textures)
    stage.default_style = ep.style
    if hasattr(mod, 'prepare'):
        mod.prepare(stage)
    captions = Captions(story)

    def shot(t):
        mod.direct(stage, t)
        captions.apply(stage, t)
        return stage.render()

    if preview:
        sheet = Image.new('RGB', (5 * 252, 4 * 448))
        starts = [cue[0] for cue in ep.script] + [ep.duration]
        samples = [a + .46 * (b - a) for a, b in zip(starts, starts[1:])]
        if len(samples) < 20:
            samples.insert(0, 0)
        if len(samples) < 20:
            samples.append(ep.duration - .6)
        while len(samples) < 20:
            gap = max(range(len(samples) - 1), key=lambda i: samples[i + 1] - samples[i])
            samples.insert(gap + 1, .5 * (samples[gap] + samples[gap + 1]))
        for n, t in enumerate(samples):
            im = Image.frombytes('RGB', stage.size, shot(t)).transpose(Image.Transpose.FLIP_TOP_BOTTOM)
            sheet.paste(im.resize((252, 448), Image.Resampling.LANCZOS), (n % 5 * 252, n // 5 * 448))
        sheet.save(target / 'storyboard.jpg', quality=95, subsampling=0)
    else:
        total = ep.duration * FPS
        with movie(story, *stage.size, scored=scored) as write:
            for frame in range(total):
                write(shot(frame / FPS))
                if (frame + 1) % 510 == 0:
                    print(f'{frame + 1}/{total}', flush=True)
    record_render(story)
    print(f'{story} completed in {perf_counter() - start:.1f}s')


if __name__ == '__main__':
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument('story', choices=EPISODES)
    args.add_argument('--preview', action='store_true', help='render storyboard instead of MP4s')
    args.add_argument('--scored', action='store_true', help='also render Scored.mp4 with background music')
    cli = args.parse_args()
    run(cli.story, cli.preview, scored=cli.scored)

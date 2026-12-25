"""Synthetic calibration media. Work only inside the caller's temporary directory."""
from contextlib import ExitStack, chdir, contextmanager
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
from unittest.mock import patch

import imageio_ffmpeg
from PIL import Image, ImageDraw

import publish
import review_app as app
import review_providers
from review_store import write_json
import stories


def example():
    return stories.Episode('fixture', 'Calibration', None, 61,
                           [(0, 'Look for the yellow key.'), (4, 'Count to three.'), (12.4, 'Look again.'),
                            (22, 'Check the sound.'), (34, 'Check the light.'), (45, 'Check the frame.'),
                            (56, 'End of test.')], 'fixture.js', 'fixture', opening_policy='free')


def calibration_cut(folder):
    folder.mkdir(parents=True, exist_ok=True)
    picture = Image.new('RGB', (270, 480), '#152739')
    draw = ImageDraw.Draw(picture)
    draw.rectangle((26, 48, 243, 423), fill='#254660', outline='#457895', width=2)
    draw.rectangle((43, 68, 226, 410), fill='#203b53', outline='#163044', width=3)
    draw.rectangle((45, 72, 225, 162), fill='#1a3248')
    draw.rectangle((45, 296, 225, 400), fill='#1a3248')
    draw.rectangle((68, 202, 202, 271), fill='#122334')
    draw.rounded_rectangle((66, 196, 204, 265), radius=6, fill='#315874', outline='#76a9bb')
    for x in (74, 196):
        draw.ellipse((x-2, 226, x+2, 230), fill='#93afc2')
    draw.ellipse((93, 214, 125, 246), outline='#ffcb56', width=7)
    draw.rectangle((121, 226, 177, 233), fill='#ffcb56')
    draw.rectangle((160, 231, 164, 241), fill='#ffcb56')
    draw.rectangle((172, 231, 177, 244), fill='#ffcb56')
    picture.save(folder / 'calibration.png')
    picture.resize((135, 240)).save(folder / 'storyboard.jpg')
    clip = folder / 'TikTok.mp4'
    subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(), '-v', 'error', '-nostdin', '-loop', '1', '-framerate', '25',
                    '-i', str(folder / 'calibration.png'), '-f', 'lavfi', '-i', 'sine=frequency=350:sample_rate=48000',
                    '-af', 'tremolo=f=3:d=0.85', '-t', '18', '-c:v', 'libx264', '-preset', 'ultrafast', '-pix_fmt',
                    'yuv420p', '-c:a', 'aac', '-movflags', '+faststart', str(clip)], check=True)
    return clip


def retakes():
    return {'proposals': [{'title': label, 'evidence': 'F1: the key is small against the panel.',
             'preserve': 'dialogue, music', 'check': 'Compare a muted 4-panel proof.',
             'decision': 'Choose a framing.', 'changes': [{'type': 'retake', 'target': 'R1', 'start': 12.4,
                                                           'end': 15, 'after': edit}]}
            for label, edit in [('Framing', 'Hold a closer crop on the key.'),
                                ('Lighting', 'Increase the contrast behind the key.')]]}


@contextmanager
def studio(*, cut=False, split=False):
    ep = example()
    with TemporaryDirectory() as directory, chdir(directory), ExitStack() as stack:
        registry = {ep.id: ep}
        for module in (stories, publish):
            stack.enter_context(patch.object(module, 'EPISODES', registry))
            stack.enter_context(patch.object(module, 'CATALOG', Path('src/productions/catalog.py').resolve()))
        stack.enter_context(patch.object(review_providers, '_connections', None))
        stack.enter_context(patch.object(app._WORKSPACE, 'receipts', {}))
        note = publish._note_path_for_slug(ep.slug)
        note.parent.mkdir(parents=True)
        note.write_text(f'---\nid: fixture\nstatus: review\nscript_status: approved\n'
                        f'script_sha256: {app.script_sha256(ep.script)}\nreview_status: wfa\n---\n# Calibration\n')
        if split:
            write_json(app.HANDOFF_FILE, {'writer':'Writer', 'producer':'Producer'})
        app._append_note(ep.slug, 'video', '00:03.000', 'Unrelated reference.', seconds=3)
        if cut:
            calibration_cut(stories.review_dir(ep.id))
            publish.record_render(ep.id)
        yield ep


def selection(ep):
    from review_media import dispatch
    base = {'episode':ep.id, 'track':'tiktok'}
    index = dispatch('timeline', base)
    result = dispatch('select', {**base, 'revision':index['revision'], 'kinds':['range','image','audio'],
                                 'start':12.4,'end':15})['items']
    mark = {'tool':'ellipse', 'points':[[.30,.42],[.70,.54]], 'color':'#fe4321', 'size':.008}
    result[1] = dispatch('annotate', {**base, 'item':result[1], 'marks':[mark]})['item']
    return result

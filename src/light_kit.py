"""Shared three-point lighting for story films, and a measured check that every face reads.

Before this, each episode wrote its own lights and faces went dark in some shots. Here one rig follows the
camera: the key stays on the lens side of the face, the rim stays behind it, and power follows distance, so a
close-up and a wide shot of the same person get the same light. Pick a mood, never raw watts.
"""
from math import cos, radians, sin

MOODS = {
    # key, fill and rim are (colour, strength). `turn` and `rise` place the key in degrees from the lens.
    'sitcom': dict(key=((1., .93, .84), 1.), fill=((.82, .9, 1.), .5), rim=((1., .95, .88), .9), turn=30, rise=30, exposure=.15, room=1.),
    'day': dict(key=((1., .95, .86), 1.08), fill=((.78, .88, 1.), .56), rim=((1., .97, .9), .95), turn=38, rise=40, exposure=-.16, room=1.15),
    'golden': dict(key=((1., .76, .5), 1.1), fill=((.6, .7, 1.), .36), rim=((1., .66, .34), 1.5), turn=52, rise=20, exposure=.1, room=.8, wash=(1., .8, .58)),
    'night': dict(key=((1., .84, .66), .82), fill=((.4, .54, 1.), .3), rim=((.42, .6, 1.), 1.7), turn=42, rise=30, exposure=.3, room=.34, wash=(.62, .74, 1.)),
    'containment': dict(key=((.95, .98, 1.), .95), fill=((.62, .84, .92), .42), rim=((1., .32, .2), 1.5), turn=32, rise=36, exposure=.02, room=.6),
    'alarm': dict(key=((1., .82, .74), 1.25), fill=((1., .22, .16), .42), rim=((1., .1, .06), 2.2), turn=40, rise=30, exposure=.2, room=.5, wash=(1., .16, .10)),
    'neon': dict(key=((1., .74, .86), .9), fill=((.24, .7, 1.), .5), rim=((.2, .85, 1.), 1.9), turn=46, rise=24, exposure=.25, room=.5, wash=(.42, .5, 1.)),
}
# Display values, 0 to 1. A face below FACE_DARK disappears on a phone in daylight.
FACE_DARK, FACE_HOT, SEPARATION = .30, .955, .08      # clean pale skin reads about .90 to .94
KEY_WATTS = 30.         # at 38 skin filmed as cream. The references keep its colour
# Outdoors the sky sets the hour, so a mood can only colour people. These pairs agree with each other.
OUTDOOR = {'night': ('night', 'alarm', 'neon', 'containment'), 'dusk': ('golden', 'night', 'neon'), 'dawn': ('golden', 'day', 'sitcom'),
           'golden': ('golden', 'day', 'sitcom'), 'day': ('day', 'sitcom', 'golden'), 'overcast': ('day', 'sitcom', 'containment')}


CURVE = (.25, .228), (.72, .742)      # the references hold 15 to 21% contrast over a video, and a steeper curve gave us 25%


def grade(scene, sky=.35):
    """Deep blacks and full colour. Without this every picture looks like it was left in the sun.

    The sky lights surfaces evenly from all sides, even through walls, which greys out every shadow. `sky` keeps that share of
    it, while the sky the camera sees stays as bright as it was. The curve then darkens the darks and lifts the lights.
    """
    nt = scene.world.node_tree
    back = nt.nodes['Background']
    ray, mix = nt.nodes.new('ShaderNodeLightPath'), nt.nodes.new('ShaderNodeMix')
    bright = back.inputs[1].default_value
    mix.inputs[2].default_value, mix.inputs[3].default_value = bright * sky, bright
    nt.links.new(ray.outputs['Is Camera Ray'], mix.inputs[0])
    nt.links.new(mix.outputs[0], back.inputs[1])
    scene.world.probe_resolution = '128'      # the sky is baked again for every frame, and soft light needs no detail
    view = scene.view_settings
    view.use_curve_mapping = True
    curve = view.curve_mapping.curves[3]
    for x, y in CURVE:
        curve.points.new(x, y)
    view.curve_mapping.update()


class Rig:
    """Key, fill and rim that re-aim for every shot. `side` flips the key so both halves of a talk match."""

    def __init__(self, scene, mood='sitcom'):
        import bpy
        if mood not in MOODS:
            raise ValueError(f'mood must be one of {", ".join(MOODS)}')
        self.scene, self.lights, self.gain = scene, {}, 1.
        for name, size in (('key', .55), ('fill', 1.6), ('rim', .5)):
            data = bpy.data.lights.new('Film ' + name, 'AREA')
            data.shape, data.size = 'DISK', size
            data.use_shadow = name != 'fill'
            data.shadow_maximum_resolution = .004      # finer costs a fifth of the frame and looks the same
            ob = bpy.data.objects.new('Film ' + name, data)
            scene.collection.objects.link(ob)
            self.lights[name] = ob
        self.set(mood)

    def only(self, objects):
        """Light people and props without spilling onto the walls, so faces stand off the background."""
        import bpy
        group = bpy.data.collections.get('Film lit') or bpy.data.collections.new('Film lit')
        for ob in objects:
            if ob.name not in group.objects:
                group.objects.link(ob)
        for light in self.lights.values():
            light.light_linking.receiver_collection = group

    def set(self, mood):
        self.mood = mood
        self.look = MOODS[mood]
        self.scene.view_settings.exposure = self.look['exposure']

    def aim(self, focus, lens, size=1.2, side=1):
        """Light `focus` for a camera at `lens`. `size` is how much of the scene is in frame, in metres."""
        from mathutils import Matrix, Vector
        focus, lens = Vector(focus), Vector(lens)
        flat = Vector((lens.x - focus.x, lens.y - focus.y, 0))
        flat = flat.normalized() if flat.length > 1e-4 else Vector((0, -1, 0))
        reach = min(4.2, max(1.7, size * 1.25))
        look = self.look
        for name, turn, rise, far in (('key', look['turn'] * side, look['rise'], 1.), ('fill', -48 * side, 12, 1.25), ('rim', 158 * -side, 46, 1.)):
            colour, power = look[name]
            arm = Matrix.Rotation(radians(turn), 3, 'Z') @ flat
            ob, d = self.lights[name], reach * far
            ob.location = focus + (arm * cos(radians(rise)) + Vector((0, 0, sin(radians(rise))))) * d
            ob.rotation_euler = (focus - ob.location).to_track_quat('-Z', 'Y').to_euler()
            ob.data.color = colour
            # Inverse square: the same watts per square metre reach the face at every shot size.
            ob.data.energy = KEY_WATTS * self.gain * power * d * d
            ob.data.size = {'key': .32, 'fill': .9, 'rim': .28}[name] * d


def measure(image, box):
    """Brightness of a face box (left, top, right, bottom as 0-1) and how far it stands off its surroundings."""
    import numpy as np
    gray = np.asarray(image.convert('L'), dtype=np.float32) / 255
    h, w = gray.shape
    x0, y0, x1, y1 = box
    cx, cy, rx, ry = (x0 + x1) / 2 * w, (y0 + y1) / 2 * h, (x1 - x0) / 2 * w, (y1 - y0) / 2 * h
    yy, xx = np.mgrid[0:h, 0:w]
    far = ((xx - cx) / max(rx, 1)) ** 2 + ((yy - cy) / max(ry, 1)) ** 2
    face = far < .7
    # Beside and above the head only. Below the chin is the person's own shirt, which says nothing about the wall.
    ring = (far > 2.2) & (far < 5.) & (yy < cy + ry * .5)
    if face.sum() < 12 or ring.sum() < 12:
        return None
    # The drawn eyes and mouth are black, and a fringe can cover half the box. The upper third describes the skin.
    skin = float(np.percentile(gray[face], 66))
    colour = np.asarray(image.convert('RGB'), dtype=np.float32) / 255
    tone = np.median(colour[face & (gray >= np.median(gray[face]))], axis=0)
    apart = float(np.sqrt(((tone - np.median(colour[ring], axis=0)) ** 2).mean()))
    return {'face': round(skin, 3), 'apart': round(apart, 3), 'hot': round(float((gray[face] > .98).mean()), 3)}


def problems(reading):
    if not reading:
        return []
    out = []
    if reading['face'] < FACE_DARK:
        out.append(f"face too dark ({reading['face']:.2f})")
    if reading['face'] > FACE_HOT or reading['hot'] > .4:
        out.append(f"face washed out ({reading['face']:.2f})")
    if reading['apart'] < SEPARATION:
        out.append(f"face melts into the background ({reading['apart']:.2f} apart)")
    return out

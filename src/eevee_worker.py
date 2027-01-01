"""Blender-side EEVEE frame worker. Invoked by eevee_render, not system Python."""
import base64
import json
from math import atan2, hypot, pi, radians, tan
import os
from pathlib import Path
import runpy
import sys
import time

import bpy
from mathutils import Matrix, Vector

source, folder, width, height = sys.argv[-4:]
source, folder = Path(source), Path(folder)
native = source.suffix == '.blend'
kit = source.suffix == '.json'
if native:
    bpy.ops.wm.open_mainfile(filepath=str(source))
else:
    bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
scene.render.engine = 'BLENDER_EEVEE'
scene.render.resolution_x = int(width)
scene.render.resolution_y = int(height)
scene.render.resolution_percentage = 100
scene.render.image_settings.file_format = 'PNG'
scene.render.image_settings.color_mode = 'RGB'
scene.render.image_settings.color_depth = '8'
scene.render.image_settings.compression = 0
scene.render.filepath = str(folder / 'frame.png')
scene.render.use_persistent_data = True
objects, materials, images, geometry, shared = {}, {}, {}, {}, {}
active_lights = set()
axis = Matrix.Rotation(pi / 2, 4, 'X')


def matrix(values):
    return axis @ Matrix([values[i:i+4] for i in range(0,16,4)]).transposed()


def link(name, data):
    obj = bpy.data.objects.new(name, data)
    scene.collection.objects.link(obj)
    objects[name] = obj
    return obj


def update_material(key, data):
    if key not in materials:
        materials[key] = bpy.data.materials.new(key)
    mat = materials[key]
    nodes = mat.node_tree.nodes
    bs = nodes['Principled BSDF'].inputs
    bs['Base Color'].default_value = (*data['rgb'],1)
    bs['Roughness'].default_value = data['rough']
    bs['Metallic'].default_value = data['metal']
    bs['Alpha'].default_value = .35 if data['frost'] else data['alpha']
    if data['unlit'] or data.get('emit'):
        bs['Emission Color'].default_value = (*(data['rgb'] if data['unlit'] else data['emit']),1)
        bs['Emission Strength'].default_value = 1
    if data['frost'] or data['alpha'] < 1:
        mat.surface_render_method = 'BLENDED'
        mat.use_transparent_shadow = True
    if data.get('map'):
        tex = nodes.get('Art')
        if not tex:
            tex = nodes.new('ShaderNodeTexImage'); tex.name = 'Art'
            mat.node_tree.links.new(tex.outputs['Color'],bs['Base Color'])
            if data['unlit']:
                mat.node_tree.links.new(tex.outputs['Color'],bs['Emission Color'])
            uv = nodes.new('ShaderNodeTexCoord')
            mapping = nodes.new('ShaderNodeMapping'); mapping.name = 'Placement'
            mat.node_tree.links.new(uv.outputs['UV'],mapping.inputs[0])
            mat.node_tree.links.new(mapping.outputs[0],tex.inputs[0])
        tex.image = images[data['map']]
        a,b,_,c,d,_,x,y,_ = data['uv']
        mapping = nodes['Placement'].inputs
        mapping['Scale'].default_value = (hypot(a,b),hypot(c,d),1)
        mapping['Rotation'].default_value = (0,0,atan2(b,a))
        mapping['Location'].default_value = (x,y,0)


def mesh(key,data):
    xyz = data['xyz']
    indices = data['index'] or range(len(xyz)//3)
    geo = bpy.data.meshes.new(key)
    geo.from_pydata(list(zip(*[iter(xyz)]*3)), [], list(zip(*[iter(indices)]*3)))
    if data.get('uv'):
        uv = geo.uv_layers.new()
        vals = data['uv']
        uv.data.foreach_set('uv',[v for i in indices for v in (vals[i*2],vals[i*2+1])])
    return geo


def streaks(obj, pts):
    # Camera-facing thin ribbons for vertical rain and drips.
    verts = []
    for i in range(0,len(pts),6):
        x,y,z,u,v,w = pts[i:i+6]
        verts.extend([(x-.004,y,z),(u-.004,v,w),(u+.004,v,w),(x+.004,y,z)])
    if not obj.data.vertices:
        obj.data.from_pydata(verts,[],[(i,i+1,i+2,i+3) for i in range(0,len(verts),4)])
    else:
        obj.data.vertices.foreach_set('co',[v for pt in verts for v in pt])
        obj.data.update()


def direct(frame):
    cam = scene.camera
    cam.matrix_world = matrix(frame['camera'])
    cam.data.lens = cam.data.sensor_height / (2*tan(radians(frame['fov'])/2))
    scene.world.node_tree.nodes['Background'].inputs['Color'].default_value = (*[a+b for a,b in zip(frame['fill'],frame['background'])],1)
    for key, payload in frame['images'].items():
        path = folder / (key+'.png')
        path.write_bytes(base64.b64decode(payload))
        images[key] = bpy.data.images.load(str(path))
    for key,data in frame['materials'].items():
        update_material(key,data)
    geometry.update(frame['meshes'])
    for key,data in frame['updates'].items():
        if key not in objects:
            # Objects with the same buffers and materials share one mesh, so crowds cost one upload.
            look = (data['geo'],*data['materials'])
            geo = None if data.get('lines') else shared.get(look)
            if geo is None:
                geo = bpy.data.meshes.new(key) if data.get('lines') else mesh(key,geometry[data['geo']])
                for mid in data['materials']:
                    geo.materials.append(materials[mid])
                if len(geo.materials)>1:
                    slots = [0]*len(geo.polygons)
                    for group in geometry[data['geo']]['groups']:
                        start, count = group['start']//3, group['count']//3
                        slots[start:start+count] = [group['materialIndex']]*count
                    geo.polygons.foreach_set('material_index',slots)
                if not data.get('lines'):
                    shared[look] = geo
            obj = link(key,geo)
        obj = objects[key]
        obj.matrix_world = matrix(data['matrix'])
        obj.hide_render = not data['visible']
        if data.get('lines'):
            streaks(obj,data['points'])
    current_lights = {data['id'] for data in frame['lights']}
    for key in active_lights.difference(current_lights):
        objects[key].hide_render = True
    active_lights.clear()
    active_lights.update(current_lights)
    for data in frame['lights']:
        key = data['id']
        if key not in objects:
            kind = {'DirectionalLight':'SUN','SpotLight':'SPOT','PointLight':'POINT'}[data['type']]
            light = bpy.data.lights.new(key,kind)
            link(key,light)
        obj = objects[key]
        obj.data.use_shadow = data['shadow']
        if obj.data.type == 'SPOT':
            obj.data.spot_size = 2*data['angle']
            obj.data.spot_blend = data['penumbra']
        obj.location = axis @ Vector(data['position'])
        if data.get('target'):
            obj.rotation_euler = (axis @ Vector(data['target']) - obj.location).to_track_quat('-Z','Y').to_euler()
        obj.data.energy = data['power'] * (1 if obj.data.type=='SUN' else 12.57)
        obj.data.color = data['rgb']
        obj.hide_render = not data['visible']


def _apply_fast_eevee(target_scene, is_native):
    default_samples = '16' if kit else '12' if is_native else '8'      # fewer leaves speckled shadows on the kit's soft lights
    try:
        target_scene.eevee.taa_render_samples = max(1, int(os.environ.get('BLENDER_EEVEE_SAMPLES', default_samples)))
    except Exception:
        pass
    if os.environ.get('STUDIO_EEVEE_MOTION_BLUR') != '1':
        try:
            target_scene.render.use_motion_blur = False
        except Exception:
            pass
    try:
        target_scene.eevee.volumetric_tile_size = '4'
    except Exception:
        pass
    if os.environ.get('STUDIO_EEVEE_FULL_RT') != '1':
        rt = getattr(target_scene.eevee, 'raytracing_options', None)
        if rt is not None and hasattr(rt, 'resolution_scale'):
            try:
                rt.resolution_scale = '2'
            except Exception:
                pass


if kit:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from stage import Film
    film = Film(scene, source)
elif not native:
    scene.world = bpy.data.worlds.new('Sky')
    scene.camera = link('Camera',bpy.data.cameras.new('Camera'))
    scene.camera.data.sensor_fit = 'VERTICAL'
    scene.camera.data.clip_start = .01
    scene.view_settings.view_transform = 'AgX'
    scene.view_settings.look = 'AgX - Medium High Contrast'
    scene.view_settings.exposure = .85
    hook = source.with_suffix('.eevee.py')
    stage = runpy.run_path(str(hook))['setup'](scene) if hook.exists() else None
_apply_fast_eevee(scene, native)

_default_out = str(folder / 'frame.png')
_frame_sleep = max(0.0, float(os.environ.get('STUDIO_EEVEE_FRAME_SLEEP_MS') or ('10' if kit else '60'))) / 1000.0
try:
    for line in sys.stdin:
        frame = json.loads(line)
        scene.render.filepath = str(frame.get('out') or _default_out)
        if kit:
            film.frame(frame['t'])
            mark = film.mark(frame['t'])
            print('EEVEE_MARK ' + mark, flush=True)
            if frame.get('have') == mark:
                print('EEVEE_FRAME_SAME', flush=True)
                continue
        elif native:
            scene.frame_set(scene.frame_start + round(frame['t'] * scene.render.fps / scene.render.fps_base))
        else:
            direct(frame)
            if stage:
                stage(frame['t'],frame.get('extra'))
        bpy.ops.render.render(write_still=True)
        print('EEVEE_FRAME_READY',flush=True)
        if _frame_sleep > 0:
            time.sleep(_frame_sleep)
finally:
    try:
        bpy.ops.outliner.orphans_purge(do_recursive=True)
    except Exception:
        pass

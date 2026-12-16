"""Small GPU stage. World axes: X right, Y up, +Z towards the audience."""
from functools import lru_cache
from math import cos, sin, radians, pi
from pathlib import Path

import moderngl as gl
import numpy as np
from PIL import Image

SHADERS = Path(__file__).parent / 'shaders'
I = np.eye(4, dtype='f4')


@lru_cache(maxsize=1024)
def rotation(x, y, z):
    a,b,c = map(radians,(x,y,z))
    A,B,C = cos(a),cos(b),cos(c)
    u,v,w = sin(a),sin(b),sin(c)
    return np.array([[B*C+v*u*w, v*u*C-B*w, v*A, 0],
                     [A*w, A*C, -u, 0],
                     [B*u*w-v*C, v*w+B*u*C, B*A, 0],
                     [0,0,0,1]], dtype='f4')


def transform(pos=(0,0,0), rot=(0,0,0)):
    mat = rotation(*rot).copy()
    mat[:3,3] = pos
    return mat


@lru_cache(maxsize=512)
def rgb(color):
    return tuple(v/255 for v in bytes.fromhex(color.lstrip('#')))


def normalize(v):
    return v / np.linalg.norm(v)


def view(eye, target, roll=0):
    z = normalize(eye-target)
    x = normalize(np.cross([0,1,0],z))
    m = I.copy()
    m[:3,:3] = [x,np.cross(z,x),z]
    m[:3,3] = -m[:3,:3] @ eye
    return rotation(0,0,-roll) @ m


def mesh(kind):
    # Each rounded cube face maps to the unit sphere at its corners. Core
    # lengths and bevels are applied per instance, not baked into the mesh.
    verts, indices = [], []
    def grid(xs, ys, point):
        start = len(verts)
        for j,y in enumerate(ys):
            for i,x in enumerate(xs):
                verts.append(point(x,y))
                if i and j:
                    n = start+j*len(xs)+i
                    k = n-len(xs)
                    indices.extend((k-1,k,n,n,n-1,k-1))
    if kind == 'box':
        steps = [-1,-.48,-.0001,.0001,.48,1]
        for axis in range(3):
            for side in (-1,1):
                def face(x,y):
                    p = np.roll([x,y,side],axis)
                    return (*np.sign(p),*normalize(p))
                grid(steps,steps,face)
    elif kind == 'ball':
        def sphere(u,v):
            d = (cos(u)*cos(v),sin(v),sin(u)*cos(v))
            return (*d,*d)
        grid(np.linspace(0,2*pi,21),np.linspace(-pi/2,pi/2,13),sphere)
    elif kind == 'wedge':
        def tri(a, b, c):
            va, vb, vc = np.asarray(a, 'f4'), np.asarray(b, 'f4'), np.asarray(c, 'f4')
            n = normalize(np.cross(vb - va, vc - va))
            start = len(verts)
            for p in (va, vb, vc):
                verts.append((*p, *n))
            indices.extend((start, start + 1, start + 2))
        lbf, rbf, lbb, rbb = (-1, -1, 1), (1, -1, 1), (-1, -1, -1), (1, -1, -1)
        ltb, rtb = (-1, 1, -1), (1, 1, -1)
        tri(lbf, rbf, rtb); tri(lbf, rtb, ltb)
        tri(lbf, ltb, lbb); tri(rbf, rbb, rtb)
        tri(lbb, ltb, rtb); tri(lbb, rtb, rbb)
        tri(lbf, lbb, rbb); tri(lbf, rbb, rbf)
    elif kind == 'cone':
        def tri(a, b, c):
            va, vb, vc = np.asarray(a, 'f4'), np.asarray(b, 'f4'), np.asarray(c, 'f4')
            n = normalize(np.cross(vb - va, vc - va))
            start = len(verts)
            for p in (va, vb, vc):
                verts.append((*p, *n))
            indices.extend((start, start + 1, start + 2))
        apex, base_c = (0., 1., 0.), (0., -1., 0.)
        ring = [(cos(2 * pi * k / 6), -1., sin(2 * pi * k / 6)) for k in range(6)]
        for k in range(6):
            a, b_pt = ring[k], ring[(k + 1) % 6]
            tri(b_pt, a, apex)
            tri(a, b_pt, base_c)
    else:
        grid([-1,1],[-1,1],lambda x,y:(x,y,0,0,0,1))
    return np.array(verts,'f4'),np.array(indices,'u2')


class Stage:
    def __init__(self, width, height, images, extra_textures=0):
        self.ctx = c = gl.create_standalone_context(require=330)
        print('GPU:', c.info['GL_RENDERER'], flush=True)
        self.size = width,height
        def shader(name): return (SHADERS / name).read_text()
        self.scene = c.program(vertex_shader=shader('stage.vert'),fragment_shader=shader('stage.frag'))
        self.shadow = c.program(vertex_shader=shader('shadow.vert'),fragment_shader='#version 330\nvoid main(){}')
        self.post = c.program(vertex_shader=shader('screen.vert'),fragment_shader=shader('finish.frag'))
        self.quad = c.vertex_array(self.post,[])
        self.batches = {}
        for kind in ('box','ball','wedge','cone','card'):
            vertices,indices = mesh(kind)
            vbo,ibo = c.buffer(vertices),c.buffer(indices)
            buf = c.buffer(reserve=4096*24*4,dynamic=True)
            def vao(program):
                data = [(vbo,'3f 3f','point','normal'),
                        (buf,'4f 4f 4f 4f 4f 4f /i','r0','r1','r2','r3','tint','mat')]
                return c.vertex_array(program,data,ibo,index_element_size=2,skip_errors=True)
            self.batches[kind] = ([],buf,vao(self.scene),vao(self.shadow))
        self.ids = {}
        self.tex = c.texture_array((768,768,len(images)+max(extra_textures,4)),4)
        for k,im in images.items(): self.image(k,im)
        self.tex.filter = (gl.LINEAR,gl.LINEAR)
        self.shadowmap = c.depth_texture((3072,3072))
        self.shadowmap.repeat_x = self.shadowmap.repeat_y = False
        self.sun = c.framebuffer(depth_attachment=self.shadowmap)
        self.color = c.texture(self.size,4,dtype='f2')
        self.depth = c.depth_texture(self.size)
        self.depth.compare_func = ''
        for tex in (self.color,self.depth): tex.repeat_x = tex.repeat_y = False
        self.base = c.framebuffer([self.color],self.depth)
        self.ms = c.framebuffer([c.renderbuffer(self.size,4,samples=4,dtype='f2')],c.depth_renderbuffer(self.size,samples=4))
        self.screen = c.framebuffer([c.texture(self.size,4)])
        self.label = c.texture((1024,128),4)
        self.scene['images'] = 0
        self.scene['shadows'] = 1
        self.post['base'] = 2
        self.post['zmap'] = 3
        self.post['label'] = 4
        self.default_style = 'roblox'
        self.clear()

    def image(self,key,im):
        idx = self.ids.setdefault(key,len(self.ids))
        pixels = im.convert('RGBA').resize((768,768),Image.Resampling.LANCZOS)
        self.tex.write(pixels.tobytes(),viewport=(0,0,idx,768,768,1))

    def clear(self):
        for rows,*_ in self.batches.values(): rows.clear()
        self.night = self.flash = self.shiver = self.time = 0.
        self.brightness = 1.
        self.caption = (0.,0.)
        self.lights = []
        self.apply_style(getattr(self, 'default_style', 'roblox'))

    def apply_style(self, style='roblox'):
        self.style = style
        if style == 'lowpoly':
            self.vertex_snap = 190.
            self.tex_quant = 144.
            self.fog_density = .045
            self.fog_color = (-1., -1., -1.)
            self.retro = (360., .75, .22, .08)
        elif style == 'analog':
            self.vertex_snap = 160.
            self.tex_quant = 128.
            self.fog_density = .075
            self.fog_color = (.02, .03, .04)
            self.retro = (300., .85, .36, .32)
        else:
            self.vertex_snap = 0.
            self.tex_quant = 0.
            self.fog_density = .024
            self.fog_color = (-1., -1., -1.)
            self.retro = (0., 0., 0., 0.)

    def light(self,pos,color='#ffffff',radius=8.,intensity=1.):
        if len(self.lights) < 4:
            r,g,b = rgb(color)
            self.lights.append(((*pos,float(radius)),(r,g,b,float(intensity))))

    def add(self,kind,parent,pos,size,detail,color,rot,glow,rough=.65,metal=0.):
        m = parent @ transform(pos,rot)
        self.batches[kind][0].append((*m[0],*m[1],*m[2],*size,detail,*color,glow,rough,metal,0.,0.))

    def box(self,parent,pos,size,color,radius=.04,rot=(0,0,0),glow=0,rough=.65,metal=0.):
        self.add('box',parent,pos,size,min(radius,min(size)*.499),rgb(color),rot,glow,rough,metal)

    def ball(self,parent,pos,size,color,rot=(0,0,0),glow=0,rough=.65,metal=0.):
        self.add('ball',parent,pos,size,-1,rgb(color),rot,glow,rough,metal)

    def wedge(self,parent,pos,size,color,rot=(0,0,0),glow=0,rough=.85,metal=0.):
        self.add('wedge',parent,pos,size,0.,rgb(color),rot,glow,rough,metal)

    def cone(self,parent,pos,size,color,rot=(0,0,0),glow=0,rough=.85,metal=0.):
        self.add('cone',parent,pos,size,0.,rgb(color),rot,glow,rough,metal)

    def card(self,parent,pos,size,texture,rot=(0,0,0),glow=0,rough=.65,metal=0.):
        self.add('card',parent,pos,(*size,0),-2-self.ids[texture],(1,1,1),rot,glow,rough,metal)

    def camera(self,aim,width,yaw=0,pitch=0,roll=0,lens=1.42):
        self.focus = width*lens
        center = np.array(aim,'f4')
        self.eye = center + rotation(-pitch,yaw,0)[:3,2]*self.focus
        n,f = .06,90.
        a = self.size[0]/self.size[1]
        if a > 1.0:
            # Preserve vertical headroom in landscape 16:9 instead of zooming tightly onto heads.
            m11 = 2*lens*.78
            m00 = m11/a
        else:
            m00 = 2*lens
            m11 = 2*lens*a
        projection = np.array([[m00,0,0,0],[0,m11,0,0],
                               [0,0,-(f+n)/(f-n),-2*f*n/(f-n)],[0,0,-1,0]],'f4')
        self.vp = projection @ view(self.eye,center,roll)
        self.center = center

    def render(self):
        c = self.ctx
        def matrix(p,k,m): p[k].write(m.T.copy().tobytes())
        light = normalize(np.array([-6,10,5],'f4'))
        sunvp = np.diag(np.array([1/10,1/10,-1/32,1],'f4')) @ view(self.center+light*16,self.center)
        sunvp[2,3] -= .5
        for p in (self.scene,self.shadow): matrix(p,'sunvp',sunvp)
        matrix(self.scene,'vp',self.vp)
        self.scene['vertex_snap'] = float(self.vertex_snap)
        self.scene['eye'] = tuple(self.eye)
        self.scene['night'] = self.night
        self.scene['tex_quant'] = float(self.tex_quant)
        self.scene['fog_density'] = float(self.fog_density)
        self.scene['fog_color'] = tuple(self.fog_color)
        self.scene['light'] = tuple(light)
        self.scene['light_count'] = len(self.lights)
        lpos = [p for p,_ in self.lights] + [(0.,0.,0.,1.)]*(4-len(self.lights))
        lcol = [c for _,c in self.lights] + [(0.,0.,0.,0.)]*(4-len(self.lights))
        self.scene['light_pos'].write(np.asarray(lpos,dtype='f4').tobytes())
        self.scene['light_col'].write(np.asarray(lcol,dtype='f4').tobytes())
        self.tex.use(0); self.shadowmap.use(1)
        self.sun.use(); self.sun.clear(depth=1)
        c.enable_only(gl.DEPTH_TEST)
        for kind,(rows,buf,_,shadow) in self.batches.items():
            if not rows: continue
            buf.write(np.asarray(rows,dtype='f4'))
            if kind != 'card': shadow.render(instances=len(rows))
        self.ms.use(); self.ms.clear(.1,.22,.45,1,depth=1)
        for rows,_,vao,_ in self.batches.values():
            if rows: vao.render(instances=len(rows))
        c.copy_framebuffer(self.base,self.ms)
        self.screen.use(); c.enable_only(0)
        self.color.use(2); self.depth.use(3); self.label.use(4)
        self.post['params'] = self.focus,self.night,self.brightness,self.flash
        self.post['retro'] = tuple(self.retro)
        self.post['clock'] = self.time,self.shiver
        self.post['caption'] = self.caption
        self.quad.render(vertices=3)
        return self.screen.read(components=3,alignment=1)

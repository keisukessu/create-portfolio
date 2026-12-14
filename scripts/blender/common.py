"""Shared helpers for the Melbourne Coffee Lab Blender models.

Units are metres, Z is up, the front of every prop faces -Y.
Every material stays inside Principled BSDF inputs that glTF can export.
"""
import math
import os

import bmesh
import bpy
from mathutils import Vector


def reset():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    s = bpy.context.scene
    s.unit_settings.system = 'METRIC'
    return s


def lin(hex_color):
    """sRGB hex → linear RGB tuple."""
    h = hex_color.lstrip('#')
    out = []
    for i in (0, 2, 4):
        c = int(h[i:i + 2], 16) / 255
        out.append(c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4)
    return tuple(out)


_MATS = {}


def mat(name, color, metal=0.0, rough=0.5, coat=0.0, coat_rough=0.1, trans=0.0, ior=1.45, emit=None, emit_strength=0.0):
    if name in _MATS:
        return _MATS[name]
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    b = m.node_tree.nodes['Principled BSDF']
    b.inputs['Base Color'].default_value = (*lin(color), 1)
    b.inputs['Metallic'].default_value = metal
    b.inputs['Roughness'].default_value = rough
    b.inputs['Coat Weight'].default_value = coat
    b.inputs['Coat Roughness'].default_value = coat_rough
    b.inputs['Transmission Weight'].default_value = trans
    b.inputs['IOR'].default_value = ior
    if emit:
        b.inputs['Emission Color'].default_value = (*lin(emit), 1)
        b.inputs['Emission Strength'].default_value = emit_strength
    _MATS[name] = m
    return m


def collection(name):
    c = bpy.data.collections.get(name) or bpy.data.collections.new(name)
    if c.name not in bpy.context.scene.collection.children:
        bpy.context.scene.collection.children.link(c)
    return c


def _mark_sharp(me, angle_deg):
    """Split shading at creases so long faces don't inherit corner-averaged normals
    (this is what made the glass hopper render like a mirror)."""
    bm = bmesh.new()
    bm.from_mesh(me)
    lim = math.radians(angle_deg)
    for e in bm.edges:
        if len(e.link_faces) == 2 and e.calc_face_angle(0) > lim:
            e.smooth = False
    bm.to_mesh(me)
    bm.free()


def _finish(obj, material, coll, smooth=True, bevel=0.0, segments=4, harden=True):
    if material:
        obj.data.materials.clear()
        obj.data.materials.append(material)
    if smooth:
        for p in obj.data.polygons:
            p.use_smooth = True
        _mark_sharp(obj.data, 30)
    if bevel > 0:
        mod = obj.modifiers.new('Bevel', 'BEVEL')
        mod.width = bevel
        mod.segments = segments
        mod.limit_method = 'ANGLE'
        mod.angle_limit = math.radians(40)
        mod.harden_normals = harden
    for c in obj.users_collection:
        c.objects.unlink(obj)
    coll.objects.link(obj)
    return obj


def _mesh_obj(name, bm):
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    obj = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(obj)
    return obj


def box(name, size, loc, material, coll, bevel=0.0, segments=4, rot=(0, 0, 0)):
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    bmesh.ops.scale(bm, vec=Vector(size), verts=bm.verts)
    obj = _mesh_obj(name, bm)
    obj.location = loc
    obj.rotation_euler = rot
    return _finish(obj, material, coll, smooth=bevel > 0, bevel=bevel, segments=segments)


def cyl(name, r, depth, loc, material, coll, rot=(0, 0, 0), verts=64, bevel=0.0, r2=None, segments=3):
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, segments=verts, radius1=r, radius2=r if r2 is None else r2, depth=depth)
    obj = _mesh_obj(name, bm)
    obj.location = loc
    obj.rotation_euler = rot
    _finish(obj, material, coll, smooth=True, bevel=bevel, segments=segments)
    return obj


def sphere(name, r, loc, material, coll, scale=(1, 1, 1), segs=48, rings=24):
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=segs, v_segments=rings, radius=r)
    obj = _mesh_obj(name, bm)
    obj.location = loc
    obj.scale = scale
    return _finish(obj, material, coll, smooth=True)


def torus(name, major, minor, loc, material, coll, rot=(0, 0, 0), seg=64, minor_seg=16):
    bm = bmesh.new()
    verts_ring = []
    for i in range(seg):
        a = 2 * math.pi * i / seg
        ring = []
        for j in range(minor_seg):
            b = 2 * math.pi * j / minor_seg
            x = (major + minor * math.cos(b)) * math.cos(a)
            y = (major + minor * math.cos(b)) * math.sin(a)
            z = minor * math.sin(b)
            ring.append(bm.verts.new((x, y, z)))
        verts_ring.append(ring)
    for i in range(seg):
        for j in range(minor_seg):
            a = verts_ring[i][j]
            b = verts_ring[(i + 1) % seg][j]
            c = verts_ring[(i + 1) % seg][(j + 1) % minor_seg]
            d = verts_ring[i][(j + 1) % minor_seg]
            bm.faces.new((a, b, c, d))
    obj = _mesh_obj(name, bm)
    obj.location = loc
    obj.rotation_euler = rot
    return _finish(obj, material, coll, smooth=True)


def lathe(name, profile, loc, material, coll, rot=(0, 0, 0), steps=96):
    """profile: list of (radius, z) from the axis outwards and back; revolved around Z."""
    bm = bmesh.new()
    vs = [bm.verts.new((r, 0, z)) for r, z in profile]
    edges = [bm.edges.new((vs[i], vs[i + 1])) for i in range(len(vs) - 1)]
    bmesh.ops.spin(bm, geom=vs + edges, cent=(0, 0, 0), axis=(0, 0, 1), angle=2 * math.pi, steps=steps, use_merge=True)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-6)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    obj = _mesh_obj(name, bm)
    obj.location = loc
    obj.rotation_euler = rot
    return _finish(obj, material, coll, smooth=True)


def tube(name, points, radius, material, coll, resolution=24, bevel_res=8):
    """A bent tube along a smooth curve through `points`, converted to a mesh."""
    cu = bpy.data.curves.new(name, 'CURVE')
    cu.dimensions = '3D'
    cu.resolution_u = resolution
    cu.bevel_depth = radius
    cu.bevel_resolution = bevel_res
    cu.use_fill_caps = True
    sp = cu.splines.new('BEZIER')
    sp.bezier_points.add(len(points) - 1)
    for bp, p in zip(sp.bezier_points, points):
        bp.co = p
        bp.handle_left_type = bp.handle_right_type = 'AUTO'
    obj = bpy.data.objects.new(name, cu)
    bpy.context.scene.collection.objects.link(obj)
    bpy.context.view_layer.objects.active = obj
    for o in bpy.context.selected_objects:
        o.select_set(False)
    obj.select_set(True)
    bpy.ops.object.convert(target='MESH')
    obj = bpy.context.view_layer.objects.active
    return _finish(obj, material, coll, smooth=True)


def text(name, body, size, loc, material, coll, rot=(math.radians(90), 0, 0), extrude=0.0004):
    cu = bpy.data.curves.new(name, 'FONT')
    cu.body = body
    cu.size = size
    cu.extrude = extrude
    cu.align_x = 'CENTER'
    cu.align_y = 'CENTER'
    cu.space_character = 1.15
    obj = bpy.data.objects.new(name, cu)
    bpy.context.scene.collection.objects.link(obj)
    obj.location = loc
    obj.rotation_euler = rot
    bpy.context.view_layer.objects.active = obj
    for o in bpy.context.selected_objects:
        o.select_set(False)
    obj.select_set(True)
    bpy.ops.object.convert(target='MESH')
    obj = bpy.context.view_layer.objects.active
    return _finish(obj, material, coll, smooth=False)


def parent_all(coll, root_name):
    root = bpy.data.objects.new(root_name, None)
    coll.objects.link(root)
    for o in list(coll.objects):
        if o is not root and o.parent is None:
            o.parent = root
    return root


def export_glb(coll, path):
    for o in bpy.context.scene.objects:
        o.select_set(o.name in coll.all_objects)
    bpy.ops.export_scene.gltf(
        filepath=path, export_format='GLB', use_selection=True, export_apply=True,
        export_yup=True, export_draco_mesh_compression_enable=True,
        export_draco_mesh_compression_level=6,
    )


def stage(scene, wall_y=0.45, counter_hex='#B9997C', wall_hex='#EFE2D3'):
    """Counter + wall + soft studio light, for preview renders only (never exported)."""
    c = collection('stage')
    box('counter', (3.0, 1.6, 0.04), (0, 0.1, -0.02), mat('st_counter', counter_hex, rough=0.7), c, bevel=0.006)
    box('wall', (3.0, 0.02, 1.6), (0, wall_y, 0.8), mat('st_wall', wall_hex, rough=0.95), c)

    def area(name, loc, size, power, hex_color, target=(0, -0.05, 0.2)):
        ld = bpy.data.lights.new(name, 'AREA')
        ld.shape = 'DISK'
        ld.size = size
        ld.energy = power
        ld.color = lin(hex_color)
        o = bpy.data.objects.new(name, ld)
        c.objects.link(o)
        o.location = loc
        d = Vector(target) - Vector(loc)
        o.rotation_euler = d.to_track_quat('-Z', 'Y').to_euler()
        return o

    area('key', (-0.9, -0.9, 1.2), 1.4, 160, '#FFE6CC')
    area('fill', (1.0, -0.7, 0.5), 1.6, 45, '#FFF4EA')
    area('rim', (0.4, 0.9, 1.0), 0.8, 70, '#FFF0E0')
    w = bpy.data.worlds.new('world')
    w.use_nodes = True
    bg = w.node_tree.nodes['Background']
    bg.inputs['Color'].default_value = (*lin('#F6EDE3'), 1)
    bg.inputs['Strength'].default_value = 0.35
    scene.world = w
    return c


def camera_and_render(scene, cam_loc, target, lens, out_path, res=(1400, 1000), samples=96):
    cd = bpy.data.cameras.new('cam')
    cd.lens = lens
    cam = bpy.data.objects.new('cam', cd)
    scene.collection.objects.link(cam)
    cam.location = cam_loc
    d = Vector(target) - Vector(cam_loc)
    cam.rotation_euler = d.to_track_quat('-Z', 'Y').to_euler()
    scene.camera = cam
    scene.render.engine = 'CYCLES'
    try:
        prefs = bpy.context.preferences.addons['cycles'].preferences
        prefs.compute_device_type = 'METAL'
        prefs.get_devices()
        for dev in prefs.devices:
            dev.use = True
        scene.cycles.device = 'GPU'
    except Exception:
        scene.cycles.device = 'CPU'
    scene.cycles.samples = samples
    scene.cycles.use_denoising = True
    scene.render.resolution_x, scene.render.resolution_y = res
    scene.view_settings.view_transform = os.environ.get('VIEW', 'AgX')
    if scene.view_settings.view_transform == 'AgX':
        scene.view_settings.look = os.environ.get('LOOK', 'AgX - Medium High Contrast')
    scene.view_settings.exposure = float(os.environ.get('EXPOSURE', 0))
    scene.render.filepath = out_path
    bpy.ops.render.render(write_still=True)


# ---------------------------------------------------------------------------
# Generated textures (written into the GLB) and helpers for realism
# ---------------------------------------------------------------------------
import numpy as np  # noqa: E402  (bundled with Blender)

TEX_DIR = None  # set by the build script; generated PNGs are saved here too


def _tileable_noise(n, octaves=5, seed=0):
    """Smooth tileable 2D noise in [0, 1] built from random Fourier terms."""
    rng = np.random.default_rng(seed)
    y, x = np.mgrid[0:n, 0:n] / n
    acc = np.zeros((n, n))
    amp = 1.0
    for o in range(octaves):
        f = 2 ** o
        for _ in range(3):
            kx, ky = rng.integers(-f, f + 1, 2)
            ph = rng.uniform(0, 2 * np.pi)
            acc += amp * np.sin(2 * np.pi * (kx * x + ky * y) + ph)
        amp *= 0.55
    acc -= acc.min()
    return acc / acc.max()


def _save_image(name, rgb, non_color=False):
    n = rgb.shape[0]
    img = bpy.data.images.new(name, n, n, alpha=False)
    if non_color:  # must be set before writing pixels, or Blender clears the buffer
        img.colorspace_settings.name = 'Non-Color'
    px = np.ones((n, n, 4), dtype=np.float32)
    px[..., :3] = rgb
    img.pixels.foreach_set(px.ravel())
    if TEX_DIR:
        os.makedirs(TEX_DIR, exist_ok=True)
        img.filepath_raw = os.path.join(TEX_DIR, name + '.png')
        img.file_format = 'PNG'
        img.save()
    img.pack()
    return img


def wood_image(name, dark, light, n=1024, seed=3, warp_amt=2.5, rings_n=14, ring_w=0.65):
    """Wood grain running along V. Colours are sRGB hex; pixels are stored linear."""
    y, x = np.mgrid[0:n, 0:n] / n
    warp = _tileable_noise(n, 5, seed) * warp_amt
    rings = 0.5 + 0.5 * np.sin(2 * np.pi * (x * rings_n + warp))
    fine = _tileable_noise(n, 6, seed + 7)
    rng = np.random.default_rng(seed)
    pores = np.tile(rng.random((1, n)), (n, 1)) * 0.5 + 0.5 * _tileable_noise(n, 7, seed + 13)
    t = np.clip(ring_w * rings ** 2.2 + (1 - ring_w) * (0.6 * fine + 0.4 * pores), 0, 1)[..., None]
    a, b = np.array(lin(dark)), np.array(lin(light))
    return _save_image(name, a * (1 - t) + b * t)


def brushed_rough_image(name, base=0.3, spread=0.08, n=1024, seed=11):
    """Fine streaks along U, stored in G (roughness) and B (metalness = 1) for glTF."""
    rng = np.random.default_rng(seed)
    rows = rng.normal(0, 1, n)
    k = np.exp(-np.linspace(-2, 2, 9) ** 2)
    rows = np.convolve(np.concatenate([rows[-4:], rows, rows[:4]]), k / k.sum(), 'valid')
    streak = np.tile(rows[:, None], (1, n)) + 0.35 * (_tileable_noise(n, 4, seed) - 0.5)
    streak = (streak - streak.mean()) / (streak.std() + 1e-6)
    r = np.clip(base + spread * 0.5 * streak, 0.05, 1)
    rgb = np.stack([np.ones_like(r), r, np.ones_like(r)], -1)
    return _save_image(name, rgb, non_color=True)


def textured_mat(name, color='#FFFFFF', color_img=None, mr_img=None, metal=0.0, rough=0.5,
                 coat=0.0, coat_rough=0.1, aniso=0.0):
    """Principled BSDF fed by image textures in a glTF-exportable layout."""
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    b = nt.nodes['Principled BSDF']
    b.inputs['Base Color'].default_value = (*lin(color), 1)
    b.inputs['Metallic'].default_value = metal
    b.inputs['Roughness'].default_value = rough
    b.inputs['Coat Weight'].default_value = coat
    b.inputs['Coat Roughness'].default_value = coat_rough
    if aniso:
        b.inputs['Anisotropic'].default_value = aniso
    if color_img:
        t = nt.nodes.new('ShaderNodeTexImage')
        t.image = color_img
        nt.links.new(t.outputs['Color'], b.inputs['Base Color'])
    if mr_img:
        t = nt.nodes.new('ShaderNodeTexImage')
        t.image = mr_img
        sep = nt.nodes.new('ShaderNodeSeparateColor')
        nt.links.new(t.outputs['Color'], sep.inputs['Color'])
        nt.links.new(sep.outputs['Green'], b.inputs['Roughness'])
        nt.links.new(sep.outputs['Blue'], b.inputs['Metallic'])
    _MATS[name] = m
    return m


def uv_unwrap(objs, scale=1.0):
    """Smart-project UVs so the generated textures land at a consistent texel size."""
    for o in bpy.context.selected_objects:
        o.select_set(False)
    for o in objs:
        if o.type != 'MESH':
            continue
        bpy.context.view_layer.objects.active = o
        o.select_set(True)
        bpy.ops.object.mode_set(mode='EDIT')
        bpy.ops.mesh.select_all(action='SELECT')
        bpy.ops.uv.smart_project(angle_limit=math.radians(60), island_margin=0.01, scale_to_bounds=False)
        bpy.ops.object.mode_set(mode='OBJECT')
        if scale != 1.0:
            for loop in o.data.uv_layers.active.data:
                loop.uv = loop.uv * scale
        o.select_set(False)


def knurled(name, r, depth, loc, material, coll, rot=(0, 0, 0), ridges=36, ridge_depth=0.06, bevel=0.0):
    """Cylinder whose side alternates radius to form grip ridges."""
    seg = ridges * 4
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, segments=seg, radius1=r, radius2=r, depth=depth)
    for v in bm.verts:
        a = math.atan2(v.co.y, v.co.x)
        rr = math.hypot(v.co.x, v.co.y)
        if rr > r * 0.5:
            k = 1 - ridge_depth * (0.5 + 0.5 * math.cos(a * ridges))
            v.co.x *= k
            v.co.y *= k
    obj = _mesh_obj(name, bm)
    obj.location = loc
    obj.rotation_euler = rot
    return _finish(obj, material, coll, smooth=True, bevel=bevel, segments=3)


# ---------------------------------------------------------------------------
# Beans, discs with planar UVs, latte-art textures, transparent renders
# ---------------------------------------------------------------------------
def bean_mesh(name, segs=40, rings=28):
    """Roasted coffee bean, 11 × 8 × 6 mm, flat face toward +Z with an S-shaped centre crease."""
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=segs, v_segments=rings, radius=1.0)
    for v in bm.verts:
        x, y, z = v.co.x * 0.0040, v.co.y * 0.0055, v.co.z * 0.0032
        if v.co.z > 0:
            z *= 0.72
            cx = 0.0005 * math.sin(v.co.y * 2.4)
            d = (x - cx) / 0.00048
            z -= 0.0011 * math.exp(-d * d) * (1 - abs(v.co.y) ** 6)
        v.co = (x, y, z)
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    for p in me.polygons:
        p.use_smooth = True
    return me


def disc(name, r, loc, material, coll, segs=96):
    """Flat disc facing +Z with planar UVs spanning [0, 1] across the diameter."""
    bm = bmesh.new()
    uv = bm.loops.layers.uv.new('UVMap')
    centre = bm.verts.new((0, 0, 0))
    ring = [bm.verts.new((r * math.cos(2 * math.pi * i / segs), r * math.sin(2 * math.pi * i / segs), 0)) for i in range(segs)]
    for i in range(segs):
        f = bm.faces.new((centre, ring[i], ring[(i + 1) % segs]))
        for loop in f.loops:
            loop[uv].uv = (loop.vert.co.x / (2 * r) + 0.5, loop.vert.co.y / (2 * r) + 0.5)
    obj = _mesh_obj(name, bm)
    obj.location = loc
    return _finish(obj, material, coll, smooth=False)


def _grid(n):
    y, x = np.mgrid[0:n, 0:n]
    return (x / (n - 1)) * 2 - 1, (y / (n - 1)) * 2 - 1


def _ss(e0, e1, v):
    t = np.clip((v - e0) / (e1 - e0), 0, 1)
    return t * t * (3 - 2 * t)


def _heart(x, y, cx=0.0, cy=0.0, s=0.5):
    u, v = (x - cx) / s, (y - cy) / s
    f = (u * u + v * v - 1) ** 3 - u * u * v ** 3
    return _ss(0.02, -0.02, f)


def _crescent(x, y, cy, w, h, lift):
    a = ((x / w) ** 2 + ((y - cy) / h) ** 2)
    b = ((x / (w * 0.92)) ** 2 + ((y - cy - lift) / (h * 1.05)) ** 2)
    return _ss(1.04, 0.96, a) * _ss(0.96, 1.04, b)


def art_image(kind, n=1024, seed=5):
    """Top-surface texture for a drink. kind: crema, dot, heart, heart_small, heart_small_choc,
    rosetta, tulip, cocoa, foam."""
    x, y = _grid(n)
    rr = np.sqrt(x * x + y * y)
    noise = _tileable_noise(n, 6, seed)
    crema_c = np.array(lin('#B47440')); crema_edge = np.array(lin('#7A4422'))
    if kind == 'heart_small_choc':
        crema_c = np.array(lin('#7A4426')); crema_edge = np.array(lin('#4E2A16'))
    milk = np.array(lin('#F7EEE2'))
    t_edge = _ss(0.55, 1.0, rr)[..., None]
    base = crema_c * (1 - t_edge) + crema_edge * t_edge
    base = base * (0.9 + 0.2 * noise[..., None])
    m = np.zeros((n, n))
    if kind == 'crema':
        tiger = _ss(0.55, 0.75, _tileable_noise(n, 7, seed + 3))
        base = base * (1 - 0.25 * tiger[..., None]) + np.array(lin('#D39A5E')) * 0.25 * _ss(0.6, 0.0, rr)[..., None]
    elif kind == 'dot':
        m = _ss(0.3, 0.26, np.sqrt(x * x + (y + 0.05) ** 2))
    elif kind in ('heart', 'heart_small', 'heart_small_choc'):
        s = 0.5 if kind == 'heart' else 0.3
        m = _heart(x, y, 0, -0.08, s)
        m = np.maximum(m, _ss(0.012, 0.0, np.abs(x)) * (y > -0.08 - s * 0.6) * (y < -0.08 + s * 1.25))
    elif kind == 'rosetta':
        for i in range(9):
            cy = -0.55 + i * 0.12
            m = np.maximum(m, _crescent(x, y, cy, 0.6 - i * 0.05, 0.16, -0.07))
        m = np.maximum(m, _heart(x, y, 0, 0.66, 0.13))
        m = np.maximum(m, _ss(0.01, 0.0, np.abs(x)) * (y > -0.72) * (y < 0.62))
    elif kind == 'tulip':
        # three stacked hearts, each pushed into the one below, with a thin crema groove between them
        for cy, sc in ((-0.32, 0.36), (0.04, 0.28), (0.34, 0.2)):
            groove = _heart(x, y, 0, cy - 0.02, sc * 1.13)
            m = m * (1 - groove) + _heart(x, y, 0, cy, sc)
        m = np.maximum(m, _ss(0.01, 0.0, np.abs(x)) * (y > -0.62) * (y < 0.5))
    elif kind in ('cocoa', 'foam'):
        m = _ss(0.97, 0.93, rr)
    m = m * _ss(1.0, 0.9, rr)
    rim = _ss(0.88, 0.96, rr) * (kind not in ('crema',))
    m = np.maximum(m, rim * 0.85)
    img = base * (1 - m[..., None]) + milk * m[..., None]
    if kind == 'cocoa':
        rng = np.random.default_rng(seed)
        dust = (rng.random((n, n)) < 0.8 * _ss(0.8, 0.05, rr) * (0.6 + 0.4 * noise)).astype(float)
        img = img * (1 - 0.92 * dust[..., None]) + np.array(lin('#7A4226')) * 0.92 * dust[..., None]
    return _save_image('tx_art_' + kind, np.clip(img, 0, 1))


def render_transparent(scene, cam_loc, target, lens, out_path, res=(768, 768), samples=64):
    scene.render.film_transparent = True
    camera_and_render(scene, cam_loc, target, lens, out_path, res=res, samples=samples)


# ---------------------------------------------------------------------------
# Review helpers (added after the Melbourne Coffee Lab run)
# ---------------------------------------------------------------------------
def show_only(keep_names, candidate_names):
    """Hide every candidate object except `keep_names` from the render.
    Match by object NAME sets captured right after building each group:
    toggling via collection.all_objects proved unreliable after exports."""
    for o in bpy.context.scene.objects:
        if o.name in candidate_names:
            o.hide_render = o.name not in keep_names


def shadow_catcher(size=1.2):
    """Ground plane that keeps only the shadow in transparent renders (menu thumbnails etc.)."""
    bpy.ops.mesh.primitive_plane_add(size=size, location=(0, 0, 0))
    p = bpy.context.active_object
    p.is_shadow_catcher = True
    s = bpy.context.scene
    s.render.film_transparent = True
    s.render.image_settings.color_mode = 'RGBA'
    return p


def contact_sheet(paths, cols, out_path, bg_hex=None, tile=None):
    """Tile rendered PNGs into one review image. Transparent tiles are composited over bg_hex.
    Show the user whole objects from several angles; a single 3/4 view or a close-up alone
    makes them ask whether they are seeing everything."""
    tiles = []
    for p in paths:
        im = bpy.data.images.load(p)
        if tile:
            im.scale(*tile)
        a = np.array(im.pixels[:], dtype=np.float32).reshape(im.size[1], im.size[0], 4)
        if bg_hex:
            bg = np.array(lin(bg_hex), dtype=np.float32)
            a = np.concatenate([a[..., :3] * a[..., 3:4] + bg * (1 - a[..., 3:4]), np.ones_like(a[..., :1])], -1)
        tiles.append(a)
    rows = [np.concatenate(tiles[i:i + cols], 1) for i in range(0, len(tiles), cols)]
    w = rows[0].shape[1]
    rows = [r if r.shape[1] == w else np.concatenate([r, np.ones((r.shape[0], w - r.shape[1], 4), np.float32)], 1) for r in rows]
    sheet = np.concatenate(rows[::-1], 0)  # Blender pixel rows run bottom-up
    out = bpy.data.images.new('contact_sheet', sheet.shape[1], sheet.shape[0])
    out.pixels.foreach_set(sheet.astype(np.float32).ravel())
    out.filepath_raw = out_path
    out.file_format = 'PNG'
    out.save()
    return out_path

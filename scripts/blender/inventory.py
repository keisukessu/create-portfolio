"""List every GLB under a folder: size on disk, bounding box in three.js (Y-up) metres, node names.

  blender -b -P inventory.py -- <models_dir> [out.json]

Paste the result into the prompt's asset table so node names and sizes are exact, not remembered.
"""
import glob
import json
import os
import sys

import bpy
from mathutils import Vector

argv = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else []
root = os.path.abspath(argv[0] if argv else '.')
res = {}
for path in sorted(glob.glob(os.path.join(root, '**', '*.glb'), recursive=True)):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=path)
    meshes = [o for o in bpy.data.objects if o.type == 'MESH']
    if not meshes:
        continue
    pts = [o.matrix_world @ Vector(c) for o in meshes for c in o.bound_box]
    mn = [min(p[i] for p in pts) for i in range(3)]
    mx = [max(p[i] for p in pts) for i in range(3)]
    tris = 0
    for o in meshes:
        o.data.calc_loop_triangles()
        tris += len(o.data.loop_triangles)
    res[os.path.relpath(path, root)] = dict(
        kb=round(os.path.getsize(path) / 1024),
        size_m_xyz_threejs=[round(mx[0] - mn[0], 3), round(mx[2] - mn[2], 3), round(mx[1] - mn[1], 3)],
        tris=tris,
        nodes=sorted({o.name.split('.')[0] for o in meshes}),
    )
text = json.dumps(res, ensure_ascii=False, indent=1)
if len(argv) > 1:
    open(argv[1], 'w').write(text)
print('INVENTORY_JSON_BEGIN\n' + text + '\nINVENTORY_JSON_END')

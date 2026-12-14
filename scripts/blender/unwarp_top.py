"""Straighten the oval top of a drink in a photo into a circular, top-down texture.
usage: Blender -b --python tools/unwarp_top.py -- in.png out.png cx cy a b [size]
cx, cy: centre of the oval in image pixels; a, b: half width and half height of the oval.
A simple perspective term makes the near (lower) half a little larger, as in the photo."""
import sys, bpy, numpy as np
args = sys.argv[sys.argv.index('--') + 1:]
src, dst = args[0], args[1]
cx, cy, a, b = map(float, args[2:6])
N = int(args[6]) if len(args) > 6 else 1024
im = bpy.data.images.load(src)
W, H = im.size
px = np.array(im.pixels[:], dtype=np.float32).reshape(H, W, 4)  # rows bottom-up
v, u = np.mgrid[0:N, 0:N]
u = (u + 0.5) / N * 2 - 1           # -1 left .. 1 right
v = (v + 0.5) / N * 2 - 1           # -1 bottom of output .. 1 top
r = np.sqrt(u * u + v * v)
# output bottom (v=-1) = near edge = photo's lower edge; perspective: near half ~8 % larger
persp = 1 + 0.08 * (-v)
x = cx + u * a * persp
y_img = cy - v * b * (1 + 0.04 * (-v))  # image y grows downward
# bilinear sample (pixels are stored bottom-up)
yy = (H - 1) - y_img
x0 = np.clip(np.floor(x).astype(int), 0, W - 2); y0 = np.clip(np.floor(yy).astype(int), 0, H - 2)
fx = np.clip(x - x0, 0, 1)[..., None]; fy = np.clip(yy - y0, 0, 1)[..., None]
c = (px[y0, x0] * (1 - fx) * (1 - fy) + px[y0, x0 + 1] * fx * (1 - fy) + px[y0 + 1, x0] * (1 - fx) * fy + px[y0 + 1, x0 + 1] * fx * fy)
# outside the circle: the rim colour, so mip levels near the edge don't pull in the table
edge = c[(r > 0.93) & (r < 0.97)].mean(axis=0)
c[r > 0.97] = edge
c[..., 3] = 1
out = bpy.data.images.new('out', N, N)
out.pixels.foreach_set(c.astype(np.float32).ravel())
out.filepath_raw = dst; out.file_format = 'PNG'; out.save()
print('wrote', dst)

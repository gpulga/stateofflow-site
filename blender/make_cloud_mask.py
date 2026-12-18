"""Silhouette of the dog logo -> soft cloud density map (cloud_mask.png).

Run:  blender -b -P make_cloud_mask.py -- <logo.png> <out.png>

The head's outline comes from its bright parts (white fur and the wireframe):
max-pool down, threshold, close the wireframe gaps, flood the background in from
the top/left/right edges (the neck runs off the bottom), keep the biggest piece,
then blur into a cloud, with a little of the face's light left in as density.
"""
import bpy, sys, os
import numpy as np
from collections import deque

src, out = sys.argv[sys.argv.index('--') + 1:][:2]
im = bpy.data.images.load(src)
w, h = im.size
px = np.array(im.pixels[:], dtype=np.float32).reshape(h, w, im.channels)[::-1]  # top row first
lum = px[..., :3] @ np.array([.2126, .7152, .0722], dtype=np.float32)
lum[int(h * .88):, int(w * .88):] = 0   # the generator's sparkle mark in the corner is not part of the dog

def poly_mask(pts, hh, ww):
    """even-odd fill of a polygon given in the logo's pixel coords (x, y from the top-left)"""
    yy, xx = np.mgrid[0:hh, 0:ww]
    inside = np.zeros((hh, ww), bool)
    for (x0, y0), (x1, y1) in zip(pts, pts[1:] + pts[:1]):
        if y0 == y1:
            continue
        hit = ((yy >= min(y0, y1)) & (yy < max(y0, y1))
               & (xx < x0 + (yy - y0) * (x1 - x0) / (y1 - y0)))
        inside ^= hit
    return inside

# under the jaw: background crossed by whiskers and glitch marks, which would read as head
sx, sy = w / 992, h / 1056
JAW = [(992, 770), (930, 800), (860, 830), (780, 852), (700, 874), (655, 895), (690, 1056), (992, 1056)]
lum[poly_mask([(x * sx, y * sy) for x, y in JAW], h, w)] = 0

F = 4
H, W = h // F, w // F
small = lum[:H * F, :W * F].reshape(H, F, W, F)
mx = small.max(axis=(1, 3))
avg = small.mean(axis=(1, 3))

def dilate(m, r):
    for _ in range(r):
        n = m.copy()
        n[1:] |= m[:-1]; n[:-1] |= m[1:]; n[:, 1:] |= m[:, :-1]; n[:, :-1] |= m[:, 1:]
        m = n
    return m

def erode(m, r):
    return ~dilate(~m, r)

def flood(free, seeds):
    seen = np.zeros_like(free)
    q = deque()
    for y, x in seeds:
        if free[y, x] and not seen[y, x]:
            seen[y, x] = True; q.append((y, x))
    while q:
        y, x = q.popleft()
        for yy, xx in ((y + 1, x), (y - 1, x), (y, x + 1), (y, x - 1)):
            if 0 <= yy < H and 0 <= xx < W and free[yy, xx] and not seen[yy, xx]:
                seen[yy, xx] = True; q.append((yy, xx))
    return seen

bright = mx > 0.42
R = 4
closed = dilate(bright, R)
seeds = ([(0, x) for x in range(W)] + [(y, 0) for y in range(H)] + [(y, W - 1) for y in range(H)]
         + [(H - 1, x) for x in range(W) if x < W * .06 or x > W * .74])   # bottom: only beside the neck
outside = flood(~closed, seeds)
solid = erode(~outside, R)

# biggest connected piece only (drops the little glitch marks around the head)
best, todo = None, solid.copy()
while todo.any():
    y, x = map(int, np.argwhere(todo)[0])
    comp = flood(todo, [(y, x)])
    todo &= ~comp
    if best is None or comp.sum() > best.sum():
        best = comp
mask = best.astype(np.float32)

def blur(a, r, n=3):
    for _ in range(n):
        k = 2 * r + 1
        p = np.pad(a, r, mode='edge')
        c = p.cumsum(0); a = (c[k - 1:] - np.vstack([np.zeros((1, p.shape[1])), c[:-k]]))[:, r:-r] / k
        p = np.pad(a, r, mode='edge')
        c = p.cumsum(1); a = (c[:, k - 1:] - np.hstack([np.zeros((p.shape[0], 1)), c[:, :-k]]))[r:-r] / k
    return a

# where the logo's frame cuts the head (ear, snout, neck) round the cut off instead of a straight edge
yy = np.linspace(0, 1, H)[:, None]
xx = np.linspace(0, 1, W)[None, :]
# just the head: it thins out below a line from under the ear to the chin, like a cloud's base
jaw = (600 + (xx * 992 - 40) * (235 / 840)) / 1056
mask *= np.clip((jaw + .09 - yy) / .13, 0, 1) ** 1.3 * np.clip(xx / .07, 0, 1)
# square canvas with room around the head, so the blur rounds every edge
S = int(max(H, W) * 1.25)
oy, ox = (S - H) // 2, (S - W) // 2
def place(a):
    c = np.zeros((S, S), np.float32); c[oy:oy + H, ox:ox + W] = a; return c
# outline for the shape, the face's own light for the features (white muzzle dense, glasses see-through)
light = np.clip((avg - .17) / .6, 0, 1)
can = blur(place(mask), 5) * (.4 + .6 * blur(place(light * mask), 3) / max(blur(place(light * mask), 3).max(), 1e-6))
can = np.clip(can / max(can.max(), 1e-6), 0, 1)
o = bpy.data.images.new('cloud', S, S, alpha=False, float_buffer=False)
rgba = np.repeat(can[::-1, :, None], 4, axis=2)
rgba[..., 3] = 1
o.pixels = rgba.ravel().tolist()
o.filepath_raw = out
o.file_format = 'PNG'
o.save()
print(f'mask {W}x{H} -> {S}x{S}, coverage {mask.mean():.2f}', flush=True)

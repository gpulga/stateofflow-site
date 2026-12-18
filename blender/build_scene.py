"""state_of_flow_ loop: chrome letters over a sunrise sea, rendered in Blender.

Run:  blender -b -P build_scene.py -- --res 960x540 --fps 30 --samples 16 --out /path/frames [--frames 0,120,300] [--save scene.blend]

One loop = 8 bars at 122 bpm. Frames 0..NL-1 are the loop; NL..NL+OV-1 repeat the
letters (they are periodic) over water that keeps moving, so the post step can
crossfade the sea into a seamless loop.
"""
import bpy, math, os, sys, random, zlib
from mathutils import Vector

argv = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else []
def arg(name, default):
    return argv[argv.index(name) + 1] if name in argv else default

RW, RH = map(int, arg('--res', '960x540').split('x'))
FPS = int(arg('--fps', '30'))
SAMPLES = int(arg('--samples', '16'))
OUT = arg('--out', '/tmp/sof_frames')
FRAMES = arg('--frames', 'all')
SAVE = arg('--save', '')
SUN_ROT = math.radians(float(arg('--sunrot', '21')))
SUN_EL = math.radians(float(arg('--sunel', '2.2')))
HERE = os.path.dirname(os.path.abspath(__file__))
FONT = os.path.join(HERE, 'fonts', 'Neuton-ExtraBold.ttf')

BPM = 122
BAR = 4 * 60 / BPM
LOOP_BARS = 8
NL = round(LOOP_BARS * BAR * FPS)  # frames in one loop
OV = FPS                           # overlap for the water crossfade
S = 'state_of_flow_'
K = [0, 1, 3, 7, 9, 10, 12]        # letters kept in sttfflw
N = len(S)
D = 12.0                           # distance of the letters from the camera (m)
CAM_Z = 1.6
PITCH = math.radians(5)
LENS, SENSOR = 35.0, 36.0
HALF_W = D * (SENSOR / 2) / LENS   # visible half width at the letters' distance
HALF_H = HALF_W * RH / RW
CENTER_Z = CAM_Z + D * math.tan(PITCH)

def hs(*k):
    # stable across runs (python's str hash is salted per process)
    return random.Random(zlib.crc32(repr(k).encode())).random()

def eq(x):
    x = min(1.0, max(0.0, x))
    return x * x * x * (x * (x * 6 - 15) + 10)

def sm(a, b, x):
    x = min(1.0, max(0.0, (x - a) / (b - a)))
    return x * x * (3 - 2 * x)

TAU = 2 * math.pi

# ---------------------------------------------------------------- scene
bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene
bpy.context.preferences.edit.keyframe_new_interpolation_type = 'LINEAR'
sc.render.fps = FPS
sc.frame_start, sc.frame_end = 0, NL + OV - 1
sc.render.resolution_x, sc.render.resolution_y = RW, RH
sc.render.resolution_percentage = 100
for eng in ('BLENDER_EEVEE_NEXT', 'BLENDER_EEVEE'):
    try:
        sc.render.engine = eng
        break
    except TypeError:
        pass
ee = sc.eevee
ee.taa_render_samples = SAMPLES
for k, v in (('use_raytracing', True), ('use_shadows', True), ('use_gtao', True)):
    if hasattr(ee, k):
        setattr(ee, k, v)
if hasattr(ee, 'ray_tracing_options'):
    rto = ee.ray_tracing_options
    for k, v in (('resolution_scale', '1'), ('use_denoise', True)):
        if hasattr(rto, k):
            try:
                setattr(rto, k, v)
            except TypeError:
                pass
sc.render.use_motion_blur = True
sc.render.motion_blur_shutter = 0.5
sc.view_settings.view_transform = 'AgX'
sc.view_settings.exposure = -0.4
try:
    sc.view_settings.look = 'AgX - Medium High Contrast'
except TypeError:
    pass
sc.render.image_settings.file_format = 'PNG'
sc.render.image_settings.color_depth = '8'

# ---------------------------------------------------------------- sky
world = bpy.data.worlds.new('sky')
sc.world = world
world.use_nodes = True
wn = world.node_tree.nodes
wl = world.node_tree.links
wn.clear()
sky = wn.new('ShaderNodeTexSky')
for t in ('MULTIPLE_SCATTERING', 'NISHITA'):
    try:
        sky.sky_type = t
        break
    except TypeError:
        pass
sky.sun_elevation = SUN_EL
sky.sun_rotation = SUN_ROT
for k, v in (('altitude', 30), ('air_density', 1.0), ('aerosol_density', 0.6), ('dust_density', 0.6),
             ('ozone_density', 1.0), ('sun_size', math.radians(0.9))):
    if hasattr(sky, k):
        setattr(sky, k, v)
bg = wn.new('ShaderNodeBackground')
bg.inputs['Strength'].default_value = 0.1
wo = wn.new('ShaderNodeOutputWorld')
wl.new(sky.outputs['Color'], bg.inputs['Color'])
wl.new(bg.outputs['Background'], wo.inputs['Surface'])

# sun lamp lined up with the sky's sun
sun_dir = Vector((math.sin(SUN_ROT) * math.cos(SUN_EL), math.cos(SUN_ROT) * math.cos(SUN_EL), math.sin(SUN_EL)))
ld = bpy.data.lights.new('sun', 'SUN')
ld.energy = 1.6
ld.angle = math.radians(0.9)
ld.color = (1.0, 0.72, 0.48)
lo = bpy.data.objects.new('sun', ld)
sc.collection.objects.link(lo)
lo.rotation_euler = (-sun_dir).to_track_quat('-Z', 'Y').to_euler()

# sun disc (EEVEE draws no disc from the sky texture)
bpy.ops.mesh.primitive_uv_sphere_add(segments=48, ring_count=24, radius=15000 * math.tan(math.radians(0.42)),
                                     location=sun_dir * 15000)
disc = bpy.context.active_object
disc.name = 'sun_disc'
dm = bpy.data.materials.new('sun_disc')
dm.use_nodes = True
dn = dm.node_tree
dn.nodes.clear()
de = dn.nodes.new('ShaderNodeEmission')
de.inputs['Color'].default_value = (1.0, 0.78, 0.55, 1)
de.inputs['Strength'].default_value = 40.0
do = dn.nodes.new('ShaderNodeOutputMaterial')
dn.links.new(de.outputs['Emission'], do.inputs['Surface'])
disc.data.materials.append(dm)
disc.visible_shadow = False

# ---------------------------------------------------------------- camera
cd = bpy.data.cameras.new('cam')
cd.lens, cd.sensor_width = LENS, SENSOR
cd.clip_end = 30000
cd.dof.use_dof = True
cd.dof.focus_distance = D
cd.dof.aperture_fstop = 4.0
co = bpy.data.objects.new('cam', cd)
sc.collection.objects.link(co)
co.location = (0, 0, CAM_Z)
co.rotation_euler = (math.radians(90) + PITCH, 0, 0)
sc.camera = co

# ---------------------------------------------------------------- water
def water_material(name):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    p = nt.nodes['Principled BSDF']
    p.inputs['Base Color'].default_value = (0.003, 0.016, 0.024, 1)
    p.inputs['Roughness'].default_value = 0.06
    p.inputs['IOR'].default_value = 1.333
    geo = nt.nodes.new('ShaderNodeNewGeometry')
    mp = nt.nodes.new('ShaderNodeMapping')
    mp.inputs['Scale'].default_value = (0.18, 0.45, 1.0)   # ripples stretched along the horizon
    nz = nt.nodes.new('ShaderNodeTexNoise')
    nz.noise_dimensions = '4D'
    nz.inputs['Scale'].default_value = 1.4
    nz.inputs['Detail'].default_value = 9.0
    nz.inputs['Roughness'].default_value = 0.62
    nz.inputs['Distortion'].default_value = 0.4
    bp = nt.nodes.new('ShaderNodeBump')
    bp.inputs['Strength'].default_value = 0.8
    bp.inputs['Distance'].default_value = 0.12
    nt.links.new(geo.outputs['Position'], mp.inputs['Vector'])
    nt.links.new(mp.outputs['Vector'], nz.inputs['Vector'])
    nt.links.new(nz.outputs['Fac'], bp.inputs['Height'])
    nt.links.new(bp.outputs['Normal'], p.inputs['Normal'])
    # ripples travel toward the shore and evolve
    loc, w = mp.inputs['Location'], nz.inputs['W']
    loc.default_value = (0, 0, 0); w.default_value = 0.0
    loc.keyframe_insert('default_value', frame=0); w.keyframe_insert('default_value', frame=0)
    loc.default_value = (0, 0.55 * (NL + OV) / FPS, 0); w.default_value = 0.09 * (NL + OV) / FPS
    loc.keyframe_insert('default_value', frame=NL + OV); w.keyframe_insert('default_value', frame=NL + OV)
    return m

WATER = water_material('water')
bpy.ops.mesh.primitive_plane_add(size=2, location=(0, 0, 0))
ocean = bpy.context.active_object
ocean.name = 'ocean'
om = ocean.modifiers.new('ocean', 'OCEAN')
om.geometry_mode = 'GENERATE'
# wind picked so the peak swell period is half a loop: 2 swells every 8 bars at 122 bpm
om.spatial_size = 400
om.resolution = 12
om.repeat_x = 6
om.repeat_y = 6
om.wave_scale = 0.35
om.choppiness = 0.7
om.wind_velocity = 0.877 * 9.81 / (TAU / (LOOP_BARS * BAR / 2))
om.wave_alignment = 0.55
om.wave_direction = math.radians(-90)
try:
    om.spectrum = 'PIERSON_MOSKOWITZ'
except TypeError:
    pass
om.use_normals = True
ocean.location = (-1200, -200, 0)
ocean.data.materials.append(WATER)
bpy.ops.object.shade_smooth()
om.time = 0.0
om.keyframe_insert('time', frame=0)
om.time = (NL + OV) / FPS
om.keyframe_insert('time', frame=NL + OV)

bpy.ops.mesh.primitive_plane_add(size=40000, location=(0, 0, -3.0))
far = bpy.context.active_object
far.name = 'far_sea'
far.data.materials.append(WATER)

# ---------------------------------------------------------------- hill (monte mui alto e redondo)
bpy.ops.mesh.primitive_uv_sphere_add(segments=96, ring_count=48, location=(-3600, 7000, -380))
hill = bpy.context.active_object
hill.name = 'hill'
hill.scale = (1700, 1300, 520)
bpy.ops.object.shade_smooth()
hm = bpy.data.materials.new('hill')
hm.use_nodes = True
hn = hm.node_tree
hn.nodes.clear()
dif = hn.nodes.new('ShaderNodeBsdfDiffuse')
dif.inputs['Color'].default_value = (0.012, 0.035, 0.02, 1)
emi = hn.nodes.new('ShaderNodeEmission')
emi.inputs['Color'].default_value = (0.95, 0.62, 0.45, 1)
emi.inputs['Strength'].default_value = 0.22
mix = hn.nodes.new('ShaderNodeMixShader')
mix.inputs['Fac'].default_value = 0.35
out = hn.nodes.new('ShaderNodeOutputMaterial')
hn.links.new(dif.outputs['BSDF'], mix.inputs[1])
hn.links.new(emi.outputs['Emission'], mix.inputs[2])
hn.links.new(mix.outputs['Shader'], out.inputs['Surface'])
hill.data.materials.append(hm)

# ---------------------------------------------------------------- dog cloud (shape of the logo, subtle)
CLOUD_AZ, CLOUD_EL, CLOUD_SIZE = math.radians(-15), math.radians(13), math.radians(19)
CD = 3000.0
cmask = bpy.data.images.load(os.path.join(HERE, 'cloud_mask.png'))
cmask.colorspace_settings.name = 'Non-Color'
bpy.ops.mesh.primitive_plane_add(size=1)
cloud = bpy.context.active_object
cloud.name = 'dog_cloud'
cloud.scale = (2 * CD * math.tan(CLOUD_SIZE / 2),) * 3
cloud.visible_shadow = False
cm = bpy.data.materials.new('dog_cloud')
cm.use_nodes = True
cm.surface_render_method = 'BLENDED'
ct = cm.node_tree
ct.nodes.clear()
N_ = ct.nodes.new
L_ = ct.links.new
def vmath(op, a, b=None, val=None):
    n = N_('ShaderNodeVectorMath'); n.operation = op
    L_(a, n.inputs[0])
    if b is not None: L_(b, n.inputs[1])
    if val is not None: n.inputs[1 if op != 'SCALE' else 3].default_value = val
    return n.outputs[0]
def fmath(op, a, b=None, val=None, clamp=False):
    n = N_('ShaderNodeMath'); n.operation = op; n.use_clamp = clamp
    L_(a, n.inputs[0])
    if b is not None: L_(b, n.inputs[1])
    if val is not None: n.inputs[1].default_value = val
    return n.outputs[0]
uv = N_('ShaderNodeTexCoord').outputs['UV']
drift = N_('ShaderNodeCombineXYZ')                      # slow, looping evolution of the fluff
nz1 = N_('ShaderNodeTexNoise'); nz1.inputs['Scale'].default_value = 5; nz1.inputs['Detail'].default_value = 6
L_(vmath('ADD', uv, drift.outputs[0]), nz1.inputs['Vector'])
wob = vmath('SCALE', vmath('SUBTRACT', nz1.outputs['Color'], None, (.5, .5, .5)), None, .025)
uvd = vmath('ADD', uv, wob)
def sample(vec):
    t = N_('ShaderNodeTexImage'); t.image = cmask; t.extension = 'CLIP'; t.interpolation = 'Cubic'
    L_(vec, t.inputs['Vector']); return t.outputs['Color']
m1 = sample(uvd)
m2 = sample(vmath('ADD', uvd, None, (.03, -.022, 0)))  # a step toward the low sun on the right
nz2 = N_('ShaderNodeTexNoise'); nz2.inputs['Scale'].default_value = 11; nz2.inputs['Detail'].default_value = 8
nz2.inputs['Roughness'].default_value = .62
L_(vmath('ADD', vmath('SCALE', uv, None, 1.0), drift.outputs[0]), nz2.inputs['Vector'])
m1f = fmath('ADD', m1, None, 0)                          # color -> float
fl = fmath('MULTIPLY', fmath('SUBTRACT', nz2.outputs['Fac'], None, .5), None, .6)
dens = fmath('MULTIPLY', fmath('ADD', fmath('SUBTRACT', m1f, None, .1), fl), None, 1.5, clamp=True)
# sunlit: edges facing the sun, and the underside (the sun is below the cloud, on the horizon)
sep = N_('ShaderNodeSeparateXYZ'); L_(uv, sep.inputs[0])
under = fmath('MULTIPLY', fmath('SUBTRACT', sep.outputs['Y'], None, .55), None, -.8)    # > 0 low in the cloud
lit = fmath('ADD', fmath('MULTIPLY', fmath('SUBTRACT', m1f, fmath('ADD', m2, None, 0)), None, 4.0), under, clamp=True)
mix = N_('ShaderNodeMix'); mix.data_type = 'RGBA'
L_(lit, mix.inputs[0])
mix.inputs[6].default_value = (.3, .29, .36, 1)          # shade: lavender grey
mix.inputs[7].default_value = (1.0, .55, .4, 1)          # sunlit: peach
em = N_('ShaderNodeEmission'); em.inputs['Strength'].default_value = .8
L_(mix.outputs[2], em.inputs['Color'])
tr = N_('ShaderNodeBsdfTransparent')
ms = N_('ShaderNodeMixShader')
L_(fmath('MULTIPLY', dens, None, .42), ms.inputs['Fac'])  # well under half opaque: a hint, not a sticker
L_(tr.outputs[0], ms.inputs[1]); L_(em.outputs[0], ms.inputs[2])
L_(ms.outputs[0], N_('ShaderNodeOutputMaterial').inputs['Surface'])
cloud.data.materials.append(cm)
cdir = Vector((math.sin(CLOUD_AZ) * math.cos(CLOUD_EL), math.cos(CLOUD_AZ) * math.cos(CLOUD_EL), math.sin(CLOUD_EL)))
for f in range(NL + OV):
    a = TAU * f / NL                                      # periodic, so the loop stays seamless
    dz = Vector((0, 0, 1))
    cloud.location = cdir * CD + Vector((math.cos(CLOUD_AZ), -math.sin(CLOUD_AZ), 0)) * (CD * .006 * math.sin(a)) + dz * (CD * .002 * math.sin(2 * a))
    cloud.rotation_euler = (math.radians(90) + CLOUD_EL, 0, -CLOUD_AZ)
    cloud.keyframe_insert('location', frame=f)
    drift.inputs[0].default_value = .08 * math.cos(a)
    drift.inputs[1].default_value = .08 * math.sin(a)
    drift.inputs[0].keyframe_insert('default_value', frame=f)
    drift.inputs[1].keyframe_insert('default_value', frame=f)

# ---------------------------------------------------------------- glow around the sun, from the real light (not the clipped image)
USE_GLARE = False   # the compositor bloom flared the sun's reflection on the horizon; halation is done in post
if USE_GLARE:
    sc.use_nodes = True
    ctree = sc.node_tree
    ctree.nodes.clear()
    rl = ctree.nodes.new('CompositorNodeRLayers')
    gl = ctree.nodes.new('CompositorNodeGlare')
    gl.glare_type = 'BLOOM'
    for k, v in (('Threshold', 4.0), ('Strength', .3), ('Size', .7), ('Saturation', 1.1)):
        if k in gl.inputs:
            gl.inputs[k].default_value = v
    cp = ctree.nodes.new('CompositorNodeComposite')
    ctree.links.new(rl.outputs['Image'], gl.inputs['Image'])
    ctree.links.new(gl.outputs['Image'], cp.inputs['Image'])

# ---------------------------------------------------------------- chrome
chrome = bpy.data.materials.new('chrome')
chrome.use_nodes = True
cn = chrome.node_tree
pb = cn.nodes['Principled BSDF']
pb.inputs['Base Color'].default_value = (0.97, 0.95, 0.92, 1)
pb.inputs['Metallic'].default_value = 1.0
pb.inputs['Roughness'].default_value = 0.06
if 'Thin Film Thickness' in pb.inputs:
    # a little psychedelia: oil-on-water sheen that slowly flows over the metal
    tc = cn.nodes.new('ShaderNodeTexCoord')
    nz = cn.nodes.new('ShaderNodeTexNoise')
    nz.noise_dimensions = '4D'
    nz.inputs['Scale'].default_value = 0.9
    nz.inputs['Detail'].default_value = 1.5
    mr = cn.nodes.new('ShaderNodeMapRange')
    mr.inputs['To Min'].default_value = 180
    mr.inputs['To Max'].default_value = 620
    cn.links.new(tc.outputs['Object'], nz.inputs['Vector'])
    cn.links.new(nz.outputs['Fac'], mr.inputs['Value'])
    cn.links.new(mr.outputs['Result'], pb.inputs['Thin Film Thickness'])
    pb.inputs['Thin Film IOR'].default_value = 1.45
    w = nz.inputs['W']
    w.default_value = 0.0
    w.keyframe_insert('default_value', frame=0)
    w.default_value = 2.0
    w.keyframe_insert('default_value', frame=NL + OV)

# ---------------------------------------------------------------- letters
font = bpy.data.fonts.load(FONT)

def glyph(ch, name):
    cu = bpy.data.curves.new(name, 'FONT')
    cu.body = ch
    cu.font = font
    cu.size = 1.0
    cu.align_x = 'LEFT'
    cu.align_y = 'BOTTOM_BASELINE'
    cu.extrude = 0.04
    cu.bevel_depth = 0.034
    cu.bevel_resolution = 6
    cu.offset = -0.012
    cu.resolution_u = 24
    ob = bpy.data.objects.new(name, cu)
    sc.collection.objects.link(ob)
    return ob

probe = glyph('x', 'probe')
bpy.context.view_layer.update()
XH = max(v[1] for v in probe.bound_box)
bpy.data.objects.remove(probe)

parents, kids, ink = [], [], []
for i, ch in enumerate(S):
    g = glyph(ch, f'g{i}')
    g.data.materials.append(chrome)
    bpy.context.view_layer.update()
    xs = [v[0] for v in g.bound_box]
    ink.append((min(xs), max(xs)))
    e = bpy.data.objects.new(f'L{i}', None)
    sc.collection.objects.link(e)
    g.parent = e
    g.rotation_euler = (math.radians(91.5), 0, 0)  # faces lean down a touch: the horizon line runs through the chrome
    parents.append(e)
    kids.append(g)

W1 = [b - a for a, b in ink]
GAP_A, GAP_B = 0.07, 0.045
FS = (2 * HALF_W * 0.5) / (sum(W1) + GAP_A * (N - 1))  # whole word = half the frame
for i, g in enumerate(kids):
    g.data.size = FS
    cx = (ink[i][0] + ink[i][1]) / 2 * FS
    g.location = (-cx, 0, -XH * FS / 2)

def layout(idx, gap):
    xs, x = [], 0.0
    for i in idx:
        xs.append(x + W1[i] * FS / 2)
        x += (W1[i] + gap) * FS
    x -= gap * FS
    return [v - x / 2 for v in xs]

XA = layout(range(N), GAP_A)
XB = layout(K, GAP_B)
LN, RN = [], []
for i in range(N):
    l = i
    while l >= 0 and l not in K:
        l -= 1
    r = i
    while r < N and r not in K:
        r += 1
    RN.append(r if r < N else l)
    LN.append(l if l >= 0 else RN[-1])

def rank(i, mode, seed):
    x = i / (N - 1)
    return [x, 1 - x, abs(x - .5) * 2, 1 - abs(x - .5) * 2, hs(seed, i)][mode]

# periodic helpers: everything that touches the formed word repeats every loop
def per(seed, p, harmonics=(1, 2, 3)):
    s = 0.0
    for h in harmonics:
        s += math.sin(TAU * h * p + hs(seed, h) * TAU) / h
    return s / 1.83

REL, GATH, GL = 3.5, 6.5, 1.5        # bars: release, start of gathering, gathering length

def formation(p, i):
    """Where letter i sits when the letters are together (world x, z, rot, sx, sz, scale)."""
    b = p * LOOP_BARS
    mg = 0.0 if b < 2 else min(1.0, b - 2) if b < 3.5 else 1.0
    if b >= REL:                     # once loose, the letters regroup into the full name
        mg = 0.0
    mode = int(hs('mode') * 5)
    pl = min(1.0, max(0.0, (mg - .4 * rank(i, mode, 'r')) / .6))
    arc = math.sin(math.pi * pl)
    j = K.index(i) if i in K else -1
    sx = sz = sc_ = 1.0
    z = rot = 0.0
    if j >= 0:
        e = eq(pl)
        x = XA[i] + (XB[j] - XA[i]) * e
        dist = abs(XB[j] - XA[i]) / FS
        v = abs(eq(min(1, pl + .02)) - eq(max(0, pl - .02))) / .04
        sx = 1 + .09 * min(dist, 1.6) * v
        sz = 1 / math.sqrt(sx)
        z = .12 * FS * arc * (.4 + .6 * hs('hop', i))
        rot = .3 * arc * (hs('spin', i) * 2 - 1)
    else:
        k = K.index(LN[i] if hs('side', i) < .5 else RN[i])
        x = XA[i] + (XB[k] - XA[i]) * eq(pl)
        sc_ = 1 - sm(.05, .85, pl)
        z = -.15 * FS * arc
        rot = .5 * arc
    # the word rides the sea swell (2 swells per loop) and never stops drifting
    ph = TAU * 2 * p - .45 * (x / FS)
    z += .07 * FS * math.sin(ph) + .022 * FS * math.sin(2 * ph + 1.3)
    rot += .075 * math.cos(ph) + .03 * math.cos(2 * ph + 1.3)
    cx = 1.2 * per('cx', p)
    cz = CENTER_Z + .25 + .45 * per('cz', p, (2, 3))
    return x + cx, z + cz, rot, sx, sz, sc_

# ---------------------------------------------------------------- loose letters: DVD bounce + collisions
ZMIN, ZMAX = 0.7, CENTER_Z + HALF_H - 0.15
XMAX = HALF_W - 0.15
RAD = [.3 * FS + .15 * w * FS for w in W1]
V = 1.5                              # m/s
sim = {}
f0 = math.ceil(REL * BAR * FPS)
f1 = math.ceil(LOOP_BARS * BAR * FPS)
st = []
for i in range(N):
    x, z, r, _, _, _ = formation((REL - 1e-6) / LOOP_BARS, i)   # start from sttfflw, where they are
    ang = math.atan2(z - CENTER_Z, x) + (hs('ang', i) - .5) * 1.6
    sp = .75 + .5 * hs('sp', i)
    st.append(dict(x=x, z=z, vx=math.cos(ang) * sp, vz=math.sin(ang) * sp, sp=sp, a=r,
                   w=(hs('w', i) * 2 - 1) * 1.4, hit=-99.0, ax=0))
dt = 1 / FPS
for f in range(f0, f1):
    b = f / NL * LOOP_BARS
    ramp = sm(0, .6, b - REL)        # letters ease out of the word instead of jumping to full speed
    for i, q in enumerate(st):
        q['x'] += q['vx'] * V * dt * ramp
        q['z'] += q['vz'] * V * dt * ramp
        q['a'] += q['w'] * dt * ramp
        r = RAD[i]
        if q['x'] - r < -XMAX and q['vx'] < 0: q['vx'] *= -1; q['hit'] = f; q['ax'] = 0
        if q['x'] + r > XMAX and q['vx'] > 0: q['vx'] *= -1; q['hit'] = f; q['ax'] = 0
        if q['z'] - r < ZMIN and q['vz'] < 0: q['vz'] *= -1; q['hit'] = f; q['ax'] = 1
        if q['z'] + r > ZMAX and q['vz'] > 0: q['vz'] *= -1; q['hit'] = f; q['ax'] = 1
    for i in range(N):
        for j in range(i + 1, N):
            if b - REL < .8 and not (i in K and j in K):
                continue
            a, c = st[i], st[j]
            dx, dz = c['x'] - a['x'], c['z'] - a['z']
            d = math.hypot(dx, dz) or 1e-4
            md = (RAD[i] + RAD[j]) * .85
            if d >= md:
                continue
            nx, nz = dx / d, dz / d
            o = min((md - d) / 2, .012)   # overlaps resolve over a few frames, no pops
            a['x'] -= nx * o; a['z'] -= nz * o; c['x'] += nx * o; c['z'] += nz * o
            vr = (c['vx'] - a['vx']) * nx + (c['vz'] - a['vz']) * nz
            if vr < 0:
                a['vx'] += nx * vr; a['vz'] += nz * vr; c['vx'] -= nx * vr; c['vz'] -= nz * vr
                aw = a['w']
                a['w'] = max(-2.5, min(2.5, c['w'] * .9 - vr * .4))
                c['w'] = max(-2.5, min(2.5, aw * .9 + vr * .4))
    for q in st:
        m = math.hypot(q['vx'], q['vz']) or 1
        q['vx'] *= q['sp'] / m; q['vz'] *= q['sp'] / m
    sim[f] = [(q['x'], q['z'], q['a'], q['hit'], q['ax']) for q in st]

# ---------------------------------------------------------------- bake every frame
def state(f, i):
    p = (f % NL) / NL
    b = p * LOOP_BARS
    x, z, rot, sx, sz, s_ = formation(p, i)
    y = D
    if f % NL in sim:
        qx, qz, qa, hit, ax = sim[f % NL][i]
        g = 0.0 if b < GATH else min(1.0, (b - GATH) / GL)
        e = eq((g - .3 * rank(i, int(hs('mode') * 5), 'r')) / .7)
        age = (f % NL - hit) / FPS
        wb = math.exp(-age * 4) * math.cos(age * 14) if hit > -99 else 0.0
        qsx, qsz = (1 - .15 * wb, 1 + .1 * wb) if ax == 0 else (1 + .1 * wb, 1 - .15 * wb)
        an = qa - TAU * round(qa / TAU)
        x = qx + (x - qx) * e
        z = qz + (z - qz) * e
        rot = qa + (rot - an) * e
        sx = qsx + (sx - qsx) * e
        sz = qsz + (sz - qsz) * e
        if i not in K:
            s_ = sm(0, .8, b - REL) if e == 0 else 1.0
        y = D + .9 * math.sin(TAU * (b - REL) / (GATH + GL - REL) * .5) * (hs('dep', i) * 2 - 1) * (1 - e)
    # each letter's own dance: groove, breathing, and now and then a flip, pirouette or spin
    cyc = [2, 4, 8][int(hs('mul', i) * 3)]
    ph0 = hs('ph', i) * TAU
    z += .025 * FS * math.sin(TAU * cyc * p + ph0)
    rot += .05 * math.sin(TAU * cyc * p + ph0 * 1.7 + 1)
    br = 1 + .025 * math.sin(TAU * 4 * p + ph0 * 2.3)
    rx = rz = 0.0
    off = int(hs('off', i) * 4) / 4
    bt = b - off
    bar = math.floor(bt)
    fb = bt - bar
    if 0 <= bar <= 6 and hs('trick', i, bar) < .12:
        kind = int(hs('kind', i, bar) * 3)
        th = (1 if hs('dir', i, bar) < .5 else -1) * TAU * eq(fb)
        jump = math.sin(math.pi * fb)
        if kind == 0:
            rx = th; z += .28 * FS * jump
        elif kind == 1:
            rz = th; z += .12 * FS * jump
        else:
            rot += th; z += .16 * FS * jump
    s = max(s_, 1e-4) * br
    return (x, y, z), (rx, rot, rz), (sx * s, s, sz * s)

for f in range(NL + OV):
    for i, e in enumerate(parents):
        loc, rot, scl = state(f, i)
        e.location = loc
        e.rotation_euler = rot
        e.scale = scl
        e.keyframe_insert('location', frame=f)
        e.keyframe_insert('rotation_euler', frame=f)
        e.keyframe_insert('scale', frame=f)

# every animation runs at constant speed: the default eased curves made the water start still,
# rush in the middle and brake at the end
def all_fcurves():
    for a in bpy.data.actions:
        layers = getattr(a, 'layers', None)
        if layers:
            for ly in layers:
                for st_ in ly.strips:
                    for cb in getattr(st_, 'channelbags', []):
                        yield from cb.fcurves
        else:
            yield from a.fcurves
n_fc = 0
for fc in all_fcurves():
    n_fc += 1
    for kp in fc.keyframe_points:
        kp.interpolation = 'LINEAR'
    fc.extrapolation = 'LINEAR'
print(f'linear fcurves: {n_fc}', flush=True)

if '--check' in argv:
    for f in (0, 1, 250, 251, 500, 501):
        sc.frame_set(f)
        print(f'ocean time f{f}: {om.time:.4f}', flush=True)
    # largest frame-to-frame jump of each letter vs its typical step: spots pops in the motion
    worst = []
    for i in range(N):
        pts = [state(f, i)[0] for f in range(NL + 1)]
        st_ = [math.dist(pts[k], pts[k + 1]) for k in range(NL)]
        acc = [abs(st_[k + 1] - st_[k]) for k in range(NL - 1)]
        k = max(range(NL - 1), key=lambda k: acc[k])
        worst.append((acc[k], i, k, sorted(st_)[NL // 2], max(st_)))
    for a, i, k, med, mx in sorted(worst, reverse=True)[:6]:
        print(f'letter {i} {S[i]!r}: max accel-jump {a:.3f} at frame {k} (bar {k / NL * LOOP_BARS:.2f}); median step {med:.3f} max step {mx:.3f}')
    seam = max(math.dist(state(NL - 1, i)[0], state(0, i)[0]) for i in range(N))
    print(f'loop seam max step {seam:.3f}')
    sys.exit(0)

if SAVE:
    bpy.ops.wm.save_as_mainfile(filepath=SAVE)

# ---------------------------------------------------------------- render
os.makedirs(OUT, exist_ok=True)
frames = range(NL + OV) if FRAMES == 'all' else [int(v) for v in FRAMES.split(',')]
print(f'NL={NL} OV={OV} FS={FS:.3f} frames={len(frames)}', flush=True)
for f in frames:
    sc.frame_set(f)
    sc.render.filepath = os.path.join(OUT, f'f_{f:04d}.png')
    bpy.ops.render.render(write_still=True)
    print(f'frame {f} done', flush=True)

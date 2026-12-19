"""state_of_flow_ b2b takas loop: three lines of chrome letters over a sunrise sea, rendered in Blender.

Run:  blender -b -P build_b2b.py -- --res 960x540 --fps 30 --samples 16 --out /path/frames [--frames 0,120] [--save scene.blend] [--check]

One loop = 12 bars at 122 bpm. The letters sit as state_of_flow_ / b2b / takas, the top line
melts into sttfflw, everything breaks loose and bounces around, then a vortex pulls the
letters into a spinning ball and on bar 12 lightning hits the ball and they burst back into
the three lines. Around them: passing clouds, a few stars, birds, leaping fish and small
fireworks over the hill. Frames 0..NL-1 are the loop; NL..NL+OV-1 repeat everything periodic
over water that keeps moving, so post.sh can crossfade the sea into a seamless loop.
"""
import bpy, math, os, sys, random, zlib
from mathutils import Vector, Matrix

argv = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else []
def arg(name, default):
    return argv[argv.index(name) + 1] if name in argv else default

RW, RH = map(int, arg('--res', '960x540').split('x'))
FPS = int(arg('--fps', '30'))
SAMPLES = int(arg('--samples', '16'))
OUT = arg('--out', '/tmp/sof_b2b_frames')
FRAMES = arg('--frames', 'all')
SAVE = arg('--save', '')
SUN_ROT = math.radians(float(arg('--sunrot', '21')))
SUN_EL = math.radians(float(arg('--sunel', '2.2')))
HERE = os.path.dirname(os.path.abspath(__file__))
FONT = os.path.join(HERE, 'fonts', 'Neuton-ExtraBold.ttf')

BPM = 122
BAR = 4 * 60 / BPM
LOOP_BARS = 12
NL = round(LOOP_BARS * BAR * FPS)  # frames in one loop
OV = FPS                           # overlap for the water crossfade

def fr(bar):
    return round(bar * BAR * FPS)

LINES = ['state_of_flow_', 'b2b', 'takas']
LSCALE = [1.0, 0.62, 1.0]          # b2b sits smaller between the two names
K = [0, 1, 3, 7, 9, 10, 12]        # letters of the top line kept in sttfflw
CH, LINE, COL = [], [], []
for l_, w_ in enumerate(LINES):
    for c_, ch_ in enumerate(w_):
        CH.append(ch_); LINE.append(l_); COL.append(c_)
N = len(CH)
N1 = len(LINES[0])
IDX = [[i for i in range(N) if LINE[i] == l] for l in range(len(LINES))]

D = 12.0                           # distance of the letters from the camera (m)
CAM_Z = 1.6
PITCH = math.radians(5)
LENS, SENSOR = 35.0, 36.0
HALF_W = D * (SENSOR / 2) / LENS   # visible half width at the letters' distance
HALF_H = HALF_W * RH / RW
CENTER_Z = CAM_Z + D * math.tan(PITCH)

REL, VORT, BANG = 3.5, 9.0, 11.0   # bars: letters break loose, vortex starts, lightning + burst
F_REL = math.ceil(REL * BAR * FPS)
F_V = fr(VORT)
FB = fr(BANG)

def hs(*k):
    # stable across runs (python's str hash is salted per process)
    return random.Random(zlib.crc32(repr(k).encode())).random()

def eq(x):
    x = min(1.0, max(0.0, x))
    return x * x * x * (x * (x * 6 - 15) + 10)

def sm(a, b, x):
    x = min(1.0, max(0.0, (x - a) / (b - a)))
    return x * x * (3 - 2 * x)

def lerp(a, b, t):
    return a + (b - a) * t

TAU = 2 * math.pi

def wrap(a):
    return a - TAU * round(a / TAU)

def win(fl, start, length):
    """Frames since start if loop frame fl is inside [start, start+length) on the loop, else None."""
    u = (fl - start) % NL
    return u if u < length else None

# lightning strobe around the burst: brightness by frame offset from FB
FLASH = {-3: .12, 0: 1.0, 1: .75, 2: .12, 3: .5, 4: .08, 6: .42, 7: .3, 8: .06}
def flash(fl):
    return FLASH.get(fl - FB, 0.0)

def after_bang(fl, tc):
    return math.exp(-(fl - FB) / FPS / tc) if fl >= FB else 0.0

# ---------------------------------------------------------------- node helpers
def helpers(nt):
    def link(v, sock):
        if isinstance(v, (int, float, tuple)):
            sock.default_value = v
        else:
            nt.links.new(v, sock)
    def m(op, a, b=0.0, clamp=False):
        n = nt.nodes.new('ShaderNodeMath'); n.operation = op; n.use_clamp = clamp
        link(a, n.inputs[0]); link(b, n.inputs[1])
        return n.outputs[0]
    def vm(op, a, b=(0.0, 0.0, 0.0)):
        n = nt.nodes.new('ShaderNodeVectorMath'); n.operation = op
        link(a, n.inputs[0])
        link(b, n.inputs[3] if op == 'SCALE' else n.inputs[1])
        return n.outputs[1] if op in ('LENGTH', 'DOT_PRODUCT', 'DISTANCE') else n.outputs[0]
    return link, m, vm

def emission_mat(name, color, strength):
    mt = bpy.data.materials.new(name)
    mt.use_nodes = True
    nt = mt.node_tree
    nt.nodes.clear()
    em = nt.nodes.new('ShaderNodeEmission')
    em.inputs['Color'].default_value = (*color, 1)
    em.inputs['Strength'].default_value = strength
    out = nt.nodes.new('ShaderNodeOutputMaterial')
    nt.links.new(em.outputs[0], out.inputs['Surface'])
    return mt, em

def principled(name, color, rough, metal=0.0):
    mt = bpy.data.materials.new(name)
    mt.use_nodes = True
    p = mt.node_tree.nodes['Principled BSDF']
    p.inputs['Base Color'].default_value = (*color, 1)
    p.inputs['Roughness'].default_value = rough
    p.inputs['Metallic'].default_value = metal
    return mt

def link_ob(ob):
    sc.collection.objects.link(ob)
    return ob

def key(target, path, f):
    target.keyframe_insert(path, frame=f)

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
SKY_STRENGTH = 0.1
bg.inputs['Strength'].default_value = SKY_STRENGTH
wo = wn.new('ShaderNodeOutputWorld')
wl.new(sky.outputs['Color'], bg.inputs['Color'])
wl.new(bg.outputs['Background'], wo.inputs['Surface'])

# sun lamp lined up with the sky's sun
sun_dir = Vector((math.sin(SUN_ROT) * math.cos(SUN_EL), math.cos(SUN_ROT) * math.cos(SUN_EL), math.sin(SUN_EL)))
ld = bpy.data.lights.new('sun', 'SUN')
ld.energy = 1.6
ld.angle = math.radians(0.9)
ld.color = (1.0, 0.72, 0.48)
lo = link_ob(bpy.data.objects.new('sun', ld))
lo.rotation_euler = (-sun_dir).to_track_quat('-Z', 'Y').to_euler()

# sun disc (EEVEE draws no disc from the sky texture)
bpy.ops.mesh.primitive_uv_sphere_add(segments=48, ring_count=24, radius=15000 * math.tan(math.radians(0.42)),
                                     location=sun_dir * 15000)
disc = bpy.context.active_object
disc.name = 'sun_disc'
disc.data.materials.append(emission_mat('sun_disc', (1.0, 0.78, 0.55), 40.0)[0])
disc.visible_shadow = False

# ---------------------------------------------------------------- camera
cd = bpy.data.cameras.new('cam')
cd.lens, cd.sensor_width = LENS, SENSOR
cd.clip_end = 30000
cd.dof.use_dof = True
cd.dof.focus_distance = D
cd.dof.aperture_fstop = 4.0
co = link_ob(bpy.data.objects.new('cam', cd))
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
# wind picked so the peak swell period is one phrase of 4 bars: 3 swells every 12 bars at 122 bpm
om.spatial_size = 400
om.resolution = 12
om.repeat_x = 6
om.repeat_y = 6
om.wave_scale = 0.35
om.choppiness = 0.7
om.wind_velocity = 0.877 * 9.81 / (TAU / (4 * BAR))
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

# a few fish leaping (tainhas): bar, x, y, heading in degrees
JUMPS = [(1.3, 8.0, 34.0, 200.0), (5.6, -9.5, 26.0, -25.0), (7.4, 4.0, 52.0, 150.0)]
TJ = 1.1                           # s from leaving the deep to going back under (1.5 m rise)
LJ = round(TJ * FPS)
U_OUT, U_IN = .113, .887           # where the arc crosses the mean surface

def surface(x, y, f):
    """Height of the generated ocean at (x, y) on frame f."""
    sc.frame_set(f)
    dg = bpy.context.evaluated_depsgraph_get()
    inv = ocean.matrix_world.inverted()
    ok, loc, _, _ = ocean.ray_cast(inv @ Vector((x, y, 40.0)), Vector((0, 0, -1)), distance=200.0, depsgraph=dg)
    return (ocean.matrix_world @ loc).z if ok else 0.0

JUMP_SURF = []
for bar_, x_, y_, h_ in JUMPS:
    d_ = Vector((math.cos(math.radians(h_)), math.sin(math.radians(h_)), 0))
    p0 = Vector((x_, y_, 0)) - d_ * .9
    a_ = p0 + d_ * 1.8 * U_OUT
    b_ = p0 + d_ * 1.8 * U_IN
    JUMP_SURF.append((surface(a_.x, a_.y, fr(bar_) + round(U_OUT * LJ)),
                      surface(b_.x, b_.y, fr(bar_) + round(U_IN * LJ))))
sc.frame_set(0)

# ---------------------------------------------------------------- hill (monte mui alto e redondo)
HILL = Vector((-3600, 7000, -380))
bpy.ops.mesh.primitive_uv_sphere_add(segments=96, ring_count=48, location=HILL)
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

# ---------------------------------------------------------------- stars (faint, only where the dawn sky is still dark)
STAR_E = 10.0
star_verts, star_faces, star_data = [], [], []
rng_ = random.Random(11)
SD = 9500.0
for _ in range(320):
    az = math.radians(rng_.uniform(-38, 38))
    el = math.radians(3 + 27 * rng_.random() ** .85)
    d_ = Vector((math.sin(az) * math.cos(el), math.cos(az) * math.cos(el), math.sin(el)))
    fade = sm(4, 15, math.degrees(el)) * sm(10, 40, math.degrees(d_.angle(sun_dir)))
    r_ = SD * math.radians(.016) * (.8 + .6 * rng_.random())   # a pixel or two across
    bri = fade * (.2 + .8 * rng_.random() ** 6)
    tw = rng_.choice((11, 13, 17, 19, 23))
    ph_ = rng_.random()
    if fade < .03:
        continue
    c_ = d_ * SD
    base = len(star_verts)
    for v in ((1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0), (0, 0, 1), (0, 0, -1)):
        star_verts.append(tuple(c_ + Vector(v) * r_))
    for a, b_, c in ((0, 2, 4), (2, 1, 4), (1, 3, 4), (3, 0, 4), (2, 0, 5), (1, 2, 5), (3, 1, 5), (0, 3, 5)):
        star_faces.append((base + a, base + b_, base + c))
    star_data += [(bri, tw / 32, ph_)] * 6
me = bpy.data.meshes.new('stars')
me.from_pydata(star_verts, [], star_faces)
at_ = me.color_attributes.new('star', 'FLOAT_COLOR', 'POINT')
for k, v in enumerate(star_data):
    at_.data[k].color = (*v, 1.0)
stars = link_ob(bpy.data.objects.new('stars', me))
stars.visible_shadow = False
smat = bpy.data.materials.new('stars')
smat.use_nodes = True
nt = smat.node_tree
nt.nodes.clear()
link, m, vm = helpers(nt)
sat = nt.nodes.new('ShaderNodeAttribute'); sat.attribute_name = 'star'
ssp = nt.nodes.new('ShaderNodeSeparateXYZ'); nt.links.new(sat.outputs['Vector'], ssp.inputs[0])
STAR_T = nt.nodes.new('ShaderNodeValue')          # loop phase 0..TAU; twinkle rates are whole cycles per loop
sph = m('ADD', m('MULTIPLY', m('MULTIPLY', ssp.outputs['Y'], 32.0), STAR_T.outputs[0]), m('MULTIPLY', ssp.outputs['Z'], TAU))
stw = m('ADD', m('MULTIPLY', m('SINE', sph), .45), .55)
sem = nt.nodes.new('ShaderNodeEmission'); sem.inputs['Color'].default_value = (.86, .9, 1.0, 1)
link(m('MULTIPLY', m('MULTIPLY', stw, ssp.outputs['X']), STAR_E), sem.inputs['Strength'])
nt.links.new(sem.outputs[0], nt.nodes.new('ShaderNodeOutputMaterial').inputs['Surface'])
me.materials.append(smat)
STAR_T.outputs[0].default_value = 0.0
key(STAR_T.outputs[0], 'default_value', 0)
STAR_T.outputs[0].default_value = TAU * (NL + OV) / NL
key(STAR_T.outputs[0], 'default_value', NL + OV)

# ---------------------------------------------------------------- passing clouds: each one forms, drifts and dissolves inside the loop
CLOUDS = [
    # azimuth, elevation, width (deg), aspect, first bar, life (bars), drift (deg), seed
    (15, 9.0, 24, .30, 0.0, 8.0, -7, 1),
    (-6, 14.0, 20, .34, 3.0, 8.5, -6, 2),
    (31, 12.5, 22, .28, 6.5, 8.0, -7, 3),
    (4, 6.5, 15, .26, 9.0, 7.5, -5, 4),
    (-19, 17.5, 17, .32, 1.5, 7.0, -5, 5),
]
CDIST = 3000.0
cloud_rig = []
for ci, (az0, el0, wdeg, asp, sb, lb, ddeg, seed) in enumerate(CLOUDS):
    bpy.ops.mesh.primitive_plane_add(size=1)
    ob = bpy.context.active_object
    ob.name = f'cloud{ci}'
    size = 2 * CDIST * math.tan(math.radians(wdeg) / 2)
    ob.scale = (size, size * asp, 1)
    ob.visible_shadow = False
    mt = bpy.data.materials.new(f'cloud{ci}')
    mt.use_nodes = True
    mt.surface_render_method = 'BLENDED'
    nt = mt.node_tree
    nt.nodes.clear()
    link, m, vm = helpers(nt)
    uv = nt.nodes.new('ShaderNodeTexCoord').outputs['UV']
    drift = nt.nodes.new('ShaderNodeCombineXYZ')
    drift.inputs[1].default_value = seed * 3.7
    drift.inputs[2].default_value = seed * 1.3
    env = nt.nodes.new('ShaderNodeValue')
    gone = m('SUBTRACT', 1.0, env.outputs[0])
    def dens(uvv):
        r = vm('LENGTH', vm('MULTIPLY', vm('SUBTRACT', uvv, (.5, .5, 0.0)), (2.0, 2.0, 0.0)))
        nz = nt.nodes.new('ShaderNodeTexNoise')
        nz.inputs['Scale'].default_value = 1.0
        nz.inputs['Detail'].default_value = 8.0
        nz.inputs['Roughness'].default_value = .6
        nt.links.new(vm('ADD', vm('MULTIPLY', uvv, (4.0, 4.0 * .55 / asp, 1.0)), drift.outputs[0]), nz.inputs['Vector'])
        t = m('ADD', m('MULTIPLY', m('SUBTRACT', 1.0, r), 1.6), m('MULTIPLY', m('SUBTRACT', nz.outputs['Fac'], .5), 1.3))
        t = m('SUBTRACT', m('SUBTRACT', t, .35), m('MULTIPLY', gone, 1.1))   # dissolves from the edges in and out
        return m('MULTIPLY', t, 2.2, clamp=True)
    d0 = dens(uv)
    d1 = dens(vm('ADD', uv, (.025, -.04, 0.0)))              # a step toward the low sun on the right
    sep = nt.nodes.new('ShaderNodeSeparateXYZ'); nt.links.new(uv, sep.inputs[0])
    under = m('MULTIPLY', m('SUBTRACT', .5, sep.outputs['Y']), .9)   # the sun is below the clouds
    lit = m('ADD', m('MULTIPLY', m('SUBTRACT', d0, d1), 3.0), under, clamp=True)
    mx = nt.nodes.new('ShaderNodeMix'); mx.data_type = 'RGBA'
    link(lit, mx.inputs[0])
    mx.inputs[6].default_value = (.32, .3, .38, 1)           # shade: lavender grey
    mx.inputs[7].default_value = (1.0, .56, .42, 1)          # sunlit: peach
    em = nt.nodes.new('ShaderNodeEmission'); em.inputs['Strength'].default_value = .8
    nt.links.new(mx.outputs[2], em.inputs['Color'])
    tr = nt.nodes.new('ShaderNodeBsdfTransparent')
    ms = nt.nodes.new('ShaderNodeMixShader')
    link(m('MULTIPLY', d0, .5), ms.inputs['Fac'])
    nt.links.new(tr.outputs[0], ms.inputs[1]); nt.links.new(em.outputs[0], ms.inputs[2])
    nt.links.new(ms.outputs[0], nt.nodes.new('ShaderNodeOutputMaterial').inputs['Surface'])
    ob.data.materials.append(mt)
    cloud_rig.append((ob, env, drift, em, (az0, el0, fr(sb), fr(lb), ddeg)))

# ---------------------------------------------------------------- chrome
chrome = bpy.data.materials.new('chrome')
chrome.use_nodes = True
cn = chrome.node_tree
pb = cn.nodes['Principled BSDF']
pb.inputs['Base Color'].default_value = (0.97, 0.95, 0.92, 1)
pb.inputs['Metallic'].default_value = 1.0
pb.inputs['Roughness'].default_value = 0.06
FILM = None
if 'Thin Film Thickness' in pb.inputs:
    # psychedelia: oil-on-water sheen swirling over the metal, a touch wider than the first film
    link, m, vm = helpers(cn)
    tc = cn.nodes.new('ShaderNodeTexCoord')
    swirl = cn.nodes.new('ShaderNodeCombineXYZ')
    nz = cn.nodes.new('ShaderNodeTexNoise')
    nz.inputs['Scale'].default_value = 1.15
    nz.inputs['Detail'].default_value = 1.5
    cn.links.new(vm('ADD', tc.outputs['Object'], swirl.outputs[0]), nz.inputs['Vector'])
    mr = cn.nodes.new('ShaderNodeMapRange')
    mr.inputs['To Min'].default_value = 120
    mr.inputs['To Max'].default_value = 820
    cn.links.new(nz.outputs['Fac'], mr.inputs['Value'])
    cn.links.new(mr.outputs['Result'], pb.inputs['Thin Film Thickness'])
    pb.inputs['Thin Film IOR'].default_value = 1.45
    FILM = (swirl, mr)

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
    return link_ob(bpy.data.objects.new(name, cu))

probe = glyph('x', 'probe')
bpy.context.view_layer.update()
XH = max(v[1] for v in probe.bound_box)
bpy.data.objects.remove(probe)

parents, kids, ink, vb = [], [], [], []
for i, ch in enumerate(CH):
    g = glyph(ch, f'g{i}')
    g.data.materials.append(chrome)
    bpy.context.view_layer.update()
    ink.append((min(v[0] for v in g.bound_box), max(v[0] for v in g.bound_box)))
    vb.append((min(v[1] for v in g.bound_box), max(v[1] for v in g.bound_box)))
    e = link_ob(bpy.data.objects.new(f'L{i}', None))
    g.parent = e
    g.rotation_euler = (math.radians(91.5), 0, 0)  # faces lean down a touch: the horizon line runs through the chrome
    parents.append(e)
    kids.append(g)

W1 = [b - a for a, b in ink]
GAP_A, GAP_B = 0.07, 0.045
FS = (2 * HALF_W * 0.46) / (sum(W1[:N1]) + GAP_A * (N1 - 1))  # top line = 46% of the frame
for i, g in enumerate(kids):
    g.data.size = FS
    cx = (ink[i][0] + ink[i][1]) / 2 * FS
    g.location = (-cx, 0, -XH * FS / 2)

def layout(idx, gap, ls):
    xs, x = [], 0.0
    for i in idx:
        xs.append(x + W1[i] * FS * ls / 2)
        x += (W1[i] + gap) * FS * ls
    x -= gap * FS * ls
    return [v - x / 2 for v in xs]

XA = {}
for l, ids in enumerate(IDX):
    for i, x in zip(ids, layout(ids, GAP_A, LSCALE[l])):
        XA[i] = x
XB = layout(K, GAP_B, 1.0)
LN, RN = [], []
for i in range(N1):
    l = i
    while l >= 0 and l not in K:
        l -= 1
    r = i
    while r < N1 and r not in K:
        r += 1
    RN.append(r if r < N1 else l)
    LN.append(l if l >= 0 else RN[-1])

# lines stacked from their real ink, then the block centred
top = [max((vb[i][1] - XH / 2) * FS * LSCALE[l] for i in ids) for l, ids in enumerate(IDX)]
bot = [min((vb[i][0] - XH / 2) * FS * LSCALE[l] for i in ids) for l, ids in enumerate(IDX)]
GAP_L = .2 * FS
zl = [0.0]
for l in range(1, len(LINES)):
    zl.append(zl[-1] + bot[l - 1] - GAP_L - top[l])
mid = (zl[0] + top[0] + zl[-1] + bot[-1]) / 2
LZ = [z - mid for z in zl]

def rank1(i, mode, seed):
    x = i / (N1 - 1)
    return [x, 1 - x, abs(x - .5) * 2, 1 - abs(x - .5) * 2, hs(seed, i)][mode]

# periodic helpers: everything that touches the formed words repeats every loop
def per(seed, p, harmonics=(1, 2, 3)):
    s = 0.0
    for h in harmonics:
        s += math.sin(TAU * h * p + hs(seed, h) * TAU) / h
    return s / 1.83

def center(p):
    return 1.2 * per('cx', p), CENTER_Z + .15 + .4 * per('cz', p, (2, 3))

MODE = int(hs('mode') * 5)

def formation(p, i):
    """Where letter i sits when the words are together (world x, z, rot, sx, sz, scale)."""
    b = p * LOOP_BARS
    l = LINE[i]
    sx = sz = s_ = 1.0
    z = rot = 0.0
    if l == 0:
        mg = 0.0 if (b < 2 or b >= REL) else min(1.0, b - 2)   # the top line melts into sttfflw
        pl = min(1.0, max(0.0, (mg - .4 * rank1(i, MODE, 'r')) / .6))
        arc = math.sin(math.pi * pl)
        if i in K:
            j = K.index(i)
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
            s_ = 1 - sm(.05, .85, pl)
            z = -.15 * FS * arc
            rot = .5 * arc
    else:
        x = XA[i]
    z += LZ[l]
    # the words ride the sea swell (3 swells per loop) and never stop drifting
    ph = TAU * 3 * p - .45 * (x / FS)
    z += .07 * FS * math.sin(ph) + .022 * FS * math.sin(2 * ph + 1.3)
    rot += .075 * math.cos(ph) + .03 * math.cos(2 * ph + 1.3)
    cx, cz = center(p)
    return x + cx, z + cz, rot, sx, sz, s_ * LSCALE[l]

# ---------------------------------------------------------------- loose letters: DVD bounce + collisions
ZMIN, ZMAX = 0.7, CENTER_Z + HALF_H - 0.15
XMAX = HALF_W - 0.15
RU = [.3 * FS + .15 * W1[i] * FS for i in range(N)]       # collision radius at scale 1
RAD = [RU[i] * LSCALE[LINE[i]] for i in range(N)]
V = 1.5                              # m/s
VIS0 = {i for i in range(N) if LINE[i] > 0 or i in K}      # visible when they break loose
sim, hits = {}, []
p_rel = (REL - 1e-6) / LOOP_BARS
cx0, cz0 = center(p_rel)
st = []
for i in range(N):
    x, z, r, _, _, _ = formation(p_rel, i)                  # start from where they are
    ang = math.atan2(z - cz0, x - cx0) + (hs('ang', i) - .5) * 1.6
    sp = .75 + .5 * hs('sp', i)
    st.append(dict(x=x, z=z, vx=math.cos(ang) * sp, vz=math.sin(ang) * sp, sp=sp, a=r,
                   w=(hs('w', i) * 2 - 1) * 1.4, hit=-99.0, ax=0))
dt = 1 / FPS
for f in range(F_REL, FB + 1):
    b = f / NL * LOOP_BARS
    ramp = sm(0, .6, b - REL)        # letters ease out of the words instead of jumping to full speed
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
            if b - REL < .8 and not (i in VIS0 and j in VIS0):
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
                hits.append((f, i, j, -vr))
                a['vx'] += nx * vr; a['vz'] += nz * vr; c['vx'] -= nx * vr; c['vz'] -= nz * vr
                aw = a['w']
                a['w'] = max(-2.5, min(2.5, c['w'] * .9 - vr * .4))
                c['w'] = max(-2.5, min(2.5, aw * .9 + vr * .4))
    for q in st:
        m_ = math.hypot(q['vx'], q['vz']) or 1
        q['vx'] *= q['sp'] / m_; q['vz'] *= q['sp'] / m_
    sim[f] = [(q['x'], q['z'], q['a'], q['hit'], q['ax']) for q in st]

# ---------------------------------------------------------------- the gathering: vortex -> spinning ball
RB = [.5 + .3 * hs('rb', i) for i in range(N)]
ALPHA = [(hs('al', i) * 2 - 1) * 1.25 for i in range(N)]   # each letter ends on its own orbit plane
PHI = [hs('phi', i) * math.pi for i in range(N)]
SPIN = [1 if hs('sd', i) < .5 else -1 for i in range(N)]
TUMX = [hs('tx', i) * 2 - 1 for i in range(N)]
TUMZ = [hs('tz', i) * 2 - 1 for i in range(N)]
VX = {}
cxv, czv = center(F_V / NL)
th, r0, ang = [], [], []
for i in range(N):
    qx, qz, qa, _, _ = sim[F_V][i]
    th.append(math.atan2(qz - czv, qx - cxv))
    r0.append(min(3.0, max(1.0, math.hypot(qx - cxv, qz - czv))))
    ang.append([0.0, qa, 0.0])
for f in range(F_V, FB + 1):
    b = f / NL * LOOP_BARS
    cx, cz = center(f / NL)
    om_ = .9 + 7.5 * sm(VORT, BANG, b) ** 1.5             # the swirl keeps speeding up
    row = []
    for i in range(N):
        if f > F_V:
            th[i] += om_ * (1 + .2 * (hs('dw', i) - .5)) / FPS
            ang[i][1] += SPIN[i] * (1.0 + 8.0 * sm(VORT, BANG, b)) / FPS
            ang[i][0] += TUMX[i] * 5.0 * sm(9.8, BANG, b) / FPS
            ang[i][2] += TUMZ[i] * 5.0 * sm(9.8, BANG, b) / FPS
        r = (r0[i] + (RB[i] - r0[i]) * eq((b - VORT) / 1.4)) * (1 - .3 * sm(10.4, BANG, b))
        v = Vector((r * math.cos(th[i]), 0.0, .8 * r * math.sin(th[i])))
        v = Matrix.Rotation(ALPHA[i] * sm(9.5, 10.6, b), 3, Vector((math.cos(PHI[i]), 0.0, math.sin(PHI[i])))) @ v
        jt = .04 * sm(10.3, BANG, b)                         # the packed ball buzzes before the strike
        jx = jt * (hs('jx', f, i) * 2 - 1)
        jz = jt * (hs('jz', f, i) * 2 - 1)
        s_ = LSCALE[LINE[i]] * (1 - .42 * sm(9.4, 10.6, b))
        row.append((cx + v.x + jx, D + v.y, cz + v.z + jz, ang[i][0], ang[i][1], ang[i][2], s_))
    VX[f] = row

def burst(t):
    """1 -> 0 after the strike: an explosive start, a small overshoot, a quick settle."""
    T1, OVS, A, W = .13, .12, 7.0, TAU * 2.1
    if t < T1:
        u = t / T1
        return 1 - (1 + OVS) * (1 - (1 - u) ** 3)
    t -= T1
    return -OVS * math.exp(-A * t) * (math.cos(W * t) + A / W * math.sin(W * t))

# ---------------------------------------------------------------- every letter, every frame
def state(fl, i):
    p = fl / NL
    b = p * LOOP_BARS
    l = LINE[i]
    x, z, rot, sx, sz, s_ = formation(p, i)
    y, rx, rz = D, 0.0, 0.0
    if F_REL <= fl < FB:
        qx, qz, qa, hit, ax = sim[fl][i]
        age = (fl - hit) / FPS
        wb = math.exp(-age * 4) * math.cos(age * 14) if hit > -99 else 0.0
        sx, sz = (1 - .15 * wb, 1 + .1 * wb) if ax == 0 else (1 + .1 * wb, 1 - .15 * wb)
        x, z, rot = qx, qz, qa
        s_ = LSCALE[l] * (sm(0, .8, b - REL) if i not in VIS0 else 1.0)
        y = D + .9 * math.sin(math.pi * (b - REL) / (BANG - REL)) * (hs('dep', i) * 2 - 1)
        if fl >= F_V:
            w = eq((b - VORT) / 1.0)
            vx, vy, vz, vrx, vrot, vrz, vs = VX[fl][i]
            x += (vx - x) * w; y += (vy - y) * w; z += (vz - z) * w
            rot += (vrot - rot) * w; rx = vrx * w; rz = vrz * w
            sx += (1 - sx) * w; sz += (1 - sz) * w; s_ += (vs - s_) * w
    elif fl >= FB:
        X = burst((fl - FB) / FPS)
        bx, by, bz, brx, brot, brz, bs = VX[FB][i]
        tx, tz, trot, _, _, ts = formation(FB / NL, i)
        x += (bx - tx) * X; z += (bz - tz) * X; y = D + (by - D) * X
        rot += wrap(brot - trot) * X; rx = wrap(brx) * X; rz = wrap(brz) * X
        s_ += (bs - ts) * X
    # each letter's own dance: groove, breathing, and now and then a flip, pirouette or spin
    cyc = [3, 6, 12][int(hs('mul', i) * 3)]
    ph0 = hs('ph', i) * TAU
    z += .025 * FS * math.sin(TAU * cyc * p + ph0)
    rot += .05 * math.sin(TAU * cyc * p + ph0 * 1.7 + 1)
    br = 1 + .025 * math.sin(TAU * 6 * p + ph0 * 2.3)
    off = int(hs('off', i) * 4) / 4
    bt = b - off
    bar = math.floor(bt)
    fb_ = bt - bar
    if 0 <= bar <= 7 and hs('trick', i, bar) < .1:
        kind = int(hs('kind', i, bar) * 3)
        tht = (1 if hs('dir', i, bar) < .5 else -1) * TAU * eq(fb_)
        jump = math.sin(math.pi * fb_)
        if kind == 0:
            rx += tht; z += .28 * FS * jump
        elif kind == 1:
            rz += tht; z += .12 * FS * jump
        else:
            rot += tht; z += .16 * FS * jump
    s = max(s_, 1e-4) * br
    return (x, y, z), (rx, rot, rz), (sx * s, s, sz * s)

POS = [[state(fl, i) for i in range(N)] for fl in range(NL)]

def lpos(fl, i):
    return Vector(POS[fl % NL][i][0])

# ---------------------------------------------------------------- lightning
BOLT_MAT, _ = emission_mat('bolt', (.6, .77, 1.0), 80.0)

def bolt_curve(name, rough, depth, branches, thick):
    """A jagged bolt from (0,0,0) to (0,0,1), with a few forks; placed and stretched per frame."""
    rng = random.Random(zlib.crc32(name.encode()))
    def path(p0, p1, depth, rough):
        pts = [p0, p1]
        for _ in range(depth):
            out = [pts[0]]
            for a, c in zip(pts, pts[1:]):
                L = (c - a).length
                out += [(a + c) / 2 + Vector((rng.gauss(0, 1), rng.gauss(0, 1), rng.gauss(0, .25))) * L * rough, c]
            pts = out
        return pts
    cu = bpy.data.curves.new(name, 'CURVE')
    cu.dimensions = '3D'
    cu.bevel_depth = thick
    cu.bevel_resolution = 1
    cu.use_fill_caps = True
    def add(pts, r0, r1):
        sp = cu.splines.new('POLY')
        sp.points.add(len(pts) - 1)
        for k, (pt, v) in enumerate(zip(sp.points, pts)):
            pt.co = (v.x, v.y, v.z, 1.0)
            pt.radius = r0 + (r1 - r0) * k / (len(pts) - 1)
    main = path(Vector((0, 0, 0)), Vector((0, 0, 1)), depth, rough)
    add(main, 1.0, .7)
    for _ in range(branches):
        k = rng.randint(len(main) // 5, len(main) * 3 // 4)
        d = (main[k + 1] - main[k]).normalized()
        d = (d + Vector((rng.gauss(0, 1), rng.gauss(0, 1), 0)) * .9).normalized()
        add(path(main[k], main[k] + d * rng.uniform(.18, .4), depth - 1, rough * 1.2), .6, .15)
    cu.materials.append(BOLT_MAT)
    ob = link_ob(bpy.data.objects.new(name, cu))
    ob.visible_shadow = False
    return ob

EV = []
def event(name, start, pat, ends, nsh, rough=.24, depth=4, branches=1, thick=.009, energy=0.0):
    shapes = [bolt_curve(f'{name}_{k}', rough, depth, branches, thick) for k in range(nsh)]
    EV.append(dict(name=name, start=start, pat=pat, ends=ends, shapes=shapes, energy=energy))

def arc_ends(i, j, pad=.25, lift=0.0):
    """Ends of an arc from letter i to letter j, a little in front of the chrome so it crosses the faces."""
    front = Vector((0, -.14, 0))
    def fn(fl):
        sa, sb = POS[fl % NL][i][2][1], POS[fl % NL][j][2][1]
        a = lpos(fl, i) + front + Vector((0, 0, lift * FS * sa))
        c = lpos(fl, j) + front + Vector((0, 0, lift * FS * sb))
        d = c - a
        d = d / (d.length or 1e-3)
        return a + d * RU[i] * sa * pad, c - d * RU[j] * sb * pad
    return fn

# crackles when letters knock into each other while loose
cand = sorted((h for h in hits if fr(REL + .8) <= h[0] <= fr(VORT - .4)), key=lambda h: -h[3])
chosen = []
for h in cand:
    if all(abs(h[0] - c[0]) > fr(.5) for c in chosen):
        chosen.append(h)
    if len(chosen) == 7:
        break
for k, (f_, i, j, _) in enumerate(sorted(chosen)):
    event(f'arc{k}', f_, [0, 0, 1, -1, 1, 0, -1, 1], arc_ends(i, j), 2, branches=2, thick=.016, energy=350)

# the packed ball charging up
for k, bar_ in enumerate((10.3, 10.48, 10.62, 10.74, 10.83, 10.9, 10.96)):
    i = int(hs('ci', k) * N)
    j = (i + 1 + int(hs('cj', k) * (N - 1))) % N
    event(f'charge{k}', fr(bar_), [0, 1, -1, 0], arc_ends(i, j, .1), 2, thick=.014, energy=250)

# the strike: from the sky into the ball, with return strokes
cxb, czb = center(FB / NL)
BALL = Vector((cxb, D, czb))
event('sky0', FB - 3, [0, -1, -1, 1, 2, -1, 1, -1, -1, 2, 2, -1],
      lambda fl: (Vector((cxb + 2.6, D + 5.0, czb + 11.0)), BALL + Vector((0, 0, .1))),
      3, rough=.15, depth=6, branches=4, thick=.0012)
event('sky1', FB, [0, 1, -1, -1, -1, -1, 0],
      lambda fl: (Vector((cxb - 3.8, D + 8.0, czb + 12.5)), BALL + Vector((.15, 0, .2))),
      2, rough=.15, depth=6, branches=3, thick=.001)

# as the letters land, arcs ripple along each line from the middle out
for l, ids in enumerate(IDX):
    mid_c = (len(ids) - 1) / 2
    for a, c in zip(ids, ids[1:]):
        rk = abs((COL[a] + COL[c]) / 2 - mid_c)
        event(f'chain{a}', FB + 3 + round(rk * .9), [0, 0, 1, -1, 1, 1], arc_ends(a, c, -.6, (hs('lift', a) - .5) * .5), 2,
              thick=.02, energy=120)
# and jump between the lines
def nearest(i, l):
    return min(IDX[l], key=lambda j: abs(XA[j] - XA[i]))
for k, i in enumerate(IDX[1]):
    event(f'cross_up{k}', FB + 5 + k, [0, 1, -1, 0, 1], arc_ends(nearest(i, 0), i), 2, thick=.016, energy=120)
for k, i in enumerate((IDX[1][0], IDX[1][-1])):
    event(f'cross_dn{k}', FB + 6 + k, [0, 1, -1, 0, 1], arc_ends(i, nearest(i, 2)), 2, thick=.016, energy=120)

def point_light(name, color, radius):
    d = bpy.data.lights.new(name, 'POINT')
    d.color = color
    d.shadow_soft_size = radius
    d.energy = 0.0
    return link_ob(bpy.data.objects.new(name, d)), d

arc_o, arc_d = point_light('arc_light', (.62, .78, 1.0), .05)
bang_o, bang_d = point_light('bang_light', (.7, .82, 1.0), .35)
bang_o.location = BALL + Vector((0, -.8, .5))     # just in front of the ball, so the chrome catches it
E_BANG = 12000.0

# ---------------------------------------------------------------- birds
BIRD_MAT = principled('bird', (.025, .022, .02), .7)

def make_bird(name):
    root = link_ob(bpy.data.objects.new(name, None))
    bpy.ops.mesh.primitive_uv_sphere_add(segments=10, ring_count=6, radius=1)
    body = bpy.context.active_object
    body.name = name + '_body'
    body.scale = (.21, .045, .05)
    body.data.materials.append(BIRD_MAT)
    body.parent = root
    wings = []
    for s in (1, -1):
        me = bpy.data.meshes.new(f'{name}_w{s}')
        me.from_pydata([(.06, .02 * s, 0), (-.09, .02 * s, 0), (.05, .33 * s, .03), (-.13, .30 * s, .03), (-.2, .72 * s, -.03)],
                       [], [(0, 1, 3, 2), (2, 3, 4)])
        me.materials.append(BIRD_MAT)
        w = link_ob(bpy.data.objects.new(f'{name}_w{s}', me))
        w.parent = root
        wings.append(w)
    return root, wings

FLOCK = dict(start=4.0, end=10.0, x0=-80.0, x1=80.0, y=115.0, z0=26.0, z1=31.0)
PAIR = dict(start=.4, end=5.4, x0=118.0, x1=-118.0, y=200.0, z0=40.0, z1=35.0)
BIRDS = []
for k, o in enumerate([(0, 0, 0), (-3.2, -2.5, 1.2), (-3.0, 2.8, -1.0), (-6.4, -4.6, 2.1), (-6.8, 5.0, -1.6)]):
    BIRDS.append((make_bird(f'bird{k}'), FLOCK, o, k))
for k, o in enumerate([(0, 0, 0), (2.5, 3.0, .8)]):
    BIRDS.append((make_bird(f'bird{5 + k}'), PAIR, o, 5 + k))

def bird_pose(fl, spec, o, seed):
    fs = fr(spec['start'])
    Lf = fr(spec['end']) - fs
    heading = 0.0 if spec['x1'] > spec['x0'] else math.pi
    if fl < fs or fl >= fs + Lf:                           # parked off screen, shrunk to nothing
        u = 0.0 if fl < fs else 1.0
        return (lerp(spec['x0'], spec['x1'], u) + o[0], spec['y'] + o[1], lerp(spec['z0'], spec['z1'], u) + o[2]), (0, 0, heading), 1e-4, 0.0
    t = (fl - fs) / FPS
    u = (fl - fs) / Lf
    x = lerp(spec['x0'], spec['x1'], u) + o[0]
    y = spec['y'] + o[1] + .6 * math.sin(TAU * .13 * t + seed)
    z = lerp(spec['z0'], spec['z1'], u) + o[2] + .35 * math.sin(TAU * .9 * t + seed * 1.7)
    fe = sm(-.25, .15, math.sin(TAU * (.33 + .1 * hs('fq', seed)) * t + hs('fp', seed) * TAU))   # flap, then glide
    fq = 3.0 + .6 * hs('ff', seed)
    wing = (1 - fe) * math.radians(5) + fe * (math.radians(8) + math.radians(36) * math.sin(TAU * fq * t + seed))
    pitch = -.06 * fe * math.cos(TAU * fq * t + seed)
    roll = .05 * math.sin(TAU * .4 * t + seed)
    return (x, y, z), (roll, pitch, heading), 1.0, wing

# ---------------------------------------------------------------- fish + splashes
FISH_MAT = principled('fish', (.75, .77, .8), .2, .9)
SPLASH_MAT = principled('splash', (.85, .88, .9), .2)
SPLASH_MAT.node_tree.nodes['Principled BSDF'].inputs['Emission Color'].default_value = (1.0, .85, .7, 1)
SPLASH_MAT.node_tree.nodes['Principled BSDF'].inputs['Emission Strength'].default_value = .6

def make_fish(name):
    root = link_ob(bpy.data.objects.new(name, None))
    bpy.ops.mesh.primitive_uv_sphere_add(segments=16, ring_count=8, radius=1)
    body = bpy.context.active_object
    body.name = name + '_body'
    body.scale = (.28, .05, .075)
    body.data.materials.append(FISH_MAT)
    body.parent = root
    me = bpy.data.meshes.new(name + '_tail')
    me.from_pydata([(-.24, 0, 0), (-.4, 0, .09), (-.4, 0, -.09), (-.36, 0, 0)], [], [(0, 1, 3), (0, 3, 2)])
    me.materials.append(FISH_MAT)
    tail = link_ob(bpy.data.objects.new(name + '_tail', me))
    tail.parent = root
    return root

def make_splash(name):
    rng = random.Random(zlib.crc32(name.encode()))
    verts, faces = [], []
    drops = [(rng.uniform(.5, 1.0), rng.uniform(0, TAU), rng.uniform(.3, 1.0)) for _ in range(16)]
    drops += [(rng.uniform(.05, .2), rng.uniform(0, TAU), rng.uniform(1.0, 1.5)) for _ in range(4)]
    for rho, a, h in drops:
        c = Vector((rho * math.cos(a), rho * math.sin(a), h))
        base = len(verts)
        for v in ((1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0), (0, 0, 1), (0, 0, -1)):
            verts.append(tuple(c + Vector(v) * .045))
        for a_, b_, c_ in ((0, 2, 4), (2, 1, 4), (1, 3, 4), (3, 0, 4), (2, 0, 5), (1, 2, 5), (3, 1, 5), (0, 3, 5)):
            faces.append((base + a_, base + b_, base + c_))
    me = bpy.data.meshes.new(name)
    me.from_pydata(verts, [], faces)
    me.materials.append(SPLASH_MAT)
    ob = link_ob(bpy.data.objects.new(name, me))
    ob.visible_shadow = False
    return ob

FISH = []
for k, ((bar_, x_, y_, h_), (s0, s1)) in enumerate(zip(JUMPS, JUMP_SURF)):
    d_ = Vector((math.cos(math.radians(h_)), math.sin(math.radians(h_)), 0))
    p0 = Vector((x_, y_, 0)) - d_ * .9
    FISH.append(dict(root=make_fish(f'fish{k}'), fs=fr(bar_), d=d_, p0=p0, h=math.radians(h_), s0=s0, s1=s1,
                     splash=[make_splash(f'splash{k}a'), make_splash(f'splash{k}b')]))

def fish_pose(fl, fi, seed):
    u = (fl - fi['fs']) / LJ
    uu = min(1.0, max(0.0, u))
    pos = fi['p0'] + fi['d'] * 1.8 * uu
    if u < 0 or u > 1:                                     # under the surface, out of sight
        return (pos.x, pos.y, -3.0), (0, 0, fi['h'])
    z = lerp(fi['s0'], fi['s1'], u) - .6 + 6 * u * (1 - u)
    dz = (fi['s1'] - fi['s0']) + 6 * (1 - 2 * u)
    pitch = math.atan2(dz, 1.8)
    t = u * TJ
    wig = .14 * math.sin(TAU * 6 * t + seed)
    return (pos.x, pos.y, z), (wig * .5, -pitch, fi['h'] + wig)

def splash_pose(fl, fi, which):
    u0 = U_OUT if which == 0 else U_IN
    fs = fi['fs'] + u0 * LJ
    pos = fi['p0'] + fi['d'] * 1.8 * u0
    zs = fi['s0'] if which == 0 else fi['s1']
    t = (fl - fs) / FPS
    hz = 3.2 * t - 4.9 * t * t
    if t < 0 or hz <= 0:
        return (pos.x, pos.y, zs), (1e-4, 1e-4, 1e-4)
    sxy = .5 * (1 - math.exp(-t / .1))
    return (pos.x, pos.y, zs), (sxy, sxy, hz)

# ---------------------------------------------------------------- fireworks over the hill (small, far)
FW = [  # burst bar, x, y, z, radius, colour
    (0.7, -3000, 6900, 470, 110, (1.0, .55, .18)),
    (2.6, -2650, 6600, 420, 85, (1.0, .25, .45)),
    (5.2, -3250, 7100, 520, 120, (.35, .75, 1.0)),
    (7.8, -2800, 6800, 440, 95, (1.0, .6, .3)),
    (11.25, -3050, 6950, 500, 125, (.8, .4, 1.0)),         # two right after the strike
    (11.6, -2600, 6700, 430, 90, (1.0, .55, .18)),
]
FW_E = 2.4
RISE = round(1.1 * FPS)
BURST_L = round(2.4 * FPS)
FIRE = []
for k, (bar_, x_, y_, z_, R_, col) in enumerate(FW):
    rng = random.Random(100 + k)
    verts, faces = [], []
    ns = 72
    for s in range(ns):
        zz = 1 - 2 * (s + .5) / ns
        rr = math.sqrt(1 - zz * zz)
        a = s * 2.399963 + rng.random() * .3
        d = (Vector((rr * math.cos(a), rr * math.sin(a), zz)) + Vector((rng.gauss(0, 1), rng.gauss(0, 1), rng.gauss(0, 1))) * .06).normalized()
        u_ = d.orthogonal().normalized()
        v_ = d.cross(u_)
        base = len(verts)
        for rad, wdt in ((.55, .004), (1.0, .014)):           # a streak: thin trail, brighter head
            for ox, oy in ((1, 0), (0, 1), (-1, 0), (0, -1)):
                verts.append(tuple(d * rad + (u_ * ox + v_ * oy) * wdt))
        for q in range(4):
            faces.append((base + q, base + (q + 1) % 4, base + 4 + (q + 1) % 4, base + 4 + q))
    me = bpy.data.meshes.new(f'fw{k}')
    me.from_pydata(verts, [], faces)
    mt = bpy.data.materials.new(f'fw{k}')
    mt.use_nodes = True
    nt = mt.node_tree
    nt.nodes.clear()
    link, m, vm = helpers(nt)
    tcn = nt.nodes.new('ShaderNodeTexCoord')
    nz = nt.nodes.new('ShaderNodeTexNoise'); nz.inputs['Scale'].default_value = 3.0
    nt.links.new(tcn.outputs['Object'], nz.inputs['Vector'])
    ev_ = nt.nodes.new('ShaderNodeValue')
    em = nt.nodes.new('ShaderNodeEmission'); em.inputs['Color'].default_value = (*col, 1)
    link(m('MULTIPLY', ev_.outputs[0], m('ADD', nz.outputs['Fac'], .45)), em.inputs['Strength'])
    nt.links.new(em.outputs[0], nt.nodes.new('ShaderNodeOutputMaterial').inputs['Surface'])
    me.materials.append(mt)
    sparks = link_ob(bpy.data.objects.new(f'fw{k}', me))
    sparks.visible_shadow = False
    bpy.ops.mesh.primitive_uv_sphere_add(segments=8, ring_count=6, radius=1)
    rocket = bpy.context.active_object
    rocket.name = f'rocket{k}'
    rocket.visible_shadow = False
    rmat, rem = emission_mat(f'rocket{k}', (1.0, .75, .45), 0.0)
    rocket.data.materials.append(rmat)
    FIRE.append(dict(fb=fr(bar_), x=x_, y=y_, z=z_, R=R_, sparks=sparks, val=ev_.outputs[0], rocket=rocket, rem=rem))

# ---------------------------------------------------------------- bake every frame
prev = [None] * N
for f in range(NL + OV):
    fl = f % NL
    # letters (rotations unwrapped so motion blur never sees a 2*pi jump)
    for i, e in enumerate(parents):
        loc, rot, scl = POS[fl][i]
        rot = list(rot)
        if prev[i] is not None:
            for k in range(3):
                rot[k] += TAU * round((prev[i][k] - rot[k]) / TAU)
        prev[i] = rot
        e.location, e.rotation_euler, e.scale = loc, rot, scl
        key(e, 'location', f); key(e, 'rotation_euler', f); key(e, 'scale', f)
    # chrome film: swirls on a circle so it repeats every loop, flares at the strike
    if FILM:
        a = TAU * fl / NL
        g = after_bang(fl, .35)
        FILM[0].inputs[0].default_value = .6 * math.cos(2 * a)
        FILM[0].inputs[1].default_value = .6 * math.sin(2 * a)
        FILM[0].inputs[2].default_value = .35 * math.sin(a)
        FILM[1].inputs['To Max'].default_value = 820 + 420 * g
        FILM[1].inputs['To Min'].default_value = 120 - 70 * g
        for s in range(3):
            key(FILM[0].inputs[s], 'default_value', f)
        key(FILM[1].inputs['To Max'], 'default_value', f)
        key(FILM[1].inputs['To Min'], 'default_value', f)
    # sky lights up with the strike
    bg.inputs['Strength'].default_value = SKY_STRENGTH * (1 + 3.0 * flash(fl))
    key(bg.inputs['Strength'], 'default_value', f)
    bang_d.energy = E_BANG * flash(fl)
    key(bang_d, 'energy', f)
    # clouds
    for ob, env, drift, em, (az0, el0, fs, Lf, ddeg) in cloud_rig:
        u = win(fl, fs, Lf)
        uu = u / Lf if u is not None else 1.0
        env.outputs[0].default_value = sm(0, .28, uu) * (1 - sm(.72, 1, uu)) if u is not None else 0.0
        az = math.radians(az0 + ddeg * uu)
        el = math.radians(el0 + .5 * math.sin(math.pi * uu))
        ob.location = Vector((math.sin(az) * math.cos(el), math.cos(az) * math.cos(el), math.sin(el))) * CDIST
        ob.rotation_euler = (math.radians(90) + el, 0, -az)
        drift.inputs[0].default_value = .18 * uu
        em.inputs['Strength'].default_value = .8 * (1 + 2.5 * flash(fl))
        key(ob, 'location', f); key(ob, 'rotation_euler', f)
        key(env.outputs[0], 'default_value', f); key(drift.inputs[0], 'default_value', f)
        key(em.inputs['Strength'], 'default_value', f)
    # camera: a punch and a shake on the strike
    tau = (fl - FB) / FPS
    if tau >= 0:
        a = math.radians(.45) * math.exp(-tau * 5)
        shx, shz = a * math.sin(TAU * 9 * tau), a * .8 * math.sin(TAU * 7 * tau + 1)
        cd.lens = LENS * (1 + .03 * (1 - math.exp(-tau * 30)) * math.exp(-tau * 3.5))
    else:
        shx = shz = 0.0
        cd.lens = LENS
    co.rotation_euler = (math.radians(90) + PITCH + shx, 0, shz)
    key(co, 'rotation_euler', f); key(cd, 'lens', f)
    # birds
    for (root, wings), spec, o, seed in BIRDS:
        loc, rot, s, wing = bird_pose(fl, spec, o, seed)
        root.location, root.rotation_euler, root.scale = loc, rot, (s, s, s)
        wings[0].rotation_euler = (wing, 0, 0)
        wings[1].rotation_euler = (-wing, 0, 0)
        key(root, 'location', f); key(root, 'rotation_euler', f); key(root, 'scale', f)
        key(wings[0], 'rotation_euler', f); key(wings[1], 'rotation_euler', f)
    # fish
    for k, fi in enumerate(FISH):
        loc, rot = fish_pose(fl, fi, k)
        fi['root'].location, fi['root'].rotation_euler = loc, rot
        key(fi['root'], 'location', f); key(fi['root'], 'rotation_euler', f)
        for w_, sp in enumerate(fi['splash']):
            sp.location, sp.scale = splash_pose(fl, fi, w_)
            key(sp, 'location', f); key(sp, 'scale', f)
    # fireworks
    for k, fw in enumerate(FIRE):
        u = win(fl, fw['fb'] - RISE, RISE)
        if u is None:
            top = win(fl, fw['fb'], NL // 2) is not None        # after the burst it waits at the top
            fw['rocket'].location = (fw['x'], fw['y'], fw['z'] if top else 120.0)
            fw['rocket'].scale = (1e-4,) * 3
            fw['rem'].inputs['Strength'].default_value = 0.0
        else:
            t = u / RISE
            fw['rocket'].location = (fw['x'] + 6 * math.sin(7 * t + k), fw['y'], 120 + (fw['z'] - 120) * (1 - (1 - t) ** 2))
            fw['rocket'].scale = (2.5,) * 3
            fw['rem'].inputs['Strength'].default_value = 25 * (.6 + .4 * hs('rk', k, fl))
        u = win(fl, fw['fb'], BURST_L)
        if u is None:
            fw['sparks'].location = (fw['x'], fw['y'], fw['z'])
            fw['sparks'].scale = (1e-4,) * 3
            fw['val'].default_value = 0.0
        else:
            t = u / FPS
            fw['sparks'].location = (fw['x'], fw['y'], fw['z'] - 7 * t * t)
            fw['sparks'].scale = (fw['R'] * (1 - math.exp(-t / .22)),) * 3
            fw['val'].default_value = FW_E * (1 - sm(.1, 2.3, t)) * (1 + 1.2 * math.exp(-t / .06))
        key(fw['rocket'], 'location', f); key(fw['rocket'], 'scale', f)
        key(fw['rem'].inputs['Strength'], 'default_value', f)
        key(fw['sparks'], 'location', f); key(fw['sparks'], 'scale', f)
        key(fw['val'], 'default_value', f)
    # light from the arcs
    mids, en = [], 0.0
    for ev in EV:
        u = win(fl, ev['start'], len(ev['pat']))
        if u is not None and ev['pat'][u] >= 0 and ev['energy'] > 0:
            A, B = ev['ends'](fl)
            mids.append((A + B) / 2)
            en += ev['energy']
    if mids:
        arc_o.location = sum(mids, Vector()) / len(mids)
    arc_d.energy = en
    key(arc_o, 'location', f); key(arc_d, 'energy', f)

# bolts: shown only on their strobe frames, placed between their two ends
for ev in EV:
    L = len(ev['pat'])
    for k, ob in enumerate(ev['shapes']):
        ob.hide_render = True
        key(ob, 'hide_render', 0)
        hidden = True
        for f in range(NL + OV):
            fl = f % NL
            u = win(fl, ev['start'], L)
            want = not (u is not None and ev['pat'][u] == k)
            if want != hidden:
                ob.hide_render = want
                key(ob, 'hide_render', f)
                hidden = want
            if win(fl, ev['start'] - 1, L + 2) is not None:
                A, B = ev['ends'](fl)
                d = B - A
                ob.location = A
                ob.rotation_euler = d.to_track_quat('Z', 'Y').to_euler('XYZ', ob.rotation_euler)
                ob.scale = (d.length,) * 3
                key(ob, 'location', f); key(ob, 'rotation_euler', f); key(ob, 'scale', f)

# every animation runs at constant speed: the default eased curves made the water start still,
# rush in the middle and brake at the end. Visibility stays a hard switch.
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
    hard = fc.data_path == 'hide_render'
    for kp in fc.keyframe_points:
        kp.interpolation = 'CONSTANT' if hard else 'LINEAR'
    fc.extrapolation = 'CONSTANT' if hard else 'LINEAR'
print(f'linear fcurves: {n_fc}', flush=True)

if '--check' in argv:
    print(f'NL={NL} OV={OV} F_REL={F_REL} F_V={F_V} FB={FB} FS={FS:.3f} LZ={[round(v, 3) for v in LZ]}')
    print(f'collisions logged: {len(hits)}; loose arcs at bars {[round(e["start"] / NL * LOOP_BARS, 2) for e in EV if e["name"].startswith("arc")]}')
    print(f'bolt events: {len(EV)}, bolt objects: {sum(len(e["shapes"]) for e in EV)}; stars: {len(star_verts) // 6}')
    print(f'fish surface heights: {[(round(a, 2), round(b, 2)) for a, b in JUMP_SURF]}')
    # largest frame-to-frame jump of each letter vs its typical step (the ball's buzz and the burst are meant to jump)
    skip = set(range(fr(10.3) - 1, FB + 6))
    worst = []
    for i in range(N):
        pts = [POS[f % NL][i][0] for f in range(NL + 1)]
        st_ = [math.dist(pts[k], pts[k + 1]) for k in range(NL)]
        acc = [(abs(st_[k + 1] - st_[k]), k) for k in range(NL - 1) if k not in skip]
        a, k = max(acc)
        worst.append((a, i, k, sorted(st_)[NL // 2], max(st_)))
    for a, i, k, med, mx in sorted(worst, reverse=True)[:6]:
        print(f'letter {i} {CH[i]!r}: max accel-jump {a:.3f} at frame {k} (bar {k / NL * LOOP_BARS:.2f}); median step {med:.3f} max step {mx:.3f}')
    seam = max(math.dist(POS[NL - 1][i][0], POS[0][i][0]) for i in range(N))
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

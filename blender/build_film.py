"""state_of_flow_: one short story in a loop, the chrome letters of state_of_flow_ over the sea, rendered in Blender.

Run:  blender -b -P build_film.py -- --look sunset|night|peak --res 960x540 --fps 30 --samples 16 --out /path/frames
      [--frames 0,120] [--save scene.blend] [--check]

Sintonia, 24 bars at 122 bpm (about 47 s): each letter alone, crossing the view on its own like the old DVD
logo, never stopping. A pulse runs through the water on every bar; when it reaches a letter, the letter wakes,
rises and joins the others in a roda, all swaying on the same beat. A gust tries to scatter them; they find the beat again. The roda closes
into a spinning ball, lightning strikes on the drop and the ball opens into state_of_flow_, the sky answering
with a few fireworks over the hill. Then one by one they let go and drift back to their places on the water,
which is where the film starts. Every move is a blend of smooth paths, no impacts.

The three looks share the story, so the page can switch between them mid-loop: sunset, night (22h, moonlight,
a faint aurora, a glowing sea) and peak (03h, no moon, a strong aurora). Frames 0..NL-1 are the loop;
NL..NL+OV-1 repeat everything periodic over water that keeps moving, so post.sh can crossfade the sea into a
seamless loop.
"""
import bpy, math, os, sys, random, zlib
from mathutils import Vector, Matrix

argv = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else []
def arg(name, default):
    return argv[argv.index(name) + 1] if name in argv else default

LOOK = arg('--look', 'sunset')
RW, RH = map(int, arg('--res', '960x540').split('x'))
FPS = int(arg('--fps', '30'))
SAMPLES = int(arg('--samples', '16'))
OUT = arg('--out', '/tmp/sof_b2b_frames')
FRAMES = arg('--frames', 'all')
SAVE = arg('--save', '')
HERE = os.path.dirname(os.path.abspath(__file__))
FONT = os.path.join(HERE, 'fonts', 'Neuton-ExtraBold.ttf')

BPM = 122
BAR = 4 * 60 / BPM
LOOP_BARS = 24                     # the whole story, once
NL = round(LOOP_BARS * BAR * FPS)  # frames in one loop
OV = FPS                           # overlap for the water crossfade

def fr(bar):
    return round(bar * BAR * FPS)

LINES = ['state_of_flow_']
LSCALE = [1.0]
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

# ---------------------------------------------------------------- the story (sintonia), in bars
# 0-3    each letter alone over the sea, drifting in its own time
# 3-13   a pulse runs through the water on every bar; when it reaches a letter, the letter wakes, rises and
#        joins the roda, swaying on the beat with the others; at 10.5 a gust tries to scatter them
# 13.5   the roda closes into a spinning ball
# 16     the drop: lightning, the ball opens into state_of_flow_ and the sky answers
# 20-24  one by one they let go and drift back to their places on the water: the end is the start
PULSES = list(range(3, 20))         # bars with a pulse through the water
RING_L = 1.9                        # bars a pulse lives
RV = 7.0                            # pulse speed over the water (m per bar)
RC = (0.0, D)                       # where the pulses start: on the water under the name
WAKE_T = 2.0                        # bars to rise into the roda
GUST = 10.5                         # the gust
WIND_DIR = 1                        # from the left
VORT, BANG = 13.5, 16.0             # the roda starts closing; the drop
OPEN0, OPEN_T = BANG - .3, 1.05     # the ball opens into the name
FREE0, FREE1 = 20.0, 21.4           # first and last letter to let go
HOMEWARD = 2.4                      # bars to drift back down
FB = fr(BANG)

# ---------------------------------------------------------------- looks: the later the hour, the more colour
LOOKS = {
    'sunset': dict(exposure=-.4, ring=((1.0, .66, .38), 1.8), stars=320, star_e=10.0, aurora=0.0, bio=0.0, film=(120, 820), film_rate=4,
                   cloud=((.32, .3, .38), (1.0, .56, .42), .8), hill=((.012, .035, .02), (.95, .62, .45), .22),
                   fw_e=2.4, meteors=2, bolt=(.6, .77, 1.0),
                   flash_sky=3.0),
    'night': dict(exposure=-.1, moon=(-13.0, 14.0), sky=((.006, .009, .02), (.0007, .001, .0028)),
                  refl=((.42, .52, .85), (.3, .75, .65), .6), ring=((.08, .95, .78), 1.1), stars=700, star_e=16.0, aurora=.3, bio=.55, film=(90, 1000), film_rate=5,
                  cloud=((.03, .035, .05), (.3, .36, .52), .35), hill=((.004, .006, .01), (.25, .32, .5), .05),
                  fw_e=3.0, meteors=5, bolt=(.62, .72, 1.0),
                  flash_sky=8.0),
    'peak': dict(exposure=0.0, moon=None, sky=((.0025, .0035, .006), (.0002, .0003, .0008)),
                 refl=((.45, .9, .7), (.6, .5, 1.0), .6), ring=((.08, .95, .78), 1.3), stars=1000, star_e=20.0, aurora=1.0, bio=1.0, film=(60, 1250), film_rate=6,
                 cloud=((.012, .02, .02), (.18, .5, .42), .3), hill=((.002, .004, .004), (.1, .4, .3), .04),
                 fw_e=3.4, meteors=7, bolt=(.72, .64, 1.0),
                 flash_sky=10.0),
}
LK = LOOKS[LOOK]
NIGHT = LOOK != 'sunset'
AUR_GAIN = .11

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

def since(fl, f0):
    """Frames since f0, going round the loop (0..NL-1)."""
    return (fl - f0) % NL

def sky_dir(az_deg, el_deg):
    az, el = math.radians(az_deg), math.radians(el_deg)
    return Vector((math.sin(az) * math.cos(el), math.cos(az) * math.cos(el), math.sin(el)))

# lightning strobe: brightness by frame offset from the strike
FLASH = {-3: .12, 0: 1.0, 1: .75, 2: .12, 3: .5, 4: .08, 6: .42, 7: .3, 8: .06}
STRIKES = [(FB, 1.0)]

def flash(fl):
    s = 0.0
    for f0, k in STRIKES:
        s += k * FLASH.get((fl - f0 + NL // 2) % NL - NL // 2, 0.0)
    return s

def pulse_amp(pb):
    """How bright each pulse is: faint at first, growing as the letters join, strongest on the drop."""
    if pb < BANG:
        return .4 + .6 * sm(3, 12, pb)
    if pb == BANG:
        return 1.5
    return 1.0 - .2 * (pb - BANG)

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

def more_helpers(nt):
    link, m, vm = helpers(nt)
    def comb(a, b, c):
        n = nt.nodes.new('ShaderNodeCombineXYZ')
        link(a, n.inputs[0]); link(b, n.inputs[1]); link(c, n.inputs[2])
        return n.outputs[0]
    def smooth(v, a, b, lo=0.0, hi=1.0):
        n = nt.nodes.new('ShaderNodeMapRange'); n.interpolation_type = 'SMOOTHSTEP'
        link(v, n.inputs['Value'])
        n.inputs['From Min'].default_value, n.inputs['From Max'].default_value = a, b
        n.inputs['To Min'].default_value, n.inputs['To Max'].default_value = lo, hi
        return n.outputs['Result']
    def noise(vec, scale, detail=2.0, rough=.5, w=None):
        n = nt.nodes.new('ShaderNodeTexNoise')
        if w is not None:
            n.noise_dimensions = '4D'
            link(w, n.inputs['W'])
        link(vec, n.inputs['Vector'])
        n.inputs['Scale'].default_value = scale
        n.inputs['Detail'].default_value = detail
        n.inputs['Roughness'].default_value = rough
        return n.outputs['Fac']
    return link, m, vm, comb, smooth, noise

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

def keyed_value(nt, v0, v1):
    """A value node running linearly from v0 at frame 0 to v1 at the last frame (water-like, not periodic)."""
    n = nt.nodes.new('ShaderNodeValue')
    n.outputs[0].default_value = v0
    key(n.outputs[0], 'default_value', 0)
    n.outputs[0].default_value = v1
    key(n.outputs[0], 'default_value', NL + OV)
    return n.outputs[0]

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
sc.view_settings.exposure = LK['exposure']
try:
    sc.view_settings.look = 'AgX - Medium High Contrast'
except TypeError:
    pass
sc.render.image_settings.file_format = 'PNG'
sc.render.image_settings.color_depth = '8'

# ---------------------------------------------------------------- key light: the low sun, the moon, or nothing but the aurora
sun_dir = sky_dir(21.0, 2.2)
moon_dir = sky_dir(*LK['moon']) if NIGHT and LK.get('moon') else None
ld = bpy.data.lights.new('key', 'SUN')
if not NIGHT:
    key_dir, ld.energy, ld.color, ld.angle = sun_dir, 1.6, (1.0, 0.72, 0.48), math.radians(0.9)
elif moon_dir:
    key_dir, ld.energy, ld.color, ld.angle = moon_dir, .35, (.62, .7, 1.0), math.radians(.5)
else:
    key_dir, ld.energy, ld.color, ld.angle = sky_dir(0.0, 30.0), .1, (.45, 1.0, .75), math.radians(20)
lo = link_ob(bpy.data.objects.new('key', ld))
lo.rotation_euler = (-key_dir).to_track_quat('-Z', 'Y').to_euler()

# the disc (EEVEE draws none from the sky texture)
if not NIGHT or moon_dir:
    big = not NIGHT
    bpy.ops.mesh.primitive_uv_sphere_add(segments=48, ring_count=24,
                                         radius=15000 * math.tan(math.radians(.42 if big else .27)), location=key_dir * 15000)
    disc = bpy.context.active_object
    disc.name = 'disc'
    disc.data.materials.append(emission_mat('disc', (1.0, 0.78, 0.55) if big else (.86, .89, 1.0), 40.0 if big else 6.0)[0])
    disc.visible_shadow = False

# ---------------------------------------------------------------- sky
world = bpy.data.worlds.new('sky')
sc.world = world
world.use_nodes = True
wn = world.node_tree.nodes
wl = world.node_tree.links
wn.clear()
bg = wn.new('ShaderNodeBackground')
wl.new(bg.outputs['Background'], wn.new('ShaderNodeOutputWorld').inputs['Surface'])
if not NIGHT:
    sky = wn.new('ShaderNodeTexSky')
    for t in ('MULTIPLE_SCATTERING', 'NISHITA'):
        try:
            sky.sky_type = t
            break
        except TypeError:
            pass
    sky.sun_elevation = math.radians(2.2)
    sky.sun_rotation = math.radians(21.0)
    for k, v in (('altitude', 30), ('air_density', 1.0), ('aerosol_density', 0.6), ('dust_density', 0.6),
                 ('ozone_density', 1.0), ('sun_size', math.radians(0.9))):
        if hasattr(sky, k):
            setattr(sky, k, v)
    wl.new(sky.outputs['Color'], bg.inputs['Color'])
    BG_BASE = 0.1
else:
    # a dark gradient, the moon's halo and an aurora, mirrored dimly below the horizon so the chrome
    # and the sea reflect them from every side
    link, m, vm, comb, smooth, noise = more_helpers(world.node_tree)
    dirv = vm('NORMALIZE', wn.new('ShaderNodeTexCoord').outputs['Generated'])
    sp = wn.new('ShaderNodeSeparateXYZ'); wl.new(dirv, sp.inputs[0])
    dx, dy, dz = sp.outputs['X'], sp.outputs['Y'], sp.outputs['Z']
    up = m('ABSOLUTE', dz)
    sea = m('SUBTRACT', 1.0, m('MULTIPLY', m('LESS_THAN', dz, 0.0), .65))
    hz, zen = LK['sky']
    gr = wn.new('ShaderNodeMix'); gr.data_type = 'RGBA'
    link(m('POWER', up, .45), gr.inputs[0])
    gr.inputs[6].default_value = (*hz, 1)
    gr.inputs[7].default_value = (*zen, 1)
    col = gr.outputs[2]
    W = keyed_value(world.node_tree, 0.0, .05 * (NL + OV) / FPS)
    phi = m('ARCTAN2', dx, dy)
    def curtain(sd, base, amp, lo_, hi_, gain):
        """One aurora curtain: a folded hem, brightest just above it, fine rays, gaps between the folds."""
        hem = m('ADD', base, m('MULTIPLY', noise(comb(m('MULTIPLY', phi, 2.4), sd, 0.0), 1.0, 3.0, w=m('MULTIPLY', W, .6)), amp))
        rel_ = m('SUBTRACT', up, hem)
        edge = smooth(rel_, 0.0, .02)
        fall = m('EXPONENT', m('MULTIPLY', m('MAXIMUM', rel_, 0.0), -1 / .1))
        band = smooth(noise(comb(m('MULTIPLY', phi, 2.0), sd + 5.0, 0.0), 1.0, 2.0, w=m('MULTIPLY', W, .8)), lo_, hi_)
        rays = m('ADD', .6, m('MULTIPLY', noise(comb(m('MULTIPLY', phi, 28.0), sd, 0.0), 1.0, 1.0, w=m('MULTIPLY', W, 2.0)), .55))
        return m('MULTIPLY', m('MULTIPLY', band, edge), m('MULTIPLY', fall, m('MULTIPLY', rays, gain))), rel_
    ia, rel = curtain(0.0, -.02, .3, .48, .76, 1.0)
    ib, _ = curtain(9.0, .1, .2, .55, .8, .55)
    inten = m('MULTIPLY', m('ADD', ia, ib), m('MULTIPLY', sea, LK['aurora'] * AUR_GAIN))
    ramp = wn.new('ShaderNodeValToRGB')
    link(m('MULTIPLY', rel, 1 / .18, clamp=True), ramp.inputs['Fac'])
    els = ramp.color_ramp.elements
    els[0].position, els[0].color = 0.0, (.12, 1.0, .42, 1)       # light green at the hem
    els[1].position, els[1].color = 1.0, (.55, .22, 1.0, 1)       # violet at the top
    els.new(.42).color = (.06, .85, .78, 1)                       # translucent blue-green between
    col = vm('ADD', col, vm('SCALE', ramp.outputs['Color'], inten))
    if moon_dir:
        dm = vm('DOT_PRODUCT', dirv, tuple(moon_dir))
        g = m('ADD', m('MULTIPLY', m('EXPONENT', m('MULTIPLY', m('SUBTRACT', dm, 1.0), 1 / .0035)), .05),
              m('MULTIPLY', m('EXPONENT', m('MULTIPLY', m('SUBTRACT', dm, 1.0), 1 / .06)), .012))
        col = vm('ADD', col, vm('SCALE', (.62, .7, 1.0), m('MULTIPLY', g, sea)))
    # behind the camera (never on screen, only in the chrome): a soft lit horizon, so the letters read at night
    behind = smooth(dy, -.05, -.45)
    hzb = m('ADD', m('EXPONENT', m('MULTIPLY', m('ABSOLUTE', m('SUBTRACT', dz, .03)), -1 / .12)), m('MULTIPLY', smooth(dz, -.2, .6), .25))
    rc = wn.new('ShaderNodeMix'); rc.data_type = 'RGBA'
    link(noise(comb(m('MULTIPLY', phi, 1.3), 7.0, 0.0), 1.0, 2.0, w=m('MULTIPLY', W, 1.5)), rc.inputs[0])
    rc.inputs[6].default_value = (*LK['refl'][0], 1)
    rc.inputs[7].default_value = (*LK['refl'][1], 1)
    var = m('ADD', .6, m('MULTIPLY', noise(comb(m('MULTIPLY', phi, 2.2), 0.0, 1.0), 1.0, 2.0), .8))
    col = vm('ADD', col, vm('SCALE', rc.outputs[2], m('MULTIPLY', m('MULTIPLY', behind, hzb), m('MULTIPLY', var, LK['refl'][2]))))
    wl.new(col, bg.inputs['Color'])
    BG_BASE = 1.0
bg.inputs['Strength'].default_value = BG_BASE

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
    mt = bpy.data.materials.new(name)
    mt.use_nodes = True
    nt = mt.node_tree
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
    link, m, vm, comb, smooth, noise = more_helpers(nt)
    gs = nt.nodes.new('ShaderNodeSeparateXYZ'); nt.links.new(geo.outputs['Position'], gs.inputs[0])
    # the pulse: rings of light running out through the water from under the name, one a bar
    ddx, ddy = m('SUBTRACT', gs.outputs['X'], RC[0]), m('SUBTRACT', gs.outputs['Y'], RC[1])
    dist = m('SQRT', m('ADD', m('MULTIPLY', ddx, ddx), m('MULTIPLY', ddy, ddy)))
    ring = None
    for k in range(2):                       # two at a time: even and odd bars
        R_, I_, W_ = (nt.nodes.new('ShaderNodeValue').outputs[0] for _ in range(3))
        R_.default_value, I_.default_value, W_.default_value = 0.0, 0.0, 1.0
        q = m('DIVIDE', m('SUBTRACT', dist, R_), W_)
        g = m('MULTIPLY', I_, m('EXPONENT', m('MULTIPLY', m('MULTIPLY', q, q), -1.0)))
        ring = g if ring is None else m('ADD', ring, g)
        RING.append((R_, I_, W_))
    # not a neon circle: light caught in the moving water, in broken sparkles along the ripples
    spark = smooth(noise(vm('MULTIPLY', geo.outputs['Position'], (2.4, .9, 1.0)), 1.0, 4.0, .6), .52, .74)
    tex = m('ADD', .08, m('MULTIPLY', spark, m('ADD', .4, m('MULTIPLY', smooth(gs.outputs['Z'], -.05, .25), .6))))
    rcol, rgain = LK['ring']
    em_ = m('MULTIPLY', ring, m('MULTIPLY', tex, rgain))
    if LK['bio'] > 0:
        # bioluminescence: plankton lighting up along the crests and in drifting patches
        bw = keyed_value(nt, 0.0, .35 * (NL + OV) / FPS)
        crest = smooth(gs.outputs['Z'], -.1, .3)
        vo = nt.nodes.new('ShaderNodeTexVoronoi'); vo.voronoi_dimensions = '4D'
        vo.inputs['Scale'].default_value = 2.6
        nt.links.new(mp.outputs['Vector'], vo.inputs['Vector']); link(bw, vo.inputs['W'])
        spot = smooth(vo.outputs['Distance'], 0.0, .12, 1.0, 0.0)
        patch = smooth(noise(vm('SCALE', geo.outputs['Position'], .06), 1.0, 2.0, w=m('MULTIPLY', bw, .5)), .42, .66)
        bio = m('MULTIPLY', m('MULTIPLY', m('ADD', m('MULTIPLY', crest, .85), .15), spot),
                m('MULTIPLY', m('ADD', .2, m('MULTIPLY', patch, .8)), 30.0 * LK['bio']))
        em_ = m('ADD', bio, em_)
    p.inputs['Emission Color'].default_value = (*rcol, 1)
    link(em_, p.inputs['Emission Strength'])
    return mt

RING = []                                  # (radius, brightness, width) of the two live pulses
WATER = water_material('water')
bpy.ops.mesh.primitive_plane_add(size=2, location=(0, 0, 0))
ocean = bpy.context.active_object
ocean.name = 'ocean'
om = ocean.modifiers.new('ocean', 'OCEAN')
om.geometry_mode = 'GENERATE'
# wind picked so the peak swell period is one phrase of 4 bars at 122 bpm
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
dif.inputs['Color'].default_value = (*LK['hill'][0], 1)
emi = hn.nodes.new('ShaderNodeEmission')
emi.inputs['Color'].default_value = (*LK['hill'][1], 1)
emi.inputs['Strength'].default_value = LK['hill'][2]
mix = hn.nodes.new('ShaderNodeMixShader')
mix.inputs['Fac'].default_value = 0.35
out = hn.nodes.new('ShaderNodeOutputMaterial')
hn.links.new(dif.outputs['BSDF'], mix.inputs[1])
hn.links.new(emi.outputs['Emission'], mix.inputs[2])
hn.links.new(mix.outputs['Shader'], out.inputs['Surface'])
hill.data.materials.append(hm)

# ---------------------------------------------------------------- stars (at sunset only where the sky is still dark)
STAR_E = LK['star_e']
star_verts, star_faces, star_data = [], [], []
rng_ = random.Random(11)
SD = 9500.0
for _ in range(LK['stars']):
    azd, eld = rng_.uniform(-40, 40), 2 + 30 * rng_.random() ** .85
    d_ = sky_dir(azd, eld)
    if NIGHT:
        fade = sm(1.0, 6.0, eld) * (sm(3, 14, math.degrees(d_.angle(moon_dir))) if moon_dir else 1.0)
    else:
        fade = sm(4, 15, eld) * sm(10, 40, math.degrees(d_.angle(sun_dir)))
    r_ = SD * math.radians(.016) * (.8 + .6 * rng_.random())   # a pixel or two across
    bri = fade * (.2 + .8 * rng_.random() ** 6)
    tw = rng_.choice((44, 52, 68, 76, 92))
    ph_ = rng_.random()
    if fade < .03:
        continue
    c_ = d_ * SD
    base = len(star_verts)
    for v in ((1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0), (0, 0, 1), (0, 0, -1)):
        star_verts.append(tuple(c_ + Vector(v) * r_))
    for a, b_, c in ((0, 2, 4), (2, 1, 4), (1, 3, 4), (3, 0, 4), (2, 0, 5), (1, 2, 5), (3, 1, 5), (0, 3, 5)):
        star_faces.append((base + a, base + b_, base + c))
    star_data += [(bri, tw / 128, ph_)] * 6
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
sph = m('ADD', m('MULTIPLY', m('MULTIPLY', ssp.outputs['Y'], 128.0), STAR_T.outputs[0]), m('MULTIPLY', ssp.outputs['Z'], TAU))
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
rng_ = random.Random(21)
CLOUDS = []   # azimuth, elevation, width (deg), aspect, first bar, life (bars), drift (deg), seed
NCLOUD = 6
for k in range(NCLOUD):
    CLOUDS.append((rng_.uniform(-24, 33), rng_.uniform(6, 18), rng_.uniform(15, 24), rng_.uniform(.26, .34),
                   (k * LOOP_BARS / NCLOUD + rng_.uniform(-.8, .8)) % LOOP_BARS, rng_.uniform(8.5, 11), -rng_.uniform(5, 8), k + 1))
CDIST = 3000.0
CL_SHADE, CL_LIT, CL_E = LK['cloud']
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
    d1 = dens(vm('ADD', uv, (.025, -.04, 0.0)))              # a step toward the low light on the right
    sep = nt.nodes.new('ShaderNodeSeparateXYZ'); nt.links.new(uv, sep.inputs[0])
    under = m('MULTIPLY', m('SUBTRACT', .5, sep.outputs['Y']), .9)   # lit from below
    lit = m('ADD', m('MULTIPLY', m('SUBTRACT', d0, d1), 3.0), under, clamp=True)
    mx = nt.nodes.new('ShaderNodeMix'); mx.data_type = 'RGBA'
    link(lit, mx.inputs[0])
    mx.inputs[6].default_value = (*CL_SHADE, 1)
    mx.inputs[7].default_value = (*CL_LIT, 1)
    em = nt.nodes.new('ShaderNodeEmission'); em.inputs['Strength'].default_value = CL_E
    nt.links.new(mx.outputs[2], em.inputs['Color'])
    tr = nt.nodes.new('ShaderNodeBsdfTransparent')
    ms = nt.nodes.new('ShaderNodeMixShader')
    link(m('MULTIPLY', d0, .5), ms.inputs['Fac'])
    nt.links.new(tr.outputs[0], ms.inputs[1]); nt.links.new(em.outputs[0], ms.inputs[2])
    nt.links.new(ms.outputs[0], nt.nodes.new('ShaderNodeOutputMaterial').inputs['Surface'])
    ob.data.materials.append(mt)
    cloud_rig.append((ob, env, drift, em, (az0, el0, fr(sb), fr(lb), ddeg)))

# ---------------------------------------------------------------- chrome: thin film and heat
chrome = bpy.data.materials.new('chrome')
chrome.use_nodes = True
cn = chrome.node_tree
pb = cn.nodes['Principled BSDF']
pb.inputs['Roughness'].default_value = 0.06
link, m, vm, comb, smooth, noise = more_helpers(cn)
tc = cn.nodes.new('ShaderNodeTexCoord')
tco = tc.outputs['Object']
pb.inputs['Base Color'].default_value = (0.97, 0.95, 0.92, 1)
pb.inputs['Metallic'].default_value = 1.0
FILM = None
if 'Thin Film Thickness' in pb.inputs:
    # psychedelia: oil-on-water sheen swirling over the metal, wider as the night goes on
    swirl = cn.nodes.new('ShaderNodeCombineXYZ')
    nz = cn.nodes.new('ShaderNodeTexNoise')
    nz.inputs['Scale'].default_value = 1.15
    nz.inputs['Detail'].default_value = 1.5
    cn.links.new(vm('ADD', tco, swirl.outputs[0]), nz.inputs['Vector'])
    mr = cn.nodes.new('ShaderNodeMapRange')
    mr.inputs['To Min'].default_value, mr.inputs['To Max'].default_value = LK['film']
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
GAP_A = 0.07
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

# lines stacked from their real ink, then the block centred
top = [max((vb[i][1] - XH / 2) * FS * LSCALE[l] for i in ids) for l, ids in enumerate(IDX)]
bot = [min((vb[i][0] - XH / 2) * FS * LSCALE[l] for i in ids) for l, ids in enumerate(IDX)]
GAP_L = .2 * FS
zl = [0.0]
for l in range(1, len(LINES)):
    zl.append(zl[-1] + bot[l - 1] - GAP_L - top[l])
mid = (zl[0] + top[0] + zl[-1] + bot[-1]) / 2
LZ = [z - mid for z in zl]

# periodic helpers: everything that touches the formed words repeats every loop
def per(seed, p, harmonics=(1, 2, 3)):
    s = 0.0
    for h in harmonics:
        s += math.sin(TAU * h * p + hs(seed, h) * TAU) / h
    return s / 1.83

def center(p):
    return 2.2 * per('cx', p, (3, 4, 7)), CENTER_Z + .15 + .6 * per('cz', p, (4, 5, 9))   # the words never stop drifting

SWELLS = LOOP_BARS // 4

def formation(p, i):
    """Where letter i sits when the words are together (world x, z, rot, scale)."""
    l = LINE[i]
    x, z, rot = XA[i], LZ[l], 0.0
    # the words ride the sea swell (one swell every 4 bars) and never stop drifting
    ph = TAU * SWELLS * p - .45 * (x / FS)
    z += .07 * FS * math.sin(ph) + .022 * FS * math.sin(2 * ph + 1.3)
    rot += .075 * math.cos(ph) + .03 * math.cos(2 * ph + 1.3)
    cx, cz = center(p)
    return x + cx, z + cz, rot, LSCALE[l]

# ---------------------------------------------------------------- the letters' story
RU = [.3 * FS + .15 * W1[i] * FS for i in range(N)]       # rough radius of each letter at scale 1
TAN_H = SENSOR / 2 / LENS                                  # half width of the view per metre of distance

def lerp3(a, b, t):
    return tuple(u + (v - u) * t for u, v in zip(a, b))

# alone: each letter crosses the view on its own, like the old DVD logo, bouncing off the edges of the frame at
# its own depth, speed and slow spin; it never stops. Every path closes on itself once a loop (whole trips per loop)
SX, SY = (-.47, .47), (-.06, .33)           # the box, as tangents of the angle off the lens (sideways, up)
HOME = [None] * N
for k, i in enumerate(sorted(range(N), key=lambda i: hs('depth', i))):
    HOME[i] = dict(y=9.0 + 6.0 * k / (N - 1) + (hs('yj', i) - .5) * .3,
                   kx=[2, 3, 4][int(hs('kx', i) * 3)], kz=[3, 4, 5][int(hs('kz', i) * 3)],
                   px=hs('px', i), pz=hs('pz', i),
                   spin=[-1, 1, -2, 2][int(hs('spin', i) * 4)], rot=hs('ro', i) * TAU,
                   ph=[hs('hp', i, q) * TAU for q in range(3)])

def tri(u):
    u %= 1.0
    return 1 - abs(2 * u - 1)

def home(i, p):
    h, ph = HOME[i], HOME[i]['ph']
    y = h['y'] + .6 * math.sin(TAU * p + ph[0])
    sx = SX[0] + (SX[1] - SX[0]) * tri(h['kx'] * p + h['px'])
    sy = SY[0] + (SY[1] - SY[0]) * tri(h['kz'] * p + h['pz'])
    pos = (sx * y, y, CAM_Z + sy * y)
    rot = (.25 * math.sin(TAU * 2 * p + ph[1]), h['rot'] + h['spin'] * TAU * p, .3 * math.sin(TAU * 3 * p + ph[2]))
    return pos, rot

# each letter wakes when a pulse passes under it, one after another over nine bars
WAKE = [0.0] * N
for k, i in enumerate(sorted(range(N), key=lambda i: hs('wake', i))):
    pb_ = min(11, PULSES[0] + round(8 * k / (N - 1)))
    t_ = pb_ + .3
    for _ in range(6):
        (x_, y_, _z), _r = home(i, t_ / LOOP_BARS)
        t_ = pb_ + min(RING_L, math.dist((x_, y_), RC) / RV)
    WAKE[i] = t_
# and lets go of the name in its own moment
FREE = [0.0] * N
for k, i in enumerate(sorted(range(N), key=lambda i: hs('free', i))):
    FREE[i] = FREE0 + (FREE1 - FREE0) * k / (N - 1)
DRIFT_Y = [hs('dy', i) * 2 - 1 for i in range(N)]

# the roda: a tilted ring around where the name will be, reading the name as it turns, one turn every 6 bars;
# it speeds up and closes into a ball, each letter on its own orbit
R_RODA = 2.4
SLOT = [COL[i] / N for i in range(N)]
TURN0, TURN1 = 1 / 6, 1.1                  # turns per bar
ALPHA = [(hs('al', i) * 2 - 1) * 1.1 for i in range(N)]
AXIS = [Vector((math.cos(hs('phi', i) * math.pi), 0.0, math.sin(hs('phi', i) * math.pi))) for i in range(N)]

def turns(b):
    """Turns of the roda so far: steady, then speeding up smoothly (integral of a smoothstep) into the ball."""
    L_ = BANG - VORT
    u = min(max((b - VORT) / L_, 0.0), 1.0)
    return TURN0 * b + (TURN1 - TURN0) * (L_ * (u ** 3 - u ** 4 / 2) + max(0.0, b - BANG))

def roda(i, p, b):
    th = -math.pi / 2 + TAU * (turns(b) + SLOT[i])
    e = eq((b - VORT) / (BANG - VORT))
    R = R_RODA * (1 - .65 * e)
    v = Vector((R * math.cos(th), .9 * R * math.sin(th), .45 * R * math.sin(th)))
    tilt = ALPHA[i] * eq((b - VORT - .3) / 1.8)
    if tilt:
        v = Matrix.Rotation(tilt, 3, AXIS[i]) @ v
    cx, cz = center(p)
    return (cx + v.x, D + v.y, cz + v.z), (0.0, .1 * math.sin(th), .35 * math.cos(th)), 1 - .35 * e

def awake(i, p, b):
    """In the roda, then the ball, then (on the drop) the ball opens into the name, still turning as it does."""
    pos, rot, s = roda(i, p, b)
    u = eq((b - OPEN0) / OPEN_T)
    if u > 0:
        fx, fz, frot, fs_ = formation(p, i)
        pos = lerp3(pos, (fx, D, fz), u)
        rot = (rot[0] * (1 - u), lerp(rot[1], frot, u), rot[2] * (1 - u))
        s = lerp(s, fs_, u)
    return pos, rot, s

# blends between spinning paths take the short way round
WN = [round((awake(i, WAKE[i] / LOOP_BARS, WAKE[i])[1][1] - home(i, WAKE[i] / LOOP_BARS)[1][1]) / TAU) for i in range(N)]
FN = [round((home(i, FREE[i] / LOOP_BARS)[1][1] - formation(FREE[i] / LOOP_BARS, i)[2]) / TAU) for i in range(N)]

def state(fl, i):
    p = fl / NL
    b = p * LOOP_BARS
    t = fl / FPS
    hp, hr = home(i, p)
    if b >= FREE[i]:                         # letting go: back down to its spot, losing the beat on the way
        s_ = (b - FREE[i]) / HOMEWARD
        e = eq(s_)
        arc = math.sin(math.pi * min(s_, 1.0))
        fx, fz, frot, fs_ = formation(p, i)
        x, y, z = lerp3((fx, D, fz), hp, e)
        y += .6 * arc * DRIFT_Y[i]
        z += .25 * arc
        rx, rot, rz = lerp3((0.0, frot, 0.0), (hr[0], hr[1] - FN[i] * TAU, hr[2]), e)
        sc_ = lerp(fs_, 1.0, e)
        sync = 1 - e
    else:                                    # alone until the pulse reaches it, then into the roda
        ap, ar, asc = awake(i, p, b)
        w = eq((b - WAKE[i]) / WAKE_T)
        (x, y, z), (rx, rot, rz) = lerp3(hp, ap, w), lerp3(hr, (ar[0], ar[1] - WN[i] * TAU, ar[2]), w)
        sc_ = lerp(1.0, asc, w)
        sync = w
    # the gust reaches the letters from the left, pushes them off the beat, and they find it again
    u = b - GUST - .6 * (x + HALF_W) / (2 * HALF_W)
    gw = sm(0, .7, u) * (1 - sm(1.0, 2.7, u))
    if gw > 0:
        k_ = .35 + .65 * sync
        x += gw * k_ * WIND_DIR * (.6 + .6 * hs('gx', i))
        z += gw * k_ * (.25 + .35 * hs('gz', i))
        y += gw * k_ * (hs('gy', i) - .5) * 1.2
        rx += gw * .3 * math.sin(TAU * .55 * t + 6 * hs('gfx', i))
        rot += gw * .35 * math.sin(TAU * .45 * t + 6 * hs('gfr', i))
        sync *= 1 - .75 * gw
    # on the beat, together: a sway over the bar, a nod on every beat, a lean over two bars
    z += sync * (.09 * math.sin(TAU * b + .9) - .018 * (1 - math.cos(TAU * 4 * b)) / 2)
    rot += sync * .06 * math.sin(TAU * b / 2)
    s = max(sc_, 1e-4)
    return (x, y, z), (rx, rot, rz), (s, s, s)

POS = [[state(fl, i) for i in range(N)] for fl in range(NL)]

def lpos(fl, i):
    return Vector(POS[fl % NL][i][0])

def mid_at(f):
    cx, cz = center((f % NL) / NL)
    return Vector((cx, D, cz))

# the one big moment: the drop
EVTS = [dict(f=FB, el='lightning', kind='bang', pos=mid_at(FB))]
# ---------------------------------------------------------------- lightning
BOLT_MAT, _ = emission_mat('bolt', LK['bolt'], 80.0)

def bolt_curve(name, rough, depth_, branches, thick):
    """A jagged bolt from (0,0,0) to (0,0,1), with a few forks; placed and stretched per frame."""
    rng = random.Random(zlib.crc32(name.encode()))
    def path(p0, p1, dep, rough):
        pts = [p0, p1]
        for _ in range(dep):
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
    main = path(Vector((0, 0, 0)), Vector((0, 0, 1)), depth_, rough)
    add(main, 1.0, .7)
    for _ in range(branches):
        k = rng.randint(len(main) // 5, len(main) * 3 // 4)
        d = (main[k + 1] - main[k]).normalized()
        d = (d + Vector((rng.gauss(0, 1), rng.gauss(0, 1), 0)) * .9).normalized()
        add(path(main[k], main[k] + d * rng.uniform(.18, .4), depth_ - 1, rough * 1.2), .6, .15)
    cu.materials.append(BOLT_MAT)
    ob = link_ob(bpy.data.objects.new(name, cu))
    ob.visible_shadow = False
    return ob

EV = []
def event(name, start, pat, ends, nsh, rough=.24, depth_=4, branches=1, thick=.009, energy=0.0):
    shapes = [bolt_curve(f'{name}_{k}', rough, depth_, branches, thick) for k in range(nsh)]
    EV.append(dict(name=name, start=start % NL, pat=pat, ends=ends, shapes=shapes, energy=energy))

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

def nearest(i, l):
    return min(IDX[l], key=lambda j: abs(XA[j] - XA[i]))

def lightning_drop():
    """The ball charges up, lightning strikes as it opens, and arcs ripple along the name once it has formed."""
    for k, db in enumerate((-.7, -.52, -.38, -.26, -.17, -.1)):
        i = int(hs('ci', k) * N)
        j = (i + 1 + int(hs('cj', k) * (N - 1))) % N
        event(f'charge{k}', fr(BANG + db), [0, 1, -1, 0], arc_ends(i, j, .1), 2, thick=.014, energy=220)
    ball = mid_at(FB)
    event('sky0', FB - 3, [0, -1, -1, 1, 2, -1, 1, -1, -1, 2, 2, -1],
          lambda fl: (ball + Vector((2.6, 5.0, 11.0)), ball + Vector((0, 0, .1))),
          3, rough=.15, depth_=6, branches=4, thick=.0012)
    event('sky1', FB, [0, 1, -1, -1, -1, -1, 0],
          lambda fl: (ball + Vector((-3.8, 8.0, 12.5)), ball + Vector((.15, 0, .2))),
          2, rough=.15, depth_=6, branches=3, thick=.001)
    mid_c = (N - 1) / 2
    for a, b in zip(range(N), range(1, N)):
        rk = abs((COL[a] + COL[b]) / 2 - mid_c)
        event(f'chain{a}', fr(OPEN0 + OPEN_T) + 2 + round(rk * .9), [0, 0, 1, -1, 1, 1],
              arc_ends(a, b, -.6, (hs('lift', a) - .5) * .5), 2, thick=.02, energy=110)

lightning_drop()

def point_light(name, color, radius):
    d = bpy.data.lights.new(name, 'POINT')
    d.color = color
    d.shadow_soft_size = radius
    d.energy = 0.0
    return link_ob(bpy.data.objects.new(name, d)), d

arc_o, arc_d = point_light('arc_light', (.62, .78, 1.0), .05)
fx_o, fx_d = point_light('fx_light', (.7, .82, 1.0), .35)
E_BANG = 12000.0
FX_COL = {'lightning': (.7, .82, 1.0)}

# ---------------------------------------------------------------- glowing streaks (fireworks)
def streak_mesh(name, seed, ns, widths, spread=(1.0, 1.0, 1.0), rad=(1.0, 1.0)):
    """Streaks flying out from the centre (thin trail, brighter head), as one mesh scaled per frame."""
    rng = random.Random(seed)
    verts, faces = [], []
    for s in range(ns):
        zz = 1 - 2 * (s + .5) / ns
        rr = math.sqrt(1 - zz * zz)
        a = s * 2.399963 + rng.random() * .3
        d = (Vector((rr * math.cos(a), rr * math.sin(a), zz)) + Vector((rng.gauss(0, 1), rng.gauss(0, 1), rng.gauss(0, 1))) * .06)
        d = Vector((d.x * spread[0], d.y * spread[1], d.z * spread[2])).normalized()
        u_ = d.orthogonal().normalized()
        v_ = d.cross(u_)
        k_ = rng.uniform(*rad)
        base = len(verts)
        for r0, wdt in widths:
            for ox, oy in ((1, 0), (0, 1), (-1, 0), (0, -1)):
                verts.append(tuple(d * r0 * k_ + (u_ * ox + v_ * oy) * wdt))
        for q in range(4):
            faces.append((base + q, base + (q + 1) % 4, base + 4 + (q + 1) % 4, base + 4 + q))
    me = bpy.data.meshes.new(name)
    me.from_pydata(verts, [], faces)
    return me

def glow_mat(name, col, flicker=0.0):
    mt = bpy.data.materials.new(name)
    mt.use_nodes = True
    nt = mt.node_tree
    nt.nodes.clear()
    link, m, vm, comb, smooth, noise = more_helpers(nt)
    val = nt.nodes.new('ShaderNodeValue').outputs[0]
    val.default_value = 0.0
    em = nt.nodes.new('ShaderNodeEmission'); em.inputs['Color'].default_value = (*col, 1)
    n_ = noise(nt.nodes.new('ShaderNodeTexCoord').outputs['Object'], 3.0)
    link(m('MULTIPLY', val, m('ADD', n_, .45 + flicker)), em.inputs['Strength'])
    nt.links.new(em.outputs[0], nt.nodes.new('ShaderNodeOutputMaterial').inputs['Surface'])
    return mt, val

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

# three kinds of passes (a flock of five, a pair, one alone), each a few times a loop, never across the seam
FLOCK = [dict(start=1.0, end=7.0, x0=-80.0, x1=80.0, y=115.0, z0=26.0, z1=31.0)]
PAIR = [dict(start=8.0, end=13.0, x0=118.0, x1=-118.0, y=200.0, z0=40.0, z1=35.0)]
SOLO = [dict(start=20.0, end=23.6, x0=95.0, x1=-95.0, y=150.0, z0=44.0, z1=41.0)]
BIRDS = []
for k, o in enumerate([(0, 0, 0), (-3.2, -2.5, 1.2), (-3.0, 2.8, -1.0), (-6.4, -4.6, 2.1), (-6.8, 5.0, -1.6)]):
    BIRDS.append((make_bird(f'bird{k}'), FLOCK, o, k))
for k, o in enumerate([(0, 0, 0), (2.5, 3.0, .8)]):
    BIRDS.append((make_bird(f'bird{5 + k}'), PAIR, o, 5 + k))
BIRDS.append((make_bird('bird7'), SOLO, (0, 0, 0), 7))

def pass_end(spec, u, o):
    return (lerp(spec['x0'], spec['x1'], u) + o[0], spec['y'] + o[1], lerp(spec['z0'], spec['z1'], u) + o[2])

def bird_pose(fl, passes, o, seed):
    for spec in passes:
        fs = fr(spec['start'])
        Lf = fr(spec['end']) - fs
        if fs <= fl < fs + Lf:
            heading = 0.0 if spec['x1'] > spec['x0'] else math.pi
            mirror = 1 if spec['x1'] > spec['x0'] else -1
            t = (fl - fs) / FPS
            u = (fl - fs) / Lf
            x = lerp(spec['x0'], spec['x1'], u) + mirror * o[0]
            y = spec['y'] + o[1] + .6 * math.sin(TAU * .13 * t + seed)
            z = lerp(spec['z0'], spec['z1'], u) + o[2] + .35 * math.sin(TAU * .9 * t + seed * 1.7)
            fe = sm(-.25, .15, math.sin(TAU * (.33 + .1 * hs('fq', seed)) * t + hs('fp', seed) * TAU))   # flap, then glide
            fq = 3.0 + .6 * hs('ff', seed)
            wing = (1 - fe) * math.radians(5) + fe * (math.radians(8) + math.radians(36) * math.sin(TAU * fq * t + seed))
            pitch = -.06 * fe * math.cos(TAU * fq * t + seed)
            roll = .05 * math.sin(TAU * .4 * t + seed)
            return (x, y, z), (roll, pitch, heading), 1.0, wing
    # parked, shrunk to nothing: at the end of the last pass until halfway to the next start
    prev = min(passes, key=lambda s: since(fl, fr(s['end'])))
    nxt = min(passes, key=lambda s: since(fr(s['start']), fl))
    if since(fl, fr(prev['end'])) <= since(fr(nxt['start']), fl):
        spec, u = prev, 1.0
    else:
        spec, u = nxt, 0.0
    mirror = 1 if spec['x1'] > spec['x0'] else -1
    x, y, z = pass_end(spec, u, (mirror * o[0], o[1], o[2]))
    return (x, y, z), (0, 0, 0.0 if spec['x1'] > spec['x0'] else math.pi), 1e-4, 0.0

# ---------------------------------------------------------------- fireworks over the hill: few, far and small
FW = [  # burst bar, x, y, z, radius (m), colour: the sky answers the drop
    (16.0, -3000, 6900, 470, 80, (1.0, .62, .28)),
    (17.3, -2700, 6650, 430, 62, (1.0, .86, .66)),
    (18.7, -3200, 7050, 510, 70, (.62, 1.0, .66)),
]
FW_E = .6 * LK['fw_e']
RISE = round(1.3 * FPS)
BURST_L = round(3.4 * FPS)
FIRE = []
for k, (bar_, x_, y_, z_, R_, col) in enumerate(FW):
    me = streak_mesh(f'fw{k}', 100 + k, 96, ((.6, .0015), (1.0, .008)), rad=(.8, 1.0))   # hollow: trails only near the rim
    mt = bpy.data.materials.new(f'fw{k}')
    mt.use_nodes = True
    nt = mt.node_tree
    nt.nodes.clear()
    link, m, vm = helpers(nt)
    tcn = nt.nodes.new('ShaderNodeTexCoord')
    nz = nt.nodes.new('ShaderNodeTexNoise'); nz.inputs['Scale'].default_value = 3.0
    nt.links.new(tcn.outputs['Object'], nz.inputs['Vector'])
    gl = nt.nodes.new('ShaderNodeTexNoise'); gl.noise_dimensions = '4D'; gl.inputs['Scale'].default_value = 14.0
    nt.links.new(tcn.outputs['Object'], gl.inputs['Vector'])
    ev_ = nt.nodes.new('ShaderNodeValue')
    tw_ = nt.nodes.new('ShaderNodeValue')       # glitter: the dying sparks flicker
    glit = m('ADD', m('SUBTRACT', 1.0, tw_.outputs[0]), m('MULTIPLY', tw_.outputs[0], m('MULTIPLY', m('POWER', gl.outputs['Fac'], 3.0), 6.0)))
    em = nt.nodes.new('ShaderNodeEmission'); em.inputs['Color'].default_value = (*col, 1)
    link(m('MULTIPLY', m('MULTIPLY', ev_.outputs[0], m('ADD', nz.outputs['Fac'], .45)), glit), em.inputs['Strength'])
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
    FIRE.append(dict(fb=fr(bar_), x=x_, y=y_, z=z_, R=R_, sparks=sparks, val=ev_.outputs[0], tw=tw_.outputs[0],
                     w=gl.inputs['W'], rocket=rocket, rem=rem))

# ---------------------------------------------------------------- shooting stars
MSD = 8000.0
METEORS = []
rng_ = random.Random(77)
NMET = max(1, round(LK['meteors'] * LOOP_BARS / 64))
mbars = sorted((k + .15 + .7 * rng_.random()) * LOOP_BARS / NMET for k in range(NMET))
for k, bar_ in enumerate(mbars):
    if NIGHT:
        az0, el0 = rng_.uniform(-24, 24), rng_.uniform(10, 19)
    else:
        az0, el0 = rng_.uniform(-26, -8), rng_.uniform(14, 19)    # where the dusk sky is darkest
    side = 1 if rng_.random() < .5 else -1
    dur = rng_.uniform(.5, .85)
    span = (side * rng_.uniform(6, 11), -rng_.uniform(3, 6))
    verts, faces, tt = [], [], []
    K = 12
    for j in range(K + 1):
        s = j / K
        w = (1 - s) * .5 + .05
        for ox, oy in ((1, 0), (0, 1), (-1, 0), (0, -1)):
            verts.append((-s, ox * w, oy * w))
            tt.append(s)
    for j in range(K):
        for q in range(4):
            faces.append((4 * j + q, 4 * j + (q + 1) % 4, 4 * (j + 1) + (q + 1) % 4, 4 * (j + 1) + q))
    me = bpy.data.meshes.new(f'meteor{k}')
    me.from_pydata(verts, [], faces)
    at_ = me.color_attributes.new('tail', 'FLOAT_COLOR', 'POINT')
    for q, s in enumerate(tt):
        at_.data[q].color = (s, 0, 0, 1)
    mt = bpy.data.materials.new(f'meteor{k}')
    mt.use_nodes = True
    nt = mt.node_tree
    nt.nodes.clear()
    link, m, vm = helpers(nt)
    atn = nt.nodes.new('ShaderNodeAttribute'); atn.attribute_name = 'tail'
    val = nt.nodes.new('ShaderNodeValue').outputs[0]
    val.default_value = 0.0
    em = nt.nodes.new('ShaderNodeEmission'); em.inputs['Color'].default_value = (.85, .92, 1.0, 1)
    link(m('MULTIPLY', val, m('POWER', m('SUBTRACT', 1.0, atn.outputs['Fac']), 2.5)), em.inputs['Strength'])
    nt.links.new(em.outputs[0], nt.nodes.new('ShaderNodeOutputMaterial').inputs['Surface'])
    me.materials.append(mt)
    ob = link_ob(bpy.data.objects.new(f'meteor{k}', me))
    ob.visible_shadow = False
    METEORS.append(dict(ob=ob, val=val, f0=fr(bar_), L=round(dur * FPS), a=(az0, el0), span=span, tail=rng_.uniform(3, 5.5)))

def meteor_pose(fl, mt_):
    u = (fl - mt_['f0']) / mt_['L']
    uu = min(1.0, max(0.0, u))
    az, el = mt_['a'][0] + mt_['span'][0] * uu, mt_['a'][1] + mt_['span'][1] * uu
    head = sky_dir(az, el) * MSD
    vel = (sky_dir(az + mt_['span'][0] * .01, el + mt_['span'][1] * .01) - sky_dir(az, el)).normalized()
    if u < 0 or u > 1:
        return head, vel, 1e-4, 0.0
    L = MSD * math.radians(mt_['tail']) * sm(0, .35, u)
    return head, vel, L, 30.0 * math.sin(math.pi * u) ** .6

# ---------------------------------------------------------------- bake every frame
SHAKE = {  # camera: degrees, wobble rate, decay, lens punch (barely: the drop is felt, not seen)
    'lightning': (.12, 9.0, 5.0, 0.0)}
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
    # chrome: the film swirls on a circle so it repeats every loop, and flares at every landing and split
    g = 0.0
    for ev in EVTS:
        d = since(fl, ev['f'])
        if d < 3 * FPS and ev['el'] != 'fire':
            g = max(g, (1.0 if ev['kind'] == 'bang' else .8) * math.exp(-d / FPS / .35))
    if FILM:
        a = TAU * LK['film_rate'] * fl / NL
        FILM[0].inputs[0].default_value = .6 * math.cos(2 * a)
        FILM[0].inputs[1].default_value = .6 * math.sin(2 * a)
        FILM[0].inputs[2].default_value = .35 * math.sin(a)
        FILM[1].inputs['To Max'].default_value = LK['film'][1] + 420 * g
        FILM[1].inputs['To Min'].default_value = max(0.0, LK['film'][0] - 70 * g)
        for s in range(3):
            key(FILM[0].inputs[s], 'default_value', f)
        key(FILM[1].inputs['To Max'], 'default_value', f)
        key(FILM[1].inputs['To Min'], 'default_value', f)
    # the pulses through the water
    b_ = fl / NL * LOOP_BARS
    for k, (R_, I_, W_) in enumerate(RING):
        live = [(pb_, (b_ - pb_) % LOOP_BARS) for pb_ in PULSES if pb_ % 2 == k and (b_ - pb_) % LOOP_BARS < RING_L]
        if live:
            pb_, u = live[0]
            R_.default_value = RV * u
            I_.default_value = pulse_amp(pb_) * (1 - sm(0, RING_L, u)) ** 1.5 * sm(0, .06, u)
            W_.default_value = .18 + .3 * u
        else:
            R_.default_value, I_.default_value, W_.default_value = 0.0, 0.0, 1.0
        key(R_, 'default_value', f); key(I_, 'default_value', f); key(W_, 'default_value', f)
    # the sky lights up with the strikes
    fl_ = flash(fl)
    bg.inputs['Strength'].default_value = BG_BASE * (1 + LK['flash_sky'] * fl_)
    key(bg.inputs['Strength'], 'default_value', f)
    # the elements' own light
    parts = []
    for f0, k in STRIKES:
        dd = (fl - f0 + NL // 2) % NL - NL // 2
        if FLASH.get(dd, 0.0):
            parts.append((E_BANG * k * FLASH[dd], 'lightning', mid_at(f0) + Vector((0, -.8, .5))))
    if parts:
        top_ = max(parts, key=lambda q: q[0])
        fx_d.color = FX_COL[top_[1]]
        fx_o.location = top_[2]
    fx_d.energy = sum(q[0] for q in parts)
    key(fx_d, 'energy', f); key(fx_d, 'color', f); key(fx_o, 'location', f)
    # clouds
    for ob, env, drift, em, (az0, el0, fs, Lf, ddeg) in cloud_rig:
        u = win(fl, fs, Lf)
        uu = u / Lf if u is not None else 1.0
        env.outputs[0].default_value = sm(0, .28, uu) * (1 - sm(.72, 1, uu)) if u is not None else 0.0
        ob.location = sky_dir(az0 + ddeg * uu, el0 + .5 * math.sin(math.pi * uu)) * CDIST
        ob.rotation_euler = (math.radians(90 + el0 + .5 * math.sin(math.pi * uu)), 0, -math.radians(az0 + ddeg * uu))
        drift.inputs[0].default_value = .18 * uu
        em.inputs['Strength'].default_value = CL_E * (1 + 2.5 * fl_)
        key(ob, 'location', f); key(ob, 'rotation_euler', f)
        key(env.outputs[0], 'default_value', f); key(drift.inputs[0], 'default_value', f)
        key(em.inputs['Strength'], 'default_value', f)
    # camera: a punch and a shake on every landing and split, in the element's own way
    shx = shz = lk_ = 0.0
    for ev in EVTS:
        tau = since(fl, ev['f']) / FPS
        if tau < 3:
            amp, fq, dc, punch = SHAKE[ev['el']]
            k = 1.0 if ev['kind'] == 'bang' else .7
            a = math.radians(amp) * k * math.exp(-tau * dc)
            shx += a * math.sin(TAU * fq * tau)
            shz += a * .8 * math.sin(TAU * fq * .78 * tau + 1)
            lk_ += punch * k * (1 - math.exp(-tau * 30)) * math.exp(-tau * 3.5)
    cd.lens = LENS * (1 + lk_)
    co.rotation_euler = (math.radians(90) + PITCH + shx, 0, shz)
    key(co, 'rotation_euler', f); key(cd, 'lens', f)
    # birds
    for (root, wings), passes, o, seed in BIRDS:
        loc, rot, s, wing = bird_pose(fl, passes, o, seed)
        root.location, root.rotation_euler, root.scale = loc, rot, (s, s, s)
        wings[0].rotation_euler = (wing, 0, 0)
        wings[1].rotation_euler = (-wing, 0, 0)
        key(root, 'location', f); key(root, 'rotation_euler', f); key(root, 'scale', f)
        key(wings[0], 'rotation_euler', f); key(wings[1], 'rotation_euler', f)
    # fireworks
    for k, fw in enumerate(FIRE):
        u = win(fl, fw['fb'] - RISE, RISE)
        if u is None:
            top_ = win(fl, fw['fb'], NL // 2) is not None        # after the burst it waits at the top
            fw['rocket'].location = (fw['x'], fw['y'], fw['z'] if top_ else 120.0)
            fw['rocket'].scale = (1e-4,) * 3
            fw['rem'].inputs['Strength'].default_value = 0.0
        else:
            t = u / RISE
            fw['rocket'].location = (fw['x'] + 6 * math.sin(7 * t + k), fw['y'], 120 + (fw['z'] - 120) * (1 - (1 - t) ** 2))
            fw['rocket'].scale = (1.2,) * 3
            fw['rem'].inputs['Strength'].default_value = 7 * (.6 + .4 * hs('rk', k, fl)) * (1 - .6 * t)
        u = win(fl, fw['fb'], BURST_L)
        if u is None:
            fw['sparks'].location = (fw['x'], fw['y'], fw['z'])
            fw['sparks'].scale = (1e-4,) * 3
            fw['val'].default_value = fw['tw'].default_value = 0.0
        else:
            t = u / FPS
            # drag stops the sparks within half a second, then they sag at their falling speed
            fw['sparks'].location = (fw['x'], fw['y'], fw['z'] - 8 * (t - .45 * (1 - math.exp(-t / .45))))
            fw['sparks'].scale = (fw['R'] * (1 - math.exp(-t / .2)),) * 3
            fw['val'].default_value = FW_E * (1 - sm(.15, 3.3, t)) ** 1.5 * (1 + 1.6 * math.exp(-t / .05))
            fw['tw'].default_value = .85 * sm(.9, 2.0, t)
        fw['w'].default_value = 1.1 * fl
        key(fw['rocket'], 'location', f); key(fw['rocket'], 'scale', f)
        key(fw['rem'].inputs['Strength'], 'default_value', f)
        key(fw['sparks'], 'location', f); key(fw['sparks'], 'scale', f)
        key(fw['val'], 'default_value', f); key(fw['tw'], 'default_value', f); key(fw['w'], 'default_value', f)
    # shooting stars
    for mt_ in METEORS:
        head, vel, L, v = meteor_pose(fl, mt_)
        mt_['ob'].location = head
        mt_['ob'].rotation_euler = vel.to_track_quat('X', 'Z').to_euler()
        mt_['ob'].scale = (L, 5.0, 5.0) if L > 1e-3 else (1e-4,) * 3
        mt_['val'].default_value = v
        key(mt_['ob'], 'location', f); key(mt_['ob'], 'rotation_euler', f); key(mt_['ob'], 'scale', f)
        key(mt_['val'], 'default_value', f)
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
    print(f'look={LOOK} NL={NL} OV={OV} FS={FS:.3f} LZ={[round(v, 3) for v in LZ]}')
    print('wake bars ' + ' '.join(f'{CH[i]}{WAKE[i]:.2f}' for i in range(N)))
    print('free bars ' + ' '.join(f'{CH[i]}{FREE[i]:.2f}' for i in range(N)))
    print(f'bolt events: {len(EV)}, bolt objects: {sum(len(e["shapes"]) for e in EV)}; stars: {len(star_verts) // 6}; meteors at {[round(b, 1) for b in mbars]}')
    # nothing in the story is meant to jump: the largest change of step of each letter, frame to frame
    worst = []
    for i in range(N):
        pts = [POS[f % NL][i][0] for f in range(NL + 1)]
        st_ = [math.dist(pts[k], pts[k + 1]) for k in range(NL)]
        acc = [(abs(st_[(k + 1) % NL] - st_[k]), k) for k in range(NL)]
        a, k = max(acc)
        worst.append((a, i, k, sorted(st_)[NL // 2], max(st_)))
    for a, i, k, med, mx in sorted(worst, reverse=True)[:6]:
        print(f'letter {i} {CH[i]!r}: max accel-jump {a:.4f} at frame {k} (bar {k / NL * LOOP_BARS:.2f}); median step {med:.4f} max step {mx:.4f}')
    seam = max(math.dist(POS[NL - 1][i][0], POS[0][i][0]) for i in range(N))
    print(f'loop seam max step {seam:.4f}')
    # how close the letters come to each other (they should not pass through one another)
    close = min((math.dist(POS[f][i][0], POS[f][j][0]), f, i, j) for f in range(0, NL, 3) for i in range(N) for j in range(i + 1, N))
    print(f'closest pair {close[0]:.3f} m at bar {close[1] / NL * LOOP_BARS:.2f} ({CH[close[2]]!r}, {CH[close[3]]!r})')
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

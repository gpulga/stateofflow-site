"""state_of_flow_ b2b takas loop: the chrome letters of state_of_flow_ over the sea, rendered in Blender.

Run:  blender -b -P build_b2b.py -- --look sunset|night|peak --res 960x540 --fps 30 --samples 16 --out /path/frames
      [--frames 0,120] [--save scene.blend] [--check]

One loop = four cycles of 16 bars at 122 bpm. In each cycle the letters sit as state_of_flow_ for about two
bars, an element splits them apart, they float through three moves (bouncing off the edges and each
other, drifting, a snake that reads the name, a murmuration), and the next element gathers them back: wind
(a gust lifts them and they come down into place like leaves), fire (they burn away and the name comes back
out of the embers) or lightning (vortex, spinning ball, a strike), which comes twice. Every move comes back in another variant later in the
loop. Around them: passing clouds, stars and shooting stars, birds and a few small fireworks over the hill.

The three looks share the choreography, so the page can switch between them mid-loop: sunset, night (22h,
moonlight, a faint aurora, a glowing sea) and peak (03h, no moon, a strong aurora, a bright sea, more colour in
the chrome). Frames 0..NL-1 are the loop; NL..NL+OV-1 repeat everything periodic over water that keeps moving,
so post.sh can crossfade the sea into a seamless loop.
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
CB, NCYC = 16, 4                   # bars per cycle, cycles per loop
LOOP_BARS = CB * NCYC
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

# ---------------------------------------------------------------- the choreography
SPLIT, VORT, BANG = 1.0, 13.0, 15.0   # bars inside a cycle: the split, the gathering starts, the words land
ELEM = ['wind', 'lightning', 'fire', 'lightning']   # cycle c gathers through ELEM[c]; the next split uses the same element
WIND_DIR = 1                        # the wind blows from the left
MOVES = [  # per cycle: (move, variant, first bar, last bar); each move shows up three times, never the same way twice
    [('bounce', 0, 1, 5), ('float', 0, 5, 9), ('snake', 0, 9, 13)],
    [('float', 2, 1, 4), ('flock', 0, 4, 9), ('bounce', 1, 9, 13)],
    [('flock', 2, 1, 6), ('snake', 1, 6, 9), ('float', 1, 9, 13)],
    [('bounce', 2, 1, 4), ('snake', 2, 4, 8), ('flock', 1, 8, 13)],
]
CYC = []
for c_ in range(NCYC):
    c0_ = CB * c_
    CYC.append(dict(c=c_, c0=c0_, fsp=fr(c0_ + SPLIT), fv=fr(c0_ + VORT), fb=fr(c0_ + BANG),
                    gather=ELEM[c_], split=ELEM[(c_ - 1) % NCYC], moves=MOVES[c_]))

# ---------------------------------------------------------------- looks: the later the hour, the more colour
LOOKS = {
    'sunset': dict(exposure=-.4, heat_k=1.0, stars=320, star_e=10.0, aurora=0.0, bio=0.0, film=(120, 820), film_rate=4,
                   cloud=((.32, .3, .38), (1.0, .56, .42), .8), hill=((.012, .035, .02), (.95, .62, .45), .22),
                   fw_e=2.4, meteors=2, bolt=(.6, .77, 1.0),
                   flash_sky=3.0),
    'night': dict(exposure=-.1, heat_k=.4, moon=(-13.0, 14.0), sky=((.006, .009, .02), (.0007, .001, .0028)),
                  refl=((.42, .52, .85), (.3, .75, .65), .22), stars=700, star_e=16.0, aurora=.3, bio=.55, film=(90, 1000), film_rate=5,
                  cloud=((.03, .035, .05), (.3, .36, .52), .35), hill=((.004, .006, .01), (.25, .32, .5), .05),
                  fw_e=3.0, meteors=5, bolt=(.62, .72, 1.0),
                  flash_sky=8.0),
    'peak': dict(exposure=0.0, heat_k=.45, moon=None, sky=((.0025, .0035, .006), (.0002, .0003, .0008)),
                 refl=((.15, 1.0, .5), (.55, .3, 1.0), .2), stars=1000, star_e=20.0, aurora=1.0, bio=1.0, film=(60, 1250), film_rate=6,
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

# lightning strobe: brightness by frame offset from a strike (the split is a touch softer)
FLASH = {-3: .12, 0: 1.0, 1: .75, 2: .12, 3: .5, 4: .08, 6: .42, 7: .3, 8: .06}
SPLIT_K = .85
STRIKES = []
for cy_ in CYC:
    if cy_['gather'] == 'lightning':
        STRIKES.append((cy_['fb'], 1.0))
    if cy_['split'] == 'lightning':
        STRIKES.append((cy_['fsp'], SPLIT_K))

def flash(fl):
    s = 0.0
    for f0, k in STRIKES:
        s += k * FLASH.get((fl - f0 + NL // 2) % NL - NL // 2, 0.0)
    return s

def ep_bars(fl, elem):
    """Bars since the start of the cycle that gathers through elem, going round the loop."""
    for cy in CYC:
        if cy['gather'] == elem:
            return since(fl, fr(cy['c0'])) / NL * LOOP_BARS

def heat_curve(bl):
    """Fire: the metal glows before it catches, and comes back red hot out of the embers and cools.
    bl = bars since the start of the cycle that gathers through fire."""
    S_ = CB + SPLIT
    return max(.3 * sm(VORT - .4, VORT + .2, bl) * (1 - sm(VORT + .5, VORT + .9, bl)),
               .55 * sm(VORT + 1.05, VORT + 1.3, bl) * (1 - sm(BANG - .2, BANG + .6, bl)),
               .3 * sm(S_ - 1.0, S_ - .5, bl) * (1 - sm(S_ - .3, S_, bl)),
               .45 * sm(S_ + .3, S_ + .5, bl) * (1 - sm(S_ + 1.0, S_ + 1.8, bl)))

FIRE_GONE = VORT + 1.0                # bar the burnt letters move unseen to where they come back

def burn_curve(bl):
    """Fire: 0 = whole, 1 = burnt away. The loose letters burn and the name grows back out of the embers;
    two bars later the name burns and the letters grow back loose."""
    S_ = CB + SPLIT
    return max(sm(VORT + .1, VORT + .95, bl) * (1 - sm(VORT + 1.05, BANG - .05, bl)),
               sm(S_ - .6, S_ - .05, bl) * (1 - sm(S_ + .35, S_ + 1.2, bl)))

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
    if LK['bio'] > 0:
        # bioluminescence: plankton lighting up along the crests and in drifting patches
        link, m, vm, comb, smooth, noise = more_helpers(nt)
        bw = keyed_value(nt, 0.0, .35 * (NL + OV) / FPS)
        gs = nt.nodes.new('ShaderNodeSeparateXYZ'); nt.links.new(geo.outputs['Position'], gs.inputs[0])
        crest = smooth(gs.outputs['Z'], -.1, .3)
        vo = nt.nodes.new('ShaderNodeTexVoronoi'); vo.voronoi_dimensions = '4D'
        vo.inputs['Scale'].default_value = 2.6
        nt.links.new(mp.outputs['Vector'], vo.inputs['Vector']); link(bw, vo.inputs['W'])
        spot = smooth(vo.outputs['Distance'], 0.0, .12, 1.0, 0.0)
        patch = smooth(noise(vm('SCALE', geo.outputs['Position'], .06), 1.0, 2.0, w=m('MULTIPLY', bw, .5)), .42, .66)
        bio = m('MULTIPLY', m('MULTIPLY', m('ADD', m('MULTIPLY', crest, .85), .15), spot),
                m('MULTIPLY', m('ADD', .2, m('MULTIPLY', patch, .8)), 30.0 * LK['bio']))
        p.inputs['Emission Color'].default_value = (.08, .95, .78, 1)
        link(bio, p.inputs['Emission Strength'])
    return mt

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
for k in range(16):
    CLOUDS.append((rng_.uniform(-24, 33), rng_.uniform(6, 18), rng_.uniform(15, 24), rng_.uniform(.26, .34),
                   (k * LOOP_BARS / 16 + rng_.uniform(-.8, .8)) % LOOP_BARS, rng_.uniform(8.5, 11), -rng_.uniform(5, 8), k + 1))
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
HEAT = cn.nodes.new('ShaderNodeValue').outputs[0]
HEAT.default_value = 0.0
# heat: glowing patches, like metal out of a forge
hot = m('MULTIPLY', HEAT, m('ADD', .04, m('MULTIPLY', m('POWER', noise(tco, 3.5, 3.0), 4.0), 2.6)))
heat_c = vm('SCALE', (1.0, .13, .015), m('MULTIPLY', hot, 3.0 * LK['heat_k']))   # dimmer in the dark
# burning: a glowing edge eats the letter, the metal chars just behind it; run backwards, the letter grows out of the embers
BURN = cn.nodes.new('ShaderNodeValue').outputs[0]
BURN.default_value = 0.0
oi = cn.nodes.new('ShaderNodeObjectInfo')
left = m('SUBTRACT', m('ADD', m('MULTIPLY', noise(tco, 4.0, 4.0), .7), m('MULTIPLY', oi.outputs['Random'], .3)),
         m('SUBTRACT', m('MULTIPLY', BURN, 1.25), .12))            # > 0: still there
alive = smooth(left, -.004, .004)
edge = m('MULTIPLY', alive, m('SUBTRACT', 1.0, smooth(left, 0.0, .03)))
char = m('MULTIPLY', alive, m('SUBTRACT', 1.0, smooth(left, .02, .11)))
bc = cn.nodes.new('ShaderNodeMix'); bc.data_type = 'RGBA'
link(char, bc.inputs[0])
bc.inputs[6].default_value = (0.97, 0.95, 0.92, 1)
bc.inputs[7].default_value = (.012, .01, .009, 1)
cn.links.new(bc.outputs[2], pb.inputs['Base Color'])
link(m('ADD', .06, m('MULTIPLY', char, .6)), pb.inputs['Roughness'])
link(m('SUBTRACT', 1.0, m('MULTIPLY', char, .9)), pb.inputs['Metallic'])
edge_c = vm('SCALE', (1.0, .45, .1), m('MULTIPLY', edge, 14.0))
emb_c = vm('SCALE', (1.0, .22, .04), m('MULTIPLY', char, m('MULTIPLY', noise(tco, 18.0, 2.0), 2.0)))
link(vm('ADD', vm('ADD', heat_c, edge_c), emb_c), pb.inputs['Emission Color'])
tr_ = cn.nodes.new('ShaderNodeBsdfTransparent')
mx_ = cn.nodes.new('ShaderNodeMixShader')
link(alive, mx_.inputs['Fac'])
cn.links.new(tr_.outputs[0], mx_.inputs[1]); cn.links.new(pb.outputs[0], mx_.inputs[2])
cn.links.new(mx_.outputs[0], cn.nodes['Material Output'].inputs['Surface'])
if hasattr(chrome, 'use_transparent_shadow'):
    chrome.use_transparent_shadow = True
pb.inputs['Emission Strength'].default_value = 1.0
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
    return 1.6 * per('cx', p, (2, 3, 5)), CENTER_Z + .15 + .5 * per('cz', p, (3, 4, 7))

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

# ---------------------------------------------------------------- loose letters: the moves, as forces faded in and out
def weights(cy, bl):
    segs = cy['moves']
    raw = []
    for k, (mv, var, s0, s1) in enumerate(segs):
        a = 1.0 if k == 0 else sm(s0 - .5, s0 + .5, bl)
        e = 1.0 if k == len(segs) - 1 else 1 - sm(s1 - .5, s1 + .5, bl)
        raw.append(a * e)
    tot = sum(raw) or 1.0
    W = {'bounce': (0.0, 0), 'float': (0.0, 0), 'snake': (0.0, 0), 'flock': (0.0, 0)}
    for (mv, var, s0, s1), w in zip(segs, raw):
        W[mv] = (w / tot, var)
    return W

# snake: the name as a train; three paths (figure eight, a tilted oval, a wave)
SLOT, k_ = {}, 0.0
for ids in IDX:
    for i in ids:
        SLOT[i] = k_
        k_ += 1
    k_ += 1.5                         # a gap between the words
SNAKE_SP = .038                       # spacing on the train, in laps
VS = .07                              # laps per second

def snake_xyz(cy, var, f, i):
    s = .62 + VS * (f - cy['snake0']) / FPS - SLOT[i] * SNAKE_SP
    a = TAU * s
    cx, cz = center(f / NL)
    if var == 0:
        return cx + 4.4 * math.sin(a), D + 1.4 * math.cos(a), cz + .2 + 1.45 * math.sin(2 * a + .5)
    if var == 1:
        return cx + 4.2 * math.sin(a), D + 1.8 * math.cos(a), cz + .25 + 1.15 * math.cos(a)
    return cx + 4.3 * math.sin(a), D + 1.3 * math.cos(a), cz + .2 + .95 * math.sin(3 * a + .4)

# murmuration: the letters follow a wandering leader; as a cloud, a milling ring, or a long ribbon
FOFF = []
for i in range(N):
    v_ = Vector((hs('fo', i, 'x') * 2 - 1, hs('fo', i, 'y') * 2 - 1, hs('fo', i, 'z') * 2 - 1))
    FOFF.append(v_.normalized() * hs('fr', i) ** (1 / 3))
RANK = {i: k for k, i in enumerate(sorted(range(N), key=lambda i: hs('rank', i)))}

def leader(cy, t):
    ph = hs('lead', cy['c']) * TAU
    return Vector((2.0 * math.sin(TAU * .052 * t + ph), 1.2 * math.sin(TAU * .043 * t + 2.1 * ph),
                   .45 * math.sin(TAU * .087 * t + 1.3 * ph)))

def flock_xyz(cy, var, f, i):
    t = f / FPS
    cx, cz = center(f / NL)
    if var == 2:
        L = leader(cy, t - 2.6 * RANK[i] / N)
        o = FOFF[i] * .6
    else:
        L = leader(cy, t)
        if var == 0:
            br = 1 + .25 * math.sin(TAU * .1 * t + 6 * hs('fb', i))
            o = Vector((3.0 * FOFF[i].x, 1.6 * FOFF[i].y, 1.4 * FOFF[i].z)) * br
        else:
            th = TAU * RANK[i] / N + .45 * t
            R = 2.1 + .2 * math.sin(TAU * .08 * t)
            o = Vector((R * math.cos(th), .9 * R * math.sin(th), .5 * R * math.sin(th)))
    return cx + L.x + o.x, D + L.y + o.y, cz + L.z + o.z

def float_force(var, q, t, i, cx, cz):
    """Drift: slow curls like leaves on water, the tide swaying with the swell, or a slow galaxy."""
    if var == 0:
        return (.45 * (math.sin(.55 * q['z'] + .23 * t + 7 * hs('fx', i)) + .5 * math.sin(.31 * q['x'] - .11 * t)),
                .35 * (math.cos(.47 * q['x'] - .19 * t + 7 * hs('fz', i)) + .5 * math.cos(.29 * q['z'] + .13 * t)))
    if var == 1:
        ph = TAU * t / (4 * BAR)
        return (.6 * math.sin(ph + .2 * q['x']) + .2 * math.sin(.55 * q['z'] + .23 * t + 7 * hs('fx', i)),
                .25 * math.cos(ph + .3 * q['x'] + 1.0) + .18 * math.cos(.47 * q['x'] - .19 * t + 7 * hs('fz', i)))
    rx, rz = q['x'] - cx, q['z'] - cz
    br = .05 * math.sin(TAU * t / (4 * BAR))
    vx_t = -.22 * rz * 1.7 + br * rx
    vz_t = .22 * rx / 1.7 + br * rz
    return 1.2 * (vx_t - q['vx']), 1.2 * (vz_t - q['vz'])

ZMIN, ZMAX = 0.7, CENTER_Z + HALF_H - 0.15
XMAX = HALF_W - 0.15
RU = [.3 * FS + .15 * W1[i] * FS for i in range(N)]       # collision radius at scale 1
RAD = [RU[i] * LSCALE[LINE[i]] for i in range(N)]
BOUNCE = [(1.05, .6, 1.4), (.72, .35, 2.2), (1.5, .55, .9)]   # cruise speed, its spread, spin

SCAT = {}                           # where the letters grow back after the fire: scattered, never too close
for cy_ in CYC:
    rng_, pts_ = random.Random(900 + cy_['c']), []
    while len(pts_) < N:
        p_ = (rng_.uniform(-XMAX + .9, XMAX - .9), rng_.uniform(ZMIN + .5, ZMAX - .6))
        if all(math.dist(p_, q_) > 1.35 for q_ in pts_):
            pts_.append(p_)
    SCAT[cy_['c']] = pts_

def simulate(cy):
    c, el, f0, f1 = cy['c'], cy['split'], cy['fsp'], cy['fb']
    for mv, var, s0, s1 in cy['moves']:
        if mv == 'snake':
            cy['snake0'] = fr(cy['c0'] + s0)
    p0 = f0 / NL
    cxs, czs = center(p0)
    st = []
    for i in range(N):
        x, z, r, _ = formation(p0, i)
        ang = math.atan2(z - czs, x - cxs) + (hs('ang', c, i) - .5) * .8   # blown out by the element
        sgn = 1 if hs('wd', c, i) < .5 else -1
        h = hs('sp0', c, i)
        rel, wt = f0, 0.0
        if el == 'fire':          # they burnt away in the name and grow back here, still for a moment
            x, z = SCAT[c][i]
            r = (hs('sa', c, i) - .5) * .5
            rel = f0 + fr(.9)
            vx = vz = w0 = 0.0
        elif el == 'wind':          # the gust reaches the letters one after another along the wind
            rel = f0 + round(fr(.55) * (COL[i] + .6 * hs('rl', c, i)) / N1)
            vx = vz = w0 = 0.0
            wt = sgn * (1.0 + 1.4 * hs('w0', c, i))
        else:
            sp0 = 4.5 + 2.5 * h
            vx, vz = math.cos(ang) * sp0, math.sin(ang) * sp0
            w0 = 5 + 4 * hs('w0', c, i)
        st.append(dict(x=x, z=z, vx=vx, vz=vz, a=r, w=sgn * w0, hit=-99.0, ax=0, rel=rel, wt=wt, gu=1.0 + .8 * h, pin=el != 'wind',
                       flt=.28 + .25 * hs('fl', c, i), hsp=hs('sp', c, i), hw=hs('w', c, i) * 2 - 1))
    cy['rb'] = [SPLIT + (q['rel'] - f0) / NL * LOOP_BARS for q in st]   # bar each letter leaves the word
    sim, hits = {f0: [(q['x'], q['z'], q['a'], q['hit'], q['ax']) for q in st]}, []
    dt = 1 / FPS
    for f in range(f0 + 1, f1 + 1):
        bl = f / NL * LOOP_BARS - cy['c0']
        t = f / FPS
        W = weights(cy, bl)
        wa, va = W['bounce']; wb, vb = W['float']; wc, vc = W['snake']; wd, vd = W['flock']
        cx, cz = center(f / NL)
        cru = BOUNCE[va]
        for i, q in enumerate(st):
            if f < q['rel']:              # not yet free: still in the word (wind) or still growing back (fire)
                if not q['pin']:
                    x1, z1, r1, _ = formation(f / NL, i)
                    q['vx'], q['vz'] = (x1 - q['x']) * FPS, (z1 - q['z']) * FPS
                    q['x'], q['z'], q['a'] = x1, z1, r1
                continue
            ax_ = az_ = 0.0
            if el == 'wind':              # drag towards the gust, which dies down within a bar
                gw = 1 - sm(SPLIT + .3, SPLIT + 1.1, bl)
                ax_ += gw * 2.6 * (WIND_DIR * q['gu'] - q['vx'])
                az_ += gw * 2.6 * (.75 - q['vz'])
                q['w'] += (q['wt'] - q['w']) * (1 - math.exp(-dt / .35)) * gw
            if wb > 0:
                fx, fz = float_force(vb, q, t, i, cx, cz)
                ax_ += wb * fx; az_ += wb * fz
            for w_, tgt, kk_, dd_, cap in ((wc, snake_xyz if wc > 0 else None, 39.5, 12.6, 7.0),
                                           (wd, flock_xyz if wd > 0 else None, 8.0, 4.6, 5.0)):
                if w_ > 0:
                    tx, _, tz = tgt(cy, vc if tgt is snake_xyz else vd, f, i)
                    kx = kk_ * (tx - q['x']) - dd_ * q['vx']
                    kz = kk_ * (tz - q['z']) - dd_ * q['vz']
                    mg = math.hypot(kx, kz)
                    if mg > cap:
                        kx *= cap / mg; kz *= cap / mg
                    ax_ += w_ * kx; az_ += w_ * kz
            soft = 1 - wa                 # soft edges unless bouncing
            lim = XMAX - .3
            if soft > 0:
                if q['x'] > lim: ax_ -= soft * 4 * (q['x'] - lim)
                if q['x'] < -lim: ax_ += soft * 4 * (-lim - q['x'])
                if q['z'] < ZMIN + .3: az_ += soft * 4 * (ZMIN + .3 - q['z'])
                if q['z'] > ZMAX - .3: az_ -= soft * 4 * (q['z'] - ZMAX + .3)
            q['vx'] += ax_ * dt; q['vz'] += az_ * dt
            wbf = wb if vb != 2 else 0.0  # the galaxy steers its own speed
            free = wa + wbf               # speed settles to the move's own pace (after the blast)
            if free > 0:
                s = math.hypot(q['vx'], q['vz']) or 1e-6
                tgt_s = (wa * (cru[0] + cru[1] * q['hsp']) + wbf * q['flt']) / free
                s2 = s + (tgt_s - s) * (1 - math.exp(-dt / .3)) * free
                q['vx'] *= s2 / s; q['vz'] *= s2 / s
            q['x'] += q['vx'] * dt; q['z'] += q['vz'] * dt
            q['w'] += (q['hw'] * cru[2] * (wa + .3 * wb) - q['w']) * (1 - math.exp(-dt / .4)) * (wa + wb)
            up = TAU * round(q['a'] / TAU)
            if wc > 0:                    # upright on the snake, so the name reads
                q['w'] += wc * (25 * (up - q['a']) - 10 * q['w']) * dt
            if wd > 0:                    # banking with the flock
                bank = max(-.35, min(.35, -.12 * q['vx']))
                q['w'] += wd * (12 * (up + bank - q['a']) - 6 * q['w']) * dt
            q['a'] += q['w'] * dt
            if wa > .5:
                r = RAD[i]
                if q['x'] - r < -XMAX and q['vx'] < 0: q['vx'] *= -1; q['hit'] = f; q['ax'] = 0
                if q['x'] + r > XMAX and q['vx'] > 0: q['vx'] *= -1; q['hit'] = f; q['ax'] = 0
                if q['z'] - r < ZMIN and q['vz'] < 0: q['vz'] *= -1; q['hit'] = f; q['ax'] = 1
                if q['z'] + r > ZMAX and q['vz'] > 0: q['vz'] *= -1; q['hit'] = f; q['ax'] = 1
        if bl - SPLIT > .3 and wc < .5:
            for i in range(N):
                for j in range(i + 1, N):
                    a, b = st[i], st[j]
                    if f < a['rel'] or f < b['rel']:
                        continue
                    dx, dz = b['x'] - a['x'], b['z'] - a['z']
                    d = math.hypot(dx, dz) or 1e-4
                    md = (RAD[i] + RAD[j]) * .85
                    if d >= md:
                        continue
                    nx, nz = dx / d, dz / d
                    o = min((md - d) / 2, .012)   # overlaps resolve over a few frames, no pops
                    a['x'] -= nx * o; a['z'] -= nz * o; b['x'] += nx * o; b['z'] += nz * o
                    vr = (b['vx'] - a['vx']) * nx + (b['vz'] - a['vz']) * nz
                    if vr < 0 and wa > .5:
                        hits.append((f, i, j, -vr))
                        a['vx'] += nx * vr; a['vz'] += nz * vr; b['vx'] -= nx * vr; b['vz'] -= nz * vr
                        aw = a['w']
                        a['w'] = max(-2.5, min(2.5, b['w'] * .9 - vr * .4))
                        b['w'] = max(-2.5, min(2.5, aw * .9 + vr * .4))
        sim[f] = [(q['x'], q['z'], q['a'], q['hit'], q['ax']) for q in st]
    cy['sim'], cy['hits'] = sim, hits

def depth(cy, f, i):
    """Distance from the camera while loose, blended from each move's own depth."""
    bl = f / NL * LOOP_BARS - cy['c0']
    t = f / FPS
    W = weights(cy, bl)
    c = cy['c']
    y = 0.0
    w, v = W['bounce']
    if w:
        y += w * .9 * (hs('dep', c, i) * 2 - 1) * (.7 + .3 * math.sin(TAU * .05 * t + 6 * hs('dp', i)))
    w, v = W['float']
    if w:
        y += w * 2.2 * (.6 * math.sin(TAU * .045 * t + 7 * hs('yb', i)) + .4 * math.sin(TAU * .083 * t + 5 * hs('yc', i)))
    w, v = W['snake']
    if w:
        y += w * (snake_xyz(cy, v, f, i)[1] - D)
    w, v = W['flock']
    if w:
        y += w * (flock_xyz(cy, v, f, i)[1] - D)
    return D + sm(0, .5, bl - cy['rb'][i]) * y

for cy in CYC:
    simulate(cy)

# ---------------------------------------------------------------- the gatherings, one per element
def gather_lightning(cy):
    """Vortex -> spinning ball that buzzes before the strike."""
    c, fv, fb = cy['c'], cy['fv'], cy['fb']
    G0, GB = cy['c0'] + VORT, cy['c0'] + BANG
    RB = [.5 + .3 * hs('rb', c, i) for i in range(N)]
    ALPHA = [(hs('al', c, i) * 2 - 1) * 1.25 for i in range(N)]   # each letter ends on its own orbit plane
    PHI = [hs('phi', c, i) * math.pi for i in range(N)]
    SPIN = [1 if hs('sd', c, i) < .5 else -1 for i in range(N)]
    TUMX = [hs('tx', c, i) * 2 - 1 for i in range(N)]
    TUMZ = [hs('tz', c, i) * 2 - 1 for i in range(N)]
    G = {}
    cxv, czv = center(fv / NL)
    th, r0, ang = [], [], []
    for i in range(N):
        qx, qz, qa, _, _ = cy['sim'][fv][i]
        th.append(math.atan2(qz - czv, qx - cxv))
        r0.append(min(3.0, max(1.0, math.hypot(qx - cxv, qz - czv))))
        ang.append([0.0, qa, 0.0])
    for f in range(fv, fb + 1):
        b = f / NL * LOOP_BARS
        cx, cz = center(f / NL)
        om_ = .9 + 7.5 * sm(G0, GB, b) ** 1.5             # the swirl keeps speeding up
        row = []
        for i in range(N):
            if f > fv:
                th[i] += om_ * (1 + .2 * (hs('dw', c, i) - .5)) / FPS
                ang[i][1] += SPIN[i] * (1.0 + 8.0 * sm(G0, GB, b)) / FPS
                ang[i][0] += TUMX[i] * 5.0 * sm(G0 + .8, GB, b) / FPS
                ang[i][2] += TUMZ[i] * 5.0 * sm(G0 + .8, GB, b) / FPS
            r = (r0[i] + (RB[i] - r0[i]) * eq((b - G0) / 1.4)) * (1 - .3 * sm(G0 + 1.4, GB, b))
            v = Vector((r * math.cos(th[i]), 0.0, .8 * r * math.sin(th[i])))
            v = Matrix.Rotation(ALPHA[i] * sm(G0 + .5, G0 + 1.6, b), 3, Vector((math.cos(PHI[i]), 0.0, math.sin(PHI[i])))) @ v
            jt = .04 * sm(G0 + 1.3, GB, b)                 # the packed ball buzzes before the strike
            jx = jt * (hs('jx', f, i) * 2 - 1)
            jz = jt * (hs('jz', f, i) * 2 - 1)
            s_ = LSCALE[LINE[i]] * (1 - .42 * sm(G0 + .4, G0 + 1.6, b))
            row.append((cx + v.x + jx, depth(cy, f, i) + v.y * sm(G0, G0 + 1, b), cz + v.z + jz, ang[i][0], ang[i][1], ang[i][2], s_))
        G[f] = row
    return G

def gather_fire(cy):
    """The loose letters burn away where they are, and the name grows back out of the embers."""
    fv, fb = cy['fv'], cy['fb']
    G = {}
    for f in range(fv, fb + 1):
        u = f / NL * LOOP_BARS - cy['c0']
        row = []
        for i in range(N):
            if u < FIRE_GONE:
                qx, qz, qa, _, _ = cy['sim'][f][i]
                row.append((qx, depth(cy, f, i), qz, 0.0, qa, 0.0, LSCALE[LINE[i]]))
            else:
                tx, tz, trot, ts = formation(f / NL, i)
                row.append((tx, D, tz, 0.0, trot, 0.0, ts))
        G[f] = row
    return G

def gather_wind(cy):
    """A gust lifts the letters and they come down like leaves: swaying from side to side, banking into each
    swing and drifting with the wind, settling into the name one after another along it."""
    c, fv, fb = cy['c'], cy['fv'], cy['fb']
    G0 = cy['c0'] + VORT
    U = (fb - fv) / NL * LOOP_BARS
    turn = []                          # the whole turn nearest each letter's spin when the gust comes
    for i in range(N):
        qa, trot = cy['sim'][fv][i][2], formation(fv / NL, i)[2]
        turn.append(TAU * round((qa - trot) / TAU))
    G = {}
    for f in range(fv, fb + 1):
        u = f / NL * LOOP_BARS - G0
        t = (f - fv) / FPS
        row = []
        for i in range(N):
            tx, tz, trot, ts = formation(f / NL, i)
            land = U - .72 + .7 * (COL[i] + .4 * hs('wl', c, i)) / N1
            s = min(1.0, max(0.0, u / land))
            H = .6 + .8 * hs('wh', c, i)               # how high the gust takes it
            Dw = .5 + .5 * hs('wd', c, i)              # how far upwind it starts falling
            A0 = .14 + .14 * hs('wa', c, i)            # swing
            an = sm(0, .25, s) * (1 - sm(.55, 1, s))
            ph = TAU * (hs('wp', c, i) + (.42 + .14 * hs('wf', c, i)) * t)
            gx = tx - WIND_DIR * Dw * (1 - eq(s)) + A0 * an * math.sin(ph)
            gz = tz + H * (1 - s) ** 1.3 + .3 * A0 * an * (1 - math.cos(2 * ph)) / 2   # stalls at the ends of a swing
            gy = D + .15 * an * math.sin(ph + 1.3)
            grot = trot + turn[i] + .18 * an * math.cos(ph)                        # banks into the swing
            if u > land:                                                           # a last small settle
                gz -= .03 * math.exp(-(u - land) * BAR / .25) * math.sin(TAU * 2.2 * (u - land) * BAR)
            e = eq(s / .45)                                                        # out of the loose move
            qx, qz, qa, _, _ = cy['sim'][f][i]
            qy = depth(cy, f, i)
            row.append((qx + (gx - qx) * e, qy + (gy - qy) * e, qz + (gz - qz) * e,
                        .22 * an * math.sin(ph + .7) * e, qa + (grot - qa) * e, .08 * an * math.sin(2 * ph) * e, ts))
        G[f] = row
    return G

GATHER = {'lightning': gather_lightning, 'fire': gather_fire, 'wind': gather_wind}
GBLEND = {'lightning': 1.0, 'fire': .6, 'wind': .5}   # bars to blend from the loose move
for cy in CYC:
    cy['G'] = GATHER[cy['gather']](cy)

BURST = {  # first push (s), overshoot, settle rate, wobble: the landing has the element's own character
    'lightning': (.13, .12, 7.0, TAU * 2.1), 'fire': (.2, .15, 6.0, TAU * 1.8), 'wind': (.3, .02, 6.0, TAU * 1.2)}

def burst(t, el):
    """1 -> 0 after the landing: a push, a small overshoot, a settle."""
    T1, OVS, A, W = BURST[el]
    if t < T1:
        u = t / T1
        return 1 - (1 + OVS) * (1 - (1 - u) ** 3)
    t -= T1
    return -OVS * math.exp(-A * t) * (math.cos(W * t) + A / W * math.sin(W * t))

# ---------------------------------------------------------------- every letter, every frame
def loose_cycle(fl):
    for cy in CYC:
        if cy['fsp'] < fl < cy['fb']:
            return cy
    return None

def state(fl, i):
    p = fl / NL
    b = p * LOOP_BARS
    x, z, rot, s_ = formation(p, i)
    y, rx, rz, sx, sz = D, 0.0, 0.0, 1.0, 1.0
    cy = loose_cycle(fl)
    if cy:
        bl = b - cy['c0']
        qx, qz, qa, hit, ax = cy['sim'][fl][i]
        t = fl / FPS
        x, z, rot = qx, qz, qa
        y = depth(cy, fl, i)
        wb = weights(cy, bl)['float'][0] * sm(0, .5, bl - cy['rb'][i])
        rx = wb * .45 * math.sin(TAU * .06 * t + 6 * hs('rxp', i))     # drifting letters tilt in 3D
        rz = wb * .35 * math.sin(TAU * .05 * t + 6 * hs('rzp', i))
        if cy['split'] == 'wind':                                       # blown off the word, they flutter a while
            fw = sm(0, .3, bl - cy['rb'][i]) * (1 - sm(SPLIT + 1.2, SPLIT + 2.6, bl))
            rx += fw * .22 * math.sin(TAU * .5 * t + 6 * hs('wfx', i))
            rz += fw * .1 * math.sin(TAU * .4 * t + 6 * hs('wfz', i))
        if fl >= cy['fv']:
            w = eq((bl - VORT) / GBLEND[cy['gather']])
            vx, vy, vz, vrx, vrot, vrz, vs = cy['G'][fl][i]
            x += (vx - x) * w; y += (vy - y) * w; z += (vz - z) * w
            rot += (vrot - rot) * w; rx += (vrx - rx) * w; rz += (vrz - rz) * w
            sx += (1 - sx) * w; sz += (1 - sz) * w; s_ += (vs - s_) * w
    else:
        cl = min(CYC, key=lambda c: since(fl, c['fb']))        # the last landing
        X = burst(since(fl, cl['fb']) / FPS, cl['gather'])
        bx, by, bz, brx, brot, brz, bs = cl['G'][cl['fb']][i]
        tx, tz, trot, ts = formation(cl['fb'] / NL, i)
        x += (bx - tx) * X; z += (bz - tz) * X; y = D + (by - D) * X
        rot += wrap(brot - trot) * X; rx = wrap(brx) * X; rz = wrap(brz) * X
        s_ += (bs - ts) * X
    # each letter's own dance: groove, breathing, and now and then a flip, pirouette or spin
    cyc = [4, 2, 1][int(hs('mul', i) * 3)]         # groove period in bars
    ph0 = hs('ph', i) * TAU
    z += .025 * FS * math.sin(TAU * b / cyc + ph0)
    rot += .05 * math.sin(TAU * b / cyc + ph0 * 1.7 + 1)
    br = 1 + .025 * math.sin(TAU * b / 2 + ph0 * 2.3)
    off = int(hs('off', i) * 4) / 4
    bt = b - off
    bar = math.floor(bt)
    fb_ = bt - bar
    if cy and hs('trick', i, bar) < .04:
        bl0 = bar - cy['c0']
        if SPLIT + 1 <= bl0 and bl0 + 1 <= VORT - .5 and weights(cy, bl0)['snake'][0] < .02 and weights(cy, bl0 + 1)['snake'][0] < .02:
            kind = int(hs('kind', i, bar) * 3)
            tht = (1 if hs('dir', i, bar) < .5 else -1) * TAU * eq(fb_)
            jump = math.sin(math.pi * fb_)
            if kind == 0:
                rx += tht; z += .12 * FS * jump
            elif kind == 1:
                rz += tht; z += .06 * FS * jump
            else:
                rot += tht; z += .08 * FS * jump
    s = max(s_, 1e-4) * br
    return (x, y, z), (rx, rot, rz), (sx * s, s, sz * s)

POS = [[state(fl, i) for i in range(N)] for fl in range(NL)]

def lpos(fl, i):
    return Vector(POS[fl % NL][i][0])

def mid_at(f):
    cx, cz = center((f % NL) / NL)
    return Vector((cx, D, cz))

# the elements' moments: each landing, and the split that follows it in the next cycle
EVTS = []
for cy in CYC:
    nx_ = CYC[(cy['c'] + 1) % NCYC]
    EVTS.append(dict(f=cy['fb'], el=cy['gather'], kind='bang', pos=mid_at(cy['fb'])))
    EVTS.append(dict(f=nx_['fsp'], el=cy['gather'], kind='split', pos=mid_at(nx_['fsp'])))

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

def lightning_split(cy):
    """Arcs crackle along the words, a bolt from the upper left hits the block, the letters blow apart
    and the arcs stretch between them before they snap."""
    c, FSP = cy['c'], cy['fsp']
    for l, ids in enumerate(IDX):
        mid_c = (len(ids) - 1) / 2
        for a, b in zip(ids, ids[1:]):
            rk = abs((COL[a] + COL[b]) / 2 - mid_c)
            event(f'c{c}pre{a}', FSP - 10 + round(rk * .7), [0, 1, -1, 0, 1, -1, 1], arc_ends(a, b, -.6, (hs('plift', c, a) - .5) * .5), 2,
                  thick=.02, energy=90)
            if hs('stretch', c, a) < .6:
                event(f'c{c}stretch{a}', FSP + 1 + int(hs('sd0', c, a) * 3), [0, 1, 0, -1, 1], arc_ends(a, b, .2), 2,
                      branches=2, thick=.016, energy=160)
    blk = mid_at(FSP)
    event(f'c{c}split0', FSP - 3, [0, -1, -1, 1, 2, -1, 1, -1, -1, 2, -1],
          lambda fl, blk=blk: (blk + Vector((-3.0, 6.0, 11.5)), blk + Vector((.2, 0, .1))),
          3, rough=.15, depth_=6, branches=4, thick=.0012)

def lightning_gather(cy):
    """The packed ball charges up, lightning strikes it from the sky, and arcs ripple along the landed words."""
    c, FB = cy['c'], cy['fb']
    for k, db in enumerate((-.7, -.52, -.38, -.26, -.17, -.1, -.04)):
        i = int(hs('ci', c, k) * N)
        j = (i + 1 + int(hs('cj', c, k) * (N - 1))) % N
        event(f'c{c}charge{k}', fr(cy['c0'] + BANG + db), [0, 1, -1, 0], arc_ends(i, j, .1), 2, thick=.014, energy=250)
    ball = mid_at(FB)
    event(f'c{c}sky0', FB - 3, [0, -1, -1, 1, 2, -1, 1, -1, -1, 2, 2, -1],
          lambda fl: (ball + Vector((2.6, 5.0, 11.0)), ball + Vector((0, 0, .1))),
          3, rough=.15, depth_=6, branches=4, thick=.0012)
    event(f'c{c}sky1', FB, [0, 1, -1, -1, -1, -1, 0],
          lambda fl: (ball + Vector((-3.8, 8.0, 12.5)), ball + Vector((.15, 0, .2))),
          2, rough=.15, depth_=6, branches=3, thick=.001)
    for l, ids in enumerate(IDX):
        mid_c = (len(ids) - 1) / 2
        for a, b in zip(ids, ids[1:]):
            rk = abs((COL[a] + COL[b]) / 2 - mid_c)
            event(f'c{c}chain{a}', FB + 3 + round(rk * .9), [0, 0, 1, -1, 1, 1], arc_ends(a, b, -.6, (hs('lift', c, a) - .5) * .5), 2,
                  thick=.02, energy=120)
    if len(IDX) == 3:                 # and jump between the lines
        for k, i in enumerate(IDX[1]):
            event(f'c{c}cross_up{k}', FB + 5 + k, [0, 1, -1, 0, 1], arc_ends(nearest(i, 0), i), 2, thick=.016, energy=120)
        for k, i in enumerate((IDX[1][0], IDX[1][-1])):
            event(f'c{c}cross_dn{k}', FB + 6 + k, [0, 1, -1, 0, 1], arc_ends(i, nearest(i, 2)), 2, thick=.016, energy=120)

def crackles(cy):
    """Small arcs when letters knock into each other while bouncing, whatever the element."""
    c = cy['c']
    for mv, var, s0, s1 in cy['moves']:
        if mv != 'bounce':
            continue
        lo_, hi_ = fr(cy['c0'] + s0 + .6), fr(cy['c0'] + s1 - .4)
        chosen = []
        for h in sorted((h for h in cy['hits'] if lo_ <= h[0] <= hi_), key=lambda h: -h[3]):
            if all(abs(h[0] - q[0]) > fr(.45) for q in chosen):
                chosen.append(h)
            if len(chosen) == 3:
                break
        for k, (f_, i, j, _) in enumerate(sorted(chosen)):
            event(f'c{c}arc{s0}_{k}', f_, [0, 0, 1, -1, 1, 0, -1, 1], arc_ends(i, j), 2, branches=2, thick=.016, energy=350)

for cy in CYC:
    if cy['split'] == 'lightning':
        lightning_split(cy)
    if cy['gather'] == 'lightning':
        lightning_gather(cy)
    crackles(cy)

def point_light(name, color, radius):
    d = bpy.data.lights.new(name, 'POINT')
    d.color = color
    d.shadow_soft_size = radius
    d.energy = 0.0
    return link_ob(bpy.data.objects.new(name, d)), d

arc_o, arc_d = point_light('arc_light', (.62, .78, 1.0), .05)
fx_o, fx_d = point_light('fx_light', (.7, .82, 1.0), .35)
E_BANG = 12000.0
FX_COL = {'lightning': (.7, .82, 1.0), 'fire': (1.0, .45, .14)}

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
FLOCK = [dict(start=5.5, end=11.5, x0=-80.0, x1=80.0, y=115.0, z0=26.0, z1=31.0),
         dict(start=37.0, end=43.0, x0=85.0, x1=-85.0, y=130.0, z0=30.0, z1=27.0)]
PAIR = [dict(start=1.6, end=6.6, x0=118.0, x1=-118.0, y=200.0, z0=40.0, z1=35.0),
        dict(start=21.0, end=26.0, x0=-110.0, x1=110.0, y=170.0, z0=33.0, z1=38.0),
        dict(start=49.0, end=54.0, x0=120.0, x1=-120.0, y=190.0, z0=42.0, z1=36.0)]
SOLO = [dict(start=27.5, end=32.5, x0=95.0, x1=-95.0, y=150.0, z0=44.0, z1=41.0),
        dict(start=57.0, end=62.0, x0=-90.0, x1=90.0, y=140.0, z0=38.0, z1=43.0)]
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
FW = [  # burst bar, x, y, z, radius (m), colour: mostly gold and warm white, as a real show looks from far away
    (6.5, -3000, 6900, 470, 75, (1.0, .62, .28)),
    (19.0, -2700, 6650, 430, 60, (1.0, .86, .66)),
    (37.5, -3200, 7050, 510, 80, (1.0, .6, .3)),
    (50.5, -2850, 6800, 450, 65, (.62, 1.0, .66)),        # one pale green
    (58.5, -3100, 6950, 490, 70, (1.0, .45, .3)),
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
mbars = sorted((k + .15 + .7 * rng_.random()) * LOOP_BARS / LK['meteors'] for k in range(LK['meteors']))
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
SHAKE = {  # camera: degrees, wobble rate, decay, lens punch
    'lightning': (.45, 9.0, 5.0, .03), 'fire': (0.0, 1.0, 1.0, 0.0), 'wind': (.1, 1.3, 1.5, 0.0)}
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
    heat = heat_curve(ep_bars(fl, 'fire'))
    HEAT.default_value, BURN.default_value = heat, burn_curve(ep_bars(fl, 'fire'))
    key(HEAT, 'default_value', f); key(BURN, 'default_value', f)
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
    if heat > 0:
        parts.append((900 * heat * (.85 + .3 * hs('flick', fl)), 'fire', mid_at(fl) + Vector((0, -1.0, .3))))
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
    for cy in CYC:
        print(f'cycle {cy["c"]}: split {cy["split"]} at {cy["fsp"]}, moves {[(m_[0], m_[1]) for m_ in cy["moves"]]}, '
              f'gathers {cy["gather"]} {cy["fv"]}->{cy["fb"]}, collisions {len(cy["hits"])}')
    print(f'arcs at bars {[round(e["start"] / NL * LOOP_BARS, 2) for e in EV if "arc" in e["name"]]}')
    print(f'bolt events: {len(EV)}, bolt objects: {sum(len(e["shapes"]) for e in EV)}; stars: {len(star_verts) // 6}; meteors at {[round(b, 1) for b in mbars]}')
    # largest frame-to-frame jump of each letter vs its typical step (splits, the ball's buzz, the creak and landings are meant to jump)
    skip = set()
    for cy in CYC:
        skip |= {v % NL for v in range(cy['fsp'] - 1, cy['fsp'] + 12)}
        skip |= {v % NL for v in range(cy['fb'] - fr(.75) - 1, cy['fb'] + 8)}
    worst = []
    for i in range(N):
        pts = [POS[f % NL][i][0] for f in range(NL + 1)]
        st_ = [math.dist(pts[k], pts[k + 1]) for k in range(NL)]
        acc = [(abs(st_[k + 1] - st_[k]), k) for k in range(NL - 1) if k not in skip]
        a, k = max(acc)
        worst.append((a, i, k, sorted(st_)[NL // 2], max(st_)))
    for a, i, k, med, mx in sorted(worst, reverse=True)[:8]:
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

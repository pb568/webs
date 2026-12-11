# channel2 scene kit (Blender 5.2, EEVEE). Builds on common.py (copied from the main channel).
# An episode script does:   from kit import *   ->  build the set  ->  register @updater functions  ->  run()
# Usage of an episode:  Blender -b --factory-startup -P scene.py -- <outdir> <frames> [res_pct] [samples]
#   frames: "0-2099" | "0-2099:15" (every 15th) | "12,40,90"
import bpy, math, os, sys, json, time, random
from mathutils import Vector, Matrix, Euler, Quaternion
from common import *

FPS = 30
argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
OUTDIR = argv[0] if len(argv) > 0 else "/tmp/ch2_out"
FRAMES = argv[1] if len(argv) > 1 else "0"
RES_PCT = int(argv[2]) if len(argv) > 2 else 100
SAMPLES = int(argv[3]) if len(argv) > 3 else 32

def parse_frames(s):
    out = []
    for part in str(s).split(","):
        if ":" in part:
            r, st = part.split(":"); a, b = r.split("-"); out += list(range(int(a), int(b) + 1, int(st)))
        elif "-" in part:
            a, b = part.split("-"); out += list(range(int(a), int(b) + 1))
        elif part.strip():
            out.append(int(part))
    return out

# ================================================================== scene + render settings
def setup(nframes, bg=(150, 168, 200), bg_strength=0.6, width=1080, height=1920):
    for o in list(bpy.data.objects): bpy.data.objects.remove(o, do_unlink=True)
    r = scene.render
    r.engine = "BLENDER_EEVEE"
    r.resolution_x, r.resolution_y, r.resolution_percentage = width, height, RES_PCT
    r.fps = FPS; scene.frame_start, scene.frame_end = 0, nframes - 1
    scene.view_settings.view_transform = "Standard"; scene.view_settings.look = "None"
    ee = scene.eevee
    for k, v in dict(taa_render_samples=SAMPLES, use_shadows=True, shadow_ray_count=3, shadow_step_count=10,
                     use_raytracing=True, ray_tracing_method="SCREEN", use_fast_gi=True,
                     fast_gi_method="GLOBAL_ILLUMINATION", fast_gi_distance=3.0).items():
        try: setattr(ee, k, v)
        except Exception as e: print("eevee warn", k, e)
    w = bpy.data.worlds.new("World"); scene.world = w
    try: w.use_nodes = True
    except Exception: pass
    wn = w.node_tree
    for n in list(wn.nodes): wn.nodes.remove(n)
    wo = wn.nodes.new("ShaderNodeOutputWorld"); B = wn.nodes.new("ShaderNodeBackground")
    B.inputs[0].default_value = srgb(*bg); B.inputs[1].default_value = bg_strength
    wn.links.new(B.outputs[0], wo.inputs[0])
    return B

def sun(direction=(-0.45, 0.55, -0.70), energy=4.5, angle_deg=2.0, color=(1.0, 0.97, 0.92), name="Sun"):
    L = bpy.data.lights.new(name, "SUN"); L.energy = energy; L.angle = math.radians(angle_deg); L.color = color
    o = link(bpy.data.objects.new(name, L))
    o.rotation_euler = Vector(direction).normalized().to_track_quat("-Z", "Y").to_euler()
    return o

def point_light(name, loc, energy=200.0, color=(1.0, 0.62, 0.32), radius=0.1):
    L = bpy.data.lights.new(name, "POINT"); L.energy = energy; L.color = color; L.shadow_soft_size = radius
    o = link(bpy.data.objects.new(name, L)); o.location = loc; return o

# ================================================================== timeline from the voiceover
class Words:
    """Word timings from transcribe.py. cue('footing') -> start time (s) of that word/phrase.
    after= skips earlier matches, nth= picks a later repeat. Matching ignores case and punctuation."""
    def __init__(self, path):
        d = json.load(open(path)); self.words = d["words"]; self.duration = d.get("duration", self.words[-1]["e"])
        self._n = [self._norm(w["w"]) for w in self.words]
    @staticmethod
    def _norm(s): return "".join(c for c in s.lower() if c.isalnum())
    def _find(self, phrase, after=0.0, nth=1):
        toks = [self._norm(p) for p in phrase.split()]; hit = 0
        for i in range(len(self._n) - len(toks) + 1):
            if self.words[i]["s"] < after: continue
            if self._n[i:i + len(toks)] == toks:
                hit += 1
                if hit == nth: return i, i + len(toks) - 1
        raise KeyError(f"cue not found: {phrase!r} after {after}")
    def cue(self, phrase, after=0.0, nth=1): return self.words[self._find(phrase, after, nth)[0]]["s"]
    def end(self, phrase, after=0.0, nth=1): return self.words[self._find(phrase, after, nth)[1]]["e"]
    def span(self, phrase, after=0.0, nth=1):
        a, b = self._find(phrase, after, nth); return self.words[a]["s"], self.words[b]["e"]

# ================================================================== per-frame animation
UPDATERS = []
TRACKED = []          # (owner, attribute) baked to keyframes each frame, e.g. track(light_data, "energy")
CUTS = []; CAMERAS = []
def track(owner, attr): TRACKED.append((owner, attr))
def updater(fn):
    """register fn(t, fr) that sets transforms/material params for time t (seconds). Runs every frame."""
    UPDATERS.append(fn); return fn

def hide(o): o.scale = (1e-4, 1e-4, 1e-4)
def show(o, s=1.0):
    o.scale = (s, s, s) if isinstance(s, (int, float)) else s

def pop_scale(o, t, t0, base=(1, 1, 1), dur=0.22, overshoot=2.2, t_out=None, out_dur=0.18):
    """scale-pop in at t0 (with overshoot), optional shrink-out at t_out. Hidden before t0."""
    k = pop(t, t0, dur, overshoot)
    if t_out is not None and t > t_out: k *= 1 - smooth(seg(t, t_out, t_out + out_dur))
    if k <= 1e-3: hide(o); return 0.0
    o.scale = (base[0] * k, base[1] * k, base[2] * k); return k

def drop_in(o, t, t0, rest, height=3.0, dur=0.45, squash=0.12):
    """falls from rest+height to rest with a small bounce and squash on landing. Hidden before t0."""
    if t < t0: hide(o); return
    u = seg(t, t0, t0 + dur)
    o.location = Vector(rest) + Vector((0, 0, height * bounce_drop(u)))
    land = t - (t0 + dur * 0.72)
    sq = squash * math.exp(-land * 14) * math.cos(land * 40) if land > 0 else 0.0
    o.scale = (1 + sq * 0.5, 1 + sq * 0.5, 1 - sq)

def slide_in(o, t, t0, rest, offset, dur=0.35):
    if t < t0: hide(o); return
    o.scale = (1, 1, 1); o.location = Vector(rest) + Vector(offset) * (1 - ease_out(seg(t, t0, t0 + dur)))

def wobble(o, t, t0, amp=0.08, freq=3.0, decay=4.0, axis=1):
    r = list(o.rotation_euler); r[axis] = damp_osc(t - t0, freq, decay) * amp; o.rotation_euler = r

# ================================================================== keyed values
class Track:
    """keys = [(t, value[, ease]), ...]; value: float, tuple or Vector. ease of the segment that STARTS at the key:
    "io" (default) | "lin" | "out" | "in" | "hold" (stay until the next key) | "back" (overshoot) | "spline" (smooth through)."""
    def __init__(self, keys):
        self.k = sorted(keys, key=lambda k: k[0])
    @staticmethod
    def _v(v): return Vector(v) if isinstance(v, (tuple, list, Vector)) else float(v)
    def __call__(self, t):
        K = self.k
        if t <= K[0][0]: return self._v(K[0][1])
        if t >= K[-1][0]: return self._v(K[-1][1])
        i = max(j for j in range(len(K)) if K[j][0] <= t)
        a, b = K[i], K[i + 1]; e = a[2] if len(a) > 2 else "io"
        r = (t - a[0]) / (b[0] - a[0])
        if e == "hold": return self._v(a[1])
        if e == "spline":
            P = [self._v(K[max(i - 1, 0)][1]), self._v(a[1]), self._v(b[1]), self._v(K[min(i + 2, len(K) - 1)][1])]
            u = r; return 0.5 * ((2 * P[1]) + (-P[0] + P[2]) * u + (2 * P[0] - 5 * P[1] + 4 * P[2] - P[3]) * u * u + (-P[0] + 3 * P[1] - 3 * P[2] + P[3]) * u ** 3)
        u = {"io": ease_io, "lin": clamp, "out": ease_out, "in": ease_in, "back": lambda x: back_out(x, 1.6)}[e](r)
        va, vb = self._v(a[1]), self._v(b[1])
        return va + (vb - va) * u

# ================================================================== camera
class Cam:
    """Keyframed camera. keys = [(t, loc, look_at, lens_mm[, fstop[, ease[, roll_rad]]]), ...]  (look_at may be a function of t)
    ease (of the segment starting at that key): "io" (default), "lin", "out", "in".
    fstop: depth of field focused on look_at (default 16 = nearly everything sharp; 1.8-4 = shallow).
    cuts = [t, ...]: hard cuts (motion blur never smears across them). Put two keys around each cut.
    spline=True: one continuous, smooth move through every key (no cuts, no stop-start at keys).
    shakes = [(t0, amplitude_m, duration_s), ...]"""
    def __init__(self, keys, shakes=(), cuts=(), name="Camera", sensor=24.0, spline=False):
        self.cd = bpy.data.cameras.new(name); self.cd.sensor_fit = "VERTICAL"; self.cd.sensor_height = sensor
        self.cd.clip_start = 0.02; self.cd.clip_end = 5000
        self.cd.dof.use_dof = True; self.cd.dof.aperture_blades = 7
        self.o = link(bpy.data.objects.new(name, self.cd)); scene.camera = self.o
        self.keys = sorted(keys, key=lambda k: k[0]); self.shakes = list(shakes); self.cuts = list(cuts)
        self._prev = None; self.spline = spline
        CUTS.extend(self.cuts); CAMERAS.append(self)
        updater(self.update); track(self.cd, "lens"); track(self.cd.dof, "focus_distance"); track(self.cd.dof, "aperture_fstop")
    def _spline_eval(self, t):
        """one smooth continuous move through all keys (time-based Hermite / Catmull-Rom, starts and ends at rest;
        a key whose ease is "hold" has zero velocity)"""
        K = self.keys; T = [k[0] for k in K]
        g = lambda k, i, d: k[i] if len(k) > i and k[i] is not None else d
        tv = lambda k: Vector(k[2](t)) if callable(k[2]) else Vector(k[2])
        ch = [[Vector(k[1]) for k in K], [tv(k) for k in K], [k[3] for k in K], [g(k, 4, 16.0) for k in K], [g(k, 6, 0.0) for k in K]]
        if t <= T[0]: return [c[0] for c in ch]
        if t >= T[-1]: return [c[-1] for c in ch]
        i = max(j for j in range(len(K)) if T[j] <= t); h = T[i + 1] - T[i]; u = (t - T[i]) / h
        def tan(c, j):
            if j == 0 or j == len(K) - 1 or g(K[j], 5, "") == "hold": return c[j] * 0.0
            d0 = (c[j] - c[j - 1]) / (T[j] - T[j - 1]); d1 = (c[j + 1] - c[j]) / (T[j + 1] - T[j])
            def mono(a, b):            # Fritsch-Carlson: no overshoot, stop at turning points
                if a * b <= 0: return 0.0
                m = (a * (T[j + 1] - T[j]) + b * (T[j] - T[j - 1])) / (T[j + 1] - T[j - 1])
                return max(min(m, 0.0), 3 * max(a, b)) if a < 0 else min(max(m, 0.0), 3 * min(a, b))
            if isinstance(d0, Vector): return Vector([mono(x, y) for x, y in zip(d0, d1)])
            return mono(d0, d1)
        h00, h10, h01, h11 = 2*u**3 - 3*u**2 + 1, u**3 - 2*u**2 + u, -2*u**3 + 3*u**2, u**3 - u**2
        return [h00 * c[i] + h10 * h * tan(c, i) + h01 * c[i + 1] + h11 * h * tan(c, i + 1) for c in ch]
    def eval(self, t):
        if self.spline:
            loc, tgt, lens, fstop, roll = self._spline_eval(t); self._roll = roll
            return loc, tgt, lens, fstop
        K = self.keys
        g = lambda k, i, d: k[i] if len(k) > i and k[i] is not None else d
        if t <= K[0][0]: k0 = k1 = K[0]; u = 0.0
        elif t >= K[-1][0]: k0 = k1 = K[-1]; u = 0.0
        else:
            i = max(j for j in range(len(K)) if K[j][0] <= t); k0, k1 = K[i], K[i + 1]
            e = g(k0, 5, "io"); r = seg(t, k0[0], k1[0])
            u = {"io": ease_io, "lin": clamp, "out": ease_out, "in": ease_in}[e](r)
        tv = lambda k: Vector(k[2](t)) if callable(k[2]) else Vector(k[2])        # look-at may follow a moving thing
        loc = Vector(k0[1]).lerp(Vector(k1[1]), u); tgt = tv(k0).lerp(tv(k1), u)
        self._roll = lerp(g(k0, 6, 0.0), g(k1, 6, 0.0), u)
        return loc, tgt, lerp(k0[3], k1[3], u), lerp(g(k0, 4, 16.0), g(k1, 4, 16.0), u)
    def update(self, t, fr):
        loc, tgt, lens, fstop = self.eval(t)
        sh = Vector((0, 0, 0))
        for ts, amp, dur in self.shakes:
            if ts <= t <= ts + dur:
                k = amp * max(0.0, 1 - (t - ts) / dur) ** 1.5
                sh += Vector((math.sin(t * 71) * k, math.sin(t * 43 + 2) * k * 0.5, math.sin(t * 57 + 1) * k))
        self.o.location = loc + sh; self.cd.lens = lens
        self.cd.dof.focus_distance = (tgt - loc).length; self.cd.dof.aperture_fstop = fstop
        q = (tgt - loc).to_track_quat("-Z", "Y") @ Quaternion((0, 0, 1), getattr(self, "_roll", 0.0))
        e = q.to_euler("XYZ", self._prev) if self._prev is not None else q.to_euler("XYZ")
        self.o.rotation_euler = e; self._prev = e.copy()

# ================================================================== materials
def soil_side_mat(name="SoilSide", bottom_z=-9.0, tile=8.0):
    """cut-face soil (generated albedo + height, box-mapped on vertical faces), darkens near bottom_z"""
    rng_m = float(open(os.path.join(TEXDIR, "soil_height_range.txt")).read())
    t = NT(name); tc = t.tc(); geo = t.geo()
    sp = t.sep(tc.outputs["Object"]); sn = t.sep(geo.outputs["Normal"])
    ax = t.math("ABSOLUTE", sn[0]); ay = t.math("ABSOLUTE", sn[1])
    u = t.math("ADD", t.math("MULTIPLY", sp[0], ay), t.math("MULTIPLY", sp[1], ax)); v = sp[2]
    vec = t.combine(t.math("DIVIDE", u, tile), t.math("DIVIDE", v, tile), 0.0)
    alb = img_node(t, load_img("soil_albedo.png"), vec); hgt = img_node(t, load_img("soil_height.png", True), vec)
    colr = t.mixc(1.0, alb.outputs["Color"], (0.80, 0.78, 0.70, 1.0), "MULTIPLY")
    fade = t.math("SUBTRACT", 1.0, t.math("MINIMUM", t.math("DIVIDE", t.math("SUBTRACT", v, bottom_z), 0.45), 1.0))
    colr = t.mixc(t.math("MULTIPLY", t.math("MAXIMUM", fade, 0.0), 0.85), colr, srgb(92, 88, 84))
    t.bsdf(colr, 0.95, t.bump(hgt.outputs["Color"], 1.0, rng_m)); return t.m

def soil_top_mat(name="SoilTop", tint=1.0, tile=6.0):
    rng_m = float(open(os.path.join(TEXDIR, "top_height_range.txt")).read())
    t = NT(name); sp = t.sep(t.tc().outputs["Object"])
    vec = t.combine(t.math("DIVIDE", sp[0], tile), t.math("DIVIDE", sp[1], tile), 0.0)
    alb = img_node(t, load_img("top_albedo.png"), vec); hgt = img_node(t, load_img("top_height.png", True), vec)
    colr = t.mixc(1.0, alb.outputs["Color"], (0.78 * tint, 0.72 * tint, 0.62 * tint, 1.0), "MULTIPLY")
    t.bsdf(colr, 0.92, t.bump(hgt.outputs["Color"], 1.0, rng_m)); return t.m

def rock_mat(name="Bedrock"):
    t = NT(name); sp = t.sep(t.tc().outputs["Object"])
    n = t.noise(t.combine(t.math("MULTIPLY", sp[0], 2.0), t.math("MULTIPLY", sp[2], 0.9), sp[1]), 1.0, 10, 0.65)
    c = t.ramp(n.outputs["Fac"], [(0.3, srgb(58, 58, 58)), (0.5, srgb(88, 88, 88)), (0.7, srgb(112, 112, 112))])
    t.bsdf(c, 0.9, t.bump(n.outputs["Fac"], 1.0, 0.15)); return t.m

def grass_mat(name="Grass", c1=(122, 150, 100), c2=(104, 136, 86), stripe=1.6):
    """mowed-lawn stripes (cartoon yard look)"""
    t = NT(name); sp = t.sep(t.tc().outputs["Object"])
    s = t.math("FLOORED_MODULO", t.math("FLOOR", t.math("DIVIDE", sp[0], stripe)), 2.0)
    n = t.noise(t.tc().outputs["Object"], 0.35, 3, 0.5)
    a = t.mixc(n.outputs["Fac"], srgb(*c1), srgb(c1[0] + 8, c1[1] + 6, c1[2] + 4))
    b = t.mixc(n.outputs["Fac"], srgb(*c2), srgb(c2[0] + 8, c2[1] + 6, c2[2] + 4))
    t.bsdf(t.mixc(s, a, b), 0.95); return t.m

def water_mat(name="Water", deep=(52, 120, 200), shallow=(92, 178, 236), alpha=0.82):
    """stylised cartoon water (raft-style): glossy blue, lighter near the top surface"""
    t = NT(name, blended=True); sp = t.pos()
    k = t.math("MINIMUM", t.math("MAXIMUM", t.math("ADD", t.math("MULTIPLY", sp[2], 0.6), 1.0), 0.0), 1.0)
    b = t.bsdf(t.mixc(k, srgb(*deep), srgb(*shallow)), 0.08, alpha=alpha, spec=0.6)
    try: t.m.use_transparency_overlap = False
    except Exception: pass
    return t.m

def water_table_mat(name="WaterTable"):
    """blue saturated-ground band (basement-style cross-section)"""
    rng_m = float(open(os.path.join(TEXDIR, "soil_height_range.txt")).read())
    t = NT(name); sp = t.sep(t.tc().outputs["Object"])
    vec = t.combine(t.math("DIVIDE", sp[0], 8.0), t.math("DIVIDE", sp[2], 8.0), 0.0)
    hgt = img_node(t, load_img("soil_height.png", True), vec)
    n = t.noise(t.tc().outputs["Object"], 1.2, 4, 0.5)
    c = t.mixc(n.outputs["Fac"], srgb(42, 78, 140), srgb(58, 98, 162))
    t.bsdf(c, 0.75, t.bump(hgt.outputs["Color"], 1.0, rng_m)); return t.m

def wood_mat(name="Wood", c1=(150, 104, 62), c2=(112, 74, 42), scale=6.0, along="X"):
    """procedural plank/log grain stretched along an axis"""
    t = NT(name); sp = t.sep(t.tc().outputs["Object"])
    ax = {"X": 0, "Y": 1, "Z": 2}[along]; o = [i for i in range(3) if i != ax]
    p = t.combine(t.math("MULTIPLY", sp[ax], scale * 0.12), t.math("MULTIPLY", sp[o[0]], scale), t.math("MULTIPLY", sp[o[1]], scale))
    n = t.noise(p, 1.0, 6, 0.6, dist=2.0)
    c = t.ramp(n.outputs["Fac"], [(0.35, srgb(*c2)), (0.65, srgb(*c1))])
    t.bsdf(c, 0.7, t.bump(n.outputs["Fac"], 0.35, 0.01)); return t.m

def stone_mat(name="Stone", c1=(120, 120, 126), c2=(80, 80, 88)):
    t = NT(name); n = t.noise(t.tc().outputs["Object"], 3.0, 8, 0.6)
    c = t.ramp(n.outputs["Fac"], [(0.35, srgb(*c2)), (0.65, srgb(*c1))])
    t.bsdf(c, 0.85, t.bump(n.outputs["Fac"], 0.8, 0.03)); return t.m

def metal_mat(name="Metal", rgb=(150, 150, 156), rough=0.35):
    t = NT(name); b = t.bsdf(srgb(*rgb), rough, spec=0.5)
    try: b.inputs["Metallic"].default_value = 1.0
    except Exception: pass
    return t.m

def tile_floor_mat(name="TileFloor", c=(214, 212, 206), grout=(170, 168, 162), size=1.2):
    """pale paving slabs (object close-up / 'how you fix X' look)"""
    t = NT(name); sp = t.sep(t.tc().outputs["Object"])
    p = t.combine(t.math("DIVIDE", sp[0], size), t.math("DIVIDE", sp[1], size * 0.5), 0.0)
    br = t.n("ShaderNodeTexBrick"); t.link(p, br.inputs["Vector"])
    br.inputs["Color1"].default_value = srgb(*c); br.inputs["Color2"].default_value = srgb(c[0] - 10, c[1] - 10, c[2] - 10)
    br.inputs["Mortar"].default_value = srgb(*grout); br.inputs["Scale"].default_value = 1.0
    br.inputs["Mortar Size"].default_value = 0.012
    n = t.noise(t.tc().outputs["Object"], 2.5, 6, 0.55)
    col = t.mixc(t.math("MULTIPLY", n.outputs["Fac"], 0.25), br.outputs["Color"], srgb(150, 148, 144))
    t.bsdf(col, 0.8, t.bump(t.math("SUBTRACT", 1.0, br.outputs["Fac"]), 0.4, 0.01)); return t.m

def glow_mat(name, rgb, strength=6.0):
    t = NT(name); em = t.n("ShaderNodeEmission"); em.inputs[0].default_value = srgb(*rgb); em.inputs[1].default_value = strength
    t.link(em.outputs[0], t.out.inputs[0]); return t.m

def sky_mat(name="Sky"):
    t = NT(name); em = t.n("ShaderNodeEmission"); t.link(em.outputs[0], t.out.inputs[0])
    sp = t.sep(t.tc().outputs["Object"])
    vec = t.combine(t.math("DIVIDE", t.math("ADD", sp[0], 1200.0), 2400.0), t.math("DIVIDE", t.math("ADD", sp[2], 50.0), 650.0), 0.0)
    im = t.n("ShaderNodeTexImage"); im.image = load_img("sky.png"); im.extension = "EXTEND"; im.interpolation = "Cubic"
    t.link(vec, im.inputs["Vector"]); t.link(im.outputs["Color"], em.inputs[0]); em.inputs[1].default_value = 1.0
    return t.m

# ================================================================== world sky + atmosphere
def world_sky(horizon=(255, 206, 160), zenith=(96, 150, 214), ground=(70, 74, 70), sun_dir=None,
              glow=(255, 214, 160), glow_strength=3.0, glow_size=12.0, strength=1.0, haze=None, clouds=None, light_strength=None):
    """procedural gradient sky on the world (lights the scene too). sun_dir = direction light TRAVELS (like sun()).
    clouds = (scale, coverage 0..1 (higher = fewer), lit_rgb, shade_rgb) adds painted cumulus above the horizon.
    haze = (density, anisotropy, rgb) adds a world volume (aerial perspective + god rays)."""
    w = scene.world; nt = w.node_tree
    for n in list(nt.nodes): nt.nodes.remove(n)
    out = nt.nodes.new("ShaderNodeOutputWorld"); L = nt.links
    tc = nt.nodes.new("ShaderNodeTexCoord"); sp = nt.nodes.new("ShaderNodeSeparateXYZ"); L.new(tc.outputs["Generated"], sp.inputs[0])
    def m(op, a, b=None):
        n = nt.nodes.new("ShaderNodeMath"); n.operation = op
        for i, v in enumerate((a, b)):
            if v is None: continue
            if isinstance(v, (int, float)): n.inputs[i].default_value = v
            else: L.new(v, n.inputs[i])
        return n.outputs[0]
    z = sp.outputs[2]
    up = nt.nodes.new("ShaderNodeValToRGB"); el = up.color_ramp.elements
    el[0].position, el[0].color = 0.0, srgb(*horizon); el[1].position, el[1].color = 0.55, srgb(*zenith)
    L.new(m("POWER", m("MAXIMUM", z, 0.0), 0.6), up.inputs[0])
    gmix = nt.nodes.new("ShaderNodeMix"); gmix.data_type = "RGBA"
    L.new(m("GREATER_THAN", z, -0.02), gmix.inputs[0]); gmix.inputs[6].default_value = srgb(*ground); L.new(up.outputs[0], gmix.inputs[7])
    col = gmix.outputs[2]
    if sun_dir is not None:
        d = -Vector(sun_dir).normalized()
        dp = nt.nodes.new("ShaderNodeVectorMath"); dp.operation = "DOT_PRODUCT"
        L.new(tc.outputs["Generated"], dp.inputs[0]); dp.inputs[1].default_value = d
        g = m("POWER", m("MAXIMUM", dp.outputs["Value"], 0.0), glow_size)
        ad = nt.nodes.new("ShaderNodeMix"); ad.data_type = "RGBA"; ad.blend_type = "MIX"       # blend towards the glow colour
        L.new(m("MINIMUM", m("MULTIPLY", g, glow_strength), 1.0), ad.inputs[0]); L.new(col, ad.inputs[6]); ad.inputs[7].default_value = srgb(*glow)
        col = ad.outputs[2]
    if clouds:
        scale, cover, lit, shade = clouds
        zc = m("MAXIMUM", z, 0.03)
        uvx = m("MULTIPLY", m("DIVIDE", sp.outputs[0], zc), scale); uvy = m("MULTIPLY", m("DIVIDE", sp.outputs[1], zc), scale)
        cv = nt.nodes.new("ShaderNodeCombineXYZ"); L.new(uvx, cv.inputs[0]); L.new(uvy, cv.inputs[1])
        nz = nt.nodes.new("ShaderNodeTexNoise"); nz.inputs["Scale"].default_value = 1.0; nz.inputs["Detail"].default_value = 8.0
        nz.inputs["Roughness"].default_value = 0.58; L.new(cv.outputs[0], nz.inputs["Vector"])
        nz2 = nt.nodes.new("ShaderNodeTexNoise"); nz2.inputs["Scale"].default_value = 3.0; nz2.inputs["Detail"].default_value = 4.0
        L.new(cv.outputs[0], nz2.inputs["Vector"])
        def sst(e0, e1, x):
            u = m("MINIMUM", m("MAXIMUM", m("DIVIDE", m("SUBTRACT", x, e0), e1 - e0), 0.0), 1.0)
            return m("MULTIPLY", m("MULTIPLY", u, u), m("SUBTRACT", 3.0, m("MULTIPLY", u, 2.0)))
        mask = m("MULTIPLY", sst(cover, cover + 0.16, nz.outputs["Fac"]), sst(0.015, 0.16, z))
        cc = nt.nodes.new("ShaderNodeMix"); cc.data_type = "RGBA"; L.new(nz2.outputs["Fac"], cc.inputs[0])
        cc.inputs[6].default_value = srgb(*shade); cc.inputs[7].default_value = srgb(*lit)
        cm = nt.nodes.new("ShaderNodeMix"); cm.data_type = "RGBA"; L.new(mask, cm.inputs[0]); L.new(col, cm.inputs[6]); L.new(cc.outputs[2], cm.inputs[7])
        col = cm.outputs[2]
    bg = nt.nodes.new("ShaderNodeBackground"); L.new(col, bg.inputs[0]); bg.inputs[1].default_value = strength
    if light_strength is not None:                     # sky as seen by the camera vs. how much it lights the scene
        lp = nt.nodes.new("ShaderNodeLightPath")
        L.new(m("ADD", light_strength, m("MULTIPLY", lp.outputs["Is Camera Ray"], strength - light_strength)), bg.inputs[1])
    L.new(bg.outputs[0], out.inputs["Surface"])
    if haze:
        dens, aniso, rgb = haze
        vs = nt.nodes.new("ShaderNodeVolumeScatter"); vs.inputs["Color"].default_value = srgb(*rgb)
        vs.inputs["Density"].default_value = dens; vs.inputs["Anisotropy"].default_value = aniso
        L.new(vs.outputs[0], out.inputs["Volume"])
    return bg

def haze_box(x0=-700, x1=700, y0=-60, y1=700, z0=-20, z1=220, density=0.004, anisotropy=0.5, rgb=(255, 238, 220), name="Haze"):
    """bounded atmosphere volume (aerial perspective + god rays). Use this instead of a world volume:
    EEVEE treats a world volume as infinite, which swallows the sky and the sun."""
    t = NT(name); v = t.n("ShaderNodeVolumeScatter"); v.inputs["Color"].default_value = srgb(*rgb)
    v.inputs["Density"].default_value = density; v.inputs["Anisotropy"].default_value = anisotropy
    t.link(v.outputs[0], t.out.inputs["Volume"])
    o = box(name, x0, x1, y0, y1, z0, z1, t.m); o.visible_shadow = False
    return o

def volumes(start=0.1, end=200.0, tile=8, samples=96, shadows=True, light_clamp=0.0):
    ee = scene.eevee
    for k, v in dict(volumetric_start=start, volumetric_end=end, volumetric_tile_size=str(tile), volumetric_samples=samples,
                     use_volumetric_shadows=shadows, volumetric_shadow_samples=24, volumetric_light_clamp=light_clamp).items():
        try: setattr(ee, k, v)
        except Exception as e: print("volume warn", k, e)

def bloom_and_grade(exposure=0.0, look="Medium High Contrast", view="AgX"):
    """filmic tone mapping for photographic highlights (sun glints, sparks, glowing ends)"""
    try: scene.view_settings.view_transform = view
    except Exception as e: print("view warn", e)
    try: scene.view_settings.look = f"{view} - {look}" if view == "AgX" else look
    except Exception:
        try: scene.view_settings.look = look
        except Exception as e: print("look warn", e)
    scene.view_settings.exposure = exposure

def post_fx(bloom=0.55, bloom_threshold=1.2, bloom_size=0.6, dispersion=0.012, vignette=0.28):
    """compositor: bloom on bright highlights (sparks, glints, glow), slight lens dispersion, soft vignette"""
    ng = bpy.data.node_groups.new("PostFX", "CompositorNodeTree")
    ng.interface.new_socket("Image", in_out="OUTPUT", socket_type="NodeSocketColor")
    N = ng.nodes.new; L = ng.links.new
    rl = N("CompositorNodeRLayers"); out = N("NodeGroupOutput"); img = rl.outputs["Image"]
    if bloom:
        g = N("CompositorNodeGlare")
        for k, v in (("Type", "Bloom"), ("Quality", "High"), ("Threshold", bloom_threshold), ("Strength", bloom), ("Size", bloom_size)):
            try: g.inputs[k].default_value = v
            except Exception as e: print("glare warn", k, e)
        L(img, g.inputs["Image"]); img = g.outputs["Image"]
    if dispersion:
        ld = N("CompositorNodeLensdist"); ld.inputs["Dispersion"].default_value = dispersion
        L(img, ld.inputs["Image"]); img = ld.outputs["Image"]
    if vignette:
        em = N("CompositorNodeEllipseMask")
        try:
            em.inputs["Size"].default_value = (0.95, 0.95); em.inputs["Position"].default_value = (0.5, 0.5)
        except Exception as e: print("vignette warn", e)
        bl = N("CompositorNodeBlur"); bl.inputs["Size"].default_value = (220, 220); L(em.outputs["Mask"], bl.inputs["Image"])
        mx = N("ShaderNodeMix") if False else N("CompositorNodeMixRGB") if hasattr(bpy.types, "CompositorNodeMixRGB") else None
        mul = N("ShaderNodeMix"); mul.data_type = "RGBA"; mul.blend_type = "MULTIPLY"
        mr = N("ShaderNodeMapRange"); mr.inputs["To Min"].default_value = 1.0 - vignette; mr.inputs["To Max"].default_value = 1.0
        L(bl.outputs["Image"], mr.inputs["Value"])
        cmb = N("CompositorNodeCombineColor")
        for i in range(3): L(mr.outputs["Result"], cmb.inputs[i])
        mul.inputs[0].default_value = 1.0; L(img, mul.inputs[6]); L(cmb.outputs[0], mul.inputs[7]); img = mul.outputs[2]
    L(img, out.inputs[0])
    scene.compositing_node_group = ng
    try: scene.render.use_compositing = True
    except Exception: pass
    return ng

# ================================================================== set pieces
def sky_backdrop(y=1300.0):
    """big emissive sky photo plane behind everything (does not light or shadow the scene)"""
    o = plane("SkyPlane", 0, 1, 0, 1, 0, sky_mat())
    for vi, co in enumerate([(-1200, y, -50), (1200, y, -50), (1200, y, 600), (-1200, y, 600)]): o.data.vertices[vi].co = co
    o.visible_shadow = False; o.visible_diffuse = False; o.visible_glossy = False
    try: o.visible_volume_scatter = False
    except Exception: pass
    return o

def two_mat_box(name, x0, x1, y0, y1, z0, z1, side, top):
    o = box(name, x0, x1, y0, y1, z0, z1); o.data.materials.append(side); o.data.materials.append(top)
    for p in o.data.polygons: p.material_index = 1 if p.normal.z > 0.5 else 0
    return o

def cutaway_ground(x0=-12, x1=12, depth_y=40, soil_bottom=-8.0, rock_bottom=-13.0, top="grass",
                   water=None, far=(-1200, 1200, 1250)):
    """cross-section block: front cut face at y=0 facing the camera (-y), ground top at z=0.
    top: 'grass' | 'dirt' | a material. water: None or (z_top, z_bottom) for a blue water-table band.
    Returns dict of the pieces. Dig holes by building your own boxes around a pit (see episodes/_demo)."""
    S = soil_side_mat(bottom_z=soil_bottom)
    T = grass_mat() if top == "grass" else (soil_top_mat() if top == "dirt" else top)
    parts = {}
    if water:
        wt, wb = water
        parts["soil"] = two_mat_box("Soil", x0, x1, 0, depth_y, wt, 0, S, T)
        parts["water"] = box("WaterTable", x0, x1, 0, depth_y, wb, wt, water_table_mat())
        parts["soil_low"] = box("SoilLow", x0, x1, 0, depth_y, soil_bottom, wb, S)
    else:
        parts["soil"] = two_mat_box("Soil", x0, x1, 0, depth_y, soil_bottom, 0, S, T)
    parts["rock"] = box("Rock", x0, x1, 0, depth_y, rock_bottom, soil_bottom, rock_mat())
    if far:
        parts["far"] = plane("FarGround", far[0], far[1], 0.5, far[2], -0.02, T)   # sits just under the block tops
    parts["S"], parts["T"] = S, T
    return parts

def cartoon_tree(name, x, y, h=4.8, w=2.8, seed=1):
    rnd = random.Random(seed)
    leaf = flat(name + "Leaf", (80, 106, 52), 0.85); trunk = flat(name + "Trunk", (88, 68, 54), 0.9)
    cyl(name + "_trunk", 0.22, h, (x, y, h / 2), trunk, 12, r2=0.18)
    for k, (bx, by, bz, r) in enumerate([(0, 0, 0, 1.0), (-0.55, 0.1, -0.25, 0.62), (0.55, -0.1, -0.2, 0.64),
                                         (-0.3, -0.2, 0.42, 0.6), (0.33, 0.15, 0.45, 0.58), (0.0, 0.0, 0.62, 0.48)]):
        s = rnd.uniform(0.93, 1.07) * r
        sphere(f"{name}_b{k}", 1.0, (x + bx * w, y + by * w, h + bz * h * 0.55), leaf, 3, (s * w * 0.72, s * w * 0.72, s * h * 0.4))

def white_arrow(name, length=1.4, mat=None):
    """flat white arrow (pointing +x in its own XZ plane, tail at origin). Rotate/locate it, animate with pop_scale."""
    return arrow_obj(name, length, mat or flat("ArrowWhite", (245, 245, 245), 0.5, emit=(255, 255, 255), estr=0.6))

# ================================================================== render loop
def _bake(nframes):
    """evaluate every frame once and store the result as keyframes, so Blender can motion-blur it"""
    objs = list(scene.objects); rec = {o.name: [] for o in objs}; trk = [[] for _ in TRACKED]
    for fr in range(nframes):
        t = fr / FPS
        for fn in UPDATERS: fn(t, fr)
        for o in objs: rec[o.name].append((tuple(o.location), tuple(o.rotation_euler), tuple(o.scale), tuple(o.color)))
        for i, (ow, at) in enumerate(TRACKED):
            v = getattr(ow, at); trk[i].append(tuple(v) if hasattr(v, "__len__") else v)
    for o in objs:
        R = rec[o.name]
        for ci, path in enumerate(("location", "rotation_euler", "scale", "color")):
            vals = [r[ci] for r in R]
            if all(v == vals[0] for v in vals): setattr(o, path, vals[0]); continue
            n = len(vals)                       # key only the ends of constant runs (linear keys reproduce the rest exactly)
            for fr, v in enumerate(vals):
                if 0 < fr < n - 1 and v == vals[fr - 1] and v == vals[fr + 1]: continue
                setattr(o, path, v); o.keyframe_insert(path, frame=fr)
        if o.type in ("MESH", "CURVE", "FONT") and not o.get("cutter"):
            fl = [min(abs(x) for x in r[2]) < 1e-3 for r in R]
            if all(f == fl[0] for f in fl): o.hide_render = fl[0]
            else:
                for fr, f in enumerate(fl):
                    if fr == 0 or f != fl[fr - 1]: o.hide_render = f; o.keyframe_insert("hide_render", frame=fr)
    for i, (ow, at) in enumerate(TRACKED):
        vals = trk[i]
        if all(v == vals[0] for v in vals): setattr(ow, at, vals[0]); continue
        n = len(vals)
        for fr, v in enumerate(vals):
            if 0 < fr < n - 1 and v == vals[fr - 1] and v == vals[fr + 1]: continue
            setattr(ow, at, v); ow.keyframe_insert(at, frame=fr)
    cut_frames = {int(math.ceil(c * FPS - 1e-6)) - 1 for c in CUTS}       # last frame of each shot
    cam_ids = set()
    for c in CAMERAS: cam_ids |= {c.o, c.cd}
    ids = list(bpy.data.objects) + list(bpy.data.cameras) + list(bpy.data.lights) + list(bpy.data.materials) + list(bpy.data.worlds)
    for idd in ids:
        for owner in (idd, getattr(idd, "node_tree", None)):
            if owner is None: continue
            for fc in iter_fcurves(owner):
                const = fc.data_path == "hide_render"
                for kp in fc.keyframe_points:
                    kp.interpolation = "CONSTANT" if (const or (idd in cam_ids and int(round(kp.co[0])) in cut_frames)) else "LINEAR"
    print(f"baked {nframes} frames, {len(cut_frames)} cuts")

def run(nframes=None, motion_blur=False, shutter=0.5):
    if os.environ.get("CH2_NO_RENDER"): print("CH2_NO_RENDER set: scene built, not rendering"); return
    os.makedirs(OUTDIR, exist_ok=True); scene.render.image_settings.file_format = "PNG"
    frames = parse_frames(FRAMES)
    if nframes:
        frames = [f for f in frames if f < nframes]
        open(os.path.join(OUTDIR, "NFRAMES"), "w").write(str(nframes))      # read by lib/encode.sh
    if motion_blur:
        _bake(nframes)
        scene.render.use_motion_blur = True; scene.render.motion_blur_shutter = shutter
        try: scene.render.motion_blur_position = "START"     # never samples the previous shot across a cut
        except Exception as e: print("mb warn", e)
        try: scene.eevee.motion_blur_steps = 2
        except Exception as e: print("mb warn", e)
    for fr in frames:
        t0 = time.time(); t = fr / FPS
        if not motion_blur:
            for fn in UPDATERS: fn(t, fr)
            for o in scene.objects:      # objects scaled to ~0 are hidden from render (cheaper, no specks)
                if o.type not in ("MESH", "CURVE", "FONT") or o.get("cutter"): continue
                flat_now = min(abs(o.scale.x), abs(o.scale.y), abs(o.scale.z)) < 1e-3
                if o.hide_render != flat_now: o.hide_render = flat_now
        scene.frame_set(fr)
        scene.render.filepath = os.path.join(OUTDIR, f"f{fr:04d}.png")
        bpy.ops.render.render(write_still=True)
        print(f"RENDERED {fr} in {time.time() - t0:.1f}s", flush=True)
    print("ALL DONE")

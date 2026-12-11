# ================================================================== props: materials, particles (sparks, smoke, dust, debris, lava, embers, ash, flames), birds, people
from person import Person, frame_rot
from avatar import RealPerson
EVENTS = []                                            # (time, kind, size, x) for the sound design
def ev(t, kind, size=1.0, x=0.0): EVENTS.append((round(t, 3), kind, size, round(x, 2)))

def fade_mat(name, rgb, rough=0.4, emit=0.0):
    """transparent particles: object colour alpha = opacity"""
    t = NT(name, blended=True)
    t.bsdf(srgb(*rgb), rough, alpha=t.param(3), emit=srgb(*rgb) if emit else None, estr=emit, spec=0.5)
    return t.m
def puff_mat(name="Dust", rgb=(196, 170, 132), soft=2.2, dark_from_red=False, dark_rgb=(60, 56, 54), estr=0.0, nlo=0.3, nhi=0.6, nscale=2.5):
    """soft puff: opaque-ish in the middle, fading to nothing at the silhouette, broken up by noise.
    object colour: A = opacity, R = darkness (if dark_from_red)"""
    t = NT(name, blended=True); lw = t.n("ShaderNodeLayerWeight"); lw.inputs["Blend"].default_value = 0.5
    face = t.math("SUBTRACT", 1.0, lw.outputs["Facing"]); n = t.noise(t.tc().outputs["Object"], nscale, 3, 0.6)
    a = t.math("MULTIPLY", t.math("MULTIPLY", t.math("POWER", face, soft), t.sstep(nlo, nhi, n.outputs["Fac"])), t.param(3))
    col = srgb(*rgb)
    if dark_from_red: col = t.mixc(t.param(0), srgb(*rgb), srgb(*dark_rgb))
    t.bsdf(col, 1.0, alpha=a, spec=0.05, emit=srgb(*rgb) if estr else None, estr=estr)
    return t.m
def spark_mat(name="Spark"):
    """tiny emissive particle; object colour RGB = its colour (and brightness)"""
    t = NT(name); oi = t.objinfo(); em = t.n("ShaderNodeEmission"); t.link(oi.outputs["Color"], em.inputs[0])
    em.inputs[1].default_value = 16.0; t.link(em.outputs[0], t.out.inputs[0]); return t.m
M_SPLASH = flat("Splash", (232, 246, 248), 0.15, spec=0.6)
M_FOAMRING = fade_mat("FoamRing", (236, 248, 248), 0.5)
M_DUST = puff_mat("Dust", (214, 190, 160))
M_SMOKE = puff_mat("Smoke", (214, 212, 210), 1.8, dark_from_red=True, dark_rgb=(70, 68, 68))
M_SPARK = spark_mat()
M_CHIP = wood_mat("PlankChip", (178, 128, 76), (136, 92, 52), 7.0, along="Z")

# ---------------------------------------------------------------- particle pools
class Pool:
    def __init__(self, name, n, maker):
        self.objs = [maker(f"{name}{i}") for i in range(n)]; self.lives = [[] for _ in range(n)]; self.k = 0
        for o in self.objs: o.color = (1, 1, 1, 1); hide(o)
    def take(self, life):
        i = self.k % len(self.objs); self.k += 1; self.lives[i].append(life); return i
    def active(self, i, t):
        for L in self.lives[i]:
            if L["t0"] <= t <= L["t0"] + L["life"]: return L
        return None
def _drop_maker(n): return no_shadow(sphere(n, 1.0, (0, 0, 0), M_SPLASH, 1))
def _ring_maker(n):
    vs = []; fs = []; S = 40
    for i in range(S):
        a = i / S * math.tau; vs += [(math.cos(a) * 0.92, math.sin(a) * 0.92, 0), (math.cos(a), math.sin(a), 0)]
    for i in range(S):
        j = (i + 1) % S; fs.append((2 * i, 2 * j, 2 * j + 1, 2 * i + 1))
    return no_shadow(mesh_obj(n, vs, fs, M_FOAMRING))
def _dust_maker(n): return no_shadow(sphere(n, 1.0, (0, 0, 0), M_DUST, 2))
def _smoke_maker(n): return no_shadow(sphere(n, 1.0, (0, 0, 0), M_SMOKE, 2))
def _spark_maker(n): return no_shadow(sphere(n, 1.0, (0, 0, 0), M_SPARK, 1))
def _chip_maker(n): return cbox(n, (1.0, 0.35, 0.2), (0, 0, 0), M_CHIP)
DROPS = Pool("Drop", 4, _drop_maker); RINGS = Pool("Ring", 4, _ring_maker); DUSTS = Pool("Dust", 60, _dust_maker)
SMOKES = Pool("Smoke", 24, _smoke_maker); SMOKE_POOLS = [SMOKES]; SPARKS = Pool("Spark", 60, _spark_maker); CHIPS = Pool("Chip", 30, _chip_maker)
CHIP_POOLS = [CHIPS]
M_DUSTC = puff_mat("DustCloud", (214, 186, 156), 1.6)
DUSTC = Pool("DustC", 24, lambda n: no_shadow(sphere(n, 1.0, (0, 0, 0), M_DUSTC, 2)))
def dustcloud(t0, p, v=(0, 0, 0), r=0.8, grow=2.5, life=2.4, alpha=0.75, drift=(0, 0, 0.5)):
    """a big soft dust cloud (collapses, slams): moves with v (slowing), grows, fades"""
    DUSTC.take(dict(t0=t0, life=life, p=Vector(p), v=Vector(v), r=r, g=grow, a=alpha, dr=Vector(drift)))
rngfx = random.Random(5)
GRAV = lambda t: 9.81
def splash(t0, p, size=1.0, n=14, ring=True, up=1.0, floor=None):
    p = Vector(p)
    for k in range(n):
        a = rngfx.uniform(0, math.tau); sp = rngfx.uniform(0.8, 2.6) * size ** 0.5; el = rngfx.uniform(2.2, 4.4) * up * size ** 0.5
        DROPS.take(dict(t0=t0 + rngfx.uniform(0, 0.05), life=1.6, p=p + Vector((math.cos(a), math.sin(a), 0)) * 0.15 * size,
                        v=Vector((math.cos(a) * sp, math.sin(a) * sp, el)), r=rngfx.uniform(0.02, 0.05) * size ** 0.5, floor=floor))
    if ring:
        for j in range(2): RINGS.take(dict(t0=t0 + 0.06 * j, life=1.6, p=p.copy(), R=(0.9 + 0.6 * j) * size))
def dust(t0, p, size=1.0, n=10, up=1.0, life=(0.9, 1.6), rgb=None):
    p = Vector(p)
    for k in range(n):
        a = rngfx.uniform(0, math.tau); sp = rngfx.uniform(0.4, 1.4) * size
        DUSTS.take(dict(t0=t0 + rngfx.uniform(0, 0.08), life=rngfx.uniform(*life), p=p + Vector((math.cos(a), math.sin(a), 0.05)) * 0.3 * size,
                        v=Vector((math.cos(a) * sp, math.sin(a) * sp, rngfx.uniform(0.2, 0.7) * up)), r=rngfx.uniform(0.18, 0.4) * size))
def puff(t0, p, v=(0, 0, 0), r=0.3, grow=2.0, life=1.6, dark=0.0, alpha=0.8, drift=(0, 0, 0.4), pool=None):
    """one smoke puff: starts at p moving with v (slowing), grows r -> r*(1+grow), fades"""
    (pool or SMOKES).take(dict(t0=t0, life=life, p=Vector(p), v=Vector(v), r=r, g=grow, dark=dark, a=alpha, dr=Vector(drift)))
def sparks(t0, p, n=20, speed=3.0, col=(1.0, 0.7, 0.3), life=0.6, r=0.012, up=0.0, drag=1.5, grav=1.0, spread=1.0, dirv=None):
    p = Vector(p)
    for k in range(n):
        d = Vector((rngfx.gauss(0, 1), rngfx.gauss(0, 1), rngfx.gauss(0, 1))).normalized()
        if dirv is not None: d = (Vector(dirv).normalized() + d * spread).normalized()
        v = d * speed * rngfx.uniform(0.5, 1.15) + Vector((0, 0, up))
        SPARKS.take(dict(t0=t0 + rngfx.uniform(0, 0.03), life=life * rngfx.uniform(0.6, 1.2), p=p.copy(), v=v, r=r * rngfx.uniform(0.7, 1.3),
                         c=col, drag=drag, g=grav))
def chips(t0, p, dirv=(0, -1, 0), n=7, floor=None, speed=1.0, size=1.0, pool=None):
    pool = pool or CHIPS
    for k in range(n):
        v = (Vector(dirv) * rngfx.uniform(1.0, 2.2) + Vector((rngfx.uniform(-1, 1), rngfx.uniform(-1, 1), rngfx.uniform(1.0, 2.5)))) * speed
        pool.take(dict(t0=t0, life=1.8, p=Vector(p), v=v, r=rngfx.uniform(0.04, 0.09) * size, spin=Vector([rngfx.uniform(-25, 25) for _ in range(3)]), floor=floor))

FLOOR_FN = None                                       # set by the story: floor height under a point at time t
def floor_at(p, t=0.0):
    return FLOOR_FN(p.x, p.y, t) if FLOOR_FN is not None else terrain_h(p.x, p.y)
@updater
def _particles(t, fr):
    gr = GRAV(t)
    for i, o in enumerate(DROPS.objs):
        L = DROPS.active(i, t)
        if not L: hide(o); continue
        dt = t - L["t0"]; p = L["p"] + L["v"] * dt + Vector((0, 0, -0.5 * gr * dt * dt))
        fl_ = L["floor"] if L.get("floor") is not None else -1.2
        if p.z < fl_ - 0.03 and dt > 0.05: hide(o); continue
        s = L["r"] * (1 - 0.5 * seg(dt, 0.8, 1.6)); o.location = p; o.scale = (s, s, s * 1.25)
    for i, o in enumerate(RINGS.objs):
        L = RINGS.active(i, t)
        if not L: hide(o); continue
        u = (t - L["t0"]) / L["life"]; s = L["R"] * (0.25 + 0.75 * ease_out(u))
        o.location = (L["p"].x, L["p"].y, L["p"].z + 0.02); o.scale = (s, s, 1); o.color = (1, 1, 1, 0.85 * max(1 - u, 0.0) ** 1.5)
    for i, o in enumerate(DUSTS.objs):
        L = DUSTS.active(i, t)
        if not L: hide(o); continue
        u = (t - L["t0"]) / L["life"]; dt = t - L["t0"]
        p = L["p"] + L["v"] * (L["life"] * 0.35 * (1 - math.exp(-dt * 3.0)))
        s = L["r"] * (0.6 + 1.6 * ease_out(u)); o.location = p; o.scale = (s, s, s * 0.8); o.color = (1, 1, 1, 0.75 * max(1 - u, 0.0) ** 1.2)
    C_ = globals().get("CAM"); cl = Vector(C_._spline_eval(t)[0]) if C_ else None
    for i, o, L in [(i, o, P_.active(i, t)) for P_ in SMOKE_POOLS for i, o in enumerate(P_.objs)]:
        if not L: hide(o); continue
        u = (t - L["t0"]) / L["life"]; dt = t - L["t0"]
        p = L["p"] + L["v"] * (0.45 * (1 - math.exp(-dt * 2.2))) + L["dr"] * dt
        s = L["r"] * (1 + L["g"] * ease_out(u)); o.location = p; o.scale = (s, s, s * 0.9); o.rotation_euler = (i * 0.7, i * 1.3, 0)
        nf = 1.0 if cl is None else max(0.15, min(1.0, ((p - cl).length - 0.5 * s) / (0.6 * s + 0.5)))      # thin the puffs right at the lens
        o.color = (L["dark"], 0, 0, nf * L["a"] * smooth(seg(u, 0, 0.06)) * max(1 - u, 0.0) ** 1.4)
    for i, o in enumerate(DUSTC.objs):
        L = DUSTC.active(i, t)
        if not L: hide(o); continue
        u = (t - L["t0"]) / L["life"]; dt = t - L["t0"]
        p = L["p"] + L["v"] * (0.5 * (1 - math.exp(-dt * 2.0))) + L["dr"] * dt
        s = L["r"] * (1 + L["g"] * ease_out(u)); o.location = p; o.scale = (s, s, s * 0.85); o.rotation_euler = (i * 0.7, i * 1.3, 0)
        o.color = (1, 1, 1, L["a"] * smooth(seg(u, 0, 0.08)) * max(1 - u, 0.0) ** 1.3)
    for i, o in enumerate(SPARKS.objs):
        L = SPARKS.active(i, t)
        if not L: hide(o); continue
        dt = t - L["t0"]; u = dt / L["life"]; dr = L["drag"]
        p = L["p"] + L["v"] * ((1 - math.exp(-dt * dr)) / dr) + Vector((0, 0, -0.5 * gr * L["g"] * dt * dt))
        s = L["r"] * (1 - u ** 2); o.location = p; o.scale = (s, s, s)
        b = (1 - u) ** 0.6; c = L["c"]; o.color = (c[0] * b, c[1] * b, c[2] * b, 1.0)
    for P_, i, o in [(P_, i, o) for P_ in CHIP_POOLS for i, o in enumerate(P_.objs)]:
        L = P_.active(i, t)
        if not L: hide(o); continue
        dt = t - L["t0"]; p = L["p"] + L["v"] * dt + Vector((0, 0, -0.5 * gr * dt * dt))
        floor = (L["floor"] if L.get("floor") is not None else floor_at(p, t)) + 0.02
        if p.z < floor: p.z = floor; dt = min(dt, 0.35)
        s = L["r"] * (1 - seg(t - L["t0"], 1.5, 1.8)); o.location = p; o.scale = (s * 2.2, s, s) if o.name.startswith("Chip") else (s, s, s)
        o.rotation_euler = tuple(L["spin"] * dt)

# ---------------------------------------------------------------- people
FOOT = 0.955                                         # pelvis height above the soles
def yaw_to(dx, dy): return math.atan2(dx, -dy)
class Guy:
    def __init__(self, name, avatar=None, **kw):
        self.p = RealPerson(name, avatar, **kw) if avatar else Person(name, **kw); self.name = name
        self.fh = getattr(self.p, "foot_h", FOOT)            # pelvis height above the soles
    def put(self, pos, yaw, scale=1.0, lift=0.0, tilt=(0, 0)):
        self.p.place(Vector(pos) + Vector((0, 0, self.fh * scale + lift)), (tilt[0], tilt[1], yaw), scale)
    def hide(self): self.p.hide()
def pose_cheer(p, t, amp=1.0):
    p.reset(); w = math.sin(t * 12.0)
    p.r("shL", -2.7 * amp + 0.2 * w, 0.35, 0); p.r("shR", -2.7 * amp - 0.2 * w, -0.35, 0)
    p.r("elL", -0.3); p.r("elR", -0.3); p.r("head", -0.25, 0, 0.15 * math.sin(t * 5))
    b = abs(math.sin(t * 6.5)); p.r("knL", 0.4 * (1 - b)); p.r("knR", 0.4 * (1 - b)); p.r("hiL", -0.2 * (1 - b)); p.r("hiR", -0.2 * (1 - b))
    return 0.16 * b * amp

def path_resample(pts, step):
    """smooth (Catmull-Rom) resample of a polyline of Vectors at ~step spacing"""
    P = [Vector(p) for p in pts]; L = [0.0]
    for i in range(1, len(P)): L.append(L[-1] + (P[i] - P[i - 1]).length)
    n = max(2, int(L[-1] / step) + 1); out = []
    for k in range(n):
        s = L[-1] * k / (n - 1); out.append(Vector([crom(L, [p[c] for p in P], s) for c in range(len(P[0]))]))
    return out


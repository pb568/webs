def fwd(yaw): return Vector((math.sin(yaw), -math.cos(yaw), 0.0))
def arms(x, y, el, zs=0.0): return dict(shL=(x, y, -zs), shR=(x, -y, zs), elL=(el, 0.0, 0.0), elR=(el, 0.0, 0.0))
def armL(x, y, z, el, ez=0.0): return dict(shL=(x, y, z), elL=(el, 0.0, ez))
def armR(x, y, z, el, ez=0.0): return dict(shR=(x, y, z), elR=(el, 0.0, ez))
def legs(hl, kl, hr, kr, al=0.0, ar=0.0): return dict(hiL=(hl, 0, 0), knL=(kl, 0, 0), hiR=(hr, 0, 0), knR=(kr, 0, 0), anL=(al, 0, 0), anR=(ar, 0, 0))
def body(sp, hd, ch=0.0, twist=0.0, turn=0.0): return dict(spine=(sp, 0, twist), chest=(ch, 0, 0), head=(hd, 0, turn))
def mod(d, **kw): e = dict(d); e.update(kw); return e
STAND = legs(-0.05, 0.08, -0.05, 0.08)
HIPS = {**armL(0.2, 0.7, 0.0, -1.6, 0.4), **armR(0.2, -0.7, 0.0, -1.6, -0.4)}
class Perf:
    """a keyframed performance: keys = [(t, joints, (x, y), yaw, lift)], every channel a smooth spline"""
    def __init__(self, keys):
        keys = sorted(keys, key=lambda k: k[0]); self.T = [k[0] for k in keys]; self.K = keys
        _d = [self.T[i] for i in range(1, len(self.T)) if self.T[i] - self.T[i-1] < 1e-6]
        if _d: print('PERF DUPLICATE KEYS', _d)
        self.jn = sorted(set(n for k in keys for n in k[1]))
        last = {}; self.J = {n: [] for n in self.jn}
        for k in keys:
            for n in self.jn:
                v = k[1].get(n, last.get(n, (0.0, 0.0, 0.0))); last[n] = v; self.J[n].append(v)
        yw = [k[3] for k in keys]
        for i in range(1, len(yw)):
            while yw[i] - yw[i - 1] > math.pi: yw[i] -= math.tau
            while yw[i] - yw[i - 1] < -math.pi: yw[i] += math.tau
        self.X = [k[2][0] for k in keys]; self.Y = [k[2][1] for k in keys]; self.YW = yw; self.L = [k[4] for k in keys]
    def __call__(self, t):
        J = {n: tuple(crom(self.T, [v[c] for v in self.J[n]], t) for c in range(3)) for n in self.jn}
        return J, Vector((crom(self.T, self.X, t), crom(self.T, self.Y, t), 0.0)), crom(self.T, self.YW, t), crom(self.T, self.L, t)
def apply_j(q, J):
    q.reset()
    for n, v in J.items(): q.r(n, *v)
def blend_fn(J, fn, w):
    def f(q):
        if w >= 0.999: fn(q); return
        apply_j(q, J)
        if w <= 0.001: return
        base = {n: tuple(e.rotation_euler) for n, e in q.j.items()}; fn(q)
        for n, e in q.j.items():
            a = base[n]; b = tuple(e.rotation_euler); e.rotation_euler = tuple(a[c] + (b[c] - a[c]) * w for c in range(3))
    return f
def blend_J(Ja, Jb, w):
    keys = set(Ja) | set(Jb); out = {}
    for n in keys:
        a = Ja.get(n, (0.0, 0.0, 0.0)); b = Jb.get(n, (0.0, 0.0, 0.0)); out[n] = tuple(a[c] + (b[c] - a[c]) * w for c in range(3))
    return out
def qy(yaw): return Euler((0.0, 0.0, yaw)).to_quaternion()
def ST(pos, q, fn, lift=0.0, sc=1.0): return (Vector(pos), q, fn, lift, sc)
def mix_state(a, b, w):
    if a is None or w >= 0.999: return b
    if b is None: return a
    pa, qa, fa, la, sa = a; pb, qb, fb, lb, sb = b
    def f(q):
        fa(q); A = {n: tuple(e.rotation_euler) for n, e in q.j.items()}; fb(q)
        for n, e in q.j.items():
            v = tuple(e.rotation_euler); e.rotation_euler = tuple(A[n][c] + (v[c] - A[n][c]) * w for c in range(3))
    return (pa.lerp(pb, w), qa.slerp(qb, w), f, la + (lb - la) * w, sa + (sb - sa) * w)
def seq(segs, t, fade=0.24):
    for idx, sg in enumerate(segs):
        if sg[0] <= t < sg[1]: break
    else: return None
    s_ = sg[2](t); fd = sg[3] if len(sg) > 3 else fade
    if s_ is None: return None
    if idx > 0 and fd > 0 and t < sg[0] + fd and abs(segs[idx - 1][1] - sg[0]) < 1e-6:
        s_ = mix_state(segs[idx - 1][2](t), s_, smooth((t - sg[0]) / fd))
    return s_
def perf_state(P, frame, floor):
    def f(t):
        J, xy, yaw, lift = P(t); M = frame(t)
        return ST(M @ Vector((xy.x, xy.y, floor(t, xy.x, xy.y))), M.to_quaternion() @ qy(yaw), lambda q, J=J: apply_j(q, J), lift)
    return f
def place(g, s_):
    pos, q, fn, lift, sc = s_; fn(g.p); up = q @ Vector((0, 0, 1))
    g.p.place(pos + up * (g.fh * sc + lift * sc), q.to_euler(), sc)
YX, YNX, YY, YNY = math.pi / 2, -math.pi / 2, math.pi, 0.0          # yaws: facing +x, -x, +y, -y
WORLD = lambda t: Matrix.Identity(4)
def yaw_of(dx, dy): return math.atan2(dx, -dy)
def q_axes(zw, fw):
    """orientation with the body's up (local z) along zw and its front (local -y) along fw"""
    z = Vector(zw).normalized(); f = Vector(fw).normalized(); y = -f; x = y.cross(z).normalized(); y = z.cross(x)
    return Matrix((x, y, z)).transposed().to_quaternion()

def armsof(P): return {k: v for k, v in P.items() if k[:2] in ('sh', 'el')}
RUNP = lambda ph: {**armL(-0.45 * math.sin(ph), 0.15, 0.0, -1.3), **armR(0.45 * math.sin(ph), -0.15, 0.0, -1.3),
                   **legs(-0.62 * math.sin(ph) - 0.25, 0.5 + 0.45 * max(0, math.sin(ph + 1.4)), 0.62 * math.sin(ph) - 0.25, 0.5 + 0.45 * max(0, -math.sin(ph + 1.4)), 0.1, 0.1), **body(0.3, -0.1)}
def run_keys(t0, t1, p0, p1, yaw, n=None):
    """keys for a dash from p0 to p1 (start/end keys not included); a steady running cadence, whatever the length"""
    dur = t1 - t0; n = max(3, int(round(dur / 0.08))); out = []
    for k in range(1, n):
        u = k / n; tt = t0 + dur * u; ph = math.tau * 1.7 * (tt - t0) + math.pi / 2; p = Vector(p0).lerp(Vector(p1), smooth(u))
        out.append((tt, RUNP(ph), (p.x, p.y), yaw, 0.03 * abs(math.sin(ph))))
    return out

# ---------------------------------------------------------------- poses (o = outward swing of the arm: shL y < 0 / shR y > 0 are outward)
def pa(xl, ol, el, xr, or_, er, zl=0.0, zr=0.0):
    """arms by forward raise x and OUTWARD swing o. The shoulder Euler is XYZ, so the sideways sign flips once the arm is above horizontal:
    below it shL y > 0 / shR y < 0 swing outward, above it shL y < 0 / shR y > 0 do."""
    sl = 1.0 if xl > -1.57 else -1.0; sr = 1.0 if xr > -1.57 else -1.0
    return dict(shL=(xl, sl * ol, zl), elL=(el, 0.0, 0.0), shR=(xr, -sr * or_, zr), elR=(er, 0.0, 0.0))
def leg_drop(J, L=0.45):
    """how far the pelvis drops when the knees bend (so crouches keep the feet on the floor); L = thigh (= shin) length"""
    def d(hi, kn): return 2 * L - (L * math.cos(hi) + L * math.cos(hi + kn))
    return min(d(J.get("hiL", (0, 0, 0))[0], J.get("knL", (0, 0, 0))[0]), d(J.get("hiR", (0, 0, 0))[0], J.get("knR", (0, 0, 0))[0]))
IDLE = {**pa(0.05, 0.12, -0.25, 0.05, 0.12, -0.25), **STAND, **body(0.0, 0.0)}
GRIP = {**pa(-1.5, -0.05, -0.25, -1.5, -0.05, -0.25), **legs(-0.25, 0.22, 0.12, 0.12), **body(0.14, -0.05)}
GRIP2 = {**pa(-1.6, -0.05, -0.45, -1.6, -0.05, -0.45), **legs(-0.25, 0.25, 0.12, 0.15), **body(0.24, 0.05)}
STARTLE2 = {**pa(-1.55, 0.3, -1.35, -1.55, 0.3, -1.35), **legs(-0.45, 0.6, 0.18, 0.22, 0.2, 0.0), **body(-0.25, -0.2)}
HEADHANDS = {**arms(-2.25, 0.8, -2.3), **legs(-0.3, 0.35, -0.1, 0.2, 0.1, 0.0), **body(0.12, 0.25)}
COWER = {**arms(-2.6, 0.5, -1.9), **legs(-1.0, 1.5, -1.0, 1.5, 0.4, 0.4), **body(0.75, 0.4)}
LANDC = {**pa(-0.9, 0.55, -0.5, -0.9, 0.55, -0.5), **legs(-0.85, 1.05, -0.6, 0.85, 0.3, 0.3), **body(0.38, 0.1)}
HANDSKNEES = {**armL(-0.35, 0.25, 0.0, -0.9), **armR(-0.35, -0.25, 0.0, -0.9), **legs(-0.95, 1.2, -0.85, 1.1, 0.35, 0.3), **body(0.7, 0.55)}
LOOKUPC = {**pa(-0.5, 0.45, -0.6, -0.5, 0.45, -0.6), **legs(-0.95, 1.25, -0.85, 1.15, 0.35, 0.3), **body(0.35, -0.75)}
AMAZED2 = {**pa(-0.55, 0.55, -0.45, -0.55, 0.55, -0.45), **STAND, **body(-0.1, -0.25)}
POINTD = {**pa(-1.45, 0.05, -0.08, 0.05, 0.15, -0.3), **STAND, **body(-0.05, -0.12)}
SHADE = {**pa(0.1, 0.15, -0.3, -2.2, -0.15, -2.15), **legs(-0.2, 0.18, 0.12, 0.1), **body(-0.12, -0.35)}
LOOKUPA = {**pa(-2.4, 0.42, -0.45, -2.4, 0.42, -0.45), **legs(-0.1, 0.15, 0.25, 0.2), **body(-0.28, -0.65)}
COUGH1 = {**pa(-0.25, 0.1, -0.6, -1.35, -0.25, -2.25), **legs(-0.35, 0.4, -0.15, 0.25), **body(0.5, 0.25)}
COUGH2 = {**pa(-0.2, 0.1, -0.5, -1.25, -0.25, -2.3), **legs(-0.3, 0.35, -0.15, 0.22), **body(0.72, 0.4)}
REACHD = {**pa(-1.0, 0.05, -0.15, -1.0, 0.05, -0.15), **legs(-0.55, 0.75, -0.35, 0.5, 0.2, 0.1), **body(0.95, 0.2)}
CARRY = {**pa(-1.0, -0.22, -1.35, -1.0, -0.22, -1.35), **STAND, **body(0.02, 0.1)}
DUNK = {**pa(-0.75, -0.05, -0.25, -0.75, -0.05, -0.25), **legs(-1.0, 1.35, -0.8, 1.15, 0.35, 0.3), **body(0.85, 0.3)}
STUFF = {**pa(-1.62, -0.12, -0.35, -1.62, -0.12, -0.35), **legs(-0.35, 0.3, 0.2, 0.15), **body(0.18, 0.05)}
STUFF2 = {**pa(-1.55, -0.12, -0.75, -1.55, -0.12, -0.75), **legs(-0.35, 0.3, 0.2, 0.15), **body(0.1, 0.0)}
PROUD = {**armL(0.2, 0.7, 0.0, -1.6, 0.4), **armR(0.2, -0.7, 0.0, -1.6, -0.4), **STAND, **body(-0.12, -0.12)}
BREATHE = {**pa(-0.35, 0.45, -0.25, -0.35, 0.45, -0.25), **STAND, **body(-0.18, -0.35, -0.12)}
JOY = {**armL(-2.7, -0.4, 0.0, -0.3), **armR(-2.7, 0.4, 0.0, -0.3), **legs(-0.1, 0.1, 0.25, 0.15, 0.0, 0.1), **body(-0.18, -0.2)}
JOY2 = {**armL(-2.55, -0.55, 0.0, -0.5), **armR(-2.55, 0.55, 0.0, -0.5), **legs(-0.3, 0.45, -0.25, 0.4, 0.15, 0.15), **body(-0.1, -0.25)}
WALKP = lambda ph, A=0.35: {**pa(0.3 * math.sin(ph), 0.1, -0.35, -0.3 * math.sin(ph), 0.1, -0.35),
                            **legs(-A * math.sin(ph), 0.12 + 0.45 * max(0, math.sin(ph + 1.2)), A * math.sin(ph), 0.12 + 0.45 * max(0, -math.sin(ph + 1.2)), 0.1 * math.sin(ph), -0.1 * math.sin(ph)),
                            **body(0.06, 0.0)}
def walk_keys(t0, t1, p0, p1, y0, y1, up=None):
    """little steps from p0 to p1 (start/end keys not included), turning from yaw y0 to y1; arms from `up` if given"""
    dur = t1 - t0; n = max(2, int(round(dur / 0.16))); out = []
    for k in range(1, n):
        u = k / n; tt = t0 + dur * u; ph = math.pi * k; p = Vector(p0).lerp(Vector(p1), smooth(u)); J = WALKP(ph)
        if up: J.update({kk: v for kk, v in up.items() if kk[:2] in ("sh", "el")})
        out.append((tt, J, (p.x, p.y), y0 + (y1 - y0) * smooth(u), 0.02))
    return out
def shake_keys(t0, t1, A, B, p, yaw, dt=0.14):
    out = []; tt = t0; k = 0
    while tt < t1: out.append((tt, A if k % 2 == 0 else B, p, yaw, 0.0)); tt += dt; k += 1
    return out
YB, YF = math.pi, 0.0                                           # facing the back wall / the front (camera)
THROAT = {**pa(-1.25, -0.45, -2.35, -1.25, -0.45, -2.35), **legs(-0.2, 0.25, 0.1, 0.15), **body(0.3, 0.15)}
PANT1 = {**pa(-0.6, 0.3, -0.5, -0.6, 0.3, -0.5), **legs(-0.45, 0.6, -0.4, 0.55, 0.15, 0.15), **body(0.75, -0.35, 0.05)}
PANT2 = {**pa(-0.5, 0.32, -0.45, -0.5, 0.32, -0.45), **legs(-0.42, 0.55, -0.38, 0.5, 0.15, 0.15), **body(0.6, -0.5, -0.1)}
WIPE = {**pa(0.05, 0.12, -0.25, -2.45, -0.25, -2.1), **legs(-0.2, 0.25, 0.1, 0.15), **body(0.25, 0.2)}
KNEELG = {**pa(-0.5, 0.35, -0.6, -1.2, -0.4, -2.3), **legs(-0.2, 1.6, -0.15, 1.65, 0.6, 0.6), **body(0.45, -0.1)}
BIGBREATH = {**pa(-0.9, 1.1, -0.2, -0.9, 1.1, -0.2), **STAND, **body(-0.3, -0.5, -0.2)}
CROUCH = {**pa(-0.6, 0.3, -0.9, -0.6, 0.3, -0.9), **legs(-1.0, 1.4, -1.0, 1.4, 0.4, 0.4), **body(0.5, 0.1)}
FALL1 = {**pa(-2.8, 0.6, -0.4, -2.5, 0.5, -0.7), **legs(-0.7, 1.0, -0.15, 0.45), **body(-0.2, -0.35)}
FALL2 = {**pa(-2.5, 0.5, -0.7, -2.8, 0.6, -0.4), **legs(-0.15, 0.45, -0.7, 1.0), **body(-0.25, -0.3)}
SITG = {**pa(-0.3, 0.5, -0.3, -0.3, 0.5, -0.3), **legs(-1.45, 0.25, -1.4, 0.35, -0.2, -0.2), **body(0.25, 0.1)}
SITB = {**pa(-0.5, 0.15, -1.2, -0.5, 0.15, -1.2), **legs(-1.55, 1.55, -1.55, 1.55, 0.0, 0.0), **body(0.1, 0.05)}
PUSHW = {**pa(-0.15, 1.45, -0.35, -0.15, 1.45, -0.35), **legs(-0.4, 0.6, -0.4, 0.6, 0.2, 0.2), **body(0.1, -0.1)}
PUSHW2 = {**pa(-0.2, 1.35, -0.75, -0.2, 1.35, -0.75), **legs(-0.55, 0.8, -0.5, 0.75, 0.25, 0.25), **body(0.2, 0.15)}
SQUEEZE = {**pa(-0.35, -0.05, -2.3, -0.35, -0.05, -2.3), **legs(-0.1, 0.15, -0.1, 0.15), **body(0.15, 0.4, 0.0, 0.0, 0.0)}
HOLDLAMP = {**pa(0.05, 0.15, -0.25, -1.05, 0.25, -0.6), **STAND, **body(-0.05, -0.1)}
FUMBLE = {**pa(-1.1, 0.35, -0.2, -1.35, 0.3, -0.1), **legs(-0.5, 0.7, -0.3, 0.45, 0.2, 0.1), **body(0.75, 0.6)}
THUMB = {**pa(-0.4, 0.35, -0.5, -1.55, 0.1, -1.6), **legs(-0.2, 1.6, -0.15, 1.65, 0.6, 0.6), **body(0.15, -0.15)}
SWINGUP = {**pa(-2.95, 0.12, -1.25, -2.95, 0.12, -1.25), **legs(-0.35, 0.3, 0.25, 0.2), **body(-0.28, -0.2)}
SWINGDN = {**pa(-1.15, 0.05, -0.1, -1.15, 0.05, -0.1), **legs(-0.6, 0.85, 0.1, 0.3, 0.2, 0.0), **body(0.9, 0.55)}
WAVE1 = {**pa(0.05, 0.12, -0.25, -2.6, 0.55, -0.55), **STAND, **body(-0.08, -0.15)}
WAVE2 = {**pa(0.05, 0.12, -0.25, -2.6, 0.15, -1.25), **STAND, **body(-0.08, -0.15)}
TIPCRATE = {**pa(-2.1, 0.05, -0.35, -2.1, 0.05, -0.35), **legs(-0.3, 0.3, 0.1, 0.15), **body(0.15, 0.05)}
CRAWL1 = {**armL(-0.25, 0.25, 0.0, -0.9), **armR(-0.55, -0.25, 0.0, -0.6), **legs(-1.1, 1.35, -0.75, 1.0, 0.35, 0.3), **body(0.75, 0.45)}
CRAWL2 = {**armL(-0.55, 0.25, 0.0, -0.6), **armR(-0.25, -0.25, 0.0, -0.9), **legs(-0.75, 1.0, -1.1, 1.35, 0.3, 0.35), **body(0.75, 0.45)}
POINTUP = {**pa(0.05, 0.12, -0.25, -2.75, 0.1, -0.1), **STAND, **body(-0.2, -0.55)}
BALANCE = {**pa(-0.3, 1.25, -0.3, -0.3, 1.25, -0.3), **legs(-0.2, 0.3, -0.1, 0.2), **body(0.15, 0.25)}
# ---------------------------------------------------------------- helpers: keys along a 3D path (stairs), with a steady stride
def path_keys(t0, t1, pts, run=False, ease=True, up=None, stride=None, n_min=3):
    P = [Vector(p) for p in pts]; S = [0.0]
    for i in range(1, len(P)): S.append(S[-1] + (P[i] - P[i - 1]).length)
    dur = t1 - t0; step = 0.08 if run else 0.16; n = max(n_min, int(round(dur / step))); out = []
    for k in range(1, n):
        u = k / n; tt = t0 + dur * u; s = S[-1] * (smooth(u) if ease else u)
        i = max(0, min(len(S) - 2, next((j for j in range(len(S) - 1) if S[j + 1] >= s), len(S) - 2)))
        w = (s - S[i]) / max(S[i + 1] - S[i], 1e-6); p = P[i].lerp(P[i + 1], w); d = P[i + 1] - P[i]
        yaw = math.atan2(d.x, -d.y)
        if run: ph = math.tau * 1.7 * (tt - t0) + math.pi / 2; J = RUNP(ph); bob = 0.03 * abs(math.sin(ph))
        else: ph = math.pi * k; J = WALKP(ph); bob = 0.02
        if up: J.update({kk: v for kk, v in up.items() if kk[:2] in ("sh", "el")})
        out.append((tt, J, (p.x, p.y), yaw, p.z + bob))
    return out
def perf2(P, frame=None, floor=0.0, L=0.45):
    """state from a Perf in a frame (a Matrix-valued function of t, or None = world); the knees' drop is taken off the lift"""
    def f(t):
        J, xy, yaw, lift = P(t); M = frame(t) if frame else Matrix.Identity(4)
        return ST(M @ Vector((xy.x, xy.y, floor)), M.to_quaternion() @ qy(yaw), lambda q, J=J: apply_j(q, J), lift - leg_drop(J, L))
    return f
def mw(o):
    def f(t): return o.matrix_world.copy()
    return f


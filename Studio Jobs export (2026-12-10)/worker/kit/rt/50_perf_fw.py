# ================================================================== performances (keys: K(t, joints, x, y, yaw, floor z); PF(keys, guy) = perf2(Perf); Free / FreeF for lying, diving, riding inside)
import bisect
def K(t, J, x, y, yaw, z=0.0): return (t, J, (x, y), yaw, z)
def PF(keys, g): return perf2(Perf(keys), None, 0.0, g.leg)
def ytw(p, q): return yaw_to(q[0] - p[0], q[1] - p[1])
def V(*a): return Vector(a)
def vk(keys):
    """a smooth world path from (t, (x, y, z)) keys"""
    T = [k[0] for k in keys]; P = [Vector(k[1]) for k in keys]
    return lambda t: Vector([crom(T, [p[c] for p in P], t) for c in range(3)])
def gk2(g, t0, t1, pts, gait="walk", rate=None, step=None, ease=0.3, pose=None, up=None, zf=None, back=False):
    """walk / run keys along a polyline (no start/end keys); zf(x, y) = floor height; back = walking backwards"""
    P = [Vector((p[0], p[1], 0.0)) for p in pts]; S = [0.0]
    for i in range(1, len(P)): S.append(S[-1] + (P[i] - P[i - 1]).length)
    dur = t1 - t0; st = step or {"walk": 0.17, "run": 0.09, "tip": 0.2}[gait]
    if gait == "walk": st = min(max(0.58 / max(S[-1] / dur, 1e-3), 0.2), 0.5)      # stride matched to the speed: the feet don't skate
    n = max(2, int(round(dur / st))); out = []
    for k in range(1, n):
        u = k / n; tt = t0 + dur * u; s_ = S[-1] * ((1 - ease) * u + ease * smooth(u))
        i = max(0, min(len(S) - 2, next((j for j in range(len(S) - 1) if S[j + 1] >= s_), len(S) - 2)))
        w = (s_ - S[i]) / max(S[i + 1] - S[i], 1e-6); p = P[i].lerp(P[i + 1], w); d = P[i + 1] - P[i]
        yw = math.atan2(d.x, -d.y) + (math.pi if back else 0.0)
        if pose: J = pose(k)
        elif gait == "walk": J = WALKP(math.pi * k)
        else: J = RUNP(math.tau * (rate or 2.6) * (tt - t0) + math.pi / 2)
        if up: J = {**J, **{kk: v for kk, v in up.items() if kk[:2] in ("sh", "el") or kk in ("head", "spine", "chest")}}
        z0 = zf(p.x, p.y) if zf else 0.0
        out.append(K(tt, J, p.x, p.y, yw, z0 + (0.025 if gait == "run" else 0.012)))
        FOOTSTEPS.append((tt, g.name, gait, p.x))
    return out
FOOTSTEPS = []
def FREEK(g, t, x, y, z, yaw, pitch, spin, J): return (t, (x, y, z), yaw, pitch, spin, J)
class Free:
    """a body anywhere: keys (t, pelvis (x, y, z), yaw, pitch, spin, J); frame(t) -> Matrix puts the keys in a moving frame (the suitcase)"""
    def __init__(self, g, keys, frame=None):
        self.g = g; self.frame = frame; keys = sorted(keys, key=lambda k: k[0]); self.T = [k[0] for k in keys]
        self.P = [Vector(k[1]) for k in keys]; self.A = [(k[2], k[3], k[4]) for k in keys]
        self.jn = sorted(set(n for k in keys for n in k[5])); last = {}; self.J = {n: [] for n in self.jn}
        for k in keys:
            for n in self.jn:
                v = k[5].get(n, last.get(n, (0.0, 0.0, 0.0))); last[n] = v; self.J[n].append(v)
    def __call__(self, t):
        T = self.T; p = Vector([crom(T, [P[c] for P in self.P], t) for c in range(3)])
        yw, pt, sp = (crom(T, [a[c] for a in self.A], t) for c in range(3))
        J = {n: tuple(crom(T, [v[c] for v in self.J[n]], t) for c in range(3)) for n in self.jn}
        q = qy(yw) @ Euler((pt, 0.0, 0.0)).to_quaternion() @ Euler((0.0, 0.0, sp)).to_quaternion()
        if self.frame is not None:
            M = self.frame(t); loc, rot, scl = M.decompose(); p = M @ p; q = rot @ q
        up = q @ Vector((0, 0, 1)); return ST(p - up * self.g.fh, q, lambda qq, J=J: apply_j(qq, J), 0.0)
STAND = legs(-0.05, 0.08, -0.05, 0.08)
RUNP = lambda ph: {**armL(-0.45 * math.sin(ph), 0.15, 0.0, -1.3), **armR(0.45 * math.sin(ph), -0.15, 0.0, -1.3),
                   **legs(-0.62 * math.sin(ph) - 0.25, 0.5 + 0.45 * max(0, math.sin(ph + 1.4)), 0.62 * math.sin(ph) - 0.25, 0.5 + 0.45 * max(0, -math.sin(ph + 1.4)), 0.1, 0.1), **sb(0.3, -0.1)}
def zf_out(x, y): return floor_z(x, y)


def busy(t0, t1, poses, x, y, yaws, dt=0.65, jit=0.05):
    """never parked: cycle through pose variants (and yaws) every dt, with a little weight shift"""
    out = []; n = max(1, int(round((t1 - t0) / dt)))
    for k in range(n + 1):
        tt = t0 + (t1 - t0) * k / n; J = poses[k % len(poses)]; yw = yaws[k % len(yaws)]
        out.append(K(tt, J, x + jit * math.sin(k * 2.1), y + jit * math.cos(k * 1.7), yw))
    return out

# ================================================================== poses (generic, from the closet episode)
SITBED = {**pa(-0.45, 0.25, -0.9, -0.45, 0.25, -0.9), **legs(-1.55, 1.55, -1.5, 1.5, 0.0, 0.0), **sb(0.12, 0.05)}
FLOORSIT = {**pa(-0.7, 0.35, -0.6, -0.7, 0.35, -0.6), **legs(-2.2, 2.6, -2.1, 2.45, 0.3, 0.3), **sb(0.25, 0.0)}      # on the floor cushion, knees up
LEANDOOR = {**pa(-0.55, -0.2, -1.9, -0.55, -0.2, -1.9, 1.4, -1.4), **legs(-0.05, 0.08, 0.25, 0.3), **sb(-0.18, -0.05, 0.0, 0.0, 0.0, 0.12)}  # arms crossed, leaning back
TEXT = {**pa(-1.25, -0.28, -1.95, -1.25, -0.28, -1.95), **STAND, **sb(0.18, 0.5)}                   # phone in both hands, looking down
TEXTSIT = {**pa(-1.25, -0.28, -1.95, -1.25, -0.28, -1.95), **legs(-1.55, 1.55, -1.5, 1.5, 0.0, 0.0), **sb(0.2, 0.5)}
FACEPALM = {**armL(-2.1, -0.35, 0.0, -2.35), **armR(0.05, -0.15, 0.0, -0.3), **STAND, **sb(0.25, 0.35, 0.0, 0.0, 0.0, 0.2)}
HANDSMOUTH = {**pa(-1.6, -0.35, -2.4, -1.6, -0.35, -2.4), **legs(-0.1, 0.12, 0.05, 0.1), **sb(0.1, 0.15)}
WAVEIN = {**pa(-1.4, 0.4, -0.5, -0.9, 0.5, -1.6), **legs(-0.25, 0.3, 0.1, 0.12), **sb(0.15, -0.1, 0.0, 0.3)}         # "get in!"
COATARM = {**armR(-0.85, 0.15, 0.0, -1.65), **armL(0.05, -0.15, 0.0, -0.25), **STAND, **sb(0.0, -0.05)}       # coat over his left forearm
HANGUP = {**armR(-2.15, -0.15, 0.0, -0.35), **armL(0.05, -0.15, 0.0, -0.25), **legs(-0.15, 0.15, 0.1, 0.12), **sb(0.05, -0.2)}   # coat raised to the rail   # hanger raised to the rail
PEER = {**pa(-0.35, 0.25, -0.5, -0.35, 0.25, -0.5), **legs(-0.35, 0.45, -0.2, 0.3, 0.15, 0.1), **sb(0.55, -0.15)}   # leaning in, squinting
PEER2 = {**pa(-1.4, 0.2, -0.3, -0.35, 0.25, -0.5), **legs(-0.35, 0.45, -0.2, 0.3, 0.15, 0.1), **sb(0.7, -0.2, 0.0, 0.3)}  # parting the hangers
FLATWALL = {**pa(0.15, 0.55, -0.1, 0.15, 0.55, -0.1), **legs(-0.02, 0.04, -0.02, 0.04), **sb(-0.12, -0.25, 0.0, 0.0)}   # pressed flat to the wall, frozen
SAWP = {**pa(-1.5, 0.05, -0.4, -0.9, 0.35, -0.9), **legs(-0.35, 0.45, 0.05, 0.12, 0.1, 0.0), **sb(0.2, 0.05)}
DRILLP = {**pa(-1.45, 0.05, -0.5, -1.2, -0.15, -0.9), **legs(-0.2, 0.25, 0.05, 0.12), **sb(0.12, -0.05)}
PUSHP = {**pa(-1.55, 0.05, -0.15, -1.55, -0.05, -0.15), **legs(-0.55, 0.7, 0.15, 0.2, 0.25, 0.0), **sb(0.3, 0.0)}
PANT = {**pa(-0.6, 0.35, -0.55, -0.6, 0.35, -0.55), **legs(-2.2, 2.6, -2.1, 2.45, 0.3, 0.3), **sb(0.15, -0.35)}
WIPESIT = {**pa(0.05, 0.3, -0.3, -2.4, -0.25, -2.1), **legs(-2.2, 2.6, -2.1, 2.45, 0.3, 0.3), **sb(0.2, 0.15)}
FANSHIRT = {**pa(-1.1, -0.35, -2.1, -1.1, -0.35, -2.1), **legs(-2.2, 2.6, -2.1, 2.45, 0.3, 0.3), **sb(-0.05, -0.3)}   # flapping his collar
BLISS = {**pa(-0.3, 0.9, -0.3, -0.3, 0.9, -0.3), **legs(-2.2, 2.6, -2.1, 2.45, 0.3, 0.3), **sb(-0.25, -0.45)}
PHONESIT = {**pa(-1.15, -0.25, -1.9, -0.6, 0.3, -0.6), **legs(-2.2, 2.6, -2.1, 2.45, 0.3, 0.3), **sb(0.25, 0.45)}
THUMBUP = {**pa(-1.15, -0.25, -1.9, -1.4, 0.3, -1.5), **legs(-2.2, 2.6, -2.1, 2.45, 0.3, 0.3), **sb(0.05, -0.1)}
LISTEN = {**pa(-0.6, 0.35, -1.6, 0.0, 0.2, -0.3), **legs(-0.5, 1.0, -0.45, 0.95, 0.35, 0.35), **sb(0.35, 0.1, 0.0, 0.0, 0.0, 0.45)}   # crouched, ear to the door
SQUAT = {**pa(-0.9, 0.3, -1.0, -0.9, 0.3, -1.0), **legs(-1.95, 2.35, -1.9, 2.3, 0.55, 0.55), **sb(0.45, 0.25)}
ROLLRUG = {**pa(-1.2, 0.2, -0.3, -1.2, 0.2, -0.3), **legs(-1.7, 2.2, -1.5, 2.0, 0.55, 0.5), **sb(0.8, 0.25)}
STARE = {**pa(0.0, 0.18, -0.3, 0.0, 0.18, -0.3), **legs(-0.05, 0.08, -0.05, 0.08), **sb(0.1, 0.25, 0.0, 0.0, 0.0, 0.25)}
SCRATCH = {**armL(-2.5, 0.4, 0.0, -2.1), **armR(0.1, -0.2, 0.0, -0.3), **STAND, **sb(0.05, 0.15, 0.0, 0.0, 0.0, 0.3)}
SMUG = {**pa(-0.55, -0.2, -1.9, -0.55, -0.2, -1.9, 1.4, -1.4), **STAND, **sb(-0.1, -0.12, 0.0, 0.0, 0.0, -0.15)}     # arms crossed, smug
HAUL = {**armL(-1.6, 0.1, 0.0, -0.4), **armR(0.05, 0.15, 0.0, -0.3), **STAND, **sb(-0.05, -0.1)}
DANGLE = {**pa(-0.3, 0.4, -0.4, -0.3, 0.4, -0.4), **legs(-0.2, 0.3, 0.1, 0.2, 0.4, 0.4), **sb(-0.05, 0.25)}
SULK = {**pa(-0.55, 0.2, -1.2, -0.55, 0.2, -1.2), **legs(-1.55, 1.55, -1.5, 1.5, 0.0, 0.0), **sb(0.35, 0.45)}        # on her bed, ashamed
POINTAT = {**pa(-1.55, 0.25, -0.05, 0.05, 0.15, -0.3), **STAND, **sb(-0.05, -0.05, 0.0, 0.25)}
YNY_ = YNY
def kpose(base, **over): return {**base, **sb(*over["sb"])} if "sb" in over else dict(base)

SAWHI = {**pa(-2.55, 0.1, -0.5, -0.9, 0.35, -0.9), **legs(-0.1, 0.15, 0.05, 0.1), **sb(-0.1, -0.35)}
SAWLO = {**pa(-1.3, 0.05, -0.3, -0.7, 0.35, -0.9), **legs(-1.3, 1.9, -1.2, 1.8, 0.5, 0.5), **sb(0.55, 0.1)}
REACHUP = {**pa(-2.75, 0.15, -0.3, -2.75, 0.15, -0.3), **legs(-0.05, 0.08, -0.05, 0.08, -0.25, -0.25), **sb(-0.1, -0.45)}
def along(pts, d):
    """the point d metres along a polyline (negative = before its start, clamped)"""
    P = [Vector((p[0], p[1])) for p in pts]; acc = 0.0
    for a, b in zip(P[:-1], P[1:]):
        L = (b - a).length
        if acc + L >= d: return tuple(a.lerp(b, max(0.0, d - acc) / max(L, 1e-6)))
        acc += L
    return tuple(P[-1])
def plen(pts): return sum((Vector(b) - Vector(a)).length for a, b in zip(pts[:-1], pts[1:]))
def trim(pts, d0, d1):
    """the stretch of a polyline from d0 to d1 metres along it"""
    out = [along(pts, d0)]; acc = 0.0
    for a, b in zip(pts[:-1], pts[1:]):
        acc += (Vector(b) - Vector(a)).length
        if d0 < acc < d1: out.append(tuple(b))
    return out + [along(pts, d1)]
FLOOR_LEGS = legs(-2.2, 2.6, -2.1, 2.45, 0.3, 0.3)
def onc(J): return {**J, **FLOOR_LEGS}                                    # the same arms/body, sitting on the cushion

LISTEN2 = {**pa(-0.6, 0.35, -1.6, -0.2, 0.5, -1.2), **legs(-0.5, 1.0, -0.45, 0.95, 0.35, 0.35), **sb(0.25, 0.1, 0.0, -0.25, -0.25, -0.35)}   # facing us, right ear to the door

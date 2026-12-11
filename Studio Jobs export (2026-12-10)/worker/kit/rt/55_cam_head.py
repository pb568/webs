# ================================================================== camera: one continuous move, never still, never cut
class RigCam(Cam):
    def __init__(self, keys, **kw):
        self.ok = sorted(keys, key=lambda k: k[1])
        super().__init__([(k[1], (0, 0, 10), (0, 1, 10), k[-1], 12.0) for k in self.ok], spline=True, **kw)
class PathCam(RigCam):
    def _pt(self, k, t):
        tv = lambda v: Vector(v(t)) if callable(v) else Vector(v)
        c = tv(k[2]); d = tv(k[3]) - c
        return c, c + d.normalized() * 20.0, k[-1]
    def _spline_eval(self, t):
        K = self.ok; T = [k[1] for k in K]
        lo = max(0, max([i for i in range(len(T)) if T[i] <= t], default=0) - 2); hi = min(len(K), lo + 6)
        R = [self._pt(k, t) for k in K[lo:hi]]; TT = T[lo:hi]
        if len(R) == 1: return [R[0][0], R[0][1], R[0][2], 12.0, 0.0]
        loc = Vector([crom(TT, [r[0][c] for r in R], t) for c in range(3)])
        yaws, pits = [], []
        for r in R:
            d = (r[1] - r[0]).normalized(); y = math.atan2(d.y, d.x)
            if yaws:
                while y - yaws[-1] > math.pi: y -= math.tau
                while y - yaws[-1] < -math.pi: y += math.tau
            yaws.append(y); pits.append(math.asin(max(min(d.z, 1.0), -1.0)))
        yw = crom(TT, yaws, t); pt = max(min(crom(TT, pits, t), 1.45), -1.45)
        d = Vector((math.cos(pt) * math.cos(yw), math.cos(pt) * math.sin(yw), math.sin(pt)))
        lens = crom(TT, [r[2] for r in R], t)
        return [loc, loc + d * 20.0, lens, 12.0, 0.0]
class ShotCam(RigCam):
    """shot-based camera like the reference shorts: keys P(t, cam, tgt, lens, kind), kind = the move that STARTS at the key:
    'd' drift (steady glide) or 'w' whip (a fast S-curve swoop into the next key). Key tangents: between two drifts the mean of their
    velocities, next to a whip the drift's own velocity - drifts glide at constant speed, whips burst out of one drift into the next."""
    def _prep(self):
        if getattr(self, "_pk", None) is self.ok: return
        K = self.ok; T = [k[1] for k in K]; n = len(K); ch = []; prev = None
        for k in K:
            c = Vector(k[2]); d = (Vector(k[3]) - c).normalized(); yw = math.atan2(d.y, d.x)
            if prev is not None:
                while yw - prev > math.pi: yw -= math.tau
                while yw - prev < -math.pi: yw += math.tau
            prev = yw; ch.append([c.x, c.y, c.z, yw, math.asin(max(min(d.z, 1.0), -1.0)), k[4]])
        kinds = [(k[5] if len(k) > 5 else "d") for k in K]
        sv = [[(ch[i + 1][j] - ch[i][j]) / (T[i + 1] - T[i]) for j in range(6)] for i in range(n - 1)]
        tan = []
        for j in range(n):
            L = j - 1 if j > 0 else None; R = j if j < n - 1 else None
            ld = L is not None and kinds[L] == "d"; rd = R is not None and kinds[R] == "d"
            if ld and rd: tan.append([(a_ + b_) / 2 for a_, b_ in zip(sv[L], sv[R])])
            elif ld: tan.append(sv[L])
            elif rd: tan.append(sv[R])
            else: tan.append([0.0] * 6)
        self._pk = self.ok; self._T = T; self._ch = ch; self._tan = tan
    def _vals(self, t):
        self._prep(); T, ch, tan = self._T, self._ch, self._tan
        if t <= T[0]: return [ch[0][j] + tan[0][j] * (t - T[0]) for j in range(6)]
        if t >= T[-1]: return [ch[-1][j] + tan[-1][j] * (t - T[-1]) for j in range(6)]
        i = bisect.bisect_right(T, t) - 1; h = T[i + 1] - T[i]; u = (t - T[i]) / h
        h00, h10, h01, h11 = 2*u**3 - 3*u**2 + 1, u**3 - 2*u**2 + u, -2*u**3 + 3*u**2, u**3 - u**2
        return [h00 * ch[i][j] + h10 * h * tan[i][j] + h01 * ch[i + 1][j] + h11 * h * tan[i + 1][j] for j in range(6)]
    def _spline_eval(self, t):
        v = self._vals(t); loc = Vector(v[:3]); yw = v[3]; pt = max(min(v[4], 1.45), -1.45)
        d = Vector((math.cos(pt) * math.cos(yw), math.cos(pt) * math.sin(yw), math.sin(pt)))
        return [loc, loc + d * 20.0, v[5], 16.0, 0.0]
import bisect
def P(t, cam, tgt, lens=18.0, kind="d"): return ("p", t, cam, tgt, lens, kind)
def W(x, y, z): return (x, y, z)

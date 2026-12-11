# ================================================================== actions: the cast, props and the verbs the compiler writes (walk, kick, throw, pick up,
# swing, push, react ...). Every verb writes pose keys for a person and/or a motion segment for a prop, plus sound EVENTS.
GUYS = []; SEGS_ALL = {}; FACE = {}; PROPS = {}; ACTORS = []; STACKS = []; CHECKS = []   # CHECKS: (t, [names], kind) verified in frame
AVATARS = {   # casting library: id -> (Rocketbox avatar, height scale, note)
    "hero": ("Male_Adult_06", 0.97, "young man, red long-sleeve shirt, jeans (the channel's hero)"),
    "mom": ("Female_Adult_02", 0.9, "woman in her 40s, grey sweater"),
    "dad": ("Male_Adult_13", 1.0, "man in his 40s, argyle sweater"),
    "girl": ("Female_Adult_08", 0.95, "young woman, grey tee, long dark hair"),
    "boy": ("Male_Child_01", 0.82, "little boy, blue sweater"),
    "kid_girl": ("Female_Child_01", 0.8, "little girl"),
    "guy2": ("Male_Adult_10", 0.98, "man in a casual shirt"),
    "woman2": ("Female_Adult_03", 0.94, "woman, casual clothes"),
}
def cast(name, avatar_id="hero"):
    av, size, _ = AVATARS.get(avatar_id, AVATARS["hero"])
    g = Guy(name, avatar=av, size=size); g.size = size; GUYS.append(g); FACE.setdefault(name, {}); return g
def cast_done():
    _skin_pass(); bpy.context.view_layer.update()
    for g in GUYS: g.leg = (g.fh - 0.05) / 2
def face_win(g, kind, t0, t1): FACE.setdefault(g.name, {}).setdefault(kind, []).append((t0, t1))

# ---------------------------------------------------------------- props: a Poly Haven model whose world matrix follows timed segments
def _mat(p, yaw=0.0, rot=None):
    q = rot if rot is not None else Euler((0.0, 0.0, yaw)).to_quaternion()
    return Matrix.Translation(Vector(p)) @ q.to_matrix().to_4x4()
class Prop:
    def __init__(self, name, asset, x, y, yaw=0.0, z=0.0, height=None, scale=1.0):
        self.name = name; self.asset = asset
        self.root = ph_place(asset, 0.0, 0.0, 0.0, scale, 0.0, fit_h=height)         # built at the origin, then driven
        lo, hi = ph_bbox(self.root); self.size = hi - lo; self.half = self.size.z / 2
        self.off = Matrix.Translation(Vector(self.root.location) - Vector((0, 0, self.half)))   # model offset so the prop's ORIGIN is its centre
        self.p0 = Vector((x, y, z + self.half)); self.yaw0 = yaw
        self.segs = []; self.last_M = None; self.radius = max(self.size.x, self.size.y, self.size.z) / 2
        PROPS[name] = self
    def rest_M(self): return _mat(self.p0, self.yaw0)
    def M(self, t):
        M = self.rest_M()
        for (t0, t1, fn) in self.segs:
            if t < t0: break
            M = fn(min(t, t1))
        return M
    def apply(self, t):
        M = self.M(t); loc, rot, _ = M.decompose(); W_ = M @ self.off
        l2, r2, s2 = W_.decompose(); self.root.location = l2
        self.root.rotation_euler = r2.to_euler("XYZ", self.root.rotation_euler); return M
    def pos(self, t): return self.M(t).translation
    def add(self, t0, t1, fn): self.segs.append((t0, t1, fn)); self.segs.sort(key=lambda s: s[0])
HELD = []                                   # (prop, guy, side, t0, t1, grip offset matrix)
def _hand_M(g, s):
    j = g.p.j["ha" + s]; return j.matrix_world @ Matrix.Translation(g.p.grip[s])
def hold(prop, g, side, t0, t1, along=0.0):
    """the prop rides in the hand (prop centre a little out from the palm) from t0 to t1"""
    off = Matrix.Translation(Vector((0.0, -0.02 - prop.radius * 0.6 - along, 0.0)))
    HELD.append((prop, g, side, t0, t1, off))
    def fn(t, prop=prop):
        return prop.last_M if prop.last_M is not None else prop.rest_M()
    prop.add(t0, t1, fn)
def _held_update(t):
    for (prop, g, s, t0, t1, off) in HELD:
        if t0 <= t < t1 and state_at(g, t) is not None:
            M = _hand_M(g, s) @ off; loc, rot, _ = M.decompose(); prop.last_M = _mat(loc, rot=rot)
def ballistic_seg(prop, t0, T, p1, apex=0.6, spin=(0.0, 9.0, 0.0), p0=None, after="bounce", floor=0.0):
    """flight from where the prop is at t0 (or p0) to p1 in T seconds, peak `apex` m above the higher end; then bounce + roll to rest"""
    st = {}
    def start():
        if "p0" not in st:
            st["p0"] = Vector(p0) if p0 is not None else (prop.last_M.translation.copy() if prop.last_M is not None else prop.pos(t0 - 1e-3))
            st["q0"] = (prop.last_M or prop.M(t0 - 1e-3)).to_quaternion()
        return st["p0"], st["q0"]
    P1 = Vector(p1)
    def fn(t):
        a, q0 = start(); u = clamp((t - t0) / T); top = max(a.z, P1.z) + apex
        h = 2 * (top - a.z) + 2 * (top - P1.z) + 2 * math.sqrt(max((top - a.z) * (top - P1.z), 0.0))     # parabola through both ends with that peak
        z = a.z + (P1.z - a.z) * u + h * u * (1 - u) * (1.0 if apex > 0 else 0.0)
        p = Vector((a.x + (P1.x - a.x) * u, a.y + (P1.y - a.y) * u, z))
        r = Euler(tuple(c * (t - t0) for c in spin)).to_quaternion()
        return _mat(p, rot=r @ q0)
    prop.add(t0, t0 + T, fn)
    ev(t0, "whoosh", 0.8, P1.x)
    if after == "bounce":
        d = (P1 - Vector((0, 0, 0))).copy()
        def fn2(t, P1=P1):
            a, q0 = start(); dirv = Vector((P1.x - a.x, P1.y - a.y, 0.0)); dirv = dirv.normalized() if dirv.length > 1e-4 else Vector((0, 1, 0))
            dt = t - (t0 + T); v = 2.2; x = 0.0; zz = 0.0; tt = dt; amp = 0.45; dur = 0.42
            for k in range(4):
                if tt < dur: zz = amp * 4 * (tt / dur) * (1 - tt / dur); x += v * tt; break
                x += v * dur; tt -= dur; v *= 0.55; amp *= 0.4; dur *= 0.65
            else: x += v * min(tt, 0.6) * (1 - min(tt, 0.6) / 1.2)
            p = Vector((P1.x, P1.y, max(prop.half + floor, P1.z * math.exp(-4 * dt)))) + dirv * x + Vector((0, 0, zz))
            r = Euler(tuple(c * (T + min(dt, 1.2) * 0.6) for c in spin)).to_quaternion()
            return _mat(p, rot=r @ q0)
        prop.add(t0 + T, t0 + T + 3.0, fn2)
        ev(t0 + T, "thud", 0.6, P1.x)
def slide_seg(prop, t0, t1, d, yaw_spin=0.0):
    def fn(t):
        a = prop.M(t0 - 1e-3); u = smooth(clamp((t - t0) / (t1 - t0))); p = a.translation + Vector(d) * u
        return _mat(p, rot=Euler((0, 0, yaw_spin * u)).to_quaternion() @ a.to_quaternion())
    prop.add(t0, t1, fn); ev(t0, "scrape", 0.6, prop.p0.x)

# ---------------------------------------------------------------- stacks (a tower of boxes, cans, crates) that can scatter when hit
class Stack:
    def __init__(self, name, asset, x, y, rows=3, cols=2, height=0.45, gap=0.01, yaw=0.0):
        self.name = name; self.items = []; self.x, self.y = x, y
        first = Prop(f"{name}0", asset, x, y, yaw, 0.0, height); w = max(first.size.x, first.size.y); h = first.size.z
        self.w, self.h = w, h; k = 0
        for r in range(rows):
            n = max(1, cols - r) if rows > 1 else cols                       # a pyramid: one fewer per row
            x0 = x - (n - 1) * (w + gap) / 2
            for c in range(n):
                pr = first if k == 0 else Prop(f"{name}{k}", asset, 0, 0, yaw, 0.0, height)
                pr.p0 = Vector((x0 + c * (w + gap), y + 0.03 * math.sin(k * 2.7), r * (h + 0.002) + h / 2)); pr.yaw0 = yaw + 0.06 * math.sin(k * 1.9)
                self.items.append(pr); k += 1
        self.top = rows * h; STACKS.append(self)
    def center(self): return Vector((self.x, self.y, self.top / 2))
    def scatter(self, t_hit, origin, dirv=(0, 1, 0), power=4.0, seed=3):
        """everything flies away from the hit, tumbles, bounces and settles (pre-simulated, deterministic)"""
        rng = random.Random(seed); O = Vector(origin); D = Vector(dirv).normalized()
        for i, pr in enumerate(self.items):
            p = pr.p0.copy(); away = (p - O); away.z = 0
            away = away.normalized() if away.length > 1e-4 else D
            k = 1.0 / (1.0 + 1.6 * (p - O).length)
            v = (D * 0.8 + away * 0.6).normalized() * power * (0.45 + 0.9 * k) * rng.uniform(0.8, 1.2) + Vector((0, 0, power * (0.25 + 0.5 * k) * rng.uniform(0.7, 1.2)))
            w = Vector([rng.uniform(-7, 7) for _ in range(3)]) * (0.4 + k)
            delay = 0.02 * (p - O).length                                     # the far ones go a beat later
            samples = []; q = Euler((0, 0, pr.yaw0)).to_quaternion(); pp = p.copy(); vv = v.copy(); ww = w.copy(); dt = 1 / 120; t = 0.0
            while t < 3.0:
                samples.append((t, pp.copy(), q.copy()))
                vv.z -= 9.81 * dt; pp += vv * dt
                bx = SET_INFO.get("bounds")
                if bx:                                                       # walls: bounce back inside the set
                    if pp.x < bx[0] or pp.x > bx[1]: vv.x = -vv.x * 0.4; pp.x = min(max(pp.x, bx[0]), bx[1])
                    if pp.y < bx[2] or pp.y > bx[3]: vv.y = -vv.y * 0.4; pp.y = min(max(pp.y, bx[2]), bx[3])
                if pp.z < pr.half:
                    pp.z = pr.half
                    if vv.z < -0.6: ev(t_hit + delay + t, "box_land", min(1.0, -vv.z / 4), pp.x)
                    vv.z = -vv.z * 0.28; vv.x *= 0.72; vv.y *= 0.72; ww *= 0.6
                    if abs(vv.z) < 0.25: vv.z = 0.0
                    if vv.length < 0.15: vv *= 0.0; ww *= 0.0
                ang = ww.length * dt
                if ang > 1e-6: q = Quaternion(ww.normalized(), ang) @ q
                t += dt
            if ww.length < 1e-6:                                              # settle flat on the nearest face
                e = q.to_euler(); e = Euler((round(e.x / (math.pi / 2)) * math.pi / 2, round(e.y / (math.pi / 2)) * math.pi / 2, e.z)); q_end = e.to_quaternion()
            else: q_end = q
            def fn(tt, S=samples, t0=t_hit + delay, qe=q_end):
                x = max(0.0, tt - t0); i = min(int(x * 120), len(S) - 1); _, pp, qq = S[i]
                if x > 2.4: qq = qq.slerp(qe, smooth((x - 2.4) / 0.5))
                return _mat(pp, rot=qq)
            pr.add(t_hit + delay, t_hit + 3.0, fn)
        ev(t_hit, "crash_boxes", 1.0, O.x)
        dust(t_hit, O + Vector((0, 0, -0.25)), size=0.45, n=10, up=0.5)

# ---------------------------------------------------------------- people: the Actor writes keys (time, pose, place, facing)
THROWW = {**pa(0.05, 0.15, -0.3, -2.6, 0.35, -1.6), **legs(-0.3, 0.3, 0.25, 0.15, 0.1, 0.0), **sb(-0.2, -0.1, 0.45, -0.3)}   # wind-up: right arm back
THROWR = {**pa(-0.5, 0.2, -0.4, -1.6, 0.1, -0.1), **legs(-0.55, 0.5, 0.35, 0.2, 0.2, 0.0), **sb(0.35, 0.0, -0.45, 0.2)}      # release: arm forward
PICKD = {**pa(-1.15, 0.05, -0.15, -0.6, 0.25, -0.5), **legs(-1.25, 1.6, -1.05, 1.35, 0.45, 0.4), **sb(0.95, 0.3)}          # crouched, right hand down
HOLDUP = {**pa(-1.2, 0.0, -1.3, 0.05, 0.15, -0.3), **STAND, **sb(0.0, 0.05)}                                                  # right hand holding something in front
CHEER1 = {**armL(-2.75, -0.35, 0.0, -0.25), **armR(-2.75, 0.35, 0.0, -0.25), **legs(-0.1, 0.15, -0.1, 0.15), **sb(-0.2, -0.3)}
CHEER2 = {**armL(-2.55, -0.55, 0.0, -0.6), **armR(-2.55, 0.55, 0.0, -0.6), **legs(-0.35, 0.5, -0.3, 0.45, 0.15, 0.15), **sb(-0.05, -0.2)}
FISTPUMP = {**pa(0.05, 0.15, -0.3, -2.2, -0.2, -2.2), **legs(-0.25, 0.3, 0.1, 0.15), **sb(-0.1, -0.2, 0.0, 0.0, 0.0, 0.15)}
CLAP1 = {**pa(-1.35, -0.15, -1.25, -1.35, -0.15, -1.25), **STAND, **sb(0.05, -0.1)}
CLAP2 = {**pa(-1.35, 0.25, -1.05, -1.35, 0.25, -1.05), **STAND, **sb(0.05, -0.1)}
REACTS = {
    "cheer": ([CHEER1, CHEER2], ("yell", "smirk"), "cheer"), "fist_pump": ([FISTPUMP, mod(FISTPUMP, shR=(-2.5, -0.2, 0.0))], ("smirk",), "cheer"),
    "shock": ([STARTLE, HEADHANDS], ("gasp", "surprise"), "gasp"), "facepalm": ([FACEPALM, mod(FACEPALM, head=(0.45, 0.0, 0.1))], ("shut",), None),
    "point": ([POINTF, mod(POINTF, head=(-0.1, 0.0, 0.1))], ("smirk",), None), "laugh": ([mod(HIPS2, spine=(0.25, 0.0, 0.0)), HIPS2], ("yell", "smirk"), "laugh"),
    "clap": ([CLAP1, CLAP2], ("smirk",), "clap"), "shrug": ([SHRUG, IDLE2], (), None), "proud": ([HIPS2, PROUD], ("smirk",), None),
    "scared": ([COWER, HEADHANDS], ("gasp",), "gasp"), "angry": ([POINTF, mod(POINTF, spine=(0.2, 0.0, 0.0))], ("angry", "yell"), "grumble"),
    "think": ([SCRATCH, mod(SCRATCH, head=(0.2, 0.0, 0.3))], ("squint",), None), "wave": ([WAVE1, WAVE2], ("smirk",), None),
}
class Actor:
    def __init__(self, g, x, y, yaw):
        self.g = g; self.x, self.y, self.yaw = x, y, yaw; self.J = IDLE2; self.k = [K(-1.0, IDLE2, x, y, yaw), K(0.0, IDLE2, x, y, yaw)]
        ACTORS.append(self)
    def key(self, t, J, x=None, y=None, yaw=None, z=0.0):
        self.x = self.x if x is None else x; self.y = self.y if y is None else y; self.yaw = self.yaw if yaw is None else yaw; self.J = J
        self.k.append(K(t, J, self.x, self.y, self.yaw, z)); return self
    def pos(self, z=0.0): return Vector((self.x, self.y, z))
    def idle(self, t0, t1, poses=None, at=None):
        """at=(x, y, yaw): where the person is at t0 (the compiler knows; the actor's own state follows code order, not time)"""
        P_ = poses or [IDLE2, mod(IDLE2, spine=(0.03, 0.0, 0.05), head=(0.05, 0.0, 0.12)), mod(IDLE2, head=(-0.04, 0.0, -0.1))]
        x, y, yw = at if at else (self.x, self.y, self.yaw)
        self.k += busy(t0, t1, P_, x, y, [yw, yw + 0.06], dt=0.7, jit=0.008); return self
    def face(self, t0, t1, target):
        yw = yaw_to(target[0] - self.x, target[1] - self.y); self.key(t0, self.J); self.key(t1, self.J, yaw=yw); return self
    def walk(self, t0, t1, pts, gait="walk", up=None):
        pts = [(float(p[0]), float(p[1])) for p in pts]; path = [(self.x, self.y)] + pts
        self.key(t0, self.J if gait != "run" else self.J); self.k += gk2(self.g, t0, t1, path, gait, up=up, ease=0.25 if gait == "walk" else 0.15)
        a, b = path[-2], path[-1]; self.key(t1, IDLE2, b[0], b[1], yaw_to(b[0] - a[0], b[1] - a[1])); return self
    def pose(self, t, J, hold=0.0):
        self.key(t, J)
        if hold > 0: self.key(t + hold, mod(J, spine=(J.get("spine", (0, 0, 0))[0] + 0.03, 0.0, 0.0)))
        return self
    def react(self, t0, t1, kind="cheer"):
        poses, faces, snd = REACTS.get(kind, REACTS["cheer"]); n = max(2, int((t1 - t0) / 0.32))
        for i in range(n + 1):
            tt = t0 + (t1 - t0) * i / n; bob = 0.05 if kind in ("cheer", "laugh") and i % 2 else 0.0
            self.key(tt, poses[i % len(poses)], z=bob)
        for f in faces: face_win(self.g, f, t0, t1)
        if snd: ev(t0, snd, 0.8, self.x)
        return self
    def kick(self, t_hit, prop, target, apex=0.9, flight=0.5, after="bounce"):
        """run-up step, plant, swing the right leg through the ball at t_hit; the ball flies to target"""
        b = prop.p0; yw = yaw_to(target[0] - b.x, target[1] - b.y); f = Vector((math.sin(yw), -math.cos(yw), 0.0))
        stand = b - f * 0.42 + Vector((math.cos(yw), math.sin(yw), 0.0)) * 0.16                    # beside and behind the ball
        self.key(t_hit - 0.45, self.J, yaw=yw)
        self.key(t_hit - 0.28, KICKW, stand.x, stand.y, yw)
        self.key(t_hit, KICK, stand.x + f.x * 0.08, stand.y + f.y * 0.08, yw)
        self.key(t_hit + 0.22, mod(KICK, hiL=(-1.9, 0.0, 0.0), knL=(0.1, 0, 0)), stand.x + f.x * 0.18, stand.y + f.y * 0.18, yw)
        self.key(t_hit + 0.65, IDLE2, stand.x + f.x * 0.25, stand.y + f.y * 0.25, yw)
        face_win(self.g, "yell", t_hit - 0.15, t_hit + 0.3)
        ballistic_seg(prop, t_hit, flight, target, apex=apex, spin=(14.0, 0.0, 2.0), after=after)
        ev(t_hit, "kick", 1.0, b.x); return self
    def pick_up(self, t, prop, side="L"):
        p = prop.p0; yw = yaw_to(p.x - self.x, p.y - self.y)
        self.key(t - 0.45, self.J, yaw=yw); self.key(t, PICKD, yaw=yw); self.key(t + 0.45, HOLDUP, yaw=yw)
        ik(self.g, side, t - 0.2, t + 0.12, lambda tt, prop=prop: prop.pos(tt), None, fi=0.15, fo=0.1)
        hold(prop, self.g, side, t, 1e9); ev(t, "grab", 0.5, self.x); self._held = prop; return self
    def throw(self, t_rel, prop, target, apex=0.7, flight=0.55, after="bounce"):
        yw = yaw_to(target[0] - self.x, target[1] - self.y)
        self.key(t_rel - 0.5, self.J, yaw=yw); self.key(t_rel - 0.18, THROWW, yaw=yw); self.key(t_rel, THROWR, yaw=yw)
        self.key(t_rel + 0.5, IDLE2, yaw=yw)
        for i, h in enumerate(HELD):
            if h[0] is prop and h[4] > t_rel: HELD[i] = (h[0], h[1], h[2], h[3], t_rel, h[5])
        prop.segs = [(a, (t_rel if b > t_rel and a < t_rel else b), fn) for (a, b, fn) in prop.segs]
        face_win(self.g, "yell", t_rel - 0.1, t_rel + 0.25)
        ballistic_seg(prop, t_rel, flight, target, apex=apex, spin=(10.0, 3.0, 0.0), after=after); return self
    def swing(self, t_hit, prop, target):
        """overhead swing of a held prop (bat, hammer) down onto target at t_hit"""
        yw = yaw_to(target[0] - self.x, target[1] - self.y)
        self.key(t_hit - 0.55, self.J, yaw=yw); self.key(t_hit - 0.22, SWINGUP, yaw=yw); self.key(t_hit, SWINGDN, yaw=yw); self.key(t_hit + 0.45, IDLE2, yaw=yw)
        face_win(self.g, "yell", t_hit - 0.2, t_hit + 0.2); ev(t_hit, "hit", 1.0, self.x); return self
    def push(self, t0, t1, prop, d):
        p = prop.p0; yw = yaw_to(d[0], d[1]); f = Vector((math.sin(yw), -math.cos(yw), 0))
        st = p - f * (prop.radius + 0.45); self.key(t0 - 0.3, self.J, yaw=yw); self.key(t0, PUSHP, st.x, st.y, yw)
        e = st + Vector((d[0], d[1], 0)); self.key(t1, PUSHP, e.x, e.y, yw); self.key(t1 + 0.4, IDLE2, e.x, e.y, yw)
        slide_seg(prop, t0, t1, (d[0], d[1], 0.0)); face_win(self.g, "angry", t0, t1); return self
    def finish(self):
        ks = {}
        for k in sorted(self.k, key=lambda k: k[0]): ks[round(k[0], 4)] = k                 # one key per time (the last wins)
        SEGS_ALL[self.g.name] = [(-1.0, NFR / FPS + 2.0, PF(list(ks.values()), self.g), 0.0)]
def finish_all():
    for a in ACTORS: a.finish()

def you_life(g, t): pass
def _held(t):
    _held_update(t)
    for pr in PROPS.values(): pr.apply(t)

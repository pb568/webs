track(scene.view_settings, "exposure")
CTL = {"glow": []}
def ctl_node(t, name):
    v = t.n("ShaderNodeValue"); v.outputs[0].default_value = 0.0; CTL.setdefault(name, []).append(v.outputs[0]); track(v.outputs[0], "default_value")
    return v.outputs[0]
def set_ctl(name, val):
    for s_ in CTL.get(name, []): s_.default_value = val

def nz(x, y, s=0.0): return mnoise.noise(Vector((x, y, s)))
def fbm(x, y, s=0.0, oct=4): return mnoise.fractal(Vector((x, y, s)), 0.8, 2.0, oct)
class Merge:
    def __init__(self): self.v = []; self.f = []; self.fm = []; self.vc = []
    def add(self, verts, faces, mi=0, tint=(1, 1, 1)):
        o = len(self.v); self.v += [tuple(p) for p in verts]; self.vc += [tint] * len(verts)
        self.f += [tuple(i + o for i in fc) for fc in faces]; self.fm += [mi] * len(faces)
    def build(self, name, mats, parent=None, smooth_shade=True):
        me = bpy.data.meshes.new(name); me.from_pydata(self.v, [], self.f); me.update()
        for m in mats: me.materials.append(m)
        for p, mi in zip(me.polygons, self.fm): p.material_index = mi; p.use_smooth = smooth_shade
        if self.vc:
            ca = me.color_attributes.new("tint", "FLOAT_COLOR", "POINT")
            for i, c in enumerate(self.vc): ca.data[i].color = (c[0], c[1], c[2], 1.0)
        o = link(bpy.data.objects.new(name, me))
        if parent is not None: o.parent = parent
        return o
def box_geo(x0, x1, y0, y1, z0, z1):
    vs = [(x, y, z) for z in (z0, z1) for y in (y0, y1) for x in (x0, x1)]
    fs = [(0, 2, 3, 1), (4, 5, 7, 6), (0, 1, 5, 4), (2, 6, 7, 3), (0, 4, 6, 2), (1, 3, 7, 5)]
    return vs, fs
def beam_geo(a, b, w):
    """square beam of width w from point a to point b"""
    a, b = Vector(a), Vector(b); d = (b - a); L = d.length
    q = d.normalized().to_track_quat("Z", "Y"); vs, fs = box_geo(-w / 2, w / 2, -w / 2, w / 2, 0, L)
    return [tuple(a + q @ Vector(v)) for v in vs], fs
def cyl_geo(x, y, z0, z1, r0, r1, seg=6, cap=False):
    vs = []; fs = []
    for i in range(seg):
        a = i / seg * math.tau
        vs += [(x + math.cos(a) * r0, y + math.sin(a) * r0, z0), (x + math.cos(a) * r1, y + math.sin(a) * r1, z1)]
    for i in range(seg):
        j = (i + 1) % seg; fs.append((2 * i, 2 * j, 2 * j + 1, 2 * i + 1))
    if cap: fs.append(tuple(2 * i + 1 for i in range(seg))); fs.append(tuple(2 * i for i in reversed(range(seg))))
    return vs, fs
def lathe_geo(prof, seg=32, z_off=0.0):
    """surface of revolution round z: prof = [(r, z), ...] bottom to top; a point with r=0 closes the end"""
    vs = []; fs = []; rows = []
    for r, z in prof:
        if r <= 1e-6: rows.append([len(vs)]); vs.append((0.0, 0.0, z + z_off)); continue
        row = []
        for i in range(seg):
            a = i / seg * math.tau; row.append(len(vs)); vs.append((math.cos(a) * r, math.sin(a) * r, z + z_off))
        rows.append(row)
    for A, B in zip(rows[:-1], rows[1:]):
        if len(A) == 1 and len(B) == 1: continue
        if len(A) == 1:
            for i in range(seg): fs.append((A[0], B[(i + 1) % seg], B[i]))
        elif len(B) == 1:
            for i in range(seg): fs.append((A[i], A[(i + 1) % seg], B[0]))
        else:
            for i in range(seg): j = (i + 1) % seg; fs.append((A[i], A[j], B[j], B[i]))
    return vs, fs
def lathe_obj(name, prof, mat, seg=32, parent=None, smooth_shade=True):
    vs, fs = lathe_geo(prof, seg); return mesh_obj(name, vs, fs, mat, parent, smooth_shade)
def icorock(r, rng, sub=2, squash=0.7, rough=0.25):
    bm = bmesh.new(); bmesh.ops.create_icosphere(bm, subdivisions=sub, radius=r)
    s = rng.uniform(0, 100)
    for v in bm.verts:
        p = v.co.normalized()
        k = 1 + rough * mnoise.noise(p * 1.6 + Vector((s, 0, 0))) + rough * 0.45 * mnoise.noise(p * 4.0 + Vector((0, s, 0)))
        v.co = Vector((v.co.x * k, v.co.y * k * rng.uniform(0.85, 1.1), v.co.z * k * squash))
    vs = [tuple(v.co) for v in bm.verts]; fs = [tuple(v.index for v in f.verts) for f in bm.faces]; bm.free()
    return vs, fs
def set_dither(m):
    try: m.surface_render_method = "DITHERED"
    except Exception: pass
def axis_pts(segs):
    pts = []
    for a, b, st in segs:
        n = max(1, int(round((b - a) / st)))
        for i in range(n): pts.append(a + (b - a) * i / n)
    pts.append(segs[-1][1]); return pts
def grid_mesh(name, xs, ys, mat=None, zf=None):
    vs = [(x, y, zf(x, y) if zf else 0.0) for y in ys for x in xs]; nx = len(xs); fs = []
    for j in range(len(ys) - 1):
        for i in range(nx - 1):
            a = j * nx + i; fs.append((a, a + 1, a + nx + 1, a + nx))
    return mesh_obj(name, vs, fs, mat, smooth_shade=True)
def no_shadow(o):
    o.visible_shadow = False
    return o
def ring_geo(R, r, seg=24, rs=6):
    vs = []; fs = []
    for i in range(seg):
        a = i / seg * math.tau
        for j in range(rs):
            b = j / rs * math.tau; rr = R + r * math.cos(b); vs.append((math.cos(a) * rr, math.sin(a) * rr, r * math.sin(b)))
    for i in range(seg):
        for j in range(rs):
            a0, a1 = i * rs + j, ((i + 1) % seg) * rs + j; b0, b1 = i * rs + (j + 1) % rs, ((i + 1) % seg) * rs + (j + 1) % rs
            fs.append((a0, a1, b1, b0))
    return vs, fs
def ell(a, b, t): return Vector((a * math.cos(t), b * math.sin(t), 0.0))
def in_ell(x, y, a, b): return (x / a) ** 2 + (y / b) ** 2 < 1.0
def ell_frame(a, b, t):
    """point, outward normal and tangent of an ellipse at parameter t"""
    p = Vector((a * math.cos(t), b * math.sin(t), 0.0)); tg = Vector((-a * math.sin(t), b * math.cos(t), 0.0)).normalized()
    return p, Vector((tg.y, -tg.x, 0.0)), tg
def ell_params(a, b, n, phase=0.0):
    """n parameters equally spaced by arc length round the ellipse"""
    M = 4000; ts = [i / M * math.tau for i in range(M + 1)]; L = [0.0]
    for i in range(M): L.append(L[-1] + (ell(a, b, ts[i + 1]) - ell(a, b, ts[i])).length)
    out = []; j = 0
    for k in range(n):
        s = (k + phase) / n * L[-1]
        while j < M and L[j + 1] < s: j += 1
        u = (s - L[j]) / max(L[j + 1] - L[j], 1e-9); out.append(ts[j] + (ts[j + 1] - ts[j]) * u)
    return out, L[-1]
def ring_band(name, a, b, z0, z1, dA0, dA1, mat, n=200, parent=None):
    """an elliptical band surface between offsets dA0 (at z0) and dA1 (at z1)"""
    vs = []; fs = []
    for i in range(n):
        t = i / n * math.tau
        vs += [((a + dA0) * math.cos(t), (b + dA0) * math.sin(t), z0), ((a + dA1) * math.cos(t), (b + dA1) * math.sin(t), z1)]
    for i in range(n):
        j = (i + 1) % n; fs.append((2 * i, 2 * j, 2 * j + 1, 2 * i + 1))
    return mesh_obj(name, vs, fs, mat, parent, True)

def crom(T, V, t):
    """smooth spline through (T[i], V[i]) (non-uniform Catmull-Rom, monotone near turning points, resting at both ends)"""
    if t <= T[0]: return V[0]
    if t >= T[-1]: return V[-1]
    lo, hi = 0, len(T) - 1
    while hi - lo > 1:
        mid = (lo + hi) // 2
        if T[mid] <= t: lo = mid
        else: hi = mid
    i = lo; h = T[i + 1] - T[i]; u = (t - T[i]) / h
    def m(j):
        if j == 0 or j == len(T) - 1: return 0.0
        d0 = (V[j] - V[j - 1]) / (T[j] - T[j - 1]); d1 = (V[j + 1] - V[j]) / (T[j + 1] - T[j])
        if d0 * d1 <= 0: return 0.0
        mm = (V[j + 1] - V[j - 1]) / (T[j + 1] - T[j - 1])
        return max(min(mm, 0.0), 3 * max(d0, d1)) if d0 < 0 else min(max(mm, 0.0), 3 * min(d0, d1))
    h00, h10, h01, h11 = 2*u**3 - 3*u**2 + 1, u**3 - 2*u**2 + u, -2*u**3 + 3*u**2, u**3 - u**2
    return h00 * V[i] + h10 * h * m(i) + h01 * V[i + 1] + h11 * h * m(i + 1)
def vpath(keys):
    """keys [(t, (x, y, z))] -> f(t) Vector (smooth spline per axis)"""
    T = [k[0] for k in keys]; X = [[k[1][c] for k in keys] for c in range(3)]
    return lambda t: Vector([crom(T, X[c], t) for c in range(3)])
def spath(keys):
    T = [k[0] for k in keys]; V = [k[1] for k in keys]
    return lambda t: crom(T, V, t)
def set_mat(o, M):
    """world matrix -> loc / rot (euler compatible with last frame: no flips under motion blur) / scale (object without parent)"""
    loc, rot, sc = M.decompose(); o.location = loc; o.rotation_euler = rot.to_euler("XYZ", o.rotation_euler); o.scale = sc
def set_world(o, M, parent_M):
    set_mat(o, parent_M.inverted() @ M)
def axis_q(d, fwd=Vector((0, 1, 0))):
    """rotation that turns +z to d (keeping +y roughly toward fwd)"""
    d = Vector(d).normalized(); x = fwd.cross(d)
    if x.length < 1e-4: x = Vector((1, 0, 0)).cross(d)
    x.normalize(); y = d.cross(x)
    return Matrix((x, y, d)).transposed().to_quaternion()
def TRS(p, q=None, s=1.0):
    M = Matrix.Translation(Vector(p))
    if q is not None: M = M @ q.to_matrix().to_4x4()
    if s != 1.0: M = M @ Matrix.Diagonal((s, s, s, 1.0)) if not isinstance(s, (tuple, list)) else M @ Matrix.Diagonal((s[0], s[1], s[2], 1.0))
    return M
def ballistic(p0, v, dt, floor_fn, r=0.05):
    p = p0 + v * dt + Vector((0, 0, -4.9 * dt * dt)); fz = floor_fn(p) + r; landed = False
    if p.z < fz:                                          # landed: slide to a stop where it hit
        a = 4.9; b = v.z; c = -(p0.z - fz); disc = b * b + 4 * a * (p0.z - fz)
        tl = (b + math.sqrt(max(disc, 0.0))) / (2 * a); tl = max(0.0, min(tl, dt))
        p = p0 + v * tl + Vector((0, 0, -4.9 * tl * tl)); slide = min(dt - tl, 0.3)
        p += Vector((v.x, v.y, 0)) * 0.25 * (1 - math.exp(-slide * 6)); p.z = fz; landed = True
        return p, tl
    return p, dt

def mat_tint(name, rough=0.85, noise_amt=0.25, scale=1.2, spec=0.2):
    """vertex-colour ('tint') material with a little plaster noise: one material for every pastel house"""
    t = NT(name); oc = t.tc().outputs["Object"]; ca = t.n("ShaderNodeVertexColor"); ca.layer_name = "tint"
    n = t.noise(oc, scale, 5, 0.6); n2 = t.noise(oc, 0.3, 3, 0.6)
    c = t.mixc(t.math("MULTIPLY", n.outputs["Fac"], noise_amt), ca.outputs["Color"], srgb(120, 100, 80), "MULTIPLY")
    c = t.mixc(t.math("MULTIPLY", t.sstep(0.55, 0.75, n2.outputs["Fac"]), 0.25), ca.outputs["Color"], c)
    c = t.mixc(1.0, c, t.objinfo().outputs["Color"], "MULTIPLY")               # object colour darkens it (charred rubble)
    t.bsdf(c, rough, t.bump(n.outputs["Fac"], 0.25, 0.03), spec=spec); return t.m
def dirt_mat(name, c1, c2, bump=0.4, scale=1.6):
    t = NT(name); oc = t.tc().outputs["Object"]; n = t.noise(oc, scale, 5, 0.6); n2 = t.noise(oc, 0.25, 3, 0.6)
    c = t.mixc(n.outputs["Fac"], srgb(*c1), srgb(*c2)); c = t.mixc(t.math("MULTIPLY", t.sstep(0.45, 0.7, n2.outputs["Fac"]), 0.5), c, srgb(*[int(v * 0.8) for v in c1]))
    c = t.mixc(1.0, c, t.objinfo().outputs["Color"], "MULTIPLY")               # object colour darkens it (scorched street)
    t.bsdf(c, 0.95, t.bump(t.math("ADD", n.outputs["Fac"], t.math("MULTIPLY", t.noise(oc, 12.0, 2, 0.6).outputs["Fac"], 0.4)), bump, 0.05), spec=0.15); return t.m
def block_mat(name, c1, c2, mortar, bw=0.42, bh=0.26, rough=0.88, bump=0.5):
    """masonry: running-bond blocks (box mapped in object space) with mortar lines, per-block colour jitter"""
    t = NT(name); oc = t.tc().outputs["Object"]; sx, sy, sz = t.sep(oc); sn = t.sep(t.geo().outputs["Normal"])
    ax = t.math("ABSOLUTE", sn[0]); ay = t.math("ABSOLUTE", sn[1]); az = t.math("ABSOLUTE", sn[2])
    u = t.math("ADD", t.math("MULTIPLY", sx, t.math("ADD", ay, az)), t.math("MULTIPLY", sy, ax))
    v = t.math("ADD", t.math("MULTIPLY", sz, t.math("SUBTRACT", 1.0, az)), t.math("MULTIPLY", sy, az))
    row = t.math("FLOOR", t.math("DIVIDE", v, bh)); off = t.math("MULTIPLY", t.math("FLOORED_MODULO", row, 2.0), 0.5)
    uu = t.math("ADD", t.math("DIVIDE", u, bw), off); col_i = t.math("FLOOR", uu)
    fu = t.math("SUBTRACT", uu, col_i); fv = t.math("SUBTRACT", t.math("DIVIDE", v, bh), row)
    edge = t.math("MINIMUM", t.math("MINIMUM", fu, t.math("SUBTRACT", 1.0, fu)), t.math("MULTIPLY", t.math("MINIMUM", fv, t.math("SUBTRACT", 1.0, fv)), bh / bw))
    m_ = t.math("LESS_THAN", edge, 0.045)
    wn = t.noise(t.combine(col_i, row, 0.0), 3.3, 1, 0.5); n = t.noise(oc, 4.0, 5, 0.6)
    c = t.mixc(wn.outputs["Fac"], srgb(*c1), srgb(*c2)); c = t.mixc(t.math("MULTIPLY", n.outputs["Fac"], 0.35), c, srgb(*[int(x * 0.7) for x in c1]))
    c = t.mixc(m_, c, srgb(*mortar))
    t.bsdf(c, rough, t.bump(t.math("ADD", t.math("SUBTRACT", 1.0, m_), t.math("MULTIPLY", n.outputs["Fac"], 0.3)), bump, 0.03), spec=0.15); return t.m
def rock_mat2(name="Rock", moss=True):
    t = NT(name); oc = t.tc().outputs["Object"]; nzn = t.sep(t.geo().outputs["Normal"])[2]
    n = t.noise(oc, 1.6, 6, 0.6); n2 = t.noise(oc, 6.0, 4, 0.6)
    col = t.ramp(n.outputs["Fac"], [(0.3, srgb(104, 100, 94)), (0.5, srgb(140, 134, 124)), (0.7, srgb(170, 162, 148))])
    col = t.mixc(t.math("MULTIPLY", t.math("SUBTRACT", n2.outputs["Fac"], 0.4), 0.6), col, srgb(86, 84, 80))
    if moss:
        mk = t.math("MULTIPLY", t.sstep(0.55, 0.9, nzn), t.sstep(0.45, 0.6, n.outputs["Fac"]))
        col = t.mixc(mk, col, srgb(90, 112, 50))
    t.bsdf(col, 0.85, t.bump(t.math("ADD", n.outputs["Fac"], t.math("MULTIPLY", n2.outputs["Fac"], 0.5)), 0.7, 0.05)); return t.m

def hills_mat():
    t = NT("Hills"); oc = t.tc().outputs["Object"]; z = t.pos()[2]; nzn = t.sep(t.geo().outputs["Normal"])[2]
    n = t.noise(oc, 0.02, 6, 0.6); n2 = t.noise(oc, 0.12, 5, 0.6)
    rock = t.ramp(n2.outputs["Fac"], [(0.3, srgb(118, 112, 104)), (0.6, srgb(150, 140, 126)), (0.8, srgb(170, 160, 146))])
    green = t.mixc(n2.outputs["Fac"], srgb(66, 86, 52), srgb(98, 112, 66))
    col = t.mixc(t.sstep(0.5, 0.75, t.math("ADD", nzn, t.math("MULTIPLY", t.math("SUBTRACT", n.outputs["Fac"], 0.5), 0.4))), rock, green)
    cd = t.n("ShaderNodeCameraData")
    fog = t.math("SUBTRACT", 1.0, t.math("EXPONENT", t.math("DIVIDE", cd.outputs["View Distance"], -900.0)))
    col = t.mixc(t.math("MULTIPLY", fog, 0.8), col, srgb(176, 186, 208))
    b = t.bsdf(col, 0.95, t.bump(n2.outputs["Fac"], 0.6, 2.0))
    t.link(t.math("MULTIPLY", fog, 0.45), b.inputs["Emission Strength"]); b.inputs["Emission Color"].default_value = srgb(196, 200, 220)
    return t.m

def attr_mat(name, base_fn):
    """material whose colour reads the mesh's 'tint' colour attribute (per tree / per tuft variation)"""
    t = NT(name); a = t.n("ShaderNodeAttribute", attribute_name="tint"); base_fn(t, a); return t.m

def _leaf(t, a):
    oc = t.tc().outputs["Object"]; n = t.noise(oc, 3.0, 4, 0.6); n2 = t.noise(oc, 14.0, 3, 0.6)
    col = t.mixc(t.math("MULTIPLY", n.outputs["Fac"], 0.45), a.outputs["Color"], srgb(30, 50, 22))
    col = t.mixc(t.math("MULTIPLY", t.sstep(0.55, 0.75, n2.outputs["Fac"]), 0.3), col, srgb(190, 196, 110))
    b = t.bsdf(col, 0.75, t.bump(n2.outputs["Fac"], 0.4, 0.04), spec=0.3, connect=False)
    tr = t.n("ShaderNodeBsdfTranslucent"); t.link(col, tr.inputs["Color"])
    mx = t.n("ShaderNodeMixShader"); mx.inputs[0].default_value = 0.25
    t.link(b.outputs[0], mx.inputs[1]); t.link(tr.outputs[0], mx.inputs[2]); t.link(mx.outputs[0], t.out.inputs[0])

def _grass_blade(t, a):
    b = t.bsdf(a.outputs["Color"], 0.7, spec=0.35, connect=False)
    tr = t.n("ShaderNodeBsdfTranslucent"); t.link(a.outputs["Color"], tr.inputs["Color"])
    mx = t.n("ShaderNodeMixShader"); mx.inputs[0].default_value = 0.35
    t.link(b.outputs[0], mx.inputs[1]); t.link(tr.outputs[0], mx.inputs[2]); t.link(mx.outputs[0], t.out.inputs[0])

def _plain(t, a):
    oc = t.tc().outputs["Object"]; n = t.noise(oc, 2.5, 4, 0.6)
    col = t.mixc(t.math("MULTIPLY", t.math("SUBTRACT", n.outputs["Fac"], 0.3), 0.5), a.outputs["Color"], srgb(40, 38, 36))
    t.bsdf(col, 0.85, t.bump(n.outputs["Fac"], 0.4, 0.03))

def roof_mat():
    """grey clay tiles: corrugated rows + slight per-tile variation"""
    t = NT("RoofTiles"); oc = t.tc().outputs["Object"]; ox, oy, oz = t.sep(oc)
    rib = t.math("ABSOLUTE", t.math("SINE", t.math("MULTIPLY", ox, 15.0)))
    n = t.noise(oc, 3.0, 4, 0.6)
    col = t.mixc(t.math("MULTIPLY", rib, 0.5), srgb(70, 72, 76), srgb(120, 122, 124))
    col = t.mixc(t.math("MULTIPLY", t.math("SUBTRACT", n.outputs["Fac"], 0.4), 0.6), col, srgb(84, 90, 82))
    t.bsdf(col, 0.7, t.bump(rib, 0.6, 0.03)); return t.m

def brick_mat(name="Brick", c1=(150, 148, 144), c2=(120, 118, 116), mortar=(196, 190, 178), size=0.28):
    t = NT(name); oc = t.tc().outputs["Object"]
    br = t.n("ShaderNodeTexBrick"); t.link(oc, br.inputs["Vector"]); br.inputs["Scale"].default_value = 1.0 / size
    br.inputs["Color1"].default_value = srgb(*c1); br.inputs["Color2"].default_value = srgb(*c2); br.inputs["Mortar"].default_value = srgb(*mortar)
    br.inputs["Mortar Size"].default_value = 0.025; br.inputs["Brick Width"].default_value = 0.5; br.inputs["Row Height"].default_value = 0.25
    n = t.noise(oc, 4.0, 4, 0.6)
    col = t.mixc(t.math("MULTIPLY", t.math("SUBTRACT", n.outputs["Fac"], 0.4), 0.4), br.outputs["Color"], srgb(90, 92, 84))
    t.bsdf(col, 0.85, t.bump(br.outputs["Fac"], 0.5, 0.02)); return t.m

def cone_geo(cx, cy, z0, z1, r, seg, rng, jit=0.12):
    vs = [(cx, cy, z1)]
    for i in range(seg):
        a = i / seg * math.tau + rng.uniform(-0.1, 0.1); rr = r * (1 + rng.uniform(-jit, jit))
        vs.append((cx + math.cos(a) * rr, cy + math.sin(a) * rr, z0 + rng.uniform(-0.06, 0.06) * (z1 - z0)))
    fs = [(0, 1 + (i + 1) % seg, 1 + i) for i in range(seg)]
    vs.append((cx, cy, z0 + 0.22 * (z1 - z0))); c = len(vs) - 1
    fs += [(c, 1 + i, 1 + (i + 1) % seg) for i in range(seg)]
    return vs, fs

def add_willow(M, x, y, z, h, rng):
    """weeping willow: leaning trunk, a soft dome and ~150 hanging leaf strands"""
    lx, ly = rng.uniform(-0.12, 0.12) * h, rng.uniform(-0.12, 0.12) * h
    vs, fs = cyl_geo(x, y, z - 0.3, z + h * 0.5, h * 0.045, h * 0.03, 7)
    vs = [(vx + lx * max(vz - z, 0) / (h * 0.5), vy + ly * max(vz - z, 0) / (h * 0.5), vz) for vx, vy, vz in vs]; M.add(vs, fs, 0)
    cx, cy, cz = x + lx, y + ly, z + h * 0.62; R = h * rng.uniform(0.3, 0.36)
    for k in range(4):
        a = k / 4 * math.tau + rng.uniform(-0.4, 0.4)
        bv, bf = cyl_geo(0, 0, 0, 1, 1, 1, 5)
        p0 = Vector((cx, cy, z + h * 0.48)); p1 = Vector((cx + math.cos(a) * R * 0.7, cy + math.sin(a) * R * 0.7, cz + R * 0.25))
        d = p1 - p0; q = Vector((0, 0, 1)).rotation_difference(d.normalized())
        M.add([tuple(p0 + q @ Vector((vx * h * 0.016, vy * h * 0.016, vz * d.length))) for vx, vy, vz in bv], bf, 0)
    tint = (rng.uniform(0.20, 0.27), rng.uniform(0.30, 0.38), rng.uniform(0.07, 0.10))
    dv, df = icorock(R * 0.92, rng, 2, 0.62, 0.3)
    M.add([(cx + vx, cy + vy, cz + vz) for vx, vy, vz in dv], df, 1, (tint[0] * 0.6, tint[1] * 0.6, tint[2] * 0.6))
    for k in range(150):
        a = rng.uniform(0, math.tau); e = rng.uniform(0.05, 1.15)
        rr = R * rng.uniform(0.85, 1.05)
        p0 = Vector((cx + math.cos(a) * math.cos(e) * rr, cy + math.sin(a) * math.cos(e) * rr, cz + math.sin(e) * rr * 0.62))
        L = rng.uniform(0.45, 0.85) * (p0.z - z) ; w = rng.uniform(0.07, 0.13); out = Vector((math.cos(a), math.sin(a), 0))
        side = Vector((-math.sin(a), math.cos(a), 0)) * w * 0.5
        pts = [p0, p0 + out * 0.18 + Vector((0, 0, -L * 0.25)), p0 + out * 0.24 + Vector((0, 0, -L * 0.62)), p0 + out * 0.22 + Vector((0, 0, -L))]
        o = len(M.v); tt = (tint[0] * rng.uniform(0.85, 1.25), tint[1] * rng.uniform(0.85, 1.2), tint[2])
        for i, p in enumerate(pts):
            sw = side * (1.0 - 0.6 * i / 3)
            M.v += [tuple(p - sw), tuple(p + sw)]; M.vc += [tt, tt]
        for i in range(3): M.f.append((o + 2 * i, o + 2 * i + 1, o + 2 * i + 3, o + 2 * i + 2)); M.fm.append(1)

def add_poplar(M, x, y, z, h, rng):
    vs, fs = cyl_geo(x, y, z - 0.3, z + h * 0.4, h * 0.025, h * 0.016, 6); M.add(vs, fs, 0)
    tint = (rng.uniform(0.09, 0.14), rng.uniform(0.20, 0.27), rng.uniform(0.06, 0.09))
    dv, df = icorock(h * 0.13, rng, 2, 3.0, 0.22)
    M.add([(x + vx, y + vy, z + h * 0.6 + vz) for vx, vy, vz in dv], df, 1, tint)

def add_broad(M, x, y, z, h, rng):
    vs, fs = cyl_geo(x, y, z - 0.3, z + h * 0.5, h * 0.05, h * 0.035, 6); M.add(vs, fs, 0)
    tint = (rng.uniform(0.12, 0.2), rng.uniform(0.22, 0.32), rng.uniform(0.06, 0.1))
    for k in range(3):
        r = h * rng.uniform(0.22, 0.3); a = k / 3 * math.tau + rng.uniform(0, 1)
        dv, df = icorock(r, rng, 2, 0.8, 0.28)
        ox, oy, oz = math.cos(a) * h * 0.14, math.sin(a) * h * 0.14, h * rng.uniform(0.62, 0.78)
        M.add([(x + ox + vx, y + oy + vy, z + oz + vz) for vx, vy, vz in dv], df, 1, (tint[0] * rng.uniform(0.9, 1.2), tint[1] * rng.uniform(0.9, 1.15), tint[2]))

def add_house(M, x, y, z, w, d, hw, yaw, rng):
    """grey-brick farmhouse with a curved grey tile gable roof (upturned eaves), dark wooden door"""
    ca, sa = math.cos(yaw), math.sin(yaw)
    def P(px, py, pz): return (x + px * ca - py * sa, y + px * sa + py * ca, z + pz)
    def quad(a, b, c, e, mi): o = len(M.v); M.v += [P(*a), P(*b), P(*c), P(*e)]; M.vc += [(1, 1, 1)] * 4; M.f.append((o, o + 1, o + 2, o + 3)); M.fm.append(mi)
    W, D = w / 2, d / 2
    for (a, b) in (((-W, -D), (W, -D)), ((W, -D), (W, D)), ((W, D), (-W, D)), ((-W, D), (-W, -D))):
        quad((a[0], a[1], -0.4), (b[0], b[1], -0.4), (b[0], b[1], hw), (a[0], a[1], hw), 0)
    for sx in (-1, 1):                                           # gable triangles
        o = len(M.v); M.v += [P(sx * W, -D, hw), P(sx * W, D, hw), P(sx * W, 0, hw + d * 0.42)]; M.vc += [(1, 1, 1)] * 3
        M.f.append((o, o + 1, o + 2) if sx > 0 else (o, o + 2, o + 1)); M.fm.append(0)
    quad((-0.45, -D - 0.02, 0.0), (0.45, -D - 0.02, 0.0), (0.45, -D - 0.02, 1.9), (-0.45, -D - 0.02, 1.9), 2)
    for wx in (-W * 0.6, W * 0.6):
        quad((wx - 0.4, -D - 0.02, 1.0), (wx + 0.4, -D - 0.02, 1.0), (wx + 0.4, -D - 0.02, 1.7), (wx - 0.4, -D - 0.02, 1.7), 2)
    ov = 0.55; rise = d * 0.42 + 0.12; nu, nv = 8, 10
    for sy in (-1, 1):
        grid = []
        for i in range(nu + 1):
            u = i / nu; row = []
            for j in range(nv + 1):
                v = j / nv; px = -W - ov + (w + 2 * ov) * v
                endk = max(abs(v - 0.5) * 2 - 0.75, 0) / 0.25
                pz = hw - 0.08 + rise * u ** 1.35 + 0.22 * (1 - u) ** 6 + 0.28 * endk ** 2 * (1 - u)
                row.append((px, sy * (1 - u) * (D + ov), pz))
            grid.append(row)
        for i in range(nu):
            for j in range(nv):
                a, b, c, e = grid[i][j], grid[i][j + 1], grid[i + 1][j + 1], grid[i + 1][j]
                if sy > 0: quad(a, b, c, e, 1)
                else: quad(a, e, c, b, 1)
    rz = hw - 0.08 + rise                                          # ridge with curled ends
    for k in range(10):
        u0, u1 = k / 10, (k + 1) / 10
        x0, x1 = -W - ov * 0.6 + (w + ov * 1.2) * u0, -W - ov * 0.6 + (w + ov * 1.2) * u1
        z0 = rz + 0.32 * max(abs(u0 - 0.5) * 2 - 0.7, 0) / 0.3; z1 = rz + 0.32 * max(abs(u1 - 0.5) * 2 - 0.7, 0) / 0.3
        for (a0, a1) in (((x0, -0.12, z0), (x1, -0.12, z1)), ((x1, 0.12, z1), (x0, 0.12, z0))):
            quad(a0, a1, (a1[0], a1[1], a1[2] + 0.22), (a0[0], a0[1], a0[2] + 0.22), 1)
        quad((x0, -0.12, z0 + 0.22), (x1, -0.12, z1 + 0.22), (x1, 0.12, z1 + 0.22), (x0, 0.12, z0 + 0.22), 1)

def hill(name, cx, cy, rx, ry, h, seed, res=70):
    vs = []; fs = []
    for j in range(res + 1):
        for i in range(res + 1):
            u, v = i / res * 2 - 1, j / res * 2 - 1; rr = math.sqrt(u * u + v * v)
            fall = max(0.0, 1 - rr) ** 1.2
            n = 0.6 + 0.25 * mnoise.fractal(Vector((u * 3 + seed, v * 3, 0)), 0.7, 2.0, 5) + 0.2 * (1 - abs(mnoise.noise(Vector((u * 2 + seed, v * 2, seed)))))
            vs.append((cx + u * rx, cy + v * ry, -5 + h * fall * n))
    for j in range(res):
        for i in range(res):
            a = j * (res + 1) + i; fs.append((a, a + 1, a + res + 2, a + res + 1))
    return mesh_obj(name, vs, fs, M_HILLS, smooth_shade=True)

class GN:
    """tiny geometry-nodes builder"""
    def __init__(self, name):
        self.g = bpy.data.node_groups.new(name, "GeometryNodeTree")
        self.g.interface.new_socket(name="Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
        self.g.interface.new_socket(name="Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
        self.N = self.g.nodes; self.L = self.g.links
        self.gi = self.N.new("NodeGroupInput"); self.go = self.N.new("NodeGroupOutput")
    def n(self, t, **kw):
        node = self.N.new(t)
        for k, v in kw.items(): setattr(node, k, v)
        return node
    def _in(self, node, i, v):
        if isinstance(v, (int, float)): node.inputs[i].default_value = v
        else: self.L.new(v, node.inputs[i])
    def m(self, op, a, b=None, c=None):
        node = self.n("ShaderNodeMath", operation=op)
        for i, v in enumerate((a, b, c)):
            if v is not None: self._in(node, i, v)
        return node.outputs[0]
    def val(self, v, label=""):
        node = self.n("ShaderNodeValue", label=label); node.outputs[0].default_value = v; track(node.outputs[0], "default_value"); return node.outputs[0]
    def sst(self, e0, e1, x):
        u = self.m("MINIMUM", self.m("MAXIMUM", self.m("DIVIDE", self.m("SUBTRACT", x, e0), e1 - e0), 0.0), 1.0)
        return self.m("MULTIPLY", self.m("MULTIPLY", u, u), self.m("SUBTRACT", 3.0, self.m("MULTIPLY", u, 2.0)))


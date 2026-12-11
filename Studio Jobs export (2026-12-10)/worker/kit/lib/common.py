# Shared helpers for channel2 episodes (Blender 5.2), copied from the main channel. Geometry, materials, tiny math.
import bpy, bmesh, math, os, random
from mathutils import Vector, Matrix, Euler

HERE = os.path.dirname(os.path.abspath(__file__))
TEXDIR = os.path.join(HERE, "tex")
scene = bpy.context.scene
col = scene.collection

# ------------------------------------------------------------------ math
def clamp(x, a=0.0, b=1.0): return a if x < a else (b if x > b else x)
def lerp(a, b, u): return a + (b - a) * u
def seg(t, a, b):
    if b <= a: return 1.0 if t >= b else 0.0
    return clamp((t - a) / (b - a))
def smooth(u): u = clamp(u); return u * u * (3 - 2 * u)
def ease_out(u): u = clamp(u); return 1 - (1 - u) ** 3
def ease_in(u): u = clamp(u); return u ** 3
def ease_io(u): u = clamp(u); return 4 * u ** 3 if u < 0.5 else 1 - (-2 * u + 2) ** 3 / 2
def back_out(u, s=1.9):
    u = clamp(u); u -= 1; return u * u * ((s + 1) * u + s) + 1
def pop(t, t0, dur=0.22, s=2.2):
    """0 before t0, overshoot pop to 1 over dur."""
    if t <= t0: return 0.0
    return max(0.0, back_out((t - t0) / dur, s))
def bounce_drop(u):
    """1 -> 0 drop with a little bounce at the end (u 0..1)."""
    u = clamp(u)
    if u < 0.72: return 1 - (u / 0.72) ** 2
    v = (u - 0.72) / 0.28
    return 0.10 * math.sin(math.pi * v) * (1 - v * 0.3)
def damp_osc(t, freq, decay):
    if t < 0: return 0.0
    return math.exp(-decay * t) * math.sin(2 * math.pi * freq * t)
def srgb(r, g, b, a=1.0):
    c = lambda v: (v / 255) / 12.92 if v / 255 <= 0.04045 else ((v / 255 + 0.055) / 1.055) ** 2.4
    return (c(r), c(g), c(b), a)
def lin(rgb): return srgb(*rgb)[:3]

# ------------------------------------------------------------------ objects
def link(o): col.objects.link(o); return o
def empty(name, loc=(0, 0, 0), parent=None):
    e = link(bpy.data.objects.new(name, None)); e.location = loc; e.empty_display_size = 0.2
    if parent: e.parent = parent
    return e

def mesh_obj(name, verts, faces, mat=None, parent=None, smooth_shade=False):
    me = bpy.data.meshes.new(name); me.from_pydata(verts, [], faces); me.update()
    if smooth_shade:
        for p in me.polygons: p.use_smooth = True
    o = link(bpy.data.objects.new(name, me))
    if mat: o.data.materials.append(mat)
    if parent: o.parent = parent
    return o

def box(name, x0, x1, y0, y1, z0, z1, mat=None, parent=None):
    me = bpy.data.meshes.new(name); bm = bmesh.new(); bmesh.ops.create_cube(bm, size=1.0)
    for v in bm.verts:
        v.co.x = x0 if v.co.x < 0 else x1; v.co.y = y0 if v.co.y < 0 else y1; v.co.z = z0 if v.co.z < 0 else z1
    bm.to_mesh(me); bm.free()
    o = link(bpy.data.objects.new(name, me))
    if mat: o.data.materials.append(mat)
    if parent: o.parent = parent
    return o

def cbox(name, size, loc, mat=None, parent=None, bevel=0.0):
    """centered box with optional bevel (rounded look)"""
    sx, sy, sz = size
    o = box(name, -sx / 2, sx / 2, -sy / 2, sy / 2, -sz / 2, sz / 2, mat, parent); o.location = loc
    if bevel > 0:
        m = o.modifiers.new("bev", "BEVEL"); m.width = bevel; m.segments = 3
        try: m.harden_normals = True
        except Exception: pass
        for p in o.data.polygons: p.use_smooth = True
    return o

def plane(name, x0, x1, y0, y1, z, mat=None, parent=None):
    o = mesh_obj(name, [(x0, y0, z), (x1, y0, z), (x1, y1, z), (x0, y1, z)], [(0, 1, 2, 3)], mat, parent); return o

def plane_xz(name, x0, x1, z0, z1, y, mat=None, parent=None):
    """vertical plane facing -y (towards the camera)"""
    return mesh_obj(name, [(x0, y, z0), (x1, y, z0), (x1, y, z1), (x0, y, z1)], [(0, 1, 2, 3)], mat, parent)

def cyl(name, r, h, loc, mat, seg=16, rot=(0, 0, 0), parent=None, r2=None, smooth_shade=True):
    me = bpy.data.meshes.new(name); bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, segments=seg, radius1=r, radius2=r if r2 is None else r2, depth=h)
    bm.to_mesh(me); bm.free()
    if smooth_shade:
        for p in me.polygons: p.use_smooth = True
    o = link(bpy.data.objects.new(name, me)); o.location = loc; o.rotation_euler = rot
    if mat: o.data.materials.append(mat)
    if parent: o.parent = parent
    return o

def sphere(name, r, loc, mat, sub=3, scale=(1, 1, 1), parent=None, smooth_shade=True):
    me = bpy.data.meshes.new(name); bm = bmesh.new(); bmesh.ops.create_icosphere(bm, subdivisions=sub, radius=r)
    bm.to_mesh(me); bm.free()
    for p in me.polygons: p.use_smooth = smooth_shade
    o = link(bpy.data.objects.new(name, me)); o.location = loc; o.scale = scale
    if mat: o.data.materials.append(mat)
    if parent: o.parent = parent
    return o

def uvsphere_mesh(name, r, seg=20, rings=10):
    me = bpy.data.meshes.new(name); bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=seg, v_segments=rings, radius=r)
    bm.to_mesh(me); bm.free()
    for p in me.polygons: p.use_smooth = True
    return me

def capsule(name, r, L, mat, parent=None, down=True, seg=16, rings=10, scale=(1, 1, 1), loc=(0, 0, 0)):
    """capsule from +r to -(L+r) along z (down=True) or -r..L+r (down=False)"""
    me = uvsphere_mesh(name, r, seg, rings)
    for v in me.vertices:
        if down and v.co.z < 0: v.co.z -= L
        if not down and v.co.z > 0: v.co.z += L
    o = link(bpy.data.objects.new(name, me)); o.data.materials.append(mat); o.scale = scale; o.location = loc
    if parent: o.parent = parent
    return o

def prism_xz(name, poly, y0, y1, mat=None, parent=None):
    """extrude a simple polygon given in (x,z) along y from y0 to y1"""
    n = len(poly)
    verts = [(x, y0, z) for x, z in poly] + [(x, y1, z) for x, z in poly]
    # orientation: make front face (y0) face -y
    area = sum(poly[i][0] * poly[(i + 1) % n][1] - poly[(i + 1) % n][0] * poly[i][1] for i in range(n))
    front = list(range(n)) if area > 0 else list(reversed(range(n)))
    back = [i + n for i in reversed(front)]
    faces = [tuple(front), tuple(back)]
    for k in range(n):
        a, b = front[k], front[(k + 1) % n]
        faces.append((a, a + n, b + n, b)[::-1])
    o = mesh_obj(name, verts, faces, mat, parent)
    # make normals consistent
    bm = bmesh.new(); bm.from_mesh(o.data); bmesh.ops.recalc_face_normals(bm, faces=bm.faces); bm.to_mesh(o.data); bm.free()
    return o

def tube_path(name, pts, r, mat, parent=None, seg=12, closed=False):
    """round tube along a 3D polyline via a bevelled curve"""
    cu = bpy.data.curves.new(name, "CURVE"); cu.dimensions = "3D"; cu.bevel_depth = r; cu.bevel_resolution = 3
    cu.use_fill_caps = True
    sp = cu.splines.new("POLY"); sp.points.add(len(pts) - 1)
    for i, p in enumerate(pts): sp.points[i].co = (p[0], p[1], p[2], 1.0)
    sp.use_cyclic_u = closed
    o = link(bpy.data.objects.new(name, cu)); o.data.materials.append(mat)
    if parent: o.parent = parent
    return o

def smooth_path(name, pts, r, mat, parent=None, res=10):
    """tube along a smooth bezier through points"""
    cu = bpy.data.curves.new(name, "CURVE"); cu.dimensions = "3D"; cu.bevel_depth = r; cu.bevel_resolution = 4
    cu.use_fill_caps = True; cu.resolution_u = res
    sp = cu.splines.new("BEZIER"); sp.bezier_points.add(len(pts) - 1)
    for i, p in enumerate(pts):
        bp = sp.bezier_points[i]; bp.co = p; bp.handle_left_type = "AUTO"; bp.handle_right_type = "AUTO"
    o = link(bpy.data.objects.new(name, cu)); o.data.materials.append(mat)
    if parent: o.parent = parent
    return o

def ribbon_xz(name, pts, width, y, mat, parent=None):
    """flat ribbon on the plane y (facing -y) following polyline pts=[(x,z),...]; rounded joints."""
    verts, faces = [], []
    hw = width / 2
    for i in range(len(pts) - 1):
        (x0, z0), (x1, z1) = pts[i], pts[i + 1]
        dx, dz = x1 - x0, z1 - z0; L = math.hypot(dx, dz) or 1e-6
        nx, nz = -dz / L * hw, dx / L * hw
        b = len(verts)
        verts += [(x0 - nx, y, z0 - nz), (x1 - nx, y, z1 - nz), (x1 + nx, y, z1 + nz), (x0 + nx, y, z0 + nz)]
        faces.append((b, b + 1, b + 2, b + 3))
    for (x, z) in pts:
        b = len(verts); verts.append((x, y, z)); n = 14
        for k in range(n): a = k / n * math.tau; verts.append((x + math.cos(a) * hw, y, z + math.sin(a) * hw))
        for k in range(n): faces.append((b, b + 1 + k, b + 1 + (k + 1) % n))
    o = mesh_obj(name, verts, faces, mat, parent)
    for p in o.data.polygons:
        if p.normal.y > 0: p.flip()
    return o

def arrow_obj(name, length, mat, width=0.28, head_len=0.45, head_w=0.62, thick=0.14, parent=None):
    """flat-extruded arrow pointing +x in the XZ plane, tail at origin"""
    L = length; hl = min(head_len, L * 0.6); sw = width / 2; hw = head_w / 2
    poly = [(0, -sw), (L - hl, -sw), (L - hl, -hw), (L, 0), (L - hl, hw), (L - hl, sw), (0, sw)]
    o = prism_xz(name, poly, -thick / 2, thick / 2, mat, parent)
    m = o.modifiers.new("bev", "BEVEL"); m.width = 0.03; m.segments = 2
    return o

def set_vis(o, vis):
    """cheap hide: scale to ~0 (avoid re-sync of hide_render)"""
    if not vis: o.scale = (1e-4, 1e-4, 1e-4)

def iter_fcurves(idd):
    ad = getattr(idd, "animation_data", None)
    if not ad or not ad.action: return []
    act = ad.action
    if hasattr(act, "fcurves"): return list(act.fcurves)
    out = []
    for layer in act.layers:
        for strip in layer.strips:
            for cb in strip.channelbags: out += list(cb.fcurves)
    return out

# ------------------------------------------------------------------ node helper
class NT:
    def __init__(self, name, blended=False):
        self.m = bpy.data.materials.new(name)
        try: self.m.use_nodes = True
        except Exception: pass
        if blended:
            try: self.m.surface_render_method = "BLENDED"
            except Exception: pass
        self.nt = self.m.node_tree; self.L = self.nt.links
        for n in list(self.nt.nodes): self.nt.nodes.remove(n)
        self.out = self.nt.nodes.new("ShaderNodeOutputMaterial")
        self._oi = None; self._geo = None; self._tc = None
    def n(self, t, **kw):
        node = self.nt.nodes.new(t)
        for k, v in kw.items(): setattr(node, k, v)
        return node
    def link(self, a, b): self.L.new(a, b)
    def _in(self, node, i, v):
        if isinstance(v, (int, float)): node.inputs[i].default_value = v
        elif isinstance(v, tuple): node.inputs[i].default_value = v
        else: self.link(v, node.inputs[i])
    def math(self, op, a, b=None, c=None, clamp_=False):
        node = self.n("ShaderNodeMath", operation=op); node.use_clamp = clamp_
        for i, v in enumerate((a, b, c)):
            if v is None: continue
            self._in(node, i, v)
        return node.outputs[0]
    def ramp(self, fac, stops, interp="LINEAR"):
        r = self.n("ShaderNodeValToRGB"); r.color_ramp.interpolation = interp
        el = r.color_ramp.elements
        el[0].position, el[0].color = stops[0][0], stops[0][1]
        el[1].position, el[1].color = stops[-1][0], stops[-1][1]
        for p, c in stops[1:-1]:
            e = el.new(p); e.color = c
        self.link(fac, r.inputs[0]); return r.outputs[0]
    def noise(self, vec, scale, detail=6, rough=0.5, dist=0.0, dims="3D", w=None):
        t = self.n("ShaderNodeTexNoise", noise_dimensions=dims)
        t.inputs["Scale"].default_value = scale; t.inputs["Detail"].default_value = detail
        t.inputs["Roughness"].default_value = rough; t.inputs["Distortion"].default_value = dist
        if vec is not None: self.link(vec, t.inputs["Vector"])
        if w is not None: self._in(t, t.inputs.find("W"), w)
        return t
    def voronoi(self, vec, scale, feature="F1", rand=1.0, dims="3D", w=None):
        t = self.n("ShaderNodeTexVoronoi", feature=feature, voronoi_dimensions=dims); t.inputs["Scale"].default_value = scale
        try: t.inputs["Randomness"].default_value = rand
        except Exception: pass
        if vec is not None: self.link(vec, t.inputs["Vector"])
        if w is not None: self._in(t, t.inputs.find("W"), w)
        return t
    def combine(self, x, y, z=0.0):
        c = self.n("ShaderNodeCombineXYZ")
        for i, v in enumerate((x, y, z)): self._in(c, i, v)
        return c.outputs[0]
    def sep(self, vec):
        s = self.n("ShaderNodeSeparateXYZ"); self.link(vec, s.inputs[0]); return s.outputs
    def sepc(self, col):
        s = self.n("ShaderNodeSeparateColor"); self.link(col, s.inputs[0]); return s.outputs
    def mixc(self, fac, a, b, blend="MIX"):
        m = self.n("ShaderNodeMix", data_type="RGBA", blend_type=blend)
        self._in(m, 0, fac)
        for idx, v in ((6, a), (7, b)): self._in(m, idx, v)
        return m.outputs[2]
    def mixf(self, fac, a, b):
        m = self.n("ShaderNodeMix", data_type="FLOAT")
        for idx, v in ((0, fac), (2, a), (3, b)): self._in(m, idx, v)
        return m.outputs[0]
    def bsdf(self, color, rough=0.9, normal=None, alpha=None, emit=None, estr=0.0, spec=0.25, connect=True):
        b = self.n("ShaderNodeBsdfPrincipled")
        self._in(b, b.inputs.find("Base Color"), color)
        self._in(b, b.inputs.find("Roughness"), rough)
        try: b.inputs["Specular IOR Level"].default_value = spec
        except Exception: pass
        if normal is not None: self.link(normal, b.inputs["Normal"])
        if alpha is not None: self._in(b, b.inputs.find("Alpha"), alpha)
        if emit is not None:
            self._in(b, b.inputs.find("Emission Color"), emit); self._in(b, b.inputs.find("Emission Strength"), estr)
        if connect: self.link(b.outputs[0], self.out.inputs[0])
        return b
    def bump(self, h, strength, dist=0.1):
        b = self.n("ShaderNodeBump"); self._in(b, b.inputs.find("Strength"), strength); b.inputs["Distance"].default_value = dist
        self.link(h, b.inputs["Height"]); return b.outputs[0]
    def objinfo(self):
        if self._oi is None: self._oi = self.n("ShaderNodeObjectInfo")
        return self._oi
    def param(self, i):
        """object colour channel i (0..3) as float — per-object animatable uniform"""
        oi = self.objinfo()
        if i == 3: return oi.outputs["Alpha"]
        if not hasattr(self, "_pc"): self._pc = self.sepc(oi.outputs["Color"])
        return self._pc[i]
    def pos(self):
        if self._geo is None: self._geo = self.n("ShaderNodeNewGeometry")
        return self.sep(self._geo.outputs["Position"])
    def geo(self):
        if self._geo is None: self._geo = self.n("ShaderNodeNewGeometry")
        return self._geo
    def tc(self):
        if self._tc is None: self._tc = self.n("ShaderNodeTexCoord")
        return self._tc
    def sstep(self, e0, e1, x):
        """smoothstep from e0 to e1 (scalars or sockets)"""
        u = self.math("DIVIDE", self.math("SUBTRACT", x, e0), self.math("SUBTRACT", e1, e0))
        u = self.math("MINIMUM", self.math("MAXIMUM", u, 0.0), 1.0)
        return self.math("MULTIPLY", self.math("MULTIPLY", u, u), self.math("SUBTRACT", 3.0, self.math("MULTIPLY", u, 2.0)))

def flat(name, rgb, rough=0.85, emit=None, estr=0.0, spec=0.25, alpha=None):
    t = NT(name, blended=alpha is not None)
    t.bsdf(srgb(*rgb), rough, emit=srgb(*emit) if emit else None, estr=estr, spec=spec, alpha=alpha)
    return t.m

def load_img(name, noncolor=False):
    im = bpy.data.images.load(os.path.join(TEXDIR, name), check_existing=True)
    if noncolor: im.colorspace_settings.name = "Non-Color"
    return im
def img_node(t, img, vec, interp="Linear"):
    n = t.n("ShaderNodeTexImage"); n.image = img; n.interpolation = interp; n.extension = "REPEAT"
    t.link(vec, n.inputs["Vector"]); return n

# ================================================================== the set: her kitchen, the hall, the bathroom (Poly Haven props + PBR surfaces, tiles)
import glob
def _tex(name, kind, res):
    for r in (res, "2k", "1k", "4k"):
        f = glob.glob(os.path.join(PH, "textures", name, f"{name}_{kind}_{r}.jpg"))
        if f: return f[0]
    return None
_IMG = {}
def _img(path, noncolor=False):
    if path in _IMG: return _IMG[path]
    im = bpy.data.images.load(path, check_existing=True)
    if noncolor: im.colorspace_settings.name = "Non-Color"
    _IMG[path] = im; return im
def pbr(name, tex, res="1k", tint=None, rough_mul=1.0, rough_add=0.0, nstr=1.0, spec=0.5, metal=None, tint_param=False, desat=None):
    """Poly Haven PBR material on the UV map: diffuse (x tint), normal (GL), roughness (arm.g or rough).
    tint_param: object colour RGB multiplies the colour (soaked towels go dark)"""
    t = NT(name, blended=False); uv = t.n("ShaderNodeUVMap"); uv.uv_map = "UVMap"
    dp = _tex(tex, "diff", res)
    if dp:
        d = t.n("ShaderNodeTexImage"); d.image = _img(dp); t.link(uv.outputs[0], d.inputs[0]); col = d.outputs[0]
        if desat:                                                         # grey the texture (its mean luminance -> 1), then tint: keeps the weave, drops its colour
            bwn = t.n("ShaderNodeRGBToBW"); t.link(col, bwn.inputs[0]); v = t.math("MINIMUM", t.math("DIVIDE", bwn.outputs[0], desat), 1.5)
            col = t.mixc(1.0, srgb(*(tint or (230, 230, 230))), v, "MULTIPLY")
        elif tint is not None: col = t.mixc(1.0, col, srgb(*tint), "MULTIPLY")
    else: col = srgb(*(tint or (200, 200, 200)))
    if tint_param: col = t.mixc(1.0, col, t.objinfo().outputs["Color"], "MULTIPLY")
    rp = _tex(tex, "arm", res); rough = None; met = None
    if rp:
        a = t.n("ShaderNodeTexImage"); a.image = _img(rp, True); t.link(uv.outputs[0], a.inputs[0]); ch = t.sepc(a.outputs[0]); rough = ch[1]; met = ch[2]
    if rough is not None: rough = t.math("ADD", t.math("MULTIPLY", rough, rough_mul), rough_add)
    else: rough = 0.7
    nm = None; npth = _tex(tex, "nor_gl", res)
    if npth:
        ni = t.n("ShaderNodeTexImage"); ni.image = _img(npth, True); t.link(uv.outputs[0], ni.inputs[0])
        nmn = t.n("ShaderNodeNormalMap"); nmn.inputs["Strength"].default_value = nstr; t.link(ni.outputs[0], nmn.inputs["Color"]); nm = nmn.outputs[0]
    b = t.bsdf(col, rough, nm, spec=spec)
    if metal is not None: b.inputs["Metallic"].default_value = metal
    return t.m
def tile_mat(name, tw, th, rgb, grout, rough=0.1, offset=0.0, var=0.05, mortar=0.0035, bump=0.6, coat=0.0):
    """glazed tiles on the UV map (UV in metres): tw x th tiles, grout lines, a little colour variation per tile"""
    t = NT(name); uv = t.n("ShaderNodeUVMap"); uv.uv_map = "UVMap"
    br = t.n("ShaderNodeTexBrick"); br.offset = offset; br.offset_frequency = 2; br.squash = 1.0; br.squash_frequency = 2
    t.link(uv.outputs[0], br.inputs["Vector"]); br.inputs["Scale"].default_value = 1.0; br.inputs["Mortar Size"].default_value = mortar
    br.inputs["Mortar Smooth"].default_value = 0.25; br.inputs["Bias"].default_value = 0.0
    br.inputs["Brick Width"].default_value = tw; br.inputs["Row Height"].default_value = th
    c1 = srgb(*rgb); c2 = srgb(*[max(0, min(255, int(v * (1 - var)))) for v in rgb])
    br.inputs["Color1"].default_value = c1; br.inputs["Color2"].default_value = c2; br.inputs["Mortar"].default_value = srgb(*grout)
    fac = br.outputs["Fac"]
    n = t.noise(uv.outputs[0], 3.0, 4, 0.5)
    r = t.mixf(fac, rough, 0.85); r = t.math("ADD", r, t.math("MULTIPLY", n.outputs["Fac"], 0.06))
    nb = t.bump(t.math("SUBTRACT", 1.0, fac), bump, 0.003)
    b = t.bsdf(br.outputs["Color"], r, nb, spec=0.55)
    if coat > 0:
        try: b.inputs["Coat Weight"].default_value = coat; b.inputs["Coat Roughness"].default_value = 0.05
        except Exception: pass
    return t.m

def uv_box(o, s=1.0, rot=False):
    """box-projected UVs in object space (s = tiles per metre)"""
    me = o.data
    if not me.uv_layers: me.uv_layers.new(name="UVMap")
    uvl = me.uv_layers.active.data
    for p in me.polygons:
        n = p.normal; ax = max(range(3), key=lambda i: abs(n[i]))
        for li in p.loop_indices:
            v = me.vertices[me.loops[li].vertex_index].co
            u, w = ((v.y, v.z) if ax == 0 else (v.x, v.z) if ax == 1 else (v.x, v.y))
            uvl[li].uv = (w * s, u * s) if rot else (u * s, w * s)
    return o
def slab(name, x0, x1, y0, y1, z0, z1, mat, s=1.0, parent=None, rot=False):
    o = box(name, x0, x1, y0, y1, z0, z1, mat, parent); uv_box(o, s, rot); return o
PH_INFO = {}
def ph(name, loc, yaw=0.0, scale=1.0, res="1k", parent=None, rot=None):
    """import a Poly Haven glTF model under an empty at loc (yaw about z)"""
    fs = glob.glob(os.path.join(PH, "models", name, f"{name}_{res}.gltf")) or glob.glob(os.path.join(PH, "models", name, "*.gltf"))
    before = set(bpy.data.objects); bpy.ops.import_scene.gltf(filepath=fs[0]); new = [o for o in bpy.data.objects if o not in before]
    root = empty("PH_" + name, loc, parent); root.rotation_euler = (0, 0, yaw) if rot is None else rot; root.scale = (scale, scale, scale)
    for o in new:
        for c in list(o.users_collection): c.objects.unlink(o)
        col.objects.link(o)
        if o.parent is None: o.parent = root
    PH_INFO[root.name] = new
    for o in list(new):
        if "cloth" in o.name.lower() and name == "dining_table": o.scale = (0, 0, 0); o.hide_render = True; o.hide_viewport = True   # no table cloth
    return root
def wall_with_holes(name, axis, c0, c1, a0, a1, z0, z1, holes, mat, s=0.6):
    """a wall slab across 'a' (a0..a1) between z0..z1, thickness c0..c1 along the other axis; holes = [(a0, a1, z0, z1)]"""
    cuts = sorted({a0, a1} | {h[0] for h in holes if a0 < h[0] < a1} | {h[1] for h in holes if a0 < h[1] < a1}); objs = []
    for u0, u1 in zip(cuts[:-1], cuts[1:]):
        zs = [(z0, z1)]
        for (h0, h1, hz0, hz1) in holes:
            if h0 <= u0 and u1 <= h1: zs = [(z0, min(hz0, z1)), (max(hz1, z0), z1)]
        for k, (za, zb) in enumerate(zs):
            if zb - za < 1e-3: continue
            if axis == "x": objs.append(slab(f"{name}{u0:.2f}_{k}", c0, c1, u0, u1, za, zb, mat, s))
            else: objs.append(slab(f"{name}{u0:.2f}_{k}", u0, u1, c0, c1, za, zb, mat, s))
    return objs
def banded_wall(name, axis, c0, c1, a0, a1, holes, m_low, m_high, zb=1.2, cap=None):
    """tiles up to zb, paint above (+ an optional cap rail at zb)"""
    wall_with_holes(name + "L", axis, c0, c1, a0, a1, 0.0, zb, holes, m_low, 1.0)
    wall_with_holes(name + "H", axis, c0, c1, a0, a1, zb, CEIL, holes, m_high, 0.6)


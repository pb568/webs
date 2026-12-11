# Realistic people: Microsoft Rocketbox avatars (MIT licence) driven by the same joint-empty rig as person.Person.
# The procedural poses keep writing rotations onto the joint empties; every Bip01 bone copies the world transform of an
# "offset" empty parented to its joint, so the skinned avatar follows the old mannequin's motion one-to-one.
import os, math
import bpy
from mathutils import Matrix, Vector
from common import *
from person import Person

ASSETS = os.path.join(os.path.dirname(HERE), "assets", "rocketbox")
FOOT_H = 0.955                       # pelvis height above the soles (same as the mannequin)
SSS_SCALE = 1.0                      # set 0 to drop subsurface scattering (render-time test)
HAIR_ALPHA = True                    # see-through hair cards (False: opaque, render-time test)
NORMAL_MAPS = True
CAST_SHADOW = True
# mannequin "L" sits at -x, which is the avatar's anatomical right (both face -y)
SIDE = {"L": "R", "R": "L"}
def _bones_for(j):
    if j == "pel": return ["Bip01 Pelvis"]
    if j == "spine": return ["Bip01 Spine"]
    if j == "chest": return ["Bip01 Spine1", "Bip01 L Clavicle", "Bip01 R Clavicle"]
    if j == "neck": return ["Bip01 Neck"]
    if j == "head": return ["Bip01 Head"]
    k, s = j[:2], SIDE[j[2]]
    return [{"sh": f"Bip01 {s} UpperArm", "el": f"Bip01 {s} Forearm", "ha": f"Bip01 {s} Hand",
             "hi": f"Bip01 {s} Thigh", "kn": f"Bip01 {s} Calf", "an": f"Bip01 {s} Foot"}[k]]
JOINTS = ["pel", "spine", "chest", "neck", "head"] + [k + s for s in ("L", "R") for k in ("sh", "el", "ha", "hi", "kn", "an")]
JPARENT = {"pel": None, "spine": "pel", "chest": "spine", "neck": "chest", "head": "neck"}
for s in ("L", "R"):
    JPARENT.update({"sh" + s: "chest", "el" + s: "sh" + s, "ha" + s: "el" + s, "hi" + s: "pel", "kn" + s: "hi" + s, "an" + s: "kn" + s})

def _img(path, noncolor=False):
    im = bpy.data.images.load(path, check_existing=True)
    if noncolor: im.colorspace_settings.name = "Non-Color"
    return im

def _recolor(N, L, src, cloth, keep_red=False, shade_rng=None):
    """re-dye the clothes in a body texture: every pixel that isn't skin becomes `cloth` (linear rgb), keeping the folds.
    keep_red keeps strongly saturated reds (the hero's red shirt)."""
    hsv = N.new("ShaderNodeSeparateColor"); hsv.mode = "HSV"; L.new(src, hsv.inputs[0])
    def mr(x, a0, a1, b0=0.0, b1=1.0):
        m = N.new("ShaderNodeMapRange"); m.clamp = True; m.interpolation_type = "SMOOTHSTEP"
        for i, v in ((1, a0), (2, a1), (3, b0), (4, b1)): m.inputs[i].default_value = v
        L.new(x, m.inputs[0]); return m.outputs[0]
    def mul(a, b):
        m = N.new("ShaderNodeMath"); m.operation = "MULTIPLY"; L.new(a, m.inputs[0])
        if isinstance(b, float): m.inputs[1].default_value = b
        else: L.new(b, m.inputs[1])
        return m.outputs[0]
    h, sat, val = hsv.outputs[0], hsv.outputs[1], hsv.outputs[2]
    skin = mul(mul(mul(mr(h, 0.0, 0.025), mr(h, 0.14, 0.11)), mul(mr(sat, 0.12, 0.2), mr(sat, 0.7, 0.6))), mr(val, 0.3, 0.42))
    keep = skin
    if keep_red:
        red = mul(mul(mr(sat, 0.55, 0.7), mr(val, 0.2, 0.3)), mr(h, 0.06, 0.03))
        mx = N.new("ShaderNodeMath"); mx.operation = "MAXIMUM"; L.new(skin, mx.inputs[0]); L.new(red, mx.inputs[1]); keep = mx.outputs[0]
    shade = mr(val, *(shade_rng or (0.0, 0.85, 0.32, 1.15)))      # shade_rng: a narrower range = a uniform
    cc = N.new("ShaderNodeCombineColor"); L.new(shade, cc.inputs[0]); L.new(shade, cc.inputs[1]); L.new(shade, cc.inputs[2])
    dye = N.new("ShaderNodeMix"); dye.data_type = "RGBA"; dye.blend_type = "MULTIPLY"; dye.inputs[0].default_value = 1.0
    dye.inputs[6].default_value = (cloth[0], cloth[1], cloth[2], 1.0); L.new(cc.outputs[0], dye.inputs[7])
    out = N.new("ShaderNodeMix"); out.data_type = "RGBA"; L.new(keep, out.inputs[0]); L.new(dye.outputs[2], out.inputs[6]); L.new(src, out.inputs[7])
    return out.outputs[2]

def _hueshift(N, L, src, dh, smin, sat_mul=1.1):
    """turn only the strongly coloured clothes (saturation > smin) round the colour wheel by dh: a blue tee -> red, the jeans stay jeans"""
    hsv = N.new("ShaderNodeSeparateColor"); hsv.mode = "HSV"; L.new(src, hsv.inputs[0])
    m = N.new("ShaderNodeMapRange"); m.clamp = True; m.interpolation_type = "SMOOTHSTEP"
    for i, v in ((1, smin - 0.08), (2, smin), (3, 0.0), (4, 1.0)): m.inputs[i].default_value = v
    L.new(hsv.outputs[1], m.inputs[0])
    def win(x, a0, a1, b1, b0):                                     # 1 inside a1..b1, easing to 0 at a0 / b0
        u = N.new("ShaderNodeMapRange"); u.clamp = True; u.interpolation_type = "SMOOTHSTEP"
        for i, v in ((1, a0), (2, a1), (3, 0.0), (4, 1.0)): u.inputs[i].default_value = v
        d = N.new("ShaderNodeMapRange"); d.clamp = True; d.interpolation_type = "SMOOTHSTEP"
        for i, v in ((1, b0), (2, b1), (3, 0.0), (4, 1.0)): d.inputs[i].default_value = v
        L.new(x, u.inputs[0]); L.new(x, d.inputs[0])
        mm = N.new("ShaderNodeMath"); mm.operation = "MULTIPLY"; L.new(u.outputs[0], mm.inputs[0]); L.new(d.outputs[0], mm.inputs[1]); return mm.outputs[0]
    hw = win(hsv.outputs[0], 0.45, 0.52, 0.74, 0.8)                 # only blues (never skin)
    mk = N.new("ShaderNodeMath"); mk.operation = "MULTIPLY"; L.new(m.outputs[0], mk.inputs[0]); L.new(hw, mk.inputs[1])
    hs = N.new("ShaderNodeHueSaturation"); hs.inputs["Hue"].default_value = (0.5 + dh) % 1.0; hs.inputs["Saturation"].default_value = sat_mul
    L.new(src, hs.inputs["Color"])
    out = N.new("ShaderNodeMix"); out.data_type = "RGBA"; L.new(mk.outputs[0], out.inputs[0]); L.new(src, out.inputs[6]); L.new(hs.outputs["Color"], out.inputs[7])
    return out.outputs[2]
def _material(name, tex, kind, sss=0.0, cloth=None, keep_red=False, shade_rng=None, hue=None):
    """Rocketbox texture set -> principled. kind: body | head | opacity"""
    m = bpy.data.materials.new(name); m.use_nodes = True; nt = m.node_tree; N = nt.nodes; L = nt.links
    N.clear()
    out = N.new("ShaderNodeOutputMaterial"); bs = N.new("ShaderNodeBsdfPrincipled")
    L.new(bs.outputs[0], out.inputs[0])
    if kind == "opacity":
        t = N.new("ShaderNodeTexImage"); t.image = _img(tex["opacity"])
        L.new(t.outputs["Color"], bs.inputs["Base Color"])
        if HAIR_ALPHA: L.new(t.outputs["Alpha"], bs.inputs["Alpha"])
        bs.inputs["Roughness"].default_value = 0.55
        try: m.surface_render_method = "DITHERED"
        except Exception: pass
        m.use_backface_culling = False
        return m
    c = N.new("ShaderNodeTexImage"); c.image = _img(tex[kind + "_color"])
    if hue is not None and kind == "body": L.new(_hueshift(N, L, c.outputs["Color"], *hue), bs.inputs["Base Color"])
    elif cloth is not None and kind == "body": L.new(_recolor(N, L, c.outputs["Color"], cloth, keep_red, shade_rng), bs.inputs["Base Color"])
    else: L.new(c.outputs["Color"], bs.inputs["Base Color"])
    nm = N.new("ShaderNodeTexImage"); nm.image = _img(tex[kind + "_normal"], True)
    nn = N.new("ShaderNodeNormalMap"); nn.inputs["Strength"].default_value = 0.7
    L.new(nm.outputs["Color"], nn.inputs["Color"])
    if NORMAL_MAPS: L.new(nn.outputs[0], bs.inputs["Normal"])
    sp = N.new("ShaderNodeTexImage"); sp.image = _img(tex[kind + "_specular"], True)
    mr = N.new("ShaderNodeMapRange"); mr.inputs[1].default_value = 0.0; mr.inputs[2].default_value = 0.45
    mr.inputs[3].default_value = 0.82; mr.inputs[4].default_value = 0.38
    L.new(sp.outputs["Color"], mr.inputs[0]); L.new(mr.outputs[0], bs.inputs["Roughness"])
    bs.inputs["Specular IOR Level"].default_value = 0.35
    sss *= SSS_SCALE
    if sss > 0:
        bs.inputs["Subsurface Weight"].default_value = sss
        bs.inputs["Subsurface Radius"].default_value = (1.0, 0.35, 0.2)
        bs.inputs["Subsurface Scale"].default_value = 0.012
    return m

class RealPerson(Person):
    """drop-in replacement for Person: same joints (self.j), same pose API, realistic skinned body."""
    def __init__(self, name, avatar, pack=None, size=1.0, cloth=None, keep_red=False, shade_rng=None, hue=None, part_cloth=None, **_ignored):
        self.name = name; self.shown = True
        d = os.path.join(ASSETS, avatar)
        before = set(bpy.data.objects)
        bpy.ops.import_scene.fbx(filepath=os.path.join(d, avatar + ".fbx"))
        new = [o for o in bpy.data.objects if o not in before]
        arm = [o for o in new if o.type == "ARMATURE"][0]; body = [o for o in new if o.type == "MESH"][0]
        for o in new:
            if o not in (arm, body): bpy.data.objects.remove(o)
        arm.name = name + "_Rig"; body.name = name + "_Body"
        for b in arm.data.bones:                         # children use "Bip02 ..." -- unify (renames vertex groups too)
            if b.name.startswith("Bip0") and not b.name.startswith("Bip01"): b.name = "Bip01" + b.name[5:]
        self.arm, self.body = arm, body
        for o in (arm, body):
            for c in o.users_collection: c.objects.unlink(o)
            col.objects.link(o)
        # ---- materials
        files = os.listdir(d); tex = {}
        for f in files:
            for key in ("body_color", "body_normal", "body_specular", "head_color", "head_normal", "head_specular", "opacity_color"):
                if f.endswith(key + ".jpg") or f.endswith(key + ".png"): tex[key if key != "opacity_color" else "opacity"] = os.path.join(d, f)
        for key in ("body_color", "body_normal", "body_specular", "head_color", "head_normal", "head_specular"):     # Professions packs: *_color_acu.jpg
            if key not in tex:
                alt = sorted(f for f in files if (key + "_") in f and f.endswith((".jpg", ".png")) and "blonde" not in f)
                if alt: tex[key] = os.path.join(d, alt[0])
        PARTS = ("helmet", "equipment", "tools", "combat_knife", "pistol")
        for i, slot in enumerate(body.material_slots):
            nm = slot.material.name if slot.material else ""
            part = next((p_ for p_ in PARTS if p_ in nm), None)
            if part:                                     # extra kit (helmet, vest, tool belt, holster): its own texture set
                pt = {}
                for f in files:
                    for k2 in ("color", "normal", "specular"):
                        if f"_{part}_{k2}" in f and f.endswith((".jpg", ".png")): pt["body_" + k2] = os.path.join(d, f)
                if len(pt) == 3:
                    pc = part_cloth if part in ("helmet", "equipment") else None
                    body.material_slots[i].material = _material(f"{name}_{part}", pt, "body", sss=0.0, cloth=pc, shade_rng=shade_rng)
                    continue
            kind = "opacity" if "opacity" in nm else ("head" if "head" in nm else "body")
            if kind == "opacity" and "opacity" not in tex: kind = "head"
            body.material_slots[i].material = _material(f"{name}_{kind}", tex, kind, sss=0.12 if kind == "head" else 0.03, cloth=cloth, keep_red=keep_red, shade_rng=shade_rng, hue=hue)
        body.visible_shadow = CAST_SHADOW
        # see-through hair cards go to their own object that casts no shadow: transparent shadows were ~2x the render time
        hi = {i for i, sl in enumerate(body.material_slots) if sl.material and sl.material.name.endswith("_opacity")}
        self.hair = None
        if hi:
            import bmesh as _bm
            hair = body.copy(); hair.data = body.data.copy(); hair.name = name + "_Hair"; col.objects.link(hair)
            for ob, keep in ((body, False), (hair, True)):
                bm = _bm.new(); bm.from_mesh(ob.data)
                _bm.ops.delete(bm, geom=[f for f in bm.faces if (f.material_index in hi) != keep], context="FACES")
                bm.to_mesh(ob.data); bm.free(); ob.data.update()
            hair.visible_shadow = False; self.hair = hair
        # ---- normalise size: pelvis FOOT_H above the soles, pelvis at the origin
        bpy.context.view_layer.update()
        B = arm.data.bones
        pel = arm.matrix_world @ B["Bip01 Pelvis"].head_local
        sole = min((body.matrix_world @ v.co).z for v in body.data.vertices)
        self.foot_h = (pel.z - sole) * size                # pelvis height above the soles (natural size, x size)
        arm.scale = arm.scale * size; bpy.context.view_layer.update()
        pel = arm.matrix_world @ B["Bip01 Pelvis"].head_local
        arm.location = arm.location - pel; bpy.context.view_layer.update()
        AW = arm.matrix_world.copy(); AWi = AW.inverted(); A3i = AW.to_3x3().inverted()
        # ---- neutral pose (mannequin rest): arms hang down, legs straight, feet flat; armature space matrices
        rest = {b.name: b.matrix_local.copy() for b in B}
        M = {}
        def aim(b, child_head_rest, target_world):
            h = M[b.name].translation
            c = M[b.name] @ (rest[b.name].inverted() @ child_head_rest)
            q = (c - h).rotation_difference(A3i @ Vector(target_world))
            M[b.name] = Matrix.Translation(h) @ q.to_matrix().to_4x4() @ Matrix.Translation(-h) @ M[b.name]
        order = []
        def walk_b(b):
            order.append(b); [walk_b(c) for c in b.children]
        for b in B:
            if b.parent is None: walk_b(b)
        for b in order:
            M[b.name] = (M[b.parent.name] @ rest[b.parent.name].inverted() @ rest[b.name]) if b.parent else rest[b.name].copy()
            n = b.name
            for side, sx in (("L", 1.0), ("R", -1.0)):
                if n == f"Bip01 {side} UpperArm": aim(b, B[f"Bip01 {side} Forearm"].head_local, (sx * 0.12, 0.02, -1))
                elif n == f"Bip01 {side} Forearm": aim(b, B[f"Bip01 {side} Hand"].head_local, (sx * 0.05, -0.06, -1))
                elif n == f"Bip01 {side} Hand": aim(b, B[f"Bip01 {side} Finger2"].head_local, (sx * 0.02, -0.03, -1))
                elif n == f"Bip01 {side} Thigh": aim(b, B[f"Bip01 {side} Calf"].head_local, (sx * 0.035, 0.0, -1))
                elif n == f"Bip01 {side} Calf": aim(b, B[f"Bip01 {side} Foot"].head_local, (0.0, 0.03, -1))
                elif n == f"Bip01 {side} Foot":
                    h = M[n].translation; M[n] = Matrix.Translation(h) @ rest[n].to_3x3().to_4x4()
        W = {n: AW @ m for n, m in M.items()}
        # ---- joint empties at the neutral bone heads (root = pelvis), identity orientation like the mannequin
        self.root = empty(name + "Root"); self.j = {}
        for jn in JOINTS:
            p = self.root if JPARENT[jn] is None else self.j[JPARENT[jn]]
            wpos = W[_bones_for(jn)[0]].translation
            ppos = Vector((0, 0, 0)) if JPARENT[jn] is None else W[_bones_for(JPARENT[jn])[0]].translation
            self.j[jn] = empty(f"{name}_{jn}", wpos - ppos if JPARENT[jn] else wpos, p)
        self.j["pel"].location = (0, 0, 0)
        bpy.context.view_layer.update()
        # ---- offset empties + copy-transforms constraints
        for jn in JOINTS:
            J = self.j[jn]
            for bn in _bones_for(jn):
                o = link(bpy.data.objects.new(f"{name}_o_{bn[6:].replace(' ', '')}", None)); o.empty_display_size = 0.05
                o.parent = J; o.matrix_parent_inverse = Matrix.Identity(4)
                o.matrix_basis = J.matrix_world.inverted() @ W[bn]
                c = arm.pose.bones[bn].constraints.new("COPY_TRANSFORMS"); c.target = o
                c.owner_space = "WORLD"; c.target_space = "WORLD"
        for pb in arm.pose.bones:
            pb.rotation_mode = "XYZ"; pb.location = (0, 0, 0); pb.rotation_euler = (0, 0, 0); pb.scale = (1, 1, 1)
        arm.hide_render = True
        # ---- handy points (in joint space, neutral pose)
        def jl(jn, bn_point): return Vector(bn_point) - W[_bones_for(jn)[0]].translation
        self.grip = {}
        for s in ("L", "R"):
            sb = SIDE[s]; hand = W[f"Bip01 {sb} Hand"].translation; knuck = W[f"Bip01 {sb} Finger2"].translation
            self.grip[s] = jl("ha" + s, hand.lerp(knuck, 0.75) + Vector((0, -0.01, 0)))
        vs = [body.matrix_world @ v.co for v in body.data.vertices]
        self.head_top = max(v.z for v in vs)
        ch = W["Bip01 Spine1"].translation
        back = [v.y for v in vs if ch.z < v.z < ch.z + 0.3 and abs(v.x) < 0.1]
        self.back_y = max(back) if back else 0.15
        self.fingers = {s: [arm.pose.bones[b.name] for b in B if b.name.startswith(f"Bip01 {SIDE[s]} Finger")] for s in ("L", "R")}
        self.face = {k: arm.pose.bones[n] for k, n in (("blinkL", "Bip01 REyeBlinkTop"), ("blinkR", "Bip01 LEyeBlinkTop"),
                                                       ("jaw", "Bip01 MJaw")) if n in arm.pose.bones}
        self._neck_z = W["Bip01 Neck"].translation.z
        if pack: self._make_pack(pack, vs, ch)
        self.parts = [body] + ([self.hair] if self.hair else []) + [o for o in bpy.data.objects if o.name.startswith(name + "_pk")]

def _fabric(name, rgb, rough=0.9, scale=180.0, bump=0.25):
    m = flat(name, rgb, rough); nt = m.node_tree; N = nt.nodes
    bs = [n for n in N if n.type == "BSDF_PRINCIPLED"][0]
    tc = N.new("ShaderNodeTexCoord"); nz = N.new("ShaderNodeTexNoise"); nz.inputs["Scale"].default_value = scale
    nz.inputs["Detail"].default_value = 4.0; bp = N.new("ShaderNodeBump"); bp.inputs["Strength"].default_value = bump
    bp.inputs["Distance"].default_value = 0.002
    nt.links.new(tc.outputs["Object"], nz.inputs["Vector"]); nt.links.new(nz.outputs["Fac"], bp.inputs["Height"])
    nt.links.new(bp.outputs["Normal"], bs.inputs["Normal"])
    return m

def _soft_box(name, size, loc, mat, parent, bevel=0.03, sub=2):
    o = cbox(name, size, loc, mat, parent=parent, bevel=bevel)
    m = o.modifiers.new("sub", "SUBSURF"); m.levels = sub; m.render_levels = sub
    for p in o.data.polygons: p.use_smooth = True
    return o

def _make_pack(self, rgb, vs, ch):
    """hiker's rucksack on the chest joint: soft canvas body, lid, pocket, bedroll, shoulder straps"""
    name = self.name; J = self.j["chest"]
    M = _fabric(name + "_pkCanvas", rgb, 0.92); MS = _fabric(name + "_pkStrap", (44, 40, 36), 0.7, 260, 0.15)
    MR = _fabric(name + "_pkRoll", (70, 92, 128), 0.95, 120, 0.35)
    by = self.back_y - ch.y; cz = 0.10
    _soft_box(name + "_pkBody", (0.31, 0.18, 0.46), (0, by + 0.095, cz), M, J, 0.06)
    _soft_box(name + "_pkLid", (0.32, 0.2, 0.075), (0, by + 0.1, cz + 0.235), M, J, 0.03)
    _soft_box(name + "_pkPocket", (0.21, 0.07, 0.19), (0, by + 0.2, cz - 0.07), M, J, 0.025)
    _soft_box(name + "_pkBuckle", (0.05, 0.012, 0.11), (0, by + 0.207, cz + 0.17), MS, J, 0.004, 1)
    roll = cyl(name + "_pkRoll", 0.075, 0.37, (0, by + 0.13, cz - 0.3), MR, 20, rot=(0, math.pi / 2, 0), parent=J)
    for sx in (-1, 1):
        cyl(name + f"_pkTie{sx}", 0.079, 0.022, (sx * 0.1, by + 0.13, cz - 0.3), MS, 16, rot=(0, math.pi / 2, 0), parent=J)
    # shoulder straps hug the body: ray-cast the neutral-pose body around each shoulder
    from mathutils.bvhtree import BVHTree
    dg = bpy.context.evaluated_depsgraph_get(); ev = self.body.evaluated_get(dg); me = ev.to_mesh()
    skip = {i for i, sl in enumerate(self.body.material_slots) if sl.material and "opacity" in sl.material.name}
    vw = [self.body.matrix_world @ v.co for v in me.vertices]
    bvh = BVHTree.FromPolygons(vw, [tuple(p.vertices) for p in me.polygons if p.material_index not in skip])
    ev.to_mesh_clear()
    def hit(o, d):
        r = bvh.ray_cast(Vector(o), Vector(d).normalized())
        return r[0]
    for sx in (-1, 1):
        xs = sx * 0.105; O = Vector((xs, ch.y, self._neck_z - 0.04)); pts = [Vector((xs * 0.92, self.back_y + 0.03, ch.z + cz + 0.19))]
        for a in (75, 45, 20, 0, -20, -45, -70, -95, -115):
            d = Vector((0, math.sin(math.radians(a)), math.cos(math.radians(a))))
            h = hit(O + d * 0.45, -d)
            if h is not None: pts.append(h + d * 0.011)
        for dz in (0.16, 0.24):
            h = hit((xs * 1.06, ch.y - 0.5, O.z - dz), (0, 1, 0))
            if h is not None: pts.append(h + Vector((0, -0.011, 0)))
        pts = [p - ch for p in pts]
        tube_path(name + f"_pkStrap{sx}", [tuple(p) for p in pts], 0.011, MS, parent=J, seg=8)
RealPerson._make_pack = _make_pack

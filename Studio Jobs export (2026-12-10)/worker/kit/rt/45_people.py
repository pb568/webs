# ================================================================== people: skin pass, hand attach helpers, arm IK, poses (from Mom-Proof Door)
def _skin_pass():
    """softer, less shiny skin: big soft lights mirroring off faces wash them white"""
    for m in bpy.data.materials:
        if not m.use_nodes or not ("_head" in m.name or "_body" in m.name): continue
        nt = m.node_tree; bs = next((n for n in nt.nodes if n.bl_idname == "ShaderNodeBsdfPrincipled"), None)
        if bs is None: continue
        bs.inputs["Specular IOR Level"].default_value = LOOK["skin_spec"]
        for n in nt.nodes:
            if n.bl_idname == "ShaderNodeMapRange": n.inputs[4].default_value = LOOK["skin_rough"]
        if "_head" in m.name:
            bs.inputs["Subsurface Weight"].default_value = LOOK["skin_sss"]
            if abs(LOOK["skin_val"] - 1.0) > 1e-3 and bs.inputs["Base Color"].links:
                src = bs.inputs["Base Color"].links[0].from_socket
                hs = nt.nodes.new("ShaderNodeHueSaturation"); hs.inputs["Value"].default_value = LOOK["skin_val"]
                nt.links.new(src, hs.inputs["Color"]); nt.links.new(hs.outputs[0], bs.inputs["Base Color"])
def gseed(g, k=7): return zlib.crc32(g.name.encode()) % k

# ---------------------------------------------------------------- attaching things to hands
def _rot(z_dir, y_dir):
    z = Vector(z_dir).normalized(); y = Vector(y_dir).normalized(); x = y.cross(z).normalized(); y = z.cross(x)
    return Matrix((x, y, z)).transposed().to_4x4()
def _hand_mw(g, s="L"):
    j = g.p.j["ha" + s]; return j.matrix_world @ Matrix.Translation(g.p.grip[s])
def _hand(g, s="L"): return _hand_mw(g, s).translation
def _aim_m(p, fwd, up=(0, 0, 1)):
    """a prop matrix at p whose local -y points along fwd and local +z towards up"""
    f = Vector(fwd).normalized(); u = Vector(up)
    if abs(f.dot(u.normalized())) > 0.97: u = Vector((0, 0, 1)) if abs(f.z) < 0.9 else Vector((0, 1, 0))
    y = -f; x = y.cross(u).normalized(); z = x.cross(y)
    return Matrix.Translation(p) @ Matrix((x, y, z)).transposed().to_4x4()
def _set_mw(o, M, prev={}):
    loc, rot, _ = M.decompose(); e = rot.to_euler("XYZ", prev.get(o.name, Euler((0, 0, 0)))); prev[o.name] = e.copy()
    o.location = loc; o.rotation_euler = e; o.scale = (1, 1, 1)
def _vis(wins, t): return any(a <= t < b for a, b in wins)

# ---------------------------------------------------------------- two-bone arm IK: puts a hand's grip point on a target (after the keyed pose is applied)
def ik_arm(g, s, T, pole=None, w=1.0):
    if w <= 0.001: return
    sh = g.p.j["sh" + s]; el = g.p.j["el" + s]; ha = g.p.j["ha" + s]
    PM = sh.parent.matrix_world; Pi = PM.inverted()
    Tl = Pi @ Vector(T) - sh.location
    E0 = el.location.copy(); W0 = ha.location + g.p.grip[s]
    def reach(e): return (E0 + Matrix.Rotation(e, 3, "X") @ W0).length
    lo, hi = -2.7, 0.0; L = min(max(Tl.length, reach(-2.7) + 1e-4), reach(0.0) - 1e-4)
    for _ in range(26):
        mid = (lo + hi) / 2
        if reach(mid) > L: hi = mid
        else: lo = mid
    e = (lo + hi) / 2; V = E0 + Matrix.Rotation(e, 3, "X") @ W0
    R = V.rotation_difference(Tl).to_matrix()
    n = Tl.normalized(); side = -1.0 if s == "L" else 1.0
    pw = Vector(pole) if pole is not None else Vector((0, 0, -1))
    pl = (Pi.to_3x3() @ pw); pl = pl - n * pl.dot(n)
    if pole is None: pl = (Pi.to_3x3() @ Vector((0, 0, -1))) + Vector((side * 0.6, 0.35, 0.0)); pl = pl - n * pl.dot(n)
    pe = R @ E0; pe = pe - n * pe.dot(n)
    if pl.length > 1e-6 and pe.length > 1e-6:
        ang = math.atan2(n.dot(pe.cross(pl)), pe.dot(pl)); R = Matrix.Rotation(ang, 3, n) @ R
    q0 = sh.rotation_euler.to_quaternion(); q = q0.slerp(R.to_quaternion(), w)
    sh.rotation_euler = q.to_euler("XYZ", sh.rotation_euler)
    e0 = el.rotation_euler[0]; el.rotation_euler = (e0 + (e - e0) * w, 0.0, 0.0)
IKS = []                                     # (guy, side, t0, t1, fade in, fade out, target(t) -> world Vector, pole (world dir) or None)
def ik(g, s, t0, t1, tgt, pole=None, fi=0.08, fo=0.08): IKS.append((g, s, t0, t1, fi, fo, tgt, pole))
def ik_weight(t, t0, t1, fi, fo):
    if t < t0 or t >= t1: return 0.0
    return min(smooth(seg(t, t0, t0 + fi)) if fi > 0 else 1.0, 1 - smooth(seg(t, t1 - fo, t1)) if fo > 0 else 1.0)

# ================================================================== poses (pa(right arm .., left arm ..); sb(spine, head nod (- = up), twist, head turn (+ = his left), lean, roll))
def sb(sp, hd, tw=0.0, turn=0.0, lean=0.0, roll=0.0): return dict(spine=(sp, lean, tw), chest=(0.0, 0.0, 0.0), head=(hd, roll, turn))
KNEEL = legs(-0.12, 1.62, -0.12, 1.62, 0.55, 0.55)
SQUATL = legs(-1.95, 2.35, -1.9, 2.3, 0.55, 0.55)
IDLE2 = {**pa(0.05, 0.12, -0.25, 0.05, 0.12, -0.25), **STAND, **sb(0.0, 0.0)}
CROSS = {**pa(-0.55, -0.2, -1.9, -0.55, -0.2, -1.9, 1.4, -1.4), **STAND, **sb(-0.08, -0.1)}
HIPS2 = {**armL(0.2, 0.7, 0.0, -1.6, 0.4), **armR(0.2, -0.7, 0.0, -1.6, -0.4), **STAND, **sb(-0.05, 0.15)}
SHRUG = {**pa(-0.45, 0.55, -1.35, -0.45, 0.55, -1.35), **STAND, **sb(-0.05, -0.1)}
STARTLE = {**pa(-1.9, 0.6, -1.1, -1.9, 0.6, -1.1), **legs(-0.5, 0.6, 0.15, 0.2, 0.2, 0.0), **sb(-0.35, -0.3)}
HANDSUP = {**armL(-2.9, -0.45, 0.0, -0.9), **armR(-2.9, 0.45, 0.0, -0.9), **legs(-0.1, 0.12, 0.05, 0.1), **sb(-0.05, -0.1)}
HANDSUP2 = {**armL(-2.85, -0.5, 0.0, -1.0), **armR(-2.85, 0.5, 0.0, -1.0), **legs(-0.12, 0.15, 0.05, 0.1), **sb(-0.08, -0.15, 0.0, 0.2)}
JOYUP = {**armL(-2.75, -0.35, 0.0, -0.25), **armR(-2.75, 0.35, 0.0, -0.25), **sb(-0.2, -0.25)}
POINTF = {**pa(-1.5, 0.05, -0.05, 0.05, 0.15, -0.3), **STAND, **sb(-0.05, -0.05)}
AIMF = {**pa(-1.45, 0.0, -0.05, -1.35, -0.1, -0.6), **legs(-0.35, 0.4, 0.2, 0.15), **sb(0.05, -0.05)}   # an officer: flashlight levelled
KICK = {**pa(-0.6, 0.5, -0.9, -0.4, 0.4, -0.8), **legs(-1.55, 0.15, 0.1, 0.12, 0.3, 0.0), **sb(-0.25, 0.1, 0.0, 0.0, 0.0)}
KICKW = {**pa(-0.5, 0.45, -1.0, -0.5, 0.45, -1.0), **legs(-1.2, 1.7, 0.05, 0.12, 0.6, 0.0), **sb(0.1, 0.05)}
CARRYS = {**pa(-1.05, -0.3, -1.6, -1.05, -0.3, -1.6), **STAND, **sb(0.05, 0.05)}             # arms full of silver
CARRYS2 = {**pa(-1.0, -0.3, -1.65, -1.0, -0.3, -1.65), **legs(-0.1, 0.12, 0.05, 0.1), **sb(0.1, -0.05, 0.0, 0.45)}
CROUCHW = {**pa(-1.1, 0.1, -0.6, -1.1, 0.1, -0.6), **legs(-1.7, 2.2, -1.5, 2.0, 0.55, 0.5), **sb(0.55, 0.2)}
SQUINT = {**pa(-0.2, 0.25, -0.3, -0.2, 0.25, -0.3), **legs(-0.1, 0.12, 0.05, 0.1), **sb(0.25, 0.35, 0.0, 0.0, 0.0, 0.35)}
PULLH = {**pa(-0.25, 0.15, -0.15, 0.1, 0.15, -0.3), **STAND, **sb(-0.08, -0.05, 0.0, 0.35)}  # hauling the suitcase behind
LEANBACK = {**pa(-0.35, 0.1, -0.1, 0.0, 0.2, -0.3), **legs(-0.5, 0.6, 0.2, 0.15, 0.2, 0.0), **sb(-0.2, -0.1, 0.0, 0.3)}
ARMS_IN = dict(shL=(-0.4, -0.4, 0.0), elL=(-2.2, 0.0, 0.0), shR=(-0.4, 0.8, -0.8), elR=(-1.0, 0.0, 0.0))
CURL = {**ARMS_IN, **legs(-2.1, 2.3, -2.0, 2.4, 0.5, 0.5), **sb(0.75, 0.12)}        # curled up inside (lying on his side)
CURL2 = {**ARMS_IN, **dict(elL=(-2.0, 0.0, 0.0)), **legs(-2.05, 2.25, -1.95, 2.35, 0.5, 0.5), **sb(0.65, 0.05, 0.0, 0.25)}
CURLGASP = {**ARMS_IN, **dict(shL=(-0.6, -0.4, 0.0), elL=(-2.4, 0.0, 0.0)), **legs(-2.05, 2.25, -1.95, 2.35, 0.5, 0.5), **sb(0.4, -0.35, 0.0, 0.0)}
CURLFLAT = {**ARMS_IN, **dict(elR=(-0.6, 0.0, 0.0)), **legs(-2.1, 2.3, -2.0, 2.4, 0.5, 0.5), **sb(0.55, 0.35)}
DIVEP = {**pa(-2.9, 0.2, -0.15, -2.9, 0.2, -0.15), **legs(0.2, 0.3, 0.1, 0.45, 0.4, 0.4), **sb(-0.1, -0.5)}       # superman (Free: pitched flat)
CROUCHP = {**pa(-0.9, 0.3, -1.4, -0.7, 0.3, -1.0), **legs(-1.5, 2.0, -1.4, 1.9, 0.5, 0.5), **sb(0.45, -0.15, 0.0, -0.3)}
SITUP = {**pa(-0.6, 0.4, -0.3, -0.6, 0.4, -0.3), **legs(-1.45, 0.2, -1.4, 0.3, 0.2, 0.2), **sb(0.1, -0.15)}

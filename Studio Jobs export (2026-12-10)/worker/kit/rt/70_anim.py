# ================================================================== per frame: people (keyed segments + arm IK), held props, faces
def _hide_guy(g): g.p.place(Vector((0, 0, -500)), (0, 0, 0), 1e-3)
for g in GUYS:
    for s in ("L", "R"):
        for pb in g.p.fingers[s]: track(pb, "rotation_euler")
    for pb in g.p.face.values(): track(pb, "rotation_euler"); track(pb, "location")
def state_at(g, t): return seq(SEGS_ALL.get(g.name, []), t)
def pel_at(g, t):
    """pelvis position + body quaternion of g at t (from his keyed state; None if hidden)"""
    s_ = state_at(g, t)
    if s_ is None: return None
    pos, q, fn, lift, sc = s_; up = q @ Vector((0, 0, 1)); return pos + up * (g.fh * sc + lift * sc), q
@updater
def _people(t, fr):
    for g in GUYS:
        s_ = state_at(g, t)
        if s_ is None: _hide_guy(g); continue
        place(g, s_)
        ph = gseed(g) * 0.37; h = g.p.j["head"]; e = h.rotation_euler
        h.rotation_euler = (e[0] + 0.03 * math.sin(t * 1.3 + ph), e[1], e[2] + 0.05 * math.sin(t * 0.8 + ph * 2))
    bpy.context.view_layer.update()
    act = [(g, s, ik_weight(t, t0, t1, fi, fo), tgt, pole) for (g, s, t0, t1, fi, fo, tgt, pole) in IKS if t0 <= t < t1]
    if act:
        for g, s, w, tgt, pole in act:
            if state_at(g, t) is None: continue
            ik_arm(g, s, tgt(t), pole, w)
        bpy.context.view_layer.update()
    _held(t)
# ---------------------------------------------------------------- faces: blinks, jaw (shouting / chewing), smirks, the tongue, puffed cheeks, brows; hands
FINGER_K = {"1": 0.85, "2": 0.9, "3": 0.95, "4": 1.0}
def set_hand(P, s, curl, point=False):
    for pb in P.fingers[s]:
        n = pb.name.split("Finger")[1]
        if n.startswith("0"): pb.rotation_euler = (0, 0, 0.35 * curl if len(n) > 1 else 0.0); continue
        seg_k = 1.0 if len(n) == 1 else (1.25 if n[1] == "1" else 0.95); c = 0.0 if (point and n[0] == "1") else curl
        pb.rotation_euler = (0, 0, c * 1.25 * seg_k * FINGER_K[n[0]])
BLINKS = {}
for g in GUYS:
    _rb = random.Random(zlib.crc32(g.name.encode()) % 1000); L_ = []; _tb = _rb.uniform(0.2, 1.5)
    while _tb < NFR / FPS + 1: L_.append(_tb); _tb += _rb.uniform(2.0, 4.4) if _rb.random() > 0.15 else 0.3
    BLINKS[g.name] = L_
FB = {}                                                                                  # extra face bones per guy
for g in GUYS:
    arm = bpy.data.objects[g.name + "_Rig"]; FB[g.name] = {}
    for k, bn in (("mcL", "Bip01 LMouthCorner"), ("mcR", "Bip01 RMouthCorner"), ("tongue", "Bip01 MTongue"), ("chL", "Bip01 LCheek"), ("chR", "Bip01 RCheek"),
                  ("ibL", "Bip01 LInnerEyebrow"), ("ibR", "Bip01 RInnerEyebrow"), ("obL", "Bip01 LOuterEyebrow"), ("obR", "Bip01 ROuterEyebrow")):
        if bn in arm.pose.bones: pb = arm.pose.bones[bn]; FB[g.name][k] = (pb, pb.location.copy()); track(pb, "location")
def _w(t, wins, fi=0.12, fo=0.15): return max((bw(t, a, b, fi, fo) for a, b in wins if a - 0.01 <= t < b + 0.01), default=0.0)
@updater
def _faces(t, fr):
    for g in GUYS:
        P = g.p; F = FACE.get(g.name, {}); B = FB[g.name]
        c = max((max(0.0, 1 - abs(t - tb) / 0.075) for tb in BLINKS[g.name] if abs(t - tb) < 0.1), default=0.0)
        c = max(c, _w(t, F.get("shut", []), 0.06, 0.06), 0.55 * _w(t, F.get("squint", [])))
        wink = _w(t, F.get("wink", []), 0.06, 0.08)
        for kk in ("blinkL", "blinkR"):
            if kk in P.face: P.face[kk].location = (0.0, 1.15 * smooth(max(c, wink if kk == "blinkR" else 0.0)), 0.0)
        yell = _w(t, F.get("yell", []), 0.06, 0.1); chew = _w(t, F.get("chew", []), 0.06, 0.1); gasp = _w(t, F.get("gasp", []), 0.05, 0.2)
        jaw = max(0.32 * yell * (0.85 + 0.15 * math.sin(t * 17)), 0.22 * chew * (0.5 + 0.5 * math.sin(t * 19.0 + gseed(g))), 0.38 * gasp)
        lick = _w(t, F.get("lick", []), 0.08, 0.1); jaw = max(jaw, 0.16 * lick)
        if "jaw" in P.face: P.face["jaw"].rotation_euler = (0, 0, jaw)
        sm = _w(t, F.get("smirk", []), 0.15, 0.2)
        for k_, sgn in (("mcL", 1.0), ("mcR", 1.0)):
            if k_ in B: pb, r0 = B[k_]; pb.location = r0 + Vector((0.0, -1.4 * max(sm, 0.6 * lick), 0.0))
        if "tongue" in B:
            pb, r0 = B["tongue"]; pb.location = r0                      # the tongue bone pokes through the chin: left alone
        puff = max(_w(t, F.get("puff", []), 0.1, 0.15), 0.0)
        for k_ in ("chL", "chR"):
            if k_ in B: pb, r0 = B[k_]; pb.location = r0 + Vector((0.0, 0.0, 0.0)) * puff
        ang = _w(t, F.get("angry", []), 0.1, 0.15); sur = _w(t, F.get("surprise", []), 0.06, 0.2)
        for k_ in ("ibL", "ibR"):
            if k_ in B: pb, r0 = B[k_]; pb.location = r0 + Vector((0.0, 1.5 * ang - 1.0 * sur, 0.0))
        for k_ in ("obL", "obR"):
            if k_ in B: pb, r0 = B[k_]; pb.location = r0 + Vector((0.0, -1.0 * sur, 0.0))
        gr = 0.92 if any(a <= t < b for a, b in F.get("grip", [])) else 0.4
        pt = any(a <= t < b for a, b in F.get("point", []))
        set_hand(P, "L", 0.95 if pt else gr, point=pt); set_hand(P, "R", gr)

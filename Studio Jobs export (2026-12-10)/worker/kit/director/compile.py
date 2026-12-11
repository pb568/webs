"""compile.py <job_dir> [--check]: plan.json + timeline.json -> episode.py, scene_cfg.json, shots.json (the Blender scene for this job)

The plan is written by the planner (see PLANNING.md). This turns it into explicit, readable Blender runtime calls: the set, the cast,
props, every person's timed actions (walks, kicks, throws, reactions...) and the camera keys of every shot, all timed to the real
voiceover (timeline.json). --check only validates and prints the resolved timing.
"""
import sys, os, json, math, re

KIT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
SETS = {"backyard": dict(cam_box=(-5.0, 6.6, -9.0, 5.55, 0.25, 3.2), outdoor=True),
        "living_room": dict(cam_box=(-4.25, 4.4, -6.0, 4.75, 0.3, 2.5), outdoor=False)}
LOOKS = ("golden_hour", "day", "interior", "night")
AVATARS = ("hero", "mom", "dad", "girl", "boy", "kid_girl", "guy2", "woman2")
VERBS = ("idle", "walk_to", "run_to", "face", "kick", "throw", "pick_up", "swing", "push", "react", "scatter")
REACTS = ("cheer", "fist_pump", "shock", "facepalm", "point", "laugh", "clap", "shrug", "proud", "scared", "angry", "think", "wave")
SIDES = {"front": 0, "front_left": -38, "front_right": 38, "left": -75, "right": 75, "back_left": -140, "back_right": 140, "back": 180}
WHIP = 0.3

class PlanError(Exception): pass
def err(msg): raise PlanError(msg)
def norm(w): return re.sub(r"[^a-z0-9']", "", w.lower())

def main(job, check=False):
    P = json.load(open(os.path.join(job, "plan.json"))); TL = json.load(open(os.path.join(job, "timeline.json")))
    assets = set(os.listdir(os.path.join(KIT, "assets", "polyhaven", "models")))
    setname = P.get("set", "backyard"); look = P.get("look", "golden_hour")
    if setname not in SETS: err(f"set must be one of {list(SETS)}")
    if look not in LOOKS: err(f"look must be one of {LOOKS}")
    lines = {L["id"]: L for L in TL["lines"]}; words = TL["words"]
    tail = max(0.6, min(3.0, float(P.get("tail", 1.2)))); dur = TL["duration"] + tail
    NFR = int(math.ceil(dur * 30))
    # ---------------------------------------------------------------- shots: each covers its lines, cut at the next shot's first line
    shots = P.get("shots") or err("plan needs shots")
    for i, s in enumerate(shots):
        ls = s.get("line") or s.get("lines") or []; ls = [ls] if isinstance(ls, str) else ls
        for l in ls:
            if l not in lines: err(f"shot {s.get('id', i)}: unknown line {l} (lines are {list(lines)})")
        s["_lines"] = ls
        s["t0"] = 0.0 if i == 0 else max(0.0, min(lines[l]["t0"] for l in ls) - 0.12) if ls else None
    for i, s in enumerate(shots):
        if s["t0"] is None: s["t0"] = shots[i - 1]["t0"] + 1.0
    for i, s in enumerate(shots): s["t1"] = shots[i + 1]["t0"] if i + 1 < len(shots) else dur
    for s in shots:
        if s["t1"] - s["t0"] < 0.8: err(f"shot {s.get('id')} is only {s['t1'] - s['t0']:.2f} s long: merge it with a neighbour")
    def tref(ref, shot, default=None):
        """seconds from a time reference: number = seconds into the shot; {"word": w, "nth": 1, "offset": s}; "start" / "end" """
        if ref is None: ref = default
        if ref is None: err(f"shot {shot.get('id')}: an action needs a time ('at' or 'start')")
        if isinstance(ref, (int, float)): return shot["t0"] + float(ref)
        if ref == "start": return shot["t0"]
        if ref == "end": return shot["t1"]
        if isinstance(ref, dict) and "word" in ref:
            w = norm(ref["word"]); nth = int(ref.get("nth", 1)); off = float(ref.get("offset", 0.0))
            pool = [x for x in words if x.get("line") in shot["_lines"]] + words
            hits = [x for x in pool if norm(x["w"]) == w] or [x for x in pool if norm(x["w"]).startswith(w) or w.startswith(norm(x["w"])) and len(norm(x["w"])) > 3]
            if not hits: err(f"shot {shot.get('id')}: word '{ref['word']}' is not in the voiceover")
            return hits[min(nth, len(hits)) - 1]["s"] + off
        if isinstance(ref, dict) and "t" in ref: return float(ref["t"])
        err(f"bad time reference {ref!r}")
    # ---------------------------------------------------------------- cast + props
    cast = {}; props = {}; stacks = {}; out = []; checks = []; summary = []
    out.append(f"build_set({setname!r})")
    for c in P.get("cast", []):
        cid = c["id"]; av = c.get("avatar", "hero")
        if av not in AVATARS: err(f"cast {cid}: avatar must be one of {AVATARS}")
        x, y = c.get("at", (0, 0)); fx, fy = c.get("facing", (x, y - 1))
        yw0 = math.atan2(fx - x, -(fy - y))
        cast[cid] = dict(name=cid.capitalize(), x=float(x), y=float(y), yaw=yw0, track=[(0.0, float(x), float(y))], yaws=[(0.0, yw0)], busy=[], held=None)
        out.append(f"{cast[cid]['name'].upper()} = cast({cast[cid]['name']!r}, {av!r})")
    out.append("cast_done()")
    for p in P.get("props", []):
        pid = p["id"]
        if "stack" in p:
            if p["stack"] not in assets: err(f"prop {pid}: unknown model {p['stack']}")
            rows, cols, h = int(p.get("rows", 3)), int(p.get("cols", 3)), float(p.get("height", 0.42))
            x, y = p["at"]; stacks[pid] = dict(x=x, y=y, top=rows * h, h=h, hit=None)
            out.append(f"S_{pid} = Stack({pid!r}, {p['stack']!r}, {x}, {y}, rows={rows}, cols={cols}, height={h}, yaw={math.radians(p.get('yaw', 0)):.3f})")
        else:
            if p.get("asset") not in assets: err(f"prop {pid}: unknown model {p.get('asset')} (see the asset list in PLANNING.md)")
            x, y = p["at"]; z = float(p.get("z", 0.0)); h = p.get("height")
            props[pid] = dict(x=x, y=y, z=z, h=h or 0.3, flight=None)
            out.append(f"P_{pid} = Prop({pid!r}, {p['asset']!r}, {x}, {y}, yaw={math.radians(p.get('yaw', 0)):.3f}, z={z}" + (f", height={h})" if h else ")"))
    def where(ref, t=None):
        """a point for a target / camera subject: cast id, prop id, stack id or [x, y(, z)]"""
        if isinstance(ref, (list, tuple)): return (float(ref[0]), float(ref[1]), float(ref[2]) if len(ref) > 2 else 0.9)
        if ref in cast:
            c = cast[ref]; xy = pos_at(c, t if t is not None else 0.0); return (xy[0], xy[1], 1.25)
        if ref in props:
            pr = props[ref]
            if pr["flight"] and t is not None:
                t0, T, a, b = pr["flight"]
                if t >= t0:
                    u = min(1.0, (t - t0) / T); return (a[0] + (b[0] - a[0]) * u, a[1] + (b[1] - a[1]) * u, a[2] + (b[2] - a[2]) * u + 0.8 * 4 * u * (1 - u) * (u < 1))
            return (pr["x"], pr["y"], pr["z"] + pr["h"] / 2)
        if ref in stacks: s = stacks[ref]; return (s["x"], s["y"], s["top"] * 0.5)
        err(f"unknown target/subject {ref!r}")
    def yaw_at(c, t):
        ys = sorted(c["yaws"]); y = ys[0][1]
        for (ta, ya) in ys:
            if ta <= t: y = ya
        return y
    def set_yaw(c, t, tx, ty):
        x, y = pos_at(c, t)
        if math.hypot(tx - x, ty - y) > 1e-3: c["yaws"].append((t, math.atan2(tx - x, -(ty - y))))
    def pos_at(c, t):
        tr = sorted(c["track"])
        if t <= tr[0][0]: return tr[0][1:]
        for (ta, xa, ya), (tb, xb, yb) in zip(tr, tr[1:]):
            if ta <= t <= tb: u = (t - ta) / max(tb - ta, 1e-6); return (xa + (xb - xa) * u, ya + (yb - ya) * u)
        return tr[-1][1:]
    # ---------------------------------------------------------------- actions (all shots, in time order)
    acts = []
    for s in shots:
        for a in s.get("actions", []):
            if a.get("do") not in VERBS: err(f"shot {s.get('id')}: unknown action {a.get('do')!r} (verbs: {VERBS})")
            a = dict(a); a["_shot"] = s
            a["_t"] = tref(a.get("at", a.get("start")), s, "start")
            acts.append(a)
    acts.sort(key=lambda a: a["_t"]); body = []
    def approach(c, cid, t_arrive, tx, ty, gait="run", min_d=0.35):
        x, y = pos_at(c, t_arrive); d = math.hypot(tx - x, ty - y)
        if d < min_d: return
        speed = 3.2 if gait == "run" else 1.3; T = max(0.5, d / speed); t0 = max(0.05, t_arrive - T)
        body.append(f"A_{cid}.walk({t0:.3f}, {t_arrive:.3f}, [({tx:.3f}, {ty:.3f})], gait={gait!r})")
        c["yaws"].append((t0 + 0.05, math.atan2(tx - x, -(ty - y)))); c["track"] += [(t0, x, y), (t_arrive, tx, ty)]; c["busy"].append((t0, t_arrive))
    for a in acts:
        s = a["_shot"]; who = a.get("who"); do = a["do"]; t = a["_t"]
        if do == "scatter":
            if who not in stacks: err(f"scatter needs a stack id as 'who' (stacks: {list(stacks)})")
            o = where(who); body.append(f"S_{who}.scatter({t:.3f}, ({o[0]:.3f}, {o[1] - 0.15:.3f}, {o[2]:.3f}), (0, 1, 0), {float(a.get('power', 4.5))})")
            stacks[who]["hit"] = t; checks.append((t + 0.35, [f"{who}0"], "scatter")); summary.append((t, f"{who} scatters")); continue
        if who not in cast: err(f"action {do}: 'who' must be a cast id ({list(cast)})")
        c = cast[who]; nm = c["name"]
        if do in ("walk_to", "run_to"):
            to = a.get("to") or err(f"{do} needs 'to': [x, y]"); x, y = pos_at(c, t); d = math.hypot(to[0] - x, to[1] - y)
            T = float(a.get("dur") or max(0.6, d / (1.3 if do == "walk_to" else 3.2)))
            if "end" in a: T = tref(a["end"], s) - t
            body.append(f"A_{who}.walk({t:.3f}, {t + T:.3f}, [({to[0]:.3f}, {to[1]:.3f})], gait={'walk' if do == 'walk_to' else 'run'!r})")
            c["yaws"].append((t + 0.05, math.atan2(to[0] - x, -(to[1] - y)))); c["track"] += [(t, x, y), (t + T, float(to[0]), float(to[1]))]; c["busy"].append((t, t + T)); summary.append((t, f"{who} {do.replace('_', 's ')}"))
        elif do == "face":
            tg = where(a.get("target") or err("face needs a target"), t); set_yaw(c, t + 0.2, tg[0], tg[1]); body.append(f"A_{who}.face({t:.3f}, {t + 0.35:.3f}, ({tg[0]:.3f}, {tg[1]:.3f}))"); c["busy"].append((t, t + 0.35))
        elif do == "react":
            kind = a.get("kind", "cheer")
            if kind not in REACTS: err(f"react kind must be one of {REACTS}")
            T = float(a.get("dur", 1.6)); T = (tref(a["end"], s) - t) if "end" in a else T
            body.append(f"A_{who}.react({t:.3f}, {t + T:.3f}, {kind!r})"); c["busy"].append((t, t + T)); checks.append((t + min(0.5, T / 2), [nm], "react")); summary.append((t, f"{who} reacts: {kind}"))
        elif do in ("kick", "throw", "pick_up", "swing", "push"):
            pid = a.get("prop") or err(f"{do} needs 'prop'")
            if pid not in props: err(f"{do}: unknown prop {pid} (props: {list(props)})")
            pr = props[pid]
            if do == "kick":
                tgt = where(a.get("target") or err("kick needs a target"), t); bx, by = pr["x"], pr["y"]
                yw = math.atan2(tgt[0] - bx, -(tgt[1] - by)); fx, fy = math.sin(yw), -math.cos(yw)
                sx, sy = bx - fx * 0.42 + math.cos(yw) * 0.16, by - fy * 0.42 + math.sin(yw) * 0.16
                approach(c, who, t - 0.45, sx - fx * 0.5, sy - fy * 0.5, a.get("gait", "run"))
                d = math.dist((bx, by), tgt[:2]); T = float(a.get("flight", max(0.35, min(0.9, d / 9.0))))
                apex = float(a.get("apex", max(0.3, d * 0.12)))
                body.append(f"A_{who}.kick({t:.3f}, P_{pid}, ({tgt[0]:.3f}, {tgt[1]:.3f}, {tgt[2]:.3f}), apex={apex:.2f}, flight={T:.2f})")
                pr["flight"] = (t, T, (bx, by, pr["h"] / 2), tgt); c["track"] += [(t - 0.3, sx, sy), (t + 0.7, sx + fx * 0.25, sy + fy * 0.25)]; c["yaws"].append((t - 0.45, yw))
                c["busy"].append((t - 0.45, t + 0.7)); checks.append((t, [nm, pid], "kick")); summary.append((t, f"{who} kicks the {pid}"))
                tid = a.get("target")
                if isinstance(tid, str) and tid in stacks and not any(b.get("do") == "scatter" and b.get("who") == tid for b in acts):
                    o = tgt; body.append(f"S_{tid}.scatter({t + T:.3f}, ({o[0]:.3f}, {o[1] - 0.15:.3f}, {o[2]:.3f}), ({fx:.3f}, {fy:.3f}, 0), {float(a.get('power', 4.5))})")
                    stacks[tid]["hit"] = t + T; checks.append((t + T + 0.35, [f"{tid}0", f"{tid}1"], "scatter")); summary.append((t + T, f"the {tid} goes flying"))
            elif do == "pick_up":
                approach(c, who, t - 0.45, pr["x"] - 0.1, pr["y"] - 0.55, "walk"); set_yaw(c, t - 0.4, pr["x"], pr["y"])
                body.append(f"A_{who}.pick_up({t:.3f}, P_{pid})"); c["held"] = pid; c["busy"].append((t - 0.45, t + 0.45))
                checks.append((t, [nm, pid], "pick_up")); summary.append((t, f"{who} picks up the {pid}"))
            elif do == "throw":
                tgt = where(a.get("target") or err("throw needs a target"), t); x, y = pos_at(c, t)
                if c["held"] != pid:
                    approach(c, who, t - 1.4, pr["x"] - 0.1, pr["y"] - 0.55, "walk"); body.append(f"A_{who}.pick_up({t - 0.95:.3f}, P_{pid})"); c["held"] = pid
                set_yaw(c, t - 0.5, tgt[0], tgt[1]); d = math.dist((x, y), tgt[:2]); T = float(a.get("flight", max(0.4, min(1.0, d / 8.0))))
                body.append(f"A_{who}.throw({t:.3f}, P_{pid}, ({tgt[0]:.3f}, {tgt[1]:.3f}, {tgt[2]:.3f}), apex={float(a.get('apex', max(0.4, d * 0.15))):.2f}, flight={T:.2f})")
                pr["flight"] = (t, T, (x, y, 1.5), tgt); c["held"] = None; c["busy"].append((t - 0.5, t + 0.5)); checks.append((t, [nm], "throw")); summary.append((t, f"{who} throws the {pid}"))
                tid = a.get("target")
                if isinstance(tid, str) and tid in stacks and not any(b.get("do") == "scatter" and b.get("who") == tid for b in acts):
                    o = tgt; fx, fy = (tgt[0] - x), (tgt[1] - y); n = math.hypot(fx, fy) or 1
                    body.append(f"S_{tid}.scatter({t + T:.3f}, ({o[0]:.3f}, {o[1] - 0.15:.3f}, {o[2]:.3f}), ({fx / n:.3f}, {fy / n:.3f}, 0), {float(a.get('power', 4.5))})")
                    stacks[tid]["hit"] = t + T; checks.append((t + T + 0.35, [f"{tid}0"], "scatter")); summary.append((t + T, f"the {tid} goes flying"))
            elif do == "swing":
                tgt = where(a.get("target") or err("swing needs a target"), t)
                if c["held"] != pid: approach(c, who, t - 1.4, pr["x"] - 0.1, pr["y"] - 0.55, "walk"); body.append(f"A_{who}.pick_up({t - 0.95:.3f}, P_{pid})"); c["held"] = pid
                approach(c, who, t - 0.6, tgt[0], tgt[1] - 0.9, "walk")
                body.append(f"A_{who}.swing({t:.3f}, P_{pid}, ({tgt[0]:.3f}, {tgt[1]:.3f}, {tgt[2]:.3f}))"); c["busy"].append((t - 0.55, t + 0.45))
                checks.append((t, [nm, pid], "swing")); summary.append((t, f"{who} swings the {pid}"))
                tid = a.get("target")
                if isinstance(tid, str) and tid in stacks and not any(b.get("do") == "scatter" and b.get("who") == tid for b in acts):
                    body.append(f"S_{tid}.scatter({t + 0.02:.3f}, ({tgt[0]:.3f}, {tgt[1] - 0.15:.3f}, {tgt[2]:.3f}), (0, 1, 0), {float(a.get('power', 3.5))})"); stacks[tid]["hit"] = t
            elif do == "push":
                by = a.get("by") or err("push needs 'by': [dx, dy]"); T = float(a.get("dur", 1.0))
                approach(c, who, t - 0.3, pr["x"] - by[0] * 0.3, pr["y"] - by[1] * 0.3 - 0.4, "walk")
                body.append(f"A_{who}.push({t:.3f}, {t + T:.3f}, P_{pid}, ({by[0]:.3f}, {by[1]:.3f}))"); c["busy"].append((t - 0.3, t + T + 0.4))
                checks.append((t + T / 2, [nm, pid], "push")); summary.append((t, f"{who} pushes the {pid}"))
    # idle (never parked) in every gap of every person's timeline
    actor_lines = []
    for cid, c in cast.items():
        actor_lines.append(f"A_{cid} = Actor({c['name'].upper()}, {c['x']:.3f}, {c['y']:.3f}, {c['yaw']:.4f})")
        t = 0.0
        for (a0, a1) in sorted(c["busy"]) + [(dur + 1.0, dur + 1.0)]:
            if a0 - t > 0.5:                     # idle where the person really is at that moment (not where they started)
                ix, iy = pos_at(c, t + 0.01); iyw = yaw_at(c, t + 0.01)
                actor_lines.append(f"A_{cid}.idle({t:.3f}, {a0 - 0.05:.3f}, at=({ix:.3f}, {iy:.3f}, {iyw:.4f}))")
            t = max(t, a1)
    # ---------------------------------------------------------------- camera: keys per shot from its move, whips between shots
    cb = SETS[setname]["cam_box"]
    def clampc(p): return (min(max(p[0], cb[0]), cb[1]), min(max(p[1], cb[2]), cb[3]), min(max(p[2], cb[4]), cb[5]))
    keys = []; shot_rows = []
    for i, s in enumerate(shots):
        cam = s.get("camera", {}); mv = cam.get("move", "push_in"); t0 = s["t0"]; t1 = s["t1"]; last = i == len(shots) - 1
        te = t1 if last else t1 - WHIP
        subj = cam.get("subject") or (list(cast)[0] if cast else [0, 1, 1])
        subs = subj if isinstance(subj, list) and subj and isinstance(subj[0], str) else [subj]
        def aim(t):
            pts = [where(x, t) for x in subs]; return tuple(sum(p[k] for p in pts) / len(pts) for k in range(3))
        def spread(t):
            pts = [where(x, t) for x in subs]; return max([math.dist(p[:2], q[:2]) for p in pts for q in pts] + [0.0])
        side = cam.get("side", "front_right" if i % 2 == 0 else "front_left")
        side_deg = SIDES.get(side, side if isinstance(side, (int, float)) else 30)
        person = next((x for x in subs if isinstance(x, str) and x in cast), None)
        def az_base(t): return (yaw_at(cast[person], t) if person else 0.0)
        az0 = math.radians(side_deg)
        L = cam.get("lens", [20, 26]); L = [L, L] if isinstance(L, (int, float)) else L
        D = cam.get("dist", [3.0, 2.0]); D = [D, D] if isinstance(D, (int, float)) else D
        H = cam.get("height", [1.35, 1.35]); H = [H, H] if isinstance(H, (int, float)) else H
        sweep = math.radians(float(cam.get("sweep", 25 if mv == "orbit" else 8)))
        if mv == "low_push": H = [0.35, 0.55]
        if mv == "crane_up": H = [0.45, 2.4]
        if mv == "pull_back": D = [min(D), max(D)]
        aimz = cam.get("aim_z")
        if mv == "keys":
            for k in cam.get("keys", []):
                keys.append((t0 + float(k["t"]), tuple(k["cam"]), tuple(k["look"]), float(k.get("lens", 22)), "d"))
            if not last and keys: keys[-1] = keys[-1][:4] + ("w",)
            shot_rows.append(s); continue
        n = 2 if mv not in ("follow",) else max(3, int((te - t0) / 0.4) + 1)
        for k in range(n):
            u = k / (n - 1); t = t0 + (te - t0) * u
            a = aim(t); az = az_base(t) + az0 + sweep * (u - 0.5) * (1 if mv != "orbit" else 2)
            d = D[0] + (D[1] - D[0]) * u; lens = L[0] + (L[1] - L[0]) * u; h = H[0] + (H[1] - H[0]) * u
            vfov = 2 * math.atan(12.0 / lens); hfov = 2 * math.atan(math.tan(vfov / 2) * 9 / 16)
            need = spread(t) / (2 * math.tan(hfov / 2)) * 1.3
            if need > 5.0 and len(subs) > 1:                                  # too far apart to frame side by side: favour the first subject
                p0 = where(subs[0], t); a = tuple(p0[k] + (a[k] - p0[k]) * 0.45 for k in range(3)); need = 5.0
            d = min(max(d, 0.9, need), 5.5)
            tz = aimz if aimz is not None else (a[2] if not (isinstance(subs[0], str) and subs[0] in cast) else 1.2)
            if mv in ("low_push",): tz = min(tz, 0.6)
            if a[1] - math.cos(az) * d > a[1] - 0.6 and not cam.get("allow_reverse"):   # keep the camera on the stage side (looking toward +y, the set's backdrop)
                az = math.pi - az
            c_ = clampc((a[0] + math.sin(az) * d, a[1] - math.cos(az) * d, h))
            keys.append((t, c_, (a[0], a[1], tz), lens, "w" if (k == n - 1 and not last) else "d"))
        shot_rows.append(s)
    # the hook: the camera is already moving at frame 0, and every key time is unique
    keys.sort(key=lambda k: k[0]); uk = []
    for k in keys:
        if uk and abs(k[0] - uk[-1][0]) < 0.05: continue
        uk.append(k)
    camline = "CAM = ShotCam([\n" + ",\n".join(f"    P({k[0]:.3f}, W({k[1][0]:.3f}, {k[1][1]:.3f}, {k[1][2]:.3f}), W({k[2][0]:.3f}, {k[2][1]:.3f}, {k[2][2]:.3f}), {k[3]:.1f}, {k[4]!r})" for k in uk) + "], cuts=[])"
    # ---------------------------------------------------------------- write
    shots_json = [dict(n=i + 1, id=s.get("id"), t0=round(s["t0"], 2), t1=round(s["t1"], 2), line=" ".join(lines[l]["text"] for l in s["_lines"]),
                       what=s.get("what") or "; ".join(x[1] for x in summary if s["t0"] <= x[0] < s["t1"]) or (s.get("camera", {}).get("move", "push_in") + " on " + str(s.get("camera", {}).get("subject", "")))) for i, s in enumerate(shots)]
    if check:
        print(json.dumps(dict(duration=dur, nframes=NFR, shots=shots_json, camera_keys=len(uk), actions=[f"{t:.2f} {w}" for t, w in sorted(summary)]), indent=1)); return
    ep = ["# episode.py - generated by director/compile.py from plan.json + timeline.json (edit plan.json and recompile, or edit this file directly)",
          f"# {P.get('title', '')}: {dur:.2f} s, {NFR} frames"] + out + actor_lines + body + ["finish_all()"] + \
         [f"CHECKS.append(({t:.3f}, {names!r}, {kind!r}))" for t, names, kind in checks] + [camline]
    open(os.path.join(job, "episode.py"), "w").write("\n".join(ep) + "\n")
    cfg = dict(nframes=NFR, look=look, outdoor=SETS[setname]["outdoor"], motion_blur=True, mb_steps=1, duration=round(dur, 3),
               eevee=dict(use_fast_gi=False, shadow_ray_count=1, shadow_step_count=2, use_raytracing=False, shadow_pool_size="256"),   # cloud CPU savers
               eevee_gpu=dict(shadow_pool_size="1024"), mb_steps_gpu=2,          # RunPod GPU: the channel's full EEVEE settings
               look_override=P.get("light", {}))
    json.dump(cfg, open(os.path.join(job, "scene_cfg.json"), "w"), indent=1)
    json.dump(shots_json, open(os.path.join(job, "shots.json"), "w"), indent=1)
    print(f"episode.py: {len(ep)} lines, {NFR} frames ({dur:.2f} s), {len(shots)} shots, {len(uk)} camera keys, {len(checks)} checks")

if __name__ == "__main__":
    try: main(sys.argv[1], "--check" in sys.argv)
    except PlanError as e: print("PLAN ERROR:", e); sys.exit(2)

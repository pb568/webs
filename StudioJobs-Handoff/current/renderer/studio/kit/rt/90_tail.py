track(CAM.cd, "clip_start"); track(CAM.cd, "clip_end")
@updater
def _clip(t, fr):
    CAM.cd.clip_start, CAM.cd.clip_end = 0.04, 20000.0
for _m in bpy.data.materials:
    if hasattr(_m, "use_transparent_shadow") and not any(k in _m.name for k in ("Glass", "Hair", "Lash", "Eye", "opacity", "Shirt", "AirStreak", "Sweat", "Bulb")):
        _m.use_transparent_shadow = False
bpy.context.scene.eevee.volumetric_end = 160.0
# ---------------------------------------------------------------- Euler continuity for the motion blur (LAST updater)
# a yaw that wraps from +3.1 to -3.1 (or an equivalent flipped Euler from an IK solve) is the same pose on the frame, but the
# baked keys interpolate the long way round inside the shutter -> the whole body / arm spins a full turn = ghost limbs.
# Each frame, every Euler is re-expressed as the equivalent rotation closest to the previous frame's.
from mathutils import Euler as _Eu
_EUL_PREV = {}; _EUL_OBJS = []
@updater
def _euler_compat(t, fr):
    if not _EUL_OBJS: _EUL_OBJS.extend(o for o in bpy.data.objects if o.rotation_mode in ("XYZ", "XZY", "YXZ", "YZX", "ZXY", "ZYX"))
    for o in _EUL_OBJS:
        p = _EUL_PREV.get(o.name); e = o.rotation_euler
        if p is not None and fr == p[0] + 1 and max(abs(e[0] - p[1][0]), abs(e[1] - p[1][1]), abs(e[2] - p[1][2])) > 0.5:
            o.rotation_euler = e.to_matrix().to_euler(o.rotation_mode, _Eu(p[1], o.rotation_mode))
        _EUL_PREV[o.name] = (fr, tuple(o.rotation_euler))
# ---------------------------------------------------------------- v3b: a show / hide (scale <-> ~0) is a step, never a ramp inside the shutter
# (a parent empty scaled to ~0 keeps its child meshes "visible" for render, so a LINEAR scale key 1e-4 -> 1 drew a growing, sliding
# ghost of the whole bus / vehicle on the last hidden frame before it appeared)
import kit as _kit
_bake0 = _kit._bake
def _bake_steps(nframes=None):
    _bake0(nframes); n = 0
    for o in bpy.data.objects:
        for fc in iter_fcurves(o):
            if fc.data_path != "scale": continue
            kp = fc.keyframe_points
            for i in range(len(kp) - 1):
                if (abs(kp[i].co[1]) < 1e-3) != (abs(kp[i + 1].co[1]) < 1e-3): kp[i].interpolation = "CONSTANT"; n += 1
    print("v3b: show/hide steps", n)
_kit._bake = _bake_steps
# ---------------------------------------------------------------- frames as JPEG (q95): the Mac disk is nearly full (PNG frames are ~5x bigger)
from bpy_extras.object_utils import world_to_camera_view as _w2c
CHECK_OUT = []
_CHECK_FR = {int(round(t * FPS)): (t, names, kind) for (t, names, kind) in CHECKS}
@updater
def _vis_check(t, fr):
    """at each checked moment (a kick, a throw, a reaction ...): are those people / props inside the camera frame?"""
    c = _CHECK_FR.get(fr)
    if not c: return
    bpy.context.view_layer.update(); res = []
    for nm in c[1]:
        g = next((g for g in GUYS if g.name.lower() == nm.lower()), None); pts = []
        if g: pts = [g.p.j[j].matrix_world.translation.copy() for j in ("pel", "head", "haL", "haR", "anL", "anR") if j in g.p.j]
        elif nm in PROPS: pts = [PROPS[nm].pos(t)]
        ins = 0
        for p in pts:
            v = _w2c(scene, scene.camera, p); ins += int(v.z > 0 and -0.02 <= v.x <= 1.02 and -0.02 <= v.y <= 1.02)
        res.append({"name": nm, "in_frame": ins, "of": len(pts)})
    CHECK_OUT.append({"t": round(c[0], 3), "frame": fr, "kind": c[2], "subjects": res})
def _export_sound(nframes):
    """EVENTS (+ footsteps) and per-frame camera motion for the sound mix -> <job>/events.json"""
    rows = []; prev = None
    for fr in range(nframes + 1):
        t = fr / FPS; loc, tgt, lens, *_ = CAM._spline_eval(t); loc = Vector(loc); d = (Vector(tgt) - loc).normalized()
        if prev: rows.append((round(t, 3), round((loc - prev[0]).length * FPS, 3), round(math.degrees(d.angle(prev[1], 0.0)) * FPS, 2), round(loc.x, 2), round(loc.y, 2), round(loc.z, 2)))
        prev = (loc, d)
    ev_ = sorted(EVENTS) + [(round(t_, 3), "step_" + gait, 0.6, round(x_, 2)) for (t_, nm, gait, x_) in FOOTSTEPS]
    json.dump({"events": sorted(ev_), "rows": rows, "nframes": nframes}, open(os.path.join(JOBDIR, "events.json"), "w"))
def _run_jpg(nframes, motion_blur=True, shutter=0.5):
    import time as _time
    if os.environ.get("CH2_NO_RENDER"): print("CH2_NO_RENDER set: scene built, not rendering"); return
    os.makedirs(_kit.OUTDIR, exist_ok=True)
    scene.render.image_settings.file_format = "JPEG"; scene.render.image_settings.quality = 95
    frames = [f for f in parse_frames(_kit.FRAMES) if f < nframes]
    open(os.path.join(_kit.OUTDIR, "NFRAMES"), "w").write(str(nframes))
    _export_sound(nframes)
    _kit._bake(nframes)                                # every frame evaluated once in order, then keyed (also feeds the prop hand-off caches)
    json.dump(CHECK_OUT, open(os.path.join(JOBDIR, "checks.json"), "w"), indent=1)
    if motion_blur:
        scene.render.use_motion_blur = True; scene.render.motion_blur_shutter = shutter
        try: scene.render.motion_blur_position = "START"
        except Exception as e: print("mb warn", e)
        try: scene.eevee.motion_blur_steps = int(CFG.get("mb_steps_gpu", 2) if GPU_PROFILE else CFG.get("mb_steps", 1))
        except Exception as e: print("mb warn", e)
    if ENGINE == "CYCLES":                          # pod fallback: same scene, path-traced on the GPU (OptiX/CUDA) with denoising
        scene.render.engine = "CYCLES"; cy = scene.cycles
        try:
            prefs = bpy.context.preferences.addons["cycles"].preferences
            for dt in ("OPTIX", "CUDA"):
                prefs.compute_device_type = dt; prefs.refresh_devices()
                if any(d.type == dt for d in prefs.devices):
                    for d in prefs.devices: d.use = d.type == dt
                    print("CYCLES device", dt, [d.name for d in prefs.devices if d.use]); break
            cy.device = "GPU"
        except Exception as e: print("cycles device warn", e)
        cy.samples = max(64, int(_kit.SAMPLES) * 2); cy.use_adaptive_sampling = True; cy.adaptive_threshold = 0.02
        cy.use_denoising = True
        try: cy.denoiser = "OPTIX"
        except Exception: pass
        cy.max_bounces, cy.diffuse_bounces, cy.glossy_bounces, cy.transparent_max_bounces = 6, 3, 3, 8
        scene.render.use_persistent_data = True
    for fr in frames:
        t0 = _time.time()
        if os.path.exists(os.path.join(JOBDIR, "STOP")): print("STOP found: stopping", flush=True); break   # a way to stop a running job
        scene.frame_set(fr)
        scene.render.filepath = os.path.join(_kit.OUTDIR, f"f{fr:04d}.jpg")
        bpy.ops.render.render(write_still=True)
        try: _rss = int([l for l in open("/proc/self/status") if l.startswith("VmRSS")][0].split()[1]) // 1024
        except Exception: _rss = -1
        print(f"RENDERED {fr} in {_time.time() - t0:.1f}s rss {_rss} MB", flush=True)
    print("ALL DONE")
if os.environ.get("STUDIO_WB"):                     # fast Workbench preview (solid colours, no motion blur)
    scene.render.engine = "BLENDER_WORKBENCH"; scene.display.shading.light = "STUDIO"; scene.display.shading.color_type = "TEXTURE"
    scene.display.shading.show_shadows = True; scene.display.shading.show_cavity = False
    _run_jpg(NFR, motion_blur=False)
else:
    _run_jpg(NFR, motion_blur=bool(CFG.get("motion_blur", True)) and not os.environ.get("STUDIO_NOMB"), shutter=0.5)



# ================================================================== Studio runtime (Blender 5.2 EEVEE). director/assemble.py joins rt/*.py with a job's
# generated episode.py into <job>/scene.py. Run:  python3 scene.py -- <outdir> <frames> [res_pct] [samples]   (bpy as a module)
# Env: STUDIO_KIT = the kit folder (lib/, assets/, rt/), STUDIO_JOB = the job folder (scene_cfg.json, timeline.json ...)
import os, sys, json, glob, math, random, zlib, bisect
KIT = os.environ.get("STUDIO_KIT") or os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "kit"))
JOBDIR = os.environ.get("STUDIO_JOB") or os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(KIT, "lib"))
from kit import *
from mathutils import noise as mnoise
import bmesh
PH = os.path.join(KIT, "assets", "polyhaven")
CFG = json.load(open(os.path.join(JOBDIR, "scene_cfg.json")))      # written by the compiler: nframes, look, set ...
NFR = int(CFG["nframes"])

# ---------------------------------------------------------------- the channel look (style settings): bright, warm, saturated, crisp shadows, faces lit
LOOKS = {
    "golden_hour": dict(view="AgX", look="AgX - Medium High Contrast", exposure=0.35, hdri="preller_drive_1k.hdr", hdri_str=0.75, hdri_rot=2.2,
                        sky=dict(horizon=(255, 204, 156), zenith=(92, 146, 212), ground=(80, 84, 70), glow=(255, 210, 150), glow_strength=2.5, glow_size=14.0,
                                 strength=1.0, clouds=(1.6, 0.58, (255, 236, 214), (176, 160, 168))),
                        sun=4.2, sun_dir=(-0.5, 0.72, -0.42), sun_col=(1.0, 0.82, 0.62), fill=0.6, fill_col=(0.72, 0.82, 1.0), bloom=0.08, vignette=0.14),
    "day":         dict(view="AgX", look="AgX - Medium High Contrast", exposure=0.25, hdri="preller_drive_1k.hdr", hdri_str=0.9, hdri_rot=1.2,
                        sky=dict(horizon=(214, 228, 240), zenith=(80, 140, 220), ground=(84, 88, 76), glow=(255, 244, 220), glow_strength=1.5, glow_size=10.0,
                                 strength=1.0, clouds=(1.8, 0.6, (255, 255, 255), (186, 196, 212))),
                        sun=4.6, sun_dir=(-0.35, 0.55, -0.75), sun_col=(1.0, 0.95, 0.88), fill=0.7, fill_col=(0.8, 0.88, 1.0), bloom=0.05, vignette=0.1),
    "interior":    dict(view="AgX", look="AgX - Medium High Contrast", exposure=0.55, hdri="preller_drive_1k.hdr", hdri_str=0.55, hdri_rot=1.2,
                        sun=3.0, sun_dir=(0.45, 0.6, -0.65), sun_col=(1.0, 0.86, 0.7), fill=0.5, fill_col=(0.85, 0.88, 1.0), bloom=0.06, vignette=0.12),
    "night":       dict(view="AgX", look="AgX - Medium High Contrast", exposure=0.6, hdri="street_lamp_2k.hdr", hdri_str=0.5, hdri_rot=0.0,
                        sun=0.6, sun_dir=(0.3, 0.6, -0.7), sun_col=(0.6, 0.7, 1.0), fill=0.25, fill_col=(0.6, 0.7, 1.0), bloom=0.12, vignette=0.2),
}
LOOK = dict(LOOKS.get(CFG.get("look", "golden_hour"), LOOKS["golden_hour"]))
LOOK.update(dict(skin_spec=0.2, skin_rough=0.55, skin_sss=0.06, skin_val=1.0))
LOOK.update(CFG.get("look_override", {}))
print("LOOK", LOOK)
setup(NFR)
def hdri_world(path, strength=0.8, rot_z=0.0):
    w = bpy.context.scene.world
    try: w.use_nodes = True
    except Exception: pass
    nt = w.node_tree
    for n in list(nt.nodes): nt.nodes.remove(n)
    tc = nt.nodes.new("ShaderNodeTexCoord"); mp = nt.nodes.new("ShaderNodeMapping"); mp.inputs["Rotation"].default_value = (0, 0, rot_z)
    env = nt.nodes.new("ShaderNodeTexEnvironment"); env.image = bpy.data.images.load(path, check_existing=True)
    bg = nt.nodes.new("ShaderNodeBackground"); bg.inputs[1].default_value = strength; out = nt.nodes.new("ShaderNodeOutputWorld")
    L = nt.links.new; L(tc.outputs["Generated"], mp.inputs[0]); L(mp.outputs[0], env.inputs[0]); L(env.outputs[0], bg.inputs[0]); L(bg.outputs[0], out.inputs[0])
    return bg.inputs[1]
if LOOK.get("sky") and CFG.get("outdoor", True):            # painted sky with the sun's glow + cumulus (outdoor sets)
    try: world_sky(sun_dir=tuple(LOOK["sun_dir"]), **LOOK["sky"])
    except Exception as e: print("sky warn", e); hdri_world(os.path.join(PH, "hdri", LOOK["hdri"]), LOOK["hdri_str"], LOOK["hdri_rot"])
else: hdri_world(os.path.join(PH, "hdri", LOOK["hdri"]), LOOK["hdri_str"], LOOK["hdri_rot"])
try:
    scene.view_settings.view_transform = LOOK["view"]; scene.view_settings.look = LOOK["look"]
except Exception as e: print("view warn", e)
scene.view_settings.exposure = LOOK["exposure"]
try: post_fx(bloom=LOOK["bloom"], bloom_threshold=2.0, bloom_size=0.45, dispersion=0.0015, vignette=LOOK["vignette"])
except Exception as e: print("post fx warn", e)
for k, v in dict(use_shadows=True, shadow_ray_count=2, shadow_step_count=6, use_fast_gi=True, fast_gi_method="GLOBAL_ILLUMINATION", fast_gi_distance=3.0).items():
    try: setattr(scene.eevee, k, v)
    except Exception as e: print("eevee warn", k, e)
try: scene.eevee.shadow_pool_size = "1024"
except Exception: pass
GPU_PROFILE = os.environ.get("STUDIO_PROFILE") == "gpu"     # rendering on a RunPod GPU: the channel's full settings, not the cloud-CPU savers
ENGINE = os.environ.get("STUDIO_ENGINE", "EEVEE")           # EEVEE (normal) | CYCLES (fallback when EEVEE has no GPU on the pod)
for k, v in (CFG.get("eevee_gpu", {}) if GPU_PROFILE else CFG.get("eevee", {})).items():   # per-job render overrides (speed/quality)
    try: setattr(scene.eevee, k, v)
    except Exception as e: print("eevee override warn", k, e)
KEY = sun(tuple(Vector(LOOK["sun_dir"]).normalized()), energy=LOOK["sun"], angle_deg=2.5, color=LOOK["sun_col"], name="Sun")
FILL = sun((-0.4, 0.6, -0.55), energy=LOOK["fill"], angle_deg=30, color=LOOK["fill_col"], name="SkyFill"); FILL.data.use_shadow = False
def bw(t, a, b, fi=0.35, fo=0.35):
    """a window weight: eases in over fi after a, out over fo before b"""
    return smooth(seg(t, a, a + fi)) * (1 - smooth(seg(t, b - fo, b)))

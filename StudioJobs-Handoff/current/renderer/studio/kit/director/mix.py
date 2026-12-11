"""mix.py <job_dir>: the soundtrack. vo.wav + events.json (what happens when, from the Blender scene) -> mix.wav (44.1 kHz stereo)
Every effect is synthesised (lib/sfx.py): kicks, whooshes, impacts, boxes tumbling, footsteps, camera whooshes on fast moves,
plus a light ambience bed for the set. The voiceover sits on top; the result is loudness-normalised with ffmpeg (-14 LUFS)."""
import sys, os, json, subprocess
import numpy as np
KIT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
sys.path.insert(0, os.path.join(KIT, "lib"))
import sfx as S
from sfx import SR
job = sys.argv[1]
E = json.load(open(os.path.join(job, "events.json"))); cfg = json.load(open(os.path.join(job, "scene_cfg.json")))
DUR = E["nframes"] / 30.0; S.seed(7); rng = np.random.default_rng(5)
fx = S.Bus(DUR); amb = S.Bus(DUR)
def pan_of(x): return float(np.clip(x / 4.0, -0.7, 0.7))
def leather():                                                       # boot on a ball: a dull slap + a body thump
    return S.peak(S.sumx((1.0, S.bp(S.noise(0.06), 400, 3500) * np.exp(-S.T(0.06) / 0.012)), (0.9, S.thud(0.22, 140, 70, 0.06, 0.3))))
def cardboard(size=1.0):
    return S.peak(S.sumx((1.0, S.lp(S.noise(0.12), 1800) * np.exp(-S.T(0.12) / 0.03)), (0.7, S.thud(0.2, 110 + 40 * rng.random(), 60, 0.05, 0.4))))
def crash_boxes():
    y = np.zeros(S.N(0.9))
    for k in range(9):
        c = cardboard(); i = int(rng.uniform(0, 0.45) * SR); j = min(len(y), i + len(c)); y[i:j] += c[:j - i] * rng.uniform(0.4, 1.0)
    return S.peak(y)
SOUNDS = {
    "kick": lambda s: (leather(), -2), "whoosh": lambda s: (S.whoosh(0.45, 1100, 0.5), -10), "thud": lambda s: (S.thud(0.3, 120, 55), -7),
    "crash_boxes": lambda s: (crash_boxes(), -1), "box_land": lambda s: (cardboard(), -12 + 6 * s), "grab": lambda s: (S.rustle(0.18), -14),
    "scrape": lambda s: (S.slide(0.6), -10), "hit": lambda s: (S.thwack(520), -3), "clap": lambda s: (S.claps(1.2, 8), -12),
    "step_walk": lambda s: (S.foot_grass() if cfg.get("outdoor", True) else S.foot_wood(), -20), "step_run": lambda s: (S.foot_grass() if cfg.get("outdoor", True) else S.foot_wood(), -16),
}
n_ev = {}
for t, kind, size, x in E["events"]:
    f = SOUNDS.get(kind)
    if not f: continue
    snd, g = f(size); fx.add(max(0.0, t - 0.01), snd, g, pan_of(x)); n_ev[kind] = n_ev.get(kind, 0) + 1
# camera whooshes: a burst of speed/turn (a whip) gets a whoosh, once per whip
rows = np.array(E["rows"]) if E["rows"] else np.zeros((0, 6)); last = -9
for i in range(1, len(rows)):
    t, v, w = rows[i][0], rows[i][1], rows[i][2]
    if (w > 150 or v > 4.0) and t - last > 0.5:
        fx.add(max(0.0, t - 0.12), S.whoosh(0.42, 1500, 0.45), -9, 0.0); last = t; n_ev["cam_whoosh"] = n_ev.get("cam_whoosh", 0) + 1
# ambience: outdoors light wind + a few birds, indoors a soft room tone
d = DUR + 0.5
if cfg.get("outdoor", True):
    bed = S.lp(S.pink(d), 900); amb.add(0.0, S.peak(bed), -32, 0.0)
    for tb in np.arange(0.4, DUR, 2.7): amb.add(tb + rng.uniform(0, 1), S.chirp_bird(2), -30, rng.uniform(-0.6, 0.6))
else:
    amb.add(0.0, S.peak(S.lp(S.pink(d), 400)), -36, 0.0)
# voiceover (24 kHz mono -> 44.1 kHz)
pcm = subprocess.run(["ffmpeg", "-v", "error", "-i", os.path.join(job, "vo.wav"), "-ac", "1", "-ar", str(SR), "-f", "f32le", "-"], capture_output=True, check=True).stdout
vo = np.frombuffer(pcm, np.float32).copy(); vo = vo[:S.N(DUR)]
y = np.zeros((S.N(DUR), 2)); y[:len(vo), 0] += vo; y[:len(vo), 1] += vo
f_ = fx.render(DUR); a_ = amb.render(DUR)
f_ = f_ / max(1e-6, np.max(np.abs(f_))) * 0.55                       # effects peak about 5 dB under the voice
y += f_ + a_
y = y / max(1e-6, np.max(np.abs(y))) * 0.95
raw = os.path.join(job, "mix_raw.wav"); import soundfile as sf; sf.write(raw, y.astype(np.float32), SR, subtype="PCM_16")
subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", raw, "-af", "loudnorm=I=-14:TP=-1.5:LRA=11", "-ar", str(SR), "-ac", "2", os.path.join(job, "mix.wav")], check=True)
print(json.dumps({"duration": round(DUR, 3), "sounds": n_ev}))

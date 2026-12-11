"""render.py <job_dir> <out_dir> <frames> <res_pct> <samples> [--nomb] [--chunk N] [--jobs 2]
Renders scene.py in chunks of separate Blender processes (EEVEE's memory grows while rendering, so each process stays small), skips
frames that are already on disk (safe to re-run after an interruption) and keeps <out_dir>/progress.json up to date:
{"done", "total", "sec_per_frame", "eta_s", "updated"}. frames: "0-299" or "0-299:3" (every 3rd)."""
import sys, os, json, time, subprocess
KIT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
sys.path.insert(0, os.path.join(KIT, "lib"))
job, out, spec, pct, smp = sys.argv[1:6]; nomb = "--nomb" in sys.argv
chunk = int(sys.argv[sys.argv.index("--chunk") + 1]) if "--chunk" in sys.argv else 24
def parse(s):
    r = []
    for part in s.split(","):
        if ":" in part: a, st = part.split(":"); x, y = a.split("-"); r += list(range(int(x), int(y) + 1, int(st)))
        elif "-" in part: x, y = part.split("-"); r += list(range(int(x), int(y) + 1))
        else: r.append(int(part))
    return r
os.makedirs(out, exist_ok=True); frames = parse(spec); total = len(frames); t_start = time.time(); rendered = 0
env = dict(os.environ, STUDIO_KIT=KIT, STUDIO_JOB=os.path.abspath(job)); env.pop("STUDIO_WB", None)
if nomb: env["STUDIO_NOMB"] = "1"
log = open(os.path.join(out, "render.log"), "a")
def have(f): p = os.path.join(out, f"f{f:04d}.jpg"); return os.path.exists(p) and os.path.getsize(p) > 1000
def progress(state="rendering"):
    done = sum(1 for f in frames if have(f)); el = time.time() - t_start; spf = el / rendered if rendered else None
    json.dump(dict(done=done, total=total, sec_per_frame=round(spf, 1) if spf else None, eta_s=round(spf * (total - done)) if spf else None,
                   updated=time.strftime("%H:%M:%S", time.gmtime()), state=state), open(os.path.join(out, "progress.json"), "w"))
jobs = int(sys.argv[sys.argv.index("--jobs") + 1]) if "--jobs" in sys.argv else 1
import threading
from concurrent.futures import ThreadPoolExecutor
lock = threading.Lock()
def run_part(part):
    global rendered
    r = subprocess.run([sys.executable, os.path.join(job, "scene.py"), "--", os.path.abspath(out), ",".join(map(str, part)), str(pct), str(smp)],
                       env=env, stdout=log, stderr=subprocess.STDOUT, cwd=job)
    with lock:
        rendered += sum(1 for f in part if have(f)); progress()
    return r.returncode
size = chunk
for attempt in range(5):                                  # parallel chunks; anything a crashed process left undone is retried, smaller and alone
    todo = [f for f in frames if not have(f)]
    if not todo: break
    parts = [todo[i:i + size] for i in range(0, len(todo), size)]; progress()
    with ThreadPoolExecutor(max_workers=jobs if attempt == 0 else 1) as ex: codes = list(ex.map(run_part, parts))
    size = max(4, size // 2)
if any(not have(f) for f in frames): progress("failed"); sys.exit(f"render incomplete after retries; see {out}/render.log")
progress("done"); print(json.dumps(json.load(open(os.path.join(out, "progress.json")))))

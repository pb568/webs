"""assemble.py <job_dir>: join the kit runtime (rt/*.py) with the job's generated episode.py into <job_dir>/scene.py"""
import os, sys, glob
KIT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
job = sys.argv[1]; parts = sorted(glob.glob(os.path.join(KIT, "rt", "*.py")))
pre = [p for p in parts if os.path.basename(p) < "60"]; post = [p for p in parts if os.path.basename(p) >= "60"]
out = []
for p in pre: out.append(f"# ---- {os.path.basename(p)}\n" + open(p).read())
out.append("# ---- episode.py (generated for this job)\n" + open(os.path.join(job, "episode.py")).read())
for p in post: out.append(f"# ---- {os.path.basename(p)}\n" + open(p).read())
open(os.path.join(job, "scene.py"), "w").write("\n".join(out)); print("scene.py", sum(o.count("\n") for o in out), "lines")

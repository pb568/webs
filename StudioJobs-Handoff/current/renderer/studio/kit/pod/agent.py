"""Studio pod agent: runs inside a RunPod pod and renders a Studio job on its GPU. Python stdlib only.
Started by the pod's start command (director/pod.py sets it):  echo "$AGENT_B64" | base64 -d > /agent.py && exec python3 -u /agent.py
Every request must carry the header X-Studio-Token = $STUDIO_TOKEN (a random per-job token). Files live under /work:
/work/studio/kit (the studio kit), /work/job (the job: scene.py, scene_cfg.json, vo.wav ...).
On start it installs Blender (bpy) + EGL/X libs + ffmpeg in a background thread; GET /health shows the progress.
Safety: if nobody has talked to it for IDLE_S seconds (and nothing is rendering), or for 2 x IDLE_S while rendering, or after MAX_S
in all, it terminates its own pod with the pod-scoped key RunPod puts in the pod (RUNPOD_API_KEY), so a lost worker never leaves
a pod running."""
import hashlib, hmac, json, os, shutil, subprocess, sys, tarfile, threading, time, traceback, urllib.request, urllib.parse, glob
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

TOKEN = os.environ.get("STUDIO_TOKEN", "")
PORT = int(os.environ.get("STUDIO_PORT", "8000"))
W = os.environ.get("STUDIO_WORK", "/work")
IDLE_S = int(os.environ.get("STUDIO_IDLE_S", "1200")); MAX_S = int(os.environ.get("STUDIO_MAX_S", "14400"))
SETUP = os.environ.get("STUDIO_SETUP", "1") == "1"          # 0 on a test machine that already has bpy + ffmpeg
BPY = os.environ.get("STUDIO_BPY", "bpy==5.2.3")
T0 = time.time(); LAST = [time.time()]
STATE = {"setup": "pending", "setup_log": [], "engine": None, "selftest": None, "selfstop": None}
TASKS = {}                                                  # name -> {"proc", "state", "rc", "log", "started"}
os.makedirs(W, exist_ok=True)
APT = ("libegl1 libgl1 libgles2 libglx0 libegl-mesa0 libgl1-mesa-dri libglx-mesa0 libxrender1 libxi6 libxkbcommon0 libsm6 libice6 "
       "libxxf86vm1 libxfixes3 libx11-6 libxext6 libxcursor1 libxinerama1 libxrandr2 libxcb1 libbsd0 libuuid1 ffmpeg ca-certificates")

def log_setup(msg):
    STATE["setup_log"].append(time.strftime("%H:%M:%S ") + msg); STATE["setup_log"] = STATE["setup_log"][-40:]; print("SETUP", msg, flush=True)

def sh(cmd, timeout=1800):
    r = subprocess.run(cmd, shell=True, capture_output=True, text=True, timeout=timeout)
    return r.returncode, (r.stdout + r.stderr)[-2000:]

def setup():
    try:
        STATE["setup"] = "running"
        if SETUP:
            log_setup("apt-get install (EGL, X libs, ffmpeg)")
            rc, out = sh("apt-get update -qq && DEBIAN_FRONTEND=noninteractive apt-get install -y -qq --no-install-recommends " + APT)
            if rc: raise RuntimeError("apt failed: " + out[-600:])
            log_setup("pip install " + BPY)
            rc, out = sh(f"{sys.executable} -m pip install -q --no-cache-dir --root-user-action=ignore {BPY} numpy")
            if rc: raise RuntimeError("pip failed: " + out[-600:])
        # NVIDIA EGL: the driver's libEGL_nvidia is mounted when the pod runs with NVIDIA_DRIVER_CAPABILITIES=all;
        # glvnd also needs its vendor file, which some images lack
        rc, out = sh("ldconfig -p | grep -c libEGL_nvidia.so.0 || true")
        has_nv = out.strip().splitlines()[-1:] != ["0"] if out.strip() else False
        vend = "/usr/share/glvnd/egl_vendor.d/10_nvidia.json"
        if has_nv and not os.path.exists(vend):
            os.makedirs(os.path.dirname(vend), exist_ok=True)
            open(vend, "w").write('{"file_format_version":"1.0.0","ICD":{"library_path":"libEGL_nvidia.so.0"}}\n')
            log_setup("wrote the NVIDIA EGL vendor file")
        rc, smi = sh("nvidia-smi --query-gpu=name,memory.total,driver_version --format=csv,noheader || true", 60)
        STATE["gpu"] = smi.strip(); STATE["nvidia_egl"] = bool(has_nv)
        log_setup(f"ready. GPU: {smi.strip()} | NVIDIA EGL library: {bool(has_nv)}")
        STATE["setup"] = "done"
    except Exception as e:
        STATE["setup"] = "failed"; log_setup("FAILED " + str(e)[:800])

SELFTEST_PY = r'''
import bpy, sys, time, json
eng = sys.argv[sys.argv.index("--") + 1]
s = bpy.context.scene; s.render.resolution_x, s.render.resolution_y = 270, 480
bpy.ops.mesh.primitive_monkey_add(location=(0, 0, 0)); bpy.ops.object.light_add(type="SUN", location=(2, -2, 4))
cam = bpy.data.objects.get("Camera")
if cam is None:
    bpy.ops.object.camera_add(location=(0, -4, 0.5), rotation=(1.48, 0, 0)); cam = bpy.context.object
s.camera = cam
res = {"engine": eng}
if eng == "CYCLES":
    s.render.engine = "CYCLES"; prefs = bpy.context.preferences.addons["cycles"].preferences
    for dt in ("OPTIX", "CUDA"):
        try:
            prefs.compute_device_type = dt; prefs.refresh_devices()
            devs = [d for d in prefs.devices if d.type == dt]
            if devs:
                for d in prefs.devices: d.use = d.type == dt
                res["cycles_device"] = dt; res["devices"] = [d.name for d in devs]; break
        except Exception as e: res["err_" + dt] = str(e)[:200]
    s.cycles.device = "GPU"; s.cycles.samples = 16
else:
    s.render.engine = "BLENDER_EEVEE"; s.eevee.taa_render_samples = 16
t = time.time(); s.render.filepath = "/work/selftest_" + eng + ".png"; bpy.ops.render.render(write_still=True)
res["seconds"] = round(time.time() - t, 2)
if eng != "CYCLES":
    import gpu
    for f in ("vendor_get", "renderer_get", "device_type_get", "backend_type_get"):
        try: res[f] = getattr(gpu.platform, f)()
        except Exception as e: res[f] = "ERR " + str(e)[:100]
print("SELFTEST " + json.dumps(res), flush=True)
'''

def selftest():
    """Which engine renders on this pod's GPU? EEVEE through NVIDIA EGL (the channel look) if possible, otherwise Cycles on the GPU."""
    out = {}
    open(os.path.join(W, "selftest.py"), "w").write(SELFTEST_PY)
    for eng in ("EEVEE", "CYCLES"):
        try:
            r = subprocess.run([sys.executable, os.path.join(W, "selftest.py"), "--", eng], capture_output=True, text=True, timeout=600)
            line = [l for l in (r.stdout + r.stderr).splitlines() if l.startswith("SELFTEST ")]
            res = json.loads(line[-1][9:]) if line else {"error": (r.stdout + r.stderr)[-600:]}
        except Exception as e: res = {"error": str(e)[:300]}
        out[eng] = res
        if eng == "EEVEE" and res.get("device_type_get") not in (None, "SOFTWARE") and "seconds" in res and "NVIDIA" in str(res.get("vendor_get", "")).upper():
            STATE["engine"] = "EEVEE"; break
        if eng == "CYCLES" and res.get("cycles_device") and "seconds" in res: STATE["engine"] = "CYCLES"
    if not STATE["engine"]: STATE["engine"] = "EEVEE_SOFTWARE"   # last resort: EEVEE on the pod's CPUs (slow)
    STATE["selftest"] = out
    return out

def start_task(name, argv, env_extra=None):
    t = TASKS.get(name)
    if t and t["state"] == "running": return {"error": f"{name} is already running"}
    lp = os.path.join(W, f"task_{name}.log"); lf = open(lp, "a")
    env = dict(os.environ, **(env_extra or {}))
    for k in ("STUDIO_TOKEN", "AGENT_B64", "RUNPOD_API_KEY"): env.pop(k, None)      # nothing secret reaches Blender
    p = subprocess.Popen(argv, stdout=lf, stderr=subprocess.STDOUT, env=env, cwd=os.path.join(W, "job") if os.path.isdir(os.path.join(W, "job")) else W)
    TASKS[name] = {"proc": p, "state": "running", "rc": None, "log": lp, "started": time.time()}
    def waiter():
        rc = p.wait(); TASKS[name].update(state="done" if rc == 0 else "failed", rc=rc, ended=time.time())
    threading.Thread(target=waiter, daemon=True).start()
    return {"started": name, "pid": p.pid}

def busy(): return any(t["state"] == "running" for t in TASKS.values()) or STATE["setup"] == "running"

def safe(rel):
    p = os.path.normpath(os.path.join(W, rel))
    if not (p == W or p.startswith(W + os.sep)): raise ValueError("path outside the work folder")
    return p

def tail(p, n=30):
    try: return open(p, errors="replace").read().splitlines()[-n:]
    except Exception: return []

def self_terminate(reason):
    """Last-resort safety net: delete this pod with the pod-scoped key RunPod injects (never Philip's own key)."""
    pid = os.environ.get("RUNPOD_POD_ID"); key = os.environ.get("RUNPOD_API_KEY")
    STATE["selfstop"] = f"{reason}; pod={pid}; key={'yes' if key else 'no'}"; print("SELF-TERMINATE", STATE["selfstop"], flush=True)
    if not (pid and key): return
    for method, url, body in (("DELETE", f"https://api.runpod.io/v2/pods/{pid}", None),
                              ("POST", f"https://api.runpod.io/v2/pods/{pid}/action", b'{"action":"terminate"}'),
                              ("POST", "https://api.runpod.io/graphql?api_key=" + urllib.parse.quote(key),
                               json.dumps({"query": 'mutation { podTerminate(input: {podId: "%s"}) }' % pid}).encode())):
        try:
            rq = urllib.request.Request(url, data=body, method=method, headers={"Authorization": "Bearer " + key, "Content-Type": "application/json"})
            with urllib.request.urlopen(rq, timeout=30) as r: print("self-terminate", method, url.split("?")[0], r.status, flush=True); return
        except Exception as e: print("self-terminate failed", method, url.split("?")[0], str(e)[:200], flush=True)
    sh("runpodctl remove pod " + pid + " || true", 60)

def watchdog():
    while True:
        time.sleep(30); idle = time.time() - LAST[0]
        if time.time() - T0 > MAX_S: self_terminate(f"running longer than {MAX_S}s"); time.sleep(600)
        elif idle > IDLE_S * (2 if busy() else 1): self_terminate(f"no word from the worker for {int(idle)}s"); time.sleep(600)

class H(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    def log_message(self, *a): pass
    def _send(self, code, obj=None, raw=None, ctype="application/json"):
        body = raw if raw is not None else json.dumps(obj).encode()
        self.send_response(code); self.send_header("Content-Type", ctype); self.send_header("Content-Length", str(len(body))); self.end_headers()
        self.wfile.write(body)
    def _auth(self):
        if not TOKEN or not hmac.compare_digest(self.headers.get("X-Studio-Token", ""), TOKEN):
            self._send(401, {"error": "bad token"}); return False
        LAST[0] = time.time(); return True
    def _q(self):
        u = urllib.parse.urlparse(self.path); return u.path, {k: v[0] for k, v in urllib.parse.parse_qs(u.query).items()}
    def _body(self):
        n = int(self.headers.get("Content-Length", "0")); return self.rfile.read(n) if n else b""
    def do_GET(self):
        path, q = self._q()
        if path == "/" : return self._send(200, {"studio_agent": True})
        if not self._auth(): return
        try:
            if path == "/health":
                return self._send(200, {"ok": True, "uptime": int(time.time() - T0), "setup": STATE["setup"], "setup_log": STATE["setup_log"][-8:],
                                        "gpu": STATE.get("gpu"), "nvidia_egl": STATE.get("nvidia_egl"), "engine": STATE["engine"],
                                        "selfstop_key": bool(os.environ.get("RUNPOD_API_KEY")), "pod": os.environ.get("RUNPOD_POD_ID"),
                                        "tasks": {k: {"state": v["state"], "rc": v["rc"]} for k, v in TASKS.items()}})
            if path == "/status":
                name = q.get("name", ""); t = TASKS.get(name, {}); res = {"name": name, "state": t.get("state", "none"), "rc": t.get("rc"),
                                                                         "log": tail(t["log"], int(q.get("n", "25"))) if t else []}
                if q.get("progress"):
                    try: res["progress"] = json.load(open(safe(q["progress"])))
                    except Exception: res["progress"] = None
                if name == "selftest": res["selftest"] = STATE["selftest"]; res["engine"] = STATE["engine"]
                return self._send(200, res)
            if path == "/ls":
                base = safe(q.get("path", "")); out = []
                for p in sorted(glob.glob(os.path.join(base, q.get("glob", "*")))): out.append([os.path.relpath(p, W), os.path.getsize(p) if os.path.isfile(p) else -1])
                return self._send(200, {"files": out})
            if path == "/get":
                p = safe(q["path"]); off = int(q.get("offset", "0")); ln = int(q.get("length", str(16 << 20)))
                with open(p, "rb") as f: f.seek(off); data = f.read(ln)
                return self._send(200, raw=data, ctype="application/octet-stream")
            if path == "/sha256":
                return self._send(200, {"sha256": hashlib.sha256(open(safe(q["path"]), "rb").read()).hexdigest(), "bytes": os.path.getsize(safe(q["path"]))})
            return self._send(404, {"error": "unknown path"})
        except Exception as e: return self._send(500, {"error": str(e)[:500]})
    def do_PUT(self):
        path, q = self._q()
        if not self._auth(): return
        try:
            if path != "/put": return self._send(404, {"error": "unknown path"})
            p = safe(q["path"]); os.makedirs(os.path.dirname(p), exist_ok=True); off = int(q.get("offset", "0")); data = self._body()
            mode = "r+b" if (off and os.path.exists(p)) else "wb"
            with open(p, mode) as f: f.seek(off); f.write(data)
            return self._send(200, {"path": q["path"], "offset": off, "bytes": len(data), "size": os.path.getsize(p)})
        except Exception as e: return self._send(500, {"error": str(e)[:500]})
    def do_POST(self):
        path, q = self._q()
        if not self._auth(): return
        try:
            a = json.loads(self._body() or b"{}")
            if path == "/unpack":                             # {path, sha256, to}
                p = safe(a["path"]); got = hashlib.sha256(open(p, "rb").read()).hexdigest()
                if a.get("sha256") and got != a["sha256"]: return self._send(409, {"error": "sha256 mismatch", "got": got})
                dest = safe(a.get("to", "")); os.makedirs(dest, exist_ok=True)
                with tarfile.open(p) as tf: tf.extractall(dest, filter="data")
                return self._send(200, {"unpacked": a["path"], "to": a.get("to", ""), "sha256": got})
            if path == "/selftest":
                if STATE["setup"] != "done": return self._send(409, {"error": "setup is " + STATE["setup"]})
                def run():
                    TASKS["selftest"] = {"proc": None, "state": "running", "rc": None, "log": os.path.join(W, "task_selftest.log"), "started": time.time()}
                    try: selftest(); TASKS["selftest"].update(state="done", rc=0)
                    except Exception: open(TASKS["selftest"]["log"], "a").write(traceback.format_exc()); TASKS["selftest"].update(state="failed", rc=1)
                threading.Thread(target=run, daemon=True).start(); return self._send(200, {"started": "selftest"})
            if path == "/render":                             # {name, out, frames, pct, samples, nomb, chunk, jobs, engine}
                if STATE["setup"] != "done": return self._send(409, {"error": "setup is " + STATE["setup"]})
                kit = os.path.join(W, "studio", "kit"); job = os.path.join(W, "job"); out = safe(os.path.join("job", a.get("out", "frames")))
                try: os.remove(os.path.join(job, "STOP"))
                except FileNotFoundError: pass
                argv = [sys.executable, os.path.join(kit, "director", "render.py"), job, out, str(a["frames"]), str(a.get("pct", 100)), str(a.get("samples", 48)),
                        "--chunk", str(a.get("chunk", 60)), "--jobs", str(a.get("jobs", 1))] + (["--nomb"] if a.get("nomb") else [])
                eng = a.get("engine") or STATE["engine"] or "EEVEE"
                return self._send(200, start_task(a.get("name", "render"), argv, {"STUDIO_PROFILE": "gpu", "STUDIO_ENGINE": eng}))
            if path == "/encode":                             # {name, dir, out, fps, crf}: frames -> video-only H.264 (+ json side files tar)
                d = safe(os.path.join("job", a.get("dir", "frames"))); o = safe(os.path.join("job", a.get("out", "video.mp4")))
                first = sorted(glob.glob(os.path.join(d, "f*.jpg")))
                if not first: return self._send(409, {"error": "no frames"})
                start = int(os.path.basename(first[0])[1:5]); fps = str(a.get("fps", 30))
                argv = ["ffmpeg", "-v", "error", "-y", "-framerate", fps, "-start_number", str(start), "-i", os.path.join(d, "f%04d.jpg"),
                        "-vf", "scale=1080:1920:flags=lanczos,format=yuv420p", "-c:v", "libx264", "-preset", "medium", "-crf", str(a.get("crf", 16)),
                        "-r", fps, "-movflags", "+faststart", o]
                return self._send(200, start_task(a.get("name", "encode"), argv))
            if path == "/tar":                                # {src, glob, out}: pack files for one download
                src = safe(a["src"]); o = safe(a["out"]); files = sorted(glob.glob(os.path.join(src, a.get("glob", "*"))))
                with tarfile.open(o, "w") as tf:
                    for p in files: tf.add(p, arcname=os.path.relpath(p, src))
                return self._send(200, {"out": a["out"], "files": len(files), "bytes": os.path.getsize(o)})
            if path == "/rm":                                 # {path, glob}: delete files (frames to re-render) inside the job folder
                base = safe(a["path"]); n = 0
                if not base.startswith(os.path.join(W, "job")): return self._send(400, {"error": "only inside job/"})
                for p in glob.glob(os.path.join(base, a.get("glob", "f*.jpg"))):
                    if os.path.isfile(p): os.remove(p); n += 1
                return self._send(200, {"removed": n})
            if path == "/stop":
                open(os.path.join(W, "job", "STOP"), "w").write("stop")
                for t in TASKS.values():
                    if t["state"] == "running" and t["proc"]: t["proc"].terminate()
                return self._send(200, {"stopped": True})
            if path == "/shutdown":
                threading.Thread(target=lambda: (time.sleep(2), self_terminate("asked by the worker")), daemon=True).start()
                return self._send(200, {"terminating": True})
            return self._send(404, {"error": "unknown path"})
        except Exception as e: return self._send(500, {"error": str(e)[:500], "trace": traceback.format_exc()[-800:]})

if __name__ == "__main__":
    if not TOKEN: sys.exit("STUDIO_TOKEN is not set")
    threading.Thread(target=setup, daemon=True).start(); threading.Thread(target=watchdog, daemon=True).start()
    print(f"studio agent on :{PORT}", flush=True)
    ThreadingHTTPServer(("0.0.0.0", PORT), H).serve_forever()

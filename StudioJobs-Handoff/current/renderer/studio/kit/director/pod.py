"""pod.py: rent, drive and delete one RunPod GPU pod for one Studio job (RunPod API v2; the environment's proxy adds the API key).
Money rules live in code here too: `create` refuses unless <job>/gpu_approval.json (Philip's Approve click, copied from the job doc)
matches <job>/gpu_quote.json, and deletes the pod at once if its real hourly cost is above the approved price.

  pod.py quote   <job>                     live prices -> <job>/gpu_quote.json (first available GPU from the preference list)
  pod.py create  <job>                     needs a matching gpu_approval.json -> <job>/pod.json (pod named studio-<job id>)
  pod.py wait    <job> [--max 540]         until the pod runs and its agent finished setup (exit 2 = still waiting, call again)
  pod.py push    <job> [--job-only]        kit (assets.tgz + code.tgz from /home/claude/studio) + the job folder -> pod
  pod.py selftest <job>                    which engine renders on the GPU (EEVEE via NVIDIA, else Cycles) -> <job>/pod_selftest.json
  pod.py render  <job> <out> <frames> <pct> <samples> [--nomb] [--chunk N]     start a render on the pod
  pod.py progress <job> <out> [--max 540]  follow it (exit 0 done, 2 still running, 1 failed)
  pod.py fetch-frames <job> <out>          the rendered JPEGs -> <job>/<out>/ (+ checks.json, events.json)
  pod.py fetch-video  <job> <out>          frames encoded on the pod (1080x1920 H.264, no audio) -> <job>/<out>_video.mp4
  pod.py delete  <job>                     delete the pod, confirm it is gone, record time and cost in <job>/pod.json
  pod.py rm      <job> <out> <first> <last> | all   delete rendered frames on the pod (to re-render them)
  pod.py list                              all pods (id, name, status, $/hr)
  pod.py kill    <pod id>                  delete a leftover pod, only if its name starts with "studio-"
Test against a local agent: STUDIO_AGENT_URL=http://127.0.0.1:8000 STUDIO_FAKE_POD=1 (no RunPod calls)."""
import base64, hashlib, io, json, os, secrets, sys, tarfile, time, urllib.request, urllib.error

API = os.environ.get("STUDIO_RUNPOD_API", "https://api.runpod.io/v2")
KITDIR = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
STUDIO = os.path.dirname(KITDIR)
FAKE = os.environ.get("STUDIO_FAKE_POD") == "1"
IMAGE = os.environ.get("STUDIO_POD_IMAGE", "python:3.13-slim-bookworm")
PREFS = ["NVIDIA GeForce RTX 4090", "NVIDIA L40S", "NVIDIA RTX 6000 Ada Generation", "NVIDIA GeForce RTX 5090", "NVIDIA RTX PRO 4500 Blackwell",
         "NVIDIA L40", "NVIDIA A40", "NVIDIA RTX A6000"]
SEC_PER_FRAME = {"NVIDIA GeForce RTX 5090": 1.2, "NVIDIA GeForce RTX 4090": 1.5, "NVIDIA RTX 6000 Ada Generation": 1.6, "NVIDIA L40S": 1.7,
                 "NVIDIA RTX PRO 4500 Blackwell": 2.0, "NVIDIA L40": 2.0, "NVIDIA A40": 2.6, "NVIDIA RTX A6000": 2.6}   # 100 %, 48 samples (estimate)

def die(msg, code=1): print("ERROR:", msg, flush=True); sys.exit(code)
def jload(p, d=None):
    try: return json.load(open(p))
    except Exception: return d
def jsave(p, o): json.dump(o, open(p + ".tmp", "w"), indent=1); os.replace(p + ".tmp", p)

def api(method, path, body=None, timeout=60):
    """RunPod API v2. No Authorization header: the environment's proxy adds the key."""
    if FAKE: die("STUDIO_FAKE_POD=1: no RunPod calls")
    rq = urllib.request.Request(API + path, method=method, data=json.dumps(body).encode() if body is not None else None,
                                headers={"Content-Type": "application/json", "Accept": "application/json", "Authorization": "Bearer " + os.environ["RUNPOD_API_KEY"]})
    try:
        with urllib.request.urlopen(rq, timeout=timeout) as r: raw = r.read(); return r.status, (json.loads(raw) if raw else {})
    except urllib.error.HTTPError as e:
        raw = e.read()[:2000]
        try: return e.code, json.loads(raw)
        except Exception: return e.code, {"raw": raw.decode(errors="replace")}

def pod_info(job):
    p = jload(os.path.join(job, "pod.json")) or die("no pod.json: create the pod first")
    return p
def agent_url(p): return os.environ.get("STUDIO_AGENT_URL") or f"https://{p['id']}-8000.proxy.runpod.net"
_opener_direct = urllib.request.build_opener(urllib.request.ProxyHandler({}))
def agent(p, method, path, body=None, raw=None, timeout=90, tries=4):
    url = agent_url(p) + path; data = raw if raw is not None else (json.dumps(body).encode() if body is not None else None)
    hdr = {"User-Agent": "studio-worker/2.0", "X-Studio-Token": p["token"], "Content-Type": "application/octet-stream" if raw is not None else "application/json"}
    op = _opener_direct if url.startswith("http://127.0.0.1") else urllib.request.build_opener()
    last = None
    for i in range(tries):
        try:
            with op.open(urllib.request.Request(url, data=data, method=method, headers=hdr), timeout=timeout) as r:
                b = r.read(); return r.status, (b if r.headers.get("Content-Type", "").startswith("application/octet") else (json.loads(b) if b else {}))
        except urllib.error.HTTPError as e:
            b = e.read()[:1500]; last = (e.code, b.decode(errors="replace"))
            if e.code in (401, 404, 409, 500): return e.code, {"error": last[1]}
        except Exception as e: last = (0, str(e)[:300])
        time.sleep(3 + 4 * i)
    return last[0], {"error": last[1]}

# ---------------------------------------------------------------- quote / create / wait / delete
def cmd_quote(job):
    st, r = api("GET", "/catalog/gpus?include=AVAILABILITY&product=POD&cloud=SECURE&count=1")
    if st != 200: die(f"catalog {st}: {str(r)[:300]}")
    gp = {g["id"]: g for g in r.get("gpus", [])}; cfg = jload(os.path.join(job, "scene_cfg.json"), {}); nfr = int(cfg.get("nframes", 360))
    prefs = (jload(os.path.join(job, "gpu_prefs.json")) or {}).get("prefs") or PREFS
    opts = []
    for gid in prefs:
        g = gp.get(gid)
        if not g or not g.get("secure") or (g.get("availability") or "NONE") == "NONE": continue
        usd = float((g.get("price") or {}).get("secure") or 0)
        if usd <= 0: continue
        mins = round(7 + 3 + nfr * SEC_PER_FRAME.get(gid, 2.5) / 60 * 1.15 + 3)        # setup + preview + final (+15 %) + encode/transfer
        opts.append(dict(gpu_id=gid, gpu_name=g.get("name", gid), count=1, cloud="SECURE", usd_hr=usd, availability=g.get("availability"),
                         vram_gb=g.get("memory"), est_minutes=mins, est_usd=round(usd * mins / 60, 2)))
    if not opts: die("no preferred GPU is available on Secure Cloud right now", 3)
    q = dict(opts[0], quoted_at=int(time.time() * 1000), alternatives=opts[1:]); jsave(os.path.join(job, "gpu_quote.json"), q); print(json.dumps(q))

def approved(job):
    q = jload(os.path.join(job, "gpu_quote.json")) or die("no gpu_quote.json")
    a = jload(os.path.join(job, "gpu_approval.json")) or die("no gpu_approval.json: Philip has not approved a GPU for this job", 4)
    for k in ("gpu_id", "count", "cloud"):
        if a.get(k) != q.get(k): die(f"approval does not match the quote ({k}: {a.get(k)} vs {q.get(k)})", 4)
    if float(a.get("usd_hr", 0)) < float(q["usd_hr"]) - 1e-9: die("approved price is below the quoted price", 4)
    return q, a

def cmd_create(job):
    q, a = approved(job); jid = os.path.basename(os.path.normpath(job)); name = f"studio-{jid}"
    old = jload(os.path.join(job, "pod.json"))
    if old and not old.get("deleted"): die(f"this job already has pod {old['id']} (delete it first)")
    st, r = api("GET", "/pods")
    if st != 200: die("Cannot verify existing pods")
    if any(p.get("name") == name and p.get("status") not in ("TERMINATED",) for p in r.get("pods", [])):
        die(f"a pod named {name} already exists; not creating a second one")
    tok = secrets.token_urlsafe(32); agent_b64 = base64.b64encode(open(os.path.join(KITDIR, "pod", "agent.py"), "rb").read()).decode()
    body = dict(name=name, image=IMAGE, gpu=dict(id=q["gpu_id"], count=int(q["count"])), cloud=q["cloud"], disk=40, ports=["8000/http"],
                env={"STUDIO_TOKEN": tok, "AGENT_B64": agent_b64, "NVIDIA_DRIVER_CAPABILITIES": "all", "STUDIO_IDLE_S": "1200", "STUDIO_MAX_S": "10800"},
                entrypoint=["bash", "-c"], cmd=['echo "$AGENT_B64" | base64 -d > /agent.py && exec python3 -u /agent.py'])
    st, r = api("POST", "/pods", body, timeout=120)
    if st not in (200, 201):
        st2, r2 = api("GET", "/pods")                                           # the first try may have succeeded after all
        if st2 == 200: r = next((p for p in r2.get("pods", []) if p.get("name") == name), None) or die(f"create failed {st}: {str(r)[:400]}", 5)
        else: die(f"create failed {st}: {str(r)[:400]}", 5)
    pod = dict(id=r["id"], name=name, token=tok, gpu_id=q["gpu_id"], count=q["count"], cost=r.get("cost"), created=time.time(), status=r.get("status"))
    jsave(os.path.join(job, "pod.json"), pod)
    cost = r.get("cost")
    if cost is not None and float(cost) > float(a["usd_hr"]) + 1e-9:
        print(f"pod cost ${cost}/hr is above the approved ${a['usd_hr']}/hr: deleting it now"); cmd_delete(job); die("price above approval", 6)
    print(json.dumps({k: v for k, v in pod.items() if k != "token"}))

def cmd_wait(job, mx=540):
    p = pod_info(job); t0 = time.time(); last = None
    while time.time() - t0 < mx:
        if not FAKE:
            st, r = api("GET", f"/pods/{p['id']}")
            if st == 200:
                last = r.get("status"); p.update(status=last, cost=r.get("cost", p.get("cost"))); jsave(os.path.join(job, "pod.json"), p)
                if last in ("EXITED", "ERROR", "TERMINATED"): die(f"pod is {last}", 7)
        if FAKE or last == "RUNNING":
            st, h = agent(p, "GET", "/health", timeout=20, tries=1)
            if st == 200:
                if h.get("setup") == "done": print(json.dumps(h)); return
                if h.get("setup") == "failed": print(json.dumps(h)); die("pod setup failed", 8)
                last = "setup: " + " | ".join(h.get("setup_log", [])[-1:])
        print(time.strftime("%H:%M:%S"), last, flush=True); time.sleep(15)
    print("still waiting:", last); sys.exit(2)

def cmd_delete(job):
    p = jload(os.path.join(job, "pod.json")) or die("no pod.json")
    if p.get("deleted"): print("already deleted"); return
    if not p["name"].startswith("studio-"): die("refusing to delete a pod not named studio-*")
    if not FAKE:
        st, r = api("DELETE", f"/pods/{p['id']}")
        if st not in (200, 202, 204, 404):
            st, r = api("POST", f"/pods/{p['id']}/action", {"action": "terminate"})
        gone = False
        for _ in range(20):
            st, r = api("GET", "/pods")
            if st == 200 and not any(x.get("id") == p["id"] and x.get("status") != "TERMINATED" for x in r.get("pods", [])): gone = True; break
            time.sleep(6)
        if not gone: die(f"pod {p['id']} still listed after delete; try again", 9)
    up = time.time() - p["created"]; usd = round(float(p.get("cost") or 0) * up / 3600, 3)
    p.update(deleted=time.time(), uptime_min=round(up / 60, 1), est_usd=usd); jsave(os.path.join(job, "pod.json"), p)
    print(json.dumps({"deleted": p["id"], "uptime_min": p["uptime_min"], "est_usd": usd}))

def cmd_rm(job, out, a, b):
    p = pod_info(job); n = 0
    if a == "all":
        st, r = agent(p, "POST", "/rm", {"path": f"job/{out}", "glob": "f*.jpg"}); print("removed", (r or {}).get("removed", 0), "frames"); return
    for f in range(int(a), int(b) + 1):
        st, r = agent(p, "POST", "/rm", {"path": f"job/{out}", "glob": f"f{f:04d}.jpg"}); n += (r or {}).get("removed", 0)
    print("removed", n, "frames")

def cmd_kill(pid):
    st, r = api("GET", "/pods"); pod = next((x for x in r.get("pods", []) if x.get("id") == pid), None) if st == 200 else None
    if not pod: die(f"pod {pid} not found")
    if not str(pod.get("name", "")).startswith("studio-"): die(f"refusing: pod {pid} is {pod.get('name')!r}, not a studio- pod")
    st, r = api("DELETE", f"/pods/{pid}"); print("delete", pid, st)

def cmd_list():
    st, r = api("GET", "/pods")
    for p in r.get("pods", []): print(p.get("id"), p.get("name"), p.get("status"), (p.get("gpu") or {}).get("id") if isinstance(p.get("gpu"), dict) else p.get("gpu"), p.get("cost"))

# ---------------------------------------------------------------- files to / from the pod
CH = 8 << 20
def put_file(p, local, remote):
    size = os.path.getsize(local); off = 0
    with open(local, "rb") as f:
        while True:
            b = f.read(CH)
            if not b and off: break
            st, r = agent(p, "PUT", f"/put?path={remote}&offset={off}", raw=b, timeout=120)
            if st != 200: die(f"upload {remote} at {off}: {st} {r}")
            off += len(b)
            if not b or off >= size: break
    st, r = agent(p, "GET", f"/sha256?path={remote}")
    want = hashlib.sha256(open(local, "rb").read()).hexdigest()
    if st != 200 or r.get("sha256") != want: die(f"upload {remote}: checksum mismatch")
    return want

def get_file(p, remote, local):
    st, ls = agent(p, "GET", f"/sha256?path={remote}")
    if st != 200: die(f"no {remote} on the pod: {ls}")
    size = ls["bytes"]; off = 0
    with open(local + ".part", "wb") as f:
        while off < size:
            st, b = agent(p, "GET", f"/get?path={remote}&offset={off}&length={CH}", timeout=120)
            if st != 200 or not isinstance(b, bytes): die(f"download {remote} at {off}: {st}")
            f.write(b); off += len(b)
    if hashlib.sha256(open(local + ".part", "rb").read()).hexdigest() != ls["sha256"]: die(f"download {remote}: checksum mismatch")
    os.replace(local + ".part", local)

SKIP = ("preview", "frames", "out", "check_", "final", "_", "pod.json", "pod_", "gpu_", "wav16")
def job_tar(job):
    bio = io.BytesIO()
    with tarfile.open(fileobj=bio, mode="w:gz") as tf:
        for n in sorted(os.listdir(job)):
            if any(n.startswith(s) for s in SKIP) or os.path.isdir(os.path.join(job, n)): continue
            tf.add(os.path.join(job, n), arcname=n)
    return bio.getvalue()

def cmd_push(job, job_only=False):
    p = pod_info(job)
    if not job_only:
        for name in ("assets", "code"):
            local = os.path.join(STUDIO, f"{name}.tgz")
            if not os.path.exists(local): die(f"missing {local} (assemble the kit first)")
            sha = put_file(p, local, f"up/{name}.tgz"); st, r = agent(p, "POST", "/unpack", {"path": f"up/{name}.tgz", "sha256": sha, "to": "studio"}, timeout=180)
            if st != 200: die(f"unpack {name}: {r}")
            print(name, "on the pod", flush=True)
        # newer kit code from this machine wins (the code part may be older than local fixes)
    data = job_tar(job); tmp = os.path.join(job, "_jobpush.tgz"); open(tmp, "wb").write(data)
    sha = put_file(p, tmp, "up/job.tgz"); st, r = agent(p, "POST", "/unpack", {"path": "up/job.tgz", "sha256": sha, "to": "job"}, timeout=120)
    os.remove(tmp)
    if st != 200: die(f"unpack job: {r}")
    print("job folder on the pod")

def cmd_selftest(job, mx=540):
    p = pod_info(job); st, r = agent(p, "POST", "/selftest", {})
    if st != 200: die(f"selftest: {r}")
    t0 = time.time()
    while time.time() - t0 < mx:
        st, r = agent(p, "GET", "/status?name=selftest")
        if r.get("state") in ("done", "failed"):
            jsave(os.path.join(job, "pod_selftest.json"), r); print(json.dumps({"engine": r.get("engine"), "selftest": r.get("selftest")})); return
        time.sleep(10)
    die("selftest still running", 2)

def cmd_render(job, out, frames, pct, smp, nomb, chunk):
    p = pod_info(job)
    st, r = agent(p, "POST", "/render", {"name": out, "out": out, "frames": frames, "pct": int(pct), "samples": int(smp), "nomb": nomb, "chunk": chunk})
    if st != 200 or "error" in r: die(f"render: {r}")
    print(json.dumps(r))

def cmd_progress(job, out, mx=540):
    p = pod_info(job); t0 = time.time(); r = {}
    while True:
        st, r = agent(p, "GET", f"/status?name={out}&progress=job/{out}/progress.json&n=6")
        pr = (r or {}).get("progress") or {}
        print(time.strftime("%H:%M:%S"), r.get("state"), f"{pr.get('done')}/{pr.get('total')}", f"{pr.get('sec_per_frame')} s/frame", f"eta {pr.get('eta_s')} s", flush=True)
        if r.get("state") == "done": jsave(os.path.join(job, f"{out}_progress.json"), pr); return
        if r.get("state") == "failed": print("\n".join(r.get("log", []))); sys.exit(1)
        if time.time() - t0 > mx: sys.exit(2)
        time.sleep(20)

def cmd_fetch_frames(job, out):
    p = pod_info(job); st, r = agent(p, "POST", "/tar", {"src": f"job/{out}", "glob": "f*.jpg", "out": f"job/{out}.tar"}, timeout=120)
    if st != 200: die(f"tar: {r}")
    local = os.path.join(job, f"_{out}.tar"); get_file(p, f"job/{out}.tar", local)
    d = os.path.join(job, out); os.makedirs(d, exist_ok=True)
    with tarfile.open(local) as tf: tf.extractall(d, filter="data")
    os.remove(local)
    for side in ("checks.json", "events.json"):
        try: get_file(p, f"job/{side}", os.path.join(job, side))
        except SystemExit: print("note: no", side, "on the pod")
    print(out, len([f for f in os.listdir(d) if f.endswith(".jpg")]), "frames fetched")

def cmd_fetch_video(job, out, mx=540):
    p = pod_info(job); st, r = agent(p, "POST", "/encode", {"name": f"enc_{out}", "dir": out, "out": f"{out}_video.mp4", "crf": 18})
    if st != 200 or "error" in r: die(f"encode: {r}")
    t0 = time.time()
    while time.time() - t0 < mx:
        st, r = agent(p, "GET", f"/status?name=enc_{out}")
        if r.get("state") == "done": break
        if r.get("state") == "failed": die("encode failed: " + " | ".join(r.get("log", [])))
        time.sleep(8)
    get_file(p, f"job/{out}_video.mp4", os.path.join(job, f"{out}_video.mp4"))
    for side in ("checks.json", "events.json"):
        try: get_file(p, f"job/{side}", os.path.join(job, side))
        except SystemExit: print("note: no", side, "on the pod")
    print("video:", os.path.join(job, f"{out}_video.mp4"))

if __name__ == "__main__":
    a = sys.argv[1:]
    if not a: print(__doc__); sys.exit(0)
    opt = lambda k, d: type(d)(a[a.index(k) + 1]) if k in a else d
    c = a[0]
    if c == "list": cmd_list()
    elif c == "quote": cmd_quote(a[1])
    elif c == "create": cmd_create(a[1])
    elif c == "wait": cmd_wait(a[1], opt("--max", 540))
    elif c == "push": cmd_push(a[1], "--job-only" in a)
    elif c == "selftest": cmd_selftest(a[1])
    elif c == "render": cmd_render(a[1], a[2], a[3], a[4], a[5], "--nomb" in a, opt("--chunk", 120))
    elif c == "progress": cmd_progress(a[1], a[2], opt("--max", 540))
    elif c == "fetch-frames": cmd_fetch_frames(a[1], a[2])
    elif c == "fetch-video": cmd_fetch_video(a[1], a[2])
    elif c == "delete": cmd_delete(a[1])
    elif c == "rm": cmd_rm(a[1], a[2], a[3], a[4] if len(a) > 4 else None)
    elif c == "kill": cmd_kill(a[1])
    else: die("unknown command " + c)

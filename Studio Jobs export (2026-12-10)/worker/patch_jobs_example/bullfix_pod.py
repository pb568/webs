"""bullfix_pod.py - helper for PATCH jobs (re-render some frames of an existing video from a packaged Blender scene).
Runs on the worker next to the kit's director/pod.py (same pod, same agent, same money rules - this file creates no pods).

  python3 bullfix_pod.py join  <job>         join the fetched package parts (found by sha256 under /home/claude/studio/parts and
                                              /tmp/claude-tool-results) into <job>/_pkg.tgz, check the whole-package sha256,
                                              and unpack it into <job> (gives <job>/ch2/...)
  python3 bullfix_pod.py check <job>         free CPU build check: build the scene once without rendering (about 3-5 min)
  python3 bullfix_pod.py ship  <job>         send <job>/_pkg.tgz to the pod (8 MB chunks, sha256 checked) and unpack it into the
                                              pod's job folder. Run it right after `pod.py push <job>`.
  python3 bullfix_pod.py pack  <job> <out>   tar <job>/<out>/f*.jpg and split it into 28 MiB parts <job>/up_<out>/<out>_NN.woff2
                                              + <job>/up_<out>/parts.json (sha256 of each part and of the whole tar)
"""
import glob, hashlib, json, os, subprocess, sys, tarfile

KIT = "/home/claude/studio/kit"
def sha(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 22), b""): h.update(b)
    return h.hexdigest()

def join(job):
    man = json.load(open(os.path.join(job, "manifest.json"))); pk = man["package"]
    blobs = {}
    for f in glob.glob("/home/claude/studio/parts/**/*", recursive=True) + glob.glob("/tmp/claude-tool-results/**/*", recursive=True):
        if os.path.isfile(f) and os.path.getsize(f) in {p["bytes"] for p in pk["parts"]}: blobs.setdefault(sha(f), f)
    missing = [p["name"] for p in pk["parts"] if p["sha256"] not in blobs]
    if missing: sys.exit("MISSING parts (Artifact read them again): " + ", ".join(missing))
    out = os.path.join(job, "_pkg.tgz")
    with open(out, "wb") as o:
        for p in pk["parts"]: o.write(open(blobs[p["sha256"]], "rb").read())
    got = sha(out)
    if got != pk["sha256"]: sys.exit(f"PACKAGE SHA MISMATCH: {got} != {pk['sha256']}")
    with tarfile.open(out) as tf: tf.extractall(job, filter="data")
    scene = os.path.join(job, "ch2", "episodes", "bull", "scene.py")
    md5 = hashlib.md5(open(scene, "rb").read()).hexdigest()
    if md5 != man["scene_md5"]: sys.exit(f"scene.py md5 {md5} != {man['scene_md5']}")
    os.makedirs(os.path.join(job, "ch2", "episodes", "bull", "audio"), exist_ok=True)
    n = sum(len(fs) for _, _, fs in os.walk(os.path.join(job, "ch2")))
    print(json.dumps({"import": "ok", "package_sha256": got, "bytes": os.path.getsize(out), "files": n, "scene_md5": md5}))

def check(job):
    log = os.path.join(job, "build_check.log")
    env = dict(os.environ, CH2_NO_RENDER="1")
    with open(log, "w") as lf:
        rc = subprocess.run([sys.executable, os.path.join(job, "scene.py"), "--", os.path.join(job, "cpucheck"), "0", "100", "24"],
                            env=env, cwd=job, stdout=lf, stderr=subprocess.STDOUT, timeout=1800).returncode
    txt = open(log, errors="replace").read()
    built = "scene built, not rendering" in txt; missing = [l for l in txt.splitlines() if "missing model" in l or "Traceback" in l]
    res = {"build_rc": rc, "built": built, "problems": missing[:10]}
    print(json.dumps(res))
    if rc != 0 or not built or missing: sys.exit(1)

def ship(job):
    sys.path.insert(0, os.path.join(KIT, "director")); import pod
    p = pod.pod_info(job); local = os.path.join(job, "_pkg.tgz")
    want = pod.put_file(p, local, "up/bullfix_ch2.tgz")
    st, r = pod.agent(p, "POST", "/unpack", {"path": "up/bullfix_ch2.tgz", "sha256": want, "to": "job"}, timeout=600)
    if st != 200: sys.exit(f"unpack on the pod: {st} {r}")
    st, ls = pod.agent(p, "GET", "/ls?path=job&glob=*")
    print(json.dumps({"shipped": True, "sha256": want, "pod_job": ls.get("files") if isinstance(ls, dict) else ls}))

def pack(job, out):
    src = os.path.join(job, out); fs = sorted(glob.glob(os.path.join(src, "f*.jpg")))
    if not fs: sys.exit("no frames in " + src)
    d = os.path.join(job, "up_" + out); os.makedirs(d, exist_ok=True)
    tarp = os.path.join(job, f"_{out}_frames.tar")
    with tarfile.open(tarp, "w") as tf:
        for f in fs: tf.add(f, arcname=os.path.basename(f))
    whole = sha(tarp); parts = []; CH = 28 << 20
    with open(tarp, "rb") as f:
        i = 0
        while True:
            b = f.read(CH)
            if not b: break
            pp = os.path.join(d, f"{out}_{i:02d}.woff2"); open(pp, "wb").write(b)
            parts.append({"name": os.path.basename(pp), "path": pp, "bytes": len(b), "sha256": hashlib.sha256(b).hexdigest()}); i += 1
    info = {"frames": [int(os.path.basename(f)[1:5]) for f in fs], "count": len(fs), "tar_sha256": whole, "tar_bytes": os.path.getsize(tarp), "parts": parts}
    json.dump(info, open(os.path.join(d, "parts.json"), "w"), indent=1)
    print(json.dumps({k: v for k, v in info.items() if k != "frames"} | {"first": info["frames"][0], "last": info["frames"][-1]}))

if __name__ == "__main__":
    a = sys.argv[1:]
    if not a: sys.exit(__doc__)
    {"join": lambda: join(a[1]), "check": lambda: check(a[1]), "ship": lambda: ship(a[1]), "pack": lambda: pack(a[1], a[2])}[a[0]]()

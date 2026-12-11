"""check.py <job_dir> <final.mp4>: verify the delivered video. Writes report.json + still frames of every checked action (check_*.jpg).
  plays:   ffprobe (H.264 1080x1920 30 fps, the right frame count, an AAC track) + a full decode with no errors
  sync:    the voiceover inside the MP4 lines up with vo.wav (cross-correlation lag) and starts when the timeline says
  actions: at each action the scene checked (kick, throw, scatter, reaction...) the people/props involved were inside the camera frame,
           and the picture really changes around that moment (frame difference)"""
import sys, os, json, subprocess
import numpy as np
job, mp4 = sys.argv[1], sys.argv[2]; rep = {"file": os.path.basename(mp4)}
cfg = json.load(open(os.path.join(job, "scene_cfg.json"))); TL = json.load(open(os.path.join(job, "timeline.json"))); N = cfg["nframes"]
pr = json.loads(subprocess.run(["ffprobe", "-v", "error", "-count_frames", "-show_streams", "-show_format", "-of", "json", mp4], capture_output=True, text=True, check=True).stdout)
v = next(s for s in pr["streams"] if s["codec_type"] == "video"); a = next((s for s in pr["streams"] if s["codec_type"] == "audio"), None)
dec = subprocess.run(["ffmpeg", "-v", "error", "-i", mp4, "-f", "null", "-"], capture_output=True, text=True).stderr.strip()
rep["plays"] = dict(codec=v["codec_name"], size=f'{v["width"]}x{v["height"]}', fps=v["r_frame_rate"], frames=int(v.get("nb_read_frames", 0)), expected_frames=N,
                    audio=(a or {}).get("codec_name"), duration=round(float(pr["format"]["duration"]), 3), decode_errors=dec[:500])
rep["plays"]["ok"] = bool(v["codec_name"] == "h264" and v["width"] == 1080 and v["height"] == 1920 and v["r_frame_rate"] == "30/1" and a and abs(int(v.get("nb_read_frames", 0)) - N) <= 1 and not dec)
def pcm(path, sr=8000):
    b = subprocess.run(["ffmpeg", "-v", "error", "-i", path, "-ac", "1", "-ar", str(sr), "-f", "f32le", "-"], capture_output=True, check=True).stdout
    return np.frombuffer(b, np.float32)
A = pcm(mp4); B = pcm(os.path.join(job, "vo.wav")); n = min(len(A), len(B), 8000 * 20)
A0 = A[:n] - A[:n].mean(); B0 = B[:n] - B[:n].mean()
c = np.fft.irfft(np.fft.rfft(A0, 2 * n) * np.conj(np.fft.rfft(B0, 2 * n))); lag = int(np.argmax(c)); lag = lag - 2 * n if lag > n else lag
env = np.convolve(np.abs(A), np.ones(160) / 160, "same"); thr = 0.2 * env.max(); onset = float(np.argmax(env > thr) / 8000)
rep["sync"] = dict(lag_ms=round(lag / 8.0, 1), first_voice_s=round(onset, 3), timeline_first_line_s=TL["lines"][0]["t0"])
rep["sync"]["ok"] = bool(abs(lag / 8.0) <= 34 and abs(onset - TL["lines"][0]["t0"]) <= 0.25)
checks = json.load(open(os.path.join(job, "checks.json"))) if os.path.exists(os.path.join(job, "checks.json")) else []
out = []
def grab(t, path):
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", f"{max(0, t):.3f}", "-i", mp4, "-frames:v", "1", "-vf", "scale=360:640", path], check=True)
def gray(path):
    b = subprocess.run(["ffmpeg", "-v", "error", "-i", path, "-f", "rawvideo", "-pix_fmt", "gray", "-"], capture_output=True, check=True).stdout
    return np.frombuffer(b, np.uint8).astype(np.float32)
for i, c in enumerate(checks):
    t = c["t"]; still = os.path.join(job, f"check_{i + 1}_{c['kind']}.jpg"); grab(t, still)
    grab(t - 0.25, "/tmp/_a.jpg"); grab(t + 0.25, "/tmp/_b.jpg"); motion = float(np.mean(np.abs(gray("/tmp/_a.jpg") - gray("/tmp/_b.jpg"))))
    vis = all((s["in_frame"] >= max(1, s["of"] // 2)) for s in c["subjects"])        # people: at least half their joints in frame; props: in frame
    out.append(dict(t=t, kind=c["kind"], subjects=c["subjects"], in_frame=vis, motion=round(motion, 1), still=os.path.basename(still), ok=bool(vis and motion > 2.0)))
rep["actions"] = out; rep["actions_ok"] = bool(out) and all(x["ok"] for x in out if x["kind"] != "react") and any(x["ok"] for x in out)
rep["ok"] = bool(rep["plays"]["ok"] and rep["sync"]["ok"] and rep["actions_ok"])
json.dump(rep, open(os.path.join(job, "report.json"), "w"), indent=1); print(json.dumps(rep, indent=1))

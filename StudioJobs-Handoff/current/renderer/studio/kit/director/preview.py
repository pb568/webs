"""preview.py <job_dir> <frames_dir> <step> <out.mp4>: a quick preview video from every <step>-th frame (+ the mix, or the bare voiceover)"""
import sys, os, glob, subprocess, tempfile, json
job, fd, step, out = sys.argv[1], sys.argv[2], int(sys.argv[3]), sys.argv[4]
fs = sorted(glob.glob(os.path.join(fd, "f*.jpg"))); tmp = tempfile.mkdtemp()
for i, f in enumerate(fs): os.symlink(os.path.abspath(f), os.path.join(tmp, f"s{i:05d}.jpg"))
aud = os.path.join(job, "mix.wav") if os.path.exists(os.path.join(job, "mix.wav")) else os.path.join(job, "vo.wav")
dur = json.load(open(os.path.join(job, "scene_cfg.json")))["nframes"] / 30
subprocess.run(["ffmpeg", "-v", "error", "-y", "-framerate", f"{30 / step:.4f}", "-i", os.path.join(tmp, "s%05d.jpg"), "-i", aud, "-map", "0:v", "-map", "1:a",
                "-vf", "scale=540:960:flags=lanczos,format=yuv420p", "-r", "30", "-c:v", "libx264", "-crf", "26", "-preset", "veryfast", "-c:a", "aac", "-b:a", "128k",
                "-t", f"{dur:.3f}", "-movflags", "+faststart", out], check=True)
print("wrote", out, len(fs), "frames")

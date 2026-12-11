"""Word-level transcript of a voiceover (runs in the cloud workspace).

Usage: python3 transcribe.py <audio_or_video> <out.json> [model_dir]
Writes {"text": ..., "words": [{"w": "Dig", "s": 0.42, "e": 0.71}, ...]} (seconds).
Model: NeMo Parakeet TDT 0.6B v2 (int8) via sherpa-onnx, from the k2-fsa GitHub releases:
  https://github.com/k2-fsa/sherpa-onnx/releases/download/asr-models/sherpa-onnx-nemo-parakeet-tdt-0.6b-v2-int8.tar.bz2
"""
import json, subprocess, sys, os
import numpy as np
import sherpa_onnx

src, out = sys.argv[1], sys.argv[2]
md = sys.argv[3] if len(sys.argv) > 3 else "/home/claude/asr/sherpa-onnx-nemo-parakeet-tdt-0.6b-v2-int8"
SR = 16000
pcm = subprocess.run(["ffmpeg", "-v", "error", "-i", src, "-ac", "1", "-ar", str(SR), "-f", "s16le", "-"],
                     capture_output=True, check=True).stdout
audio = np.frombuffer(pcm, np.int16).astype(np.float32) / 32768.0

rec = sherpa_onnx.OfflineRecognizer.from_transducer(
    encoder=f"{md}/encoder.int8.onnx", decoder=f"{md}/decoder.int8.onnx", joiner=f"{md}/joiner.int8.onnx",
    tokens=f"{md}/tokens.txt", model_type="nemo_transducer", num_threads=os.cpu_count() or 2)

# decode in ~25 s windows cut at quiet points so long files stay accurate
def quiet_cut(a, target, span=3.0):
    lo, hi = int((target - span) * SR), int((target + span) * SR)
    lo, hi = max(lo, 0), min(hi, len(a))
    if hi - lo < SR: return int(target * SR)
    win = int(0.05 * SR)
    e = np.convolve(a[lo:hi] ** 2, np.ones(win), "valid")
    return lo + int(np.argmin(e)) + win // 2

bounds, pos = [0], 0
while len(audio) - pos > 30 * SR:
    pos = quiet_cut(audio, pos / SR + 25.0); bounds.append(pos)
bounds.append(len(audio))

words = []
for a, b in zip(bounds[:-1], bounds[1:]):
    st = rec.create_stream(); st.accept_waveform(SR, audio[a:b]); rec.decode_stream(st)
    r = st.result; off = a / SR
    toks, ts = list(r.tokens), list(r.timestamps)
    durs = list(getattr(r, "durations", []) or [])
    for i, (tok, t0) in enumerate(zip(toks, ts)):
        t0 = float(t0) + off
        t1 = (float(durs[i]) + t0) if i < len(durs) and durs[i] else None
        new = tok.startswith(" ") or tok.startswith("▁") or not words or i == 0
        # "of15" -> "of 15": a digit glued to a letter starts a new word
        if not new and words and tok[:1].isdigit() and words[-1]["w"][-1:].isalpha(): new = True
        piece = tok.replace("▁", " ").strip() if new else tok
        if new and piece:
            words.append({"w": piece, "s": round(t0, 3), "e": round(t1 or t0 + 0.2, 3)})
        elif words:
            words[-1]["w"] += piece
            words[-1]["e"] = round(t1 or t0 + 0.2, 3)
# word end = next word start when the gap is tiny (TDT durations can be short)
for w0, w1 in zip(words, words[1:]):
    if w1["s"] - w0["e"] < 0.12: w0["e"] = w1["s"]
json.dump({"text": " ".join(w["w"] for w in words), "duration": round(len(audio) / SR, 3), "words": words},
          open(out, "w"), indent=1)
print(f"{len(words)} words, {len(audio) / SR:.1f}s ->", out)

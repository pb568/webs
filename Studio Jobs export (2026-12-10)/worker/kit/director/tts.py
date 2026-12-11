"""tts.py: the voiceover and its real timing.

  python3 tts.py speak  <job_dir> <voice> [speed]   reads <job>/script.txt -> vo.wav (24 kHz mono) + timeline.json
  python3 tts.py upload <job_dir>                    reads <job>/vo_upload.wav (any rate) -> vo.wav + timeline.json (lines from the transcript,
                                                     or from <job>/script.txt when given, aligned to the words that were actually heard)

timeline.json = {"duration", "lines": [{"id", "text", "t0", "t1"}], "words": [{"w", "s", "e", "line"}], "source"}
Line times come from where each line really sits in vo.wav; word times from the Parakeet transcript of vo.wav (sherpa-onnx), so the
animation is driven by the voice you hear. Models: Kokoro (TTS) and Parakeet TDT 0.6B (ASR), downloaded from the sherpa-onnx releases.
"""
import sys, os, re, json, subprocess, difflib, wave
import numpy as np

MODELS = os.environ.get("STUDIO_MODELS", "/tmp/studio_models")
KOKORO = os.path.join(MODELS, "kokoro-int8-multi-lang-v1_0")
PARAKEET = os.path.join(MODELS, "sherpa-onnx-nemo-parakeet-tdt-0.6b-v2-int8")
REL = "https://github.com/k2-fsa/sherpa-onnx/releases/download"
VOICES = {"af_heart": 3, "af_bella": 2, "af_nicole": 6, "af_sarah": 9, "am_adam": 11, "am_echo": 12, "am_eric": 13, "am_fenrir": 14, "am_liam": 15,
          "am_michael": 16, "am_onyx": 17, "am_puck": 18, "bf_alice": 20, "bf_emma": 21, "bm_george": 26, "bm_lewis": 27}
GAP = 0.16                                  # silence between lines (the channel's pace is fast)

def fetch(name, url):
    d = os.path.join(MODELS, name)
    if os.path.isdir(d): return d
    os.makedirs(MODELS, exist_ok=True); tb = d + ".tar.bz2"
    subprocess.run(["curl", "-sSL", "--retry", "3", "-o", tb, url], check=True)
    subprocess.run(["tar", "xjf", tb, "-C", MODELS], check=True); os.remove(tb); return d

def split_lines(text):
    text = re.sub(r"\s+", " ", text.strip())
    parts = [p.strip() for p in re.split(r"(?<=[.!?])\s+", text) if p.strip()]
    return [{"id": f"L{i + 1}", "text": p} for i, p in enumerate(parts)]

def write_wav(path, x, sr):
    w = wave.open(path, "wb"); w.setnchannels(1); w.setsampwidth(2); w.setframerate(sr)
    w.writeframes((np.clip(x, -1, 1) * 32767).astype(np.int16).tobytes()); w.close()

def read_audio(path, sr=16000):
    pcm = subprocess.run(["ffmpeg", "-v", "error", "-i", path, "-ac", "1", "-ar", str(sr), "-f", "s16le", "-"], capture_output=True, check=True).stdout
    return np.frombuffer(pcm, np.int16).astype(np.float32) / 32768.0

def trim(x, sr, thr=0.01):
    """drop leading/trailing silence (keeps 30 ms)"""
    idx = np.where(np.abs(x) > thr)[0]
    if len(idx) == 0: return x
    a = max(0, idx[0] - int(0.03 * sr)); b = min(len(x), idx[-1] + int(0.05 * sr)); return x[a:b]

def asr_words(wav_path):
    import sherpa_onnx
    fetch("sherpa-onnx-nemo-parakeet-tdt-0.6b-v2-int8", f"{REL}/asr-models/sherpa-onnx-nemo-parakeet-tdt-0.6b-v2-int8.tar.bz2")
    a = read_audio(wav_path, 16000)
    rec = sherpa_onnx.OfflineRecognizer.from_transducer(encoder=f"{PARAKEET}/encoder.int8.onnx", decoder=f"{PARAKEET}/decoder.int8.onnx",
            joiner=f"{PARAKEET}/joiner.int8.onnx", tokens=f"{PARAKEET}/tokens.txt", model_type="nemo_transducer", num_threads=os.cpu_count() or 2)
    words = []; step = 25 * 16000; off = 0
    while off < len(a):
        seg = a[off:off + step]; s = rec.create_stream(); s.accept_waveform(16000, seg); rec.decode_stream(s); r = s.result
        toks, ts = list(r.tokens), list(r.timestamps); durs = list(getattr(r, "durations", []) or [])
        for i, (tok, t0) in enumerate(zip(toks, ts)):
            t0 = float(t0) + off / 16000; t1 = (float(durs[i]) + t0) if i < len(durs) and durs[i] else None
            new = tok.startswith(" ") or tok.startswith("▁") or not words or i == 0
            if not new and words and tok[:1].isdigit() and words[-1]["w"][-1:].isalpha(): new = True
            piece = tok.replace("▁", " ").strip() if new else tok
            if new and piece: words.append({"w": piece, "s": t0, "e": t1 or t0 + 0.2})
            elif words: words[-1]["w"] += piece; words[-1]["e"] = t1 or t0 + 0.2
        off += step
    words = [w for w in words if w["w"]]
    for w0, w1 in zip(words, words[1:]):
        if w1["s"] - w0["e"] < 0.12: w0["e"] = w1["s"]
    for w in words: w["s"] = round(w["s"], 3); w["e"] = round(w["e"], 3)
    return words

def norm(w): return re.sub(r"[^a-z0-9']", "", w.lower())

def assign(lines, words, line_spans=None):
    """give every heard word to a line: by time when the line spans are known (TTS), else by aligning the line texts to the words"""
    if line_spans:
        for w in words:
            m = (w["s"] + w["e"]) / 2
            w["line"] = min(line_spans, key=lambda L: 0 if L["t0"] <= m <= L["t1"] else min(abs(m - L["t0"]), abs(m - L["t1"])))["id"]
        return lines
    tok = []                                                           # (line id, word) from the script text
    for L in lines:
        for w in L["text"].split(): tok.append((L["id"], norm(w)))
    heard = [norm(w["w"]) for w in words]
    sm = difflib.SequenceMatcher(a=[t[1] for t in tok], b=heard, autojunk=False); owner = [None] * len(words)
    for a0, b0, n in sm.get_matching_blocks():
        for k in range(n): owner[b0 + k] = tok[a0 + k][0]
    last = lines[0]["id"]
    for i, w in enumerate(words):                                      # unmatched words go with the previous line
        if owner[i] is None: owner[i] = last
        last = owner[i]; w["line"] = owner[i]
    for L in lines:
        ws = [w for w in words if w["line"] == L["id"]]
        if ws: L["t0"] = ws[0]["s"]; L["t1"] = ws[-1]["e"]
    for i, L in enumerate(lines):                                      # a line nothing matched: squeeze it between its neighbours
        if "t0" not in L:
            a = lines[i - 1]["t1"] if i else 0.0; b = next((M["t0"] for M in lines[i + 1:] if "t0" in M), a + 1.0); L["t0"], L["t1"] = a, max(b, a + 0.3)
    return lines

def speak(job, voice="am_michael", speed=1.05):
    import sherpa_onnx
    fetch("kokoro-int8-multi-lang-v1_0", f"{REL}/tts-models/kokoro-int8-multi-lang-v1_0.tar.bz2")
    cfg = sherpa_onnx.OfflineTtsConfig(model=sherpa_onnx.OfflineTtsModelConfig(kokoro=sherpa_onnx.OfflineTtsKokoroModelConfig(
        model=f"{KOKORO}/model.int8.onnx", voices=f"{KOKORO}/voices.bin", tokens=f"{KOKORO}/tokens.txt", data_dir=f"{KOKORO}/espeak-ng-data",
        dict_dir=f"{KOKORO}/dict", lexicon=f"{KOKORO}/lexicon-us-en.txt"), num_threads=os.cpu_count() or 2))
    tts = sherpa_onnx.OfflineTts(cfg); sid = VOICES.get(voice, 16)
    lines = split_lines(open(os.path.join(job, "script.txt")).read()); chunks = []; t = 0.12; sr = 24000
    chunks.append(np.zeros(int(0.12 * sr), np.float32))
    for L in lines:
        a = tts.generate(L["text"], sid=sid, speed=speed); sr = a.sample_rate; x = trim(np.array(a.samples, np.float32), sr)
        L["t0"] = round(t, 3); t += len(x) / sr; L["t1"] = round(t, 3); chunks += [x, np.zeros(int(GAP * sr), np.float32)]; t += GAP
    x = np.concatenate(chunks); x = x / max(1e-6, np.max(np.abs(x))) * 0.89
    write_wav(os.path.join(job, "vo.wav"), x, sr)
    words = asr_words(os.path.join(job, "vo.wav")); assign(lines, words, lines)
    out = {"duration": round(len(x) / sr, 3), "lines": lines, "words": words, "source": f"kokoro:{voice}"}
    json.dump(out, open(os.path.join(job, "timeline.json"), "w"), indent=1); return out

def upload(job):
    src = os.path.join(job, "vo_upload.wav"); a = read_audio(src, 24000)
    a = a / max(1e-6, np.max(np.abs(a))) * 0.89; write_wav(os.path.join(job, "vo.wav"), a, 24000)
    words = asr_words(os.path.join(job, "vo.wav"))
    sp = os.path.join(job, "script.txt"); script = open(sp).read().strip() if os.path.exists(sp) else ""
    if script: lines = assign(split_lines(script), words)
    else:                                                              # lines = the transcript's sentences
        text = " ".join(w["w"] for w in words); lines = split_lines(text) or [{"id": "L1", "text": text}]
        assign(lines, words)
    out = {"duration": round(len(a) / 24000, 3), "lines": lines, "words": words, "source": "upload"}
    json.dump(out, open(os.path.join(job, "timeline.json"), "w"), indent=1); return out

if __name__ == "__main__":
    mode, job = sys.argv[1], sys.argv[2]
    r = speak(job, *(sys.argv[3:4] or ["am_michael"]), *([float(sys.argv[4])] if len(sys.argv) > 4 else [])) if mode == "speak" else upload(job)
    print(json.dumps({"duration": r["duration"], "lines": [(L["id"], L["t0"], L["t1"], L["text"]) for L in r["lines"]], "n_words": len(r["words"])}, indent=1))

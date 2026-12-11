# Studio Worker: how to process one job (unattended, cloud + RunPod GPU)

You turn one submitted job into a finished vertical MP4 with no human help. Nobody is watching: never ask questions in chat, decide and
note why. The writing, voice, planning and scene building run here (cloud, 4 CPUs, 16 GB). Previews and the final render run on ONE
RunPod GPU pod, which Philip approves for this video on the Studio Jobs page (GPU model, count, $/hr). No Mac, no other machine.

Store = the Studio Jobs artifact, slug `9df6d0bf-0015-47d8-8012-6414a45e47dc` (url https://claude.ai/artifact/LWMTvkXuBJHryoZsFrK1b9).
Tools: `mcp__claude-artifacts__*` (load with ToolSearch "claude-artifacts", max_results 40):
`db_get {slug, path:"jobs/<id>"}`, `db_write {slug, ops:[{op:"merge", path:"jobs/<id>", data:{...}, ifVersion:<version>}]}` (read the doc
first; pass its current version; on a version conflict re-read and redo), `db_query`, `read_asset {slug, id, max_bytes, byte_offset}`,
`upload_asset {slug, files:[{name, path}]}`. Files you upload must be under /home/claude (not /tmp). The store refuses `.py` names:
upload Python files as `.txt`.
In the `app` environment these tools are usually NOT there; use `ArtifactData` and `Artifact` with url
https://claude.ai/artifact/LWMTvkXuBJHryoZsFrK1b9 instead (load them with ToolSearch "select:ArtifactData,Artifact"):
- db_get → `ArtifactData get` (collection "jobs", doc_id "<id>"; it shows the doc's `version`); db_write merge → `ArtifactData update`
  with `data` and `if_version` = that version; db_query → `ArtifactData query`.
- First call `Artifact read` on the url once (an upload to an artifact this session has not read is refused).
- read_asset → `Artifact read` with `path` = the asset id and `out_dir` = `/home/claude/studio/parts` (one asset per call; it saves
  the file there and says where). Use the same out_dir for the voiceover and the resume bundle.
- upload_asset → `Artifact publish` with `url`, `asset: true` and `file_paths` (up to 25 binary files) or `file_path` (one text file
  such as .json/.md/.txt per call); use the returned `/_blob/<id>` url and id.

## Money rules (repeat of the task prompt; they override everything)
- A pod only after Philip's `gpu_approval` for THIS job matches your `gpu_quote` (gpu_id, count, cloud; approved usd_hr >= real cost).
  `pod.py create` enforces this from `$J/gpu_quote.json` + `$J/gpu_approval.json`: write both files from the job doc, never invent one.
- One approval = one pod for this video. If the approved GPU can't be had, write a new quote and wait for a new approval.
- Pods are named `studio-<job id>`. `python3 $K/director/pod.py delete $J` before the run ends, whatever happened, then
  `pod.py list` to confirm it is gone. Never touch pods whose name does not start with `studio-` (Philip's own).
- Never touch job j-261209-061054.

## Status updates (Philip watches the Studio Jobs page)
Merge into `jobs/<id>`: `status` (claimed → voice → planning → building → awaiting_gpu → gpu_starting → previewing → rendering → mixing →
verifying → done | failed | declined), `progress` (0..1), `note` (one plain sentence: what is happening now; while a pod runs include its
running cost, e.g. "Rendering frame 120 of 360 on RTX 4090, about 6 min left, $0.21 so far"), `updated` (`date +%s%3N`), `links`, `shots`,
`duration`, `verify`, `pod`, `worker_log` (short list of what you did and decided). Update at every stage, at least every 5 minutes.

## 0. Claim (or continue) the job
Your session id: `echo $CLAUDE_CODE_REMOTE_SESSION_ID`. `db_get jobs/<id>`:
- status `done`/`declined`: stop. Message "Process studio job": merge `{status:"claimed", worker:{session, at:<ms>}, note:"The cloud worker
  picked up the job", progress:0.02, started:<ms>}`.
- Message "Render studio job" (Philip clicked Approve after an earlier run stopped waiting): the job must be `awaiting_gpu` with a
  `gpu_approval`. If `worker.at` is less than 3 minutes old and `worker.session` is not yours, another worker is still waiting for this
  approval and will continue: end. Otherwise merge `{worker:{session, at}}` and go to step 1, then step R.
Fields: `script` (may be empty when a voiceover was uploaded), `voice` (Kokoro voice id or "uploaded"), `vo` (uploaded voiceover), `title`, `target`.

## 1. Set up this machine (about 2 minutes)
```bash
pip install -q --break-system-packages bpy==5.2.3 sherpa-onnx soundfile scipy numpy Pillow
mkdir -p /home/claude/studio /home/claude/jobs/<id>
```
Studio kit: `db_get config/worker` gives `kit.assets` and `kit.code`, each {parts: [{id, bytes, sha256}], sha256}. Save that JSON to
`/home/claude/studio/kit_parts.json` (Write tool). `read_asset` EVERY part id of both with `max_bytes: 4194304` (the harness saves each to
a file under /tmp/claude-tool-results/; with `Artifact read` use out_dir /home/claude/studio/parts; several calls per turn are fine). Then:
```bash
python3 - <<'EOF2'
import glob, hashlib, json, os, tarfile
cfg = json.load(open("/home/claude/studio/kit_parts.json"))
blobs = {}
for f in glob.glob("/tmp/claude-tool-results/**/*", recursive=True) + glob.glob("/home/claude/studio/parts/**/*", recursive=True):
    if os.path.isfile(f) and os.path.getsize(f) > 1000: blobs[hashlib.sha256(open(f, "rb").read()).hexdigest()] = f
for name in ("assets", "code"):
    missing = [p["id"] for p in cfg[name]["parts"] if p["sha256"] not in blobs]
    if missing: print(name, "MISSING parts (read_asset them again):", missing); continue
    path = f"/home/claude/studio/{name}.tgz"
    with open(path, "wb") as out:
        for p in cfg[name]["parts"]: out.write(open(blobs[p["sha256"]], "rb").read())
    ok = hashlib.sha256(open(path, "rb").read()).hexdigest() == cfg[name]["sha256"]
    print(name, "sha ok" if ok else "SHA MISMATCH"); tarfile.open(path).extractall("/home/claude/studio") if ok else None
EOF2
ls /home/claude/studio/kit
```
Keep `/home/claude/studio/assets.tgz` and `code.tgz`: `pod.py push` sends exactly these to the pod. `K=/home/claude/studio/kit`,
`J=/home/claude/jobs/<id>`. Leftover pods: `python3 $K/director/pod.py list`; a `studio-<other id>` pod whose job is done, failed,
declined, or whose `worker.at` is over 20 minutes old is a leftover from a crashed run: `pod.py kill <pod id>` and note it.

## 2. Voice (status "voice")
- Script job: script text to `$J/script.txt`, then `python3 $K/director/tts.py speak $J <voice>` (models from GitHub on first use, ~1 min).
- Uploaded voiceover (`vo` = {asset, bytes, sha256, format}): format "wav24k-binary": `read_asset` `vo.asset` with `max_bytes: 4194304` at
  `byte_offset` 0, 4194304, ... until all `vo.bytes` are fetched; join the saved parts in offset order, check sha256, save as
  `$J/vo_upload.wav` ("wav24k-base64": base64 -d). Optional script to `$J/script.txt`, then `python3 $K/director/tts.py upload $J`.
Result: `$J/vo.wav` + `$J/timeline.json` (lines and every word with real times). Read timeline.json.

## 3. Plan (status "planning")
Read `$K/director/PLANNING.md` in full (including the motion-blur camera rule), then write `$J/plan.json`. Run
`python3 $K/director/compile.py $J --check` and fix every PLAN ERROR. Check the printed shots: shot 1 moves from frame 0, the physical
action is clearly framed, a later shot shows the result, the camera is steady through each impact. Merge `shots` and `duration`.

## 4. Build + CPU check (status "building"; no pod yet, costs nothing)
```bash
python3 $K/director/compile.py $J && python3 $K/director/assemble.py $J
N=$(python3 -c "import json;print(json.load(open('$J/scene_cfg.json'))['nframes'])")
python3 $K/director/render.py $J $J/cpucheck "0,$((N/2)),$((N-1))" 15 1 --nomb --chunk 3
```
This proves the scene builds and renders before any money is spent (it also writes `$J/events.json` and `$J/checks.json`). Look at the
three frames (Read). Fix any build error here.

## 5. Quote the GPU and wait for Philip's approval (status "awaiting_gpu")
```bash
python3 $K/director/pod.py quote $J        # -> $J/gpu_quote.json: first available GPU from the preference list, live Secure Cloud price
```
Save a resume bundle so a later run can continue without redoing steps 2–4:
`cd $J && tar czf /home/claude/resume_<id>.woff2 --exclude=cpucheck --exclude=preview --exclude=frames .` → `upload_asset` → note id/sha256.
Merge: `{status:"awaiting_gpu", progress:0.25, gpu_quote:<the JSON from gpu_quote.json>, resume:{asset, sha256, bytes},
waiting:{session, until:<now + 30 min ms>}, worker:{session, at:<ms>}, note:"Ready to render: approve <gpu_name> × <count> at $<usd_hr>/hr
(about <est_minutes> min, about $<est_usd>) on this page"}`. If `pod.py quote` exits 3 (nothing available), merge
`{status:"awaiting_gpu", gpu_quote:null, note:"No suitable GPU is free on RunPod right now; I'll try again"}`, wait 5 minutes, quote again
(at most 6 tries), then end with that note.

Then wait for the click: every 30 seconds `db_get jobs/<id>` (between checks `sleep 30` in Bash) and every 2 minutes merge
`worker.at` (heartbeat). Stop waiting when:
- `gpu_approval` is present: write it to `$J/gpu_approval.json` exactly as stored and go to step 6.
- status became `declined` (Philip clicked "Don't render"): merge `{note:"Not rendered: GPU declined"}` and end.
- 30 minutes passed: merge `{waiting:null, note:"Waiting for your GPU approval. Click Approve and a worker will render it"}` and end.
  (Approve then starts a new run with "Render studio job <id>".)

## R. Continue after approval in a new run (message "Render studio job <id>")
After step 1: `read_asset` the `resume.asset` (byte_offset parts if > 4 MiB), check sha256, `mkdir -p $J && tar xzf <file> -C $J`.
Write the job's `gpu_quote` to `$J/gpu_quote.json` and its `gpu_approval` to `$J/gpu_approval.json`. Continue with step 6.

## 6. Start the pod (status "gpu_starting")
```bash
python3 $K/director/pod.py create $J      # exit 4 approval mismatch, 5 GPU not available, 6 price above approval (pod already deleted)
```
Merge `pod:{id, gpu:<gpu_name>, usd_hr:<cost>, created:<ms>}` and the note "Starting the <gpu> pod (setup about 5 minutes)".
On exit 5 or 6: run `pod.py quote $J` again and go back to step 5 (Philip must approve the new quote). Then:
```bash
python3 $K/director/pod.py wait $J --max 540      # repeat while it exits 2 (still starting); give up after 20 minutes
python3 $K/director/pod.py push $J                # the kit (75 MB) + the job folder
python3 $K/director/pod.py selftest $J            # engine: EEVEE (on the NVIDIA GPU: normal) | CYCLES (fallback) | EEVEE_SOFTWARE
```
Log the engine. `EEVEE` is the channel look. `CYCLES`: EEVEE could not use the GPU on this pod; Cycles renders the same scene on the GPU
(slightly different light); continue and say so in the log. `EEVEE_SOFTWARE`: no GPU rendering works: `pod.py delete $J`, fail the job
with a plain error. If any step fails twice: `pod.py delete $J`, then fail.

## 7. Preview on the pod (status "previewing")
```bash
python3 $K/director/pod.py render $J preview "0-$((N-1)):3" 35 12 --nomb
python3 $K/director/pod.py progress $J preview --max 540        # repeat while exit 2
python3 $K/director/pod.py fetch-frames $J preview
python3 $K/director/mix.py $J
python3 $K/director/preview.py $J $J/preview 3 $J/preview.mp4
python3 $K/director/sheet.py $J/preview $J/sheet.jpg 8 160
```
Read `$J/sheet.jpg`. Check the style rules: the hook moves, the action is visible and readable, the result is shown, nothing pops or
clips, nobody is cut off, the camera is steady through each impact. To fix: edit plan.json → compile → assemble → `pod.py push $J --job-only`
→ `pod.py rm $J preview all` → render the preview again (at most two rounds; the pod keeps running, so be quick). Upload
`preview.mp4`, `sheet.jpg`, `plan.json`; merge `links.preview`, `links.sheet`, `links.plan`, progress 0.35.

## 8. Final render on the pod (status "rendering"; Philip's quality: 100 % = 1080x1920, 48 samples, motion blur)
```bash
python3 $K/director/pod.py render $J frames "0-$((N-1))" 100 48 --chunk 120
python3 $K/director/pod.py progress $J frames --max 540         # repeat while exit 2; merge progress 0.35 + 0.45 x done/total + note
python3 $K/director/pod.py fetch-video $J frames                # -> $J/frames_video.mp4 (+ checks.json, events.json)
```
Look at the impact moments in the video (ffmpeg -ss <t> -frames:v 1 at each `checks.json` time, Read them). If a contact frame is smeared
by motion blur: add a steady camera key just after the contact in plan.json, compile + assemble + `push --job-only`, `pod.py rm $J frames
<a> <b>` for those frames, render the same frames again, then fetch-video again (once).

## 9. Delete the pod (always, as soon as the video is fetched)
```bash
python3 $K/director/pod.py delete $J && python3 $K/director/pod.py list
```
Merge `pod:{..., deleted:<ms>, uptime_min, est_usd}` from `$J/pod.json` and log the GPU time and cost.

## 10. Mix + finish (status "mixing")
```bash
python3 $K/director/mix.py $J
bash $K/director/finish.sh $J $J/frames_video.mp4 $J/final.mp4     # copies the pod's 1080x1920 picture, adds the mix
```

## 11. Verify (status "verifying")
`python3 $K/director/check.py $J $J/final.mp4` writes `$J/report.json` and `check_*.jpg`. Read the stills: is the requested action
visible (person + prop in frame, motion readable)? `report.json` must say plays.ok, sync.ok and actions_ok. A failure that needs a new
render now needs a new pod: that is a new approval (write a new quote, step 5).

## 12. Deliver (status "done")
Copy into `$J/out/`: `final.mp4`, `preview.mp4`, `sheet.jpg`, `plan.json`, `timeline.json`, `episode.py` as `episode_py.txt`,
`scene_cfg.json`, `report.json`, `scene.py` as `scene_py.txt`. Upload them. Merge `links` {video, preview, sheet, plan, timeline, scene,
episode, report}, `duration`, `verify` {plays, sync, action, summary}, `gpu` {name, engine, minutes, est_usd}, `status:"done"`,
`progress:1`, `note:"Finished: <length> s video, checks passed (<gpu> <minutes> min, about $<usd>)"`, `finished:<ms>`, `waiting:null`.
End with a one-paragraph summary.

## If it fails
Retry a failing step once after fixing the cause. If it still fails: `pod.py delete $J` (if a pod exists), merge `{status:"failed",
error:"<plain sentence>", note:"Stopped at <stage>"}` and end. Never end a run with a pod still running, or a job in a running state
without saying why.

## P. Patch jobs (the job doc has `kind: "patch"`): re-render some frames of an existing video from a packaged scene
A patch job has no script, voice, plan or compile: Claude, in Philip's chat, packaged a finished Blender scene with every asset it
loads, plus the frame list. Do steps 0 and 1 as usual, then P1–P8 below INSTEAD of steps 2–12. Every money rule above still applies
unchanged: quote → Philip's Approve click → one pod for this job, named studio-<job id>, deleted before the run ends; never touch other pods.
Job fields: `package_files` {manifest, scene, helper} (asset ids of three text files, with `package_files_sha256`), `frames`, `test_frame`.
The manifest lists the package's 28 MiB parts (asset ids + sha256, in order) and the render settings. `J=/home/claude/jobs/<job id>`.

P1. Import (status "building", note "Importing the packaged scene"). `mkdir -p $J`. `Artifact read` each of the three `package_files` ids with
    out_dir /home/claude/studio/parts; copy them to `$J/manifest.json`, `$J/scene.py`, `$J/bullfix_pod.py` and check each sha256 against
    `package_files_sha256` (sha256sum). Then `Artifact read` every part id in `manifest.json` → `package.parts` (one per call, out_dir
    /home/claude/studio/parts; several calls per turn are fine). Then `python3 $J/bullfix_pod.py join $J` (joins by sha256, checks the whole
    package sha256 and the scene md5, unpacks into $J/ch2). Merge `import: <the JSON it prints>`.
P2. Free CPU build check (skip it in a "Render studio job" run if `import.build.built` is already true): `python3 $J/bullfix_pod.py check $J`
    (3–5 min: builds the whole scene once, renders nothing). It must print built true and no problems; merge `import.build: <its JSON>`.
    If it fails twice: status "failed", error "The packaged scene does not build here: <first problem>", end (no pod was made).
P3. Quote (status "awaiting_gpu"): `echo '{"nframes": 393}' > $J/scene_cfg.json && python3 $K/director/pod.py quote $J`. Merge exactly as
    step 5 (gpu_quote, waiting, worker) with `resume: null` and the note "Ready: approve <gpu_name> × <count> at $<usd_hr>/hr for the
    Bull Charge v2 test frame + patch". Wait for the approval exactly as in step 5. (A later "Render studio job" run does P1, skips P2, then P4.)
P4. Pod (status "gpu_starting"): `pod.py create $J`, `pod.py wait $J --max 540` (repeat while exit 2), `pod.py push $J` (kit + scene.py +
    manifest; push skips `_pkg.tgz`), `python3 $J/bullfix_pod.py ship $J` (sends the 331 MB package, unpacks it into the pod's job folder),
    `pod.py selftest $J`. The engine MUST be "EEVEE" (on the NVIDIA GPU): v1 was rendered with EEVEE, so CYCLES or EEVEE_SOFTWARE cannot
    match it. If it is not EEVEE: render nothing, `pod.py delete $J && pod.py list`, merge status "failed", error "This pod could not run
    EEVEE on its GPU (engine <x>), so it cannot match v1's renderer. Nothing was rendered.", pod info, and end.
P5. Test frame (status "previewing"; skip if the job already has `links.test_frame` and `patch_go.render` is true):
    `pod.py render $J test "<test_frame>" 100 24 --chunk 1` (v1's settings: 100 % = 1080x1920, 24 samples, motion blur ON - never --nomb;
    the scene sets EEVEE, the view transform and JPEG q95 itself), `pod.py progress $J test --max 540` (repeat while exit 2: one Blender
    process builds the scene, bakes the motion, renders one frame), `pod.py fetch-frames $J test`. Upload `$J/test/f<NNNN>.jpg`
    (Artifact publish, asset true) and merge `links.test_frame` (its /_blob/ url), `test: {frame, engine, gpu, seconds}`, and the note
    "Test frame <n> is ready to compare with v1. Waiting up to 20 min for Philip's go (pod running, $<so far> so far)".
P6. Wait for the go, pod still running, at most 20 minutes: every 30 s `ArtifactData get` the job; every 4 min `pod.py wait $J --max 20`
    (keeps the pod's idle watchdog fed) and merge `worker.at`. The go is the job field `patch_go`, written from Philip's chat:
    - `patch_go.render` true → P7.
    - `patch_go.render` false → `pod.py delete $J && pod.py list`, merge status "declined", note "Stopped after the test frame", pod info, end.
    - 20 minutes without a go → `pod.py delete $J && pod.py list`, merge status "awaiting_gpu", `gpu_approval: null`, `waiting: null`,
      note "Test frame ready; no go within 20 min, so the pod was deleted. Approve again to render the patch", pod info, end.
P7. Patch render (status "rendering"): `pod.py render $J frames "<frames>" 100 24 --chunk 200`, then `pod.py progress $J frames --max 540`
    (repeat while exit 2; merge progress 0.4 + 0.5 × done/total and a note with frames done, minutes left and cost so far),
    `pod.py fetch-frames $J frames`. The number of `$J/frames/f*.jpg` must equal the manifest's `frame_count`; if frames are missing,
    render the same command again once (it skips frames already on disk). Then `pod.py delete $J && pod.py list` (step 9) and merge pod info.
P8. Hand the frames back (status "verifying"): `python3 $J/bullfix_pod.py pack $J frames` (28 MiB parts in $J/up_frames/), upload the
    parts with Artifact publish (asset true, `file_paths`, at most 6 per call), then merge `result: {count, first, last, tar_sha256,
    tar_bytes, parts: [{id, sha256, bytes} in order]}`, status "done", progress 1, `finished`, `waiting: null`, note "Done: <count> frames
    rendered with EEVEE on <gpu> (<minutes> min, about $<usd>). Claude in Philip's chat picks them up". End with a one-paragraph summary.

# Studio Jobs export (10 Dec 2026)

Studio Jobs is your cloud video pipeline. You paste a script or upload a voiceover on a web page. An unattended Claude worker then:

1. voices or transcribes it;
2. plans the shots and builds and animates the Blender scene;
3. asks you on the page to approve one RunPod GPU;
4. renders the preview and the final video on that GPU, then deletes the pod;
5. mixes the sound and posts the finished 1080x1920 MP4 back to the page.

This ZIP holds everything that can be copied out: the page, the worker's code and instructions, the shared Blender assets, and a snapshot of the job database. Things that live elsewhere are listed under [Not in this ZIP](#not-in-this-zip). No passwords, API keys or tokens are included; this was checked with a scan of every file.

## What's inside

| Path | What it is |
|---|---|
| `webpage/studio_jobs.html` | The Studio Jobs page exactly as published (form, GPU approval card, job list, player). |
| `webpage/capabilities.json` | What the page is allowed to use on claude.ai: its database, its file store, your user id, and one connector tool (Claude Code Remote → `fire_trigger`). |
| `worker/WORKER.md` | **The current worker instructions**, steps 0–12 plus section P (patch jobs). This is the version the worker reads today (store asset `c461b82f…`). |
| `worker/PLANNING.md` | How the worker turns a timed voiceover into `plan.json`: channel style rules, sets, cast, props, actions and camera. |
| `worker/scheduled_task_prompt.txt` | The prompt of the scheduled task that runs the worker, including the money rules. |
| `worker/scheduled_tasks.json` | Settings of the active worker task and the retired (disabled) one. |
| `worker/config_worker.json` | The `config/worker` database document (version 4): kit part ids and checksums, RunPod settings, GPU preferences, quality settings. |
| `worker/code.tgz` | The worker code bundle, byte for byte as stored (SHA-256 `fcd2cd12…aecd5f`, matching the config). |
| `worker/kit/` | The same bundle unpacked (see the code map below). Note: `kit/director/WORKER.md` inside it is the earlier copy without section P. Use `worker/WORKER.md` instead. |
| `worker/kit_fixes/pod_py_user_agent.patch` | A one-line fix that is not yet in the stored kit (see [Known fixes](#known-fixes)). |
| `worker/patch_jobs_example/` | The helper, scene shim and manifest used for the Bull Charge v2 patch job (section P): an example of re-rendering some frames of an existing video. |
| `assets/assets.tgz` | The shared Blender assets, byte for byte as stored (74.3 MB, SHA-256 `9cbe1287…bd0182`, matching the config). |
| `assets/CONTENTS.txt` | The list of every file in `assets.tgz`. |
| `jobs_db/` | A snapshot of the job database: both job documents and the config document. |
| `SHA256SUMS.txt` | Checksums for every file in this export. |

### Code map (`worker/kit/`)

| Folder | Contents |
|---|---|
| `lib/` | Blender helpers shared with the channel: `kit.py` (scene, bake, render), `common.py`, `avatar.py` (Rocketbox characters), `person.py`, `sfx.py` (sound effects), `transcribe.py`. |
| `rt/` | The scene runtime that `compile.py` writes scenes against: head, helpers, sets, props, people, performance, actions, camera and render. |
| `director/` | `tts.py` (Kokoro voice + Parakeet word timing), `compile.py` (plan.json → Blender script), `assemble.py`, `render.py`, `preview.py`, `sheet.py` (contact sheet), `mix.py` (sound), `finish.sh` (encode), `check.py` (verification), `pod.py` (RunPod quote/create/push/render/fetch/delete), `prop_sizes.json`. |
| `pod/agent.py` | A small web service that runs on the GPU pod. It receives the kit and the job, runs Blender on the GPU and hands back frames. If the worker disappears, it deletes its own pod. |

### Shared Blender assets (`assets/assets.tgz`)

- **8 Rocketbox characters:** Male_Adult_06, Male_Adult_10, Male_Adult_13, Female_Adult_02, Female_Adult_03, Female_Adult_08, Male_Child_01 and Female_Child_01, plus `tree.json`. These are Microsoft Rocketbox avatars (MIT license).
- **44 Poly Haven models.** Examples: sofa, armchair, tables, chairs, TV, laptop, lamps, crates, cardboard box, football, baseball bat, tools, plants, shrubs, fire hydrant and trash can.
- **12 Poly Haven PBR textures:** brick, concrete, asphalt, plaster, stucco, wood floor, oak veneer, pine door, plywood and wall cladding.
- **2 HDRIs:** `preller_drive_1k`, `street_lamp_2k`.
- **`animals/dog.glb`:** the family's golden retriever, the channel's own Tripo model.

Poly Haven assets are CC0. The full file list is in `assets/CONTENTS.txt`.

## How a voiceover becomes a finished video

These are the stages shown on the page. Full details are in `worker/WORKER.md`.

1. **Submit.** The page saves a job document in `jobs/<id>`. An uploaded voiceover is first converted in the browser to 24 kHz mono WAV and stored in the page's file store with its SHA-256. The page then starts the worker's scheduled task through the Claude Code Remote connector, with the message "Process studio job <id>".
2. **Set up (worker).** The worker installs `bpy==5.2.3`, `sherpa-onnx`, `soundfile`, `scipy`, `numpy` and `Pillow`. It downloads the kit parts listed in `config/worker`, joins them, checks the SHA-256 and unpacks them.
3. **Voice.** `tts.py` either reads the script with Kokoro or takes your uploaded voiceover. It then times every word with Parakeet.
4. **Plan.** The worker writes `plan.json` following `PLANNING.md`: shots, cast, props, actions and camera, timed to the words.
5. **Scene + CPU check.** `compile.py` turns the plan into a Blender script. The scene is built and checked on the cloud CPU. Nothing is spent yet.
6. **GPU approval.** `pod.py quote` reads live RunPod prices and writes `gpu_quote` (GPU, count, cloud, $/hr, estimate). The page shows it, and only your Approve click writes `gpu_approval`. Approve starts the worker again with "Render studio job <id>".
7. **Pod.** `pod.py` creates one pod named `studio-<job id>` from `python:3.13-slim-bookworm` and pushes `assets.tgz`, `code.tgz` and the job to `agent.py`. The agent installs Blender (bpy) and renders with EEVEE on the GPU.
8. **Preview, then final.** The preview is 35 % size, every 3rd frame, 12 samples. The final is 100 % (1080x1920), 48 samples, with motion blur. Frames come back with checksums.
9. **Delete the pod.** The worker deletes the pod and lists pods to confirm it is gone. The time and cost are recorded on the job.
10. **Mix, finish and verify.** `mix.py` builds the sound and `finish.sh` encodes H.264 + AAC. `check.py` confirms that the video plays, that the voice is in sync and that the actions are in frame.
11. **Deliver.** The MP4, preview, contact sheet, plan, Blender script, timing and check report are uploaded to the page, and the job is marked `done`.

**Patch jobs** (section P) re-render only some frames of an existing video from a packaged scene. Bull Charge v2 was made this way; `worker/patch_jobs_example/` shows the setup.

## Not in this ZIP

| What | Where it lives | How it's used |
|---|---|---|
| **RunPod API key** | A network secret in your `app` cloud environment (env_01GBwTJUHVypbE2JmG3rNHHE) in Claude Code environment settings. Deliberately not exported. | The environment's proxy adds it to requests to `api.runpod.io`. The worker sends no key and never sees it. To run this anywhere else, add your own key the same way in that environment. |
| Pod-scoped RunPod key | Put into each pod by RunPod as `RUNPOD_API_KEY`. It ends when the pod is deleted. | `agent.py` uses it only to delete its own pod if the worker vanishes. |
| Per-pod access token | Generated at random by `pod.py` for each pod. It is kept only on the worker machine in `pod.json` and ends with the pod. | It protects the pod's agent web address. |
| **The live page and its database** | Artifact https://claude.ai/code/artifact/9df6d0bf-0015-47d8-8012-6414a45e47dc (also https://claude.ai/artifact/LWMTvkXuBJHryoZsFrK1b9) | Collections `jobs`, `config` (doc `worker`) and `probe`. `jobs_db/` in this ZIP is a copy taken on 10 Dec. |
| The kit as the worker downloads it | The page's file store: 19 asset parts, 1 code part, and `worker_md` (`c461b82f7a0bf958d7e00390b78ffddc`); ids are in `config_worker.json`. | Same bytes as `assets/assets.tgz`, `worker/code.tgz` and `worker/WORKER.md`. The checksums match. |
| Job outputs | The page's file store; their ids and `/_blob/…` links are in each job document in `jobs_db/`. | Crate Trick Shot: video, preview, plan, scene, sheet, report and `kit_fix`. Bull Charge v2: 12 package parts and 6 frame parts. The finished Bull Charge v2 MP4 is on your Mac in `my-video/channel2/out/`. These are results, not part of the tool. |
| **The worker scheduled task** | claude.ai → Scheduled tasks → "Studio worker (app · RunPod)" (`trig_01VCeLQKhx5CCRptjiQR6XMQ`), running in the `app` environment and fired on demand. The old "Studio worker (cloud video jobs)" task is disabled. | Its prompt is copied in `worker/scheduled_task_prompt.txt`. The page's `TRIGGER` constant points to it. |
| Claude Code Remote connector | claude.ai → Settings → Connectors | The page's Submit and Approve buttons use it (`fire_trigger`) to start the worker. Without it, the page tells you to ask Claude to "run studio job <id>". |
| Voice and transcription models | Downloaded on first use from the k2-fsa/sherpa-onnx GitHub releases: `kokoro-int8-multi-lang-v1_0` (voice) and `sherpa-onnx-nemo-parakeet-tdt-0.6b-v2-int8` (word timing). | Used by `tts.py` and `lib/transcribe.py`. |
| Python packages and pod image | PyPI (`bpy==5.2.3`, `sherpa-onnx`, `numpy`, …) and Docker Hub (`python:3.13-slim-bookworm`) | Installed fresh on every run and on every pod. |

## Known fixes

- **`pod.py` User-Agent (not yet in the stored kit).** Cloudflare blocks the default Python user agent (error 1010) on the pod's web address. During the Bull Charge v2 render, the worker patched its own copy to send `User-Agent: studio-worker/2.0`. To apply the same fix: `cd worker && patch -p1 < kit_fixes/pod_py_user_agent.patch`.
- **Idle position (`compile.py`).** The Crate Trick Shot run found that people slid back to their start spot during pauses. The stored kit already fixes this: `idle(..., at=…)` places the person where they actually are. The run's own patched copy is still attached to that job as `kit_fix` and is not needed.

## Rebuilding it from this ZIP

1. Publish `webpage/studio_jobs.html` as a claude.ai artifact with the capabilities in `webpage/capabilities.json`. The page only works on claude.ai: opened as a local file it shows the layout but cannot save or submit.
2. Upload `assets/assets.tgz` and `worker/code.tgz` to the page's file store in parts, along with `worker/WORKER.md`. Then write a `config/worker` document like `worker/config_worker.json` with the new ids and the same checksums.
3. Create a scheduled task in a cloud environment that has your RunPod key as a network secret. Use the prompt in `worker/scheduled_task_prompt.txt` and update the artifact address in it.
4. Set the page's `TRIGGER` constant to the new task id, and connect Claude Code Remote.

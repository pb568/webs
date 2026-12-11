# Studio Jobs handoff • 11 December 2026

Open current/ for the latest source. The full download includes the original Studio Jobs export ZIP in this folder. If using the smaller code archive, put the original Studio Jobs export (2026-12-10).zip next to this note. Keep the files private. The original includes the artwork, Claude page, worker, planning notes, configuration and historical job database. Use that original zip or its assets/assets.tgz for the site's artwork installer. Do not upload the entire handoff as artwork.

## What Philip wants

A private website. Upload narration, plan shots, choose Fast or Budget and approve the GPU estimate before any GPU starts. Automatically produce a 1080 × 1920 30 fps MP4 with sound and stop the GPU. No manual Terminal, pod management or Claude chat. Each mode currently selects one GPU and can give the same result. Keep approvals per job. Do not run paid tests without permission.

## Current state

- Private website https://philip-studio-jobs.tyet55532.chatgpt.site • Sites project appgprj_6b1a59ca04448191a9f73227fdf0913e • version 3 commit a192782d07558a567f301e9fd80ee92cd54dcd3f. deploy/live-v3.tar.gz is the actual deployed artifact. current/README.md is the original starter guide.
- RunPod https://console.runpod.io/serverless/user/endpoint/p9pwg4qx94orry • studio-jobs • queue CPU cpu3g-2-8, min 0 max 1, idle 5s, initialization 420s, execution 14400s. Network volume 1hau0dmiuz, US-WA-1, 10 GB at USD 0.90/month continues billing while idle. No video generated or GPU launched by this setup.
- The endpoint was provisioned. Live startup, artwork installation, Claude access, GPU lifecycle and video delivery are unverified. Local tests used mocks. The site is blocked connecting the key.
- First issue to fix in current/worker/index.js: POST /api/connect returns 400. Five attempts hit the site. RunPod showed the restricted website key as Never used. The catch hides ALL health failures. Log only status, sanitized failure category and whether jobs/workers are present. Never log keys, headers or bodies. Verify live endpoint access and GET https://api.runpod.ai/v2/p9pwg4qx94orry/health from the hosted worker. Check outbound access and RunPod auth format. Do not assume the key is wrong. Client clears the input. No fix deployed. Key expires Jan 11 2027. The form currently cannot rotate a linked key. Add secure rotation. Check model access and billing before testing.
- Live environment and secrets are not exported. Sites needs R2 binding BUCKET, RUNPOD_ENDPOINT_ID and secret STUDIO_WRAP_KEY (32 random bytes in base64 for AES-GCM; preserve existing value). A separate endpoint-only RunPod key is entered via the private website. On RunPod, ANTHROPIC_API_KEY references claudeapikey and RUNPOD_API_KEY references runpodapikey. Never share keys in chat. No live storage contents or personal login credentials included. Preserve private authentication when moving off Sites.
- deploy/ describes startup. current/renderer/Dockerfile is an alternative deployment. Earlier versions in previous/ are reference only. Raw voice models and packages download at runtime. The original snapshot is separate from newer website data.

## Local checks

From current/ run python3 prepare.py to restore verified assets, then bash scripts/build.sh and node scripts/validate-artifact.mjs. Use Python 3.13 and Node 24. Run python3 -B ../tests/test-studio.py and node ../tests/setup.mjs. They simulate requests. The build appends the versioned Python bundle to the worker. Changing the renderer may change its SHA-256. Update the bootstrap pin in tandem. Do not commit restored assets to public source control.

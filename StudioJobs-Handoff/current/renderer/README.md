# Studio Jobs on demand

Build this folder with its Dockerfile in a private registry or a private RunPod GitHub integration. Keep the bundled characters and artwork private. For a source checkout, supply studio/assets.tgz from the export before building. The standalone archive already includes it.

Use a queue-based RunPod Serverless CPU endpoint, 0 active workers and 1 maximum worker, and a persistent network volume mounted at /runpod-volume. Choose a location that supports both. Set a short idle timeout. Allow 4 hours of execution for renders. The worker stores jobs and caches voice models on this volume. Storage continues to cost money when idle. Monitor available disk and archive old jobs periodically.

Configure these on the endpoint only.

- ANTHROPIC_API_KEY from the RunPod secret claudeapikey
- RUNPOD_API_KEY from the RunPod secret runpodapikey with pod read/write and catalog read
- PLANNER_MODEL set to a Messages API model enabled on the account that supports 12000 output tokens

In the private website's server environment, set RUNPOD_ENDPOINT_ID and RUNPOD_SERVERLESS_KEY with permission to invoke that endpoint and check its jobs. Never put a key into a chat, HTML or source control. Keep site access owner-only.

Upload saves audio. Plan shots submits a paid CPU and Claude task. Wait until queued before closing the page. Budget picks the lowest estimated GPU total and Fast the shortest estimated time. These can coincide. The GPU estimate excludes planning, storage and CPU time. Actual costs vary. Approving a fresh quote submits a render. Expired quotes need new approval. Check RunPod for leftover studio pods if a worker fails. Return to the website to download the MP4. If queue history expired, Check saved result reads the volume.

Before production, test with a short clip and verify audio, frame count, GPU deletion and download. No live render has been tested in this package.

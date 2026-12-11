# Studio Jobs render server

Build the included Dockerfile on Linux x86-64. Run a single CPU instance with persistent storage at /data and HTTPS forwarding to HTTP port 8080. It needs outbound access to the Claude API, GitHub model downloads, RunPod API and the GPU pod proxy.

In the RunPod controller template, set these environment variables using secret references.

- ANTHROPIC_API_KEY = {{ RUNPOD_SECRET_claudeapikey }}
- RUNPOD_API_KEY = {{ RUNPOD_SECRET_runpodapikey }}
- SERVICE_TOKEN = a separate random secret of at least 32 characters shared only with the website

The startup script also recognizes the lowercase secret names as environment variables. The planner defaults to claude-sonnet-4-6. Set PLANNER_MODEL to override it. Only the CPU service needs these credentials. The included archives contain the Blender kit and shared assets.

For a local configuration check with the variables set, run bash start.sh --check. This checks the bindings and bundle hashes offline. Live API access requires separate testing.

Configure the private website with RENDER_SERVICE_URL set to the server HTTPS origin and RENDER_SERVICE_TOKEN set to the matching SERVICE_TOKEN. Redeploy the site. Test a short upload through planning and pricing before approving a GPU. CPU hosting, storage and model usage cost extra. Fast and Budget estimates cover GPU time only.

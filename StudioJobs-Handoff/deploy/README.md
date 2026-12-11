The live worker uses python:3.13-slim-bookworm and a start command. This is a reconstruction from the deployment settings, not a live export of credentials. STUDIO_BOOT is base64 of bootstrap-pinned.py. It verifies the bundled code and assets before installation. The site sends the code followed by 18 artwork chunks. The checked-in bootstrap.py has a BUNDLE_HASH placeholder. The pinned copy below is functionally equivalent to the inline variant used at provisioning.

PLANNER_MODEL=claude-opus-5-5
STUDIO_MODELS=/runpod-volume/models
DATA_DIR=/runpod-volume/studio-jobs
ANTHROPIC_API_KEY={{ RUNPOD_SECRET_claudeapikey }}
RUNPOD_API_KEY={{ RUNPOD_SECRET_runpodapikey }}

Start command

bash -c "set -eo pipefail; apt-get update -qq; apt-get install -y -qq --no-install-recommends ffmpeg curl bzip2; pip install -q --no-cache-dir runpod anthropic numpy scipy soundfile Pillow sherpa-onnx; printenv STUDIO_BOOT | base64 -d > /tmp/studio_boot.py; exec python -u /tmp/studio_boot.py"

FROM python:3.13-slim-bookworm
RUN apt-get update && apt-get install -y --no-install-recommends curl bzip2 ffmpeg libgl1 libegl1 libxrender1 libxi6 libxkbcommon0 libsm6 && rm -rf /var/lib/apt/lists/*
WORKDIR /app
RUN pip install --no-cache-dir runpod anthropic numpy scipy soundfile Pillow sherpa-onnx
COPY studio studio
RUN tar xzf studio/assets.tgz -C studio
COPY service.py .
ENV DATA_DIR=/runpod-volume/studio-jobs STUDIO_MODELS=/runpod-volume/models
CMD ["python","-u","service.py"]

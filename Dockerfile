# Apni Kalam: one container, offline at run time. Internet is used only while
# building, to fetch models that are not already in ./models.
FROM python:3.12-slim-bookworm

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 PIP_DISABLE_PIP_VERSION_CHECK=1 PIP_ROOT_USER_ACTION=ignore \
    HF_HUB_DISABLE_TELEMETRY=1 \
    MODELS_DIR=/models DATA_DIR=/data

# espeak-ng: the last-resort offline voice (Hindi + English) if Piper voices are missing.
RUN apt-get update \
 && apt-get install -y --no-install-recommends espeak-ng \
 && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY requirements.txt .
RUN pip install -r requirements.txt

# Optional NVIDIA GPU support (docker-compose.gpu.yml sets GPU=1). The CUDA 12 runtime
# libraries CTranslate2 needs come as pip wheels, so the default CPU image stays lean.
# The server always tries the GPU first and falls back to the CPU (server/asr.py).
ARG GPU=0
RUN if [ "$GPU" = "1" ]; then pip install "nvidia-cublas-cu12==12.*" "nvidia-cudnn-cu12==9.*"; fi
# Koyal on the GPU: sherpa-onnx's CUDA 12 / cuDNN 9 build (k2-fsa's own wheel index) and the two
# CUDA libraries its onnxruntime needs besides cuBLAS / cuDNN. If it cannot be installed the build
# still succeeds: requirements.txt's CPU sherpa-onnx stays, and Koyal runs on the CPU.
RUN if [ "$GPU" = "1" ]; then \
      pip install "nvidia-cuda-runtime-cu12==12.*" "nvidia-cufft-cu12==11.*" "nvidia-curand-cu12==10.*" \
      && pip install --no-deps --force-reinstall "sherpa-onnx==2.0.1+cuda12.cudnn9.onnxruntime1.28.2" -f https://k2-fsa.github.io/sherpa/onnx/cuda.html \
      || echo "sherpa-onnx CUDA build not installed: Koyal runs on the CPU"; fi
ENV LD_LIBRARY_PATH=/usr/local/lib/python3.12/site-packages/nvidia/cublas/lib:/usr/local/lib/python3.12/site-packages/nvidia/cudnn/lib:/usr/local/lib/python3.12/site-packages/nvidia/cuda_runtime/lib:/usr/local/lib/python3.12/site-packages/nvidia/cufft/lib:/usr/local/lib/python3.12/site-packages/nvidia/curand/lib

# Models: ./models (gitignored local cache) is copied first, then fetch_models.py
# verifies every file by SHA-256 and downloads only what is missing or wrong.
# It never fails the build; the app reports anything missing at /api/health.
# HI_VOICE / EN_VOICE pick another known Piper voice, e.g.
#   docker compose build --build-arg HI_VOICE=hi_IN-priyamvada-medium
COPY models/ /models/
COPY server/fetch_models.py server/fetch_models.py
ARG HI_VOICE=
ARG EN_VOICE=
# Koyal's ONNX files (fetch_models.py ensure_koyal), if they are not in ./models: the zip's folder on
# Cloudflare R2 (empty = the default in fetch_models.py), or single files on Hugging Face.
ARG KOYAL_ZIP_URL=
ARG KOYAL_ONNX_REPO=
ARG KOYAL_ONNX_REV=main
RUN GPU=$GPU python server/fetch_models.py

# From here on nothing may reach the internet: the exam runs fully offline.
ENV HF_HUB_OFFLINE=1

COPY server/ server/
COPY web/ web/
RUN mkdir -p /data

EXPOSE 8790
# Inside the container: listen on every interface; docker-compose's APP_BIND decides who reaches it.
ENV APP_HOST=0.0.0.0
# server/run.py: uvicorn, plain HTTP or (APP_TLS=1) HTTPS with this laptop's own certificate.
CMD ["python", "-m", "server.run"]

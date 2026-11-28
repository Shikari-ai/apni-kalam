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

# Models: ./models (gitignored local cache) is copied first, then fetch_models.py
# verifies every file by SHA-256 and downloads only what is missing or wrong.
# It never fails the build; the app reports anything missing at /api/health.
# HI_VOICE / EN_VOICE pick another known Piper voice, e.g.
#   docker compose build --build-arg HI_VOICE=hi_IN-priyamvada-medium
COPY models/ /models/
COPY server/fetch_models.py server/fetch_models.py
ARG HI_VOICE=
ARG EN_VOICE=
RUN python server/fetch_models.py

# From here on nothing may reach the internet: the exam runs fully offline.
ENV HF_HUB_OFFLINE=1

COPY server/ server/
COPY web/ web/
RUN mkdir -p /data

EXPOSE 8790
CMD ["python", "-m", "uvicorn", "server.main:app", "--host", "0.0.0.0", "--port", "8790"]

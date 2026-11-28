FROM python:3.12-slim-bookworm

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 \
    MODELS_DIR=/models DATA_DIR=/data

RUN apt-get update \
 && apt-get install -y --no-install-recommends espeak-ng \
 && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY requirements.txt .
RUN pip install -r requirements.txt

# Models: copied from ./models when present (fast local builds), otherwise
# downloaded. fetch_models.py never fails the build; the app reports what is missing.
COPY models/ /models/
COPY server/fetch_models.py server/fetch_models.py
RUN python server/fetch_models.py

COPY server/ server/
COPY web/ web/

EXPOSE 8790
CMD ["python", "-m", "uvicorn", "server.main:app", "--host", "0.0.0.0", "--port", "8790"]

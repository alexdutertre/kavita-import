FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_ROOT_USER_ACTION=ignore

# ffmpeg : décodage complet de chaque image pour repérer les fichiers abîmés
RUN apt-get update && apt-get install -y --no-install-recommends ffmpeg \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY requirements.txt .
RUN pip install -r requirements.txt

# Même uid que le propriétaire de la bibliothèque sur le Pi
RUN groupadd --gid 1000 kimport \
    && useradd --uid 1000 --gid 1000 --create-home --home-dir /home/kimport --shell /usr/sbin/nologin kimport
COPY --chown=kimport . .
USER kimport

EXPOSE 8000
# Un seul processus : la file des lots est en mémoire
CMD ["uvicorn", "kimport.app:app", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers", "--forwarded-allow-ips", "*"]

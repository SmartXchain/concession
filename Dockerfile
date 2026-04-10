FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends \
      curl \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

EXPOSE 8000

# Invoke via `sh` so the executable bit doesn't need to be set on the host
# (the bind-mount from docker-compose shadows any chmod we do here).
ENTRYPOINT ["sh", "/app/entrypoint.sh"]

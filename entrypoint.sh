#!/bin/sh
set -e

echo "[entrypoint] Running migrations..."
python manage.py migrate --noinput

# Seed a superuser from env vars, idempotently. Only runs if username+password
# are both set. Uses create_superuser (bypasses password validators, so short
# dev passwords like "piedmont" work).
if [ -n "$DJANGO_SUPERUSER_USERNAME" ] && [ -n "$DJANGO_SUPERUSER_PASSWORD" ]; then
  echo "[entrypoint] Ensuring superuser '$DJANGO_SUPERUSER_USERNAME' exists..."
  python manage.py shell <<'PY'
import os
from django.contrib.auth import get_user_model

User = get_user_model()
username = os.environ["DJANGO_SUPERUSER_USERNAME"]
password = os.environ["DJANGO_SUPERUSER_PASSWORD"]
email = os.environ.get("DJANGO_SUPERUSER_EMAIL", "admin@example.com")

if User.objects.filter(username=username).exists():
    print(f"  superuser '{username}' already exists, leaving it alone")
else:
    User.objects.create_superuser(username=username, email=email, password=password)
    print(f"  created superuser '{username}'")
PY
fi

echo "[entrypoint] Collecting static files..."
python manage.py collectstatic --noinput

echo "[entrypoint] Syncing Modelfiles to Ollama (first run pulls the base model, can take a few minutes)..."
python manage.py sync_modelfiles || echo "[entrypoint] sync_modelfiles failed; continuing. Retry with: docker compose exec web python manage.py sync_modelfiles"

echo "[entrypoint] Starting gunicorn on 0.0.0.0:8000..."
exec gunicorn concession.wsgi:application \
  --bind 0.0.0.0:8000 \
  --workers 2 \
  --timeout 600 \
  --reload \
  --access-logfile - \
  --error-logfile -

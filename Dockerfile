# UMBB — Université M'hamed Bougara Boumerdes — Information & Announcement Portal
# Production-ready container image for Environment 1 (Ubuntu VM + Docker)

FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PORT=8000

WORKDIR /app

# Create a dedicated non-root user and group to run the application securely
RUN groupadd --system appuser \
    && useradd --system --gid appuser --create-home --home-dir /home/appuser --shell /usr/sbin/nologin appuser

# Install Python dependencies first to maximize Docker layer caching
COPY requirements.txt ./
RUN pip install --no-cache-dir --upgrade pip \
    && pip install --no-cache-dir -r requirements.txt

# Copy application code and database schema/seed SQL files
COPY --chown=appuser:appuser app ./app
COPY --chown=appuser:appuser db ./db

USER appuser

EXPOSE 8000

# Verify both the web server and PostgreSQL database connectivity via /health
HEALTHCHECK --interval=15s --timeout=5s --start-period=20s --retries=3 \
    CMD ["python", "-c", "import os, sys, urllib.request; port = os.environ.get('PORT', '8000'); resp = urllib.request.urlopen(f'http://127.0.0.1:{port}/health', timeout=4); sys.exit(0 if resp.status == 200 else 1)"]

CMD ["sh", "-c", "exec uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000}"]

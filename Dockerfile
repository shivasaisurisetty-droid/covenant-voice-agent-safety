# Reproducible: pinned base image + pinned requirements. Runtime itself needs no packages.
FROM python:3.13.1-slim-bookworm
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PYTHONPATH=/app/src
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY pyproject.toml README.md SUBMISSION.md ./
COPY src ./src
COPY tests ./tests
COPY data ./data
# One command: 100k-call audit + evaluation + reports (about 10-40 s depending on cores)
CMD ["python", "-m", "voiceaudit", "demo", "--out", "results"]

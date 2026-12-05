FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PYTHONPATH=/app/src
WORKDIR /app

# Pinned dependencies first (cached layer)
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY src ./src
COPY tests ./tests
COPY data ./data
COPY pytest.ini .

# Default: end-to-end evaluation on the sample data (well under 3 minutes)
CMD ["python", "-m", "bondengine.evaluate", "--out", "/app/results"]

# Web UI:  docker run --rm -p 8000:8000 bond-engine python -m bondengine
# Tests:   docker run --rm bond-engine python -m pytest -q
EXPOSE 8000

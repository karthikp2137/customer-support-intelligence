# FastAPI backend + ML inference. Build context: ./backend
FROM python:3.12.10-slim-bookworm

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app

# Exact versions; scikit-learn/numpy/scipy/joblib must match the saved models (see requirements.txt).
COPY requirements.txt constraints.txt ./
RUN pip install -r requirements.txt -c constraints.txt

COPY alembic.ini ./
COPY alembic ./alembic
COPY app ./app
# Model artifacts directory. The public release contains only the metadata/metrics JSON and SHA256SUMS,
# no model binaries: the app then runs ticket management with ML recommendations reported as unavailable.
# If you train the models locally (README), their .joblib files are baked in here, or mount a directory
# over /app/artifacts (see docker-compose.yml). Supplied models are only loaded if they match SHA256SUMS.
COPY artifacts ./artifacts

RUN useradd --system --uid 10001 --no-create-home csi
USER csi

EXPOSE 8000
HEALTHCHECK --interval=10s --timeout=3s --start-period=20s --retries=5 \
  CMD python -c "import json,urllib.request,sys; r=json.load(urllib.request.urlopen('http://127.0.0.1:8000/api/v1/health', timeout=2)); sys.exit(0 if r.get('database') else 1)"

# Wait for the database, run migrations (advisory-locked), check artifacts, then exec the server.
ENTRYPOINT ["python", "-m", "app.prestart"]
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers", "--forwarded-allow-ips", "*"]

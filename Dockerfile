# Container image for Cloud Run.
#
# Streamlit needs a process that stays alive and speaks WebSocket, which is why
# it cannot run on Vercel or any other function-style host. Cloud Run keeps a
# container warm for the duration of a request and scales to zero between them.

FROM python:3.11-slim

# System packages kept minimal: no build toolchain is needed once wheels are
# available for every dependency.
RUN apt-get update && apt-get install -y --no-install-recommends \
        curl \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Dependencies first, so a code change does not invalidate the layer.
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt \
    && pip install --no-cache-dir dbt-bigquery google-cloud-bigquery

COPY . .

# Cloud Run supplies PORT; Streamlit must be told to use it and to accept
# connections from outside the container.
ENV PORT=8080 \
    BQ_ENABLED=1 \
    STREAMLIT_SERVER_HEADLESS=true \
    STREAMLIT_SERVER_ADDRESS=0.0.0.0 \
    STREAMLIT_BROWSER_GATHER_USAGE_STATS=false \
    PYTHONUNBUFFERED=1

EXPOSE 8080

# Cloud Run's health check hits the container root; Streamlit answers there.
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s \
    CMD curl -f http://localhost:${PORT}/_stcore/health || exit 1

CMD streamlit run app/main.py \
    --server.port=${PORT} \
    --server.address=0.0.0.0 \
    --server.enableCORS=false \
    --server.enableXsrfProtection=true

# AgentOps server image (API + dashboard). Build: docker build -t agentops .
# Runs as a non-root user. Configure with environment variables (see .env.example);
# no secrets are baked into the image.
FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /srv/agentops
COPY requirements.txt .
RUN pip install -r requirements.txt

COPY app ./app
COPY agentops_client ./agentops_client
COPY migrations ./migrations
COPY scripts ./scripts
COPY alembic.ini ./

RUN useradd --create-home --uid 10001 agentops && mkdir -p data && chown agentops data
USER agentops

EXPOSE 8000
HEALTHCHECK --interval=15s --timeout=3s --start-period=10s --retries=3 \
  CMD python -c "import os,urllib.request,sys; p=os.getenv('PORT','8000'); sys.exit(0 if urllib.request.urlopen(f'http://127.0.0.1:{p}/health', timeout=2).status == 200 else 1)"

# 0.0.0.0 is the container's own interface; compose publishes it on 127.0.0.1 only.
CMD ["sh", "-c", "if [ \"${AGENTOPS_AUTO_MIGRATE:-false}\" = \"true\" ]; then alembic upgrade head; fi && exec uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000} --proxy-headers"]

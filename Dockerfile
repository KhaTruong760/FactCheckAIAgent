# The API: FastAPI + the LangGraph pipeline. Built and run by docker-compose.yml;
# the UI container (ui/Dockerfile) is the only one with a published port.
FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    FASTEMBED_CACHE_PATH=/opt/models \
    FACTCHECK_RUNS_DIR=/data/runs

WORKDIR /app
RUN useradd --create-home --uid 1000 app \
    && mkdir -p /opt/models /data/runs \
    && chown app /opt/models /data/runs

COPY requirements.txt .
RUN pip install -r requirements.txt

# Embedder and reranker weights (~250 MB) baked in, so the first run doesn't stall
# downloading them. Before the app code, so code changes don't redo this layer.
USER app
COPY retrieval/models.py /tmp/preload/retrieval/models.py
RUN cd /tmp/preload && python -c "from retrieval.models import FastEmbedder, FastReranker; FastEmbedder(); FastReranker()"

COPY --chown=app schemas.py llm.py app.py ./
COPY --chown=app agents/ agents/
COPY --chown=app api/ api/
COPY --chown=app graph/ graph/
COPY --chown=app prompts/ prompts/
COPY --chown=app retrieval/ retrieval/
COPY --chown=app tools/ tools/

# /data/runs holds the checkpoint store and traces: mount a volume there to keep runs
VOLUME /data/runs
EXPOSE 8000
HEALTHCHECK --interval=10s --timeout=3s --start-period=20s \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health')"
CMD ["uvicorn", "api.server:app", "--host", "0.0.0.0", "--port", "8000"]

# FactCheckAIAgent

A LangGraph pipeline that researches a topic or checks a claim: a planner splits it into
sub-questions, researchers search and read pages in parallel, a critic checks every claim
against its source and sends failures back for another round, and a writer produces a report
that an auditor checks sentence by sentence. In the web UI, a run whose claims are only partly
supported pauses for you to approve or reject them. The UI also shows the pipeline live and, for each
sentence of the report, the quote on the source page that supports it.

![Pipeline](docs/architecture.png)

## Run it with Docker

```bash
cp .env.example .env        # add ANTHROPIC_API_KEY and TAVILY_API_KEY
docker compose up --build   # then open http://localhost:8080
```

- No keys? The landing page's saved runs replay without them. `FACTCHECK_STUB=1 docker compose up`
  swaps in stub nodes: no keys, no cost, instant runs.
- `FACTCHECK_PORT=9000 docker compose up` serves the UI on another port.
- Runs are kept in the `runs` Docker volume, so a run interrupted by a restart can be resumed
  from its page. `docker compose down -v` deletes them.

Two containers: `api` (FastAPI, `Dockerfile`; the embedding and reranking weights are baked in)
and `ui` (nginx, `ui/Dockerfile`), which serves the web app and proxies `/api/` to the API, so
the event stream and the app share one origin.

## Develop locally

```bash
python -m venv .venv && .venv/bin/pip install -r requirements-dev.txt
.venv/bin/python app.py "the Great Barrier Reef bleaching"   # CLI: report to stdout
.venv/bin/uvicorn api.server:app --reload                     # API on :8000 (FACTCHECK_STUB=1 for stubs)
cd ui && npm install && npm run dev                           # UI on :5173
```

- Tests: `.venv/bin/python -m pytest` and `cd ui && npm test`.
- LangGraph Studio: `.venv/bin/langgraph dev` opens both graphs (`factcheck`, and the free
  `factcheck_stub`).
- Saved examples on the landing page: `python -m api.export_examples <run_id> ...` writes
  `ui/public/examples/` from `runs/`; the ids given are the whole set.
- `requirements.txt` is what the image installs; `requirements-dev.txt` adds tests and Studio.

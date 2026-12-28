# HR Policy Assistant

An HR policy assistant from the [HR RAG with GCP Academy project](https://github.com/d-hackmt/HR-RAG-WITH-GCP). The application uses hybrid retrieval, metadata filters, and reranking. The supplied deployment targets Cloud Run with Google OAuth and routes model calls through LiteLLM.

![Architecture of document ingestion and guarded question answering](docs/images/architecture.png)

## Local verification

Install the project dependencies and `pytest`, then run `LITELLM_LOCAL_MODEL_COST_MAP=True python -m pytest -q`. The tests cover the sample corpus with real parsers, dense retrieval with local Qdrant, and Streamlit startup and chat with controlled service adapters. No cloud credentials are required. See the [verification handoff](docs/LOCAL_VERIFICATION.md) for scope and runtime limits.

Processing skips unsupported objects and files with no extractable text. It rejects duplicate processed filenames before writing any records. Existing processed JSON names and fields are supported. Processing does not remove earlier records for deleted or newly blank files. Cloud Storage writes can still finish partially if a parser or upload fails.

## Quick start

```bash
cp .env.example .env          # then fill in the values (see below)
pip install -r requirements.txt
gcloud auth application-default login

python ingest.py              # local data/ -> GCS -> Qdrant (run once)
python main.py                # CLI demo
streamlit run app.py          # chat UI
```

`.env` needs: `PROJECT_ID`, `LOCATION`, `GCS_BUCKET_NAME`, `JINA_API_KEY`,
`QDRANT_URL`, `QDRANT_API_KEY`. `GROQ_API_KEY` enables the app's fallback
model (Gemini → Groq) and is required by `evaluate.py`; `LANGSMITH_API_KEY`
is also required by `evaluate.py`. Local dev without a Model Armor
template: set `GUARDRAIL_PROVIDER=gemini_lite` (or `none`). See the deployment documentation below for provisioning.

## The scripts

| Command | What it does |
|---|---|
| `python ingest.py` | Ingest the corpus: local `data/` → GCS raw → GCS processed → Qdrant. Idempotent - skips a collection that already exists (`--force` to rebuild). |
| `python main.py` | CLI demo - the full secure pipeline (guardrails + scope filter + cache). Bootstraps ingestion on first run if needed. |
| `streamlit run app.py` | The chat UI. Same secure pipeline and bootstrap behavior. |
| `python demo_reliability.py` | The reliability walkthrough - same pipeline against the noisy corpus: guardrails, scope filter, memory, cache. |
| `python evaluate.py` | Answer-quality eval (correctness + groundedness), uploaded to LangSmith. Separate from everything else. |
| `python -m hr_assistant.tracing` | Check that LangSmith tracing is wired up. |

Local Docker: `docker compose up` (app), `docker compose run --rm eval`.

## Documentation

Read `docs/` in order:

**The project** - [01 Overview](docs/01-overview.md) · [02 Tech Stack](docs/02-tech-stack.md)

**The RAG pipeline** - [03 Document Processing](docs/03-document-processing.md) · [04 Chunking & Embeddings](docs/04-chunking-and-embeddings.md) · [05 Retrieval & Vector Storage](docs/05-retrieval-and-vector-storage.md) · [06 Filtering & Hybrid Search](docs/06-filtering-and-hybrid-search.md) · [07 Re-ranking](docs/07-re-ranking.md) · [08 The Agent](docs/08-the-agent.md)

**Reliability** - [09 Noisy Corpus, Memory & Cache](docs/09-reliability.md) · [10 Evaluation & Red-Teaming](docs/10-evaluation-and-redteam.md)

**Deployment & governance** - [11 GCP, APIs & IAM](docs/11-gcp-apis-and-iam.md) · [12 Containerization & Cloud Run](docs/12-containerization-and-cloud-run.md) · [13 Access Control](docs/13-access-control.md) · [14 LLM Routing & Fallback](docs/14-llm-routing.md) · [15 Content Guardrails](docs/15-content-guardrails.md) · [16 Hosting Architecture](docs/16-hosting-architecture.md)

**Troubleshooting** - [17 Troubleshooting](docs/17-troubleshooting.md) (every error hit during build + deploy, and its fix)

## Attribution and publication scope

Based on [d-hackmt/HR-RAG-WITH-GCP](https://github.com/d-hackmt/HR-RAG-WITH-GCP) and the Academy project resources. Upstream attribution is retained. No source license was identified, and this repository does not assert a new license for that material. The included policy and non-HR reliability corpus is the upstream example corpus, rather than private user business records. Local processing, citation and startup fixes are retained in the commit history. GitHub Actions verifies the offline suite on Python 3.13; cloud deployment still needs configured services and separate validation.

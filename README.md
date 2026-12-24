# Enterprise Agentic RAG

An agentic RAG (retrieval-augmented generation) assistant that answers technical questions about Kubernetes, Intel hardware and networking from a private document set. It runs as four microservices on Google Cloud Run, and Terraform provisions the infrastructure.

A request goes through guardrails, then a semantic cache, then a LangGraph agent that plans, retrieves, reranks and answers. The agent keeps conversation memory per thread in Postgres.

## Architecture

```
                    ┌──────────────┐
  User ──────────▶  │  UI          │  Streamlit
                    └──────┬───────┘
                           │ POST /query
                    ┌──────▼───────────────────────────────────────────┐
                    │  Backend (FastAPI)                               │
                    │                                                  │
                    │  1. NeMo Guardrails ── off-topic / jailbreak ──▶ refuse
                    │  2. Redis semantic cache ── hit ──▶ cached answer
                    │  3. LangGraph agent                              │
                    │       planner ──▶ retriever ──▶ responder        │
                    │          └── conversational ──────▲              │
                    └───────┬───────────────┬──────────────────────────┘
                            │               │
              Qdrant (vectors)      Cloud SQL Postgres (thread memory)

  GCS raw bucket ──Eventarc──▶ Ingestion service ──▶ chunks + embeddings ──▶ Qdrant
                                                  └─▶ GCS processed bucket

  Evals service (Streamlit) ──▶ calls /query ──▶ RAGAS metrics ──▶ results in GCS
```

### Request flow (`POST /query`)

1. **Guardrails.** NeMo Guardrails with Colang rules blocks off-topic questions and jailbreak attempts, and handles greetings. It runs on a small, fast model.
2. **Semantic cache** (optional). The query is embedded and compared against cached queries in Redis by cosine distance. If one is within `CACHE_DISTANCE_THRESHOLD` (default 0.15), the cached answer is returned.
3. **LangGraph agent.**
   - **Planner** decides whether the question needs a document search. If it does, the planner rewrites it into a search query. If the message is small talk or can be answered from chat history, the planner skips retrieval.
   - **Retriever** embeds the query with Vertex AI `text-embedding-004`, pulls the top 15 chunks from Qdrant, and reranks them with FlashRank (a local ONNX cross-encoder) down to the top 5.
   - **Responder** writes the answer from the retrieved context and the conversation history.
4. The answer is stored in the cache, and the response includes the agent's plan and the source chunks.

### LLM gateway

All LLM calls go through OpenRouter ([app/gateway/client.py](app/gateway/client.py)). The gateway handles:
- **Model fallback.** A main model (`llama-3.3-70b-instruct`) serves the planner and responder, and a small model (`gpt-oss-20b`) serves guardrails and eval summaries. Each one has its own fallback model.
- **Provider routing.** Requests go to Groq first, and OpenRouter tries other providers if Groq fails.
- **Response caching.** OpenRouter caches exact-match responses for 24 hours.
- **Retries** on rate limits (429) and server errors (5xx).
- **Tags** on every request (feature, environment), so calls can be filtered in LangSmith.

### Ingestion

[app/ingestion/processor.py](app/ingestion/processor.py) has two modes:

| Mode | How to run | What it does |
| :--- | :--- | :--- |
| CLI | `python -m app.ingestion.processor DATA/ [--wipe]` | Uploads local files to the raw bucket, then processes them |
| Cloud | Cloud Run service behind an Eventarc trigger | Processes each file uploaded to the raw bucket |

Supported formats:

| Format | Parser |
| :--- | :--- |
| PDF | Google Document AI (OCR) |
| HTML | HTML loader |
| TXT | Plain text |
| DOCX, PPTX | Unstructured |

Text is split into paragraph-based chunks of about 1,500 characters, embedded, and written to Qdrant. In cloud mode the service writes only to the processed bucket. If it wrote back to the raw bucket, the Eventarc trigger would fire again in a loop.

### Evals

The evals service ([evals/](evals/)) is a Streamlit app. It runs the golden dataset ([evals/golden_dataset.json](evals/golden_dataset.json), with 15 RAG samples and 6 guardrails samples) against the live `/query` endpoint and scores the results:

- RAGAS: Faithfulness, Answer Relevancy, Context Precision, Context Recall and Answer Correctness
- Tool Correctness, which checks the agent's plan steps and uses no LLM
- Guardrails eval, which checks that blocked and allowed questions are handled correctly

The judge is `gpt-oss-120b` on Groq with a separate API key, so evals don't use the production quota. It comes from a different model family than the Llama models it grades. Results are saved to GCS, so you can compare runs.

## Tech stack

| Area | Tools |
| :--- | :--- |
| Agent | LangGraph, LangChain |
| LLMs | OpenRouter (Groq first), Llama 3.3 70B, gpt-oss-20b |
| Guardrails | NVIDIA NeMo Guardrails (Colang) |
| Retrieval | Qdrant, Vertex AI `text-embedding-004`, FlashRank reranker |
| Ingestion | Document AI, Unstructured, GCS, Eventarc |
| Memory and cache | Cloud SQL Postgres (LangGraph `PostgresSaver`), Memorystore Redis |
| API and UI | FastAPI, Streamlit |
| Evals | RAGAS |
| Observability | Logfire, LangSmith |
| Infrastructure | Cloud Run, Cloud Build, Artifact Registry, Terraform |

## Project structure

```
app/
  main.py                 FastAPI backend: /query, /graph
  config.py               Settings read from environment variables
  agents/                 LangGraph graph, state, planner/retriever/responder nodes
  gateway/                OpenRouter LLM client (fallback, cache, retry)
  guardrails/             NeMo Guardrails setup and Colang rules
  ingestion/              Ingestion service, file loaders, chunker
  services/
    retrieval/            Embeddings, Qdrant search, FlashRank reranking
    gcp/                  Postgres pool, Redis semantic cache
ui/app.py                 Streamlit chat UI
evals/                    Evals app, RAGAS metrics, golden dataset
docker/                   One Dockerfile per service
requirements-*.txt        One requirements file per service
cloudbuild.yaml           Builds and pushes all four images
terraform/                Cloud Run, Cloud SQL, Redis, VPC, buckets, Eventarc, IAM
DATA/true_data/           Sample source documents
DOCS/                     Detailed design notes
```

## Running locally

**Prerequisites:**
- Python 3.11
- A GCP project with Vertex AI and Document AI enabled, and `gcloud auth application-default login` done
- A Qdrant cluster
- API keys for OpenRouter and Logfire

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements-backend.txt -r requirements-ui.txt -r requirements-ingestion.txt
```

Create a `.env` file in the repo root (see [Configuration](#configuration)). Locally, `LOCAL_MODE=true` keeps conversation memory in process, so you don't need Postgres. The semantic cache is off unless `USE_SEMANTIC_CACHE=true`.

```bash
# 1. Load the sample documents into Qdrant
python -m app.ingestion.processor DATA/true_data

# 2. Start the backend on :8000
uvicorn app.main:app --reload --port 8000

# 3. Start the UI on :8501 (in a second terminal)
streamlit run ui/app.py

# Optional: evals (needs requirements-evals.txt)
streamlit run evals/app.py
```

Try the API directly:

```bash
curl -X POST localhost:8000/query \
  -H "Content-Type: application/json" \
  -d '{"q": "How do I run a Kubernetes CronJob?", "thread_id": "demo"}'
```

`GET /graph` returns a PNG of the agent graph.

## Configuration

These variables are read in [app/config.py](app/config.py). Variables marked *required* have no default.

| Variable | Purpose |
| :--- | :--- |
| `PROJECT_ID`, `LOCATION` | GCP project and region (default `us-central1`) |
| `GCP_DOC_AI_PROCESSOR_ID` | Document AI OCR processor, used for PDFs (*required* for ingestion) |
| `GCP_DOC_AI_LOCATION` | Document AI region (default `us`) |
| `GCP_RAW_BUCKET`, `GCP_PROCESSED_BUCKET` | Ingestion buckets |
| `QDRANT_CLUSTER_ENDPOINT`, `QDRANT_API_KEY` | Vector database (*required*) |
| `OPENROUTER_API_KEY` | LLM gateway (*required*) |
| `OPENROUTER_MODEL`, `OPENROUTER_FALLBACK_MODEL` | Main model and its fallback |
| `OPENROUTER_SMALL_MODEL`, `OPENROUTER_SMALL_FALLBACK_MODEL` | Small model for guardrails and summaries, and its fallback |
| `LOCAL_MODE` | `true` stores memory in process; `false` stores it in Postgres (default `true`) |
| `DB_HOST`, `DB_USER`, `DB_PASS`, `DB_NAME` | Cloud SQL Postgres, used when `LOCAL_MODE=false` |
| `USE_SEMANTIC_CACHE` | Turns on the Redis semantic cache (default `false`) |
| `REDIS_HOST`, `REDIS_PORT` | Redis connection |
| `CACHE_DISTANCE_THRESHOLD`, `CACHE_TTL_SECONDS` | Cache match distance (default `0.15`) and expiry (default `3600`) |
| `LOGFIRE_TOKEN` | Logfire tracing |
| `LANGSMITH_API_KEY`, `LANGSMITH_PROJECT` | LangSmith tracing |
| `JUDGE_GROQ_API`, `JUDGE_MODEL` | Eval judge key and model (default `openai/gpt-oss-120b`) |
| `BACKEND_URL` | Backend URL that the UI and evals call (default `http://localhost:8000`) |

## Deploying to GCP

1. **Build and push the images.** Cloud Build builds all four Dockerfiles in `docker/` and pushes them to Artifact Registry:
   ```bash
   gcloud builds submit --config cloudbuild.yaml
   ```
2. **Provision the infrastructure.** Put your values and secrets in `terraform/terraform.tfvars` (this file is git-ignored), then run:
   ```bash
   cd terraform
   terraform init
   terraform apply
   ```
   This creates:
   - Cloud Run services for the backend, UI, ingestion and evals
   - Cloud SQL Postgres
   - Memorystore Redis and its VPC
   - The raw and processed GCS buckets
   - The Eventarc trigger from the raw bucket to the ingestion service
   - Service accounts and IAM roles
3. **Ingest documents** by uploading them to the raw bucket. Eventarc sends each upload to the ingestion service.

Terraform state is stored locally for now. It's git-ignored because it contains secrets.

## Further reading

[DOCS/](DOCS/) has detailed notes on each part of the system:
- System overview
- Ingestion
- Tracing
- GCP setup
- Deployment
- IAM roles
- Infrastructure
- Redis caching
- The move to microservices
- FlashRank reranking
- VPC networking
- Known gotchas

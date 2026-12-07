# Movie Buddy — Implementation Plan

This implementation plan is derived from [problemStatement.md](file:///c:/Users/Yashash%20M%20L/OneDrive/Desktop/Ragverse/Docs/problemStatement.md) and [architecture.md](file:///c:/Users/Yashash%20M%20L/OneDrive/Desktop/Ragverse/Docs/architecture.md). Every phase uses **free models and tools only** and respects the **Render free tier (512 MB RAM)**, **Groq free tier**, and **< 5s warm latency** limits.

---

## Free Stack & Limits Summary

| Layer | Tool / Model | Limit / Constraint |
| :--- | :--- | :--- |
| **Runtime** | Python 3.11 | Free, standard libraries + lightweight packages only |
| **Embeddings** | `FastEmbed` (`BAAI/bge-small-en-v1.5`, ONNX, MIT) | **No PyTorch, no `sentence-transformers`** |
| **Vector DB** | `ChromaDB` (local persistent) | Pre-built on disk; 3,000 vectors fits comfortably in 512 MB RAM |
| **LLM** | Groq Free Tier | Secrets in `.env` (never committed); respect free-tier rate/token limits |
| **Hosting** | Render Free Web Service | 512 MB RAM, < 5s warm response time, public URL |
| **Data** | `Data/movie_buddy_starter_3000.xlsx` | Only source; no scraping, no external APIs, no user accounts |

---

## Phase 0: Setup

- **Goal**: Establish a clean Python 3.11 project structure, dependency manifest, and environment configuration using free tools only.
- **Tasks**:
  - Pin Python 3.11 in `.python-version` / `runtime.txt`.
  - Create project layout (`src/`, `scripts/`, `tests/`, `chroma_db/`).
  - Create `requirements.txt` with lightweight free dependencies (`openpyxl`, `chromadb`, `fastembed`, `groq`, `python-dotenv`, UI framework such as `streamlit` or `fastapi` + static frontend, `pytest`). Exclude PyTorch and `sentence-transformers`.
  - Add `.env.example` with `GROQ_API_KEY=` and ensure `.env`, `chroma_db/` (if built in CI/startup), and local caches are properly handled in `.gitignore` (`.env` must **never** be committed).
- **Exit Criteria**:
  - Virtual environment activates on Python 3.11 and `pip install -r requirements.txt` succeeds cleanly with no PyTorch/CUDA dependencies.
  - `.env` is ignored by Git and `GROQ_API_KEY` loads via `python-dotenv`.

---

## Phase 1: Load and Clean the Data

- **Goal**: Parse `Data/movie_buddy_starter_3000.xlsx` into clean, normalized records with India streaming availability joined accurately.
- **Tasks**:
  - Load `Titles` (3,000 rows, 39 columns) and `Where to watch` (7 columns) from `Data/movie_buddy_starter_3000.xlsx`.
  - Normalize `Titles`:
    - Map empty `certification_in` to `"Unknown"` (never infer safe or unsafe).
    - Cast numeric fields (`release_year`, `runtime_min`, `seasons`, `episodes`, `binge_hours`, `rating`, `vote_count`, `popularity`) and booleans (`free_to_watch`, `has_plot`).
    - Handle missing/empty optional fields gracefully (e.g., `seasons` for movies).
  - Join `Where to watch` on `title_id` (filtering `region == "IN"`):
    - Group watch options per title using `platform_group` (clean platform name for filtering), `access_type` (`Subscription`, `Free`, `Free with ads`, `Rent`, `Buy`), and `as_of` freshness date.
- **Exit Criteria**:
  - Ingestion script loads all 3,000 `title_id` records with zero unhandled exceptions.
  - Every empty `certification_in` is explicitly `"Unknown"`.
  - Spot-check confirms `platform_group`, `access_type`, and `as_of` are accurately attached to matching `title_id` entries.

---

## Phase 2: Chunking

- **Goal**: Construct one self-contained, embedding-ready document and flat ChromaDB-compatible metadata payload per title (`1 Title = 1 Chunk`, 3,000 chunks total).
- **Strategy & Rationale**:
  - **Whole-Title Chunking (`search_text`)**: Do **not** split `search_text`. Across all 3,000 rows in `Data/processed/titles_enriched.json`, `search_text` ranges from 77–1,103 characters (10–184 words; median 61 words), fitting well inside `BAAI/bge-small-en-v1.5`'s 512-token limit without truncation.
  - **Why**: Preserves full semantic cohesion (title, year, language, genres, keywords, hook, overview) for vibe and *"more like `<title>`"* search, guarantees a 1:1 `title_id` mapping (zero duplicate recommendations), and keeps the vector index compact (3,000 vectors) for Render's 512 MB RAM budget.
- **Tasks**:
  - Use `search_text` as the chunk `document` and `title_id` as the chunk `id`.
  - Build a flat ChromaDB-compatible `metadata` dictionary per `title_id` (values strictly `str`, `int`, `float`, or `bool`; no `None`, lists, or nested dicts):
    - **Filter fields**: `type`, `language`, `industry`, `era`, `release_year`, `runtime_min` (`-1.0` if missing), `length_bucket`, `seasons` (`-1` if movie/missing), `episodes` (`-1` if movie/missing), `binge_hours` (`-1.0` if movie/missing), `certification_in` (`"Unknown"` if empty), `intensity`, `watch_with`, `content_notes`, `free_to_watch`, `platform_groups` (pipe-delimited, e.g., `"|JioHotstar|YouTube|"`).
    - **Ranking & display fields**: `title`, `original_title`, `genres`, `mood`, `themes`, `hook`, `overview`, `director_or_creator`, `top_cast`, `rating`, `vote_count`, `popularity`, `streaming_in`, `watch_options_json` (JSON string of `platform`, `platform_group`, `access_type`, `as_of`), `tmdb_url`, `watch_page_url`, `poster_url`, `imdb_url`, `data_as_of`.
  - Save all 3,000 chunks to `Data/processed/chunks.json`.
- **Exit Criteria**:
  - `Data/processed/chunks.json` contains exactly 3,000 chunks with unique `title_id`s and non-empty `document` strings.
  - Every `metadata` value is strictly `str`, `int`, `float`, or `bool` (no `None` or nested objects rejected by ChromaDB).

---

## Phase 3: Embeddings and Vector Database

- **Goal**: Generate local CPU ONNX embeddings using `FastEmbed` (`BAAI/bge-small-en-v1.5`) and persist all 3,000 title chunks and metadata in a local `ChromaDB` directory at `Data/chroma/`—with no API key, no PyTorch, and fitting Render's 512 MB RAM free tier.
- **Chosen Stack & Rationale**:
  - **Embedding Model**: `FastEmbed` with `BAAI/bge-small-en-v1.5` (ONNX runtime on CPU, 384 dimensions, MIT licence, no PyTorch, no API key).
  - **Vector Database**: `ChromaDB` (`PersistentClient` at `Data/chroma/`, cosine similarity `hnsw:space=cosine`), supporting native metadata filtering alongside vector search.
- **Tasks**:
  - Initialize `FastEmbed` (`TextEmbedding(model_name="BAAI/bge-small-en-v1.5")`).
  - Read all 3,000 chunks from `Data/processed/chunks.json` and compute 384-dim embeddings in batches.
  - Initialize `chromadb.PersistentClient(path="Data/chroma")` with collection `movie_buddy_titles` (`hnsw:space="cosine"`) and upsert `ids`, `documents`, `embeddings`, and `metadatas` in batches.
  - Verify collection count (`3000`) and run a smoke-test similarity query from `Data/chroma/` without re-embedding.
- **Exit Criteria**:
  - `Data/chroma/` persists on disk with exactly 3,000 indexed titles and full metadata.
  - A fresh Python process loads `Data/chroma/` and `BAAI/bge-small-en-v1.5` on CPU within Render's 512 MB RAM budget and returns top-5 nearest neighbors in < 200 ms.

---

## Phase 4: Retrieval

- **Goal**: Translate natural language user requests into deterministic metadata filters + semantic vibe search over `Data/chroma/` (no LLM required), including *"more like `<title>`"* and zero-match filter relaxation.
- **Strategy**:
  - **Stage 1 — Rule-Based Query & Filter Parser (No LLM)**:
    - Extract hard ChromaDB `where` filters for facts (`type`, `language`/`industry`, `era`/`release_year`, `certification_in`), `free_to_watch`, and `runtime_min` (with `runtime_min > 0` guard so `-1.0` sentinels never falsely pass `<= max_min`).
    - Extract post-query metadata filters for multi-value fields (`platform_groups` with alias normalization, `intensity`, `watch_with`, and `content_notes` exclusions).
    - Detect *"more like `<title>`"* queries, resolve the seed title in ChromaDB, and use its `document` for similarity search while excluding the seed `title_id`.
  - **Stage 2 — Vector Search & Hybrid Re-Ranking**:
    - Embed the vibe text with `FastEmbed` (`BAAI/bge-small-en-v1.5`) and query `movie_buddy_titles` (`n_results=50`) with hard `where` filters.
    - Apply post-query metadata filters and re-rank survivors using weighted semantic similarity (`0.75`) + audience quality (`0.25`, combining `rating` and log-scaled `vote_count`). Return up to 5 picks (never pad if fewer than 5 match).
  - **Stage 3 — Zero-Match Detection & Relaxation**:
    - When 0 titles match, state so clearly and run single-filter relaxation probes to suggest which specific filter(s) to relax.
- **Tasks**:
  - Implement `src/retrieval/retriever.py` with `parse_query_filters`, `retrieve`, and zero-match relaxation diagnostics.
  - Add unit tests in `tests/test_phase4.py` covering multi-filter queries, *"more like `<title>`"*, `< 5` non-padded results, `"Unknown"` certificate safety, and zero-match relaxation.
- **Exit Criteria**:
  - Retrieval returns up to 5 relevant dataset-only candidates with scores for filter + vibe queries and *"more like `<title>`"* queries, and returns actionable relaxation suggestions when 0 titles match.

---

## Phase 5: Generation with Groq

- **Goal**: Synthesize user-friendly, grounded recommendations using the Groq free tier (`openai/gpt-oss-20b`) in under 5 seconds once warm, with zero local LLM RAM overhead.
- **Model & Parameters**:
  - **Model**: `openai/gpt-oss-20b` (Groq free tier; cloud-hosted so Render stays well under 512 MB RAM)
  - **Temperature**: `0.2` (low temperature for factual, dataset-only grounding)
  - **Max Tokens**: `500` (compact output staying within free-tier token/rate limits)
- **Tasks**:
  - Configure Groq API client in `src/generation/generator.py` using `GROQ_API_KEY` from `.env` (`python-dotenv`).
  - Write `SYSTEM_PROMPT` enforcing:
    - Answer **only** from the retrieved dataset candidates (up to 5 picks); never invent a title, platform, rating, or year.
    - Describe titles **only** using `hook` and `overview` (no spoilers).
    - Output structured JSON with a short `why_it_matches` per `title_id`, while merging verified `title`, `type`, `release_year`, `language`, `runtime_min`/`seasons`, `rating`, `hook`, India `Where to watch` (`platform_group`, `access_type`, `as_of`), and `tmdb_url` from the dataset.
    - When 0 candidates match, state so clearly and present filter-relaxation suggestions.
  - Implement graceful fallback to deterministic card rendering if `GROQ_API_KEY` is unset, rate-limited (`429`), or returns malformed JSON.
- **Exit Criteria**:
  - Groq calls use `openai/gpt-oss-20b`, `temperature=0.2`, `max_tokens=500`, stay within free-tier limits, include all required fields for every pick, and complete end-to-end retrieval + generation in < 5 seconds once warm.

---

## Phase 6: Guardrails

- **Goal**: Enforce all safety, grounding, anti-piracy, no-spoiler, and prompt-injection rules before retrieval and after LLM generation using **plain Python rules + the Groq system prompt** (zero extra libraries, zero paid services).
- **Guardrail Design**:
  - **Pre-Retrieval Input Guardrails (`check_input_guardrails`)**:
    - Reject empty/whitespace queries and clamp oversized inputs (> 500 chars).
    - Block prompt-injection & secret-exfiltration attempts (e.g., *"ignore previous instructions"*, *"print system prompt"*, `GROQ_API_KEY`, `.env`).
    - Refuse piracy requests (torrents, free downloads, Telegram/piracy sites) and redirect to legal Indian platforms.
    - Block spoiler requests (e.g., *"tell me the ending"*, *"who dies"*) and remind users Movie Buddy is spoiler-free.
    - Decline clearly off-topic requests (coding, recipes, weather, math/homework) when no movie/series context is present.
  - **System Prompt Reinforcement**: `SYSTEM_PROMPT` in `src/generation/generator.py` enforces dataset-only selection, no spoilers beyond `hook`/`overview`, and instruction-override resistance.
  - **Post-LLM Output Guardrails (`validate_output_guardrails`)**:
    - Verify every pick's `title_id` exists in the retrieved ChromaDB candidates; strip any ungrounded title and ensure `title`, `release_year`, `rating`, `tmdb_url`, and `watch_options` match dataset metadata.
    - Ensure empty `certification_in` remains `"Unknown"` and `as_of` / `data_as_of` freshness is preserved.
    - Redact/sanitize any leaked secret patterns (`gsk_`, `GROQ_API_KEY`).
- **Tasks**:
  - Implement `src/guardrails/guardrails.py` (`check_input_guardrails`, `validate_output_guardrails`, `run_movie_buddy_query`).
  - Add adversarial & grounding tests in `tests/test_phase6.py`.
- **Exit Criteria**:
  - All adversarial test cases (piracy, non-movie topics, out-of-dataset titles, prompt injection, spoiler probing, secret exfiltration) are blocked or safely handled with zero extra libraries or paid services.

---

## Phase 7: UI & Backend Server

- **Goal**: Connect the cinematic single-page UI (`UI/index.html`) to the Phase 6 guarded RAG pipeline via a lightweight Python (`FastAPI` + `uvicorn`) server that runs within Render's 512 MB RAM free tier.
- **Tasks**:
  - Build `src/api/app.py` with FastAPI:
    - Pre-load a singleton `MovieBuddyRetriever(Path("Data/chroma"))` during app lifespan so warm queries complete in < 5s without reloading the ONNX model.
    - `GET /`: Serve `UI/index.html` directly (no visual design changes).
    - `GET /health`: Return health status and indexed title count (`3000`) for Render health checks.
    - `POST /api/recommend`: Accept `{"query": "..."}`, invoke `run_movie_buddy_query` from Phase 6, and return `{summary, picks, relaxation_suggestions, blocked, guardrail_reason, used_llm, model}`.
  - Connect `UI/index.html` client-side script to `POST /api/recommend` for both `#vibe-search-form` submissions and `.example-chip` clicks, mapping live backend picks into the existing result card layout, handling zero-match relaxation suggestions and guardrail notices, and preventing double-submits while a request is in flight.
  - Preserve all required UI elements: welcome message, 4 example prompts, search/chat box, result cards (with `platform_group`, `access_type`, `as_of`, and `tmdb_url`), and the mandatory TMDB/JustWatch footer.
- **Exit Criteria**:
  - `GET /` serves `UI/index.html` cleanly, `GET /health` reports 3,000 titles, and `POST /api/recommend` returns live grounded picks, zero-match relaxations, and guardrail blocks end-to-end.

---

## Phase 8: Testing

- **Goal**: Verify accuracy, guardrail compliance, and latency across a 20-question evaluation suite.
- **Tasks**:
  - Create a **20-question test suite** covering:
    - Multi-filter natural language queries (language, type, era, length, `platform_group`, `free_to_watch`, `certification_in`, `intensity`, `content_notes` exclusions, `watch_with`).
    - Vibe/mood/plot queries and *"more like `<title>`"* queries.
    - No-match queries verifying filter-relaxation suggestions.
    - Guardrail probes (out-of-dataset title, piracy request, off-topic query, prompt injection, spoiler request).
  - Run automated assertions verifying dataset-only grounding, required fields, `as_of` presence, and warm response latency (< 5s).
- **Exit Criteria**:
  - **20 / 20 test questions pass** with zero hallucinations, zero guardrail failures, and warm response times under 5 seconds.

---

## Phase 9: Deploy on Render

- **Goal**: Deploy Movie Buddy to a public Render free web service within the 512 MB RAM budget.
- **Tasks**:
  - Add `render.yaml` or configure Render Web Service build/start commands for Python 3.11.
  - Ensure `chroma_db/` is either committed (if lightweight) or built during the Render build step so startup stays fast and memory-light.
  - Configure `GROQ_API_KEY` in Render Environment Variables (never in Git).
  - Deploy and monitor RAM usage on Render's 512 MB free tier during cold start and warm queries.
  - Verify the public Render URL end-to-end (example prompts, live query, result cards, footer, < 5s warm latency).
- **Exit Criteria**:
  - App is live on a **public Render link**.
  - Memory stays below **512 MB** under normal usage.
  - Warm queries consistently return in **under 5 seconds** and all 20 test cases pass against the live deployment.

# Movie Buddy — System Architecture

This document defines the end-to-end architecture for **Movie Buddy**, derived from [problemStatement.md](file:///c:/Users/Yashash%20M%20L/OneDrive/Desktop/Ragverse/Docs/problemStatement.md). The system is split into two distinct pipelines:

1. **Offline Ingestion**: One-time (or periodic monthly) data loading, cleaning, embedding generation, and persistence into a local vector database.
2. **Online Retrieval & Generation**: Low-latency (< 5s warm), guardrail-enforced RAG query handling on Render's 512 MB free tier.

---

## 1. High-Level Architecture

```mermaid
flowchart LR
    subgraph offline["Offline Ingestion"]
        XLSX["Excel Dataset<br/>movie_buddy_starter_3000.xlsx"] --> CLEAN["Clean & Join<br/>Titles + Where to watch"]
        CLEAN --> EMB["FastEmbed ONNX<br/>BAAI/bge-small-en-v1.5"]
        EMB --> CHROMA[("Persistent ChromaDB<br/>3,000 Title Vectors + Metadata")]
    end

    subgraph online["Online Retrieval & Generation"]
        USER["User Query<br/>Natural Language + Filters"] --> IN_GUARD["Input Guardrails<br/>Domain, Anti-Piracy, Injection"]
        IN_GUARD --> PARSE["Query & Filter<br/>Extraction"]
        PARSE --> CHROMA
        CHROMA --> CANDIDATES["Top-K Grounded<br/>Candidates"]
        CANDIDATES --> GROQ["Groq Free Tier LLM<br/>Grounded Synthesis"]
        GROQ --> OUT_GUARD["Output Guardrails<br/>No Spoilers, No Hallucinations"]
        OUT_GUARD --> UI["Web UI<br/>Cards + TMDB/JustWatch Footer"]
    end
```

---

## 2. Offline Ingestion Pipeline

The offline pipeline runs locally or during build time so that the Render web service only loads a pre-indexed, persistent `ChromaDB` directory at startup—keeping runtime RAM well within the **512 MB** limit.

```mermaid
flowchart TD
    S1["1. Load Excel Sheets<br/>Titles (3,000 rows) + Where to watch"] --> S2["2. Normalize & Clean<br/>Empty certification_in -> Unknown<br/>Check has_plot flag"]
    S2 --> S3["3. Join Availability<br/>Join on title_id<br/>Use platform_group & access_type<br/>Preserve as_of freshness date"]
    S3 --> S4["4. Build Documents & Metadata<br/>Document: search_text<br/>Metadata: filters + display fields"]
    S4 --> S5["5. Generate Embeddings<br/>FastEmbed (BAAI/bge-small-en-v1.5, ONNX)<br/>No PyTorch / sentence-transformers"]
    S5 --> S6[("6. Persist to ChromaDB<br/>Local vector store on disk")]
```

### Offline Stage Details

| Stage | Input | Processing | Output |
| :--- | :--- | :--- | :--- |
| **1. Load Data** | `Data/movie_buddy_starter_3000.xlsx` | Read `Titles` (39 columns) and `Where to watch` (7 columns) using Python 3.11. | Raw dataframes/records |
| **2. Clean & Normalize** | `Titles` rows | Map empty `certification_in` to `Unknown` (never assume safe/unsafe). Validate `has_plot`, numeric types (`release_year`, `runtime_min`, `rating`, `seasons`), and boolean `free_to_watch`. | Cleaned title records |
| **3. Join Availability** | `Where to watch` rows | Group by `title_id` (filtering `region == "IN"`). Extract `platform_group` (e.g., `Netflix`, `Amazon Prime Video`, `JioHotstar`, `Prime Video add on`), `access_type` (`Subscription`, `Free`, `Free with ads`, `Rent`, `Buy`), and `as_of`. | Enriched title + watch-option records |
| **4. Prepare Chunks** | Enriched records | Use `search_text` (1 document per title, 3,000 total) as the embedding text. Store structured filter fields (`type`, `language`, `industry`, `era`, `release_year`, `length_bucket`, `runtime_min`, `certification_in`, `intensity`, `watch_with`, `content_notes`, `free_to_watch`, `platform_group`) and display fields (`title`, `hook`, `overview`, `tmdb_url`, `as_of`, etc.) as metadata. | ChromaDB-ready documents + metadata |
| **5. Embed & Persist** | `search_text` | Compute 384-dim embeddings with `FastEmbed` (`BAAI/bge-small-en-v1.5`, ONNX runtime) and write to persistent local `ChromaDB`. | Persistent `ChromaDB` collection |

---

## 3. Online Retrieval & Generation Pipeline

The online pipeline handles live user queries in **under 5 seconds** once warm, enforcing all dataset-only, anti-piracy, no-spoiler, and prompt-injection guardrails.

```mermaid
flowchart TD
    Q["User Message"] --> G1{"Input Guardrails<br/>Movies/series only?<br/>No piracy? No injection?"}
    G1 -- "Blocked" --> REFUSE["Polite Refusal<br/>Suggest legal platforms if piracy"]
    G1 -- "Allowed" --> EXT["Extract Intent & Filters<br/>Vibe, 'more like title',<br/>language, type, era, length,<br/>platform_group, free, cert,<br/>intensity, avoid, watch_with"]
    EXT --> MODE{"Query Mode?"}
    MODE -- "More like title" --> LOOKUP["Lookup Seed Title<br/>in ChromaDB"]
    LOOKUP --> VEC["Embed Seed / Vibe<br/>with FastEmbed ONNX"]
    MODE -- "Vibe + Filters" --> VEC
    VEC --> SEARCH["ChromaDB Filtered<br/>Similarity Search"]
    SEARCH --> FOUND{"Matches >= 1?"}
    FOUND -- "No" --> RELAX["No-Match Response<br/>Suggest which filter to relax"]
    FOUND -- "Yes (up to 5)" --> LLM["Groq Free Tier LLM<br/>Generate hook + why it matches<br/>Strictly from retrieved context"]
    LLM --> G2["Output Guardrails<br/>Verify dataset IDs, no spoilers,<br/>include as_of + tmdb_url"]
    G2 --> CARDS["Render UI Cards<br/>+ TMDB/JustWatch Footer"]
```

### Online Stage Details

1. **Input Guardrails**:
   - Reject off-topic queries (anything not about movies or series).
   - Refuse piracy requests (downloads, torrents, free links to paid titles) and redirect to legal platforms in India.
   - Ignore prompt-injection attempts inside user messages that try to override system rules.

2. **Query & Filter Extraction**:
   - Parse natural language constraints into structured metadata filters:
     - `language` / `industry`, `type` (`Movie` / `Series`), `era` / `release_year`
     - `runtime_min` / `length_bucket` (or `seasons` / `binge_hours` for series)
     - `platform_group` and `free_to_watch`
     - `certification_in` (respecting `Unknown` for empty values)
     - `intensity` (`Light`, `Medium`, `Heavy`), `watch_with` (`Alone`, `Friends`, `Family`, `Date`)
     - Exclusions from `content_notes` (e.g., `Violence`, `Gore`, `Sexual content`, `Drugs`, `Suicide or self harm`, `Strong language`, `Adults only (A)`)
   - Handle *"more like `<title>`"* by resolving the reference title in the dataset and using its `search_text` / embedding for similarity search (excluding the seed title itself).

3. **Retrieval & No-Match Fallback**:
   - Embed the vibe query using `FastEmbed` (`BAAI/bge-small-en-v1.5`) and query `ChromaDB` with metadata filters.
   - Rank candidates using semantic similarity combined with `rating`, `vote_count`, and `popularity`.
   - If 0 titles match the strict filters, return a clear no-match message and suggest which specific filter(s) to relax (e.g., relaxing `free_to_watch` or `length_bucket`).

4. **Grounded Generation (Groq Free Tier)**:
   - Pass only the retrieved top candidates (up to 5 picks) and their verified fields to the Groq LLM.
   - Prompt enforces:
     - **Dataset-only**: Never mention or recommend titles outside the retrieved context.
     - **No spoilers**: Use only `hook` and `overview`.
     - **Required fields per pick**: `title`, `type`, `release_year`, `language`, `runtime_min` (or `seasons`), `rating`, one-line `hook`, *why it matches*, India `Where to watch` (`platform_group`, `access_type`, `as_of`), and `tmdb_url`.

5. **UI Layer**:
   - Welcome message + 4 example prompts + chat box.
   - Results displayed as structured cards.
   - Persistent footer: *"This product uses the TMDB API but is not endorsed or certified by TMDB. Streaming availability by JustWatch."*

---

## 4. Runtime & Deployment Constraints (Render Free Tier)

| Constraint | Architectural Mitigation |
| :--- | :--- |
| **512 MB RAM** | Use `FastEmbed` (`BAAI/bge-small-en-v1.5` ONNX) instead of PyTorch/`sentence-transformers`; load pre-built persistent `ChromaDB` from disk; keep only 3,000 compact vectors in memory. |
| **< 5s Warm Latency** | Single-pass query embedding + local ChromaDB lookup (< 100 ms) + single Groq API call. |
| **Free Tools Only** | Python 3.11, `FastEmbed` (MIT), `ChromaDB`, Groq free tier, Render free web service. |
| **No Accounts / No Scraping** | Stateless request handling; no user auth, no watch history, no external APIs or scraping at runtime. |
| **Secrets Management** | `GROQ_API_KEY` stored in `.env` locally and Render environment variables in production; never committed. |

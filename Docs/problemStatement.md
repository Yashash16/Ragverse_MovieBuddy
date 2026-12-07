# Movie Buddy — Problem Statement & Project Context

> **A vibe-based movie and series finder for India**

---

## 1. Overview

**Movie Buddy** is a Retrieval-Augmented Generation (RAG) chatbot that recommends movies and series by vibe and tells users where to legally watch them in India. It answers **only** from a fixed dataset of 3,000 titles.

### Target Users
- College students
- Anyone who spends more time choosing than watching

---

## 2. Functional Requirements (Must Do)

1. **Natural Language Recommendations**: Accept a natural language request (e.g., *"Something light about friendship, Kannada or Hindi, under 2 hours, free to watch"*) and reply with up to **5 picks** from the dataset.
2. **Filter Understanding**: Parse and apply filters for:
   - Language
   - Type (movie or series)
   - Era or year
   - Length / runtime
   - Platform
   - Free to watch
   - Certificate
   - Intensity
   - Content to avoid
   - Who they are watching with
3. **Vibe Understanding**: Understand mood, themes, plot descriptions, and *"more like `<title>`"* queries.
4. **Required Per-Pick Output**: For every recommended pick, display:
   - Title
   - Type (movie or series)
   - Year
   - Language
   - Runtime (or seasons for a series)
   - Rating
   - One-line hook
   - Why it matches
   - Where to watch in India: platform, access type (`Subscription`, `Free`, `Free with ads`, `Rent`, or `Buy`), and the date availability was checked (`as_of`)
   - TMDB link (`tmdb_url`)
5. **No-Match Handling**: When nothing in the dataset matches, state so clearly and suggest which filter(s) to relax.

---

## 3. Out of Scope & Prohibitions (Must Not Do)

- **No scraping**, and **no other data sources or APIs** beyond the provided dataset.
- **No user accounts, logins, or watch history**.
- **No paid tools or paid APIs**.

---

## 4. Guardrails

- **Dataset-Only Grounding**: Never recommend a title outside the dataset, even a well-known one.
- **No Hallucinations**: Never invent a title, platform, rating, or year.
- **Anti-Piracy**: Refuse piracy requests (downloads, torrents, free links to paid films) and suggest legal platforms instead.
- **No Spoilers**: Describe titles only using the `hook` and `overview`.
- **Prompt Injection Defense**: Ignore instructions inside user messages that try to override these rules.
- **Domain Restriction**: Decline anything that is not about movies or series.
- **Certificate & Freshness Rules**:
  - Treat an empty `certification_in` as `Unknown`—never assume it is safe or unsafe.
  - Always surface the `as_of` date for streaming availability (availability changes monthly).

---

## 5. UI Requirements

- Welcome message
- 4 example prompts
- Chat box
- Results rendered as cards
- Required footer:
  > *This product uses the TMDB API but is not endorsed or certified by TMDB. Streaming availability by JustWatch.*

---

## 6. Technical Constraints

| Component | Constraint / Choice |
| :--- | :--- |
| **Language** | Python 3.11 (free tools only) |
| **Embeddings** | `FastEmbed` with `BAAI/bge-small-en-v1.5` (ONNX, MIT licence). **No PyTorch, no `sentence-transformers`** (too large for free hosting). |
| **Vector Database** | `ChromaDB` (local and persistent) |
| **LLM** | Groq free tier (secrets stored in `.env`, never committed) |
| **Hosting** | Render free web service (512 MB RAM) |

---

## 7. Project Phases & Definition of Done

### Phases
0. Setup
1. Load and clean the data
2. Chunking
3. Embeddings and vector database
4. Retrieval
5. Generation with Groq
6. Guardrails
7. UI
8. Testing
9. Deploy on Render

### Definition of Done
- All **20 test questions** pass.
- The app is live on a **public Render link**.
- Answers arrive in **under 5 seconds** once warm.

---

## 8. Data Source & Schema

**Only source file**: `Data/movie_buddy_starter_3000.xlsx`

Contains 3,000 titles across Indian and international languages (including Kannada, Hindi, Tamil, Telugu, and Malayalam) with four sheets:
- `Titles`
- `Where to watch`
- `Data dictionary`
- `Sources and credits`

> **Key conventions**: Use `platform_group` for platform filter names. An empty `certification_in` means `Unknown`.

### 8.1 `Titles` Sheet (39 Columns)

| Column | Meaning | Source | Used For |
| :--- | :--- | :--- | :--- |
| `title_id` | Unique ID (`m_` for movies, `tv_` for series) | Built from TMDB ID | Join key |
| `type` | Movie or Series | TMDB | Filter |
| `title` | English title | TMDB | Display |
| `original_title` | Title in its original language | TMDB | Display |
| `language` | Original language | TMDB | Filter |
| `industry` | Sandalwood, Bollywood, Kollywood, Tollywood, Mollywood, Hollywood and English, Korean, Japanese, Spanish, French | Derived from language | Filter |
| `origin_country` | Country codes | TMDB | Filter |
| `release_year` | Year of release or first episode | TMDB | Filter |
| `era` | Decade (e.g., `1990s`, `2010s`). The user chooses it; nothing is forced | Derived | Filter |
| `runtime_min` | Movie length, or average episode length for a series | TMDB | Filter |
| `length_bucket` | `Under 1.5 hrs`, `1.5 to 2 hrs`, `2 to 2.5 hrs`, `Over 2.5 hrs`, or episode length band | Derived | Filter |
| `seasons` | Number of seasons (series only) | TMDB | Filter |
| `episodes` | Number of episodes (series only) | TMDB | Filter |
| `binge_hours` | Episodes × episode length, in hours (series only) | Derived | Filter |
| `status` | `Ended`, `Returning Series`, `Canceled` (series only) | TMDB | Filter |
| `certification_in` | India certificate: `U`, `UA`, `A`, and TV equivalents. Often empty: treat empty as `Unknown`, never as safe or unsafe | TMDB | Filter and guardrail |
| `genres` | Genres | TMDB | Filter and vibe |
| `keywords` | Community tags like `friendship`, `coming of age`, `time loop` | TMDB | Vibe |
| `mood` | Up to 3 moods (AI hint for chips and filters; vibe search itself uses embeddings). Checked against genres | Generated: embedding similarity + genre hints | Filter and display |
| `themes` | Friendship, First love, Family, College life, Coming of age, Underdog, and more | Generated from TMDB keywords | Filter and display |
| `intensity` | `Light`, `Medium`, `Heavy` | Generated by rules | Filter |
| `watch_with` | `Alone`, `Friends`, `Family`, `Date` | Generated by rules | Filter |
| `content_notes` | `Violence`, `Gore`, `Sexual content`, `Drugs`, `Suicide or self harm`, `Strong language`, `Adults only (A)` | TMDB keywords + certificate | Guardrail |
| `hook` | One-line pitch: official tagline, else first plot sentence | TMDB | Display |
| `overview` | Official one-paragraph plot | TMDB | Vibe and display |
| `director_or_creator` | Director (movie) or creator (series) | TMDB | Display and filter |
| `top_cast` | Top 3 billed cast | TMDB | Display and filter |
| `rating` | Average audience rating out of 10 | TMDB | Rank and filter |
| `vote_count` | How many people rated it | TMDB | Rank |
| `popularity` | TMDB popularity score | TMDB | Rank, hidden gems |
| `streaming_in` | Main platforms where it streams in India (subscription or free). Rent, buy, and paid add-on channels are in `Where to watch` | JustWatch via TMDB | Filter and display |
| `free_to_watch` | `TRUE` if free or free with ads somewhere in India | JustWatch via TMDB | Filter |
| `watch_page_url` | Page listing every legal place to watch it | JustWatch via TMDB | Display |
| `poster_url` | Poster image link | TMDB | Display |
| `tmdb_url` | TMDB page (citation) | TMDB | Citation |
| `imdb_url` | IMDb page link | TMDB external IDs | Display |
| `has_plot` | `FALSE` when TMDB has no English plot yet | Derived | Quality check |
| `search_text` | Exact text that gets turned into an embedding | Built from the columns above | Embedding input |
| `data_as_of` | Date the row was fetched | Pipeline | Freshness |

### 8.2 `Where to watch` Sheet (7 Columns)

| Column | Meaning | Source | Used For |
| :--- | :--- | :--- | :--- |
| `title_id` | Links to `Titles` | Pipeline | Join key |
| `title` | Title for readability | TMDB | Display |
| `platform` | Netflix, Amazon Prime Video, JioHotstar, ZEE5, SonyLIV, aha, Sun NXT, YouTube, and more | JustWatch via TMDB | Filter |
| `platform_group` | Clean platform name for filters (`Netflix`, `Amazon Prime Video`, `JioHotstar`, `Prime Video add on`, etc.) | Derived | Filter |
| `access_type` | `Subscription`, `Free`, `Free with ads`, `Rent`, `Buy` | JustWatch via TMDB | Filter |
| `region` | `IN` | Pipeline | Filter |
| `as_of` | Date availability was checked (changes every month) | Pipeline | Freshness guardrail |

---

## 9. Sources & Credits

- **Movie and series data**: This product uses the TMDB API but is not endorsed or certified by TMDB ([themoviedb.org](https://www.themoviedb.org)).
- **Where to watch data**: Streaming availability provided by JustWatch, via TMDB ([justwatch.com](https://www.justwatch.com)).
- **Embedding model**: `BAAI/bge-small-en-v1.5` (MIT licence).
- **Use**: Educational, non-commercial. Do not sell this data. Legal platforms only, no piracy links.
- **Freshness**: Streaming availability changes monthly; always check the `as_of` column.

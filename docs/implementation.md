# Movie Buddy — Implementation Plan

> Step-by-step build plan derived from [problemStatement.md](file:///c:/Users/Nikilesh/Desktop/movie_buddy/docs/problemStatement.md) and [architecture.md](file:///c:/Users/Nikilesh/Desktop/movie_buddy/docs/architecture.md). Every phase defines a **Goal**, concrete **Tasks**, and measurable **Exit Criteria**, adhering strictly to free models, free tools, and Render's free-tier limits.

---

## Free-Tier & Resource Constraints

| Constraint | Limit / Requirement |
| :--- | :--- |
| **Runtime** | Python 3.11 |
| **Embeddings** | `FastEmbed` with `BAAI/bge-small-en-v1.5` (ONNX, MIT licence). **No PyTorch, no `sentence-transformers`.** |
| **Vector DB** | `ChromaDB` (local, persistent on disk) |
| **LLM** | Groq free tier (`GROQ_API_KEY` in `.env`, never committed; respect free-tier RPM/TPM limits with compact prompts) |
| **Hosting** | Render free web service (**512 MB RAM** cap; cold-start friendly) |
| **Latency** | **< 5 seconds** per answer once warm |
| **Data Source** | `data/movie_buddy_starter_3000.xlsx` only (no scraping, no external APIs, no paid tools) |

---

## Phase 0: Setup

- **Goal:** Establish a clean, reproducible Python 3.11 workspace with lightweight free dependencies and secure environment configuration.
- **Tasks:**
  1. Create a Python 3.11 virtual environment and initialize the project layout (`src/`, `data/`, `docs/`, `tests/`, `chroma_db/`).
  2. Create `requirements.txt` with pinned lightweight packages (`openpyxl`, `pandas`, `fastembed`, `chromadb`, `groq`, `python-dotenv`, web framework such as `fastapi` + `uvicorn` or lightweight UI, `pytest`). Explicitly exclude `torch` and `sentence-transformers`.
  3. Create `.env.example` (`GROQ_API_KEY=`) and `.gitignore` (ignoring `.env`, `.venv/`, `__pycache__/`, and temporary artifacts).
  4. Verify `GROQ_API_KEY` loads cleanly via `python-dotenv`.
- **Exit Criteria:**
  - `python --version` reports `3.11.x`.
  - `pip install -r requirements.txt` succeeds without installing PyTorch.
  - `.env` is gitignored and `GROQ_API_KEY` is accessible in code.

---

## Phase 1: Load and Clean the Data

- **Goal:** Load `data/movie_buddy_starter_3000.xlsx` and produce a clean, normalized, joined dataset ready for indexing.
- **Tasks:**
  1. Read `Titles` (3,000 rows × 39 cols) and `Where to watch` (8,886 rows × 7 cols) from `data/movie_buddy_starter_3000.xlsx`.
  2. Normalize `certification_in`: strip trailing whitespace (e.g., `'UA '` $\rightarrow$ `'UA'`) and map all null/empty values (1,226 rows) to `'Unknown'`.
  3. Handle null `length_bucket` values (285 rows) and any missing optional fields (`seasons`, `episodes`, `binge_hours`, `imdb_url`) with safe defaults.
  4. Aggregate `Where to watch` by `title_id` (`m_*` / `tv_*`), using `platform_group` for clean platform names and preserving `access_type` (`Subscription`, `Free`, `Free with ads`, `Rent`, `Buy`), `region` (`IN`), and `as_of`.
  5. Validate row counts, non-empty `search_text`, and `has_plot = True` across all 3,000 titles.
- **Exit Criteria:**
  - Data loader outputs 3,000 clean title records, each joined with its Indian `Where to watch` entries.
  - Zero null/untrimmed `certification_in` values remain (all empty values are `'Unknown'`).
  - Unit check confirms `platform_group` is used everywhere instead of raw `platform`.

---

## Phase 2: Chunking

- **Goal:** Structure each title into a single, retrieval-ready entity-level chunk (`1-document-per-title`) with flat ChromaDB-compatible metadata—preserving full vibe context without splitting plots across chunks.
- **Approved Strategy & Rationale:**
  - **1-Document-Per-Title (Entity-Level Chunking):** Embed `search_text` as-is (3,000 chunks total, keyed by `title_id`).
  - **Why:** Observed `search_text` lengths in `data/processed/titles_joined.json` range from `77` to `1,103` characters (`10` to `184` words; median `61` words; `0` titles > 350 words), so 100% of titles fit cleanly inside `BAAI/bge-small-en-v1.5`'s 512-token context window without truncation, split-context loss, or duplicate-title noise in top-$k$ retrieval. Keeping 3,000 single-entity vectors also keeps persistent `ChromaDB` lightweight for Render's 512 MB RAM limit.
- **Tasks:**
  1. Load `data/processed/titles_joined.json` and build 1 chunk per `title_id` (`{"id": title_id, "document": search_text, "metadata": {...}}`).
  2. Verify `search_text` lengths are non-empty and fit within `BAAI/bge-small-en-v1.5`'s 512-token context window.
  3. Build a flat, ChromaDB-compatible metadata dictionary (`str`, `int`, `float`, `bool` only—no `None` values) per `title_id` containing:
     - **Filterable primitives:** `title_id`, `type`, `language`, `industry`, `origin_country`, `release_year`, `era`, `runtime_min`, `length_bucket`, `seasons`, `episodes`, `binge_hours`, `status`, `certification_in`, `intensity`, `free_to_watch`, `rating`, `vote_count`, `popularity`.
     - **Display, guardrail & availability fields:** `title`, `original_title`, `genres`, `mood`, `themes`, `watch_with`, `content_notes`, `hook`, `overview`, `director_or_creator`, `top_cast`, `streaming_in`, `platform_groups`, `access_types`, `where_to_watch` (JSON string), `tmdb_url`, `imdb_url`, `poster_url`, `watch_page_url`, `data_as_of`.
  4. Save all 3,000 chunks to `data/processed/chunks.json`.
- **Exit Criteria:**
  - `data/processed/chunks.json` contains 3,000 chunks with unique `title_id` keys, non-empty `document` (`search_text`), and valid ChromaDB-compatible metadata (`str`, `int`, `float`, `bool` only; zero `None` values).

---

## Phase 3: Embeddings and Vector Database

- **Goal:** Generate local CPU ONNX embeddings offline with `FastEmbed` (`BAAI/bge-small-en-v1.5`) and persist all 3,000 chunks + metadata in a local `ChromaDB` store inside `data/chroma/` for fast, low-RAM runtime retrieval.
- **Approved Stack:**
  - **Embedding Model:** `FastEmbed` with `BAAI/bge-small-en-v1.5` (ONNX, 384-dim, CPU-only, MIT licence, zero PyTorch, zero API key).
  - **Vector Database:** `ChromaDB` local persistent store at `data/chroma/` (collection `movie_buddy_titles`, cosine similarity).
- **Tasks:**
  1. Initialize `FastEmbed` with `BAAI/bge-small-en-v1.5` (ONNX) on CPU.
  2. Batch-embed all 3,000 `document` (`search_text`) chunks from `data/processed/chunks.json` offline and upsert them with their full metadata into persistent `ChromaDB` at `data/chroma/` (`movie_buddy_titles`), keyed by `title_id`.
  3. Build and save a lightweight title-lookup index (`data/processed/title_lookup.json`) for fast *"more like \<title\>"* resolution.
  4. Measure disk size of `data/chroma/` and verify sample query latency and memory footprint stay well under Render's 512 MB RAM limit.
- **Exit Criteria:**
  - `data/chroma/` exists on disk with `collection.count() == 3000`.
  - Every stored record includes its embedding, document, and ChromaDB-compatible metadata.
  - A sample similarity query returns relevant titles in < 200 ms (warm) with no PyTorch dependency.

---

## Phase 4: Retrieval

- **Goal:** Implement **Two-Stage Hybrid Retrieval** over `data/chroma/` (`movie_buddy_titles`) using `FastEmbed` + `ChromaDB` `where` pre-filtering (facts, `free_to_watch`, `runtime_min`) and deterministic Python post-filtering, with explicit zero-match filter-relaxation advice (no LLM integration yet).
- **Approved Strategy:**
  - **Stage 1 (ChromaDB `where` Pre-Filtering):** Filter on exact facts (`type`, `language`, `industry`, `era`, `release_year`, `intensity`, `certification_in`), `free_to_watch`, and `runtime_min` (`> 0` and `<= max_runtime_min`) / `seasons`, then retrieve a candidate pool (`n_results=50`) by cosine similarity.
  - **Stage 2 (Python Post-Filtering & Ranking):** Filter `platform_groups`, `access_types`, `watch_with`, and `content_notes` exclusions, rank by semantic similarity (`1 - distance`) with `rating`/`popularity` tie-breaker, and return **up to 5 picks**.
  - **"More like \<title\>" Path:** Resolve `<title>` via `data/processed/title_lookup.json`, fetch its stored embedding from `ChromaDB`, and run the same hybrid query excluding the seed `title_id`.
  - **Zero-Match Handling:** When 0 titles match, explicitly state nothing matched and probe single-filter relaxations to suggest which filter(s) to relax.
- **Tasks:**
  1. Implement `RetrievalFilters` and ChromaDB `where` builder in `src/retriever.py` (handling `Unknown` certificates safely without treating them as safe).
  2. Implement **"More like \<title\>"** lookup against `data/processed/title_lookup.json` and `ChromaDB` embedding retrieval.
  3. Implement Stage 2 post-filtering (`platform_groups`, `access_types`, `watch_with`, `content_notes` exclusions) and top-5 ranking with similarity scores.
  4. Implement zero-match relaxation probing (`free_to_watch`, `max_runtime_min`, `platform_groups`, `era`, `languages`, `intensity`).
- **Exit Criteria:**
  - Multi-filter queries return up to 5 accurate, in-dataset picks with similarity scores.
  - *"More like \<title\>"* works for in-dataset titles and clearly reports out-of-dataset titles.
  - Zero-match queries state nothing matched and suggest specific filter relaxations.

---

## Phase 5: Generation with Groq

- **Goal:** Generate concise, grounded, spoiler-free recommendations using Groq's free tier (`openai/gpt-oss-20b`, cloud-hosted so **0 MB local model RAM**) with `temperature=0.2` and `max_tokens=500`.
- **Approved Model & Parameters:**
  - **Model:** `openai/gpt-oss-20b` (Groq free tier; runs on Groq's cloud API, so it never consumes Render's 512 MB RAM).
  - **Parameters:** `temperature=0.2`, `max_tokens=500`.
- **Tasks:**
  1. Implement the Groq client wrapper in `src/generator.py` (`GROQ_API_KEY` from `.env`, with `temperature=0.2`, `max_tokens=500`, and graceful handling for free-tier rate limits).
  2. Write the hardened `SYSTEM_PROMPT` enforcing dataset-only grounding, empty-result filter relaxation, no spoilers (`hook` & `overview` only), anti-piracy, off-topic refusal, prompt-injection defense, and `Unknown` certificate safety.
  3. Pass **only** the retrieved candidate metadata (max 5 picks) to the generator prompt—never relying on LLM parametric memory.
  4. Enforce output formatting so every pick includes:
     - `title` (+ `original_title` if applicable), `type` (Movie/Series), `release_year`, `language`
     - `runtime_min` (or `seasons`/`episodes` for series), `rating`
     - One-line `hook` and **why it matches**
     - **Where to watch in India:** `platform_group`, `access_type`, and `as_of` date
     - **TMDB link** (`tmdb_url`)
- **Exit Criteria:**
  - Every generated pick matches the retrieved `ChromaDB` record field-for-field with zero invented values.
  - End-to-end generation completes in < 5 seconds once warm.

---

## Phase 6: Guardrails

- **Goal:** Enforce all safety, scope, anti-piracy, anti-hallucination, and prompt-injection rules **before retrieval** and **after LLM generation** using plain Python code rules and the hardened `SYSTEM_PROMPT` (zero extra libraries, zero paid services).
- **Approved Architecture:**
  - **Pre-Retrieval Input Check (`check_input`):** Plain regex/keyword rules in `src/guardrails.py` that bound input length, block prompt-injection overrides, refuse piracy/torrent/free-download requests, and politely decline off-topic queries.
  - **Post-LLM Output Check (`check_output`):** Plain Python verification that empty `retrieval_result` responses do not hallucinate titles, and that any `tmdb_url` cited in the LLM output belongs strictly to the retrieved `matches`.
- **Tasks:**
  1. **Pre-Retrieval (`check_input`):** Detect empty/oversized inputs, prompt-injection patterns, piracy keywords, and non-movie/series off-topic requests.
  2. **Post-LLM (`check_output`):** Verify dataset-only grounding (no invented `tmdb_url`s or recommendations when `matches` is empty) and block piracy domains.
  3. **Certificate & Content Safety:** Ensure `Unknown` (`certification_in`) is never assumed safe/unsafe, and `content_notes` exclusions are strictly honored.
- **Exit Criteria:**
  - Adversarial tests for piracy, prompt injection, off-topic queries, empty-match hallucination, and out-of-dataset URLs all pass with zero extra dependencies.

---

## Phase 7: UI

- **Goal:** Connect the Google Stitch single-page UI (`ui/index.html`) to a lightweight Python FastAPI server (`src/app.py`) that runs on Render within 512 MB RAM and < 5s warm latency, without altering the UI design.
- **Tasks:**
  1. Implement `src/query_parser.py` to extract structured `RetrievalFilters` (`type`, `languages`, `max_runtime_min`, `free_to_watch`, `intensity`, `watch_with`, `era`, `similar_to_title`) from natural-language queries.
  2. Implement `src/app.py` (FastAPI + Uvicorn) preloading `FastEmbed` and `ChromaDB` once at startup, serving `ui/index.html` on `GET /`, health check on `GET /health`, and end-to-end `check_input` $\rightarrow$ `retrieve` $\rightarrow$ `generate_response` $\rightarrow$ `check_output` on `POST /api/chat`.
  3. Wire `ui/index.html` form submission and the 4 example prompt chips to `POST /api/chat` and render the returned cards, guardrail messages, and filter-relaxation advice without changing the design.
- **Exit Criteria:**
  - `GET /` serves `ui/index.html` with all required elements (welcome message, 4 example prompts, chat box, result cards, TMDB/JustWatch footer).
  - `POST /api/chat` returns grounded cards and guardrail/relaxation messages end-to-end.

---

## Phase 8: Testing

- **Goal:** Validate accuracy, guardrails, latency, and memory usage against a comprehensive 20-question test suite.
- **Tasks:**
  1. Author a **20-question test suite** covering:
     - Language & industry filters (Kannada, Hindi, Tamil, Telugu, Malayalam, English, Korean, etc.)
     - Type, era/year, runtime/seasons, `free_to_watch`, `platform_group`, `intensity`, `watch_with`, `certification_in`, and `content_notes` exclusions
     - Vibe queries & *"more like \<title\>"*
     - Empty-result filter relaxation
     - Guardrails (out-of-dataset title, piracy, prompt injection, off-topic, no spoilers, `Unknown` certificate)
  2. Run automated tests and measure warm response latency (< 5s target) and peak RAM (< 512 MB).
  3. Fix any retrieval, parsing, or prompt edge cases until all 20 questions pass.
- **Exit Criteria:**
  - **20/20 test questions pass.**
  - Warm response time is **< 5 seconds** across test runs.

---

## Phase 9: Deploy on Render

- **Goal:** Ship Movie Buddy to a live, public Render free web service within the 512 MB RAM limit.
- **Tasks:**
  1. Add `render.yaml` (or configure Render Web Service) with Python 3.11, build command (`pip install -r requirements.txt` + offline ingestion if `chroma_db/` is built during deploy), and start command.
  2. Configure `GROQ_API_KEY` in Render's environment variables dashboard (never in git).
  3. Deploy to Render free tier and verify startup logs (confirm `FastEmbed` ONNX + `ChromaDB` load without OOM).
  4. Run live smoke tests on the public Render URL (including warm-up check and < 5s response verification).
- **Exit Criteria:**
  - App is **live on a public Render URL**.
  - Warm queries return accurate, grounded result cards in **< 5 seconds** with no OOM crashes.

# Movie Buddy — System Architecture

> Architecture for **Movie Buddy**, a vibe-based movie and series RAG chatbot for India built exclusively with free tools, grounded in `data/movie_buddy_starter_3000.xlsx`, and designed to run within Render's **512 MB RAM** free tier with **< 5s** warm response times.

---

## 1. High-Level System Split

The system is strictly separated into two pipelines:

1. **Offline Ingestion Pipeline** (run locally/at build time): Loads `data/movie_buddy_starter_3000.xlsx`, cleans and joins `Titles` (3,000 rows) with `Where to watch` (8,886 rows), generates ONNX embeddings via `FastEmbed` (`BAAI/bge-small-en-v1.5`), and persists vectors + metadata in a local `ChromaDB` store.
2. **Online Retrieval & Generation Pipeline** (served on Render): Accepts user queries, enforces guardrails, extracts structured filters + vibe intent, runs hybrid retrieval against `ChromaDB`, generates grounded recommendations (up to 5 picks) via Groq's free tier, and renders result cards in the UI.

```mermaid
flowchart LR
    subgraph OFFLINE["Offline Ingestion (Build / Batch)"]
        XLSX["Excel Dataset<br/>data/movie_buddy_starter_3000.xlsx"]
        CLEAN["Clean, Normalize & Join<br/>Titles + Where to watch"]
        EMBED["FastEmbed ONNX<br/>BAAI/bge-small-en-v1.5"]
        CHROMA[("Persistent ChromaDB<br/>3,000 Vectors + Metadata")]
        XLSX --> CLEAN --> EMBED --> CHROMA
    end

    subgraph ONLINE["Online Retrieval & Generation (Runtime)"]
        USER["User Query<br/>Chat UI"]
        GUARD_IN["Input Guardrails<br/>Scope, Anti-Piracy, Injection"]
        PARSE["Query & Filter Parser<br/>Groq Free Tier"]
        RET["Hybrid Retriever<br/>Metadata Filters + Vector Search"]
        GEN["Grounded Generator<br/>Groq Free Tier (No Spoilers)"]
        UI["Result Cards + Footer<br/>TMDB & JustWatch Attribution"]
        USER --> GUARD_IN --> PARSE --> RET --> GEN --> UI
    end

    CHROMA -. "Read-only at runtime" .-> RET
```

---

## 2. Offline Ingestion Pipeline (Phases 1–3)

Offline ingestion runs once whenever the dataset is updated (monthly `as_of` refresh) so the online web service never parses the raw `.xlsx` workbook or recomputes document embeddings at runtime.

```mermaid
flowchart TD
    A["Load Excel Workbook<br/>data/movie_buddy_starter_3000.xlsx"] --> B["Read Titles Sheet<br/>3,000 rows x 39 cols"]
    A --> C["Read Where to watch Sheet<br/>8,886 rows x 7 cols"]

    B --> D["Normalize Titles<br/>Strip certification_in whitespace<br/>Map empty certs to Unknown<br/>Handle null length_bucket"]
    C --> E["Aggregate Where to watch by title_id<br/>Use platform_group<br/>Keep access_type, region=IN, as_of"]

    D --> F["Join on title_id<br/>m_* for Movies, tv_* for Series"]
    E --> F

    F --> G["Prepare ChromaDB Records<br/>Document = search_text<br/>Metadata = filter & display fields"]
    G --> H["Embed with FastEmbed<br/>BAAI/bge-small-en-v1.5 (ONNX)<br/>No PyTorch / sentence-transformers"]
    H --> I[("Persist to Local ChromaDB<br/>Collection: movie_buddy_titles")]
```

### Offline Steps & Data Rules

1. **Extract (`Titles` & `Where to watch`):**
   - `Titles`: 3,000 unique titles (`2,477` Movies, `523` Series) across 10 languages/industries, all with `has_plot = True` and `data_as_of = 2026-11-21`.
   - `Where to watch`: 8,886 Indian streaming records (`region = IN`, `as_of = 2026-11-21`) across `Subscription`, `Rent`, `Buy`, `Free with ads`, and `Free`.
2. **Clean & Normalize:**
   - **Certificates (`certification_in`):** Trim trailing whitespace (e.g., `'UA '` $\rightarrow$ `'UA'`) and map empty/null values (1,226 rows) to `'Unknown'`. Per guardrails, `'Unknown'` is never treated as safe or unsafe.
   - **Length (`length_bucket`):** Handle the 285 null values gracefully so length filters do not crash or silently misclassify.
   - **Platforms (`platform_group`):** Always index and display `platform_group` (e.g., `JioHotstar`, `Amazon Prime Video`, `Netflix`, `ZEE5`, `SonyLIV`, `YouTube`) rather than raw `platform`.
3. **Join on `title_id`:**
   - Group `Where to watch` entries by `title_id` into a compact structured list of `{platform_group, access_type, as_of}` attached to each title record.
4. **Embed & Persist:**
   - **Embedding input:** `search_text` (pre-built from title, year, language, genres, keywords, hook, and overview).
   - **Model:** `FastEmbed` using `BAAI/bge-small-en-v1.5` (ONNX runtime, MIT licence).
   - **Storage:** Local persistent `ChromaDB` directory committed or built into the deployment artifact so cold starts only open the index.

### ChromaDB Metadata Schema (Per `title_id`)

| Category | Fields Stored in Metadata / Lookup |
| :--- | :--- |
| **Identity & Join** | `title_id`, `type` (`Movie` \| `Series`), `title`, `original_title` |
| **Core Filters** | `language`, `industry`, `origin_country`, `release_year`, `era`, `runtime_min`, `length_bucket`, `seasons`, `episodes`, `binge_hours`, `status` |
| **Safety & Vibe Chips** | `certification_in` (`Unknown` if empty), `intensity` (`Light` \| `Medium` \| `Heavy`), `watch_with`, `content_notes`, `genres`, `mood`, `themes` |
| **Availability** | `free_to_watch` (`bool`), `streaming_in`, serialized `where_to_watch` (`platform_group`, `access_type`, `as_of`) |
| **Ranking & Citations** | `rating`, `vote_count`, `popularity`, `hook`, `overview`, `director_or_creator`, `top_cast`, `poster_url`, `tmdb_url`, `imdb_url`, `watch_page_url`, `data_as_of` |

---

## 3. Online Retrieval & Generation Pipeline (Phases 4–7)

At runtime, every user message passes through deterministic + LLM-assisted guardrails, structured filter extraction, hybrid ChromaDB retrieval, and strictly grounded generation.

```mermaid
flowchart TD
    Q["User Message"] --> G1{"Input Guardrails<br/>1. Prompt injection?<br/>2. Off-topic?<br/>3. Piracy request?"}

    G1 -- "Piracy request" --> R_PIR["Refuse Piracy<br/>Suggest legal platforms if title is in dataset"]
    G1 -- "Off-topic" --> R_OFF["Polite Refusal<br/>Movies & series only"]
    G1 -- "Injection detected" --> R_INJ["Ignore override<br/>Enforce system rules"]

    G1 -- "Valid movie/series query" --> P["Groq Query Parser<br/>Extract filters, content exclusions,<br/>vibe_query & more_like_title"]

    P --> M{"Is this a<br/>more like title query?"}
    M -- "Yes" --> ML["Lookup Seed Title in Dataset<br/>Get its search_text / embedding"]
    ML -- "Not in dataset" --> R_MISS["State title is not in dataset<br/>Offer vibe search instead"]
    ML -- "Found" --> RET
    M -- "No" --> EMB["Embed vibe_query<br/>FastEmbed ONNX"]
    EMB --> RET["ChromaDB Hybrid Search<br/>Apply metadata filters + cosine similarity<br/>Exclude avoided content_notes<br/>Respect Unknown certificates"]

    RET --> CHK{"Matches found<br/>count > 0?"}
    CHK -- "No (0 matches)" --> RELAX["Empty-Result Handler<br/>Explain no match & suggest<br/>which filter(s) to relax"]
    CHK -- "Yes (1 to 5 picks)" --> GEN["Groq Grounded Generator<br/>Up to 5 picks, hook + overview only<br/>No spoilers, no invented fields"]

    GEN --> CARDS["Render UI Cards<br/>Title, Type, Year, Language, Runtime/Seasons,<br/>Rating, Hook, Why it matches,<br/>Where to watch (platform_group, access_type, as_of),<br/>TMDB Link + Required Footer"]
```

### Online Stage Details

1. **Input Guardrails:**
   - **Prompt Injection Defense:** System rules are immutable; any user instruction attempting to override dataset-only grounding, anti-piracy, or spoiler rules is ignored.
   - **Domain Scope:** Queries unrelated to movies or series are politely declined.
   - **Anti-Piracy:** Requests for torrents, downloads, or free links to paid titles are refused, with legal Indian platforms (`Where to watch`) offered instead.
2. **Query & Filter Extraction (Groq Free Tier):**
   - Extracts structured constraints: `language`/`industry`, `type`, `era`/`release_year`, `length_bucket`/`runtime_min`/`seasons`/`binge_hours`, `platform_group`, `free_to_watch`/`access_type`, `certification_in`, `intensity`, `watch_with`, and `content_notes` to avoid.
   - Separates the semantic **vibe** (`vibe_query`) and detects *"more like \<title\>"* requests.
3. **Hybrid Retrieval (`FastEmbed` + `ChromaDB`):**
   - **Standard Vibe Search:** Embeds `vibe_query` with the preloaded `FastEmbed` ONNX model and queries `ChromaDB` with metadata `where` clauses.
   - **"More like \<title\>" Search:** Resolves the referenced title against the 3,000-title index and uses its embedding/themes to find nearest neighbors (excluding the seed title itself).
   - **Post-Filtering & Ranking:** Enforces `platform_group`, `access_type`, `content_notes` exclusions, and `certification_in` rules (never treating `Unknown` as safe when the user explicitly requests family/kid-safe certificates like `U`), then selects the top **up to 5 picks**.
   - **Empty-Result Relaxation:** If strict filtering yields 0 results, checks which relaxed filter subset produces matches and recommends relaxing that specific constraint (e.g., *"Try relaxing `free_to_watch` or widening the `era` filter"*).
4. **Grounded Generation (Groq Free Tier):**
   - Receives **only** the retrieved candidate records (never relies on LLM parametric memory).
   - Enforces **no spoilers** (uses only `hook` and `overview`) and outputs all required fields:
     - `title` (+ `original_title` if different), `type`, `release_year`, `language`
     - `runtime_min` (Movie) or `seasons` / `episodes` (Series)
     - `rating` (out of 10), `hook`, and a concise **why it matches** explanation
     - **Where to watch in India:** `platform_group`, `access_type`, and `as_of` date
     - **TMDB citation link:** `tmdb_url`
5. **UI Layer & Attribution:**
   - Welcome message, 4 clickable example prompts, chat input, and structured result cards.
   - Persistent footer: *"This product uses the TMDB API but is not endorsed or certified by TMDB. Streaming availability by JustWatch."*

---

## 4. Resource & Performance Constraints (Render Free Tier)

| Constraint | Target | Architectural Mitigation |
| :--- | :--- | :--- |
| **Memory** | $\le$ 512 MB RAM | Use `FastEmbed` ONNX (`BAAI/bge-small-en-v1.5`) instead of PyTorch/`sentence-transformers`; persist `ChromaDB` on disk; load embeddings/DB once at startup as singletons. |
| **Latency** | $<$ 5 seconds (warm) | Pre-warm `FastEmbed` + `ChromaDB` client on server boot; offload Excel parsing and embedding generation to offline ingestion; use fast Groq free-tier inference with compact candidate context (max 5 picks). |
| **Cost** | \$0 (Free tools only) | Python 3.11, `FastEmbed` (MIT), `ChromaDB` (local), Groq free tier (`.env` secrets, never committed), Render free web service. |

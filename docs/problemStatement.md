# Movie Buddy — Problem Statement & Project Context

> **A vibe-based movie and series finder for India**, answering strictly from a fixed, legal-streaming dataset of 3,000 titles using only free tools.

---

## 1. Overview & Target Users

**Movie Buddy** is a Retrieval-Augmented Generation (RAG) chatbot that recommends movies and TV/web series by **vibe** (mood, themes, plot, or *"more like \<title\>"*) and tells users **where to legally watch them in India**.

- **Target Users:** College students and anyone who spends more time choosing what to watch than actually watching.
- **Single Source of Truth:** All recommendations, metadata, and streaming availability come exclusively from `data/movie_buddy_starter_3000.xlsx` (3,000 titles).

---

## 2. Functional Requirements

### Must Do
1. **Natural Language Requests:** Accept conversational queries (e.g., *"Something light about friendship, Kannada or Hindi, under 2 hours, free to watch"*) and return **up to 5 picks** from the dataset.
2. **Structured Filter Understanding:** Parse and apply filters for:
   - **Language / Industry:** e.g., Kannada (Sandalwood), Hindi (Bollywood), Tamil (Kollywood), Telugu (Tollywood), Malayalam (Mollywood), English (Hollywood and English), Korean, Japanese, Spanish, French.
   - **Type:** Movie or Series.
   - **Era or Release Year:** e.g., `1990s`, `2010s`, or specific years.
   - **Length:** Runtime / `length_bucket` (movies) or seasons / episodes / `binge_hours` (series).
   - **Platform & Access Type:** Legal Indian streaming platforms (via `platform_group`) and `free_to_watch` / `access_type` (`Subscription`, `Free`, `Free with ads`, `Rent`, `Buy`).
   - **Certificate:** India certification (`U`, `UA`, `U/A 7+`, `U/A 13+`, `U/A 16+`, `A`, or `Unknown`).
   - **Intensity & Content to Avoid:** `Light`, `Medium`, `Heavy`; exclude titles matching `content_notes` the user wants to avoid.
   - **Watch With:** `Alone`, `Friends`, `Family`, `Date`.
3. **Vibe & Semantic Understanding:** Support mood, themes, plot descriptions, and similarity queries (*"more like \<title\>"*).
4. **Required Output per Pick:**
   - Title & original title (if applicable)
   - Movie or Series
   - Release year
   - Language
   - Runtime (for movies) or seasons/episodes (for series)
   - Audience rating (out of 10)
   - One-line `hook`
   - **Why it matches** the user's request
   - **Where to watch in India:** platform (`platform_group`), `access_type` (`Subscription`, `Free`, `Free with ads`, `Rent`, or `Buy`), and the date availability was checked (`as_of`)
   - **TMDB link** (`tmdb_url`) as citation
5. **Graceful Empty State:** When no title in the dataset satisfies all filters, clearly state that nothing matched and suggest which filter(s) to relax.

### Must Not Do
- **No scraping** and **no external data sources or live APIs** (use only the provided Excel dataset).
- **No user accounts, logins, or watch history.**
- **No paid tools or paid APIs.**

---

## 3. Guardrails & Safety

1. **Strict Grounding:** Never recommend a title outside `data/movie_buddy_starter_3000.xlsx`, even a famous or well-known one.
2. **No Hallucinations:** Never invent a title, platform, rating, year, or availability detail.
3. **Anti-Piracy:** Refuse piracy requests (downloads, torrents, free links to paid films) and suggest legal platforms from the dataset instead.
4. **No Spoilers:** Describe titles only using the `hook` and `overview` fields.
5. **Prompt Injection Defense:** Ignore instructions inside user messages that attempt to override or alter these rules.
6. **Domain Scope:** Politely decline any request not about movies or series.
7. **Certificate & Content Safety:** Treat empty `certification_in` values as `Unknown`—never assume an empty certificate is safe or unsafe. Respect `content_notes` exclusions.

---

## 4. Dataset Context (`data/movie_buddy_starter_3000.xlsx`)

The workbook contains **4 sheets**: `Titles`, `Where to watch`, `Data dictionary`, and `Sources and credits`.

### Dataset Snapshot
- **`Titles` sheet:** **3,000 rows × 39 columns** (`data_as_of`: `2026-11-21`).
  - **Type:** `Movie` (2,477), `Series` (523)
  - **Languages / Industries:** English / Hollywood and English (1,100), Hindi / Bollywood (450), Tamil / Kollywood (250), Telugu / Tollywood (250), Malayalam / Mollywood (250), Kannada / Sandalwood (250), Korean (200), Japanese (120), Spanish (80), French (50)
  - **Eras:** `1930s` through `2020s` (primarily `2020s`: 1,309; `2010s`: 988; `2000s`: 425; `1990s`: 157)
  - **Intensity:** `Medium` (1,311), `Light` (1,116), `Heavy` (573)
  - **Free to Watch:** `True` (710), `False` (2,290)
  - **Has Plot:** `True` for all 3,000 titles
- **`Where to watch` sheet:** **8,886 rows × 7 columns** (`region`: `IN`, `as_of`: `2026-11-21`).
  - **Access Types:** `Subscription` (4,472), `Rent` (2,103), `Buy` (1,274), `Free with ads` (1,018), `Free` (19)
  - **Top `platform_group` values:** `Apple TV`, `YouTube`, `JioHotstar`, `Amazon Prime Video`, `Netflix`, `Amazon (rent or buy)`, `Vi Movies and TV`, `ZEE5`, `Prime Video add on`, `Sun NXT`, `MX Player`, `SonyLIV`, `Apple TV add on`, `Lionsgate Play`, `Other`.

### Data Cleaning Notes
- **Join Key:** `title_id` (`m_<id>` for movies, `tv_<id>` for series) joins `Titles` to `Where to watch`.
- **Platform Names:** Always use `platform_group` (not raw `platform`) for clean platform filtering and display.
- **Empty Certificates:** `certification_in` has 1,226 null values and minor formatting inconsistencies (e.g., `'UA '` with trailing space, `'U/A'`). Normalize whitespace and map empty/null certificates to `Unknown`.
- **Null `length_bucket`:** 285 titles have null `length_bucket`; handle nulls gracefully during length filtering.

### Data Dictionary

#### `Titles` Sheet (39 columns)
| Column | Meaning | Source | Used For |
| :--- | :--- | :--- | :--- |
| `title_id` | Unique ID (`m_` for movies, `tv_` for series) | Built from TMDB ID | Join key |
| `type` | `Movie` or `Series` | TMDB | Filter |
| `title` | English title | TMDB | Display |
| `original_title` | Title in its original language | TMDB | Display |
| `language` | Original language | TMDB | Filter |
| `industry` | Sandalwood, Bollywood, Kollywood, Tollywood, Mollywood, Hollywood and English, Korean, Japanese, Spanish, French | Derived from language | Filter |
| `origin_country` | Country codes | TMDB | Filter |
| `release_year` | Year of release or first episode | TMDB | Filter |
| `era` | Decade (e.g., `1990s`, `2010s`). User-chosen; nothing forced | Derived | Filter |
| `runtime_min` | Movie length, or average episode length for a series | TMDB | Filter |
| `length_bucket` | `Under 1.5 hrs`, `1.5 to 2 hrs`, `2 to 2.5 hrs`, `Over 2.5 hrs`, or episode length band | Derived | Filter |
| `seasons` | Number of seasons (series only) | TMDB | Filter |
| `episodes` | Number of episodes (series only) | TMDB | Filter |
| `binge_hours` | `episodes × episode length`, in hours (series only) | Derived | Filter |
| `status` | `Ended`, `Returning Series`, `Canceled` (series only) | TMDB | Filter |
| `certification_in` | India certificate (`U`, `UA`, `A`, and TV equivalents). Empty = `Unknown` (never safe or unsafe) | TMDB | Filter and guardrail |
| `genres` | Genres | TMDB | Filter and vibe |
| `keywords` | Community tags (e.g., `friendship`, `coming of age`, `time loop`) | TMDB | Vibe |
| `mood` | Up to 3 moods (AI hint for chips/filters; vibe search uses embeddings), checked against genres | Generated (embedding similarity + genre hints) | Filter and display |
| `themes` | Friendship, First love, Family, College life, Coming of age, Underdog, etc. | Generated from TMDB keywords | Filter and display |
| `intensity` | `Light`, `Medium`, `Heavy` | Generated by rules | Filter |
| `watch_with` | `Alone`, `Friends`, `Family`, `Date` | Generated by rules | Filter |
| `content_notes` | Violence, Gore, Sexual content, Drugs, Suicide or self harm, Strong language, Adults only (A) | TMDB keywords + certificate | Guardrail |
| `hook` | One-line pitch: official tagline, else first plot sentence | TMDB | Display |
| `overview` | Official one-paragraph plot | TMDB | Vibe and display |
| `director_or_creator` | Director (movie) or creator (series) | TMDB | Display and filter |
| `top_cast` | Top 3 billed cast | TMDB | Display and filter |
| `rating` | Average audience rating out of 10 | TMDB | Rank and filter |
| `vote_count` | Number of ratings | TMDB | Rank |
| `popularity` | TMDB popularity score | TMDB | Rank, hidden gems |
| `streaming_in` | Main platforms streaming in India (subscription or free). Rent, buy, and paid add-ons are in `Where to watch` | JustWatch via TMDB | Filter and display |
| `free_to_watch` | `TRUE` if free or free with ads somewhere in India | JustWatch via TMDB | Filter |
| `watch_page_url` | Page listing every legal place to watch it | JustWatch via TMDB | Display |
| `poster_url` | Poster image link | TMDB | Display |
| `tmdb_url` | TMDB page (citation) | TMDB | Citation |
| `imdb_url` | IMDb page link | TMDB external IDs | Display |
| `has_plot` | `FALSE` when TMDB has no English plot yet | Derived | Quality check |
| `search_text` | Exact text turned into an embedding | Built from columns above | Embedding input |
| `data_as_of` | Date the row was fetched | Pipeline | Freshness |

#### `Where to watch` Sheet (7 columns)
| Column | Meaning | Source | Used For |
| :--- | :--- | :--- | :--- |
| `title_id` | Links to `Titles` | Pipeline | Join key |
| `title` | Title for readability | TMDB | Display |
| `platform` | Raw platform name (Netflix, Amazon Prime Video, JioHotstar, ZEE5, SonyLIV, aha, Sun NXT, YouTube, etc.) | JustWatch via TMDB | Filter |
| `platform_group` | Clean platform name for filters (`Netflix`, `Amazon Prime Video`, `JioHotstar`, `Prime Video add on`, etc.) | Derived | Filter |
| `access_type` | `Subscription`, `Free`, `Free with ads`, `Rent`, `Buy` | JustWatch via TMDB | Filter |
| `region` | `IN` | Pipeline | Filter |
| `as_of` | Date availability was checked (changes monthly) | Pipeline | Freshness guardrail |

### Sources & Credits
- **Movie and series data:** TMDB (`https://www.themoviedb.org`)
- **Where to watch data:** Streaming availability provided by JustWatch via TMDB (`https://www.justwatch.com`)
- **Embedding model:** `BAAI/bge-small-en-v1.5` (MIT licence)
- **Usage Terms:** Educational, non-commercial. Do not sell this data. Legal platforms only, no piracy links. Streaming availability changes monthly (`as_of`).

---

## 5. UI & Attribution Requirements

- **Welcome message** introducing Movie Buddy
- **4 example prompts** for quick discovery
- **Chat box** for natural-language queries
- **Results rendered as cards** (showing all required pick fields, poster/links if desired, and legal watch options)
- **Required Footer:**
  > *This product uses the TMDB API but is not endorsed or certified by TMDB. Streaming availability by JustWatch.*

---

## 6. Technical Stack & Constraints (Free Tools Only)

| Component | Technology / Constraint |
| :--- | :--- |
| **Language** | Python 3.11 |
| **Embeddings** | `FastEmbed` with `BAAI/bge-small-en-v1.5` (ONNX). **No PyTorch, no `sentence-transformers`** (too heavy for free hosting) |
| **Vector Database** | `ChromaDB` (local and persistent) |
| **LLM** | Groq free tier (API key stored in `.env`, never committed to git) |
| **Hosting** | Render free web service (**512 MB RAM** limit) |
| **Cost** | **100% free tools and free tiers only** |

---

## 7. Implementation Phases & Definition of Done

### Phases
- **Phase 0:** Setup (Python 3.11 environment, dependencies, `.env`, `.gitignore`, project structure)
- **Phase 1:** Load and clean the data (`Titles` & `Where to watch`, normalize `certification_in`, join on `title_id`, use `platform_group`)
- **Phase 2:** Chunking / document preparation (leveraging `search_text` and metadata fields)
- **Phase 3:** Embeddings and vector database (`FastEmbed` `BAAI/bge-small-en-v1.5` ONNX + persistent `ChromaDB`)
- **Phase 4:** Retrieval (hybrid metadata filtering + semantic vibe search + *"more like \<title\>"* lookup)
- **Phase 5:** Generation with Groq (structured prompt, up to 5 picks, required fields, empty-result relaxation advice)
- **Phase 6:** Guardrails (dataset-only grounding, anti-piracy, no spoilers, prompt-injection defense, off-topic refusal, `Unknown` certificate & `content_notes` handling)
- **Phase 7:** UI (welcome message, 4 example prompts, chat box, result cards, TMDB/JustWatch footer)
- **Phase 8:** Testing (20-question evaluation suite covering filters, vibes, edge cases, and guardrails)
- **Phase 9:** Deploy on Render (within 512 MB RAM budget)

### Definition of Done
1. All **20 test questions** pass.
2. The app is **live on a public Render link**.
3. Answers arrive in **under 5 seconds** once warm.

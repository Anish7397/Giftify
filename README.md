# Giftify

Search a gift catalog by occasion or natural-language request (for example, **Office Party**, **Diwali**, **Wedding**, **Birthday**, **Valentine’s Day**, or `"Promotion gift under ₹1,000, no flowers"`). Results appear directly below the search box. Shoppers can open a product, filter by budget or category, sort by price, or save a shortlist in their browser.

[Occasion input](docs/occasion-input.png) · [Ranked results](docs/product-results.png)

![Birthday recommendations in Giftify](docs/product-results.png)

## Architecture

Giftify learns a search index and vocabulary from the eligible catalog. An LLM client (named `Grok` in the codebase and UI, backed by Groq Chat Completions) interprets shopping requests when configured. Local encoders retrieve and rank products in both modes.

```text
Product Catalog ──▶ Data Preprocessing ──▶ Sentence Transformers (MiniLM) ──▶ Product Embeddings ──▶ FAISS Vector Index ──┐
                                                                                                                         ├──▶ Hybrid Ranking ──▶ Product Recommendations
User Occasion   ──▶ Query Preprocessing (+ optional Grok LLM intent) ───────┬──▶ Query Embedding ──▶ Semantic Similarity ┘
                                                                            └──▶ Catalog vocabulary and TF-IDF search ───┘
```

1. **Catalog & Preprocessing** ([loader](backend/utils/data_loader.py)): Normalizes vendor payloads and `products.json`, filtering drafts, unapproved, deleted, out-of-stock, untitled, unidentified, and test-shop (`TEST_SHOPS`) items (104 eligible products across 20 categories).
2. **Sentence Transformers & Semantic Embeddings** ([embeddings](backend/recommendation/embeddings.py)): Runs the quantized `sentence-transformers/all-MiniLM-L6-v2` model (`model_quint8_avx2.onnx` + `tokenizer.json`) on CPU via ONNX Runtime, applying attention-masked mean pooling and L2 normalization to produce 384-dimensional unit vectors.
3. **FAISS Vector Search** ([semantic search](backend/recommendation/semantic_search.py)): Indexes normalized product embeddings in `faiss.IndexFlatIP` (exact cosine similarity via inner product) and caches the index in `data/indexes/` keyed by a SHA-256 catalog + model revision digest.
4. **LLM Intent Extraction & Preference Parsing** ([client](backend/llm/client.py), [prompts](backend/llm/prompts.py), [preferences](backend/recommendation/preferences.py)): When a valid Groq API key is configured (`GROKAPI` / `XAI_API_KEY`), `POST /api/recommendations` calls Groq (`openai/gpt-oss-20b` by default, `temperature: 0`) to extract structured JSON (`occasion`, `keywords`, `exclude`, `max_price`—all defaulting cleanly if omitted) while caching up to 512 normalized queries in memory and merging local regex budget (`under Rs 1000`, `below 1.5k`) and exclusion (`no flowers`) constraints. If no valid key is present or the API is unavailable, search gracefully degrades to local-only hybrid mode.
5. **Retrieval and ranking.** The LLM can suggest up to six product types for an event, and each suggestion searches the live catalog independently. For local queries without LLM keywords, multilingual E5 can link a request to a term extracted from current titles (verified by MiniLM cosine similarity `>= 0.30`). After price and exclusion filtering, lexical TF-IDF and dense FAISS retrievers each nominate up to 24 eligible candidates. An MS MARCO cross-encoder scores each candidate against its best-matching phrase (`"What is a good gift for {phrase}?"`). Candidates must pass evidence gating (literal word coverage, exact title phrase match, `logit >= -4.0`, or dense similarity above the dynamic floor with cross-encoder/margin confirmation) and are ranked by `lexical + dense + sigmoid(logit / 2) + 0.35 * exact`. Evidence thresholds allow empty results. The featured shelf alternates representatives from each category. [Ranker](backend/recommendation/engine.py) · [Catalog vocabulary](backend/recommendation/vocabulary.py)

Restart after editing the catalog. The application refits TF-IDF and the title vocabulary, and refreshes its persisted FAISS index when the indexed text changes. The frontend occasion buttons are example searches. New occasions and products use the same ranking pipeline.

## Run locally

Tested with **Python 3.11** and **Node.js 24** (with `npm`). Run all commands from the repository root (the folder containing `products.json`).

> **Note for fresh clones:** `frontend/dist/`, `.env`, and the downloaded ONNX models (`data/models/`) are not included in a fresh Git clone. You must run **Step 1** (both the model download and the frontend build) before starting the server, otherwise `/` will return `404` and semantic search/reranking will fall back to TF-IDF only.

### 1. Install dependencies, download local models, and build the frontend

#### Windows PowerShell

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend/requirements.txt
.\.venv\Scripts\python.exe -m backend.recommendation.embeddings
npm --prefix frontend ci
npm --prefix frontend run build
```

#### macOS or Linux

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r backend/requirements.txt
.venv/bin/python -m backend.recommendation.embeddings
npm --prefix frontend ci
npm --prefix frontend run build
```

`python -m backend.recommendation.embeddings` downloads and SHA-256 verifies all three CPU ONNX models (~181 MB total: `all-MiniLM-L6-v2`, `ms-marco-MiniLM-L6-v2`, and `multilingual-e5-small`) into `data/models/`. Internet access is required for this step.

### 2. Optional LLM configuration

By default (or if `.env` is omitted / `GROKAPI` is blank), Giftify runs in **local semantic search** mode using the downloaded ONNX models and FAISS index.

To enable LLM query interpretation, create a `.env` file in the project root with a **Groq** API key in `GROKAPI` (or `XAI_API_KEY`; `GROKAPI` takes precedence). [`backend/llm/client.py`](backend/llm/client.py) sends requests to `https://api.groq.com/openai/v1/chat/completions` and defaults `GROK_MODEL` to `openai/gpt-oss-20b`.

> **Important:** If you copy `.env.example`, change or remove `GROK_MODEL=grok-4.7` (unless you switch `ENDPOINT` in `backend/llm/client.py`), because `grok-4.7` is not a Groq model and will fail with an API error. A `grok_` Cursor-type key also falls back to local semantic search.

```env
GROKAPI=gsk_your_groq_api_key_here
GROK_MODEL=openai/gpt-oss-20b
GIFTIFY_LLM=true
GIFTIFY_SEMANTIC=true
GIFTIFY_FRONTEND=true
```

### 3. Start the server

```powershell
.\.venv\Scripts\python.exe -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

Open [Giftify](http://127.0.0.1:8000) or [interactive API documentation](http://127.0.0.1:8000/docs). FastAPI serves the built React app from `frontend/dist`. For live frontend development, add `--reload` to Uvicorn and run `npm --prefix frontend run dev` in another terminal (Vite proxies `/api` to port 8000).

## API

| Method and URL | Purpose |
| --- | --- |
| `GET /api/products` | Eligible products with featured items first |
| `GET /api/status` | Active product count, FAISS semantic search status, and LLM client state |
| `GET /api/recommendations?occasion=Office%20Party&limit=4` | Local retrieval and reranking (`occasion` max 100 chars, `limit` 1–200) |
| `POST /api/recommendations` | Full hybrid + optional Grok LLM intent extraction (`occasion` max 300 chars, `limit` 1–200, `use_llm` boolean) |

```sh
curl -X POST "http://127.0.0.1:8000/api/recommendations" \
  -H "Content-Type: application/json" \
  -d '{"occasion": "My sister got a promotion, loves gardening, no flowers, under Rs 1000", "limit": 5}'
```

Invalid parameters return HTTP 422. Searches without matching evidence return HTTP 200 with an empty `products` array. Prices are displayed in INR as supplied.

**Verify LLM integration through a search.** The storefront sends the search text to the POST endpoint with `use_llm: true`. A validated model response sets `llm_status` to `used`. The results show the suggested terms. `GET /api/status` reports key configuration and which local models loaded. A `ready` key still needs a successful inference request. `cursor_key`, `missing_key`, `invalid_response`, provider errors and timeouts use local results. POST with `use_llm: false` and all GET searches stay local. The server sends only the search text and the intent prompt to the configured Groq endpoint.

The setup command downloads and checksum-verifies approximately 181 MB of CPU model files once. Semantic associations and model scores vary with catalog wording. Broad occasions with little descriptive evidence can yield fewer relevant gifts than a request specifying the recipient’s interests.

## Catalog and images

The [loader](backend/utils/data_loader.py) accepts both the local export (`products.json`) and vendor payloads (`product_id`/`productId`, `vendor_id`/`vendorId`, `vendor_category`, `vendor_category_desc`, `title`, `description`, `files`). It skips drafts, unapproved, deleted, out-of-stock, untitled, unidentified, and test-shop (`TEST_SHOPS`) products, keeping the first eligible record for duplicate IDs.

Many supplied image links returned HTTP 404 during setup. [The fallback map](frontend/src/assets/unavailable.json) records unavailable URLs; the UI attempts any valid product image first and falls back to local illustrative `.webp` artwork labeled in the details dialog. See [artwork and prompts](docs/artwork.md).

## Tests

In PowerShell, from the project root (on macOS/Linux use `.venv/bin/python`):

```powershell
.\.venv\Scripts\python.exe -m pip install -r tests/requirements.txt
.\.venv\Scripts\python.exe -m pytest -v
```

With the built app running and Google Chrome installed, run the Playwright UI tests:

```powershell
npm --prefix frontend test
```

To refresh screenshots in `docs/`:

```powershell
$env:CAPTURE = '1'
npm --prefix frontend test
```

The test suite covers catalog normalization, schema validation, Sentence Transformer embeddings, FAISS vector index persistence and similarity scoring, preference/budget/exclusion parsing, mocked Grok LLM intent extraction and error states, hybrid ranking, empty states, UI filters/sorting/shortlist, failure recovery, and responsive layouts.

## Tools, libraries, and credits

- **Frontend**: [React](https://react.dev/), [Vite](https://vite.dev/), [Lucide](https://lucide.dev/), and [Fontsource](https://fontsource.org/) (`DM Sans` & `Source Serif 4`).
- **Backend & Search**: [FastAPI](https://fastapi.tiangolo.com/), [Pydantic](https://docs.pydantic.dev/), [Uvicorn](https://www.uvicorn.org/), [scikit-learn](https://scikit-learn.org/), [FAISS](https://github.com/facebookresearch/faiss) (`faiss-cpu`), [NumPy](https://numpy.org/), [HTTPX](https://www.python-httpx.org/), and [python-dotenv](https://github.com/theskumar/python-dotenv).
- Search uses [all-MiniLM-L6-v2](https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2), [multilingual E5-small](https://huggingface.co/Xenova/multilingual-e5-small) and the [MS MARCO MiniLM cross-encoder](https://huggingface.co/cross-encoder/ms-marco-MiniLM-L6-v2) through [ONNX Runtime](https://onnxruntime.ai/) and [Hugging Face Tokenizers](https://github.com/huggingface/tokenizers). Groq Chat Completions (`api.groq.com`) provides optional intent extraction.
- **Testing & Assets**: [pytest](https://docs.pytest.org/), [Playwright](https://playwright.dev/), and [Sharp](https://sharp.pixelplumbing.com/).
- **AI Coding Assistants**: AI coding assistants (OpenAI Codex and Antigravity / Gemini) assisted with UI implementation, hybrid semantic/FAISS/LLM architecture, test coverage, fallback illustration assets, and documentation.

Keep the private assignment PDF and `.env` files out of version control (both are listed in `.gitignore`).

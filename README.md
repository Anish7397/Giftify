# Giftify

Search a gift catalog by occasion or natural-language request (for example, **Office Party**, **Diwali**, **Wedding**, **Birthday**, **Valentine’s Day**, or `"Promotion gift under ₹1,000, no flowers"`). Results appear directly below the search box. Shoppers can open a product, filter by budget or category, sort by price, or save a shortlist in their browser.

[Occasion input](docs/occasion-input.png) · [Ranked results](docs/product-results.png)

![Birthday recommendations in Giftify](docs/product-results.png)

## Architecture

Giftify learns a search index and vocabulary from the eligible catalog. Grok interprets shopping requests when configured. Local encoders retrieve and rank products in both modes.

```text
Product Catalog ──▶ Data Preprocessing ──▶ Sentence Transformers (MiniLM) ──▶ Product Embeddings ──▶ FAISS Vector Index ──┐
                                                                                                                         ├──▶ Hybrid Ranking ──▶ Product Recommendations
User Occasion   ──▶ Query Preprocessing (+ optional Grok LLM intent) ───────┬──▶ Query Embedding ──▶ Semantic Similarity ┘
                                                                            └──▶ Catalog vocabulary and TF-IDF search ───┘
```

1. **Catalog & Preprocessing** ([loader](backend/utils/data_loader.py)): Normalizes vendor payloads and `products.json`, filtering drafts, unapproved, deleted, out-of-stock, untitled, and unidentified items (104 eligible products across 20 categories).
2. **Sentence Transformers & Semantic Embeddings** ([embeddings](backend/recommendation/embeddings.py)): Runs the quantized `sentence-transformers/all-MiniLM-L6-v2` model (`model_quint8_avx2.onnx` + `tokenizer.json`) on CPU via ONNX Runtime, applying attention-masked mean pooling and L2 normalization to produce 384-dimensional unit vectors.
3. **FAISS Vector Search** ([semantic search](backend/recommendation/semantic_search.py)): Indexes normalized product embeddings in `faiss.IndexFlatIP` (exact cosine similarity via inner product) and caches the index in `data/indexes/` keyed by a SHA-256 catalog + model revision digest.
4. **LLM Intent Extraction & Preference Parsing** ([client](backend/llm/client.py), [prompts](backend/llm/prompts.py), [preferences](backend/recommendation/preferences.py)): When a valid xAI API key is configured (`GROKAPI` / `XAI_API_KEY`), `POST /api/recommendations` uses Grok to extract structured JSON (`occasion`, `keywords`, `exclude`, `max_price`) while also parsing local budget (`under Rs 1000`, `below 1.5k`) and exclusion (`no flowers`) constraints. If no valid key is present or the API is unavailable, search gracefully degrades to local-only hybrid mode.
5. **Retrieval and ranking.** Grok can suggest product types for an event. Each suggestion searches the live catalog independently. For local queries, multilingual E5 can link a request to a term extracted from current titles. MiniLM verifies the association. After price and exclusion filtering, each of the lexical and dense retrievers nominates up to 24 candidates. An MS MARCO cross-encoder reads each query and candidate together. The final score combines its relevance estimate, catalog TF-IDF, embedding similarity and title evidence. Evidence thresholds allow empty results. The featured shelf alternates representatives from each category. [Ranker](backend/recommendation/engine.py) · [Catalog vocabulary](backend/recommendation/vocabulary.py)

Restart after editing the catalog. The application refits TF-IDF and the title vocabulary, and refreshes its persisted FAISS index when the indexed text changes. The frontend occasion buttons are example searches. New occasions and products use the same ranking pipeline.

## Run locally

Tested with Python 3.11 and Node.js 24 with npm. Start in the folder containing `products.json`.

### 1. Install dependencies and download the local search models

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

### 2. Optional LLM configuration

Set `XAI_API_KEY` or `GROKAPI` in the project-root `.env` to an xAI **inference** key. `XAI_API_KEY` takes precedence. Set `GROK_MODEL` to a chat model available to the account, then restart FastAPI. A Cursor-type key selects local semantic search. [xAI inference quickstart](https://docs.grok.com/developers/quickstart)

```env
GROKAPI=
GROK_MODEL=grok-4.7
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

**Verify Grok through a search.** The storefront sends the search text to the POST endpoint with `use_llm: true`. A validated model response sets `llm_status` to `used`. The results show the suggested terms. `GET /api/status` reports key configuration and which local models loaded. A `ready` key still needs a successful inference request. `cursor_key`, `missing_key`, provider errors and timeouts use local results. POST with `use_llm: false` and all GET searches stay local. The server sends only the search text and the intent prompt to xAI.

The setup command downloads and checksum-verifies approximately 181 MB of CPU model files once. Semantic associations and model scores vary with catalog wording. Broad occasions with little descriptive evidence can yield fewer relevant gifts than a request specifying the recipient’s interests.

## Catalog and images

The [loader](backend/utils/data_loader.py) accepts both the local export (`products.json`) and vendor payloads (`product_id`/`productId`, `vendor_id`/`vendorId`, `vendor_category`, `vendor_category_desc`, `title`, `description`, `files`). It skips drafts, unapproved, deleted, out-of-stock, untitled, and unidentified products, keeping the first eligible record for duplicate IDs.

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
- Search uses [all-MiniLM-L6-v2](https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2), [multilingual E5-small](https://huggingface.co/Xenova/multilingual-e5-small) and the [MS MARCO MiniLM cross-encoder](https://huggingface.co/cross-encoder/ms-marco-MiniLM-L6-v2) through [ONNX Runtime](https://onnxruntime.ai/) and [Hugging Face Tokenizers](https://github.com/huggingface/tokenizers). [Grok Chat Completions](https://docs.grok.com/developers/rest-api-reference/inference/chat-completions) provides optional intent extraction.
- **Testing & Assets**: [pytest](https://docs.pytest.org/), [Playwright](https://playwright.dev/), and [Sharp](https://sharp.pixelplumbing.com/).
- **AI Coding Assistants**: AI coding assistants (OpenAI Codex and Antigravity / Gemini) assisted with UI implementation, hybrid semantic/FAISS/LLM architecture, test coverage, fallback illustration assets, and documentation.

Keep the private assignment PDF and `.env` files out of version control (both are listed in `.gitignore`).

# Giftify

Search a gift catalog by occasion. Try **Office Party**, **Diwali**, **Wedding**, **Birthday** or **Valentine’s Day**. Results appear directly below the search box. Shoppers can open a product, filter by budget or category, sort by price, or save a shortlist in their browser.

[Occasion input](docs/occasion-input.png) · [Ranked results](docs/product-results.png)

![Birthday recommendations in Giftify](docs/product-results.png)

## Run locally

Tested with Python 3.11 and Node.js 24 with npm. Start in the folder containing `products.json`. No API keys, database, or external model downloads are needed.

### Windows PowerShell

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend/requirements.txt
npm --prefix frontend ci
npm --prefix frontend run build
.\.venv\Scripts\python.exe -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

### macOS or Linux

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r backend/requirements.txt
npm --prefix frontend ci
npm --prefix frontend run build
.venv/bin/python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

Open [Giftify](http://127.0.0.1:8000) or [interactive API documentation](http://127.0.0.1:8000/docs). FastAPI serves the built React app from `frontend/dist`. Stop the server with Ctrl+C. For later starts, only the Uvicorn command is needed.

For live development, add `--reload` to the Uvicorn command and run `npm --prefix frontend run dev` in another terminal. Open the URL Vite prints. Vite proxies `/api` to port 8000. Rebuild after frontend changes to update the version served directly by FastAPI.

## API

| Method and URL | Response |
| --- | --- |
| [GET /api/products](http://127.0.0.1:8000/api/products) | Eligible products with the featured selection first |
| [GET /api/recommendations?occasion=Office%20Party&limit=4](http://127.0.0.1:8000/api/recommendations?occasion=Office%20Party&limit=4) | The trimmed occasion, total matching count and ranked products |

The occasion is required and accepts up to 100 characters. The optional limit defaults to 100 and accepts 1–200. Invalid parameters return HTTP 422. A search without matches returns HTTP 200 with an empty products array. Price is the supplied list price, displayed in INR. No discount or tax adjustment is applied.

```sh
curl "http://127.0.0.1:8000/api/recommendations?occasion=Diwali&limit=2"
```

## Catalog and images

The [loader](backend/utils/data_loader.py) accepts both the local export and vendor payloads. It skips drafts, unapproved, deleted, out-of-stock, untitled and unidentified products. The sample contains 110 records and yields 104 eligible products across 20 categories. The first eligible record wins for duplicate IDs.

| Normalized field | Supported input |
| --- | --- |
| id | product_id, productId, id |
| vendor_id | vendor_id, vendorId, shopId |
| category_id | vendor_category, categoryId |
| category | vendor_category_desc, a manually assigned category label for the export, or a vendor category |
| title | title, name |
| description | description, shortDescription |
| images | mainImage and files containing HTTP(S) URLs or objects with url or src |

All supplied image links returned HTTP 404 during setup. [The fallback map](frontend/src/assets/unavailable.json) records the exact unavailable URLs for eligible products. The interface tries other supplied images, then uses a local illustration. The details view labels illustrations. To retry an original URL that has been restored, remove its entry from the map and rebuild. New URLs work without editing the map. See [artwork and prompts](docs/artwork.md).

## How recommendations work

1. At startup, [the engine](backend/recommendation/engine.py) builds one sparse TF-IDF vector per product using words and adjacent word pairs. Each document includes the title twice to give it extra weight, plus category, description and brand.
2. Search normalizes case, punctuation and accents. [Occasion rules](backend/recommendation/occasions.py) map synonyms such as Deepavali to Diwali and expand events into related product terms. Many listings omit the intended occasion. For example, a pen sold as a corporate gift can match an office party.
3. For a recognized occasion the product must mention it or match a related title phrase. For other queries, every meaningful word must appear in the catalog document. This prevents unrelated results when there is no evidence.
4. Ranking adds 3 points for an occasion in the title, 1.15 for a document mention, up to 1 for a related title phrase, 0.6 times cosine similarity and 0.4 for the full query in the title. Each previous selection from the same category reduces the next candidate’s score by 0.16. Ties preserve catalog order.
5. Discover shows 12 editorial picks. All gifts exposes the full eligible catalog. Search returns relevance order by default. The browser applies optional filters and sorting to the current collection.

These weights are heuristics. The catalog has no labeled preferences or purchase history. The local approach is deterministic and inexpensive at this size. It does not infer every new occasion or interpret arbitrary natural-language constraints. Extend the rules for new events, add relevance tests and restart the server after changing the JSON. For a larger catalog, evaluate ranking against human judgments before adopting a more expensive retrieval model.

## Tests

In PowerShell, from the project root, run the following. On macOS and Linux use `.venv/bin/python` for the Python commands.

```powershell
.\.venv\Scripts\python.exe -m pip install -r tests/requirements.txt
.\.venv\Scripts\python.exe -m pytest -q
```

With the built app running and Google Chrome installed, run `npm --prefix frontend test`. For bundled Chromium, run `npx playwright install chromium` inside `frontend` and set `BROWSER_CHANNEL=chromium`. To refresh both screenshots in PowerShell, from the project root run the following.

```powershell
$env:CAPTURE = '1'
npm --prefix frontend test
```

The tests cover eligibility, schema conversion, occasion ranking, empty results, API validation, filters, sorting, saving, failure recovery and responsive layouts.

## Tools and credits

- [React](https://react.dev/), [Vite](https://vite.dev/), [Lucide](https://lucide.dev/) and [Fontsource](https://fontsource.org/) for the interface, icons, DM Sans and Source Serif 4.
- [FastAPI](https://fastapi.tiangolo.com/), [Pydantic](https://docs.pydantic.dev/), [Uvicorn](https://www.uvicorn.org/) and [scikit-learn](https://scikit-learn.org/) for HTTP, validation and search.
- [pytest](https://docs.pytest.org/), [HTTPX2](https://pypi.org/project/httpx2/), [Playwright](https://playwright.dev/), [uv](https://docs.astral.sh/uv/), [Ruff](https://docs.astral.sh/ruff/), [Prettier](https://prettier.io/) and [Sharp](https://sharp.pixelplumbing.com/) for development, testing and asset preparation.
- OpenAI Codex assisted with design, implementation, tests and documentation. OpenAI image generation created the banner and illustrative fallback images. The running application makes no AI service calls.

Keep the private assignment PDF and environment files out of version control. The repository ignores both.

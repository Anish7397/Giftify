import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from backend.config import CATALOG, FRONTEND, enabled
from backend.llm.client import Grok
from backend.recommendation.engine import Recommender
from backend.recommendation.semantic_search import SemanticIndex
from backend.routes import products, recommendations
from backend.utils.data_loader import load_products


@asynccontextmanager
async def lifespan(app: FastAPI):
    catalog = load_products(CATALOG)
    semantic = None
    if enabled("GIFTIFY_SEMANTIC") and catalog:
        try:
            semantic = SemanticIndex(catalog)
        except (ImportError, OSError, RuntimeError, ValueError) as error:
            logging.warning("Semantic search unavailable (%s). Run python -m backend.recommendation.embeddings", type(error).__name__)
    app.state.engine = Recommender(catalog, semantic)
    app.state.grok = Grok.from_env()
    try:
        yield
    finally:
        app.state.grok.close()


app = FastAPI(title="Giftify", version="2.0.0", lifespan=lifespan)
app.include_router(products.router, prefix="/api")
app.include_router(recommendations.router, prefix="/api")

if enabled("GIFTIFY_FRONTEND") and FRONTEND.is_dir():
    app.mount("/", StaticFiles(directory=FRONTEND, html=True), name="storefront")

from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, Request

from backend.recommendation.preferences import Preferences
from backend.schemas import Results, SearchRequest

router = APIRouter()


@router.get("/status")
def status(request: Request) -> dict:
    state = request.app.state
    return {
        "semantic": state.engine.semantic is not None,
        "reranker": state.engine.reranker is not None,
        "catalog_vocabulary": state.engine.vocabulary is not None,
        "products": len(state.engine.products),
        "grok": state.grok.status,
        "model": state.grok.model,
    }


@router.post("/recommendations")
def recommend(request: Request, body: SearchRequest) -> Results:
    """Interpret a shopping request with Grok when enabled, then rank the local catalog."""
    engine = request.app.state.engine
    intent, state = (
        request.app.state.grok.interpret(body.occasion)
        if body.use_llm
        else (None, "off")
    )
    prefs = Preferences.parse(body.occasion, intent)
    matches = engine.rank(prefs)
    return Results(
        occasion=body.occasion,
        total=len(matches),
        products=matches[: body.limit],
        semantic=engine.semantic is not None,
        llm_status=state,
        max_price=prefs.ceiling,
        keywords=prefs.keywords,
        excluded=prefs.excluded,
    )


@router.get("/recommendations")
def recommendations(
    request: Request,
    occasion: Annotated[str, Query(min_length=1, max_length=100)],
    limit: Annotated[int, Query(ge=1, le=200)] = 100,
) -> Results:
    """Local-only search. Use POST to opt into Grok."""
    occasion = occasion.strip()
    if not occasion:
        raise HTTPException(status_code=422, detail="Enter an occasion.")
    return recommend(
        request, SearchRequest(occasion=occasion, limit=limit, use_llm=False)
    )

from fastapi import APIRouter, Request

from backend.schemas import Product

router = APIRouter()


@router.get("/products")
def products(request: Request) -> list[Product]:
    """Browse catalog representatives, interleaved by category."""
    return request.app.state.engine.featured()

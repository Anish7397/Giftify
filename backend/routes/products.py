from fastapi import APIRouter, Request

from backend.schemas import Product

router = APIRouter()


@router.get("/products")
def products(request: Request) -> list[Product]:
    """Return the eligible catalog in a stable order with featured items first."""
    featured = [
        "Tulips",
        "Luxury Chocolates",
        "FLORIA Perfume",
        "Indoor plants & planters",
        "Lavender Candle",
        "Rose gold watch",
        "Couple Mugs",
        "Custom star map",
        "Self-Care Kits",
        "Forever Rose",
        "Teddy bears",
        "Gift Sets & Bundles",
    ]
    order = {name: i for i, name in enumerate(featured)}
    return sorted(
        request.app.state.engine.products, key=lambda p: order.get(p.title, len(order))
    )

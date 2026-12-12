"""Translate vendor payloads and the local export into one public schema."""

import json
from pathlib import Path
from urllib.parse import urlsplit

from backend.schemas import Product

# The export contains opaque IDs only. Labels describe the products in each group.
CATEGORIES = {
    "cmkz54pbm000vns019mokm8dp": "Flowers",
    "cmkz57wza0012ns0162oh4obo": "Chocolates",
    "cmkz592k20018ns012ju457bg": "Watches",
    "cml0g5j3g0002sc01qobq1n72": "Corporate gifts",
    "cml0g6qev0007sc01d1wj96mo": "Clothing",
    "cml0olc910039pw01177zda8g": "Jewellery",
    "cml0qw58i008jpw01p5a85pr7": "Upcycled gifts",
    "cml0r4bxr008opw01aktfdvmx": "Organic wellness",
    "cml0r659g008tpw018zqjkdkb": "Sustainable living",
    "cml0tctfc002xo201hpycr57n": "Musical toys",
    "cml0u5vji0032o201xpg166lu": "Soft toys",
    "cml0u88h80038o201hhcw0q2k": "Arts & crafts",
    "cml0uasxm003eo201thwvbg5l": "Fragrance & bath",
    "cml0ue769003no201f7vi986z": "Gift cards",
    "cml0ug1d6003to201xuwjkmcn": "Gift accessories",
    "cml1xsl8p000ald01fjlwo2lo": "Romantic gifts",
    "cml1xxy3k000gld01lmldeic1": "Personalised gifts",
    "cml1y3ir8000hma01zboy5gts": "Couples",
    "cml256swj00elma01jdp2zgfb": "Festive hampers",
    "cml258vol00eqma01a56hvc3y": "Special occasions",
}
TEST_SHOPS = {"cmlhmss4f0001rr01d43r1fuo"}

def identifier(row: dict, *keys: str) -> str:
    for key in keys:
        value = row.get(key)
        if value is not None and str(value).strip():
            return str(value).strip()
    return ""


def images(row: dict) -> tuple[str, ...]:
    urls = []
    for file in [row.get("mainImage"), *(row.get("files") or [])]:
        url = file.get("url") or file.get("src") if isinstance(file, dict) else file
        if not isinstance(url, str):
            continue
        try:
            parsed = urlsplit(url)
        except ValueError:
            continue
        if parsed.scheme in {"http", "https"} and parsed.hostname and url not in urls:
            urls.append(url)
    return tuple(urls)


def normalize(row: dict) -> Product | None:
    key = identifier(row, "product_id", "productId", "id")
    title = identifier(row, "title", "name")
    if (
        not key
        or not title
        or row.get("deletedAt")
        or row.get("isApproved") is False
        or row.get("status", "ACTIVE") != "ACTIVE"
        or float(row.get("stock", 1) or 0) <= 0
        or identifier(row, "vendor_id", "vendorId", "shopId") in TEST_SHOPS
    ):
        return None

    category = identifier(row, "vendor_category", "categoryId")
    label = (
        row.get("vendor_category_desc")
        or CATEGORIES.get(category)
        or row.get("vendor_category")
        or "Gifts"
    )
    return Product(
        id=key,
        vendor_id=identifier(row, "vendor_id", "vendorId", "shopId"),
        category_id=category,
        category=str(label),
        title=" ".join(title.split()),
        description=identifier(row, "description", "shortDescription"),
        short_description=identifier(row, "shortDescription"),
        brand=identifier(row, "brand"),
        price=row.get("price") if row.get("price") != "" else None,
        images=images(row),
    )


def load_products(path: Path) -> list[Product]:
    with path.open(encoding="utf-8-sig") as source:
        rows = json.load(source)
    unique = {}
    for row in rows:
        if product := normalize(row):
            unique.setdefault(product.id, product)
    return list(unique.values())

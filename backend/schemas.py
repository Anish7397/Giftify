from pydantic import BaseModel, ConfigDict, Field


class Product(BaseModel):
    model_config = ConfigDict(frozen=True)

    id: str
    vendor_id: str
    category_id: str
    category: str
    title: str
    description: str
    short_description: str = ""
    brand: str
    price: float | None = Field(default=None, ge=0, allow_inf_nan=False)
    images: tuple[str, ...]


class SearchRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    occasion: str = Field(min_length=1, max_length=300)
    limit: int = Field(default=100, ge=1, le=200)
    use_llm: bool = True


class Results(BaseModel):
    occasion: str
    total: int
    products: list[Product]
    semantic: bool
    llm_status: str
    max_price: float | None
    keywords: tuple[str, ...]
    excluded: tuple[str, ...]

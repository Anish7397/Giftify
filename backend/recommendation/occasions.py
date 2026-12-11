"""Query expansion for occasions that sellers rarely name directly."""

import re
import unicodedata


def clean(text: str) -> str:
    text = unicodedata.normalize("NFKD", text.casefold())
    text = "".join(char for char in text if not unicodedata.combining(char))
    return " ".join(re.findall(r"[^\W_]+", text.replace("’", "").replace("'", "")))


# Aliases are matched as whole phrases. Earlier suggestions are stronger title signals.
RULES = {
    "birthday|birthdays|bday|b day": "luxury chocolates|teddy bears|floria perfume|tulips|gift sets|watch|star map|digital gift cards|craft kits|candle",
    "wedding|weddings|marriage|bridal shower|shaadi": "couple mugs|couple perfumes|star map|silver stone bracelet|necklace|housewarming gifts|luxury chocolates|tulips",
    "anniversary|anniversaries": "custom star map|couple perfumes|forever rose|couple mugs|touch bracelets|luxury chocolates|open when letters|tulips",
    "valentines day|valentine s day|valentines|valentine|romantic|date night": "forever rose|luxury chocolates|couple perfumes|open when letters|touch bracelets|couple mugs|teddy bears|personalized story book|tulips",
    "diwali|deepavali|dipavali": "diwali|plant based candles|luxury chocolates|marigold|cherry blossom candle|gift sets|indoor plants",
    "holi": "holi|snacks box|white chocolates|seasonal gift cards|luxury chocolates",
    "christmas|xmas|secret santa": "christmas|lavender candle|luxury chocolates|snacks box|seasonal gift cards|keychain plushies|teddy bears",
    "office party|office|work party|corporate|coworker|colleague|team party": "executive pens|digital gift cards|snacks box|indoor plants|notebooks|luxury chocolates|fountain pens|rollerball pens|self care kits",
    "housewarming|house warming|new home|griha pravesh": "housewarming|indoor plants|lavender candle|natural fiber|couple mugs|bamboo|plant based candles",
    "engagement|proposal": "engagement|forever rose|custom star map|couple perfumes|drop pearl|luxury chocolates",
    "baby shower|newborn|new baby|first birthday": "baby shower|soft toys|teddy bears|personalized story book|gift cards",
    "mothers day|mother s day|mom|mum|mother": "self care kits|tulips|rose gold watch|floria perfume|herbal teas|drop pearl|lavender candle",
    "fathers day|father s day|dad|father": "black watch|executive pens|woode perfume|health fitness|herbal teas|metal pens",
    "graduation|new job|promotion|retirement|farewell": "fountain pens|vintage watch|notebooks|gift cards|indoor plants|luxury chocolates|tulips",
    "thank you|thanks|appreciation|teachers day": "tulips|luxury chocolates|indoor plants|fountain pens|lavender candle|gift cards",
    "get well|wellness|self care": "self care kits|herbal teas|lavender candle|mental wellness|organic bath|tulips",
    "rakhi|raksha bandhan|eid|new year|festival": "luxury chocolates|snacks box|gift sets|seasonal gift cards|silver stone bracelet|watch",
    "kid|kids|child|children": "arts craft kits|teddy bears|painting coloring|toy guitars|xylophones|diy slime|soft toys",
}


SYNONYMS = {
    "deepavali": "diwali",
    "dipavali": "diwali",
    "xmas": "christmas",
    "bday": "birthday",
    "b day": "birthday",
    "birthdays": "birthday",
    "house warming": "housewarming",
    "new home": "housewarming",
    "griha pravesh": "housewarming",
    "marriage": "wedding",
    "shaadi": "wedding",
    "promoted": "promotion",
    "graduated": "graduation",
    "moved in": "housewarming",
}
RECIPIENTS = {"kid", "kids", "child", "children"}


def contains(text: str, phrase: str) -> bool:
    return f" {phrase} " in f" {text} "


def expand(query: str) -> tuple[list[str], list[str]]:
    for source in ("promoted", "graduated", "moved in"):
        if contains(query, source):
            query = query.replace(source, SYNONYMS[source])
    matches = []
    for aliases, terms in RULES.items():
        match = next((a for a in aliases.split("|") if contains(query, a)), None)
        if match:
            matches.append((SYNONYMS.get(match, match), terms.split("|")))
    # Specific events such as a wedding anniversary take precedence over a wedding.
    if any(alias in {"anniversary", "anniversaries"} for alias, _ in matches):
        matches = [(a, t) for a, t in matches if a not in {"wedding", "marriage"}]
    if any(alias in RECIPIENTS or alias == "first birthday" for alias, _ in matches):
        matches = [(a, t) for a, t in matches if a != "birthday"]
    # A recipient alone is weak evidence. Use the associated suggestions for retrieval.
    events = [alias for alias, _ in matches if alias not in RECIPIENTS]
    return events, [term for _, terms in matches for term in terms]

import hashlib
import json
import os
import time
from flask import Flask, jsonify, request
from google import genai
from google.genai import types

app = Flask(__name__)

GEMINI_MODEL = os.environ.get("GEMINI_MODEL", "gemini-3.5-flash-lite")
CACHE_TTL_SECONDS = int(os.environ.get("PRICESNAP_CACHE_TTL", "21600"))  # 6h
_CACHE: dict[str, tuple[float, dict]] = {}

CATEGORY_CONFIG = {
    "general": {
        "label": "General",
        "hint": "Identify the exact item, edition/model, and typical AUD price range.",
        "stores": [
            ("Google Shopping AU", "https://www.google.com/search?tbm=shop&q={q}"),
            ("eBay AU", "https://www.ebay.com.au/sch/i.html?_nkw={q}"),
            ("Amazon AU", "https://www.amazon.com.au/s?k={q}"),
        ],
    },
    "gunpla": {
        "label": "Gunpla & Kits",
        "hint": "Identify grade (EG/HG/RG/MG/PG), scale, kit name, and Australian hobby shop pricing.",
        "stores": [
            ("Hobbyco", "https://www.hobbyco.com.au/search?q={q}"),
            ("Frontline Hobbies", "https://www.frontlinehobbies.com.au/catalogsearch/result/?q={q}"),
            ("Mecha Express", "https://mechaexpress.com/search?q={q}"),
        ],
    },
    "electronics": {
        "label": "DIY Electronics",
        "hint": "Identify part number, MCU/sensor/module specs, pack qty, and AU maker pricing.",
        "stores": [
            ("Core Electronics", "https://core-electronics.com.au/catalogsearch/result/?q={q}"),
            ("Jaycar", "https://www.jaycar.com.au/search?q={q}"),
            ("Altronics", "https://www.altronics.com.au/search/?q={q}"),
        ],
    },
    "tech": {
        "label": "Tech & Phones",
        "hint": "Identify exact model, storage/RAM tier, and unlocked AU retail vs refurb pricing.",
        "stores": [
            ("JB Hi-Fi", "https://www.jbhifi.com.au/search?query={q}"),
            ("Officeworks", "https://www.officeworks.com.au/shop/officedoods/search?q={q}"),
            ("Amazon AU", "https://www.amazon.com.au/s?k={q}"),
        ],
    },
}

def build_store_links(query: str, category: str, custom_niche: str = "") -> list[dict]:
    from urllib.parse import quote_plus
    term = f"{query} {custom_niche}".strip() if custom_niche else query
    q = quote_plus(term)
    cfg = CATEGORY_CONFIG.get(category, CATEGORY_CONFIG["general"])
    return [{"store": name, "url": tpl.format(q=q)} for name, tpl in cfg["stores"]]

def make_cache_key(category: str, custom_niche: str, text_query: str, image_b64: str, currency: str) -> str:
    img_hash = hashlib.sha256(image_b64.encode("utf-8")).hexdigest()[:16] if image_b64 else "noimg"
    raw = f"{category}|{custom_niche.lower().strip()}|{text_query.lower().strip()}|{currency}|{img_hash}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()

def get_client() -> genai.Client:
    return genai.Client(api_key=os.environ["GEMINI_API_KEY"])

@app.post("/api/analyze")
def analyze():
    data = request.get_json(silent=True) or {}
    category = (data.get("category") or "general").strip().lower()
    custom_niche = (data.get("custom_niche") or "").strip()[:60]
    text_query = (data.get("query") or "").strip()[:160]
    image_b64 = (data.get("image_base64") or "").strip()
    currency = (data.get("currency") or "AUD").strip().upper()
    enable_search = bool(data.get("enable_search", False))  # OFF by default

    if not text_query and not image_b64:
        return jsonify({"error": "Snap a photo or type an item name first."}), 400

    cache_key = make_cache_key(category, custom_niche, text_query, image_b64, currency)
    cached = _CACHE.get(cache_key)
    if cached and (time.time() - cached[0]) < CACHE_TTL_SECONDS:
        payload = dict(cached[1])
        payload["cached"] = True
        return jsonify(payload)

    fallback_query = text_query or f"{category} item"
    store_links = build_store_links(fallback_query, category, custom_niche)

    cfg = CATEGORY_CONFIG.get(category, CATEGORY_CONFIG["general"])
    niche_line = f"Custom niche context: {custom_niche}." if custom_niche else ""
    prompt = (
        f"You are PriceSnap. {cfg['hint']} {niche_line}\n"
        f"Target currency: {currency}. User query: {text_query or '(see attached photo)'}.\n"
        "Return strict JSON with keys: item_name, confidence, estimated_low, estimated_high, notes."
    )

    contents: list = [prompt]
    if image_b64:
        clean_b64 = image_b64.split(",", 1)[-1]
        import base64
        contents.append(types.Part.from_bytes(data=base64.b64decode(clean_b64), mime_type="image/jpeg"))

    tools = [types.Tool(google_search=types.GoogleSearch())] if enable_search else None
    config = types.GenerateContentConfig(
        response_mime_type="application/json",
        tools=tools,
        temperature=0.2,
    )

    try:
        resp = get_client().models.generate_content(
            model=GEMINI_MODEL,
            contents=contents,
            config=config,
        )
        parsed = json.loads(resp.text or "{}")
    except Exception as exc:
        msg = str(exc)
        is_quota = "429" in msg or "RESOURCE_EXHAUSTED" in msg
        return jsonify({
            "quota_limited": is_quota,
            "cached": False,
            "category": category,
            "custom_niche": custom_niche,
            "item_name": text_query or "Photo scan (quota paused)",
            "confidence": "Fallback",
            "notes": "AI quota hit; use the direct store links below or try again after reset.",
            "store_links": store_links,
        }), 200 if is_quota else 502

    result = {
        "quota_limited": False,
        "cached": False,
        "category": category,
        "custom_niche": custom_niche,
        "item_name": parsed.get("item_name") or fallback_query,
        "confidence": parsed.get("confidence") or "Medium",
        "estimated_low": parsed.get("estimated_low"),
        "estimated_high": parsed.get("estimated_high"),
        "notes": parsed.get("notes") or "",
        "store_links": store_links,
    }
    _CACHE[cache_key] = (time.time(), result)
    return jsonify(result)

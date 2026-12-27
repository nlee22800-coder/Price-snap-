import base64
from functools import lru_cache
import hashlib
import json
import math
import os
import re
import time
from urllib.parse import quote_plus
from flask import Flask, jsonify, render_template_string, request
from google import genai
from google.genai import types

app = Flask(__name__)

GEMINI_MODEL = os.environ.get("GEMINI_MODEL", "gemini-3.5-flash-lite")
CACHE_TTL_SECONDS = int(os.environ.get("PRICESNAP_CACHE_TTL", "21600"))
_CACHE: dict[str, tuple[float, dict]] = {}

STORE_HUBS = {
    "pharmacy": [
        ("Chemist Warehouse (AU)", -33.873, 151.207, "https://www.chemistwarehouse.com.au/search?searchtext={q}"),
        ("Priceline Pharmacy (AU)", -33.871, 151.206, "https://www.priceline.com.au/search?q={q}"),
        ("Coles Supermarket (AU)", None, None, "https://www.coles.com.au/search?q={q}"),
        ("Woolworths (AU)", None, None, "https://www.woolworths.com.au/shop/search/products?searchTerm={q}"),
    ],
    "gunpla": [
        ("Hobbyco (AU)", -33.873, 151.207, "https://www.hobbyco.com.au/search?q={q}"),
        ("Frontline Hobbies (AU)", None, None, "https://www.frontlinehobbies.com.au/catalogsearch/result/?q={q}"),
        ("Mecha Express (AU)", None, None, "https://mechaexpress.com/search?q={q}"),
        ("Amazon AU (Online)", None, None, "https://www.amazon.com.au/s?k={q}"),
    ],
    "electronics": [
        ("Jaycar (AU)", -33.874, 151.208, "https://www.jaycar.com.au/search?q={q}"),
        ("Core Electronics (AU)", None, None, "https://core-electronics.com.au/catalogsearch/result/?q={q}"),
        ("Altronics (AU)", None, None, "https://www.altronics.com.au/search/?q={q}"),
        ("eBay AU (Online)", None, None, "https://www.ebay.com.au/sch/i.html?_nkw={q}"),
    ],
    "tech": [
        ("JB Hi-Fi (AU)", -33.872, 151.206, "https://www.jbhifi.com.au/search?query={q}"),
        ("Officeworks (AU)", -33.876, 151.205, "https://www.officeworks.com.au/shop/officeworks/search?q={q}"),
        ("Amazon AU (Online)", None, None, "https://www.amazon.com.au/s?k={q}"),
        ("eBay AU (Refurb/Used)", None, None, "https://www.ebay.com.au/sch/i.html?_nkw={q}"),
    ],
    "general": [
        ("Google Shopping AU", None, None, "https://www.google.com/search?tbm=shop&q={q}"),
        ("Amazon AU (Online)", None, None, "https://www.amazon.com.au/s?k={q}"),
        ("eBay AU (Online)", None, None, "https://www.ebay.com.au/sch/i.html?_nkw={q}"),
        ("Kmart AU Search", None, None, "https://www.kmart.com.au/search/?text={q}"),
    ],
}

ROUGH_BANDS = {
    "pharmacy": (8.0, "Typical chemist/grocery unit price."),
    "gunpla": (45.0, "Typical retail kit price before shipping."),
    "electronics": (15.0, "Typical single-unit module/board price."),
    "tech": (95.0, "Typical baseline retail price."),
    "general": (12.0, "Quick ballpark; run AI Estimate for a closer read."),
}

PHARMACY_RE = re.compile(r"\b(balm|paw\s*paw|lip|cream|lotion|sunscreen|pharmacy|vitamin|shampoo|soap|skincare|ozanic|lucas)\b", re.I)
GUNPLA_RE = re.compile(r"\b(gundam|gunpla|bandai|hg|rg|mg|pg|model\s*kit|zaku|nippers)\b", re.I)
ELEC_RE = re.compile(r"\b(esp32|esp8266|arduino|resistor|led|breadboard|sensor|buzzer|pcb|multimeter|solder)\b", re.I)
TECH_RE = re.compile(r"\b(iphone|ipad|macbook|laptop|headphones|earbuds|monitor|ssd|keyboard|mouse|console|switch)\b", re.I)


def detect_hub(text: str, category: str) -> str:
    cat = (category or "general").strip().lower()
    if cat in ("gunpla", "electronics", "tech", "pharmacy"):
        return cat
    if PHARMACY_RE.search(text):
        return "pharmacy"
    if GUNPLA_RE.search(text):
        return "gunpla"
    if ELEC_RE.search(text):
        return "electronics"
    if TECH_RE.search(text):
        return "tech"
    return "general"


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return round(2 * r * math.asin(math.sqrt(a)), 1)


def build_nearby_stores(
    query: str,
    category: str,
    custom_niche: str,
    lat: float | None,
    lng: float | None,
) -> tuple[str, list[dict]]:
    term = f"{query} {custom_niche}".strip() if custom_niche else query
    hub_key = detect_hub(term, category)
    q = quote_plus(term)
    hubs = STORE_HUBS.get(hub_key, STORE_HUBS["general"])
    has_coords = lat is not None and lng is not None
    rows = []
    for name, slat, slng, tpl in hubs:
        if has_coords and slat is not None and slng is not None:
            dist = haversine_km(lat, lng, slat, slng)
            maps_url = f"https://www.google.com/maps/search/?api=1&query={quote_plus(name)}"
        else:
            dist = None
            maps_url = None
        rows.append({
            "store": name,
            "distance_km": dist,
            "url": tpl.format(q=q),
            "maps_url": maps_url,
        })
    rows.sort(key=lambda x: (x["distance_km"] is None, x["distance_km"] or 999999))
    return hub_key, rows


def _clean_exact_price(val, currency: str, fallback_num: float | None = None) -> str:
    if isinstance(val, (int, float)) and not isinstance(val, bool):
        num = float(val)
        return f"{currency} ${int(num) if num.is_integer() else round(num, 2)}"
    if isinstance(val, str):
        m = re.search(r"(\d+(?:\.\d+)?)", val.replace(",", ""))
        if m:
            num = float(m.group(1))
            return f"{currency} ${int(num) if num.is_integer() else round(num, 2)}"
    if fallback_num is not None:
        return f"{currency} ${int(fallback_num) if float(fallback_num).is_integer() else round(float(fallback_num), 2)}"
    return f"{currency} $0"


def build_cheaper_alt(item_name: str, hub_key: str, currency: str, parsed: dict | None = None) -> dict:
    parsed = parsed or {}
    alt_name = (parsed.get("cheaper_alternative_name") or "").strip()
    alt_price_raw = parsed.get("cheaper_alternative_price")
    defaults = {
        "pharmacy": ("Generic / Store-brand equivalent", 5.0),
        "gunpla": ("Entry / HG kit bundle", 29.0),
        "electronics": ("Generic breakout pack", 9.0),
        "tech": ("Refurbished previous-gen model", 75.0),
        "general": ("Generic value version", 7.0),
    }
    def_name, def_price = defaults.get(hub_key, defaults["general"])
    if not alt_name:
        alt_name = def_name
    price_str = _clean_exact_price(alt_price_raw, currency, def_price)
    q = quote_plus(f"{alt_name} {currency}")
    return {
        "name": alt_name,
        "price": price_str,
        "url": f"https://www.google.com/search?tbm=shop&q={q}",
    }


@lru_cache(maxsize=1)
def get_client() -> genai.Client:
    api_key = os.environ.get("GEMINI_API_KEY")
    return genai.Client(api_key=api_key) if api_key else genai.Client()


def _parse_optional_coord(val) -> float | None:
    if val is None or val == "":
        return None
    try:
        return float(val)
    except (TypeError, ValueError):
        return None


@app.post("/api/lookup")
def lookup():
    data = request.get_json(silent=True) or {}
    category = (data.get("category") or "general").strip().lower()
    custom_niche = (data.get("custom_niche") or "").strip()[:60]
    text_query = (data.get("query") or "").strip()[:160]
    has_photo = bool(data.get("has_photo"))
    currency = (data.get("currency") or "AUD").strip().upper()
    lat = _parse_optional_coord(data.get("lat"))
    lng = _parse_optional_coord(data.get("lng"))

    if not text_query and not has_photo:
        return jsonify({"error": "Type an item name or snap a photo first."}), 400

    label = text_query or "Photo item (tap AI Estimate to ID)"
    cache_key = hashlib.sha256(
        f"core|{category}|{custom_niche.lower()}|{label.lower()}|{currency}".encode()
    ).hexdigest()
    cached = _CACHE.get(cache_key)
    hub_key, stores = build_nearby_stores(label, category, custom_niche, lat, lng)
    item_name = (cached[1].get("item_name") if cached else label)
    band_price, band_note = ROUGH_BANDS.get(hub_key, ROUGH_BANDS["general"])

    exact_price = (
        cached[1].get("exact_price")
        if cached and cached[1].get("exact_price")
        else _clean_exact_price(band_price, currency)
    )

    return jsonify({
        "mode": "core",
        "currency": currency,
        "hub": hub_key,
        "cached": bool(cached and (time.time() - cached[0]) < CACHE_TTL_SECONDS),
        "category": category,
        "custom_niche": custom_niche,
        "item_name": item_name,
        "confidence": "Quick Check",
        "deal_tag": cached[1].get("deal_tag") if cached else "Rough Price",
        "exact_price": exact_price,
        "summary_paragraph": (
            cached[1].get("summary_paragraph")
            if cached and cached[1].get("summary_paragraph")
            else f"{band_note} Routed to {hub_key} stores."
        ),
        "specs_fit": (
            cached[1].get("specs_fit")
            if cached and cached[1].get("specs_fit")
            else "Used for everyday retail comparison; confirm model/size before buying."
        ),
        "reliability": cached[1].get("reliability") if cached else "Check buyer reviews",
        "stock_note": cached[1].get("stock_note") if cached else "Verify stock via links",
        "cheaper_alternative": build_cheaper_alt(item_name, hub_key, currency, cached[1] if cached else None),
        "nearby_stores": stores,
    })


@app.post("/api/analyze")
def analyze():
    data = request.get_json(silent=True) or {}
    category = (data.get("category") or "general").strip().lower()
    custom_niche = (data.get("custom_niche") or "").strip()[:60]
    text_query = (data.get("query") or "").strip()[:160]
    image_b64 = (data.get("image_base64") or "").strip()
    currency = (data.get("currency") or "AUD").strip().upper()
    enable_search = bool(data.get("enable_search", False))
    lat = _parse_optional_coord(data.get("lat"))
    lng = _parse_optional_coord(data.get("lng"))

    if not text_query and not image_b64:
        return jsonify({"error": "Snap a photo or type an item first."}), 400

    img_hash = hashlib.sha256(image_b64.encode("utf-8")).hexdigest()[:16] if image_b64 else "noimg"
    cache_key = hashlib.sha256(
        f"{category}|{custom_niche.lower()}|{text_query.lower()}|{currency}|{img_hash}".encode()
    ).hexdigest()

    cached = _CACHE.get(cache_key)
    if cached and (time.time() - cached[0]) < CACHE_TTL_SECONDS:
        payload = dict(cached[1])
        payload["cached"] = True
        hub_key, stores = build_nearby_stores(
            payload.get("item_name") or text_query or category, category, custom_niche, lat, lng
        )
        payload["hub"] = hub_key
        payload["nearby_stores"] = stores
        payload["cheaper_alternative"] = build_cheaper_alt(
            payload.get("item_name") or text_query, hub_key, currency, payload
        )
        return jsonify(payload)

    fallback_q = text_query or f"{category} item"
    hub_key, nearby = build_nearby_stores(fallback_q, category, custom_niche, lat, lng)
    band_price, _ = ROUGH_BANDS.get(hub_key, ROUGH_BANDS["general"])

    prompt = (
        f"PriceSnap concise check ({currency}, hub={hub_key}, niche={custom_niche or 'none'}). "
        f"Item: {text_query or 'photo'}. Return strict JSON with: "
        "item_name, confidence, deal_tag (Great Value|Fair Price|Pricey), "
        "exact_price (single number), summary_paragraph (2 short sentences), "
        "specs_fit (1 sentence: materials/what it's used for & fit), "
        "reliability (short), stock_note (short), "
        "cheaper_alternative_name, cheaper_alternative_price (single number)."
    )
    contents: list = [prompt]
    if image_b64:
        clean = image_b64.split(",", 1)[-1]
        contents.append(types.Part.from_bytes(data=base64.b64decode(clean), mime_type="image/jpeg"))

    config = types.GenerateContentConfig(
        response_mime_type="application/json",
        tools=[types.Tool(google_search=types.GoogleSearch())] if enable_search else None,
        max_output_tokens=360,
    )

    try:
        resp = get_client().models.generate_content(model=GEMINI_MODEL, contents=contents, config=config)
        parsed = json.loads(resp.text or "{}")
    except Exception as exc:
        msg = str(exc)
        is_quota = "429" in msg or "RESOURCE_EXHAUSTED" in msg
        return jsonify({
            "quota_limited": is_quota,
            "cached": False,
            "currency": currency,
            "hub": hub_key,
            "item_name": text_query or "Photo scan (AI paused)",
            "confidence": "Fallback",
            "deal_tag": "Rough Price",
            "exact_price": _clean_exact_price(band_price, currency),
            "summary_paragraph": "AI quota hit; using quick store routing instead.",
            "specs_fit": "Check product label for material and fit.",
            "reliability": "Check buyer reviews",
            "stock_note": "Verify via store links",
            "cheaper_alternative": build_cheaper_alt(fallback_q, hub_key, currency),
            "nearby_stores": nearby,
        }), 200 if is_quota else 502

    item_name = parsed.get("item_name") or fallback_q
    exact_price = _clean_exact_price(parsed.get("exact_price"), currency, band_price)
    result = {
        "quota_limited": False,
        "cached": False,
        "currency": currency,
        "hub": hub_key,
        "category": category,
        "custom_niche": custom_niche,
        "item_name": item_name,
        "confidence": parsed.get("confidence") or "AI Estimate",
        "deal_tag": parsed.get("deal_tag") or "Fair Price",
        "exact_price": exact_price,
        "summary_paragraph": parsed.get("summary_paragraph") or "",
        "specs_fit": parsed.get("specs_fit") or "Standard build and fit.",
        "reliability": parsed.get("reliability") or "Standard",
        "stock_note": parsed.get("stock_note") or "Check local stock",
        "cheaper_alternative_name": parsed.get("cheaper_alternative_name") or "",
        "cheaper_alternative_price": parsed.get("cheaper_alternative_price") or "",
        "cheaper_alternative": build_cheaper_alt(item_name, hub_key, currency, parsed),
        "nearby_stores": nearby,
    }
    _CACHE[cache_key] = (time.time(), result)
    return jsonify(result)


HTML_PAGE = """<!doctype html>
<html lang="en">
<head>
  <meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">
  <title>PriceSnap</title>
  <style>
    :root {
      --bg: #070a10;
      --card: #0f1522;
      --surface: #151d2e;
      --border: #24314a;
      --accent: #38bdf8;
      --accent-2: #818cf8;
      --accent-ink: #04121f;
      --text: #f3f7ff;
      --muted: #9cb0ce;
      --radius: 16px;
      --pad: 16px;
    }
    body[data-theme="daylight"] {
      --bg: #edf2f8; --card: #ffffff; --surface: #f4f7fc;
      --border: #d5dfec; --text: #0f172a; --muted: #5a6980;
    }
    body[data-theme="amber"] {
      --bg: #120e0a; --card: #1b1510; --surface: #251d16;
      --border: #3c2f23; --text: #fbf6ef; --muted: #c2b19b;
    }
    body[data-theme="mint"] {
      --bg: #091412; --card: #10201d; --surface: #162b27;
      --border: #254640; --text: #ebfdf8; --muted: #94c4b8;
    }
    body.compact { --pad: 12px; }
    * { box-sizing: border-box; min-width: 0; }
    html, body { height: 100%; margin: 0; }
    body {
      min-height: 100dvh;
      font-family: -apple-system, BlinkMacSystemFont, "SF Pro Display", "Inter", system-ui, sans-serif;
      background: var(--bg);
      color: var(--text);
      padding: 12px 14px;
      display: flex;
      flex-direction: column;
      font-size: 15px;
    }
    :fullscreen body, :-webkit-full-screen body { width: 100vw; height: 100dvh; padding: 12px 16px; }

    .wrap { width: 100%; flex: 1; display: flex; flex-direction: column; gap: 10px; margin: 0 auto; }
    body[data-layout="phone"] .wrap { max-width: 540px; }
    body[data-layout="laptop"] .wrap { max-width: 100%; }

    .header { display: flex; justify-content: space-between; align-items: center; gap: 10px; flex-wrap: wrap; }
    .brand { display: flex; align-items: center; gap: 10px; }
    .logo {
      width: 34px; height: 34px; border-radius: 10px;
      background: linear-gradient(135deg, var(--accent), var(--accent-2));
      color: var(--accent-ink); display: grid; place-items: center; font-weight: 900; font-size: 17px;
    }
    .title { margin: 0; font-size: 21px; font-weight: 850; letter-spacing: -0.03em; }
    .controls-row { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
    .seg { display: inline-flex; background: var(--card); border: 1px solid var(--border); border-radius: 999px; padding: 3px; gap: 2px; }
    .seg button { background: transparent; border: none; color: var(--muted); padding: 6px 11px; border-radius: 999px; font-size: 12.5px; font-weight: 700; }
    .seg button.active { background: var(--surface); color: var(--text); }

    .main-grid { display: grid; grid-template-columns: 1fr; gap: 12px; flex: 1; min-height: 0; }
    body[data-layout="laptop"] .main-grid { grid-template-columns: minmax(0, 1fr) minmax(0, 1.15fr); align-items: stretch; }

    .box, .card {
      background: var(--card); border: 1px solid var(--border);
      border-radius: var(--radius); padding: var(--pad);
      display: flex; flex-direction: column; gap: 10px; overflow: hidden;
    }

    .stage {
      position: relative; width: 100%; flex: 1; min-height: 220px;
      border: 2px dashed color-mix(in srgb, var(--accent) 60%, var(--border));
      border-radius: calc(var(--radius) - 4px); background: var(--surface);
      overflow: hidden; display: flex; flex-direction: column; align-items: center; justify-content: center;
      text-align: center; padding: 16px; cursor: pointer;
    }
    .stage:fullscreen, .stage:-webkit-full-screen {
      width: 100vw; height: 100vh; border-radius: 0; border: none; background: #000;
    }
    body[data-layout="phone"] .stage { min-height: 190px; max-height: 250px; }
    .stage.drag { border-color: var(--accent); }
    .stage.live { cursor: default; padding: 0; border-style: solid; border-color: var(--accent); }
    .stage video, .stage img.stage-photo { position: absolute; inset: 0; width: 100%; height: 100%; object-fit: cover; display: none; }
    .stage.live video { display: block; }
    .stage.has-photo img.stage-photo { display: block; }
    .stage-overlay { position: relative; z-index: 2; display: flex; flex-direction: column; align-items: center; gap: 4px; }
    .stage.live .stage-placeholder { display: none; }
    .stage.has-photo .stage-placeholder { background: rgba(7, 10, 16, 0.72); padding: 10px 14px; border-radius: 12px; backdrop-filter: blur(6px); }
    .cam-controls { display: none; position: absolute; left: 12px; right: 12px; bottom: 12px; z-index: 3; justify-content: center; gap: 8px; flex-wrap: wrap; }
    .stage.live .cam-controls { display: flex; }
    .drop-title { font-size: 18px; font-weight: 800; }
    .drop-sub { font-size: 13.5px; color: var(--muted); }

    input[type="text"], input[type="color"], select, button {
      font-family: inherit; font-size: 13.5px; border-radius: calc(var(--radius) - 6px);
      border: 1px solid var(--border); background: var(--surface); color: var(--text); padding: 9px 12px; outline: none;
    }
    input[type="text"]:focus, select:focus { border-color: var(--accent); }
    .item-input { width: 100%; }
    .row-3 { display: grid; grid-template-columns: repeat(3, 1fr); gap: 8px; }
    button { cursor: pointer; font-weight: 700; }
    button:hover { border-color: var(--accent); }
    button.active-btn { border-color: var(--accent); background: color-mix(in srgb, var(--accent) 18%, var(--surface)); }
    .btn-cam { background: color-mix(in srgb, var(--accent) 18%, var(--surface)); border-color: color-mix(in srgb, var(--accent) 55%, var(--border)); }
    .cta {
      width: 100%; padding: 11px 15px; font-size: 15.5px; font-weight: 850; border: none;
      border-radius: calc(var(--radius) - 5px);
      background: linear-gradient(135deg, var(--accent), var(--accent-2)); color: var(--accent-ink);
    }
    .cam-controls .cta { width: auto; padding: 8px 15px; font-size: 13.5px; }

    .res-head { display: flex; justify-content: space-between; align-items: baseline; gap: 8px; flex-wrap: wrap; }
    .res-title { font-size: 20px; font-weight: 850; }
    .status { font-size: 13px; color: var(--muted); }
    .price-row { display: flex; align-items: center; gap: 10px; flex-wrap: wrap; }
    .price-hero { font-size: 30px; font-weight: 850; color: var(--accent); letter-spacing: -0.02em; }
    .deal-pill {
      font-size: 12.5px; font-weight: 800; padding: 4px 10px; border-radius: 999px;
      background: color-mix(in srgb, var(--accent) 18%, var(--surface));
      border: 1px solid color-mix(in srgb, var(--accent) 55%, var(--border));
    }
    .para { font-size: 15px; line-height: 1.55; margin: 0; color: var(--text); }
    .spec-box {
      background: var(--surface); border: 1px solid var(--border);
      border-radius: 12px; padding: 10px 12px; font-size: 13.5px; line-height: 1.45;
    }
    .chips-info { display: grid; grid-template-columns: repeat(2, 1fr); gap: 8px; }
    .info-box { background: var(--surface); border: 1px solid var(--border); border-radius: 12px; padding: 10px 12px; font-size: 13px; line-height: 1.45; }
    .alt-box {
      background: color-mix(in srgb, var(--accent) 10%, var(--surface));
      border: 1px solid color-mix(in srgb, var(--accent) 45%, var(--border));
      border-radius: 12px; padding: 10px 12px;
      display: flex; justify-content: space-between; align-items: center; gap: 10px; flex-wrap: wrap;
      font-size: 14px;
    }

    .store-list { list-style: none; padding: 0; margin: 0; display: grid; grid-template-columns: repeat(2, 1fr); gap: 7px; }
    .store-item {
      display: flex; justify-content: space-between; align-items: center; gap: 8px;
      background: var(--surface); border: 1px solid var(--border); border-radius: 10px; padding: 7px 10px;
      font-size: 12px;
    }
    .store-item a { font-size: 12px; font-weight: 600; color: var(--text); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
    .store-item a:hover { color: var(--accent); }
    .store-meta { font-size: 11px; color: var(--muted); white-space: nowrap; }
    a { color: var(--accent); text-decoration: none; font-weight: 700; }
    a:hover { text-decoration: underline; }

    .meta-bar { display: flex; justify-content: space-between; align-items: center; gap: 8px; flex-wrap: wrap; font-size: 12.5px; color: var(--muted); }
    .custom-grid { display: grid; grid-template-columns: repeat(2, 1fr); gap: 8px; margin: 8px 0; }
    .custom-field { background: var(--surface); border: 1px solid var(--border); border-radius: 10px; padding: 10px; display: flex; justify-content: space-between; align-items: center; gap: 8px; font-size: 13px; }
    .action-strip { display: flex; flex-wrap: wrap; gap: 8px; margin-top: auto; }
    .empty-result {
      flex: 1; display: flex; align-items: center; justify-content: center;
      text-align: center; color: var(--muted); font-size: 14.5px;
      border: 1px dashed var(--border); border-radius: 12px; padding: 24px;
    }
    .topbar { display: flex; justify-content: space-between; align-items: center; gap: 8px; flex-wrap: wrap; }
    @media (max-width: 780px) {
      body[data-layout="laptop"] .main-grid { grid-template-columns: 1fr; }
      .custom-grid, .chips-info, .store-list { grid-template-columns: 1fr; }
    }
  </style>
</head>
<body data-theme="obsidian" data-layout="laptop">
  <div class="wrap">
    <div class="header">
      <div class="brand"><div class="logo">P</div><h1 class="title">PriceSnap</h1></div>
      <div class="controls-row">
        <select id="currency" aria-label="Currency">
          <option value="AUD">AUD</option>
          <option value="USD">USD</option>
        </select>
        <div class="seg" role="group" aria-label="View mode">
          <button id="modePhone" onclick="setLayout('phone')">Phone</button>
          <button id="modeLaptop" class="active" onclick="setLayout('laptop')">Laptop</button>
        </div>
        <button type="button" id="fsBtn" onclick="toggleFullscreen()">Fullscreen</button>
        <button type="button" onclick="openView('customize')">Customize</button>
        <button type="button" id="histBtn" onclick="openView('history')">History (0)</button>
      </div>
    </div>

    <div id="view-scan" class="main-grid">
      <div class="box">
        <div id="stage" class="stage" onclick="onStageClick()">
          <video id="camVideo" autoplay playsinline muted></video>
          <img id="stagePhoto" class="stage-photo" alt="Selected item">
          <div class="stage-overlay stage-placeholder">
            <div class="drop-title" id="stageTitle">Drag &amp; Drop Any Photo</div>
            <div class="drop-sub" id="stageSub">Tap to upload or open Camera inside the box</div>
          </div>
          <div class="cam-controls" onclick="event.stopPropagation()">
            <button type="button" class="cta" onclick="captureFrame()">Snap</button>
            <button type="button" onclick="switchFacing()">Flip</button>
            <button type="button" id="camFsBtn" onclick="toggleCameraFullscreen()">Fullscreen Cam</button>
            <button type="button" onclick="closeCamera()">Close</button>
          </div>
        </div>

        <input id="photoUpload" type="file" accept="image/*" style="display:none" onchange="handleFile(this.files[0], 'upload')">
        <input id="photoCamera" type="file" accept="image/*" capture="environment" style="display:none" onchange="handleFile(this.files[0], 'camera')">
        <input id="query" class="item-input" type="text" placeholder="Item name (e.g., Ozanic Paw Paw Balm 25g, RG Nu Gundam)...">

        <div class="row-3">
          <button type="button" class="btn-cam" onclick="openCamera()">Camera</button>
          <button type="button" onclick="pickUpload()">Upload</button>
          <button type="button" onclick="clearAll()">Clear</button>
        </div>

        <button type="button" class="cta" onclick="snapAndCheck(false)">Snap &amp; Check</button>
        <div id="status" class="status"></div>

        <div class="meta-bar">
          <span id="locText">Location not set</span>
          <span>
            <select id="category" style="padding:5px 9px;font-size:12.5px">
              <option value="general">Auto Hub</option>
              <option value="pharmacy">Pharmacy</option>
              <option value="gunpla">Gunpla</option>
              <option value="electronics">Electronics</option>
              <option value="tech">Tech</option>
            </select>
            <button type="button" style="padding:5px 9px;font-size:12.5px" onclick="requestGPS(true)">GPS</button>
          </span>
        </div>
      </div>

      <div id="result" class="card">
        <div class="empty-result">Results, exact price, specs/fit, cheaper alternative &amp; stores appear here.</div>
      </div>
    </div>

    <div id="view-history" class="box" style="display:none">
      <div class="topbar"><strong>History</strong><button onclick="openView('scan')">Back</button></div>
      <div id="historyList" class="status">No scans yet.</div>
    </div>

    <div id="view-customize" class="box" style="display:none">
      <div class="topbar"><strong>Customize Studio</strong><button onclick="openView('scan')">Back</button></div>
      <div class="row-3">
        <button onclick="setTheme('obsidian')">Obsidian</button>
        <button onclick="setTheme('daylight')">Daylight</button>
        <button onclick="setTheme('amber')">Amber</button>
      </div>
      <div class="row-3">
        <button onclick="setTheme('mint')">Mint</button>
        <button onclick="resetCustom()">Reset Defaults</button>
        <button onclick="openView('scan')">Done</button>
      </div>
      <div class="custom-grid">
        <div class="custom-field"><span>Accent Color</span><input id="accentPicker" type="color" value="#38bdf8" onchange="setAccent(this.value)" style="padding:2px;width:44px;height:30px"></div>
        <div class="custom-field"><span>Corners</span><input id="radiusRange" type="range" min="10" max="28" value="16" oninput="setRadius(this.value)"></div>
        <label class="custom-field"><span>Compact Cards</span><input id="compactToggle" type="checkbox" onchange="setCompact(this.checked)"></label>
        <label class="custom-field"><span>Show Store Distances</span><input id="distToggle" type="checkbox" checked onchange="setShowDist(this.checked)"></label>
      </div>
      <input id="customNiche" class="item-input" type="text" placeholder="Optional niche tag (e.g., RG, ESP32)">
      <label class="status"><input type="checkbox" id="enableSearch"> Enable Live Web Check on AI backup</label>
    </div>
  </div>

  <script>
    let coords = { lat: null, lng: null };
    let currentFile = null;
    let lastResult = null;
    let camStream = null;
    let facingMode = 'environment';
    let historyItems = JSON.parse(localStorage.getItem('ps_hist') || '[]');
    let savedItems = JSON.parse(localStorage.getItem('ps_saved') || '[]');
    let showDistances = JSON.parse(localStorage.getItem('ps_dist') ?? 'true');

    function syncFullscreenButtons() {
      const fsEl = document.fullscreenElement || document.webkitFullscreenElement;
      const pageFs = Boolean(fsEl && fsEl === document.documentElement);
      const camFs = Boolean(fsEl && fsEl === document.getElementById('stage'));
      const fsBtn = document.getElementById('fsBtn');
      const camFsBtn = document.getElementById('camFsBtn');
      fsBtn.textContent = pageFs ? 'Exit Fullscreen' : 'Fullscreen';
      fsBtn.classList.toggle('active-btn', pageFs);
      camFsBtn.textContent = camFs ? 'Exit Cam FS' : 'Fullscreen Cam';
      camFsBtn.classList.toggle('active-btn', camFs);
    }

    async function toggleFullscreen() {
      try {
        if (!document.fullscreenElement && !document.webkitFullscreenElement) {
          await (document.documentElement.requestFullscreen?.() || document.documentElement.webkitRequestFullscreen?.());
        } else {
          await (document.exitFullscreen?.() || document.webkitExitFullscreen?.());
        }
      } catch (_) {
        document.getElementById('status').textContent = 'Fullscreen blocked by browser.';
      }
      syncFullscreenButtons();
    }

    async function toggleCameraFullscreen() {
      const stage = document.getElementById('stage');
      try {
        if ((document.fullscreenElement || document.webkitFullscreenElement) === stage) {
          await (document.exitFullscreen?.() || document.webkitExitFullscreen?.());
        } else {
          await (stage.requestFullscreen?.() || stage.webkitRequestFullscreen?.());
        }
      } catch (_) {
        document.getElementById('status').textContent = 'Camera fullscreen blocked by browser.';
      }
      syncFullscreenButtons();
    }

    document.addEventListener('fullscreenchange', syncFullscreenButtons);
    document.addEventListener('webkitfullscreenchange', syncFullscreenButtons);

    function setLayout(mode) {
      document.body.setAttribute('data-layout', mode);
      document.getElementById('modePhone').classList.toggle('active', mode === 'phone');
      document.getElementById('modeLaptop').classList.toggle('active', mode === 'laptop');
      localStorage.setItem('ps_layout', mode);
    }
    setLayout(localStorage.getItem('ps_layout') || (window.innerWidth >= 760 ? 'laptop' : 'phone'));

    function updateHistCount() { document.getElementById('histBtn').textContent = `History (${historyItems.length})`; }
    updateHistCount();

    function setTheme(t) { document.body.setAttribute('data-theme', t); localStorage.setItem('ps_theme', t); }
    function setAccent(hex) { document.documentElement.style.setProperty('--accent', hex); document.getElementById('accentPicker').value = hex; localStorage.setItem('ps_accent', hex); }
    function setRadius(px) { document.documentElement.style.setProperty('--radius', `${px}px`); document.getElementById('radiusRange').value = px; localStorage.setItem('ps_radius', px); }
    function setCompact(on) { document.body.classList.toggle('compact', !!on); document.getElementById('compactToggle').checked = !!on; localStorage.setItem('ps_compact', JSON.stringify(!!on)); }
    function setShowDist(on) {
      showDistances = !!on; document.getElementById('distToggle').checked = showDistances;
      localStorage.setItem('ps_dist', JSON.stringify(showDistances));
      if (lastResult) finishResult(lastResult.data, lastResult.offerAI, true);
    }
    function resetCustom() { setTheme('obsidian'); setAccent('#38bdf8'); setRadius(16); setCompact(false); setShowDist(true); setLayout('laptop'); }

    setTheme(localStorage.getItem('ps_theme') || 'obsidian');
    setAccent(localStorage.getItem('ps_accent') || '#38bdf8');
    setRadius(localStorage.getItem('ps_radius') || '16');
    setCompact(JSON.parse(localStorage.getItem('ps_compact') || 'false'));
    setShowDist(showDistances);

    function openView(v) {
      if (v !== 'scan') stopCameraStream();
      document.getElementById('view-scan').style.display = v === 'scan' ? 'grid' : 'none';
      document.getElementById('view-history').style.display = v === 'history' ? 'block' : 'none';
      document.getElementById('view-customize').style.display = v === 'customize' ? 'block' : 'none';
      if (v === 'history') renderHistory();
    }

    function onStageClick() { if (!document.getElementById('stage').classList.contains('live')) pickUpload(); }
    function pickUpload() { closeCamera(); const el = document.getElementById('photoUpload'); el.value = ''; el.click(); }

    async function openCamera() {
      const stage = document.getElementById('stage');
      if (navigator.mediaDevices && navigator.mediaDevices.getUserMedia) {
        try {
          stopCameraStream();
          camStream = await navigator.mediaDevices.getUserMedia({ video: { facingMode }, audio: false });
          document.getElementById('camVideo').srcObject = camStream;
          stage.classList.remove('has-photo'); stage.classList.add('live');
          document.getElementById('status').textContent = 'Live camera active';
          return;
        } catch (_) {}
      }
      const el = document.getElementById('photoCamera'); el.value = ''; el.click();
    }

    function switchFacing() { facingMode = facingMode === 'environment' ? 'user' : 'environment'; openCamera(); }
    function stopCameraStream() { if (camStream) { camStream.getTracks().forEach(t => t.stop()); camStream = null; } }
    async function closeCamera() {
      if ((document.fullscreenElement || document.webkitFullscreenElement) === document.getElementById('stage')) {
        try { await (document.exitFullscreen?.() || document.webkitExitFullscreen?.()); } catch (_) {}
      }
      stopCameraStream();
      document.getElementById('stage').classList.remove('live');
      syncFullscreenButtons();
    }

    function captureFrame() {
      const video = document.getElementById('camVideo');
      const canvas = document.createElement('canvas');
      canvas.width = video.videoWidth || 800; canvas.height = video.videoHeight || 600;
      canvas.getContext('2d').drawImage(video, 0, 0, canvas.width, canvas.height);
      canvas.toBlob(blob => {
        if (!blob) return;
        const file = new File([blob], `snap-${Date.now()}.jpg`, { type: 'image/jpeg' });
        closeCamera(); handleFile(file, 'camera');
      }, 'image/jpeg', 0.8);
    }

    function handleFile(file, src = 'upload') {
      if (!file) return;
      currentFile = file;
      const stage = document.getElementById('stage');
      document.getElementById('stagePhoto').src = URL.createObjectURL(file);
      stage.classList.add('has-photo');
      document.getElementById('stageTitle').textContent = src === 'camera' ? 'Captured Photo' : 'Uploaded Photo';
      document.getElementById('stageSub').textContent = file.name;
      document.getElementById('status').textContent = `Ready: ${file.name}`;
    }

    function clearAll() {
      closeCamera(); currentFile = null; lastResult = null;
      document.getElementById('photoUpload').value = ''; document.getElementById('photoCamera').value = '';
      document.getElementById('query').value = ''; document.getElementById('stage').classList.remove('has-photo');
      document.getElementById('stageTitle').textContent = 'Drag & Drop Any Photo';
      document.getElementById('stageSub').textContent = 'Tap to upload or open Camera inside the box';
      document.getElementById('status').textContent = '';
      document.getElementById('result').innerHTML = '<div class="empty-result">Results, exact price, specs/fit, cheaper alternative &amp; stores appear here.</div>';
    }

    const stage = document.getElementById('stage');
    ['dragenter', 'dragover'].forEach(ev => stage.addEventListener(ev, e => { e.preventDefault(); stage.classList.add('drag'); }));
    ['dragleave', 'drop'].forEach(ev => stage.addEventListener(ev, e => { e.preventDefault(); stage.classList.remove('drag'); }));
    stage.addEventListener('drop', e => { const f = e.dataTransfer.files && e.dataTransfer.files[0]; if (f) handleFile(f, 'upload'); });

    function requestGPS(refreshExisting = false) {
      if (!navigator.geolocation) return;
      navigator.geolocation.getCurrentPosition(
        p => {
          coords = { lat: p.coords.latitude, lng: p.coords.longitude };
          document.getElementById('locText').textContent = `GPS: ${coords.lat.toFixed(3)}, ${coords.lng.toFixed(3)}`;
          if (refreshExisting && (document.getElementById('query').value.trim() || currentFile)) snapAndCheck(false);
        },
        () => { document.getElementById('locText').textContent = 'GPS blocked'; }
      );
    }

    async function shrinkImage(file, maxSide = 640, quality = 0.65) {
      const bitmap = await createImageBitmap(file);
      const scale = Math.min(1, maxSide / Math.max(bitmap.width, bitmap.height));
      const canvas = document.createElement('canvas');
      canvas.width = Math.max(1, Math.round(bitmap.width * scale));
      canvas.height = Math.max(1, Math.round(bitmap.height * scale));
      canvas.getContext('2d').drawImage(bitmap, 0, 0, canvas.width, canvas.height);
      return canvas.toDataURL('image/jpeg', quality);
    }

    async function snapAndCheck(forceAI = false) {
      const text = document.getElementById('query').value.trim();
      if (!text && !currentFile) { document.getElementById('status').textContent = 'Drop a photo, snap, or type an item.'; return; }
      const payload = {
        category: document.getElementById('category').value,
        custom_niche: document.getElementById('customNiche').value.trim(),
        currency: document.getElementById('currency').value,
        query: text,
        has_photo: Boolean(currentFile),
        enable_search: document.getElementById('enableSearch').checked,
        lat: coords.lat, lng: coords.lng
      };
      if (forceAI) {
        payload.image_base64 = currentFile ? await shrinkImage(currentFile) : '';
        document.getElementById('status').textContent = 'Running AI estimate...';
        const r = await fetch('/api/analyze', { method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(payload) });
        finishResult(await r.json(), false);
      } else {
        document.getElementById('status').textContent = 'Quick check...';
        const r = await fetch('/api/lookup', { method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(payload) });
        finishResult(await r.json(), true);
      }
    }

    function finishResult(data, offerAI, skipSave = false) {
      document.getElementById('status').textContent = '';
      if (data.error) { document.getElementById('result').innerHTML = `<div class="status">${data.error}</div>`; return; }
      lastResult = { data, offerAI };
      if (!skipSave) {
        historyItems.unshift(data); historyItems = historyItems.slice(0, 30);
        localStorage.setItem('ps_hist', JSON.stringify(historyItems)); updateHistCount();
      }
      const stores = (data.nearby_stores || []).map(s => {
        const dist = showDistances ? (s.distance_km !== null && s.distance_km !== undefined ? `${s.distance_km} km` : 'Online') : 'Link';
        const map = s.maps_url ? ` · <a href="${s.maps_url}" target="_blank">Map</a>` : '';
        return `<li class="store-item"><a href="${s.url}" target="_blank">${s.store}</a><span class="store-meta">${dist}${map}</span></li>`;
      }).join('');
      const alt = data.cheaper_alternative || {};
      const exactPrice = data.exact_price || `${data.currency || 'AUD'} $0`;
      document.getElementById('result').innerHTML = `
        <div class="res-head">
          <strong class="res-title">${data.item_name || 'Item'}</strong>
          <span class="status">${data.hub || ''} · ${data.confidence || ''}${data.cached ? ' · cached' : ''}</span>
        </div>
        <div class="price-row">
          <div class="price-hero">${exactPrice}</div>
          <span class="deal-pill">${data.deal_tag || 'Fair Price'}</span>
        </div>
        <p class="para">${data.summary_paragraph || ''}</p>
        <div class="spec-box"><b>Specs &amp; Fit:</b> ${data.specs_fit || 'Standard build and fit.'}</div>
        <div class="chips-info">
          <div class="info-box"><b>Reliability:</b> ${data.reliability || 'Check reviews'}</div>
          <div class="info-box"><b>Stock:</b> ${data.stock_note || 'Check store links'}</div>
        </div>
        <div class="alt-box">
          <div><b>Cheaper alternative:</b> ${alt.name || 'Value swap'} <span class="status">· ${alt.price || ''}</span></div>
          ${alt.url ? `<a href="${alt.url}" target="_blank" style="font-size:13px">Compare</a>` : ''}
        </div>
        <ul class="store-list">${stores}</ul>
        <div class="action-strip">
          ${offerAI ? '<button type="button" onclick="snapAndCheck(true)">AI Estimate</button>' : ''}
          <button type="button" onclick="saveCurrent()">Save Item</button>
        </div>`;
    }

    function saveCurrent() {
      if (!lastResult || !lastResult.data) return;
      savedItems.unshift(lastResult.data);
      localStorage.setItem('ps_saved', JSON.stringify(savedItems.slice(0, 50)));
      document.getElementById('status').textContent = 'Saved locally.';
    }

    function renderHistory() {
      const savedHtml = savedItems.length ? `<div style="margin-bottom:12px"><b>Saved (${savedItems.length})</b>` + savedItems.map(x => `<div style="margin:4px 0">★ ${x.item_name || 'Item'}</div>`).join('') + '</div>' : '';
      const histHtml = historyItems.length ? historyItems.map(x => `<div style="margin:6px 0">• ${x.item_name || 'Item'}</div>`).join('') : 'No scans yet.';
      document.getElementById('historyList').innerHTML = savedHtml + histHtml;
    }
  </script>
</body>
</html>
"""


@app.get("/")
def index():
    return render_template_string(HTML_PAGE)


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", "5050")))

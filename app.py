import base64
from functools import lru_cache
import hashlib
import json
import math
import os
import time
from urllib.parse import quote_plus
from flask import Flask, jsonify, render_template_string, request
from google import genai
from google.genai import types

app = Flask(__name__)

GEMINI_MODEL = os.environ.get("GEMINI_MODEL", "gemini-3.5-flash-lite")
CACHE_TTL_SECONDS = int(os.environ.get("PRICESNAP_CACHE_TTL", "21600"))
_CACHE: dict[str, tuple[float, dict]] = {}

DEFAULT_LOC = {"lat": -33.808, "lng": 150.916, "label": "Pemulwuy NSW (default)"}

# Starter AU store anchors (approximate hubs so distance sorting works without paid Maps APIs)
STORE_HUBS = {
    "general": [
        ("JB Hi-Fi Parramatta", -33.813, 151.003, "https://www.jbhifi.com.au/search?query={q}"),
        ("Officeworks Lidcombe", -33.864, 151.044, "https://www.officeworks.com.au/shop/officedoods/search?q={q}"),
        ("Amazon AU (Online)", None, None, "https://www.amazon.com.au/s?k={q}"),
    ],
    "gunpla": [
        ("Hobbyco Sydney CBD", -33.873, 151.207, "https://www.hobbyco.com.au/search?q={q}"),
        ("Frontline Hobbies (Online/AU)", None, None, "https://www.frontlinehobbies.com.au/catalogsearch/result/?q={q}"),
        ("Mecha Express (Online/AU)", None, None, "https://mechaexpress.com/search?q={q}"),
    ],
    "electronics": [
        ("Jaycar Parramatta", -33.812, 150.998, "https://www.jaycar.com.au/search?q={q}"),
        ("Altronics (Online/AU)", None, None, "https://www.altronics.com.au/search/?q={q}"),
        ("Core Electronics (Online/AU)", None, None, "https://core-electronics.com.au/catalogsearch/result/?q={q}"),
    ],
    "tech": [
        ("JB Hi-Fi Parramatta", -33.813, 151.003, "https://www.jbhifi.com.au/search?query={q}"),
        ("Kmart / Big W Search", -33.815, 151.002, "https://www.google.com/search?tbm=shop&q={q}"),
        ("eBay AU (Online)", None, None, "https://www.ebay.com.au/sch/i.html?_nkw={q}"),
    ],
}


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return round(2 * r * math.asin(math.sqrt(a)), 1)


def build_nearby_stores(query: str, category: str, custom_niche: str, lat: float, lng: float) -> list[dict]:
    term = f"{query} {custom_niche}".strip() if custom_niche else query
    q = quote_plus(term)
    hubs = STORE_HUBS.get(category, STORE_HUBS["general"])
    rows = []
    for name, slat, slng, tpl in hubs:
        if slat is not None and slng is not None:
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
    return rows


@lru_cache(maxsize=1)
def get_client() -> genai.Client:
    api_key = os.environ.get("GEMINI_API_KEY")
    return genai.Client(api_key=api_key) if api_key else genai.Client()


@app.post("/api/lookup")
def lookup():
    data = request.get_json(silent=True) or {}
    category = (data.get("category") or "general").strip().lower()
    custom_niche = (data.get("custom_niche") or "").strip()[:60]
    text_query = (data.get("query") or "").strip()[:160]
    currency = (data.get("currency") or "AUD").strip().upper()
    lat = float(data.get("lat") if data.get("lat") is not None else DEFAULT_LOC["lat"])
    lng = float(data.get("lng") if data.get("lng") is not None else DEFAULT_LOC["lng"])

    if not text_query:
        return jsonify({"error": "Type an item name or tap AI Backup for a photo."}), 400

    cache_key = hashlib.sha256(
        f"core|{category}|{custom_niche.lower()}|{text_query.lower()}|{currency}".encode()
    ).hexdigest()
    cached = _CACHE.get(cache_key)
    stores = build_nearby_stores(text_query, category, custom_niche, lat, lng)

    return jsonify({
        "mode": "core",
        "cached": bool(cached and (time.time() - cached[0]) < CACHE_TTL_SECONDS),
        "category": category,
        "custom_niche": custom_niche,
        "item_name": (cached[1].get("item_name") if cached else text_query),
        "confidence": "Direct Links",
        "estimated_low": cached[1].get("estimated_low") if cached else None,
        "estimated_high": cached[1].get("estimated_high") if cached else None,
        "notes": "Instant store & distance check (0 AI quota used). Tap AI Backup for an estimate.",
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
    lat = float(data.get("lat") if data.get("lat") is not None else DEFAULT_LOC["lat"])
    lng = float(data.get("lng") if data.get("lng") is not None else DEFAULT_LOC["lng"])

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
        payload["nearby_stores"] = build_nearby_stores(
            payload.get("item_name") or text_query or category, category, custom_niche, lat, lng
        )
        return jsonify(payload)

    fallback_q = text_query or f"{category} item"
    nearby = build_nearby_stores(fallback_q, category, custom_niche, lat, lng)

    prompt = (
        f"PriceSnap fast check. Category: {category}. Niche: {custom_niche or 'none'}. "
        f"Currency: {currency}. Item: {text_query or '(photo attached)'}. "
        "Return strict JSON: item_name, confidence, estimated_low, estimated_high, notes."
    )
    contents: list = [prompt]
    if image_b64:
        clean = image_b64.split(",", 1)[-1]
        contents.append(types.Part.from_bytes(data=base64.b64decode(clean), mime_type="image/jpeg"))

    config = types.GenerateContentConfig(
        response_mime_type="application/json",
        tools=[types.Tool(google_search=types.GoogleSearch())] if enable_search else None,
        max_output_tokens=320,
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
            "item_name": text_query or "Photo scan (quota paused)",
            "confidence": "Fallback",
            "notes": "Quota hit — use the closest store links below right now.",
            "nearby_stores": nearby,
        }), 200 if is_quota else 502

    result = {
        "quota_limited": False,
        "cached": False,
        "category": category,
        "custom_niche": custom_niche,
        "item_name": parsed.get("item_name") or fallback_q,
        "confidence": parsed.get("confidence") or "Medium",
        "estimated_low": parsed.get("estimated_low"),
        "estimated_high": parsed.get("estimated_high"),
        "notes": parsed.get("notes") or "",
        "nearby_stores": nearby,
    }
    _CACHE[cache_key] = (time.time(), result)
    return jsonify(result)


HTML_PAGE = """<!doctype html>
<html>
<head>
  <meta name="viewport" content="width=device-width,initial-scale=1">
  <title>PriceSnap</title>
  <style>
    :root {
      --bg: #0b0f17;
      --panel: rgba(20, 26, 38, 0.9);
      --panel-2: #121826;
      --border: rgba(148, 163, 184, 0.18);
      --text: #f8fafc;
      --muted: #94a3b8;
      --accent: #38bdf8;
    }
    * { box-sizing: border-box; }
    body {
      margin: 0;
      min-height: 100vh;
      font-family: -apple-system, BlinkMacSystemFont, "SF Pro Text", system-ui, sans-serif;
      background:
        radial-gradient(circle at 15% 0%, rgba(56, 189, 248, 0.14), transparent 42%),
        radial-gradient(circle at 85% 10%, rgba(34, 197, 94, 0.10), transparent 38%),
        var(--bg);
      color: var(--text);
      padding: 28px 16px 56px;
    }
    body > * {
      max-width: 780px;
      margin-left: auto;
      margin-right: auto;
    }
    h2 {
      font-size: 30px;
      letter-spacing: -0.03em;
      margin: 0 0 16px;
      font-weight: 800;
    }
    .tabs {
      display: flex;
      gap: 8px;
      overflow-x: auto;
      padding: 6px;
      background: var(--panel);
      border: 1px solid var(--border);
      border-radius: 16px;
      margin-bottom: 16px;
      scrollbar-width: none;
    }
    .tabs button {
      background: transparent;
      border: 1px solid transparent;
      color: var(--muted);
      border-radius: 11px;
      padding: 9px 14px;
      white-space: nowrap;
      transition: 0.15s ease;
    }
    .tabs button:hover, .tabs button.active {
      color: var(--text);
      background: rgba(255, 255, 255, 0.08);
      border-color: var(--border);
    }
    #tab-scan {
      background: var(--panel);
      border: 1px solid var(--border);
      border-radius: 20px;
      padding: 18px;
      box-shadow: 0 20px 50px rgba(0, 0, 0, 0.35);
    }
    .row {
      display: flex;
      gap: 10px;
      flex-wrap: wrap;
      align-items: center;
      margin-bottom: 12px;
    }
    input, select, button {
      font-family: inherit;
      font-size: 14px;
      border-radius: 12px;
      border: 1px solid var(--border);
      background: var(--panel-2);
      color: var(--text);
      padding: 11px 13px;
      outline: none;
    }
    input:focus, select:focus {
      border-color: var(--accent);
      box-shadow: 0 0 0 3px rgba(56, 189, 248, 0.15);
    }
    input[type="file"] {
      padding: 8px 10px;
      max-width: 100%;
    }
    button {
      font-weight: 700;
      cursor: pointer;
      background: linear-gradient(135deg, #0284c7, #2563eb);
      border-color: rgba(125, 211, 252, 0.35);
    }
    button.secondary {
      background: var(--panel-2);
      border-color: var(--border);
      color: #e2e8f0;
    }
    button:hover { filter: brightness(1.08); }
    .card {
      background: var(--panel);
      border: 1px solid var(--border);
      border-radius: 18px;
      padding: 18px;
      margin-top: 14px;
      box-shadow: 0 12px 32px rgba(0, 0, 0, 0.25);
    }
    .card ul {
      padding-left: 18px;
      margin: 10px 0 14px;
    }
    .card li { margin: 7px 0; line-height: 1.45; }
    .muted { color: var(--muted); font-size: 13px; line-height: 1.45; }
    a { color: var(--accent); text-decoration: none; font-weight: 600; }
    a:hover { text-decoration: underline; }
    @media (max-width: 600px) {
      body { padding: 16px 12px 44px; }
      .row > input, .row > select, .row > button { width: 100%; }
    }
  </style>
</head>
<body>
  <h2>PriceSnap</h2>
  <div class="tabs">
    <button id="btn-scan" class="active" onclick="showTab('scan')">Scan</button>
    <button id="btn-history" onclick="showTab('history')">History</button>
    <button id="btn-saved" onclick="showTab('saved')">Saved</button>
    <button id="btn-compare" onclick="showTab('compare')">Compare</button>
    <button id="btn-customize" onclick="showTab('customize')">Customize</button>
  </div>

  <div id="tab-scan">
    <div class="row">
      <select id="category">
        <option value="general">General</option>
        <option value="gunpla">Gunpla &amp; Kits</option>
        <option value="electronics">DIY Electronics</option>
        <option value="tech">Tech &amp; Phones</option>
      </select>
      <input id="customNiche" placeholder="Optional niche (e.g. RG, ESP32)">
      <select id="currency"><option>AUD</option><option>USD</option></select>
      <button class="secondary" onclick="requestGPS()">Use My Location</button>
    </div>
    <div class="muted" id="locStatus" style="margin-bottom:10px">Location: Pemulwuy NSW (default) — tap Use My Location for live distance.</div>
    <div class="row">
      <input id="query" placeholder="Item name or snap photo..." style="flex:1">
      <input id="photo" type="file" accept="image/*" capture="environment">
    </div>
    <div class="row" style="margin-bottom:0">
      <label class="muted"><input type="checkbox" id="enableSearch"> Live Web Check (uses quota)</label>
      <button onclick="runLookup()">Fast Check ($0)</button>
      <button class="secondary" onclick="runScan(true)">AI Backup</button>
    </div>
    <div id="result"></div>
  </div>

  <div id="tab-history" style="display:none"><div class="card muted" id="historyList">No scans yet.</div></div>
  <div id="tab-saved" style="display:none"><div class="card muted" id="savedList">No saved items yet.</div></div>
  <div id="tab-compare" style="display:none"><div class="card muted">Pin 2 items from History/Saved to compare.</div></div>
  <div id="tab-customize" style="display:none"><div class="card muted">Preferences stay local in your browser.</div></div>

  <script>
    let coords = { lat: -33.808, lng: 150.916 };
    let historyItems = JSON.parse(localStorage.getItem('ps_hist') || '[]');
    let savedItems = JSON.parse(localStorage.getItem('ps_saved') || '[]');

    function showTab(name) {
      for (const t of ['scan', 'history', 'saved', 'compare', 'customize']) {
        document.getElementById('tab-' + t).style.display = (t === name) ? 'block' : 'none';
        document.getElementById('btn-' + t).classList.toggle('active', t === name);
      }
      renderLists();
    }

    function requestGPS() {
      if (!navigator.geolocation) return;
      navigator.geolocation.getCurrentPosition(
        p => {
          coords = { lat: p.coords.latitude, lng: p.coords.longitude };
          document.getElementById('locStatus').textContent =
            `Location locked: ${coords.lat.toFixed(3)}, ${coords.lng.toFixed(3)}`;
        },
        () => {
          document.getElementById('locStatus').textContent =
            'Location blocked — using Pemulwuy NSW fallback.';
        }
      );
    }

    async function shrinkImage(file, maxSide = 800, quality = 0.72) {
      const bitmap = await createImageBitmap(file);
      const scale = Math.min(1, maxSide / Math.max(bitmap.width, bitmap.height));
      const canvas = document.createElement('canvas');
      canvas.width = Math.max(1, Math.round(bitmap.width * scale));
      canvas.height = Math.max(1, Math.round(bitmap.height * scale));
      canvas.getContext('2d').drawImage(bitmap, 0, 0, canvas.width, canvas.height);
      return canvas.toDataURL('image/jpeg', quality);
    }

    function basePayload(imgB64 = '') {
      return {
        category: document.getElementById('category').value,
        custom_niche: document.getElementById('customNiche').value,
        currency: document.getElementById('currency').value,
        query: document.getElementById('query').value,
        image_base64: imgB64,
        enable_search: document.getElementById('enableSearch').checked,
        lat: coords.lat,
        lng: coords.lng
      };
    }

    async function runLookup() {
      document.getElementById('result').innerHTML = '<div class="card muted">Checking closest stores...</div>';
      const r = await fetch('/api/lookup', {
        method: 'POST',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify(basePayload(''))
      });
      const data = await r.json();
      if (data.error) {
        document.getElementById('result').innerHTML = `<div class="card muted">${data.error}</div>`;
        return;
      }
      historyItems.unshift(data);
      historyItems = historyItems.slice(0, 30);
      localStorage.setItem('ps_hist', JSON.stringify(historyItems));
      renderResult(data);
    }

    async function runScan(forceAI = false) {
      const file = document.getElementById('photo').files[0];
      if (!forceAI && !file) return runLookup();
      const imgB64 = file ? await shrinkImage(file) : '';
      document.getElementById('result').innerHTML = '<div class="card muted">Running AI backup...</div>';
      const r = await fetch('/api/analyze', {
        method: 'POST',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify(basePayload(imgB64))
      });
      const data = await r.json();
      historyItems.unshift(data);
      historyItems = historyItems.slice(0, 30);
      localStorage.setItem('ps_hist', JSON.stringify(historyItems));
      renderResult(data);
    }

    function renderResult(d) {
      const stores = (d.nearby_stores || []).map(s => {
        const dist = s.distance_km !== null && s.distance_km !== undefined ? ` — ~${s.distance_km} km` : ' — online';
        const mapLink = s.maps_url ? ` · <a href="${s.maps_url}" target="_blank">Directions</a>` : '';
        return `<li><a href="${s.url}" target="_blank">${s.store}</a>${dist}${mapLink}</li>`;
      }).join('');
      const price = (d.estimated_low || d.estimated_high)
        ? `${d.estimated_low || '?'} – ${d.estimated_high || '?'}`
        : 'Check store links';
      document.getElementById('result').innerHTML = `
        <div class="card">
          <strong>${d.item_name || 'Item'}</strong> <span class="muted">(${d.confidence || ''}${d.cached ? ' · cached' : ''})</span>
          <div style="margin:6px 0">Est. Price: <b>${price}</b></div>
          <div class="muted">${d.notes || ''}</div>
          <ul>${stores}</ul>
          <button class="secondary" onclick="saveLast()">Save Item</button>
        </div>`;
    }

    function saveLast() {
      if (!historyItems[0]) return;
      savedItems.unshift(historyItems[0]);
      localStorage.setItem('ps_saved', JSON.stringify(savedItems.slice(0, 50)));
      renderLists(); 
    }

    function renderLists() {
      document.getElementById('historyList').innerHTML = historyItems.length
        ? historyItems.map(x => `<div style="margin:6px 0">• ${x.item_name}</div>`).join('') : 'No scans yet.';
      document.getElementById('savedList').innerHTML = savedItems.length
        ? savedItems.map(x => `<div style="margin:6px 0">• ${x.item_name}</div>`).join('') : 'No saved items yet.';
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
    

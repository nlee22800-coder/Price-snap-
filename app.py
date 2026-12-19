import base64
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
        temperature=0.2,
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
    body{font-family:system-ui,sans-serif;max-width:720px;margin:20px auto;padding:0 14px;background:#0f1115;color:#f3f4f6}
    .tabs{display:flex;gap:8px;overflow-x:auto;margin-bottom:14px}
    button,input,select{padding:10px 12px;border-radius:10px;border:1px solid #2c313c;background:#191d24;color:#fff}
    button{cursor:pointer;font-weight:600}
    .card{background:#161a21;border:1px solid #272c36;border-radius:14px;padding:14px;margin-top:12px}
    .row{display:flex;gap:8px;flex-wrap:wrap;margin-bottom:10px}
    .muted{color:#9ca3af;font-size:13px}
    a{color:#60a5fa}
  </style>
</head>
<body>
  <h2>PriceSnap</h2>
  <div class="tabs">
    <button onclick="showTab('scan')">Scan</button>
    <button onclick="showTab('history')">History</button>
    <button onclick="showTab('saved')">Saved</button>
    <button onclick="showTab('compare')">Compare</button>
    <button onclick="showTab('customize')">Customize</button>
  </div>

  <div id="tab-scan">
    <div class="row">
      <select id="category">
        <option value="general">General</option>
        <option value="gunpla">Gunpla & Kits</option>
        <option value="electronics">DIY Electronics</option>
        <option value="tech">Tech & Phones</option>
      </select>
      <input id="customNiche" placeholder="Optional niche (e.g. RG, ESP32)">
      <select id="currency"><option>AUD</option><option>USD</option></select>
      <button onclick="requestGPS()">Use My Location</button>
    </div>
    <div class="muted" id="locStatus">Location: Pemulwuy NSW (default) — tap Use My Location for live distance.</div>
    <div class="row" style="margin-top:10px">
      <input id="query" placeholder="Item name or snap photo..." style="flex:1">
      <input id="photo" type="file" accept="image/*" capture="environment">
    </div>
    <div class="row">
      <label class="muted"><input type="checkbox" id="enableSearch"> Live Web Check (uses quota)</label>
      <button onclick="runScan()">Snap & Check</button>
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

    function showTab(name){
      for (const t of ['scan','history','saved','compare','customize']){
        document.getElementById('tab-'+t).style.display = (t === name) ? 'block' : 'none';
      }
      renderLists();
    }

    function requestGPS(){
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

    function fileToBase64(file){
      return new Promise((res, rej) => {
        const r = new FileReader();
        r.onload = () => res(r.result);
        r.onerror = rej;
        r.readAsDataURL(file);
      });
    }

    async function runScan(){
      const file = document.getElementById('photo').files[0];
      const imgB64 = file ? await fileToBase64(file) : '';
      const body = {
        category: document.getElementById('category').value,
        custom_niche: document.getElementById('customNiche').value,
        currency: document.getElementById('currency').value,
        query: document.getElementById('query').value,
        image_base64: imgB64,
        enable_search: document.getElementById('enableSearch').checked,
        lat: coords.lat,
        lng: coords.lng
      };
      document.getElementById('result').innerHTML = '<div class="card muted">Checking price & closest stores...</div>';
      const r = await fetch('/api/analyze', {
        method: 'POST',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify(body)
      });
      const data = await r.json();
      historyItems.unshift(data);
      historyItems = historyItems.slice(0, 30);
      localStorage.setItem('ps_hist', JSON.stringify(historyItems));
      renderResult(data);
    }

    function renderResult(d){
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
          <ul style="margin-top:10px">${stores}</ul>
          <button onclick="saveLast()">Save Item</button>
        </div>`;
    }

    function saveLast(){
      if (!historyItems[0]) return;
      savedItems.unshift(historyItems[0]);
      localStorage.setItem('ps_saved', JSON.stringify(savedItems.slice(0, 50)));
      renderLists();
    }

    function renderLists(){
      document.getElementById('historyList').innerHTML = historyItems.length
        ? historyItems.map(x => `<div>• ${x.item_name}</div>`).join('') : 'No scans yet.';
      document.getElementById('savedList').innerHTML = savedItems.length
        ? savedItems.map(x => `<div>• ${x.item_name}</div>`).join('') : 'No saved items yet.';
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

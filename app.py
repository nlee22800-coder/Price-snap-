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
        return jsonify({"error": "Type an item name or drop a photo first."}), 400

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
        "notes": "Instant store & distance check ($0, no AI quota used).",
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
<html lang="en">
<head>
  <meta name="viewport" content="width=device-width,initial-scale=1">
  <title>PriceSnap</title>
  <style>
    :root {
      --bg: #141210;
      --card: #1f1c18;
      --surface: #171411;
      --border: #3a342c;
      --dash: #f59e0b;
      --text: #faf6f0;
      --muted: #b8aa98;
      --cta: #f59e0b;
      --cta-ink: #18120a;
    }
    body[data-theme="paper"] {
      --bg: #f6f3ee;
      --card: #ffffff;
      --surface: #f2eee7;
      --border: #ddd4c7;
      --dash: #d97706;
      --text: #1c1917;
      --muted: #6b6257;
      --cta: #d97706;
      --cta-ink: #ffffff;
    }
    body[data-theme="mint"] {
      --bg: #0c1715;
      --card: #142421;
      --surface: #0f1b19;
      --border: #26453f;
      --dash: #34d399;
      --text: #ecfdf5;
      --muted: #93c5b8;
      --cta: #34d399;
      --cta-ink: #062119;
    }
    * { box-sizing: border-box; }
    body {
      margin: 0;
      min-height: 100vh;
      font-family: -apple-system, BlinkMacSystemFont, "SF Pro Text", system-ui, sans-serif;
      background: var(--bg);
      color: var(--text);
      padding: 22px 14px 56px;
    }
    .wrap { max-width: 820px; margin: 0 auto; }
    .subtitle {
      text-align: center;
      color: var(--muted);
      font-size: 16px;
      margin: 0 0 16px;
    }
    .topbar {
      display: flex;
      justify-content: space-between;
      align-items: center;
      gap: 10px;
      margin-bottom: 14px;
      flex-wrap: wrap;
    }
    .topbar-right { display: flex; gap: 8px; }
    .box {
      background: var(--card);
      border: 1px solid var(--border);
      border-radius: 20px;
      padding: 18px;
    }
    .dropzone {
      border: 2px dashed var(--dash);
      border-radius: 16px;
      background: var(--surface);
      padding: 36px 18px;
      text-align: center;
      cursor: pointer;
      margin-bottom: 14px;
    }
    .dropzone.drag { background: rgba(245, 158, 11, 0.14); }
    .drop-title { font-size: 20px; font-weight: 700; margin-bottom: 6px; }
    .drop-sub { font-size: 14px; color: var(--muted); }
    input[type="text"], select, button {
      font-family: inherit;
      font-size: 15px;
      border-radius: 12px;
      border: 1px solid var(--border);
      background: var(--surface);
      color: var(--text);
      padding: 12px 14px;
      outline: none;
    }
    .item-input { width: 100%; margin-bottom: 12px; }
    .row-3 {
      display: grid;
      grid-template-columns: repeat(3, 1fr);
      gap: 10px;
      margin-bottom: 12px;
    }
    button { cursor: pointer; font-weight: 700; }
    button:hover { filter: brightness(1.06); }
    .preview-wrap {
      display: none;
      position: relative;
      width: 78px;
      height: 78px;
      margin-bottom: 12px;
    }
    .preview-wrap img {
      width: 100%;
      height: 100%;
      object-fit: cover;
      border-radius: 12px;
      border: 1px solid var(--border);
    }
    .preview-x {
      position: absolute;
      top: -6px;
      right: -6px;
      width: 24px;
      height: 24px;
      padding: 0;
      border-radius: 999px;
      background: var(--card);
      color: var(--text);
      border: 1px solid var(--dash);
      font-size: 13px;
    }
    .cta {
      width: 100%;
      padding: 15px;
      font-size: 18px;
      font-weight: 800;
      border: none;
      border-radius: 14px;
      background: var(--cta);
      color: var(--cta-ink);
    }
    .status { margin-top: 12px; font-size: 14px; color: var(--muted); }
    .card {
      margin-top: 14px;
      background: var(--card);
      border: 1px solid var(--border);
      border-radius: 16px;
      padding: 16px;
    }
    .store-list { list-style: none; padding: 0; margin: 10px 0; display: grid; gap: 8px; }
    .store-item {
      display: flex;
      justify-content: space-between;
      align-items: center;
      gap: 10px;
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: 11px;
      padding: 10px 12px;
    }
    a { color: var(--dash); text-decoration: none; font-weight: 700; }
    a:hover { text-decoration: underline; }
    .meta-bar {
      display: flex;
      justify-content: space-between;
      align-items: center;
      gap: 8px;
      flex-wrap: wrap;
      margin-top: 10px;
      font-size: 13px;
      color: var(--muted);
    }
    @media (max-width: 600px) {
      .row-3 { grid-template-columns: 1fr; }
      .drop-title { font-size: 17px; }
    }
  </style>
</head>
<body data-theme="dark">
  <div class="wrap">
    <p class="subtitle">Snap or type any item worldwide to check cost, reliability, stock, and stores.</p>

    <div class="topbar">
      <select id="currency" aria-label="Currency">
        <option value="AUD">Auto Currency</option>
        <option value="AUD">AUD</option>
        <option value="USD">USD</option>
      </select>
      <div class="topbar-right">
        <button onclick="openView('customize')">Customize</button>
        <button id="histBtn" onclick="openView('history')">History (0)</button>
      </div>
    </div>

    <div id="view-scan" class="box">
      <div id="dropzone" class="dropzone" onclick="pickUpload()">
        <div class="drop-title">Drag &amp; Drop Any Photo Here</div>
        <div class="drop-sub">Or tap to upload a photo–or type an item name below.</div>
      </div>
      <input id="photoUpload" type="file" accept="image/*" style="display:none" onchange="handleFile(this.files[0])">
      <input id="photoCamera" type="file" accept="image/*" capture="environment" style="display:none" onchange="handleFile(this.files[0])">

      <input id="query" class="item-input" type="text" placeholder="Item name or note (e.g., iPhone 16e, size, condition)...">

      <div class="row-3">
        <button type="button" onclick="pickCamera()">Camera</button>
        <button type="button" onclick="pickUpload()">Upload</button>
        <button type="button" onclick="clearAll()">Clear</button>
      </div>

      <div id="status" class="status"></div>

      <div id="previewWrap" class="preview-wrap">
        <img id="previewImg" alt="Selected item">
        <button type="button" class="preview-x" onclick="clearPhoto()" title="Remove photo">×</button>
      </div>

      <button type="button" class="cta" onclick="snapAndCheck()">Snap &amp; Check</button>

      <div class="meta-bar">
        <span id="locText">Pemulwuy NSW (default)</span>
        <span>
          <select id="category" style="padding:6px 10px;font-size:13px">
            <option value="general">General</option>
            <option value="gunpla">Gunpla</option>
            <option value="electronics">Electronics</option>
            <option value="tech">Tech</option>
          </select>
          <button type="button" style="padding:6px 10px;font-size:13px" onclick="requestGPS()">GPS</button>
        </span>
      </div>
    </div>

    <div id="view-history" class="box" style="display:none">
      <div class="topbar"><strong>History</strong><button onclick="openView('scan')">Back to Scan</button></div>
      <div id="historyList" class="status">No scans yet.</div>
    </div>

    <div id="view-customize" class="box" style="display:none">
      <div class="topbar"><strong>Customize</strong><button onclick="openView('scan')">Back to Scan</button></div>
      <div class="row-3">
        <button onclick="setTheme('dark')">Warm Espresso</button>
        <button onclick="setTheme('paper')">Paper Light</button>
        <button onclick="setTheme('mint')">Forest Mint</button>
      </div>
      <input id="customNiche" class="item-input" type="text" placeholder="Optional niche tag (e.g., RG, ESP32)">
      <label class="status"><input type="checkbox" id="enableSearch"> Enable Live Web Check on AI backup</label>
    </div>

    <div id="result"></div>
  </div>

  <script>
    let coords = { lat: -33.808, lng: 150.916 };
    let currentFile = null;
    let photoSource = 'upload';
    let historyItems = JSON.parse(localStorage.getItem('ps_hist') || '[]');

    function updateHistCount() {
      document.getElementById('histBtn').textContent = `History (${historyItems.length})`;
    }
    updateHistCount();

    function setTheme(t) {
      document.body.setAttribute('data-theme', t);
      localStorage.setItem('ps_theme', t);
    }
    setTheme(localStorage.getItem('ps_theme') || 'dark');

    function openView(v) {
      document.getElementById('view-scan').style.display = v === 'scan' ? 'block' : 'none';
      document.getElementById('view-history').style.display = v === 'history' ? 'block' : 'none';
      document.getElementById('view-customize').style.display = v === 'customize' ? 'block' : 'none';
      if (v === 'history') renderHistory();
    }

    function pickUpload() {
      photoSource = 'upload';
      const el = document.getElementById('photoUpload');
      el.value = '';
      el.click();
    }

    function pickCamera() {
      photoSource = 'camera';
      const el = document.getElementById('photoCamera');
      el.value = '';
      el.click();
    }

    function handleFile(file) {
      if (!file) return;
      currentFile = file;
      const url = URL.createObjectURL(file);
      document.getElementById('previewImg').src = url;
      document.getElementById('previewWrap').style.display = 'block';
      document.getElementById('status').textContent =
        photoSource === 'camera' ? `Camera captured: ${file.name}` : `Uploaded: ${file.name}`;
    }

    function clearPhoto() {
      currentFile = null;
      document.getElementById('photoUpload').value = '';
      document.getElementById('photoCamera').value = '';
      document.getElementById('previewWrap').style.display = 'none';
    }

    function clearAll() {
      clearPhoto();
      document.getElementById('query').value = '';
      document.getElementById('status').textContent = '';
      document.getElementById('result').innerHTML = '';
    }

    const dz = document.getElementById('dropzone');
    ['dragenter', 'dragover'].forEach(ev => dz.addEventListener(ev, e => { e.preventDefault(); dz.classList.add('drag'); }));
    ['dragleave', 'drop'].forEach(ev => dz.addEventListener(ev, e => { e.preventDefault(); dz.classList.remove('drag'); }));
    dz.addEventListener('drop', e => {
      photoSource = 'upload';
      const f = e.dataTransfer.files && e.dataTransfer.files[0];
      if (f) handleFile(f);
    });

    function requestGPS() {
      if (!navigator.geolocation) return;
      navigator.geolocation.getCurrentPosition(
        p => {
          coords = { lat: p.coords.latitude, lng: p.coords.longitude };
          document.getElementById('locText').textContent = `GPS: ${coords.lat.toFixed(3)}, ${coords.lng.toFixed(3)}`;
        },
        () => { document.getElementById('locText').textContent = 'GPS blocked — Pemulwuy NSW'; }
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

    async function snapAndCheck(forceAI = false) {
      const text = document.getElementById('query').value.trim();
      if (!text && !currentFile) {
        document.getElementById('status').textContent = 'Drop a photo or type an item name first.';
        return;
      }

      const payload = {
        category: document.getElementById('category').value,
        custom_niche: document.getElementById('customNiche').value.trim(),
        currency: document.getElementById('currency').value,
        query: text,
        enable_search: document.getElementById('enableSearch').checked,
        lat: coords.lat,
        lng: coords.lng
      };

      const useAI = forceAI || (!text && !!currentFile);
      if (useAI) {
        payload.image_base64 = currentFile ? await shrinkImage(currentFile) : '';
        document.getElementById('status').textContent = 'Running AI backup...';
        const r = await fetch('/api/analyze', {
          method: 'POST', headers: {'Content-Type': 'application/json'},
          body: JSON.stringify(payload)
        });
        const data = await r.json();
        finishResult(data, false);
      } else {
        document.getElementById('status').textContent = 'Fast check ($0)...';
        const r = await fetch('/api/lookup', {
          method: 'POST', headers: {'Content-Type': 'application/json'},
          body: JSON.stringify(payload)
        });
        const data = await r.json();
        finishResult(data, true);
      }
    }

    function finishResult(data, offerAI) {
      document.getElementById('status').textContent = '';
      if (data.error) {
        document.getElementById('result').innerHTML = `<div class="card status">${data.error}</div>`;
        return;
      }
      historyItems.unshift(data);
      historyItems = historyItems.slice(0, 30);
      localStorage.setItem('ps_hist', JSON.stringify(historyItems));
      updateHistCount();

      const stores = (data.nearby_stores || []).map(s => {
        const dist = s.distance_km !== null && s.distance_km !== undefined ? `~${s.distance_km} km` : 'Online';
        const map = s.maps_url ? ` · <a href="${s.maps_url}" target="_blank">Map</a>` : '';
        return `<li class="store-item"><a href="${s.url}" target="_blank">${s.store}</a><span class="status">${dist}${map}</span></li>`;
      }).join('');
      const price = (data.estimated_low || data.estimated_high)
        ? `${data.estimated_low || '?'} – ${data.estimated_high || '?'}`
        : 'Direct store check';

      document.getElementById('result').innerHTML = `
        <div class="card">
          <strong>${data.item_name || 'Item'}</strong> <span class="status">(${data.confidence || ''}${data.cached ? ' · cached' : ''})</span>
          <div style="margin:6px 0">Est. Price: <b>${price}</b></div>
          <div class="status">${data.notes || ''}</div>
          <ul class="store-list">${stores}</ul>
          ${offerAI ? '<button type="button" onclick="snapAndCheck(true)">Run AI Estimate</button>' : ''}
        </div>`;
    }

    function renderHistory() {
      document.getElementById('historyList').innerHTML = historyItems.length
        ? historyItems.map(x => `<div style="margin:6px 0">• ${x.item_name || 'Item'}</div>`).join('')
        : 'No scans yet.';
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

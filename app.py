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
      --muted: #8ea1c0;
      --radius: 20px;
      --pad: 18px;
      --maxw: 490px;
    }
    body[data-layout="laptop"] {
      --maxw: 920px;
      --pad: 22px;
    }
    body[data-theme="daylight"] {
      --bg: #edf2f8;
      --card: #ffffff;
      --surface: #f4f7fc;
      --border: #d5dfec;
      --text: #0f172a;
      --muted: #5a6980;
    }
    body[data-theme="amber"] {
      --bg: #120e0a;
      --card: #1b1510;
      --surface: #251d16;
      --border: #3c2f23;
      --text: #fbf6ef;
      --muted: #c2b19b;
    }
    body[data-theme="mint"] {
      --bg: #091412;
      --card: #10201d;
      --surface: #162b27;
      --border: #254640;
      --text: #ebfdf8;
      --muted: #94c4b8;
    }
    body.compact { --pad: 13px; }
    * { box-sizing: border-box; }
    body {
      margin: 0;
      min-height: 100vh;
      font-family: -apple-system, BlinkMacSystemFont, "SF Pro Display", "Inter", system-ui, sans-serif;
      background:
        radial-gradient(640px 320px at 20% -80px, color-mix(in srgb, var(--accent) 26%, transparent), transparent 70%),
        radial-gradient(520px 280px at 85% -60px, color-mix(in srgb, var(--accent-2) 20%, transparent), transparent 70%),
        var(--bg);
      color: var(--text);
      padding: 18px 14px 56px;
    }
    .wrap { max-width: var(--maxw); margin: 0 auto; transition: max-width 0.2s ease; }
    .header {
      display: flex;
      justify-content: space-between;
      align-items: center;
      gap: 10px;
      margin-bottom: 14px;
    }
    .brand { display: flex; align-items: center; gap: 10px; }
    .logo {
      width: 36px; height: 36px; border-radius: 12px;
      background: linear-gradient(135deg, var(--accent), var(--accent-2));
      color: var(--accent-ink); display: grid; place-items: center;
      font-weight: 900; font-size: 18px;
      box-shadow: 0 8px 22px color-mix(in srgb, var(--accent) 32%, transparent);
    }
    .title { margin: 0; font-size: 22px; font-weight: 850; letter-spacing: -0.03em; }
    .seg {
      display: inline-flex;
      background: var(--card);
      border: 1px solid var(--border);
      border-radius: 999px;
      padding: 3px;
      gap: 2px;
    }
    .seg button {
      background: transparent;
      border: none;
      color: var(--muted);
      padding: 6px 11px;
      border-radius: 999px;
      font-size: 12px;
      font-weight: 700;
      cursor: pointer;
    }
    .seg button.active {
      background: var(--surface);
      color: var(--text);
    }
    .topbar {
      display: flex;
      justify-content: space-between;
      align-items: center;
      gap: 8px;
      flex-wrap: wrap;
      margin-bottom: 12px;
    }
    .topbar-right { display: flex; gap: 8px; }
    .box {
      background: var(--card);
      border: 1px solid var(--border);
      border-radius: var(--radius);
      padding: var(--pad);
      box-shadow: 0 20px 50px rgba(0, 0, 0, 0.28);
    }
    .grid-main {
      display: grid;
      grid-template-columns: 1fr;
      gap: 14px;
    }
    body[data-layout="laptop"] .grid-main {
      grid-template-columns: 1.05fr 1fr;
      align-items: start;
    }
    .dropzone {
      border: 2px dashed color-mix(in srgb, var(--accent) 65%, var(--border));
      border-radius: calc(var(--radius) - 4px);
      background: var(--surface);
      padding: 34px 16px;
      text-align: center;
      cursor: pointer;
      margin-bottom: 12px;
      transition: border-color 0.15s ease, transform 0.15s ease;
    }
    .dropzone.drag { border-color: var(--accent); transform: translateY(-1px); }
    .drop-title { font-size: 18px; font-weight: 800; margin-bottom: 4px; }
    .drop-sub { font-size: 13px; color: var(--muted); }
    input[type="text"], input[type="color"], select, button {
      font-family: inherit;
      font-size: 14.5px;
      border-radius: calc(var(--radius) - 7px);
      border: 1px solid var(--border);
      background: var(--surface);
      color: var(--text);
      padding: 11px 13px;
      outline: none;
    }
    input[type="text"]:focus, select:focus { border-color: var(--accent); }
    .item-input { width: 100%; margin-bottom: 10px; }
    .row-3 {
      display: grid;
      grid-template-columns: repeat(3, 1fr);
      gap: 8px;
      margin-bottom: 10px;
    }
    button { cursor: pointer; font-weight: 700; }
    button:hover { border-color: var(--accent); }
    .btn-cam {
      background: color-mix(in srgb, var(--accent) 18%, var(--surface));
      border-color: color-mix(in srgb, var(--accent) 55%, var(--border));
    }
    .preview-wrap {
      display: none;
      position: relative;
      width: 82px;
      height: 82px;
      margin-bottom: 10px;
    }
    .preview-wrap img {
      width: 100%; height: 100%; object-fit: cover;
      border-radius: 12px; border: 1px solid var(--border);
    }
    .preview-x {
      position: absolute; top: -7px; right: -7px;
      width: 24px; height: 24px; padding: 0; border-radius: 999px;
      background: var(--card); color: var(--text);
      border: 1px solid var(--accent); font-size: 13px;
    }
    .cta {
      width: 100%;
      padding: 15px;
      font-size: 17px;
      font-weight: 850;
      border: none;
      border-radius: calc(var(--radius) - 4px);
      background: linear-gradient(135deg, var(--accent), var(--accent-2));
      color: var(--accent-ink);
      box-shadow: 0 10px 24px color-mix(in srgb, var(--accent) 28%, transparent);
    }
    .cta:hover { filter: brightness(1.06); }
    .status { margin-top: 10px; font-size: 13px; color: var(--muted); }
    .card {
      margin-top: 14px;
      background: var(--card);
      border: 1px solid var(--border);
      border-radius: var(--radius);
      padding: var(--pad);
    }
    body[data-layout="laptop"] .card-side { margin-top: 0; }
    .store-list { list-style: none; padding: 0; margin: 10px 0; display: grid; gap: 8px; }
    .store-item {
      display: flex;
      justify-content: space-between;
      align-items: center;
      gap: 10px;
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: 12px;
      padding: 10px 13px;
    }
    a { color: var(--accent); text-decoration: none; font-weight: 700; }
    a:hover { text-decoration: underline; }
    .meta-bar {
      display: flex;
      justify-content: space-between;
      align-items: center;
      gap: 8px;
      flex-wrap: wrap;
      margin-top: 12px;
      font-size: 12.5px;
      color: var(--muted);
    }
    .custom-grid {
      display: grid;
      grid-template-columns: repeat(2, 1fr);
      gap: 10px;
      margin: 12px 0;
    }
    .custom-field {
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: 12px;
      padding: 11px;
      display: flex;
      justify-content: space-between;
      align-items: center;
      gap: 10px;
      font-size: 13px;
    }
    .cam-modal {
      display: none;
      position: fixed;
      inset: 0;
      background: rgba(0, 0, 0, 0.82);
      z-index: 50;
      place-items: center;
      padding: 16px;
    }
    .cam-modal.open { display: grid; }
    .cam-sheet {
      width: 100%;
      max-width: 500px;
      background: var(--card);
      border: 1px solid var(--border);
      border-radius: 22px;
      padding: 16px;
    }
    .cam-sheet video {
      width: 100%;
      border-radius: 14px;
      background: #000;
      max-height: 62vh;
      object-fit: cover;
    }
    @media (max-width: 640px) {
      .custom-grid { grid-template-columns: 1fr; }
      body[data-layout="laptop"] .grid-main { grid-template-columns: 1fr; }
    }
  </style>
</head>
<body data-theme="obsidian" data-layout="phone">
  <div class="wrap">
    <div class="header">
      <div class="brand">
        <div class="logo">P</div>
        <h1 class="title">PriceSnap</h1>
      </div>
      <div class="seg" role="group" aria-label="View mode">
        <button id="modePhone" class="active" onclick="setLayout('phone')">Phone</button>
        <button id="modeLaptop" onclick="setLayout('laptop')">Laptop</button>
      </div>
    </div>

    <div class="topbar">
      <select id="currency" aria-label="Currency">
        <option value="AUD">Auto Currency (AUD)</option>
        <option value="AUD">AUD</option>
        <option value="USD">USD</option>
      </select>
      <div class="topbar-right">
        <button onclick="openView('customize')">Customize</button>
        <button id="histBtn" onclick="openView('history')">History (0)</button>
      </div>
    </div>

    <div id="view-scan" class="grid-main">
      <div class="box">
        <div id="dropzone" class="dropzone" onclick="pickUpload()">
          <div class="drop-title">Drag &amp; Drop Any Photo</div>
          <div class="drop-sub">Tap to upload or use Live Camera</div>
        </div>
        <input id="photoUpload" type="file" accept="image/*" style="display:none" onchange="handleFile(this.files[0], 'upload')">
        <input id="photoCamera" type="file" accept="image/*" capture="environment" style="display:none" onchange="handleFile(this.files[0], 'camera')">

        <input id="query" class="item-input" type="text" placeholder="Item name (e.g., RG Nu Gundam, ESP32, iPhone)...">

        <div class="row-3">
          <button type="button" class="btn-cam" onclick="openCamera()">Camera</button>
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

      <div id="result" class="card card-side">
        <div class="status" style="margin:0">Results &amp; closest AU stores appear here.</div>
      </div>
    </div>

    <div id="view-history" class="box" style="display:none">
      <div class="topbar"><strong>History</strong><button onclick="openView('scan')">Back to Scan</button></div>
      <div id="historyList" class="status">No scans yet.</div>
    </div>

    <div id="view-customize" class="box" style="display:none">
      <div class="topbar"><strong>Customize Studio</strong><button onclick="openView('scan')">Back to Scan</button></div>
      <div class="row-3">
        <button onclick="setTheme('obsidian')">Obsidian</button>
        <button onclick="setTheme('daylight')">Daylight</button>
        <button onclick="setTheme('amber')">Amber</button>
      </div>
      <div class="custom-grid">
        <div class="custom-field">
          <span>Accent Color</span>
          <input id="accentPicker" type="color" value="#38bdf8" onchange="setAccent(this.value)" style="padding:2px;width:48px;height:34px">
        </div>
        <div class="custom-field">
          <span>Corners</span>
          <input id="radiusRange" type="range" min="10" max="28" value="20" oninput="setRadius(this.value)">
        </div>
        <label class="custom-field">
          <span>Compact Cards</span>
          <input id="compactToggle" type="checkbox" onchange="setCompact(this.checked)">
        </label>
        <label class="custom-field">
          <span>Show Store Distances</span>
          <input id="distToggle" type="checkbox" checked onchange="setShowDist(this.checked)">
        </label>
      </div>
      <div class="row-3">
        <button onclick="setTheme('mint')">Mint</button>
        <button onclick="resetCustom()">Reset Defaults</button>
        <button onclick="openView('scan')">Done</button>
      </div>
      <input id="customNiche" class="item-input" type="text" placeholder="Optional niche tag (e.g., RG, ESP32)">
      <label class="status"><input type="checkbox" id="enableSearch"> Enable Live Web Check on AI backup</label>
    </div>
  </div>

  <div id="camModal" class="cam-modal" aria-hidden="true">
    <div class="cam-sheet">
      <div class="topbar"><strong>Live Camera</strong><button type="button" onclick="closeCamera()">Close</button></div>
      <video id="camVideo" autoplay playsinline muted></video>
      <div class="row-3" style="margin-top:12px;margin-bottom:0">
        <button type="button" class="cta" onclick="captureFrame()" style="grid-column:span 2;padding:12px">Capture Photo</button>
        <button type="button" onclick="switchFacing()">Flip</button>
      </div>
    </div>
  </div>

  <script>
    let coords = { lat: -33.808, lng: 150.916 };
    let currentFile = null;
    let photoSource = 'upload';
    let lastResult = null;
    let camStream = null;
    let facingMode = 'environment';
    let historyItems = JSON.parse(localStorage.getItem('ps_hist') || '[]');
    let showDistances = JSON.parse(localStorage.getItem('ps_dist') ?? 'true');

    function setLayout(mode) {
      document.body.setAttribute('data-layout', mode);
      document.getElementById('modePhone').classList.toggle('active', mode === 'phone');
      document.getElementById('modeLaptop').classList.toggle('active', mode === 'laptop');
      localStorage.setItem('ps_layout', mode);
    }
    setLayout(localStorage.getItem('ps_layout') || 'phone');

    function updateHistCount() {
      document.getElementById('histBtn').textContent = `History (${historyItems.length})`;
    }
    updateHistCount();

    function setTheme(t) {
      document.body.setAttribute('data-theme', t);
      localStorage.setItem('ps_theme', t);
    }
    function setAccent(hex) {
      document.documentElement.style.setProperty('--accent', hex);
      document.getElementById('accentPicker').value = hex;
      localStorage.setItem('ps_accent', hex);
    }
    function setRadius(px) {
      document.documentElement.style.setProperty('--radius', `${px}px`);
      document.getElementById('radiusRange').value = px;
      localStorage.setItem('ps_radius', px);
    }
    function setCompact(on) {
      document.body.classList.toggle('compact', !!on);
      document.getElementById('compactToggle').checked = !!on;
      localStorage.setItem('ps_compact', JSON.stringify(!!on));
    }
    function setShowDist(on) {
      showDistances = !!on;
      document.getElementById('distToggle').checked = showDistances;
      localStorage.setItem('ps_dist', JSON.stringify(showDistances));
      if (lastResult) finishResult(lastResult.data, lastResult.offerAI, true);
    }
    function resetCustom() {
      setTheme('obsidian'); setAccent('#38bdf8'); setRadius(20); setCompact(false); setShowDist(true); setLayout('phone');
    }

    setTheme(localStorage.getItem('ps_theme') || 'obsidian');
    setAccent(localStorage.getItem('ps_accent') || '#38bdf8');
    setRadius(localStorage.getItem('ps_radius') || '20');
    setCompact(JSON.parse(localStorage.getItem('ps_compact') || 'false'));
    setShowDist(showDistances);

    function openView(v) {
      document.getElementById('view-scan').style.display = v === 'scan' ? 'grid' : 'none';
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

    async function openCamera() {
      photoSource = 'camera';
      if (navigator.mediaDevices && navigator.mediaDevices.getUserMedia) {
        try {
          stopCameraStream();
          camStream = await navigator.mediaDevices.getUserMedia({ video: { facingMode }, audio: false });
          document.getElementById('camVideo').srcObject = camStream;
          document.getElementById('camModal').classList.add('open');
          return;
        } catch (_) {}
      }
      const el = document.getElementById('photoCamera');
      el.value = '';
      el.click();
    }

    function switchFacing() {
      facingMode = facingMode === 'environment' ? 'user' : 'environment';
      openCamera();
    }

    function stopCameraStream() {
      if (camStream) { camStream.getTracks().forEach(t => t.stop()); camStream = null; }
    }

    function closeCamera() {
      stopCameraStream();
      document.getElementById('camModal').classList.remove('open');
    }

    function captureFrame() {
      const video = document.getElementById('camVideo');
      const canvas = document.createElement('canvas');
      canvas.width = video.videoWidth || 800;
      canvas.height = video.videoHeight || 600;
      canvas.getContext('2d').drawImage(video, 0, 0, canvas.width, canvas.height);
      canvas.toBlob(blob => {
        if (!blob) return;
        const file = new File([blob], `snap-${Date.now()}.jpg`, { type: 'image/jpeg' });
        handleFile(file, 'camera');
        closeCamera();
      }, 'image/jpeg', 0.85);
    }

    function handleFile(file, src = 'upload') {
      if (!file) return;
      currentFile = file;
      photoSource = src;
      document.getElementById('previewImg').src = URL.createObjectURL(file);
      document.getElementById('previewWrap').style.display = 'block';
      document.getElementById('status').textContent = src === 'camera' ? `Camera: ${file.name}` : `Uploaded: ${file.name}`;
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
      document.getElementById('result').innerHTML = '<div class="status" style="margin:0">Results &amp; closest AU stores appear here.</div>';
    }

    const dz = document.getElementById('dropzone');
    ['dragenter', 'dragover'].forEach(ev => dz.addEventListener(ev, e => { e.preventDefault(); dz.classList.add('drag'); }));
    ['dragleave', 'drop'].forEach(ev => dz.addEventListener(ev, e => { e.preventDefault(); dz.classList.remove('drag'); }));
    dz.addEventListener('drop', e => {
      const f = e.dataTransfer.files && e.dataTransfer.files[0];
      if (f) handleFile(f, 'upload');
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
        document.getElementById('status').textContent = 'Drop a photo, snap with Camera, or type an item first.';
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
        finishResult(await r.json(), false);
      } else {
        document.getElementById('status').textContent = 'Fast check ($0)...';
        const r = await fetch('/api/lookup', {
          method: 'POST', headers: {'Content-Type': 'application/json'},
          body: JSON.stringify(payload)
        });
        finishResult(await r.json(), true);
      }
    }

    function finishResult(data, offerAI, skipSave = false) {
      document.getElementById('status').textContent = '';
      if (data.error) {
        document.getElementById('result').innerHTML = `<div class="status" style="margin:0">${data.error}</div>`;
        return;
      }
      lastResult = { data, offerAI };
      if (!skipSave) {
        historyItems.unshift(data);
        historyItems = historyItems.slice(0, 30);
        localStorage.setItem('ps_hist', JSON.stringify(historyItems));
        updateHistCount();
      }

      const stores = (data.nearby_stores || []).map(s => {
        const dist = showDistances
          ? (s.distance_km !== null && s.distance_km !== undefined ? `~${s.distance_km} km` : 'Online')
          : 'Store link';
        const map = s.maps_url ? ` · <a href="${s.maps_url}" target="_blank">Map</a>` : '';
        return `<li class="store-item"><a href="${s.url}" target="_blank">${s.store}</a><span class="status" style="margin:0">${dist}${map}</span></li>`;
      }).join('');
      const price = (data.estimated_low || data.estimated_high)
        ? `${data.estimated_low || '?'} – ${data.estimated_high || '?'}`
        : 'Direct store check';

      document.getElementById('result').innerHTML = `
        <strong>${data.item_name || 'Item'}</strong> <span class="status">(${data.confidence || ''}${data.cached ? ' · cached' : ''})</span>
        <div style="margin:8px 0">Est. Price: <b>${price}</b></div>
        <div class="status" style="margin:0 0 8px">${data.notes || ''}</div>
        <ul class="store-list">${stores}</ul>
        ${offerAI ? '<button type="button" onclick="snapAndCheck(true)">Run AI Estimate</button>' : ''}`;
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

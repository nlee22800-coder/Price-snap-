import base64, hashlib, json, math, os, re, time
from functools import lru_cache
from urllib.parse import quote_plus
from flask import Flask, jsonify, render_template_string, request
from google import genai
from google.genai import types

app = Flask(__name__)
MODEL = os.environ.get("GEMINI_MODEL", "gemini-2.5-flash")
TTL = int(os.environ.get("PRICESNAP_CACHE_TTL", "21600"))
CACHE: dict[str, tuple[float, dict]] = {}

HUBS = {
    "pharmacy": [
        ("Chemist Warehouse (AU)", -33.873, 151.207, "https://www.chemistwarehouse.com.au/search?searchtext={q}"),
        ("Priceline (AU)", -33.871, 151.206, "https://www.priceline.com.au/search?q={q}"),
        ("Coles (AU)", None, None, "https://www.coles.com.au/search?q={q}"),
        ("Woolworths (AU)", None, None, "https://www.woolworths.com.au/shop/search/products?searchTerm={q}"),
    ],
    "gunpla": [
        ("Hobbyco (AU)", -33.873, 151.207, "https://www.hobbyco.com.au/search?q={q}"),
        ("Frontline Hobbies (AU)", None, None, "https://www.frontlinehobbies.com.au/catalogsearch/result/?q={q}"),
        ("Mecha Express (AU)", None, None, "https://mechaexpress.com/search?q={q}"),
        ("Amazon AU", None, None, "https://www.amazon.com.au/s?k={q}"),
    ],
    "electronics": [
        ("Jaycar (AU)", -33.874, 151.208, "https://www.jaycar.com.au/search?q={q}"),
        ("Core Electronics (AU)", None, None, "https://core-electronics.com.au/catalogsearch/result/?q={q}"),
        ("Altronics (AU)", None, None, "https://www.altronics.com.au/search/?q={q}"),
        ("eBay AU", None, None, "https://www.ebay.com.au/sch/i.html?_nkw={q}"),
    ],
    "phone": [
        ("JB Hi-Fi (AU)", -33.872, 151.206, "https://www.jbhifi.com.au/search?query={q}"),
        ("Apple AU", None, None, "https://www.apple.com/au/search/{q}"),
        ("Amazon AU", None, None, "https://www.amazon.com.au/s?k={q}"),
        ("eBay AU", None, None, "https://www.ebay.com.au/sch/i.html?_nkw={q}"),
    ],
    "tech": [
        ("JB Hi-Fi (AU)", -33.872, 151.206, "https://www.jbhifi.com.au/search?query={q}"),
        ("Officeworks (AU)", -33.876, 151.205, "https://www.officeworks.com.au/shop/officeworks/search?q={q}"),
        ("Amazon AU", None, None, "https://www.amazon.com.au/s?k={q}"),
        ("eBay AU", None, None, "https://www.ebay.com.au/sch/i.html?_nkw={q}"),
    ],
    "general": [
        ("Google Shopping AU", None, None, "https://www.google.com/search?tbm=shop&q={q}"),
        ("Amazon AU", None, None, "https://www.amazon.com.au/s?k={q}"),
        ("eBay AU", None, None, "https://www.ebay.com.au/sch/i.html?_nkw={q}"),
        ("Kmart AU", None, None, "https://www.kmart.com.au/search/?text={q}"),
    ],
}

DEFAULTS = {
    "pharmacy": (12, "Generic / Store-brand", 7),
    "gunpla": (55, "Entry / HG kit bundle", 32),
    "electronics": (22, "Generic breakout pack", 11),
    "phone": (699, "Previous-gen / Refurbished phone", 449),
    "tech": (140, "Refurbished prev-gen", 95),
    "general": (25, "Plain everyday version", 14),
}

RES = {
    "pharmacy": re.compile(r"\b(balm|paw\s*paw|lip|cream|lotion|sunscreen|pharmacy|vitamin|ozanic|lucas)\b", re.I),
    "gunpla": re.compile(r"\b(gundam|gunpla|bandai|hg|rg|mg|pg|zaku|nippers)\b", re.I),
    "electronics": re.compile(r"\b(esp32|esp8266|arduino|resistor|led|breadboard|sensor|buzzer|pcb|solder)\b", re.I),
    "phone": re.compile(r"\b(iphone|galaxy\s*s|pixel|smartphone|mobile\s*phone|handset)\b", re.I),
    "tech": re.compile(r"\b(ipad|macbook|laptop|headphones|earbuds|monitor|ssd|keyboard|mouse|switch)\b", re.I),
}


def detect_hub(text: str, cat: str) -> str:
    cat = (cat or "general").lower()
    if cat in HUBS and cat != "general":
        return cat
    return next((k for k, r in RES.items() if r.search(text)), "general")


def km(lat1, lon1, lat2, lon2):
    p1, p2 = math.radians(lat1), math.radians(lat2)
    a = math.sin(math.radians(lat2 - lat1) / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(math.radians(lon2 - lon1) / 2) ** 2
    return round(12742 * math.asin(math.sqrt(a)), 1)


def price_str(val, curr, fallback):
    if isinstance(val, (int, float)) and not isinstance(val, bool):
        n = float(val)
    else:
        m = re.search(r"(\d+(?:\.\d+)?)", str(val or "").replace(",", ""))
        n = float(m.group(1)) if m else float(fallback)
    return f"{curr} ${int(n) if n.is_integer() else round(n, 2)}"


def stores_for(query: str, cat: str, niche: str, lat, lng):
    term = f"{query} {niche}".strip() if niche else query
    hub = detect_hub(term, cat)
    q, rows = quote_plus(term), []
    for name, slat, slng, tpl in HUBS[hub]:
        d = km(lat, lng, slat, slng) if (lat is not None and lng is not None and slat is not None) else None
        rows.append({
            "store": name,
            "distance_km": d,
            "url": tpl.format(q=q),
            "maps_url": f"https://www.google.com/maps/search/?api=1&query={quote_plus(name)}" if d is not None else None,
        })
    rows.sort(key=lambda x: (x["distance_km"] is None, x["distance_km"] or 9e9))
    return hub, rows


def alt_for(hub: str, curr: str, parsed: dict):
    _, def_name, def_alt_price = DEFAULTS[hub]
    name = (parsed.get("cheaper_alternative_name") or def_name).strip()
    return {
        "name": name,
        "price": price_str(parsed.get("cheaper_alternative_price"), curr, def_alt_price),
        "url": f"https://www.google.com/search?tbm=shop&q={quote_plus(name + ' ' + curr)}",
    }


@lru_cache(maxsize=1)
def client():
    k = os.environ.get("GEMINI_API_KEY")
    return genai.Client(api_key=k) if k else genai.Client()


def opt_float(v):
    try:
        return float(v) if v not in (None, "") else None
    except (TypeError, ValueError):
        return None


@app.post("/api/lookup")
def lookup():
    d = request.get_json(silent=True) or {}
    q = (d.get("query") or "").strip()[:160]
    if not q:
        return jsonify({"error": "Type an item name or snap a photo first."}), 400
    cat = (d.get("category") or "general").lower()
    niche = (d.get("custom_niche") or "").strip()[:60]
    curr = (d.get("currency") or "AUD").upper()
    cond = (d.get("condition") or "New").strip()
    hub, stores = stores_for(q, cat, niche, opt_float(d.get("lat")), opt_float(d.get("lng")))
    key = hashlib.sha256(f"{cat}|{niche.lower()}|{q.lower()}|{curr}|{cond.lower()}".encode()).hexdigest()
    cached = CACHE.get(key)
    p = cached[1] if cached else {}
    def_p = DEFAULTS[hub][0]
    return jsonify({
        "hub": hub,
        "cached": bool(cached and time.time() - cached[0] < TTL),
        "ai_used": bool(p.get("ai_used")),
        "warning": "",
        "item_name": p.get("item_name") or q,
        "confidence": p.get("confidence") or "Text Hub Match",
        "deal_tag": p.get("deal_tag") or f"{cond} Check",
        "exact_price": p.get("exact_price") or price_str(def_p, curr, def_p),
        "summary_paragraph": p.get("summary_paragraph") or f"Routed {q} ({cond}) to {hub} storefronts. Tap AI Estimate for model-specific pricing and specs.",
        "specs_fit": p.get("specs_fit") or "Verify storage/capacity, carrier lock, and condition photos before buying.",
        "notes": p.get("notes") or ["Check seller warranty and return window.", "Compare local pickup vs insured shipping."],
        "cheaper_alternative": alt_for(hub, curr, p),
        "nearby_stores": stores,
    })


@app.post("/api/analyze")
def analyze():
    d = request.get_json(silent=True) or {}
    q = (d.get("query") or "").strip()[:160]
    img = (d.get("image_base64") or "").strip()
    if not q and not img:
        return jsonify({"error": "Snap a photo or type an item first."}), 400
    cat = (d.get("category") or "general").lower()
    niche = (d.get("custom_niche") or "").strip()[:60]
    curr = (d.get("currency") or "AUD").upper()
    cond = (d.get("condition") or "New").strip()
    img_hash = hashlib.sha256(img.encode()).hexdigest()[:16] if img else "noimg"
    key = hashlib.sha256(f"{cat}|{niche.lower()}|{q.lower()}|{curr}|{cond.lower()}|{img_hash}".encode()).hexdigest()
    hub, stores = stores_for(q or cat, cat, niche, opt_float(d.get("lat")), opt_float(d.get("lng")))
    hit = CACHE.get(key)
    if hit and time.time() - hit[0] < TTL:
        out = dict(hit[1])
        hub, stores = stores_for(out.get("item_name") or q or cat, cat, niche, opt_float(d.get("lat")), opt_float(d.get("lng")))
        out.update({"cached": True, "hub": hub, "nearby_stores": stores})
        return jsonify(out)

    prompt = (
        f"Identify the exact item in the image/query for {curr} ({cond} condition, hub={hub}, niche={niche or 'none'}). "
        f"Query hint: {q or 'none'}. Return strict JSON with: "
        "item_name (exact brand + model, e.g. 'iPhone 15 Pro 128GB'), confidence (High|Medium|Low), "
        "deal_tag (Great Value|Fair Price|Pricey), exact_price (realistic numeric price in currency), "
        "summary_paragraph (3 sentences on model, condition, and market value), "
        "specs_fit (2 sentences on key specs, materials, and compatibility), "
        "notes (array of 3 short buyer checks), cheaper_alternative_name, cheaper_alternative_price (number)."
    )
    contents = [prompt]
    if img:
        contents.append(types.Part.from_bytes(data=base64.b64decode(img.split(",", 1)[-1]), mime_type="image/jpeg"))

    try:
        cfg = types.GenerateContentConfig(
            response_mime_type="application/json",
            tools=[types.Tool(google_search=types.GoogleSearch())] if d.get("enable_search") else None,
            max_output_tokens=700,
        )
        resp = client().models.generate_content(model=MODEL, contents=contents, config=cfg)
        p = json.loads(resp.text or "{}")
    except Exception as e:
        err_txt = str(e)
        is_quota = "429" in err_txt or "RESOURCE_EXHAUSTED" in err_txt
        reason = "Gemini quota reached (429). Retry AI or check billing." if is_quota else f"AI scan failed: {err_txt[:140]}"
        return jsonify({
            "quota_limited": is_quota,
            "ai_used": False,
            "cached": False,
            "warning": reason,
            "hub": hub,
            "item_name": q or "AI scan unavailable",
            "confidence": "Unverified",
            "deal_tag": "Retry AI",
            "exact_price": "—",
            "summary_paragraph": "No fake price was generated because AI could not identify the item. Use the store links below or tap Retry AI once quota resets.",
            "specs_fit": "Confirm exact model, storage, and battery/hardware health before buying.",
            "notes": ["Check GEMINI_API_KEY / quota on Render.", "Search the exact model on JB Hi-Fi or eBay AU."],
            "cheaper_alternative": alt_for(hub, curr, {}),
            "nearby_stores": stores,
        }), 200

    name = (p.get("item_name") or q or "Identified Item").strip()
    hub, stores = stores_for(name, cat, niche, opt_float(d.get("lat")), opt_float(d.get("lng")))
    def_p = DEFAULTS[hub][0]
    res = {
        "quota_limited": False,
        "ai_used": True,
        "cached": False,
        "warning": "",
        "hub": hub,
        "item_name": name,
        "confidence": p.get("confidence") or "AI Estimate",
        "deal_tag": p.get("deal_tag") or "Fair Price",
        "exact_price": price_str(p.get("exact_price"), curr, def_p),
        "summary_paragraph": p.get("summary_paragraph") or "",
        "specs_fit": p.get("specs_fit") or "Verify exact variant and fit.",
        "notes": (p.get("notes") if isinstance(p.get("notes"), list) else ["Check recent buyer reviews."])[:3],
        "cheaper_alternative": alt_for(hub, curr, p),
        "nearby_stores": stores,
    }
    CACHE[key] = (time.time(), res)
    return jsonify(res)


HTML = """<!doctype html><html lang="en"><head><meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover"><title>PriceSnap</title><style>
:root{--bg:#070a10;--card:#0f1522;--surface:#151d2e;--border:#24314a;--accent:#38bdf8;--accent-2:#818cf8;--ink:#04121f;--text:#f3f7ff;--muted:#9cb0ce;--radius:16px;--pad:18px;--fs:15.5px}
body[data-theme="daylight"]{--bg:#edf2f8;--card:#fff;--surface:#f4f7fc;--border:#d5dfec;--text:#0f172a;--muted:#5a6980}
body[data-theme="amber"]{--bg:#120e0a;--card:#1b1510;--surface:#251d16;--border:#3c2f23;--text:#fbf6ef;--muted:#c2b19b}
body[data-theme="mint"]{--bg:#091412;--card:#10201d;--surface:#162b27;--border:#254640;--text:#ebfdf8;--muted:#94c4b8}
body.compact{--pad:12px}
body.large-text{--fs:17.5px}
*{box-sizing:border-box;min-width:0}
html,body{min-height:100%;margin:0}
body{font-family:-apple-system,BlinkMacSystemFont,"SF Pro Display",system-ui,sans-serif;background:var(--bg);color:var(--text);padding:14px 16px;display:flex;flex-direction:column;font-size:var(--fs)}
.wrap{width:100%;flex:1;display:flex;flex-direction:column;gap:12px;margin:0 auto}
body[data-layout="phone"] .wrap{max-width:580px}
.welcome{flex:1;display:flex;align-items:center;justify-content:center;text-align:center;padding:24px}
.welcome-inner{max-width:620px;display:flex;flex-direction:column;align-items:center;gap:16px}
.welcome-title{margin:0;font-size:clamp(34px,6vw,52px);line-height:1.06;font-weight:900}
.start-btn{padding:14px 32px;font-size:17px;font-weight:850;border:none;border-radius:999px;background:linear-gradient(135deg,var(--accent),var(--accent-2));color:var(--ink);cursor:pointer}
.header,.topbar,.meta-bar,.res-head,.alt-line{display:flex;justify-content:space-between;align-items:center;gap:10px;flex-wrap:wrap}
.brand,.controls-row,.price-row,.action-strip{display:flex;align-items:center;gap:8px;flex-wrap:wrap}
.logo{width:36px;height:36px;border-radius:10px;background:linear-gradient(135deg,var(--accent),var(--accent-2));color:var(--ink);display:grid;place-items:center;font-weight:900}
.title{margin:0;font-size:22px;font-weight:850}
.seg{display:inline-flex;background:var(--card);border:1px solid var(--border);border-radius:999px;padding:3px;gap:2px}
.seg button{background:none;border:none;color:var(--muted);padding:6px 12px;border-radius:999px;font-size:13px;font-weight:700}
.seg button.active{background:var(--surface);color:var(--text)}
.main-grid{display:grid;grid-template-columns:1fr;gap:14px;flex:1;align-items:start}
body[data-layout="laptop"] .main-grid{grid-template-columns:minmax(0,1fr) minmax(0,1.15fr)}
.box,.card{background:var(--card);border:1px solid var(--border);border-radius:var(--radius);padding:var(--pad);display:flex;flex-direction:column;gap:12px}
.stage{position:relative;height:310px;border:2px dashed color-mix(in srgb,var(--accent) 60%,var(--border));border-radius:calc(var(--radius) - 4px);background:var(--surface);overflow:hidden;display:flex;flex-direction:column;align-items:center;justify-content:center;text-align:center;padding:16px;cursor:pointer}
.stage:fullscreen,.stage:-webkit-full-screen,.stage.cam-fake-fs{position:fixed;inset:0;width:100vw;height:100dvh;z-index:9999;border-radius:0;border:none;background:#000}
body[data-layout="phone"] .stage{height:240px}
.stage.live{cursor:default;padding:0;border-style:solid;border-color:var(--accent)}
.stage video,.stage img.stage-photo{position:absolute;inset:0;width:100%;height:100%;object-fit:cover;display:none}
.stage.live video,.stage.has-photo img.stage-photo{display:block}
.stage.live .stage-placeholder{display:none}
.stage.has-photo .stage-placeholder{position:relative;z-index:2;background:rgba(7,10,16,.72);padding:10px 14px;border-radius:12px}
.cam-controls{display:none;position:absolute;left:12px;right:12px;bottom:16px;z-index:3;justify-content:center;gap:8px;flex-wrap:wrap}
.stage.live .cam-controls{display:flex}
input,select,button{font-family:inherit;font-size:13.5px;border-radius:calc(var(--radius) - 6px);border:1px solid var(--border);background:var(--surface);color:var(--text);padding:9px 12px;outline:none}
button{cursor:pointer;font-weight:700}
button:hover,button.active-btn{border-color:var(--accent)}
button.active-btn{background:color-mix(in srgb,var(--accent) 18%,var(--surface))}
.row-2,.row-3,.custom-grid{display:grid;grid-template-columns:repeat(3,1fr);gap:8px}
.row-2{grid-template-columns:repeat(2,1fr)}
.custom-grid{grid-template-columns:repeat(2,1fr);margin:8px 0}
.custom-field{background:var(--surface);border:1px solid var(--border);border-radius:10px;padding:10px;display:flex;justify-content:space-between;align-items:center;font-size:13px}
.cta{width:100%;padding:12px 16px;font-size:15.5px;font-weight:850;border:none;border-radius:calc(var(--radius) - 5px);background:linear-gradient(135deg,var(--accent),var(--accent-2));color:var(--ink)}
.cam-controls .cta{width:auto;padding:9px 16px;font-size:14px}
.status,.muted{font-size:13.5px;color:var(--muted)}
.warn{background:rgba(245,158,11,.14);border:1px solid rgba(245,158,11,.45);color:#fde68a;padding:10px 12px;border-radius:10px;font-size:13.5px}
.price-hero{font-size:30px;font-weight:900;color:var(--accent)}
.deal-pill{font-size:13px;font-weight:800;padding:5px 12px;border-radius:999px;background:color-mix(in srgb,var(--accent) 18%,var(--surface));border:1px solid color-mix(in srgb,var(--accent) 55%,var(--border))}
.para{line-height:1.68;margin:0}
.spec-strip{border-left:3px solid var(--accent);padding:4px 0 4px 14px;line-height:1.6}
.notes-list{margin:0;padding-left:20px;line-height:1.6;color:var(--muted)}
.alt-line{padding-top:8px;border-top:1px solid var(--border)}
.store-links{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:10px}
.store-link-btn{display:flex;justify-content:space-between;align-items:center;gap:8px;padding:13px 14px;border-radius:12px;background:color-mix(in srgb,var(--accent) 12%,var(--surface));border:1.5px solid color-mix(in srgb,var(--accent) 50%,var(--border));color:var(--text);text-decoration:none;font-size:14.5px;font-weight:800}
.store-link-btn:hover{background:color-mix(in srgb,var(--accent) 22%,var(--surface));border-color:var(--accent);color:var(--accent)}
a{color:var(--accent);text-decoration:none;font-weight:700}
.empty-result{min-height:280px;display:flex;align-items:center;justify-content:center;text-align:center;color:var(--muted);border-top:1px solid var(--border);border-bottom:1px solid var(--border);padding:28px 16px}
@media(max-width:820px){body[data-layout="laptop"] .main-grid{grid-template-columns:1fr}.custom-grid,.store-links,.row-3,.row-2{grid-template-columns:1fr}}
</style></head>
<body data-theme="obsidian" data-layout="laptop"><div class="wrap">
  <div id="view-welcome" class="welcome"><div class="welcome-inner">
    <div class="muted">PriceSnap</div>
    <h1 class="welcome-title">Welcome to PriceSnap</h1>
    <p class="muted" style="font-size:17px;line-height:1.65;margin:0">Snap any item, identify models with AI, check realistic pricing, read specs &amp; fit, and open store links.</p>
    <button class="start-btn" onclick="enterApp()">Start</button>
  </div></div>

  <div id="app-shell" style="display:none;flex:1;flex-direction:column;gap:12px">
    <div class="header">
      <div class="brand"><div class="logo">P</div><h1 class="title">PriceSnap</h1></div>
      <div class="controls-row">
        <button onclick="openWelcome()">Welcome</button>
        <select id="currency"><option value="AUD">AUD</option><option value="USD">USD</option></select>
        <div class="seg"><button id="modePhone" onclick="setLayout('phone')">Phone</button><button id="modeLaptop" class="active" onclick="setLayout('laptop')">Laptop</button></div>
        <button onclick="openView('customize')">Customize</button>
        <button id="histBtn" onclick="openView('history')">History (0)</button>
      </div>
    </div>

    <div id="view-scan" class="main-grid">
      <div class="box">
        <div id="stage" class="stage" onclick="onStageClick()">
          <video id="camVideo" autoplay playsinline muted></video>
          <img id="stagePhoto" class="stage-photo" alt="Selected item">
          <div class="stage-placeholder"><div style="font-size:18px;font-weight:800" id="stageTitle">Drag &amp; Drop Any Photo</div><div class="muted" id="stageSub">Tap to upload or open Camera</div></div>
          <div class="cam-controls" onclick="event.stopPropagation()">
            <button class="cta" onclick="captureFrame()">Snap</button>
            <button onclick="switchFacing()">Flip</button>
            <button id="camFsBtn" onclick="toggleCamFS()">Fullscreen Cam</button>
            <button onclick="closeCamera()">Close</button>
          </div>
        </div>
        <input id="photoUpload" type="file" accept="image/*" style="display:none" onchange="handleFile(this.files[0])">
        <input id="query" type="text" placeholder="Item name (optional if snapping a photo)">
        <div class="row-2">
          <select id="category"><option value="general">Auto Hub</option><option value="phone">Phones</option><option value="tech">Tech</option><option value="electronics">Electronics</option><option value="gunpla">Gunpla</option><option value="pharmacy">Pharmacy</option></select>
          <select id="condition"><option value="New">New</option><option value="Refurbished">Refurbished</option><option value="Used">Used</option></select>
        </div>
        <div class="row-3"><button onclick="openCamera()">Camera</button><button onclick="pickUpload()">Upload</button><button onclick="clearAll()">Clear</button></div>
        <button class="cta" onclick="snapAndCheck(0)">Snap &amp; Check</button>
        <div id="status" class="status"></div>
        <div class="meta-bar"><span id="locText">Location not set</span><button style="padding:5px 10px" onclick="requestGPS(true)">GPS</button></div>
      </div>
      <div id="result" class="card"><div class="empty-result">Snap a photo or type an item to see AI identification, pricing, specs &amp; fit, cheaper swap, and store links.</div></div>
    </div>

    <div id="view-history" class="box" style="display:none"><div class="topbar"><strong>History</strong><button onclick="openView('scan')">Back</button></div><div id="historyList" class="status">No scans yet.</div></div>
    <div id="view-customize" class="box" style="display:none">
      <div class="topbar"><strong>Customize</strong><button onclick="openView('scan')">Back</button></div>
      <div class="row-3"><button onclick="setTheme('obsidian')">Obsidian</button><button onclick="setTheme('daylight')">Daylight</button><button onclick="setTheme('amber')">Amber</button></div>
      <div class="row-3"><button onclick="setTheme('mint')">Mint</button><button onclick="resetCustom()">Reset</button><button onclick="openView('scan')">Done</button></div>
      <div class="custom-grid">
        <div class="custom-field"><span>Accent</span><input id="accentPicker" type="color" value="#38bdf8" onchange="setAccent(this.value)" style="padding:2px;width:44px;height:30px"></div>
        <div class="custom-field"><span>Corners</span><input id="radiusRange" type="range" min="10" max="28" value="16" oninput="setRadius(this.value)"></div>
        <label class="custom-field"><span>Compact</span><input id="compactToggle" type="checkbox" onchange="setCompact(this.checked)"></label>
        <label class="custom-field"><span>Large Text</span><input id="largeToggle" type="checkbox" onchange="setLarge(this.checked)"></label>
        <label class="custom-field"><span>Distances</span><input id="distToggle" type="checkbox" checked onchange="setShowDist(this.checked)"></label>
        <label class="custom-field"><span>Web Grounding</span><input id="enableSearch" type="checkbox"></label>
      </div>
      <input id="customNiche" type="text" placeholder="Optional niche tag (e.g. unlocked, 256GB)">
    </div>
  </div>
</div><script>
let coords={lat:null,lng:null},file=null,last=null,stream=null,facing='environment',fakeFS=false;
let hist=JSON.parse(localStorage.getItem('ps_hist')||'[]'),saved=JSON.parse(localStorage.getItem('ps_saved')||'[]'),showDist=JSON.parse(localStorage.getItem('ps_dist')??'true');
const enterApp=()=>{view('welcome',0);document.getElementById('app-shell').style.display='flex'};
const openWelcome=()=>{closeCamera();document.getElementById('app-shell').style.display='none';document.getElementById('view-welcome').style.display='flex'};
const view=(id,on)=>document.getElementById('view-'+id).style.display=on?'block':'none';
function openView(v){if(v!=='scan')stopCam();document.getElementById('view-scan').style.display=v==='scan'?'grid':'none';view('history',v==='history');view('customize',v==='customize');if(v==='history')renderHist()}
function syncFS(){const s=stage,on=(document.fullscreenElement||document.webkitFullscreenElement)===s||fakeFS;camFsBtn.textContent=on?'Exit Cam FS':'Fullscreen Cam';camFsBtn.classList.toggle('active-btn',on)}
async function toggleCamFS(){const el=document.fullscreenElement||document.webkitFullscreenElement;if(el===stage||fakeFS){fakeFS=false;stage.classList.remove('cam-fake-fs');if(el===stage)try{await(document.exitFullscreen?.()||document.webkitExitFullscreen?.())}catch(_){}}else{try{if(stage.requestFullscreen)await stage.requestFullscreen();else if(stage.webkitRequestFullscreen)await stage.webkitRequestFullscreen();else{fakeFS=true;stage.classList.add('cam-fake-fs')}}catch(_){fakeFS=true;stage.classList.add('cam-fake-fs')}}syncFS()}
document.addEventListener('fullscreenchange',syncFS);document.addEventListener('webkitfullscreenchange',syncFS);
function setLayout(m){document.body.setAttribute('data-layout',m);modePhone.classList.toggle('active',m==='phone');modeLaptop.classList.toggle('active',m==='laptop');localStorage.setItem('ps_layout',m)}
setLayout(localStorage.getItem('ps_layout')||(innerWidth>=820?'laptop':'phone'));
const updHist=()=>histBtn.textContent=`History (${hist.length})`;updHist();
const setTheme=t=>{document.body.setAttribute('data-theme',t);localStorage.setItem('ps_theme',t)};
const setAccent=h=>{document.documentElement.style.setProperty('--accent',h);accentPicker.value=h;localStorage.setItem('ps_accent',h)};
const setRadius=p=>{document.documentElement.style.setProperty('--radius',p+'px');radiusRange.value=p;localStorage.setItem('ps_radius',p)};
const setCompact=o=>{document.body.classList.toggle('compact',!!o);compactToggle.checked=!!o;localStorage.setItem('ps_compact',JSON.stringify(!!o))};
const setLarge=o=>{document.body.classList.toggle('large-text',!!o);largeToggle.checked=!!o;localStorage.setItem('ps_large',JSON.stringify(!!o))};
function setShowDist(o){showDist=!!o;distToggle.checked=showDist;localStorage.setItem('ps_dist',JSON.stringify(showDist));if(last)finish(last.d,last.ai,1)}
function resetCustom(){setTheme('obsidian');setAccent('#38bdf8');setRadius(16);setCompact(0);setLarge(0);setShowDist(1);setLayout('laptop')}
setTheme(localStorage.getItem('ps_theme')||'obsidian');setAccent(localStorage.getItem('ps_accent')||'#38bdf8');setRadius(localStorage.getItem('ps_radius')||'16');setCompact(JSON.parse(localStorage.getItem('ps_compact')||'false'));setLarge(JSON.parse(localStorage.getItem('ps_large')||'false'));setShowDist(showDist);
function onStageClick(){if(!stage.classList.contains('live'))pickUpload()}
function pickUpload(){closeCamera();photoUpload.value='';photoUpload.click()}
async function openCamera(){if(navigator.mediaDevices?.getUserMedia){try{stopCam();stream=await navigator.mediaDevices.getUserMedia({video:{facingMode:facing},audio:false});camVideo.srcObject=stream;stage.classList.remove('has-photo');stage.classList.add('live');status.textContent='Live camera active';return}catch(_){}}photoUpload.click()}
const switchFacing=()=>{facing=facing==='environment'?'user':'environment';openCamera()};
const stopCam=()=>{if(stream){stream.getTracks().forEach(t=>t.stop());stream=null}};
async function closeCamera(){fakeFS=false;stage.classList.remove('cam-fake-fs','live');if((document.fullscreenElement||document.webkitFullscreenElement)===stage)try{await(document.exitFullscreen?.()||document.webkitExitFullscreen?.())}catch(_){}stopCam();syncFS()}
function captureFrame(){const c=document.createElement('canvas');c.width=camVideo.videoWidth||800;c.height=camVideo.videoHeight||600;c.getContext('2d').drawImage(camVideo,0,0,c.width,c.height);c.toBlob(b=>{if(!b)return;closeCamera();handleFile(new File([b],`snap-${Date.now()}.jpg`,{type:'image/jpeg'}))},'image/jpeg',.82)}
function handleFile(f){if(!f)return;file=f;stagePhoto.src=URL.createObjectURL(f);stage.classList.add('has-photo');stageTitle.textContent='Selected Photo';stageSub.textContent=f.name;status.textContent='Ready: '+f.name}
function clearAll(){closeCamera();file=null;last=null;query.value='';stage.classList.remove('has-photo');stageTitle.textContent='Drag & Drop Any Photo';stageSub.textContent='Tap to upload or open Camera';status.textContent='';result.innerHTML='<div class="empty-result">Snap a photo or type an item to see AI identification, pricing, specs &amp; fit, cheaper swap, and store links.</div>'}
['dragenter','dragover'].forEach(e=>stage.addEventListener(e,ev=>{ev.preventDefault();stage.classList.add('drag')}));
['dragleave','drop'].forEach(e=>stage.addEventListener(e,ev=>{ev.preventDefault();stage.classList.remove('drag');if(e==='drop'&&ev.dataTransfer.files?.[0])handleFile(ev.dataTransfer.files[0])}));
function requestGPS(r){navigator.geolocation?.getCurrentPosition(p=>{coords={lat:p.coords.latitude,lng:p.coords.longitude};locText.textContent=`GPS: ${coords.lat.toFixed(3)}, ${coords.lng.toFixed(3)}`;if(r&&(query.value.trim()||file))snapAndCheck(0)},()=>locText.textContent='GPS blocked')}
async function shrink(f){const b=await createImageBitmap(f),s=Math.min(1,800/Math.max(b.width,b.height)),c=document.createElement('canvas');c.width=Math.round(b.width*s);c.height=Math.round(b.height*s);c.getContext('2d').drawImage(b,0,0,c.width,c.height);return c.toDataURL('image/jpeg',.72)}
async function snapAndCheck(ai){const t=query.value.trim();if(!t&&!file){status.textContent='Snap, upload, or type an item.';return}const useAI=!!ai||!!file;const payload={category:category.value,condition:condition.value,custom_niche:customNiche.value.trim(),currency:currency.value,query:t,enable_search:enableSearch.checked,lat:coords.lat,lng:coords.lng};if(useAI){payload.image_base64=file?await shrink(file):'';status.textContent='Identifying with AI...';const r=await fetch('/api/analyze',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(payload)});finish(await r.json(),0)}else{status.textContent='Checking hub...';const r=await fetch('/api/lookup',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(payload)});finish(await r.json(),1)}}
function finish(d,ai,skip){status.textContent='';if(d.error){result.innerHTML=`<div class="warn">${d.error}</div>`;return}last={d,ai};if(!skip){hist.unshift(d);hist=hist.slice(0,30);localStorage.setItem('ps_hist',JSON.stringify(hist));updHist()}
const links=(d.nearby_stores||[]).map(s=>{const dist=showDist?(s.distance_km!=null?`${s.distance_km} km`:'Online'):'Link';const map=s.maps_url?` · <a href="${s.maps_url}" target="_blank">Map</a>`:'';return `<a class="store-link-btn" href="${s.url}" target="_blank"><span>${s.store}</span><span class="muted" style="font-size:12px">${dist}${map}</span></a>`}).join('');
const alt=d.cheaper_alternative||{};
result.innerHTML=`${d.warning?`<div class="warn">${d.warning}</div>`:''}<div class="res-head"><strong style="font-size:22px">${d.item_name||'Item'}</strong><span class="status">${d.hub||''} · ${d.confidence||''}${d.cached?' · cached':''}</span></div><div class="price-row"><div class="price-hero">${d.exact_price||'—'}</div><span class="deal-pill">${d.deal_tag||'Fair Price'}</span></div><p class="para">${d.summary_paragraph||''}</p><div class="spec-strip"><b>Specs &amp; Fit:</b> ${d.specs_fit||''}</div><ul class="notes-list">${(d.notes||[]).map(n=>`<li>${n}</li>`).join('')}</ul><div class="alt-line"><div><b>Cheaper alternative:</b> ${alt.name||''} · <b>${alt.price||''}</b></div>${alt.url?`<a href="${alt.url}" target="_blank">Compare</a>`:''}</div><div class="store-links">${links}</div><div class="action-strip">${(ai||d.quota_limited)?'<button onclick="snapAndCheck(1)">Retry AI Estimate</button>':''}<button onclick="saved.unshift(last.d);localStorage.setItem('ps_saved',JSON.stringify(saved.slice(0,50)));status.textContent='Saved locally.'">Save Item</button></div>`}
function renderHist(){historyList.innerHTML=(saved.length?`<div><b>Saved (${saved.length})</b>`+saved.map(x=>`<div>★ ${x.item_name} (${x.exact_price||''})</div>`).join('')+'</div>':'')+(hist.length?hist.map(x=>`<div>• ${x.item_name} (${x.exact_price||''})</div>`).join(''):'No scans yet.')}
</script></body></html>"""

@app.get("/")
def index():
    return render_template_string(HTML)

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", "5050")))

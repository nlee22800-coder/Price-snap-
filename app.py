import os, base64, json, re
from flask import Flask, request, jsonify
from google import genai
from google.genai import types

app = Flask(__name__)

HTML_PAGE = """<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0, maximum-scale=1.0, user-scalable=no" />
  <meta name="apple-mobile-web-app-capable" content="yes" />
  <meta name="apple-mobile-web-app-status-bar-style" content="black-translucent" />
  <meta name="theme-color" content="#081226" />
  <link rel="manifest" href="/manifest.json" />
  <title>PriceSnap</title>
  <link rel="preconnect" href="https://fonts.googleapis.com">
  <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
  <link href="https://fonts.googleapis.com/css2?family=Caveat:wght@500;600;700&display=swap" rel="stylesheet">
  <style>
    :root {
      --bg-dark: #081226;
      --card-bg: #10203d;
      --drop-bg: #0b1730;
      --border-blue: #2b4c7e;
      --light-blue: #7dd3fc;
      --bright-blue: #e0f2fe;
      --warn-amber: #fde68a;
    }
    * { box-sizing: border-box; font-family: 'Caveat', cursive; color: var(--light-blue); }
    body {
      margin: 0; padding: 22px 16px 68px;
      background: radial-gradient(circle at top, #12264a, var(--bg-dark));
      min-height: 100vh; font-size: 25px; line-height: 1.9;
    }
    .container { max-width: 740px; margin: 0 auto; }
    header { text-align: center; margin-bottom: 20px; }
    h1 { font-size: 54px; margin: 0 0 4px; line-height: 1.15; color: var(--bright-blue); }
    .subtitle { font-size: 25px; line-height: 1.7; opacity: 0.9; }
    .top-bar {
      display: flex; justify-content: space-between; align-items: center;
      gap: 12px; margin-bottom: 18px;
    }
    select.curr-select {
      background: var(--card-bg); border: 1.5px solid var(--light-blue);
      border-radius: 12px; padding: 8px 14px; font-size: 24px;
      color: var(--bright-blue); cursor: pointer;
    }
    .card {
      background: var(--card-bg); border: 1.5px solid var(--border-blue);
      border-radius: 18px; padding: 24px; margin-bottom: 24px;
    }
    .drop-zone {
      background: var(--drop-bg); border: 2.5px dashed var(--light-blue);
      border-radius: 16px; min-height: 220px; padding: 24px 18px;
      display: flex; flex-direction: column; align-items: center;
      justify-content: center; text-align: center; cursor: pointer;
    }
    .drop-zone.dragover { background: #142a52; border-color: var(--bright-blue); }
    .drop-title { font-size: 32px; font-weight: 700; line-height: 1.5; color: var(--bright-blue); }
    .drop-hint { font-size: 23px; line-height: 1.65; opacity: 0.88; margin-top: 6px; }
    .hint-input {
      width: 100%; margin-top: 16px; padding: 10px 14px;
      background: var(--drop-bg); border: 1.5px solid var(--border-blue);
      border-radius: 12px; font-size: 24px; color: var(--bright-blue);
    }
    .hint-input::placeholder { color: var(--light-blue); opacity: 0.6; }
    .btn-row { display: grid; grid-template-columns: repeat(3, 1fr); gap: 12px; margin-top: 18px; }
    button {
      background: var(--drop-bg); border: 1.5px solid var(--light-blue);
      border-radius: 12px; padding: 10px 14px; font-size: 25px;
      font-weight: 600; line-height: 1.4; cursor: pointer;
    }
    button:hover, button:active { background: var(--light-blue); color: var(--bg-dark); }
    .snap-main-btn {
      width: 100%; margin-top: 18px; padding: 12px 16px; font-size: 29px;
      font-weight: 700; background: var(--light-blue); color: var(--bg-dark); border-radius: 14px;
    }
    .preview-grid { display: flex; flex-wrap: wrap; gap: 12px; margin-top: 16px; }
    .preview-item {
      position: relative; width: 110px; height: 110px; border-radius: 12px;
      overflow: hidden; border: 1.5px solid var(--light-blue);
    }
    .preview-item img { width: 100%; height: 100%; object-fit: cover; }
    .remove-btn {
      position: absolute; top: 4px; right: 4px; padding: 0 8px;
      font-size: 20px; line-height: 1.3; background: rgba(8, 18, 38, 0.9); border-radius: 8px;
    }
    #cameraBox { display: none; margin-top: 16px; text-align: center; }
    video { width: 100%; max-height: 280px; border-radius: 12px; border: 1.5px solid var(--light-blue); background: #000; }
    .spaced-line { font-size: 27px; line-height: 1.95; margin: 14px 0; color: var(--bright-blue); }
    .spaced-sub { font-size: 24px; line-height: 1.9; margin: 12px 0 20px; color: var(--light-blue); }
    .info-box {
      background: var(--drop-bg); border: 1.5px solid var(--border-blue);
      border-radius: 14px; padding: 16px 18px; margin: 18px 0;
    }
    .risk-box {
      background: rgba(251, 191, 36, 0.08); border: 1.5px dashed var(--warn-amber);
      border-radius: 14px; padding: 16px 18px; margin: 18px 0;
    }
    .risk-title { color: var(--warn-amber); font-weight: 700; font-size: 26px; }
    .store-link {
      display: inline-block; margin-top: 8px; font-size: 25px;
      font-weight: 700; color: var(--bright-blue); text-decoration: underline;
    }
    .hist-item {
      display: flex; justify-content: space-between; align-items: center; gap: 12px;
      background: var(--drop-bg); border: 1.5px solid var(--border-blue);
      border-radius: 14px; padding: 12px 16px; margin-bottom: 14px;
    }
    .hist-info { cursor: pointer; flex: 1; }
    .del-btn {
      padding: 6px 12px; font-size: 22px; border-color: #f87171; color: #fecaca;
    }
    .hidden { display: none; }
  </style>
</head>
<body>
  <div class="container">
    <header>
      <h1>PriceSnap</h1>
      <div class="subtitle">Snap anything worldwide to see price, cheaper lookalikes, and best places to buy.</div>
    </header>

    <div class="top-bar">
      <select id="currencySelect" class="curr-select" title="Currency">
        <option value="AUTO">Auto Currency</option>
        <option value="AUD">AUD ($)</option>
        <option value="USD">USD ($)</option>
        <option value="GBP">GBP (£)</option>
        <option value="EUR">EUR (€)</option>
        <option value="CAD">CAD ($)</option>
        <option value="NZD">NZD ($)</option>
        <option value="JPY">JPY (¥)</option>
      </select>
      <button type="button" onclick="toggleHistory()">History (<span id="histCount">0</span>)</button>
    </div>

    <div id="historyPanel" class="card hidden">
      <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:14px;">
        <div class="spaced-line" style="margin:0;">Saved Scan History</div>
        <button type="button" class="del-btn" onclick="clearHistory()">Delete All</button>
      </div>
      <div id="historyList"></div>
    </div>

    <div class="card">
      <div id="dropZone" class="drop-zone" onclick="document.getElementById('fileInput').click()">
        <div class="drop-title">Drag & Drop Any Photo Here</div>
        <div class="drop-hint">Or tap this big box to upload or snap a product.</div>
      </div>
      <input type="file" id="fileInput" accept="image/*" multiple class="hidden" onchange="handleFiles(event)" />
      <input type="text" id="textHint" class="hint-input" placeholder="Optional note (e.g., brand, size, or what you want)..." />
      <div class="btn-row">
        <button type="button" onclick="document.getElementById('fileInput').click()">Snap / Upload</button>
        <button type="button" onclick="toggleCamera()">Live Camera</button>
        <button type="button" onclick="resetAll()">Clear</button>
      </div>
      <div id="cameraBox">
        <video id="video" autoplay playsinline></video>
        <div class="btn-row" style="grid-template-columns: repeat(2, 1fr);">
          <button type="button" onclick="capturePhoto()">Take Photo</button>
          <button type="button" onclick="stopCamera()">Close</button>
        </div>
      </div>
      <div class="preview-grid" id="previewGrid"></div>
      <button type="button" class="snap-main-btn" onclick="runSnap()">Snap & Check</button>
    </div>

    <div id="loading" class="card hidden" style="text-align:center;">
      <div class="spaced-line">Analyzing item, prices, and cheaper alternatives...</div>
    </div>

    <div id="results" class="card hidden">
      <div class="spaced-line" id="outItem"></div>
      <div class="spaced-sub" id="outScene"></div>
      <div class="spaced-sub" id="outPrice"></div>
      <div class="spaced-sub" id="outCondition"></div>
      <div class="spaced-sub" id="outMade"></div>
      <div class="spaced-sub" id="outConfidence"></div>

      <div class="preview-grid" id="resultPhotoGrid"></div>

      <div id="cheaperAltBox" class="info-box hidden">
        <div class="spaced-line" style="margin:0;">Cheaper Similar Model / Alternative:</div>
        <div class="spaced-sub" id="outCheaperAlt" style="margin:6px 0 6px;"></div>
        <a id="outCheaperAltLink" class="store-link" href="#" target="_blank" rel="noopener">Search Cheaper Alternative →</a>
      </div>

      <div class="spaced-line" style="margin-top:22px;">Mainstream Trusted Stores:</div>
      <div id="outStores"></div>

      <div id="riskyDealBox" class="risk-box hidden">
        <div class="risk-title">Significantly Cheaper Option (Higher Risk):</div>
        <div class="spaced-sub" id="outRiskyDeal" style="margin:6px 0 6px;"></div>
        <a id="outRiskyLink" class="store-link" href="#" target="_blank" rel="noopener">View Riskier Deal →</a>
      </div>

      <div class="spaced-sub" id="outFollowup" style="margin-top:18px;"></div>
      <button type="button" style="width:100%; margin-top:12px;" onclick="copySummary()">Copy Results</button>
    </div>
  </div>
  <canvas id="canvas" class="hidden"></canvas>

  <script>
    let images = [], stream = null, lastSummaryText = "";
    const STORAGE_KEY = "pricesnap_history_v1";

    function detectUserCurrency() {
      const sel = document.getElementById('currencySelect').value;
      if (sel !== "AUTO") return sel;
      const tz = Intl.DateTimeFormat().resolvedOptions().timeZone || "";
      const lang = navigator.language || "";
      if (tz.includes("Australia") || lang.includes("AU")) return "AUD";
      if (tz.includes("London") || lang.includes("GB")) return "GBP";
      if (tz.includes("Auckland") || lang.includes("NZ")) return "NZD";
      if (tz.includes("Toronto") || tz.includes("Vancouver") || lang.includes("CA")) return "CAD";
      if (tz.includes("Tokyo") || lang.includes("JP")) return "JPY";
      if (tz.includes("Europe")) return "EUR";
      return "USD";
    }

    function getHistory() {
      try { return JSON.parse(localStorage.getItem(STORAGE_KEY) || "[]"); }
      catch { return []; }
    }

    function saveToHistory(entry) {
      const list = getHistory();
      list.unshift(entry);
      if (list.length > 25) list.length = 25;
      try { localStorage.setItem(STORAGE_KEY, JSON.stringify(list)); } catch {}
      updateHistoryUI();
    }

    function deleteHistoryItem(idx) {
      const list = getHistory();
      list.splice(idx, 1);
      localStorage.setItem(STORAGE_KEY, JSON.stringify(list));
      updateHistoryUI();
    }

    function clearHistory() {
      localStorage.removeItem(STORAGE_KEY);
      updateHistoryUI();
    }

    function toggleHistory() {
      document.getElementById('historyPanel').classList.toggle('hidden');
      updateHistoryUI();
    }

    function loadHistoryItem(idx) {
      const item = getHistory()[idx];
      if (!item) return;
      renderResults(item.data, item.thumb ? [item.thumb] : []);
      document.getElementById('historyPanel').classList.add('hidden');
      window.scrollTo({ top: document.getElementById('results').offsetTop - 20, behavior: 'smooth' });
    }

    function updateHistoryUI() {
      const list = getHistory();
      document.getElementById('histCount').textContent = list.length;
      const box = document.getElementById('historyList');
      if (!list.length) {
        box.innerHTML = `<div class="spaced-sub" style="margin:0;">No saved scans yet.</div>`;
        return;
      }
      box.innerHTML = list.map((item, idx) => `
        <div class="hist-item">
          <div class="hist-info" onclick="loadHistoryItem(${idx})">
            <div style="font-weight:700; color:var(--bright-blue);">${item.data.productName || "Scanned Item"}</div>
            <div style="font-size:21px; opacity:0.85;">${item.data.estimatedPriceRange || ""} • ${item.date}</div>
          </div>
          <button type="button" class="del-btn" onclick="deleteHistoryItem(${idx})">Delete</button>
        </div>
      `).join('');
    }

    updateHistoryUI();

    const dropZone = document.getElementById('dropZone');
    ['dragenter', 'dragover'].forEach(evt => dropZone.addEventListener(evt, e => { e.preventDefault(); dropZone.classList.add('dragover'); }));
    ['dragleave', 'drop'].forEach(evt => dropZone.addEventListener(evt, e => { e.preventDefault(); dropZone.classList.remove('dragover'); }));
    dropZone.addEventListener('drop', async e => {
      const files = Array.from(e.dataTransfer.files || []).filter(f => f.type.startsWith('image/'));
      await addImageFiles(files);
    });

    function compressToJpeg(file, maxDim = 1024, quality = 0.82) {
      return new Promise((resolve, reject) => {
        const reader = new FileReader();
        reader.onload = ev => {
          const img = new Image();
          img.onload = () => {
            let w = img.width, h = img.height;
            if (w > maxDim || h > maxDim) {
              if (w > h) { h = Math.round(h * maxDim / w); w = maxDim; }
              else { w = Math.round(w * maxDim / h); h = maxDim; }
            }
            const c = document.createElement('canvas');
            c.width = w; c.height = h;
            c.getContext('2d').drawImage(img, 0, 0, w, h);
            resolve(c.toDataURL('image/jpeg', quality));
          };
          img.onerror = () => reject(new Error("Could not read that image."));
          img.src = ev.target.result;
        };
        reader.readAsDataURL(file);
      });
    }

    function makeTinyThumb(dataUrl) {
      return new Promise(resolve => {
        const img = new Image();
        img.onload = () => {
          const c = document.createElement('canvas');
          c.width = 160; c.height = 160;
          c.getContext('2d').drawImage(img, 0, 0, 160, 160);
          resolve(c.toDataURL('image/jpeg', 0.6));
        };
        img.onerror = () => resolve("");
        img.src = dataUrl;
      });
    }

    async function addImageFiles(files) {
      for (const f of files) {
        try { images.push(await compressToJpeg(f)); renderPreviews(); }
        catch (err) { alert(err.message); }
      }
    }

    async function handleFiles(e) { await addImageFiles(Array.from(e.target.files || [])); e.target.value = ''; }

    async function toggleCamera() {
      const box = document.getElementById('cameraBox');
      if (stream) { stopCamera(); return; }
      try {
        stream = await navigator.mediaDevices.getUserMedia({ video: { facingMode: 'environment' } });
        document.getElementById('video').srcObject = stream;
        box.style.display = 'block';
      } catch (err) { alert("Camera not available: " + err.message); }
    }

    function stopCamera() {
      if (stream) { stream.getTracks().forEach(t => t.stop()); stream = null; }
      document.getElementById('cameraBox').style.display = 'none';
    }

    function capturePhoto() {
      const v = document.getElementById('video'), c = document.getElementById('canvas');
      c.width = v.videoWidth; c.height = v.videoHeight;
      c.getContext('2d').drawImage(v, 0, 0);
      images.push(c.toDataURL('image/jpeg', 0.82));
      renderPreviews(); stopCamera();
    }

    function removeImage(i) { images.splice(i, 1); renderPreviews(); }

    function renderPreviews() {
      document.getElementById('previewGrid').innerHTML = images.map((src, i) =>
        `<div class="preview-item"><img src="${src}" /><button type="button" class="remove-btn" onclick="removeImage(${i})">✕</button></div>`
      ).join('');
    }

    function resetAll() {
      images = []; renderPreviews();
      document.getElementById('textHint').value = '';
      document.getElementById('results').classList.add('hidden');
      stopCamera();
    }

    function copySummary() {
      if (!lastSummaryText) return;
      navigator.clipboard.writeText(lastSummaryText).then(() => alert("Copied to clipboard!"));
    }

    function renderResults(data, photoList) {
      const itemLine = "Item: " + (data.productName || "Unknown item");
      const sceneLine = data.contextInsight ? ("What I see: " + data.contextInsight) : "";
      const priceLine = "Rough price: " + (data.estimatedPriceRange || "N/A") + (data.usedPriceRange ? " (Used: " + data.usedPriceRange + ")" : "");
      const condLine = "Condition: " + (data.condition || "N/A");
      const madeLine = "Made around: " + (data.manufacturingEra || "N/A") + (data.manufacturingClues ? " — " + data.manufacturingClues : "");
      const confLine = "Confidence: " + (data.confidenceScore ?? 0) + "% — " + (data.confidenceReason || "");

      document.getElementById('outItem').textContent = itemLine;
      document.getElementById('outScene').textContent = sceneLine;
      document.getElementById('outScene').style.display = sceneLine ? 'block' : 'none';
      document.getElementById('outPrice').textContent = priceLine;
      document.getElementById('outCondition').textContent = condLine;
      document.getElementById('outMade').textContent = madeLine;
      document.getElementById('outConfidence').textContent = confLine;

      document.getElementById('resultPhotoGrid').innerHTML = photoList.map(src => `<div class="preview-item"><img src="${src}" /></div>`).join('');

      const altBox = document.getElementById('cheaperAltBox');
      if (data.cheaperSimilarModel && data.cheaperSimilarModel.name) {
        document.getElementById('outCheaperAlt').textContent =
          `${data.cheaperSimilarModel.name} (${data.cheaperSimilarModel.estimatedPrice}) — ${data.cheaperSimilarModel.why}`;
        document.getElementById('outCheaperAltLink').href = data.cheaperSimilarModel.searchUrl || "#";
        altBox.classList.remove('hidden');
      } else {
        altBox.classList.add('hidden');
      }

      const stores = data.retailers || [];
      document.getElementById('outStores').innerHTML = stores.map(r => `
        <div class="info-box">
          <div class="spaced-line" style="margin:0;">${r.name} — ${r.estimatedPrice}</div>
          <div class="spaced-sub" style="margin:4px 0 6px;">Trust: ${r.trustScore}. ${r.trustReason}</div>
          <a class="store-link" href="${r.searchUrl}" target="_blank" rel="noopener">Open ${r.name} →</a>
        </div>
      `).join('');

      const riskBox = document.getElementById('riskyDealBox');
      if (data.riskierCheaperOption && data.riskierCheaperOption.source) {
        document.getElementById('outRiskyDeal').textContent =
          `${data.riskierCheaperOption.source} — ${data.riskierCheaperOption.estimatedPrice}. Warning: ${data.riskierCheaperOption.riskWarning}`;
        document.getElementById('outRiskyLink').href = data.riskierCheaperOption.searchUrl || "#";
        riskBox.classList.remove('hidden');
      } else {
        riskBox.classList.add('hidden');
      }

      document.getElementById('outFollowup').textContent = data.followUpQuestion ? ("Next photo idea: " + data.followUpQuestion) : "";
      lastSummaryText = [itemLine, sceneLine, priceLine, condLine, madeLine, confLine, ...stores.map(r => `${r.name}: ${r.estimatedPrice} (${r.searchUrl})`)].filter(Boolean).join("\n\n");
      document.getElementById('results').classList.remove('hidden');
    }

    async function runSnap() {
      if (!images.length) { alert("Drag, upload, or snap a photo first."); return; }
      document.getElementById('loading').classList.remove('hidden');
      document.getElementById('results').classList.add('hidden');
      const currency = detectUserCurrency();
      try {
        const res = await fetch('/analyze', {
          method: 'POST', headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ images, hint: document.getElementById('textHint').value.trim(), currency })
        });
        const data = await res.json();
        if (data.error) throw new Error(data.error);
        renderResults(data, images);
        const thumb = await makeTinyThumb(images[0]);
        saveToHistory({
          date: new Date().toLocaleDateString(),
          thumb,
          data
        });
      } catch (err) { alert("Error: " + err.message); }
      finally { document.getElementById('loading').classList.add('hidden'); }
    }
  </script>
</body>
</html>"""

SYSTEM_PROMPT = """
You are PriceSnap, a smart global visual shopping assistant.
Keep every text field short, clear, and easy to read. Use the user's requested currency code.
Understand what is happening in the photo and what the user wants (e.g., comparing prices in a store, checking thrift value, finding a cheaper lookalike/older model).
Return ONLY valid JSON in this exact schema:
{
  "productName": "Short product name & model",
  "contextInsight": "1 short sentence explaining what is happening in the photo and what the user likely wants",
  "estimatedPriceRange": "New retail price range in requested currency",
  "usedPriceRange": "Secondhand price range in requested currency",
  "condition": "Short condition note in under 10 words",
  "manufacturingEra": "Short era (e.g., '2022 - 2024')",
  "manufacturingClues": "Short clue in under 12 words",
  "confidenceScore": 85,
  "confidenceReason": "Short reason in under 12 words",
  "cheaperSimilarModel": {
    "name": "Cheaper similar model or budget alternative",
    "estimatedPrice": "Lower price in requested currency",
    "why": "Short reason why it is a smart cheaper alternative in under 12 words",
    "searchUrl": "https://www.google.com/search?q=buy+cheaper+alternative+name"
  },
  "retailers": [
    {
      "name": "Mainstream Trusted Store Name (e.g., Amazon, eBay, Target, Walmart, JB Hi-Fi, Best Buy)",
      "estimatedPrice": "Price in requested currency",
      "trustScore": "High",
      "trustReason": "Short reason in under 10 words",
      "searchUrl": "https://www.google.com/search?q=buy+product+name+store"
    }
  ],
  "riskierCheaperOption": {
    "source": "Significantly cheaper marketplace/outlet/grey-market/resale source (or empty string if none)",
    "estimatedPrice": "Significantly lower price in requested currency",
    "riskWarning": "Clear short warning why it is riskier (e.g., fakes, no warranty, used condition)",
    "searchUrl": "https://www.google.com/search?q=product+name+cheaper+source"
  },
  "followUpQuestion": "Short follow-up angle in under 12 words, or empty string"
}
Include 3 mainstream trustworthy retailers sorted from cheapest to most expensive. Always include riskierCheaperOption when a significantly cheaper option exists.
"""

@app.route("/")
def home():
    return HTML_PAGE

@app.route("/manifest.json")
def manifest():
    return jsonify({
        "name": "PriceSnap",
        "short_name": "PriceSnap",
        "start_url": "/",
        "display": "standalone",
        "background_color": "#081226",
        "theme_color": "#081226",
        "icons": [{
            "src": "data:image/svg+xml,<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 100 100'><rect width='100' height='100' rx='20' fill='%23081226'/><text y='.9em' font-size='75' x='12'>🏷️</text></svg>",
            "sizes": "192x192",
            "type": "image/svg+xml"
        }]
    })

def extract_json(text):
    text = text.strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*", "", text)
        text = re.sub(r"\s*```$", "", text)
    return json.loads(text)

@app.route("/analyze", methods=["POST"])
def analyze():
    api_key = os.environ.get("GEMINI_API_KEY", "").strip().strip('"').strip("'")
    if not api_key:
        return jsonify({"error": "Missing GEMINI_API_KEY on server."}), 500
    try:
        client = genai.Client(api_key=api_key)
        data = request.json or {}
        images_b64 = data.get("images") or []
        hint = (data.get("hint") or "").strip()
        currency = (data.get("currency") or "USD").strip()
        if not images_b64:
            return jsonify({"error": "Please provide a photo first."}), 400
        prompt_text = f"Identify this item in {currency}. Explain what is happening in the photo, suggest a cheaper similar model, list 3 mainstream trusted stores, and show any significantly cheaper risky option with a warning."
        if hint:
            prompt_text += f" User note: {hint}"
        contents = [prompt_text]
        for img_data in images_b64:
            encoded = img_data.split(",", 1)[1] if "," in img_data else img_data
            contents.append(types.Part.from_bytes(data=base64.b64decode(encoded), mime_type="image/jpeg"))
        response = client.models.generate_content(
            model="gemini-3.5-flash-lite",
            contents=contents,
            config=types.GenerateContentConfig(
                system_instruction=SYSTEM_PROMPT,
                temperature=0.2,
            ),
        )
        return jsonify(extract_json(response.text))
    except Exception as e:
        return jsonify({"error": str(e)}), 500

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 5000)))

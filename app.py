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
    }
    * { box-sizing: border-box; font-family: 'Caveat', cursive; color: var(--light-blue); }
    body {
      margin: 0; padding: 24px 16px 64px;
      background: radial-gradient(circle at top, #12264a, var(--bg-dark));
      min-height: 100vh; font-size: 25px; line-height: 1.9;
    }
    .container { max-width: 720px; margin: 0 auto; }
    header { text-align: center; margin-bottom: 24px; }
    h1 { font-size: 54px; margin: 0 0 6px; line-height: 1.2; color: var(--bright-blue); }
    .subtitle { font-size: 25px; line-height: 1.75; opacity: 0.9; }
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
    .store-block {
      background: var(--drop-bg); border: 1.5px solid var(--border-blue);
      border-radius: 14px; padding: 16px 18px; margin-bottom: 18px;
    }
    .store-link {
      display: inline-block; margin-top: 8px; font-size: 25px;
      font-weight: 700; color: var(--bright-blue); text-decoration: underline;
    }
    .hidden { display: none; }
  </style>
</head>
<body>
  <div class="container">
    <header>
      <h1>PriceSnap</h1>
      <div class="subtitle">Drop or snap a photo to check price, age, condition, and where to buy.</div>
    </header>
    <div class="card">
      <div id="dropZone" class="drop-zone" onclick="document.getElementById('fileInput').click()">
        <div class="drop-title">Drag & Drop Product Photo Here</div>
        <div class="drop-hint">Or tap this big box to pick a photo from your device.</div>
      </div>
      <input type="file" id="fileInput" accept="image/*" multiple class="hidden" onchange="handleFiles(event)" />
      <input type="text" id="textHint" class="hint-input" placeholder="Optional note (e.g., brand, size, or model)..." />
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
      <div class="spaced-line">Checking your item...</div>
    </div>
    <div id="results" class="card hidden">
      <div class="spaced-line" id="outItem"></div>
      <div class="spaced-sub" id="outPrice"></div>
      <div class="spaced-sub" id="outCondition"></div>
      <div class="spaced-sub" id="outMade"></div>
      <div class="spaced-sub" id="outConfidence"></div>
      <div class="preview-grid" id="resultPhotoGrid"></div>
      <div class="spaced-line" style="margin-top:22px;">Where to find it:</div>
      <div id="outStores"></div>
      <div class="spaced-sub" id="outFollowup" style="margin-top:18px;"></div>
      <button type="button" style="width:100%; margin-top:12px;" onclick="copySummary()">Copy Results</button>
    </div>
  </div>
  <canvas id="canvas" class="hidden"></canvas>
  <script>
    let images = [], stream = null, lastSummaryText = "";
    const dropZone = document.getElementById('dropZone');
    ['dragenter', 'dragover'].forEach(evt => dropZone.addEventListener(evt, e => { e.preventDefault(); dropZone.classList.add('dragover'); }));
    ['dragleave', 'drop'].forEach(evt => dropZone.addEventListener(evt, e => { e.preventDefault(); dropZone.classList.remove('dragover'); }));
    dropZone.addEventListener('drop', async e => {
      const files = Array.from(e.dataTransfer.files || []).filter(f => f.type.startsWith('image/'));
      await addImageFiles(files);
    });
    function compressToJpeg(file) {
      return new Promise((resolve, reject) => {
        const reader = new FileReader();
        reader.onload = ev => {
          const img = new Image();
          img.onload = () => {
            const maxDim = 1024;
            let w = img.width, h = img.height;
            if (w > maxDim || h > maxDim) {
              if (w > h) { h = Math.round(h * maxDim / w); w = maxDim; }
              else { w = Math.round(w * maxDim / h); h = maxDim; }
            }
            const c = document.createElement('canvas');
            c.width = w; c.height = h;
            c.getContext('2d').drawImage(img, 0, 0, w, h);
            resolve(c.toDataURL('image/jpeg', 0.82));
          };
          img.onerror = () => reject(new Error("Could not read that image."));
          img.src = ev.target.result;
        };
        reader.readAsDataURL(file);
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
    async function runSnap() {
      if (!images.length) { alert("Drag, upload, or snap a photo first."); return; }
      document.getElementById('loading').classList.remove('hidden');
      document.getElementById('results').classList.add('hidden');
      try {
        const res = await fetch('/analyze', {
          method: 'POST', headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ images, hint: document.getElementById('textHint').value.trim() })
        });
        const data = await res.json();
        if (data.error) throw new Error(data.error);
        const itemLine = "Item: " + (data.productName || "Unknown item");
        const priceLine = "Rough price: " + (data.estimatedPriceRange || "N/A") + (data.usedPriceRange ? " (Used: " + data.usedPriceRange + ")" : "");
        const condLine = "Condition: " + (data.condition || "N/A");
        const madeLine = "Made around: " + (data.manufacturingEra || "N/A") + (data.manufacturingClues ? " — " + data.manufacturingClues : "");
        const confLine = "Confidence: " + (data.confidenceScore ?? 0) + "% — " + (data.confidenceReason || "");

        document.getElementById('outItem').textContent = itemLine;
        document.getElementById('outPrice').textContent = priceLine;
        document.getElementById('outCondition').textContent = condLine;
        document.getElementById('outMade').textContent = madeLine;
        document.getElementById('outConfidence').textContent = confLine;
        document.getElementById('resultPhotoGrid').innerHTML = images.map(src => `<div class="preview-item"><img src="${src}" /></div>`).join('');

        const stores = data.retailers || [];
        document.getElementById('outStores').innerHTML = stores.map(r => `
          <div class="store-block">
            <div class="spaced-line" style="margin:0;">${r.name} — ${r.estimatedPrice}</div>
            <div class="spaced-sub" style="margin:4px 0 6px;">Trust: ${r.trustScore}. ${r.trustReason}</div>
            <a class="store-link" href="${r.searchUrl}" target="_blank" rel="noopener">Open ${r.name} →</a>
          </div>
        `).join('');
        document.getElementById('outFollowup').textContent = data.followUpQuestion ? ("Next photo idea: " + data.followUpQuestion) : "";
        lastSummaryText = [itemLine, priceLine, condLine, madeLine, confLine, ...stores.map(r => `${r.name}: ${r.estimatedPrice} (${r.searchUrl})`)].join("\n\n");
        document.getElementById('results').classList.remove('hidden');
      } catch (err) { alert("Error: " + err.message); }
      finally { document.getElementById('loading').classList.add('hidden'); }
    }
  </script>
</body>
</html>"""

SYSTEM_PROMPT = """
Keep every text field short, clear, and easy to read on a single line or short phrase.
Estimate prices in AUD by default unless currency is clearly indicated otherwise.
Analyze the product photo(s) and return ONLY valid JSON in this exact schema:
{
  "productName": "Short product name & model",
  "estimatedPriceRange": "Short new retail price range (e.g., '$45 - $70 AUD')",
  "usedPriceRange": "Short secondhand price range (e.g., '$20 - $35 AUD')",
  "condition": "Short condition note in under 10 words",
  "manufacturingEra": "Short era (e.g., '2021 - 2023')",
  "manufacturingClues": "Short clue in under 12 words",
  "confidenceScore": 80,
  "confidenceReason": "Short reason in under 12 words",
  "followUpQuestion": "Short follow-up angle in under 12 words, or empty string",
  "retailers": [
    {
      "name": "Retailer Name",
      "estimatedPrice": "$XX.XX AUD",
      "trustScore": "High",
      "trustReason": "Short reason in under 10 words",
      "searchUrl": "https://www.google.com/search?q=buy+product+name+retailer"
    }
  ]
}
Include 3 trustworthy retailers sorted from cheapest to most expensive.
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
        if not images_b64:
            return jsonify({"error": "Please provide a photo first."}), 400
        prompt_text = "Identify this item briefly with new & used AUD price, condition, era, confidence, and 3 store links."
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

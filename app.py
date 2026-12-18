import os, base64, json, re
from flask import Flask, request, jsonify
from google import genai
from google.genai import types

app = Flask(__name__)

HTML_PAGE = """<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <meta name="mobile-web-app-capable" content="yes" />
  <title>PriceSnap</title>
  <style>
    :root { --bg:#081226; --card:#10203d; --box:#0b1730; --bd:#2b4c7e; --fg:#e0f2fe; --ac:#7dd3fc; --warn:#fde68a; }
    * { box-sizing:border-box; color:var(--ac); }
    body { margin:0; padding:20px 14px 64px; background:var(--bg); font-family:system-ui,-apple-system,sans-serif; }
    .wrap { max-width:720px; margin:0 auto; }
    .bar, .row, .grid { display:flex; gap:10px; flex-wrap:wrap; align-items:center; }
    .bar { justify-content:space-between; margin-bottom:14px; }
    .card { background:var(--card); border:1.5px solid var(--bd); border-radius:16px; padding:18px; margin-bottom:16px; }
    input, select, button { background:var(--box); border:1.5px solid var(--ac); border-radius:10px; padding:10px 12px; color:var(--fg); font-size:15px; }
    input[type="text"] { width:100%; margin-top:10px; }
    .row { margin-top:12px; } .row > button { flex:1; }
    button { cursor:pointer; font-weight:600; }
    button.go { width:100%; margin-top:12px; background:var(--ac); color:var(--bg); font-size:16px; }
    video { width:100%; max-height:300px; border-radius:12px; background:#000; margin-top:10px; }
    .thumb { position:relative; width:92px; height:92px; border-radius:10px; overflow:hidden; border:1px solid var(--ac); }
    .thumb img { width:100%; height:100%; object-fit:cover; }
    .thumb button { position:absolute; top:3px; right:3px; padding:0 6px; font-size:12px; }
    .box { background:var(--box); border:1px solid var(--bd); border-radius:12px; padding:12px; margin-top:10px; line-height:1.5; }
    .warn { border-style:dashed; border-color:var(--warn); color:var(--warn); }
    .title { color:var(--fg); font-weight:700; font-size:19px; }
    #status { color:var(--warn); margin-top:10px; font-size:14px; white-space:pre-wrap; }
    .hidden { display:none; }
  </style>
</head>
<body>
  <div class="wrap">
    <div class="bar">
      <div class="title">PriceSnap</div>
      <select id="curr">
        <option value="AUD">AUD</option>
        <option value="USD">USD</option>
        <option value="GBP">GBP</option>
        <option value="EUR">EUR</option>
      </select>
    </div>

    <div class="card">
      <input id="queryIn" type="text" placeholder="Type any item (e.g. iPhone 16e) or add a photo..." />
      <input id="fileIn" type="file" accept="image/*" multiple class="hidden" onchange="onFiles(event)" />
      <div class="row">
        <button type="button" onclick="openCam()">Camera</button>
        <button type="button" onclick="document.getElementById('fileIn').click()">Upload</button>
        <button type="button" onclick="resetAll()">Clear</button>
      </div>

      <div id="camBox" class="box hidden">
        <video id="camVideo" autoplay playsinline muted></video>
        <div class="row">
          <button type="button" onclick="snapFrame()">Snap Frame</button>
          <button type="button" onclick="closeCam()">Close Camera</button>
        </div>
      </div>

      <div id="status"></div>
      <div id="previews" class="grid" style="margin-top:12px;"></div>
      <button type="button" class="go" onclick="runCheck()">Snap &amp; Check</button>
    </div>

    <div id="loading" class="card hidden">Checking cost, reliability, stock, and stores...</div>
    <div id="results" class="card hidden">
      <div id="outMeta"></div>
      <div id="outAlt" class="box hidden"></div>
      <div id="outStores"></div>
      <div id="outRisk" class="box warn hidden"></div>
    </div>
  </div>

  <canvas id="camCanvas" class="hidden"></canvas>
  <script>
    let imgs = [];
    let stream = null;

    function setStatus(m) {
      document.getElementById("status").textContent = m || "";
    }

    async function openCam() {
      setStatus("Requesting camera...");
      if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
        setStatus("Webcam unavailable here. Use Upload instead.");
        return;
      }
      try {
        stream = await navigator.mediaDevices.getUserMedia({ video: true, audio: false });
        const v = document.getElementById("camVideo");
        v.srcObject = stream;
        document.getElementById("camBox").classList.remove("hidden");
        await v.play();
        setStatus("Camera live.");
      } catch (e) {
        setStatus("Camera blocked (" + e.name + "): " + e.message);
      }
    }

    function closeCam() {
      if (stream) {
        stream.getTracks().forEach(function(t) { t.stop(); });
        stream = null;
      }
      document.getElementById("camVideo").srcObject = null;
      document.getElementById("camBox").classList.add("hidden");
    }

    function snapFrame() {
      const v = document.getElementById("camVideo");
      const c = document.getElementById("camCanvas");
      if (!v.videoWidth) {
        setStatus("Camera not ready yet.");
        return;
      }
      c.width = v.videoWidth;
      c.height = v.videoHeight;
      c.getContext("2d").drawImage(v, 0, 0);
      imgs.push(c.toDataURL("image/jpeg", 0.82));
      renderPreviews();
      closeCam();
      setStatus("Captured frame.");
    }

    function toJpeg(file) {
      return new Promise(function(res, rej) {
        const fr = new FileReader();
        fr.onload = function() {
          const im = new Image();
          im.onload = function() {
            const s = Math.min(1, 1024 / Math.max(im.width, im.height));
            const c = document.createElement("canvas");
            c.width = Math.round(im.width * s);
            c.height = Math.round(im.height * s);
            c.getContext("2d").drawImage(im, 0, 0, c.width, c.height);
            res(c.toDataURL("image/jpeg", 0.82));
          };
          im.onerror = function() { rej(new Error("Decode failed")); };
          im.src = fr.result;
        };
        fr.onerror = function() { rej(new Error("Read failed")); };
        fr.readAsDataURL(file);
      });
    }

    async function onFiles(e) {
      const files = Array.prototype.slice.call(e.target.files || []);
      e.target.value = "";
      for (let i = 0; i < files.length; i++) {
        try {
          imgs.push(await toJpeg(files[i]));
        } catch (err) {
          const fr = new FileReader();
          const raw = await new Promise(function(r) {
            fr.onload = function() { r(fr.result); };
            fr.readAsDataURL(files[i]);
          });
          imgs.push(raw);
        }
      }
      renderPreviews();
    }

    function renderPreviews() {
      const el = document.getElementById("previews");
      el.innerHTML = imgs.map(function(s, i) {
        return '<div class="thumb"><img src="' + s + '" /><button type="button" onclick="removeImg(' + i + ')">X</button></div>';
      }).join("");
    }

    function removeImg(i) {
      imgs.splice(i, 1);
      renderPreviews();
    }

    function resetAll() {
      closeCam();
      imgs = [];
      renderPreviews();
      document.getElementById("queryIn").value = "";
      setStatus("");
      document.getElementById("results").classList.add("hidden");
    }

    async function runCheck() {
      const hint = document.getElementById("queryIn").value.trim();
      const curr = document.getElementById("curr").value;
      if (!imgs.length && !hint) {
        setStatus("Type an item name (like iPhone 16e) or add a photo first.");
        return;
      }
      document.getElementById("loading").classList.remove("hidden");
      document.getElementById("results").classList.add("hidden");
      setStatus("");
      try {
        const res = await fetch("/analyze", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ images: imgs, hint: hint, currency: curr })
        });
        const text = await res.text();
        let data;
        try {
          data = JSON.parse(text);
        } catch (parseErr) {
          throw new Error("Server returned non-JSON (" + res.status + "): " + text.slice(0, 180));
        }
        if (!res.ok || data.error) {
          throw new Error(data.error || ("HTTP " + res.status));
        }
        renderRes(data);
      } catch (e) {
        setStatus("Check failed: " + e.message);
      } finally {
        document.getElementById("loading").classList.add("hidden");
      }
    }

    function renderRes(d) {
      const stores = d.retailers || [];
      document.getElementById("outMeta").innerHTML =
        '<div class="title">' + (d.productName || "Item") + '</div>' +
        '<div class="box">' +
        '<b>Summary:</b> ' + (d.contextInsight || "") + '<br>' +
        '<b>New Cost:</b> ' + (d.estimatedPriceRange || "N/A") + ' | <b>Used Cost:</b> ' + (d.usedPriceRange || "N/A") + '<br>' +
        '<b>Reliability:</b> ' + (d.reliability || "N/A") + '<br>' +
        '<b>Stock Outlook:</b> ' + (d.stockStatus || "N/A") +
        '</div>';

      const alt = d.cheaperSimilarModel;
      const altEl = document.getElementById("outAlt");
      if (alt && alt.name) {
        altEl.classList.remove("hidden");
        altEl.innerHTML = '<b>Cheaper Alternative:</b> ' + alt.name + ' (' + alt.estimatedPrice + ') - ' + alt.why;
      } else {
        altEl.classList.add("hidden");
      }

      document.getElementById("outStores").innerHTML = stores.map(function(r) {
        return '<div class="box">' +
          '<b>' + r.name + '</b> - ' + r.estimatedPrice + ' (' + r.trustScore + ' trust)<br>' +
          '<b>Stock:</b> ' + (r.stock || "Check store") + '<br>' +
          '<small>' + r.trustReason + '</small>' +
          '</div>';
      }).join("");

      const rk = d.riskierCheaperOption;
      const rkEl = document.getElementById("outRisk");
      if (rk && rk.source) {
        rkEl.classList.remove("hidden");
        rkEl.innerHTML = '<b>Higher-Risk Deal:</b> ' + rk.source + ' - ' + rk.estimatedPrice + '. ' + rk.riskWarning;
      } else {
        rkEl.classList.add("hidden");
      }

      document.getElementById("results").classList.remove("hidden");
    }
  </script>
</body>
</html>"""

SYSTEM_PROMPT = """Return ONLY valid JSON with these exact keys:
{
  "productName": "Product name",
  "contextInsight": "1 short sentence summary",
  "estimatedPriceRange": "New retail price range in requested currency",
  "usedPriceRange": "Used price range in requested currency",
  "reliability": "Short reliability/durability rating and note",
  "stockStatus": "Typical stock availability right now (e.g. Widely in stock / Limited)",
  "cheaperSimilarModel": {"name": "", "estimatedPrice": "", "why": ""},
  "retailers": [
    {"name": "Store name", "estimatedPrice": "", "trustScore": "High", "trustReason": "", "stock": "In stock / Limited / Check online"}
  ],
  "riskierCheaperOption": {"source": "", "estimatedPrice": "", "riskWarning": ""}
}
Use the requested currency. Include 3 mainstream trusted retailers sorted from cheapest to most expensive."""

def extract_json(text):
    m = re.search(r"\{.*\}", text or "", re.S)
    if not m:
        raise ValueError("Model did not return JSON.")
    return json.loads(m.group(0))

@app.route("/")
def home():
    return HTML_PAGE

@app.route("/analyze", methods=["POST"])
def analyze():
    key = os.environ.get("GEMINI_API_KEY", "").strip().strip('"').strip("'")
    if not key:
        return jsonify({"error": "Missing GEMINI_API_KEY on Render."}), 500
    try:
        data = request.get_json(force=True) or {}
        imgs = data.get("images") or []
        hint = (data.get("hint") or "").strip()
        curr = (data.get("currency") or "AUD").strip()
        if not imgs and not hint:
            return jsonify({"error": "Provide a photo or item name."}), 400
        contents = [f"Price check in {curr}. Item/note: {hint or 'from photo'}. Include cost, reliability, stock status, cheaper alternative, 3 mainstream stores with stock note, and any risky cheaper option."]
        for b64 in imgs:
            enc = b64.split(",", 1)[1] if "," in b64 else b64
            contents.append(types.Part.from_bytes(data=base64.b64decode(enc), mime_type="image/jpeg"))
        resp = genai.Client(api_key=key).models.generate_content(
            model="gemini-3.5-flash-lite",
            contents=contents,
            config=types.GenerateContentConfig(system_instruction=SYSTEM_PROMPT, temperature=0.2),
        )
        return jsonify(extract_json(resp.text))
    except Exception as e:
        return jsonify({"error": str(e)}), 500

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 5000)))

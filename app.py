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
  <meta name="theme-color" content="#081226" />
  <title>PriceSnap</title>
  <style>
    :root { --bg:#081226; --card:#10203d; --box:#0b1730; --bd:#2b4c7e; --fg:#e0f2fe; --ac:#7dd3fc; --warn:#fde68a; }
    [data-theme="neon"] { --bg:#040d10; --card:#0a1b1f; --box:#061216; --bd:#164e63; --fg:#ecfeff; --ac:#22d3ee; }
    [data-theme="purple"] { --bg:#0d071a; --card:#190e30; --box:#110922; --bd:#4c1d95; --fg:#f5f3ff; --ac:#c4b5fd; }
    [data-theme="emerald"] { --bg:#04120e; --card:#0b1f19; --box:#061611; --bd:#065f46; --fg:#ecfdf5; --ac:#6ee7b7; }
    [data-font="mono"] { font-family: ui-monospace, monospace; }
    * { box-sizing: border-box; color: var(--ac); }
    body { margin:0; padding:20px 14px 64px; background:var(--bg); font-family:system-ui,-apple-system,sans-serif; }
    .wrap { max-width:720px; margin:0 auto; }
    .bar, .row, .grid { display:flex; gap:10px; flex-wrap:wrap; align-items:center; }
    .bar { justify-content:space-between; margin-bottom:14px; }
    .card { background:var(--card); border:1.5px solid var(--bd); border-radius:16px; padding:18px; margin-bottom:16px; }
    .drop { background:var(--box); border:2px dashed var(--ac); border-radius:14px; padding:24px; text-align:center; cursor:pointer; }
    input, select, button { background:var(--box); border:1.5px solid var(--ac); border-radius:10px; padding:9px 12px; color:var(--fg); font-size:15px; }
    input[type="text"] { width:100%; margin-top:12px; }
    .row { margin-top:12px; } .row > button { flex:1; }
    button { cursor:pointer; font-weight:600; }
    button.go { width:100%; margin-top:12px; background:var(--ac); color:var(--bg); }
    .thumb { position:relative; width:92px; height:92px; border-radius:10px; overflow:hidden; border:1px solid var(--ac); }
    .thumb img { width:100%; height:100%; object-fit:cover; }
    .thumb button { position:absolute; top:3px; right:3px; padding:0 6px; font-size:12px; }
    .box { background:var(--box); border:1px solid var(--bd); border-radius:12px; padding:12px; margin-top:10px; }
    .warn { border-style:dashed; border-color:var(--warn); color:var(--warn); }
    .title { color:var(--fg); font-weight:700; font-size:18px; }
    #status { color:var(--warn); margin-top:10px; font-size:14px; }
    .hidden { display:none; }
  </style>
</head>
<body data-theme="navy" data-font="sans">
  <div class="wrap">
    <div class="bar">
      <div class="title">PriceSnap</div>
      <div class="row" style="margin:0;">
        <select id="curr">
          <option value="AUTO">Auto</option><option value="AUD">AUD</option><option value="USD">USD</option>
          <option value="GBP">GBP</option><option value="EUR">EUR</option><option value="JPY">JPY</option>
        </select>
        <button type="button" onclick="toggle('custom')">Customize</button>
        <button type="button" onclick="toggle('hist')">History (<span id="hCount">0</span>)</button>
      </div>
    </div>

    <div id="custom" class="card hidden">
      <div class="row" style="margin:0;">
        <select id="theme" onchange="applyPrefs()">
          <option value="navy">Navy</option><option value="neon">Neon</option>
          <option value="purple">Purple</option><option value="emerald">Emerald</option>
        </select>
        <select id="font" onchange="applyPrefs()">
          <option value="sans">Sans</option><option value="mono">Mono</option>
        </select>
      </div>
    </div>

    <div id="hist" class="card hidden">
      <div class="bar"><b>History</b><button type="button" onclick="clearHist()">Clear All</button></div>
      <div id="histList"></div>
    </div>

    <div class="card">
      <div id="drop" class="drop" onclick="pick('fileIn')"><b>Drop photo or tap to upload</b></div>
      <input id="camIn" type="file" accept="image/*" capture="environment" class="hidden" onchange="onFiles(event)" />
      <input id="fileIn" type="file" accept="image/*" multiple class="hidden" onchange="onFiles(event)" />
      <input id="queryIn" type="text" placeholder="Photo optional: type an item name or note (e.g. Sony WH-1000XM5)..." />
      <div class="row">
        <button type="button" onclick="pick('camIn')">Camera</button>
        <button type="button" onclick="pick('fileIn')">Upload</button>
        <button type="button" onclick="resetAll()">Clear</button>
      </div>
      <div id="status"></div>
      <div id="previews" class="grid" style="margin-top:12px;"></div>
      <button type="button" class="go" onclick="runCheck()">Check Price</button>
    </div>

    <div id="loading" class="card hidden">Checking...</div>

    <div id="results" class="card hidden">
      <div id="outMeta"></div>
      <div id="outAlt" class="box hidden"></div>
      <div id="outStores"></div>
      <div id="outRisk" class="box warn hidden"></div>
      <button type="button" class="go" onclick="copyOut()">Copy Summary</button>
    </div>
  </div>

  <script>
    let imgs = [], summary = "";
    const HKEY = "pricesnap_h1", PKEY = "pricesnap_p1";
    const pick = id => document.getElementById(id).click();
    const toggle = id => {
      ["custom","hist"].forEach(k => document.getElementById(k).classList.toggle("hidden", k !== id ? true : !document.getElementById(k).classList.contains("hidden")));
      if (id === "hist") renderHist();
    };
    const setStatus = m => { document.getElementById("status").textContent = m || ""; };

    function applyPrefs() {
      const theme = document.getElementById("theme").value, font = document.getElementById("font").value;
      document.body.dataset.theme = theme; document.body.dataset.font = font;
      try { localStorage.setItem(PKEY, JSON.stringify({ theme, font })); } catch {}
    }
    function loadPrefs() {
      try {
        const p = JSON.parse(localStorage.getItem(PKEY) || "{}");
        if (p.theme) theme.value = p.theme;
        if (p.font) font.value = p.font;
      } catch {}
      applyPrefs();
    }
    function currency() {
      const v = document.getElementById("curr").value;
      if (v !== "AUTO") return v;
      const tz = Intl.DateTimeFormat().resolvedOptions().timeZone || "";
      if (tz.includes("Australia")) return "AUD";
      if (tz.includes("London")) return "GBP";
      if (tz.includes("Tokyo")) return "JPY";
      if (tz.includes("Europe")) return "EUR";
      return "USD";
    }
    const getHist = () => { try { return JSON.parse(localStorage.getItem(HKEY) || "[]"); } catch { return []; } };
    function saveHist(data, thumb) {
      const list = getHist();
      list.unshift({ date: new Date().toLocaleDateString(), data, thumb });
      list.length = Math.min(list.length, 20);
      try { localStorage.setItem(HKEY, JSON.stringify(list)); } catch {}
      renderHist();
    }
    function delHist(i) { const l = getHist(); l.splice(i,1); localStorage.setItem(HKEY, JSON.stringify(l)); renderHist(); }
    function clearHist() { localStorage.removeItem(HKEY); renderHist(); }
    function renderHist() {
      const l = getHist();
      document.getElementById("hCount").textContent = l.length;
      document.getElementById("histList").innerHTML = l.length ? l.map((x,i) =>
        `<div class="box bar">
          <div style="cursor:pointer;flex:1" onclick="loadHist(${i})"><b>${x.data.productName || "Item"}</b><br><small>${x.data.estimatedPriceRange || ""} · ${x.date}</small></div>
          <button type="button" onclick="delHist(${i})">Delete</button>
        </div>`).join("") : "<div class='box'>No saved scans.</div>";
    }
    function loadHist(i) { const x = getHist()[i]; if (x) { renderRes(x.data, x.thumb ? [x.thumb] : []); document.getElementById("hist").classList.add("hidden"); } }

    function toJpeg(file) {
      return new Promise((res, rej) => {
        const fr = new FileReader();
        fr.onload = () => {
          const im = new Image();
          im.onload = () => {
            const s = Math.min(1, 1024 / Math.max(im.width, im.height));
            const c = document.createElement("canvas");
            c.width = Math.round(im.width * s); c.height = Math.round(im.height * s);
            c.getContext("2d").drawImage(im, 0, 0, c.width, c.height);
            res(c.toDataURL("image/jpeg", 0.82));
          };
          im.onerror = () => rej(new Error("Decode failed"));
          im.src = fr.result;
        };
        fr.onerror = () => rej(new Error("Read failed"));
        fr.readAsDataURL(file);
      });
    }
    async function onFiles(e) {
      const files = [...(e.target.files || [])]; e.target.value = "";
      if (!files.length) return setStatus("No photo returned.");
      setStatus("Loading...");
      for (const f of files) {
        try { imgs.push(await toJpeg(f)); setStatus(""); }
        catch {
          const fr = new FileReader();
          const raw = await new Promise(r => { fr.onload = () => r(fr.result); fr.readAsDataURL(f); });
          imgs.push(raw); setStatus("Loaded raw photo.");
        }
      }
      renderPreviews();
    }
    function renderPreviews() {
      document.getElementById("previews").innerHTML = imgs.map((s,i) =>
        `<div class="thumb"><img src="${s}" /><button type="button" onclick="imgs.splice(${i},1);renderPreviews()">✕</button></div>`).join("");
    }
    function resetAll() { imgs = []; renderPreviews(); queryIn.value = ""; setStatus(""); results.classList.add("hidden"); }

    function renderRes(d, thumbs) {
      const stores = d.retailers || [];
      document.getElementById("outMeta").innerHTML =
        (thumbs.length ? `<div class="grid" style="margin-bottom:10px">${thumbs.map(s=>`<div class="thumb"><img src="${s}"/></div>`).join("")}</div>` : "") +
        `<div class="title">${d.productName || "Item"}</div>` +
        `<div class="box">${d.contextInsight || ""}<br>New: <b>${d.estimatedPriceRange || "N/A"}</b> · Used: <b>${d.usedPriceRange || "N/A"}</b><br>Condition: ${d.condition || "N/A"} · Era: ${d.manufacturingEra || "N/A"}</div>`;
      const alt = d.cheaperSimilarModel;
      const altEl = document.getElementById("outAlt");
      if (alt && alt.name) {
        altEl.classList.remove("hidden");
        altEl.innerHTML = `<b>Cheaper alternative:</b> ${alt.name} (${alt.estimatedPrice}) — ${alt.why} <a href="${alt.searchUrl || "#"}" target="_blank" rel="noopener">Search</a>`;
      } else altEl.classList.add("hidden");
      document.getElementById("outStores").innerHTML = stores.map(r =>
        `<div class="box"><b>${r.name}</b> — ${r.estimatedPrice} (${r.trustScore})<br><small>${r.trustReason}</small> <a href="${r.searchUrl}" target="_blank" rel="noopener">Open</a></div>`).join("");
      const rk = d.riskierCheaperOption, rkEl = document.getElementById("outRisk");
      if (rk && rk.source) {
        rkEl.classList.remove("hidden");
        rkEl.innerHTML = `<b>Higher-risk deal:</b> ${rk.source} — ${rk.estimatedPrice}. ${rk.riskWarning} <a href="${rk.searchUrl || "#"}" target="_blank" rel="noopener">View</a>`;
      } else rkEl.classList.add("hidden");
      summary = `${d.productName || "Item"}: ${d.estimatedPriceRange || ""} (Used: ${d.usedPriceRange || ""})\n` + stores.map(r => `${r.name}: ${r.estimatedPrice}`).join("\n");
      document.getElementById("results").classList.remove("hidden");
    }

    async function runCheck() {
      const query = document.getElementById("queryIn").value.trim();
      if (!imgs.length && !query) return alert("Add a photo or type an item name first.");
      loading.classList.remove("hidden"); results.classList.add("hidden"); setStatus("");
      try {
        const res = await fetch("/analyze", {
          method: "POST", headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ images: imgs, hint: query, currency: currency() })
        });
        const data = await res.json();
        if (data.error) throw new Error(data.error);
        renderRes(data, imgs);
        saveHist(data, imgs[0] || "");
      } catch (e) { setStatus("Error: " + e.message); }
      finally { loading.classList.add("hidden"); }
    }

    const drop = document.getElementById("drop");
    ["dragenter","dragover"].forEach(e => drop.addEventListener(e, ev => { ev.preventDefault(); drop.style.borderColor = "#fff"; }));
    ["dragleave","drop"].forEach(e => drop.addEventListener(e, ev => { ev.preventDefault(); drop.style.borderColor = ""; }));
    drop.addEventListener("drop", ev => onFiles({ target: { files: [...(ev.dataTransfer.files || [])].filter(f => f.type.startsWith("image/")), value: "" } }));

    function copyOut() { if (summary) navigator.clipboard.writeText(summary).then(() => alert("Copied!")); }
    loadPrefs(); renderHist();
  </script>
</body>
</html>"""

SYSTEM_PROMPT = """Return ONLY valid JSON:
{"productName":"","contextInsight":"","estimatedPriceRange":"","usedPriceRange":"","condition":"","manufacturingEra":"","cheaperSimilarModel":{"name":"","estimatedPrice":"","why":"","searchUrl":""},"retailers":[{"name":"","estimatedPrice":"","trustScore":"High","trustReason":"","searchUrl":""}],"riskierCheaperOption":{"source":"","estimatedPrice":"","riskWarning":"","searchUrl":""}}
Use requested currency. Include 3 mainstream stores sorted cheapest to highest. Support text-only queries when no image is provided."""

def extract_json(text):
    t = re.sub(r"^```(?:json)?\s*|\s*```$", "", text.strip())
    return json.loads(t)

@app.route("/")
def home(): return HTML_PAGE

@app.route("/analyze", methods=["POST"])
def analyze():
    key = os.environ.get("GEMINI_API_KEY", "").strip().strip('"').strip("'")
    if not key: return jsonify({"error": "Missing GEMINI_API_KEY"}), 500
    try:
        data = request.json or {}
        imgs = data.get("images") or []
        hint = (data.get("hint") or "").strip()
        curr = (data.get("currency") or "USD").strip()
        if not imgs and not hint: return jsonify({"error": "Provide a photo or item name."}), 400
        contents = [f"Price check in {curr}. Item/note: {hint or 'from photo'}. Give cheaper alternative, 3 mainstream stores, and risky cheaper option if any."]
        for b64 in imgs:
            enc = b64.split(",", 1)[1] if "," in b64 else b64
            contents.append(types.Part.from_bytes(data=base64.b64decode(enc), mime_type="image/jpeg"))
        resp = genai.Client(api_key=key).models.generate_content(
            model="gemini-3.5-flash-lite", contents=contents,
            config=types.GenerateContentConfig(system_instruction=SYSTEM_PROMPT, temperature=0.2),
        )
        return jsonify(extract_json(resp.text))
    except Exception as e:
        return jsonify({"error": str(e)}), 500

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 5000)))

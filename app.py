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
  <meta name="theme-color" content="#081226" />
  <title>PriceSnap</title>
  <link rel="preconnect" href="https://fonts.googleapis.com">
  <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
  <link href="https://fonts.googleapis.com/css2?family=Caveat:wght@500;600;700&family=Outfit:wght@400;600;700&family=Space+Mono:wght@400;700&display=swap" rel="stylesheet">
  <style>
    :root {
      --bg-top: #12264a; --bg-dark: #081226; --card-bg: #10203d; --drop-bg: #0b1730;
      --border-col: #2b4c7e; --accent: #7dd3fc; --bright: #e0f2fe; --warn-amber: #fde68a;
      --font-main: 'Caveat', 'Comic Sans MS', cursive; --base-size: 25px; --card-blur: none;
    }
    body[data-theme="neon"] { --bg-top:#09262a; --bg-dark:#040d10; --card-bg:#0a1b1f; --drop-bg:#061216; --border-col:#164e63; --accent:#22d3ee; --bright:#ecfeff; }
    body[data-theme="purple"] { --bg-top:#261447; --bg-dark:#0d071a; --card-bg:#190e30; --drop-bg:#110922; --border-col:#4c1d95; --accent:#c4b5fd; --bright:#f5f3ff; }
    body[data-theme="emerald"] { --bg-top:#0b2b22; --bg-dark:#04120e; --card-bg:#0b1f19; --drop-bg:#061611; --border-col:#065f46; --accent:#6ee7b7; --bright:#ecfdf5; }
    body[data-theme="sunset"] { --bg-top:#38182e; --bg-dark:#140912; --card-bg:#24101f; --drop-bg:#190a15; --border-col:#831843; --accent:#fda4af; --bright:#fff1f2; }
    body[data-font="modern"] { --font-main: 'Outfit', system-ui, sans-serif; --base-size: 18px; }
    body[data-font="mono"] { --font-main: 'Space Mono', ui-monospace, monospace; --base-size: 15px; }
    body[data-style="glass"] { --card-bg: rgba(16,32,61,0.58); --drop-bg: rgba(11,23,48,0.52); --card-blur: blur(12px); }

    * { box-sizing: border-box; font-family: var(--font-main); color: var(--accent); }
    body {
      margin: 0; padding: 22px 16px 72px;
      background: radial-gradient(circle at top, var(--bg-top), var(--bg-dark) 68%);
      min-height: 100vh; font-size: var(--base-size); line-height: 1.65;
    }
    .container { max-width: 760px; margin: 0 auto; }
    header { text-align: center; margin-bottom: 20px; }
    .badge {
      display: inline-block; padding: 4px 14px; border-radius: 999px;
      border: 1px solid var(--border-col); background: var(--drop-bg);
      font-size: 0.72em; letter-spacing: 0.04em; color: var(--bright);
    }
    h1 { font-size: 2.35em; margin: 6px 0 4px; line-height: 1.08; color: var(--bright); }
    .subtitle { font-size: 0.96em; opacity: 0.92; }
    .top-bar, .top-actions, .btn-row, .custom-grid { display: flex; flex-wrap: wrap; gap: 10px; align-items: center; }
    .top-bar { justify-content: space-between; margin-bottom: 16px; }
    .btn-row { display: grid; grid-template-columns: repeat(3, 1fr); margin-top: 14px; }
    .custom-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(150px, 1fr)); margin-top: 10px; }
    .card {
      background: var(--card-bg); border: 1.5px solid var(--border-col);
      backdrop-filter: var(--card-blur); -webkit-backdrop-filter: var(--card-blur);
      border-radius: 20px; padding: 22px; margin-bottom: 20px;
      box-shadow: 0 12px 32px rgba(0,0,0,0.28);
    }
    .drop-zone {
      background: var(--drop-bg); border: 2.5px dashed var(--accent);
      border-radius: 16px; min-height: 185px; padding: 22px 16px;
      display: flex; flex-direction: column; align-items: center; justify-content: center;
      text-align: center; cursor: pointer;
    }
    .drop-zone.dragover { border-color: var(--bright); }
    .drop-title { font-size: 1.25em; font-weight: 700; color: var(--bright); }
    .drop-hint { font-size: 0.9em; opacity: 0.85; margin-top: 4px; }
    input, select, button {
      background: var(--drop-bg); border: 1.5px solid var(--accent);
      border-radius: 12px; padding: 9px 14px; font-size: 0.94em; color: var(--bright);
    }
    .hint-input { width: 100%; margin-top: 14px; }
    button { font-weight: 700; cursor: pointer; }
    button:hover { background: var(--accent); color: var(--bg-dark); }
    .snap-main-btn {
      width: 100%; margin-top: 16px; padding: 12px 16px; font-size: 1.12em;
      background: var(--accent); color: var(--bg-dark); border-radius: 14px;
    }
    .cam-viewport { width: 100%; max-height: 360px; border-radius: 12px; background: #000; margin-top: 10px; overflow: hidden; flex: 1; }
    video { width: 100%; height: 100%; max-height: 360px; display: block; object-fit: contain; }
    #camBox.fs-fake {
      position: fixed; inset: 0; z-index: 9999; margin: 0; border-radius: 0;
      background: #040914; display: flex; flex-direction: column; padding: 18px;
    }
    #camBox.fs-fake .cam-viewport, #camBox:fullscreen .cam-viewport { max-height: none; flex: 1; }
    #camBox.fs-fake video, #camBox:fullscreen video { max-height: none; height: 100%; }
    .conf-pill {
      display: inline-block; padding: 3px 12px; border-radius: 999px; font-size: 0.84em;
      font-weight: 700; margin-left: 8px; border: 1.5px solid currentColor;
    }
    .conf-high { color: #6ee7b7; background: rgba(16,185,129,0.14); }
    .conf-med { color: #fde68a; background: rgba(251,191,36,0.14); }
    .conf-low { color: #fca5a5; background: rgba(248,113,113,0.16); }
    .preview-grid { display: flex; flex-wrap: wrap; gap: 10px; margin-top: 14px; }
    .preview-item { position: relative; width: 96px; height: 96px; border-radius: 12px; overflow: hidden; border: 1.5px solid var(--accent); }
    .preview-item img { width: 100%; height: 100%; object-fit: cover; }
    .remove-btn { position: absolute; top: 4px; right: 4px; padding: 0 7px; font-size: 0.78em; background: rgba(8,18,38,0.9); color: #fff; }
    .info-box { background: var(--drop-bg); border: 1.5px solid var(--border-col); border-radius: 14px; padding: 14px 16px; margin: 12px 0; }
    .risk-box { background: rgba(251,191,36,0.08); border: 1.5px dashed var(--warn-amber); border-radius: 14px; padding: 14px 16px; margin: 12px 0; }
    .risk-title, #camStatus { color: var(--warn-amber); font-weight: 700; }
    #camStatus { margin-top: 10px; font-size: 0.9em; white-space: pre-wrap; }
    .title { color: var(--bright); font-weight: 700; font-size: 1.2em; }
    .hist-item { display: flex; justify-content: space-between; align-items: center; gap: 10px; background: var(--drop-bg); border: 1.5px solid var(--border-col); border-radius: 12px; padding: 10px 14px; margin-bottom: 10px; }
    .hidden { display: none; }
    @media (max-width: 520px) { .btn-row { grid-template-columns: 1fr; } }
  </style>
</head>
<body data-theme="navy" data-font="caveat" data-style="solid">
  <div class="container">
    <header>
      <div class="badge">GLOBAL VISUAL PRICE CHECKER</div>
      <h1>PriceSnap</h1>
      <div class="subtitle">Snap or type any item worldwide to check cost, reliability, stock, and stores.</div>
    </header>

    <div class="top-bar">
      <select id="currencySelect">
        <option value="AUTO">Auto Currency</option>
        <option value="AUD">AUD ($)</option><option value="USD">USD ($)</option>
        <option value="GBP">GBP (£)</option><option value="EUR">EUR (€)</option>
      </select>
      <div class="top-actions">
        <button type="button" onclick="togglePanel('customizePanel')">Customize</button>
        <button type="button" onclick="togglePanel('historyPanel')">History (<span id="histCount">0</span>)</button>
      </div>
    </div>

    <div id="customizePanel" class="card hidden">
      <div class="title">Customize Your Look</div>
      <div class="custom-grid">
        <select id="themeSelect" onchange="applyPrefs()">
          <option value="navy">Deep Navy</option><option value="neon">Cyber Neon</option>
          <option value="purple">Midnight Purple</option><option value="emerald">Forest Emerald</option>
          <option value="sunset">Sunset Slate</option>
        </select>
        <select id="fontSelect" onchange="applyPrefs()">
          <option value="caveat">Caveat</option><option value="modern">Outfit</option><option value="mono">Space Mono</option>
        </select>
        <select id="styleSelect" onchange="applyPrefs()">
          <option value="solid">Classic Solid</option><option value="glass">Frosted Glass</option>
        </select>
      </div>
    </div>

    <div id="historyPanel" class="card hidden">
      <div class="top-bar"><div class="title">Saved Scan History</div><button type="button" onclick="clearHist()">Delete All</button></div>
      <div id="historyList"></div>
    </div>

    <div class="card">
      <div id="dropZone" class="drop-zone" onclick="document.getElementById('fileInput').click()">
        <div class="drop-title">Drag &amp; Drop Any Photo Here</div>
        <div class="drop-hint">Or tap to upload a photo—or type an item name below.</div>
      </div>
      <input type="file" id="nativeCamInput" accept="image/*" capture="environment" class="hidden" onchange="onFiles(event)" />
      <input type="file" id="fileInput" accept="image/*" multiple class="hidden" onchange="onFiles(event)" />
      <input type="text" id="textHint" class="hint-input" placeholder="Item name or note (e.g., iPhone 16e, size, condition)..." />
      <div class="btn-row">
        <button type="button" onclick="handleCameraBtn()">Camera</button>
        <button type="button" onclick="document.getElementById('fileInput').click()">Upload</button>
        <button type="button" onclick="resetAll()">Clear</button>
      </div>

      <div id="camBox" class="info-box hidden">
        <div class="cam-viewport">
          <video id="camVideo" autoplay playsinline muted></video>
        </div>
        <div class="btn-row" style="grid-template-columns: repeat(3, 1fr);">
          <button type="button" onclick="snapFrame()">Snap Frame</button>
          <button type="button" id="fsBtn" onclick="toggleFullscreenCam()">Fullscreen</button>
          <button type="button" onclick="closeCam()">Close Camera</button>
        </div>
      </div>

      <div id="camStatus"></div>
      <div id="previewGrid" class="preview-grid"></div>
      <button type="button" class="snap-main-btn" onclick="runSnap()">Snap &amp; Check</button>
    </div>

    <div id="loading" class="card hidden"><div class="title">Checking cost, reliability, stock, and stores...</div></div>

    <div id="results" class="card hidden">
      <div id="outMeta"></div>
      <div id="outAlt" class="info-box hidden"></div>
      <div class="title" style="margin-top:16px;">Where to Buy &amp; Stock</div>
      <div id="outStores"></div>
      <div id="outRisk" class="risk-box hidden"></div>
    </div>
  </div>

  <canvas id="camCanvas" class="hidden"></canvas>
  <script>
    let images = [], camStream = null;
    const HKEY = "pricesnap_history_v1", PKEY = "pricesnap_prefs_v1";

    function isMobile() {
      return /iPhone|iPad|iPod|Android/i.test(navigator.userAgent || "") || (navigator.maxTouchPoints > 1 && /Macintosh/i.test(navigator.userAgent || ""));
    }
    function esc(s) {
      return String(s || "").replace(/[&<>"']/g, function(c) {
        return {"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c];
      });
    }
    function setStatus(m) {
      const el = document.getElementById("camStatus");
      el.textContent = m || "";
      el.style.display = m ? "block" : "none";
    }
    function togglePanel(id) {
      ["customizePanel","historyPanel"].forEach(function(k) {
        const el = document.getElementById(k);
        if (k === id) el.classList.toggle("hidden");
        else el.classList.add("hidden");
      });
      if (id === "historyPanel") renderHist();
    }
    function applyPrefs() {
      const theme = document.getElementById("themeSelect").value;
      const font = document.getElementById("fontSelect").value;
      const style = document.getElementById("styleSelect").value;
      document.body.setAttribute("data-theme", theme);
      document.body.setAttribute("data-font", font);
      document.body.setAttribute("data-style", style);
      try { localStorage.setItem(PKEY, JSON.stringify({ theme: theme, font: font, style: style })); } catch (e) {}
    }
    function loadPrefs() {
      try {
        const p = JSON.parse(localStorage.getItem(PKEY) || "{}");
        if (p.theme) document.getElementById("themeSelect").value = p.theme;
        if (p.font) document.getElementById("fontSelect").value = p.font;
        if (p.style) document.getElementById("styleSelect").value = p.style;
      } catch (e) {}
      applyPrefs();
    }
    function detectCurrency() {
      const sel = document.getElementById("currencySelect").value;
      if (sel !== "AUTO") return sel;
      const tz = Intl.DateTimeFormat().resolvedOptions().timeZone || "";
      if (tz.indexOf("Australia") !== -1) return "AUD";
      if (tz.indexOf("London") !== -1) return "GBP";
      if (tz.indexOf("Europe") !== -1) return "EUR";
      return "USD";
    }
    function handleCameraBtn() {
      if (isMobile()) {
        document.getElementById("nativeCamInput").click();
      } else {
        openDesktopCam();
      }
    }
    async function openDesktopCam() {
      setStatus("Requesting camera...");
      if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
        document.getElementById("fileInput").click();
        return;
      }
      closeCam();
      try {
        camStream = await navigator.mediaDevices.getUserMedia({ video: true, audio: false });
        const v = document.getElementById("camVideo");
        v.srcObject = camStream;
        document.getElementById("camBox").classList.remove("hidden");
        await v.play();
        setStatus("Camera live.");
      } catch (e) {
        setStatus("Camera blocked (" + e.name + "): " + e.message + "\\nCheck permissions or use Upload.");
      }
    }
    function updateFsLabel() {
      const box = document.getElementById("camBox");
      const active = document.fullscreenElement === box || box.classList.contains("fs-fake");
      document.getElementById("fsBtn").textContent = active ? "Exit Fullscreen" : "Fullscreen";
    }
    async function toggleFullscreenCam() {
      const box = document.getElementById("camBox");
      if (document.fullscreenElement === box) {
        try { await document.exitFullscreen(); } catch (e) {}
        box.classList.remove("fs-fake");
        updateFsLabel();
        return;
      }
      if (box.classList.contains("fs-fake")) {
        box.classList.remove("fs-fake");
        updateFsLabel();
        return;
      }
      if (box.requestFullscreen) {
        try {
          await box.requestFullscreen();
          updateFsLabel();
          return;
        } catch (e) {}
      }
      box.classList.add("fs-fake");
      updateFsLabel();
    }
    document.addEventListener("fullscreenchange", updateFsLabel);
    function exitFullscreenCam() {
      const box = document.getElementById("camBox");
      box.classList.remove("fs-fake");
      if (document.fullscreenElement === box && document.exitFullscreen) {
        document.exitFullscreen().catch(function() {});
      }
      updateFsLabel();
    }
    function closeCam() {
      exitFullscreenCam();
      if (camStream) { camStream.getTracks().forEach(function(t) { t.stop(); }); camStream = null; }
      document.getElementById("camVideo").srcObject = null;
      document.getElementById("camBox").classList.add("hidden");
    }
    function snapFrame() {
      const v = document.getElementById("camVideo"), c = document.getElementById("camCanvas");
      if (!v.videoWidth) { setStatus("Camera not ready yet."); return; }
      const outScale = Math.min(1, 1024 / Math.max(v.videoWidth, v.videoHeight));
      c.width = Math.round(v.videoWidth * outScale);
      c.height = Math.round(v.videoHeight * outScale);
      c.getContext("2d").drawImage(v, 0, 0, c.width, c.height);
      images.push(c.toDataURL("image/jpeg", 0.82));
      renderPreviews(); closeCam(); setStatus("Captured frame.");
    }
    function toJpeg(file) {
      return new Promise(function(res, rej) {
        const fr = new FileReader();
        fr.onload = function() {
          const im = new Image();
          im.onload = function() {
            const s = Math.min(1, 1024 / Math.max(im.width, im.height));
            const c = document.createElement("canvas");
            c.width = Math.round(im.width * s); c.height = Math.round(im.height * s);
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
        try { images.push(await toJpeg(files[i])); }
        catch (err) {
          const fr = new FileReader();
          images.push(await new Promise(function(r) { fr.onload = function() { r(fr.result); }; fr.readAsDataURL(files[i]); }));
        }
      }
      renderPreviews();
    }
    function removeImg(i) { images.splice(i, 1); renderPreviews(); }
    function renderPreviews() {
      document.getElementById("previewGrid").innerHTML = images.map(function(s, i) {
        return '<div class="preview-item"><img src="' + s + '" /><button type="button" class="remove-btn" onclick="removeImg(' + i + ')">X</button></div>';
      }).join("");
    }
    function resetAll() {
      closeCam(); images = []; renderPreviews();
      document.getElementById("textHint").value = "";
      setStatus(""); document.getElementById("results").classList.add("hidden");
    }
    function getHist() { try { return JSON.parse(localStorage.getItem(HKEY) || "[]"); } catch (e) { return []; } }
    function saveHist(data) {
      const list = getHist();
      list.unshift({ date: new Date().toLocaleDateString(), data: data });
      if (list.length > 20) list.length = 20;
      try { localStorage.setItem(HKEY, JSON.stringify(list)); } catch (e) {}
      renderHist();
    }
    function delHist(i) { const l = getHist(); l.splice(i, 1); localStorage.setItem(HKEY, JSON.stringify(l)); renderHist(); }
    function clearHist() { localStorage.removeItem(HKEY); renderHist(); }
    function renderHist() {
      const l = getHist();
      document.getElementById("histCount").textContent = l.length;
      document.getElementById("historyList").innerHTML = l.length ? l.map(function(x, i) {
        const lvl = normalizeConfidence(x.data).level;
        return '<div class="hist-item"><div style="cursor:pointer;flex:1" onclick="loadHist(' + i + ')"><div class="title">' + esc(x.data.productName || "Item") + '</div><div>' + esc(x.data.estimatedPriceRange || "") + ' · ' + esc(lvl) + ' · ' + esc(x.date) + '</div></div><button type="button" onclick="delHist(' + i + ')">Delete</button></div>';
      }).join("") : '<div class="info-box">No saved scans yet.</div>';
    }
    function loadHist(i) {
      const x = getHist()[i];
      if (!x) return;
      renderRes(x.data);
      document.getElementById("historyPanel").classList.add("hidden");
    }
    function normalizeConfidence(d) {
      const raw = String(d.confidenceLabel || d.confidence || "").toLowerCase();
      const score = Number(d.confidenceScore);
      let level = "Medium Confidence";
      if (raw.indexOf("high") !== -1 || (!isNaN(score) && score >= 80)) level = "High Confidence";
      else if (raw.indexOf("low") !== -1 || (!isNaN(score) && score < 55)) level = "Low Confidence";
      const cls = level === "High Confidence" ? "conf-high" : (level === "Low Confidence" ? "conf-low" : "conf-med");
      const pct = !isNaN(score) && score > 0 ? " (" + Math.round(score) + "%)" : "";
      return { level: level, cls: cls, pct: pct };
    }
    function renderRes(d) {
      const stores = d.retailers || [];
      const conf = normalizeConfidence(d);
      document.getElementById("outMeta").innerHTML =
        '<div class="title">' + esc(d.productName || "Item") + '<span class="conf-pill ' + conf.cls + '">' + esc(conf.level + conf.pct) + '</span></div>' +
        '<div class="info-box">' +
        '<div><b>Summary:</b> ' + esc(d.contextInsight || "") + '</div>' +
        '<div><b>Cost:</b> ' + esc(d.estimatedPriceRange || "N/A") + ' (Used: ' + esc(d.usedPriceRange || "N/A") + ')</div>' +
        '<div><b>Reliability:</b> ' + esc(d.reliability || "N/A") + '</div>' +
        '<div><b>Stock:</b> ' + esc(d.stockStatus || "N/A") + '</div>' +
        (d.confidenceReason ? '<div><b>Confidence Note:</b> ' + esc(d.confidenceReason) + '</div>' : '') +
        '</div>';
      const alt = d.cheaperSimilarModel, altEl = document.getElementById("outAlt");
      if (alt && alt.name) {
        altEl.classList.remove("hidden");
        altEl.innerHTML = '<b>Cheaper Alternative:</b> ' + esc(alt.name) + ' (' + esc(alt.estimatedPrice) + ') — ' + esc(alt.why);
      } else { altEl.classList.add("hidden"); }
      document.getElementById("outStores").innerHTML = stores.map(function(r) {
        return '<div class="info-box"><div class="title">' + esc(r.name) + ' — ' + esc(r.estimatedPrice) + '</div><div>Trust: ' + esc(r.trustScore) + ' · Stock: ' + esc(r.stock || "Check online") + '</div><div>' + esc(r.trustReason || "") + '</div></div>';
      }).join("");
      const rk = d.riskierCheaperOption, rkEl = document.getElementById("outRisk");
      if (rk && rk.source) {
        rkEl.classList.remove("hidden");
        rkEl.innerHTML = '<div class="risk-title">Higher-Risk Deal: ' + esc(rk.source) + ' — ' + esc(rk.estimatedPrice) + '</div><div>' + esc(rk.riskWarning) + '</div>';
      } else { rkEl.classList.add("hidden"); }
      document.getElementById("results").classList.remove("hidden");
    }
    async function runSnap() {
      const hint = document.getElementById("textHint").value.trim();
      if (!images.length && !hint) { setStatus("Type an item name or add a photo first."); return; }
      document.getElementById("loading").classList.remove("hidden");
      document.getElementById("results").classList.add("hidden");
      setStatus("");
      try {
        const res = await fetch("/analyze", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ images: images, hint: hint, currency: detectCurrency() })
        });
        const text = await res.text();
        let data;
        try { data = JSON.parse(text); } catch (e) { throw new Error("Non-JSON response (" + res.status + ")"); }
        if (!res.ok || data.error) throw new Error(data.error || ("HTTP " + res.status));
        renderRes(data); saveHist(data);
      } catch (e) { setStatus("Check failed: " + e.message); }
      finally { document.getElementById("loading").classList.add("hidden"); }
    }
    const dropZone = document.getElementById("dropZone");
    ["dragenter","dragover"].forEach(function(evt) { dropZone.addEventListener(evt, function(e) { e.preventDefault(); dropZone.classList.add("dragover"); }); });
    ["dragleave","drop"].forEach(function(evt) { dropZone.addEventListener(evt, function(e) { e.preventDefault(); dropZone.classList.remove("dragover"); }); });
    dropZone.addEventListener("drop", function(e) {
      const files = Array.prototype.slice.call(e.dataTransfer.files || []).filter(function(f) { return f.type.indexOf("image/") === 0; });
      onFiles({ target: { files: files, value: "" } });
    });
    loadPrefs(); renderHist();
  </script>
</body>
</html>"""

SYSTEM_PROMPT = """Return ONLY valid JSON:
{
  "productName": "Product name",
  "confidenceLabel": "High Confidence | Medium Confidence | Low Confidence",
  "confidenceScore": 85,
  "confidenceReason": "Short reason for confidence level (e.g., clear label, blurry angle, text-only)",
  "contextInsight": "1 short sentence summary",
  "estimatedPriceRange": "New retail price range in requested currency",
  "usedPriceRange": "Secondhand price range in requested currency",
  "reliability": "Reliability & durability note",
  "stockStatus": "Typical stock availability",
  "cheaperSimilarModel": {"name": "", "estimatedPrice": "", "why": ""},
  "retailers": [{"name": "", "estimatedPrice": "", "trustScore": "High", "trustReason": "", "stock": ""}],
  "riskierCheaperOption": {"source": "", "estimatedPrice": "", "riskWarning": ""}
}
Include 3 mainstream stores sorted cheapest to most expensive. Support text-only queries."""

def extract_json(text):
    m = re.search(r"\{.*\}", text or "", re.S)
    if not m:
        raise ValueError("Model did not return JSON.")
    return json.loads(m.group(0))

def parse_data_url(raw):
    mime = "image/jpeg"
    enc = raw or ""
    if raw.startswith("data:") and "," in raw:
        header, enc = raw.split(",", 1)
        m = re.match(r"data:([^;]+);base64", header)
        if m:
            mime = m.group(1)
    enc = re.sub(r"\s+", "", enc)
    return base64.b64decode(enc), mime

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
        contents = [f"Price check in {curr}. Item/note: {hint or 'from photo'}. Include confidenceLabel (High/Medium/Low Confidence), confidenceScore, confidenceReason, cost, reliability, stock status, cheaper alternative, 3 mainstream stores with stock, and risky cheaper option."]
        for b64 in imgs[:3]:
            img_bytes, mime = parse_data_url(b64)
            contents.append(types.Part.from_bytes(data=img_bytes, mime_type=mime))
        with genai.Client(api_key=key) as client:
            resp = client.models.generate_content(
                model="gemini-3.5-flash-lite",
                contents=contents,
                config=types.GenerateContentConfig(system_instruction=SYSTEM_PROMPT, temperature=0.2),
            )
        return jsonify(extract_json(resp.text))
    except Exception as e:
        return jsonify({"error": str(e)}), 500

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 5000)))

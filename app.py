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
  <link href="https://fonts.googleapis.com/css2?family=Caveat:wght@500;600;700&family=Inter:wght@400;600;700&family=Outfit:wght@400;600;700&family=Playfair+Display:wght@500;700&family=Space+Mono:wght@400;700&display=swap" rel="stylesheet">
  <style>
    :root {
      --bg-top: #12264a; --bg-dark: #081226; --card-bg: #10203d; --drop-bg: #0b1730;
      --border-col: #2b4c7e; --accent: #7dd3fc; --bright: #e0f2fe; --warn-amber: #fde68a;
      --good: #6ee7b7; --bad: #fca5a5;
      --font-main: 'Caveat', 'Comic Sans MS', cursive; --base-scale: 1; --card-blur: none;
      --card-pad: 22px; --glow: 0 12px 32px rgba(0,0,0,0.32);
    }
    body[data-theme="neon"] { --bg-top:#09262a; --bg-dark:#040d10; --card-bg:#0a1b1f; --drop-bg:#061216; --border-col:#164e63; --accent:#22d3ee; --bright:#ecfeff; }
    body[data-theme="purple"] { --bg-top:#261447; --bg-dark:#0d071a; --card-bg:#190e30; --drop-bg:#110922; --border-col:#4c1d95; --accent:#c4b5fd; --bright:#f5f3ff; }
    body[data-theme="emerald"] { --bg-top:#0b2b22; --bg-dark:#04120e; --card-bg:#0b1f19; --drop-bg:#061611; --border-col:#065f46; --accent:#6ee7b7; --bright:#ecfdf5; }
    body[data-theme="sunset"] { --bg-top:#38182e; --bg-dark:#140912; --card-bg:#24101f; --drop-bg:#190a15; --border-col:#831843; --accent:#fda4af; --bright:#fff1f2; }
    body[data-theme="amber"] { --bg-top:#3b2509; --bg-dark:#120b03; --card-bg:#241808; --drop-bg:#170f05; --border-col:#92400e; --accent:#fbbf24; --bright:#fef3c7; }
    body[data-theme="rose"] { --bg-top:#3d1229; --bg-dark:#14050d; --card-bg:#260c1a; --drop-bg:#180710; --border-col:#9d174d; --accent:#f472b6; --bright:#fce7f3; }
    body[data-theme="nordic"] { --bg-top:#1e293b; --bg-dark:#0b1120; --card-bg:#152033; --drop-bg:#0e1624; --border-col:#334155; --accent:#93c5fd; --bright:#f1f5f9; }

    body[data-font="caveat"] { --font-main: 'Caveat', cursive; --font-base: 25px; }
    body[data-font="outfit"] { --font-main: 'Outfit', sans-serif; --font-base: 17px; }
    body[data-font="inter"] { --font-main: 'Inter', sans-serif; --font-base: 16px; }
    body[data-font="mono"] { --font-main: 'Space Mono', monospace; --font-base: 14.5px; }
    body[data-font="serif"] { --font-main: 'Playfair Display', Georgia, serif; --font-base: 17px; }

    body[data-style="glass"] { --card-bg: rgba(16,32,61,0.58); --drop-bg: rgba(11,23,48,0.52); --card-blur: blur(14px); }
    body[data-style="outline"] { --card-bg: transparent; --drop-bg: rgba(8,18,38,0.45); --border-col: var(--accent); --glow: none; }
    body[data-density="compact"] { --card-pad: 15px; }
    body[data-glow="on"] { --glow: 0 0 0 1px rgba(125,211,252,0.16), 0 16px 40px rgba(0,0,0,0.45); }
    body[data-glow="off"] { --glow: none; }

    * { box-sizing: border-box; font-family: var(--font-main); color: var(--accent); }
    body {
      margin: 0; padding: 22px 16px 76px;
      background: radial-gradient(circle at top, var(--bg-top), var(--bg-dark) 70%);
      min-height: 100vh; font-size: calc(var(--font-base, 24px) * var(--base-scale)); line-height: 1.55;
    }
    .container { max-width: 840px; margin: 0 auto; }
    header { text-align: center; margin-bottom: 18px; }
    .badge {
      display: inline-block; padding: 4px 14px; border-radius: 999px;
      border: 1px solid var(--border-col); background: var(--drop-bg);
      font-size: 0.72em; letter-spacing: 0.05em; color: var(--bright);
    }
    h1 { font-size: 2.35em; margin: 6px 0 4px; line-height: 1.08; color: var(--bright); }
    .subtitle { font-size: 0.94em; opacity: 0.92; }

    .nav-strip {
      display: flex; flex-wrap: wrap; gap: 8px; align-items: center;
      justify-content: space-between; margin-bottom: 16px;
    }
    .nav-tabs { display: flex; flex-wrap: wrap; gap: 8px; align-items: center; }
    .tab-btn.active { background: var(--accent); color: var(--bg-dark); }

    .btn-row { display: grid; grid-template-columns: repeat(3, 1fr); gap: 10px; margin-top: 12px; }
    .input-pair { display: grid; grid-template-columns: 2.2fr 1fr; gap: 10px; margin-top: 14px; }
    .custom-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(180px, 1fr)); gap: 12px; margin-top: 12px; }
    .compare-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(220px, 1fr)); gap: 12px; margin-top: 12px; }
    .pros-cons { display: grid; grid-template-columns: repeat(2, 1fr); gap: 12px; margin: 12px 0; }

    .card {
      background: var(--card-bg); border: 1.5px solid var(--border-col);
      backdrop-filter: var(--card-blur); -webkit-backdrop-filter: var(--card-blur);
      border-radius: 20px; padding: var(--card-pad); margin-bottom: 18px;
      box-shadow: var(--glow);
    }
    .field-label { display: block; font-size: 0.84em; color: var(--bright); margin-bottom: 4px; font-weight: 700; }
    .drop-zone {
      background: var(--drop-bg); border: 2.5px dashed var(--accent);
      border-radius: 16px; min-height: 165px; padding: 20px 16px;
      display: flex; flex-direction: column; align-items: center; justify-content: center;
      text-align: center; cursor: pointer;
    }
    .drop-zone.dragover { border-color: var(--bright); }
    .drop-title { font-size: 1.25em; font-weight: 700; color: var(--bright); }
    .drop-hint { font-size: 0.9em; opacity: 0.85; margin-top: 4px; }

    input, select, button {
      background: var(--drop-bg); border: 1.5px solid var(--accent);
      border-radius: 12px; padding: 9px 14px; font-size: 0.92em; color: var(--bright);
    }
    input[type="range"] { padding: 4px 0; accent-color: var(--accent); }
    input[type="number"]::-webkit-outer-spin-button,
    input[type="number"]::-webkit-inner-spin-button { -webkit-appearance: none; margin: 0; }
    input[type="number"] { -moz-appearance: textfield; }
    .hint-input { width: 100%; }
    button { font-weight: 700; cursor: pointer; }
    button:hover { background: var(--accent); color: var(--bg-dark); }
    .snap-main-btn {
      width: 100%; margin-top: 14px; padding: 12px 16px; font-size: 1.12em;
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

    .pill {
      display: inline-block; padding: 2px 11px; border-radius: 999px; font-size: 0.8em;
      font-weight: 700; margin-left: 6px; border: 1.5px solid currentColor; vertical-align: middle;
    }
    .pill-high, .pill-buy { color: var(--good); background: rgba(16,185,129,0.14); }
    .pill-med, .pill-wait { color: var(--warn-amber); background: rgba(251,191,36,0.14); }
    .pill-low { color: var(--bad); background: rgba(248,113,113,0.16); }
    .pill-score { color: var(--bright); background: rgba(125,211,252,0.16); }

    .preview-grid { display: flex; flex-wrap: wrap; gap: 10px; margin-top: 12px; }
    .preview-item { position: relative; width: 92px; height: 92px; border-radius: 12px; overflow: hidden; border: 1.5px solid var(--accent); }
    .preview-item img { width: 100%; height: 100%; object-fit: cover; }
    .remove-btn { position: absolute; top: 4px; right: 4px; padding: 0 7px; font-size: 0.78em; background: rgba(8,18,38,0.9); color: #fff; }
    .info-box { background: var(--drop-bg); border: 1.5px solid var(--border-col); border-radius: 14px; padding: 14px 16px; margin: 12px 0; }
    .risk-box { background: rgba(251,191,36,0.08); border: 1.5px dashed var(--warn-amber); border-radius: 14px; padding: 14px 16px; margin: 12px 0; }
    .risk-title, #camStatus { color: var(--warn-amber); font-weight: 700; }
    #camStatus { margin-top: 10px; font-size: 0.9em; white-space: pre-wrap; }
    .title { color: var(--bright); font-weight: 700; font-size: 1.18em; }
    .store-link { display: inline-block; margin-top: 6px; padding: 4px 12px; border-radius: 10px; border: 1.5px solid var(--accent); color: var(--bright); text-decoration: none; font-size: 0.88em; font-weight: 700; }
    .store-link:hover { background: var(--accent); color: var(--bg-dark); }
    .hist-item { display: flex; justify-content: space-between; align-items: center; gap: 10px; flex-wrap: wrap; background: var(--drop-bg); border: 1.5px solid var(--border-col); border-radius: 12px; padding: 10px 14px; margin-bottom: 10px; }
    .mini-actions { display: flex; gap: 6px; flex-wrap: wrap; }
    .mini-actions button { padding: 5px 10px; font-size: 0.82em; }
    ul.compact { margin: 6px 0 0; padding-left: 20px; }
    .hidden { display: none !important; }
    @media (max-width: 560px) { .btn-row, .input-pair, .pros-cons { grid-template-columns: 1fr; } }
  </style>
</head>
<body data-theme="navy" data-font="caveat" data-style="solid" data-density="cozy" data-glow="on">
  <div class="container">
    <header>
      <div class="badge">LIVE SEARCH VERIFIED PRICE CHECKER</div>
      <h1>PriceSnap</h1>
      <div class="subtitle">Snap or type any item worldwide for live-checked cost, worth-it score, stock, and stores.</div>
    </header>

    <div class="nav-strip">
      <select id="currencySelect">
        <option value="AUTO">Auto Currency</option>
        <option value="AUD">AUD ($)</option><option value="USD">USD ($)</option>
        <option value="GBP">GBP (£)</option><option value="EUR">EUR (€)</option>
      </select>
      <div class="nav-tabs">
        <button type="button" id="tabScan" class="tab-btn active" onclick="showTab('scan')">Scan</button>
        <button type="button" id="tabHistory" class="tab-btn" onclick="showTab('history')">History (<span id="histCount">0</span>)</button>
        <button type="button" id="tabFavs" class="tab-btn" onclick="showTab('favs')">Saved (<span id="favCount">0</span>)</button>
        <button type="button" id="tabCompare" class="tab-btn" onclick="showTab('compare')">Compare (<span id="cmpCount">0</span>)</button>
        <button type="button" id="tabCustomize" class="tab-btn" onclick="showTab('customize')">Customize</button>
      </div>
    </div>

    <div id="viewScan">
      <div class="card">
        <div id="dropZone" class="drop-zone" onclick="document.getElementById('fileInput').click()">
          <div class="drop-title">Drag &amp; Drop Any Photo Here</div>
          <div class="drop-hint">Or tap to upload a photo—or type an item name below.</div>
        </div>
        <input type="file" id="nativeCamInput" accept="image/*" capture="environment" class="hidden" onchange="onFiles(event)" />
        <input type="file" id="fileInput" accept="image/*" multiple class="hidden" onchange="onFiles(event)" />
        <div class="input-pair">
          <input type="text" id="textHint" class="hint-input" placeholder="Item name or note (e.g., iPhone 16e, size)..." onkeydown="if(event.key==='Enter')runSnap()" />
          <input type="text" inputmode="numeric" id="targetPrice" class="hint-input" placeholder="Target $ (optional)" />
        </div>
        <div class="btn-row">
          <button type="button" onclick="handleCameraBtn()">Camera</button>
          <button type="button" onclick="document.getElementById('fileInput').click()">Upload</button>
          <button type="button" onclick="resetAll()">Clear</button>
        </div>

        <div id="camBox" class="info-box hidden">
          <div class="cam-viewport">
            <video id="camVideo" autoplay playsinline muted></video>
          </div>
          <div class="btn-row">
            <button type="button" onclick="snapFrame()">Snap Frame</button>
            <button type="button" id="fsBtn" onclick="toggleFullscreenCam()">Fullscreen</button>
            <button type="button" onclick="closeCam()">Close Camera</button>
          </div>
        </div>

        <div id="camStatus"></div>
        <div id="previewGrid" class="preview-grid"></div>
        <button type="button" id="snapBtn" class="snap-main-btn" onclick="runSnap()">Snap &amp; Check</button>
      </div>

      <div id="loading" class="card hidden"><div class="title">Searching live sources for cost, worth-it score, stock, and stores...</div></div>

      <div id="results" class="card hidden">
        <div id="outMeta"></div>
        <div class="btn-row" style="margin-top:12px;">
          <button type="button" id="favBtn" onclick="toggleCurrentFav()">☆ Save Favorite</button>
          <button type="button" onclick="pinCurrentCompare()">+ Compare</button>
          <button type="button" onclick="copyCurrentCard()">Copy Card</button>
        </div>
        <div id="outProsCons" class="pros-cons"></div>
        <div id="outAlt" class="info-box hidden"></div>
        <div class="title" style="margin-top:16px;">Where to Buy &amp; Stock</div>
        <div id="outStores"></div>
        <div id="outRisk" class="risk-box hidden"></div>
      </div>
    </div>

    <div id="viewHistory" class="card hidden">
      <div class="top-bar"><div class="title">Scan History</div><button type="button" onclick="clearHist()">Clear History</button></div>
      <div id="historyList"></div>
    </div>

    <div id="viewFavs" class="card hidden">
      <div class="top-bar"><div class="title">Saved Favorites</div><button type="button" onclick="clearFavs()">Clear Favorites</button></div>
      <div id="favList"></div>
    </div>

    <div id="viewCompare" class="card hidden">
      <div class="top-bar"><div class="title">Side-by-Side Compare (max 3)</div><button type="button" onclick="clearCompare()">Clear Compare</button></div>
      <div id="compareList"></div>
    </div>

    <div id="viewCustomize" class="card hidden">
      <div class="top-bar">
        <div class="title">Customize Appearance</div>
        <button type="button" onclick="resetPrefs()">Reset Defaults</button>
      </div>
      <div class="custom-grid">
        <div>
          <label class="field-label" for="themeSelect">Color Theme</label>
          <select id="themeSelect" class="hint-input" onchange="applyPrefs()">
            <option value="navy">Deep Navy</option>
            <option value="neon">Cyber Neon</option>
            <option value="purple">Midnight Purple</option>
            <option value="emerald">Forest Emerald</option>
            <option value="sunset">Sunset Slate</option>
            <option value="amber">Solar Amber</option>
            <option value="rose">Rose Quartz</option>
            <option value="nordic">Nordic Slate</option>
          </select>
        </div>
        <div>
          <label class="field-label" for="fontSelect">Typography</label>
          <select id="fontSelect" class="hint-input" onchange="applyPrefs()">
            <option value="caveat">Caveat (Handwritten)</option>
            <option value="outfit">Outfit (Rounded)</option>
            <option value="inter">Inter (Clean UI)</option>
            <option value="mono">Space Mono (Code)</option>
            <option value="serif">Playfair (Editorial)</option>
          </select>
        </div>
        <div>
          <label class="field-label" for="styleSelect">Card Surface</label>
          <select id="styleSelect" class="hint-input" onchange="applyPrefs()">
            <option value="solid">Classic Solid</option>
            <option value="glass">Frosted Glass</option>
            <option value="outline">Crisp Outline</option>
          </select>
        </div>
        <div>
          <label class="field-label" for="densitySelect">Spacing Density</label>
          <select id="densitySelect" class="hint-input" onchange="applyPrefs()">
            <option value="cozy">Cozy</option>
            <option value="compact">Compact</option>
          </select>
        </div>
        <div>
          <label class="field-label" for="glowSelect">Card Shadow / Glow</label>
          <select id="glowSelect" class="hint-input" onchange="applyPrefs()">
            <option value="on">Soft Depth</option>
            <option value="off">Flat</option>
          </select>
        </div>
        <div>
          <label class="field-label" for="scaleRange">Text Scale: <span id="scaleVal">100%</span></label>
          <input id="scaleRange" type="range" min="85" max="125" step="5" value="100" class="hint-input" oninput="applyPrefs()" />
        </div>
      </div>
    </div>
  </div>

  <canvas id="camCanvas" class="hidden"></canvas>
  <script>
    let images = [], camStream = null, currentItem = null, busy = false;
    const HKEY = "pricesnap_history_v2", FKEY = "pricesnap_favs_v1", CKEY = "pricesnap_compare_v1", PKEY = "pricesnap_prefs_v2";
    const TABS = ["scan", "history", "favs", "compare", "customize"];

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
    function tabViewId(name) {
      const map = { scan: "viewScan", history: "viewHistory", favs: "viewFavs", compare: "viewCompare", customize: "viewCustomize" };
      return map[name] || "viewScan";
    }
    function tabBtnId(name) {
      const map = { scan: "tabScan", history: "tabHistory", favs: "tabFavs", compare: "tabCompare", customize: "tabCustomize" };
      return map[name] || "tabScan";
    }
    function showTab(name) {
      const target = TABS.indexOf(name) !== -1 ? name : "scan";
      TABS.forEach(function(t) {
        document.getElementById(tabViewId(t)).classList.toggle("hidden", t !== target);
        document.getElementById(tabBtnId(t)).classList.toggle("active", t === target);
      });
      if (target === "history") renderHist();
      if (target === "favs") renderFavs();
      if (target === "compare") renderCompare();
    }
    function applyPrefs() {
      const theme = document.getElementById("themeSelect").value;
      const font = document.getElementById("fontSelect").value;
      const style = document.getElementById("styleSelect").value;
      const density = document.getElementById("densitySelect").value;
      const glow = document.getElementById("glowSelect").value;
      const scalePct = Number(document.getElementById("scaleRange").value) || 100;
      document.body.setAttribute("data-theme", theme);
      document.body.setAttribute("data-font", font);
      document.body.setAttribute("data-style", style);
      document.body.setAttribute("data-density", density);
      document.body.setAttribute("data-glow", glow);
      document.documentElement.style.setProperty("--base-scale", String(scalePct / 100));
      document.getElementById("scaleVal").textContent = scalePct + "%";
      try { localStorage.setItem(PKEY, JSON.stringify({ theme: theme, font: font, style: style, density: density, glow: glow, scalePct: scalePct })); } catch (e) {}
    }
    function resetPrefs() {
      document.getElementById("themeSelect").value = "navy";
      document.getElementById("fontSelect").value = "caveat";
      document.getElementById("styleSelect").value = "solid";
      document.getElementById("densitySelect").value = "cozy";
      document.getElementById("glowSelect").value = "on";
      document.getElementById("scaleRange").value = "100";
      applyPrefs();
    }
    function loadPrefs() {
      try {
        const p = JSON.parse(localStorage.getItem(PKEY) || "{}");
        if (p.theme) document.getElementById("themeSelect").value = p.theme;
        if (p.font) document.getElementById("fontSelect").value = p.font;
        if (p.style) document.getElementById("styleSelect").value = p.style;
        if (p.density) document.getElementById("densitySelect").value = p.density;
        if (p.glow) document.getElementById("glowSelect").value = p.glow;
        if (p.scalePct) document.getElementById("scaleRange").value = String(p.scalePct);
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
      if (isMobile()) { document.getElementById("nativeCamInput").click(); }
      else { openDesktopCam(); }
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
        setStatus("Camera blocked (" + e.name + "): " + e.message + "\\nCheck Chrome permissions or use Upload.");
      }
    }
    function updateFsLabel() {
      const box = document.getElementById("camBox");
      const active = document.fullscreenElement === box || box.classList.contains("fs-fake");
      document.getElementById("fsBtn").textContent = active ? "Exit Fullscreen" : "Fullscreen";
    }
    function toggleFullscreenCam() {
      const box = document.getElementById("camBox");
      const isFake = box.classList.contains("fs-fake");
      const isNative = document.fullscreenElement === box;
      if (isFake || isNative) {
        box.classList.remove("fs-fake");
        if (isNative && document.exitFullscreen) { document.exitFullscreen().catch(function() {}); }
        updateFsLabel();
        return;
      }
      box.classList.add("fs-fake");
      updateFsLabel();
      if (box.requestFullscreen) { box.requestFullscreen().catch(function() {}); }
    }
    document.addEventListener("fullscreenchange", updateFsLabel);
    function closeCam() {
      const box = document.getElementById("camBox");
      box.classList.remove("fs-fake");
      if (document.fullscreenElement === box && document.exitFullscreen) { document.exitFullscreen().catch(function() {}); }
      if (camStream) { camStream.getTracks().forEach(function(t) { t.stop(); }); camStream = null; }
      document.getElementById("camVideo").srcObject = null;
      box.classList.add("hidden");
      updateFsLabel();
    }
    function snapFrame() {
      const v = document.getElementById("camVideo"), c = document.getElementById("camCanvas");
      if (!v.videoWidth) { setStatus("Camera not ready yet."); return; }
      const s = Math.min(1, 1024 / Math.max(v.videoWidth, v.videoHeight));
      c.width = Math.round(v.videoWidth * s); c.height = Math.round(v.videoHeight * s);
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
      document.getElementById("targetPrice").value = "";
      setStatus(""); document.getElementById("results").classList.add("hidden");
    }
    function loadList(k) { try { return JSON.parse(localStorage.getItem(k) || "[]"); } catch (e) { return []; } }
    function saveList(k, l) { try { localStorage.setItem(k, JSON.stringify(l)); } catch (e) {} updateCounts(); }
    function updateCounts() {
      document.getElementById("histCount").textContent = loadList(HKEY).length;
      document.getElementById("favCount").textContent = loadList(FKEY).length;
      document.getElementById("cmpCount").textContent = loadList(CKEY).length;
    }
    function normalizeConfidence(d) {
      const raw = String(d.confidenceLabel || "").toLowerCase();
      const score = Number(d.confidenceScore);
      let level = "Medium Confidence";
      if (raw.indexOf("high") !== -1 || (!isNaN(score) && score >= 80)) level = "High Confidence";
      else if (raw.indexOf("low") !== -1 || (!isNaN(score) && score < 55)) level = "Low Confidence";
      const cls = level === "High Confidence" ? "pill-high" : (level === "Low Confidence" ? "pill-low" : "pill-med");
      return { level: level, cls: cls, pct: (!isNaN(score) && score > 0 ? " " + Math.round(score) + "%" : "") };
    }
    function parseFirstNumber(text) {
      const m = String(text || "").replace(/,/g, "").match(/\\d+(?:\\.\\d+)?/);
      return m ? Number(m[0]) : NaN;
    }
    function getTargetBadge(d) {
      const target = Number(d.targetPrice);
      if (!target || isNaN(target) || target <= 0) return null;
      const low = parseFirstNumber(d.estimatedPriceRange);
      if (isNaN(low)) return null;
      return low <= target
        ? { label: "BUY NOW (<= " + target + ")", cls: "pill-buy" }
        : { label: "WAIT (target " + target + ")", cls: "pill-wait" };
    }
    function storeUrl(r, productName) {
      if (r.searchUrl && /^https?:\\/\\//i.test(r.searchUrl)) return r.searchUrl;
      return "https://www.google.com/search?q=" + encodeURIComponent((r.name || "") + " " + (productName || ""));
    }
    function renderRes(d) {
      currentItem = d;
      const stores = d.retailers || [];
      const conf = normalizeConfidence(d);
      const tBadge = getTargetBadge(d);
      const score = d.worthItScore ? (d.worthItScore + "/10") : "N/A";
      const isFav = loadList(FKEY).some(function(x) { return x.data.productName === d.productName; });
      document.getElementById("favBtn").textContent = isFav ? "★ Saved" : "☆ Save Favorite";

      document.getElementById("outMeta").innerHTML =
        '<div class="title">' + esc(d.productName || "Item") +
        '<span class="pill ' + conf.cls + '">' + esc(conf.level + conf.pct) + '</span>' +
        '<span class="pill pill-score">Worth It: ' + esc(score) + '</span>' +
        (tBadge ? '<span class="pill ' + tBadge.cls + '">' + esc(tBadge.label) + '</span>' : '') +
        '</div>' +
        '<div class="info-box">' +
        '<div><b>Summary:</b> ' + esc(d.contextInsight || "") + '</div>' +
        '<div><b>Cost:</b> ' + esc(d.estimatedPriceRange || "N/A") + ' (Used: ' + esc(d.usedPriceRange || "N/A") + ')</div>' +
        '<div><b>Reliability:</b> ' + esc(d.reliability || "N/A") + '</div>' +
        '<div><b>Stock:</b> ' + esc(d.stockStatus || "N/A") + '</div>' +
        (d.confidenceReason ? '<div><b>Confidence Note:</b> ' + esc(d.confidenceReason) + '</div>' : '') +
        '</div>';

      const pros = Array.isArray(d.pros) ? d.pros : [];
      const cons = Array.isArray(d.cons) ? d.cons : [];
      document.getElementById("outProsCons").innerHTML =
        '<div class="info-box" style="margin:0"><b style="color:var(--good)">Pros</b><ul class="compact">' +
        (pros.length ? pros.map(function(p) { return '<li>' + esc(p) + '</li>'; }).join("") : '<li>None listed</li>') + '</ul></div>' +
        '<div class="info-box" style="margin:0"><b style="color:var(--bad)">Cons</b><ul class="compact">' +
        (cons.length ? cons.map(function(c) { return '<li>' + esc(c) + '</li>'; }).join("") : '<li>None listed</li>') + '</ul></div>';

      const alt = d.cheaperSimilarModel, altEl = document.getElementById("outAlt");
      if (alt && alt.name) {
        altEl.classList.remove("hidden");
        altEl.innerHTML = '<b>Cheaper Alternative:</b> ' + esc(alt.name) + ' (' + esc(alt.estimatedPrice) + ') — ' + esc(alt.why) +
          '<br><a class="store-link" target="_blank" rel="noopener" href="https://www.google.com/search?q=' + encodeURIComponent(alt.name) + '">Search Alternative</a>';
      } else { altEl.classList.add("hidden"); }

      document.getElementById("outStores").innerHTML = stores.map(function(r) {
        return '<div class="info-box"><div class="title">' + esc(r.name) + ' — ' + esc(r.estimatedPrice) + '</div>' +
          '<div>Trust: ' + esc(r.trustScore) + ' · Stock: ' + esc(r.stock || "Check online") + '</div>' +
          '<div>' + esc(r.trustReason || "") + '</div>' +
          '<a class="store-link" target="_blank" rel="noopener" href="' + esc(storeUrl(r, d.productName)) + '">Open Store</a></div>';
      }).join("");

      const rk = d.riskierCheaperOption, rkEl = document.getElementById("outRisk");
      if (rk && rk.source) {
        rkEl.classList.remove("hidden");
        rkEl.innerHTML = '<div class="risk-title">Higher-Risk Deal: ' + esc(rk.source) + ' — ' + esc(rk.estimatedPrice) + '</div><div>' + esc(rk.riskWarning) + '</div>';
      } else { rkEl.classList.add("hidden"); }

      document.getElementById("results").classList.remove("hidden");
    }
    function toggleCurrentFav() {
      if (!currentItem) return;
      const list = loadList(FKEY);
      const idx = list.findIndex(function(x) { return x.data.productName === currentItem.productName; });
      if (idx !== -1) list.splice(idx, 1);
      else list.unshift({ date: new Date().toLocaleDateString(), data: currentItem });
      saveList(FKEY, list);
      renderRes(currentItem);
    }
    function pinCurrentCompare() {
      if (!currentItem) return;
      const list = loadList(CKEY);
      if (!list.some(function(x) { return x.productName === currentItem.productName; })) {
        list.unshift(currentItem);
        if (list.length > 3) list.length = 3;
        saveList(CKEY, list);
      }
      setStatus("Added to Compare (" + loadList(CKEY).length + "/3).");
    }
    function copyCurrentCard() {
      if (!currentItem) return;
      const d = currentItem;
      const stores = (d.retailers || []).map(function(r) { return "- " + r.name + ": " + r.estimatedPrice + " (" + (r.stock || "check") + ")"; }).join("\\n");
      const text = "PriceSnap: " + (d.productName || "Item") + "\\n" +
        "Worth It: " + (d.worthItScore || "N/A") + "/10 | " + normalizeConfidence(d).level + "\\n" +
        "Cost: " + (d.estimatedPriceRange || "N/A") + " (Used: " + (d.usedPriceRange || "N/A") + ")\\n" +
        "Reliability: " + (d.reliability || "N/A") + "\\n" +
        "Stores:\\n" + stores;
      navigator.clipboard.writeText(text).then(function() { setStatus("Copied card! Ready to paste into Messages/Discord."); });
    }
    function renderHist() {
      const l = loadList(HKEY);
      document.getElementById("historyList").innerHTML = l.length ? l.map(function(x, i) {
        return '<div class="hist-item"><div style="cursor:pointer;flex:1" onclick="openSavedItem(\\'h\\',' + i + ')">' +
          '<div class="title">' + esc(x.data.productName || "Item") + '</div>' +
          '<div>' + esc(x.data.estimatedPriceRange || "") + ' · Worth It ' + esc(x.data.worthItScore || "N/A") + '/10 · ' + esc(x.date) + '</div></div>' +
          '<div class="mini-actions"><button type="button" onclick="pinSavedItem(\\'h\\',' + i + ')">+ Compare</button><button type="button" onclick="delListItem(HKEY,' + i + ',renderHist)">Delete</button></div></div>';
      }).join("") : '<div class="info-box">No scan history yet.</div>';
    }
    function renderFavs() {
      const l = loadList(FKEY);
      document.getElementById("favList").innerHTML = l.length ? l.map(function(x, i) {
        return '<div class="hist-item"><div style="cursor:pointer;flex:1" onclick="openSavedItem(\\'f\\',' + i + ')">' +
          '<div class="title">★ ' + esc(x.data.productName || "Item") + '</div>' +
          '<div>' + esc(x.data.estimatedPriceRange || "") + ' · Worth It ' + esc(x.data.worthItScore || "N/A") + '/10 · ' + esc(x.date) + '</div></div>' +
          '<div class="mini-actions"><button type="button" onclick="pinSavedItem(\\'f\\',' + i + ')">+ Compare</button><button type="button" onclick="delListItem(FKEY,' + i + ',renderFavs)">Remove</button></div></div>';
      }).join("") : '<div class="info-box">No favorites saved yet. Tap "Save Favorite" on any scan!</div>';
    }
    function renderCompare() {
      const l = loadList(CKEY);
      document.getElementById("compareList").innerHTML = l.length ? '<div class="compare-grid">' + l.map(function(d, i) {
        const conf = normalizeConfidence(d);
        return '<div class="info-box" style="margin:0">' +
          '<div class="title">' + esc(d.productName || "Item") + '</div>' +
          '<div><b>Price:</b> ' + esc(d.estimatedPriceRange || "N/A") + '</div>' +
          '<div><b>Used:</b> ' + esc(d.usedPriceRange || "N/A") + '</div>' +
          '<div><b>Worth It:</b> ' + esc(d.worthItScore || "N/A") + '/10</div>' +
          '<div><b>Confidence:</b> ' + esc(conf.level) + '</div>' +
          '<div><b>Reliability:</b> ' + esc(d.reliability || "N/A") + '</div>' +
          '<div><b>Stock:</b> ' + esc(d.stockStatus || "N/A") + '</div>' +
          '<button type="button" style="margin-top:8px;width:100%" onclick="delListItem(CKEY,' + i + ',renderCompare)">Remove</button></div>';
      }).join("") + '</div>' : '<div class="info-box">Pin 2–3 items with "+ Compare" to compare them side by side.</div>';
    }
    function openSavedItem(src, i) {
      const x = loadList(src === "f" ? FKEY : HKEY)[i];
      if (!x) return;
      renderRes(x.data); showTab("scan");
    }
    function pinSavedItem(src, i) {
      const x = loadList(src === "f" ? FKEY : HKEY)[i];
      if (!x) return;
      currentItem = x.data; pinCurrentCompare();
    }
    function delListItem(k, i, cb) { const l = loadList(k); l.splice(i, 1); saveList(k, l); cb(); }
    function clearHist() { saveList(HKEY, []); renderHist(); }
    function clearFavs() { saveList(FKEY, []); renderFavs(); }
    function clearCompare() { saveList(CKEY, []); renderCompare(); }

    async function runSnap() {
      if (busy) return;
      const hint = document.getElementById("textHint").value.trim();
      const targetVal = document.getElementById("targetPrice").value.replace(/[^0-9.]/g, "").trim();
      if (!images.length && !hint) { setStatus("Type an item name or add a photo first."); return; }
      busy = true;
      const snapBtn = document.getElementById("snapBtn");
      snapBtn.disabled = true;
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
        if (targetVal) data.targetPrice = Number(targetVal);
        renderRes(data);
        const h = loadList(HKEY);
        h.unshift({ date: new Date().toLocaleDateString(), data: data });
        if (h.length > 25) h.length = 25;
        saveList(HKEY, h);
      } catch (e) { setStatus("Check failed: " + e.message); }
      finally {
        busy = false;
        snapBtn.disabled = false;
        document.getElementById("loading").classList.add("hidden");
      }
    }
    const dropZone = document.getElementById("dropZone");
    ["dragenter","dragover"].forEach(function(evt) { dropZone.addEventListener(evt, function(e) { e.preventDefault(); dropZone.classList.add("dragover"); }); });
    ["dragleave","drop"].forEach(function(evt) { dropZone.addEventListener(evt, function(e) { e.preventDefault(); dropZone.classList.remove("dragover"); }); });
    dropZone.addEventListener("drop", function(e) {
      const files = Array.prototype.slice.call(e.dataTransfer.files || []).filter(function(f) { return f.type.indexOf("image/") === 0; });
      onFiles({ target: { files: files, value: "" } });
    });
    loadPrefs(); updateCounts(); showTab("scan");
  </script>
</body>
</html>"""

SYSTEM_PROMPT = """Always use live Google Search results to verify whether the product exists, its real release status, current pricing, stock, and stores.
Output ONLY a single raw JSON object with NO markdown fences, NO intro text, and NO trailing text:
{
  "productName": "Product name",
  "confidenceLabel": "High Confidence | Medium Confidence | Low Confidence",
  "confidenceScore": 90,
  "confidenceReason": "Short reason based on verified search results",
  "worthItScore": 8,
  "pros": ["Short pro 1", "Short pro 2"],
  "cons": ["Short con 1", "Short con 2"],
  "contextInsight": "1 short sentence summary",
  "estimatedPriceRange": "New retail price range in requested currency",
  "usedPriceRange": "Secondhand price range in requested currency",
  "reliability": "Reliability & durability note",
  "stockStatus": "Typical stock availability",
  "cheaperSimilarModel": {"name": "", "estimatedPrice": "", "why": ""},
  "retailers": [{"name": "", "estimatedPrice": "", "trustScore": "High", "trustReason": "", "stock": "", "searchUrl": ""}],
  "riskierCheaperOption": {"source": "", "estimatedPrice": "", "riskWarning": ""}
}
Include 3 mainstream stores sorted cheapest to most expensive with valid searchUrl links (e.g. https://www.google.com/search?q=...). Support text-only queries."""

def extract_json(text):
    cleaned = re.sub(r"```(?:json)?|```", "", text or "", flags=re.I).strip()
    start = cleaned.find("{")
    end = cleaned.rfind("}")
    if start == -1 or end == -1 or end <= start:
        raise ValueError("Model did not return JSON.")
    return json.loads(cleaned[start:end + 1])

def parse_data_url(raw):
    mime = "image/jpeg"
    enc = raw or ""
    if raw.startswith("data:") and "," in raw:
        header, enc = raw.split(",", 1)
        m = re.match(r"data:([^;]+);base64", header)
        if m:
            mime = m.group(1)
    enc = re.sub(r"\\s+", "", enc)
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
        contents = [f"Use Google Search to verify this item exists and check current prices in {curr}. Item/note: {hint or 'from photo'}. Include confidenceLabel, confidenceScore, confidenceReason, worthItScore (1-10), 2 pros, 2 cons, cost, reliability, stock status, cheaper alternative, 3 mainstream stores with stock and searchUrl, and risky cheaper option."]
        for b64 in imgs[:3]:
            img_bytes, mime = parse_data_url(b64)
            contents.append(types.Part.from_bytes(data=img_bytes, mime_type=mime))
        with genai.Client(api_key=key) as client:
            cfg = types.GenerateContentConfig(
                system_instruction=SYSTEM_PROMPT,
                temperature=0.2,
                tools=[types.Tool(google_search=types.GoogleSearch())],
            )
            resp = client.models.generate_content(
                model="gemini-3.5-flash-lite",
                contents=contents,
                config=cfg,
            )
            try:
                parsed = extract_json(resp.text)
            except Exception:
                retry_contents = contents + [f"Convert this grounded answer strictly into the required JSON schema with no markdown:\n{(resp.text or '')[:4000]}"]
                retry_resp = client.models.generate_content(
                    model="gemini-3.5-flash-lite",
                    contents=retry_contents,
                    config=types.GenerateContentConfig(
                        system_instruction=SYSTEM_PROMPT,
                        temperature=0.1,
                        response_mime_type="application/json",
                    ),
                )
                parsed = extract_json(retry_resp.text)
        return jsonify(parsed)
    except Exception as e:
        return jsonify({"error": str(e)}), 500

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 5000)))

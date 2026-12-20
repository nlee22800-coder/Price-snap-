HTML_PAGE = """<!doctype html>
<html lang="en">
<head>
  <meta name="viewport" content="width=device-width,initial-scale=1">
  <title>PriceSnap</title>
  <style>
    :root {
      --bg: #071326;
      --card: #0b1c36;
      --surface: #07152b;
      --border: #1e3a5f;
      --dash: #3b82f6;
      --text: #e2f1ff;
      --muted: #8ab4f8;
      --cta: #7dd3fc;
      --cta-ink: #06182c;
    }
    body[data-theme="light"] {
      --bg: #eaf2fb;
      --card: #ffffff;
      --surface: #f4f8fd;
      --border: #bfd3ea;
      --dash: #2563eb;
      --text: #0f172a;
      --muted: #475569;
      --cta: #0284c7;
      --cta-ink: #ffffff;
    }
    body[data-theme="neon"] {
      --bg: #090616;
      --card: #140d2b;
      --surface: #0d081d;
      --border: #4c1d95;
      --dash: #c084fc;
      --text: #f5f3ff;
      --muted: #c4b5fd;
      --cta: #e879f9;
      --cta-ink: #190524;
    }
    * { box-sizing: border-box; }
    body {
      margin: 0;
      min-height: 100vh;
      font-family: -apple-system, BlinkMacSystemFont, "SF Pro Text", system-ui, sans-serif;
      background: radial-gradient(900px 420px at 50% -80px, #123261 0%, var(--bg) 70%);
      color: var(--text);
      padding: 20px 14px 56px;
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
      border: 1.5px solid var(--border);
      border-radius: 18px;
      padding: 18px;
      box-shadow: 0 18px 44px rgba(0, 0, 0, 0.35);
    }
    .dropzone {
      border: 2px dashed var(--dash);
      border-radius: 14px;
      background: rgba(7, 21, 43, 0.55);
      padding: 36px 18px;
      text-align: center;
      cursor: pointer;
      margin-bottom: 14px;
      transition: border-color 0.15s ease, background 0.15s ease;
    }
    .dropzone.drag { border-color: var(--cta); background: rgba(56, 189, 248, 0.12); }
    .drop-title { font-size: 20px; font-weight: 700; margin-bottom: 6px; }
    .drop-sub { font-size: 14px; color: var(--muted); }
    input[type="text"], select, button {
      font-family: inherit;
      font-size: 15px;
      border-radius: 12px;
      border: 1.5px solid var(--border);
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
    button:hover { filter: brightness(1.08); }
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
      border: 1.5px solid var(--border);
    }
    .preview-x {
      position: absolute;
      top: -6px;
      right: -6px;
      width: 24px;
      height: 24px;
      padding: 0;
      border-radius: 999px;
      background: #0f172a;
      color: #fff;
      border: 1.5px solid #60a5fa;
      font-size: 13px;
      line-height: 1;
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
      border: 1.5px solid var(--border);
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
    a { color: var(--cta); text-decoration: none; font-weight: 700; }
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
        <button onclick="setTheme('dark')">Deep Ocean</button>
        <button onclick="setTheme('light')">Light</button>
        <button onclick="setTheme('neon')">Neon</button>
      </div>
      <input id="customNiche" class="item-input" type="text" placeholder="Optional niche tag (e.g., RG, ESP32)">
      <label class="status"><input type="checkbox" id="enableSearch"> Enable Live Web Check on AI backup</label>
    </div>

    <div id="result"></div>
  </div>

  <script>
    let coords = { lat: -33.808, lng: 150.916 };
    let currentFile = null;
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

    function pickUpload() { document.getElementById('photoUpload').click(); }
    function pickCamera() { document.getElementById('photoCamera').click(); }

    function handleFile(file) {
      if (!file) return;
      currentFile = file;
      const url = URL.createObjectURL(file);
      document.getElementById('previewImg').src = url;
      document.getElementById('previewWrap').style.display = 'block';
      document.getElementById('status').textContent = '';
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

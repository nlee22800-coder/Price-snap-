HTML_PAGE = """<!doctype html>
<html lang="en">
<head>
  <meta name="viewport" content="width=device-width,initial-scale=1">
  <title>PriceSnap</title>
  <style>
    :root {
      --bg: #080b11;
      --card: #101622;
      --surface: #172032;
      --border: #25324a;
      --text: #f8fafc;
      --muted: #8fa2bf;
      --accent: #10b981;
      --accent-2: #06b6d4;
      --ink: #04150f;
    }
    body[data-theme="light"] {
      --bg: #f3f6fb;
      --card: #ffffff;
      --surface: #eef2f8;
      --border: #d4dce8;
      --text: #0f172a;
      --muted: #5b697e;
      --accent: #059669;
      --accent-2: #0284c7;
      --ink: #ffffff;
    }
    body[data-theme="purple"] {
      --bg: #080612;
      --card: #120f24;
      --surface: #1c1836;
      --border: #312a5c;
      --text: #f5f3ff;
      --muted: #a69fd1;
      --accent: #a855f7;
      --accent-2: #ec4899;
      --ink: #ffffff;
    }
    * { box-sizing: border-box; }
    body {
      margin: 0;
      min-height: 100vh;
      font-family: -apple-system, BlinkMacSystemFont, "SF Pro Text", "Inter", system-ui, sans-serif;
      background:
        radial-gradient(600px 300px at 50% -60px, rgba(16, 185, 129, 0.14), transparent 70%),
        var(--bg);
      color: var(--text);
      padding: 28px 16px 64px;
    }
    .wrap {
      max-width: 680px;
      margin: 0 auto;
    }
    .header {
      display: flex;
      align-items: center;
      justify-content: space-between;
      margin-bottom: 18px;
    }
    .brand {
      display: flex;
      align-items: center;
      gap: 11px;
    }
    .logo {
      width: 38px;
      height: 38px;
      border-radius: 12px;
      background: linear-gradient(135deg, var(--accent), var(--accent-2));
      color: var(--ink);
      display: grid;
      place-items: center;
      font-weight: 900;
      font-size: 19px;
      box-shadow: 0 8px 24px rgba(16, 185, 129, 0.25);
    }
    .brand h1 {
      margin: 0;
      font-size: 23px;
      font-weight: 800;
      letter-spacing: -0.03em;
    }
    .badge {
      font-size: 12px;
      font-weight: 700;
      color: var(--accent);
      background: rgba(16, 185, 129, 0.12);
      border: 1px solid rgba(16, 185, 129, 0.28);
      padding: 5px 10px;
      border-radius: 999px;
    }
    .tabs {
      display: grid;
      grid-template-columns: repeat(5, 1fr);
      gap: 4px;
      background: var(--card);
      border: 1px solid var(--border);
      padding: 5px;
      border-radius: 14px;
      margin-bottom: 16px;
    }
    .tabs button {
      background: transparent;
      border: none;
      color: var(--muted);
      font-size: 13px;
      font-weight: 600;
      padding: 9px 6px;
      border-radius: 10px;
      cursor: pointer;
    }
    .tabs button.active {
      background: var(--surface);
      color: var(--text);
    }
    .card {
      background: var(--card);
      border: 1px solid var(--border);
      border-radius: 20px;
      padding: 20px;
      box-shadow: 0 20px 50px rgba(0, 0, 0, 0.28);
    }
    .chips {
      display: flex;
      gap: 7px;
      flex-wrap: wrap;
      margin-bottom: 14px;
    }
    .chip {
      font-size: 12.5px;
      font-weight: 600;
      padding: 7px 12px;
      border-radius: 999px;
      background: var(--surface);
      border: 1px solid var(--border);
      color: var(--muted);
      cursor: pointer;
    }
    .chip.active {
      color: var(--ink);
      background: linear-gradient(135deg, var(--accent), var(--accent-2));
      border-color: transparent;
    }
    .row {
      display: grid;
      grid-template-columns: 1fr 92px auto;
      gap: 8px;
      margin-bottom: 12px;
    }
    input, select, button {
      font-family: inherit;
      font-size: 14px;
      border-radius: 12px;
      border: 1px solid var(--border);
      background: var(--surface);
      color: var(--text);
      padding: 11px 13px;
      outline: none;
    }
    input:focus, select:focus {
      border-color: var(--accent);
    }
    .drop {
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 10px;
      border: 1.5px dashed var(--border);
      background: var(--surface);
      border-radius: 14px;
      padding: 14px 16px;
      margin-bottom: 12px;
      cursor: pointer;
    }
    .drop:hover { border-color: var(--accent); }
    .drop input { display: none; }
    .drop-title { font-weight: 700; font-size: 14px; }
    .drop-sub { font-size: 12px; color: var(--muted); margin-top: 2px; }
    .cta {
      width: 100%;
      padding: 14px;
      font-size: 15px;
      font-weight: 800;
      border: none;
      border-radius: 14px;
      cursor: pointer;
      color: var(--ink);
      background: linear-gradient(135deg, var(--accent), var(--accent-2));
      box-shadow: 0 10px 26px rgba(16, 185, 129, 0.25);
    }
    .cta:hover { filter: brightness(1.06); }
    .meta-row {
      display: flex;
      justify-content: space-between;
      align-items: center;
      gap: 8px;
      margin-top: 12px;
      font-size: 12.5px;
      color: var(--muted);
    }
    .ghost {
      background: var(--surface);
      color: var(--text);
      border: 1px solid var(--border);
      padding: 8px 12px;
      border-radius: 10px;
      font-weight: 600;
      font-size: 13px;
      cursor: pointer;
    }
    .result-card {
      margin-top: 14px;
      background: var(--card);
      border: 1px solid var(--border);
      border-radius: 18px;
      padding: 18px;
    }
    .store-list {
      list-style: none;
      padding: 0;
      margin: 12px 0;
      display: grid;
      gap: 8px;
    }
    .store-item {
      display: flex;
      justify-content: space-between;
      align-items: center;
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: 12px;
      padding: 11px 13px;
    }
    a { color: var(--accent-2); text-decoration: none; font-weight: 700; }
    a:hover { text-decoration: underline; }
    .muted { color: var(--muted); font-size: 13px; }
    @media (max-width: 560px) {
      .row { grid-template-columns: 1fr 1fr; }
      .row button { grid-column: span 2; }
      .tabs button { font-size: 12px; padding: 8px 4px; }
    }
  </style>
</head>
<body data-theme="dark">
  <div class="wrap">
    <div class="header">
      <div class="brand">
        <div class="logo">P</div>
        <h1>PriceSnap</h1>
      </div>
      <span class="badge">$0 Smart Check</span>
    </div>

    <div class="tabs">
      <button id="btn-scan" class="active" onclick="showTab('scan')">Scan</button>
      <button id="btn-history" onclick="showTab('history')">History</button>
      <button id="btn-saved" onclick="showTab('saved')">Saved</button>
      <button id="btn-compare" onclick="showTab('compare')">Compare</button>
      <button id="btn-customize" onclick="showTab('customize')">Customize</button>
    </div>

    <div id="tab-scan" class="card">
      <div class="chips" id="catChips">
        <button class="chip active" onclick="setCat('general', this)">General</button>
        <button class="chip" onclick="setCat('gunpla', this)">Gunpla &amp; Kits</button>
        <button class="chip" onclick="setCat('electronics', this)">DIY Electronics</button>
        <button class="chip" onclick="setCat('tech', this)">Tech &amp; Phones</button>
      </div>
      <input type="hidden" id="category" value="general">

      <div class="row">
        <input id="customNiche" placeholder="Optional niche tag (e.g. RG, ESP32)">
        <select id="currency"><option>AUD</option><option>USD</option></select>
        <button class="ghost" onclick="requestGPS()">GPS</button>
      </div>

      <input id="query" placeholder="Type item, model, or SKU..." style="width:100%;margin-bottom:10px">

      <label class="drop" for="photo">
        <div>
          <div class="drop-title" id="photoLabel">Snap or upload a photo</div>
          <div class="drop-sub">Only uses AI backup if you don’t type an item name</div>
        </div>
        <span class="ghost">Choose Photo</span>
        <input id="photo" type="file" accept="image/*" capture="environment" onchange="onPhotoPick(this)">
      </label>

      <button class="cta" onclick="smartSnap()">Snap &amp; Check</button>

      <div class="meta-row">
        <span id="locStatus">Pemulwuy NSW (default)</span>
        <label style="cursor:pointer"><input type="checkbox" id="enableSearch"> Live Web Check</label>
      </div>

      <div id="result"></div>
    </div>

    <div id="tab-history" style="display:none"><div class="card muted" id="historyList">No scans yet.</div></div>
    <div id="tab-saved" style="display:none"><div class="card muted" id="savedList">No saved items yet.</div></div>
    <div id="tab-compare" style="display:none"><div class="card muted">Pin 2 items from History/Saved to compare.</div></div>
    <div id="tab-customize" style="display:none">
      <div class="card">
        <div style="font-weight:700;margin-bottom:10px">Theme</div>
        <div style="display:flex;gap:8px;flex-wrap:wrap">
          <button class="ghost" onclick="setTheme('dark')">Midnight</button>
          <button class="ghost" onclick="setTheme('light')">Light</button>
          <button class="ghost" onclick="setTheme('purple')">Neon</button>
        </div>
      </div>
    </div>
  </div>

  <script>
    let coords = { lat: -33.808, lng: 150.916 };
    let historyItems = JSON.parse(localStorage.getItem('ps_hist') || '[]');
    let savedItems = JSON.parse(localStorage.getItem('ps_saved') || '[]');

    function setTheme(t) {
      document.body.setAttribute('data-theme', t);
      localStorage.setItem('ps_theme', t);
    }
    setTheme(localStorage.getItem('ps_theme') || 'dark');

    function setCat(val, el) {
      document.getElementById('category').value = val;
      document.querySelectorAll('#catChips .chip').forEach(c => c.classList.remove('active'));
      el.classList.add('active');
    }

    function onPhotoPick(input) {
      const f = input.files[0];
      document.getElementById('photoLabel').textContent = f ? f.name : 'Snap or upload a photo';
    }

    function showTab(name) {
      for (const t of ['scan', 'history', 'saved', 'compare', 'customize']) {
        document.getElementById('tab-' + t).style.display = (t === name) ? 'block' : 'none';
        document.getElementById('btn-' + t).classList.toggle('active', t === name);
      }
      renderLists();
    }

    function requestGPS() {
      if (!navigator.geolocation) return;
      navigator.geolocation.getCurrentPosition(
        p => {
          coords = { lat: p.coords.latitude, lng: p.coords.longitude };
          document.getElementById('locStatus').textContent = `Locked: ${coords.lat.toFixed(3)}, ${coords.lng.toFixed(3)}`;
        },
        () => { document.getElementById('locStatus').textContent = 'GPS blocked — Pemulwuy NSW'; }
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

    function basePayload(imgB64 = '') {
      return {
        category: document.getElementById('category').value,
        custom_niche: document.getElementById('customNiche').value,
        currency: document.getElementById('currency').value,
        query: document.getElementById('query').value.trim(),
        image_base64: imgB64,
        enable_search: document.getElementById('enableSearch').checked,
        lat: coords.lat,
        lng: coords.lng
      };
    }

    async function smartSnap(forceAI = false) {
      const text = document.getElementById('query').value.trim();
      const file = document.getElementById('photo').files[0];
      if (!text && !file) {
        document.getElementById('result').innerHTML = '<div class="result-card muted">Type an item or pick a photo first.</div>';
        return;
      }

      const useAI = forceAI || (!text && !!file);
      if (useAI) {
        const imgB64 = file ? await shrinkImage(file) : '';
        document.getElementById('result').innerHTML = '<div class="result-card muted">Running AI backup...</div>';
        const r = await fetch('/api/analyze', {
          method: 'POST', headers: {'Content-Type': 'application/json'},
          body: JSON.stringify(basePayload(imgB64))
        });
        const data = await r.json();
        saveAndRender(data, false);
      } else {
        document.getElementById('result').innerHTML = '<div class="result-card muted">Checking closest stores ($0)...</div>';
        const r = await fetch('/api/lookup', {
          method: 'POST', headers: {'Content-Type': 'application/json'},
          body: JSON.stringify(basePayload(''))
        });
        const data = await r.json();
        saveAndRender(data, true);
      }
    }

    function saveAndRender(data, showAiButton) {
      if (data.error) {
        document.getElementById('result').innerHTML = `<div class="result-card muted">${data.error}</div>`;
        return;
      }
      historyItems.unshift(data);
      historyItems = historyItems.slice(0, 30);
      localStorage.setItem('ps_hist', JSON.stringify(historyItems));
      const stores = (data.nearby_stores || []).map(s => {
        const dist = s.distance_km !== null && s.distance_km !== undefined ? `~${s.distance_km} km` : 'Online';
        const mapLink = s.maps_url ? ` · <a href="${s.maps_url}" target="_blank">Map</a>` : '';
        return `<li class="store-item"><a href="${s.url}" target="_blank">${s.store}</a><span class="muted">${dist}${mapLink}</span></li>`;
      }).join('');
      const price = (data.estimated_low || data.estimated_high)
        ? `${data.estimated_low || '?'} – ${data.estimated_high || '?'}`
        : 'Direct store check';
      document.getElementById('result').innerHTML = `
        <div class="result-card">
          <div style="display:flex;justify-content:space-between;align-items:center;gap:8px">
            <strong>${data.item_name || 'Item'}</strong>
            <span class="badge">${data.confidence || ''}${data.cached ? ' · cached' : ''}</span>
          </div>
          <div style="margin:8px 0">Est. Price: <b>${price}</b></div>
          <div class="muted">${data.notes || ''}</div>
          <ul class="store-list">${stores}</ul>
          <div style="display:flex;gap:8px;flex-wrap:wrap">
            <button class="ghost" onclick="saveLast()">Save Item</button>
            ${showAiButton ? '<button class="ghost" onclick="smartSnap(true)">Run AI Estimate</button>' : ''}
          </div>
        </div>`;
    }

    function saveLast() {
      if (!historyItems[0]) return;
      savedItems.unshift(historyItems[0]);
      localStorage.setItem('ps_saved', JSON.stringify(savedItems.slice(0, 50)));
      renderLists();
    }

    function renderLists() {
      document.getElementById('historyList').innerHTML = historyItems.length
        ? historyItems.map(x => `<div style="margin:6px 0">• ${x.item_name}</div>`).join('') : 'No scans yet.';
      document.getElementById('savedList').innerHTML = savedItems.length
        ? savedItems.map(x => `<div style="margin:6px 0">• ${x.item_name}</div>`).join('') : 'No saved items yet.';
    }
  </script>
</body>
</html>
"""

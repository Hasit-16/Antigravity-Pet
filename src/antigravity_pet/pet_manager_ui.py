"""Self-contained dark-themed Pet Manager HTML/CSS/JS served locally at /ui."""

from __future__ import annotations

PET_MANAGER_HTML = r"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1" />
<title>Antigravity Pet Manager</title>
<style>
  :root {
    --bg: #0d0f14;
    --panel: #151821;
    --panel-2: #1c202c;
    --border: #282d3d;
    --text: #eef1f7;
    --muted: #9aa3b8;
    --accent: #8ab4f8;
    --accent-soft: rgba(138, 180, 248, 0.14);
    --ok: #5dd39e;
    --warn: #f6c177;
    --err: #f28b82;
  }
  * { box-sizing: border-box; }
  body {
    margin: 0;
    background: var(--bg);
    color: var(--text);
    font-family: "Segoe UI", system-ui, -apple-system, sans-serif;
    font-size: 14px;
    line-height: 1.45;
  }
  .wrap { max-width: 1020px; margin: 0 auto; padding: 24px 20px 64px; }
  header {
    display: flex; align-items: center; justify-content: space-between;
    gap: 16px; flex-wrap: wrap;
    padding: 18px 20px; border: 1px solid var(--border); border-radius: 16px;
    background: linear-gradient(135deg, #161a24, #12151d);
    margin-bottom: 20px;
  }
  .brand { display: flex; align-items: center; gap: 14px; }
  .avatar {
    width: 56px; height: 60px; border-radius: 12px;
    background: var(--panel-2); border: 1px solid var(--border);
    display: grid; place-items: center; overflow: hidden;
  }
  .avatar canvas { width: 52px; height: 56px; image-rendering: auto; }
  h1 { margin: 0; font-size: 20px; font-weight: 600; letter-spacing: -0.01em; }
  .sub { color: var(--muted); font-size: 12px; margin-top: 2px; }
  .pill {
    display: inline-flex; align-items: center; gap: 6px;
    padding: 5px 11px; border-radius: 999px; font-size: 12px; font-weight: 500;
    background: var(--accent-soft); color: var(--accent); border: 1px solid rgba(138,180,248,0.28);
  }
  .dot { width: 7px; height: 7px; border-radius: 50%; background: var(--ok); }
  .dot.offline { background: var(--err); }
  .offline-banner {
    display: none; margin-bottom: 18px; padding: 12px 16px; border-radius: 12px;
    background: rgba(242, 139, 130, 0.10); border: 1px solid rgba(242, 139, 130, 0.45);
    color: var(--text); font-size: 13px;
  }
  .offline-banner b { color: var(--err); }
  .header-actions { display: flex; gap: 8px; flex-wrap: wrap; align-items: center; }
  button, select, input[type="text"], input[type="number"] {
    font-family: inherit; font-size: 13px; color: var(--text);
    background: var(--panel-2); border: 1px solid var(--border);
    border-radius: 9px; padding: 7px 12px; outline: none;
  }
  button { cursor: pointer; font-weight: 500; transition: border-color .15s, background .15s; }
  button:hover { border-color: var(--accent); background: #222737; }
  button.primary { background: var(--accent); color: #0c1220; border-color: var(--accent); font-weight: 600; }
  button.primary:hover { background: #a4c6ff; }
  button.danger { color: var(--err); }
  button.danger:hover { border-color: var(--err); }
  .grid { display: grid; grid-template-columns: 1fr 1fr; gap: 18px; }
  @media (max-width: 820px) { .grid { grid-template-columns: 1fr; } }
  .card {
    background: var(--panel); border: 1px solid var(--border);
    border-radius: 14px; padding: 18px;
  }
  .card.full { grid-column: 1 / -1; }
  .card-head { display: flex; justify-content: space-between; align-items: center; margin-bottom: 14px; gap: 12px; }
  .card h2 { margin: 0; font-size: 15px; font-weight: 600; }
  .muted { color: var(--muted); font-size: 12px; }
  .pet-list { display: grid; grid-template-columns: repeat(auto-fill, minmax(220px, 1fr)); gap: 12px; }
  .pet-card {
    border: 1px solid var(--border); border-radius: 12px; padding: 12px;
    background: var(--panel-2); display: flex; flex-direction: column; gap: 10px;
  }
  .pet-card.active { border-color: var(--accent); box-shadow: 0 0 0 1px rgba(138,180,248,0.25); }
  .pet-top { display: flex; align-items: center; gap: 12px; }
  .pet-thumb {
    width: 54px; height: 58px; border-radius: 10px; background: #10131b;
    border: 1px solid var(--border); display: grid; place-items: center; overflow: hidden; flex-shrink: 0;
  }
  .pet-thumb canvas { width: 50px; height: 54px; }
  .pet-actions { display: flex; gap: 6px; flex-wrap: wrap; }
  .pet-actions button { padding: 5px 9px; font-size: 12px; }
  .row { display: flex; align-items: center; justify-content: space-between; gap: 12px; padding: 9px 0; border-bottom: 1px solid rgba(255,255,255,0.04); }
  .row:last-child { border-bottom: none; }
  .row-label { display: flex; flex-direction: column; gap: 2px; }
  .row-title { font-weight: 500; font-size: 13px; }
  input[type="range"] { width: 170px; accent-color: var(--accent); }
  input[type="checkbox"] { width: 17px; height: 17px; accent-color: var(--accent); cursor: pointer; }
  .val { min-width: 54px; text-align: right; color: var(--accent); font-variant-numeric: tabular-nums; font-size: 12px; font-weight: 600; }
  .chips { display: flex; flex-wrap: wrap; gap: 7px; }
  .chip { padding: 6px 10px; font-size: 12px; border-radius: 8px; }
  .drawer {
    margin-top: 14px; padding: 16px; border-radius: 12px;
    background: #10131b; border: 1px dashed var(--border); display: none;
  }
  .drawer.open { display: block; }
  .form-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(170px, 1fr)); gap: 10px; margin-bottom: 12px; }
  label.field { display: flex; flex-direction: column; gap: 4px; font-size: 12px; color: var(--muted); }
  .dropzone {
    border: 1.5px dashed #3a4259; border-radius: 11px; padding: 16px; text-align: center;
    cursor: pointer; margin-bottom: 12px; background: rgba(255,255,255,0.015);
  }
  .dropzone:hover { border-color: var(--accent); background: var(--accent-soft); }
  table.timings { width: 100%; border-collapse: collapse; font-size: 12px; }
  table.timings th, table.timings td { text-align: left; padding: 6px 6px; border-bottom: 1px solid rgba(255,255,255,0.05); }
  table.timings input { width: 100%; padding: 5px 8px; font-size: 12px; }
  .toast {
    position: fixed; right: 20px; bottom: 20px; padding: 10px 14px; border-radius: 10px;
    background: #1d2433; border: 1px solid var(--accent); color: var(--text);
    font-size: 12px; opacity: 0; pointer-events: none; transition: opacity .2s;
  }
  .toast.show { opacity: 1; }
  .mode-switch {
    display: inline-flex; padding: 3px; border-radius: 10px;
    background: var(--panel-2); border: 1px solid var(--border); gap: 2px;
  }
  .mode-switch button {
    border: none; background: transparent; color: var(--muted);
    padding: 5px 11px; font-size: 12px; border-radius: 7px; font-weight: 500;
  }
  .mode-switch button:hover { color: var(--text); background: rgba(255,255,255,0.04); }
  .mode-switch button.active {
    background: var(--accent); color: #0c1220; font-weight: 600;
  }
  body:not(.dev-mode) .dev-only { display: none !important; }
  details.timings-dropdown summary {
    list-style: none; cursor: pointer; display: flex; align-items: center; justify-content: space-between; gap: 12px;
  }
  details.timings-dropdown summary::-webkit-details-marker { display: none; }
  details.timings-dropdown .chevron {
    color: var(--muted); font-size: 13px; transition: transform .15s ease; display: inline-block;
  }
  details.timings-dropdown[open] .chevron { transform: rotate(90deg); color: var(--accent); }
  details.timings-dropdown .dropdown-body { margin-top: 14px; padding-top: 12px; border-top: 1px solid var(--border); }
</style>
</head>
<body>
<div class="wrap">
  <header>
    <div class="brand">
      <div class="avatar"><canvas id="headerCanvas" width="104" height="112"></canvas></div>
      <div>
        <h1>Antigravity Pet Manager</h1>
        <div class="sub">Desktop companion &middot; Multi-pet manager</div>
      </div>
    </div>
    <div class="header-actions">
      <span class="pill"><span id="statusDot" class="dot"></span><span id="liveStatus">Idle</span></span>
      <div class="mode-switch" role="group" aria-label="Manager Mode">
        <button id="modeBasicBtn" type="button" class="active" onclick="setUiMode('basic')">Basic</button>
        <button id="modeDevBtn" type="button" onclick="setUiMode('developer')">Developer</button>
      </div>
      <button id="updateBtn" class="primary" style="display:none" onclick="applyUpdate()">Update &amp; Restart</button>
      <button onclick="sendCommand('snap')" title="Move pet back near the bottom-right corner of Antigravity">Snap near Corner</button>
      <button id="hideBtn" onclick="toggleHidden()">Hide Pet</button>
    </div>
  </header>

  <div id="offlineBanner" class="offline-banner">
    <b>Pet is closed (Offline).</b> Clicking <b>Quit</b> closes the desktop pet and its local server, so this page cannot restart it directly.
    Re-open it from <b>Windows Search &rarr; Antigravity Pet</b> or run <code>launch_pet.pyw</code>, and this page will reconnect automatically.
    <span class="muted">(Tip: use <b>Hide</b> in the right-click menu next time if you want to keep Pet Manager connected.)</span>
  </div>

  <div class="grid">
    <!-- Pet Library -->
    <section class="card full">
      <div class="card-head">
        <div>
          <h2>Pet Library</h2>
          <div class="muted">Switch pets anytime or upload a custom PNG / SVG sprite sheet (stored locally without chat compression).</div>
        </div>
        <button class="primary dev-only" onclick="openDrawer()">+ Add / Edit Pet</button>
      </div>
      <div id="petList" class="pet-list"></div>

      <div id="petDrawer" class="drawer">
        <div class="card-head">
          <h2 id="drawerTitle">Add Custom Pet</h2>
          <button onclick="closeDrawer()">Close</button>
        </div>
        <div class="dropzone" id="dropzone" onclick="document.getElementById('fileInput').click()">
          <div id="dropLabel">Drop a transparent <b>PNG</b> or <b>SVG</b> sprite sheet here, or click to browse</div>
          <div class="muted" style="margin-top:4px">SVGs are automatically rendered cleanly at high resolution (256px per cell).</div>
          <input id="fileInput" type="file" accept=".png,.svg,image/png,image/svg+xml" style="display:none" />
        </div>
        <div class="form-grid">
          <label class="field dev-only">Pet ID (leave blank for new)<input id="fPetId" type="text" placeholder="auto-generated" /></label>
          <label class="field">Display Name<input id="fName" type="text" placeholder="Madanyu" /></label>
          <label class="field dev-only">Columns<input id="fCols" type="number" min="1" max="32" value="8" /></label>
          <label class="field dev-only">Rows<input id="fRows" type="number" min="1" max="32" value="11" /></label>
          <label class="field dev-only">Look Start Row (0-based)<input id="fLookRow" type="number" min="0" max="31" value="9" /></label>
          <label class="field dev-only">Look Pose Count (0 or 16)<input id="fLookCount" type="number" min="0" max="32" value="16" /></label>
        </div>
        <div class="muted dev-only" style="margin-bottom:8px">Animation row & frame durations (ms, comma-separated):</div>
        <table class="timings dev-only">
          <thead><tr><th>Animation</th><th style="width:72px">Row</th><th>Frame Durations (ms)</th></tr></thead>
          <tbody id="petAnimRows"></tbody>
        </table>
        <div style="display:flex; gap:10px; justify-content:flex-end; margin-top:12px;">
          <button onclick="closeDrawer()">Cancel</button>
          <button class="primary" onclick="savePetForm()">Save Pet</button>
        </div>
      </div>
    </section>

    <!-- Appearance & Behavior -->
    <section class="card">
      <div class="card-head"><h2>Appearance & Behavior</h2></div>
      <div class="row">
        <div class="row-label">
          <span class="row-title">Pet Size</span>
          <span class="muted">Synced with right-click menu &amp; Ctrl + MouseWheel</span>
        </div>
        <div style="display:flex; align-items:center; gap:6px;">
          <input id="sSize" type="range" min="64" max="288" step="2" oninput="onSizeInput(this.value)" onchange="commitSettings()" />
          <input id="vSize" type="number" min="64" max="288" step="1" value="128" style="width:68px; text-align:right; padding:4px 7px; color:var(--accent); font-weight:600;" onchange="onSizeBoxCommit(this.value)" onkeydown="if(event.key==='Enter'){this.blur();}" />
          <span class="muted">px</span>
        </div>
      </div>
      <div class="row">
        <div class="row-label">
          <span class="row-title">Visibility Mode</span>
          <span class="muted">Show across all apps or only when Antigravity is focused</span>
        </div>
        <select id="sVisibility" onchange="commitSettings()">
          <option value="always">Always on screen</option>
          <option value="antigravity_only">Only when Antigravity is active</option>
        </select>
      </div>
      <div class="row">
        <div class="row-label">
          <span class="row-title">Always on Top</span>
          <span class="muted">Float above other desktop windows</span>
        </div>
        <input id="sTopmost" type="checkbox" onchange="commitSettings()" />
      </div>
      <div class="row dev-only">
        <div class="row-label">
          <span class="row-title">Double-Click Action</span>
          <span class="muted">Reaction when you double-click the pet</span>
        </div>
        <select id="sDblClick" onchange="commitSettings()">
          <option value="wave">Wave</option>
          <option value="jump">Jump</option>
          <option value="alternate">Alternate Wave / Jump</option>
        </select>
      </div>
      <div class="row dev-only">
        <div class="row-label">
          <span class="row-title">Hover Status Pill</span>
          <span class="muted">Show subtle Antigravity status tooltip on hover</span>
        </div>
        <input id="sTooltip" type="checkbox" onchange="commitSettings()" />
      </div>
      <div class="row">
        <div class="row-label">
          <span class="row-title">Notification Chimes</span>
          <span class="muted">Soft audio cues on review, input wait, or failure</span>
        </div>
        <div style="display:flex; align-items:center; gap:8px;">
          <button onclick="testChime('review')" style="padding:4px 8px;font-size:11px">Test</button>
          <input id="sSound" type="checkbox" onchange="commitSettings()" />
        </div>
      </div>
      <div class="row">
        <div class="row-label">
          <span class="row-title">Start with Windows</span>
          <span class="muted">Launch pet automatically on sign-in</span>
        </div>
        <input id="sAutostart" type="checkbox" onchange="commitSettings()" />
      </div>
    </section>

    <!-- Eye Tracking & Test Animations -->
    <section class="card">
      <div class="dev-only">
        <div class="card-head">
          <h2>Eye Tracking</h2>
          <button onclick="resetLookRadii()" style="font-size:12px;padding:4px 9px">Auto-Scale</button>
        </div>
        <div class="row">
          <div class="row-label">
            <span class="row-title">Center Deadzone</span>
            <span class="muted">Stay idle when pointer is right on the pet</span>
          </div>
          <div style="display:flex;align-items:center;gap:8px">
            <input id="rCenterDeadzone" type="range" min="16" max="140" oninput="onRadiusInput()" onchange="commitSettings()" />
            <span class="val" id="vCenterDeadzone"></span>
          </div>
        </div>
        <div class="row" style="margin-bottom:16px">
          <div class="row-label">
            <span class="row-title">Follow Distance</span>
            <span class="muted">How far away the pet notices your cursor</span>
          </div>
          <div style="display:flex;align-items:center;gap:8px">
            <input id="rFollowDist" type="range" min="150" max="900" step="10" oninput="onRadiusInput()" onchange="commitSettings()" />
            <span class="val" id="vFollowDist"></span>
          </div>
        </div>
      </div>

      <div class="card-head"><h2>Test Animations</h2></div>
      <div class="chips">
        <button class="chip" onclick="preview('idle')">Idle</button>
        <button class="chip" onclick="preview('working')">Working</button>
        <button class="chip" onclick="preview('waiting')">Waiting</button>
        <button class="chip" onclick="preview('review')">Review</button>
        <button class="chip" onclick="preview('failed')">Failed</button>
        <button class="chip" onclick="preview('run_right')">Run Right</button>
        <button class="chip" onclick="preview('run_left')">Run Left</button>
        <button class="chip" onclick="preview('wave')">Wave</button>
        <button class="chip" onclick="preview('jump')">Jump</button>
        <button class="chip" onclick="preview('look_sweep')">16-Dir Sweep</button>
        <button class="chip primary" onclick="preview('auto')">Resume Live</button>
      </div>
    </section>

    <!-- Live Frame Timings -->
    <section class="card full dev-only">
      <details class="timings-dropdown">
        <summary>
          <div>
            <h2>Active Pet Frame Timings (ms)</h2>
            <div class="muted">Click to expand and adjust how long each frame holds (in milliseconds). Final frame delay is honored before looping.</div>
          </div>
          <span class="chevron">&#9654;</span>
        </summary>
        <div class="dropdown-body">
          <div style="display:flex;justify-content:flex-end;gap:8px;margin-bottom:10px">
            <button onclick="resetTimings()">Reset Pet Defaults</button>
            <button class="primary" onclick="applyTimingOverrides()">Apply Timings</button>
          </div>
          <table class="timings">
            <thead><tr><th>Animation</th><th>Frame Durations (ms)</th></tr></thead>
            <tbody id="liveTimingRows"></tbody>
          </table>
        </div>
      </details>
    </section>
  </div>
</div>

<div class="toast" id="toast">Saved</div>

<script>
let state = null;
let uploadedPngDataUrl = null;
let uploadedSvgText = null;
let isSliderDragging = false;
let isOffline = false;
let lastRenderedConfigJson = "";
const ANIM_ORDER = ["idle","run_right","run_left","wave","jump","failed","waiting","working","review"];

function showToast(msg) {
  const t = document.getElementById("toast");
  t.textContent = msg;
  t.classList.add("show");
  setTimeout(() => t.classList.remove("show"), 1800);
}

function setOffline(offline) {
  isOffline = offline;
  const dot = document.getElementById("statusDot");
  const banner = document.getElementById("offlineBanner");
  if (dot) dot.classList.toggle("offline", offline);
  if (banner) banner.style.display = offline ? "block" : "none";
  if (offline) {
    document.getElementById("liveStatus").textContent = "Offline (Pet Quit)";
  }
  document.querySelectorAll(".active-badge").forEach(el => {
    el.textContent = offline ? "Selected (Offline)" : "Active";
  });
}

async function api(path, method="GET", body=null) {
  const opts = { method, headers: {} };
  if (body !== null) {
    opts.headers["Content-Type"] = "application/json";
    opts.body = JSON.stringify(body);
  }
  try {
    const r = await fetch(path, opts);
    if (isOffline) setOffline(false);
    return await r.json();
  } catch (err) {
    setOffline(true);
    if (method !== "GET") showToast("Pet is offline — launch Antigravity Pet to reconnect");
    throw err;
  }
}

function drawThumb(canvas, url, cols, rows) {
  const img = new Image();
  img.onload = () => {
    const ctx = canvas.getContext("2d");
    ctx.clearRect(0, 0, canvas.width, canvas.height);
    const cw = img.width / Math.max(1, cols);
    const ch = img.height / Math.max(1, rows);
    ctx.drawImage(img, 0, 0, cw, ch, 0, 0, canvas.width, canvas.height);
  };
  img.src = url + "?t=" + Date.now();
}

function applyUiMode(mode) {
  const isDev = mode === "developer";
  document.body.classList.toggle("dev-mode", isDev);
  const bBtn = document.getElementById("modeBasicBtn");
  const dBtn = document.getElementById("modeDevBtn");
  if (bBtn) bBtn.classList.toggle("active", !isDev);
  if (dBtn) dBtn.classList.toggle("active", isDev);
}

async function setUiMode(mode) {
  applyUiMode(mode);
  if (state && state.config) {
    state.config.ui_mode = mode;
    lastRenderedConfigJson = JSON.stringify({ config: state.config, update: state.update });
  }
  await api("/api/settings", "POST", { ui_mode: mode });
  showToast(mode === "developer" ? "Developer mode enabled" : "Basic mode enabled");
}

function renderState(forceFull = true) {
  if (!state) return;
  const cfg = state.config;
  applyUiMode(cfg.ui_mode || "basic");
  const activePet = state.pets.find(p => p.pet_id === cfg.active_pet_id) || state.pets[0];
  document.getElementById("liveStatus").textContent = state.statusLabel || "Idle";
  document.getElementById("hideBtn").textContent = cfg.hidden ? "Show Pet" : "Hide Pet";
  const updBtn = document.getElementById("updateBtn");
  if (updBtn) {
    const u = state.update || {};
    updBtn.style.display = u.available ? "inline-flex" : "none";
    if (u.available) {
      const behind = u.behind || 1;
      updBtn.title = `${behind} new commit(s) on GitHub (${u.local || "?"} -> ${u.remote || "?"})`;
    }
  }

  document.getElementById("sSize").value = cfg.frame_width;
  document.getElementById("vSize").value = cfg.frame_width;
  document.getElementById("sVisibility").value = cfg.visibility_mode || "always";
  document.getElementById("sTopmost").checked = !!cfg.always_on_top;
  document.getElementById("sDblClick").value = cfg.double_click_action || "wave";
  document.getElementById("sTooltip").checked = !!cfg.tooltip_enabled;
  document.getElementById("sSound").checked = !!cfg.sound_enabled;
  document.getElementById("sAutostart").checked = !!cfg.autostart;

  const radii = state.resolvedRadii;
  document.getElementById("rCenterDeadzone").value = radii[0];
  document.getElementById("rFollowDist").value = radii[2];
  onRadiusInput();

  if (!forceFull) return;

  drawThumb(document.getElementById("headerCanvas"), `/api/pets/${activePet.pet_id}/sprite`, activePet.columns, activePet.rows);

  const petList = document.getElementById("petList");
  petList.innerHTML = "";
  for (const pet of state.pets) {
    const isActive = pet.pet_id === cfg.active_pet_id;
    const card = document.createElement("div");
    card.className = "pet-card" + (isActive ? " active" : "");
    card.innerHTML = `
      <div class="pet-top">
        <div class="pet-thumb"><canvas width="100" height="108"></canvas></div>
        <div>
          <div style="font-weight:600">${escapeHtml(pet.name)} ${isActive ? `<span class="pill active-badge" style="padding:2px 7px;font-size:10px;margin-left:4px">${isOffline ? "Selected (Offline)" : "Active"}</span>` : ''}</div>
          <div class="muted">${pet.columns}&times;${pet.rows} grid${pet.source_svg_path ? " &middot; SVG" : ""}</div>
        </div>
      </div>
      <div class="pet-actions">
        ${isActive ? "" : `<button class="primary" onclick="activatePet('${pet.pet_id}')">Use Pet</button>`}
        <button onclick="editPet('${pet.pet_id}')">Edit</button>
        ${pet.builtin ? "" : `<button class="danger" onclick="deletePet('${pet.pet_id}')">Delete</button>`}
      </div>
    `;
    petList.appendChild(card);
    drawThumb(card.querySelector("canvas"), `/api/pets/${pet.pet_id}/sprite`, pet.columns, pet.rows);
  }

  const tbody = document.getElementById("liveTimingRows");
  tbody.innerHTML = "";
  for (const key of ANIM_ORDER) {
    const base = (activePet.animations[key] && activePet.animations[key].durations_ms) || [];
    const cur = (cfg.timing_overrides && cfg.timing_overrides[key]) || base;
    const tr = document.createElement("tr");
    tr.innerHTML = `<td style="width:140px;font-weight:500">${key}</td><td><input data-timing="${key}" type="text" value="${cur.join(", ")}" /></td>`;
    tbody.appendChild(tr);
  }
}

function escapeHtml(s) {
  return String(s).replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
}

function onSizeInput(val) {
  document.getElementById("vSize").value = val;
}

async function onSizeBoxCommit(rawVal) {
  const parsed = parseInt(rawVal, 10);
  const clamped = Math.max(64, Math.min(288, isNaN(parsed) ? 128 : parsed));
  document.getElementById("sSize").value = clamped;
  document.getElementById("vSize").value = clamped;
  await commitSettings();
}

function onRadiusInput() {
  document.getElementById("vCenterDeadzone").textContent = `${Math.round(document.getElementById("rCenterDeadzone").value)} px`;
  document.getElementById("vFollowDist").textContent = `${Math.round(document.getElementById("rFollowDist").value)} px`;
}

async function commitSettings() {
  const deadzone = parseFloat(document.getElementById("rCenterDeadzone").value);
  const followDist = Math.max(deadzone + 40, parseFloat(document.getElementById("rFollowDist").value));
  await api("/api/settings", "POST", {
    frame_width: parseInt(document.getElementById("sSize").value, 10),
    visibility_mode: document.getElementById("sVisibility").value,
    always_on_top: document.getElementById("sTopmost").checked,
    double_click_action: document.getElementById("sDblClick").value,
    tooltip_enabled: document.getElementById("sTooltip").checked,
    sound_enabled: document.getElementById("sSound").checked,
    autostart: document.getElementById("sAutostart").checked,
    close_enter_px: deadzone,
    close_exit_px: deadzone + 14,
    far_enter_px: followDist,
    far_exit_px: followDist + 40,
  });
  await refresh();
  showToast("Settings applied");
}

async function resetLookRadii() {
  await api("/api/settings", "POST", {
    close_enter_px: null, close_exit_px: null, far_enter_px: null, far_exit_px: null
  });
  await refresh();
  showToast("Reset to auto-scaled tracking");
}

async function applyTimingOverrides() {
  const overrides = {};
  document.querySelectorAll("[data-timing]").forEach(inp => {
    const nums = inp.value.split(",").map(s => parseInt(s.trim(), 10)).filter(n => !isNaN(n) && n >= 30);
    if (nums.length) overrides[inp.dataset.timing] = nums;
  });
  await api("/api/settings", "POST", { timing_overrides: overrides });
  await refresh();
  showToast("Timings updated");
}

async function resetTimings() {
  await api("/api/settings", "POST", { timing_overrides: {} });
  await refresh();
  showToast("Restored pet default timings");
}

async function activatePet(id) {
  await api(`/api/pets/${encodeURIComponent(id)}/activate`, "POST", {});
  await refresh();
  showToast("Switched active pet");
}

async function deletePet(id) {
  await api(`/api/pets/${encodeURIComponent(id)}`, "DELETE");
  await refresh();
  showToast("Pet removed");
}

function openDrawer(pet = null) {
  uploadedPngDataUrl = null;
  uploadedSvgText = null;
  document.getElementById("dropLabel").innerHTML = "Drop a transparent <b>PNG</b> or <b>SVG</b> sprite sheet here, or click to browse";
  document.getElementById("drawerTitle").textContent = pet ? `Edit ${pet.name}` : "Add Custom Pet";
  document.getElementById("fPetId").value = pet ? pet.pet_id : "";
  document.getElementById("fName").value = pet ? pet.name : "";
  document.getElementById("fCols").value = pet ? pet.columns : 8;
  document.getElementById("fRows").value = pet ? pet.rows : 11;
  document.getElementById("fLookRow").value = pet ? pet.look_start_row : 9;
  document.getElementById("fLookCount").value = pet ? pet.look_count : 16;

  const tbody = document.getElementById("petAnimRows");
  tbody.innerHTML = "";
  const defaults = state.pets[0].animations;
  for (const key of ANIM_ORDER) {
    const cfg = (pet && pet.animations[key]) || defaults[key];
    const tr = document.createElement("tr");
    tr.innerHTML = `
      <td style="font-weight:500">${key}</td>
      <td><input data-p-row="${key}" type="number" min="0" max="31" value="${cfg.row}" /></td>
      <td><input data-p-dur="${key}" type="text" value="${cfg.durations_ms.join(", ")}" /></td>
    `;
    tbody.appendChild(tr);
  }
  document.getElementById("petDrawer").classList.add("open");
}

function closeDrawer() {
  document.getElementById("petDrawer").classList.remove("open");
}

function editPet(id) {
  const pet = state.pets.find(p => p.pet_id === id);
  if (pet) openDrawer(pet);
}

async function handleArtworkFile(file) {
  if (!file) return;
  const cols = parseInt(document.getElementById("fCols").value, 10) || 8;
  const rows = parseInt(document.getElementById("fRows").value, 10) || 11;

  if (file.name.toLowerCase().endsWith(".svg") || file.type === "image/svg+xml") {
    const svgText = await file.text();
    uploadedSvgText = svgText;
    const blob = new Blob([svgText], { type: "image/svg+xml;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const img = new Image();
    img.onload = () => {
      const targetW = cols * 256;
      const ratio = img.naturalHeight && img.naturalWidth ? (img.naturalHeight / img.naturalWidth) : (rows * 208) / (cols * 192);
      const targetH = Math.round(targetW * ratio);
      const canvas = document.createElement("canvas");
      canvas.width = targetW;
      canvas.height = targetH;
      const ctx = canvas.getContext("2d");
      ctx.clearRect(0, 0, targetW, targetH);
      ctx.drawImage(img, 0, 0, targetW, targetH);
      uploadedPngDataUrl = canvas.toDataURL("image/png");
      URL.revokeObjectURL(url);
      document.getElementById("dropLabel").innerHTML = `Loaded SVG: <b>${escapeHtml(file.name)}</b> &rarr; rasterized at ${targetW}&times;${targetH}`;
    };
    img.src = url;
  } else {
    uploadedSvgText = null;
    const reader = new FileReader();
    reader.onload = () => {
      uploadedPngDataUrl = reader.result;
      const img = new Image();
      img.onload = () => {
        document.getElementById("dropLabel").innerHTML = `Loaded PNG: <b>${escapeHtml(file.name)}</b> (${img.naturalWidth}&times;${img.naturalHeight})`;
      };
      img.src = uploadedPngDataUrl;
    };
    reader.readAsDataURL(file);
  }
}

async function savePetForm() {
  const animations = {};
  document.querySelectorAll("[data-p-row]").forEach(inp => {
    const key = inp.dataset.pRow;
    const row = parseInt(inp.value, 10) || 0;
    const durInp = document.querySelector(`[data-p-dur="${key}"]`);
    const durs = durInp.value.split(",").map(s => parseInt(s.trim(), 10)).filter(n => !isNaN(n) && n >= 30);
    animations[key] = { row, durations_ms: durs.length ? durs : [140, 140, 140, 140] };
  });
  const payload = {
    pet_id: document.getElementById("fPetId").value.trim() || null,
    name: document.getElementById("fName").value.trim() || "Custom Pet",
    columns: parseInt(document.getElementById("fCols").value, 10) || 8,
    rows: parseInt(document.getElementById("fRows").value, 10) || 11,
    look_start_row: parseInt(document.getElementById("fLookRow").value, 10) || 9,
    look_count: parseInt(document.getElementById("fLookCount").value, 10) || 0,
    animations,
    png_data_url: uploadedPngDataUrl,
    svg_text: uploadedSvgText,
  };
  await api("/api/pets", "POST", payload);
  closeDrawer();
  await refresh();
  showToast("Pet saved");
}

async function preview(mode) { await api("/preview", "POST", { mode }); }
async function testChime(kind) {
  const r = await api("/api/chime", "POST", { kind });
  showToast(r.ok ? "Played notification chime" : "Audio device unavailable");
}
async function applyUpdate() {
  const btn = document.getElementById("updateBtn");
  if (btn) { btn.disabled = true; btn.textContent = "Updating..."; }
  try {
    const res = await api("/api/update/apply", "POST", {});
    if (res && res.ok) {
      showToast("Updated! Restarting pet...");
      if (btn) btn.textContent = "Restarting...";
    } else {
      showToast((res && res.message) || "Update failed");
      if (btn) { btn.disabled = false; btn.textContent = "Update & Restart"; }
    }
  } catch {
    showToast("Update check failed");
    if (btn) { btn.disabled = false; btn.textContent = "Update & Restart"; }
  }
}
async function sendCommand(action) { await api("/command", "POST", { action }); }
async function toggleHidden() {
  await sendCommand(state.config.hidden ? "show" : "hide");
  setTimeout(refresh, 150);
}

const dz = document.getElementById("dropzone");
dz.addEventListener("dragover", e => { e.preventDefault(); });
dz.addEventListener("drop", e => { e.preventDefault(); handleArtworkFile(e.dataTransfer.files[0]); });
document.getElementById("fileInput").addEventListener("change", e => handleArtworkFile(e.target.files[0]));

document.querySelectorAll('input[type="range"]').forEach(el => {
  el.addEventListener("pointerdown", () => { isSliderDragging = true; });
  el.addEventListener("pointerup", () => { isSliderDragging = false; });
});
window.addEventListener("pointerup", () => { isSliderDragging = false; });

async function refresh() {
  state = await api("/api/state");
  lastRenderedConfigJson = JSON.stringify(state.config);
  renderState(true);
}
refresh();

setInterval(async () => {
  if (isSliderDragging) return;
  try {
    const wasOffline = isOffline;
    const next = await api("/api/state");
    document.getElementById("liveStatus").textContent = next.statusLabel || "Idle";
    const nextCfgJson = JSON.stringify({ config: next.config, update: next.update });
    if (wasOffline || nextCfgJson !== lastRenderedConfigJson) {
      const petChanged = wasOffline || !state || next.config.active_pet_id !== state.config.active_pet_id;
      state = next;
      lastRenderedConfigJson = nextCfgJson;
      const activeTag = document.activeElement && document.activeElement.tagName;
      const editingInput = activeTag === "INPUT" && (document.activeElement.type === "text" || document.activeElement.type === "number");
      if (!editingInput) {
        renderState(petChanged);
      }
    }
  } catch {}
}, 1000);
</script>
</body>
</html>
"""

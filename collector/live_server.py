"""
LiveServer: WebSocket server for real-time log viewing + live screenshots.

- HTTP  http://<host>:7474/       → dashboard HTML
- WS    ws://<host>:7475/ws       → event + screenshot stream
- On connect: sends full log history + latest screenshot, then streams live

Access from any browser on the same network:
    http://<machine-ip>:7474/
"""

import asyncio
import json
import logging
import socket
import threading
from datetime import datetime, timezone
from pathlib import Path

log = logging.getLogger("ptos.liveserver")

WS_PORT = 7474
LOGS_DIR = Path("logs")

# ── HTML dashboard ─────────────────────────────────────────────────────────
DASHBOARD_HTML = r"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>PTOS Live Monitor</title>
<style>
  *{box-sizing:border-box;margin:0;padding:0}
  body{background:#0f1117;color:#e0e0e0;font-family:'Segoe UI',system-ui,sans-serif;height:100vh;display:flex;flex-direction:column;overflow:hidden}
  header{background:#1a1d27;border-bottom:1px solid #2a2d3a;padding:12px 24px;display:flex;align-items:center;gap:14px;flex-shrink:0}
  header h1{font-size:17px;font-weight:600;letter-spacing:.3px}
  #conn-dot{width:10px;height:10px;border-radius:50%;background:#444;flex-shrink:0;transition:background .3s}
  #conn-dot.live{background:#22c55e;box-shadow:0 0 6px #22c55e88}
  #conn-dot.error{background:#ef4444}
  #conn-label{font-size:12px;color:#888}
  .spacer{flex:1}
  #machine-label{font-size:12px;color:#555}

  /* active session banner */
  #active-bar{background:#1e2235;border-bottom:1px solid #2a2d3a;padding:9px 24px;display:flex;align-items:center;gap:12px;flex-shrink:0;min-height:42px}
  #active-bar .label{font-size:11px;color:#555;text-transform:uppercase;letter-spacing:.8px;white-space:nowrap}
  #active-info{display:flex;gap:14px;align-items:baseline;flex-wrap:wrap;flex:1;min-width:0}
  .proc{color:#60a5fa;font-weight:700;font-size:14px;white-space:nowrap}
  .title-cell{color:#aaa;font-size:13px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
  .dur{color:#22c55e;font-variant-numeric:tabular-nums;white-space:nowrap;font-size:12px}

  /* tab bar */
  #tabs{display:flex;gap:0;flex-shrink:0;background:#13151f;border-bottom:1px solid #1e2030}
  .tab{padding:9px 20px;font-size:13px;color:#666;cursor:pointer;border-bottom:2px solid transparent;transition:all .15s;user-select:none}
  .tab:hover{color:#aaa}
  .tab.active{color:#60a5fa;border-bottom-color:#60a5fa}

  /* main split */
  #main{flex:1;display:flex;overflow:hidden}

  /* ── LOG PANEL ── */
  #log-panel{flex:1;display:flex;flex-direction:column;overflow:hidden}
  #toolbar{padding:8px 16px;display:flex;gap:8px;flex-shrink:0;background:#13151f;border-bottom:1px solid #1e2030}
  .chip{padding:3px 11px;border-radius:999px;border:1px solid #2a2d3a;background:transparent;color:#888;font-size:12px;cursor:pointer;transition:all .15s}
  .chip.active{background:#2563eb;border-color:#2563eb;color:#fff}
  #search{flex:1;max-width:280px;background:#1a1d27;border:1px solid #2a2d3a;border-radius:6px;padding:4px 10px;color:#e0e0e0;font-size:12px;outline:none}
  #search:focus{border-color:#2563eb}
  #clear-btn{margin-left:auto;padding:3px 11px;background:transparent;border:1px solid #2a2d3a;border-radius:6px;color:#666;font-size:12px;cursor:pointer}
  #clear-btn:hover{border-color:#ef4444;color:#ef4444}
  #log-wrap{flex:1;overflow:auto}
  table{width:100%;border-collapse:collapse;font-size:13px}
  thead th{position:sticky;top:0;background:#1a1d27;padding:7px 12px;text-align:left;font-size:11px;color:#555;text-transform:uppercase;letter-spacing:.6px;border-bottom:1px solid #2a2d3a;font-weight:500}
  tbody tr{border-bottom:1px solid #161820;transition:background .1s}
  tbody tr:hover{background:#1a1d2788}
  td{padding:6px 12px;vertical-align:top}
  .badge{display:inline-block;padding:2px 7px;border-radius:4px;font-size:11px;font-weight:600;letter-spacing:.3px}
  .badge-desktop{background:#1d3557;color:#60a5fa}
  .badge-presence{background:#1a2e1a;color:#4ade80}
  .badge-system{background:#2d1f3f;color:#c084fc}
  .badge-screenshot{background:#2a1f10;color:#fb923c}
  .ts{color:#555;white-space:nowrap;font-variant-numeric:tabular-nums}
  .detail-cell{color:#ccc;max-width:340px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
  .orange{color:#f59e0b}
  .new-row{animation:flash .6s ease-out}
  @keyframes flash{from{background:#1e3a5f}to{background:transparent}}
  #empty{padding:60px;text-align:center;color:#333;font-size:14px}

  /* ── SCREENSHOT PANEL ── */
  #shot-panel{flex:1;display:flex;flex-direction:column;overflow:hidden;border-left:1px solid #1e2030}
  #shot-header{padding:10px 16px;background:#13151f;border-bottom:1px solid #1e2030;display:flex;align-items:center;gap:12px;flex-shrink:0}
  #shot-header span{font-size:12px;color:#555}
  #shot-ts{font-size:12px;color:#60a5fa;font-variant-numeric:tabular-nums}
  #capture-btn:active{opacity:.7} #capture-btn:disabled{opacity:.4;cursor:default}
  #shot-wrap{flex:1;overflow:auto;display:flex;align-items:flex-start;justify-content:center;padding:16px;background:#0a0c12}
  #shot-img{max-width:100%;max-height:100%;border-radius:6px;border:1px solid #2a2d3a;display:none;cursor:zoom-in}
  #shot-placeholder{color:#2a2d3a;font-size:14px;text-align:center;margin:auto}
  #shot-history{flex-shrink:0;display:flex;gap:6px;padding:8px 12px;background:#0d0f18;border-top:1px solid #1e2030;overflow-x:auto}
  .thumb{width:80px;height:50px;object-fit:cover;border-radius:4px;border:2px solid transparent;cursor:pointer;flex-shrink:0;opacity:.6;transition:all .15s}
  .thumb:hover{opacity:1}
  .thumb.selected{border-color:#60a5fa;opacity:1}

  /* lightbox */
  #lightbox{display:none;position:fixed;inset:0;background:#000000cc;z-index:999;align-items:center;justify-content:center;cursor:zoom-out}
  #lightbox.open{display:flex}
  #lightbox img{max-width:95vw;max-height:95vh;border-radius:6px}

  /* hide inactive panels */
  #log-panel.hidden,#shot-panel.hidden{display:none}
</style>
</head>
<body>

<header>
  <div id="conn-dot"></div>
  <h1>PTOS Live Monitor</h1>
  <span id="conn-label">Connecting…</span>
  <div class="spacer"></div>
  <span id="machine-label"></span>
  <button id="capture-btn" onclick="requestScreenshot()" style="padding:5px 16px;background:#2563eb;border:none;border-radius:6px;color:#fff;font-size:12px;cursor:pointer;transition:opacity .15s;margin-left:8px">📷 Screenshot</button>
</header>

<div id="active-bar">
  <span class="label">Now</span>
  <div id="active-info"><span style="color:#333;font-size:13px">No active session</span></div>
</div>

<div id="tabs">
  <div class="tab active" data-tab="log">Activity Log</div>
  <div class="tab" data-tab="shot">Live Screenshot</div>
  <div class="tab" data-tab="both">Split View</div>
</div>

<div id="main">

  <!-- LOG PANEL -->
  <div id="log-panel">
    <div id="toolbar">
      <button class="chip active" data-filter="all">All</button>
      <button class="chip" data-filter="desktop_session">Sessions</button>
      <button class="chip" data-filter="presence_event">Presence</button>
      <button class="chip" data-filter="system_event">System</button>
      <input id="search" type="text" placeholder="Filter by app or window…">
      <button id="clear-btn">Clear view</button>
    </div>
    <div id="log-wrap">
      <table>
        <thead><tr>
          <th style="width:130px">Time</th>
          <th style="width:100px">Type</th>
          <th style="width:140px">App / Event</th>
          <th>Detail</th>
          <th style="width:100px">Active Time</th>
        </tr></thead>
        <tbody id="log-body"></tbody>
      </table>
      <div id="empty">Waiting for events…</div>
    </div>
  </div>

  <!-- SCREENSHOT PANEL -->
  <div id="shot-panel" class="hidden">
    <div id="shot-header">
      <span>Latest screenshot</span>
      <span id="shot-ts">—</span>
      <div class="spacer"></div>
      <span style="color:#555;font-size:12px">Refresh every</span>

    </div>
    <div id="shot-wrap">
      <div id="shot-placeholder">📷 Waiting for first screenshot…</div>
      <img id="shot-img" alt="Screenshot">
    </div>
    <div id="shot-history"></div>
  </div>

</div>

<!-- Lightbox -->
<div id="lightbox">
  <img id="lightbox-img" alt="Full screenshot">
</div>

<script>
// ── State ──────────────────────────────────────────────────────────────────
const dot        = document.getElementById('conn-dot');
const connLabel  = document.getElementById('conn-label');
const activeInfo = document.getElementById('active-info');
const logBody    = document.getElementById('log-body');
const emptyEl    = document.getElementById('empty');
const shotImg    = document.getElementById('shot-img');
const shotTs     = document.getElementById('shot-ts');
const shotHist   = document.getElementById('shot-history');
const placeholder= document.getElementById('shot-placeholder');
const lightbox   = document.getElementById('lightbox');
const lbImg      = document.getElementById('lightbox-img');

let filter = 'all', searchQ = '', activeSession = null;
let autoScroll = true, allRows = [];
let screenshots = [];   // [{b64, timestamp}]  newest last
let selectedThumb = null;

// ── WebSocket ──────────────────────────────────────────────────────────────
let ws, isConnected = false;

function connectWS() {
  ws = new WebSocket(`ws://${location.hostname}:WSPORT/ws`);

  ws.onopen = () => {
    dot.className = 'live';
    connLabel.textContent = 'Live';
    isConnected = true;
  };

  ws.onclose = () => {
    dot.className = 'error';
    connLabel.textContent = 'Disconnected — reconnecting…';
    isConnected = false;
    clearActiveBar();
    setTimeout(connectWS, 3000);
  };

  ws.onerror = () => {
    dot.className = 'error';
    connLabel.textContent = 'Connection error';
  };

  ws.onmessage = (e) => {
    const msg = JSON.parse(e.data);
    if (msg.kind === 'history') {
      document.getElementById('machine-label').textContent = msg.machine || '';
      msg.events.forEach(ev => addEvent(ev, false));
      if (msg.latest_screenshot) addScreenshot(msg.latest_screenshot, msg.latest_screenshot_ts, false);
      scrollToBottom();
    } else if (msg.kind === 'event') {
      addEvent(msg.event, true);
      if (autoScroll) scrollToBottom();
    } else if (msg.kind === 'active_session') {
      updateActiveBar(msg.session);
    } else if (msg.kind === 'screenshot') {
      addScreenshot(msg.b64, msg.timestamp, true);
    }
  };
}

connectWS();

// ── Tabs ───────────────────────────────────────────────────────────────────
document.querySelectorAll('.tab').forEach(tab => {
  tab.addEventListener('click', () => {
    document.querySelectorAll('.tab').forEach(t => t.classList.remove('active'));
    tab.classList.add('active');
    const v = tab.dataset.tab;
    const lp = document.getElementById('log-panel');
    const sp = document.getElementById('shot-panel');
    if (v === 'log')  { lp.classList.remove('hidden'); sp.classList.add('hidden'); }
    if (v === 'shot') { sp.classList.remove('hidden'); lp.classList.add('hidden'); }
    if (v === 'both') { lp.classList.remove('hidden'); sp.classList.remove('hidden'); }
  });
});

// ── Screenshot rendering ───────────────────────────────────────────────────
function addScreenshot(b64, ts, isNew) {
  screenshots.push({b64, ts});
  if (screenshots.length > 50) screenshots.shift();

  // Update main view
  showScreenshot(b64, ts);

  // Add thumbnail
  const img = document.createElement('img');
  img.className = 'thumb';
  img.src = 'data:image/jpeg;base64,' + b64;
  img.title = fmtTime(ts);
  img.addEventListener('click', () => {
    document.querySelectorAll('.thumb').forEach(t => t.classList.remove('selected'));
    img.classList.add('selected');
    selectedThumb = img;
    showScreenshot(b64, ts);
  });
  shotHist.appendChild(img);
  // Auto-select newest
  if (isNew || screenshots.length === 1) {
    document.querySelectorAll('.thumb').forEach(t => t.classList.remove('selected'));
    img.classList.add('selected');
    selectedThumb = img;
    shotHist.scrollLeft = shotHist.scrollWidth;
  }

  // Log entry for screenshot
  if (isNew) {
    const fakeEv = {type:'screenshot_event', timestamp: ts};
    const tr = document.createElement('tr');
    tr.innerHTML = `
      <td class="ts">${fmtTime(ts)}</td>
      <td><span class="badge badge-screenshot">Shot</span></td>
      <td><span style="color:#fb923c">screenshot.jpg</span></td>
      <td><span style="color:#555;font-size:12px">${Math.round(b64.length * 0.75 / 1024)}kB</span></td>
      <td></td>`;
    tr.classList.add('new-row');
    tr.dataset.type = 'screenshot_event';
    tr.dataset.search = 'screenshot';
    tr.style.cursor = 'pointer';
    tr.addEventListener('click', () => {
      document.querySelectorAll('.tab').forEach(t => t.classList.remove('active'));
      document.querySelector('[data-tab="shot"]').classList.add('active');
      document.getElementById('log-panel').classList.add('hidden');
      document.getElementById('shot-panel').classList.remove('hidden');
      showScreenshot(b64, ts);
    });
    logBody.appendChild(tr);
    allRows.push({event: fakeEv, tr});
    applyVisibility();
    if (autoScroll) scrollToBottom();
  }
}

function showScreenshot(b64, ts) {
  shotImg.src = 'data:image/jpeg;base64,' + b64;
  shotImg.style.display = 'block';
  placeholder.style.display = 'none';
  shotTs.textContent = fmtTime(ts);
}

// Lightbox
shotImg.addEventListener('click', () => {
  lbImg.src = shotImg.src;
  lightbox.classList.add('open');
});
lightbox.addEventListener('click', () => lightbox.classList.remove('open'));

function requestScreenshot() {
  const btn = document.getElementById('capture-btn');
  btn.disabled = true;
  btn.textContent = '⏳ Capturing…';
  if (ws && ws.readyState === 1) ws.send(JSON.stringify({cmd: 'capture_now'}));
  // Re-enable after 3s regardless (screenshot arrives separately)
  setTimeout(() => { btn.disabled = false; btn.textContent = '📷 Take Screenshot'; }, 3000);
}

// ── Log rendering ──────────────────────────────────────────────────────────
function fmtTime(iso) {
  return new Date(iso).toLocaleTimeString([], {hour:'2-digit',minute:'2-digit',second:'2-digit'});
}
function fmtDur(ms) {
  if (ms == null) return '';
  const s = Math.floor(ms/1000), m = Math.floor(s/60), h = Math.floor(m/60);
  if (h > 0) return `${h}h ${m%60}m`;
  if (m > 0) return `${m}m ${s%60}s`;
  return `${s}s`;
}
function badge(type) {
  const map = {desktop_session:['badge-desktop','Session'],presence_event:['badge-presence','Presence'],system_event:['badge-system','System']};
  const [cls,txt] = map[type]||['badge','?'];
  return `<span class="badge ${cls}">${txt}</span>`;
}

function rowForEvent(ev) {
  const tr = document.createElement('tr');
  let ts = ev.start_time || ev.timestamp || '';
  let app='', detail='', dur='';
  if (ev.type === 'desktop_session') {
    app = `<span class="proc">${ev.process_name||''}</span>`;
    detail = `<span class="detail-cell" title="${ev.window_title||''}">${ev.window_title||''}</span>`;
    if (ev.duration_ms != null) dur = `<span class="orange">${fmtDur(ev.duration_ms)}</span>`;
  } else if (ev.type === 'presence_event') {
    app = `<span style="color:#aaa">${ev.state}</span>`;
    ts = ev.timestamp||'';
    if (ev.state==='idle' && ev.idle_duration_ms)
      detail = `<span style="color:#555">idle for ${fmtDur(ev.idle_duration_ms)}</span>`;
    else if (ev.state==='active' && ev.idle_duration_ms)
      detail = `<span class="orange">was idle for ${fmtDur(ev.idle_duration_ms)}</span>`;
  } else if (ev.type === 'system_event') {
    app = `<span style="color:#c084fc">${ev.event}</span>`;
    ts = ev.timestamp||'';
  }
  tr.innerHTML = `<td class="ts">${fmtTime(ts)}</td><td>${badge(ev.type)}</td><td>${app}</td><td>${detail}</td><td>${dur}</td>`;
  tr.dataset.type = ev.type;
  tr.dataset.search = ((ev.process_name||'')+(ev.window_title||'')+(ev.event||'')+(ev.state||'')).toLowerCase();
  return tr;
}

function addEvent(ev, isNew=false) {
  if (ev.type === 'desktop_session' && ev.id) {
    const existing = allRows.find(r => r.event.id === ev.id);
    if (existing) {
      existing.event = ev;
      existing.tr.cells[4].innerHTML = ev.duration_ms != null ? `<span class="orange">${fmtDur(ev.duration_ms)}</span>` : '';
      updateActiveBar(ev);
      return;
    }
  }
  const tr = rowForEvent(ev);
  if (isNew) tr.classList.add('new-row');
  logBody.appendChild(tr);
  allRows.push({event: ev, tr});
  applyVisibility();
  if (ev.type === 'desktop_session') updateActiveBar(ev);
  if (ev.type === 'system_event' && (ev.event==='workstation_locked'||ev.event==='sleep')) clearActiveBar();
}

function applyVisibility() {
  let vis = 0;
  for (const {event, tr} of allRows) {
    const ok = (filter==='all'||event.type===filter) && (!searchQ||tr.dataset.search.includes(searchQ));
    tr.style.display = ok ? '' : 'none';
    if (ok) vis++;
  }
  emptyEl.style.display = vis===0 ? 'block' : 'none';
}

// ── Active bar ─────────────────────────────────────────────────────────────
function updateActiveBar(ev) { activeSession = ev; renderActiveBar(); }
function clearActiveBar() { activeSession = null; activeInfo.innerHTML = '<span style="color:#333;font-size:13px">No active session</span>'; }
function renderActiveBar() {
  if (!activeSession) return;
  const ev = activeSession;
  const baseDur = ev.duration_ms || 0;
  const checkpointEnd = new Date(ev.end_time).getTime();
  const total = baseDur + Math.max(0, Date.now() - checkpointEnd);
  activeInfo.innerHTML = `<span class="proc">${ev.process_name||''}</span><span class="title-cell" style="max-width:420px">${ev.window_title||''}</span><span class="dur">▶ ${fmtDur(total)}</span>`;
}
setInterval(() => { if (activeSession && isConnected) renderActiveBar(); }, 1000);

// ── Filters ────────────────────────────────────────────────────────────────
document.querySelectorAll('.chip').forEach(btn => {
  btn.addEventListener('click', () => {
    document.querySelectorAll('.chip').forEach(b => b.classList.remove('active'));
    btn.classList.add('active');
    filter = btn.dataset.filter;
    applyVisibility();
  });
});
document.getElementById('search').addEventListener('input', e => {
  searchQ = e.target.value.toLowerCase().trim();
  applyVisibility();
});
document.getElementById('clear-btn').addEventListener('click', () => {
  logBody.innerHTML = ''; allRows = []; emptyEl.style.display = 'block';
});

// ── Auto-scroll ────────────────────────────────────────────────────────────
const wrap = document.getElementById('log-wrap');
wrap.addEventListener('scroll', () => { autoScroll = wrap.scrollTop + wrap.clientHeight >= wrap.scrollHeight - 40; });
function scrollToBottom() { wrap.scrollTop = wrap.scrollHeight; }
</script>
</body>
</html>
"""


def _get_local_ip() -> str:
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]
        s.close()
        return ip
    except Exception:
        return "127.0.0.1"


def _load_today_events() -> list[dict]:
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    path = LOGS_DIR / f"{today}.jsonl"
    events = []
    if not path.exists():
        return events
    try:
        for line in path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line:
                events.append(json.loads(line))
    except Exception as exc:
        log.warning("Could not read log file: %s", exc)
    return events


class LiveServer:
    def __init__(self, stop_event: threading.Event, port: int = WS_PORT):
        self._stop = stop_event
        self._port = port
        self._clients: set = set()
        self._loop: asyncio.AbstractEventLoop | None = None
        self._screenshot_capture = None
        self._dashboard_html = DASHBOARD_HTML  # will have WSPORT replaced at serve time

    def attach_screenshot_capture(self, sc) -> None:
        self._screenshot_capture = sc

    # ── Called from other threads (thread-safe) ────────────────────────────

    def broadcast_event(self, event: dict):
        if self._loop is None:
            return
        asyncio.run_coroutine_threadsafe(
            self._async_send_all(json.dumps({"kind": "event", "event": event})),
            self._loop,
        )

    def broadcast_active_session(self, session: dict):
        if self._loop is None:
            return
        asyncio.run_coroutine_threadsafe(
            self._async_send_all(json.dumps({"kind": "active_session", "session": session})),
            self._loop,
        )

    def broadcast_screenshot(self, b64: str, timestamp: str):
        if self._loop is None:
            return
        msg = json.dumps({"kind": "screenshot", "b64": b64, "timestamp": timestamp})
        asyncio.run_coroutine_threadsafe(self._async_send_all(msg), self._loop)

    # ── Asyncio internals ──────────────────────────────────────────────────

    async def _async_send_all(self, msg: str):
        dead = set()
        for ws in list(self._clients):
            try:
                await ws.send(msg)
            except Exception:
                dead.add(ws)
        self._clients -= dead

    async def _ws_handler(self, ws):
        self._clients.add(ws)
        ip = ws.remote_address[0] if ws.remote_address else "?"
        log.info("Browser connected from %s  (total=%d)", ip, len(self._clients))
        try:
            # Build and send history + latest screenshot
            events = _load_today_events()
            msg: dict = {
                "kind": "history",
                "machine": socket.gethostname(),
                "events": events,
            }
            if self._screenshot_capture:
                b64, ts = self._screenshot_capture.get_latest()
                if b64:
                    msg["latest_screenshot"] = b64
                    msg["latest_screenshot_ts"] = ts
            await ws.send(json.dumps(msg))

            # Listen for commands from browser (e.g. set_interval)
            async for raw in ws:
                try:
                    cmd = json.loads(raw)
                    if cmd.get("cmd") == "capture_now" and self._screenshot_capture:
                        threading.Thread(target=self._screenshot_capture.capture_now, daemon=True).start()
                        log.info("On-demand screenshot requested by browser")
                except Exception:
                    pass
        except Exception:
            pass
        finally:
            self._clients.discard(ws)
            log.info("Browser disconnected  (total=%d)", len(self._clients))

    async def _http_handler(self, reader, writer):
        try:
            request_line = await reader.readline()
            if not request_line:
                return
            parts = request_line.decode().split()
            path = parts[1] if len(parts) > 1 else "/"
            while True:
                line = await reader.readline()
                if line in (b"\r\n", b"\n", b""):
                    break

            if path in ("/", "/index.html"):
                body_bytes = self._dashboard_html.encode("utf-8")
                writer.write(
                    b"HTTP/1.1 200 OK\r\nContent-Type: text/html; charset=utf-8\r\nConnection: close\r\n"
                    + f"Content-Length: {len(body_bytes)}\r\n\r\n".encode()
                    + body_bytes
                )
            else:
                writer.write(b"HTTP/1.1 404 Not Found\r\nContent-Length: 0\r\n\r\n")
            await writer.drain()
        except Exception:
            pass
        finally:
            writer.close()

    async def _serve(self):
        import websockets

        self._loop = asyncio.get_running_loop()
        ip = _get_local_ip()
        ws_port = self._port + 1   # HTTP on 7474, WS on 7475

        global DASHBOARD_HTML
        DASHBOARD_HTML = DASHBOARD_HTML.replace("WSPORT", str(ws_port))
        self._dashboard_html = DASHBOARD_HTML

        http_srv = await asyncio.start_server(self._http_handler, "0.0.0.0", self._port)
        ws_srv = await websockets.serve(self._ws_handler, "0.0.0.0", ws_port)

        log.info("=" * 55)
        log.info("  Dashboard  →  http://%s:%d/", ip, self._port)
        log.info("  WebSocket  →  ws://%s:%d/ws", ip, ws_port)
        log.info("  Open dashboard URL from any browser on the network")
        log.info("=" * 55)

        async with http_srv, ws_srv:
            while not self._stop.is_set():
                await asyncio.sleep(0.5)

    def run(self):
        log.info("LiveServer starting on port %d / %d …", self._port, self._port + 1)
        asyncio.run(self._serve())
        log.info("LiveServer stopped.")

"""Self-contained HTML web UI served at ``GET /`` and ``GET /ui``.

The page itself contains no secrets and requires no token to render. All data calls
(``/api/*`` and ``/files/*``) send ``Authorization: Bearer <token>`` using the token
the user enters in the browser (stored only in ``localStorage``).
"""

UI_HTML = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>India Equity Valuation</title>
<style>
  :root {
    --bg: #0b0f17;
    --card: #121826;
    --card-2: #171f31;
    --border: #253049;
    --text: #e6ecf5;
    --muted: #8fa0bc;
    --accent: #4f8cff;
    --accent-hover: #3a77eb;
    --green: #22c55e;
    --green-bg: rgba(34, 197, 94, 0.14);
    --amber: #f59e0b;
    --amber-bg: rgba(245, 158, 11, 0.14);
    --red: #ef4444;
    --red-bg: rgba(239, 68, 68, 0.14);
    --radius: 12px;
  }
  * { box-sizing: border-box; }
  body {
    margin: 0;
    font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Inter, sans-serif;
    background: radial-gradient(circle at top right, #162238 0%, var(--bg) 45%);
    color: var(--text);
    min-height: 100vh;
    line-height: 1.5;
  }
  .wrap { max-width: 960px; margin: 0 auto; padding: 28px 20px 60px; }
  header {
    display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between;
    gap: 12px; margin-bottom: 24px;
  }
  .brand h1 { margin: 0; font-size: 24px; letter-spacing: -0.02em; }
  .brand p { margin: 4px 0 0; color: var(--muted); font-size: 13px; }
  .badge {
    display: inline-flex; align-items: center; gap: 6px;
    padding: 5px 11px; border-radius: 999px; font-size: 12px; font-weight: 600;
    border: 1px solid var(--border); background: var(--card);
    color: var(--muted);
  }
  .badge .dot { width: 8px; height: 8px; border-radius: 50%; background: var(--muted); }
  .badge.ok { color: var(--green); border-color: rgba(34,197,94,0.35); background: var(--green-bg); }
  .badge.ok .dot { background: var(--green); }
  .badge.err { color: var(--red); border-color: rgba(239,68,68,0.35); background: var(--red-bg); }
  .badge.err .dot { background: var(--red); }
  .card {
    background: var(--card);
    border: 1px solid var(--border);
    border-radius: var(--radius);
    padding: 20px;
    margin-bottom: 18px;
    box-shadow: 0 10px 30px rgba(0, 0, 0, 0.22);
  }
  .card h2 { margin: 0 0 12px; font-size: 15px; font-weight: 600; color: var(--text); }
  .row { display: flex; gap: 10px; flex-wrap: wrap; align-items: center; }
  input[type="text"], input[type="password"] {
    background: #0d1320;
    color: var(--text);
    border: 1px solid var(--border);
    border-radius: 9px;
    padding: 10px 13px;
    font-size: 14px;
    outline: none;
    transition: border-color 0.15s;
  }
  input[type="text"]:focus, input[type="password"]:focus { border-color: var(--accent); }
  .grow { flex: 1; min-width: 200px; }
  #tickerInput { text-transform: uppercase; font-weight: 600; letter-spacing: 0.04em; }
  button, .btn {
    display: inline-flex; align-items: center; justify-content: center; gap: 6px;
    border: 1px solid transparent;
    border-radius: 9px;
    padding: 10px 16px;
    font-size: 14px;
    font-weight: 600;
    cursor: pointer;
    background: var(--accent);
    color: #fff;
    text-decoration: none;
    transition: background 0.15s, opacity 0.15s;
  }
  button:hover, .btn:hover { background: var(--accent-hover); }
  button:disabled { opacity: 0.55; cursor: not-allowed; }
  button.secondary, .btn.secondary {
    background: var(--card-2);
    color: var(--text);
    border-color: var(--border);
  }
  button.secondary:hover, .btn.secondary:hover { background: #212c44; }
  button.small { padding: 7px 11px; font-size: 12px; }
  .chips { display: flex; flex-wrap: wrap; gap: 7px; margin-top: 12px; }
  .chip {
    background: var(--card-2); border: 1px solid var(--border); color: var(--muted);
    padding: 5px 11px; border-radius: 999px; font-size: 12px; font-weight: 600; cursor: pointer;
  }
  .chip:hover { color: var(--text); border-color: var(--accent); }
  label.check {
    display: inline-flex; align-items: center; gap: 7px;
    font-size: 13px; color: var(--muted); margin-top: 12px; cursor: pointer;
  }
  .hint { font-size: 12px; color: var(--muted); margin-top: 8px; }
  .error-box {
    background: var(--red-bg); border: 1px solid rgba(239,68,68,0.35);
    color: #fecaca; border-radius: 9px; padding: 11px 14px; font-size: 13px; margin-top: 12px;
  }
  .status-bar {
    display: flex; align-items: center; gap: 12px;
    background: var(--card-2); border: 1px solid var(--border);
    border-radius: 9px; padding: 13px 15px; font-size: 14px;
  }
  .spinner {
    width: 16px; height: 16px; border: 2.5px solid rgba(79,140,255,0.25);
    border-top-color: var(--accent); border-radius: 50%;
    animation: spin 0.8s linear infinite; flex-shrink: 0;
  }
  @keyframes spin { to { transform: rotate(360deg); } }
  .summary-head {
    display: flex; flex-wrap: wrap; justify-content: space-between; align-items: flex-start;
    gap: 12px; margin-bottom: 16px;
  }
  .summary-head h3 { margin: 0; font-size: 20px; }
  .summary-head .sub { color: var(--muted); font-size: 13px; margin-top: 2px; }
  .rating {
    padding: 6px 14px; border-radius: 999px; font-size: 13px; font-weight: 700;
    letter-spacing: 0.04em; text-transform: uppercase;
  }
  .rating.buy { background: var(--green-bg); color: var(--green); border: 1px solid rgba(34,197,94,0.35); }
  .rating.sell { background: var(--red-bg); color: var(--red); border: 1px solid rgba(239,68,68,0.35); }
  .rating.hold { background: var(--amber-bg); color: var(--amber); border: 1px solid rgba(245,158,11,0.35); }
  .metrics {
    display: grid; grid-template-columns: repeat(auto-fit, minmax(150px, 1fr));
    gap: 12px; margin-bottom: 16px;
  }
  .metric {
    background: var(--card-2); border: 1px solid var(--border);
    border-radius: 10px; padding: 12px 14px;
  }
  .metric .label { font-size: 11px; color: var(--muted); text-transform: uppercase; letter-spacing: 0.05em; }
  .metric .val { font-size: 18px; font-weight: 700; margin-top: 4px; }
  .downloads { display: flex; flex-wrap: wrap; gap: 10px; margin-bottom: 16px; }
  .list { display: flex; flex-direction: column; gap: 8px; }
  .item {
    display: flex; align-items: center; justify-content: space-between; gap: 10px;
    background: var(--card-2); border: 1px solid var(--border);
    border-radius: 9px; padding: 10px 14px; font-size: 13px;
  }
  .item-left { display: flex; flex-direction: column; gap: 2px; }
  .item-title { font-weight: 600; }
  .item-meta { font-size: 12px; color: var(--muted); }
  .flags { margin-top: 12px; }
  .flag {
    padding: 8px 11px; border-radius: 8px; font-size: 12.5px; margin-top: 6px;
    background: var(--amber-bg); border: 1px solid rgba(245,158,11,0.3); color: #fde68a;
  }
  .flag.high { background: var(--red-bg); border-color: rgba(239,68,68,0.35); color: #fecaca; }
  .hidden { display: none !important; }
  footer {
    text-align: center; color: var(--muted); font-size: 12px; margin-top: 28px;
  }
  code { background: var(--card-2); padding: 2px 6px; border-radius: 5px; font-size: 12px; }
</style>
</head>
<body>
<div class="wrap">
  <header>
    <div class="brand">
      <h1>India Equity Valuation</h1>
      <p>NSE/BSE automated DCF, financial model &amp; broker-style PDF research generator</p>
    </div>
    <div id="connBadge" class="badge"><span class="dot"></span><span id="connText">Token needed</span></div>
  </header>

  <section class="card">
    <h2>1. Server Access Token</h2>
    <div class="row">
      <input id="tokenInput" class="grow" type="password" placeholder="Paste EQUITY_AGENT_SERVER_TOKEN" autocomplete="off">
      <button id="toggleTokenBtn" class="secondary small" type="button">Show</button>
      <button id="saveTokenBtn" type="button">Connect</button>
    </div>
    <div class="hint">Stored locally in your browser only. Sent as <code>Authorization: Bearer &lt;token&gt;</code> to <code>/api/*</code> and <code>/files/*</code>.</div>
    <div id="tokenError" class="error-box hidden"></div>
  </section>

  <section class="card">
    <h2>2. Generate Valuation Draft</h2>
    <div class="row">
      <input id="tickerInput" class="grow" type="text" placeholder="Enter NSE symbol (e.g. TCS, MARUTI, TATATECH)" maxlength="20">
      <button id="generateBtn" type="button">Generate Report</button>
    </div>
    <div class="chips">
      <span class="chip" data-t="TCS">TCS</span>
      <span class="chip" data-t="INFY">INFY</span>
      <span class="chip" data-t="MARUTI">MARUTI</span>
      <span class="chip" data-t="HDFCBANK">HDFCBANK</span>
      <span class="chip" data-t="RELIANCE">RELIANCE</span>
      <span class="chip" data-t="TATATECH">TATATECH</span>
    </div>
    <label class="check">
      <input id="refreshCheck" type="checkbox">
      Force fresh download from Screener.in &amp; yfinance (ignore 24h cache)
    </label>
    <div id="genError" class="error-box hidden"></div>
  </section>

  <section id="jobCard" class="card hidden">
    <h2>Job Status</h2>
    <div class="status-bar">
      <div id="jobSpinner" class="spinner"></div>
      <div style="flex:1">
        <div id="jobTitle" style="font-weight:600">Queued...</div>
        <div id="jobMeta" class="item-meta"></div>
      </div>
    </div>
    <div id="jobError" class="error-box hidden"></div>
  </section>

  <section id="resultCard" class="card hidden">
    <div class="summary-head">
      <div>
        <h3 id="resCompany">—</h3>
        <div id="resSub" class="sub"></div>
      </div>
      <div id="resRating" class="rating hold">—</div>
    </div>
    <div id="resMetrics" class="metrics"></div>
    <div class="downloads" id="resDownloads"></div>
    <div id="resFlags" class="flags"></div>
  </section>

  <section class="card">
    <div class="row" style="justify-content:space-between; margin-bottom:10px;">
      <h2 style="margin:0;">Generated Reports</h2>
      <button id="refreshReportsBtn" class="secondary small" type="button">Refresh List</button>
    </div>
    <div id="reportsList" class="list">
      <div class="hint">Connect with your token to see reports in your workspace.</div>
    </div>
  </section>

  <footer>
    Educational research tool only — not investment advice. MCP endpoint available at <code>/mcp</code>.
  </footer>
</div>

<script>
const TOKEN_KEY = "equity_agent_server_token";
let pollTimer = null;

const $ = (id) => document.getElementById(id);

function getToken() {
  return (localStorage.getItem(TOKEN_KEY) || "").trim();
}

function setBadge(state, text) {
  const b = $("connBadge");
  b.className = "badge" + (state === "ok" ? " ok" : state === "err" ? " err" : "");
  $("connText").textContent = text;
}

function showError(id, msg) {
  const el = $(id);
  if (!msg) { el.classList.add("hidden"); el.textContent = ""; return; }
  el.textContent = msg;
  el.classList.remove("hidden");
}

function fmtNum(v, prefix = "", suffix = "") {
  if (v === null || v === undefined || v === "" || Number.isNaN(Number(v))) return "—";
  const n = Number(v);
  return prefix + n.toLocaleString("en-IN", { maximumFractionDigits: 2 }) + suffix;
}

function fmtPct(v) {
  if (v === null || v === undefined || v === "" || Number.isNaN(Number(v))) return "—";
  const n = Number(v);
  const sign = n > 0 ? "+" : "";
  return sign + n.toFixed(1) + "%";
}

function authHeaders(extra = {}) {
  const t = getToken();
  return Object.assign({ "Authorization": "Bearer " + t }, extra);
}

async function apiFetch(url, opts = {}) {
  const token = getToken();
  if (!token) throw new Error("Please enter and save your server access token first.");
  opts.headers = authHeaders(opts.headers || {});
  const res = await fetch(url, opts);
  const data = await res.json().catch(() => ({}));
  if (res.status === 401) {
    setBadge("err", "Invalid token");
    throw new Error("Unauthorized (401). Check your EQUITY_AGENT_SERVER_TOKEN.");
  }
  if (!res.ok || data.ok === false) {
    throw new Error(data.message || data.error || ("Request failed (" + res.status + ")"));
  }
  setBadge("ok", "Connected");
  return data;
}

async function downloadFile(ticker, key, filename) {
  try {
    const res = await fetch("/files/" + encodeURIComponent(ticker) + "/" + encodeURIComponent(key), {
      headers: authHeaders()
    });
    if (!res.ok) {
      const err = await res.json().catch(() => ({}));
      throw new Error(err.message || "Download failed (" + res.status + ")");
    }
    const blob = await res.blob();
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = filename || (ticker + "_" + key);
    document.body.appendChild(a);
    a.click();
    a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 4000);
  } catch (e) {
    showError("genError", e.message);
  }
}

async function loadReports() {
  const list = $("reportsList");
  if (!getToken()) {
    list.innerHTML = '<div class="hint">Connect with your token to see reports in your workspace.</div>';
    return;
  }
  try {
    const data = await apiFetch("/api/reports");
    showError("tokenError", "");
    const reports = data.reports || [];
    if (!reports.length) {
      list.innerHTML = '<div class="hint">No reports generated yet. Enter a ticker above and click Generate Report.</div>';
      return;
    }
    list.innerHTML = "";
    reports.forEach((r) => {
      const row = document.createElement("div");
      row.className = "item";
      const left = document.createElement("div");
      left.className = "item-left";
      const title = document.createElement("div");
      title.className = "item-title";
      title.textContent = r.symbol + (r.company_name ? " — " + r.company_name : "");
      const meta = document.createElement("div");
      meta.className = "item-meta";
      const bits = [];
      if (r.rating) bits.push(r.rating);
      if (r.target_price != null) bits.push("Target ₹" + fmtNum(r.target_price));
      if (r.updated_at) bits.push(new Date(r.updated_at).toLocaleString());
      meta.textContent = bits.join(" · ") || "Completed";
      left.append(title, meta);

      const btn = document.createElement("button");
      btn.className = "secondary small";
      btn.type = "button";
      btn.textContent = "Open";
      btn.onclick = () => loadSummary(r.symbol);

      row.append(left, btn);
      list.appendChild(row);
    });
  } catch (e) {
    showError("tokenError", e.message);
  }
}

function renderSummary(data) {
  const s = data.summary || {};
  const files = data.files || [];
  const sym = data.ticker || s.symbol || "—";

  $("resultCard").classList.remove("hidden");
  $("resCompany").textContent = (s.company_name || s.company || sym) + " (" + sym + ")";
  const subBits = [];
  if (s.sector) subBits.push(s.sector);
  if (s.price_date || s.as_of_date) subBits.push("As of " + (s.price_date || s.as_of_date));
  if (s.mode) subBits.push(s.mode);
  if (s.is_draft === true || s.status === "draft") subBits.push("Draft (no narrative)");
  $("resSub").textContent = subBits.join(" · ");

  const rating = String(s.rating || s.recommendation || "DRAFT").toUpperCase();
  const rEl = $("resRating");
  rEl.textContent = rating;
  rEl.className = "rating " + (
    rating.includes("BUY") || rating.includes("ADD") || rating.includes("OUTPERFORM") ? "buy" :
    rating.includes("SELL") || rating.includes("REDUCE") ? "sell" : "hold"
  );

  const metricsEl = $("resMetrics");
  metricsEl.innerHTML = "";
  const cards = [
    ["Current Price", fmtNum(s.current_price ?? s.cmp ?? s.price, "₹")],
    ["Target Price", fmtNum(s.target_price ?? s.fair_value, "₹")],
    ["Upside / Downside", fmtPct(s.upside_pct ?? s.upside)],
    ["Market Cap (Cr)", fmtNum(s.market_cap_cr, "₹")],
    ["Bear Case", fmtNum(s.bear_target ?? s.cases?.bear?.target, "₹")],
    ["Bull Case", fmtNum(s.bull_target ?? s.cases?.bull?.target, "₹")],
  ];
  cards.forEach(([label, val]) => {
    const d = document.createElement("div");
    d.className = "metric";
    d.innerHTML = '<div class="label">' + label + '</div><div class="val">' + val + '</div>';
    metricsEl.appendChild(d);
  });

  const dl = $("resDownloads");
  dl.innerHTML = "";
  const labelMap = {
    pdf: "Download PDF Report",
    excel: "Download Excel Model",
    summary: "Summary JSON",
    research_pack: "Research Pack JSON",
    analyst_inputs_draft: "Analyst Inputs Draft"
  };
  files.forEach((f) => {
    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = (f.key === "pdf" || f.key === "excel") ? "btn" : "btn secondary";
    const sizeKB = f.size_bytes ? " (" + Math.round(f.size_bytes / 1024) + " KB)" : "";
    btn.textContent = (labelMap[f.key] || f.key) + sizeKB;
    btn.onclick = () => downloadFile(sym, f.key, f.filename);
    dl.appendChild(btn);
  });

  const flagsEl = $("resFlags");
  flagsEl.innerHTML = "";
  const flags = [...(s.flags || []), ...(s.warnings || [])].slice(0, 8);
  if (flags.length) {
    const h = document.createElement("div");
    h.className = "hint";
    h.style.fontWeight = "600";
    h.textContent = "Model Flags & Warnings";
    flagsEl.appendChild(h);
    flags.forEach((fl) => {
      const div = document.createElement("div");
      const text = typeof fl === "string" ? fl : (fl.message || fl.title || fl.code || JSON.stringify(fl));
      const sev = typeof fl === "object" && String(fl.severity || "").toLowerCase() === "high";
      div.className = "flag" + (sev ? " high" : "");
      div.textContent = text;
      flagsEl.appendChild(div);
    });
  }
}

async function loadSummary(ticker) {
  showError("genError", "");
  try {
    const data = await apiFetch("/api/summary/" + encodeURIComponent(ticker));
    renderSummary(data);
    $("resultCard").scrollIntoView({ behavior: "smooth", block: "nearest" });
  } catch (e) {
    showError("genError", e.message);
  }
}

function stopPoll() {
  if (pollTimer) { clearTimeout(pollTimer); pollTimer = null; }
}

async function pollJob(jobId, ticker, startedAt) {
  try {
    const res = await apiFetch("/api/status/" + encodeURIComponent(jobId));
    const st = res.job || res;
    const status = st.status || "unknown";
    const elapsed = Math.round((Date.now() - startedAt) / 1000);
    $("jobMeta").textContent = "Ticker: " + ticker + " · Job: " + jobId + " · " + elapsed + "s elapsed";

    if (status === "done") {
      stopPoll();
      $("jobSpinner").classList.add("hidden");
      $("jobTitle").textContent = "Completed — " + ticker + " report is ready";
      $("generateBtn").disabled = false;
      await loadSummary(ticker);
      await loadReports();
      return;
    }
    if (status === "failed" || status === "error") {
      stopPoll();
      $("jobSpinner").classList.add("hidden");
      $("jobTitle").textContent = "Failed (" + (st.exit_code != null ? "exit code " + st.exit_code : "error") + ")";
      showError("jobError", st.error || st.message || "Draft run failed. Check server logs for details.");
      $("generateBtn").disabled = false;
      return;
    }
    $("jobTitle").textContent = (status === "running" ? "Generating model & PDF..." : "Queued...") + " (" + ticker + ")";
    pollTimer = setTimeout(() => pollJob(jobId, ticker, startedAt), 3000);
  } catch (e) {
    stopPoll();
    $("jobSpinner").classList.add("hidden");
    $("jobTitle").textContent = "Status check failed";
    showError("jobError", e.message);
    $("generateBtn").disabled = false;
  }
}

async function startDraft() {
  stopPoll();
  showError("genError", "");
  showError("jobError", "");
  const ticker = $("tickerInput").value.trim().toUpperCase();
  if (!ticker) {
    showError("genError", "Please enter an NSE ticker symbol (e.g. TCS).");
    return;
  }
  const refresh = $("refreshCheck").checked;
  $("generateBtn").disabled = true;
  $("jobCard").classList.remove("hidden");
  $("jobSpinner").classList.remove("hidden");
  $("jobTitle").textContent = "Starting job for " + ticker + "...";
  $("jobMeta").textContent = "";

  try {
    const res = await apiFetch("/api/draft", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ ticker, refresh })
    });
    const job = res.job || res;
    const jobId = job.job_id || job.id;
    const status = job.status;
    if (status === "done") {
      $("jobSpinner").classList.add("hidden");
      $("jobTitle").textContent = "Using recent cached report for " + ticker;
      $("generateBtn").disabled = false;
      await loadSummary(ticker);
      await loadReports();
      return;
    }
    if (!jobId) {
      throw new Error("Server did not return a job ID.");
    }
    pollJob(jobId, ticker, Date.now());
  } catch (e) {
    $("jobSpinner").classList.add("hidden");
    $("jobTitle").textContent = "Could not start job";
    showError("jobError", e.message);
    $("generateBtn").disabled = false;
  }
}

$("toggleTokenBtn").onclick = () => {
  const inp = $("tokenInput");
  const show = inp.type === "password";
  inp.type = show ? "text" : "password";
  $("toggleTokenBtn").textContent = show ? "Hide" : "Show";
};

$("saveTokenBtn").onclick = () => {
  const val = $("tokenInput").value.trim();
  if (!val) {
    localStorage.removeItem(TOKEN_KEY);
    setBadge("", "Token needed");
    showError("tokenError", "Please paste your EQUITY_AGENT_SERVER_TOKEN.");
    return;
  }
  localStorage.setItem(TOKEN_KEY, val);
  showError("tokenError", "");
  loadReports();
};

$("generateBtn").onclick = startDraft;
$("tickerInput").addEventListener("keydown", (e) => {
  if (e.key === "Enter") startDraft();
});
$("refreshReportsBtn").onclick = loadReports;

document.querySelectorAll(".chip").forEach((c) => {
  c.onclick = () => { $("tickerInput").value = c.dataset.t; };
});

const saved = getToken();
if (saved) {
  $("tokenInput").value = saved;
  loadReports();
}
</script>
</body>
</html>
"""

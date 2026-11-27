"use strict";

const api = {
  async get(path) {
    const r = await fetch(path, { headers: { Accept: "application/json" } });
    return handle(r);
  },
  async send(path, method, body) {
    const r = await fetch(path, {
      method,
      headers: { "Content-Type": "application/json", Accept: "application/json" },
      body: body === undefined ? undefined : JSON.stringify(body),
    });
    return handle(r);
  },
  async del(path) {
    const r = await fetch(path, { method: "DELETE", headers: { Accept: "application/json" } });
    return handle(r);
  },
};

async function handle(r) {
  let data = null;
  try { data = await r.json(); } catch (e) { data = null; }
  if (!r.ok) {
    const msg = (data && (data.error || data.message)) || `HTTP ${r.status}`;
    throw new Error(msg);
  }
  return data;
}

const $ = (sel, root = document) => root.querySelector(sel);
const $$ = (sel, root = document) => Array.from(root.querySelectorAll(sel));

function esc(s) {
  return String(s == null ? "" : s)
    .replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;").replace(/'/g, "&#39;");
}

function humanSpeed(bps) {
  const v = Number(bps) || 0;
  if (v < 1024) return `${v} ${t("unit.speed.bps")}`;
  const units = ["unit.speed.kib", "unit.speed.mib", "unit.speed.gib"];
  let n = v;
  for (const u of units) { n /= 1024; if (n < 1024) return `${n.toFixed(1)} ${t(u)}`; }
  return `${n.toFixed(1)} ${t("unit.speed.pib")}`;
}

function humanDuration(sec) {
  const v = Math.max(0, Math.round(Number(sec) || 0));
  if (v < 60) return `${v} ${t("unit.dur.sec")}`;
  const m = Math.floor(v / 60);
  if (m < 60) return `${m} ${t("unit.dur.min")}`;
  const h = Math.floor(m / 60);
  const rm = m % 60;
  return rm ? `${h} ${t("unit.dur.hour")} ${rm} ${t("unit.dur.min")}` : `${h} ${t("unit.dur.hour")}`;
}

function statusBadge(status) {
  const map = {
    added: "success",
    matched: "info",
    no_match: "secondary",
    error: "danger",
    skipped: "warning",
  };
  const cls = map[status] || "light";
  const label = map[status] ? t("status." + status) : (status || "?");
  return `<span class="badge text-bg-${cls}">${esc(label)}</span>`;
}

function stateBadge(state, human, extra) {
  if (!state) return `<span class="text-body-secondary">—</span>`;
  const seeding = ["uploading", "stalledUP", "forcedUP", "queuedUP", "checkingUP", "pausedUP", "stoppedUP"];
  const cls = state === "error" || state === "missingFiles" ? "danger"
    : seeding.includes(state) ? "success" : "warning";
  return `<span class="badge text-bg-${cls}">${esc(stateLabel(state, human))}</span>${extra ? ` <span class="small text-body-secondary">${esc(extra)}</span>` : ""}`;
}

/* ---------------- Router (hash) ---------------- */
const SETTINGS_SECTIONS = ["download_client", "prowlarr", "rules", "matching", "runtime", "state", "web"];
const TAB_ROUTES = { pairs: "pairs", search: "search", logs: "logs", settings: "settings" };
let activeSettingsSection = "download_client";
let settingsLoaded = false;

function parseRoute() {
  const hash = (location.hash || "").replace(/^#\/?/, "");
  const qmark = hash.indexOf("?");
  const path = (qmark >= 0 ? hash.slice(0, qmark) : hash).replace(/\/+$/, "");
  const params = new URLSearchParams(qmark >= 0 ? hash.slice(qmark + 1) : "");
  const parts = path.split("/").filter(Boolean);
  if (!parts.length) return { tab: "dashboard", section: null, q: null, rule: null };
  if (parts[0] === "settings") {
    return { tab: "settings", section: SETTINGS_SECTIONS.includes(parts[1]) ? parts[1] : "download_client", q: null, rule: null };
  }
  const tab = TAB_ROUTES[parts[0]];
  return tab
    ? { tab, section: null, q: params.get("q"), rule: params.get("rule") }
    : { tab: "dashboard", section: null, q: null, rule: null };
}

function showSettingsPage(section) {
  activeSettingsSection = SETTINGS_SECTIONS.includes(section) ? section : "download_client";
  $$(".settings-page").forEach((p) => { p.hidden = p.dataset.section !== activeSettingsSection; });
  $$("#settings-nav .nav-link").forEach((a) => a.classList.toggle("active", a.dataset.section === activeSettingsSection));
}

function renderRoute() {
  const route = parseRoute();
  $$("#main-tabs .nav-link").forEach((b) => b.classList.toggle("active", b.dataset.tab === route.tab));
  $$(".tab-content > .tab-pane").forEach((p) => p.classList.remove("show", "active"));
  const pane = $(`#tab-${route.tab}`);
  if (pane) pane.classList.add("show", "active");

  if (route.tab === "dashboard") loadSummary({ client: true });
  if (route.tab === "pairs") loadPairs();
  if (route.tab === "logs") loadLogs();
  if (route.tab === "search") enterSearchRoute(route.q, route.rule);
  if (route.tab === "settings") {
    showSettingsPage(route.section);
    if (!settingsLoaded) loadSettings();
  } else {
    settingsLoaded = false;
  }
  if (route.tab === "dashboard" || route.tab === "pairs") startLive();
  else stopLive();
}

function navigate(hash) {
  if (location.hash === hash) renderRoute();
  else location.hash = hash;
}

function initTabs() {
  $$("#main-tabs .nav-link").forEach((btn) => {
    btn.addEventListener("click", () => navigate(btn.dataset.route || "#/"));
  });
  window.addEventListener("hashchange", renderRoute);
}

/* ---------------- Dashboard ---------------- */
const liveState = { total: null, ts: null };

async function loadSummary(opts) {
  try {
    const withClient = !!(opts && opts.client);
    const d = await api.get("/api/summary" + (withClient ? "?client=1" : ""));
    renderSummary(d);
  } catch (e) {
    $("#summary-cards").innerHTML = `<div class="col-12"><div class="alert alert-danger mb-0">${esc(e.message)}</div></div>`;
  }
}

function renderSummary(d) {
  const c = d.counts || {};
  liveState.total = c.total || 0;
  liveState.ts = d.last_ts || "";
  const cards = [
    ["dash.card.total", c.total || 0, "secondary", "collection", "dash.card.totalTitle"],
    ["dash.card.added", c.added || 0, "success", "check-circle", null],
    ["dash.card.matched", c.matched || 0, "info", "clipboard-check", null],
    ["dash.card.no_match", c.no_match || 0, "secondary", "search", null],
    ["dash.card.error", c.error || 0, "danger", "exclamation-triangle", null],
  ];
  $("#summary-cards").innerHTML = cards.map(([label, val, cls, icon, title]) => `
    <div class="col-6 col-lg">
      <div class="card summary-card h-100"${title ? ` title="${esc(t(title))}"` : ""}>
        <div class="card-body d-flex align-items-center gap-3">
          <i class="bi bi-${icon} fs-3 text-${cls}"></i>
          <div>
            <div class="display-6 lh-1">${esc(val)}</div>
            <div class="small text-body-secondary">${esc(t(label))}</div>
          </div>
        </div>
      </div>
    </div>`).join("");

  const info = [
    [t("dash.info.version"), d.version],
    [t("dash.info.config"), d.config_path],
    [t("dash.info.db"), d.db_path],
    [t("dash.info.log"), d.log_file || "—"],
    [t("dash.info.lastUpdate"), d.last_ts ? d.last_ts.replace("T", " ") : "—"],
    [t("dash.info.mode"), d.dry_run ? t("dash.mode.dry") : t("dash.mode.real")],
  ];
  if (d.client_torrents !== null && d.client_torrents !== undefined) {
    info.splice(4, 0, [t("dash.info.client"), d.client_torrents]);
  }
  $("#info-list").innerHTML = info.map(([k, v]) => `<li class="list-group-item d-flex justify-content-between"><span class="text-body-secondary">${esc(k)}</span><span class="mono text-end">${esc(v)}</span></li>`).join("");

  updateRunUi({ running: d.running });
  renderAutoSync(d.auto_sync);
  renderConfigWarnings(d.config_warnings || []);
  setRules(d.rules || []);
  renderRuleSummary(d.rules || []);
}

/* Живе оновлення: лічильники дашборду та список «Зв'язки» не залишаються
   застарілими, коли додається новий торент (ручний крос-сід або прогін). */
let liveTimer = null;

function startLive() {
  if (liveTimer) return;
  liveTimer = setInterval(tickLive, 5000);
}
function stopLive() {
  if (liveTimer) { clearInterval(liveTimer); liveTimer = null; }
}

async function tickLive() {
  const tab = parseRoute().tab;
  if (tab !== "dashboard" && tab !== "pairs") return;
  try {
    if (tab === "dashboard") {
      await loadSummary({ client: true });
      return;
    }
    const d = await api.get("/api/summary");
    const total = (d.counts && d.counts.total) || 0;
    const ts = d.last_ts || "";
    const changed = liveState.total !== null && (total !== liveState.total || ts !== liveState.ts);
    liveState.total = total;
    liveState.ts = ts;
    if (changed) await loadPairs();
  } catch (e) { /* ignore */ }
}

let runTimer = null;
let lastRunRunning = false;

function renderConfigWarnings(warnings) {
  const box = $("#config-warnings");
  const list = $("#config-warnings-list");
  if (!box || !list) return;
  if (!warnings.length) { box.hidden = true; return; }
  list.innerHTML = warnings.map((w) => `<li>${esc(w)}</li>`).join("");
  box.hidden = false;
}

function renderRuleSummary(rules) {
  const card = $("#summary-rules-card");
  const body = $("#summary-rules-body");
  if (!card || !body) return;
  if (!rules.length) { card.hidden = true; return; }
  card.hidden = false;
  body.innerHTML = rules.map((r) => {
    const src = r.source_tracker_host
      ? `<span class="mono">${esc(r.source_tracker_host)}</span>`
      : (r.source_category ? t("dash.rules.category", { value: esc(r.source_category) }) : "—");
    const tgt = (r.target_indexer_ids || []).join(", ") || "—";
    const off = r.enabled ? "" : ` <span class="badge text-bg-secondary">${esc(t("dash.rules.disabled"))}</span>`;
    return `<tr>
      <td>${esc(r.name || r.id)}${off}</td>
      <td>${src}</td>
      <td class="mono">${esc(tgt)}</td>
      <td class="text-end text-success">${r.added || 0}</td>
      <td class="text-end text-body-secondary">${r.no_match || 0}</td>
      <td class="text-end text-danger">${r.error || 0}</td>
      <td class="text-end">${r.total || 0}</td>
    </tr>`;
  }).join("");
}

function updateRunUi(status) {
  const running = !!status.running;
  $("#btn-run").disabled = running;
  $("#btn-stop").disabled = !running;
  $("#run-indicator").style.display = running ? "inline-block" : "none";
  if (running) startRunPolling(); else stopRunPolling();
}

function renderAutoSync(auto) {
  const sw = $("#run-auto");
  if (!sw) return;
  const enabled = !!(auto && auto.enabled);
  sw.checked = enabled;
  const info = $("#run-auto-info");
  if (!info) return;
  const err = auto && auto.error ? ` <span class="text-danger">${esc(auto.error)}</span>` : "";
  if (!enabled) {
    info.innerHTML = `<i class="bi bi-arrow-repeat text-body-secondary"></i> ${esc(t("dash.autoOff"))}${err}`;
    return;
  }
  let text = t("dash.autoOn");
  const hours = auto.interval_hours != null ? auto.interval_hours : (auto.interval_sec ? auto.interval_sec / 3600 : null);
  if (hours) text += t("dash.autoEvery", { hours });
  if (auto.seconds_to_next != null) {
    text += auto.seconds_to_next <= 0
      ? t("dash.autoSoon")
      : t("dash.autoNext", { t: humanDuration(auto.seconds_to_next) });
  }
  info.innerHTML = `<i class="bi bi-arrow-repeat text-success"></i> ${esc(text)}${err}`;
}

function startRunPolling() {
  if (runTimer) return;
  runTimer = setInterval(pollRun, 2000);
  pollRun();
}
function stopRunPolling() {
  if (runTimer) { clearInterval(runTimer); runTimer = null; }
}

async function pollRun() {
  try {
    const s = await api.get("/api/run/status");
    const total = s.total || 0;
    const idx = s.index || 0;
    const pct = total ? Math.round((idx / total) * 100) : (s.running ? 0 : 100);
    $("#run-progress").style.width = pct + "%";
    $("#run-progress").textContent = pct + "%";
    $("#run-current").textContent = s.current ? `[${idx}/${total}] ${s.current}` : (s.running ? "…" : t("dash.waiting"));
    $("#run-eta").textContent = s.eta ? t("dash.eta", { t: s.eta }) : "";
    const st = s.stats || {};
    $("#run-stats").textContent = t("dash.stats", {
      added: st.added || 0, matched: st.matched || 0, no_match: st.no_match || 0,
      error: st.error || 0, skipped: st.skipped || 0,
    });
    renderLogLines($("#run-logs"), s.recent_logs || [], false, true);
    updateRunUi(s);
    renderAutoSync(s.auto_sync);
    if (s.error) $("#run-eta").innerHTML = `<span class="text-danger">${esc(s.error)}</span>`;
    const running = !!s.running;
    if (lastRunRunning && !running) tickLive();
    lastRunRunning = running;
  } catch (e) { /* ignore */ }
}

$("#btn-run").addEventListener("click", async () => {
  const dry = $("#run-dry-run").checked;
  try {
    await api.send("/api/run", "POST", { dry_run: dry });
    startRunPolling();
  } catch (e) { alert(e.message); }
});
$("#btn-stop").addEventListener("click", async () => {
  try { await api.send("/api/run/stop", "POST", {}); } catch (e) { alert(e.message); }
});
$("#run-auto").addEventListener("change", async () => {
  const enabled = $("#run-auto").checked;
  try {
    await api.send("/api/config", "PUT", { runtime: { auto_sync: enabled } });
  } catch (e) {
    alert(e.message);
  }
  await loadSummary({ client: true });
});

/* ---------------- Pairs ---------------- */
const pairsState = { page: 1, pageSize: 50, total: 0 };

async function loadPairs() {
  const params = new URLSearchParams({
    page: pairsState.page, page_size: pairsState.pageSize,
    status: $("#pairs-status").value, q: $("#pairs-search").value,
    rule_id: $("#pairs-rule").value,
  });
  try {
    const d = await api.get("/api/pairs?" + params.toString());
    pairsState.total = d.total;
    const rows = d.items || [];
    if (!rows.length) {
      $("#pairs-body").innerHTML = `<tr><td colspan="7" class="text-center text-body-secondary py-4">${esc(t("pairs.empty"))}</td></tr>`;
    } else {
      $("#pairs-body").innerHTML = rows.map(rowHtml).join("");
    }
    const pages = Math.max(1, Math.ceil(d.total / pairsState.pageSize));
    $("#pairs-page").textContent = t("pairs.page", { page: d.page, pages });
    $("#pairs-count").textContent = t("pairs.count", { n: d.total });
    $("#pairs-prev").disabled = d.page <= 1;
    $("#pairs-next").disabled = d.page >= pages;
    $$("#pairs-body .btn-del").forEach((b) => b.addEventListener("click", () => deletePair(b.dataset.hash, b.dataset.rule)));
    $$("#pairs-body .btn-find").forEach((b) => b.addEventListener("click", () => startSearch(b.dataset.name, b.dataset.rule)));
  } catch (e) {
    $("#pairs-body").innerHTML = `<tr><td colspan="7" class="text-center text-danger py-4">${esc(e.message)}</td></tr>`;
  }
}

function rowHtml(r) {
  const targetState = r.target_hash
    ? stateBadge(r.target_state, r.target_state_human,
        r.target_upspeed ? humanSpeed(r.target_upspeed) : "")
    : `<span class="text-body-secondary">—</span>`;
  const src = `<div class="text-truncate" style="max-width: 380px" title="${esc(r.source_name)}">${esc(r.source_name)}</div>
    <div class="hash-badge text-body-secondary">${esc(r.source_hash)}</div>`;
  const tgt = r.target_hash
    ? `<div class="text-truncate" style="max-width: 380px" title="${esc(r.target_name)}">${esc(r.target_name)}</div>
       <div class="hash-badge text-body-secondary">${esc(r.target_hash)}</div>`
    : `<span class="text-body-secondary">${esc(r.detail || "—")}</span>`;
  const canSearch = r.status === "no_match" || r.status === "error";
  const findBtn = canSearch
    ? `<button class="btn btn-sm btn-outline-primary btn-find me-1" data-name="${esc(r.source_name)}" data-rule="${esc(r.rule_id || "")}" title="${esc(t("pairs.findTitle"))}"><i class="bi bi-search"></i></button>`
    : "";
  return `<tr>
    <td>${statusBadge(r.status)}</td>
    <td><span class="small">${esc(r.rule_name || "—")}</span></td>
    <td>${src}</td>
    <td class="text-center"><i class="bi bi-arrow-right text-body-secondary"></i></td>
    <td>${tgt}</td>
    <td>${targetState}</td>
    <td class="text-end text-nowrap">
      ${findBtn}
      <button class="btn btn-sm btn-outline-secondary btn-del" data-hash="${esc(r.source_hash)}" data-rule="${esc(r.rule_id || "")}" title="${esc(t("pairs.deleteTitle"))}"><i class="bi bi-trash"></i></button>
    </td>
  </tr>`;
}

async function deletePair(hash, ruleId) {
  if (!confirm(t("pairs.deleteConfirm"))) return;
  const qs = ruleId ? "?rule_id=" + encodeURIComponent(ruleId) : "";
  try { await api.del("/api/pairs/" + encodeURIComponent(hash) + qs); loadPairs(); }
  catch (e) { alert(e.message); }
}

async function resetNoMatch() {
  const ruleId = $("#pairs-rule").value || "";
  if (!confirm(t("pairs.resetConfirm"))) return;
  try {
    const d = await api.send("/api/pairs/reset", "POST", { status: "no_match", rule_id: ruleId || null });
    loadPairs();
    loadSummary();
  } catch (e) { alert(e.message); }
}

$("#pairs-refresh").addEventListener("click", loadPairs);
$("#pairs-reset").addEventListener("click", resetNoMatch);
$("#pairs-status").addEventListener("change", () => { pairsState.page = 1; loadPairs(); });
$("#pairs-rule").addEventListener("change", () => { pairsState.page = 1; loadPairs(); });
let pairsSearchTimer = null;
$("#pairs-search").addEventListener("input", () => {
  clearTimeout(pairsSearchTimer);
  pairsSearchTimer = setTimeout(() => { pairsState.page = 1; loadPairs(); }, 300);
});
$("#pairs-prev").addEventListener("click", () => { if (pairsState.page > 1) { pairsState.page--; loadPairs(); } });
$("#pairs-next").addEventListener("click", () => {
  const pages = Math.max(1, Math.ceil(pairsState.total / pairsState.pageSize));
  if (pairsState.page < pages) { pairsState.page++; loadPairs(); }
});

/* ---------------- Search ---------------- */
let currentRelease = null;
let rulesById = {};

function setRules(rules) {
  rulesById = {};
  (rules || []).forEach((r) => { if (r && r.id) rulesById[r.id] = r; });
  populateRuleFilter({ rules: rules || [] });
}

function startSearch(name, ruleId) {
  let hash = "#/search?q=" + encodeURIComponent(name || "");
  if (ruleId) hash += "&rule=" + encodeURIComponent(ruleId);
  navigate(hash);
}

function applyRuleIndexers(ruleId) {
  if (!ruleId) return;
  const rule = rulesById[ruleId];
  if (!rule) return;
  const sel = $("#search-indexers");
  const ids = new Set((rule.target_indexer_ids || []).map((x) => String(x)));
  if (sel && ids.size) [...sel.options].forEach((o) => { o.selected = ids.has(o.value); });
  const csel = $("#search-categories");
  const cats = new Set((rule.target_categories || []).map((x) => String(x)));
  if (csel && cats.size) [...csel.options].forEach((o) => { o.selected = cats.has(o.value); });
}

async function enterSearchRoute(q, ruleId) {
  await loadIndexers();
  applyRuleIndexers(ruleId);
  if (!q) return;
  const box = $("#search-q");
  box.value = q;
  $("#search-use-normalized").checked = true;
  box.focus();
  doSearch(true);
}

async function loadIndexers() {
  const sel = $("#search-indexers");
  if (sel.dataset.loaded) return;
  try {
    const items = await ensureIndexers();
    sel.innerHTML = items.map((i) =>
      `<option value="${i.id}">${esc(i.name)}${i.enable === false ? esc(t("search.disabled")) : ""}</option>`).join("");
    sel.dataset.loaded = "1";
  } catch (e) {
    sel.innerHTML = `<option disabled>${esc(e.message)}</option>`;
  }
}

async function doSearch(normalize) {
  const q = $("#search-q").value.trim();
  if (!q) return;
  const indexers = Array.from($("#search-indexers").selectedOptions).map((o) => o.value);
  const categories = Array.from($("#search-categories").selectedOptions).map((o) => o.value);
  const params = new URLSearchParams({ q, normalize: normalize ? "1" : "0" });
  if (indexers.length) params.set("indexers", indexers.join(","));
  if (categories.length) params.set("categories", categories.join(","));
  $("#search-body").innerHTML = `<tr><td colspan="6" class="text-center py-4"><span class="spinner-border spinner-border-sm"></span> ${esc(t("search.searching"))}</td></tr>`;
  try {
    const d = await api.get("/api/search?" + params.toString());
    $("#search-meta").textContent = t("search.meta", { query: d.query, count: d.count }) + (d.suggested_query !== d.query ? t("search.metaNormalized", { q: d.suggested_query }) : "");
    const rows = d.results || [];
    if (!rows.length) {
      $("#search-body").innerHTML = `<tr><td colspan="6" class="text-center text-body-secondary py-4">${esc(t("search.none"))}</td></tr>`;
    } else {
      $("#search-body").innerHTML = rows.map(releaseRow).join("");
      $$("#search-body .btn-cs").forEach((b) => b.addEventListener("click", () => openCrossSeed(Number(b.dataset.idx))));
    }
    currentReleaseList = rows;
  } catch (e) {
    $("#search-meta").textContent = "";
    $("#search-body").innerHTML = `<tr><td colspan="6" class="text-center text-danger py-4">${esc(e.message)}</td></tr>`;
  }
}

let currentReleaseList = [];

function releaseRow(r, i) {
  const date = r.publishDate ? String(r.publishDate).slice(0, 10) : "—";
  const seeds = r.seeders != null ? r.seeders : "?";
  const seedCls = (r.seeders || 0) > 0 ? "text-success" : "text-body-secondary";
  return `<tr>
    <td><div class="text-truncate" style="max-width: 560px" title="${esc(r.title)}">${esc(r.title)}</div></td>
    <td>${esc(r.size_human)}</td>
    <td>${esc(r.indexer || r.indexerId || "?")}</td>
    <td class="${seedCls}">${esc(seeds)}</td>
    <td class="small">${esc(date)}</td>
    <td class="text-end"><button class="btn btn-sm btn-outline-primary btn-cs" data-idx="${i}"><i class="bi bi-link-45deg"></i></button></td>
  </tr>`;
}

$("#search-go").addEventListener("click", () => doSearch($("#search-use-normalized").checked));
$("#search-normalize").addEventListener("click", () => doSearch(true));
$("#search-q").addEventListener("keydown", (e) => { if (e.key === "Enter") doSearch($("#search-use-normalized").checked); });

/* ---------------- Cross-seed modal ---------------- */
const csModal = new bootstrap.Modal($("#cs-modal"));

function openCrossSeed(index) {
  currentRelease = currentReleaseList[index];
  if (!currentRelease) return;
  $("#cs-release").textContent = currentRelease.title;
  $("#cs-result").innerHTML = "";
  $("#cs-source-hash").value = "";
  $("#cs-source-list").innerHTML = "";
  $("#cs-source-search").value = "";
  loadLocalSources("");
  csModal.show();
}

async function loadLocalSources(q) {
  try {
    const d = await api.get("/api/search/local?q=" + encodeURIComponent(q));
    $("#cs-source-list").innerHTML = (d.items || []).map((t2) =>
      `<option value="${esc(t2.hash)}">${esc(t2.name)} — ${esc(stateLabel(t2.state, t2.state_human))} (${esc(t2.size_human)})${t2.complete ? "" : " ⚠"}</option>`
    ).join("") || `<option disabled>${esc(t("cs.none"))}</option>`;
  } catch (e) {
    $("#cs-source-list").innerHTML = `<option disabled>${esc(e.message)}</option>`;
  }
}

let csSearchTimer = null;
$("#cs-source-search").addEventListener("input", () => {
  clearTimeout(csSearchTimer);
  csSearchTimer = setTimeout(() => loadLocalSources($("#cs-source-search").value), 300);
});

$("#cs-go").addEventListener("click", async () => {
  const selected = $("#cs-source-list").selectedOptions[0];
  const sourceHash = $("#cs-source-hash").value.trim() || (selected ? selected.value : "");
  if (!sourceHash) { alert(t("cs.pickSource")); return; }
  const dry = $("#cs-dry-run").checked;
  $("#cs-result").innerHTML = `<span class="spinner-border spinner-border-sm"></span> ${esc(t("cs.running"))}`;
  try {
    const d = await api.send("/api/crossseed", "POST", { source_hash: sourceHash, release: currentRelease, dry_run: dry });
    pollJob(d.job_id);
  } catch (e) {
    $("#cs-result").innerHTML = `<div class="alert alert-danger mb-0">${esc(e.message)}</div>`;
  }
});

async function pollJob(jobId) {
  try {
    const j = await api.get("/api/jobs/" + jobId);
    if (j.status === "running") {
      $("#cs-result").innerHTML = `<span class="spinner-border spinner-border-sm"></span> ${esc(t("cs.runningLong"))}`;
      setTimeout(() => pollJob(jobId), 2000);
      return;
    }
    if (j.status === "error") {
      $("#cs-result").innerHTML = `<div class="alert alert-danger mb-0">${esc(t("cs.error"))} ${esc(j.error)}</div>`;
      return;
    }
    const res = j.result || {};
    const status = res.status || res[0];
    const detail = res.detail || res[1] || "";
    const cls = status === "added" ? "success" : status === "matched" ? "info" : status === "error" ? "danger" : "secondary";
    const statusText = ["added", "matched", "error"].includes(status) ? t("status." + status) : status;
    $("#cs-result").innerHTML = `<div class="alert alert-${cls} mb-0">${esc(t("cs.result"))} <b>${esc(statusText)}</b> — ${esc(detail)}</div>`;
    tickLive();
  } catch (e) {
    $("#cs-result").innerHTML = `<div class="alert alert-danger mb-0">${esc(e.message)}</div>`;
  }
}

/* ---------------- Logs ---------------- */
let logsTimer = null;
let logsAuto = true;

function renderLogLines(el, items, withScroll = true, keepScroll = false) {
  const atBottom = el.scrollHeight - el.scrollTop - el.clientHeight < 30;
  el.innerHTML = items.map((e) => {
    if (typeof e === "string") return `<span class="lv-INFO">${esc(e)}</span>`;
    return `<span class="lv-${esc(e.level)}">${esc((e.ts || "") + " " + (e.level || "") + " " + (e.message || ""))}</span>`;
  }).join("\n");
  if (withScroll && (atBottom || keepScroll)) el.scrollTop = el.scrollHeight;
}

async function loadLogs() {
  const params = new URLSearchParams({ lines: 500 });
  const level = $("#logs-level").value; if (level) params.set("level", level);
  const q = $("#logs-search").value; if (q) params.set("q", q);
  try {
    const d = await api.get("/api/logs?" + params.toString());
    renderLogLines($("#logs-view"), d.items || []);
  } catch (e) { /* ignore */ }
}

$("#logs-refresh").addEventListener("click", loadLogs);
$("#logs-level").addEventListener("change", loadLogs);
let logsSearchTimer = null;
$("#logs-search").addEventListener("input", () => {
  clearTimeout(logsSearchTimer);
  logsSearchTimer = setTimeout(loadLogs, 300);
});
$("#logs-autorefresh").addEventListener("click", () => {
  logsAuto = !logsAuto;
  const btn = $("#logs-autorefresh");
  btn.className = "btn btn-sm " + (logsAuto ? "btn-outline-success" : "btn-outline-secondary");
  btn.innerHTML = logsAuto
    ? `<i class="bi bi-pause-fill"></i> <span data-i18n="logs.auto">${esc(t("logs.auto"))}</span>`
    : `<i class="bi bi-play-fill"></i> <span data-i18n="logs.auto">${esc(t("logs.auto"))}</span>`;
  if (logsAuto) { loadLogs(); logsTimer = setInterval(loadLogs, 3000); }
  else { clearInterval(logsTimer); logsTimer = null; }
});

/* ---------------- Settings ---------------- */
const settingsSchema = {
  prowlarr: [
    { key: "url", label: "field.url", type: "text", col: 6 },
    { key: "api_key", label: "field.apiKey", type: "password", col: 6 },
    { key: "search_limit", label: "field.searchLimit", type: "int", col: 4 },
    { key: "request_delay", label: "field.requestDelay", type: "float", col: 4 },
    { key: "search_retries", label: "field.searchRetries", type: "int", col: 4 },
  ],
  matching: [
    { key: "compare_sizes", label: "field.compareSizes", type: "bool", col: 6 },
    { key: "ignore_root_folder", label: "field.ignoreRootFolder", type: "bool", col: 6 },
    { key: "size_tolerance_bytes", label: "field.sizeTolerance", type: "int", col: 6 },
    { key: "size_probe_tolerance_bytes", label: "field.sizeProbeTolerance", type: "int", col: 6 },
  ],
  runtime: [
    { key: "dry_run", label: "field.dryRun", type: "bool", col: 6 },
    { key: "remove_on_failed_check", label: "field.removeOnFailedCheck", type: "bool", col: 6 },
    { key: "auto_sync", label: "field.autoSync", type: "bool", col: 6 },
    { key: "auto_sync_interval_hours", label: "field.autoSyncInterval", type: "int", col: 6 },
    { key: "recheck_timeout_sec", label: "field.recheckTimeout", type: "int", col: 6 },
    { key: "register_timeout_sec", label: "field.registerTimeout", type: "int", col: 6 },
    { key: "log_file", label: "field.logFile", type: "text", col: 12 },
  ],
  state: [
    { key: "db_path", label: "field.dbPath", type: "text", col: 8 },
    { key: "retry_no_match", label: "field.retryNoMatch", type: "bool", col: 4 },
    { key: "no_match_retry_days", label: "field.noMatchRetryDays", type: "int", col: 4 },
    { key: "retry_search_errors", label: "field.retrySearchErrors", type: "bool", col: 4 },
  ],
  web: [
    { key: "host", label: "field.host", type: "text", col: 4 },
    { key: "port", label: "field.port", type: "int", col: 4 },
    { key: "username", label: "field.usernameOpt", type: "text", col: 4 },
    { key: "password", label: "field.passwordOpt", type: "password", col: 4 },
  ],
};

const DL_TYPES = {
  qbittorrent: { label: "qBittorrent", fields: [
    { key: "url", label: "field.url", type: "text", col: 6 },
    { key: "verify_ssl", label: "field.verifySsl", type: "bool", col: 6 },
    { key: "username", label: "field.username", type: "text", col: 6 },
    { key: "password", label: "field.password", type: "password", col: 6 },
  ] },
  transmission: { label: "Transmission", fields: [
    { key: "host", label: "field.host", type: "text", col: 6 },
    { key: "port", label: "field.port", type: "int", col: 6 },
    { key: "url_base", label: "field.urlBase", type: "text", col: 6 },
    { key: "use_ssl", label: "field.useSsl", type: "bool", col: 6 },
    { key: "username", label: "field.username", type: "text", col: 6 },
    { key: "password", label: "field.password", type: "password", col: 6 },
  ] },
  aria2: { label: "Aria2", fields: [
    { key: "host", label: "field.host", type: "text", col: 6 },
    { key: "port", label: "field.port", type: "int", col: 6 },
    { key: "rpc_path", label: "field.rpcPath", type: "text", col: 6 },
    { key: "use_ssl", label: "field.useSsl", type: "bool", col: 6 },
    { key: "secret_token", label: "field.secretToken", type: "password", col: 6 },
  ] },
  flood: { label: "Flood", fields: [
    { key: "host", label: "field.host", type: "text", col: 6 },
    { key: "port", label: "field.port", type: "int", col: 6 },
    { key: "url_base", label: "field.urlBase", type: "text", col: 6 },
    { key: "use_ssl", label: "field.useSsl", type: "bool", col: 6 },
    { key: "username", label: "field.username", type: "text", col: 6 },
    { key: "password", label: "field.password", type: "password", col: 6 },
  ] },
  rqbit: { label: "RQBit", fields: [
    { key: "host", label: "field.host", type: "text", col: 6 },
    { key: "port", label: "field.port", type: "int", col: 6 },
    { key: "url_base", label: "field.urlBase", type: "text", col: 6 },
    { key: "use_ssl", label: "field.useSsl", type: "bool", col: 6 },
    { key: "username", label: "field.username", type: "text", col: 6 },
    { key: "password", label: "field.password", type: "password", col: 6 },
    { key: "api_key", label: "field.apiKey", type: "password", col: 6 },
  ] },
  utorrent: { label: "uTorrent", fields: [
    { key: "host", label: "field.host", type: "text", col: 6 },
    { key: "port", label: "field.port", type: "int", col: 6 },
    { key: "url_base", label: "field.urlBase", type: "text", col: 6 },
    { key: "use_ssl", label: "field.useSsl", type: "bool", col: 6 },
    { key: "username", label: "field.username", type: "text", col: 6 },
    { key: "password", label: "field.password", type: "password", col: 6 },
  ] },
  downloadstation: { label: "Synology Download Station", fields: [
    { key: "host", label: "field.host", type: "text", col: 6 },
    { key: "port", label: "field.port", type: "int", col: 6 },
    { key: "url_base", label: "field.urlBase", type: "text", col: 6 },
    { key: "use_ssl", label: "field.useSsl", type: "bool", col: 6 },
    { key: "username", label: "field.username", type: "text", col: 6 },
    { key: "password", label: "field.password", type: "password", col: 6 },
    { key: "folder", label: "field.folder", type: "text", col: 6 },
  ] },
  vuze: { label: "Vuze", fields: [
    { key: "host", label: "field.host", type: "text", col: 6 },
    { key: "port", label: "field.port", type: "int", col: 6 },
    { key: "url_base", label: "field.urlBase", type: "text", col: 6 },
    { key: "use_ssl", label: "field.useSsl", type: "bool", col: 6 },
    { key: "username", label: "field.username", type: "text", col: 6 },
    { key: "password", label: "field.password", type: "password", col: 6 },
  ] },
  rtorrent: { label: "rTorrent", fields: [
    { key: "host", label: "field.host", type: "text", col: 6 },
    { key: "port", label: "field.port", type: "int", col: 6 },
    { key: "url_base", label: "field.urlBase", type: "text", col: 6 },
    { key: "use_ssl", label: "field.useSsl", type: "bool", col: 6 },
    { key: "username", label: "field.username", type: "text", col: 6 },
    { key: "password", label: "field.password", type: "password", col: 6 },
  ] },
  deluge: { label: "Deluge", fields: [
    { key: "host", label: "field.host", type: "text", col: 6 },
    { key: "port", label: "field.port", type: "int", col: 6 },
    { key: "url_base", label: "field.urlBase", type: "text", col: 6 },
    { key: "use_ssl", label: "field.useSsl", type: "bool", col: 6 },
    { key: "username", label: "field.usernameOpt", type: "text", col: 6 },
    { key: "password", label: "field.password", type: "password", col: 6 },
  ] },
  hadouken: { label: "Hadouken", fields: [
    { key: "host", label: "field.host", type: "text", col: 6 },
    { key: "port", label: "field.port", type: "int", col: 6 },
    { key: "url_base", label: "field.urlBase", type: "text", col: 6 },
    { key: "use_ssl", label: "field.useSsl", type: "bool", col: 6 },
    { key: "username", label: "field.username", type: "text", col: 6 },
    { key: "password", label: "field.password", type: "password", col: 6 },
  ] },
  freebox: { label: "Freebox Download", fields: [
    { key: "host", label: "field.host", type: "text", col: 6 },
    { key: "port", label: "field.port", type: "int", col: 6 },
    { key: "api_url", label: "field.apiUrl", type: "text", col: 6 },
    { key: "use_ssl", label: "field.useSsl", type: "bool", col: 6 },
    { key: "app_id", label: "field.appId", type: "text", col: 6 },
    { key: "app_token", label: "field.appToken", type: "password", col: 6 },
    { key: "verify_ssl", label: "field.verifySsl", type: "bool", col: 6 },
  ] },
  blackhole: { label: "Blackhole", fields: [
    { key: "torrent_folder", label: "field.torrentFolder", type: "text", col: 6 },
    { key: "magnet_file_folder", label: "field.magnetFolder", type: "text", col: 6 },
    { key: "magnet_file_extension", label: "field.magnetExtension", type: "text", col: 6 },
    { key: "save_path", label: "field.savePath", type: "text", col: 6 },
    { key: "save_magnet_files", label: "field.saveMagnetFiles", type: "bool", col: 6 },
    { key: "read_only", label: "field.readOnly", type: "bool", col: 6 },
  ] },
};

function dlValue(key, cfg, type, overrides) {
  if (overrides && key in overrides) return overrides[key];
  const dc = cfg.download_client || {};
  return dc[key];
}

function renderDownloadClient(cfg, overrides) {
  const dc = cfg.download_client || {};
  const type = (overrides && overrides.type) || dc.type || "qbittorrent";
  const typeBox = $("#settings-download_client-type");
  if (!typeBox) return;
  typeBox.innerHTML = `<div class="col-md-6">
    <label class="form-label small mb-1" for="dlc-type">${esc(t("settings.dc.typeLabel"))}</label>
    <select class="form-select form-select-sm" id="dlc-type" data-section="download_client" data-key="type" data-type="text">
      ${Object.entries(DL_TYPES).map(([k, v]) => `<option value="${k}" ${k === type ? "selected" : ""}>${esc(v.label)}</option>`).join("")}
    </select></div>`;
  const meta = DL_TYPES[type] || DL_TYPES.qbittorrent;
  $("#settings-download_client").innerHTML = meta.fields
    .map((f) => fieldHtml("download_client", f, dlValue(f.key, cfg, type, overrides)))
    .join("");
  $("#dlc-type").addEventListener("change", () => renderDownloadClient(cfg, { type: $("#dlc-type").value }));
}

/* ---------------- Rules (напрямки) ---------------- */
let indexersCache = [];

async function ensureIndexers() {
  if (indexersCache.length) return indexersCache;
  try {
    const d = await api.get("/api/indexers");
    indexersCache = d.items || [];
  } catch (e) { indexersCache = []; }
  return indexersCache;
}

function emptyToNull(v) {
  const s = String(v == null ? "" : v).trim();
  return s === "" ? null : s;
}

function parseIntList(v) {
  return String(v == null ? "" : v).split(",").map((s) => parseInt(s.trim(), 10)).filter((n) => !isNaN(n));
}

function normIds(v) {
  if (Array.isArray(v)) return v.map((x) => parseInt(x, 10)).filter((n) => !isNaN(n));
  return parseIntList(v || "");
}

function indexerOptionsHtml(selected) {
  const sel = new Set(normIds(selected));
  const items = indexersCache.length
    ? indexersCache
    : [...sel].map((id) => ({ id, name: "#" + id }));
  return items
    .map((i) => `<option value="${esc(i.id)}" ${sel.has(Number(i.id)) ? "selected" : ""}>${esc(i.id + " — " + i.name)}</option>`)
    .join("");
}

function ruleRowHtml(r) {
  const id = r.id || "";
  const enabled = r.enabled !== false;
  const selIds = normIds(r.target_indexer_ids);
  const tc = Array.isArray(r.target_categories) ? r.target_categories.join(", ") : (r.target_categories || "");
  return `<div class="card mb-2 rule-item">
    <div class="card-body py-2">
      <input type="hidden" class="rule-id" value="${esc(id)}">
      <div class="row g-2 align-items-end">
        <div class="col-md-6">
          <label class="form-label small mb-1">${esc(t("settings.rule.name"))}</label>
          <input class="form-control form-control-sm rule-name" value="${esc(r.name || "")}" placeholder="${esc(t("settings.rule.namePlaceholder"))}">
        </div>
        <div class="col-md-3">
          <div class="form-check form-switch mb-1">
            <input class="form-check-input rule-enabled" type="checkbox" ${enabled ? "checked" : ""}>
            <label class="form-check-label small">${esc(t("settings.rule.enabled"))}</label>
          </div>
        </div>
        <div class="col-md-3 text-end">
          <button class="btn btn-sm btn-outline-danger rule-remove"><i class="bi bi-trash"></i> ${esc(t("settings.rule.remove"))}</button>
        </div>
        <div class="col-md-3">
          <label class="form-label small mb-1">${esc(t("settings.rule.sourceHost"))}</label>
          <input class="form-control form-control-sm rule-source-tracker-host" value="${esc(r.source_tracker_host || "")}" placeholder="">
        </div>
        <div class="col-md-3">
          <label class="form-label small mb-1">${esc(t("settings.rule.sourceCategory"))}</label>
          <input class="form-control form-control-sm rule-source-category" value="${esc(r.source_category || "")}">
        </div>
        <div class="col-md-3">
          <label class="form-label small mb-1">${esc(t("settings.rule.targetIndexers"))}</label>
          <select class="form-select form-select-sm rule-target-indexer-ids" multiple size="4" data-selected="${selIds.join(",")}">
            ${indexerOptionsHtml(selIds)}
          </select>
          <div class="form-text small">${esc(t("settings.rule.indexersHelp"))}</div>
        </div>
        <div class="col-md-3">
          <label class="form-label small mb-1">${esc(t("settings.rule.categories"))}</label>
          <input class="form-control form-control-sm rule-target-categories" value="${esc(tc)}" placeholder="${esc(t("settings.rule.categoriesPlaceholder"))}">
        </div>
        <div class="col-md-3">
          <label class="form-label small mb-1">${esc(t("settings.rule.targetCategory"))}</label>
          <input class="form-control form-control-sm rule-target-category" value="${esc(r.target_category || "")}">
        </div>
        <div class="col-md-3">
          <label class="form-label small mb-1">${esc(t("settings.rule.tag"))}</label>
          <input class="form-control form-control-sm rule-target-tag" value="${esc(r.target_tag || "")}" placeholder="${esc(t("settings.rule.tagPlaceholder"))}">
        </div>
      </div>
    </div>
  </div>`;
}

function populateIndexerSelects() {
  $$("#settings-rules .rule-target-indexer-ids").forEach((sel) => {
    const current = sel.options.length
      ? [...sel.selectedOptions].map((o) => o.value)
      : normIds(sel.dataset.selected || "");
    sel.dataset.selected = current.join(",");
    sel.innerHTML = indexerOptionsHtml(current);
  });
}

function bindRuleEvents() {
  $$("#settings-rules .rule-remove").forEach((btn) => {
    btn.addEventListener("click", () => {
      const rules = collectRules();
      const idx = $$("#settings-rules .rule-item").indexOf(btn.closest(".rule-item"));
      if (idx >= 0) rules.splice(idx, 1);
      renderRules({ rules });
    });
  });
}

function renderRules(cfg) {
  const box = $("#settings-rules");
  if (!box) return;
  const rules = Array.isArray(cfg.rules) ? cfg.rules : [];
  box.innerHTML = rules.length
    ? rules.map(ruleRowHtml).join("")
    : `<div class="text-body-secondary small">${esc(t("settings.rules.empty"))}</div>`;
  bindRuleEvents();
  populateIndexerSelects();
}

function collectRules() {
  return $$("#settings-rules .rule-item").map((el) => ({
    id: ($(".rule-id", el).value || "").trim(),
    name: $(".rule-name", el).value.trim(),
    enabled: $(".rule-enabled", el).checked,
    source_tracker_host: emptyToNull($(".rule-source-tracker-host", el).value),
    source_category: emptyToNull($(".rule-source-category", el).value),
    target_indexer_ids: [...$(".rule-target-indexer-ids", el).selectedOptions].map((o) => parseInt(o.value, 10)).filter((n) => !isNaN(n)),
    target_categories: parseIntList($(".rule-target-categories", el).value),
    target_category: emptyToNull($(".rule-target-category", el).value),
    target_tag: emptyToNull($(".rule-target-tag", el).value),
  }));
}

$("#rules-add").addEventListener("click", () => {
  const rules = collectRules();
  rules.push({ id: "", name: "", enabled: true, source_tracker_host: "", source_category: "",
    target_indexer_ids: [], target_categories: [], target_category: "", target_tag: "cross-seed" });
  renderRules({ rules });
});

async function loadSettings() {
  try {
    const d = await api.get("/api/config");
    renderSettings(d);
    settingsLoaded = true;
    $("#settings-msg").textContent = "";
  } catch (e) {
    settingsLoaded = false;
    $("#settings-msg").innerHTML = `<span class="text-danger">${esc(e.message)}</span>`;
  }
}

function renderSettings(cfg) {
  for (const [section, fields] of Object.entries(settingsSchema)) {
    const container = $("#settings-" + section);
    if (!container) continue;
    container.innerHTML = fields.map((f) => fieldHtml(section, f, (cfg[section] || {})[f.key])).join("");
  }
  renderDownloadClient(cfg);
  renderRules(cfg);
  populateRuleFilter(cfg);
  ensureIndexers().then(populateIndexerSelects);
}

function populateRuleFilter(cfg) {
  const sel = $("#pairs-rule");
  if (!sel) return;
  const cur = sel.value;
  const rules = Array.isArray(cfg.rules) ? cfg.rules : [];
  sel.innerHTML = `<option value="">${esc(t("pairs.rule.any"))}</option>` + rules.map((r) => {
    const id = r.id || "";
    const name = r.name || id || t("settings.rule.unnamed");
    return `<option value="${esc(id)}">${esc(name)}</option>`;
  }).join("");
  if ([...sel.options].some((o) => o.value === cur)) sel.value = cur;
}

function fieldHtml(section, f, value) {
  const id = `f-${section}-${f.key}`;
  const col = `col-md-${f.col || 12}`;
  if (f.type === "bool") {
    return `<div class="${col}">
      <div class="form-check form-switch mt-1">
        <input class="form-check-input" type="checkbox" id="${id}" data-section="${section}" data-key="${f.key}" data-type="bool" ${value ? "checked" : ""}>
        <label class="form-check-label small" for="${id}">${esc(t(f.label))}</label>
      </div></div>`;
  }
  let val = "";
  if (f.type === "intlist") val = Array.isArray(value) ? value.join(", ") : (value == null ? "" : value);
  else val = value == null ? "" : value;
  const type = f.type === "password" ? "password" : (f.type === "text" || f.type === "intlist" ? "text" : "text");
  return `<div class="${col}">
    <label class="form-label small mb-1" for="${id}">${esc(t(f.label))}</label>
    <input class="form-control form-control-sm" id="${id}" type="${type}" value="${esc(val)}"
      data-section="${section}" data-key="${f.key}" data-type="${f.type}">
  </div>`;
}

function collectSettings(section) {
  const out = {};
  $$("[data-section][data-key]").forEach((el) => {
    if (section && el.dataset.section !== section) return;
    const sec = el.dataset.section;
    const key = el.dataset.key;
    const type = el.dataset.type;
    let value;
    if (type === "bool") value = el.checked;
    else {
      const raw = el.value.trim();
      if (type === "password" && raw === "********") return; // не перезаписувати незмінений секрет
      if (type === "intlist") value = raw ? raw.split(",").map((s) => parseInt(s.trim(), 10)).filter((n) => !isNaN(n)) : [];
      else if (type === "int") value = raw === "" ? null : parseInt(raw, 10);
      else if (type === "float") value = raw === "" ? null : parseFloat(raw);
      else value = raw === "" ? null : raw;
    }
    (out[sec] = out[sec] || {})[key] = value;
  });
  return out;
}

$("#settings-save").addEventListener("click", async () => {
  const section = activeSettingsSection;
  const msg = $("#settings-msg");
  msg.innerHTML = `<span class="spinner-border spinner-border-sm"></span> ${esc(t("settings.saving"))}`;
  const payload = section === "rules" ? { rules: collectRules() } : collectSettings(section);
  try {
    await api.send("/api/config", "PUT", payload);
    await loadSettings();
    msg.innerHTML = `<span class="text-success">${esc(t("settings.saved"))}</span>`;
  } catch (e) {
    msg.innerHTML = `<span class="text-danger">${esc(e.message)}</span>`;
  }
});
$("#settings-reload").addEventListener("click", loadSettings);

$$("[data-test]").forEach((btn) => {
  btn.addEventListener("click", async () => {
    const which = btn.dataset.test;
    // надсилаємо поточні значення форми (лише цієї секції) для перевірки
    const updates = collectSettings(which)[which] || {};
    btn.disabled = true;
    const old = btn.textContent;
    btn.textContent = "…";
    try {
      const d = await api.send(`/api/test/${which}`, "POST", updates);
      btn.className = "btn btn-sm btn-outline-success ms-auto";
      btn.textContent = `OK (${d.torrents ?? d.indexers ?? 0})`;
    } catch (e) {
      btn.className = "btn btn-sm btn-outline-danger ms-auto";
      btn.textContent = t("settings.testError");
      alert(e.message);
    } finally {
      setTimeout(() => { btn.className = "btn btn-sm btn-outline-info ms-auto"; btn.textContent = old; btn.disabled = false; }, 3000);
    }
  });
});

/* ---------------- Init ---------------- */
function onLangChange() {
  if (Object.keys(rulesById).length) populateRuleFilter({ rules: Object.values(rulesById) });
  settingsLoaded = false;
  renderRoute();
}
window.addEventListener("langchange", onLangChange);

document.addEventListener("DOMContentLoaded", async () => {
  initTabs();
  try {
    const s = await api.get("/api/summary");
    $("#app-version").textContent = "v" + s.version;
    setRules(s.rules || []);
    if (s.running) startRunPolling();
  } catch (e) { /* ignore */ }
  renderRoute();
  loadIndexers();
});

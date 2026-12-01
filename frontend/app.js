/* Cricket Sphere frontend — Sunset Energy restyle. Plain JS, no framework,
   NO Chart.js / no CDN at all: graphs are drawn with local canvas code.
   Bug fixes in this rebuild:
   (a) Scorecard button only for completed matches with stats, else
       "No scorecard yet" — scheduled matches no longer open empty.
   (b) Graphs: local canvas bars, redrawn cleanly each time, "No matches
       yet" when the player has no history.
   (c) PDF: downloaded via fetch with the login token + blob, never a
       plain <a href> (which returned 403 / empty page). */
let token = localStorage.getItem("token") || "";
let me = null;

const $ = id => document.getElementById(id);
async function api(path, opts = {}) {
  const r = await fetch(path, {
    ...opts,
    headers: { "Content-Type": "application/json",
      ...(token ? { Authorization: "Bearer " + token } : {}),
      ...(opts.headers || {}) },
  });
  const d = await r.json().catch(() => ({}));
  if (!r.ok) {
    // Token expired mid-session (12h): log out cleanly instead of
    // leaving the app half-broken on a dead session (#20).
    if (r.status === 401 && token) { logout(); }
    throw new Error(d.detail || JSON.stringify(d));
  }
  return d;
}
function age() { return $("ageFilter").value; }
function esc(s) { return String(s ?? "").replace(/[&<>"']/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c])); }
const isHead = () => me && me.role === "academy_head";
const isPlayer = () => me && (me.role === "player" || me.role === "parent");
const canAddPlayer = () => me && ["academy_head", "head_coach", "assistant_coach"].includes(me.role);
const canDeletePlayer = () => me && ["academy_head", "head_coach"].includes(me.role);
const canSendRequest = () => me && ["academy_head", "head_coach"].includes(me.role);
const canEdit = () => me && ["academy_head", "head_coach", "assistant_coach", "manager"].includes(me.role);
const ROLE_LABELS = { academy_head: "Academy Head", head_coach: "Head Coach",
  assistant_coach: "Assistant Coach", manager: "Manager", player: "Player", parent: "Parent" };
function todayStr() { return new Date().toISOString().slice(0, 10); }
function setDefaultDates() {
  // Old hardcoded 2026-11-28 defaults (#23): always use today / this month.
  ["m-date", "att-date", "cal-date", "tr-date", "r-date", "ft-date", "rh-date"].forEach(id => {
    const el = $(id); if (el && !el.value) el.value = todayStr();
  });
  const lb = $("lb-month"); if (lb && !lb.value) lb.value = todayStr().slice(0, 7);
}

function enterApp(d) {
  me = d;
  $("landingView").classList.add("hidden"); $("appView").classList.remove("hidden");
  $("userBox").classList.remove("hidden");
  $("userName").textContent = d.name + " (" + (ROLE_LABELS[d.role] || d.role) + ")";
  setDefaultDates();
  applyRoleUI();
  showTab(isPlayer() ? "myprofile" : "home");
  loadAll();
}
function applyRoleUI() {
  // Show only the tabs this role may use; the server enforces it too.
  document.querySelectorAll("#tabsNav button").forEach(b => {
    const roles = (b.dataset.roles || "all").split(",");
    b.classList.toggle("hidden", !(roles.includes("all") || roles.includes(me.role)));
  });
  if ($("academyName")) $("academyName").textContent = me.academy_name || "";
  if ($("addPlayerCard")) $("addPlayerCard").classList.toggle("hidden", !canAddPlayer());
  if ($("sendReqCard")) $("sendReqCard").classList.toggle("hidden", !canSendRequest());
  if ($("addEventCard")) $("addEventCard").classList.toggle("hidden", !canEdit());
  if ($("addAnnounceCard")) $("addAnnounceCard").classList.toggle("hidden", !canEdit());
}
async function login() {
  try {
    const d = await api("/api/auth/login", { method: "POST",
      body: JSON.stringify({ email: $("email").value, password: $("password").value }) });
    token = d.access_token; localStorage.setItem("token", token);
    const full = await api("/api/auth/me");
    enterApp({ ...d, ...full });
  } catch (e) { $("loginErr").textContent = e.message; }
}
async function createAcademy() {
  try {
    const d = await api("/api/auth/create-academy", { method: "POST", body: JSON.stringify({
      academy_name: $("ca-name").value, city: $("ca-city").value || "Bengaluru",
      location: $("ca-location").value, head_name: $("ca-head").value,
      email: $("ca-email").value, password: $("ca-pass").value }) });
    token = d.access_token; localStorage.setItem("token", token);
    $("caMsg").textContent = "Academy created — welcome, " + d.name + "!";
    $("caMsg").className = "ok";
    enterApp({ ...d, academy_name: d.academy.name, player_id: null });
  } catch (e) { $("caMsg").textContent = e.message; $("caMsg").className = "err"; }
}
async function signupInvite() {
  try {
    const d = await api("/api/auth/signup-invite", { method: "POST", body: JSON.stringify({
      name: $("inv-name").value, email: $("inv-email").value,
      password: $("inv-pass").value, invite_code: $("inv-code").value }) });
    token = d.access_token; localStorage.setItem("token", token);
    const full = await api("/api/auth/me");
    enterApp({ ...d, ...full });
  } catch (e) { $("invMsg").textContent = e.message; $("invMsg").className = "err"; }
}
function logout() { token = ""; localStorage.removeItem("token"); location.reload(); }
function showTab(t) {
  document.querySelectorAll(".tab").forEach(s => s.classList.add("hidden"));
  const el = $("tab-" + t);
  if (el) el.classList.remove("hidden");
  document.querySelectorAll(".tabs button").forEach(b =>
    b.classList.toggle("active", b.dataset.tab === t));
  if (t === "home") loadDashboard();
  if (t === "myprofile") loadMyProfile();
  if (t === "players") loadPlayers();
  if (t === "matches") loadMatches();
  if (t === "best11") loadBest11();
  if (t === "search") searchAll();
  if (t === "requests") loadRequests();
  if (t === "fitness") loadFitness();
  if (t === "compare") loadCompareForm();
  if (t === "watchlist") loadWatchlist();
  if (t === "calendar") loadCalendar();
  if (t === "attendance") loadMissed();
  if (t === "trials") loadTrials();
  if (t === "announce") loadAnnouncements();
  if (t === "leaders") loadLeaders();
  if (t === "notifs") loadNotifs();
  if (t === "audit") loadAudit();
  if (t === "staff") loadStaff();
}
async function loadAll() { if (!token) return; await loadDashboard(); if (!isPlayer()) loadPlayers(); }
async function loadMyProfile() {
  if (!me || !me.player_id) { $("myProfileOut").innerHTML = "<p class='muted'>No player linked to this account yet — ask your coach.</p>"; return; }
  await showPlayer(me.player_id, "myProfileOut");
}

async function loadDashboard() {
  const d = await api("/api/dashboard?age_group=" + age());
  const s = d.squad;
  $("squadCards").innerHTML =
    `<div class="stat"><b>${s.total}</b>Total players</div>
     <div class="stat"><b>${s.by_status.Available || 0}</b>Available</div>
     <div class="stat"><b>${s.by_status.Injured || 0}</b>Injured</div>
     <div class="stat"><b>${s.by_status.Recovering || 0}</b>Recovering</div>
     <div class="stat"><b>${s.by_status["On Leave"] || 0}</b>On Leave</div>
     <div class="stat"><b>${Object.entries(s.by_role).map(([k, v]) => k + ": " + v).join(" · ")}</b>By role</div>`;
  $("topBatters").innerHTML = d.top_batters.map(p =>
    `<li>${esc(p.name)} — ${p.runs} runs, avg ${p.batting_avg} (last 5: ${p.form_runs_last5})</li>`).join("") || "<li>—</li>";
  $("topBowlers").innerHTML = d.top_bowlers.map(p =>
    `<li>${esc(p.name)} — ${p.wickets} wkts, econ ${p.economy}</li>`).join("") || "<li>—</li>";
  $("topFielders").innerHTML = d.top_fielders.map(p =>
    `<li>${esc(p.name)} — ${p.fielding_points} pts (${p.catches} catches)</li>`).join("") || "<li>—</li>";
  // FIX (a): Scorecard link only on completed matches (recent = completed).
  $("recentMatches").innerHTML = d.recent_matches.map(m =>
    `<div>${m.date} — vs ${esc(m.opponent)}: ${esc(m.own_score)} vs ${esc(m.opponent_score)} — <b>${esc(m.result)}</b>
     <button onclick="showMatch(${m.id});showTab('matches')">Scorecard</button></div>`).join("") || "No completed matches yet.";
  $("nextMatch").innerHTML = d.next_match
    ? `${d.next_match.date} — vs ${esc(d.next_match.opponent)} at ${esc(d.next_match.venue)} (${esc(d.next_match.format)})`
    : "No scheduled match.";
  $("best11Preview").innerHTML = d.best11 ? d.best11.players.map(p =>
    `<li>${esc(p.player.name)} (${esc(p.role)}) — ${esc(p.reason)}</li>`).join("") : (isPlayer() ? "<li>Best 11 is for coaches.</li>" : "");
  $("pendingBadge").textContent = d.pending_requests ? d.pending_requests + " pending match request(s)" : "";
  $("alerts").innerHTML = d.alerts.map(a => `<div class="alert">⚠ ${esc(a)}</div>`).join("");
}

async function loadPlayers() {
  const q = $("pq") ? $("pq").value : "";
  const p = await api(`/api/players?q=${encodeURIComponent(q)}&age_group=${age() === "All" ? "" : age()}&role=${$("prole").value}&status=${$("pstatus").value}`);
  $("playerList").innerHTML = `<div class="tablewrap"><table><tr><th>Name</th><th>Age</th><th>Role</th><th>Status</th><th>Runs</th><th>Avg</th><th>Wkts</th><th>Econ</th></tr>` +
    p.map(x => `<tr class="player-row" onclick="showPlayer(${x.id})"><td>${esc(x.name)}</td><td>${esc(x.age_group)}</td><td>${esc(x.role)}</td><td>${esc(x.status)}</td><td>${x.stats.runs}</td><td>${x.stats.batting_avg}</td><td>${x.stats.wickets}</td><td>${x.stats.economy}</td></tr>`).join("") + "</table></div>";
}
async function addPlayer() {
  try {
    await api("/api/players", { method: "POST", body: JSON.stringify({
      name: $("np-name").value, dob: $("np-dob").value || null, age_group: $("np-age").value,
      role: $("np-role").value, batting_style: $("np-bat").value, bowling_style: $("np-bowl").value,
      batting_position: $("np-pos").value, phone: $("np-phone").value, parent_phone: $("np-parent").value }) });
    $("addPlayerMsg").textContent = "Player added."; loadPlayers();
  } catch (e) { $("addPlayerMsg").textContent = e.message; }
}
// Delete via data attributes only (#11): the name never goes through
// an inline onclick string, so "Rohit D'Souza" can't break the JS.
async function deletePlayerBtn(el) {
  const id = el.dataset.playerId, name = el.dataset.playerName || "this player";
  if (!confirm("Delete " + name + "? This cannot be undone.")) return;
  try { await api("/api/players/" + id, { method: "DELETE" }); $("playerProfile").innerHTML = ""; loadPlayers(); }
  catch (e) { alert(e.message); }
}
// FIX (b): local canvas bars — no CDN, no reused Chart instances.
// Resetting canvas width clears it fully, so re-opening a profile is clean.
function drawBarChart(canvasId, labels, data, color) {
  const cv = document.getElementById(canvasId);
  if (!cv) return;
  cv.width = cv.width; // full clear + destroy any previous drawing
  const ctx = cv.getContext("2d");
  const W = cv.width, H = cv.height, padL = 34, padB = 22, padT = 18;
  const max = Math.max(...data, 1);
  ctx.strokeStyle = "#4d3016"; ctx.beginPath();
  ctx.moveTo(padL, padT - 6); ctx.lineTo(padL, H - padB); ctx.lineTo(W - 8, H - padB); ctx.stroke();
  const n = data.length, slot = (W - padL - 12) / Math.max(n, 1), bw = Math.min(26, slot * 0.6);
  ctx.font = "11px system-ui"; ctx.textAlign = "center";
  data.forEach((v, i) => {
    const h = (v / max) * (H - padB - padT);
    const x = padL + 6 + i * slot + (slot - bw) / 2;
    ctx.fillStyle = color;
    ctx.fillRect(x, H - padB - h, bw, h);
    ctx.fillStyle = "#ffa62b"; ctx.fillText(String(v), x + bw / 2, H - padB - h - 4);
    ctx.fillStyle = "#e8c9a0"; ctx.fillText(String(labels[i] || "").slice(5), x + bw / 2, H - 8);
  });
}
async function showPlayer(id, targetId) {
  const out = $(targetId || "playerProfile");
  const p = await api("/api/players/" + id);
  const h = p.stats.history.slice().reverse(); // oldest -> newest for chart
  const staff = canEdit();
  out.innerHTML = `<div class="card"><h3>${esc(p.name)} — ${esc(p.role)} · ${esc(p.age_group)} · ${esc(p.status || "")}</h3>
    <p>${esc(p.batting_style)} · ${esc(p.bowling_style)} · ${esc(p.batting_position)}${p.phone ? " · Phone: " + esc(p.phone) : ""}</p>
    <div class="grid"><div class="stat"><b>${p.stats.matches}</b>Matches</div>
    <div class="stat"><b>${p.stats.runs}</b>Runs (avg ${p.stats.batting_avg}, SR ${p.stats.strike_rate})</div>
    <div class="stat"><b>${p.stats.wickets}</b>Wickets (econ ${p.stats.economy})</div>
    <div class="stat"><b>${p.stats.catches}</b>Catches</div></div>
    <h4>Batting — runs, last 10 matches</h4>
    ${h.length ? `<canvas id="batChart-${id}" width="600" height="180"></canvas>` : "<p class='muted'>No matches yet — no graph to show.</p>"}
    <h4>Bowling — wickets, last 10 matches</h4>
    ${h.length ? `<canvas id="bowlChart-${id}" width="600" height="180"></canvas>` : "<p class='muted'>No matches yet — no graph to show.</p>"}
    <h4>Match by match</h4>${h.length ? `<table><tr><th>Date</th><th>Opponent</th><th>Runs</th><th>Wkts</th><th>Result</th></tr>
    ${p.stats.history.map(x => `<tr><td>${x.date}</td><td>${esc(x.opponent)}</td><td>${x.runs}</td><td>${x.wickets}</td><td>${esc(x.result)}</td></tr>`).join("")}</table>` : "<p class='muted'>No matches yet.</p>"}
    <p><button onclick="downloadPDF(${p.id})">Download PDF Report (for parents)</button>
    <button onclick="loadFitnessHistory(${p.id})">Show fitness history</button>
    ${staff ? `<button onclick="loadNotes(${p.id})">Coach notes</button>
    <button onclick="loadFitTests(${p.id})">Fitness tests</button>
    <button onclick="loadRehab(${p.id})">Rehab tracker</button>` : ""}
    ${canDeletePlayer() ? `<button class="ghost" data-player-id="${p.id}" data-player-name="${esc(p.name)}" onclick="deletePlayerBtn(this)">Delete Player</button>` : ""}</p>
    <div id="fitHist"></div><div id="notesOut"></div><div id="fitTestsOut"></div><div id="rehabOut"></div>
    ${staff ? `<div class="card"><h4>Add coach note (private — own academy only)</h4>
      <input id="noteText" placeholder="e.g. Struggles against left-arm spin" style="width:70%">
      <button onclick="addNote(${p.id})">Save Note</button></div>
    <div class="card"><h4>Add fitness test</h4>
      <select id="ft-type"><option>Yo-Yo</option><option>30m Sprint</option><option>Catching</option></select>
      <input id="ft-score" type="number" step="0.1" placeholder="Score">
      <input id="ft-date" type="date">
      <button onclick="addFitTest(${p.id})">Save Test</button></div>
    <div class="card"><h4>Update rehab stage</h4>
      <select id="rh-stage"><option>Rest</option><option>Physio</option><option>Light Nets</option><option>Full Fitness</option></select>
      <input id="rh-date" type="date">
      <button onclick="addRehab(${p.id})">Save Stage</button></div>
    <div class="card"><h4>Upload video clip (mp4/webm, max 20MB)</h4>
      <input id="clipFile" type="file" accept="video/mp4,video/webm,video/quicktime">
      <button onclick="uploadClip(${p.id})">Upload Clip</button> <span id="clipMsg"></span>
      ${p.video_path ? `<p>Current clip: <a href="/${esc(p.video_path)}" target="_blank">${esc(p.video_path)}</a></p>` : ""}</div>` : ""}
    </div>`;
  setDefaultDates();
  if (h.length) {
    const last10 = h.slice(-10);
    drawBarChart("batChart-" + id, last10.map(x => x.date), last10.map(x => x.runs), "#ff6b1a");
    drawBarChart("bowlChart-" + id, last10.map(x => x.date), last10.map(x => x.wickets), "#ffb703");
  }
  out.scrollIntoView();
}
// FIX (c): PDF via fetch with token + blob — plain <a href> got 403.
async function downloadPDF(id) {
  try {
  const r = await fetch(`/api/players/${id}/report.pdf`, { headers: { Authorization: "Bearer " + token } });
  if (!r.ok) { alert("PDF failed: " + r.status); return; }
  const blob = await r.blob();
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob);
  a.download = `player_${id}_report.pdf`;
  document.body.appendChild(a); a.click(); a.remove();
  setTimeout(() => URL.revokeObjectURL(a.href), 5000);
  } catch (e) { alert(e.message); }
}
async function loadFitnessHistory(id) {
  try {
    const rows = await api(`/api/players/${id}/fitness`);
    $("fitHist").innerHTML = rows.map(r => `<div>${r.date}: ${esc(r.status)} — ${esc(r.reason)} ${r.expected_return_date ? "(back " + r.expected_return_date + ")" : ""} ${esc(r.note)}</div>`).join("") || "No fitness records.";
  } catch (e) { $("fitHist").innerHTML = `<p class="err">${esc(e.message)}</p>`; }
}

async function loadMatches() {
  const m = await api("/api/matches?age_group=" + (age() === "All" ? "" : age()));
  // FIX (a): Scorecard button only for completed matches with stats.
  $("matchList").innerHTML = m.map(x => `<div class="card">${x.date} — vs ${esc(x.opponent)} (${esc(x.type)}, ${esc(x.format)}) — <b>${esc(x.result || x.status)}</b> ${esc(x.own_score)} vs ${esc(x.opponent_score)}
    ${x.status === "completed" && x.players > 0
      ? `<button onclick="showMatch(${x.id})">Scorecard</button>`
      : `<span class="muted">No scorecard yet${x.status === "scheduled" ? " — match not played yet" : ""}</span>`}</div>`).join("") || "No matches yet.";
}
async function showMatch(id) {
  const m = await api("/api/matches/" + id);
  if (!m.player_stats || m.player_stats.length === 0) {
    $("matchDetail").innerHTML = `<div class="card"><h3>vs ${esc(m.opponent)} — ${m.date}</h3><p class="muted">No scorecard yet — no player stats entered for this match.</p></div>`;
    return;
  }
  $("matchDetail").innerHTML = `<div class="card"><h3>vs ${esc(m.opponent)} — ${m.date}</h3>
    <table><tr><th>Player</th><th>Runs</th><th>Balls</th><th>Wkts</th><th>Overs</th><th>Catches</th></tr>
    ${m.player_stats.map(s => `<tr><td>${esc(s.player_name)}</td><td>${s.runs}</td><td>${s.balls}</td><td>${s.wickets}</td><td>${s.overs}</td><td>${s.catches}</td></tr>`).join("")}</table></div>`;
}
let xiSelected = [];
let xiPlayers = []; // id -> {id, name} for the stats form (#25: names, not ids)
async function loadXI() {
  // Age group comes from the Add Match form's own select (#17) — not the
  // page-wide filter, which may be "All" and then rejected every player.
  const ag = $("m-age") ? $("m-age").value : "U16";
  const p = await api(`/api/players?age_group=${ag}`);
  xiPlayers = p;
  $("xiList").innerHTML = p.map(x => {
    const dis = x.status !== "Available";
    return `<label style="display:block"><input type="checkbox" class="xi" value="${x.id}" ${dis ? "disabled" : ""}> ${esc(x.name)} — ${esc(x.role)} ${dis ? "(⛔ " + esc(x.status) + ")" : ""}</label>`;
  }).join("") + `<button onclick="buildStatsForm()">Build Stats Form for Selected XI</button>`;
}
function buildStatsForm() {
  xiSelected = [...document.querySelectorAll(".xi:checked")].map(c => +c.value);
  if (xiSelected.length === 0) { alert("Select at least 1 player"); return; }
  if (xiSelected.length > 11) { alert("Playing 11 max is 11"); return; }
  const nameOf = id => { const x = xiPlayers.find(p => p.id === id); return x ? x.name : ("Player " + id); };
  $("statsForm").innerHTML = `<div class="tablewrap"><table><tr><th>Player</th><th>Runs</th><th>Balls</th><th>Out?</th><th>Overs</th><th>Runs conc.</th><th>Wkts</th><th>Catches</th></tr>` +
    xiSelected.map(id => `<tr data-pid="${id}"><td>${esc(nameOf(id))}</td>
      <td><input type="number" class="s-runs" value="0"></td><td><input type="number" class="s-balls" value="0"></td>
      <td><input type="checkbox" class="s-out" checked></td>
      <td><input type="number" step="0.1" class="s-overs" value="0"></td>
      <td><input type="number" class="s-rc" value="0"></td><td><input type="number" class="s-wk" value="0"></td>
      <td><input type="number" class="s-ca" value="0"></td></tr>`).join("") + "</table></div>";
  $("saveMatchBtn").classList.remove("hidden");
}
async function saveMatch() {
  const stats = [...document.querySelectorAll("#statsForm tr[data-pid]")].map(tr => ({
    player_id: +tr.dataset.pid,
    runs: +tr.querySelector(".s-runs").value, balls: +tr.querySelector(".s-balls").value,
    is_out: tr.querySelector(".s-out").checked,
    overs: parseFloat(tr.querySelector(".s-overs").value) || 0,
    runs_conceded: +tr.querySelector(".s-rc").value, wickets: +tr.querySelector(".s-wk").value,
    catches: +tr.querySelector(".s-ca").value, did_not_bowl: !(parseFloat(tr.querySelector(".s-overs").value) > 0),
    did_not_bat: (+tr.querySelector(".s-balls").value === 0 && +tr.querySelector(".s-runs").value === 0),
  }));
  try {
    const d = await api("/api/matches", { method: "POST", body: JSON.stringify({
      opponent_name: $("m-opp").value, type: $("m-type").value, format: $("m-format").value,
      overs: parseInt($("m-format").value) || 20, date: $("m-date").value, venue: $("m-venue").value,
      own_score: $("m-own").value, opponent_score: $("m-oppscore").value, result: $("m-result").value,
      age_group: $("m-age") ? $("m-age").value : "U16", player_stats: stats }) });
    $("matchMsg").textContent = "Match saved (id " + d.id + "). Stats updated automatically.";
    loadMatches(); loadDashboard();
  } catch (e) { $("matchMsg").textContent = e.message; }
}
async function loadBest11() {
  const ag = age() === "All" ? "U16" : age();
  $("b11Age").textContent = ag;
  let d;
  try { d = await api("/api/best11?age_group=" + ag); }
  catch (e) { $("best11List").innerHTML = `<li class="err">${esc(e.message)}</li>`; return; }
  $("best11Warnings").innerHTML = d.warnings.map(w => `<div class="warn">⚠ ${esc(w)}</div>`).join("");
  const flags = await api("/api/best11-flags?age_group=" + ag);
  $("best11Warnings").innerHTML += flags.map(f => `<div class="warn">⚠ ${esc(f.name)} — ${esc(f.flag)}</div>`).join("");
  $("best11List").innerHTML = d.players.map((p, i) =>
    `<li><b>${i + 1}. ${esc(p.player.name)}</b> (${esc(p.role)}) — ${esc(p.reason)}</li>`).join("");
}
async function searchAll() {
  const q = $("sq").value;
  const ac = await api("/api/academies/search?q=" + encodeURIComponent(q));
  $("academyResults").innerHTML = ac.map(a => `<div class="card"><b>${esc(a.name)}</b> — ${esc(a.location)}, ${esc(a.city)} · ${esc(a.age_groups)} · ${a.players} players</div>`).join("");
  let pl;
  try { pl = await api("/api/public/players?q=" + encodeURIComponent(q)); }
  catch (e) { $("publicPlayers").innerHTML = `<p class="err">${esc(e.message)}</p>`; return; }
  $("publicPlayers").innerHTML = "<h3>Players (public only)</h3><div class='tablewrap'><table><tr><th>Name</th><th>Age</th><th>Role</th><th>Runs</th><th>Avg</th><th>Wkts</th><th>Econ</th></tr>" +
    pl.slice(0, 20).map(x => `<tr><td>${esc(x.name)}</td><td>${esc(x.age_group)}</td><td>${esc(x.role)}</td><td>${x.stats.runs}</td><td>${x.stats.batting_avg}</td><td>${x.stats.wickets}</td><td>${x.stats.economy}</td><td><button onclick="starPlayer(${x.id})">⭐ Watch</button></td></tr>`).join("") + "</table></div>";
}
async function loadRequests() {
  // "To academy" is a name select, not a numeric id (#25).
  try {
    const ac = await api("/api/academies/search");
    const sel = $("r-to");
    if (sel) sel.innerHTML = ac.filter(a => a.id !== me.academy_id)
      .map(a => `<option value="${a.id}">${esc(a.name)} — ${esc(a.city)}</option>`).join("");
  } catch (e) { /* search failing must not block the requests list */ }
  const rec = await api("/api/match-requests?direction=received");
  const canRespond = r => r.status === "pending" && canSendRequest() && r.awaiting_academy_id === me.academy_id;
  const btns = r => canRespond(r)
    ? ` <button onclick="respondReq(${r.id},'accept')">Accept</button><button onclick="respondReq(${r.id},'reject')">Reject</button><button onclick="respondReq(${r.id},'propose','${r.proposed_date}')">Propose date</button>` : "";
  $("reqReceived").innerHTML = rec.map(r => `<div>${r.proposed_date} — from <b>${esc(r.other_academy)}</b> (${esc(r.format)}, ${esc(r.age_group)}) — <b>${esc(r.status)}</b>${btns(r)}</div>`).join("") || "None.";
  const sent = await api("/api/match-requests?direction=sent");
  $("reqSent").innerHTML = sent.map(r => `<div>${r.proposed_date} — to <b>${esc(r.other_academy)}</b> (${esc(r.format)}) — <b>${esc(r.status)}</b>${btns(r)}</div>`).join("") || "None.";
}
async function respondReq(id, action, currentDate) {
  try {
    const body = { action };
    if (action === "propose") {
      const d = prompt("New proposed date (YYYY-MM-DD):", currentDate || todayStr());
      if (!d) return;
      body.proposed_date = d;
    }
    await api(`/api/match-requests/${id}/respond`, { method: "POST", body: JSON.stringify(body) });
    loadRequests(); loadDashboard();
  } catch (e) { alert(e.message); }
}
async function sendRequest() {
  try {
    await api("/api/match-requests", { method: "POST", body: JSON.stringify({
      to_academy_id: +$("r-to").value, proposed_date: $("r-date").value,
      format: $("r-format").value, venue: $("r-venue").value, message: $("r-msg").value,
      age_group: age() === "All" ? "U16" : age() }) });
    $("reqMsg").textContent = "Request sent."; loadRequests();
  } catch (e) { $("reqMsg").textContent = e.message; }
}
async function loadFitness() {
  const p = await api("/api/players?age_group=" + (age() === "All" ? "" : age()));
  $("fitnessList").innerHTML = p.map(x => `<div class="card"><b>${esc(x.name)}</b> — ${esc(x.status)}${x.injury_type ? " (" + esc(x.injury_type) + ")" : ""}
    <br><select id="fit-${x.id}">${["Available", "Injured", "Recovering", "On Leave"].map(s => `<option${s === x.status ? " selected" : ""}>${s}</option>`).join("")}</select>
    <input id="fitr-${x.id}" placeholder="Reason / injury type">
    <input id="fite-${x.id}" type="date" title="Expected return">
    <button onclick="setFitness(${x.id})">Update</button></div>`).join("");
}
async function setFitness(id) {
  try {
    await api(`/api/players/${id}/fitness`, { method: "POST", body: JSON.stringify({
      status: $("fit-" + id).value, reason: $("fitr-" + id).value,
      expected_return_date: $("fite-" + id).value || null }) });
    loadFitness(); loadDashboard();
  } catch (e) { alert(e.message); }
}

// ---- Staff & Academy (Academy Head only) ----
async function loadStaff() {
  const a = await api("/api/academy");
  $("ac-name").value = a.name; $("ac-city").value = a.city;
  $("ac-location").value = a.location; $("ac-contact").value = a.contact || "";
  const staff = await api("/api/staff");
  $("staffList").innerHTML = staff.map(u => `<div>${esc(u.name)} — ${esc(u.email)} · <b>${esc(ROLE_LABELS[u.role] || u.role)}</b>
    ${u.role !== "academy_head" && u.id !== me.id
      ? ` <select id="role-${u.id}"><option value="head_coach"${u.role === "head_coach" ? " selected" : ""}>Head Coach</option><option value="assistant_coach"${u.role === "assistant_coach" ? " selected" : ""}>Assistant Coach</option><option value="manager"${u.role === "manager" ? " selected" : ""}>Manager</option></select>
        <button onclick="changeRole(${u.id})">Change Role</button>
        <button class="ghost" data-staff-id="${u.id}" data-staff-name="${esc(u.name)}" onclick="deleteStaffBtn(this)">Delete</button>`
      : ` <span class="muted">(Academy Head${u.id === me.id ? " — you" : ""})</span>`}</div>`).join("");
  // Invite form: pick the player by name, not by numeric id (#25).
  try {
    const players = await api("/api/players");
    const sel = $("inv-player");
    if (sel) sel.innerHTML = players.map(x => `<option value="${x.id}">${esc(x.name)} — ${esc(x.age_group)} ${esc(x.role)}</option>`).join("");
  } catch (e) { /* staff list must still show if players fail to load */ }
  const inv = await api("/api/invites");
  $("inviteList").innerHTML = inv.map(x => `<div><b>${esc(x.code)}</b> — ${esc(x.player_name)} (${esc(x.role)}) · ${x.used ? "USED" : "unused"} · ${x.created_at.slice(0, 10)} <button class="ghost" onclick="deleteInvite(${x.id})">Revoke</button></div>`).join("") || "No invite codes yet.";
}
async function saveAcademy() {
  try {
    await api("/api/academy", { method: "PUT", body: JSON.stringify({
      name: $("ac-name").value, city: $("ac-city").value,
      location: $("ac-location").value, contact: $("ac-contact").value }) });
    $("acMsg").textContent = "Academy settings saved."; $("acMsg").className = "ok";
    $("academyName").textContent = $("ac-name").value;
  } catch (e) { $("acMsg").textContent = e.message; $("acMsg").className = "err"; }
}
async function addStaff() {
  try {
    await api("/api/staff", { method: "POST", body: JSON.stringify({
      name: $("st-name").value, email: $("st-email").value,
      password: $("st-pass").value, role: $("st-role").value }) });
    $("stMsg").textContent = "Staff member added."; $("stMsg").className = "ok"; loadStaff();
  } catch (e) { $("stMsg").textContent = e.message; $("stMsg").className = "err"; }
}
async function changeRole(id) {
  try { await api(`/api/staff/${id}/role`, { method: "PUT", body: JSON.stringify({ role: $("role-" + id).value }) }); loadStaff(); }
  catch (e) { alert(e.message); }
}
async function deleteStaffBtn(el) {
  const id = el.dataset.staffId, name = el.dataset.staffName || "this staff member";
  if (!confirm("Delete staff member " + name + "?")) return;
  try { await api("/api/staff/" + id, { method: "DELETE" }); loadStaff(); }
  catch (e) { alert(e.message); }
}
async function createInvite() {
  try {
    const d = await api("/api/invites", { method: "POST", body: JSON.stringify({
      player_id: +$("inv-player").value, role: $("inv-role").value }) });
    $("invGenMsg").textContent = "Code: " + d.code + " — share link: " + d.link;
    $("invGenMsg").className = "ok"; loadStaff();
  } catch (e) { $("invGenMsg").textContent = e.message; $("invGenMsg").className = "err"; }
}
async function deleteInvite(id) { try { await api("/api/invites/" + id, { method: "DELETE" }); loadStaff(); } catch (e) { alert(e.message); } }

// ---- Complete build: add-on screens ----
async function loadCompareForm() {
  const p = await api(`/api/players?age_group=${age() === "All" ? "U16" : age()}`);
  const opts = p.map(x => `<option value="${x.id}">${esc(x.name)} — ${x.role}</option>`).join("");
  $("cmp-a").innerHTML = opts; $("cmp-b").innerHTML = opts;
  if (p[1]) $("cmp-b").value = p[1].id;
}
async function loadCompare() {
  try {
    const d = await api(`/api/compare?player1=${$("cmp-a").value}&player2=${$("cmp-b").value}`);
    $("compareOut").innerHTML = `<table><tr><th></th>${d.players.map(x => `<th>${esc(x.name)}</th>`).join("")}</tr>` +
      [["Runs", "runs"], ["Batting avg", "batting_avg"], ["Strike rate", "strike_rate"],
       ["Wickets", "wickets"], ["Economy", "economy"], ["Catches", "catches"],
       ["Form runs (last 5)", "form_runs_last5"], ["Form wkts (last 5)", "form_wickets_last5"]]
      .map(([label, k]) => `<tr><td>${label}</td>${d.players.map(x => `<td>${x.stats[k]}</td>`).join("")}</tr>`).join("") + "</table>";
  } catch (e) { $("compareOut").textContent = e.message; }
}
async function loadWatchlist() {
  const w = await api("/api/watchlist");
  $("watchlistOut").innerHTML = w.map(x => `<div class="card"><b>${esc(x.player.name)}</b> — ${x.player.age_group} ${x.player.role} · ${x.player.stats.runs} runs, avg ${x.player.stats.batting_avg} · ${x.player.stats.wickets} wkts <button onclick="removeWatch(${x.player.id})">Remove</button></div>`).join("") || "Watchlist is empty. Star a player from Search.";
}
async function removeWatch(id) { try { await api("/api/watchlist/" + id, { method: "DELETE" }); loadWatchlist(); } catch (e) { alert(e.message); } }
async function loadCalendar() {
  const ev = await api("/api/calendar");
  $("calendarOut").innerHTML = ev.map(e => `<div class="card"><b>${e.event_date}</b> — ${esc(e.title)} (${esc(e.event_type)}, ${esc(e.age_group)}) ${esc(e.venue || "")} ${esc(e.note || "")}</div>`).join("") || "No upcoming events.";
}
async function addEvent() {
  try {
    await api("/api/calendar-events", { method: "POST", body: JSON.stringify({ title: $("cal-title").value, event_type: $("cal-type").value, event_date: $("cal-date").value, venue: $("cal-venue").value, age_group: age() === "All" ? "U16" : age() }) });
    $("calMsg").textContent = "Event added."; loadCalendar();
  } catch (e) { $("calMsg").textContent = e.message; }
}
async function loadMissed() {
  const m = await api("/api/attendance/missed");
  $("missedOut").innerHTML = m.filter(x => x.flagged).map(x => `<div class="warn">⚠ ${esc(x.name)} — missed ${x.missed_practices} practices</div>`).join("") || "No one has missed 3+ practices.";
}
async function loadAttendanceForm() {
  const p = await api(`/api/players?age_group=${age() === "All" ? "U16" : age()}`);
  $("attForm").innerHTML = p.map(x => `<label style="display:block"><input type="checkbox" class="att" value="${x.id}" checked> ${esc(x.name)} — ${x.role} (${x.status})</label>`).join("");
  $("attSaveBtn").classList.remove("hidden");
}
async function saveAttendance() {
  try {
    const present = new Set([...document.querySelectorAll(".att:checked")].map(c => +c.value));
    const all = [...document.querySelectorAll(".att")].map(c => +c.value);
    await api("/api/attendance", { method: "POST", body: JSON.stringify({ date: $("att-date").value, session_type: $("att-type").value, session_name: $("att-name").value, records: all.map(id => ({ player_id: id, present: present.has(id) })) }) });
    loadMissed(); alert("Attendance saved.");
  } catch (e) { alert(e.message); }
}
async function loadTrials() {
  const t = await api("/api/trials");
  $("trialList").innerHTML = t.map(x => `<div class="card"><b>${esc(x.name)}</b> — ${esc(x.age_group)} ${esc(x.role)} · trial ${x.trial_date} · <b>${esc(x.status)}</b> ${esc(x.note || "")}
    ${x.status !== "Selected" ? `<button onclick="decideTrial(${x.id},'Selected')">Select</button>` : ""}
    ${x.status !== "Rejected" ? `<button onclick="decideTrial(${x.id},'Rejected')">Reject</button>` : ""}
    ${x.status === "Selected" && !x.converted_player_id ? `<button onclick="convertTrial(${x.id})">Convert to Player</button>` : ""}
    ${x.converted_player_id ? `<span>→ Player id ${x.converted_player_id}</span>` : ""}</div>`).join("") || "No trials yet.";
}
async function addTrial() {
  try {
    await api("/api/trials", { method: "POST", body: JSON.stringify({ name: $("tr-name").value, trial_date: $("tr-date").value, age_group: $("tr-age").value, role: $("tr-role").value, note: $("tr-note").value }) });
    $("trMsg").textContent = "Trial added."; loadTrials();
  } catch (e) { $("trMsg").textContent = e.message; }
}
async function decideTrial(id, status) { try { await api(`/api/trials/${id}/decision`, { method: "POST", body: JSON.stringify({ status }) }); loadTrials(); } catch (e) { alert(e.message); } }
async function convertTrial(id) { try { const d = await api(`/api/trials/${id}/convert`, { method: "POST" }); alert("Converted to player id " + d.player_id); loadTrials(); } catch (e) { alert(e.message); } }
async function loadAnnouncements() {
  const a = await api("/api/announcements");
  $("announceOut").innerHTML = a.map(x => `<div class="card"><b>${esc(x.title)}</b> <span class="muted">— ${esc(x.author)} · ${x.created_at.slice(0, 10)}</span><br>${esc(x.body)}</div>`).join("") || "No announcements yet.";
}
async function addAnnouncement() {
  try {
    await api("/api/announcements", { method: "POST", body: JSON.stringify({ title: $("an-title").value, body: $("an-body").value }) });
    $("anMsg").textContent = "Posted."; loadAnnouncements();
  } catch (e) { $("anMsg").textContent = e.message; }
}
async function loadLeaders() {
  let d;
  try { d = await api(`/api/leaderboards?month=${$("lb-month").value}&age_group=${age() === "All" ? "U16" : age()}`); }
  catch (e) { $("leadersOut").innerHTML = `<p class="err">${esc(e.message)}</p>`; return; }
  const sec = (t, rows, k) => `<div class="card"><h3>${t}</h3><ol>${rows.map(x => `<li>${esc(x.name)} — ${x[k]} (${x.matches} matches)</li>`).join("") || "<li>—</li>"}</ol></div>`;
  $("leadersOut").innerHTML = `<div class="grid3">${sec("Most Runs", d.most_runs, "runs")}${sec("Most Wickets", d.most_wickets, "wickets")}${sec("Best Fielders", d.best_fielders, "fielding")}</div>`;
}
async function loadNotifs() {
  const n = await api("/api/notifications");
  $("notifOut").innerHTML = n.map(x => `<div class="card" style="${x.is_read ? "opacity:.6" : ""}"><b>${esc(x.title)}</b> <span class="muted">${x.created_at.slice(0, 10)} · ${esc(x.kind)}</span><br>${esc(x.body)}</div>`).join("") || "No notifications.";
}
async function markAllRead() { try { await api("/api/notifications/read-all", { method: "POST" }); loadNotifs(); } catch (e) { alert(e.message); } }
async function loadAudit() {
  const a = await api("/api/audit-log?limit=50");
  $("auditOut").innerHTML = `<table><tr><th>When</th><th>Who</th><th>Action</th><th>Detail</th></tr>${a.map(x => `<tr><td>${x.created_at.slice(0, 19)}</td><td>${esc(x.user)}</td><td>${esc(x.action)}</td><td>${esc(x.detail)}</td></tr>`).join("")}</table>`;
}
async function loadNotes(id) {
  try {
    const n = await api(`/api/players/${id}/notes`);
    $("notesOut").innerHTML = "<h4>Coach notes (private)</h4>" + (n.map(x => `<div>• ${esc(x.note)}</div>`).join("") || "No notes yet.");
  } catch (e) { $("notesOut").innerHTML = `<p class="err">${esc(e.message)}</p>`; }
}
async function addNote(id) {
  try { await api(`/api/players/${id}/notes`, { method: "POST", body: JSON.stringify({ note: $("noteText").value }) }); loadNotes(id); }
  catch (e) { alert(e.message); }
}
async function loadFitTests(id) {
  try {
    const t = await api(`/api/players/${id}/fitness-tests`);
    $("fitTestsOut").innerHTML = "<h4>Fitness tests</h4>" + (t.map(x => `<div>${x.test_date}: ${esc(x.test_type)} — ${x.score} ${esc(x.unit)} ${esc(x.note || "")}</div>`).join("") || "No fitness tests yet.");
  } catch (e) { $("fitTestsOut").innerHTML = `<p class="err">${esc(e.message)}</p>`; }
}
async function addFitTest(id) {
  try { await api(`/api/players/${id}/fitness-tests`, { method: "POST", body: JSON.stringify({ test_date: $("ft-date").value, test_type: $("ft-type").value, score: parseFloat($("ft-score").value) }) }); loadFitTests(id); }
  catch (e) { alert(e.message); }
}
async function loadRehab(id) {
  try {
    const r = await api(`/api/players/${id}/rehab`);
    $("rehabOut").innerHTML = "<h4>Rehab tracker</h4>" + (r.map(x => `<div>${x.start_date}: <b>${esc(x.stage)}</b> — ${esc(x.injury_type)} (back ${x.expected_return_date || "TBC"}) ${esc(x.note || "")}</div>`).join("") || "No rehab records.");
  } catch (e) { $("rehabOut").innerHTML = `<p class="err">${esc(e.message)}</p>`; }
}
async function addRehab(id) {
  try { await api(`/api/players/${id}/rehab`, { method: "POST", body: JSON.stringify({ stage: $("rh-stage").value, start_date: $("rh-date").value }) }); loadRehab(id); }
  catch (e) { alert(e.message); }
}
async function uploadClip(id) {
  const f = $("clipFile").files[0];
  if (!f) { $("clipMsg").textContent = "Choose a video file first."; return; }
  const fd = new FormData(); fd.append("file", f);
  const r = await fetch(`/api/players/${id}/video`, { method: "POST", headers: { Authorization: "Bearer " + token }, body: fd });
  const d = await r.json().catch(() => ({}));
  $("clipMsg").textContent = r.ok ? "Clip uploaded: " + d.video_path : (d.detail || "Upload failed");
}
async function starPlayer(id) { try { await api("/api/watchlist", { method: "POST", body: JSON.stringify({ player_id: id }) }); alert("Added to watchlist."); } catch (e) { alert(e.message); } }

// Invite code from a shared link (?invite=CODE) pre-fills the signup form.
const _inv = new URLSearchParams(location.search).get("invite");
if (_inv && $("inv-code")) $("inv-code").value = _inv.toUpperCase();

// Auto-login if a token is already stored.
if (token) {
  api("/api/auth/me").then(d => enterApp(d)).catch(() => { token = ""; localStorage.removeItem("token"); });
}

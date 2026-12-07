/* Notification grouping prototype.
   Plays back one person's notifications on a fast clock and shows them grouped
   by app and by topic (topic groups come from engine/export.py).

   URL options: ?history=person-09 (which person), &speed=10 (real seconds per simulated hour)
*/
const Q = new URLSearchParams(location.search);
const PANES = ["app", "topic"];

const $ = id => document.getElementById(id);
const esc = s => String(s ?? "").replace(/[&<>"]/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
const reEsc = s => s.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");

const st = {
  index: null, history: null, items: [], shown: 0, sim: 0, timer: null,
  speed: Math.min(60, Math.max(1, Number(Q.get("speed")) || 10)),
  open: new Set(), why: new Set(), moved: new Set(), dismissed: new Set(), flagged: new Set(), overrides: {},
  flash: null, toast: null, loading: false,
};

/* ---------- small helpers ---------- */
const ampm = min => { const dayOffset = Math.floor(min / 1440), h = Math.floor(min / 60) % 24, m = Math.floor(min % 60); return `${dayOffset ? "Day " + (dayOffset + 1) + " · " : ""}${((h + 11) % 12) + 1}:${String(m).padStart(2, "0")} ${h < 12 ? "AM" : "PM"}`; };
function appColor(app) {  // stable color per app name (no brand logos)
  let h = 0; for (const c of app) h = (h * 31 + c.charCodeAt(0)) % 360;
  return `hsl(${h} 45% 42%)`;
}
const icon = app => `<span class="icon" style="background:${appColor(app)}" aria-hidden="true">${esc(app[0])}</span>`;
const CHEV = `<svg viewBox="0 0 24 24" aria-hidden="true"><path fill="currentColor" d="M7.4 8.6 12 13.2l4.6-4.6L18 10l-6 6-6-6z"/></svg>`;
const xp = (n, open) => `<span class="xp${open ? " open" : ""}">${n > 1 ? n : ""}${CHEV}</span>`;
const meta = (app, who, min) => `<span class="meta"><b>${esc(app)}</b>${who ? " · " + esc(who) : ""} · ${ampm(min)}</span>`;

const paneKey = (cond, id) => `${cond}|${id}`;

/* ---------- grouping for display ---------- */
function cards(cond) {
  const arrived = st.items.slice(0, st.shown).filter(n => !st.dismissed.has(paneKey(cond, n.id)));
  const key = n => cond === "app" ? "app:" + n.app : st.overrides[n.id] || (st.moved.has(n.id) ? "solo:" + n.id : "g:" + n.semantic.group);
  const groups = new Map();
  arrived.forEach(n => { const k = key(n); if (!groups.has(k)) groups.set(k, []); groups.get(k).push(n); });
  return [...groups].map(([k, list]) => ({ k, list, last: list.at(-1).idx })).sort((a, b) => b.last - a.last);
}
function groupTitle(list, key) {
  const original = list.filter(n => !key || key === "g:" + n.semantic.group);
  for (let i = original.length - 1; i >= 0; i--) if (original[i].semantic.group_title) return original[i].semantic.group_title;
  if (original.length) return original[0].title;
  return list[0].title;
}
function whyOf(list) {
  const terms = new Set(), people = new Set(), references = new Set();
  list.forEach(n => { const w = n.semantic.why; if (w) { w.terms.forEach(t => terms.add(t)); w.people.forEach(p => people.add(p)); (w.references || []).forEach(r => references.add(r)); } });
  return { terms: [...terms], people: [...people], references: [...references] };
}
function highlight(text, terms) {
  const words = terms.filter(t => t.length > 2).map(reEsc);
  if (!words.length) return esc(text);
  return String(text).split(new RegExp(`(\\b(?:${words.join("|")})[\\w'-]*)`, "gi"))
    .map((part, i) => i % 2 ? `<mark>${esc(part)}</mark>` : esc(part)).join("");
}

function moveButton(n) {
  return `<button class="mini" data-act="regroup" data-id="${esc(n.id)}" data-pane="topic">Move to…</button>`;
}

function restoreButton(n) {
  return `<button class="mini" data-act="back" data-id="${esc(n.id)}" data-pane="topic">Restore original group</button>`;
}

/* ---------- rendering ---------- */
function itemHTML(cond, n, opts = {}) {
  const flag = st.flagged.has(paneKey(cond, n.id));
  return `<div class="item">
    <div class="row">${icon(n.app)}${meta(n.app, n.sender, n.min)}${flag ? `<span class="flagdot" title="Flagged">★</span>` : ""}</div>
    <div class="txt"><b>${opts.terms ? highlight(n.title, opts.terms) : esc(n.title)}</b> ${opts.terms ? highlight(n.body, opts.terms) : esc(n.body)}</div>
    <div class="acts">
      ${cond === "topic" ? `<button class="mini" data-act="move" data-id="${n.id}" data-pane="${cond}">Not related</button>${moveButton(n)}${st.overrides[n.id] ? restoreButton(n) : ""}` : ""}
      <button class="mini${flag ? " on" : ""}" data-act="flag" data-id="${n.id}" data-pane="${cond}" aria-pressed="${flag}">${flag ? "Flagged" : "Flag"}</button>
      <button class="mini" data-act="dismiss" data-id="${n.id}" data-pane="${cond}">Dismiss</button>
    </div>
  </div>`;
}

function cardHTML(cond, c) {
  const ok = `${cond}|${c.k}`;
  const open = st.open.has(ok);
  const newest = c.list.at(-1);
  const flash = c.list.some(n => n.id === st.flash) ? " flash" : "";
  if (c.list.length === 1) {  // single notification
    const n = newest, flag = st.flagged.has(paneKey(cond, n.id)), moved = cond === "topic" && (st.moved.has(n.id) || st.overrides[n.id]);
    return `<div class="card${flash}">
      <button class="head" data-act="open" data-k="${esc(ok)}" data-pane="${cond}" aria-expanded="${open}">
        <div class="row">${icon(n.app)}${meta(n.app, n.sender, n.min)}${moved ? `<span class="tag">moved out</span>` : ""}${flag ? `<span class="flagdot">★</span>` : ""}</div>
        <div class="body">${n.title !== n.app ? `<span class="ttl">${esc(n.title)}</span>` : ""}<span class="txt">${esc(n.body)}</span></div>
      </button>
      ${open ? `<div class="acts">
        <button class="mini${flag ? " on" : ""}" data-act="flag" data-id="${n.id}" data-pane="${cond}" aria-pressed="${flag}">${flag ? "Flagged" : "Flag"}</button>
        <button class="mini" data-act="dismiss" data-id="${n.id}" data-pane="${cond}">Dismiss</button>
        ${cond === "topic" ? moveButton(n) : ""}
        ${moved ? restoreButton(n) : ""}
      </div>` : ""}
    </div>`;
  }
  // group card
  const apps = [...new Set(c.list.map(n => n.app))];
  const isTopic = cond === "topic";
  const title = isTopic ? groupTitle(c.list, c.k) : newest.app;
  const edited = isTopic && (c.list.some(n => st.overrides[n.id]) || st.items.some(n => (st.moved.has(n.id) || st.overrides[n.id]) && "g:" + n.semantic.group === c.k));
  const whyOpen = st.why.has(ok);
  const why = isTopic && whyOpen ? whyOf(c.list) : null;
  const joined = c.list.length > 1 && newest.id === st.flash;
  const flags = c.list.filter(n => st.flagged.has(paneKey(cond, n.id))).length;
  return `<div class="card${isTopic ? " topic" : ""}${flash}">
    <button class="head" data-act="open" data-k="${esc(ok)}" data-pane="${cond}" aria-expanded="${open}">
      <div class="row"><span class="icons">${apps.map(icon).join("")}</span>
        <span class="meta"><b>${isTopic ? (apps.length > 1 ? apps.length + " apps" : esc(apps[0])) : esc(newest.app)}</b> · ${ampm(newest.min)}</span>
        ${joined ? `<span class="tag">+1 joined</span>` : ""}${flags ? `<span class="flagdot">★${flags}</span>` : ""}${xp(c.list.length, open)}</div>
      <div class="body">${isTopic ? `<span class="gtitle">${esc(title)}</span>` : ""}
        ${open ? "" : [...c.list].reverse().slice(0, 2).map(n =>
          `<span class="line"><b>${esc(n.sender || n.title)}</b>${esc(n.body)}</span>`).join("")}
        ${!open && c.list.length > 2 ? `<span class="snip">+${c.list.length - 2} more</span>` : ""}${edited ? `<span class="snip">Manually edited group</span>` : ""}</div>
    </button>
    ${open ? `
      <div class="acts">
        ${isTopic ? `<button class="mini" data-act="why" data-k="${esc(ok)}" data-pane="${cond}" aria-expanded="${whyOpen}">${whyOpen ? "Hide why" : "Why grouped?"}</button>` : ""}
        <button class="mini" data-act="dgroup" data-k="${esc(c.k)}" data-pane="${cond}">Dismiss all</button>
      </div>
      ${why ? `<div class="why"><span>Signals recorded at automatic grouping time:</span>
        ${edited ? `<span>This group has been edited. These signals describe the original model decisions, not your corrections.</span>` : ""}
        <div class="chips">${why.terms.map(t => `<span class="chip">${esc(t)}</span>`).join("")}${why.people.map(p => `<span class="chip">👤 ${esc(p)}</span>`).join("")}${why.references.map(r => `<span class="chip">Reference: ${esc(r)}</span>`).join("")}</div>
        ${!why.terms.length && !why.people.length && !why.references.length ? `<span class="snip">Text similarity contributed; no shared words or sender cues were recorded.</span>` : ""}</div>` : ""}
      <div class="items">${[...c.list].reverse().map(n => itemHTML(cond, n, { terms: why?.terms })).join("")}</div>` : ""}
  </div>`;
}

function displayDate(dayOffset = 0) {
  // Calendar arithmetic in UTC keeps fictional dates independent of browser timezone/DST.
  const date = new Date(st.history.date + "T12:00:00Z");
  date.setUTCDate(date.getUTCDate() + dayOffset);
  return date.toLocaleDateString("en-US", { weekday: "long", month: "short", day: "numeric", timeZone: "UTC" });
}

function updateClock() {
  const t = ampm(st.sim);
  $("clock").textContent = `${st.shown} of ${st.items.length} received · ${t}`;
  document.querySelectorAll(".stime").forEach(el => el.textContent = t);
  document.querySelectorAll(".shadehead .date").forEach(el => el.textContent = displayDate(Math.floor(st.sim / 1440)));
}

function screenHTML(cond) {
  return `<div class="status"><span class="stime">--:--</span><span class="cam" aria-hidden="true"></span>
      <span class="sys" aria-label="5G, battery 87%">5G <svg width="22" height="12" viewBox="0 0 22 12" aria-hidden="true"><rect x="0.5" y="0.5" width="18" height="11" rx="3" fill="none" stroke="currentColor"/><rect x="2" y="2" width="14" height="8" rx="1.5" fill="currentColor"/><rect x="19.5" y="4" width="2" height="4" rx="1" fill="currentColor"/></svg></span></div>
    <div class="shadehead"><span class="date">${displayDate()}</span></div>
    <div class="sectionlbl">Notifications</div>
    <div class="list" id="list-${cond}" role="region" aria-label="${cond === "app" ? "App" : "Topic"} notifications" tabindex="0"></div>
    <div id="toast-${cond}"></div>`;
}

function render() {
  if (!st.history) return;
  const active = document.activeElement;
  const focus = active?.dataset?.act ? {...active.dataset} : null;
  updateClock();
  for (const cond of PANES) {
    const cs = cards(cond);
    const visible = cs.reduce((count, c) => count + c.list.length, 0);
    const grouped = cs.filter(c => c.list.length > 1).length;
    const standalone = cs.length - grouped;
    $(`${cond}-summary`).textContent = `${visible} notifications · ${grouped} grouped cards · ${standalone} single notifications · ${st.shown - visible} dismissed`;
    $(`${cond}-cards`).textContent = cs.length;
    $(`${cond}-cross`).textContent = cs.filter(c => new Set(c.list.map(n => n.app)).size > 1).length;
    $(`list-${cond}`).innerHTML = cs.length ? cs.map(c => cardHTML(cond, c)).join("") : `<div class="empty"><b>${st.shown ? "All caught up" : "A quieter place to start"}</b><p>${st.shown ? "Restart to restore this history’s notifications." : "Play the history or choose Show all to explore."}</p></div>`;
    const tt = st.toast && st.toast.pane === cond ? st.toast : null;
    $(`toast-${cond}`).innerHTML = tt ? `<div class="toast" role="status"><span>${esc(tt.msg)}</span>${tt.undo ? `<button data-act="undo" data-pane="${cond}">Undo</button>` : ""}</div>` : "";
  }
  if (focus) {
    const next = [...document.querySelectorAll("[data-act]")].find(el =>
      ["act", "pane", "k", "id"].every(k => el.dataset[k] === focus[k]));
    (next || document.querySelector(`#toast-${focus.pane} button`) || $(`list-${focus.pane}`))?.focus({preventScroll: true});
  }
  $("example").disabled = st.loading || !cards("topic").some(c => new Set(c.list.map(n => n.app)).size > 1);
}

let toastTimer;
function toast(pane, msg, undo) {
  st.toast = { pane, msg, undo };
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => { st.toast = null; render(); }, 10000);
}

/* ---------- actions ---------- */
document.addEventListener("click", e => {
  const b = e.target.closest("[data-act]"); if (!b) return;
  const { act, k, pane } = b.dataset, id = b.dataset.id;
  if (st.loading) return;
  const toggle = (set, key) => set.has(key) ? (set.delete(key), false) : (set.add(key), true);
  switch (act) {
    case "open": toggle(st.open, k); break;
    case "why": toggle(st.why, k); break;
    case "flag": toggle(st.flagged, paneKey(pane, id)); break;
    case "regroup": openMoveDialog(id); return;
    case "move": {
      const previous = st.overrides[id];
      delete st.overrides[id];
      st.moved.add(id);
      toast(pane, "Moved out of the group.", () => { st.moved.delete(id); if (previous) st.overrides[id] = previous; });
      break;
    }
    case "back": {
      const previous = st.overrides[id], wasMoved = st.moved.has(id);
      st.moved.delete(id); delete st.overrides[id];
      toast(pane, "Original group restored.", () => {
        if (previous) st.overrides[id] = previous;
        if (wasMoved) st.moved.add(id);
      });
      break;
    }
    case "dismiss":
      st.dismissed.add(paneKey(pane, id));
      toast(pane, "Notification dismissed.", () => { st.dismissed.delete(paneKey(pane, id)); });
      break;
    case "dgroup": {
      const ids = cards(pane).find(c => c.k === k)?.list.map(n => n.id) || [];
      ids.forEach(i => st.dismissed.add(paneKey(pane, i)));
      toast(pane, `Dismissed ${ids.length} notifications.`, () => { ids.forEach(i => st.dismissed.delete(paneKey(pane, i))); });
      break;
    }
    case "undo": if (st.toast?.undo) st.toast.undo(); st.toast = null; break;
    default: return;
  }
  st.flash = null;
  render();
});

/* ---------- replay clock ---------- */
function stop() { clearInterval(st.timer); st.timer = null; $("play").textContent = "Replay history"; }
function tick() {
  st.sim += 6 / st.speed;  // tick = 100 ms; speed = real seconds per simulated hour
  let arrived = null;
  while (st.shown < st.items.length && st.items[st.shown].min <= st.sim) arrived = st.items[st.shown++];
  if (arrived) st.flash = arrived.id;
  if (st.shown >= st.items.length) stop();
  if (arrived) render();
  else updateClock();
}
$("play").onclick = () => {
  if (st.timer) { stop(); return; }
  if (st.shown >= st.items.length) { reset(); render(); }
  $("play").textContent = "Pause";
  st.timer = setInterval(tick, 100);
};
$("showall").onclick = () => { stop(); st.shown = st.items.length; st.sim = st.items.at(-1)?.min ?? 0; st.flash = null; render(); };
$("restart").onclick = () => { stop(); reset(); render(); };
$("speed").onchange = e => { st.speed = +e.target.value; };
$("history").onchange = e => { stop(); loadHistory(e.target.value); };

function reset() {
  clearTimeout(toastTimer);
  ["open", "why", "moved", "dismissed", "flagged"].forEach(s => st[s].clear());
  st.overrides = {};
  st.shown = 0; st.flash = null; st.toast = null;
  st.sim = st.items.length ? st.items[0].min - 2 : 0;
}

/* ---------- loading ---------- */
let loadVersion = 0;
async function loadHistory(historyId) {
  const version = ++loadVersion;
  stop(); st.loading = true;
  $("comparison").inert = true;
  for (const id of ["play", "showall", "restart", "example"]) $(id).disabled = true;
  $("load-status").textContent = "Loading notifications…";
  try {
    const res = await fetch(`data/${encodeURIComponent(historyId)}.json`);
    if (!res.ok) throw new Error(`Data unavailable (${res.status})`);
    const history = await res.json();
    if (!Array.isArray(history.items) || !history.items.length) throw new Error("This history has no notification records.");
    if (version !== loadVersion) return;
    reset(); st.history = history;
    const first = history.items[0].timestamp;
    const origin = Date.parse(first.slice(0, 10) + "T00:00:00" + (first.slice(19) || ""));
    st.items = history.items.map((n, idx) => ({ ...n, idx, min: (Date.parse(n.timestamp) - origin) / 60000 }));
    const lastDay = Math.floor(st.items.at(-1).min / 1440);
    $("persona").textContent = `${st.history.persona} · ${st.items.length} fictional notifications · ${displayDate()}${lastDay ? " – " + displayDate(lastDay) : ""}`;
    for (const cond of PANES) $(`screen-${cond}`).innerHTML = screenHTML(cond);
    st.shown = st.items.length; st.sim = st.items.at(-1).min;
    $("load-status").textContent = "";
  } catch (e) {
    if (version !== loadVersion) return;
    $("load-status").textContent = `${e.message}. Choose another history or reload the page.`;
    if (st.history) $("history").value = st.history.history_id;
  } finally {
    if (version === loadVersion) {
      st.loading = false;
      $("comparison").inert = false;
      for (const id of ["play", "showall", "restart"]) $(id).disabled = !st.history;
      render();
    }
  }
}
async function init() {
  $("speed").value = String(st.speed);
  if (![...$("speed").options].some(o => o.value === String(st.speed))) $("speed").add(new Option(`1 hr = ${st.speed} s`, st.speed, true, true));
  try {
    const res = await fetch("data/index.json");
    if (!res.ok) throw new Error("Dataset index unavailable");
    st.index = await res.json();
    for (const d of st.index.histories) $("history").add(new Option(`${d.history_id} · ${d.persona}${" · " + d.split}`, d.history_id));
    const requested = Q.get("history") || "person-09";
    const start = st.index.histories.some(d => d.history_id === requested) ? requested : "person-09";
    $("history").value = start;
    await loadHistory(start);
  } catch (e) {
    $("load-status").textContent = "Could not load the dataset. Run python3 -m http.server 8000 from the project folder and open http://localhost:8000/prototype/.";
  }
}
$("example").onclick = () => {
  stop();
  const candidates = cards("topic").filter(c => new Set(c.list.map(n => n.app)).size > 1);
  const example = candidates.sort((a, b) => b.list.length - a.list.length)[0];
  if (!example) return;
  st.open.add(`topic|${example.k}`);
  const apps = [...new Set(example.list.map(n => n.app))];
  apps.forEach(app => st.open.add(`app|app:${app}`));
 
  render();
  for (const [pane, key] of [["topic", `topic|${example.k}`], ["app", `app|app:${apps[0]}`]]) {
    const head = [...$(`list-${pane}`).querySelectorAll("[data-act='open']")].find(el => el.dataset.k === key);
    if (head) $(`list-${pane}`).scrollTop += head.getBoundingClientRect().top - $(`list-${pane}`).getBoundingClientRect().top - 8;
  }
  $("comparison").scrollIntoView({block: "start"});
};
let moveId = null;
function openMoveDialog(id) {
  stop();
  moveId = id;
  const options = cards("topic").filter(c => !c.list.some(n => n.id === id));
  $("move-target").replaceChildren(...options.map(c => new Option(`${groupTitle(c.list, c.k)} · ${c.list.length} item${c.list.length === 1 ? "" : "s"}`, c.k)));
  if (!options.length) { toast("topic", "There are no other visible groups to move to."); render(); return; }
  $("move-dialog").showModal();
}
$("move-cancel").onclick = () => $("move-dialog").close();
$("move-form").onsubmit = e => {
  e.preventDefault();
  const id = moveId, target = $("move-target").value;
  if (!id || !cards("topic").some(c => c.k === target && !c.list.some(n => n.id === id))) return;
  const previous = st.overrides[id], wasMoved = st.moved.has(id);
  st.moved.delete(id); st.overrides[id] = target;
 
  $("move-dialog").close();
  toast("topic", "Notification moved to the selected group.", () => {
    delete st.overrides[id]; if (previous) st.overrides[id] = previous;
    if (wasMoved) st.moved.add(id);
   
  });
  render();
};
init();

// Core: API client, state, router, UI primitives. No framework, no build step.
export const state = { me: null, structure: null, campus: null, token: null, sb: null, config: { auth: "local" } };

// ───────── formatting ─────────
const ESC = { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" };
export const e = (v) => (v === null || v === undefined ? "" : String(v).replace(/[&<>"']/g, (c) => ESC[c]));
export const money = (n) => `${state.me?.school?.currency || "Rs"} ${Math.round(Number(n) || 0).toLocaleString("en-PK")}`;
export const num = (n) => (Number(n) || 0).toLocaleString("en-PK");
export const pctf = (v) => (v === null || v === undefined ? "—" : `${Math.round(v * 10) / 10}%`);
const MON = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
export const MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"];
export function parseDate(s) { if (!s) return null; const [y, m, d] = s.slice(0, 10).split("-").map(Number); return new Date(y, m - 1, d); }
export function fdate(s, opts = {}) {
  const d = typeof s === "string" ? parseDate(s) : s; if (!d) return "—";
  const base = `${d.getDate()} ${MON[d.getMonth()]}`;
  return opts.year === false ? base : `${base} ${d.getFullYear()}`;
}
export function fday(s) { const d = parseDate(s); return d ? d.toLocaleDateString("en-GB", { weekday: "short", day: "numeric", month: "short" }) : "—"; }
export function iso(d = new Date()) { return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`; }
export const today = () => iso();
export const thisMonth = () => today().slice(0, 7);
export function monthLabel(p) { if (!p) return ""; const [y, m] = p.split("-").map(Number); return `${MONTHS[m - 1]} ${y}`; }
export function shiftMonth(p, k) { let [y, m] = p.split("-").map(Number); m += k; while (m < 1) { m += 12; y--; } while (m > 12) { m -= 12; y++; } return `${y}-${String(m).padStart(2, "0")}`; }
export function ago(s) {
  const d = new Date(s); const mins = Math.round((Date.now() - d) / 60000);
  if (mins < 1) return "just now"; if (mins < 60) return `${mins} min ago`;
  const h = Math.round(mins / 60); if (h < 24) return `${h} h ago`;
  const days = Math.round(h / 24); return days < 7 ? `${days} d ago` : fdate(s.slice(0, 10));
}
export const initials = (n) => (n || "?").split(/\s+/).filter(Boolean).slice(0, 2).map((w) => w[0]).join("").toUpperCase();
export const debounce = (fn, ms = 250) => { let t; return (...a) => { clearTimeout(t); t = setTimeout(() => fn(...a), ms); }; };

// ───────── icons (stroke, 24px grid) ─────────
const P = {
  home: '<path d="M3 10.5 12 3l9 7.5"/><path d="M5 9.5V20h5v-6h4v6h5V9.5"/>',
  users: '<circle cx="9" cy="8" r="3.5"/><path d="M2.5 20c.8-3.6 3.4-5.5 6.5-5.5s5.7 1.9 6.5 5.5"/><path d="M16 4.6a3.5 3.5 0 0 1 0 6.8M18 14.8c2 .7 3.2 2.5 3.6 5.2"/>',
  userplus: '<circle cx="9" cy="8" r="3.5"/><path d="M2.5 20c.8-3.6 3.4-5.5 6.5-5.5s5.7 1.9 6.5 5.5M19 8v6M16 11h6"/>',
  check: '<path d="m5 12.5 4.5 4.5L19 7.5"/>',
  checksq: '<rect x="3.5" y="3.5" width="17" height="17" rx="4"/><path d="m8 12 3 3 5-6"/>',
  calendar: '<rect x="3.5" y="5" width="17" height="15.5" rx="3"/><path d="M3.5 10h17M8 3v4M16 3v4"/>',
  book: '<path d="M4 5.5A2.5 2.5 0 0 1 6.5 3H20v15H6.5A2.5 2.5 0 0 0 4 20.5z"/><path d="M4 20.5A2.5 2.5 0 0 1 6.5 18H20v3H6.5"/>',
  clipboard: '<rect x="5" y="4" width="14" height="17" rx="3"/><path d="M9 4V3h6v1M9 10h6M9 14h6M9 18h3"/>',
  award: '<circle cx="12" cy="9" r="5.5"/><path d="m8.5 13.5-1.5 7.5 5-2.5 5 2.5-1.5-7.5"/>',
  wallet: '<rect x="3" y="6" width="18" height="14" rx="3"/><path d="M3 10h18M16 15h2"/><path d="M6 6V5a2 2 0 0 1 2-2h9"/>',
  receipt: '<path d="M6 3h12v18l-3-2-3 2-3-2-3 2z"/><path d="M9 8h6M9 12h6M9 16h3"/>',
  trend: '<path d="m3 17 6-6 4 4 8-8"/><path d="M15 7h6v6"/>',
  briefcase: '<rect x="3" y="7" width="18" height="13" rx="3"/><path d="M8 7V5a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2M3 13h18"/>',
  bell: '<path d="M6 16V11a6 6 0 1 1 12 0v5l1.5 2h-15z"/><path d="M10 20a2 2 0 0 0 4 0"/>',
  settings: '<circle cx="12" cy="12" r="3"/><path d="M12 2.5v3M12 18.5v3M4.2 4.2l2.1 2.1M17.7 17.7l2.1 2.1M2.5 12h3M18.5 12h3M4.2 19.8l2.1-2.1M17.7 6.3l2.1-2.1"/>',
  search: '<circle cx="11" cy="11" r="7"/><path d="m20 20-4-4"/>',
  sparkle: '<path d="M12 3c.6 4.2 2.8 6.4 7 7-4.2.6-6.4 2.8-7 7-.6-4.2-2.8-6.4-7-7 4.2-.6 6.4-2.8 7-7z"/><path d="M19 15c.3 1.6 1.1 2.4 2.5 2.6-1.4.3-2.2 1.1-2.5 2.7-.3-1.6-1.1-2.4-2.5-2.7 1.4-.2 2.2-1 2.5-2.6z"/>',
  logout: '<path d="M15 4h3a2 2 0 0 1 2 2v12a2 2 0 0 1-2 2h-3M10 16l-4-4 4-4M6 12h10"/>',
  plus: '<path d="M12 5v14M5 12h14"/>',
  chev: '<path d="m9 6 6 6-6 6"/>', chevl: '<path d="m15 6-6 6 6 6"/>',
  x: '<path d="M6 6l12 12M18 6 6 18"/>',
  printer: '<path d="M7 9V3h10v6"/><rect x="3" y="9" width="18" height="8" rx="2.5"/><path d="M7 14h10v7H7z"/>',
  download: '<path d="M12 4v11M7 10.5l5 5 5-5M4 20h16"/>', upload: '<path d="M12 20V9M7 13.5l5-5 5 5M4 4h16"/>',
  alert: '<path d="M12 3 2.5 20h19z"/><path d="M12 10v4M12 17.5v.5"/>',
  clock: '<circle cx="12" cy="12" r="8.5"/><path d="M12 7.5V12l3 2"/>',
  phone: '<path d="M5 3h4l2 5-2.5 1.5a11 11 0 0 0 6 6L16 13l5 2v4a2 2 0 0 1-2 2A16 16 0 0 1 3 5a2 2 0 0 1 2-2z"/>',
  file: '<path d="M6 3h8l5 5v13H6z"/><path d="M14 3v5h5"/>',
  menu: '<path d="M4 7h16M4 12h16M4 17h16"/>',
  edit: '<path d="M4 20h4L19 9l-4-4L4 16z"/><path d="m13.5 6.5 4 4"/>',
  trash: '<path d="M4 7h16M10 11v6M14 11v6M6 7l1 13h10l1-13M9 7V4h6v3"/>',
  megaphone: '<path d="M3 10v4h3l8 5V5L6 10z"/><path d="M18 9a4 4 0 0 1 0 6"/>',
  layers: '<path d="m12 3 9 5-9 5-9-5z"/><path d="m3 13 9 5 9-5"/>',
  grid: '<rect x="3.5" y="3.5" width="7" height="7" rx="2"/><rect x="13.5" y="3.5" width="7" height="7" rx="2"/><rect x="3.5" y="13.5" width="7" height="7" rx="2"/><rect x="13.5" y="13.5" width="7" height="7" rx="2"/>',
  heart: '<path d="M12 20s-7.5-4.6-7.5-10.2A4.3 4.3 0 0 1 12 7a4.3 4.3 0 0 1 7.5 2.8C19.5 15.4 12 20 12 20z"/>',
  key: '<circle cx="8" cy="15" r="4"/><path d="m11 12 9-9M17 6l3 3"/>',
  shield: '<path d="M12 3 4.5 6v6c0 4.5 3.2 7.8 7.5 9 4.3-1.2 7.5-4.5 7.5-9V6z"/><path d="m9 12 2 2 4-4"/>',
  inbox: '<path d="M3 13h5l1.5 3h5l1.5-3h5"/><path d="M5 5h14l2 8v6H3v-6z"/>',
  star: '<path d="M12 2.5 14.2 7l4.5-2.2-1.4 4.8 4.7 2.4-4.7 2.4 1.4 4.8L14.2 17 12 21.5 9.8 17l-4.5 2.2 1.4-4.8L2 12l4.7-2.4-1.4-4.8L9.8 7z"/>',
  refresh: '<path d="M20 11a8 8 0 0 0-14.5-4.5L4 8M4 4v4h4M4 13a8 8 0 0 0 14.5 4.5L20 16M20 20v-4h-4"/>',
  door: '<path d="M14 3H6v18h8M14 3l5 2v14l-5 2z"/><path d="M11 12h.5"/>',
};
export const icon = (name, cls = "") => `<svg class="${cls}" width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">${P[name] || P.star}</svg>`;
export const logoMark = (size = 22) => `<svg width="${size}" height="${size}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linejoin="round"><path d="M12 2.5 14.2 7l4.5-2.2-1.4 4.8 4.7 2.4-4.7 2.4 1.4 4.8L14.2 17 12 21.5 9.8 17l-4.5 2.2 1.4-4.8L2 12l4.7-2.4-1.4-4.8L9.8 7z"/><circle cx="12" cy="12" r="3.2"/></svg>`;

// ───────── API ─────────
export class ApiError extends Error { constructor(msg, status, data) { super(msg); this.status = status; this.data = data; } }
export async function api(path, { method = "GET", body, raw = false, form } = {}) {
  const headers = {};
  // Supabase mode: always send the current (auto-refreshed) Supabase access token.
  let tok = state.token;
  if (state.sb) { try { tok = (await state.sb.auth.getSession()).data.session?.access_token || null; } catch { tok = null; } }
  if (tok) headers.Authorization = `Bearer ${tok}`;
  if (state.campus) headers["X-Campus"] = String(state.campus);
  let payload;
  if (form) payload = form;
  else if (body !== undefined) { headers["Content-Type"] = "application/json"; payload = JSON.stringify(body); }
  let res;
  try { res = await fetch(`/api${path}`, { method, headers, body: payload }); }
  catch { throw new ApiError("Can't reach the server. Check your connection and try again.", 0); }
  if (raw && res.ok) return res;
  let data = null;
  const text = await res.text();
  try { data = text ? JSON.parse(text) : null; } catch { data = text; }
  if (!res.ok) {
    if (res.status === 401 && tok) { signOut(true); }
    let msg = data?.detail ?? data;
    if (msg && typeof msg === "object") msg = msg.message || JSON.stringify(msg);
    if (!msg || typeof msg !== "string" || msg.startsWith("<")) msg = res.status >= 500 ? "Something went wrong on the server. Please try again." : `Request failed (${res.status}).`;
    const err = new ApiError(msg, res.status, data?.detail);
    err.code = data?.detail?.code || null;
    // approval was withdrawn mid-session (suspended, unlinked…): show the account screen
    if (res.status === 403 && err.code?.startsWith("account_") && state.me) window.dispatchEvent(new CustomEvent("account-blocked"));
    throw err;
  }
  return data;
}
export function setToken(t) { state.token = t; try { t ? localStorage.setItem("alshams.token", t) : localStorage.removeItem("alshams.token"); } catch {} }
export async function signOut(expired = false) {
  setToken(null); state.me = null; state.structure = null;
  if (state.sb) { try { await state.sb.auth.signOut({ scope: "local" }); } catch {} }
  else api("/auth/logout", { method: "POST" }).catch(() => {});
  if (expired) sessionStorage.setItem("alshams.expired", "1");
  location.hash = "#/"; location.reload();
}
export async function loadStructure(force = false) {
  if (!state.structure || force) state.structure = await api("/structure");
  return state.structure;
}
export async function download(path, filename) {
  const res = await api(path, { raw: true });
  const blob = await res.blob();
  const a = Object.assign(document.createElement("a"), { href: URL.createObjectURL(blob), download: filename });
  document.body.append(a); a.click(); a.remove(); setTimeout(() => URL.revokeObjectURL(a.href), 2000);
}

// ───────── router ─────────
const routes = [];
export function route(pattern, view, opts = {}) {
  const keys = [];
  const rx = new RegExp("^" + pattern.replace(/:(\w+)/g, (_, k) => { keys.push(k); return "([^/]+)"; }) + "/?$");
  routes.push({ rx, keys, view, ...opts });
}
export function parseHash() {
  const h = location.hash.slice(1) || "/";
  const [path, qs] = h.split("?");
  return { path: path || "/", query: Object.fromEntries(new URLSearchParams(qs || "")) };
}
export function match(path) {
  for (const r of routes) { const mt = path.match(r.rx); if (mt) return { r, params: Object.fromEntries(r.keys.map((k, i) => [k, decodeURIComponent(mt[i + 1])])) }; }
  return null;
}
export const go = (h) => { if (location.hash === h) window.dispatchEvent(new HashChangeEvent("hashchange")); else location.hash = h; };
export function setQuery(patch) {
  const { path, query } = parseHash();
  const q = new URLSearchParams({ ...query, ...patch });
  for (const [k, v] of [...q]) if (v === "" || v === "null" || v === "undefined") q.delete(k);
  history.replaceState(null, "", `#${path}${q.toString() ? "?" + q : ""}`);
}

// ───────── DOM helpers ─────────
export const $ = (sel, root = document) => root.querySelector(sel);
export const $$ = (sel, root = document) => [...root.querySelectorAll(sel)];
export function on(root, event, selector, fn) {
  root.addEventListener(event, (ev) => { const t = ev.target.closest(selector); if (t && root.contains(t)) fn(ev, t); });
}
// Dropdown menus live on <body> with fixed position, so a card with rounded/clipped
// corners can never cut them off. Opens below the button, or above if there's no room.
export function placeMenu(btn, m) {
  document.body.append(m);
  m.style.position = "fixed"; m.style.top = "0"; m.style.left = "0"; m.style.right = "auto";
  const r = btn.getBoundingClientRect(), w = m.offsetWidth, h = m.offsetHeight, gap = 8;
  const left = Math.max(8, Math.min(r.right - w, window.innerWidth - w - 8));
  const below = r.bottom + gap, above = r.top - gap - h;
  const top = below + h <= window.innerHeight - 8 || above < 8 ? Math.min(below, Math.max(8, window.innerHeight - h - 8)) : above;
  m.style.left = `${left}px`; m.style.top = `${top}px`;
  const close = () => { m.remove(); window.removeEventListener("scroll", close, true); window.removeEventListener("resize", close); window.removeEventListener("hashchange", close); };
  window.addEventListener("scroll", close, true); window.addEventListener("resize", close); window.addEventListener("hashchange", close);
  return close;
}
export async function busy(btn, fn) {
  if (!btn || btn.classList.contains("busy")) return;
  btn.classList.add("busy"); btn.disabled = true;
  try { return await fn(); }
  catch (err) { toast(err.message || String(err), "error"); }
  finally { btn.classList.remove("busy"); btn.disabled = false; }
}

// ───────── toast, modal, confirm ─────────
export function toast(msg, type = "ok") {
  let box = $(".toasts"); if (!box) { box = document.createElement("div"); box.className = "toasts"; document.body.append(box); }
  const t = document.createElement("div");
  t.className = `toast ${type}`; t.innerHTML = `${icon(type === "error" ? "alert" : "check")}<span>${e(msg)}</span>`;
  box.append(t); setTimeout(() => { t.style.transition = "opacity .3s"; t.style.opacity = 0; setTimeout(() => t.remove(), 300); }, type === "error" ? 5200 : 3000);
}
export function modal({ title, sub = "", body = "", foot = "", wide = false, onClose } = {}) {
  const ov = document.createElement("div");
  ov.className = "overlay";
  ov.innerHTML = `<div class="modal ${wide ? "wide" : ""}" role="dialog" aria-modal="true">
    <div class="modal-head"><div><h2>${e(title)}</h2>${sub ? `<p>${sub}</p>` : ""}</div><button class="icon-btn" data-close aria-label="Close">${icon("x")}</button></div>
    <div class="modal-body">${body}</div>${foot ? `<div class="modal-foot">${foot}</div>` : ""}</div>`;
  let dirty = false;
  const close = (force = false) => {
    if (!force && dirty && !window.confirm("Close without saving your changes?")) return;
    ov.remove(); document.removeEventListener("keydown", esc); onClose?.();
  };
  const esc = (ev) => { if (ev.key === "Escape") close(); };
  ov.addEventListener("mousedown", (ev) => { if (ev.target === ov) close(); });
  ov.addEventListener("input", () => { dirty = true; });
  on(ov, "click", "[data-close]", () => close());
  document.addEventListener("keydown", esc);
  document.body.append(ov);
  setTimeout(() => $("input:not([type=hidden]):not([type=checkbox]), select, textarea", ov)?.focus(), 30);
  return { el: ov, close: () => close(true) };
}
// Permanent delete of a person entered by mistake: ask the server what would go, refuse
// with the reason if the record must be kept, otherwise require the exact name.
export async function deleteFlow({ checkUrl, deleteUrl, what, alternative, done }) {
  const c = await api(checkUrl);
  if (!c.can_delete) {
    modal({ title: `Can't delete ${c.name}`, sub: e(`${what} records with ${c.blockers.join(", ")} must be kept for the school's accounts and history.`),
      body: `<div class="notice-bar">${icon("shield")}<div>${e(alternative)}</div></div>`, foot: `<button class="btn primary" data-close>OK</button>` });
    return;
  }
  const items = Object.entries(c.removes);
  const m = modal({ title: `Delete ${c.name} permanently?`, sub: "Use this only for a record entered by mistake. It can't be undone.",
    body: `${items.length ? `<p class="muted">This also removes:</p><ul style="margin:6px 0 14px 18px">${items.map(([k, v]) => `<li>${k === "login" ? "their login" : `${v} ${e(v === 1 ? k.replace(/s( \(|$)/, "$1") : k)}`}</li>`).join("")}</ul>` : ""}
      <label class="field"><span>Type <b>${e(c.name)}</b> to confirm</span><input class="input" id="del-name" autocomplete="off"></label>`,
    foot: `<button class="btn" data-close>Cancel</button><button class="btn danger" id="del-go">Delete permanently</button>` });
  const btn = m.el.querySelector("#del-go");
  btn.onclick = () => busy(btn, async () => {
    const typed = m.el.querySelector("#del-name").value;
    if (typed.trim().toLowerCase().replace(/\s+/g, " ") !== c.name.trim().toLowerCase().replace(/\s+/g, " ")) { toast("The name doesn't match.", "error"); return; }
    await api(deleteUrl, { method: "POST", body: { confirm_name: typed } });
    m.close(); toast(`${c.name} deleted.`); done?.();
  });
}
export function confirmBox(message, { title = "Are you sure?", ok = "Confirm", danger = false, input = null } = {}) {
  return new Promise((resolve) => {
    const m = modal({ title, sub: e(message),
      body: input ? `<label class="field"><span>${e(input)}</span><input class="input" id="cb-in" required></label>` : "",
      foot: `<button class="btn" data-close>Cancel</button><button class="btn ${danger ? "danger" : "primary"}" id="cb-ok">${e(ok)}</button>`,
      onClose: () => resolve(false) });
    $("#cb-ok", m.el).onclick = () => {
      if (input) { const v = $("#cb-in", m.el).value.trim(); if (v.length < 3) { $("#cb-in", m.el).classList.add("invalid"); return; } resolve(v); m.close(); return; }
      resolve(true); m.close();   // resolve first: closing fires onClose → resolve(false)
    };
  });
}

// ───────── forms ─────────
// field: {name, label, type, options:[[value,label]], required, value, full, hint, min, max, placeholder}
export function fieldHtml(f) {
  const v = f.value ?? "";
  const req = f.required ? "required" : "";
  const label = `<span>${e(f.label)}${f.required ? " <i>*</i>" : ""}</span>`;
  const cls = `field ${f.full ? "full" : ""}`;
  const hint = f.hint ? `<small class="hint">${f.hint}</small>` : "";
  if (f.type === "checkbox") return `<label class="check ${f.full ? "full" : ""}"><input type="checkbox" name="${f.name}" ${v ? "checked" : ""}> ${e(f.label)}</label>`;
  if (f.type === "select") return `<label class="${cls}">${label}<select class="input" name="${f.name}" ${req}>${f.placeholder !== undefined ? `<option value="">${e(f.placeholder)}</option>` : ""}${(f.options || []).map(([ov, ol]) => `<option value="${e(ov)}" ${String(ov) === String(v) ? "selected" : ""}>${e(ol)}</option>`).join("")}</select>${hint}</label>`;
  if (f.type === "textarea") return `<label class="${cls}">${label}<textarea class="input" name="${f.name}" ${req} placeholder="${e(f.placeholder || "")}">${e(v)}</textarea>${hint}</label>`;
  if (f.type === "html") return `<div class="${cls}">${f.html}</div>`;
  return `<label class="${cls}">${label}<input class="input" name="${f.name}" type="${f.type || "text"}" value="${e(v)}" ${req} ${f.min !== undefined ? `min="${f.min}"` : ""} ${f.max !== undefined ? `max="${f.max}"` : ""} ${f.type === "number" ? 'step="any" inputmode="numeric"' : ""} placeholder="${e(f.placeholder || "")}" autocomplete="off">${hint}</label>`;
}
export function readForm(form, fields) {
  const out = {};
  for (const f of fields) {
    if (!f.name || f.type === "html") continue;
    const el = form.elements[f.name]; if (!el) continue;
    if (f.type === "checkbox") { out[f.name] = el.checked; continue; }
    let v = el.value.trim();
    if (f.type === "number") v = v === "" ? (f.required ? NaN : null) : Number(v);
    else if (v === "" && (f.type === "date" || f.type === "select" || f.nullable)) v = null;
    if (f.cast === "int" && v !== null && v !== "") v = Number(v);
    out[f.name] = v;
  }
  return out;
}
export function formModal({ title, sub, fields, submit, ok = "Save", wide = false, columns = 2, onOpen }) {
  const m = modal({ title, sub, wide,
    body: `<form class="${columns === 2 ? "form-grid" : "stack"}" novalidate>${fields.map(fieldHtml).join("")}</form>`,
    foot: `<button class="btn" data-close>Cancel</button><button class="btn primary" id="fm-ok">${e(ok)}</button>` });
  const form = $("form", m.el);
  const doSubmit = async () => {
    let bad = false;
    for (const f of fields) {
      const el = form.elements[f.name];
      if (!el || f.type === "checkbox") continue;
      const invalid = (f.required && !el.value.trim()) || (f.type === "number" && el.value && isNaN(Number(el.value))) ||
        (f.min !== undefined && el.value !== "" && f.type === "number" && Number(el.value) < f.min);
      el.classList.toggle("invalid", !!invalid); if (invalid) bad = true;
    }
    if (bad) { toast("Please fill in the highlighted fields.", "error"); return; }
    await busy($("#fm-ok", m.el), async () => { const res = await submit(readForm(form, fields), form); if (res !== false) m.close(); });
  };
  $("#fm-ok", m.el).onclick = doSubmit;
  form.addEventListener("submit", (ev) => { ev.preventDefault(); doSubmit(); });
  form.addEventListener("keydown", (ev) => { if (ev.key === "Enter" && ev.target.tagName === "INPUT") { ev.preventDefault(); doSubmit(); } });
  onOpen?.(form, m);
  return m;
}

// ───────── components ─────────
export const badge = (txt, cls) => `<span class="badge ${e(cls ?? txt)}">${e(txt)}</span>`;
export function avatar(name, photo, cls = "") { return `<div class="avatar ${cls}">${photo ? `<img src="${e(photo)}" alt="">` : e(initials(name))}</div>`; }
export function empty(title, text = "", action = "", ic = "inbox") {
  return `<div class="empty"><div class="em-icon">${icon(ic)}</div><b>${e(title)}</b><p>${text}</p>${action ? `<div class="mt">${action}</div>` : ""}</div>`;
}
export function kpi({ label, value, sub = "", ic = "star", tone = "" }) {
  return `<div class="card lift kpi"><div class="kpi-icon ${tone}">${icon(ic)}</div><div class="grow"><label>${e(label)}</label><div class="val">${value}</div>${sub ? `<div class="sub">${sub}</div>` : ""}</div></div>`;
}
export function bar(p, cls = "") { const v = Math.max(0, Math.min(100, Number(p) || 0)); return `<div class="bar ${cls}"><i style="width:${v}%"></i></div>`; }
export function skeleton(n = 3) { return `<div class="loading-page">${'<div class="skeleton" style="height:96px"></div>'.repeat(n)}</div>`; }
export function errorBox(err, retry = true) {
  return `<div class="card">${empty("Couldn't load this page", e(err.message || err), retry ? `<button class="btn" onclick="location.reload()">${icon("refresh")} Try again</button>` : "", "alert")}</div>`;
}
// cols: [{key,label,num,render,cls}]
export function table(cols, rows, { click, foot, emptyText = "Nothing here yet." } = {}) {
  if (!rows.length) return empty(emptyText);
  return `<div class="table-wrap"><table class="t"><thead><tr>${cols.map((c) => `<th class="${c.num ? "num" : ""}">${e(c.label)}</th>`).join("")}</tr></thead>
  <tbody>${rows.map((r, i) => `<tr ${click && click(r, i) ? `class="click" data-href="${e(click(r, i))}"` : ""}>${cols.map((c) => `<td class="${c.num ? "num" : ""} ${c.cls || ""}">${c.render ? c.render(r, i) : e(r[c.key])}</td>`).join("")}</tr>`).join("")}</tbody>
  ${foot ? `<tfoot><tr>${foot}</tr></tfoot>` : ""}</table></div>`;
}
export function bindRowLinks(root) { on(root, "click", "tr[data-href]", (ev, tr) => { if (!tr.dataset.href || ev.target.closest("a,button,input,select,label")) return; go(tr.dataset.href); }); }

// charts — soft gradient SVG, no libraries
export function barChart(data, { height = 180, fmt = num, gold = false } = {}) {
  if (!data.length) return empty("No data yet");
  const max = Math.max(...data.map((d) => d.value || 0), 1);
  const w = 100 / data.length;
  const id = "g" + Math.random().toString(36).slice(2, 7);
  return `<svg viewBox="0 0 100 ${height / 3}" preserveAspectRatio="none" style="width:100%;height:${height}px;overflow:visible">
    <defs><linearGradient id="${id}" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="${gold ? "#e8cf8d" : "#238a6a"}"/><stop offset="1" stop-color="${gold ? "#b48a32" : "#0e4a38"}"/></linearGradient></defs>
    ${data.map((d, i) => { const h = ((d.value || 0) / max) * (height / 3 - 8); return `<rect x="${i * w + w * 0.18}" y="${height / 3 - h}" width="${w * 0.64}" height="${Math.max(h, 0.4)}" rx="1.2" fill="url(#${id})"><title>${e(d.label)}: ${e(fmt(d.value))}</title></rect>`; }).join("")}
  </svg><div class="row between" style="font-size:11.5px;color:var(--muted);margin-top:6px">${data.map((d) => `<span style="flex:1;text-align:center">${e(d.label)}</span>`).join("")}</div>`;
}
export function areaChart(data, { height = 150, max = null, fmt = (v) => v } = {}) {
  const pts = data.filter((d) => d.value !== null && d.value !== undefined);
  if (pts.length < 2) return empty("Not enough data yet", "", "", "trend");
  const hi = max ?? Math.max(...pts.map((d) => d.value)); const lo = Math.min(...pts.map((d) => d.value), hi - 1);
  const W = 300, H = 90, pad = 4;
  const xy = pts.map((d, i) => [pad + (i / (pts.length - 1)) * (W - pad * 2), H - pad - ((d.value - lo) / (hi - lo || 1)) * (H - pad * 2 - 8)]);
  const line = xy.map((p, i) => `${i ? "L" : "M"}${p[0].toFixed(1)},${p[1].toFixed(1)}`).join(" ");
  const id = "a" + Math.random().toString(36).slice(2, 7);
  const last = xy[xy.length - 1];
  return `<svg viewBox="0 0 ${W} ${H}" style="width:100%;height:${height}px" preserveAspectRatio="none">
    <defs><linearGradient id="${id}" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#c7a04a" stop-opacity=".35"/><stop offset="1" stop-color="#c7a04a" stop-opacity="0"/></linearGradient></defs>
    <path d="${line} L${last[0]},${H} L${xy[0][0]},${H} Z" fill="url(#${id})"/>
    <path d="${line}" fill="none" stroke="#135c46" stroke-width="2" vector-effect="non-scaling-stroke" stroke-linejoin="round"/>
    <circle cx="${last[0]}" cy="${last[1]}" r="3.5" fill="#c7a04a" stroke="#fff" stroke-width="1.5" vector-effect="non-scaling-stroke"/>
  </svg><div class="row between" style="font-size:11.5px;color:var(--muted)"><span>${e(pts[0].label)}</span><span>${e(pts[pts.length - 1].label)} · <b style="color:var(--green-900)">${e(fmt(pts[pts.length - 1].value))}</b></span></div>`;
}
export function ring(p, { size = 92, label } = {}) {
  const r = size / 2 - 8, c = 2 * Math.PI * r, v = Math.max(0, Math.min(100, Number(p) || 0));
  const id = "r" + Math.random().toString(36).slice(2, 7);
  return `<div class="ring" style="width:${size}px;height:${size}px"><svg width="${size}" height="${size}"><defs><linearGradient id="${id}"><stop offset="0" stop-color="#e8cf8d"/><stop offset="1" stop-color="#135c46"/></linearGradient></defs>
    <circle cx="${size / 2}" cy="${size / 2}" r="${r}" stroke="#f1ebdc" stroke-width="9" fill="none"/>
    <circle cx="${size / 2}" cy="${size / 2}" r="${r}" stroke="url(#${id})" stroke-width="9" fill="none" stroke-linecap="round" stroke-dasharray="${(c * v) / 100} ${c}"/></svg><b>${label ?? (p === null || p === undefined ? "—" : Math.round(v) + "%")}</b></div>`;
}

// ───────── option builders from /structure ─────────
export function sectionOptions(selected, { all = false } = {}) {
  const s = state.structure; if (!s) return "";
  const multiCampus = (state.me?.campuses?.length || 0) > 1 && !state.campus;
  const camp = Object.fromEntries((state.me?.campuses || []).map((c) => [c.id, c.name]));
  return (all ? `<option value="">All classes</option>` : "") + s.classes.map((c) => c.sections.length ? `<optgroup label="${e(c.name)}${multiCampus ? " · " + e(camp[c.campus_id] || "") : ""}">${c.sections.map((x) => `<option value="${x.id}" ${String(x.id) === String(selected) ? "selected" : ""}>${e(x.label)}</option>`).join("")}</optgroup>` : "").join("");
}
export const allSections = () => (state.structure?.classes || []).flatMap((c) => c.sections.map((s) => ({ ...s, class_id: c.id, class_name: c.name, campus_id: c.campus_id })));
export const sectionLabel = (id) => allSections().find((s) => String(s.id) === String(id))?.label || "";
export const subjectName = (id) => state.structure?.subjects.find((s) => s.id === Number(id))?.name || "";
export const role = () => state.me?.user.role;
export const sbMode = () => state.me?.auth === "supabase";   // accounts managed by Supabase Auth
export const isRole = (...r) => r.includes(role());

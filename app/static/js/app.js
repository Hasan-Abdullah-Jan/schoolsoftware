import { $, $$, api, debounce, e, go, icon, isRole, loadStructure, logoMark, match, modal, on, parseHash, role,
  setToken, signOut, skeleton, placeMenu, state, toast, errorBox, busy, avatar, today, table, money, pctf } from "./core.js";
import { googleLogo } from "./auth.js";
import "./views/home.js";
import "./views/students.js";
import "./views/attendance.js";
import "./views/academics.js";
import "./views/exams.js";
import "./views/fees.js";
import "./views/finance.js";
import "./views/people.js";
import "./views/comms.js";
import "./views/settings.js";
import "./views/portal.js";
import "./views/print.js";
import "./views/records.js";
import "./views/office.js";

const root = document.getElementById("app");

const NAV = {
  principal: [
    ["", [["#/", "home", "Today"], ["#/insights", "sparkle", "Insights"]]],
    ["Daily", [["#/attendance", "checksq", "Attendance"], ["#/leave", "door", "Leave requests", "leave"], ["#/messages", "phone", "Parent messages"], ["#/notices", "megaphone", "Notices", "notices"]]],
    ["People", [["#/students", "users", "Students"], ["#/records", "clipboard", "Student records"], ["#/admissions", "userplus", "Admissions"], ["#/certificates", "award", "Certificates"], ["#/staff", "briefcase", "Staff"]]],
    ["Academics", [["#/classes", "layers", "Classes & subjects"], ["#/timetable", "grid", "Timetable"], ["#/homework", "book", "Homework"], ["#/exams", "award", "Exams & results"]]],
    ["Money", [["#/fees", "wallet", "Fees"], ["#/finance", "trend", "Finance"]]],
    ["System", [["#/settings", "settings", "Settings"], ["#/settings?tab=users", "shield", "Users & approvals", "registrations"]]],
  ],
  accountant: [
    ["", [["#/", "home", "Today"]]],
    ["Money", [["#/fees", "wallet", "Fees"], ["#/finance", "trend", "Cash book & expenses"]]],
    ["People", [["#/students", "users", "Students"], ["#/records", "clipboard", "Student records"], ["#/admissions", "userplus", "Admissions"]]],
    ["Daily", [["#/messages", "phone", "Parent messages"], ["#/notices", "megaphone", "Notices", "notices"], ["#/leave", "door", "My leave"]]],
  ],
  teacher: [
    ["", [["#/", "home", "My day"]]],
    ["Classroom", [["#/attendance", "checksq", "Attendance"], ["#/homework", "book", "Homework"], ["#/exams", "award", "Marks & results"], ["#/timetable", "grid", "Timetable"]]],
    ["People", [["#/students", "users", "My students"]]],
    ["Daily", [["#/messages", "phone", "Parent messages"], ["#/notices", "megaphone", "Notices", "notices"], ["#/leave", "door", "Leave"]]],
  ],
  student: [
    ["", [["#/", "home", "Home"]]],
    ["Learning", [["#/timetable", "grid", "Timetable"], ["#/homework", "book", "Homework"], ["#/datesheet", "calendar", "Date sheet"], ["#/results", "award", "Results"], ["#/my-attendance", "checksq", "Attendance"]]],
    ["Family", [["#/my-fees", "wallet", "Fees"], ["#/notices", "megaphone", "Notices", "notices"], ["#/leave", "door", "Apply for leave"]]],
  ],
};
const ROLE_LABEL = { principal: "Principal", accountant: "Accountant", teacher: "Teacher", student: "Student · Family" };

// ───────── auth screens ─────────
async function renderLogin(notice = "") {
  let status = { demo: false, demo_logins: [], school: { name: "AlShams" } };
  try { status = await api("/status"); } catch {}
  if (status.setup_needed) return renderSetup(status);
  const gBtn = status.google ? `<a class="btn lg block" href="/api/auth/google/start" style="background:#fff">${googleLogo()} Continue with Google</a>
    <div class="row" style="gap:10px;margin:14px 0 0;color:var(--muted);font-size:12px"><span class="grow" style="height:1px;background:var(--line)"></span>or<span class="grow" style="height:1px;background:var(--line)"></span></div>` : "";
  const expired = sessionStorage.getItem("alshams.expired"); sessionStorage.removeItem("alshams.expired");
  root.innerHTML = `<div class="auth">
    <div class="auth-art"><div class="pattern"></div><div class="orb o1"></div><div class="orb o2"></div>
      <div class="brand" style="padding:0"><div class="brand-mark">${status.school.logo ? `<img src="${e(status.school.logo)}" alt="">` : logoMark()}</div><div><b>${e(status.school.name)}</b><span>SCHOOL OS</span></div></div>
      <div><h1>Run your whole school from <em>one calm place.</em></h1>
        <p>Attendance in seconds, fees without errors, results that explain themselves — for principals, teachers, students and families.</p>
        <div class="feature-list"><div>${icon("checksq")} One-tap attendance with absence follow-up</div><div>${icon("wallet")} Vouchers, receipts and dues that always add up</div><div>${icon("sparkle")} Early alerts — with the evidence behind them</div></div></div>
      <small style="color:rgba(232,207,141,.7)">بِسْمِ اللهِ الرَّحْمٰنِ الرَّحِيْمِ</small></div>
    <div class="auth-form"><div class="auth-card">
      <span class="eyebrow">Welcome back</span><h2>Sign in</h2><p class="muted mt-s">Staff use their email. Students and parents use the admission number.</p>
      ${expired ? `<div class="notice-bar mt">${icon("clock")} Your session ended — please sign in again.</div>` : ""}
      ${notice}
      ${gBtn ? `<div class="mt">${gBtn}</div>` : ""}
      <form id="login" class="stack mt" novalidate>
        <label class="field"><span>Email or admission no.</span><input class="input" name="username" autocomplete="username" required></label>
        <label class="field"><span>Password</span><input class="input" name="password" type="password" autocomplete="current-password" required></label>
        <button class="btn primary lg block" id="login-btn">Sign in</button>
      </form>
      ${status.demo ? `<div class="mt"><div class="row between"><b style="font-size:13px">Explore the demo school</b><small>one click</small></div>
        <div class="demo-grid">${status.demo_logins.map((d) => `<button class="demo-btn" data-u="${e(d.username)}" data-p="${e(d.password)}"><b>${e(d.label)}</b><small>${e(d.username)}</small></button>`).join("")}</div></div>` : ""}
    </div></div></div>`;
  const form = $("#login");
  const doLogin = (u, p, btn) => busy(btn, async () => {
    const r = await api("/auth/login", { method: "POST", body: { username: u, password: p } });
    setToken(r.token); await boot();
  });
  form.addEventListener("submit", (ev) => {
    ev.preventDefault();
    const u = form.username.value.trim(), p = form.password.value;
    if (!u || !p) { toast("Enter your username and password.", "error"); return; }
    doLogin(u, p, $("#login-btn"));
  });
  on(root, "click", ".demo-btn", (ev, b) => { form.username.value = b.dataset.u; form.password.value = b.dataset.p; doLogin(b.dataset.u, b.dataset.p, b); });
  form.username.focus();
}

function renderSetup(status = {}) {
  const y = new Date().getMonth() >= 3 ? new Date().getFullYear() : new Date().getFullYear() - 1;
  root.innerHTML = `<div class="auth"><div class="auth-art"><div class="pattern"></div><div class="orb o1"></div>
    <div class="brand" style="padding:0"><div class="brand-mark">${logoMark()}</div><div><b>AlShams School OS</b><span>FIRST-TIME SETUP</span></div></div>
    <div><h1>Let's set up <em>your school.</em></h1><p>It takes a minute. You can add classes, staff and students right after — or import them from Excel.</p></div><span></span></div>
    <div class="auth-form"><div class="auth-card"><span class="eyebrow">Step 1 of 1</span><h2>Create your school</h2>
      <form id="setup" class="stack mt" novalidate>
        <label class="field"><span>School name</span><input class="input" name="school_name" required placeholder="AlShams School System"></label>
        <label class="field"><span>Main campus name</span><input class="input" name="campus_name" value="Main Campus" required></label>
        <label class="field"><span>Your name (principal)</span><input class="input" name="principal_name" required></label>
        <label class="field"><span>Your email (login)</span><input class="input" name="email" type="email" required></label>
        <label class="field"><span>Password</span><input class="input" name="password" type="password" minlength="8" required><small class="hint">At least 8 characters.</small></label>
        <label class="field"><span>Academic year starts</span><input class="input" name="year_start" type="date" value="${y}-04-01" required></label>
        ${status.setup_code ? `<label class="field"><span>Setup code</span><input class="input" name="setup_code" type="password" autocomplete="off" required><small class="hint">The SETUP_CODE secret you added in Cloudflare. It stops anyone else from claiming your school.</small></label>` : ""}
        <button class="btn primary lg block" id="setup-btn">Create school</button>
      </form>
      <div class="notice-bar mt">${icon("sparkle")}<div class="grow">Just looking around? <b>Load a demo school</b> with students, fees and results.</div><button class="btn sm gold" id="demo-btn">Load demo</button></div>
    </div></div></div>`;
  const f = $("#setup");
  f.addEventListener("submit", (ev) => {
    ev.preventDefault();
    const body = Object.fromEntries(new FormData(f));
    if (Object.values(body).some((v) => !String(v).trim())) return toast("Please fill in every field.", "error");
    if (body.password.length < 8) return toast("Password must be at least 8 characters.", "error");
    busy($("#setup-btn"), async () => { const r = await api("/setup", { method: "POST", body }); setToken(r.token); await boot(); toast("Your school is ready. Start by adding classes."); go("#/classes"); });
  });
  $("#demo-btn").onclick = (ev) => busy(ev.currentTarget, async () => {
    if (status.setup_code && !f.setup_code.value.trim()) { f.setup_code.focus(); return toast("Enter the setup code first.", "error"); }
    await api("/setup/demo", { method: "POST", body: { setup_code: f.setup_code ? f.setup_code.value : "" } });
    await renderLogin(); toast("Demo school loaded. Pick a role to explore.");
  });
}

// ───────── shell ─────────
function navHtml() {
  const groups = NAV[role()] || [];
  return groups.map(([g, items]) => `${g ? `<div class="nav-group">${g}</div>` : ""}${items.map(([href, ic, label, key]) =>
    `<a href="${href}" data-nav="${href}">${icon(ic)}<span>${label}</span>${key ? `<span class="count" data-count="${key}" hidden></span>` : ""}</a>`).join("")}`).join("");
}

function renderShell() {
  const me = state.me;
  const campusSel = me.user.campus_id === null && me.campuses.length > 1 && isRole("principal", "accountant")
    ? `<select class="input sm" id="campus" style="width:auto;height:42px;border-radius:13px"><option value="">All campuses</option>${me.campuses.map((c) => `<option value="${c.id}" ${String(state.campus) === String(c.id) ? "selected" : ""}>${e(c.name)}</option>`).join("")}</select>` : "";
  root.innerHTML = `<div class="shell">
    <aside class="sidebar"><div class="pattern"></div>
      <div class="brand"><div class="brand-mark">${me.school.logo ? `<img src="${e(me.school.logo)}" alt="">` : logoMark()}</div><div><b>${e(me.school.name)}</b><span>${e(me.year?.name || "")} · SCHOOL OS</span></div></div>
      <nav class="nav">${navHtml()}</nav>
      <div class="side-foot">${me.school.demo ? "Demo school · data resets on preview" : "Signed in as " + e(me.user.username)}</div>
    </aside>
    <div class="main">
      <header class="topbar">
        <button class="icon-btn menu-btn" id="menu-btn" aria-label="Menu">${icon("menu")}</button>
        <button class="search-trigger" id="search-btn">${icon("search")}<span>${role() === "student" ? "Ask about homework, exams, fees…" : "Search students, or ask a question…"}</span><kbd>Ctrl K</kbd></button>
        <div class="top-right">${campusSel}
          <a class="icon-btn" href="#/notices" aria-label="Notices">${icon("bell")}<span class="dot" id="bell-dot" hidden></span></a>
          <div style="position:relative"><button class="user-chip" id="user-btn">${avatar(me.user.name, me.student?.photo)}<span class="uc-text"><b>${e(me.user.name)}</b><small>${ROLE_LABEL[role()]}</small></span></button></div>
        </div>
      </header>
      <main class="content" id="view"></main>
    </div></div>`;
  $("#menu-btn").onclick = () => $(".shell").classList.toggle("nav-open");
  $(".shell").addEventListener("click", (ev) => { if (ev.target === $(".shell")) $(".shell").classList.remove("nav-open"); });
  $("#search-btn").onclick = () => openPalette();
  $("#campus")?.addEventListener("change", async (ev) => {
    state.campus = ev.target.value || null;
    try { state.campus ? localStorage.setItem("alshams.campus", state.campus) : localStorage.removeItem("alshams.campus"); } catch {}
    await loadStructure(true); render();
  });
  $("#user-btn").onclick = (ev) => userMenu(ev.currentTarget);
  refreshCounts();
}

function userMenu(btn) {
  const old = $(".menu"); if (old) { old.remove(); return; }
  const m = document.createElement("div"); m.className = "menu";
  m.innerHTML = `<div style="padding:10px 12px 8px"><b>${e(state.me.user.name)}</b><br><small>${e(state.me.user.username)}</small></div>
    <a href="#/account">${icon("key")} My account & password</a>
    ${isRole("principal") ? `<a href="#/settings">${icon("settings")} School settings</a>` : ""}
    <button id="signout">${icon("logout")} Sign out</button>`;
  placeMenu(btn, m);
  $("#signout", m).onclick = () => signOut();
  setTimeout(() => document.addEventListener("click", function h(ev) { if (!m.contains(ev.target)) { m.remove(); document.removeEventListener("click", h); } }), 0);
  on(m, "click", "a", () => m.remove());
}

export async function refreshCounts() {
  try {
    const { count } = await api("/announcements/unread");
    const b = $('[data-count="notices"]'); if (b) { b.hidden = !count; b.textContent = count; }
    const d = $("#bell-dot"); if (d) d.hidden = !count;
    if (isRole("principal", "teacher")) {
      const leave = await api("/leave?status=pending");
      const n = leave.filter((l) => isRole("principal") || l.kind === "student").length;
      const lb = $('[data-count="leave"]'); if (lb) { lb.hidden = !n; lb.textContent = n; }
    }
    if (state.me?.account?.can_manage_accounts) {
      const regs = await api("/admin/registrations?status=pending");
      const rb = $('[data-count="registrations"]'); if (rb) { rb.hidden = !regs.length; rb.textContent = regs.length; }
    }
  } catch {}
}

// ───────── command palette: search + ask ─────────
const SUGGEST = {
  principal: ["Students with fees above 20k", "Who is absent today?", "Lowest attendance this month", "Students at risk", "Collection this month", "Expenses last month", "Class toppers", "Classes not marked today", "Birthdays this week"],
  accountant: ["Students with fees above 10k", "Collection today", "Collection this month", "Expenses this month"],
  teacher: ["Who is absent today?", "Students at risk", "Lowest attendance this month", "Class toppers", "Birthdays this week"],
  student: ["When is the next exam?", "What homework is due?", "My attendance", "Are any fees due?", "Latest results"],
};
const PAGES = () => (NAV[role()] || []).flatMap(([, items]) => items.map(([href, ic, label]) => ({ href, ic, label })));

export function openPalette(initial = "") {
  if ($(".palette")) return;
  const ov = document.createElement("div"); ov.className = "overlay";
  ov.innerHTML = `<div class="palette"><div class="palette-input">${icon("search")}<input id="pal-q" placeholder="${role() === "student" ? "Ask a question…" : "Search a name, admission no., phone — or ask a question"}" autocomplete="off"><kbd>Esc</kbd></div><div id="pal-ans"></div><div class="palette-list" id="pal-list"></div></div>`;
  document.body.append(ov);
  const input = $("#pal-q", ov), list = $("#pal-list", ov), ans = $("#pal-ans", ov);
  let items = [], sel = 0;
  const close = () => { ov.remove(); document.removeEventListener("keydown", key); };
  const paint = (groups) => {
    items = groups.flatMap((g) => g.items);
    let i = 0;
    list.innerHTML = groups.filter((g) => g.items.length).map((g) => `<div class="grp">${g.title}</div>${g.items.map((it) => `<div class="pal-item ${i === sel ? "sel" : ""}" data-i="${i++}">${icon(it.ic || "chev")}<span>${e(it.title)}</span>${it.sub ? `<small>${e(it.sub)}</small>` : ""}</div>`).join("")}`).join("") || `<div class="empty" style="padding:24px">Press Enter to ask “${e(input.value)}”</div>`;
  };
  const base = () => {
    const q = input.value.trim().toLowerCase();
    return [
      { title: "Ask", items: SUGGEST[role()].filter((s) => !q || s.toLowerCase().includes(q)).slice(0, 5).map((s) => ({ title: s, ic: "sparkle", ask: s })) },
      { title: "Go to", items: PAGES().filter((p) => !q || p.label.toLowerCase().includes(q)).slice(0, 6).map((p) => ({ title: p.label, ic: p.ic, href: p.href })) },
    ];
  };
  const runSearch = debounce(async () => {
    const q = input.value.trim(); sel = 0;
    if (q.length < 2 || role() === "student") { paint(base()); return; }
    let found = [];
    try { found = await api(`/search?q=${encodeURIComponent(q)}`); } catch {}
    paint([{ title: "Records", items: found.map((r) => ({ title: r.title, sub: r.subtitle, href: r.href, ic: r.type === "student" ? "users" : r.type === "staff" ? "briefcase" : "receipt" })) },
      { title: "Ask", items: [{ title: `Ask: “${q}”`, ic: "sparkle", ask: q }] }, ...base().slice(1)]);
  }, 180);
  const ask = async (q) => {
    input.value = q;
    ans.innerHTML = `<div class="ask-answer"><div class="skeleton" style="height:18px;width:60%"></div></div>`;
    try {
      const r = await api(`/ask?q=${encodeURIComponent(q)}`);
      ans.innerHTML = `<div class="ask-answer"><div class="row">${icon("sparkle")}<b>${e(r.answer)}</b></div>
        ${r.rows.length ? `<div class="mt-s"><a class="btn sm" href="#/ask?q=${encodeURIComponent(q)}" id="pal-full">Open full answer ${icon("chev")}</a></div>` : ""}</div>`;
      $("#pal-full", ans)?.addEventListener("click", close);
    } catch (err) { ans.innerHTML = `<div class="ask-answer">${e(err.message)}</div>`; }
  };
  const choose = (it) => { if (!it) { if (input.value.trim()) ask(input.value.trim()); return; } if (it.ask) return ask(it.ask); close(); go(it.href); };
  const key = (ev) => {
    if (ev.key === "Escape") close();
    else if (ev.key === "ArrowDown") { sel = Math.min(sel + 1, items.length - 1); $$(".pal-item", list).forEach((x) => x.classList.toggle("sel", +x.dataset.i === sel)); ev.preventDefault(); }
    else if (ev.key === "ArrowUp") { sel = Math.max(sel - 1, 0); $$(".pal-item", list).forEach((x) => x.classList.toggle("sel", +x.dataset.i === sel)); ev.preventDefault(); }
    else if (ev.key === "Enter") { ev.preventDefault(); choose(items[sel]); }
  };
  document.addEventListener("keydown", key);
  ov.addEventListener("mousedown", (ev) => { if (ev.target === ov) close(); });
  on(list, "click", ".pal-item", (ev, el) => choose(items[+el.dataset.i]));
  input.addEventListener("input", runSearch);
  input.value = initial; paint(base()); input.focus();
  if (initial) ask(initial);
}
document.addEventListener("keydown", (ev) => {
  if ((ev.ctrlKey || ev.metaKey) && ev.key.toLowerCase() === "k" && state.me) { ev.preventDefault(); openPalette(); }
});

// ───────── rendering ─────────
let renderSeq = 0;
export async function render() {
  if (!state.me) return;
  const { path, query } = parseHash();
  const m = match(path);
  if (m?.r.print) { document.body.classList.add("printing"); root.innerHTML = `<div id="view">${skeleton(2)}</div>`; }
  else {
    document.body.classList.remove("printing");
    if (!$(".shell")) renderShell();
    $(".shell").classList.remove("nav-open");
    $$("[data-nav]").forEach((a) => { const h = a.dataset.nav.slice(1); a.classList.toggle("active", h === "/" ? path === "/" : path === h || path.startsWith(h + "/")); });
  }
  // fresh element per render so event listeners never pile up
  const old = $("#view"); const view = old.cloneNode(false); old.replaceWith(view);
  if (!m) { view.innerHTML = `<div class="card">${e("")}${'<div class="empty"><div class="em-icon">' + icon("alert") + '</div><b>Page not found</b><p>That link doesn\'t lead anywhere.</p><div class="mt"><a class="btn" href="#/">Go home</a></div></div>'}</div>`; return; }
  if (m.r.roles && !m.r.roles.includes(role())) { view.innerHTML = `<div class="card"><div class="empty"><div class="em-icon">${icon("shield")}</div><b>Not available for your role</b><p>Ask the principal if you need access.</p><div class="mt"><a class="btn" href="#/">Go home</a></div></div></div>`; return; }
  const seq = ++renderSeq;
  view.innerHTML = skeleton(3);
  window.scrollTo(0, 0);
  try {
    const out = await m.r.view({ params: m.params, query, el: view, isCurrent: () => seq === renderSeq });
    if (seq !== renderSeq) return;
    if (typeof out === "string") view.innerHTML = out;
    view.classList.remove("content"); void view.offsetWidth; if (!m.r.print) view.classList.add("content");
  } catch (err) {
    if (seq === renderSeq) view.innerHTML = errorBox(err);
    console.error(err);
  }
}

async function boot() {
  try { state.campus = localStorage.getItem("alshams.campus"); } catch {}
  try { state.config = await api("/config"); } catch { state.config = { auth: "local" }; }
  if (state.config.auth === "supabase") return bootSupabase();
  const qs = new URLSearchParams(location.search);
  if (qs.has("google")) {
    const was = qs.get("google");
    history.replaceState(null, "", location.pathname + location.hash);
    if (was === "off") return renderLogin(`<div class="notice-bar mt">${icon("alert")} Google sign-in is not set up for this school yet.</div>`);
    let r;
    try { r = await api("/auth/google/finish", { method: "POST" }); } catch (err) { r = { status: "error", message: err.message }; }
    if (r.status === "ok") { setToken(r.token); return enterApp(); }
    if (r.status === "pending") return renderLogin(`<div class="notice-bar mt">${icon("clock")}<div><b>Request sent.</b> ${e(r.email)} is waiting for the principal to link it to your school account. Try again after they approve it.</div></div>`);
    if (r.status === "rejected") return renderLogin(`<div class="notice-bar mt">${icon("alert")}<div>${e(r.email)} was not approved for this school. Please contact the school office.</div></div>`);
    return renderLogin(`<div class="notice-bar mt">${icon("alert")} ${e(r.message || "Google sign-in failed.")}</div>`);
  }
  try { state.token = localStorage.getItem("alshams.token"); } catch {}
  if (!state.token) return renderLogin();
  return enterApp();
}

async function schoolInfo() {
  try { return (await api("/status")).school; } catch { return { name: "School" }; }
}

// Supabase mode: session → account status → portal. The server decides approval and role.
async function bootSupabase() {
  const A = await import("./auth.js");
  try { await A.initSupabase(state.config); }
  catch (err) { root.innerHTML = `<div style="max-width:520px;margin:15vh auto">${errorBox(err)}</div>`; return; }
  const school = await schoolInfo();
  const params = new URLSearchParams(location.search);
  const { data } = await state.sb.auth.getSession();          // also completes ?code= links (email confirm, reset, Google)
  const recovering = params.get("recovery") === "1";
  A.cleanUrl();
  if (!data.session) return A.renderSupabaseLogin(root, state.config, school, "signin");
  if (recovering) return A.renderNewPassword(root, school);
  state.sb.auth.onAuthStateChange((event) => { if (event === "SIGNED_OUT" && state.me) location.reload(); });
  let acc;
  try { acc = await api("/account"); }
  catch (err) {
    if (err.status === 401) return A.renderSupabaseLogin(root, state.config, school, "signin");
    if (err.status === 404) return A.renderAccountGate(root, school, null, "account_missing");
    root.innerHTML = `<div style="max-width:520px;margin:15vh auto">${errorBox(err)}</div>`; return;
  }
  if (acc.status !== "active") return A.renderAccountGate(root, school, acc);
  window.addEventListener("account-blocked", () => location.reload());
  return enterApp(async (err) => (err.code?.startsWith("account_") ? A.renderAccountGate(root, school, acc, err.code) : null));
}

async function enterApp(onBlocked = null) {
  try {
    state.me = await api("/me");
    if (state.me.user.campus_id) state.campus = null;
    await loadStructure();
  } catch (err) {
    if (onBlocked && err.status === 403 && (await onBlocked(err)) !== null) return;
    if (err.status === 401 || err.status === 403) { setToken(null); return renderLogin(); }
    root.innerHTML = `<div style="max-width:520px;margin:15vh auto">${errorBox(err)}</div>`;
    return;
  }
  document.title = `${state.me.school.name} · School OS`;
  root.innerHTML = "";
  await render();
  if (state.me.user.must_change_password && !location.hash.startsWith("#/account")) {
    toast("Please set your own password to keep your account safe.");
    go("#/account");
  }
}

window.addEventListener("hashchange", render);
window.addEventListener("unhandledrejection", (ev) => { if (ev.reason?.message) toast(ev.reason.message, "error"); });
boot();

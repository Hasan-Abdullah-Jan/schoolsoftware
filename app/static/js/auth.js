// Supabase Auth screens: sign in (email/username/Google), create account, forgot/reset password,
// and the account gate shown to pending / rejected / suspended users.
// Approval and roles are decided on the server; nothing here grants access by itself.
import { $, api, busy, debounce, e, fdate, icon, logoMark, on, state, toast } from "./core.js";

const VENDOR = "/static/vendor/supabase-2.119.2.js";

function loadScript(src) {
  return new Promise((resolve, reject) => {
    if (window.supabase?.createClient) return resolve();
    const s = Object.assign(document.createElement("script"), { src, async: true });
    s.onload = resolve; s.onerror = () => reject(new Error("Couldn't load the sign-in library."));
    document.head.append(s);
  });
}

export async function initSupabase(cfg) {
  await loadScript(VENDOR);
  state.sb = window.supabase.createClient(cfg.supabase_url, cfg.supabase_key, {
    auth: { flowType: "pkce", persistSession: true, autoRefreshToken: true, detectSessionInUrl: true },
  });
  return state.sb;
}

/** Removes ?code=…, ?verified=1 etc. after Supabase has used them, keeping the #route. */
export function cleanUrl() {
  if (location.search) history.replaceState(null, "", location.pathname + location.hash);
}

async function googleEnabled(cfg) {
  try {
    const r = await fetch(`${cfg.supabase_url}/auth/v1/settings`, { headers: { apikey: cfg.supabase_key } });
    return !!(await r.json())?.external?.google;
  } catch { return false; }
}

const art = (school, title, text) => `<div class="auth-art"><div class="pattern"></div><div class="orb o1"></div><div class="orb o2"></div>
  <div class="brand" style="padding:0"><div class="brand-mark">${school.logo ? `<img src="${e(school.logo)}" alt="">` : logoMark()}</div><div><b>${e(school.name)}</b><span>SCHOOL OS</span></div></div>
  <div><h1>${title}</h1><p>${text}</p>
    <div class="feature-list"><div>${icon("shield")} Every account is approved by the school</div><div>${icon("key")} Your password is never seen by the school</div><div>${icon("users")} Students, families and staff each see only their own portal</div></div></div>
  <small style="color:rgba(232,207,141,.7)">بِسْمِ اللهِ الرَّحْمٰنِ الرَّحِيْمِ</small></div>`;

const msgBox = (id = "auth-msg") => `<div id="${id}"></div>`;
// Errors on the sign-in screens stay visible on the form (not just a passing toast).
const inline = (fn) => async () => { try { await fn(); } catch (err) { say(`${icon("alert")} <span>${e(friendly(err))}</span>`, "red"); } };
function say(html, tone = "") { const b = $("#auth-msg"); if (b) b.innerHTML = html ? `<div class="notice-bar ${tone} mt">${html}</div>` : ""; }
const friendly = (err) => {
  const m = (err?.message || String(err || "")).toLowerCase();
  if (m.includes("invalid login") || m.includes("invalid_credentials")) return "That email and password don't match.";
  if (m.includes("email not confirmed")) return "Please confirm your email first — check your inbox for the link.";
  if (m.includes("password") && (m.includes("short") || m.includes("characters") || m.includes("weak"))) return "Choose a stronger password: at least 10 characters.";
  if (m.includes("rate limit") || m.includes("too many")) return "Too many attempts. Please wait a few minutes and try again.";
  if (m.includes("provider is not enabled")) return "Google sign-in isn't switched on for this school yet.";
  if (m.includes("failed to fetch") || m.includes("network")) return "Can't reach the sign-in service. Check your connection.";
  return err?.message || "Something went wrong. Please try again.";
};

// ───────── sign in / create account / forgot password ─────────
export async function renderSupabaseLogin(root, cfg, school, mode = "signin") {
  const google = await googleEnabled(cfg);
  const gBtn = google ? `<button class="btn lg block" id="g-btn" type="button" style="background:#fff">${googleLogo()} Continue with Google</button>
    <div class="row" style="gap:10px;margin:14px 0;color:var(--muted);font-size:12px"><span class="grow" style="height:1px;background:var(--line)"></span>or<span class="grow" style="height:1px;background:var(--line)"></span></div>` : "";
  const tabs = `<div class="seg" style="width:100%;margin:14px 0 4px"><button data-m="signin" class="${mode === "signin" ? "on" : ""}" style="flex:1">Sign in</button><button data-m="signup" class="${mode === "signup" ? "on" : ""}" style="flex:1">Create account</button></div>`;
  let form;
  if (mode === "signin") form = `${gBtn}<form id="f" class="stack" novalidate>
      <label class="field"><span>Email or username</span><input class="input" name="id" autocomplete="username" required></label>
      <label class="field"><span>Password</span><input class="input" name="pw" type="password" autocomplete="current-password" required></label>
      <button class="btn primary lg block" id="go">Sign in</button>
      <button type="button" class="btn ghost" data-m="forgot">Forgot password?</button></form>`;
  else if (mode === "forgot") form = `<form id="f" class="stack" novalidate><p class="muted">Enter your account email. If it's registered, we'll send a link to choose a new password.</p>
      <label class="field"><span>Email</span><input class="input" name="email" type="email" autocomplete="email" required></label>
      <button class="btn primary lg block" id="go">Send reset link</button><button type="button" class="btn ghost" data-m="signin">Back to sign in</button></form>`;
  else form = `${gBtn}<form id="f" class="stack" novalidate>
      <div class="seg" style="width:100%"><button type="button" data-t="student" class="on" style="flex:1">I'm a student / family</button><button type="button" data-t="teacher" style="flex:1">I'm a teacher</button></div>
      <label class="field"><span>Full name</span><input class="input" name="full_name" autocomplete="name" required></label>
      <label class="field"><span>Username</span><input class="input" name="username" autocomplete="username" placeholder="e.g. ali.hassan" required><small class="hint" id="u-hint">3–30 lowercase letters, numbers, dots or dashes. You can sign in with it.</small></label>
      <label class="field"><span id="num-label">Admission number</span><input class="input" name="number" placeholder="Printed on the fee voucher"><small class="hint">Helps the school find your record faster.</small></label>
      <label class="field"><span>Email</span><input class="input" name="email" type="email" autocomplete="email" required></label>
      <label class="field"><span>Password</span><input class="input" name="pw" type="password" autocomplete="new-password" minlength="10" required><small class="hint">At least 10 characters.</small></label>
      <button class="btn primary lg block" id="go">Create account</button>
      <small class="muted">After you confirm your email, the school reviews and approves your account.</small></form>`;
  root.innerHTML = `<div class="auth">${art(school, `Welcome to <em>${e(school.name)}</em>.`, "Sign in with your school account. New here? Create an account — the school approves it before you can see any records.")}
    <div class="auth-form"><div class="auth-card"><span class="eyebrow">${mode === "signup" ? "New account" : mode === "forgot" ? "Reset password" : "Welcome back"}</span>
      <h2>${mode === "signup" ? "Create your account" : mode === "forgot" ? "Forgot your password?" : "Sign in"}</h2>${mode === "forgot" ? "" : tabs}${msgBox()}${form}</div></div></div>`;
  const sb = state.sb, f = $("#f");
  const expired = sessionStorage.getItem("alshams.expired"); sessionStorage.removeItem("alshams.expired");
  if (expired && mode === "signin") say(`${icon("clock")} Your session ended — please sign in again.`);
  on(root, "click", "[data-m]", (ev, b) => { ev.preventDefault(); renderSupabaseLogin(root, cfg, school, b.dataset.m); });
  $("#g-btn")?.addEventListener("click", (ev) => busy(ev.currentTarget, async () => {
    const { error } = await sb.auth.signInWithOAuth({ provider: "google", options: { redirectTo: location.origin + "/" } });
    if (error) throw new Error(friendly(error));
  }));
  f.addEventListener("submit", (ev) => ev.preventDefault());

  if (mode === "signin") {
    $("#go").onclick = (ev) => {
      const id = f.id.value.trim(), pw = f.pw.value;
      if (!id || !pw) return say("Enter your email or username and your password.", "red");
      busy(ev.currentTarget, inline(async () => {
        say("");
        if (id.includes("@")) {
          const { error } = await sb.auth.signInWithPassword({ email: id, password: pw });
          if (error) {
            if ((error.message || "").toLowerCase().includes("email not confirmed")) {
              say(`${icon("inbox")} <div class="grow">Please confirm your email first.</div><button class="btn sm" id="resend">Resend link</button>`, "red");
              $("#resend").onclick = (e2) => busy(e2.currentTarget, async () => { await sb.auth.resend({ type: "signup", email: id, options: { emailRedirectTo: location.origin + "/?verified=1" } }); toast("Confirmation email sent."); });
              return;
            }
            throw new Error(friendly(error));
          }
        } else {
          const s = await api("/auth/username-login", { method: "POST", body: { username: id, password: pw } });
          const { error } = await sb.auth.setSession({ access_token: s.access_token, refresh_token: s.refresh_token });
          if (error) throw new Error(friendly(error));
        }
        location.reload();
      }));
    };
    f.id.focus();
  } else if (mode === "forgot") {
    $("#go").onclick = (ev) => {
      const email = f.email.value.trim();
      if (!/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(email)) return say("Enter a valid email address.", "red");
      busy(ev.currentTarget, inline(async () => {
        const { error } = await sb.auth.resetPasswordForEmail(email, { redirectTo: location.origin + "/?recovery=1" });
        if (error && !/rate|too many/i.test(error.message)) throw new Error(friendly(error));
        // same answer whether or not the email exists, so accounts can't be discovered
        say(`${icon("check")} If an account uses that email, a reset link is on its way. Check your inbox (and spam).`, "green");
      }));
    };
  } else {
    let type = "student";
    on(f, "click", "[data-t]", (ev, b) => { type = b.dataset.t; f.querySelectorAll("[data-t]").forEach((x) => x.classList.toggle("on", x === b));
      $("#num-label").textContent = type === "student" ? "Admission number" : "Employee number";
      f.number.placeholder = type === "student" ? "Printed on the fee voucher" : "From the school office"; });
    const check = debounce(async () => {
      const u = f.username.value.trim().toLowerCase(); const hint = $("#u-hint");
      if (!u) { hint.textContent = "3–30 lowercase letters, numbers, dots or dashes."; return; }
      try { const r = await api(`/auth/username-available?u=${encodeURIComponent(u)}`); hint.innerHTML = r.available ? `<span style="color:var(--ok)">✓ ${e(u)} is available</span>` : `<span style="color:var(--red)">${e(r.reason || "That username is taken.")}</span>`; } catch {}
    }, 350);
    f.username.addEventListener("input", () => { f.username.value = f.username.value.toLowerCase().replace(/\s/g, ""); check(); });
    $("#go").onclick = (ev) => {
      const d = { full_name: f.full_name.value.trim(), username: f.username.value.trim(), email: f.email.value.trim(), pw: f.pw.value, number: f.number.value.trim() };
      const bad = !d.full_name ? "Enter your full name." : !/^[a-z0-9][a-z0-9._-]{2,29}$/.test(d.username) ? "Choose a valid username." :
        !/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(d.email) ? "Enter a valid email address." : d.pw.length < 10 ? "Password must be at least 10 characters." : "";
      if (bad) return say(bad, "red");
      busy(ev.currentTarget, inline(async () => {
        const { data, error } = await sb.auth.signUp({ email: d.email, password: d.pw, options: {
          emailRedirectTo: location.origin + "/?verified=1",
          data: { full_name: d.full_name, username: d.username, requested_role: type,
                  admission_no: type === "student" ? d.number : "", employee_no: type === "teacher" ? d.number : "" } } });
        if (error) throw new Error(friendly(error));
        if (data.session) { location.reload(); return; }
        root.querySelector(".auth-card").innerHTML = `<span class="eyebrow">Almost done</span><h2>Check your email</h2>
          <div class="notice-bar green mt">${icon("inbox")}<div>We sent a confirmation link to <b>${e(d.email)}</b>. Open it on this device to finish creating your account.</div></div>
          <p class="muted mt">After that, the school reviews your request. You'll see your portal as soon as it's approved.</p>
          <button class="btn mt" id="back">Back to sign in</button>`;
        $("#back").onclick = () => renderSupabaseLogin(root, cfg, school, "signin");
      }));
    };
  }
}

export function googleLogo() {
  return `<svg width="18" height="18" viewBox="0 0 48 48"><path fill="#FFC107" d="M43.6 20.5H42V20H24v8h11.3C33.7 32.7 29.2 36 24 36c-6.6 0-12-5.4-12-12s5.4-12 12-12c3 0 5.8 1.1 7.9 3l5.7-5.7C34 6.1 29.3 4 24 4 12.9 4 4 12.9 4 24s8.9 20 20 20 20-8.9 20-20c0-1.3-.1-2.4-.4-3.5z"/><path fill="#FF3D00" d="m6.3 14.7 6.6 4.8C14.7 15.1 19 12 24 12c3 0 5.8 1.1 7.9 3l5.7-5.7C34 6.1 29.3 4 24 4 16.3 4 9.7 8.3 6.3 14.7z"/><path fill="#4CAF50" d="M24 44c5.2 0 9.9-2 13.4-5.2l-6.2-5.2C29.2 35.1 26.7 36 24 36c-5.2 0-9.6-3.3-11.3-8l-6.5 5C9.5 39.6 16.2 44 24 44z"/><path fill="#1976D2" d="M43.6 20.5H42V20H24v8h11.3c-.8 2.2-2.2 4.2-4.1 5.6l6.2 5.2C37 39.2 44 34 44 24c0-1.3-.1-2.4-.4-3.5z"/></svg>`;
}

// ───────── new password after the reset link ─────────
export function renderNewPassword(root, school) {
  root.innerHTML = `<div class="auth">${art(school, "Choose a <em>new password.</em>", "Use at least 10 characters. Avoid passwords you use elsewhere.")}
    <div class="auth-form"><div class="auth-card"><span class="eyebrow">Reset password</span><h2>New password</h2>${msgBox()}
    <form id="f" class="stack mt" novalidate><label class="field"><span>New password</span><input class="input" name="pw" type="password" autocomplete="new-password" minlength="10"></label>
    <label class="field"><span>Repeat new password</span><input class="input" name="pw2" type="password" autocomplete="new-password"></label>
    <button class="btn primary lg block" id="go">Save password</button></form></div></div></div>`;
  const f = $("#f"); f.addEventListener("submit", (ev) => ev.preventDefault());
  $("#go").onclick = (ev) => {
    if (f.pw.value.length < 10) return say("Password must be at least 10 characters.", "red");
    if (f.pw.value !== f.pw2.value) return say("The passwords don't match.", "red");
    busy(ev.currentTarget, async () => {
      const { error } = await state.sb.auth.updateUser({ password: f.pw.value });
      if (error) throw new Error(friendly(error));
      cleanUrl(); toast("Password updated."); setTimeout(() => location.reload(), 600);
    });
  };
}

// ───────── gate for accounts that can't enter yet ─────────
export function renderAccountGate(root, school, acc, blocked = null) {
  const req = acc?.request;
  const status = acc?.status || "pending";
  let body;
  if (blocked === "account_unlinked") body = `<div class="notice-bar">${icon("clock")}<div>Your account is approved, but it isn't linked to your school record yet. The school office will connect it shortly.</div></div>`;
  else if (blocked === "account_no_role") body = `<div class="notice-bar">${icon("clock")}<div>Your account is approved but has no role yet. Please contact the school office.</div></div>`;
  else if (status === "suspended") body = `<div class="notice-bar red">${icon("shield")}<div><b>This account is suspended.</b>${acc.status_note ? `<br>${e(acc.status_note)}` : ""}<br>Please contact the school office.</div></div>`;
  else if (status === "pending" && req?.status === "pending") body = `<div class="notice-bar green">${icon("clock")}<div><b>Waiting for approval.</b> The school will review your request soon. You'll get access as soon as it's approved.</div></div>
      <div class="card mt" style="padding:16px"><div class="list">
        <div class="row between li"><small>Requested as</small><b>${e(req.requested_role)}</b></div>
        <div class="row between li"><small>Name</small><b>${e(req.full_name)}</b></div>
        ${req.admission_no ? `<div class="row between li"><small>Admission no.</small><b>${e(req.admission_no)}</b></div>` : ""}
        ${req.employee_no ? `<div class="row between li"><small>Employee no.</small><b>${e(req.employee_no)}</b></div>` : ""}
        <div class="row between li"><small>Submitted</small><b>${fdate(req.created_at.slice(0, 10))}</b></div></div></div>`;
  else body = `${status === "rejected" ? `<div class="notice-bar red">${icon("alert")}<div><b>Your registration wasn't approved.</b>${req?.decision_note ? `<br>Reason: ${e(req.decision_note)}` : ""}<br>You can correct your details and apply again.</div></div>`
      : `<div class="notice-bar">${icon("userplus")}<div>Tell the school who you are, so they can approve your account.</div></div>`}
      <form id="reg" class="stack mt" novalidate>
        <div class="seg" style="width:100%"><button type="button" data-t="student" class="on" style="flex:1">Student / family</button><button type="button" data-t="teacher" style="flex:1">Teacher</button></div>
        <label class="field"><span>Full name</span><input class="input" name="full_name" value="${e(acc?.full_name || "")}"></label>
        <label class="field"><span id="num-label">Admission number</span><input class="input" name="number"></label>
        <label class="field"><span>Message to the school (optional)</span><input class="input" name="message" placeholder="e.g. Grade 5 A, father: Imran Ali"></label>
        <button class="btn primary lg block" id="send">Send for approval</button></form>`;
  root.innerHTML = `<div class="auth">${art(school, "Almost <em>there.</em>", "For everyone's safety, the school approves each account before it can see any records.")}
    <div class="auth-form"><div class="auth-card"><span class="eyebrow">${e(acc?.email || "")}${acc?.username ? " · @" + e(acc.username) : ""}</span><h2>Your account</h2>${msgBox()}<div class="mt">${body}</div>
    <div class="row mt" style="gap:8px"><button class="btn" id="again">${icon("refresh")} Check again</button><button class="btn ghost" id="out">${icon("logout")} Sign out</button></div></div></div></div>`;
  $("#again").onclick = () => location.reload();
  $("#out").onclick = async () => { await state.sb.auth.signOut({ scope: "local" }); location.reload(); };
  const f = $("#reg");
  if (f) {
    let type = "student";
    f.addEventListener("submit", (ev) => ev.preventDefault());
    on(f, "click", "[data-t]", (ev, b) => { type = b.dataset.t; f.querySelectorAll("[data-t]").forEach((x) => x.classList.toggle("on", x === b)); $("#num-label").textContent = type === "student" ? "Admission number" : "Employee number"; });
    $("#send").onclick = (ev) => {
      if (f.full_name.value.trim().length < 2) return say("Enter your full name.", "red");
      busy(ev.currentTarget, async () => {
        await api("/account/registration", { method: "POST", body: { requested_role: type, full_name: f.full_name.value.trim(),
          admission_no: type === "student" ? f.number.value.trim() : "", employee_no: type === "teacher" ? f.number.value.trim() : "", message: f.message.value.trim() } });
        toast("Sent. The school will review it."); setTimeout(() => location.reload(), 600);
      });
    };
  }
}

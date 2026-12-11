import { $, $$, api, badge, busy, confirmBox, download, e, empty, fdate, fieldHtml, formModal, go, icon, isRole, modal, on, readForm,
  route, state, table, toast, ago, sectionOptions } from "../core.js";
import { resizeImage } from "./students.js";

const TABS = [["school", "School"], ["fees", "Fees & grading"], ["structure", "Campuses & years"], ["users", "Users & access"], ["audit", "Audit log"], ["data", "Backup & logins"]];

route("/settings", async ({ el, query }) => {
  const tab = query.tab || "school";
  el.innerHTML = `<div class="page-head"><div><span class="eyebrow">System</span><h1>Settings</h1></div></div>
    <div class="tabs">${TABS.map(([k, l]) => `<a href="#/settings?tab=${k}" class="${k === tab ? "on" : ""}">${l}</a>`).join("")}</div><div id="box"></div>`;
  const box = $("#box");
  if (tab === "school" || tab === "fees") return schoolTab(box, tab);
  if (tab === "structure") return structureTab(box);
  if (tab === "users") return usersTab(box);
  if (tab === "audit") return auditTab(box, query);
  if (tab === "data") return dataTab(box);
}, { roles: ["principal"] });

async function schoolTab(box, tab) {
  const s = await api("/settings");
  const fields = tab === "school" ? [
    { name: "name", label: "School name", required: true, value: s.name }, { name: "tagline", label: "Tagline", value: s.tagline },
    { name: "phone", label: "Phone", value: s.phone }, { name: "email", label: "Email", value: s.email }, { name: "address", label: "Address", value: s.address, full: true },
    { name: "bank_name", label: "Bank", value: s.bank_name }, { name: "bank_title", label: "Account title", value: s.bank_title }, { name: "bank_account", label: "Account no.", value: s.bank_account }, { name: "bank_iban", label: "IBAN", value: s.bank_iban },
    { name: "challan_note", label: "Note printed on fee challans", type: "textarea", value: s.challan_note, full: true }, { name: "logo", label: "Logo (square image)", type: "file", full: true }]
    : [{ name: "fee_due_day", label: "Fee due on day of month", type: "number", value: s.fee_due_day, min: 1, max: 28 }, { name: "late_fee", label: "Late payment fine (Rs)", type: "number", value: s.late_fee, min: 0 },
      { name: "sibling_discount", label: "Sibling discount on tuition (%)", type: "number", value: s.sibling_discount, min: 0, max: 100, hint: "Applies to 2nd and later children." }, { name: "pass_percent", label: "Pass mark per subject (%)", type: "number", value: s.pass_percent, min: 1, max: 100 },
      { name: "attendance_alert", label: "Flag attendance below (%)", type: "number", value: s.attendance_alert, min: 1, max: 100 }];
  const days = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"];
  box.innerHTML = `<form id="sf" class="card" novalidate><div class="form-grid">${fields.map(fieldHtml).join("")}</div>
    ${tab === "school" && s.logo ? `<div class="row mt"><img src="${e(s.logo)}" style="width:56px;height:56px;border-radius:14px;object-fit:cover" alt=""><button type="button" class="btn sm" id="rmlogo">Remove logo</button></div>` : ""}
    ${tab === "fees" ? `<div class="mt"><b style="font-size:13px">School days</b><div class="row wrap mt-s" style="gap:14px">${days.map((d, i) => `<label class="check"><input type="checkbox" data-day="${i}" ${s.working_days.includes(i) ? "checked" : ""}> ${d}</label>`).join("")}</div></div>
      <div class="mt"><b style="font-size:13px">Grade scale</b><table class="t mt-s" style="max-width:520px"><thead><tr><th>From %</th><th>Grade</th><th>Remark</th></tr></thead><tbody>${s.grade_scale.map((g) => `<tr><td><input class="input sm gs-min" type="number" value="${g.min}" style="width:80px"></td><td><input class="input sm gs-g" value="${e(g.grade)}" style="width:70px"></td><td><input class="input sm gs-r" value="${e(g.remark)}"></td></tr>`).join("")}</tbody></table></div>` : ""}
    <div class="row mt"><button class="btn primary" id="save">${icon("check")} Save changes</button></div></form>`;
  const f = $("#sf");
  f.addEventListener("submit", (ev) => ev.preventDefault());
  $("#rmlogo")?.addEventListener("click", async () => { await api("/settings", { method: "PATCH", body: { logo: "" } }); toast("Logo removed."); location.reload(); });
  $("#save").onclick = (ev) => busy(ev.currentTarget, async () => {
    const body = readForm(f, fields.filter((x) => x.type !== "file"));
    if (tab === "school") { const file = f.elements.logo.files[0]; if (file) body.logo = await resizeImage(file, 256); }
    if (tab === "fees") {
      body.working_days = $$("[data-day]", f).filter((x) => x.checked).map((x) => Number(x.dataset.day));
      const mins = $$(".gs-min", f), gs = $$(".gs-g", f), rs = $$(".gs-r", f);
      body.grade_scale = mins.map((x, i) => ({ min: Number(x.value), grade: gs[i].value.trim(), remark: rs[i].value.trim() })).filter((g) => g.grade);
    }
    await api("/settings", { method: "PATCH", body }); toast("Settings saved.");
    state.me = await api("/me");
    if (body.logo || body.name) location.reload();
  });
}

async function structureTab(box) {
  const years = state.me.years, camps = state.me.campuses;
  box.innerHTML = `<div class="grid g2"><div class="card"><div class="card-head"><h3>Campuses</h3><button class="btn sm primary" id="addc">${icon("plus")} Add campus</button></div>
      <div class="list">${camps.map((c) => `<div class="li"><div class="grow"><b>${e(c.name)}</b><small>${e(c.code)}</small></div><button class="btn sm" data-c="${c.id}">${icon("edit")}</button></div>`).join("")}</div></div>
    <div class="card"><div class="card-head"><h3>Academic years</h3><button class="btn sm primary" id="addy">${icon("plus")} Add year</button></div>
      <div class="list">${years.map((y) => `<div class="li"><div class="grow"><b>${e(y.name)}</b><small>${fdate(y.start)} – ${fdate(y.end)}</small></div>${y.current ? badge("current", "green") : `<button class="btn sm" data-y="${y.id}">Make current</button>`}</div>`).join("")}</div>
      <p class="muted mt" style="font-size:12.5px">Each year keeps its own class lists, attendance, marks and fees. Students' history is never overwritten.</p>
      <a class="btn gold mt" href="#/promotion">${icon("trend")} Promote students to next year</a></div>
    <div class="card"><div class="card-head"><h3>School periods</h3><a class="btn sm" href="#/timetable">${icon("grid")} Timetable</a></div><div class="list">${state.structure.periods.map((p) => `<div class="row between li"><b>${e(p.label)}</b><small>${p.start} – ${p.end}</small></div>`).join("")}</div></div></div>`;
  const campusForm = (c = {}) => formModal({ title: c.id ? "Edit campus" : "Add campus", fields: [{ name: "name", label: "Name", required: true, value: c.name }, { name: "code", label: "Short code", required: true, value: c.code }, { name: "address", label: "Address", full: true }, { name: "phone", label: "Phone" }],
    submit: async (v) => { await api(c.id ? `/campuses/${c.id}` : "/campuses", { method: c.id ? "PATCH" : "POST", body: v }); state.me = await api("/me"); toast("Saved."); go("#/settings?tab=structure"); } });
  $("#addc").onclick = () => campusForm();
  on(box, "click", "[data-c]", (ev, b) => campusForm(camps.find((c) => c.id === Number(b.dataset.c))));
  $("#addy").onclick = () => formModal({ title: "Add academic year", fields: [{ name: "name", label: "Name", required: true, placeholder: "2027-28" }, { name: "start_date", label: "Starts", type: "date", required: true }, { name: "end_date", label: "Ends", type: "date", required: true }],
    submit: async (v) => { await api("/years", { method: "POST", body: v }); state.me = await api("/me"); toast("Year added."); go("#/settings?tab=structure"); } });
  on(box, "click", "[data-y]", async (ev, b) => { if (await confirmBox("Attendance, fees and classes will switch to this year for everyone.", { title: "Switch the current year?", ok: "Switch" })) { await api(`/years/${b.dataset.y}/make-current`, { method: "POST" }); location.reload(); } });
}

async function usersTab(box) {
  if (state.me.auth === "supabase") return (await import("./accounts.js")).accountsAdmin(box);
  const [rows, reqs] = await Promise.all([api("/users"), api("/access-requests").catch(() => [])]);
  const pending = reqs.filter((r) => r.status === "pending"), decided = reqs.filter((r) => r.status !== "pending").slice(0, 20);
  const reqTable = (list, actions) => table([
    { label: "Google account", render: (r) => `<b>${e(r.name || r.email)}</b><br><small class="muted">${e(r.email)}</small>` },
    { label: "Asked", render: (r) => ago(r.last_seen || r.requested_at) },
    { label: "Status", render: (r) => r.status === "approved" && r.user ? `${badge("linked", "green")} <small class="muted">${e(r.user.name)} · ${e(r.user.role)}</small>` : badge(r.status, r.status === "pending" ? "gold" : "grey") },
    { label: "", render: actions }], list);
  box.innerHTML = `${pending.length ? `<div class="card flush" style="margin-bottom:16px"><div class="card-h" style="padding:14px 16px"><b>${icon("userplus")} Access requests (${pending.length})</b><small class="muted">People who signed in with Google. Link each one to the right school account — the role comes from that account.</small></div>
      ${reqTable(pending, (r) => `<div class="row" style="gap:6px;justify-content:flex-end"><button class="btn sm primary" data-approve="${r.id}">Link to account</button><button class="btn sm" data-reject="${r.id}">Reject</button></div>`)}</div>` : ""}
    <div class="notice-bar" style="margin-bottom:16px">${icon("shield")}<div>Staff logins are created from <a href="#/staff">Staff</a>; student & family logins from each student's profile or in bulk below in <a href="#/settings?tab=data">Backup & logins</a>. Staff whose login is their Google email can use <b>Continue with Google</b> straight away; anyone else who tries appears at the top of this page for you to link.</div></div>
    <div class="card flush">${table([{ label: "Name", render: (u) => `<b>${e(u.name)}</b><br><small class="muted">${e(u.username)}</small>${u.google ? `<br><small class="muted">Google: ${e(u.google)}</small>` : ""}` }, { label: "Role", render: (u) => badge(u.role, "grey") }, { key: "campus", label: "Campus" },
      { label: "Last sign-in", render: (u) => u.last_login ? ago(u.last_login) : `<small class="muted">never</small>` }, { label: "Status", render: (u) => badge(u.active ? "active" : "off", u.active ? "green" : "grey") },
      { label: "", render: (u) => `<div class="row" style="gap:6px;justify-content:flex-end">${u.google ? `<button class="btn sm" data-unlink="${u.id}">Unlink Google</button>` : ""}${u.id === state.me.user.id ? `<small class="muted">you</small>` : `<button class="btn sm" data-reset="${u.id}">${icon("key")} Reset</button><button class="btn sm" data-toggle="${u.id}" data-on="${u.active}">${u.active ? "Switch off" : "Switch on"}</button>`}</div>` }], rows)}</div>
    ${decided.length ? `<details class="card flush mt"><summary style="padding:14px 16px;cursor:pointer"><b>Earlier Google requests</b></summary>${reqTable(decided, (r) => r.status === "rejected" ? `<button class="btn sm" data-reopen="${r.id}">Reopen</button>` : "")}</details>` : ""}`;
  if (box.dataset.usersBound) return;
  box.dataset.usersBound = "1";
  const again = () => { if (box.isConnected) usersTab(box); };
  on(box, "click", "[data-reset]", async (ev, b) => { if (!(await confirmBox("They'll be signed out everywhere and get a temporary password.", { title: "Reset password?", ok: "Reset" }))) return; const r = await api(`/users/${b.dataset.reset}/reset-password`, { method: "POST" }); modal({ title: "New temporary password", body: `<div class="card" style="background:var(--gold-50)"><div class="row between"><span>Username</span><b class="mono">${e(r.username)}</b></div><div class="row between mt-s"><span>Password</span><b class="mono">${e(r.password)}</b></div></div>`, foot: `<button class="btn primary" data-close>Done</button>` }); });
  on(box, "click", "[data-toggle]", (ev, b) => busy(b, async () => { await api(`/users/${b.dataset.toggle}`, { method: "PATCH", body: { active: b.dataset.on !== "true" } }); toast("Updated."); again(); }));
  on(box, "click", "[data-unlink]", async (ev, b) => { if (!(await confirmBox("They will no longer be able to sign in with that Google account, and Google sessions end now.", { title: "Unlink Google?", ok: "Unlink" }))) return; await api(`/users/${b.dataset.unlink}/unlink-google`, { method: "POST" }); toast("Google unlinked."); again(); });
  on(box, "click", "[data-reject]", async (ev, b) => { if (!(await confirmBox("They won't get access. You can reopen the request later.", { title: "Reject this request?", ok: "Reject" }))) return; await api(`/access-requests/${b.dataset.reject}/reject`, { method: "POST" }); toast("Rejected."); again(); });
  on(box, "click", "[data-reopen]", (ev, b) => busy(b, async () => { await api(`/access-requests/${b.dataset.reopen}/reopen`, { method: "POST" }); toast("Back in the queue."); again(); }));
  on(box, "click", "[data-approve]", async (ev, b) => {
    const req = (await api("/access-requests")).find((r) => String(r.id) === b.dataset.approve);
    if (!req) return again();
    const accounts = [...(await api("/users")), ...(await api("/users?role=student"))].filter((u) => u.active && !u.google);
    const opts = accounts.map((u) => `<option value="${u.id}">${e(u.name)} — ${e(u.role)} (${e(u.username)})</option>`).join("");
    const m = modal({ title: "Link Google account", sub: e(req.email),
      body: accounts.length ? `<label class="field"><span>School account this person uses</span><select class="input" id="link-user"><option value="">Choose…</option>${opts}</select><small class="hint">They get exactly that account's role and access. Create staff in Staff, or a student's login from their profile, if it's missing.</small></label>`
        : `<div class="notice-bar">No unlinked active accounts. Create the staff member or the student's login first.</div>`,
      foot: `<button class="btn" data-close>Cancel</button>${accounts.length ? `<button class="btn primary" id="link-go">Link</button>` : ""}` });
    const go2 = m.el.querySelector("#link-go");
    if (go2) go2.onclick = () => busy(go2, async () => {
      const uid = Number(m.el.querySelector("#link-user").value);
      if (!uid) return toast("Choose an account.", "error");
      await api(`/access-requests/${req.id}/approve`, { method: "POST", body: { user_id: uid } });
      m.close();
      toast("Linked. They can now continue with Google."); again();
    });
  });
}

async function auditTab(box, query) {
  const q = query.q || "";
  const d = await api(`/audit?q=${encodeURIComponent(q)}&limit=200`);
  box.innerHTML = `<div class="row" style="margin-bottom:16px;gap:10px"><input class="input" id="q" placeholder="Search the log…" value="${e(q)}" style="max-width:360px"><small class="muted">${d.total.toLocaleString()} entries · who changed what, and when</small></div>
    <div class="card flush">${table([{ label: "When", render: (a) => `${fdate(a.at.slice(0, 10))}<br><small class="muted">${a.at.slice(11, 16)}</small>` }, { key: "user", label: "Who" }, { label: "Action", render: (a) => badge(a.action, "grey") }, { key: "entity", label: "Area" }, { label: "Details", render: (a) => e(a.summary) }], d.items)}</div>`;
  $("#q").addEventListener("change", (ev) => go(`#/settings?tab=audit&q=${encodeURIComponent(ev.target.value)}`));
}

function dataTab(box) {
  const sbMode = state.me.auth === "supabase";
  box.innerHTML = `<div class="grid g2"><div class="card"><h3>Backup</h3><p class="muted mt-s">Download a complete copy of the school database. Keep one off this computer every week.</p><button class="btn primary mt" id="bk">${icon("download")} Download backup</button>
      ${state.me.school.demo ? `<div class="notice-bar mt">${icon("alert")} This is a demo school. On preview hosting, data may reset when the server restarts.</div>` : ""}</div>
    ${sbMode ? "" : `<div class="card"><h3>Login slips for a class</h3><p class="muted mt-s">Creates logins for students who don't have one yet and prints slips to send home.</p>
      <div class="row mt" style="gap:10px"><select class="input" id="sec" style="width:auto">${sectionOptions()}</select><button class="btn" id="slips">${icon("printer")} Create & print</button></div></div>`}</div>`;
  $("#bk").onclick = (ev) => busy(ev.currentTarget, () => download("/backup", `alshams-backup-${new Date().toISOString().slice(0, 10)}.db`));
  $("#slips")?.addEventListener("click", (ev) => busy(ev.currentTarget, async () => {
    const r = await api(`/sections/${$("#sec").value}/login-slips`, { method: "POST" });
    if (!r.slips.length) return toast("Everyone in this class already has a login. Reset individual logins from their profile.");
    sessionStorage.setItem("alshams.slips", JSON.stringify(r)); window.open("#/print/slips", "_blank");
  }));
}

// ───────── my account (everyone) ─────────
route("/account", async ({ el }) => {
  if (state.me.auth === "supabase") return (await import("./accounts.js")).myAccount(el);
  const u = state.me.user;
  el.innerHTML = `<div class="page-head"><div><span class="eyebrow">Account</span><h1>My account</h1><p>${e(u.name)} · ${e(u.username)}</p></div></div>
    ${u.must_change_password ? `<div class="notice-bar" style="margin-bottom:16px">${icon("key")} You're using a temporary password. Please choose your own.</div>` : ""}
    <div class="grid g2"><form class="card" id="pw" novalidate><h3>Change password</h3><div class="stack mt">
      <label class="field"><span>Current password</span><input class="input" type="password" name="current" autocomplete="current-password"></label>
      <label class="field"><span>New password</span><input class="input" type="password" name="new" autocomplete="new-password" minlength="8"><small class="hint">At least 8 characters.</small></label>
      <label class="field"><span>Repeat new password</span><input class="input" type="password" name="again" autocomplete="new-password"></label>
      <button class="btn primary" id="pwb">${icon("check")} Update password</button></div></form>
    <div class="card"><h3>Security</h3><p class="muted mt-s">Lost a phone or used a shared computer? Sign out everywhere, including here.</p><button class="btn mt" id="out">${icon("logout")} Sign out on all devices</button></div></div>`;
  const f = $("#pw");
  f.addEventListener("submit", (ev) => ev.preventDefault());
  $("#pwb").onclick = (ev) => {
    if (f.new.value.length < 8) return toast("New password must be at least 8 characters.", "error");
    if (f.new.value !== f.again.value) return toast("The new passwords don't match.", "error");
    busy(ev.currentTarget, async () => {
      const r = await api("/me/password", { method: "POST", body: { current: f.current.value, new: f.new.value } });
      const { setToken } = await import("../core.js"); setToken(r.token); state.me.user.must_change_password = false;
      toast("Password updated. Other devices were signed out."); f.reset(); go("#/");
    });
  };
  $("#out").onclick = (ev) => busy(ev.currentTarget, async () => { await api("/me/sign-out-everywhere", { method: "POST" }); const { signOut } = await import("../core.js"); toast("Signed out everywhere."); setTimeout(() => signOut(), 800); });
});

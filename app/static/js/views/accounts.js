// Supabase-mode account screens: the admin "Users & approvals" panel and "My account".
// Every action is re-checked by the database functions; the UI only hides what can't be done.
import { $, api, avatar, badge, busy, confirmBox, debounce, e, empty, fdate, formModal, go, icon, modal, on, state, table, toast, ago } from "../core.js";

const ROLE_LABEL = { super_admin: "Super admin", principal: "Principal", accountant: "Accountant", teacher: "Teacher", student: "Student / family", parent: "Parent" };
const roleOptions = () => {
  const all = [["teacher", "Teacher"], ["student", "Student / family"], ["accountant", "Accountant"]];
  return state.me.account?.is_super_admin ? [...all, ["principal", "Principal"], ["super_admin", "Super admin"]] : all;
};

async function describeRef(role, ref) {
  ref = (ref || "").trim();
  if (!ref) return role === "student" ? { ok: false, text: "Required for students." } : { ok: true, text: "Optional — links the account to a staff record." };
  try {
    if (role === "student") {
      const r = await api(`/students?q=${encodeURIComponent(ref)}&status=all&limit=5`);
      const s = r.items.find((x) => x.admission_no.toLowerCase() === ref.toLowerCase());
      return s ? { ok: true, text: `✓ ${s.name} · ${s.section}${s.status !== "active" ? " · " + s.status : ""}` } : { ok: false, text: "No student has this admission number." };
    }
    const r = await api(`/staff?q=${encodeURIComponent(ref)}&status=all`);
    const s = r.find((x) => (x.employee_no || "").toLowerCase() === ref.toLowerCase());
    return s ? { ok: true, text: `✓ ${s.name} · ${s.designation}` } : { ok: false, text: "No staff member has this employee number." };
  } catch { return { ok: true, text: "" }; }
}

function linkField(form, getRole) {
  const hint = form.querySelector(".ref-hint");
  const run = debounce(async () => {
    const d = await describeRef(getRole(), form.elements.person_ref.value);
    hint.innerHTML = `<span style="color:${d.ok ? "var(--ok)" : "var(--red)"}">${e(d.text)}</span>`;
  }, 300);
  form.elements.person_ref.addEventListener("input", run);
  return run;
}

export async function accountsAdmin(box, tab = "registrations", status = "pending") {
  box.innerHTML = `<div class="row wrap" style="gap:10px;margin-bottom:16px"><div class="seg"><button data-t="registrations" class="${tab === "registrations" ? "on" : ""}">${icon("inbox")} Registration requests</button><button data-t="accounts" class="${tab === "accounts" ? "on" : ""}">${icon("users")} All accounts</button></div>
    <div class="grow"></div><span class="muted" style="font-size:12.5px">${icon("shield")} Signed in as ${e(ROLE_LABEL[state.me.account?.roles?.[0]] || "")}</span></div><div id="acc-box"><div class="skeleton" style="height:200px"></div></div>`;
  on(box, "click", "[data-t]", (ev, b) => accountsAdmin(box, b.dataset.t, b.dataset.t === "registrations" ? "pending" : "all"));
  const inner = $("#acc-box", box);
  if (tab === "registrations") return registrations(inner, status, () => accountsAdmin(box, "registrations", status));
  return accounts(inner, () => accountsAdmin(box, "accounts"));
}

async function registrations(box, status, reload) {
  const rows = await api(`/admin/registrations?status=${status}`);
  box.innerHTML = `<div class="row" style="gap:8px;margin-bottom:12px"><div class="seg">${[["pending", "Waiting"], ["approved", "Approved"], ["rejected", "Rejected"], ["all", "All"]].map(([k, l]) => `<button data-s="${k}" class="${k === status ? "on" : ""}">${l}</button>`).join("")}</div></div>
    <div class="card flush">${table([
      { label: "Person", render: (r) => `<div class="who">${avatar(r.full_name)}<div><b>${e(r.full_name)}</b><small>@${e(r.username)} · ${e(r.email)}${r.provider === "google" ? " · Google" : ""}${r.email_confirmed ? "" : ` · <span style="color:var(--amber)">email not confirmed</span>`}</small></div></div>` },
      { label: "Asked to join as", render: (r) => `${badge(ROLE_LABEL[r.requested_role] || r.requested_role, "grey")}${r.admission_no || r.employee_no ? `<br><small class="muted">${e(r.admission_no || r.employee_no)}</small>` : ""}` },
      { label: "Message", render: (r) => `<small>${e(r.message || "—")}</small>` },
      { label: "Submitted", render: (r) => `${ago(r.created_at)}${r.status !== "pending" ? `<br>${badge(r.status)}${r.decision_note ? `<br><small class="muted">${e(r.decision_note)}</small>` : ""}` : ""}` },
      { label: "", render: (r) => r.status === "pending" ? `<div class="row" style="gap:6px;justify-content:flex-end"><button class="btn sm primary" data-ok="${r.id}">${icon("check")} Approve</button><button class="btn sm" data-no="${r.id}">Reject</button></div>` : "" }],
      rows, { emptyText: status === "pending" ? "No one is waiting for approval." : "Nothing here." })}</div>
    <p class="muted" style="font-size:12.5px;margin-top:12px">${icon("shield")} Approving gives access only to the role you choose. People can't change their own role, and principals can't create principals or super admins.</p>`;
  on(box, "click", "[data-s]", (ev, b) => registrations(box, b.dataset.s, reload));
  on(box, "click", "[data-ok]", (ev, b) => {
    const r = rows.find((x) => x.id === b.dataset.ok);
    const m = formModal({ title: `Approve ${r.full_name}`, sub: `@${e(r.username)} · ${e(r.email)}`, columns: 1,
      fields: [{ name: "role", label: "Give access as", type: "select", options: roleOptions(), value: r.requested_role },
        { name: "person_ref", label: "Link to school record", type: "html", html: `<label class="field"><span id="ref-label">Admission / employee number</span><input class="input" name="person_ref" value="${e(r.admission_no || r.employee_no || "")}"><small class="hint ref-hint"></small></label>` },
        { name: "note", label: "Note (optional)" }],
      ok: "Approve",
      onOpen: (f) => {
        const label = () => { $("#ref-label", f).textContent = f.elements.role.value === "student" ? "Student's admission number (required)" : "Employee number (optional)"; };
        const run = linkField(f, () => f.elements.role.value);
        f.elements.role.addEventListener("change", () => { label(); run(); });
        label(); run();
      },
      submit: async (v, f) => {
        const ref = f.elements.person_ref.value.trim();
        const d = await describeRef(v.role, ref);
        if (!d.ok && !(await confirmBox(`${d.text} Approve anyway? They won't see their portal until it's linked.`, { title: "Record not found", ok: "Approve anyway" }))) return false;
        if (["principal", "super_admin"].includes(v.role) && !(await confirmBox(`${r.full_name} will be able to manage the whole school${v.role === "super_admin" ? ", including every account" : ""}.`, { title: `Make ${ROLE_LABEL[v.role]}?`, ok: "Yes, approve", danger: true }))) return false;
        await api(`/admin/registrations/${r.id}/approve`, { method: "POST", body: { role: v.role, person_ref: ref, note: v.note || "" } });
        toast(`${r.full_name} approved.`); reload();
      } });
    return m;
  });
  on(box, "click", "[data-no]", async (ev, b) => {
    const r = rows.find((x) => x.id === b.dataset.no);
    const note = await confirmBox(`${r.full_name} will see this reason and can apply again with corrected details.`, { title: "Reject request?", ok: "Reject", danger: true, input: "Reason" });
    if (!note) return;
    await api(`/admin/registrations/${r.id}/reject`, { method: "POST", body: { note } }); toast("Request rejected."); reload();
  });
}

async function accounts(box, reload, q = "") {
  const rows = await api(`/admin/accounts?q=${encodeURIComponent(q)}&status=all`);
  const meId = state.me.account?.id, isSuper = !!state.me.account?.is_super_admin;
  const canManage = (a) => a.id !== meId && (isSuper || !a.roles.some((x) => x === "super_admin" || x === "principal"));
  box.innerHTML = `<div class="row" style="gap:10px;margin-bottom:12px"><input class="input" id="aq" placeholder="Search name, username, email or number…" value="${e(q)}" style="max-width:360px"><small class="muted">${rows.length} accounts</small></div>
    <div class="card flush">${table([
      { label: "Person", render: (a) => `<div class="who">${avatar(a.full_name || a.username)}<div><b>${e(a.full_name || a.username)}${a.id === meId ? " <small class='muted'>(you)</small>" : ""}</b><small>@${e(a.username)} · ${e(a.email)}</small></div></div>` },
      { label: "Role", render: (a) => a.roles.map((x) => badge(ROLE_LABEL[x] || x, x === "super_admin" || x === "principal" ? "amber" : "grey")).join(" ") || `<small class="muted">none</small>` },
      { label: "Linked to", render: (a) => a.person_ref ? e(a.person_ref) : `<small class="muted">—</small>` },
      { label: "Status", render: (a) => `${badge(a.status, a.status === "active" ? "green" : a.status === "suspended" || a.status === "rejected" ? "red" : "amber")}${a.status_note ? `<br><small class="muted">${e(a.status_note)}</small>` : ""}` },
      { label: "Last sign-in", render: (a) => a.last_sign_in_at ? ago(a.last_sign_in_at) : `<small class="muted">never</small>` },
      { label: "", render: (a) => !canManage(a) ? "" : `<div class="row" style="gap:6px;justify-content:flex-end">${a.status === "active" ? `<button class="btn sm" data-roles="${a.id}">${icon("key")} Role</button><button class="btn sm danger" data-sus="${a.id}">Suspend</button>` : a.status === "suspended" ? `<button class="btn sm" data-act="${a.id}">Reactivate</button>` : ""}</div>` }],
      rows, { emptyText: "No accounts found." })}</div>`;
  $("#aq", box).addEventListener("change", (ev) => accounts(box, reload, ev.target.value.trim()));
  const find = (id) => rows.find((x) => x.id === id);
  on(box, "click", "[data-sus]", async (ev, b) => {
    const a = find(b.dataset.sus);
    const note = await confirmBox(`${a.full_name || a.username} will lose access immediately (within about 20 seconds on open pages). Their records stay untouched.`, { title: "Suspend account?", ok: "Suspend", danger: true, input: "Reason" });
    if (!note) return;
    await api(`/admin/accounts/${a.id}/status`, { method: "POST", body: { status: "suspended", note } }); toast("Account suspended."); accounts(box, reload, q);
  });
  on(box, "click", "[data-act]", async (ev, b) => {
    const a = find(b.dataset.act);
    if (!(await confirmBox(`${a.full_name || a.username} will be able to sign in again.`, { title: "Reactivate account?", ok: "Reactivate" }))) return;
    await api(`/admin/accounts/${a.id}/status`, { method: "POST", body: { status: "active", note: "" } }); toast("Account reactivated."); accounts(box, reload, q);
  });
  on(box, "click", "[data-roles]", (ev, b) => {
    const a = find(b.dataset.roles);
    formModal({ title: `Role · ${a.full_name || a.username}`, columns: 1,
      fields: [{ name: "role", label: "Role", type: "select", options: roleOptions(), value: a.roles[0] },
        { name: "person_ref", label: "Link", type: "html", html: `<label class="field"><span>Admission / employee number</span><input class="input" name="person_ref" value="${e(a.person_ref || "")}"><small class="hint ref-hint"></small></label>` }],
      ok: "Save",
      onOpen: (f) => { const run = linkField(f, () => f.elements.role.value); f.elements.role.addEventListener("change", run); run(); },
      submit: async (v, f) => {
        if (["principal", "super_admin"].includes(v.role) && !a.roles.includes(v.role) && !(await confirmBox("This gives school-wide administrative access.", { title: `Make ${ROLE_LABEL[v.role]}?`, ok: "Yes", danger: true }))) return false;
        await api(`/admin/accounts/${a.id}/roles`, { method: "PUT", body: { roles: [v.role], person_ref: f.elements.person_ref.value.trim() } });
        toast("Saved."); accounts(box, reload, q);
      } });
  });
}

// ───────── my account (Supabase mode) ─────────
export async function myAccount(el) {
  const a = state.me.account;
  el.innerHTML = `<div class="page-head"><div><span class="eyebrow">Account</span><h1>My account</h1><p>${e(state.me.user.name)} · @${e(a.username)} · ${e(a.email || "")}</p></div></div>
    <div class="grid g2"><form class="card" id="pw" novalidate><h3>Change password</h3><div class="stack mt">
      <label class="field"><span>New password</span><input class="input" type="password" name="new" autocomplete="new-password" minlength="10"><small class="hint">At least 10 characters.</small></label>
      <label class="field"><span>Repeat new password</span><input class="input" type="password" name="again" autocomplete="new-password"></label>
      <button class="btn primary" id="pwb">${icon("check")} Update password</button>
      <small class="muted">Signed in with Google? You can still set a password to sign in with your username.</small></div></form>
    <div class="stack"><div class="card"><h3>Access</h3><div class="list mt-s"><div class="row between li"><small>Role</small><b>${e(a.roles.map((x) => ROLE_LABEL[x] || x).join(", "))}</b></div>
      <div class="row between li"><small>Username</small><b>@${e(a.username)}</b></div></div><p class="muted mt-s" style="font-size:12.5px">Roles are set by the school. Contact the office if something looks wrong.</p></div>
    <div class="card"><h3>Security</h3><p class="muted mt-s">Lost a phone or used a shared computer? Sign out everywhere, including here.</p><button class="btn mt" id="out">${icon("logout")} Sign out on all devices</button></div></div></div>`;
  const f = $("#pw");
  f.addEventListener("submit", (ev) => ev.preventDefault());
  $("#pwb").onclick = (ev) => {
    if (f.new.value.length < 10) return toast("New password must be at least 10 characters.", "error");
    if (f.new.value !== f.again.value) return toast("The new passwords don't match.", "error");
    busy(ev.currentTarget, async () => {
      const { error } = await state.sb.auth.updateUser({ password: f.new.value });
      if (error) throw new Error(/reauth|recent/i.test(error.message) ? "For safety, sign out and sign in again, then change your password." : error.message);
      toast("Password updated."); f.reset();
    });
  };
  $("#out").onclick = (ev) => busy(ev.currentTarget, async () => { await state.sb.auth.signOut({ scope: "global" }); location.reload(); });
}

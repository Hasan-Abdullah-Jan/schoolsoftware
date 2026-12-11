import { $, $$, api, avatar, badge, bindRowLinks, busy, confirmBox, e, empty, fdate, formModal, go, icon, isRole, kpi, modal, money,
  on, pctf, route, sectionOptions, state, table, toast, today, sbMode, deleteFlow } from "../core.js";

// ───────── staff ─────────
route("/staff", async ({ el, query }) => {
  const status = query.status || "active";
  const rows = await api(`/staff?status=${status}`);
  el.innerHTML = `<div class="page-head"><div><span class="eyebrow">People</span><h1>Staff</h1><p>${rows.length} ${status === "active" ? "active" : ""} staff members</p></div>
    <div class="actions"><div class="seg"><button data-s="active" class="${status === "active" ? "on" : ""}">Active</button><button data-s="left" class="${status === "left" ? "on" : ""}">Former</button></div><button class="btn primary" id="add">${icon("userplus")} Add staff</button></div></div>
    <div class="card flush">${table([{ label: "Name", render: (s) => `<div class="who">${avatar(s.name, null, "g")}<div><b>${e(s.name)}</b><small>${e(s.designation)} · ${e(s.employee_no)}</small></div></div>` }, { key: "campus", label: "Campus" },
      { label: "Phone", render: (s) => s.phone ? `<a href="tel:${e(s.phone)}">${e(s.phone)}</a>` : "—" }, { label: "Salary", num: true, render: (s) => s.salary !== undefined ? money(s.salary + s.allowances) : "" },
      { label: "Login", render: (s) => s.login ? badge(s.login.role, s.login.active ? "green" : "grey") : `<small class="muted">none</small>` }],
      rows, { click: (s) => `#/staff/${s.id}`, emptyText: "No staff yet." })}</div>`;
  bindRowLinks(el);
  on(el, "click", "[data-s]", (ev, b) => go(`#/staff?status=${b.dataset.s}`));
  $("#add").onclick = () => staffForm();
}, { roles: ["principal"] });

function staffForm(s = null) {
  const camps = state.me.campuses;
  formModal({ title: s ? `Edit ${s.name}` : "Add staff member", wide: true,
    fields: [{ name: "name", label: "Full name", required: true, value: s?.name }, { name: "designation", label: "Designation", required: true, value: s?.designation || "Teacher" },
      { name: "is_teaching", label: "Teaching staff", type: "checkbox", value: s ? s.is_teaching : true }, { name: "campus_id", label: "Campus", type: "select", placeholder: "All campuses", options: camps.map((c) => [c.id, c.name]), value: s?.campus_id, cast: "int" },
      { name: "phone", label: "Mobile", value: s?.phone }, { name: "email", label: "Email (used for login)", type: "email", value: s?.email }, { name: "cnic", label: "CNIC", value: s?.cnic }, { name: "qualification", label: "Qualification", value: s?.qualification },
      { name: "salary", label: "Basic salary (Rs / month)", type: "number", value: s?.salary ?? "", min: 0, required: true }, { name: "allowances", label: "Allowances (Rs / month)", type: "number", value: s?.allowances ?? 0, min: 0 },
      { name: "join_date", label: "Joining date", type: "date", value: s?.join_date || today() }, { name: "gender", label: "Gender", type: "select", options: [["Male", "Male"], ["Female", "Female"]], value: s?.gender, placeholder: "—" },
      ...(!s && !sbMode() ? [{ name: "login_role", label: "Give a login", type: "select", options: [["teacher", "Yes — teacher"], ["accountant", "Yes — accountant"], ["principal", "Yes — principal / admin"]], placeholder: "No login", hint: "Email (or employee no.) is the username." }] : [])],
    submit: async (v) => {
      const body = { ...v, campus_id: v.campus_id ? Number(v.campus_id) : null };
      if (s) { delete body.login_role; await api(`/staff/${s.id}`, { method: "PATCH", body }); toast("Saved."); go(`#/staff/${s.id}`); return; }
      const r = await api("/staff", { method: "POST", body: { ...body, login_role: v.login_role || null } });
      await import("../core.js").then((c) => c.loadStructure(true));
      if (r.login) showLogin(r.login); else toast("Staff member added.");
      go(`#/staff/${r.id}`);
    } });
}
function showLogin(l) { modal({ title: "Login created", body: `<div class="card" style="background:var(--gold-50)"><div class="row between"><span>Username</span><b class="mono">${e(l.username)}</b></div><div class="row between mt-s"><span>Temporary password</span><b class="mono">${e(l.password)}</b></div></div><small class="muted">Shown once. They'll set their own password on first sign-in.</small>`, foot: `<button class="btn primary" data-close>Done</button>` }); }

route("/staff/:id", async ({ el, params }) => {
  const s = await api(`/staff/${params.id}`);
  el.innerHTML = `<div class="card hero" style="padding:24px"><div class="pattern"></div><div class="row between wrap" style="gap:16px"><div class="row" style="gap:18px">${avatar(s.name, null, "xl g")}<div><span class="eyebrow" style="color:var(--gold-300)">${e(s.employee_no)}${s.status !== "active" ? " · former" : ""}</span><h1>${e(s.name)}</h1><p class="muted mt-s">${e(s.designation)} · ${e(s.campus)}${s.phone ? ` · ${e(s.phone)}` : ""}</p></div></div>
    <div class="actions">${s.status === "active" ? `<button class="btn" id="edit">${icon("edit")} Edit</button>${sbMode() ? "" : `<button class="btn" id="login">${icon("key")} ${s.login ? "Reset login" : "Give login"}</button>`}<button class="btn danger" id="left">Mark as left</button>` : ""}<button class="btn" id="del" title="Delete a record entered by mistake">${icon("x")} Delete</button></div></div></div>
    <div class="grid g4 mt">${kpi({ label: "Attendance this year", value: pctf(s.attendance.percent), sub: `${s.attendance.absent} absent · ${s.attendance.late} late · ${s.attendance.leave} leave`, ic: "checksq" })}${kpi({ label: "Periods per week", value: s.periods_per_week, ic: "grid", tone: "gold" })}
      ${kpi({ label: "Monthly pay", value: s.salary !== undefined ? money(s.salary + s.allowances) : "—", ic: "wallet", tone: "soft" })}${kpi({ label: "Class teacher of", value: s.homeroom.join(", ") || "—", ic: "users" })}</div>
    <div class="grid g3 mt"><div class="card"><h3>Teaches</h3>${s.teaches.length ? `<div class="list mt-s">${s.teaches.map((t) => `<div class="row between li"><b>${e(t.subject)}</b><small>${e(t.section)}</small></div>`).join("")}</div>` : `<p class="muted mt-s">No subjects assigned.</p>`}<a class="btn sm mt" href="#/timetable?teacher=${s.id}">${icon("grid")} Timetable</a></div>
      <div class="card"><h3>Details</h3><div class="list mt-s">${[["Email", s.email], ["CNIC", s.cnic], ["Qualification", s.qualification], ["Joined", s.join_date ? fdate(s.join_date) : ""], ["Login", s.login ? `${s.login.username} (${s.login.role})` : "none"]].map(([k, v]) => `<div class="row between li"><small>${k}</small><b>${e(v || "—")}</b></div>`).join("")}</div></div>
      <div class="card"><h3>Recent payslips</h3>${(s.payslips || []).length ? `<div class="list mt-s">${s.payslips.map((p) => `<a class="li" href="#/print/payslip/${p.id}" target="_blank"><div class="grow"><b>${e(p.period)}</b><small>${p.paid_on ? "paid " + fdate(p.paid_on) : "unpaid"}</small></div><b class="mono">${money(p.net)}</b></a>`).join("")}</div>` : `<p class="muted mt-s">None yet.</p>`}</div></div>`;
  $("#edit")?.addEventListener("click", () => staffForm(s));
  $("#del")?.addEventListener("click", () => deleteFlow({ checkUrl: `/staff/${s.id}/delete-check`, deleteUrl: `/staff/${s.id}/delete`, what: "Staff",
    alternative: "Use 'Mark as left' instead: their login is switched off and their history is kept.",
    done: async () => { await import("../core.js").then((c) => c.loadStructure(true)); go("#/staff"); } }));
  $("#login")?.addEventListener("click", () => formModal({ title: "Login access", columns: 1, fields: [{ name: "role", label: "Role", type: "select", options: [["teacher", "Teacher"], ["accountant", "Accountant"], ["principal", "Principal / admin"]], value: s.login?.role || (s.is_teaching ? "teacher" : "accountant") }],
    ok: s.login ? "Reset password" : "Create login", submit: async (v) => { const r = await api(`/staff/${s.id}/login`, { method: "POST", body: v }); showLogin(r); go(`#/staff/${s.id}`); } }));
  $("#left")?.addEventListener("click", () => formModal({ title: `${s.name} is leaving`, sub: "Their login is switched off and class-teacher roles cleared. History is kept.", columns: 1, fields: [{ name: "on", label: "Last working day", type: "date", value: today(), required: true }],
    ok: "Confirm", submit: async (v) => { await api(`/staff/${s.id}/leave-school`, { method: "POST", body: v }); toast("Updated."); go("#/staff"); } }));
}, { roles: ["principal"] });

// ───────── admissions ─────────
const STAGES = [["inquiry", "Inquiry"], ["test", "Test / interview"], ["offered", "Offered"], ["enrolled", "Enrolled"], ["declined", "Declined"]];
route("/admissions", async ({ el }) => {
  const d = await api("/admissions");
  const cls = state.structure.classes;
  el.innerHTML = `<div class="page-head"><div><span class="eyebrow">People</span><h1>Admissions</h1><p>From first call to first day — nothing falls through.</p></div><button class="btn primary" id="add">${icon("plus")} New inquiry</button></div>
    <div class="grid g4" style="margin-bottom:18px">${kpi({ label: "Applications", value: d.stats.total, ic: "inbox" })}${kpi({ label: "Enrolled", value: d.stats.enrolled, ic: "check", tone: "gold" })}${kpi({ label: "Conversion", value: pctf(d.stats.conversion), ic: "trend" })}${kpi({ label: "Follow-ups due", value: d.stats.follow_ups_due, ic: "phone", tone: "soft" })}</div>
    <div style="display:grid;grid-template-columns:repeat(${STAGES.length}, minmax(220px,1fr));gap:14px;overflow-x:auto;padding-bottom:6px">${STAGES.map(([k, l]) => { const items = d.items.filter((a) => a.stage === k); return `
      <div><div class="row between" style="margin-bottom:10px"><b>${l}</b>${badge(String(items.length), k)}</div><div class="stack" style="gap:10px">${items.map((a) => `
        <div class="card lift" style="padding:14px" data-app="${a.id}"><b>${e(a.name)}</b><br><small class="muted">${e(a.class || "Class not set")} · ${e(a.father_name || "")}</small>
          ${a.follow_up && !["enrolled", "declined"].includes(a.stage) ? `<div class="mt-s">${badge("follow up " + fdate(a.follow_up, { year: false }), a.follow_up <= today() ? "red" : "grey")}</div>` : ""}${a.test_date && a.stage === "test" ? `<div class="mt-s">${badge("test " + fdate(a.test_date, { year: false }), "blue")}</div>` : ""}
          ${a.class_id && d.seats[a.class_id] ? `<small class="muted" style="display:block;margin-top:6px">${d.seats[a.class_id].left} seats left</small>` : ""}</div>`).join("") || `<div class="muted" style="font-size:13px;padding:14px;border:1px dashed var(--line);border-radius:14px;text-align:center">Empty</div>`}</div></div>`; }).join("")}</div>`;
  const form = (a = {}) => formModal({ title: a.id ? a.name : "New inquiry", wide: true,
    fields: [{ name: "name", label: "Child's name", required: true, value: a.name }, { name: "father_name", label: "Father's name", value: a.father_name }, { name: "phone", label: "Phone", value: a.phone, required: true },
      { name: "class_id", label: "Class applied for", type: "select", placeholder: "Choose…", options: cls.map((c) => [c.id, c.name]), value: a.class_id, cast: "int" }, { name: "gender", label: "Gender", type: "select", options: [["Male", "Male"], ["Female", "Female"]], value: a.gender, placeholder: "—" },
      { name: "dob", label: "Date of birth", type: "date", value: a.dob }, { name: "previous_school", label: "Previous school", value: a.previous_school }, { name: "source", label: "Heard about us", type: "select", options: ["Walk-in", "Referral", "Facebook", "Website", "Banner", "Other"].map((x) => [x, x]), value: a.source || "Walk-in" },
      ...(a.id ? [{ name: "stage", label: "Stage", type: "select", options: STAGES.filter(([k]) => k !== "enrolled" || a.stage === "enrolled"), value: a.stage }, { name: "test_date", label: "Test date", type: "date", value: a.test_date }, { name: "test_score", label: "Test score (%)", type: "number", value: a.test_score ?? "", min: 0 }] : []),
      { name: "follow_up", label: "Next follow-up", type: "date", value: a.follow_up }, { name: "notes", label: "Notes", type: "textarea", value: a.notes, full: true }],
    submit: async (v) => { const body = { ...v, class_id: v.class_id ? Number(v.class_id) : null }; await api(a.id ? `/admissions/${a.id}` : "/admissions", { method: a.id ? "PATCH" : "POST", body }); toast("Saved."); go("#/admissions"); },
    onOpen: (f, m) => { if (a.id && !a.student_id) { const d = document.createElement("button"); d.className = "btn"; d.type = "button"; d.innerHTML = `${icon("x")} Delete`;
        d.onclick = async () => { if (!(await confirmBox(`Delete the enquiry for ${a.name}? This can't be undone.`, { title: "Delete enquiry?", ok: "Delete", danger: true }))) return; await api(`/admissions/${a.id}`, { method: "DELETE" }); m.close(); toast("Enquiry deleted."); go("#/admissions"); };
        $(".modal-foot", m.el).prepend(d); }
      if (a.id && !a.student_id && a.stage !== "declined") { const b = document.createElement("button"); b.className = "btn gold"; b.innerHTML = `${icon("userplus")} Enroll now`; b.onclick = () => { m.close(); enroll(a); }; $(".modal-foot", m.el).prepend(b); } } });
  const enroll = (a) => formModal({ title: `Enroll ${a.name}`, sub: "Creates the student record, family link, login and admission voucher.", columns: 1,
    fields: [{ name: "section_id", label: "Section", type: "html", html: `<label class="field"><span>Class & section</span><select class="input" name="section_id">${sectionOptions(cls.find((c) => c.id === a.class_id)?.sections[0]?.id)}</select></label>` },
      { name: "guardian_cnic", label: "Father's CNIC (optional)" }, { name: "admission_fee", label: "Admission fee to charge (Rs)", type: "number", value: 0, min: 0 }, ...(sbMode() ? [] : [{ name: "create_login", label: "Create family login", type: "checkbox", value: true }])],
    ok: "Enroll", submit: async (v, f) => { const r = await api(`/admissions/${a.id}/enroll`, { method: "POST", body: { ...v, section_id: Number(f.elements.section_id.value) } }); await import("../core.js").then((c) => c.loadStructure(true)); toast(`Enrolled · ${r.admission_no}`); if (r.password) showLogin({ username: r.username, password: r.password }); go(`#/students/${r.id}`); } });
  $("#add").onclick = () => form();
  on(el, "click", "[data-app]", (ev, c) => { const a = d.items.find((x) => x.id === Number(c.dataset.app)); a.student_id ? go(`#/students/${a.student_id}`) : form(a); });
}, { roles: ["principal", "accountant"] });

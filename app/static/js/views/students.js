import { $, $$, api, avatar, badge, bindRowLinks, busy, confirmBox, debounce, e, empty, fdate, fieldHtml, formModal, go,
  icon, isRole, kpi, loadStructure, modal, money, on, pctf, readForm, ring, route, sectionOptions, setQuery, state, table,
  toast, today, areaChart, MONTHS, parseDate, iso, sbMode, placeMenu, deleteFlow } from "../core.js";

const STATUS = [["active", "Active"], ["withdrawn", "Withdrawn"], ["graduated", "Graduated"], ["all", "Everyone"]];

route("/students", async ({ query, el }) => {
  const q = { q: query.q || "", section_id: query.section || "", status: query.status || "active", sort: query.sort || (isRole("teacher") ? "class" : "name") };
  const office = isRole("principal", "accountant");
  el.innerHTML = `<div class="page-head"><div><span class="eyebrow">People</span><h1>${isRole("teacher") ? "My students" : "Students"}</h1><p id="count">Loading…</p></div>
    <div class="actions">${isRole("principal") ? `<button class="btn" id="import">${icon("upload")} Import from Excel</button>` : ""}${office ? `<a class="btn primary" href="#/students/new">${icon("userplus")} Admit student</a>` : ""}</div></div>
    <div class="card flush"><div class="row wrap" style="padding:16px 20px;gap:10px;border-bottom:1px solid var(--line)">
      <input class="input grow" id="q" placeholder="Search name, father, admission no., phone…" value="${e(q.q)}" style="min-width:220px">
      <select class="input" id="sec" style="width:auto">${sectionOptions(q.section_id, { all: true })}</select>
      ${office ? `<select class="input" id="st" style="width:auto">${STATUS.map(([v, l]) => `<option value="${v}" ${v === q.status ? "selected" : ""}>${l}</option>`).join("")}</select>` : ""}
      <select class="input" id="sort" style="width:auto"><option value="name">Sort: name</option><option value="class" ${q.sort === "class" ? "selected" : ""}>Sort: class & roll</option>${office ? `<option value="due" ${q.sort === "due" ? "selected" : ""}>Sort: fees due</option>` : ""}<option value="recent" ${q.sort === "recent" ? "selected" : ""}>Newest first</option></select>
    </div><div id="list"></div></div>`;
  let offset = 0, rows = [];
  const cols = [
    { label: "Student", render: (r) => `<div class="who">${avatar(r.name, r.photo)}<div><b>${e(r.name)}</b><small>${e(r.admission_no)}${r.father_name ? " · s/o " + e(r.father_name) : ""}</small></div></div>` },
    { label: "Class", render: (r) => `${e(r.section)}${r.roll_no ? ` <small>· #${r.roll_no}</small>` : ""}` },
    { label: "Parent phone", render: (r) => r.phone ? `<a href="tel:${e(r.phone)}">${e(r.phone)}</a>` : "—" },
    ...(office ? [{ label: "Fees due", num: true, render: (r) => r.due ? `<b style="color:var(--red)">${money(r.due)}</b>` : `<span class="muted">—</span>` }] : []),
    { label: "", render: (r) => r.status !== "active" ? badge(r.status) : "" },
  ];
  const load = async (append = false) => {
    if (!append) { offset = 0; rows = []; $("#list").innerHTML = `<div style="padding:20px">${'<div class="skeleton" style="height:44px;margin-bottom:8px"></div>'.repeat(5)}</div>`; }
    const data = await api(`/students?q=${encodeURIComponent(q.q)}&section_id=${q.section_id}&status=${q.status}&sort=${q.sort}&limit=60&offset=${offset}`);
    rows = rows.concat(data.items); offset += data.items.length;
    $("#count").textContent = `${data.total.toLocaleString()} ${q.status === "active" ? "active " : ""}student${data.total === 1 ? "" : "s"}`;
    $("#list").innerHTML = rows.length ? table(cols, rows, { click: (r) => `#/students/${r.id}` }) + (offset < data.total ? `<div class="more-row"><button class="btn" id="more">Show more (${data.total - offset} left)</button></div>` : "")
      : empty(q.q ? "No match" : "No students yet", q.q ? "Try a different spelling or the admission number." : "Admit your first student or import a spreadsheet.", isRole("principal", "accountant") ? `<a class="btn primary" href="#/students/new">${icon("userplus")} Admit student</a>` : "", "users");
    $("#more")?.addEventListener("click", (ev) => busy(ev.target, () => load(true)));
  };
  const refresh = () => { setQuery({ q: q.q, section: q.section_id, status: q.status === "active" ? "" : q.status, sort: q.sort }); load().catch((err) => toast(err.message, "error")); };
  $("#q").addEventListener("input", debounce((ev) => { q.q = ev.target.value.trim(); refresh(); }, 250));
  $("#sec").onchange = (ev) => { q.section_id = ev.target.value; refresh(); };
  $("#st") && ($("#st").onchange = (ev) => { q.status = ev.target.value; refresh(); });
  $("#sort").onchange = (ev) => { q.sort = ev.target.value; refresh(); };
  $("#import")?.addEventListener("click", importDialog);
  bindRowLinks(el);
  await load();
}, { roles: ["principal", "accountant", "teacher"] });

function importDialog() {
  const camps = state.me.campuses;
  const m = modal({ title: "Import students from Excel", sub: "Upload .xlsx or .csv with a header row. Name and Class are required; Father, Section, Gender, DOB, Phone, B-Form, Admission no. are picked up automatically.",
    body: `<div class="stack"><label class="field"><span>Campus</span><select class="input" id="imp-c">${camps.map((c) => `<option value="${c.id}">${e(c.name)}</option>`).join("")}</select></label>
      <label class="field"><span>File</span><input class="input" type="file" id="imp-f" accept=".xlsx,.csv" style="padding-top:9px"></label><div id="imp-out"></div></div>`,
    foot: `<button class="btn" data-close>Cancel</button><button class="btn" id="imp-prev">Preview</button><button class="btn primary" id="imp-go" disabled>Import</button>` });
  const send = async (commit) => {
    const file = $("#imp-f", m.el).files[0]; if (!file) throw new Error("Choose a file first.");
    const fd = new FormData(); fd.append("file", file); fd.append("campus_id", $("#imp-c", m.el).value); fd.append("commit", commit ? "true" : "false");
    return api("/students/import", { method: "POST", form: fd });
  };
  $("#imp-prev", m.el).onclick = (ev) => busy(ev.target, async () => {
    const r = await send(false);
    $("#imp-out", m.el).innerHTML = `<div class="notice-bar ${r.ready ? "green" : "red"}">${icon(r.ready ? "check" : "alert")}<div><b>${r.ready} students ready to import.</b> ${r.errors.length ? r.errors.length + " rows need attention." : ""}</div></div>
      ${r.preview.length ? `<div class="mt-s">${table([{ key: "name", label: "Name" }, { key: "father_name", label: "Father" }, { key: "section", label: "Class" }], r.preview)}</div>` : ""}
      ${r.errors.length ? `<div class="mt-s" style="max-height:140px;overflow:auto;font-size:12.5px">${r.errors.slice(0, 30).map((x) => `<div>Row ${x.row}: ${e(x.error)}</div>`).join("")}</div>` : ""}`;
    $("#imp-go", m.el).disabled = !r.ready;
  });
  $("#imp-go", m.el).onclick = (ev) => busy(ev.target, async () => { const r = await send(true); m.close(); toast(`Imported ${r.created} students.`); await loadStructure(true); go("#/students?sort=recent"); });
}

// ───────── admission ─────────
route("/students/new", async ({ el, query }) => {
  el.innerHTML = `<div class="page-head"><div><span class="eyebrow">Admission</span><h1>Admit a student</h1><p>Six fields are enough to start. Everything else can be added later.</p></div></div>
  <form id="adm" class="grid g-main" novalidate>
    <div class="stack">
      <div class="card"><h3>Student</h3><div class="form-grid mt">
        ${fieldHtml({ name: "name", label: "Full name", required: true, value: query.name || "" })}
        ${fieldHtml({ name: "father_name", label: "Father's name", required: true, value: query.father || "" })}
        ${fieldHtml({ name: "gender", label: "Gender", type: "select", options: [["Male", "Male"], ["Female", "Female"]], placeholder: "Choose…", required: true })}
        <label class="field"><span>Class & section <i>*</i></span><select class="input" name="section_id" required><option value="">Choose…</option>${sectionOptions(query.section)}</select><small class="hint" id="seat"></small></label>
        ${fieldHtml({ name: "dob", label: "Date of birth", type: "date" })}
        ${fieldHtml({ name: "b_form", label: "B-Form no.", placeholder: "42101-1234567-1" })}
        ${fieldHtml({ name: "mother_name", label: "Mother's name" })}
        ${fieldHtml({ name: "admission_no", label: "Admission no.", placeholder: "Automatic", hint: "Leave empty for the next number, or type the number from your old register." })}
        <label class="field"><span>Photo</span><div class="row" style="gap:10px"><div class="avatar" id="ph-prev" style="width:42px;height:42px">${icon("users")}</div><input class="input" type="file" name="photo" accept="image/*" style="padding-top:9px"></div></label>
      </div><div id="dupe"></div>
      <details class="more mt"><summary>More details (optional)</summary><div class="form-grid mt">
        ${fieldHtml({ name: "religion", label: "Religion", value: "Islam" })}${fieldHtml({ name: "nationality", label: "Nationality", value: "Pakistani" })}
        ${fieldHtml({ name: "place_of_birth", label: "Place of birth" })}${fieldHtml({ name: "previous_class", label: "Last class passed" })}
        ${fieldHtml({ name: "leaving_certificate_no", label: "Previous school's leaving cert. no." })}
        ${fieldHtml({ name: "emergency_name", label: "Emergency contact name" })}${fieldHtml({ name: "emergency_phone", label: "Emergency contact phone" })}
        ${fieldHtml({ name: "previous_school", label: "Previous school" })}${fieldHtml({ name: "blood_group", label: "Blood group", type: "select", options: ["A+", "A-", "B+", "B-", "O+", "O-", "AB+", "AB-"].map((x) => [x, x]), placeholder: "—" })}
        ${fieldHtml({ name: "address", label: "Home address", full: true })}
        ${fieldHtml({ name: "medical_notes", label: "Medical notes (private)", type: "textarea", full: true, hint: "Visible only to the principal and class teacher." })}
      </div></details></div>
      <div class="card"><h3>Parent / guardian</h3><div class="form-grid mt">
        ${fieldHtml({ name: "g_phone", label: "Mobile number", required: true, placeholder: "0300-1234567", value: query.phone || "" })}
        ${fieldHtml({ name: "g_cnic", label: "CNIC", placeholder: "42101-1234567-1" })}
        ${fieldHtml({ name: "g_relation", label: "Relation", type: "select", options: [["Father", "Father"], ["Mother", "Mother"], ["Guardian", "Guardian"]], value: "Father" })}
        ${fieldHtml({ name: "g_occupation", label: "Occupation" })}
      </div><div id="sibling"></div></div>
    </div>
    <div class="stack">
      <div class="card"><h3>Fees</h3><div class="stack mt" style="gap:14px">
        <div class="notice-bar" id="fee-info">${icon("wallet")}<span>Choose a class to see the monthly fee.</span></div>
        ${isRole("principal") ? fieldHtml({ name: "tuition_override", label: "Custom monthly tuition (Rs)", type: "number", min: 0, hint: "Leave empty to use the class fee." }) + fieldHtml({ name: "concession", label: "Monthly concession (Rs)", type: "number", value: 0, min: 0 }) + fieldHtml({ name: "concession_reason", label: "Concession reason", placeholder: "e.g. Staff child, merit" }) : ""}
        ${fieldHtml({ name: "transport_fee", label: "Transport fee per month (Rs)", type: "number", value: 0, min: 0, hint: "Added to every monthly voucher." })}
        ${fieldHtml({ name: "transport_route", label: "Transport route / van", placeholder: "e.g. Route 2 · North Nazimabad" })}
        ${fieldHtml({ name: "admission_fee", label: "Admission fee to charge now (Rs)", type: "number", value: 0, min: 0, hint: "Creates a voucher you can collect right away." })}
        ${sbMode() ? `<small class="muted">${icon("shield")} Families create their own account and the school approves it in Users & approvals.</small>` : fieldHtml({ name: "create_login", label: "Create a student/parent login", type: "checkbox", value: true })}
      </div></div>
      <button class="btn primary lg block" id="adm-go">${icon("check")} Admit student</button>
      <a class="btn ghost block" href="#/students">Cancel</a>
    </div></form>`;
  const f = $("#adm");
  if (query.app) f.dataset.app = query.app;
  const heads = isRole("principal", "accountant") ? await api("/fee-heads").catch(() => []) : [];
  const adm = heads.find((h) => /admission/i.test(h.name) && h.frequency === "once");
  if (adm) f.admission_fee.value = adm.amount;
  f.section_id.onchange = () => {
    const c = state.structure.classes.find((c) => c.sections.some((s) => String(s.id) === f.section_id.value));
    const s = c?.sections.find((s) => String(s.id) === f.section_id.value);
    $("#seat").textContent = s ? `${s.students}/${s.capacity} seats filled${s.students >= s.capacity ? " — this section is full" : ""}` : "";
    $("#fee-info").innerHTML = `${icon("wallet")}<span>${c ? `<b>${e(c.name)}</b> monthly tuition: <b>${money(c.tuition_fee)}</b>` : "Choose a class to see the monthly fee."}</span>`;
  };
  if (query.section) f.section_id.onchange();
  const dupeCheck = debounce(async () => {
    const r = await api(`/students/duplicates?name=${encodeURIComponent(f.name.value)}&father_name=${encodeURIComponent(f.father_name.value)}&b_form=${encodeURIComponent(f.b_form.value)}`).catch(() => []);
    $("#dupe").innerHTML = r.length ? `<div class="notice-bar red mt">${icon("alert")}<div>Possible duplicate: ${r.map((s) => `<a href="#/students/${s.id}">${e(s.name)} (${e(s.admission_no)}, ${e(s.status)})</a>`).join(", ")}</div></div>` : "";
  }, 400);
  ["name", "father_name", "b_form"].forEach((n) => f[n].addEventListener("input", dupeCheck));
  let guardianId = null;
  const sibCheck = debounce(async () => {
    const g = await api(`/guardians/lookup?phone=${encodeURIComponent(f.g_phone.value.trim())}&cnic=${encodeURIComponent(f.g_cnic.value.trim())}`).catch(() => null);
    guardianId = g?.id || null;
    $("#sibling").innerHTML = g ? `<div class="notice-bar green mt">${icon("heart")}<div><b>Sibling found.</b> ${e(g.name)} already has ${g.children.map((c) => e(c.name)).join(", ")} in school. This child will be linked to the same family${state.me.school.sibling_discount ? " and gets the sibling discount" : ""}.</div></div>` : "";
  }, 400);
  ["g_phone", "g_cnic"].forEach((n) => f[n].addEventListener("input", sibCheck));
  f.addEventListener("submit", (ev) => ev.preventDefault());
  f.photo.addEventListener("change", async () => { const file = f.photo.files[0]; if (!file) return; try { $("#ph-prev").innerHTML = `<img src="${await resizeImage(file, 120)}" alt="">`; } catch (err) { toast(err.message, "error"); f.photo.value = ""; } });
  $("#adm-go").onclick = (ev) => {
    ev.preventDefault();
    const need = ["name", "father_name", "gender", "section_id", "g_phone"];
    let bad = false; need.forEach((n) => { const x = !f[n].value.trim(); f[n].classList.toggle("invalid", x); bad ||= x; });
    if (bad) return toast("Please fill in the highlighted fields.", "error");
    busy(ev.currentTarget, async () => {
      const body = { admission_no: f.admission_no.value.trim(), name: f.name.value.trim(), father_name: f.father_name.value.trim(), gender: f.gender.value, section_id: Number(f.section_id.value),
        dob: f.dob.value || null, b_form: f.b_form.value.trim(), previous_school: f.previous_school.value.trim(), blood_group: f.blood_group.value,
        address: f.address.value.trim(), medical_notes: f.medical_notes.value.trim(), admission_fee: Number(f.admission_fee.value) || 0,
        create_login: !!f.create_login?.checked, concession: f.concession ? Number(f.concession.value) || 0 : 0,
        concession_reason: f.concession_reason?.value.trim() || "", application_id: f.dataset.app ? Number(f.dataset.app) : null,
        tuition_override: f.tuition_override && f.tuition_override.value !== "" ? Number(f.tuition_override.value) : null,
        transport_fee: Number(f.transport_fee.value) || 0, transport_route: f.transport_route.value.trim(), mother_name: f.mother_name.value.trim(),
        religion: f.religion.value.trim(), nationality: f.nationality.value.trim(), place_of_birth: f.place_of_birth.value.trim(),
        previous_class: f.previous_class.value.trim(), leaving_certificate_no: f.leaving_certificate_no.value.trim(),
        emergency_name: f.emergency_name.value.trim(), emergency_phone: f.emergency_phone.value.trim(),
        photo: f.photo.files[0] ? await resizeImage(f.photo.files[0]) : "",
        guardian: { id: guardianId, name: f.father_name.value.trim(), relation: f.g_relation.value, phone: f.g_phone.value.trim(), cnic: f.g_cnic.value.trim(), occupation: f.g_occupation.value.trim(), address: f.address.value.trim() } };
      const r = await api("/students", { method: "POST", body });
      await loadStructure(true);
      const done = modal({ title: "Admission complete", sub: `${e(body.name)} is now enrolled · admission no. <b>${e(r.admission_no)}</b>`,
        body: r.password ? `<div class="card" style="background:var(--gold-50)"><b>Login for the family</b><div class="row between mt-s"><span>Username</span><b class="mono">${e(r.username)}</b></div><div class="row between"><span>Temporary password</span><b class="mono">${e(r.password)}</b></div><small class="muted">Write this down now — it's shown only once. They'll set their own password on first sign-in.</small></div>` : "",
        foot: `${body.admission_fee ? `<a class="btn gold" href="#/fees/collect/${r.id}">${icon("wallet")} Collect admission fee</a>` : ""}<a class="btn primary" href="#/students/${r.id}">Open profile</a>` });
      on(done.el, "click", "a", () => done.close());
    });
  };
}, { roles: ["principal", "accountant"] });

// ───────── profile ─────────
const NOTE_KIND = { achievement: ["Achievement", "green"], concern: ["Concern", "amber"], discipline: ["Discipline", "red"], note: ["Note", "grey"] };

route("/students/:id", async ({ params, query, el }) => {
  const id = params.id;
  const s = await api(`/students/${id}`);
  const tab = query.tab || "overview";
  const office = isRole("principal", "accountant"), admin = isRole("principal");
  const tabs = [["overview", "Overview"], ["attendance", "Attendance"], ["results", "Results"], ...(s.fees ? [["fees", "Fees"]] : []), ["timeline", "Timeline"], ...(office ? [["documents", "Documents"]] : [])];
  const latest = s.exams[s.exams.length - 1];
  el.innerHTML = `
  <div class="card hero" style="padding:24px"><div class="pattern"></div><div class="row between wrap" style="gap:18px">
    <div class="row" style="gap:18px">${avatar(s.name, s.photo, "xl")}<div><span class="eyebrow" style="color:var(--gold-300)">${e(s.admission_no)} ${s.status !== "active" ? "· " + e(s.status) : ""}</span><h1>${e(s.name)}</h1>
      <p class="muted mt-s">${s.section ? `${e(s.section.label)}${s.section.roll_no ? " · Roll " + s.section.roll_no : ""}` : ""}${s.father_name ? ` · s/o ${e(s.father_name)}` : ""}${s.guardian?.phone ? ` · <a style="color:var(--gold-300)" href="tel:${e(s.guardian.phone)}">${e(s.guardian.phone)}</a>` : ""}</p></div></div>
    <div class="actions">${s.fees && office ? `<a class="btn gold" href="#/fees/collect/${s.id}">${icon("wallet")} Receive fee</a>` : ""}${office ? `<button class="btn" id="edit">${icon("edit")} Edit</button><a class="btn" href="#/print/student/${s.id}" target="_blank" title="Print admission record">${icon("printer")}</a>` : ""}
      ${isRole("principal", "teacher") ? `<button class="btn" id="note">${icon("plus")} Add note</button>` : ""}${admin ? `<button class="btn" id="more">•••</button>` : ""}</div></div></div>
  <div class="grid g4 mt">
    ${kpi({ label: "Attendance this year", value: pctf(s.attendance.percent), sub: `${s.attendance.absent} absent · ${s.attendance.late} late · ${s.attendance.days} days`, ic: "checksq" })}
    ${kpi({ label: "Latest result", value: latest ? pctf(latest.percent) : "—", sub: latest ? `${e(latest.name)} · grade ${e(latest.grade)}` : "No results yet", ic: "award", tone: "gold" })}
    ${s.fees ? kpi({ label: "Fees due", value: money(s.fees.due), sub: s.fees.overdue ? `<span class="trend-down">${money(s.fees.overdue)} overdue</span>` : "Nothing overdue", ic: "wallet", tone: "soft" }) : kpi({ label: "Notes", value: (s.notes || []).length, sub: "achievements & concerns", ic: "edit", tone: "soft" })}
    ${kpi({ label: "Homework", value: `${s.homework.done + s.homework.late ? Math.round((s.homework.done * 100) / (s.homework.done + s.homework.late + s.homework.missing)) : 0}%`, sub: `${s.homework.missing} missing`, ic: "book" })}
  </div>
  <div class="tabs mt">${tabs.map(([k, l]) => `<a href="#/students/${id}?tab=${k}" class="${k === tab ? "on" : ""}">${l}</a>`).join("")}</div>
  <div id="tab"></div>`;
  const T = $("#tab");
  if (tab === "overview") {
    const g = s.guardian;
    const kv = (k, v) => `<div class="row between li"><small>${k}</small><b style="text-align:right">${v || "—"}</b></div>`;
    T.innerHTML = `<div class="grid g3">
      <div class="card"><h3>Personal & admission</h3><div class="list mt-s">${kv("Gender", e(s.gender))}${kv("Date of birth", s.dob ? fdate(s.dob) : "")}${kv("Place of birth", e(s.place_of_birth))}${kv("B-Form", e(s.b_form))}${kv("Mother", e(s.mother_name))}${kv("Religion · Nationality", [s.religion, s.nationality].filter(Boolean).map(e).join(" · "))}${kv("Blood group", e(s.blood_group))}
        ${kv("Admitted", s.admission_date ? fdate(s.admission_date) + (s.admission_class ? " · " + e(s.admission_class) : "") : "")}${kv("Previous school", e([s.previous_school, s.previous_class].filter(Boolean).join(" · ")))}${kv("Emergency contact", e([s.emergency_name, s.emergency_phone].filter(Boolean).join(" · ")))}
        ${s.transport_route || s.transport_fee ? kv("Transport", e(s.transport_route || "") + (s.transport_fee ? ` · ${money(s.transport_fee)}/mo` : "")) : ""}${s.tuition_override !== null && s.tuition_override !== undefined ? kv("Custom tuition", money(s.tuition_override) + "/mo") : ""}${kv("Address", e(s.address))}</div>
        ${s.medical_notes ? `<div class="notice-bar red mt">${icon("heart")}<div><b>Medical:</b> ${e(s.medical_notes)}</div></div>` : ""}</div>
      <div class="card"><h3>Family</h3><div class="list mt-s">${g ? kv(e(g.relation), e(g.name)) + kv("Phone", g.phone ? `<a href="tel:${e(g.phone)}">${e(g.phone)}</a>` : "") + kv("CNIC", e(g.cnic)) + kv("Occupation", e(g.occupation)) : `<div class="li muted">No guardian details yet.</div>`}</div>
        ${s.siblings.length ? `<div class="mt"><small class="muted">Siblings in school</small>${s.siblings.map((x) => `<a class="li" href="#/students/${x.id}"><div class="who">${avatar(x.name)}<div><b>${e(x.name)}</b><small>${e(x.admission_no)}</small></div></div>${x.status !== "active" ? badge(x.status) : ""}</a>`).join("")}</div>` : ""}</div>
      <div class="card"><h3>Notes</h3>${(s.notes || []).length ? `<div class="list mt-s">${s.notes.map((n) => `<div class="li" style="align-items:flex-start"><div class="grow"><div class="row">${badge(...NOTE_KIND[n.kind])}<small>${fdate(n.on)} · ${e(n.by)}</small></div><p class="mt-s" style="font-size:13.5px">${e(n.text)}</p></div></div>`).join("")}</div>` : empty("No notes yet", "Record achievements, concerns or conversations with parents.", "", "edit")}</div>
    </div>
    <div class="card mt"><h3>Enrollment history</h3><div class="mt-s">${table([{ key: "year", label: "Year" }, { key: "section", label: "Class" }, { key: "roll_no", label: "Roll" }, { label: "Outcome", render: (r) => r.outcome ? badge(r.outcome) : badge("current", "green") }], s.history)}</div></div>`;
  } else if (tab === "attendance") {
    await attendanceTab(T, id, query.month);
  } else if (tab === "results") {
    const p = await api(`/students/${id}/progress`);
    T.innerHTML = `<div class="grid g-main"><div class="stack">
      <div class="card"><div class="card-head"><h3>Overall progress</h3></div>${areaChart(p.exams.map((x) => ({ label: x.name, value: x.percent })), { max: 100, fmt: (v) => v + "%" })}</div>
      <div class="card flush"><div class="card-head"><h3>Subject trends</h3><small>vs class average</small></div>${table([{ key: "subject", label: "Subject" },
        ...p.exams.map((x, i) => ({ label: x.name, num: true, render: (r) => { const v = r.points[i]?.percent, c = r.class[i]?.percent; return v === undefined || v === null ? "—" : `<b>${pctf(v)}</b> <small class="muted">/ ${pctf(c)}</small>`; } }))], p.subjects)}</div></div>
      <div class="stack"><div class="card"><h3>What the numbers say</h3>${p.insights.length ? `<div class="stack mt" style="gap:8px">${p.insights.map((i) => `<div class="notice-bar ${i.tone === "good" ? "green" : "red"}">${icon(i.tone === "good" ? "trend" : "alert")}<span>${e(i.text)}</span></div>`).join("")}</div>` : `<p class="muted mt-s">Results look steady — no big changes between exams.</p>`}</div>
      <div class="card"><h3>Report cards</h3><div class="list mt-s">${p.exams.map((x) => `<a class="li" href="#/print/report/${x.id}/${id}" target="_blank"><div class="grow"><b>${e(x.name)}</b><small>${pctf(x.percent)}${x.rank ? ` · position ${x.rank} of ${x.of}` : ""}</small></div>${icon("printer")}</a>`).join("") || `<p class="muted">No exams yet.</p>`}</div></div></div></div>`;
  } else if (tab === "fees") {
    const { feesPanel } = await import("./fees.js");
    await feesPanel(T, id);
  } else if (tab === "timeline") {
    const ev = await api(`/students/${id}/timeline`);
    const ic = { admission: "userplus", enrollment: "layers", payment: "wallet", absent: "alert", exam: "award", leave: "door", left: "logout", achievement: "star", concern: "alert", discipline: "shield", note: "edit" };
    T.innerHTML = `<div class="card">${ev.length ? `<div class="list">${ev.map((x) => `<div class="li"><div class="kpi-icon ${x.kind === "payment" || x.kind === "achievement" ? "gold" : x.kind === "absent" || x.kind === "discipline" ? "soft" : ""}" style="width:36px;height:36px;border-radius:11px">${icon(ic[x.kind] || "star")}</div><div class="grow"><b>${e(x.text)}</b><small>${fdate(x.on)}${x.by ? " · " + e(x.by) : ""}</small></div></div>`).join("")}</div>` : empty("No history yet")}</div>`;
  } else if (tab === "documents") {
    await docsTab(T, id);
  }
  // actions
  $("#edit")?.addEventListener("click", () => editStudent(s));
  $("#note")?.addEventListener("click", () => formModal({ title: "Add a note", sub: `About ${e(s.name)}`, columns: 1,
    fields: [{ name: "kind", label: "Type", type: "select", options: Object.entries(NOTE_KIND).map(([k, v]) => [k, v[0]]), value: "note" }, { name: "text", label: "Note", type: "textarea", required: true }],
    submit: async (v) => { await api(`/students/${id}/notes`, { method: "POST", body: v }); toast("Note saved."); go(`#/students/${id}?tab=overview`); } }));
  $("#more")?.addEventListener("click", (ev) => moreMenu(ev.currentTarget, s));
});

async function attendanceTab(T, id, month) {
  month = month || today().slice(0, 7);
  const d = await api(`/attendance/student/${id}?month=${month}`);
  const [y, mo] = month.split("-").map(Number);
  const first = new Date(y, mo - 1, 1), days = new Date(y, mo, 0).getDate();
  const pad = (first.getDay() + 6) % 7;
  const cells = Array(pad).fill('<div class="d out"></div>').concat(Array.from({ length: days }, (_, i) => {
    const key = `${month}-${String(i + 1).padStart(2, "0")}`; const a = d.days[key];
    return `<div class="d ${a ? a.status : d.holidays.includes(key) ? "hol" : ""}" title="${a ? { P: "Present", A: "Absent", L: "Late", E: "Leave", H: "Half day" }[a.status] : ""}${a?.note ? " · " + e(a.note) : ""}">${i + 1}</div>`;
  }));
  const prev = `${mo === 1 ? y - 1 : y}-${String(mo === 1 ? 12 : mo - 1).padStart(2, "0")}`, next = `${mo === 12 ? y + 1 : y}-${String(mo === 12 ? 1 : mo + 1).padStart(2, "0")}`;
  T.innerHTML = `<div class="grid g-main"><div class="card"><div class="card-head"><a class="btn sm" href="#/students/${id}?tab=attendance&month=${prev}">${icon("chevl")}</a><h3>${MONTHS[mo - 1]} ${y}</h3><a class="btn sm" href="#/students/${id}?tab=attendance&month=${next}">${icon("chev")}</a></div>
    <div class="cal">${["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"].map((x) => `<div class="hd">${x}</div>`).join("")}${cells.join("")}</div>
    <div class="row wrap mt" style="gap:8px">${badge("Present", "green")}${badge("Absent", "red")}${badge("Late", "amber")}${badge("Leave", "blue")}${badge("Holiday", "")}</div></div>
    <div class="card"><h3>This academic year</h3><div class="row mt" style="gap:18px">${ring(d.year.percent)}<div class="grow list">
      <div class="row between"><small>Present</small><b>${d.year.P}</b></div><div class="row between"><small>Absent</small><b>${d.year.A}</b></div><div class="row between"><small>Late</small><b>${d.year.L}</b></div><div class="row between"><small>Leave</small><b>${d.year.E}</b></div></div></div></div></div>`;
}

async function docsTab(T, id) {
  const docs = await api(`/students/${id}/documents`);
  T.innerHTML = `<div class="card"><div class="card-head"><div><h3>Documents</h3><p>B-Form, previous results, certificates, photos.</p></div><button class="btn primary" id="up">${icon("upload")} Upload</button></div>
    ${table([{ label: "Title", render: (d) => `<b>${e(d.title)}</b><br><small>${e(d.filename)}</small>` }, { label: "Size", render: (d) => `${Math.max(1, Math.round(d.size / 1024))} KB` }, { label: "Uploaded", render: (d) => fdate(d.uploaded_at.slice(0, 10)) },
      { label: "", render: (d) => `<button class="btn sm" data-dl="${d.id}" data-name="${e(d.filename)}">${icon("download")}</button> ${isRole("principal", "accountant") ? `<button class="btn sm danger" data-del="${d.id}">${icon("trash")}</button>` : ""}` }], docs, { emptyText: "No documents uploaded." })}</div>`;
  const { download } = await import("../core.js");
  on(T, "click", "[data-dl]", (ev, b) => busy(b, () => download(`/documents/${b.dataset.dl}`, b.dataset.name)));
  on(T, "click", "[data-del]", async (ev, b) => { if (await confirmBox("This file will be removed permanently.", { title: "Delete document?", ok: "Delete", danger: true })) { await api(`/documents/${b.dataset.del}`, { method: "DELETE" }); toast("Deleted."); docsTab(T, id); } });
  $("#up").onclick = () => formModal({ title: "Upload document", columns: 1, fields: [{ name: "title", label: "Title", required: true, placeholder: "e.g. B-Form" }, { name: "file", label: "File (PDF, image, Word, Excel · max 10 MB)", type: "file", required: true }],
    submit: async (v, form) => { const fd = new FormData(); fd.append("title", v.title); fd.append("file", form.elements.file.files[0]); await api(`/students/${id}/documents`, { method: "POST", form: fd }); toast("Uploaded."); docsTab(T, id); } });
}

function editStudent(s) {
  const g = s.guardian || {};
  formModal({ title: "Edit student", sub: e(s.name), wide: true,
    fields: [...(isRole("principal") ? [{ name: "admission_no", label: "Admission no.", required: true, value: s.admission_no, hint: "Their login name changes to match." }] : []),
      { name: "name", label: "Full name", required: true, value: s.name }, { name: "father_name", label: "Father's name", value: s.father_name },
      { name: "gender", label: "Gender", type: "select", options: [["Male", "Male"], ["Female", "Female"]], value: s.gender }, { name: "dob", label: "Date of birth", type: "date", value: s.dob },
      { name: "b_form", label: "B-Form", value: s.b_form }, { name: "blood_group", label: "Blood group", value: s.blood_group },
      { name: "mother_name", label: "Mother's name", value: s.mother_name }, { name: "admission_date", label: "Admission date", type: "date", value: s.admission_date },
      { name: "religion", label: "Religion", value: s.religion }, { name: "nationality", label: "Nationality", value: s.nationality },
      { name: "place_of_birth", label: "Place of birth", value: s.place_of_birth }, { name: "previous_class", label: "Last class passed", value: s.previous_class },
      { name: "g_phone", label: "Parent mobile", value: g.phone }, { name: "g_cnic", label: "Parent CNIC", value: g.cnic },
      { name: "g_occupation", label: "Parent occupation", value: g.occupation }, { name: "g_alt", label: "Second phone", value: g.alt_phone },
      { name: "emergency_name", label: "Emergency contact", value: s.emergency_name }, { name: "emergency_phone", label: "Emergency phone", value: s.emergency_phone },
      { name: "address", label: "Address", value: s.address, full: true }, { name: "previous_school", label: "Previous school", value: s.previous_school },
      { name: "transport_route", label: "Transport route", value: s.transport_route }, { name: "transport_fee", label: "Transport fee / month (Rs)", type: "number", value: s.transport_fee ?? 0, min: 0 },
      ...(isRole("principal") ? [{ name: "tuition_override", label: "Custom monthly tuition (Rs)", type: "number", value: s.tuition_override ?? "", min: 0, hint: "Empty = class fee", nullable: true }, { name: "concession", label: "Monthly concession (Rs)", type: "number", value: s.concession ?? 0, min: 0 }, { name: "concession_reason", label: "Concession reason", value: s.concession_reason }] : []),
      ...(s.medical_notes !== null ? [{ name: "medical_notes", label: "Medical notes (private)", type: "textarea", value: s.medical_notes, full: true }] : []),
      { name: "photo", label: "Photo (optional)", type: "file", full: true }],
    submit: async (v, form) => {
      const body = { ...v }; ["g_phone", "g_cnic", "g_occupation", "g_alt", "photo"].forEach((k) => delete body[k]);
      if (body.transport_fee === null) body.transport_fee = 0;
      if (body.concession === null) body.concession = 0;
      body.guardian = { name: g.name || v.father_name, phone: v.g_phone || "", cnic: v.g_cnic || "", occupation: v.g_occupation || "", alt_phone: v.g_alt || "" };
      const file = form.elements.photo.files[0];
      if (file) body.photo = await resizeImage(file);
      await api(`/students/${s.id}`, { method: "PATCH", body }); toast("Saved."); go(`#/students/${s.id}`);
    } });
}

export function resizeImage(file, max = 360) {
  return new Promise((resolve, reject) => {
    const img = new Image(); const url = URL.createObjectURL(file);
    img.onload = () => { const k = Math.min(1, max / Math.max(img.width, img.height)); const c = document.createElement("canvas"); c.width = img.width * k; c.height = img.height * k; c.getContext("2d").drawImage(img, 0, 0, c.width, c.height); URL.revokeObjectURL(url); resolve(c.toDataURL("image/jpeg", 0.85)); };
    img.onerror = () => reject(new Error("That file isn't an image."));
    img.src = url;
  });
}

function moreMenu(btn, s) {
  const old = $(".menu"); if (old) { old.remove(); return; }
  const m = document.createElement("div"); m.className = "menu";
  const active = s.status === "active";
  m.innerHTML = `<button data-a="cert">${icon("award")} Issue certificate</button><a href="#/print/idcards?ids=${s.id}" target="_blank">${icon("clipboard")} Print ID card</a>${active ? `<button data-a="move">${icon("layers")} Change section</button>${sbMode() ? "" : `<button data-a="login">${icon("key")} ${s.has_login ? "Reset" : "Create"} family login</button>`}<button data-a="withdraw">${icon("logout")} Withdraw / graduate</button>` : `<button data-a="readmit">${icon("userplus")} Re-admit</button>`}${isRole("principal") ? `<button data-a="delete" style="color:var(--red-600, #b42318)">${icon("x")} Delete (entered by mistake)</button>` : ""}`;
  placeMenu(btn, m);
  setTimeout(() => document.addEventListener("click", function h(ev) { if (!m.contains(ev.target)) { m.remove(); document.removeEventListener("click", h); } }), 0);
  on(m, "click", "[data-a]", async (ev, b) => {
    m.remove();
    const a = b.dataset.a;
    if (a === "delete") return deleteFlow({ checkUrl: `/students/${s.id}/delete-check`, deleteUrl: `/students/${s.id}/delete`, what: "Student",
      alternative: "Use Withdraw / graduate instead: the student leaves the class lists, their login stops, and their record stays.",
      done: async () => { await loadStructure(true); go("#/students"); } });
    if (a === "cert") return import("./records.js").then((r) => r.issueCertificate({ id: s.id, name: s.name, admission_no: s.admission_no, status: s.status }, s.status === "active" ? "character" : "leaving"));
    if (a === "move" || a === "readmit") formModal({ title: a === "move" ? "Change section" : "Re-admit student", columns: 1,
      fields: [{ name: "section_id", label: "New class & section", type: "html", html: `<label class="field"><span>Class & section</span><select class="input" name="section_id">${sectionOptions(s.section?.id)}</select></label>` }],
      submit: async (_, form) => { await api(`/students/${s.id}/${a}`, { method: "POST", body: { section_id: Number(form.elements.section_id.value) } }); await loadStructure(true); toast("Done."); go(`#/students/${s.id}`); } });
    if (a === "withdraw") formModal({ title: `Withdraw ${s.name}`, sub: "Their full record — attendance, results, payments — is kept. Unpaid future vouchers are cancelled.", columns: 1,
      fields: [{ name: "status", label: "Reason type", type: "select", options: [["withdrawn", "Leaving the school"], ["graduated", "Graduated"]], value: "withdrawn" }, { name: "on", label: "Last day", type: "date", value: today(), required: true }, { name: "reason", label: "Reason", required: true, placeholder: "e.g. Family moved to Lahore" }],
      ok: "Withdraw", submit: async (v) => { await api(`/students/${s.id}/withdraw`, { method: "POST", body: v }); await loadStructure(true); toast("Student withdrawn."); go(`#/students/${s.id}`); } });
    if (a === "login") {
      if (!(await confirmBox(s.has_login ? "The old password will stop working." : "A login will be created for the student and family.", { title: s.has_login ? "Reset login?" : "Create login?", ok: "Continue" }))) return;
      const r = await api(`/students/${s.id}/login`, { method: "POST" });
      modal({ title: "Family login", body: `<div class="card" style="background:var(--gold-50)"><div class="row between"><span>Username</span><b class="mono">${e(r.username)}</b></div><div class="row between mt-s"><span>Temporary password</span><b class="mono">${e(r.password)}</b></div></div><small class="muted">Shown once. They'll choose their own password after signing in.</small>`, foot: `<button class="btn primary" data-close>Done</button>` });
    }
  });
}

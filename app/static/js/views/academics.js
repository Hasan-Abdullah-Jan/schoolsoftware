import { $, $$, api, avatar, badge, busy, confirmBox, e, empty, fday, fdate, formModal, go, icon, isRole, loadStructure, modal,
  money, on, route, sectionOptions, state, table, toast, today, iso, parseDate, allSections, subjectName, sectionLabel } from "../core.js";

// ───────── classes & subjects ─────────
route("/classes", async ({ el, query }) => {
  const st = await loadStructure(true);
  const camps = state.me.campuses;
  const teacherOpts = (sel) => `<option value="">— none —</option>` + (st.teachers || []).map((t) => `<option value="${t.id}" ${t.id === sel ? "selected" : ""}>${e(t.name)}</option>`).join("");
  const open = query.class;
  el.innerHTML = `<div class="page-head"><div><span class="eyebrow">Academics</span><h1>Classes & subjects</h1><p>Classes, sections, monthly tuition, subjects and who teaches them.</p></div>
    <div class="actions"><button class="btn" id="subj">${icon("book")} Subjects (${st.subjects.length})</button><button class="btn primary" id="add">${icon("plus")} Add class</button></div></div>
    ${st.classes.length ? camps.filter((c) => st.classes.some((k) => k.campus_id === c.id)).map((camp) => `<h3 class="mt" style="margin-bottom:10px">${e(camp.name)}</h3><div class="grid g3">${st.classes.filter((c) => c.campus_id === camp.id).map((c) => `
      <div class="card lift"><div class="row between"><div><h2>${e(c.name)}</h2><small>${c.sections.reduce((a, s) => a + s.students, 0)} students · ${c.subjects.length} subjects</small></div><b class="mono" style="color:var(--gold-700)">${money(c.tuition_fee)}<small class="muted">/mo</small></b></div>
        <div class="list mt-s">${c.sections.map((s) => `<div class="li"><div class="grow"><b>Section ${e(s.name)}</b><small>${e(s.class_teacher || "No class teacher")} · ${s.students}/${s.capacity}${s.room ? " · " + e(s.room) : ""}</small></div><button class="btn sm" data-sec="${s.id}">${icon("edit")}</button><button class="btn sm" data-assign="${s.id}" title="Subject teachers">${icon("users")}</button></div>`).join("")}</div>
        <div class="row mt wrap" style="gap:6px"><button class="btn sm" data-edit="${c.id}">${icon("edit")} Edit</button><button class="btn sm" data-subjects="${c.id}">${icon("book")} Subjects</button><button class="btn sm" data-addsec="${c.id}">${icon("plus")} Section</button></div></div>`).join("")}</div>`).join("")
      : `<div class="card">${empty("No classes yet", "Add your first class — e.g. Grade 1 with sections A and B.", `<button class="btn primary" onclick="document.getElementById('add').click()">${icon("plus")} Add class</button>`, "layers")}</div>`}`;
  const cls = (id) => st.classes.find((c) => c.id === Number(id));
  const sec = (id) => st.classes.flatMap((c) => c.sections.map((s) => ({ ...s, cls: c }))).find((s) => s.id === Number(id));
  const reload = async () => { await loadStructure(true); go("#/classes"); };
  $("#add").onclick = () => formModal({ title: "Add class", fields: [{ name: "name", label: "Class name", required: true, placeholder: "Grade 6" }, { name: "campus_id", label: "Campus", type: "select", options: camps.map((c) => [c.id, c.name]), value: state.campus || camps[0]?.id, cast: "int" },
    { name: "tuition_fee", label: "Monthly tuition (Rs)", type: "number", required: true, min: 0 }, { name: "level", label: "Order / level", type: "number", value: st.classes.length, hint: "Used for sorting and promotion." },
    { name: "sections", label: "Sections", value: "A", hint: "Comma separated, e.g. A, B" }],
    submit: async (v) => { await api("/classes", { method: "POST", body: { ...v, campus_id: Number(v.campus_id), sections: v.sections.split(",").map((x) => x.trim()).filter(Boolean) } }); toast("Class added."); reload(); } });
  on(el, "click", "[data-edit]", (ev, b) => { const c = cls(b.dataset.edit); formModal({ title: `Edit ${c.name}`, fields: [{ name: "name", label: "Name", value: c.name, required: true }, { name: "tuition_fee", label: "Monthly tuition (Rs)", type: "number", value: c.tuition_fee, min: 0, required: true }, { name: "level", label: "Order / level", type: "number", value: c.level }],
    submit: async (v) => { await api(`/classes/${c.id}`, { method: "PATCH", body: v }); toast("Saved. New vouchers will use the new fee."); reload(); } }); });
  on(el, "click", "[data-addsec]", (ev, b) => formModal({ title: "Add section", fields: [{ name: "name", label: "Section", required: true, placeholder: "C" }, { name: "room", label: "Room" }, { name: "capacity", label: "Capacity", type: "number", value: 30 }],
    submit: async (v) => { await api("/sections", { method: "POST", body: { ...v, class_id: Number(b.dataset.addsec) } }); toast("Section added."); reload(); } }));
  on(el, "click", "[data-sec]", (ev, b) => { const s = sec(b.dataset.sec); formModal({ title: `${s.label}`, fields: [{ name: "class_teacher_id", label: "Class teacher", type: "html", html: `<label class="field"><span>Class teacher</span><select class="input" name="class_teacher_id">${teacherOpts(s.class_teacher_id)}</select></label>` },
    { name: "room", label: "Room", value: s.room }, { name: "capacity", label: "Capacity", type: "number", value: s.capacity }],
    submit: async (v, form) => { await api(`/sections/${s.id}`, { method: "PATCH", body: { room: v.room, capacity: v.capacity, class_teacher_id: form.elements.class_teacher_id.value ? Number(form.elements.class_teacher_id.value) : null } }); toast("Saved."); reload(); } }); });
  on(el, "click", "[data-subjects]", (ev, b) => {
    const c = cls(b.dataset.subjects); const have = Object.fromEntries(c.subjects.map((s) => [s.subject_id, s.periods_per_week]));
    const m = modal({ title: `Subjects for ${c.name}`, sub: "Tick the subjects taught and set periods per week (used by the timetable generator).",
      body: `<div class="list">${st.subjects.map((s) => `<div class="li"><label class="check grow"><input type="checkbox" data-s="${s.id}" ${have[s.id] !== undefined ? "checked" : ""}> ${e(s.name)}</label><input class="input sm" type="number" min="0" max="12" data-p="${s.id}" value="${have[s.id] ?? 4}" style="width:80px"> <small>/ week</small></div>`).join("")}</div>`,
      foot: `<button class="btn" data-close>Cancel</button><button class="btn primary" id="ok">Save</button>` });
    $("#ok", m.el).onclick = (ev2) => busy(ev2.target, async () => { const subjects = $$("[data-s]", m.el).filter((x) => x.checked).map((x) => ({ subject_id: Number(x.dataset.s), periods_per_week: Number($(`[data-p="${x.dataset.s}"]`, m.el).value) || 0 })); await api(`/classes/${c.id}/subjects`, { method: "PUT", body: { subjects } }); m.close(); toast("Subjects saved."); reload(); });
  });
  on(el, "click", "[data-assign]", (ev, b) => {
    const s = sec(b.dataset.assign); const asg = Object.fromEntries((st.assignments || []).filter((a) => a.section_id === s.id).map((a) => [a.subject_id, a.staff_id]));
    if (!s.cls.subjects.length) return toast("Add subjects to this class first.", "error");
    const m = modal({ title: `Subject teachers · ${s.label}`, body: `<div class="list">${s.cls.subjects.map((x) => `<div class="li"><b class="grow">${e(x.name)}</b><select class="input sm" data-a="${x.subject_id}" style="width:220px">${teacherOpts(asg[x.subject_id])}</select></div>`).join("")}</div>`,
      foot: `<button class="btn" data-close>Cancel</button><button class="btn primary" id="ok">Save</button>` });
    $("#ok", m.el).onclick = (ev2) => busy(ev2.target, async () => { for (const x of $$("[data-a]", m.el)) { const v = x.value ? Number(x.value) : null; if ((asg[x.dataset.a] ?? null) !== v) await api("/assignments", { method: "PUT", body: { section_id: s.id, subject_id: Number(x.dataset.a), staff_id: v } }); } m.close(); toast("Teachers assigned."); reload(); });
  });
  $("#subj").onclick = () => { const m = modal({ title: "Subjects", body: `<div class="row wrap" style="gap:6px">${st.subjects.map((s) => badge(s.name, "grey")).join("")}</div><form class="row mt" id="sf"><input class="input grow" name="name" placeholder="New subject, e.g. Arabic"><button class="btn primary">${icon("plus")} Add</button></form>` });
    $("#sf", m.el).onsubmit = (ev) => { ev.preventDefault(); const n = ev.target.name.value.trim(); if (!n) return; busy($("button", ev.target), async () => { await api("/subjects", { method: "POST", body: { name: n } }); m.close(); toast("Subject added."); reload(); }); }; };
}, { roles: ["principal"] });

// ───────── timetable ─────────
route("/timetable", async ({ el, query }) => {
  const st = state.structure;
  const admin = isRole("principal");
  const mode = query.teacher ? "teacher" : query.section ? "section" : isRole("teacher") ? "teacher" : "section";
  const secId = query.section || (isRole("student") ? state.me.student?.section?.id : allSections()[0]?.id);
  const staffId = query.teacher || state.me.user.staff_id;
  const url = isRole("student") ? "/timetable" : mode === "teacher" ? `/timetable?staff_id=${staffId}` : `/timetable?section_id=${secId}`;
  const [d, periods] = [await api(url), st.periods];
  const grid = {}; d.slots.forEach((s) => (grid[`${s.day}:${s.period}`] = s));
  const subjIdx = {}; st.subjects.forEach((s, i) => (subjIdx[s.id] = i % 8));
  const nowDay = (new Date().getDay() + 6) % 7, hm = new Date().toTimeString().slice(0, 5);
  const title = isRole("student") ? state.me.student?.section?.label : mode === "teacher" ? (st.teachers || []).find((t) => String(t.id) === String(staffId))?.name || "My timetable" : sectionLabel(secId);
  el.innerHTML = `<div class="page-head"><div><span class="eyebrow">Academics</span><h1>Timetable</h1><p>${e(title || "")}</p></div>
    <div class="actions">${!isRole("student") ? `<select class="input" id="pick" style="width:auto"><optgroup label="Classes">${allSections().map((s) => `<option value="s${s.id}" ${mode === "section" && String(s.id) === String(secId) ? "selected" : ""}>${e(s.label)}</option>`).join("")}</optgroup><optgroup label="Teachers">${(st.teachers || []).map((t) => `<option value="t${t.id}" ${mode === "teacher" && String(t.id) === String(staffId) ? "selected" : ""}>${e(t.name)}</option>`).join("")}</optgroup></select>` : ""}
      ${admin ? `<button class="btn gold" id="gen">${icon("sparkle")} Auto-generate</button>` : ""}<button class="btn" onclick="window.print()">${icon("printer")}</button></div></div>
    ${admin && mode === "section" ? `<div class="notice-bar" style="margin-bottom:16px">${icon("edit")} Click any period to change it. Teacher clashes are blocked automatically.</div>` : ""}
    <div class="card" style="overflow-x:auto"><div class="tt" style="grid-template-columns:88px repeat(${d.days.length}, minmax(130px,1fr));min-width:${88 + d.days.length * 130}px">
      <div></div>${d.days.map((x) => `<div class="tt-h" style="${x.index === nowDay ? "color:var(--gold-700)" : ""}">${x.name}</div>`).join("")}
      ${periods.map((p) => `<div class="tt-h" style="text-transform:none;letter-spacing:0"><b style="color:var(--ink);font-size:12.5px">${e(p.label)}</b><br>${p.start}–${p.end}</div>${d.days.map((x) => {
        if (p.is_break) return `<div class="tt-cell break">Break</div>`;
        const s = grid[`${x.index}:${p.number}`];
        const now = x.index === nowDay && p.start <= hm && hm < p.end;
        const edit = admin && mode === "section" ? `editable" data-day="${x.index}" data-p="${p.number}` : "";
        return s ? `<div class="tt-cell subj-${subjIdx[s.subject_id]} ${now ? "now" : ""} ${edit}"><b>${e(s.subject)}</b><small>${e(mode === "teacher" ? s.section : s.teacher || "No teacher")}</small>${s.room ? `<small>${e(s.room)}</small>` : ""}</div>` : `<div class="tt-cell empty-cell ${edit}"></div>`;
      }).join("")}`).join("")}
    </div></div>`;
  $("#pick")?.addEventListener("change", (ev) => { const v = ev.target.value; go(v[0] === "s" ? `#/timetable?section=${v.slice(1)}` : `#/timetable?teacher=${v.slice(1)}`); });
  on(el, "click", ".tt-cell.editable", (ev, c) => {
    const cur = grid[`${c.dataset.day}:${c.dataset.p}`];
    const cls = st.classes.find((k) => k.sections.some((s) => String(s.id) === String(secId)));
    formModal({ title: `${d.days.find((x) => x.index === Number(c.dataset.day)).name} · ${periods.find((p) => p.number === Number(c.dataset.p)).label}`, sub: e(sectionLabel(secId)), columns: 1,
      fields: [{ name: "subject_id", label: "Subject", type: "select", placeholder: "— Free period —", options: (cls?.subjects || []).map((s) => [s.subject_id, s.name]), value: cur?.subject_id },
        { name: "staff_id", label: "Teacher", type: "select", placeholder: "Assigned subject teacher", options: (st.teachers || []).map((t) => [t.id, t.name]), value: cur?.staff_id, hint: "Leave as is to use the subject's assigned teacher." }, { name: "room", label: "Room (optional)", value: cur?.room || "" }],
      submit: async (v) => { await api("/timetable/slot", { method: "PUT", body: { section_id: Number(secId), day: Number(c.dataset.day), period: Number(c.dataset.p), subject_id: v.subject_id ? Number(v.subject_id) : null, staff_id: v.staff_id ? Number(v.staff_id) : null, room: v.room } }); toast("Timetable updated."); go(location.hash); } });
  });
  $("#gen")?.addEventListener("click", () => {
    const m = modal({ title: "Auto-generate timetable", sub: "Builds clash-free timetables from each class's subjects, periods per week and assigned teachers. Existing timetables for the chosen classes are replaced.",
      body: `<label class="check"><input type="radio" name="scope" value="one" checked> Only ${e(sectionLabel(secId) || "this class")}</label><label class="check mt-s"><input type="radio" name="scope" value="all"> All classes${state.campus ? " on this campus" : ""}</label><div id="gen-out"></div>`,
      foot: `<button class="btn" data-close>Cancel</button><button class="btn gold" id="go">${icon("sparkle")} Generate</button>` });
    $("#go", m.el).onclick = (ev) => busy(ev.target, async () => {
      const all = $("input[name=scope]:checked", m.el).value === "all";
      const r = await api("/timetable/generate", { method: "POST", body: { section_ids: all ? allSections().map((s) => s.id) : [Number(secId)] } });
      $("#gen-out", m.el).innerHTML = `<div class="notice-bar ${r.unplaced ? "" : "green"} mt">${icon(r.unplaced ? "alert" : "check")}<div><b>${r.placed} lessons placed</b>${r.unplaced ? `, ${r.unplaced} couldn't fit` : " with no clashes"}.</div></div>${r.warnings.length ? `<div class="mt-s" style="font-size:12.5px;max-height:120px;overflow:auto">${r.warnings.map((w) => `<div>• ${e(w)}</div>`).join("")}</div>` : ""}`;
      $("#go", m.el).outerHTML = `<button class="btn primary" id="done">View timetable</button>`;
      $("#done", m.el).onclick = () => { m.close(); go(location.hash); };
    });
  });
});

// ───────── homework ─────────
route("/homework", async ({ el, query }) => {
  if (isRole("student")) return (await import("./portal.js")).studentHomework(el);
  const scope = query.scope || "current";
  const rows = await api(`/homework?scope=${scope}${query.section ? `&section_id=${query.section}` : ""}`);
  el.innerHTML = `<div class="page-head"><div><span class="eyebrow">Academics</span><h1>Homework</h1><p>Set it once for several sections; tick who submitted.</p></div>
    <div class="actions"><div class="seg"><button data-s="current" class="${scope === "current" ? "on" : ""}">Current</button><button data-s="past" class="${scope === "past" ? "on" : ""}">Past</button></div>${isRole("principal", "teacher") ? `<button class="btn primary" id="new">${icon("plus")} Set homework</button>` : ""}</div></div>
    <div class="card flush">${table([{ label: "Homework", render: (h) => `<b>${e(h.title)}</b><br><small>${e(h.subject)} · ${e(h.teacher || "")}</small>` }, { key: "section", label: "Class" },
      { label: "Due", render: (h) => `${fday(h.due_on)} ${h.due_on < today() ? "" : h.due_on === today() ? badge("today", "amber") : ""}` },
      { label: "Checked", render: (h) => { const c = h.checks || {}; const n = (c.done || 0) + (c.late || 0) + (c.missing || 0); return n ? `${c.done || 0} done${c.missing ? ` · <span style="color:var(--red)">${c.missing} missing</span>` : ""}` : h.due_on <= today() ? badge("to check", "amber") : `<small class="muted">not due</small>`; } }],
      rows, { click: (h) => `#/homework/${h.id}`, emptyText: scope === "current" ? "No current homework." : "No past homework." })}</div>`;
  on(el, "click", "[data-s]", (ev, b) => go(`#/homework?scope=${b.dataset.s}`));
  const { bindRowLinks } = await import("../core.js"); bindRowLinks(el);
  $("#new")?.addEventListener("click", newHomework);
  if (query.new) newHomework();
}, { roles: ["principal", "teacher", "student"] });

function newHomework() {
  const mine = isRole("teacher") ? state.me.subjects : (state.structure.assignments || []).map((a) => ({ section_id: a.section_id, subject_id: a.subject_id, subject: subjectName(a.subject_id), section: sectionLabel(a.section_id) }));
  const subjects = [...new Map(mine.map((x) => [x.subject_id, x.subject])).entries()];
  if (!subjects.length) return toast("You don't have any subjects assigned yet.", "error");
  const m = formModal({ title: "Set homework", columns: 1,
    fields: [{ name: "subject_id", label: "Subject", type: "select", options: subjects, required: true }, { name: "sections", label: "Sections", type: "html", html: `<div class="field"><span>Sections</span><div id="hw-secs" class="row wrap" style="gap:12px"></div></div>` },
      { name: "title", label: "What to do", required: true, placeholder: "e.g. Exercise 5.2, Q1–10" }, { name: "details", label: "Details (optional)", type: "textarea" },
      { name: "due_on", label: "Due date", type: "date", required: true, value: iso(new Date(Date.now() + 864e5)), min: today() }],
    ok: "Send to class", submit: async (v, form) => {
      const ids = $$("#hw-secs input:checked", form).map((x) => Number(x.value));
      if (!ids.length) { toast("Choose at least one section.", "error"); return false; }
      await api("/homework", { method: "POST", body: { section_ids: ids, subject_id: Number(v.subject_id), title: v.title, details: v.details || "", due_on: v.due_on } });
      toast(`Homework sent to ${ids.length} section${ids.length > 1 ? "s" : ""}.`); go("#/homework");
    } });
  const form = $("form", m.el);
  const paint = () => { const sid = Number(form.elements.subject_id.value); $("#hw-secs", form).innerHTML = mine.filter((x) => x.subject_id === sid).map((x, i) => `<label class="check"><input type="checkbox" value="${x.section_id}" ${i === 0 ? "checked" : ""}> ${e(x.section)}</label>`).join(""); };
  form.elements.subject_id.onchange = paint; paint();
}

route("/homework/:id", async ({ el, params }) => {
  const h = await api(`/homework/${params.id}`);
  const marks = Object.fromEntries(h.students.map((s) => [s.id, s.status]));
  el.innerHTML = `<div class="page-head"><div><span class="eyebrow">${e(h.subject)} · ${e(h.section)}</span><h1>${e(h.title)}</h1><p>Set ${fday(h.assigned_on)} · due ${fday(h.due_on)}${h.details ? " · " + e(h.details) : ""}</p></div>
    <div class="actions"><button class="btn danger" id="del">${icon("trash")} Delete</button></div></div>
    <div class="card"><div class="row wrap" style="gap:8px"><button class="btn sm" id="all">${icon("check")} Everyone submitted</button><small class="muted">Then mark the few who didn't.</small></div></div>
    <div class="att-list mt">${h.students.map((s) => `<div class="att-item" data-id="${s.id}"><span class="roll">${s.roll_no || ""}</span>${avatar(s.name)}<div class="grow"><b>${e(s.name)}</b></div>
      <div class="pick">${[["done", "✓", "P"], ["late", "L", "L"], ["missing", "✗", "A"]].map(([k, t, c]) => `<button type="button" data-k="${k}" data-c="${c}" title="${k}">${t}</button>`).join("")}</div></div>`).join("")}</div>
    <div class="sticky-bar"><div class="grow"><b id="cnt"></b></div><button class="btn gold lg" id="save">${icon("check")} Save</button></div>`;
  const paint = () => {
    $$(".att-item", el).forEach((it) => $$("button", it).forEach((b) => (b.className = marks[it.dataset.id] === b.dataset.k ? `on ${b.dataset.c}` : "")));
    const v = Object.values(marks); $("#cnt").textContent = `${v.filter((x) => x === "done").length} done · ${v.filter((x) => x === "late").length} late · ${v.filter((x) => x === "missing").length} missing · ${v.filter((x) => !x).length} unchecked`;
  };
  paint();
  on(el, "click", ".pick button", (ev, b) => { const id = b.closest(".att-item").dataset.id; marks[id] = marks[id] === b.dataset.k ? null : b.dataset.k; paint(); });
  $("#all").onclick = () => { Object.keys(marks).forEach((k) => (marks[k] = "done")); paint(); };
  $("#save").onclick = (ev) => busy(ev.currentTarget, async () => { await api(`/homework/${h.id}/checks`, { method: "POST", body: { checks: Object.entries(marks).map(([id, status]) => ({ student_id: Number(id), status })) } }); toast("Saved."); go("#/homework"); });
  $("#del").onclick = async () => { if (await confirmBox("Students will no longer see this homework.", { title: "Delete homework?", ok: "Delete", danger: true })) { await api(`/homework/${h.id}`, { method: "DELETE" }); toast("Deleted."); go("#/homework"); } };
}, { roles: ["principal", "teacher"] });

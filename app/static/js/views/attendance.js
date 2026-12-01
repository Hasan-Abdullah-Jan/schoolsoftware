import { $, $$, api, avatar, badge, bindRowLinks, busy, e, empty, fday, fdate, formModal, go, icon, isRole, kpi, on, pctf,
  route, sectionOptions, setQuery, state, table, toast, today, iso, parseDate, MONTHS, sectionLabel } from "../core.js";

const LABEL = { P: "Present", A: "Absent", L: "Late", E: "Leave", H: "Half day" };

route("/attendance", async ({ query, el }) => {
  const tab = query.tab || "mark";
  const admin = isRole("principal");
  const tabs = admin ? [["mark", "Mark class"], ["overview", "School today"], ["staff", "Staff"], ["register", "Monthly register"]] : [["mark", "Mark class"], ["register", "Monthly register"]];
  el.innerHTML = `<div class="page-head"><div><span class="eyebrow">Daily</span><h1>Attendance</h1><p>Everyone starts present — tap only the exceptions.</p></div></div>
    <div class="tabs">${tabs.map(([k, l]) => `<a href="#/attendance?tab=${k}" class="${k === tab ? "on" : ""}">${l}</a>`).join("")}</div><div id="att"></div>`;
  const box = $("#att");
  if (tab === "mark") return markSheet(box, query);
  if (tab === "overview") return overview(box, query);
  if (tab === "staff") return staffSheet(box, query);
  if (tab === "register") return register(box, query);
}, { roles: ["principal", "teacher"] });

function defaultSection(query) {
  if (query.section) return query.section;
  if (isRole("teacher")) return (state.me.sections.find((s) => s.homeroom) || state.me.sections[0])?.id || "";
  return state.structure.classes[0]?.sections[0]?.id || "";
}

async function markSheet(box, query) {
  const sec = defaultSection(query);
  const on_ = query.date || today();
  if (!sec) { box.innerHTML = `<div class="card">${empty("No classes assigned", "Ask the principal to assign you a class.", "", "users")}</div>`; return; }
  const d = await api(`/attendance/sheet?section_id=${sec}&on=${on_}`);
  const marks = Object.fromEntries(d.students.map((s) => [s.id, { status: s.status || "P", note: s.note || "" }]));
  const fresh = !d.saved;
  const prevDay = iso(new Date(parseDate(on_).getTime() - 864e5)), nextDay = iso(new Date(parseDate(on_).getTime() + 864e5));
  box.innerHTML = `<div class="card"><div class="att-head">
      <select class="input" id="sec" style="width:auto;min-width:180px">${sectionOptions(sec)}</select>
      <div class="row" style="gap:4px"><a class="btn sm" href="#/attendance?section=${sec}&date=${prevDay}">${icon("chevl")}</a><input type="date" class="input" id="date" value="${on_}" max="${today()}" style="width:auto"><a class="btn sm ${nextDay > today() ? "" : ""}" ${nextDay > today() ? "disabled" : `href="#/attendance?section=${sec}&date=${nextDay}"`}>${icon("chev")}</a></div>
      <div class="grow"></div><div class="att-summary" id="sum"></div></div>
    ${d.holiday ? `<div class="notice-bar mt">${icon("calendar")} ${e(fday(on_))} is a holiday: <b>${e(d.holiday)}</b>. You can still mark if school was open.</div>` : d.weekend ? `<div class="notice-bar mt">${icon("calendar")} ${e(fday(on_))} isn't a school day.</div>` : ""}
    ${!d.can_edit ? `<div class="notice-bar red mt">${icon("shield")} Attendance older than 7 days can only be corrected by the principal.</div>` : ""}
    ${d.saved ? `<div class="notice-bar green mt">${icon("check")} Already saved for ${e(fday(on_))}. Changes will update the record.</div>` : ""}
    <div class="row mt wrap" style="gap:8px"><button class="btn sm" id="allP">${icon("check")} Everyone present</button><small class="muted">Shortcuts: click a name, then press <kbd>P</kbd> <kbd>A</kbd> <kbd>L</kbd> <kbd>E</kbd>, arrows to move.</small></div></div>
    ${d.students.length ? `<div class="att-list mt" id="list">${d.students.map((s) => `
      <div class="att-item" data-id="${s.id}" tabindex="0"><span class="roll">${s.roll_no || ""}</span>${avatar(s.name, s.photo)}
        <div class="grow"><b>${e(s.name)}</b><small>${s.on_leave ? `<span style="color:var(--blue)">On approved leave</span>` : s.recent_absences >= 2 ? `<span style="color:var(--red)">${s.recent_absences} absences in 2 weeks</span>` : e(s.admission_no)}</small></div>
        <div class="pick">${["P", "A", "L", "E"].map((k) => `<button type="button" data-k="${k}" title="${LABEL[k]}">${k}</button>`).join("")}</div></div>`).join("")}</div>` : `<div class="card mt">${empty("No students in this class")}</div>`}
    ${d.students.length && d.can_edit ? `<div class="sticky-bar"><div class="grow"><b id="bar-txt"></b><br><small>${e(d.section.label)} · ${e(fday(on_))}</small></div><button class="btn gold lg" id="save">${icon("check")} ${d.saved ? "Update attendance" : "Save attendance"}</button></div>` : ""}`;
  const paint = () => {
    $$(".att-item", box).forEach((it) => { const st = marks[it.dataset.id].status; it.className = `att-item ${st}`; $$(".pick button", it).forEach((b) => b.className = b.dataset.k === st ? `on ${st}` : ""); });
    const c = { P: 0, A: 0, L: 0, E: 0, H: 0 }; Object.values(marks).forEach((m) => c[m.status]++);
    $("#sum").innerHTML = `<span class="pill" style="color:var(--ok)">${c.P} present</span><span class="pill" style="color:var(--red)">${c.A} absent</span><span class="pill" style="color:var(--amber)">${c.L} late</span><span class="pill" style="color:var(--blue)">${c.E} leave</span>`;
    const t = $("#bar-txt"); if (t) t.textContent = `${c.P + c.L} of ${d.students.length} in school${c.A ? ` · ${c.A} absent` : ""}`;
  };
  paint();
  on(box, "click", ".pick button", (ev, b) => { if (!d.can_edit) return; marks[b.closest(".att-item").dataset.id].status = b.dataset.k; paint(); });
  on(box, "keydown", ".att-item", (ev, it) => {
    const k = ev.key.toUpperCase();
    if ("PALEH".includes(k) && k.length === 1 && d.can_edit) { marks[it.dataset.id].status = k; paint(); (it.nextElementSibling || it).focus(); ev.preventDefault(); }
    if (ev.key === "ArrowDown" || ev.key === "ArrowRight") { it.nextElementSibling?.focus(); ev.preventDefault(); }
    if (ev.key === "ArrowUp" || ev.key === "ArrowLeft") { it.previousElementSibling?.focus(); ev.preventDefault(); }
  });
  $("#allP").onclick = () => { d.students.forEach((s) => { if (!s.on_leave) marks[s.id].status = "P"; }); paint(); };
  $("#sec").onchange = (ev) => go(`#/attendance?section=${ev.target.value}&date=${on_}`);
  $("#date").onchange = (ev) => ev.target.value && go(`#/attendance?section=${sec}&date=${ev.target.value}`);
  $("#save")?.addEventListener("click", (ev) => busy(ev.currentTarget, async () => {
    const r = await api("/attendance/sheet", { method: "POST", body: { section_id: Number(sec), on: on_, marks: Object.entries(marks).map(([id, m]) => ({ student_id: Number(id), status: m.status, note: m.note })) } });
    const absent = Object.values(marks).filter((m) => m.status === "A").length;
    toast(`Saved — ${r.saved} students${absent ? `, ${absent} absent` : ""}.`);
    go(`#/attendance?section=${sec}&date=${on_}`);
  }));
  if (fresh) setTimeout(() => $(".att-item", box)?.focus(), 50);
}

async function overview(box, query) {
  const on_ = query.date || today();
  const d = await api(`/attendance/overview?on=${on_}`);
  box.innerHTML = `<div class="row wrap" style="gap:10px;margin-bottom:16px"><input type="date" class="input" id="date" value="${on_}" max="${today()}" style="width:auto"></div>
    <div class="grid g4">${kpi({ label: "Present", value: pctf(d.total.percent), sub: `${d.total.P + d.total.L + d.total.H} of ${d.total.marked} marked`, ic: "checksq" })}${kpi({ label: "Absent", value: d.total.A, ic: "alert", tone: "soft" })}${kpi({ label: "Late", value: d.total.L, ic: "clock", tone: "gold" })}${kpi({ label: "Classes not marked", value: d.unmarked.length, sub: `${d.sections.length - d.unmarked.length} of ${d.sections.length} done`, ic: "inbox" })}</div>
    <div class="grid g-main mt"><div class="card flush"><div class="card-head"><h3>By class</h3></div>${table([
      { label: "Class", render: (r) => `<b>${e(r.section)}</b><br><small>${e(r.class_teacher || "No class teacher")}</small>` },
      { label: "Marked", render: (r) => r.marked ? `${r.marked}/${r.students}` : badge("Not marked", "amber") },
      { label: "Present", num: true, render: (r) => r.marked ? `<b>${pctf(r.percent)}</b>` : "—" }, { key: "absent", label: "Absent", num: true }, { key: "late", label: "Late", num: true }],
      d.sections.filter((s) => s.students), { click: (r) => `#/attendance?section=${r.section_id}&date=${on_}` })}</div>
    <div class="card"><div class="card-head"><div><h3>Absent ${on_ === today() ? "today" : fday(on_)}</h3><p>Call parents for unexplained absences.</p></div></div>
      ${d.absentees.length ? `<div class="list">${d.absentees.map((a) => `<div class="li"><a class="who grow" href="#/students/${a.id}">${avatar(a.name)}<div><b>${e(a.name)}</b><small>${e(a.section)}</small></div></a>${a.phone ? `<a class="btn sm" href="tel:${e(a.phone)}">${icon("phone")}</a><a class="btn sm" target="_blank" rel="noopener" href="https://wa.me/92${e(a.phone.replace(/\D/g, "").replace(/^0/, ""))}?text=${encodeURIComponent(`Assalam o Alaikum. ${a.name} is absent from school today (${fdate(on_)}). Please let the school know the reason. — ${state.me.school.name}`)}">WhatsApp</a>` : ""}</div>`).join("")}</div>` : empty("No absences", "", "", "heart")}</div></div>`;
  bindRowLinks(box);
  $("#date").onchange = (ev) => go(`#/attendance?tab=overview&date=${ev.target.value}`);
}

async function staffSheet(box, query) {
  const on_ = query.date || today();
  const rows = await api(`/staff-attendance?on=${on_}`);
  const marks = Object.fromEntries(rows.map((r) => [r.staff_id, { status: r.status || "P", check_in: r.check_in, check_out: r.check_out }]));
  box.innerHTML = `<div class="row wrap" style="gap:10px;margin-bottom:16px"><input type="date" class="input" id="date" value="${on_}" max="${today()}" style="width:auto">${rows.some((r) => r.saved) ? `<span class="badge green">Saved</span>` : `<span class="badge amber">Not saved yet</span>`}</div>
    <div class="card flush">${table([{ label: "Staff member", render: (r) => `<div class="who">${avatar(r.name, null, "g")}<div><b>${e(r.name)}</b><small>${e(r.designation)}${r.on_leave ? " · on leave" : ""}</small></div></div>` },
      { label: "Status", render: (r) => `<div class="pick" data-id="${r.staff_id}">${["P", "A", "L", "E"].map((k) => `<button type="button" data-k="${k}" title="${LABEL[k]}">${k}</button>`).join("")}</div>` },
      { label: "In", render: (r) => `<input class="input sm" type="time" data-in="${r.staff_id}" value="${e(r.check_in)}" style="width:110px">` },
      { label: "Out", render: (r) => `<input class="input sm" type="time" data-out="${r.staff_id}" value="${e(r.check_out)}" style="width:110px">` }], rows)}</div>
    <div class="sticky-bar"><div class="grow"><b>${rows.length} staff</b><br><small>${fday(on_)}</small></div><button class="btn gold lg" id="save">${icon("check")} Save staff attendance</button></div>`;
  const paint = () => $$(".pick", box).forEach((p) => $$("button", p).forEach((b) => (b.className = b.dataset.k === marks[p.dataset.id].status ? `on ${b.dataset.k}` : "")));
  paint();
  on(box, "click", ".pick button", (ev, b) => { marks[b.closest(".pick").dataset.id].status = b.dataset.k; paint(); });
  $("#date").onchange = (ev) => go(`#/attendance?tab=staff&date=${ev.target.value}`);
  $("#save").onclick = (ev) => busy(ev.currentTarget, async () => {
    const body = { on: on_, marks: rows.map((r) => ({ staff_id: r.staff_id, status: marks[r.staff_id].status, check_in: $(`[data-in="${r.staff_id}"]`).value, check_out: $(`[data-out="${r.staff_id}"]`).value })) };
    const r = await api("/staff-attendance", { method: "POST", body }); toast(`Saved ${r.saved} staff.`); go(`#/attendance?tab=staff&date=${on_}`);
  });
}

async function register(box, query) {
  const sec = defaultSection(query);
  const month = query.month || today().slice(0, 7);
  if (!sec) { box.innerHTML = empty("No classes"); return; }
  const d = await api(`/attendance/monthly?month=${month}&section_id=${sec}`);
  const [y, mo] = month.split("-").map(Number);
  box.innerHTML = `<div class="row wrap" style="gap:10px;margin-bottom:16px"><select class="input" id="sec" style="width:auto">${sectionOptions(sec)}</select><input type="month" class="input" id="mon" value="${month}" style="width:auto"><button class="btn" onclick="window.print()">${icon("printer")} Print</button></div>
    <div class="card flush"><div class="card-head"><h3>${e(d.section)} · ${MONTHS[mo - 1]} ${y}</h3><small>${d.days.length} school days</small></div>
    ${d.students.length ? `<div class="table-wrap"><table class="t" style="font-size:12px"><thead><tr><th>#</th><th>Student</th>${d.days.map((x) => `<th style="padding:8px 4px;text-align:center">${Number(x.slice(8))}</th>`).join("")}<th class="num">%</th></tr></thead><tbody>
      ${d.students.map((s) => `<tr><td>${s.roll_no || ""}</td><td style="white-space:nowrap"><a href="#/students/${s.id}">${e(s.name)}</a></td>${d.days.map((x) => { const v = s.marks[x]; return `<td style="padding:6px 2px;text-align:center;font-weight:700;color:${v === "A" ? "var(--red)" : v === "L" ? "var(--amber)" : v === "E" ? "var(--blue)" : "var(--ok)"}">${v || "·"}</td>`; }).join("")}<td class="num"><b style="color:${(s.percent ?? 100) < state.me.school.attendance_alert ? "var(--red)" : "inherit"}">${pctf(s.percent)}</b></td></tr>`).join("")}
    </tbody></table></div>` : empty("No students")}</div>`;
  $("#sec").onchange = (ev) => go(`#/attendance?tab=register&section=${ev.target.value}&month=${month}`);
  $("#mon").onchange = (ev) => ev.target.value && go(`#/attendance?tab=register&section=${sec}&month=${ev.target.value}`);
}

// ───────── leave ─────────
route("/leave", async ({ el }) => {
  const rows = await api("/leave");
  const canReview = (r) => r.status === "pending" && (isRole("principal") || (isRole("teacher") && r.kind === "student"));
  const self = isRole("student") ? "Apply for leave" : isRole("teacher", "accountant") ? "Request my leave" : null;
  const pending = rows.filter((r) => r.status === "pending");
  el.innerHTML = `<div class="page-head"><div><span class="eyebrow">Daily</span><h1>${isRole("student") ? "Leave" : "Leave requests"}</h1><p>${isRole("student") ? "Tell the school in advance — approved days are marked as leave, not absence." : `${pending.length} waiting for a decision.`}</p></div>
    <div class="actions">${self ? `<button class="btn primary" id="new">${icon("plus")} ${self}</button>` : ""}</div></div>
    <div class="card flush">${table([
      { label: "Who", render: (r) => `<div class="who">${avatar(r.who, null, r.kind === "staff" ? "g" : "")}<div><b>${e(r.who)}</b><small>${r.kind === "student" ? e(r.section || "Student") : "Staff"}</small></div></div>` },
      { label: "Dates", render: (r) => `${fdate(r.from, { year: false })}${r.to !== r.from ? " – " + fdate(r.to, { year: false }) : ""} <small class="muted">· ${r.days} day${r.days > 1 ? "s" : ""}</small>` },
      { label: "Reason", render: (r) => e(r.reason) }, { label: "Status", render: (r) => badge(r.status) },
      { label: "", render: (r) => canReview(r) ? `<div class="row" style="gap:6px;justify-content:flex-end"><button class="btn sm primary" data-ok="${r.id}">${icon("check")} Approve</button><button class="btn sm" data-no="${r.id}">Decline</button></div>` : "" }],
      rows, { emptyText: "No leave requests." })}</div>`;
  const review = (id, approve, b) => busy(b, async () => { await api(`/leave/${id}/review`, { method: "POST", body: { approve } }); toast(approve ? "Approved." : "Declined."); go("#/leave"); import("../app.js").then((m) => m.refreshCounts()); });
  on(el, "click", "[data-ok]", (ev, b) => review(b.dataset.ok, true, b));
  on(el, "click", "[data-no]", (ev, b) => review(b.dataset.no, false, b));
  $("#new")?.addEventListener("click", () => formModal({ title: self, columns: 2,
    fields: [{ name: "from_date", label: "From", type: "date", required: true, value: today() }, { name: "to_date", label: "To", type: "date", required: true, value: today() }, { name: "reason", label: "Reason", type: "textarea", required: true, full: true, placeholder: "e.g. Family wedding, doctor's appointment" }],
    ok: "Send request", submit: async (v) => { await api("/leave", { method: "POST", body: v }); toast("Request sent."); go("#/leave"); } }));
});

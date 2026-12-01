// Student & family portal — designed around what a family actually checks.
import { $, api, areaChart, badge, e, empty, fday, fdate, icon, kpi, money, pctf, ring, route, state, table, today, isRole, avatar } from "../core.js";
import { eventsList } from "./home.js";

export async function studentHome() {
  const [d, periods, notices] = await Promise.all([api("/dashboard"), api("/timetable/today"), api("/announcements?limit=3")]);
  const s = state.me.student || {};
  const latest = d.results[d.results.length - 1];
  return `
  <div class="card hero greeting"><div class="pattern"></div><div class="row between wrap" style="gap:18px">
    <div class="row" style="gap:16px">${avatar(s.name, s.photo, "xl")}<div><span class="eyebrow" style="color:var(--gold-300)">${new Date().toLocaleDateString("en-GB", { weekday: "long", day: "numeric", month: "long" })}</span><h1>Assalam o Alaikum, ${e((s.name || "").split(" ")[0])}</h1><p class="muted mt-s">${e(s.section?.label || "")} · ${e(s.admission_no || "")}</p></div></div>
    <button class="btn gold" onclick="document.getElementById('search-btn').click()">${icon("sparkle")} Ask a question</button></div></div>
  ${d.fees.overdue ? `<a class="notice-bar red mt" href="#/my-fees">${icon("wallet")}<div class="grow"><b>${money(d.fees.due)}</b> fee is overdue. Please clear it at the earliest.</div>${icon("chev")}</a>` : ""}
  <div class="grid g4 mt">
    <div class="card lift row" style="gap:14px">${ring(d.attendance.percent, { size: 76 })}<div><small class="muted" style="font-weight:600">Attendance</small><div style="font-weight:750">${d.attendance.absent} absences</div><small class="muted">${d.attendance.days} school days</small></div></div>
    ${kpi({ label: "Latest result", value: latest ? pctf(latest.percent) : "—", sub: latest ? e(latest.name) : "Not published yet", ic: "award", tone: "gold" })}
    ${kpi({ label: "Homework due", value: d.homework.length, sub: d.homework[0] ? `next: ${e(d.homework[0].subject)} · ${fday(d.homework[0].due_on)}` : "All done", ic: "book" })}
    ${kpi({ label: "Fees due", value: money(d.fees.due), sub: d.fees.next_due ? `by ${fdate(d.fees.next_due)}` : "All paid — thank you!", ic: "wallet", tone: "soft" })}
  </div>
  <div class="grid g-main mt"><div class="stack">
    <div class="card"><div class="card-head"><h3>Today's classes</h3><a class="btn sm ghost" href="#/timetable">Week</a></div>${periods.length ? `<div class="list">${periods.map((p) => `<div class="li"><div class="date-tile" style="width:64px"><b style="font-size:13px">${p.start}</b><small>${p.end}</small></div><div class="grow"><b>${e(p.subject)}</b><small>${e(p.teacher || "")}</small></div></div>`).join("")}</div>` : empty("No classes today", "Enjoy your day!", "", "clock")}</div>
    <div class="card"><div class="card-head"><h3>Homework</h3><a class="btn sm ghost" href="#/homework">All</a></div>${d.homework.length ? `<div class="list">${d.homework.map((h) => `<div class="li"><div class="kpi-icon soft" style="width:38px;height:38px;border-radius:11px">${icon("book")}</div><div class="grow"><b>${e(h.title)}</b><small>${e(h.subject)} · due ${fday(h.due_on)}</small></div>${h.due_on === today() ? badge("today", "amber") : ""}</div>`).join("")}</div>` : empty("No homework pending", "", "", "check")}</div></div>
  <div class="stack"><div class="card"><div class="card-head"><h3>Notices</h3><a class="btn sm ghost" href="#/notices">All</a></div>${notices.length ? `<div class="list">${notices.map((n) => `<a class="li" href="#/notices"><div class="grow"><b>${e(n.title)}</b><small>${fdate(n.created_at.slice(0, 10))}</small></div>${!n.read ? badge("new", "green") : ""}</a>`).join("")}</div>` : empty("No notices")}</div>
    <div class="card"><div class="card-head"><h3>Coming up</h3></div>${eventsList(d.events)}</div></div></div>`;
}

export async function studentHomework(el) {
  const [cur, past] = await Promise.all([api("/homework?scope=current"), api("/homework?scope=past&limit=30")]);
  const card = (h) => `<div class="card" style="padding:16px"><div class="row between"><div>${badge(h.subject, "grey")}<h3 class="mt-s">${e(h.title)}</h3></div>${h.my_status ? badge(h.my_status) : h.due_on < today() ? "" : h.due_on === today() ? badge("due today", "amber") : ""}</div>
    ${h.details ? `<p class="muted mt-s">${e(h.details)}</p>` : ""}<small class="muted" style="display:block;margin-top:8px">${e(h.teacher || "")} · set ${fday(h.assigned_on)} · due <b>${fday(h.due_on)}</b></small></div>`;
  el.innerHTML = `<div class="page-head"><div><span class="eyebrow">Learning</span><h1>Homework</h1></div></div>
    <h3 style="margin-bottom:10px">Current</h3>${cur.length ? `<div class="grid g2">${cur.map(card).join("")}</div>` : `<div class="card">${empty("Nothing due", "Enjoy the break!", "", "check")}</div>`}
    <h3 class="mt" style="margin-bottom:10px">Recent</h3>${past.length ? `<div class="grid g2">${past.map(card).join("")}</div>` : `<div class="card">${empty("No past homework")}</div>`}`;
}

route("/results", async ({ el }) => {
  const sid = state.me.user.student_id;
  const p = await api(`/students/${sid}/progress`);
  el.innerHTML = `<div class="page-head"><div><span class="eyebrow">Learning</span><h1>Results</h1><p>Published report cards and how each subject is moving.</p></div></div>
    ${p.exams.length ? `<div class="grid g-main"><div class="stack"><div class="card"><div class="card-head"><h3>Overall</h3></div>${areaChart(p.exams.map((x) => ({ label: x.name, value: x.percent })), { max: 100, fmt: (v) => v + "%" })}</div>
      <div class="card flush"><div class="card-head"><h3>Subjects</h3><small>your % / class average</small></div>${table([{ key: "subject", label: "Subject" }, ...p.exams.map((x, i) => ({ label: x.name, num: true, render: (r) => { const v = r.points[i]?.percent; return v === null || v === undefined ? "—" : `<b>${pctf(v)}</b> <small class="muted">/ ${pctf(r.class[i]?.percent)}</small>`; } }))], p.subjects)}</div></div>
      <div class="stack"><div class="card"><h3>Report cards</h3><div class="list mt-s">${p.exams.map((x) => `<a class="li" href="#/print/report/${x.id}/${sid}" target="_blank"><div class="grow"><b>${e(x.name)}</b><small>${pctf(x.percent)}${x.rank ? ` · position ${x.rank} of ${x.of}` : ""}</small></div>${icon("printer")}</a>`).join("")}</div></div>
      <div class="card"><h3>Highlights</h3>${p.insights.length ? `<div class="stack mt" style="gap:8px">${p.insights.map((i) => `<div class="notice-bar ${i.tone === "good" ? "green" : "red"}">${icon(i.tone === "good" ? "trend" : "alert")}<span>${e(i.text)}</span></div>`).join("")}</div>` : `<p class="muted mt-s">Steady progress — keep it up!</p>`}</div></div></div>`
      : `<div class="card">${empty("No results yet", "Results appear here once the school publishes them.", "", "award")}</div>`}`;
}, { roles: ["student"] });

route("/my-attendance", async ({ el, query }) => {
  el.innerHTML = `<div class="page-head"><div><span class="eyebrow">Learning</span><h1>Attendance</h1><p>Approved leave never counts as an absence.</p></div><a class="btn" href="#/leave">${icon("door")} Apply for leave</a></div><div id="t"></div>`;
  const sid = state.me.user.student_id;
  const T = $("#t");
  const month = query.month;
  const d = await api(`/attendance/student/${sid}?month=${month || today().slice(0, 7)}`);
  const m = month || today().slice(0, 7);
  const [y, mo] = m.split("-").map(Number);
  const pad = (new Date(y, mo - 1, 1).getDay() + 6) % 7, days = new Date(y, mo, 0).getDate();
  const prev = `${mo === 1 ? y - 1 : y}-${String(mo === 1 ? 12 : mo - 1).padStart(2, "0")}`, next = `${mo === 12 ? y + 1 : y}-${String(mo === 12 ? 1 : mo + 1).padStart(2, "0")}`;
  T.innerHTML = `<div class="grid g-main"><div class="card"><div class="card-head"><a class="btn sm" href="#/my-attendance?month=${prev}">${icon("chevl")}</a><h3>${new Date(y, mo - 1).toLocaleString("en", { month: "long", year: "numeric" })}</h3><a class="btn sm" href="#/my-attendance?month=${next}">${icon("chev")}</a></div>
    <div class="cal">${["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"].map((x) => `<div class="hd">${x}</div>`).join("")}${Array(pad).fill('<div class="d out"></div>').join("")}${Array.from({ length: days }, (_, i) => { const k = `${m}-${String(i + 1).padStart(2, "0")}`; const a = d.days[k]; return `<div class="d ${a ? a.status : d.holidays.includes(k) ? "hol" : ""}">${i + 1}</div>`; }).join("")}</div>
    <div class="row wrap mt" style="gap:8px">${badge("Present", "green")}${badge("Absent", "red")}${badge("Late", "amber")}${badge("Leave", "blue")}${badge("Holiday", "")}</div></div>
    <div class="card"><h3>This year</h3><div class="row mt" style="gap:18px">${ring(d.year.percent)}<div class="grow list"><div class="row between"><small>Present</small><b>${d.year.P}</b></div><div class="row between"><small>Absent</small><b>${d.year.A}</b></div><div class="row between"><small>Late</small><b>${d.year.L}</b></div><div class="row between"><small>Leave</small><b>${d.year.E}</b></div></div></div>
    ${(d.year.percent ?? 100) < state.me.school.attendance_alert ? `<div class="notice-bar red mt">${icon("alert")} Below the school's ${state.me.school.attendance_alert}% target.</div>` : ""}</div></div>`;
}, { roles: ["student"] });

route("/my-fees", async ({ el }) => {
  const sid = state.me.user.student_id;
  const a = await api(`/fees/student/${sid}`);
  const open = a.invoices.filter((i) => i.balance > 0);
  el.innerHTML = `<div class="page-head"><div><span class="eyebrow">Family</span><h1>Fees</h1><p>Vouchers, payments and receipts.</p></div></div>
    <div class="grid g3">${kpi({ label: "Total due", value: money(a.balance), sub: a.overdue ? `<span class="trend-down">${money(a.overdue)} overdue</span>` : "Nothing overdue", ic: "wallet", tone: "gold" })}${kpi({ label: "Open vouchers", value: open.length, ic: "receipt" })}${kpi({ label: "Receipts", value: a.receipts.filter((r) => !r.voided).length, ic: "check", tone: "soft" })}</div>
    ${open.length ? `<div class="notice-bar mt">${icon("printer")}<div class="grow">Print a voucher and pay at the bank, or pay at the school office. Use the voucher number as reference for online transfers.</div></div>` : ""}
    <div class="card flush mt"><div class="card-head"><h3>Vouchers</h3></div>${table([{ label: "Voucher", render: (i) => `<b>${e(i.title)}</b><br><small class="muted">${e(i.number)} · due ${fdate(i.due_date)}</small>` }, { label: "Amount", num: true, render: (i) => money(i.total) }, { label: "Paid", num: true, render: (i) => money(i.paid) },
      { label: "Status", render: (i) => badge(i.status) }, { label: "", render: (i) => i.balance ? `<a class="btn sm" href="#/print/challan?ids=${i.id}" target="_blank">${icon("printer")} Voucher</a>` : "" }], a.invoices, { emptyText: "No vouchers yet." })}</div>
    <div class="card flush mt"><div class="card-head"><h3>Receipts</h3></div>${table([{ label: "Receipt", render: (r) => `<b>${e(r.receipt_no)}</b><br><small class="muted">${fdate(r.on)} · ${e(r.method)}</small>` }, { label: "Amount", num: true, render: (r) => r.voided ? `<s>${money(r.amount)}</s>` : `<b>${money(r.amount)}</b>` }, { label: "", render: (r) => `<a class="btn sm" href="#/print/receipt/${encodeURIComponent(r.receipt_no)}" target="_blank">${icon("printer")}</a>` }], a.receipts, { emptyText: "No payments yet." })}</div>`;
}, { roles: ["student"] });

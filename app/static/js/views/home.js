import { api, areaChart, avatar, bar, barChart, badge, e, empty, fdate, fday, icon, kpi, money, num, pctf, ring, role,
  route, state, table, bindRowLinks, today, parseDate } from "../core.js";

const greet = () => { const h = new Date().getHours(); return h < 12 ? "Good morning" : h < 17 ? "Good afternoon" : "Good evening"; };
const longDate = () => new Date().toLocaleDateString("en-GB", { weekday: "long", day: "numeric", month: "long", year: "numeric" });

export function eventsList(events) {
  if (!events?.length) return empty("Nothing on the calendar", "Upcoming holidays, exams and events will show here.", "", "calendar");
  return `<div class="list">${events.map((ev) => { const d = parseDate(ev.start); return `<div class="li"><div class="date-tile"><b>${d.getDate()}</b><small>${d.toLocaleString("en", { month: "short" })}</small></div><div class="grow"><b>${e(ev.title)}</b><small>${fday(ev.start)}${ev.end !== ev.start ? " – " + fday(ev.end) : ""}</small></div>${badge(ev.kind, ev.kind === "holiday" ? "green" : ev.kind === "exam" ? "amber" : "blue")}</div>`; }).join("")}</div>`;
}

export function alertCards(list, { compact = false } = {}) {
  if (!list?.length) return empty("No one needs attention right now", "Attendance, results, homework and fees all look steady.", "", "heart");
  return `<div class="stack" style="gap:10px">${list.map((a) => `<a class="alert-card ${a.severity}" href="#/students/${a.student_id}" style="display:block;color:inherit">
    <div class="row between"><div class="who">${avatar(a.name)}<div><b>${e(a.name)}</b><small>${e(a.section || "")}</small></div></div>${badge(a.severity === "high" ? "High priority" : a.severity === "medium" ? "Watch" : "Low", a.severity)}</div>
    ${(compact ? a.signals.slice(0, 2) : a.signals).map((s) => `<div class="signal">${icon("alert")}<div><b>${e(s.title)}</b> <span>— ${e(s.evidence)}</span></div></div>`).join("")}</a>`).join("")}</div>`;
}

async function principalHome() {
  const d = await api("/dashboard");
  const a = d.attendance, f = d.fees;
  const name = state.me.user.name.split(" ").find((w) => !/^(dr|mr|mrs|ms|prof|miss|qari|hafiz)\.?$/i.test(w)) || state.me.user.name;
  const todo = [];
  if (a.sections_total && a.sections_done < a.sections_total) todo.push(`<a class="notice-bar" href="#/attendance">${icon("checksq")}<div class="grow"><b>${a.sections_total - a.sections_done} classes</b> haven't marked attendance yet today.</div>${icon("chev")}</a>`);
  if (!f.generated) todo.push(`<a class="notice-bar" href="#/fees/vouchers">${icon("receipt")}<div class="grow">This month's fee vouchers haven't been generated.</div><span class="btn sm gold">Generate</span></a>`);
  if (d.pending_leave) todo.push(`<a class="notice-bar" href="#/leave">${icon("door")}<div class="grow"><b>${d.pending_leave}</b> leave request${d.pending_leave > 1 ? "s" : ""} waiting for a decision.</div>${icon("chev")}</a>`);
  if (d.follow_ups) todo.push(`<a class="notice-bar" href="#/admissions">${icon("userplus")}<div class="grow"><b>${d.follow_ups}</b> admission follow-up${d.follow_ups > 1 ? "s" : ""} due.</div>${icon("chev")}</a>`);
  for (const ex of d.exams || []) if (ex.progress.percent >= 95) todo.push(`<a class="notice-bar green" href="#/exams/${ex.id}">${icon("award")}<div class="grow"><b>${e(ex.name)}</b> marks are ${ex.progress.percent}% entered — ready to review and publish.</div>${icon("chev")}</a>`);
  return `
  <div class="card hero greeting"><div class="pattern"></div>
    <div class="row between wrap" style="gap:20px">
      <div><span class="eyebrow" style="color:var(--gold-300)">${longDate()}</span><h1>${greet()}, ${e(name)}</h1><p class="muted mt-s">${num(d.students)} students · ${a.percent === null ? "attendance not marked yet" : pctf(a.percent) + " present today"} · ${money(f.today)} collected today</p></div>
      <div class="row"><a class="btn gold" href="#/fees/collect">${icon("wallet")} Receive fee</a><a class="btn" href="#/students/new">${icon("userplus")} Admit student</a></div>
    </div></div>
  ${todo.length ? `<div class="stack mt" style="gap:10px">${todo.join("")}</div>` : `<div class="notice-bar green mt">${icon("check")} All caught up for today. Alhamdulillah.</div>`}
  <div class="grid g4 mt">
    ${kpi({ label: "Present today", value: a.percent === null ? "—" : pctf(a.percent), sub: `${a.absent} absent · ${a.sections_done}/${a.sections_total} classes marked`, ic: "checksq" })}
    ${kpi({ label: "Collected this month", value: money(f.collected), sub: f.billed ? `${f.recovery ?? 0}% of ${money(f.billed)} billed` : "No vouchers yet", ic: "wallet", tone: "gold" })}
    ${kpi({ label: "Overdue fees", value: money(f.overdue), sub: `${f.defaulters} families · <a href="#/fees/defaulters">view</a>`, ic: "alert", tone: "soft" })}
    ${kpi({ label: "Staff present", value: d.staff.marked ? `${d.staff.present}/${d.staff.total}` : "—", sub: d.staff.marked ? `${d.staff.absent} absent · ${d.staff.leave} on leave` : "Not marked yet", ic: "briefcase" })}
  </div>
  <div class="grid g-main mt">
    <div class="stack">
      <div class="card"><div class="card-head"><div><h3>Needs attention</h3><p>Students showing patterns worth a conversation — with the evidence.</p></div><a class="btn sm" href="#/insights">All ${d.alerts.count} ${icon("chev")}</a></div>${alertCards(d.alerts.top, { compact: true })}</div>
      <div class="grid g2">
        <div class="card"><div class="card-head"><h3>Attendance · 30 days</h3></div>${areaChart(d.attendance_trend, { fmt: (v) => v + "%" })}</div>
        <div class="card"><div class="card-head"><h3>Fee collection</h3><small>6 months</small></div>${barChart(f.trend, { fmt: money, gold: true, height: 132 })}</div>
      </div>
    </div>
    <div class="stack">
      <div class="card"><div class="card-head"><h3>This month's fees</h3><a class="btn sm ghost" href="#/fees">Details</a></div>
        <div class="row" style="gap:18px">${ring(f.recovery)}<div class="grow"><div class="row between"><small>Billed</small><b class="mono">${money(f.billed)}</b></div><div class="row between mt-s"><small>Paid</small><b class="mono">${money(f.billed_paid)}</b></div><div class="row between mt-s"><small>Still due</small><b class="mono">${money(f.billed - f.billed_paid)}</b></div></div></div></div>
      ${(d.exams || []).length ? `<div class="card"><div class="card-head"><h3>Marks entry</h3></div>${d.exams.map((x) => `<a href="#/exams/${x.id}" class="li" style="display:block"><div class="row between"><b>${e(x.name)}</b><small>${x.progress.entered}/${x.progress.expected}</small></div><div class="mt-s">${bar(x.progress.percent, "gold")}</div></a>`).join("")}</div>` : ""}
      <div class="card"><div class="card-head"><h3>Coming up</h3><a class="btn sm ghost" href="#/notices?tab=calendar">Calendar</a></div>${eventsList(d.events)}</div>
    </div>
  </div>`;
}

async function accountantHome() {
  const d = await api("/dashboard");
  const f = d.fees;
  return `
  <div class="card hero greeting"><div class="pattern"></div><div class="row between wrap"><div><span class="eyebrow" style="color:var(--gold-300)">${longDate()}</span><h1>${greet()}, ${e(state.me.user.name.split(" ")[0])}</h1><p class="muted mt-s">${money(f.today)} received today</p></div>
    <div class="row"><a class="btn gold lg" href="#/fees/collect">${icon("wallet")} Receive fee</a><a class="btn" href="#/fees/daybook">${icon("receipt")} Today's day book</a></div></div></div>
  ${!f.generated ? `<a class="notice-bar mt" href="#/fees/vouchers">${icon("receipt")}<div class="grow">This month's vouchers haven't been generated yet.</div><span class="btn sm gold">Generate</span></a>` : ""}
  <div class="grid g4 mt">
    ${kpi({ label: "Collected this month", value: money(f.collected), ic: "wallet", tone: "gold" })}
    ${kpi({ label: "Recovery (this month's vouchers)", value: pctf(f.recovery), sub: `${money(f.billed_paid)} of ${money(f.billed)}`, ic: "trend" })}
    ${kpi({ label: "Overdue", value: money(f.overdue), sub: `${f.defaulters} families`, ic: "alert", tone: "soft" })}
    ${kpi({ label: "Active students", value: num(d.students), sub: `${d.new_this_month} new this month`, ic: "users" })}
  </div>
  <div class="grid g2 mt"><div class="card"><div class="card-head"><h3>Collection · 6 months</h3></div>${barChart(f.trend, { fmt: money, gold: true })}</div>
  <div class="card"><div class="card-head"><h3>Coming up</h3></div>${eventsList(d.events)}</div></div>`;
}

async function teacherHome() {
  const [d, periods] = await Promise.all([api("/dashboard"), api("/timetable/today")]);
  const now = new Date(); const hm = `${String(now.getHours()).padStart(2, "0")}:${String(now.getMinutes()).padStart(2, "0")}`;
  const current = periods.find((p) => p.start <= hm && hm < p.end);
  const next = periods.find((p) => p.start > hm);
  return `
  <div class="card hero greeting"><div class="pattern"></div><div class="row between wrap" style="gap:18px">
    <div><span class="eyebrow" style="color:var(--gold-300)">${longDate()}</span><h1>${greet()}, ${e(state.me.user.name.split(" ")[0])}</h1>
    <p class="muted mt-s">${current ? `Now: <b style="color:#fff">${e(current.subject)} · ${e(current.section)}</b> until ${current.end}` : next ? `Next: <b style="color:#fff">${e(next.subject)} · ${e(next.section)}</b> at ${next.start}` : periods.length ? "Your classes are done for today." : "No classes scheduled today."}</p></div>
    <div class="row">${d.homeroom.map((h) => `<a class="btn ${h.attendance_done ? "" : "gold"}" href="#/attendance?section=${h.id}">${icon(h.attendance_done ? "check" : "checksq")} ${h.attendance_done ? "Attendance done" : "Mark attendance"} · ${e(h.label)}</a>`).join("")}</div></div></div>
  <div class="grid g-main mt">
    <div class="stack">
      <div class="card"><div class="card-head"><h3>Today's periods</h3><a class="btn sm ghost" href="#/timetable">Full week</a></div>
        ${periods.length ? `<div class="list">${periods.map((p) => `<div class="li"><div class="date-tile" style="width:64px"><b style="font-size:13px">${p.start}</b><small>${p.end}</small></div><div class="grow"><b>${e(p.subject)}</b><small>${e(p.section)}${p.room ? " · Room " + e(p.room) : ""}</small></div>${current && current.id === p.id ? badge("Now", "green") : ""}</div>`).join("")}</div>` : empty("No periods today", "Enjoy the free time.", "", "clock")}</div>
      <div class="card"><div class="card-head"><div><h3>Students to keep an eye on</h3><p>Patterns from your classes, with the evidence.</p></div></div>${alertCards(d.alerts, { compact: true })}</div>
    </div>
    <div class="stack">
      <div class="card"><div class="card-head"><h3>Homework to check</h3><a class="btn sm ghost" href="#/homework">All</a></div>
        ${d.homework_to_check.length ? `<div class="list">${d.homework_to_check.map((h) => `<a class="li" href="#/homework/${h.id}"><div class="grow"><b>${e(h.title)}</b><small>${e(h.subject)} · ${e(h.section)} · due ${fday(h.due_on)}</small></div>${icon("chev")}</a>`).join("")}</div>` : empty("All checked", "Nothing waiting.", "", "check")}
        <a class="btn block mt" href="#/homework?new=1">${icon("plus")} Set homework</a></div>
      ${d.pending_leave ? `<a class="notice-bar" href="#/leave">${icon("door")}<div class="grow"><b>${d.pending_leave}</b> leave request${d.pending_leave > 1 ? "s" : ""} from your class.</div>${icon("chev")}</a>` : ""}
      <div class="card"><div class="card-head"><h3>Coming up</h3></div>${eventsList(d.events)}</div>
    </div></div>`;
}

route("/", (ctx) => {
  const r = role();
  if (r === "principal") return principalHome();
  if (r === "accountant") return accountantHome();
  if (r === "teacher") return teacherHome();
  return import("./portal.js").then((m) => m.studentHome(ctx));
});

route("/insights", async () => {
  const list = await api("/alerts");
  const counts = { high: 0, medium: 0, low: 0 };
  list.forEach((a) => counts[a.severity]++);
  const types = {};
  list.forEach((a) => a.signals.forEach((s) => (types[s.type] = (types[s.type] || 0) + 1)));
  const label = { attendance: "Low attendance", attendance_drop: "Attendance falling", streak: "Absence streak", late: "Frequent late", scores: "Scores falling", failing: "Failing subjects", homework: "Missing homework", fees: "Fee arrears" };
  return `<div class="page-head"><div><span class="eyebrow">Early intervention</span><h1>Insights</h1><p>Signals found across attendance, results, homework and fees. Each one shows its evidence so you can check it before acting.</p></div></div>
  <div class="grid g4">${kpi({ label: "High priority", value: counts.high, ic: "alert", tone: "gold" })}${kpi({ label: "Watch", value: counts.medium, ic: "clock" })}${kpi({ label: "Low", value: counts.low, ic: "heart", tone: "soft" })}
  <div class="card"><label class="muted" style="font-size:12.5px;font-weight:600">Signals</label><div class="row wrap mt-s" style="gap:6px">${Object.entries(types).map(([k, v]) => badge(`${label[k] || k} · ${v}`, "grey")).join("") || "—"}</div></div></div>
  <div class="card mt">${alertCards(list)}</div>`;
}, { roles: ["principal", "teacher"] });

route("/ask", async ({ query }) => {
  const q = query.q || "";
  const r = q ? await api(`/ask?q=${encodeURIComponent(q)}`) : { answer: "Ask a question about your school.", columns: [], rows: [] };
  const cols = r.columns.map(([key, label, kind]) => ({ key, label, num: kind === "money" || kind === "pct",
    render: (row) => kind === "money" ? money(row[key]) : kind === "pct" ? pctf(row[key]) : kind === "badge" ? badge(row[key]) : e(row[key] ?? "—") }));
  setTimeout(() => bindRowLinks(document.getElementById("view")));
  return `<div class="page-head"><div><span class="eyebrow">${icon("sparkle")} Ask</span><h1>${e(q || "Ask")}</h1></div><button class="btn" onclick="document.getElementById('search-btn').click()">${icon("search")} Ask another</button></div>
    <div class="card hero" style="padding:22px"><div class="pattern"></div><h2>${e(r.answer)}</h2></div>
    ${r.rows.length ? `<div class="card flush mt">${table(cols, r.rows, { click: (row) => row._href || "" })}</div>` : ""}`;
});

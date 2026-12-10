// Parent messages (WhatsApp / SMS), year-end promotion and exam date sheets.
import { $, $$, api, avatar, badge, busy, confirmBox, e, empty, fday, fdate, formModal, go, icon, isRole, kpi, modal, money,
  on, route, sectionOptions, state, table, toast, today, allSections, sectionLabel } from "../core.js";

// ───────── parent messages ─────────
const TEMPLATES = {
  absent: "Assalam o Alaikum. {name} ({class}) is absent from school today, {date}. Please inform the school about the reason. — {school}",
  fees: "Assalam o Alaikum. A gentle reminder that Rs {due} fee for {name} ({class}) is pending. Kindly clear it at your earliest. JazakAllah. — {school}",
  class: "Assalam o Alaikum. Dear parents of {name} ({class}), ",
};
const intlPhone = (p) => { const d = (p || "").replace(/\D/g, ""); return d.startsWith("92") ? d : d.startsWith("0") ? "92" + d.slice(1) : d.length === 10 ? "92" + d : d; };

route("/messages", async ({ el, query }) => {
  const can = { absent: isRole("principal", "teacher"), fees: isRole("principal", "accountant"), class: true };
  const kind = query.kind && can[query.kind] ? query.kind : can.absent ? "absent" : "fees";
  const sec = query.section || (isRole("teacher") ? state.me.sections[0]?.id : allSections()[0]?.id) || "";
  el.innerHTML = `<div class="page-head"><div><span class="eyebrow">Daily</span><h1>Parent messages</h1><p>Personalised WhatsApp or SMS for each family — one tap each, from your own phone or WhatsApp Web.</p></div></div>
    <div class="row wrap" style="gap:10px;margin-bottom:16px"><div class="seg">${[["absent", "Absent today"], ["fees", "Fee reminders"], ["class", "A whole class"]].filter(([k]) => can[k]).map(([k, l]) => `<button data-k="${k}" class="${k === kind ? "on" : ""}">${l}</button>`).join("")}</div>
      ${kind === "class" ? `<select class="input" id="sec" style="width:auto">${sectionOptions(sec)}</select>` : ""}</div>
    <div class="grid g-main"><div class="card flush" id="list">${'<div class="skeleton" style="height:240px;margin:20px"></div>'}</div>
    <div class="stack"><div class="card"><h3>Message</h3><textarea class="input mt-s" id="tpl" style="min-height:150px">${e((() => { try { return localStorage.getItem("alshams.tpl." + kind); } catch { return null; } })() || TEMPLATES[kind])}</textarea>
      <small class="muted">Placeholders: {name} {father} {class} {due} {date} {school}</small>
      <div class="row wrap mt" style="gap:8px"><button class="btn sm" id="reset">Reset text</button><button class="btn sm" id="copy">${icon("clipboard")} Copy all numbers</button><button class="btn sm" onclick="window.print()">${icon("printer")} Print list</button></div></div>
      <div class="notice-bar">${icon("shield")}<div>Messages go from <b>your</b> WhatsApp or SIM — nothing is sent automatically. Ticked rows are remembered on this device for today.</div></div></div></div>`;
  let rows = [];
  if (kind === "absent") {
    const d = await api(`/attendance/overview?on=${today()}`);
    rows = d.absentees.map((a) => ({ id: a.id, name: a.name, father: "", cls: a.section, phone: a.phone, due: "" }));
  } else if (kind === "fees") {
    const d = await api("/fees/defaulters");
    rows = d.items.map((a) => ({ id: a.id, name: a.name, father: a.father_name, cls: a.section, phone: a.phone, due: a.due.toLocaleString("en-PK") }));
  } else if (sec) {
    const d = await api(`/students?section_id=${sec}&limit=200&sort=class`);
    rows = d.items.map((a) => ({ id: a.id, name: a.name, father: a.father_name, cls: a.section, phone: a.phone, due: "" }));
  }
  const doneKey = `alshams.sent.${kind}.${today()}`;
  let done = new Set(); try { done = new Set(JSON.parse(localStorage.getItem(doneKey) || "[]")); } catch {}
  const msg = (r) => $("#tpl").value.replace(/\{name\}/g, r.name).replace(/\{father\}/g, r.father || "").replace(/\{class\}/g, r.cls || "").replace(/\{due\}/g, r.due || "").replace(/\{date\}/g, fdate(today())).replace(/\{school\}/g, state.me.school.name);
  const paint = () => {
    $("#list").innerHTML = rows.length ? `<div class="card-head"><h3>${rows.length} famil${rows.length === 1 ? "y" : "ies"}</h3><small>${done.size ? `${[...done].filter((x) => rows.some((r) => r.id === x)).length} sent` : ""}</small></div>` + table([
      { label: "Student", render: (r) => `<div class="who">${avatar(r.name)}<div><b>${e(r.name)}</b><small>${e(r.cls || "")}${r.due ? ` · Rs ${e(r.due)} due` : ""}</small></div></div>` },
      { label: "Phone", render: (r) => r.phone ? e(r.phone) : badge("no phone", "grey") },
      { label: "", render: (r) => r.phone ? `<div class="row" style="gap:6px;justify-content:flex-end">${done.has(r.id) ? badge("sent", "green") : ""}<a class="btn sm gold" data-send="${r.id}" target="_blank" rel="noopener" href="https://wa.me/${intlPhone(r.phone)}?text=${encodeURIComponent(msg(r))}">WhatsApp</a><a class="btn sm" data-send="${r.id}" href="sms:${e(r.phone)}?body=${encodeURIComponent(msg(r))}">SMS</a></div>` : "" }], rows)
      : empty(kind === "absent" ? "No absentees today" : kind === "fees" ? "No overdue fees" : "No students in this class", kind === "absent" ? "Either everyone is in, or attendance isn't marked yet." : "", "", "heart");
  };
  paint();
  on(el, "click", "[data-send]", (ev, a) => { done.add(Number(a.dataset.send)); try { localStorage.setItem(doneKey, JSON.stringify([...done])); } catch {} setTimeout(paint, 300); });
  $("#tpl").addEventListener("input", () => { try { localStorage.setItem("alshams.tpl." + kind, $("#tpl").value); } catch {} paint(); });
  $("#reset").onclick = () => { $("#tpl").value = TEMPLATES[kind]; try { localStorage.removeItem("alshams.tpl." + kind); } catch {} paint(); };
  $("#copy").onclick = async () => { const nums = rows.filter((r) => r.phone).map((r) => r.phone).join(", "); try { await navigator.clipboard.writeText(nums); toast(`${rows.filter((r) => r.phone).length} numbers copied.`); } catch { modal({ title: "Numbers", body: `<textarea class="input" style="min-height:160px">${e(nums)}</textarea>` }); } };
  on(el, "click", "[data-k]", (ev, b) => go(`#/messages?kind=${b.dataset.k}`));
  $("#sec")?.addEventListener("change", (ev) => go(`#/messages?kind=class&section=${ev.target.value}`));
}, { roles: ["principal", "accountant", "teacher"] });

// ───────── year-end promotion ─────────
route("/promotion", async ({ el, query }) => {
  const cur = state.me.years.find((y) => y.current);
  const later = state.me.years.filter((y) => cur && y.start > cur.start);
  el.innerHTML = `<div class="page-head"><div><span class="eyebrow"><a href="#/settings?tab=structure">Settings</a> · Year end</span><h1>Promote students</h1><p>Move every class up to the next academic year in one go. Each student's old year stays untouched in their history.</p></div></div><div id="box"></div>`;
  const box = $("#box");
  if (!later.length) { box.innerHTML = `<div class="card">${empty("Add next year first", `Create the next academic year (e.g. ${cur ? Number(cur.name.slice(0, 4)) + 1 + "-" + String(Number(cur.name.slice(0, 4)) + 2).slice(2) : "2027-28"}) in Settings → Campuses & years, then come back.`, `<a class="btn primary" href="#/settings?tab=structure">Go to Settings</a>`, "calendar")}</div>`; return; }
  const to = query.to || later[0].id;
  const d = await api(`/promotion/preview?to_year_id=${to}`);
  const secOpts = (sel) => allSections().map((s) => `<option value="${s.id}" ${s.id === sel ? "selected" : ""}>${e(s.label)}</option>`).join("") + `<option value="" ${sel === null ? "selected" : ""}>🎓 Graduate (leaves school)</option>`;
  const total = d.sections.reduce((a, s) => a + s.students.filter((x) => !x.done).length, 0);
  box.innerHTML = `<div class="card" style="margin-bottom:16px"><div class="row wrap" style="gap:12px"><b>${e(d.from)} → </b><select class="input" id="to" style="width:auto">${later.map((y) => `<option value="${y.id}" ${String(y.id) === String(to) ? "selected" : ""}>${e(y.name)}</option>`).join("")}</select>
      <span class="muted">${total} students to move · choose where each class goes, and mark anyone repeating or leaving.</span></div></div>
    ${d.sections.length ? `<div class="grid g2">${d.sections.map((s) => `<div class="card" data-sec="${s.section_id}"><div class="row between wrap" style="gap:8px"><h3>${e(s.section)}</h3><div class="row" style="gap:6px"><small class="muted">goes to</small><select class="input sm tgt" style="width:auto">${secOpts(s.target_section_id)}</select></div></div>
      <div class="list mt-s">${s.students.map((x) => `<div class="li" style="padding:7px 0"><span class="grow">${x.roll_no ? `<small class="muted">${x.roll_no}.</small> ` : ""}${e(x.name)}</span>${x.done ? badge("already moved", "green") : `<select class="input sm act" data-id="${x.id}" style="width:auto"><option value="promote">Promote</option><option value="repeat">Repeat class</option><option value="leave">Leaving</option></select>`}</div>`).join("")}</div></div>`).join("")}</div>
    <div class="sticky-bar"><label class="check grow" style="color:#fff"><input type="checkbox" id="cur" checked> Make ${e(d.to)} the current year afterwards</label><button class="btn gold lg" id="go">${icon("check")} Promote ${total} students</button></div>`
    : `<div class="card">${empty("No active students in the current year")}</div>`}`;
  $("#to")?.addEventListener("change", (ev) => go(`#/promotion?to=${ev.target.value}`));
  $("#go")?.addEventListener("click", async (ev) => {
    if (!(await confirmBox(`Students move into ${d.to}. Graduating and leaving students are marked as left. You can still edit any student afterwards.`, { title: "Run the promotion?", ok: "Promote" }))) return;
    busy(ev.target, async () => {
      const sections = $$("[data-sec]", box).map((c) => ({ section_id: Number(c.dataset.sec), target_section_id: $(".tgt", c).value ? Number($(".tgt", c).value) : null,
        repeat_ids: $$(".act", c).filter((x) => x.value === "repeat").map((x) => Number(x.dataset.id)), leave_ids: $$(".act", c).filter((x) => x.value === "leave").map((x) => Number(x.dataset.id)) }));
      const r = await api("/promotion/run", { method: "POST", body: { to_year_id: Number(to), make_current: $("#cur").checked, sections } });
      toast(`Done: ${r.promoted || 0} promoted, ${r.repeated || 0} repeating, ${r.graduated || 0} graduated, ${r.left || 0} left.`);
      setTimeout(() => { location.hash = "#/"; location.reload(); }, 900);
    });
  });
}, { roles: ["principal"] });

// ───────── date sheets ─────────
export function datesheetTable(c) {
  return table([{ label: "Date", render: (p) => p.on ? `<b>${fday(p.on)}</b>` : `<span class="muted">not set</span>` }, { key: "subject", label: "Subject" }, { label: "Total marks", num: true, render: (p) => p.max_marks }], c.papers);
}

route("/datesheet", async ({ el, query }) => {
  const list = await api("/datesheet");
  if (isRole("student")) {
    const upcoming = list.filter((x) => x.classes[0]?.papers.some((p) => p.on && p.on >= today()));
    const show = upcoming.length ? upcoming : list.slice(-1);
    el.innerHTML = `<div class="page-head"><div><span class="eyebrow">Learning</span><h1>Date sheet</h1><p>${e(state.me.student?.section?.label || "")} · your exam papers, day by day.</p></div></div>
      ${show.length ? show.map((x) => { const next = x.classes[0].papers.find((p) => p.on && p.on >= today()); return `<div class="card flush" style="margin-bottom:16px"><div class="card-head"><div><h3>${e(x.exam)}</h3><p>${next ? `Next paper: <b>${e(next.subject)}</b> on ${fday(next.on)}` : "Completed"}</p></div><a class="btn sm" href="#/print/datesheet/${x.exam_id}?class=${x.classes[0].class_id}" target="_blank">${icon("printer")}</a></div>${datesheetTable(x.classes[0])}</div>`; }).join("") : `<div class="card">${empty("No date sheet yet", "It appears here as soon as the school announces exam dates.", "", "calendar")}</div>`}`;
    return;
  }
  go("#/exams");
}, { roles: ["student", "principal", "teacher"] });

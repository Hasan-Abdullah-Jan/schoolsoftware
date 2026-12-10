import { $, $$, api, badge, bar, busy, confirmBox, e, empty, fdate, formModal, go, icon, isRole, kpi, modal, on, pctf, route,
  sectionOptions, state, table, toast, today, allSections, sectionLabel, subjectName, bindRowLinks } from "../core.js";

route("/exams", async ({ el }) => {
  if (isRole("student")) return go("#/results");
  const exams = await api("/exams");
  el.innerHTML = `<div class="page-head"><div><span class="eyebrow">Academics</span><h1>${isRole("teacher") ? "Marks & results" : "Exams & results"}</h1><p>${state.me.year?.name || ""} · enter marks, review results, publish report cards.</p></div>
    ${isRole("principal") ? `<div class="actions"><button class="btn primary" id="new">${icon("plus")} New exam</button></div>` : ""}</div>
    ${exams.length ? `<div class="grid g3">${exams.map((x) => `<a class="card lift" href="#/exams/${x.id}" style="color:inherit"><div class="row between"><div><h2>${e(x.name)}</h2><small>${x.start_date ? fdate(x.start_date) : "No date"} · ${e(x.kind)}</small></div>${x.published ? badge("Published", "green") : badge("Draft", "amber")}</div>
      <div class="mt"><div class="row between"><small>Marks entered</small><b>${x.progress.percent ?? 0}%</b></div><div class="mt-s">${bar(x.progress.percent, x.progress.percent >= 100 ? "" : "gold")}</div><small class="muted">${x.progress.entered.toLocaleString()} of ${x.progress.expected.toLocaleString()}</small></div></a>`).join("")}</div>`
      : `<div class="card">${empty("No exams yet", "Create the first term exam — subjects are filled in from each class automatically.", isRole("principal") ? `<button class="btn primary" onclick="document.getElementById('new').click()">${icon("plus")} New exam</button>` : "", "award")}</div>`}`;
  $("#new")?.addEventListener("click", () => formModal({ title: "New exam", fields: [{ name: "name", label: "Name", required: true, placeholder: "Final Term" }, { name: "kind", label: "Type", type: "select", options: [["test", "Class test"], ["term", "Term exam"], ["final", "Final / annual"]], value: "term" },
    { name: "start_date", label: "Starts on", type: "date" }, { name: "default_max", label: "Total marks per subject", type: "number", value: 100, min: 5, required: true }],
    submit: async (v) => { const r = await api("/exams", { method: "POST", body: v }); toast("Exam created."); go(`#/exams/${r.id}`); } }));
}, { roles: ["principal", "teacher", "accountant", "student"] });

route("/exams/:id", async ({ el, params, query }) => {
  const x = await api(`/exams/${params.id}`);
  const admin = isRole("principal");
  const tab = query.tab || (admin ? "overview" : "marks");
  const tabs = [...(admin ? [["overview", "Overview"]] : []), ["marks", "Enter marks"], ["results", "Results"], ["datesheet", "Date sheet"], ...(admin ? [["setup", "Subjects & totals"]] : [])];
  el.innerHTML = `<div class="page-head"><div><span class="eyebrow"><a href="#/exams">Exams</a> · ${e(x.year)}</span><h1>${e(x.name)}</h1><p>${x.published ? `Published ${fdate(x.published_at.slice(0, 10))} — students and families can see results.` : `Draft · ${x.progress.percent ?? 0}% of marks entered.`}</p></div>
    <div class="actions">${admin ? (x.published ? `<button class="btn" id="unpub">Unpublish to edit</button>` : `<button class="btn gold" id="pub">${icon("megaphone")} Publish results</button>`) : ""}${admin && !x.progress.entered ? `<button class="btn danger" id="del">${icon("trash")}</button>` : ""}</div></div>
    <div class="tabs">${tabs.map(([k, l]) => `<a href="#/exams/${x.id}?tab=${k}" class="${k === tab ? "on" : ""}">${l}</a>`).join("")}</div><div id="ex"></div>`;
  const box = $("#ex");
  $("#pub")?.addEventListener("click", async () => {
    const msg = x.progress.percent < 100 ? `Only ${x.progress.percent}% of marks are entered. Students with missing marks won't get a position.` : "Report cards become visible to every student and family, and a notice is posted.";
    if (await confirmBox(msg, { title: `Publish ${x.name}?`, ok: "Publish" })) { await api(`/exams/${x.id}/publish`, { method: "POST", body: { published: true } }); toast("Results published."); go(`#/exams/${x.id}`); }
  });
  $("#unpub")?.addEventListener("click", async () => { if (await confirmBox("Students won't see these results until you publish again.", { title: "Unpublish?", ok: "Unpublish" })) { await api(`/exams/${x.id}/publish`, { method: "POST", body: { published: false } }); go(`#/exams/${x.id}`); } });
  $("#del")?.addEventListener("click", async () => { if (await confirmBox("This exam has no marks yet.", { title: "Delete exam?", ok: "Delete", danger: true })) { await api(`/exams/${x.id}`, { method: "DELETE" }); go("#/exams"); } });
  if (tab === "overview") return overviewTab(box, x);
  if (tab === "marks") return marksTab(box, x, query);
  if (tab === "results") return resultsTab(box, x, query);
  if (tab === "setup") return setupTab(box, x);
  if (tab === "datesheet") return datesheetTab(box, x, query);
}, { roles: ["principal", "teacher"] });

async function overviewTab(box, x) {
  const rows = await api(`/exams/${x.id}/overview`);
  box.innerHTML = `<div class="card flush">${table([{ key: "section", label: "Class" }, { label: "Complete", render: (r) => `${r.complete}/${r.students}` },
    { label: "Average", num: true, render: (r) => `<b>${pctf(r.average)}</b>` }, { label: "Pass rate", num: true, render: (r) => r.pass_rate === null ? "—" : `<span style="color:${r.pass_rate < 80 ? "var(--red)" : "var(--ok)"}">${r.pass_rate}%</span>` },
    { label: "Topper", render: (r) => r.top[0] ? `${e(r.top[0].name)} <small class="muted">${pctf(r.top[0].percent)}</small>` : "—" },
    { label: "Weakest subject", render: (r) => r.weakest ? `${e(r.weakest.subject)} <small class="muted">${pctf(r.weakest.average)}</small>` : "—" }],
    rows, { click: (r) => `#/exams/${x.id}?tab=results&section=${r.section_id}`, emptyText: "No marks yet." })}</div>`;
  bindRowLinks(box);
}

function myPairs(x) {
  if (isRole("teacher")) return state.me.subjects.map((s) => ({ section_id: s.section_id, subject_id: s.subject_id, label: `${s.section} · ${s.subject}` }));
  const out = [];
  for (const c of state.structure.classes) for (const s of c.sections) for (const sub of x.subjects[c.id] || []) out.push({ section_id: s.id, subject_id: sub.subject_id, label: `${s.label} · ${sub.subject}` });
  return out;
}

async function marksTab(box, x, query) {
  const pairs = myPairs(x);
  if (!pairs.length) { box.innerHTML = `<div class="card">${empty("Nothing to enter", "You don't have subjects assigned for this exam.", "", "award")}</div>`; return; }
  const key = query.pair || `${pairs[0].section_id}:${pairs[0].subject_id}`;
  const [sec, sub] = key.split(":");
  const done = (p) => x.entered[`${p.section_id}:${p.subject_id}`] || 0;
  let d;
  try { d = await api(`/exams/${x.id}/marksheet?section_id=${sec}&subject_id=${sub}`); }
  catch (err) { box.innerHTML = `<div class="card">${empty("Not part of this exam", e(err.message), "", "alert")}</div>`; return; }
  box.innerHTML = `<div class="card"><div class="row wrap" style="gap:10px"><select class="input" id="pair" style="width:auto;min-width:260px">${pairs.map((p) => `<option value="${p.section_id}:${p.subject_id}" ${`${p.section_id}:${p.subject_id}` === key ? "selected" : ""}>${done(p) ? "✓ " : ""}${e(p.label)}</option>`).join("")}</select>
    <span class="badge grey">Out of ${d.max_marks}</span><a class="btn sm" href="#/print/award/${x.id}?section=${sec}&subject=${sub}" target="_blank">${icon("printer")} Award list</a>${!d.can_edit ? badge(d.published ? "Locked — published" : "View only", "amber") : ""}<div class="grow"></div><small class="muted">Type a mark and press <kbd>Enter</kbd> to move down. Tick “Absent” if the student missed the paper.</small></div></div>
    <div class="card flush mt"><table class="t"><thead><tr><th>#</th><th>Student</th><th>Marks</th><th>Absent</th><th class="num">%</th></tr></thead><tbody>
      ${d.students.map((s, i) => `<tr><td>${s.roll_no || ""}</td><td><b>${e(s.name)}</b><br><small class="muted">${e(s.admission_no)}</small></td>
        <td><input class="input marks-input" data-i="${i}" type="number" min="0" max="${d.max_marks}" inputmode="numeric" value="${s.obtained ?? ""}" ${s.absent || !d.can_edit ? "disabled" : ""}></td>
        <td><input type="checkbox" class="ab" data-i="${i}" ${s.absent ? "checked" : ""} ${!d.can_edit ? "disabled" : ""} style="width:18px;height:18px;accent-color:var(--red)"></td><td class="num pct" data-i="${i}"></td></tr>`).join("")}
    </tbody></table></div>
    ${d.can_edit ? `<div class="sticky-bar"><div class="grow"><b id="cnt"></b><br><small>${e(d.section)} · ${e(d.subject)}</small></div><button class="btn gold lg" id="save">${icon("check")} Save marks</button></div>` : ""}`;
  const inputs = $$(".marks-input", box), abs = $$(".ab", box);
  const paint = () => {
    let n = 0;
    inputs.forEach((inp, i) => {
      const v = inp.value === "" ? null : Number(inp.value); const bad = v !== null && (isNaN(v) || v < 0 || v > d.max_marks);
      inp.classList.toggle("invalid", bad);
      const cell = $(`.pct[data-i="${i}"]`, box);
      cell.innerHTML = abs[i].checked ? badge("absent", "red") : v === null || bad ? "" : `<span style="color:${(v * 100) / d.max_marks < state.me.school.pass_percent ? "var(--red)" : "inherit"}">${Math.round((v * 1000) / d.max_marks) / 10}%</span>`;
      if (abs[i].checked || v !== null) n++;
    });
    const c = $("#cnt"); if (c) c.textContent = `${n} of ${inputs.length} entered`;
  };
  paint();
  box.addEventListener("input", paint);
  abs.forEach((a, i) => a.addEventListener("change", () => { inputs[i].disabled = a.checked; if (a.checked) inputs[i].value = ""; paint(); }));
  inputs.forEach((inp, i) => inp.addEventListener("keydown", (ev) => { if (ev.key === "Enter" || ev.key === "ArrowDown") { ev.preventDefault(); inputs.slice(i + 1).find((x) => !x.disabled)?.focus(); } if (ev.key === "ArrowUp") { ev.preventDefault(); inputs.slice(0, i).reverse().find((x) => !x.disabled)?.focus(); } }));
  $("#pair").onchange = (ev) => go(`#/exams/${x.id}?tab=marks&pair=${ev.target.value}`);
  $("#save")?.addEventListener("click", (ev) => {
    if (inputs.some((i) => i.classList.contains("invalid"))) return toast(`Marks must be between 0 and ${d.max_marks}.`, "error");
    busy(ev.currentTarget, async () => {
      const marks = d.students.map((s, i) => ({ student_id: s.id, absent: abs[i].checked, obtained: inputs[i].value === "" ? null : Number(inputs[i].value) }));
      await api(`/exams/${x.id}/marksheet`, { method: "POST", body: { section_id: Number(sec), subject_id: Number(sub), marks } });
      toast("Marks saved.");
      const idx = pairs.findIndex((p) => `${p.section_id}:${p.subject_id}` === key);
      const next = pairs[idx + 1];
      go(`#/exams/${x.id}?tab=marks&pair=${next ? `${next.section_id}:${next.subject_id}` : key}`);
    });
  });
  setTimeout(() => inputs.find((i) => !i.disabled && i.value === "")?.focus(), 50);
}

async function resultsTab(box, x, query) {
  const sec = query.section || (isRole("teacher") ? (state.me.sections.find((s) => s.homeroom) || state.me.sections[0])?.id : allSections()[0]?.id);
  if (!sec) { box.innerHTML = empty("No classes"); return; }
  const r = await api(`/exams/${x.id}/results?section_id=${sec}`);
  const subs = r.subjects;
  box.innerHTML = `<div class="row wrap" style="gap:10px;margin-bottom:16px"><select class="input" id="sec" style="width:auto">${sectionOptions(sec)}</select><div class="grow"></div>
      <a class="btn" href="#/print/reports/${x.id}/${sec}" target="_blank">${icon("printer")} Print all report cards</a></div>
    <div class="grid g4">${kpi({ label: "Class average", value: pctf(r.summary.average), ic: "trend" })}${kpi({ label: "Passed", value: `${r.summary.passed}/${r.summary.complete}`, sub: `pass mark ${r.pass_percent}% in every subject`, ic: "check", tone: "gold" })}
      ${kpi({ label: "Topper", value: r.summary.top[0] ? e(r.summary.top[0].name.split(" ")[0]) : "—", sub: r.summary.top[0] ? pctf(r.summary.top[0].percent) : "", ic: "award", tone: "soft" })}${kpi({ label: "Results complete", value: `${r.summary.complete}/${r.summary.students}`, ic: "clipboard" })}</div>
    <div class="card flush mt"><div class="card-head"><h3>Subject analysis</h3></div>${table([{ key: "subject", label: "Subject" }, { label: "Average", num: true, render: (s) => `<b>${pctf(s.average)}</b>` }, { label: "Highest", num: true, render: (s) => pctf(s.highest) }, { label: "Lowest", num: true, render: (s) => pctf(s.lowest) }, { label: "Pass rate", num: true, render: (s) => s.pass_rate === null ? "—" : `<span style="color:${s.pass_rate < 80 ? "var(--red)" : "var(--ok)"}">${s.pass_rate}%</span>` }, { label: "", render: (s) => `<div style="width:120px">${bar(s.average, (s.average ?? 0) < 50 ? "red" : "")}</div>` }], subs)}</div>
    <div class="card flush mt"><div class="card-head"><h3>Students</h3><small>ranked</small></div>${table([
      { label: "Pos", render: (s) => s.rank ? `<b style="color:${s.rank <= 3 ? "var(--gold-700)" : "inherit"}">${s.rank}</b>` : "—" },
      { label: "Student", render: (s) => `<a href="#/students/${s.id}"><b>${e(s.name)}</b></a>` },
      ...subs.map((sb) => ({ label: sb.subject.slice(0, 8), num: true, render: (s) => { const m = s.subjects.find((q) => q.subject_id === sb.subject_id); return !m || (m.obtained === null && !m.absent) ? '<span class="muted">·</span>' : m.absent ? badge("abs", "red") : `<span style="color:${m.percent < r.pass_percent ? "var(--red)" : "inherit"}">${m.obtained}</span>`; } })),
      { label: "Total", num: true, render: (s) => `${s.total}/${s.max}` }, { label: "%", num: true, render: (s) => `<b>${pctf(s.percent)}</b>` }, { label: "Grade", render: (s) => badge(s.grade, s.passed === false ? "red" : "green") },
      { label: "", render: (s) => `<a class="btn sm" href="#/print/report/${x.id}/${s.id}" target="_blank">${icon("printer")}</a>` }],
      [...r.students].sort((a, b) => (a.rank ?? 999) - (b.rank ?? 999)))}</div>`;
  $("#sec").onchange = (ev) => go(`#/exams/${x.id}?tab=results&section=${ev.target.value}`);
}

function setupTab(box, x) {
  const cls = state.structure.classes;
  box.innerHTML = `<div class="notice-bar" style="margin-bottom:16px">${icon("settings")} Total marks per subject for each class. Subjects come from Classes & subjects.</div>
    <div class="grid g3">${cls.map((c) => `<div class="card"><div class="row between"><h3>${e(c.name)}</h3><button class="btn sm" data-c="${c.id}">${icon("edit")} Edit</button></div><div class="list mt-s">${(x.subjects[c.id] || []).map((s) => `<div class="row between li"><span>${e(s.subject)}</span><b>${s.max_marks}</b></div>`).join("") || `<small class="muted">No subjects</small>`}</div></div>`).join("")}</div>`;
  on(box, "click", "[data-c]", (ev, b) => {
    const c = cls.find((k) => k.id === Number(b.dataset.c));
    const cur = Object.fromEntries((x.subjects[c.id] || []).map((s) => [s.subject_id, s.max_marks]));
    const m = modal({ title: `${c.name} · ${x.name}`, body: `<div class="list">${c.subjects.map((s) => `<div class="li"><label class="check grow"><input type="checkbox" data-s="${s.subject_id}" ${cur[s.subject_id] !== undefined ? "checked" : ""}> ${e(s.name)}</label><input class="input sm" type="number" min="5" data-m="${s.subject_id}" value="${cur[s.subject_id] ?? 100}" style="width:90px"></div>`).join("")}</div>`,
      foot: `<button class="btn" data-close>Cancel</button><button class="btn primary" id="ok">Save</button>` });
    $("#ok", m.el).onclick = (ev2) => busy(ev2.target, async () => { await api(`/exams/${x.id}/subjects`, { method: "PUT", body: { class_id: c.id, subjects: $$("[data-s]", m.el).filter((i) => i.checked).map((i) => ({ subject_id: Number(i.dataset.s), max_marks: Number($(`[data-m="${i.dataset.s}"]`, m.el).value) || 100 })) } }); m.close(); toast("Saved."); go(`#/exams/${x.id}?tab=setup`); });
  });
}


async function datesheetTab(box, x, query) {
  const { datesheetTable } = await import("./office.js");
  const [d] = await api(`/datesheet?exam_id=${x.id}`);
  const classes = d?.classes || [];
  const admin = isRole("principal");
  box.innerHTML = `<div class="row wrap" style="gap:10px;margin-bottom:16px"><span class="muted">${admin ? "Set one date per subject — apply it to one class or several at once." : "Paper dates for every class."}</span><div class="grow"></div><a class="btn" href="#/print/datesheet/${x.id}" target="_blank">${icon("printer")} Print all date sheets</a></div>
    ${classes.length ? `<div class="grid g2">${classes.map((c) => `<div class="card flush"><div class="card-head"><h3>${e(c.class)}</h3><div class="row" style="gap:6px">${admin ? `<button class="btn sm" data-ds="${c.class_id}">${icon("calendar")} Set dates</button>` : ""}<a class="btn sm" href="#/print/datesheet/${x.id}?class=${c.class_id}" target="_blank">${icon("printer")}</a></div></div>${datesheetTable(c)}</div>`).join("")}</div>`
      : `<div class="card">${empty("No subjects in this exam yet")}</div>`}`;
  on(box, "click", "[data-ds]", (ev, b) => {
    const c = classes.find((k) => k.class_id === Number(b.dataset.ds));
    const others = classes.filter((k) => k.class_id !== c.class_id);
    const m = modal({ title: `Date sheet · ${c.class}`, sub: x.name, body: `<div class="list">${c.papers.map((p) => `<div class="li"><b class="grow">${e(p.subject)}</b><input class="input sm" type="date" data-s="${p.subject_id}" value="${p.on || ""}" style="width:170px"></div>`).join("")}</div>
      ${others.length ? `<div class="mt"><small class="muted">Also apply the same dates to</small><div class="row wrap mt-s" style="gap:10px">${others.map((k) => `<label class="check"><input type="checkbox" value="${k.class_id}"> ${e(k.class)}</label>`).join("")}</div></div>` : ""}`,
      foot: `<button class="btn" data-close>Cancel</button><button class="btn primary" id="ok">Save dates</button>` });
    $("#ok", m.el).onclick = (ev2) => busy(ev2.target, async () => {
      const papers = $$("[data-s]", m.el).map((i) => ({ subject_id: Number(i.dataset.s), on: i.value || null }));
      const class_ids = [c.class_id, ...$$(".check input:checked", m.el).map((i) => Number(i.value))];
      const r = await api(`/exams/${x.id}/datesheet`, { method: "PUT", body: { class_ids, papers } });
      m.close(); toast(`${r.updated} paper dates saved.`); go(`#/exams/${x.id}?tab=datesheet`);
    });
  });
}

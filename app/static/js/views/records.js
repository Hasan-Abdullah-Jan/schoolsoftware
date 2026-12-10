// Student records (complete personal & admission data with photos) and the certificate register.
import { $, $$, api, avatar, badge, busy, confirmBox, debounce, download, e, empty, fdate, formModal, go, icon, isRole, kpi,
  modal, money, on, route, sectionOptions, setQuery, state, table, toast, today, num } from "../core.js";

const STATUS = [["active", "Current students"], ["withdrawn", "Left the school"], ["graduated", "Graduated"], ["all", "Everyone"]];
const age = (dob) => { if (!dob) return ""; const d = new Date(dob), n = new Date(); let a = n.getFullYear() - d.getFullYear(); if (n < new Date(n.getFullYear(), d.getMonth(), d.getDate())) a--; return `${a} yrs`; };

route("/records", async ({ el, query }) => {
  const q = { q: query.q || "", section: query.section || "", status: query.status || "active", view: query.view || "cards" };
  el.innerHTML = `<div class="page-head"><div><span class="eyebrow">People</span><h1>Student records</h1><p id="cnt">Every student's photo, ID, admission and personal details in one place.</p></div>
    <div class="actions"><button class="btn" id="cards">${icon("printer")} Print ID cards</button><button class="btn" id="exp">${icon("download")} Export to Excel</button>${isRole("principal", "accountant") ? `<a class="btn primary" href="#/students/new">${icon("userplus")} New admission</a>` : ""}</div></div>
    <div class="card" style="padding:14px 16px;margin-bottom:16px"><div class="row wrap" style="gap:10px">
      <input class="input grow" id="q" placeholder="Search name, father, ID, B-Form, phone…" value="${e(q.q)}" style="min-width:220px">
      <select class="input" id="sec" style="width:auto">${sectionOptions(q.section, { all: true })}</select>
      <select class="input" id="st" style="width:auto">${STATUS.map(([v, l]) => `<option value="${v}" ${v === q.status ? "selected" : ""}>${l}</option>`).join("")}</select>
      <div class="seg"><button data-v="cards" class="${q.view === "cards" ? "on" : ""}">${icon("grid")} Cards</button><button data-v="table" class="${q.view === "table" ? "on" : ""}">${icon("menu")} Table</button></div></div></div>
    <div id="list"></div>`;
  let rows = [], total = 0;
  const card = (s) => `<a class="card lift record" href="#/students/${s.id}" style="color:inherit;padding:0;overflow:hidden">
    <div class="record-top"><div class="pattern"></div>${s.photo ? `<img src="${e(s.photo)}" alt="">` : `<div class="record-ph">${e((s.name || "?").split(" ").map((w) => w[0]).slice(0, 2).join(""))}</div>`}
      <div class="record-id"><small>STUDENT ID</small><b>${e(s.admission_no)}</b></div></div>
    <div style="padding:14px 16px 16px"><div class="row between"><b style="font-size:15px">${e(s.name)}</b>${s.status !== "active" ? badge(s.status) : ""}</div>
      <small class="muted">${e(s.section)}${s.roll_no ? ` · Roll ${s.roll_no}` : ""}</small>
      <div class="kv-grid mt-s">
        <span>Father</span><b>${e(s.father_name || "—")}</b><span>Mother</span><b>${e(s.mother_name || "—")}</b>
        <span>Born</span><b>${s.dob ? `${fdate(s.dob)} · ${age(s.dob)}` : "—"}</b><span>B-Form</span><b>${e(s.b_form || "—")}</b>
        <span>Phone</span><b>${e(s.phone || "—")}</b><span>Admitted</span><b>${s.admission_date ? fdate(s.admission_date) : "—"}${s.admission_class ? " · " + e(s.admission_class) : ""}</b>
        <span>Blood</span><b>${e(s.blood_group || "—")}</b><span>Address</span><b>${e(s.address || "—")}</b>
      </div></div></a>`;
  const cols = [
    { label: "Student", render: (s) => `<div class="who">${avatar(s.name, s.photo)}<div><b>${e(s.name)}</b><small>${e(s.admission_no)}</small></div></div>` },
    { label: "Class", render: (s) => `${e(s.section)}${s.roll_no ? ` <small>#${s.roll_no}</small>` : ""}` },
    { label: "Father / Mother", render: (s) => `${e(s.father_name || "—")}<br><small class="muted">${e(s.mother_name || "")}</small>` },
    { label: "Born", render: (s) => s.dob ? `${fdate(s.dob)}<br><small class="muted">${age(s.dob)} · ${e(s.gender || "")}</small>` : "—" },
    { label: "B-Form / CNIC", render: (s) => `${e(s.b_form || "—")}<br><small class="muted">${e(s.guardian_cnic || "")}</small>` },
    { label: "Contact", render: (s) => `${e(s.phone || "—")}<br><small class="muted">${e(s.emergency_phone ? "Emergency " + s.emergency_phone : "")}</small>` },
    { label: "Admitted", render: (s) => s.admission_date ? `${fdate(s.admission_date)}<br><small class="muted">${e(s.admission_class || "")}</small>` : "—" },
    { label: "Address", render: (s) => `<small>${e(s.address || "—")}</small>` },
    { label: "", render: (s) => s.status !== "active" ? badge(s.status) : "" }];
  const paint = () => {
    $("#cnt").textContent = `${total.toLocaleString()} record${total === 1 ? "" : "s"} · photo, ID, admission and personal details`;
    if (!rows.length) { $("#list").innerHTML = `<div class="card">${empty("No records found", "Change the filters or admit a new student.", "", "clipboard")}</div>`; return; }
    $("#list").innerHTML = (q.view === "cards" ? `<div class="grid g3">${rows.map(card).join("")}</div>` : `<div class="card flush">${table(cols, rows, { click: (s) => `#/students/${s.id}` })}</div>`)
      + (rows.length < total ? `<div class="more-row"><button class="btn" id="more">Show more (${total - rows.length} left)</button></div>` : "");
    $("#more")?.addEventListener("click", (ev) => busy(ev.target, () => load(true)));
  };
  const load = async (append = false) => {
    if (!append) { rows = []; $("#list").innerHTML = `<div class="grid g3">${'<div class="skeleton" style="height:300px"></div>'.repeat(6)}</div>`; }
    const d = await api(`/students?detail=true&q=${encodeURIComponent(q.q)}&section_id=${q.section}&status=${q.status}&sort=class&limit=60&offset=${rows.length}`);
    rows = rows.concat(d.items); total = d.total; paint();
  };
  const refresh = () => { setQuery({ q: q.q, section: q.section, status: q.status === "active" ? "" : q.status, view: q.view === "cards" ? "" : q.view }); load().catch((err) => toast(err.message, "error")); };
  $("#q").addEventListener("input", debounce((ev) => { q.q = ev.target.value.trim(); refresh(); }, 250));
  $("#sec").onchange = (ev) => { q.section = ev.target.value; refresh(); };
  $("#st").onchange = (ev) => { q.status = ev.target.value; refresh(); };
  on(el, "click", "[data-v]", (ev, b) => { q.view = b.dataset.v; $$("[data-v]", el).forEach((x) => x.classList.toggle("on", x === b)); setQuery({ view: q.view === "cards" ? "" : q.view }); paint(); });
  $("#exp").onclick = (ev) => busy(ev.currentTarget, () => download(`/students-export?section_id=${q.section}&status=${q.status}&q=${encodeURIComponent(q.q)}`, `students-${today()}.csv`));
  $("#cards").onclick = () => { if (!q.section) return toast("Choose a class first, then print its ID cards.", "error"); window.open(`#/print/idcards?section=${q.section}`, "_blank"); };
  await load();
}, { roles: ["principal", "accountant"] });

// ───────── certificates ─────────
const KINDS = [["leaving", "School Leaving Certificate"], ["character", "Character Certificate"], ["bonafide", "Bonafide (Studying) Certificate"]];

export function issueCertificate(student, kind = "character") {
  formModal({ title: "Issue certificate", sub: `${e(student.name)} · ${e(student.admission_no)}`, columns: 1,
    fields: [{ name: "kind", label: "Certificate", type: "select", options: KINDS, value: kind },
      { name: "issued_on", label: "Issue date", type: "date", value: today(), required: true },
      { name: "conduct", label: "Conduct", type: "select", options: ["Excellent", "Very good", "Good", "Satisfactory"].map((x) => [x, x]), value: "Good" },
      { name: "date_left", label: "Date of leaving (leaving certificate)", type: "date", value: today() },
      { name: "reason", label: "Reason for leaving / purpose", placeholder: "e.g. Family moved to Lahore · or · For passport application" },
      { name: "remarks", label: "Remarks (optional)", type: "textarea" }],
    ok: "Issue & print",
    onOpen: (f) => { const sync = () => { f.elements.date_left.closest(".field").style.display = f.elements.kind.value === "leaving" ? "" : "none"; }; f.elements.kind.onchange = sync; sync(); },
    submit: async (v) => {
      if (v.kind === "leaving" && student.status === "active" && !(await confirmBox("Issuing a leaving certificate marks the student as left, switches off their login and cancels unpaid future vouchers.", { title: "Withdraw and issue?", ok: "Continue" }))) return false;
      let r;
      try { r = await api("/certificates", { method: "POST", body: { ...v, student_id: student.id } }); }
      catch (err) {
        if (err.status === 409 && err.data?.due) {
          if (!(await confirmBox(`${err.message} Issue the certificate anyway?`, { title: "Fees outstanding", ok: "Issue anyway", danger: true }))) return false;
          r = await api("/certificates", { method: "POST", body: { ...v, student_id: student.id, ignore_dues: true } });
        } else throw err;
      }
      toast(`Certificate ${r.number} issued.`);
      window.open(`#/print/certificate/${r.id}`, "_blank");
      go(location.hash.startsWith("#/certificates") ? "#/certificates" : `#/students/${student.id}`);
    } });
}

route("/certificates", async ({ el, query }) => {
  const rows = await api(`/certificates?q=${encodeURIComponent(query.q || "")}`);
  el.innerHTML = `<div class="page-head"><div><span class="eyebrow">People</span><h1>Certificates</h1><p>School leaving, character and bonafide certificates — numbered, printed and kept in a permanent register.</p></div>
    <button class="btn primary" id="new">${icon("plus")} Issue certificate</button></div>
    <div class="row" style="margin-bottom:16px"><input class="input" id="q" placeholder="Search by student, ID or certificate no." value="${e(query.q || "")}" style="max-width:380px"></div>
    <div class="card flush">${table([{ label: "No.", render: (c) => `<b>${e(c.number)}</b>` }, { label: "Certificate", render: (c) => e(c.title) },
      { label: "Student", render: (c) => `<a href="#/students/${c.student_id}">${e(c.student)}</a><br><small class="muted">${e(c.admission_no)}</small>` },
      { label: "Issued", render: (c) => `${fdate(c.issued_on)}<br><small class="muted">by ${e(c.issued_by)}</small>` },
      { label: "", render: (c) => `<a class="btn sm" href="#/print/certificate/${c.id}" target="_blank">${icon("printer")} Print</a>` }], rows, { emptyText: "No certificates issued yet." })}</div>`;
  $("#q").addEventListener("change", (ev) => go(`#/certificates?q=${encodeURIComponent(ev.target.value)}`));
  $("#new").onclick = () => {
    const m = modal({ title: "Issue certificate", sub: "Find the student first.", body: `<input class="input" id="f" placeholder="Name, ID or father's name" autocomplete="off"><div id="hits" class="list mt-s"></div>` });
    const find = $("#f", m.el);
    find.addEventListener("input", debounce(async () => {
      const r = find.value.trim().length < 2 ? { items: [] } : await api(`/students?q=${encodeURIComponent(find.value.trim())}&status=all&limit=8`);
      $("#hits", m.el).innerHTML = r.items.map((s) => `<a class="li" data-id="${s.id}" href="javascript:void 0"><div class="who grow">${avatar(s.name, s.photo)}<div><b>${e(s.name)}</b><small>${e(s.section)} · ${e(s.admission_no)}</small></div></div>${s.status !== "active" ? badge(s.status) : ""}</a>`).join("");
      on($("#hits", m.el), "click", "[data-id]", (ev, a) => { const s = r.items.find((x) => x.id === Number(a.dataset.id)); m.close(); issueCertificate(s); });
    }, 220));
  };
}, { roles: ["principal"] });

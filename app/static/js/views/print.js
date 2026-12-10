// Printable documents. Opened in a new tab; the toolbar is hidden when printing.
import { api, e, fdate, logoMark, money, monthLabel, parseDate, pctf, route, today } from "../core.js";

const toolbar = (n = "") => `<div class="print-toolbar"><button class="btn primary" onclick="window.print()">Print${n}</button><button class="btn" onclick="window.close()">Close</button></div>`;
const head = (s, title, right = "") => `<div class="doc-head">${s.logo ? `<img src="${e(s.logo)}" alt="">` : `<div class="brand-mark">${logoMark(26)}</div>`}<div style="flex:1"><h2>${e(s.name)}</h2><small>${e(s.address || "")}${s.phone ? " · " + e(s.phone) : ""}</small></div><div style="text-align:right"><b style="font-size:15px;color:#8f6a1f">${e(title)}</b>${right ? `<br><small>${right}</small>` : ""}</div></div>`;
const wrap = (html, n) => `<div class="print-page">${toolbar(n)}${html}</div>`;
const after = () => setTimeout(() => window.print(), 400);

route("/print/challan", async ({ query }) => {
  const d = await api(`/invoices/print?${query.ids ? `ids=${query.ids}` : `period=${query.period}${query.section ? `&section_id=${query.section}` : ""}`}`);
  const s = d.school;
  const copy = (i, label) => `<div><span class="copy">${label}</span><h4>${e(s.name)}</h4><small>${e(s.bank_name)} · ${e(s.bank_title)}<br>A/C ${e(s.bank_account)}${s.bank_iban ? `<br>IBAN ${e(s.bank_iban)}` : ""}</small>
    <table style="margin-top:8px"><tr><th>Voucher</th><td>${e(i.number)}</td></tr><tr><th>Student</th><td><b>${e(i.student)}</b></td></tr><tr><th>Father</th><td>${e(i.father_name)}</td></tr><tr><th>Class</th><td>${e(i.section)} · ${e(i.admission_no)}</td></tr><tr><th>For</th><td>${e(i.title)}</td></tr><tr><th>Due date</th><td><b>${fdate(i.due_date)}</b></td></tr></table>
    <table style="margin-top:8px">${i.lines.map((l) => `<tr><td>${e(l.label)}</td><td class="num">${money(l.amount)}</td></tr>`).join("")}${i.paid ? `<tr><td>Already paid</td><td class="num">−${money(i.paid)}</td></tr>` : ""}
      <tr><th>Payable by due date</th><th class="num">${money(i.balance)}</th></tr>${i.arrears ? `<tr><td>Previous arrears</td><td class="num">${money(i.arrears)}</td></tr><tr><th>Total with arrears</th><th class="num">${money(i.balance + i.arrears)}</th></tr>` : ""}
      ${s.late_fee ? `<tr><td>After due date</td><td class="num">${money(i.balance + i.arrears + s.late_fee)}</td></tr>` : ""}</table>
    ${s.note ? `<p style="font-size:10px;margin-top:6px;color:#555">${e(s.note)}</p>` : ""}<div style="margin-top:22px;border-top:1px solid #999;width:60%;font-size:10px;padding-top:2px">Cashier / bank stamp</div></div>`;
  after();
  return wrap(d.invoices.length ? d.invoices.map((i) => `<div class="doc challan">${copy(i, "Bank copy")}${copy(i, "School copy")}${copy(i, "Parent copy")}</div>`).join("") : `<div class="doc">No vouchers to print.</div>`, ` ${d.invoices.length} voucher${d.invoices.length === 1 ? "" : "s"}`);
}, { print: true });

route("/print/receipt/:no", async ({ params }) => {
  const r = await api(`/receipts/${encodeURIComponent(params.no)}`);
  after();
  return wrap(`<div class="doc" style="max-width:620px">${head(r.school, "Fee receipt", `${e(r.receipt_no)} · ${fdate(r.on)}`)}
    ${r.voided ? `<div style="border:2px solid #b4432f;color:#b4432f;padding:6px 10px;font-weight:800;margin-bottom:10px">VOID — ${e(r.void_reason)}</div>` : ""}
    <table><tr><th>Student</th><td><b>${e(r.student.name)}</b> (${e(r.student.admission_no)})</td></tr><tr><th>Father</th><td>${e(r.student.father_name)}</td></tr><tr><th>Class</th><td>${e(r.student.section)}</td></tr><tr><th>Paid by</th><td>${e(r.method)}${r.reference ? " · " + e(r.reference) : ""}</td></tr></table>
    <table style="margin-top:12px"><tr><th>For</th><th class="num">Amount</th></tr>${r.items.map((i) => `<tr><td>${e(i.title)} <small>(${e(i.invoice)})</small></td><td class="num">${money(i.amount)}</td></tr>`).join("")}<tr><th>Total received</th><th class="num">${money(r.total)}</th></tr><tr><td>Remaining balance</td><td class="num">${money(r.balance_after)}</td></tr></table>
    <div style="display:flex;justify-content:space-between;margin-top:34px;font-size:12px"><span>Received by: ${e(r.received_by)}</span><span style="border-top:1px solid #999;padding-top:2px;width:160px;text-align:center">Signature</span></div></div>`);
}, { print: true });

function reportCard(r) {
  const res = r.result, s = r.school;
  return `<div class="doc">${head(s, "Progress report", `${e(r.exam.name)} · ${e(r.exam.year)}`)}
    <div style="display:flex;gap:16px;align-items:center;margin-bottom:12px">${r.student.photo ? `<img src="${e(r.student.photo)}" style="width:70px;height:70px;border-radius:12px;object-fit:cover" alt="">` : ""}
      <table style="flex:1"><tr><th>Name</th><td><b>${e(r.student.name)}</b></td><th>Admission no.</th><td>${e(r.student.admission_no)}</td></tr><tr><th>Father</th><td>${e(r.student.father_name)}</td><th>Class</th><td>${e(r.section)} · Roll ${r.student.roll_no || "—"}</td></tr></table></div>
    <table><tr><th>Subject</th><th class="num">Total</th><th class="num">Obtained</th><th class="num">%</th><th>Grade</th><th class="num">Class avg</th></tr>
      ${res.subjects.map((x) => { const avg = r.class_subjects.find((c) => c.subject_id === x.subject_id)?.average; return `<tr><td>${e(x.subject)}</td><td class="num">${x.max}</td><td class="num">${x.absent ? "Absent" : x.obtained ?? "—"}</td><td class="num" style="${x.percent !== null && x.percent < r.pass_percent ? "color:#b4432f;font-weight:700" : ""}">${pctf(x.percent)}</td><td>${e(x.grade)}</td><td class="num">${pctf(avg)}</td></tr>`; }).join("")}
      <tr><th>Total</th><th class="num">${res.max}</th><th class="num">${res.total}</th><th class="num">${pctf(res.percent)}</th><th>${e(res.grade)}</th><th></th></tr></table>
    <table style="margin-top:12px"><tr><th>Result</th><td><b style="color:${res.passed ? "#1d7a55" : "#b4432f"}">${res.passed === null ? "—" : res.passed ? "PASS" : "Needs improvement in " + e(res.failed.join(", "))}</b></td><th>Position</th><td>${res.rank ? `${res.rank} of ${r.class_size}` : "—"}</td></tr>
      <tr><th>Attendance</th><td>${pctf(r.attendance.percent)} (${r.attendance.present}/${r.attendance.days} days)</td><th>Previous exam</th><td>${r.previous ? `${e(r.previous.name)}: ${pctf(r.previous.percent)} ${res.percent !== null ? `(${res.percent >= r.previous.percent ? "▲" : "▼"} ${Math.abs(res.percent - r.previous.percent).toFixed(1)})` : ""}` : "—"}</td></tr>
      <tr><th>Remarks</th><td colspan="3">${e(r.remark || res.remark || "")}</td></tr></table>
    <div style="display:flex;justify-content:space-between;margin-top:40px;font-size:12px">${["Class teacher", "Principal", "Parent"].map((x) => `<span style="border-top:1px solid #999;padding-top:2px;width:150px;text-align:center">${x}</span>`).join("")}</div>
    <p style="font-size:10.5px;color:#777;margin-top:14px">Grades: ${r.grade_scale.map((g) => `${e(g.grade)} ≥ ${g.min}%`).join(" · ")} · Pass mark ${r.pass_percent}% per subject.</p></div>`;
}

route("/print/report/:exam/:sid", async ({ params }) => { const r = await api(`/report-card/${params.exam}/${params.sid}`); after(); return wrap(reportCard(r)); }, { print: true });

route("/print/reports/:exam/:sec", async ({ params }) => {
  const res = await api(`/exams/${params.exam}/results?section_id=${params.sec}`);
  const cards = [];
  for (const s of res.students) cards.push(await api(`/report-card/${params.exam}/${s.id}`));
  after();
  return wrap(cards.map(reportCard).join(""), ` ${cards.length} report cards`);
}, { print: true });

route("/print/payslip/:id", async ({ params }) => {
  const p = await api(`/payslips/${params.id}`);
  after();
  return wrap(`<div class="doc" style="max-width:620px">${head(p.school, "Payslip", e(p.label))}
    <table><tr><th>Name</th><td><b>${e(p.name)}</b></td><th>Employee no.</th><td>${e(p.employee_no)}</td></tr><tr><th>Designation</th><td>${e(p.designation)}</td><th>CNIC</th><td>${e(p.cnic || "—")}</td></tr></table>
    <table style="margin-top:12px"><tr><th>Earnings</th><th class="num">Rs</th><th>Deductions</th><th class="num">Rs</th></tr><tr><td>Basic salary</td><td class="num">${money(p.basic)}</td><td>${e(p.deduction_note || "—")}</td><td class="num">${money(p.deductions)}</td></tr>
      <tr><td>Allowances</td><td class="num">${money(p.allowances)}</td><td></td><td></td></tr><tr><th>Gross</th><th class="num">${money(p.basic + p.allowances)}</th><th>Total deductions</th><th class="num">${money(p.deductions)}</th></tr></table>
    <table style="margin-top:12px"><tr><th style="font-size:14px">Net pay</th><th class="num" style="font-size:16px">${money(p.net)}</th></tr><tr><td>Status</td><td class="num">${p.paid_on ? `Paid ${fdate(p.paid_on)} (${e(p.method)})` : "Unpaid"}</td></tr></table>
    <div style="display:flex;justify-content:space-between;margin-top:40px;font-size:12px"><span style="border-top:1px solid #999;padding-top:2px;width:160px;text-align:center">Accounts</span><span style="border-top:1px solid #999;padding-top:2px;width:160px;text-align:center">Employee</span></div></div>`);
}, { print: true });

route("/print/slips", async () => {
  let d = null; try { d = JSON.parse(sessionStorage.getItem("alshams.slips") || "null"); } catch {}
  if (!d) return wrap(`<div class="doc">Nothing to print. Create slips from Settings → Backup & logins.</div>`);
  after();
  return wrap(`<div class="doc" style="max-width:1000px"><h2 style="margin-bottom:12px">Login slips · ${e(d.section)}</h2><div class="slips">${d.slips.map((s) => `<div class="slip"><b>${e(s.name)}</b><br>Website: <b>${e(location.origin)}</b><br>Username: <b>${e(s.username)}</b><br>Password: <b>${e(s.password)}</b><br><small>Change your password after first sign-in.</small></div>`).join("")}</div></div>`);
}, { print: true });

// ───────── student ID cards ─────────
const ini = (n) => (n || "?").split(/\s+/).slice(0, 2).map((w) => w[0]).join("").toUpperCase();
route("/print/idcards", async ({ query }) => {
  const { state } = await import("../core.js");
  let items = [];
  if (query.ids) { for (const id of query.ids.split(",")) { const s = await api(`/students/${id}`); items.push({ ...s, section: s.section?.label, roll_no: s.section?.roll_no, phone: s.guardian?.phone }); } }
  else { const d = await api(`/students?section_id=${query.section}&detail=true&limit=200&sort=class`); items = d.items.map((s) => ({ ...s, guardian: { phone: s.phone } })); }
  const sch = state.me.school, yr = state.me.year?.name || "";
  after();
  return wrap(`<div class="doc" style="max-width:900px"><div class="idcards">${items.map((s) => `<div class="idcard">
    <div class="idcard-top"><div class="lg">${sch.logo ? `<img src="${e(sch.logo)}" alt="">` : logoMark(18)}</div><div><b>${e(sch.name)}</b><small>STUDENT IDENTITY CARD · ${e(yr)}</small></div></div>
    <div class="idcard-body">${s.photo ? `<img class="ph" src="${e(s.photo)}" alt="">` : `<div class="ph">${e(ini(s.name))}</div>`}<div><div class="nm">${e(s.name)}</div><table>
      <tr><td>ID</td><td><b>${e(s.admission_no)}</b></td></tr><tr><td>Father</td><td>${e(s.father_name || "")}</td></tr><tr><td>Class</td><td>${e(s.section || "")}${s.roll_no ? ` · Roll ${s.roll_no}` : ""}</td></tr>
      <tr><td>DOB</td><td>${s.dob ? fdate(s.dob) : "—"}${s.blood_group ? ` · ${e(s.blood_group)}` : ""}</td></tr><tr><td>Contact</td><td>${e(s.phone || s.guardian?.phone || "")}</td></tr></table></div></div>
    <div class="idcard-foot"><span>${e(sch.phone || "")}</span><span>If found, please return to the school</span></div></div>`).join("") || "No students in this class."}</div></div>`, ` ${items.length} ID cards`);
}, { print: true });

// ───────── admission / personal record sheet ─────────
route("/print/student/:id", async ({ params }) => {
  const { state } = await import("../core.js");
  const s = await api(`/students/${params.id}`);
  const g = s.guardian || {};
  const row = (pairs) => `<tr>${pairs.map(([k, v]) => `<th style="width:18%">${k}</th><td>${e(v || "—")}</td>`).join("")}</tr>`;
  after();
  return wrap(`<div class="doc">${head(state.me.school, "Student record", `ID ${e(s.admission_no)}`)}
    <div style="display:flex;gap:18px;align-items:flex-start">${s.photo ? `<img src="${e(s.photo)}" style="width:110px;height:130px;object-fit:cover;border-radius:8px;border:1px solid #e2d8bf" alt="">` : `<div style="width:110px;height:130px;border:1px dashed #c7a04a;border-radius:8px;display:grid;place-items:center;color:#8f6a1f;font-size:12px">Photo</div>`}
    <table style="flex:1">${row([["Name", s.name], ["Gender", s.gender]])}${row([["Father", s.father_name], ["Mother", s.mother_name]])}${row([["Date of birth", s.dob ? fdate(s.dob) : ""], ["Place of birth", s.place_of_birth]])}${row([["B-Form", s.b_form], ["Blood group", s.blood_group]])}${row([["Religion", s.religion], ["Nationality", s.nationality]])}</table></div>
    <h3 style="margin:16px 0 6px">Admission</h3><table>${row([["Admission no.", s.admission_no], ["Admitted on", s.admission_date ? fdate(s.admission_date) : ""]])}${row([["Admitted in class", s.admission_class], ["Current class", s.section ? `${s.section.label}${s.section.roll_no ? " · Roll " + s.section.roll_no : ""}` : ""]])}${row([["Previous school", s.previous_school], ["Last class passed", s.previous_class]])}${row([["Status", s.status], ["Left on", s.left_on ? fdate(s.left_on) : ""]])}</table>
    <h3 style="margin:16px 0 6px">Family & contact</h3><table>${row([[g.relation || "Guardian", g.name], ["CNIC", g.cnic]])}${row([["Mobile", g.phone], ["Second phone", g.alt_phone]])}${row([["Occupation", g.occupation], ["Emergency contact", [s.emergency_name, s.emergency_phone].filter(Boolean).join(" · ")]])}<tr><th>Address</th><td colspan="3">${e(s.address || "—")}</td></tr></table>
    ${s.transport_route || s.transport_fee ? `<h3 style="margin:16px 0 6px">Transport</h3><table>${row([["Route", s.transport_route], ["Monthly fee", s.transport_fee ? "Rs " + s.transport_fee.toLocaleString() : ""]])}</table>` : ""}
    <h3 style="margin:16px 0 6px">Enrollment history</h3><table><tr><th>Year</th><th>Class</th><th>Roll</th><th>Outcome</th></tr>${s.history.map((h) => `<tr><td>${e(h.year)}</td><td>${e(h.section)}</td><td>${h.roll_no || ""}</td><td>${e(h.outcome || "current")}</td></tr>`).join("")}</table>
    <div style="display:flex;justify-content:space-between;margin-top:46px;font-size:12px">${["Parent / guardian", "Admission office", "Principal"].map((x) => `<span style="border-top:1px solid #999;padding-top:2px;width:160px;text-align:center">${x}</span>`).join("")}</div></div>`);
}, { print: true });

// ───────── certificates ─────────
route("/print/certificate/:id", async ({ params }) => {
  const c = await api(`/certificates/${params.id}`);
  const s = c.s, d = c.details, he = s.gender === "Female" ? "she" : "he", his = s.gender === "Female" ? "her" : "his", so = s.gender === "Female" ? "daughter" : "son";
  const b = (v) => `<b>${e(v || "—")}</b>`;
  const body = c.kind === "leaving"
    ? `This is to certify that ${b(s.name)}, ${so} of ${b(s.father_name)}, bearing admission no. ${b(s.admission_no)}, was a student of this school. ${he[0].toUpperCase() + he.slice(1)} was admitted on ${b(s.admission_date ? fdate(s.admission_date) : "")} in class ${b(s.admission_class)} and left the school on ${b(d.date_left ? fdate(d.date_left) : "")} while studying in class ${b(d.class)} (${e(d.year)}). ${his[0].toUpperCase() + his.slice(1)} date of birth according to the school record is ${b(s.dob ? fdate(s.dob) : "")}. Reason for leaving: ${b(d.reason)}. ${his[0].toUpperCase() + his.slice(1)} conduct during the stay was ${b((d.conduct || "good").toLowerCase())}.${d.dues_at_issue ? "" : " No dues are outstanding against " + (s.gender === "Female" ? "her" : "him") + "."}`
    : c.kind === "character"
    ? `This is to certify that ${b(s.name)}, ${so} of ${b(s.father_name)}, admission no. ${b(s.admission_no)}, ${d.class ? `of class ${b(d.class)}` : ""} has been a student of this school. To the best of our knowledge ${he} bears a ${b((d.conduct || "good").toLowerCase())} moral character and has not taken part in any activity against the discipline of the school. We wish ${s.gender === "Female" ? "her" : "him"} every success in life.`
    : `This is to certify that ${b(s.name)}, ${so} of ${b(s.father_name)}, admission no. ${b(s.admission_no)}, is a bonafide student of this school, currently studying in class ${b(d.section || d.class)} in the academic year ${b(d.year)}. ${his[0].toUpperCase() + his.slice(1)} date of birth as per school record is ${b(s.dob ? fdate(s.dob) : "")}.${d.reason ? ` This certificate is issued for ${b(d.reason)}.` : ""}`;
  after();
  return wrap(`<div class="doc cert"><div style="text-align:center">${c.school.logo ? `<img src="${e(c.school.logo)}" style="width:64px;height:64px;border-radius:14px" alt="">` : `<div class="brand-mark" style="width:64px;height:64px;margin:0 auto;border-radius:16px">${logoMark(34)}</div>`}
      <h2 style="font-size:24px;margin-top:8px;color:#0e4a38">${e(c.school.name)}</h2><small>${e(c.school.address || "")}${c.school.phone ? " · " + e(c.school.phone) : ""}</small></div>
    <div style="display:flex;justify-content:space-between;margin-top:18px;font-size:13px"><span>No. <b>${e(c.number)}</b></span><span>Date: <b>${fdate(c.issued_on)}</b></span></div>
    <h1>${e(c.title)}</h1><div style="text-align:center;color:#8f6a1f;margin-bottom:18px;font-size:17px">بِسْمِ اللهِ الرَّحْمٰنِ الرَّحِيْمِ</div>
    <p class="lead">${body}</p>${d.remarks ? `<p style="margin-top:12px"><b>Remarks:</b> ${e(d.remarks)}</p>` : ""}
    <div style="display:flex;justify-content:space-between;margin-top:70px;font-size:13px"><span style="border-top:1px solid #999;padding-top:3px;width:180px;text-align:center">Class teacher</span><span style="border-top:1px solid #999;padding-top:3px;width:180px;text-align:center">Principal · school seal</span></div></div>`);
}, { print: true });

// ───────── defaulter letters ─────────
route("/print/defaulter-letters", async ({ query }) => {
  const { state } = await import("../core.js");
  const d = await api(`/fees/defaulters?min_due=${query.min || 1}&min_months=${query.months || 1}${query.section ? `&section_id=${query.section}` : ""}`);
  const sch = state.me.school;
  after();
  return wrap(d.items.map((r) => `<div class="doc">${head(sch, "Fee reminder", fdate(today()))}
    <p style="font-size:14.5px;line-height:1.9">Respected parent / guardian of <b>${e(r.name)}</b> (${e(r.section)} · ${e(r.admission_no)}),<br><br>
    Assalam o Alaikum. This is to inform you that the school fee of your child amounting to <b>${money(r.due)}</b> across <b>${r.vouchers}</b> voucher${r.vouchers > 1 ? "s" : ""} is outstanding since <b>${fdate(r.oldest_due)}</b> (${r.days_overdue} days).
    You are requested to clear the dues within seven days at the school office or the bank. If you have already paid, please ignore this letter and share the paid voucher with the office.<br><br>
    We value your cooperation in keeping your child's studies uninterrupted.<br><br>JazakAllah khair.</p>
    <div style="display:flex;justify-content:space-between;margin-top:50px;font-size:12px"><span style="border-top:1px solid #999;padding-top:2px;width:160px;text-align:center">Accounts office</span><span style="border-top:1px solid #999;padding-top:2px;width:160px;text-align:center">Principal</span></div></div>`).join("") || `<div class="doc">No overdue fees — nothing to print.</div>`, ` ${d.items.length} letters`);
}, { print: true });

// ───────── date sheet ─────────
route("/print/datesheet/:exam", async ({ params, query }) => {
  const { state } = await import("../core.js");
  const [x] = await api(`/datesheet?exam_id=${params.exam}${query.class ? `&class_id=${query.class}` : ""}`);
  const sch = state.me.school;
  after();
  return wrap((x?.classes || []).map((c) => `<div class="doc">${head(sch, "Date sheet", `${e(x.exam)} · ${e(c.class)}`)}
    <table><tr><th>Day & date</th><th>Subject</th><th class="num">Total marks</th></tr>${c.papers.map((p) => `<tr><td>${p.on ? parseDate(p.on).toLocaleDateString("en-GB", { weekday: "long", day: "numeric", month: "long", year: "numeric" }) : "—"}</td><td><b>${e(p.subject)}</b></td><td class="num">${p.max_marks}</td></tr>`).join("")}</table>
    <p style="font-size:12px;color:#555;margin-top:12px">Students must reach school 15 minutes before the paper. Bring your own stationery and admit card.</p></div>`).join("") || `<div class="doc">No date sheet yet.</div>`);
}, { print: true });

// ───────── award list (subject-wise marks sheet) ─────────
route("/print/award/:exam", async ({ params, query }) => {
  const { state } = await import("../core.js");
  const d = await api(`/exams/${params.exam}/marksheet?section_id=${query.section}&subject_id=${query.subject}`);
  after();
  return wrap(`<div class="doc">${head(state.me.school, "Award list", `${e(d.exam)}`)}
    <table style="margin-bottom:10px"><tr><th>Class</th><td>${e(d.section)}</td><th>Subject</th><td>${e(d.subject)}</td><th>Total marks</th><td>${d.max_marks}</td></tr></table>
    <table><tr><th>Roll</th><th>Admission no.</th><th>Student</th><th class="num">Marks</th><th class="num">%</th><th style="width:30%">Remarks</th></tr>
      ${d.students.map((s) => `<tr><td>${s.roll_no || ""}</td><td>${e(s.admission_no)}</td><td>${e(s.name)}</td><td class="num">${s.absent ? "Absent" : s.obtained ?? ""}</td><td class="num">${s.obtained !== null && !s.absent ? Math.round((s.obtained * 1000) / d.max_marks) / 10 + "%" : ""}</td><td></td></tr>`).join("")}</table>
    <div style="display:flex;justify-content:space-between;margin-top:46px;font-size:12px"><span style="border-top:1px solid #999;padding-top:2px;width:160px;text-align:center">Subject teacher</span><span style="border-top:1px solid #999;padding-top:2px;width:160px;text-align:center">Exam incharge</span></div></div>`);
}, { print: true });

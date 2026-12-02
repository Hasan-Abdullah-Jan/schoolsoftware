// Printable documents. Opened in a new tab; the toolbar is hidden when printing.
import { api, e, fdate, logoMark, money, monthLabel, pctf, route, today } from "../core.js";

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

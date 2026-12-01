import { $, $$, api, badge, barChart, busy, confirmBox, e, empty, fdate, formModal, go, icon, isRole, kpi, modal, money,
  monthLabel, on, route, shiftMonth, state, table, thisMonth, toast, today, num } from "../core.js";

const tabs = (a) => `<div class="page-head"><div><span class="eyebrow">Money</span><h1>${isRole("principal") ? "Finance" : "Expenses"}</h1><p>Cash basis — money actually received and actually spent.</p></div></div>
  <div class="tabs">${[["", "Overview"], ["expenses", "Expenses"], ...(isRole("principal") ? [["payroll", "Payroll"]] : [])].map(([k, l]) => `<a href="#/finance${k ? "/" + k : ""}" class="${k === a ? "on" : ""}">${l}</a>`).join("")}</div>`;
const monthNav = (m, base) => `<div class="row" style="gap:4px"><a class="btn sm" href="${base}${shiftMonth(m, -1)}">${icon("chevl")}</a><input type="month" class="input" id="month" value="${m}" style="width:auto"><a class="btn sm" href="${base}${shiftMonth(m, 1)}">${icon("chev")}</a></div>`;

route("/finance", async ({ el }) => {
  const d = await api("/finance/overview");
  const cur = d.months[d.months.length - 1];
  el.innerHTML = tabs("") + `<div class="grid g4">${kpi({ label: "Fee income this year", value: money(d.year.income), ic: "wallet", tone: "gold" })}${kpi({ label: "Salaries this year", value: money(d.year.salaries), ic: "briefcase" })}
    ${kpi({ label: "Other expenses this year", value: money(d.year.expenses), ic: "receipt", tone: "soft" })}${kpi({ label: "Net cash this year", value: `<span style="color:${d.year.net < 0 ? "var(--red)" : "var(--ok)"}">${money(d.year.net)}</span>`, sub: `This month: ${money(cur.net)}`, ic: "trend" })}</div>
    <div class="grid g2 mt"><div class="card"><div class="card-head"><h3>Income</h3><small>12 months</small></div>${barChart(d.months.map((m) => ({ label: m.label.slice(0, 3), value: m.income })), { fmt: money, gold: true })}</div>
      <div class="card"><div class="card-head"><h3>Spending</h3><small>salaries + expenses</small></div>${barChart(d.months.map((m) => ({ label: m.label.slice(0, 3), value: m.salaries + m.expenses })), { fmt: money })}</div></div>
    <div class="card flush mt"><div class="card-head"><h3>Month by month</h3></div>${table([{ key: "label", label: "Month" }, { label: "Fee income", num: true, render: (r) => money(r.income) }, { label: "Salaries", num: true, render: (r) => money(r.salaries) }, { label: "Other expenses", num: true, render: (r) => money(r.expenses) },
      { label: "Net", num: true, render: (r) => `<b style="color:${r.net < 0 ? "var(--red)" : "var(--ok)"}">${money(r.net)}</b>` }], [...d.months].reverse())}</div>`;
}, { roles: ["principal", "accountant"] });

route("/finance/expenses", async ({ el, query }) => {
  const month = query.month || thisMonth();
  const d = await api(`/expenses?month=${month}`);
  el.innerHTML = tabs("expenses") + `<div class="row wrap" style="gap:10px;margin-bottom:16px">${monthNav(month, "#/finance/expenses?month=")}<div class="grow"></div><button class="btn primary" id="add">${icon("plus")} Record expense</button></div>
    <div class="grid g-main"><div class="card flush">${table([{ label: "Date", render: (x) => fdate(x.on) }, { label: "Expense", render: (x) => `<b>${e(x.description || x.category)}</b><br><small class="muted">${e(x.category)}${x.vendor ? " · " + e(x.vendor) : ""}</small>` }, { key: "method", label: "Paid by" },
      { label: "Amount", num: true, render: (x) => `<b>${money(x.amount)}</b>` }, ...(isRole("principal") ? [{ label: "", render: (x) => x.payslip_id ? badge("payroll", "grey") : `<button class="btn sm danger" data-del="${x.id}">${icon("trash")}</button>` }] : [])], d.items, { emptyText: `No expenses in ${monthLabel(month)}.`, foot: d.items.length ? `<td colspan="3">Total</td><td class="num">${money(d.total)}</td>${isRole("principal") ? "<td></td>" : ""}` : "" })}</div>
    <div class="card"><h3>By category</h3>${d.by_category.length ? `<div class="list mt-s">${d.by_category.map((c) => `<div class="li"><div class="grow"><b>${e(c.category)}</b><div class="mt-s"><div class="bar gold"><i style="width:${(c.amount * 100) / d.total}%"></i></div></div></div><b class="mono">${money(c.amount)}</b></div>`).join("")}</div>` : empty("Nothing yet")}</div></div>`;
  $("#month").onchange = (ev) => ev.target.value && go(`#/finance/expenses?month=${ev.target.value}`);
  $("#add").onclick = () => formModal({ title: "Record expense", fields: [{ name: "on", label: "Date", type: "date", value: today(), required: true }, { name: "amount", label: "Amount (Rs)", type: "number", required: true, min: 1 },
    { name: "category", label: "Category", type: "select", options: d.categories.filter((c) => c !== "Salaries").map((c) => [c, c]), required: true }, { name: "method", label: "Paid by", type: "select", options: ["Cash", "Bank", "Cheque", "JazzCash", "Easypaisa"].map((x) => [x, x]) },
    { name: "description", label: "Description", full: true, placeholder: "e.g. K-Electric bill November" }, { name: "vendor", label: "Paid to (optional)" }],
    submit: async (v) => { await api("/expenses", { method: "POST", body: v }); toast("Expense recorded."); go(`#/finance/expenses?month=${v.on.slice(0, 7)}`); } });
  on(el, "click", "[data-del]", async (ev, b) => { if (await confirmBox("This is recorded in the audit log.", { title: "Delete expense?", ok: "Delete", danger: true })) { await api(`/expenses/${b.dataset.del}`, { method: "DELETE" }); toast("Deleted."); go(location.hash); } });
}, { roles: ["principal", "accountant"] });

route("/finance/payroll", async ({ el, query }) => {
  const month = query.month || shiftMonth(thisMonth(), 0);
  const d = await api(`/payroll?period=${month}`);
  const unpaid = d.slips.filter((s) => !s.paid_on);
  el.innerHTML = tabs("payroll") + `<div class="row wrap" style="gap:10px;margin-bottom:16px">${monthNav(month, "#/finance/payroll?month=")}<div class="grow"></div>
      ${d.not_generated.length ? `<button class="btn primary" id="gen">${icon("sparkle")} Generate ${d.not_generated.length} payslip${d.not_generated.length > 1 ? "s" : ""}</button>` : ""}${unpaid.length ? `<button class="btn gold" id="pay">${icon("check")} Pay ${unpaid.length} salar${unpaid.length > 1 ? "ies" : "y"} · ${money(d.unpaid)}</button>` : ""}</div>
    <div class="grid g3" style="margin-bottom:16px">${kpi({ label: `Payroll · ${d.label}`, value: money(d.total_net), sub: `${d.slips.length} payslips`, ic: "briefcase" })}${kpi({ label: "Paid", value: money(d.paid), ic: "check", tone: "gold" })}${kpi({ label: "To pay", value: money(d.unpaid), ic: "clock", tone: "soft" })}</div>
    ${d.not_generated.length && !d.slips.length ? `<div class="notice-bar" style="margin-bottom:16px">${icon("sparkle")} Generating payslips deducts unapproved absences from staff attendance at salary ÷ 30 per day. You can edit any payslip before paying.</div>` : ""}
    <div class="card flush">${table([{ label: "Staff member", render: (s) => `<b>${e(s.name)}</b><br><small class="muted">${e(s.designation)} · ${e(s.employee_no)}</small>` }, { label: "Basic", num: true, render: (s) => money(s.basic) }, { label: "Allowances", num: true, render: (s) => money(s.allowances) },
      { label: "Deductions", num: true, render: (s) => s.deductions ? `<span style="color:var(--red)">−${money(s.deductions)}</span><br><small class="muted">${e(s.deduction_note)}</small>` : "—" }, { label: "Net", num: true, render: (s) => `<b>${money(s.net)}</b>` },
      { label: "", render: (s) => `<div class="row" style="gap:6px;justify-content:flex-end">${s.paid_on ? `${badge("paid " + fdate(s.paid_on, { year: false }), "green")} <button class="btn sm" data-unpay="${s.id}" title="Undo">↺</button>` : `<button class="btn sm" data-edit="${s.id}">${icon("edit")}</button>`}<a class="btn sm" href="#/print/payslip/${s.id}" target="_blank">${icon("printer")}</a></div>` }],
      d.slips, { emptyText: `No payslips for ${d.label} yet.` })}</div>`;
  $("#month").onchange = (ev) => ev.target.value && go(`#/finance/payroll?month=${ev.target.value}`);
  $("#gen")?.addEventListener("click", (ev) => busy(ev.currentTarget, async () => { const r = await api("/payroll/generate", { method: "POST", body: { period: month } }); toast(`${r.created} payslips created.`); go(location.hash); }));
  $("#pay")?.addEventListener("click", () => formModal({ title: `Pay salaries · ${d.label}`, sub: `${unpaid.length} staff · ${money(d.unpaid)}. Each payment is recorded as a Salaries expense.`, fields: [{ name: "on", label: "Paid on", type: "date", value: today(), required: true }, { name: "method", label: "Method", type: "select", options: [["Bank", "Bank transfer"], ["Cash", "Cash"], ["Cheque", "Cheque"]] }],
    ok: "Mark as paid", submit: async (v) => { const r = await api("/payslips/pay", { method: "POST", body: { ...v, ids: unpaid.map((s) => s.id) } }); toast(`${r.paid} salaries paid · ${money(r.total)}.`); go(location.hash); } }));
  on(el, "click", "[data-edit]", (ev, b) => { const s = d.slips.find((x) => x.id === Number(b.dataset.edit)); formModal({ title: s.name, sub: `Gross ${money(s.basic + s.allowances)}`, fields: [{ name: "allowances", label: "Allowances (Rs)", type: "number", value: s.allowances, min: 0 }, { name: "deductions", label: "Deductions (Rs)", type: "number", value: s.deductions, min: 0 }, { name: "deduction_note", label: "Reason", value: s.deduction_note, full: true, placeholder: "e.g. 2 unpaid days, advance recovery" }],
    submit: async (v) => { await api(`/payslips/${s.id}`, { method: "PATCH", body: v }); toast("Payslip updated."); go(location.hash); } }); });
  on(el, "click", "[data-unpay]", async (ev, b) => { if (await confirmBox("The matching salary expense is removed.", { title: "Undo this payment?", ok: "Undo" })) { await api(`/payslips/${b.dataset.unpay}/unpay`, { method: "POST" }); go(location.hash); } });
}, { roles: ["principal"] });

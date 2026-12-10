import { $, $$, api, badge, barChart, busy, confirmBox, e, empty, fdate, formModal, go, icon, isRole, kpi, modal, money,
  monthLabel, on, route, shiftMonth, state, table, thisMonth, toast, today, num } from "../core.js";

const tabs = (a) => `<div class="page-head"><div><span class="eyebrow">Money</span><h1>Finance</h1><p>Cash basis — money actually received and actually spent.</p></div></div>
  <div class="tabs">${[["", "Overview"], ["cashbook", "Cash in hand"], ["expenses", "Expenses"], ["income", "Other income"], ...(isRole("principal") ? [["payroll", "Payroll"]] : []), ["heads", "Account heads"]].map(([k, l]) => `<a href="#/finance${k ? "/" + k : ""}" class="${k === a ? "on" : ""}">${l}</a>`).join("")}</div>`;
const monthNav = (m, base) => `<div class="row" style="gap:4px"><a class="btn sm" href="${base}${shiftMonth(m, -1)}">${icon("chevl")}</a><input type="month" class="input" id="month" value="${m}" style="width:auto"><a class="btn sm" href="${base}${shiftMonth(m, 1)}">${icon("chev")}</a></div>`;

route("/finance", async ({ el }) => {
  const d = await api("/finance/overview");
  const cur = d.months[d.months.length - 1];
  el.innerHTML = tabs("") + `<div class="grid g4">${kpi({ label: "Income this year", value: money(d.year.income + d.year.other_income), sub: `fees ${money(d.year.income)} · other ${money(d.year.other_income)}`, ic: "wallet", tone: "gold" })}${kpi({ label: "Salaries this year", value: money(d.year.salaries), ic: "briefcase" })}
    ${kpi({ label: "Other expenses this year", value: money(d.year.expenses), ic: "receipt", tone: "soft" })}${kpi({ label: "Net cash this year", value: `<span style="color:${d.year.net < 0 ? "var(--red)" : "var(--ok)"}">${money(d.year.net)}</span>`, sub: `This month: ${money(cur.net)}`, ic: "trend" })}</div>
    <div class="grid g2 mt"><div class="card"><div class="card-head"><h3>Income</h3><small>12 months · fees + other</small></div>${barChart(d.months.map((m) => ({ label: m.label.slice(0, 3), value: m.income + m.other_income })), { fmt: money, gold: true })}</div>
      <div class="card"><div class="card-head"><h3>Spending</h3><small>salaries + expenses</small></div>${barChart(d.months.map((m) => ({ label: m.label.slice(0, 3), value: m.salaries + m.expenses })), { fmt: money })}</div></div>
    <div class="card flush mt"><div class="card-head"><h3>Month by month</h3></div>${table([{ key: "label", label: "Month" }, { label: "Fee income", num: true, render: (r) => money(r.income) }, { label: "Other income", num: true, render: (r) => money(r.other_income) }, { label: "Salaries", num: true, render: (r) => money(r.salaries) }, { label: "Other expenses", num: true, render: (r) => money(r.expenses) },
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


// ───────── cash in hand (daily cash book) ─────────
route("/finance/cashbook", async ({ el, query }) => {
  const month = query.month || thisMonth();
  const d = await api(`/finance/cashbook?month=${month}`);
  const t = d.totals;
  el.innerHTML = tabs("cashbook") + `<div class="row wrap" style="gap:10px;margin-bottom:16px">${monthNav(month, "#/finance/cashbook?month=")}<div class="grow"></div>
      <button class="btn primary" id="dep">${icon("refresh")} Bank deposit / withdrawal</button>${isRole("principal") ? `<button class="btn" id="open">${icon("settings")} Opening balance</button>` : ""}<button class="btn" onclick="window.print()">${icon("printer")} Print</button></div>
    ${!d.opening_set ? `<div class="notice-bar" style="margin-bottom:16px">${icon("alert")} Set the cash and bank balance you started with, so “cash in hand” matches the drawer.</div>` : ""}
    <div class="grid g4">${kpi({ label: "Cash in hand now", value: money(d.closing.cash), sub: `opened month at ${money(d.opening.cash)}`, ic: "wallet", tone: "gold" })}${kpi({ label: "Bank / online", value: money(d.closing.bank), sub: `opened month at ${money(d.opening.bank)}`, ic: "receipt" })}
      ${kpi({ label: `Received in ${d.label.split(" ")[0]}`, value: money(t.fees_cash + t.fees_bank + t.income_cash + t.income_bank), sub: `fees ${money(t.fees_cash + t.fees_bank)} · other ${money(t.income_cash + t.income_bank)}`, ic: "trend" })}
      ${kpi({ label: `Spent in ${d.label.split(" ")[0]}`, value: money(t.expense_cash + t.expense_bank), sub: `cash ${money(t.expense_cash)} · bank ${money(t.expense_bank)}`, ic: "alert", tone: "soft" })}</div>
    <div class="card flush mt"><div class="card-head"><h3>Day by day · ${e(d.label)}</h3><small>Cash = cash only · Bank = bank, cheque, JazzCash, Easypaisa, Raast, card</small></div>
    ${table([{ label: "Date", render: (r) => fdate(r.date) }, { label: "Fees (cash)", num: true, render: (r) => money(r.fees_cash) }, { label: "Fees (bank)", num: true, render: (r) => money(r.fees_bank) },
      { label: "Other income", num: true, render: (r) => money(r.income_cash + r.income_bank) }, { label: "Spent (cash)", num: true, render: (r) => r.expense_cash ? `<span style="color:var(--red)">−${money(r.expense_cash)}</span>` : "—" },
      { label: "Spent (bank)", num: true, render: (r) => r.expense_bank ? `<span style="color:var(--red)">−${money(r.expense_bank)}</span>` : "—" },
      { label: "Banked", num: true, render: (r) => r.deposited ? `<span style="color:var(--blue)">${r.deposited > 0 ? "→" : "←"} ${money(Math.abs(r.deposited))}</span>` : "—" },
      { label: "Cash in hand", num: true, render: (r) => `<b>${money(r.closing_cash)}</b>` }, { label: "Bank", num: true, render: (r) => money(r.closing_bank) }],
      d.rows, { emptyText: "No money moved this month.", foot: d.rows.length ? `<td>Total</td><td class="num">${money(t.fees_cash)}</td><td class="num">${money(t.fees_bank)}</td><td class="num">${money(t.income_cash + t.income_bank)}</td><td class="num">${money(t.expense_cash)}</td><td class="num">${money(t.expense_bank)}</td><td class="num">${money(t.deposited)}</td><td class="num">${money(d.closing.cash)}</td><td class="num">${money(d.closing.bank)}</td>` : "" })}</div>`;
  $("#month").onchange = (ev) => ev.target.value && go(`#/finance/cashbook?month=${ev.target.value}`);
  $("#dep").onclick = () => formModal({ title: "Bank deposit / withdrawal", sub: "Moves money between the cash drawer and the bank. It is not income or expense.", fields: [
    { name: "kind", label: "Type", type: "select", options: [["deposit", "Deposit cash into bank"], ["withdrawal", "Withdraw cash from bank"]], value: "deposit" }, { name: "on", label: "Date", type: "date", value: today(), required: true },
    { name: "amount", label: "Amount (Rs)", type: "number", required: true, min: 1, hint: `Cash in hand now: ${money(d.closing.cash)}` }, { name: "note", label: "Note", placeholder: "Bank, slip no." }],
    submit: async (v) => { await api("/finance/transfer", { method: "POST", body: v }); toast("Recorded."); go(location.hash); } });
  $("#open")?.addEventListener("click", () => formModal({ title: "Opening balance", sub: "The money the school had on the day you started using this system.", fields: [{ name: "opening_date", label: "As of date", type: "date", value: d.opening_date || today(), required: true }, { name: "opening_cash", label: "Cash in hand (Rs)", type: "number", value: d.opening_raw.cash, required: true }, { name: "opening_bank", label: "Bank balance (Rs)", type: "number", value: d.opening_raw.bank, required: true }],
    submit: async (v) => { await api("/finance/opening", { method: "PUT", body: v }); toast("Opening balance saved."); go(location.hash); } }));
}, { roles: ["principal", "accountant"] });

// ───────── other income ─────────
route("/finance/income", async ({ el, query }) => {
  const month = query.month || thisMonth();
  const [d, heads] = await Promise.all([api(`/other-income?month=${month}`), api("/account-heads?kind=income")]);
  el.innerHTML = tabs("income") + `<div class="row wrap" style="gap:10px;margin-bottom:16px">${monthNav(month, "#/finance/income?month=")}<div class="grow"></div><button class="btn primary" id="add">${icon("plus")} Record income</button></div>
    <div class="grid g-main"><div class="card flush">${table([{ label: "Date", render: (x) => fdate(x.on) }, { label: "Income", render: (x) => `<b>${e(x.description || x.head)}</b><br><small class="muted">${e(x.head)}${x.received_from ? " · from " + e(x.received_from) : ""}</small>` }, { key: "method", label: "Received by" },
      { label: "Amount", num: true, render: (x) => `<b>${money(x.amount)}</b>` }, ...(isRole("principal") ? [{ label: "", render: (x) => `<button class="btn sm danger" data-del="${x.id}">${icon("trash")}</button>` }] : [])], d.items,
      { emptyText: `No other income in ${monthLabel(month)}.`, foot: d.items.length ? `<td colspan="3">Total</td><td class="num">${money(d.total)}</td>${isRole("principal") ? "<td></td>" : ""}` : "" })}</div>
    <div class="card"><h3>By head</h3>${d.by_head.length ? `<div class="list mt-s">${d.by_head.map((c) => `<div class="li"><b class="grow">${e(c.head)}</b><b class="mono">${money(c.amount)}</b></div>`).join("")}</div>` : empty("Nothing yet", "Canteen, uniforms, book sales, donations…", "", "wallet")}</div></div>`;
  $("#month").onchange = (ev) => ev.target.value && go(`#/finance/income?month=${ev.target.value}`);
  $("#add").onclick = () => formModal({ title: "Record other income", fields: [{ name: "on", label: "Date", type: "date", value: today(), required: true }, { name: "amount", label: "Amount (Rs)", type: "number", required: true, min: 1 },
    { name: "head", label: "Head", type: "select", options: heads.filter((h) => h.is_active).map((h) => [h.name, h.name]), required: true }, { name: "method", label: "Received by", type: "select", options: ["Cash", "Bank", "Cheque", "JazzCash", "Easypaisa"].map((x) => [x, x]) },
    { name: "description", label: "Description", full: true, placeholder: "e.g. Canteen share for November" }, { name: "received_from", label: "Received from (optional)" }],
    submit: async (v) => { await api("/other-income", { method: "POST", body: v }); toast("Income recorded."); go(`#/finance/income?month=${v.on.slice(0, 7)}`); } });
  on(el, "click", "[data-del]", async (ev, b) => { if (await confirmBox("This is recorded in the audit log.", { title: "Delete entry?", ok: "Delete", danger: true })) { await api(`/other-income/${b.dataset.del}`, { method: "DELETE" }); toast("Deleted."); go(location.hash); } });
}, { roles: ["principal", "accountant"] });

// ───────── account heads ─────────
route("/finance/heads", async ({ el }) => {
  const [ex, inc] = await Promise.all([api("/account-heads?kind=expense"), api("/account-heads?kind=income")]);
  const list = (rows, kind) => `<div class="card"><div class="card-head"><div><h3>${kind === "expense" ? "Expense heads" : "Income heads"}</h3><p>${kind === "expense" ? "Where money goes — bills, rent, welfare, salaries…" : "Money in besides fees — canteen, uniforms, donations…"}</p></div><button class="btn sm primary" data-add="${kind}">${icon("plus")} Add</button></div>
    <div class="list">${rows.map((h) => `<div class="li"><b class="grow" style="${h.is_active ? "" : "opacity:.5"}">${e(h.name)}</b>${h.is_active ? "" : badge("off", "grey")}<button class="btn sm" data-edit="${h.id}" data-kind="${kind}">${icon("edit")}</button></div>`).join("")}</div></div>`;
  el.innerHTML = tabs("heads") + `<div class="grid g2">${list(ex, "expense")}${list(inc, "income")}</div>`;
  const form = (kind, h = {}) => formModal({ title: h.id ? "Edit head" : `New ${kind} head`, columns: 1, fields: [{ name: "name", label: "Name", required: true, value: h.name }, ...(h.id ? [{ name: "is_active", label: "Active (shown in forms)", type: "checkbox", value: h.is_active }] : [])],
    submit: async (v) => { await api(h.id ? `/account-heads/${h.id}` : "/account-heads", { method: h.id ? "PATCH" : "POST", body: { name: v.name, kind, is_active: v.is_active ?? true } }); toast("Saved."); go("#/finance/heads"); } });
  on(el, "click", "[data-add]", (ev, b) => form(b.dataset.add));
  on(el, "click", "[data-edit]", (ev, b) => form(b.dataset.kind, (b.dataset.kind === "expense" ? ex : inc).find((h) => h.id === Number(b.dataset.edit))));
}, { roles: ["principal", "accountant"] });

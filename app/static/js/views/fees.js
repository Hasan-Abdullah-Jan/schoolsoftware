import { $, $$, api, avatar, badge, barChart, bindRowLinks, busy, confirmBox, debounce, e, empty, fdate, fday, formModal, go,
  icon, isRole, kpi, modal, money, monthLabel, on, pctf, ring, route, sectionOptions, setQuery, shiftMonth, state, table, thisMonth,
  toast, today, num } from "../core.js";

const TABS = [["", "Overview"], ["collect", "Receive fee"], ["vouchers", "Vouchers"], ["yearly", "Yearly record"], ["defaulters", "Defaulters"], ["daybook", "Day book"], ["plan", "Fee plan"]];
const head = (active, sub = "") => `<div class="page-head"><div><span class="eyebrow">Money</span><h1>Fees</h1>${sub ? `<p>${sub}</p>` : ""}</div>
  <div class="actions"><a class="btn gold" href="#/fees/collect">${icon("wallet")} Receive fee</a></div></div>
  <div class="tabs">${TABS.filter(([k]) => k !== "plan" || isRole("principal", "accountant")).map(([k, l]) => `<a href="#/fees${k ? "/" + k : ""}" class="${k === active ? "on" : ""}">${l}</a>`).join("")}</div>`;
const monthPicker = (m) => `<div class="row" style="gap:4px"><a class="btn sm" data-m="${shiftMonth(m, -1)}">${icon("chevl")}</a><input type="month" class="input" id="month" value="${m}" style="width:auto"><a class="btn sm" data-m="${shiftMonth(m, 1)}">${icon("chev")}</a></div>`;
const STATUS_TONE = { paid: "paid", partial: "partial", unpaid: "unpaid", overdue: "overdue", cancelled: "cancelled" };

route("/fees", async ({ el, query }) => {
  const month = query.month || thisMonth();
  const d = await api(`/fees/summary?month=${month}`);
  el.innerHTML = head("", "Money actually received vs. billed — no guesswork.") + `
    <div class="row wrap" style="gap:10px;margin-bottom:16px">${monthPicker(month)}</div>
    ${!d.vouchers ? `<a class="notice-bar" href="#/fees/vouchers?month=${month}" style="margin-bottom:16px">${icon("receipt")}<div class="grow">No vouchers for ${monthLabel(month)} yet.</div><span class="btn sm gold">Generate vouchers</span></a>` : ""}
    <div class="grid g4">${kpi({ label: `Billed for ${monthLabel(month)}`, value: money(d.billed), sub: `${num(d.vouchers)} vouchers`, ic: "receipt" })}
      ${kpi({ label: "Received in the month", value: money(d.collected), sub: "all receipts, any voucher", ic: "wallet", tone: "gold" })}
      ${kpi({ label: "Recovery of this month", value: pctf(d.recovery), sub: `${money(d.billed_paid)} paid of ${money(d.billed)}`, ic: "trend" })}
      ${kpi({ label: "Overdue (all months)", value: money(d.overdue), sub: `<a href="#/fees/defaulters">see defaulters</a>`, ic: "alert", tone: "soft" })}</div>
    <div class="grid g-main mt"><div class="stack">
      <div class="card"><div class="card-head"><h3>Billed vs. received</h3><small>6 months</small></div>${barChart(d.trend.map((t) => ({ label: monthLabel(t.period).slice(0, 3), value: t.collected })), { fmt: money, gold: true })}</div>
      <div class="card flush"><div class="card-head"><h3>By class · ${monthLabel(month)}</h3></div>${table([{ key: "class", label: "Class" }, { key: "vouchers", label: "Vouchers", num: true }, { label: "Billed", num: true, render: (r) => money(r.billed) }, { label: "Paid", num: true, render: (r) => money(r.paid) }, { label: "Recovery", render: (r) => `<div class="row" style="gap:8px"><div style="width:90px">${(() => { const v = r.rate ?? 0; return `<div class="bar ${v < 60 ? "red" : ""}"><i style="width:${v}%"></i></div>`; })()}</div><b>${r.rate ?? 0}%</b></div>` }], d.by_class, { emptyText: "No vouchers this month." })}</div></div>
    <div class="stack"><div class="card"><div class="card-head"><h3>Recovery</h3></div><div class="row" style="gap:18px">${ring(d.recovery)}<div class="grow"><small class="muted">Outstanding overall</small><div class="kpi"><div class="val" style="font-size:22px">${money(d.outstanding)}</div></div></div></div></div>
      <div class="card"><div class="card-head"><h3>How families paid</h3></div>${Object.keys(d.by_method).length ? `<div class="list">${Object.entries(d.by_method).sort((a, b) => b[1] - a[1]).map(([k, v]) => `<div class="li"><b class="grow">${e(k)}</b><span class="mono">${money(v)}</span><small style="width:44px;text-align:right">${Math.round((v * 100) / (d.collected || 1))}%</small></div>`).join("")}</div>` : empty("No payments yet")}</div></div></div>`;
  bindMonth(el, (m) => `#/fees?month=${m}`);
}, { roles: ["principal", "accountant"] });

function bindMonth(el, url) {
  on(el, "click", "[data-m]", (ev, b) => go(url(b.dataset.m)));
  $("#month", el)?.addEventListener("change", (ev) => ev.target.value && go(url(ev.target.value)));
}

// ───────── receive fee ─────────
route("/fees/collect", ({ el }) => collect(el, null), { roles: ["principal", "accountant"] });
route("/fees/collect/:sid", ({ el, params }) => collect(el, params.sid), { roles: ["principal", "accountant"] });

async function collect(el, sid) {
  el.innerHTML = head("collect") + `<div class="card" style="position:relative"><label class="field"><span>Find the student</span>
      <input class="input" id="find" placeholder="Type a name, admission no., phone or voucher no. and press Enter" style="height:52px;font-size:16px" autocomplete="off"></label><div id="hits" class="list"></div></div><div id="acct" class="mt"></div>`;
  const find = $("#find"), hits = $("#hits");
  const search = debounce(async () => {
    const q = find.value.trim(); if (q.length < 2) { hits.innerHTML = ""; return; }
    const r = await api(`/students?q=${encodeURIComponent(q)}&status=all&limit=8&sort=due`).catch(() => ({ items: [] }));
    hits.innerHTML = r.items.map((s, i) => `<a class="li ${i === 0 ? "first" : ""}" href="#/fees/collect/${s.id}"><div class="who grow">${avatar(s.name, s.photo)}<div><b>${e(s.name)}</b><small>${e(s.section)} · ${e(s.admission_no)}${s.father_name ? " · s/o " + e(s.father_name) : ""}</small></div></div>${s.due ? `<b style="color:var(--red)">${money(s.due)}</b>` : `<small class="muted">nothing due</small>`}</a>`).join("") || `<div class="li muted">No student found.</div>`;
  }, 200);
  find.addEventListener("input", search);
  find.addEventListener("keydown", (ev) => { if (ev.key === "Enter") { ev.preventDefault(); const a = $("a.li", hits); if (a) go(a.getAttribute("href")); } });
  if (!sid) { find.focus(); return; }
  await accountPanel($("#acct"), sid, true);
}

export async function feesPanel(T, sid) { return accountPanel(T, sid, isRole("principal", "accountant")); }

async function accountPanel(box, sid, canCollect) {
  const a = await api(`/fees/student/${sid}`);
  const open = a.invoices.filter((i) => i.balance > 0);
  const st = a.student;
  box.innerHTML = `<div class="grid g-main"><div class="stack">
    <div class="card"><div class="row between wrap"><div class="who">${avatar(st.name)}<div><b style="font-size:16px"><a href="#/students/${st.id}">${e(st.name)}</a></b><small>${e(st.section || st.status)} · ${e(st.admission_no)}${st.father_name ? " · s/o " + e(st.father_name) : ""}</small></div></div>
      <div style="text-align:right"><small class="muted">Total due</small><div class="kpi"><div class="val" style="color:${a.balance ? "var(--red)" : "var(--ok)"}">${money(a.balance)}</div></div>${a.overdue ? `<small class="trend-down">${money(a.overdue)} overdue</small>` : ""}</div></div></div>
    <div class="card flush"><div class="card-head"><h3>Vouchers</h3><small>${open.length} open</small></div>${table([
      ...(canCollect ? [{ label: "", render: (i) => i.balance > 0 ? `<input type="checkbox" class="pick-inv" value="${i.id}" data-bal="${i.balance}" checked style="width:18px;height:18px;accent-color:var(--green-700)">` : "" }] : []),
      { label: "Voucher", render: (i) => `<b>${e(i.title)}</b><br><small class="muted">${e(i.number)} · due ${fdate(i.due_date)}</small>` },
      { label: "Amount", num: true, render: (i) => money(i.total) }, { label: "Paid", num: true, render: (i) => money(i.paid) },
      { label: "Balance", num: true, render: (i) => i.balance ? `<b>${money(i.balance)}</b>` : "—" }, { label: "Status", render: (i) => badge(i.status, STATUS_TONE[i.status]) },
      { label: "", render: (i) => `<a class="btn sm" href="#/print/challan?ids=${i.id}" target="_blank" title="Print voucher">${icon("printer")}</a>${isRole("principal") && !i.cancelled ? ` <button class="btn sm" data-adj="${i.id}" title="Adjust">${icon("edit")}</button>` : ""}` }],
      a.invoices, { emptyText: "No vouchers yet." })}</div>
    <div class="card flush"><div class="card-head"><h3>Receipts</h3></div>${table([{ label: "Receipt", render: (r) => `<b>${e(r.receipt_no)}</b><br><small class="muted">${fdate(r.on)} · ${e(r.method)}</small>` }, { label: "For", render: (r) => e([...new Set(r.items)].join(", ")) },
      { label: "Amount", num: true, render: (r) => r.voided ? `<s>${money(r.amount)}</s> ${badge("void", "red")}` : `<b>${money(r.amount)}</b>` }, { label: "", render: (r) => `<a class="btn sm" href="#/print/receipt/${encodeURIComponent(r.receipt_no)}" target="_blank">${icon("printer")}</a>${isRole("principal") && !r.voided ? ` <button class="btn sm danger" data-void="${e(r.receipt_no)}">Void</button>` : ""}` }], a.receipts, { emptyText: "No payments yet." })}</div></div>
    ${canCollect ? `<div class="stack"><div class="card" style="position:sticky;top:90px"><h3>Receive payment</h3>${open.length ? `<form id="pay" class="stack mt" novalidate>
      <label class="field"><span>Amount (Rs)</span><input class="input" name="amount" type="number" inputmode="numeric" min="1" style="height:54px;font-size:22px;font-weight:800" required><small class="hint" id="alloc"></small></label>
      <div class="seg" id="methods">${a.methods.slice(0, 5).map((m, i) => `<button type="button" data-v="${m}" class="${i === 0 ? "on" : ""}">${m}</button>`).join("")}</div>
      <label class="field"><span>Reference (optional)</span><input class="input" name="reference" placeholder="Bank slip / transaction ID"></label>
      <label class="field"><span>Date received</span><input class="input" name="on" type="date" value="${today()}" max="${today()}"></label>
      <button class="btn gold lg block" id="pay-btn">${icon("check")} Receive & print receipt</button></form>` : `<div class="notice-bar green mt">${icon("check")} Nothing due. All clear!</div>`}</div></div>` : ""}</div>`;
  const form = $("#pay", box);
  if (form) {
    let method = a.methods[0];
    const picked = () => $$(".pick-inv", box).filter((x) => x.checked);
    const due = () => picked().reduce((s, x) => s + Number(x.dataset.bal), 0);
    const hint = () => { const v = Number(form.amount.value) || 0, d = due(); $("#alloc").innerHTML = !picked().length ? "Select at least one voucher." : v > d ? `<span style="color:var(--red)">More than the ${money(d)} selected.</span>` : v && v < d ? `Part payment — ${money(d - v)} will remain due. Oldest voucher is paid first.` : `Clears the selected vouchers.`; };
    form.amount.value = due(); hint();
    form.amount.addEventListener("input", hint);
    on(box, "change", ".pick-inv", () => { form.amount.value = due(); hint(); });
    on(form, "click", "[data-v]", (ev, b) => { method = b.dataset.v; $$("[data-v]", form).forEach((x) => x.classList.toggle("on", x === b)); });
    form.addEventListener("submit", (ev) => ev.preventDefault());
    $("#pay-btn", box).onclick = (ev) => {
      ev.preventDefault();
      const amount = Number(form.amount.value);
      if (!amount || amount < 1) return toast("Enter the amount received.", "error");
      if (!picked().length) return toast("Select at least one voucher.", "error");
      if (amount > due()) return toast("Amount is more than what's due on the selected vouchers.", "error");
      busy(ev.currentTarget, async () => {
        const r = await api("/fees/collect", { method: "POST", body: { student_id: Number(sid), amount, method, reference: form.reference.value.trim(), on: form.on.value || null, invoice_ids: picked().map((x) => Number(x.value)) } });
        const m = modal({ title: "Payment received", sub: `Receipt <b>${e(r.receipt_no)}</b> · ${money(r.total)} from ${e(r.student.name)}`,
          body: `<div class="notice-bar green">${icon("check")}<div>${r.balance_after ? `Remaining due: <b>${money(r.balance_after)}</b>` : "<b>All dues cleared.</b> JazakAllah khair!"}</div></div>`,
          foot: `<a class="btn" href="#/fees/collect">Next student</a><a class="btn primary" href="#/print/receipt/${encodeURIComponent(r.receipt_no)}" target="_blank">${icon("printer")} Print receipt</a>` });
        on(m.el, "click", "a", () => m.close());
        accountPanel(box, sid, canCollect);
      });
    };
    setTimeout(() => form.amount.select(), 50);
  }
  on(box, "click", "[data-void]", async (ev, b) => {
    const reason = await confirmBox("The voucher becomes due again. This is recorded in the audit log.", { title: `Void receipt ${b.dataset.void}?`, ok: "Void receipt", danger: true, input: "Reason" });
    if (!reason) return;
    await api(`/receipts/${encodeURIComponent(b.dataset.void)}/void`, { method: "POST", body: { reason } }); toast("Receipt voided."); accountPanel(box, sid, canCollect);
  });
  on(box, "click", "[data-adj]", (ev, b) => formModal({ title: "Adjust voucher", sub: "Add a discount (negative) or extra charge (positive).", fields: [{ name: "label", label: "Description", required: true, placeholder: "e.g. Waiver approved by principal" }, { name: "amount", label: "Amount (Rs)", type: "number", required: true, hint: "Use a minus sign for a discount, e.g. -500" }],
    submit: async (v) => { await api(`/invoices/${b.dataset.adj}/adjust`, { method: "POST", body: v }); toast("Voucher adjusted."); accountPanel(box, sid, canCollect); } }));
}

// ───────── vouchers ─────────
route("/fees/vouchers", async ({ el, query }) => {
  const month = query.month || thisMonth(), status = query.status || "", sec = query.section || "";
  const d = await api(`/invoices?period=${month}&status=${status}&section_id=${sec}&limit=300`);
  el.innerHTML = head("vouchers") + `<div class="row wrap" style="gap:10px;margin-bottom:16px">${monthPicker(month)}
      <select class="input" id="sec" style="width:auto">${sectionOptions(sec, { all: true })}</select>
      <select class="input" id="st" style="width:auto">${[["", "All"], ["open", "Unpaid"], ["overdue", "Overdue"], ["paid", "Paid"], ["cancelled", "Cancelled"]].map(([v, l]) => `<option value="${v}" ${v === status ? "selected" : ""}>${l}</option>`).join("")}</select>
      <div class="grow"></div><button class="btn primary" id="gen">${icon("sparkle")} Generate ${monthLabel(month).split(" ")[0]} vouchers</button>
      <button class="btn" id="charge">${icon("plus")} One-off charge</button>${d.total ? `<a class="btn" href="#/print/challan?period=${month}${sec ? `&section=${sec}` : ""}" target="_blank">${icon("printer")} Print challans</a>` : ""}${isRole("principal") && state.me.school ? `<button class="btn" id="late">${icon("clock")} Apply late fines</button>` : ""}</div>
    <div class="grid g3" style="margin-bottom:16px">${kpi({ label: "Vouchers", value: num(d.total), ic: "receipt" })}${kpi({ label: "Billed", value: money(d.sum_total), ic: "wallet", tone: "gold" })}${kpi({ label: "Paid", value: money(d.sum_paid), sub: d.sum_total ? `${Math.round((d.sum_paid * 100) / d.sum_total)}% recovered` : "", ic: "check", tone: "soft" })}</div>
    <div class="card flush">${d.items.length ? table([{ label: "Student", render: (i) => `<b>${e(i.student)}</b><br><small class="muted">${e(i.section)} · ${e(i.admission_no)}</small>` }, { label: "Voucher", render: (i) => `${e(i.number)}<br><small class="muted">due ${fdate(i.due_date)}</small>` },
      { label: "Amount", num: true, render: (i) => money(i.total) }, { label: "Balance", num: true, render: (i) => i.balance ? `<b>${money(i.balance)}</b>` : "—" }, { label: "Status", render: (i) => badge(i.status, STATUS_TONE[i.status]) }],
      d.items, { click: (i) => `#/fees/collect/${i.student_id}` }) + (d.total > d.items.length ? `<div class="more-row muted">Showing ${d.items.length} of ${d.total}. Filter by class to see the rest.</div>` : "")
      : empty(`No vouchers for ${monthLabel(month)}`, "Generate them in one click — every active student, correct fees, concessions and sibling discounts applied.", `<button class="btn primary" onclick="document.getElementById('gen').click()">${icon("sparkle")} Generate vouchers</button>`, "receipt")}</div>`;
  bindRowLinks(el);
  bindMonth(el, (m) => `#/fees/vouchers?month=${m}`);
  $("#sec").onchange = (ev) => go(`#/fees/vouchers?month=${month}&status=${status}&section=${ev.target.value}`);
  $("#st").onchange = (ev) => go(`#/fees/vouchers?month=${month}&section=${sec}&status=${ev.target.value}`);
  $("#gen").onclick = (ev) => busy(ev.currentTarget, async () => {
    const p = await api("/fees/generate", { method: "POST", body: { period: month } });
    const m = modal({ title: `Generate vouchers · ${p.label}`, sub: `Due date ${fdate(p.due_date)}`,
      body: p.to_create ? `<div class="grid g2">${kpi({ label: "New vouchers", value: num(p.to_create), ic: "receipt" })}${kpi({ label: "Total", value: money(p.total_amount), ic: "wallet", tone: "gold" })}</div>
        <p class="muted mt">${p.already_billed ? `${p.already_billed} students already have a voucher for this month and are skipped. ` : ""}${p.skipped_free ? `${p.skipped_free} fully-concessioned students skipped.` : ""}</p>
        <div class="mt"><small class="muted">Example</small>${p.sample.map((s) => `<div class="card mt-s" style="padding:12px 14px"><div class="row between"><b>${e(s.name)}</b><small>${e(s.section)}</small></div>${s.lines.map((l) => `<div class="row between" style="font-size:13px"><span>${e(l.label)}</span><span class="mono">${money(l.amount)}</span></div>`).join("")}<div class="row between" style="border-top:1px solid var(--line);margin-top:6px;padding-top:6px"><b>Total</b><b class="mono">${money(s.total)}</b></div></div>`).join("")}</div>`
        : `<div class="notice-bar green">${icon("check")} Every active student already has a voucher for ${e(p.label)}.</div>`,
      foot: p.to_create ? `<button class="btn" data-close>Cancel</button><button class="btn primary" id="go">${icon("check")} Create ${num(p.to_create)} vouchers</button>` : `<button class="btn primary" data-close>OK</button>` });
    $("#go", m.el)?.addEventListener("click", (ev2) => busy(ev2.target, async () => { const r = await api("/fees/generate", { method: "POST", body: { period: month, commit: true } }); m.close(); toast(`${r.created} vouchers created.`); go(`#/fees/vouchers?month=${month}`); }));
  });
  $("#charge").onclick = () => {
    const cls = state.structure.classes;
    formModal({ title: "One-off charge", sub: "Exam fee, annual charges, trip — billed to whole classes.", columns: 1,
      fields: [{ name: "label", label: "Charge", required: true, placeholder: "Exam fee" }, { name: "amount", label: "Amount per student (Rs)", type: "number", required: true, min: 1 }, { name: "due_date", label: "Due date", type: "date", required: true, value: today() },
        { name: "classes", label: "Classes", type: "html", html: `<div class="field"><span>Classes</span><div class="row wrap" style="gap:10px">${cls.map((c) => `<label class="check"><input type="checkbox" value="${c.id}"> ${e(c.name)}</label>`).join("")}</div></div>` }],
      ok: "Create charges", submit: async (v, form) => {
        const class_ids = $$(".check input", form).filter((x) => x.checked).map((x) => Number(x.value));
        if (!class_ids.length) { toast("Choose at least one class.", "error"); return false; }
        const p = await api("/fees/charge", { method: "POST", body: { ...v, class_ids } });
        if (!(await confirmBox(`${p.to_create} students will be charged ${money(v.amount)} — ${money(p.total_amount)} in total.`, { title: "Create these charges?", ok: "Create" }))) return false;
        const r = await api("/fees/charge", { method: "POST", body: { ...v, class_ids, commit: true } }); toast(`${r.created} vouchers created.`);
      } });
  };
  $("#late")?.addEventListener("click", async () => {
    if (!(await confirmBox("A late fine (set in Settings) is added once to every overdue monthly voucher.", { title: "Apply late fines?", ok: "Apply" }))) return;
    const r = await api("/fees/late-fees", { method: "POST" }); toast(`Fine added to ${r.applied} vouchers (${money(r.amount)}).`); go(location.hash);
  });
}, { roles: ["principal", "accountant"] });

// ───────── defaulters ─────────
route("/fees/defaulters", async ({ el, query }) => {
  const min = query.min || 1, months = query.months || 1;
  const d = await api(`/fees/defaulters?min_due=${min}&min_months=${months}${query.section ? `&section_id=${query.section}` : ""}`);
  const wa = (r) => `https://wa.me/92${(r.phone || "").replace(/\D/g, "").replace(/^0/, "")}?text=${encodeURIComponent(`Assalam o Alaikum. A gentle reminder that ${money(r.due)} fee for ${r.name} is pending since ${fdate(r.oldest_due)}. Please clear it at your earliest. JazakAllah. — ${state.me.school.name}`)}`;
  el.innerHTML = head("defaulters") + `<div class="row wrap" style="gap:10px;margin-bottom:16px">
      <select class="input" id="sec" style="width:auto">${sectionOptions(query.section, { all: true })}</select>
      <select class="input" id="months" style="width:auto">${[[1, "1+ overdue voucher"], [2, "2+ overdue"], [3, "3+ overdue"]].map(([v, l]) => `<option value="${v}" ${String(v) === String(months) ? "selected" : ""}>${l}</option>`).join("")}</select>
      <input class="input" id="min" type="number" placeholder="Min. amount" value="${min > 1 ? min : ""}" style="width:150px"><div class="grow"></div><button class="btn" onclick="window.print()">${icon("printer")} Print list</button><a class="btn" href="#/print/defaulter-letters?min=${min}&months=${months}${query.section ? `&section=${query.section}` : ""}" target="_blank">${icon("file")} Print letters to parents</a></div>
    <div class="grid g3" style="margin-bottom:16px">${kpi({ label: "Families with overdue fees", value: num(d.count), ic: "users" })}${kpi({ label: "Total overdue", value: money(d.total_due), ic: "alert", tone: "gold" })}${kpi({ label: "Average", value: money(d.count ? d.total_due / d.count : 0), ic: "wallet", tone: "soft" })}</div>
    <div class="card flush">${table([{ label: "Student", render: (r) => `<b>${e(r.name)}</b><br><small class="muted">${e(r.section)} · ${e(r.admission_no)}${r.status !== "active" ? " · " + e(r.status) : ""}</small>` },
      { label: "Overdue", num: true, render: (r) => `<b style="color:var(--red)">${money(r.due)}</b><br><small class="muted">${r.vouchers} voucher${r.vouchers > 1 ? "s" : ""}</small>` },
      { label: "Since", render: (r) => `${fdate(r.oldest_due)}<br><small class="muted">${r.days_overdue} days</small>` }, { label: "Last paid", render: (r) => r.last_paid ? fdate(r.last_paid) : badge("never", "red") },
      { label: "", render: (r) => `<div class="row" style="gap:6px;justify-content:flex-end">${r.phone ? `<a class="btn sm" href="tel:${e(r.phone)}">${icon("phone")}</a><a class="btn sm" target="_blank" rel="noopener" href="${wa(r)}">WhatsApp</a>` : ""}<a class="btn sm gold" href="#/fees/collect/${r.id}">Collect</a></div>` }],
      d.items, { emptyText: "No overdue fees. MashaAllah!" })}</div>`;
  const apply = () => go(`#/fees/defaulters?min=${$("#min").value || 1}&months=${$("#months").value}&section=${$("#sec").value}`);
  $("#sec").onchange = apply; $("#months").onchange = apply; $("#min").addEventListener("change", apply);
}, { roles: ["principal", "accountant"] });

// ───────── day book ─────────
route("/fees/daybook", async ({ el, query }) => {
  const day = query.date || today();
  const d = await api(`/fees/daybook?on=${day}`);
  el.innerHTML = head("daybook", "Every receipt for the day — reconcile the cash drawer in seconds.") + `<div class="row wrap" style="gap:10px;margin-bottom:16px"><input type="date" class="input" id="day" value="${day}" max="${today()}" style="width:auto"><div class="grow"></div><button class="btn" onclick="window.print()">${icon("printer")} Print</button></div>
    <div class="grid g4" style="margin-bottom:16px">${kpi({ label: `Received ${day === today() ? "today" : fday(day)}`, value: money(d.total), sub: `${d.receipts.filter((r) => !r.voided).length} receipts`, ic: "wallet", tone: "gold" })}
      ${Object.entries(d.by_method).slice(0, 3).map(([k, v]) => kpi({ label: k, value: money(v), ic: k === "Cash" ? "wallet" : "receipt", tone: "soft" })).join("")}</div>
    <div class="card flush">${table([{ key: "time", label: "Time" }, { label: "Receipt", render: (r) => `<a href="#/print/receipt/${encodeURIComponent(r.receipt_no)}" target="_blank">${e(r.receipt_no)}</a>` }, { label: "Student", render: (r) => `<b>${e(r.student)}</b><br><small class="muted">${e(r.admission_no)}</small>` },
      { key: "method", label: "Method" }, { key: "by", label: "Received by" }, { label: "Amount", num: true, render: (r) => r.voided ? `<s>${money(r.amount)}</s> ${badge("void", "red")}` : `<b>${money(r.amount)}</b>` }], d.receipts,
      { emptyText: "No receipts on this day.", foot: d.receipts.length ? `<td colspan="5">Total</td><td class="num">${money(d.total)}</td>` : "" })}</div>`;
  $("#day").onchange = (ev) => ev.target.value && go(`#/fees/daybook?date=${ev.target.value}`);
}, { roles: ["principal", "accountant"] });

// ───────── fee plan ─────────
route("/fees/plan", async ({ el }) => {
  const heads = await api("/fee-heads");
  const admin = isRole("principal");
  const cls = state.structure.classes;
  el.innerHTML = head("plan", "What every voucher is made of.") + `<div class="grid g2">
    <div class="card flush"><div class="card-head"><div><h3>Monthly tuition by class</h3><p>Change it in Classes & subjects.</p></div>${admin ? `<a class="btn sm" href="#/classes">${icon("edit")} Edit</a>` : ""}</div>${table([{ key: "name", label: "Class" }, { label: "Sections", render: (c) => c.sections.map((s) => s.name).join(", ") }, { label: "Monthly", num: true, render: (c) => `<b>${money(c.tuition_fee)}</b>` }], cls)}</div>
    <div class="card flush"><div class="card-head"><div><h3>Other charges</h3><p>Monthly ones are added to every voucher; one-time ones are charged when needed.</p></div>${admin ? `<button class="btn sm primary" id="add">${icon("plus")} Add</button>` : ""}</div>
      ${table([{ label: "Charge", render: (h) => `<b>${e(h.name)}</b>${h.is_active ? "" : " " + badge("off", "grey")}` }, { label: "Applies to", render: (h) => e(h.class) }, { label: "Type", render: (h) => badge(h.frequency === "monthly" ? "monthly" : "one-time", h.frequency === "monthly" ? "green" : "blue") }, { label: "Amount", num: true, render: (h) => money(h.amount) }, ...(admin ? [{ label: "", render: (h) => `<button class="btn sm" data-h="${h.id}">${icon("edit")}</button>` }] : [])], heads, { emptyText: "No extra charges." })}</div></div>
    <div class="card mt"><h3>Discount rules</h3><div class="row wrap mt-s" style="gap:10px">${badge(`Sibling discount ${state.me.school.sibling_discount || 0}%`, "green")}${badge(`Late fine ${money(state.me.school.late_fee || 0)}`, "amber")}<small class="muted">Per-student concessions are set on the student's profile. The eldest child pays full tuition; younger siblings get the sibling discount automatically.</small></div></div>`;
  const form = (h = {}) => formModal({ title: h.id ? "Edit charge" : "Add charge", fields: [{ name: "name", label: "Name", required: true, value: h.name, placeholder: "Computer lab" }, { name: "amount", label: "Amount (Rs)", type: "number", required: true, min: 1, value: h.amount },
    { name: "frequency", label: "Type", type: "select", options: [["monthly", "Every month"], ["once", "One-time (charge when needed)"]], value: h.frequency || "monthly" }, { name: "class_id", label: "Class", type: "select", placeholder: "All classes", options: cls.map((c) => [c.id, c.name]), value: h.class_id, cast: "int" },
    ...(h.id ? [{ name: "is_active", label: "Active", type: "checkbox", value: h.is_active }] : [])],
    submit: async (v) => { const body = { ...v, class_id: v.class_id ? Number(v.class_id) : null, is_active: v.is_active ?? true }; await api(h.id ? `/fee-heads/${h.id}` : "/fee-heads", { method: h.id ? "PATCH" : "POST", body }); toast("Saved."); go("#/fees/plan"); } });
  $("#add")?.addEventListener("click", () => form());
  on(el, "click", "[data-h]", (ev, b) => form(heads.find((h) => h.id === Number(b.dataset.h))));
}, { roles: ["principal", "accountant"] });


// ───────── yearly fee record ─────────
route("/fees/yearly", async ({ el, query }) => {
  const sec = query.section || state.structure.classes[0]?.sections[0]?.id;
  if (!sec) { el.innerHTML = head("yearly") + empty("No classes yet"); return; }
  const d = await api(`/fees/yearly?section_id=${sec}`);
  const cell = (v) => !v ? `<td style="text-align:center;color:var(--line)">·</td>` : `<td title="${money(v.paid)} of ${money(v.total)}" style="text-align:center"><span class="dotcell ${v.status}">${v.status === "paid" ? "✓" : v.status === "partial" ? "½" : v.status === "overdue" ? "!" : "–"}</span></td>`;
  el.innerHTML = head("yearly", "Every student's fee for every month of the year, on one screen.") + `<div class="row wrap" style="gap:10px;margin-bottom:16px"><select class="input" id="sec" style="width:auto">${sectionOptions(sec)}</select>
      <div class="row wrap" style="gap:6px"><span class="dotcell paid">✓</span><small>paid</small><span class="dotcell partial">½</span><small>part</small><span class="dotcell overdue">!</span><small>overdue</small><span class="dotcell unpaid">–</span><small>not due yet</small></div><div class="grow"></div><button class="btn" onclick="window.print()">${icon("printer")} Print</button></div>
    <div class="grid g3" style="margin-bottom:16px">${kpi({ label: `Billed · ${e(d.section)} · ${e(d.year)}`, value: money(d.totals.billed), ic: "receipt" })}${kpi({ label: "Paid", value: money(d.totals.paid), ic: "check", tone: "gold" })}${kpi({ label: "Due", value: money(d.totals.due), ic: "alert", tone: "soft" })}</div>
    <div class="card flush"><div class="table-wrap"><table class="t" style="font-size:12.5px"><thead><tr><th>Student</th>${d.months.map((m) => `<th style="text-align:center;padding:12px 6px">${m.label}</th>`).join("")}<th class="num">Other</th><th class="num">Paid</th><th class="num">Due</th></tr></thead>
      <tbody>${d.students.map((s) => `<tr class="click" data-href="#/fees/collect/${s.id}"><td style="white-space:nowrap"><b>${e(s.name)}</b><br><small class="muted">${e(s.admission_no)}</small></td>${d.months.map((m) => cell(s.months[m.period])).join("")}
        <td class="num">${s.other.total ? money(s.other.total) : "—"}</td><td class="num">${money(s.paid)}</td><td class="num">${s.due ? `<b style="color:var(--red)">${money(s.due)}</b>` : "—"}</td></tr>`).join("") || `<tr><td colspan="${d.months.length + 4}">${empty("No students")}</td></tr>`}</tbody></table></div></div>`;
  bindRowLinks(el);
  $("#sec").onchange = (ev) => go(`#/fees/yearly?section=${ev.target.value}`);
}, { roles: ["principal", "accountant"] });

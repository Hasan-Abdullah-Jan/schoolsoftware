import { $, api, badge, busy, confirmBox, e, empty, fday, fdate, formModal, go, icon, isRole, modal, on, route, sectionOptions,
  state, table, toast, today, ago, parseDate, MONTHS, iso } from "../core.js";
import { eventsList } from "./home.js";

const AUD = { all: "Everyone", staff: "Staff", students: "Students & families", section: "One class" };

route("/notices", async ({ el, query }) => {
  const tab = query.tab || "notices";
  el.innerHTML = `<div class="page-head"><div><span class="eyebrow">Communication</span><h1>Notices</h1><p>One place for every announcement — with read receipts.</p></div>
    <div class="actions">${isRole("principal", "teacher") && tab === "notices" ? `<button class="btn primary" id="new">${icon("megaphone")} Post notice</button>` : ""}${isRole("principal") && tab === "calendar" ? `<button class="btn primary" id="newev">${icon("plus")} Add to calendar</button>` : ""}</div></div>
    <div class="tabs"><a href="#/notices" class="${tab === "notices" ? "on" : ""}">Notices</a><a href="#/notices?tab=calendar" class="${tab === "calendar" ? "on" : ""}">Calendar</a></div><div id="box"></div>`;
  const box = $("#box");
  if (tab === "calendar") return calendar(box, query);
  const rows = await api("/announcements");
  box.innerHTML = rows.length ? `<div class="stack">${rows.map((a) => `<div class="card ${a.read ? "" : "lift"}" data-id="${a.id}" style="${a.read ? "" : "border-color:var(--gold-300)"}">
      <div class="row between wrap"><div class="row wrap" style="gap:8px">${a.pinned ? badge("pinned", "amber") : ""}${a.urgent ? badge("urgent", "red") : ""}${!a.read ? badge("new", "green") : ""}<small class="muted">${e(a.author)} · ${ago(a.created_at)} · to ${e(a.audience === "section" ? a.section : AUD[a.audience])}</small></div>
        <div class="row" style="gap:6px">${a.reads ? `<button class="btn sm" data-reads="${a.id}">${icon("check")} Read by ${a.reads.read}/${a.reads.of}</button>` : ""}${a.mine || isRole("principal") ? `<button class="btn sm danger" data-del="${a.id}">${icon("trash")}</button>` : ""}</div></div>
      <h2 class="mt-s">${e(a.title)}</h2>${a.body ? `<p class="mt-s" style="white-space:pre-wrap;color:var(--ink-2)">${e(a.body)}</p>` : ""}</div>`).join("")}</div>` : `<div class="card">${empty("No notices yet", "Announcements from the school will appear here.", "", "megaphone")}</div>`;
  // mark visible unread as read
  const unread = rows.filter((a) => !a.read);
  if (unread.length) { Promise.all(unread.map((a) => api(`/announcements/${a.id}/read`, { method: "POST" }))).then(() => import("../app.js").then((m) => m.refreshCounts())).catch(() => {}); }
  on(box, "click", "[data-del]", async (ev, b) => { if (await confirmBox("Everyone will stop seeing it.", { title: "Remove notice?", ok: "Remove", danger: true })) { await api(`/announcements/${b.dataset.del}`, { method: "DELETE" }); go("#/notices"); } });
  on(box, "click", "[data-reads]", async (ev, b) => { const r = await api(`/announcements/${b.dataset.reads}/reads`); modal({ title: "Read by", body: r.length ? table([{ key: "name", label: "Name" }, { key: "role", label: "Role" }, { label: "When", render: (x) => ago(x.at) }], r) : empty("No one has read it yet") }); });
  $("#new")?.addEventListener("click", () => {
    const teacher = isRole("teacher");
    formModal({ title: "Post a notice", columns: 1, fields: [
      ...(teacher ? [] : [{ name: "audience", label: "Send to", type: "select", options: Object.entries(AUD), value: "all" }]),
      { name: "section_id", label: "Class", type: "html", html: `<label class="field" id="secf" ${teacher ? "" : 'style="display:none"'}><span>Class</span><select class="input" name="section_id">${sectionOptions()}</select></label>` },
      { name: "title", label: "Title", required: true }, { name: "body", label: "Message", type: "textarea" },
      ...(teacher ? [] : [{ name: "pinned", label: "Pin to top", type: "checkbox" }, { name: "urgent", label: "Mark as urgent", type: "checkbox" }])],
      ok: "Post", onOpen: (f) => { f.elements.audience?.addEventListener("change", (ev) => ($("#secf", f).style.display = ev.target.value === "section" ? "" : "none")); },
      submit: async (v, f) => { const audience = teacher ? "section" : v.audience; await api("/announcements", { method: "POST", body: { ...v, audience, section_id: audience === "section" ? Number(f.elements.section_id.value) : null } }); toast("Notice posted."); go("#/notices"); } });
  });
});

async function calendar(box, query) {
  const month = query.month || today().slice(0, 7);
  const [y, mo] = month.split("-").map(Number);
  const start = `${month}-01`, end = iso(new Date(y, mo, 0));
  const evs = await api(`/events?start=${start}&end=${end}`);
  const upcoming = await api(`/events?start=${today()}&end=${iso(new Date(Date.now() + 120 * 864e5))}`);
  const days = new Date(y, mo, 0).getDate(), pad = (new Date(y, mo - 1, 1).getDay() + 6) % 7;
  const on_ = (d) => evs.filter((x) => x.start <= d && x.end >= d);
  const prev = `${mo === 1 ? y - 1 : y}-${String(mo === 1 ? 12 : mo - 1).padStart(2, "0")}`, next = `${mo === 12 ? y + 1 : y}-${String(mo === 12 ? 1 : mo + 1).padStart(2, "0")}`;
  const tone = { holiday: "var(--ok)", exam: "var(--amber)", event: "var(--blue)", meeting: "var(--gold-700)" };
  box.innerHTML = `<div class="grid g-main"><div class="card"><div class="card-head"><a class="btn sm" href="#/notices?tab=calendar&month=${prev}">${icon("chevl")}</a><h3>${MONTHS[mo - 1]} ${y}</h3><a class="btn sm" href="#/notices?tab=calendar&month=${next}">${icon("chev")}</a></div>
    <div class="cal">${["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"].map((x) => `<div class="hd">${x}</div>`).join("")}${Array(pad).fill('<div class="d out"></div>').join("")}
      ${Array.from({ length: days }, (_, i) => { const d = `${month}-${String(i + 1).padStart(2, "0")}`; const list = on_(d); return `<div class="d ${list.some((x) => x.kind === "holiday") ? "hol" : ""}" style="display:flex;flex-direction:column;gap:2px;${d === today() ? "border-color:var(--gold-500);box-shadow:0 0 0 2px rgba(217,184,103,.3)" : ""}" title="${e(list.map((x) => x.title).join(", "))}"><span>${i + 1}</span><span style="display:flex;gap:2px">${list.slice(0, 3).map((x) => `<i style="width:6px;height:6px;border-radius:50%;background:${tone[x.kind]}"></i>`).join("")}</span></div>`; }).join("")}</div>
    <div class="row wrap mt" style="gap:8px">${badge("holiday", "green")}${badge("exam", "amber")}${badge("event", "blue")}${badge("meeting")}</div></div>
    <div class="card"><h3>Upcoming</h3><div class="mt-s">${eventsList(upcoming)}</div>${isRole("principal") && upcoming.length ? `<div class="list mt">${upcoming.map((x) => `<div class="row between li"><small>${e(x.title)}</small><button class="btn sm danger" data-delev="${x.id}">${icon("trash")}</button></div>`).join("")}</div>` : ""}</div></div>`;
  on(box, "click", "[data-delev]", async (ev, b) => { if (await confirmBox("Remove from the calendar?", { title: "Remove event?", ok: "Remove", danger: true })) { await api(`/events/${b.dataset.delev}`, { method: "DELETE" }); go(location.hash); } });
  $("#newev")?.addEventListener("click", () => formModal({ title: "Add to calendar", fields: [{ name: "title", label: "Title", required: true, full: true }, { name: "kind", label: "Type", type: "select", options: [["holiday", "Holiday (no attendance)"], ["exam", "Exam"], ["event", "Event"], ["meeting", "Meeting / PTM"]], value: "event" },
    { name: "start", label: "From", type: "date", required: true, value: today() }, { name: "end", label: "To (optional)", type: "date" }],
    submit: async (v) => { await api("/events", { method: "POST", body: v }); toast("Added."); go(`#/notices?tab=calendar&month=${v.start.slice(0, 7)}`); } }));
}

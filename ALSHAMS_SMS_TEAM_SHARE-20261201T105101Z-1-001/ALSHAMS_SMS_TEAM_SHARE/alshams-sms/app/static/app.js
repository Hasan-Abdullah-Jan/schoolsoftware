/**
 * ALSHAMS SCHOOL MANAGEMENT SYSTEM — ADMIN ONLY CLIENT
 */

const STATE = {
  token: localStorage.getItem("alshams_token") || null,
  activeTab: "dashboard",
  classes: [],
  schoolProfile: null,
  currency: "Rs.",
};

// ==========================================================================
// API HELPER
// ==========================================================================

async function api(url, options = {}) {
  const headers = options.headers || {};
  if (STATE.token) {
    headers["Authorization"] = `Bearer ${STATE.token}`;
  }
  if (options.body && !(options.body instanceof FormData)) {
    headers["Content-Type"] = "application/json";
  }

  const method = (options.method || "GET").toUpperCase();
  loadingStart();
  let response;
  try {
    // A short network hiccup (Wi-Fi blip, server still starting) should not show an error.
    // Only reads are retried: a save (POST/PUT/DELETE) might have reached the server already,
    // and retrying it could record a payment twice.
    const attempts = method === "GET" ? 4 : 1;
    for (let i = 1; ; i++) {
      try {
        response = await fetch(url, { ...options, headers });
        break;
      } catch (_) {
        if (i >= attempts) {
          const msg = "Cannot reach AlShams. Check that the black AlShams window is open (if it is not, start AlShams from the desktop icon), then press F5.";
          toast(msg, "error", 12000);
          throw new Error(msg);
        }
        await new Promise((r) => setTimeout(r, 1500));
      }
    }
  } finally {
    loadingEnd();
  }
  if (response.status === 401) {
    handleLogout();
    throw new Error("Session expired. Please log in again.");
  }
  if (!response.ok) {
    let detail = null;
    try {
      detail = (await response.json()).detail;
    } catch (_) {}
    const msg = friendlyErrorMessage(response.status, detail);
    // Screens that fail to LOAD used to just show an empty table; tell the user instead.
    if (method === "GET" && response.status >= 500) toast(msg, "error", 9000);
    throw new Error(msg);
  }
  // Deletes answer "204 No Content" (empty body); response.json() threw "Unexpected end of JSON input".
  if (response.status === 204) return null;
  const text = await response.text();
  return text ? JSON.parse(text) : null;
}

/**
 * Download a file (CSV export, backup) from the server WITH the login token.
 * Plain links / window.location can't send the token, so the server answered
 * "Not authenticated" and the whole screen was replaced by that message.
 */
async function downloadFile(url, fallbackName = "download") {
  loadingStart();
  try {
    let res;
    try {
      res = await fetch(url, { headers: STATE.token ? { Authorization: `Bearer ${STATE.token}` } : {} });
    } catch (_) {
      toast("Cannot reach AlShams. Check that the black AlShams window is open, then press F5.", "error", 9000);
      return;
    }
    if (res.status === 401) { handleLogout(); return; }
    if (!res.ok) {
      let detail = null;
      try { detail = (await res.json()).detail; } catch (_) {}
      toast("Download failed: " + escapeHtml(friendlyErrorMessage(res.status, detail)), "error", 9000);
      return;
    }
    const cd = res.headers.get("Content-Disposition") || "";
    const m = cd.match(/filename\*?=(?:UTF-8'')?"?([^";]+)"?/i);
    const name = m ? decodeURIComponent(m[1]) : fallbackName;
    const blob = await res.blob();
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = name;
    document.body.appendChild(a);
    a.click();
    setTimeout(() => { URL.revokeObjectURL(a.href); a.remove(); }, 2000);
    toast(`Downloaded <strong>${escapeHtml(name)}</strong> (see your Downloads folder).`, "success", 6000);
  } finally {
    loadingEnd();
  }
}

/** Turn server errors into sentences office staff can act on. */
function friendlyErrorMessage(status, detail) {
  if (Array.isArray(detail)) {
    // FastAPI validation errors: [{loc:["body","parent_phone"], msg:"..."}]
    const fields = [...new Set(detail.map((d) => {
      const loc = Array.isArray(d.loc) ? d.loc[d.loc.length - 1] : "";
      return String(loc).replace(/_/g, " ").replace(/\b\w/g, (c) => c.toUpperCase());
    }).filter(Boolean))];
    return fields.length
      ? `Please check these fields: ${fields.join(", ")}`
      : "Some information is missing or not in the right format.";
  }
  if (typeof detail === "string" && detail) return detail;
  if (status === 403) return "You don't have permission to do this. Please ask the administrator.";
  if (status === 404) return "This record was not found. It may have been deleted — please refresh.";
  if (status >= 500) return "Something went wrong on the server. Please try again; if it keeps happening, restart the AlShams program.";
  return "Something went wrong. Please try again.";
}

// Thin progress bar at the top of the screen while anything is loading/saving.
let LOADING_COUNT = 0;
let LOADING_TIMER = null;
function loadingStart() {
  LOADING_COUNT++;
  if (LOADING_COUNT === 1) {
    LOADING_TIMER = setTimeout(() => {
      document.getElementById("global-loading-bar")?.classList.add("active");
      document.body.classList.add("is-loading");
    }, 250);
  }
}
function loadingEnd() {
  LOADING_COUNT = Math.max(0, LOADING_COUNT - 1);
  if (LOADING_COUNT === 0) {
    clearTimeout(LOADING_TIMER);
    document.getElementById("global-loading-bar")?.classList.remove("active");
    document.body.classList.remove("is-loading");
  }
}

/**
 * Server timestamps (created_at, promoted_at...) are UTC without a time-zone marker.
 * Show them in this computer's local time: withTime=true -> "07-Nov-2026 12:53 PM".
 */
function fmtServerTime(v, withTime = true) {
  if (!v) return "—";
  const iso = /[zZ]|[+-]\d\d:?\d\d$/.test(v) ? v : String(v).replace(" ", "T") + "Z";
  const d = new Date(iso);
  if (isNaN(d)) return String(v);
  const date = d.toLocaleDateString("en-GB", { day: "2-digit", month: "short", year: "numeric" }).replace(/ /g, "-");
  return withTime ? `${date} ${d.toLocaleTimeString("en-US", { hour: "2-digit", minute: "2-digit" })}` : date;
}

/** Today's date as YYYY-MM-DD in the computer's own time zone (not UTC). */
function todayLocal() {
  const d = new Date();
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
}

// ==========================================================================
// TOAST NOTIFICATIONS
// ==========================================================================

const TOAST_ICONS = {
  success: '<svg viewBox="0 0 20 20" fill="currentColor"><path fill-rule="evenodd" d="M10 18a8 8 0 100-16 8 8 0 000 16zm3.707-9.293a1 1 0 00-1.414-1.414L9 10.586 7.707 9.293a1 1 0 00-1.414 1.414l2 2a1 1 0 001.414 0l4-4z" clip-rule="evenodd"/></svg>',
  error: '<svg viewBox="0 0 20 20" fill="currentColor"><path fill-rule="evenodd" d="M18 10a8 8 0 11-16 0 8 8 0 0116 0zm-7-4a1 1 0 11-2 0 1 1 0 012 0zM9 9a1 1 0 000 2v3a1 1 0 001 1h1a1 1 0 100-2v-3a1 1 0 00-1-1H9z" clip-rule="evenodd"/></svg>',
  info: '<svg viewBox="0 0 20 20" fill="currentColor"><path fill-rule="evenodd" d="M18 10a8 8 0 11-16 0 8 8 0 0116 0zm-7-4a1 1 0 11-2 0 1 1 0 012 0zM9 9a1 1 0 000 2v3a1 1 0 001 1h1a1 1 0 100-2v-3a1 1 0 00-1-1H9z" clip-rule="evenodd"/></svg>',
  warning: '<svg viewBox="0 0 20 20" fill="currentColor"><path fill-rule="evenodd" d="M8.257 3.099c.765-1.36 2.722-1.36 3.486 0l5.58 9.92c.75 1.334-.213 2.98-1.742 2.98H4.42c-1.53 0-2.493-1.646-1.743-2.98l5.58-9.92zM11 13a1 1 0 11-2 0 1 1 0 012 0zm-1-8a1 1 0 00-1 1v3a1 1 0 002 0V6a1 1 0 00-1-1z" clip-rule="evenodd"/></svg>',
};

function toast(message, type = "info", duration = 4500) {
  const container = document.getElementById("toast-container");
  if (!container) {
    console.log(`[${type}] ${message}`);
    return;
  }
  // Don't stack the same message twice (e.g. a load error reported by api() and by the screen).
  const plain = String(message).replace(/<[^>]*>/g, "");
  for (const existing of container.querySelectorAll(".toast")) {
    const prev = existing.dataset.msg || "";
    if (prev && (prev.includes(plain) || plain.includes(prev))) return;
  }
  const el = document.createElement("div");
  el.dataset.msg = plain;
  el.className = `toast toast-${type}`;
  el.innerHTML = `<span class="toast-icon">${TOAST_ICONS[type] || TOAST_ICONS.info}</span><span>${message}</span>`;
  const dismiss = () => {
    el.classList.add("toast-fadeout");
    setTimeout(() => el.remove(), 200);
  };
  el.addEventListener("click", dismiss);
  container.appendChild(el);
  setTimeout(dismiss, duration);
}

function escapeHtml(value) {
  return String(value ?? "").replace(/[&<>"']/g, (c) => (
    { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]
  ));
}

/**
 * Run an async action with its button locked, so a double-click can't submit twice
 * (e.g. record the same fee payment two times). Ignores clicks while already busy.
 */
async function withBusy(button, busyLabel, fn) {
  if (!button) return fn();
  if (button.dataset.busy === "1") return undefined;
  const original = button.innerHTML;
  button.dataset.busy = "1";
  button.disabled = true;
  button.innerHTML = busyLabel;
  try {
    return await fn();
  } finally {
    button.dataset.busy = "";
    button.disabled = false;
    button.innerHTML = original;
  }
}

// ==========================================================================
// INITIALIZATION & AUTH
// ==========================================================================

document.addEventListener("DOMContentLoaded", () => {
  initClock();
  initEventListeners();
  checkAuth();
});

function initClock() {
  const clockEl = document.getElementById("live-datetime");
  if (!clockEl) return;
  const update = () => {
    const now = new Date();
    clockEl.textContent = now.toLocaleDateString("en-US", {
      weekday: "short",
      year: "numeric",
      month: "short",
      day: "numeric",
      hour: "2-digit",
      minute: "2-digit",
    });
  };
  update();
  setInterval(update, 30000);
}

function checkAuth() {
  if (STATE.token) {
    showDashboard();
  } else {
    // Attempt local auto-login for desktop convenience
    autoLogin();
  }
}

async function autoLogin() {
  try {
    const formData = new URLSearchParams();
    formData.append("username", "admin@alshams.edu.pk");
    formData.append("password", "ChangeMe123");

    const res = await fetch("/auth/login", {
      method: "POST",
      headers: { "Content-Type": "application/x-www-form-urlencoded" },
      body: formData,
    });
    if (res.ok) {
      const data = await res.json();
      STATE.token = data.access_token;
      localStorage.setItem("alshams_token", STATE.token);
      showDashboard();
      return;
    }
  } catch (_) {}
  showLogin();
}

function showLogin() {
  document.getElementById("login-view").classList.remove("hidden");
  document.getElementById("dashboard-view").classList.add("hidden");
}

function showDashboard() {
  document.getElementById("login-view").classList.add("hidden");
  document.getElementById("dashboard-view").classList.remove("hidden");
  loadGlobalData();
  switchTab("dashboard");
}

function handleLogout() {
  STATE.token = null;
  localStorage.removeItem("alshams_token");
  showLogin();
}

async function loadGlobalData() {
  try {
    const [classes, settings, branches] = await Promise.all([
      api("/classes"),
      api("/settings"),
      api("/branches").catch(() => []),
    ]);
    STATE.classes = classes;
    STATE.branches = branches || [];
    STATE.schoolProfile = settings;
    STATE.currency = settings.currency_symbol || "Rs.";

    // Update Topbar and headers
    document.getElementById("topbar-school-name").textContent = settings.school_name;
    document.getElementById("sidebar-session").textContent = settings.current_session;

    populateClassDropdowns();
    populateYearDropdowns();
  } catch (err) {
    console.error("Failed to load initial data:", err);
  }
}

function populateClassDropdowns() {
  const dropdowns = [
    document.getElementById("filter-student-class"),
    document.getElementById("filter-voucher-class"),
  ];
  dropdowns.forEach((dd) => {
    if (!dd) return;
    const currentVal = dd.value;
    dd.innerHTML = `<option value="">All Classes</option>`;
    STATE.classes.forEach((c) => {
      dd.insertAdjacentHTML("beforeend", `<option value="${c.id}">${c.name}</option>`);
    });
    dd.value = currentVal;
  });
}

// ==========================================================================
// EVENT LISTENERS & TAB NAVIGATION
// ==========================================================================

function initEventListeners() {
  // Login form
  const loginForm = document.getElementById("login-form");
  if (loginForm) {
    loginForm.addEventListener("submit", async (e) => {
      e.preventDefault();
      const email = document.getElementById("login-email").value.trim();
      const password = document.getElementById("login-password").value;
      const errorBanner = document.getElementById("login-error");
      errorBanner.classList.add("hidden");

      try {
        const formData = new URLSearchParams();
        formData.append("username", email);
        formData.append("password", password);

        const res = await fetch("/auth/login", {
          method: "POST",
          headers: { "Content-Type": "application/x-www-form-urlencoded" },
          body: formData,
        });
        if (!res.ok) {
          throw new Error("Invalid admin email or password");
        }
        const data = await res.json();
        STATE.token = data.access_token;
        localStorage.setItem("alshams_token", STATE.token);
        showDashboard();
      } catch (err) {
        errorBanner.textContent = err.message;
        errorBanner.classList.remove("hidden");
      }
    });
  }

  // Logout button
  document.getElementById("logout-btn").addEventListener("click", handleLogout);

  // Sidebar Nav
  document.querySelectorAll(".nav-item").forEach((btn) => {
    btn.addEventListener("click", () => {
      const tab = btn.getAttribute("data-tab");
      switchTab(tab);
    });
  });

  // Universal Search
  const uniSearch = document.getElementById("universal-search-input");
  uniSearch.addEventListener("input", debounce(runGlobalSearch, 250));
  uniSearch.addEventListener("focus", () => { if (uniSearch.value.trim().length >= 2) runGlobalSearch(); });
  uniSearch.addEventListener("keydown", (e) => {
    if (e.key === "Enter") {
      e.preventDefault();
      const first = document.querySelector("#global-search-results .gs-row");
      if (first) viewStudentProfileFromSearch(Number(first.dataset.id));
    }
  });
  document.addEventListener("click", (e) => {
    if (!e.target.closest(".universal-search")) hideGlobalSearchResults();
  });

  // Quick Action Buttons
  document.getElementById("quick-add-student")?.addEventListener("click", () => openAddStudentModal());
  document.getElementById("top-btn-add-student")?.addEventListener("click", () => openAddStudentModal());
  document.getElementById("btn-open-add-student")?.addEventListener("click", () => openAddStudentModal());

  document.getElementById("quick-search-student")?.addEventListener("click", () => {
    switchTab("students");
    document.getElementById("filter-student-search")?.focus();
  });

  document.getElementById("quick-add-teacher")?.addEventListener("click", () => openAddTeacherModal());
  document.getElementById("btn-open-add-teacher")?.addEventListener("click", () => openAddTeacherModal());

  document.getElementById("quick-generate-vouchers")?.addEventListener("click", () => openGenerateVouchersModal());
  document.getElementById("top-btn-generate-vouchers")?.addEventListener("click", () => openGenerateVouchersModal());
  document.getElementById("btn-open-generate-vouchers")?.addEventListener("click", () => openGenerateVouchersModal());

  document.getElementById("quick-record-payment")?.addEventListener("click", () => {
    switchTab("fees");
  });

  // Home screen tiles
  document.getElementById("home-fee-go")?.addEventListener("click", () => handleCashierBarcodeScan("home-fee-input"));
  document.getElementById("home-fee-input")?.addEventListener("keydown", (e) => {
    if (e.key === "Enter") handleCashierBarcodeScan("home-fee-input");
  });
  document.getElementById("tile-find-student")?.addEventListener("click", () => {
    const box = document.getElementById("universal-search-input");
    box?.focus();
    box?.select();
    toast("Type a name, father name, phone or admission number in the search box at the top.", "info");
  });
  document.getElementById("tile-new-admission")?.addEventListener("click", () => openAddStudentModal());
  document.getElementById("tile-attendance")?.addEventListener("click", () => switchTab("attendance"));
  document.getElementById("tile-vouchers")?.addEventListener("click", () => switchTab("fees"));
  document.getElementById("tile-defaulters")?.addEventListener("click", () => openReport("defaulters"));
  document.getElementById("tile-import")?.addEventListener("click", openSmartImportModal);
  document.querySelectorAll("[data-goto-report]").forEach((btn) => {
    btn.addEventListener("click", () => openReport(btn.getAttribute("data-goto-report")));
  });

  document.getElementById("quick-view-reports")?.addEventListener("click", () => {
    switchTab("reports");
  });

  // Students Filters
  document.getElementById("filter-student-search")?.addEventListener("input", debounce(loadStudents, 300));
  document.getElementById("filter-student-class")?.addEventListener("change", loadStudents);
  document.getElementById("filter-student-status")?.addEventListener("change", loadStudents);
  document.getElementById("btn-open-import-excel")?.addEventListener("click", openSmartImportModal);
  document.getElementById("top-btn-smart-import")?.addEventListener("click", openSmartImportModal);
  document.getElementById("quick-smart-import")?.addEventListener("click", openSmartImportModal);
  document.getElementById("btn-export-students-csv")?.addEventListener("click", () => {
    downloadFile(`/reports/export-csv?report_type=students`, "students.csv");
  });

  // Teachers Filters
  document.getElementById("filter-teacher-search")?.addEventListener("input", debounce(loadTeachers, 300));
  document.getElementById("filter-teacher-status")?.addEventListener("change", loadTeachers);

  // Classes actions
  document.getElementById("btn-open-add-class")?.addEventListener("click", openAddClassModal);

  // Fees subtabs & filters
  document.querySelectorAll(".subtab-btn[data-subtab]").forEach((btn) => {
    btn.addEventListener("click", () => {
      document.querySelectorAll(".subtab-btn[data-subtab]").forEach((b) => b.classList.remove("active"));
      document.querySelectorAll(".subtab-content").forEach((c) => c.classList.remove("active"));
      btn.classList.add("active");
      const target = document.getElementById(`subtab-${btn.getAttribute("data-subtab")}`);
      if (target) target.classList.add("active");
      if (btn.getAttribute("data-subtab") === "structures-list") {
        loadFeeStructures();
      }
    });
  });

  document.getElementById("filter-voucher-search")?.addEventListener("input", debounce(loadVouchers, 300));
  document.getElementById("filter-voucher-month")?.addEventListener("change", loadVouchers);
  document.getElementById("filter-voucher-year")?.addEventListener("change", loadVouchers);
  document.getElementById("filter-voucher-class")?.addEventListener("change", loadVouchers);
  document.getElementById("filter-voucher-status")?.addEventListener("change", loadVouchers);
  document.getElementById("btn-add-structure")?.addEventListener("click", openAddStructureModal);
  document.getElementById("btn-open-fee-structures")?.addEventListener("click", () => {
    document.querySelector('.subtab-btn[data-subtab="structures-list"]')?.click();
  });
  document.getElementById("btn-cashier-barcode-go")?.addEventListener("click", handleCashierBarcodeScan);
  document.getElementById("cashier-barcode-input")?.addEventListener("keypress", (e) => {
    if (e.key === "Enter") handleCashierBarcodeScan();
  });

  // Reports subtabs
  document.querySelectorAll(".subtab-btn[data-report]").forEach((btn) => {
    btn.addEventListener("click", () => {
      document.querySelectorAll(".subtab-btn[data-report]").forEach((b) => b.classList.remove("active"));
      document.querySelectorAll(".report-content").forEach((c) => c.classList.remove("active"));
      btn.classList.add("active");
      const rep = btn.getAttribute("data-report");
      const target = document.getElementById(`report-view-${rep}`);
      if (target) target.classList.add("active");
      loadReport(rep);
    });
  });

  document.getElementById("report-classwise-month")?.addEventListener("change", () => loadReport("classwise"));
  document.getElementById("btn-export-active-report")?.addEventListener("click", exportActiveReport);
  document.getElementById("btn-print-active-report")?.addEventListener("click", () => window.print());

  // Settings Forms
  document.getElementById("settings-school-form")?.addEventListener("submit", saveSchoolSettings);
  document.getElementById("settings-bank-form")?.addEventListener("submit", saveBankSettings);
  document.getElementById("settings-password-form")?.addEventListener("submit", changeAdminPassword);
  document.getElementById("btn-create-snapshot")?.addEventListener("click", handleCreateSnapshot);

  // Accounts
  document.getElementById("btn-open-add-expense")?.addEventListener("click", openAddExpenseModal);
  document.getElementById("filter-expense-month")?.addEventListener("change", loadAccounts);
  document.getElementById("filter-expense-year")?.addEventListener("change", loadAccounts);

  // Payroll
  document.getElementById("btn-open-salary-structure")?.addEventListener("click", openSalaryStructureModal);
  document.getElementById("btn-open-generate-payroll")?.addEventListener("click", openGeneratePayrollModal);
  document.getElementById("filter-payroll-month")?.addEventListener("change", loadPayroll);
  document.getElementById("filter-payroll-year")?.addEventListener("change", loadPayroll);

  // Transport
  document.getElementById("btn-open-add-vehicle")?.addEventListener("click", openAddVehicleModal);
  document.getElementById("btn-open-add-route")?.addEventListener("click", openAddRouteModal);
  document.getElementById("btn-open-add-allocation")?.addEventListener("click", openAddAllocationModal);

  // Library
  document.getElementById("btn-open-add-book")?.addEventListener("click", openAddBookModal);
  document.getElementById("btn-open-issue-book")?.addEventListener("click", openIssueBookModal);
  document.getElementById("filter-book-search")?.addEventListener("input", debounce(loadLibrary, 300));

  // Notices
  document.getElementById("btn-open-add-notice")?.addEventListener("click", openAddNoticeModal);

  // Admissions
  document.getElementById("btn-open-add-inquiry")?.addEventListener("click", openAddInquiryModal);
  document.getElementById("filter-inquiry-status")?.addEventListener("change", loadAdmissions);

  // Attendance
  document.getElementById("btn-att-mark-all-present")?.addEventListener("click", markAllAttendancePresent);
  document.getElementById("btn-att-save-sheet")?.addEventListener("click", saveAttendanceSheet);
  document.getElementById("btn-att-whatsapp-absentees")?.addEventListener("click", openWhatsAppAbsenteesModal);
  document.getElementById("btn-att-biometric-panel")?.addEventListener("click", openBiometricPanelModal);
  // Changing class/section/date reloads the sheet: if marks are unsaved, ask first and
  // put the previous choice back when the user cancels.
  const attGuard = (fn) => (e) => {
    if (!confirmDiscardAttendance()) {
      const ctx = STATE.attCtx || {};
      const id = e.target.id;
      if (id === "att-class-select" && ctx.classId !== undefined) e.target.value = ctx.classId;
      if (id === "att-section-select" && ctx.sectionId !== undefined) e.target.value = ctx.sectionId;
      if (id === "att-date-picker" && ctx.date) e.target.value = ctx.date;
      return;
    }
    fn();
  };
  document.getElementById("att-btn-reload")?.addEventListener("click", attGuard(loadAttendance));
  document.getElementById("att-class-select")?.addEventListener("change", attGuard(() => {
    updateSectionDropdown("att-class-select", "att-section-select");
    try { localStorage.setItem("alshams_att_class", document.getElementById("att-class-select").value); } catch (_) {}
    loadAttendance();
  }));
  document.getElementById("att-section-select")?.addEventListener("change", attGuard(loadAttendance));
  document.getElementById("att-date-picker")?.addEventListener("change", attGuard(loadAttendance));

  // Timetable
  document.getElementById("btn-add-timetable-entry")?.addEventListener("click", openAddTimetableEntryModal);
  document.getElementById("btn-print-timetable")?.addEventListener("click", printTimetable);
  document.getElementById("tt-view-mode")?.addEventListener("change", loadTimetable);
  document.getElementById("tt-section-select")?.addEventListener("change", loadTimetable);
  document.getElementById("tt-teacher-select")?.addEventListener("change", loadTimetable);

  // Exams
  document.getElementById("btn-create-exam")?.addEventListener("click", openCreateExamModal);
  document.getElementById("btn-print-term-report-cards")?.addEventListener("click", openPrintReportCardModal);
  document.getElementById("exam-load-btn")?.addEventListener("click", loadExamRoster);
  document.getElementById("btn-save-marks")?.addEventListener("click", saveExamMarks);
  document.getElementById("exam-class-select")?.addEventListener("change", () => {
    updateSectionDropdown("exam-class-select", "exam-section-select");
  });

  // Promotions
  document.getElementById("promo-from-class")?.addEventListener("change", () => {
    updateSectionDropdown("promo-from-class", "promo-from-section");
  });
  document.getElementById("promo-to-class")?.addEventListener("change", () => {
    updateSectionDropdown("promo-to-class", "promo-to-section");
  });
  document.getElementById("promo-action")?.addEventListener("change", (e) => {
    const isGrad = e.target.value === "graduate";
    const targetRow = document.getElementById("promo-target-row");
    if (targetRow) targetRow.style.opacity = isGrad ? "0.5" : "1";
  });
  document.getElementById("btn-promo-load-students")?.addEventListener("click", loadPromotionStudents);
  document.getElementById("btn-promo-execute")?.addEventListener("click", executeBatchPromotion);
  document.getElementById("promo-select-all")?.addEventListener("change", (e) => {
    document.querySelectorAll(".promo-std-chk").forEach(chk => chk.checked = e.target.checked);
    updatePromoSelectedCount();
  });

  // Discipline
  document.getElementById("btn-add-discipline-incident")?.addEventListener("click", () => openAddDisciplineModal());
  document.getElementById("disc-filter-type")?.addEventListener("change", renderDisciplineTable);
  document.getElementById("disc-filter-search")?.addEventListener("input", debounce(renderDisciplineTable, 300));

  // Modal close buttons
  document.getElementById("modal-close-btn")?.addEventListener("click", requestCloseModal);
  document.getElementById("modal-backdrop")?.addEventListener("click", (e) => {
    if (e.target.id === "modal-backdrop") requestCloseModal();
  });
  const modalBody = document.getElementById("modal-body");
  // Double-submit guard for EVERY form shown in the pop-up: while the first save is still
  // talking to the server, further submits of the same form are ignored. (Capture phase runs
  // before each form's own submit handler.)
  modalBody?.addEventListener("submit", (e) => {
    const form = e.target;
    if (form.dataset.busy === "1") {
      e.preventDefault();
      e.stopImmediatePropagation();
      return;
    }
    form.dataset.busy = "1";
    const submitBtns = [...form.querySelectorAll('button[type="submit"]')];
    submitBtns.forEach((b) => { b.disabled = true; });
    const release = () => {
      form.dataset.busy = "";
      submitBtns.forEach((b) => { b.disabled = false; });
    };
    // Release once all requests the form started have finished (or after 30 s at most).
    const started = Date.now();
    const poll = () => {
      if (!form.isConnected || (LOADING_COUNT === 0 && Date.now() - started > 150) || Date.now() - started > 30000) release();
      else setTimeout(poll, 100);
    };
    setTimeout(poll, 150);
  }, true);
  modalBody?.addEventListener("input", () => { STATE.modalDirty = true; });
  modalBody?.addEventListener("change", () => { STATE.modalDirty = true; });

  // Keyboard: Esc closes a form/search, "/" or Ctrl+K jumps to the student search.
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape") {
      if (!document.getElementById("modal-backdrop").classList.contains("hidden")) requestCloseModal();
      hideGlobalSearchResults();
      return;
    }
    const typing = /^(INPUT|TEXTAREA|SELECT)$/.test(document.activeElement?.tagName || "");
    if ((e.key === "/" && !typing) || (e.key.toLowerCase() === "k" && (e.ctrlKey || e.metaKey))) {
      e.preventDefault();
      document.getElementById("universal-search-input")?.focus();
    }
  });

  // Warn before closing the browser tab with unsaved attendance or a half-filled form.
  window.addEventListener("beforeunload", (e) => {
    if (STATE.attDirty || STATE.modalDirty) {
      e.preventDefault();
      e.returnValue = "";
    }
  });

  // Navigation Links from Dashboard
  document.querySelectorAll("[data-goto]").forEach((btn) => {
    btn.addEventListener("click", () => {
      switchTab(btn.getAttribute("data-goto"));
    });
  });
}

// ==========================================================================
// TOP SEARCH: results appear right under the box, with one-click actions
// ==========================================================================

let GLOBAL_SEARCH_SEQ = 0;
async function runGlobalSearch() {
  const input = document.getElementById("universal-search-input");
  const box = document.getElementById("global-search-results");
  if (!input || !box) return;
  const q = input.value.trim();
  if (q.length < 2) {
    hideGlobalSearchResults();
    return;
  }
  const seq = ++GLOBAL_SEARCH_SEQ;
  let students = [];
  try {
    students = await api(`/students?search=${encodeURIComponent(q)}`);
  } catch (err) {
    return;
  }
  if (seq !== GLOBAL_SEARCH_SEQ) return; // a newer search already started
  const top = students.slice(0, 8);
  if (top.length === 0) {
    box.innerHTML = `<div class="gs-empty">No student found for "<strong>${escapeHtml(q)}</strong>".<br><span class="text-muted">Try name, father name, admission no, roll no or phone.</span></div>`;
  } else {
    box.innerHTML = top.map((s) => {
      const name = `${s.first_name} ${s.last_name || ""}`.trim();
      const cls = [s.class_name, s.section_name].filter(Boolean).join(" - ") || "No class";
      const bal = Number(s.outstanding_balance || 0);
      return `
        <div class="gs-row" data-id="${s.id}">
          <div class="gs-main" onclick="viewStudentProfileFromSearch(${s.id})">
            <div class="gs-name">${escapeHtml(name)} <span class="gs-adm">${escapeHtml(s.admission_no)}</span></div>
            <div class="gs-sub">${s.father_name ? "s/o " + escapeHtml(s.father_name) + " • " : ""}${escapeHtml(cls)}${
              bal > 0 ? ` • <span class="text-amber font-semibold">Due ${formatCurrency(bal)}</span>` : ` • <span class="text-emerald">No dues</span>`
            }</div>
          </div>
          <div class="gs-actions">
            <button class="btn btn-sm btn-outline" onclick="viewStudentProfileFromSearch(${s.id})">Profile</button>
            ${bal > 0 ? `<button class="btn btn-sm btn-primary" onclick="receiveFeeForStudent(${s.id})">Receive Fee</button>` : ""}
          </div>
        </div>`;
    }).join("") + (students.length > top.length
      ? `<div class="gs-more" onclick="showAllSearchResults()">Show all ${students.length} results →</div>`
      : "");
  }
  box.classList.remove("hidden");
}

function hideGlobalSearchResults() {
  document.getElementById("global-search-results")?.classList.add("hidden");
}

function viewStudentProfileFromSearch(studentId) {
  hideGlobalSearchResults();
  viewStudentProfile(studentId);
}

function showAllSearchResults() {
  const q = document.getElementById("universal-search-input").value.trim();
  hideGlobalSearchResults();
  switchTab("students");
  const filterInput = document.getElementById("filter-student-search");
  if (filterInput) {
    filterInput.value = q;
    loadStudents();
  }
}

/** Open the payment form for this student's oldest unpaid voucher. */
async function receiveFeeForStudent(studentId) {
  hideGlobalSearchResults();
  try {
    const invoices = await api(`/fees/invoices?student_id=${studentId}`);
    const open = invoices
      .map((v) => ({ ...v, _bal: Math.max(0, Number(v.total_amount) - Number(v.concession_amount) + Number(v.fine_amount) - Number(v.amount_paid)) }))
      .filter((v) => v.status !== "cancelled" && v._bal > 0)
      .sort((a, b) => (a.year - b.year) || (a.month - b.month));
    if (open.length === 0) {
      toast("This student has no unpaid fee vouchers.", "info");
      return;
    }
    const v = open[0];
    STATE.voucherCache = STATE.voucherCache || {};
    STATE.voucherCache[v.id] = v;
    openRecordPaymentModal(v.id, v.challan_no, v._bal);
    if (open.length > 1) {
      toast(`${open.length} unpaid vouchers — opening the oldest one (${getMonthName(v.month)} ${v.year}) first.`, "info", 7000);
    }
  } catch (err) {
    toast("Could not open fee payment: " + escapeHtml(err.message), "error");
  }
}

const STATUS_LABELS = {
  unpaid: "Unpaid", partial: "Part-paid", paid: "Paid", overdue: "Overdue", cancelled: "Cancelled",
  active: "Studying", inactive: "Inactive", left: "Left School", graduated: "Passed Out",
  transferred: "Transferred", expelled: "Expelled",
};
function statusLabel(status) {
  return STATUS_LABELS[status] || String(status || "").replace(/_/g, " ").replace(/\b\w/g, (c) => c.toUpperCase());
}

function clearVoucherFilters() {
  ["filter-voucher-search", "filter-voucher-class", "filter-voucher-status"].forEach((id) => {
    const el = document.getElementById(id);
    if (el) el.value = "";
  });
  const m = document.getElementById("filter-voucher-month");
  if (m) m.value = String(new Date().getMonth() + 1);
  loadVouchers();
}

function clearStudentFilters() {
  ["filter-student-search", "filter-student-class", "filter-student-status", "universal-search-input"].forEach((id) => {
    const el = document.getElementById(id);
    if (el) el.value = "";
  });
  loadStudents();
}

/** Year dropdowns: always current year first, never hardcoded. */
function populateYearDropdowns() {
  const y = new Date().getFullYear();
  ["filter-voucher-year"].forEach((id) => {
    const dd = document.getElementById(id);
    if (!dd) return;
    const keep = dd.value;
    dd.innerHTML = [y + 1, y, y - 1, y - 2].map((yr) => `<option value="${yr}">${yr}</option>`).join("");
    dd.value = keep && [...dd.options].some((o) => o.value === keep) ? keep : String(y);
  });
  // Open the voucher list on THIS month (all months = thousands of rows).
  const mDd = document.getElementById("filter-voucher-month");
  if (mDd && !mDd.dataset.defaulted) {
    mDd.value = String(new Date().getMonth() + 1);
    mDd.dataset.defaulted = "1";
  }
}

/** Go to the Reports screen with a specific report open. */
function openReport(reportName) {
  switchTab("reports");
  document.querySelector(`.subtab-btn[data-report="${reportName}"]`)?.click();
}

function debounce(func, delay) {
  let timer;
  return function (...args) {
    clearTimeout(timer);
    timer = setTimeout(() => func.apply(this, args), delay);
  };
}

function confirmDiscardAttendance() {
  if (!STATE.attDirty) return true;
  if (!confirm('Attendance changes on this screen are NOT saved yet.\n\nPress Cancel to go back and click "Save Attendance", or OK to discard them.')) return false;
  STATE.attDirty = false;
  return true;
}

function switchTab(tabName) {
  if (STATE.activeTab === "attendance" && tabName !== "attendance" && !confirmDiscardAttendance()) return;
  STATE.activeTab = tabName;
  document.querySelectorAll(".nav-item").forEach((b) => {
    b.classList.toggle("active", b.getAttribute("data-tab") === tabName);
  });
  document.querySelectorAll(".tab-pane").forEach((p) => {
    p.classList.toggle("active", p.id === `tab-${tabName}`);
  });

  if (tabName === "dashboard") loadDashboard();
  else if (tabName === "students") loadStudents();
  else if (tabName === "teachers") loadTeachers();
  else if (tabName === "classes") loadClasses();
  else if (tabName === "attendance") loadAttendance();
  else if (tabName === "timetable") loadTimetable();
  else if (tabName === "exams") loadExams();
  else if (tabName === "promotions") loadPromotions();
  else if (tabName === "discipline") loadDiscipline();
  else if (tabName === "fees") loadVouchers();
  else if (tabName === "reports") loadReport("daily");
  else if (tabName === "accounts") loadAccounts();
  else if (tabName === "payroll") loadPayroll();
  else if (tabName === "transport") loadTransport();
  else if (tabName === "library") loadLibrary();
  else if (tabName === "notices") loadNotices();
  else if (tabName === "admissions") loadAdmissions();
  else if (tabName === "settings") loadSettingsForm();
}

// ==========================================================================
// MODULE 1: DASHBOARD
// ==========================================================================

async function loadDashboard() {
  try {
    const stats = await api("/reports/dashboard-stats");

    const setText = (id, value) => {
      const el = document.getElementById(id);
      if (el) el.textContent = value;
    };
    setText("dash-active-students", stats.active_students);
    setText("dash-total-students", stats.total_students);
    setText("dash-total-teachers", stats.total_teachers);
    setText("dash-today-collection", formatCurrency(stats.today_collection || 0));
    setText("dash-curr-collection", formatCurrency(stats.current_month_collection));
    setText("dash-outstanding-fees", formatCurrency(stats.outstanding_fees));
    setText("dash-unpaid-vouchers", stats.unpaid_vouchers);

    // "To do" reminders: things the office usually forgets
    const todo = document.getElementById("home-todo");
    if (todo) {
      const items = [];
      const monthName = getMonthName(stats.current_month);
      if (!STATE.classes || STATE.classes.length === 0) {
        items.push(`<div class="todo-item"><span>🏫 No classes are set up yet. Add your classes first.</span>
          <button class="btn btn-sm btn-primary" onclick="switchTab('classes')">Add Classes</button></div>`);
      } else if (stats.active_students === 0) {
        items.push(`<div class="todo-item"><span>👩‍🎓 No students yet. Add them one by one or import your Excel list.</span>
          <button class="btn btn-sm btn-primary" onclick="openSmartImportModal()">Import from Excel</button></div>`);
      } else if (stats.current_month_vouchers === 0) {
        items.push(`<div class="todo-item"><span>🧾 Fee vouchers for <strong>${monthName} ${stats.current_year}</strong> have not been made yet.</span>
          <button class="btn btn-sm btn-primary" onclick="openGenerateVouchersModal()">Make ${monthName} Vouchers</button></div>`);
      }
      todo.innerHTML = items.join("");
      todo.classList.toggle("hidden", items.length === 0);
    }

    document.getElementById("badge-students-count").textContent = stats.total_students;
    document.getElementById("badge-teachers-count").textContent = stats.total_teachers;
    document.getElementById("badge-unpaid-vouchers").textContent = stats.unpaid_vouchers;

    // Recent Admissions Table
    const admTbody = document.querySelector("#dash-table-admissions tbody");
    admTbody.innerHTML = "";
    if (!stats.recent_admissions || stats.recent_admissions.length === 0) {
      admTbody.innerHTML = `<tr><td colspan="6" class="text-center text-muted py-3">No recent admissions</td></tr>`;
    } else {
      stats.recent_admissions.forEach((s) => {
        admTbody.insertAdjacentHTML("beforeend", `
          <tr>
            <td><strong>${s.admission_no}</strong></td>
            <td>${s.name}</td>
            <td>${s.father_name || "—"}</td>
            <td><span class="badge badge-light">${s.class_name}</span></td>
            <td>${s.admission_date || "—"}</td>
            <td><button class="btn btn-sm btn-link" onclick="viewStudentProfile(${s.id})">Profile &rarr;</button></td>
          </tr>
        `);
      });
    }

    // Recent Payments Table
    const payTbody = document.querySelector("#dash-table-payments tbody");
    payTbody.innerHTML = "";
    if (!stats.recent_payments || stats.recent_payments.length === 0) {
      payTbody.innerHTML = `<tr><td colspan="5" class="text-center text-muted py-3">No payments recorded yet</td></tr>`;
    } else {
      stats.recent_payments.forEach((p) => {
        payTbody.insertAdjacentHTML("beforeend", `
          <tr>
            <td><strong>${p.voucher_no || "—"}</strong></td>
            <td>${p.student_name} <span class="text-muted text-xs">(${p.class_name})</span></td>
            <td><strong class="text-emerald">${formatCurrency(p.amount)}</strong></td>
            <td><span class="badge badge-success">${p.method}</span></td>
            <td class="text-muted">${p.paid_at}</td>
          </tr>
        `);
      });
    }
  } catch (err) {
    console.error("Error loading dashboard:", err);
  }
}

// ==========================================================================
// MODULE 2: STUDENTS
// ==========================================================================

async function loadStudents() {
  const search = document.getElementById("filter-student-search")?.value || "";
  const classId = document.getElementById("filter-student-class")?.value || "";
  const status = document.getElementById("filter-student-status")?.value || "";

  let url = `/students?`;
  if (search) url += `search=${encodeURIComponent(search)}&`;
  if (classId) url += `class_id=${classId}&`;
  if (status) url += `status=${status}&`;

  try {
    const students = await api(url);
    document.getElementById("students-filtered-count").textContent = students.length;

    const tbody = document.querySelector("#students-main-table tbody");
    tbody.innerHTML = "";
    if (students.length === 0) {
      tbody.innerHTML = `<tr><td colspan="10" class="text-center text-muted empty-action">No students found.
        <button class="btn btn-sm btn-outline" onclick="clearStudentFilters()">Clear filters</button>
        <button class="btn btn-sm btn-primary" onclick="openAddStudentModal()">+ New Admission</button></td></tr>`;
      return;
    }

    const rowHtml = (s) => {
      const statusBadge = `<span class="badge badge-${s.status}">${statusLabel(s.status)}</span>`;
      const outstandingClass = s.outstanding_balance > 0 ? "text-amber font-bold" : "text-emerald";
      // 0 / blank personal fee = pays the class's normal fee (set in Fee Amounts per Class).
      const feeCell = Number(s.monthly_fee || 0) > 0 ? formatCurrency(s.monthly_fee) : '<span class="text-muted">Class fee</span>';

      return `
        <tr>
          <td><strong>${s.admission_no}</strong></td>
          <td>${s.roll_no || "—"}</td>
          <td>
            <div class="flex items-center gap-2">
              <span class="font-bold">${s.first_name} ${s.last_name || ""}</span>
            </div>
          </td>
          <td>${s.father_name || "—"}</td>
          <td><span class="badge badge-light">${s.class_name || "Unassigned"}${s.section_name ? ` (${s.section_name})` : ""}</span></td>
          <td>${s.parent_phone || s.phone || "—"}</td>
          <td>${feeCell}</td>
          <td class="${outstandingClass}">${formatCurrency(s.outstanding_balance)}</td>
          <td>${statusBadge}</td>
          <td style="text-align: right">
            <button class="btn btn-sm btn-outline" onclick="viewStudentProfile(${s.id})">Profile</button>
            <button class="btn btn-sm btn-outline" onclick="openEditStudentModal(${s.id})">Edit</button>
            <button class="btn btn-sm btn-link text-red" onclick="deleteStudent(${s.id})">Deactivate</button>
          </td>
        </tr>
      `;
    };
    renderPaged("students", tbody, students, rowHtml, 10, "students");
  } catch (err) {
    console.error("Error loading students:", err);
  }
}

async function viewStudentProfile(studentId) {
  try {
    const [profile, idCard] = await Promise.all([
      api(`/students/${studentId}/profile`),
      api(`/students/${studentId}/id-card`),
    ]);
    const s = profile.student;

    let feeRows = "";
    if (!profile.fee_history || profile.fee_history.length === 0) {
      feeRows = `<tr><td colspan="6" class="text-center text-muted py-3">No fee vouchers generated yet</td></tr>`;
    } else {
      profile.fee_history.forEach((f) => {
        feeRows += `
          <tr>
            <td><strong>${f.month_name} ${f.year}</strong></td>
            <td>${formatCurrency(f.amount)}</td>
            <td class="text-emerald font-semibold">${formatCurrency(f.paid)}</td>
            <td class="${f.balance > 0 ? 'text-amber font-semibold' : 'text-emerald'}">${formatCurrency(f.balance)}</td>
            <td><span class="badge badge-${f.status}">${f.status.toUpperCase()}</span></td>
            <td><button class="btn btn-sm btn-outline" onclick="printVoucher(${f.voucher_id})">Print Voucher</button></td>
          </tr>
        `;
      });
    }

    const modalHtml = `
      <div class="student-profile-header flex gap-4 items-center mb-4 pb-4 border-b border-border">
        <div class="profile-avatar bg-primary-light text-primary font-bold text-xl w-14 h-14 rounded-full flex items-center justify-center overflow-hidden">
          ${s.photo_url ? `<img src="${s.photo_url}" style="width:100%;height:100%;object-fit:cover;" />` : s.first_name[0]}
        </div>
        <div>
          <h2 class="text-lg font-bold m-0">${s.first_name} ${s.last_name || ""}</h2>
          <p class="text-muted text-sm m-0">Admission No: <strong>${s.admission_no}</strong> | Roll No: <strong>${s.roll_no || "N/A"}</strong> | Class: <strong>${s.class_name || "N/A"}</strong> (${s.section_name || "General"})</p>
        </div>
        <div class="ml-auto text-right">
          <span class="text-xs text-muted block">Outstanding Balance</span>
          <span class="text-lg font-extrabold ${profile.outstanding_balance > 0 ? 'text-amber' : 'text-emerald'}">${formatCurrency(profile.outstanding_balance)}</span>
        </div>
      </div>

      <div class="subtabs-bar mb-3">
        <button class="subtab-btn active" onclick="switchProfileSubtab(event, 'prof-info')">Personal &amp; Parent Details</button>
        <button class="subtab-btn" onclick="switchProfileSubtab(event, 'prof-fees')">Fee &amp; Admission Receipt (${profile.fee_history.length})</button>
        <button class="subtab-btn" onclick="switchProfileSubtab(event, 'prof-docs', ${s.id})">Documents &amp; Files</button>
        <button class="subtab-btn" onclick="switchProfileSubtab(event, 'prof-certs', ${s.id})">Leaving &amp; Certificates</button>
        <button class="subtab-btn" onclick="switchProfileSubtab(event, 'prof-discipline', ${s.id})">Discipline History</button>
        <button class="subtab-btn" onclick="switchProfileSubtab(event, 'prof-idcard')">Digital Student ID Card</button>
      </div>

      <div id="prof-info" class="profile-tab-pane active">
        <div class="grid grid-cols-2 gap-3 text-sm py-2">
          <div><span class="text-muted">Father's Name:</span> <strong>${s.father_name || "—"}</strong></div>
          <div><span class="text-muted">Mother's Name:</span> <strong>${s.mother_name || "—"}</strong></div>
          <div><span class="text-muted">Parent Phone:</span> <strong>${s.parent_phone || s.phone || "—"}</strong></div>
          <div><span class="text-muted">WhatsApp:</span> <strong>${s.whatsapp_no || "—"}</strong></div>
          <div><span class="text-muted">Email:</span> <strong>${s.email || "—"}</strong></div>
          <div><span class="text-muted">Father/Guardian CNIC:</span> <strong>${s.father_cnic || "—"}</strong></div>
          <div><span class="text-muted">B-Form / Child Reg:</span> <strong>${s.b_form_no || "—"}</strong></div>
          <div><span class="text-muted">Date of Birth:</span> <strong>${s.dob || "—"} ${s.age ? `(${s.age} yrs)` : ''}</strong></div>
          <div><span class="text-muted">Gender:</span> <strong>${s.gender || "—"}</strong></div>
          <div><span class="text-muted">Admission Date:</span> <strong>${s.admission_date || "—"}</strong></div>
          <div><span class="text-muted">Academic Session:</span> <strong>${s.academic_session || "2025-2026"}</strong></div>
          <div><span class="text-muted">Status:</span> <span class="badge badge-success">${(s.status || "active").toUpperCase()}</span></div>
          <div><span class="text-muted">Previous School:</span> <strong>${s.previous_school || "—"}</strong></div>
          <div><span class="text-muted">Previous Class &amp; Record:</span> <strong>${s.previous_class || "—"} ${s.previous_academic_record ? `(${s.previous_academic_record})` : ''}</strong></div>
          <div><span class="text-muted">Agreed Monthly Fee:</span> <strong>${Number(s.monthly_fee || 0) > 0 ? formatCurrency(s.monthly_fee) : "Normal class fee"}</strong></div>
          <div><span class="text-muted">Monthly Discount:</span> <strong>${formatCurrency(s.monthly_discount || 0)}</strong></div>
          <div class="col-span-2"><span class="text-muted">Address:</span> <strong>${s.address || "—"}</strong></div>
        </div>
      </div>

      <div id="prof-fees" class="profile-tab-pane hidden">
        <div style="margin-bottom: 12px; display: flex; justify-content: space-between; align-items: center;">
          <span style="font-size: 13px; color: var(--text-muted);">View complete billing and download the official 3-part Admission Voucher</span>
          <button class="btn btn-sm btn-primary" onclick="printAdmissionVoucher(${s.id})">Print Admission Voucher / Receipt</button>
        </div>
        <div class="table-container max-h-64 overflow-y-auto">
          <table class="data-table">
            <thead>
              <tr>
                <th>Billing Month</th>
                <th>Total Invoiced</th>
                <th>Paid</th>
                <th>Balance</th>
                <th>Status</th>
                <th>Action</th>
              </tr>
            </thead>
            <tbody>${feeRows}</tbody>
          </table>
        </div>
      </div>

      <div id="prof-docs" class="profile-tab-pane hidden">
        <div style="background: var(--slate-100); padding: 12px; border-radius: var(--radius-sm); margin-bottom: 14px;">
          <h4 style="margin: 0 0 8px 0; font-size: 13px;">Upload Student Document / Photo</h4>
          <form id="form-upload-std-doc" onsubmit="handleUploadStudentDocument(event, ${s.id})" style="display: flex; gap: 8px; flex-wrap: wrap; align-items: flex-end;">
            <div style="flex: 1; min-width: 140px;">
              <label style="font-size: 11px; font-weight: 700;">Document Type</label>
              <select name="document_type" class="input-select" style="padding: 6px;" required>
                <option value="b_form">Student B-Form</option>
                <option value="father_cnic">Father CNIC</option>
                <option value="mother_cnic">Mother CNIC</option>
                <option value="birth_certificate">Birth Certificate</option>
                <option value="school_certificate">Previous School Certificate</option>
                <option value="photo">Passport-size Photo</option>
                <option value="other">Other Document</option>
              </select>
            </div>
            <div style="flex: 1; min-width: 140px;">
              <label style="font-size: 11px; font-weight: 700;">Title / Label</label>
              <input name="title" class="input-text" placeholder="e.g. Nadra B-Form Scan" required style="padding: 6px;" />
            </div>
            <div style="flex: 1; min-width: 160px;">
              <label style="font-size: 11px; font-weight: 700;">File (PDF, JPG, PNG)</label>
              <input type="file" name="file" required style="font-size: 11px;" />
            </div>
            <button type="submit" class="btn btn-sm btn-primary">Upload Document</button>
          </form>
        </div>

        <div class="table-container">
          <table class="data-table" id="std-docs-table">
            <thead>
              <tr>
                <th>Document Type</th>
                <th>Title</th>
                <th>File Name</th>
                <th>Upload Date</th>
                <th style="text-align: right;">Action</th>
              </tr>
            </thead>
            <tbody id="std-docs-tbody">
              <tr><td colspan="5" class="text-center text-muted py-3">Loading documents...</td></tr>
            </tbody>
          </table>
        </div>
      </div>

      <div id="prof-certs" class="profile-tab-pane hidden">
        <div style="margin-bottom: 12px; display: flex; justify-content: space-between; align-items: center;">
          <span style="font-size: 13px; color: var(--text-muted);">Issue official School Leaving, Transfer, or Character Certificates</span>
          <button class="btn btn-sm btn-primary" onclick="openIssueCertificateModal(${s.id})">+ Issue New Certificate</button>
        </div>
        <div class="table-container">
          <table class="data-table" id="std-certs-table">
            <thead>
              <tr>
                <th>Certificate No</th>
                <th>Type</th>
                <th>Issue Date</th>
                <th>Leaving Date</th>
                <th>Conduct</th>
                <th style="text-align: right;">Action</th>
              </tr>
            </thead>
            <tbody id="std-certs-tbody">
              <tr><td colspan="6" class="text-center text-muted py-3">Loading certificates...</td></tr>
            </tbody>
          </table>
        </div>
      </div>

      <div id="prof-discipline" class="profile-tab-pane hidden">
        <div style="margin-bottom: 12px; display: flex; justify-content: space-between; align-items: center;">
          <span style="font-size: 13px; color: var(--text-muted);">Disciplinary history and conduct records for this student</span>
          <button class="btn btn-sm btn-primary" onclick="openAddStudentDisciplineModal(${s.id}, '${s.first_name}')">+ Add Disciplinary Remark</button>
        </div>
        <div class="table-container">
          <table class="data-table" id="std-disc-table">
            <thead>
              <tr>
                <th>Date</th>
                <th>Incident Type</th>
                <th>Action Taken</th>
                <th>Reported By</th>
                <th>Notes</th>
              </tr>
            </thead>
            <tbody id="std-disc-tbody">
              <tr><td colspan="5" class="text-center text-muted py-3">Loading discipline records...</td></tr>
            </tbody>
          </table>
        </div>
      </div>

      <div id="prof-idcard" class="profile-tab-pane hidden">
        <div class="id-card-sheet">
          <div class="id-card-pvc">
            <div class="id-card-header">
              <div class="id-card-school">${idCard.school_name}</div>
              <div class="id-card-session">Academic Session ${idCard.session}</div>
            </div>
            <div class="id-card-photo-box">
              <div class="id-card-avatar">${s.photo_url ? `<img src="${s.photo_url}" style="width:100%;height:100%;object-fit:cover;" />` : s.first_name[0]}</div>
            </div>
            <div class="id-card-name">
              <h4>${idCard.student_name}</h4>
              <span class="id-card-badge">${idCard.class_name}</span>
            </div>
            <div class="id-card-details">
              <div class="id-card-row"><span>Student ID / Adm:</span> <span>${idCard.admission_no}</span></div>
              <div class="id-card-row"><span>Roll Number:</span> <span>${idCard.roll_no}</span></div>
              <div class="id-card-row"><span>Father's Name:</span> <span>${idCard.father_name || "—"}</span></div>
              <div class="id-card-row"><span>Emergency Phone:</span> <span>${idCard.emergency_contact || "—"}</span></div>
              <div class="id-card-row"><span>Date of Birth:</span> <span>${idCard.dob}</span></div>
              <div class="id-card-row"><span>Address:</span> <span style="font-size:10px; max-width:130px; text-align:right">${idCard.address || "—"}</span></div>
            </div>
            <div class="id-card-footer">
              <span>Principal Stamp</span>
              <span>Official Student Card</span>
            </div>
          </div>
        </div>
        <div class="text-center mt-3" style="text-align:center">
          <button class="btn btn-primary" onclick="printStudentIdCard(${s.id})">Print PVC Student ID Card</button>
        </div>
      </div>

      <div class="modal-footer mt-4">
        <button class="btn btn-outline" onclick="closeModal()">Close</button>
        <button class="btn btn-primary" onclick="closeModal(); openEditStudentModal(${s.id})">Edit Student</button>
      </div>
    `;

    openModal(`Student Profile — ${s.first_name} ${s.last_name || ""}`, modalHtml, true);
  } catch (err) {
    toast("Failed to load profile: " + err.message, "error");
  }
}

async function switchProfileSubtab(e, paneId, studentId = null) {
  document.querySelectorAll(".student-profile-header ~ .subtabs-bar .subtab-btn").forEach((b) => b.classList.remove("active"));
  e.target.classList.add("active");
  ["prof-info", "prof-fees", "prof-docs", "prof-certs", "prof-discipline", "prof-idcard"].forEach(id => {
    const el = document.getElementById(id);
    if (el) el.classList.toggle("hidden", id !== paneId);
  });

  if (paneId === "prof-docs" && studentId) {
    loadStudentDocuments(studentId);
  } else if (paneId === "prof-certs" && studentId) {
    loadStudentCertificates(studentId);
  } else if (paneId === "prof-discipline" && studentId) {
    loadStudentDiscipline(studentId);
  }
}

async function printStudentIdCard(studentId) {
  try {
    const card = await api(`/students/${studentId}/id-card`);
    const printHtml = `
      <div class="id-card-sheet">
        <div class="id-card-pvc">
          <div class="id-card-header">
            <div class="id-card-school">${card.school_name}</div>
            <div class="id-card-session">Academic Session ${card.session}</div>
          </div>
          <div class="id-card-photo-box">
            <div class="id-card-avatar">${card.student_name ? card.student_name[0] : "S"}</div>
          </div>
          <div class="id-card-name">
            <h4>${card.student_name}</h4>
            <span class="id-card-badge">${card.class_name}</span>
          </div>
          <div class="id-card-details">
            <div class="id-card-row"><span>Student ID / Adm:</span> <span>${card.admission_no}</span></div>
            <div class="id-card-row"><span>Roll Number:</span> <span>${card.roll_no}</span></div>
            <div class="id-card-row"><span>Father's Name:</span> <span>${card.father_name || "—"}</span></div>
            <div class="id-card-row"><span>Emergency Phone:</span> <span>${card.emergency_contact || "—"}</span></div>
            <div class="id-card-row"><span>Date of Birth:</span> <span>${card.dob}</span></div>
            <div class="id-card-row"><span>Address:</span> <span style="font-size:10px; max-width:130px; text-align:right">${card.address || "—"}</span></div>
          </div>
          <div class="id-card-footer">
            <span>Principal Stamp</span>
            <span>Official Student Card</span>
          </div>
        </div>
      </div>
    `;

    document.getElementById("print-view-container").innerHTML = printHtml;
    window.print();
  } catch (err) {
    toast("Failed to prepare ID card: " + err.message, "error");
  }
}

async function loadStudentDocuments(studentId) {
  const tbody = document.getElementById("std-docs-tbody");
  if (!tbody) return;
  try {
    const docs = await api(`/students/${studentId}/documents`);
    tbody.innerHTML = "";
    if (docs.length === 0) {
      tbody.innerHTML = `<tr><td colspan="5" class="text-center text-muted py-3">No documents uploaded yet</td></tr>`;
      return;
    }
    docs.forEach(d => {
      tbody.insertAdjacentHTML("beforeend", `
        <tr>
          <td><span class="badge badge-info">${d.document_type.replace('_', ' ').toUpperCase()}</span></td>
          <td><strong>${d.title}</strong></td>
          <td>${d.file_name}</td>
          <td>${fmtServerTime(d.uploaded_at || d.created_at, false)}</td>
          <td style="text-align: right;">
            <a href="${d.file_path}" target="_blank" class="btn btn-sm btn-outline">View / Download</a>
            <button class="btn btn-sm btn-outline text-red" onclick="deleteStudentDocument(${studentId}, ${d.id})">Delete</button>
          </td>
        </tr>
      `);
    });
  } catch (err) {
    tbody.innerHTML = `<tr><td colspan="5" class="text-red py-3">Failed to load documents: ${err.message}</td></tr>`;
  }
}

async function handleUploadStudentDocument(e, studentId) {
  e.preventDefault();
  const form = e.target;
  const formData = new FormData(form);
  try {
    const res = await fetch(`/students/${studentId}/documents`, {
      method: "POST",
      headers: { "Authorization": `Bearer ${STATE.token}` },
      body: formData
    });
    if (!res.ok) {
      const err = await res.json();
      throw new Error(err.detail || "Upload failed");
    }
    toast("Document uploaded successfully!", "success");
    form.reset();
    loadStudentDocuments(studentId);
  } catch (err) {
    toast("Upload error: " + err.message, "error");
  }
}

async function deleteStudentDocument(studentId, docId) {
  if (!confirm("Are you sure you want to delete this document?")) return;
  try {
    await api(`/students/${studentId}/documents/${docId}`, { method: "DELETE" });
    toast("Document deleted successfully", "success");
    loadStudentDocuments(studentId);
  } catch (err) {
    toast("Delete error: " + err.message, "error");
  }
}

async function loadStudentCertificates(studentId) {
  const tbody = document.getElementById("std-certs-tbody");
  if (!tbody) return;
  try {
    const certs = await api(`/students/${studentId}/certificates`);
    tbody.innerHTML = "";
    if (certs.length === 0) {
      tbody.innerHTML = `<tr><td colspan="6" class="text-center text-muted py-3">No certificates issued yet</td></tr>`;
      return;
    }
    const typeLabels = {
      school_leaving: "School Leaving (SLC)",
      character: "Character Certificate",
      transfer: "Transfer Certificate"
    };
    certs.forEach(c => {
      tbody.insertAdjacentHTML("beforeend", `
        <tr>
          <td><strong>${c.certificate_no}</strong></td>
          <td>${typeLabels[c.certificate_type] || c.certificate_type}</td>
          <td>${c.issue_date}</td>
          <td>${c.leaving_date || '—'}</td>
          <td>${c.conduct || 'Good'}</td>
          <td style="text-align: right;">
            <button class="btn btn-sm btn-primary" onclick="printCertificate(${studentId}, ${c.id})">Print Certificate</button>
          </td>
        </tr>
      `);
    });
  } catch (err) {
    tbody.innerHTML = `<tr><td colspan="6" class="text-red py-3">Failed to load certificates: ${err.message}</td></tr>`;
  }
}

function openIssueCertificateModal(studentId) {
  const html = `
    <form id="form-issue-cert">
      <div class="field">
        <label>Certificate Type *</label>
        <select name="certificate_type" class="input-select" required>
          <option value="school_leaving">School Leaving Certificate (SLC)</option>
          <option value="character">Character Certificate</option>
          <option value="transfer">Transfer Certificate (TC)</option>
        </select>
      </div>
      <div class="row">
        <div class="field">
          <label>Leaving Date</label>
          <input type="date" name="leaving_date" value="${todayLocal()}" />
        </div>
        <div class="field">
          <label>Conduct</label>
          <select name="conduct" class="input-select">
            <option value="Excellent">Excellent</option>
            <option value="Very Good" selected>Very Good</option>
            <option value="Good">Good</option>
            <option value="Satisfactory">Satisfactory</option>
          </select>
        </div>
      </div>
      <div class="field">
        <label>Reason for Leaving</label>
        <input name="reason" placeholder="e.g. Parents relocated / Course completion" class="input-text" />
      </div>
      <div class="field">
        <label>Remarks / Notes</label>
        <textarea name="remarks" rows="2" placeholder="Any additional notes or achievements"></textarea>
      </div>
      <div class="alert alert-info text-xs mt-2" style="background:#fef3c7; color:#92400e; padding:8px; border-radius:4px;">
        Issuing a School Leaving or Transfer certificate will mark the student's status as 'Left' or 'Transferred' in the database while preserving all historical records.
      </div>
      <div class="modal-footer">
        <button type="button" class="btn btn-outline" onclick="closeModal()">Cancel</button>
        <button type="submit" class="btn btn-primary">Generate &amp; Issue Certificate</button>
      </div>
    </form>
  `;
  openModal("Issue Official Certificate", html);

  document.getElementById("form-issue-cert").addEventListener("submit", async (e) => {
    e.preventDefault();
    const formData = new FormData(e.target);
    const payload = Object.fromEntries(formData.entries());
    try {
      const cert = await api(`/students/${studentId}/certificates`, {
        method: "POST",
        body: JSON.stringify(payload),
      });
      closeModal();
      toast(`Certificate ${cert.certificate_no} issued successfully!`, "success");
      printCertificate(studentId, cert.id);
      loadStudents();
    } catch (err) {
      toast("Failed to issue certificate: " + err.message, "error");
    }
  });
}

async function loadStudentDiscipline(studentId) {
  const tbody = document.getElementById("std-disc-tbody");
  if (!tbody) return;
  try {
    const records = await api(`/discipline?student_id=${studentId}`);
    tbody.innerHTML = "";
    if (records.length === 0) {
      tbody.innerHTML = `<tr><td colspan="5" class="text-center text-muted py-3">No disciplinary incidents on record. Clean conduct!</td></tr>`;
      return;
    }
    records.forEach(r => {
      tbody.insertAdjacentHTML("beforeend", `
        <tr>
          <td>${r.incident_date}</td>
          <td><span class="badge badge-warning">${r.incident_type.replace('_', ' ').toUpperCase()}</span></td>
          <td><strong>${r.action_taken || 'Recorded'}</strong></td>
          <td>${r.reported_by || 'Staff'}</td>
          <td>${r.remarks || '—'}</td>
        </tr>
      `);
    });
  } catch (err) {
    tbody.innerHTML = `<tr><td colspan="5" class="text-red py-3">Failed to load discipline records: ${err.message}</td></tr>`;
  }
}

function openAddStudentDisciplineModal(studentId, studentName) {
  openAddDisciplineModal(studentId, studentName);
}

function updateSectionDropdown(classSelectId, sectionSelectId, preselectedSecId = null) {
  const classSelect = document.getElementById(classSelectId);
  const sectionSelect = document.getElementById(sectionSelectId);
  if (!classSelect || !sectionSelect) return;
  const selectedClsId = parseInt(classSelect.value);
  const cls = STATE.classes.find((c) => c.id === selectedClsId);
  sectionSelect.innerHTML = `<option value="">No Section (General)</option>`;
  if (cls && cls.sections && cls.sections.length > 0) {
    cls.sections.forEach((sec) => {
      const isSel = preselectedSecId && sec.id === preselectedSecId ? "selected" : "";
      sectionSelect.insertAdjacentHTML("beforeend", `<option value="${sec.id}" ${isSel}>Section ${sec.name}</option>`);
    });
  }
}

function openAddStudentModal() {
  const classOptions = STATE.classes.map((c) => `<option value="${c.id}">${escapeHtml(c.name)}</option>`).join("");
  const session = (STATE.schoolProfile && STATE.schoolProfile.current_session) || "";
  const html = `
    <form id="form-add-student" onsubmit="event.preventDefault();">
      <p class="form-intro">Only the boxes marked <strong>*</strong> must be filled. Everything else can be added later.</p>
      <div class="row">
        <div class="field">
          <label>Student Name *</label>
          <input name="first_name" required placeholder="e.g. Muhammad Ali" />
        </div>
        <div class="field">
          <label>Surname / Last Name</label>
          <input name="last_name" placeholder="optional" />
        </div>
      </div>
      <div class="row">
        <div class="field">
          <label>Father's / Guardian's Name *</label>
          <input name="father_name" required />
        </div>
        <div class="field">
          <label>Parent Mobile Number *</label>
          <input name="parent_phone" required inputmode="tel" placeholder="03xx-xxxxxxx" />
          <label class="check-inline"><input type="checkbox" id="chk-same-whatsapp" checked /> Same number has WhatsApp</label>
        </div>
      </div>
      <div class="row">
        <div class="field">
          <label>Class *</label>
          <select name="class_id" id="modal-add-student-class" required>${classOptions}</select>
        </div>
        <div class="field">
          <label>Section</label>
          <select name="section_id" id="modal-add-student-section">
            <option value="">No Section</option>
          </select>
        </div>
        <div class="field">
          <label>Gender</label>
          <select name="gender">
            <option value="Male">Boy</option>
            <option value="Female">Girl</option>
          </select>
        </div>
      </div>
      <div class="row">
        <div class="field">
          <label>Monthly Fee (${STATE.currency})</label>
          <input type="number" step="any" min="0" name="monthly_fee" id="inp-student-monthly-fee" placeholder="Leave blank = normal fee" />
          <small class="field-hint" id="hint-class-fee"></small>
        </div>
        <div class="field">
          <label>Monthly Discount (${STATE.currency})</label>
          <input type="number" step="any" min="0" name="monthly_discount" value="0" />
          <small class="field-hint">e.g. sibling or staff-child discount</small>
        </div>
      </div>
      <div class="admission-fee-note" id="admission-fee-note"></div>

      <details class="more-details">
        <summary>More details (optional) — admission no., B-Form, CNIC, date of birth, address…</summary>
        <div class="row">
          <div class="field">
            <label>Admission Number</label>
            <input name="admission_no" placeholder="Leave blank — made automatically" />
          </div>
          <div class="field">
            <label>Roll Number</label>
            <input name="roll_no" placeholder="e.g. 101" />
          </div>
          <div class="field">
            <label>Date of Birth</label>
            <input type="date" name="dob" id="inp-add-student-dob" />
          </div>
        </div>
        <div class="row">
          <div class="field">
            <label>Student B-Form Number</label>
            <input name="b_form_no" placeholder="e.g. 42101-9876543-1" />
          </div>
          <div class="field">
            <label>Father / Guardian CNIC</label>
            <input name="father_cnic" placeholder="e.g. 42101-1234567-1" />
          </div>
          <div class="field">
            <label>Mother's Name</label>
            <input name="mother_name" />
          </div>
        </div>
        <div class="row">
          <div class="field">
            <label>WhatsApp Number (if different)</label>
            <input name="whatsapp_no" inputmode="tel" placeholder="03xx-xxxxxxx" />
          </div>
          <div class="field">
            <label>Email</label>
            <input type="email" name="email" placeholder="parent@example.com" />
          </div>
          <div class="field">
            <label>Session</label>
            <input name="academic_session" value="${escapeHtml(session)}" />
          </div>
        </div>
        <div class="row">
          <div class="field">
            <label>Previous School</label>
            <input name="previous_school" placeholder="e.g. Army Public School" />
          </div>
          <div class="field">
            <label>Previous Class &amp; Result</label>
            <input name="previous_class" placeholder="e.g. Class 4 (A Grade)" />
          </div>
        </div>
        <div class="field">
          <label>Home Address</label>
          <textarea name="address" rows="2"></textarea>
        </div>
      </details>

      <div class="modal-footer">
        <button type="button" class="btn btn-outline" onclick="requestCloseModal()">Cancel</button>
        <button type="submit" class="btn btn-outline" id="btn-save-student-only" style="border-color: var(--primary); color: var(--primary);">Save Only</button>
        <button type="button" class="btn btn-primary" id="btn-save-and-voucher">Save &amp; Print Admission Voucher</button>
      </div>
    </form>
  `;

  openModal("New Admission", html, true);

  // Show the fee that will really be charged, from the school's fee settings.
  const showFeeHints = async () => {
    try {
      if (!STATE.feeStructures) STATE.feeStructures = await api("/fees/structures");
    } catch (_) {
      return;
    }
    const classId = Number(document.getElementById("modal-add-student-class")?.value || 0);
    const active = STATE.feeStructures.filter((s) => s.is_active !== false);
    const branchId = (STATE.classes.find((c) => c.id === classId) || {}).branch_id;
    const pick = (word) =>
      active.find((s) => s.class_id === classId && s.name.toLowerCase().includes(word)) ||
      active.find((s) => (s.class_id === null || s.class_id === undefined) && (!branchId || s.branch_id === branchId) && s.name.toLowerCase().includes(word));
    const tuition = pick("tuition");
    const admission = pick("admission");
    const hint = document.getElementById("hint-class-fee");
    if (hint) hint.textContent = tuition ? `Blank = normal fee for this class: ${formatCurrency(tuition.amount)}` : "Blank = Rs. 5,000 (no fee set for this class yet — set it in Fee Amounts per Class)";
    const note = document.getElementById("admission-fee-note");
    if (note) {
      note.innerHTML = admission
        ? `Admission fee on the admission voucher: <strong>${formatCurrency(admission.amount)}</strong> <span class="text-muted">(change it in Receive Fee &amp; Vouchers → Fee Amounts per Class)</span>`
        : "";
    }
  };

  const classSelect = document.getElementById("modal-add-student-class");
  if (classSelect) {
    classSelect.addEventListener("change", () => {
      updateSectionDropdown("modal-add-student-class", "modal-add-student-section");
      showFeeHints();
    });
    updateSectionDropdown("modal-add-student-class", "modal-add-student-section");
  }
  showFeeHints();
  // The class/section dropdown setup above fires "change" — that isn't the user typing.
  STATE.modalDirty = false;

  const saveStudentHandler = async (shouldPrintVoucher = false) => {
    const form = document.getElementById("form-add-student");
    if (!form) return;
    if (!form.checkValidity()) {
      // A required box may be hidden inside "More details" — open it so the browser can point at it.
      const invalid = form.querySelector(":invalid");
      const details = invalid?.closest("details");
      if (details) details.open = true;
      form.reportValidity();
      return;
    }
    const formData = new FormData(form);
    const payload = Object.fromEntries(formData.entries());
    payload.branch_id = 1;
    payload.class_id = payload.class_id ? parseInt(payload.class_id) : null;
    payload.section_id = payload.section_id ? parseInt(payload.section_id) : null;
    payload.admission_date = todayLocal();
    if (!payload.admission_no || !payload.admission_no.trim()) delete payload.admission_no;
    if (!payload.dob) delete payload.dob;
    if (!payload.email || !payload.email.trim()) delete payload.email;
    if (!payload.academic_session || !payload.academic_session.trim()) delete payload.academic_session;
    if (document.getElementById("chk-same-whatsapp")?.checked && !(payload.whatsapp_no || "").trim()) {
      payload.whatsapp_no = payload.parent_phone;
    }
    // Blank monthly fee = 0 = "use the class's normal tuition fee" when vouchers are made.
    payload.monthly_fee = payload.monthly_fee !== undefined && payload.monthly_fee !== "" ? parseFloat(payload.monthly_fee) : 0;
    payload.monthly_discount = payload.monthly_discount !== undefined && payload.monthly_discount !== "" ? parseFloat(payload.monthly_discount) : 0;

    const saveBtn = document.getElementById("btn-save-student-only");
    const saveVoucherBtn = document.getElementById("btn-save-and-voucher");
    if (saveBtn?.disabled) return; // already saving (double-click)
    if (saveBtn) saveBtn.disabled = true;
    if (saveVoucherBtn) saveVoucherBtn.disabled = true;

    try {
      const created = await api("/students", {
        method: "POST",
        body: JSON.stringify(payload),
      });
      closeModal();
      toast(`${escapeHtml(created.first_name)} has been admitted. Admission no: <strong>${escapeHtml(created.admission_no)}</strong>`, "success", 7000);
      loadStudents();
      loadDashboard();
      if (shouldPrintVoucher) {
        printAdmissionVoucher(created.id);
      }
    } catch (err) {
      toast("Student NOT saved: " + escapeHtml(err.message), "error", 9000);
    } finally {
      if (saveBtn) saveBtn.disabled = false;
      if (saveVoucherBtn) saveVoucherBtn.disabled = false;
    }
  };

  document.getElementById("form-add-student")?.addEventListener("submit", (e) => {
    e.preventDefault();
    saveStudentHandler(false);
  });
  document.getElementById("btn-save-student-only")?.addEventListener("click", (e) => {
    e.preventDefault();
    saveStudentHandler(false);
  });
  document.getElementById("btn-save-and-voucher")?.addEventListener("click", (e) => {
    e.preventDefault();
    saveStudentHandler(true);
  });
}

async function openEditStudentModal(studentId) {
  try {
    const s = await api(`/students/${studentId}`);
    const classOptions = STATE.classes
      .map((c) => `<option value="${c.id}" ${c.id === s.class_id ? "selected" : ""}>${c.name}</option>`)
      .join("");

    const html = `
      <form id="form-edit-student" onsubmit="event.preventDefault();">
        <div class="row">
          <div class="field">
            <label>Admission Number</label>
            <input name="admission_no" value="${s.admission_no}" required />
          </div>
          <div class="field">
            <label>Roll Number</label>
            <input name="roll_no" value="${s.roll_no || ""}" />
          </div>
        </div>
        <div class="row">
          <div class="field">
            <label>First Name *</label>
            <input name="first_name" value="${s.first_name}" required />
          </div>
          <div class="field">
            <label>Last Name</label>
            <input name="last_name" value="${s.last_name || ""}" />
          </div>
        </div>
        <div class="row">
          <div class="field">
            <label>Father's Name *</label>
            <input name="father_name" value="${s.father_name || ""}" required />
          </div>
          <div class="field">
            <label>Mother's Name</label>
            <input name="mother_name" value="${s.mother_name || ""}" />
          </div>
        </div>
        <div class="row">
          <div class="field">
            <label>Father / Guardian CNIC</label>
            <input name="father_cnic" value="${s.father_cnic || ""}" />
          </div>
          <div class="field">
            <label>Student B-Form / Reg Number</label>
            <input name="b_form_no" value="${s.b_form_no || ""}" />
          </div>
        </div>
        <div class="row">
          <div class="field">
            <label>Parent Primary Phone *</label>
            <input name="parent_phone" value="${s.parent_phone || s.phone || ""}" required />
          </div>
          <div class="field">
            <label>WhatsApp Number</label>
            <input name="whatsapp_no" value="${s.whatsapp_no || ""}" />
          </div>
        </div>
        <div class="row">
          <div class="field">
            <label>Email Address</label>
            <input type="email" name="email" value="${s.email || ""}" />
          </div>
          <div class="field">
            <label>Academic Session</label>
            <input name="academic_session" value="${s.academic_session || "2025-2026"}" />
          </div>
        </div>
        <div class="row">
          <div class="field">
            <label>Class</label>
            <select name="class_id" id="modal-edit-student-class">${classOptions}</select>
          </div>
          <div class="field">
            <label>Section</label>
            <select name="section_id" id="modal-edit-student-section">
              <option value="">No Section</option>
            </select>
          </div>
        </div>
        <div class="row">
          <div class="field">
            <label>Status</label>
            <select name="status">
              <option value="active" ${s.status === "active" ? "selected" : ""}>Active</option>
              <option value="inactive" ${s.status === "inactive" ? "selected" : ""}>Inactive</option>
              <option value="left" ${s.status === "left" ? "selected" : ""}>Left School</option>
              <option value="transferred" ${s.status === "transferred" ? "selected" : ""}>Transferred</option>
              <option value="graduated" ${s.status === "graduated" ? "selected" : ""}>Graduated</option>
              <option value="expelled" ${s.status === "expelled" ? "selected" : ""}>Expelled</option>
            </select>
          </div>
          <div class="field">
            <label>Residential Address</label>
            <input name="address" value="${s.address || ""}" />
          </div>
        </div>
        <div class="row">
          <div class="field">
            <label>Previous School Name</label>
            <input name="previous_school" value="${s.previous_school || ""}" />
          </div>
          <div class="field">
            <label>Previous Class &amp; Record</label>
            <input name="previous_class" value="${s.previous_class || ""}" />
          </div>
        </div>
        <div class="row">
          <div class="field">
            <label>Monthly Fee (${STATE.currency})</label>
            <input type="number" step="any" min="0" name="monthly_fee" value="${Number(s.monthly_fee || 0) > 0 ? s.monthly_fee : ""}" placeholder="Leave blank = normal fee" />
            <small class="field-hint">Blank = the normal fee for the class. Type an amount only for a special fee.</small>
          </div>
          <div class="field">
            <label>Monthly Discount (${STATE.currency})</label>
            <input type="number" step="any" name="monthly_discount" value="${s.monthly_discount || 0}" />
          </div>
        </div>
        <div class="modal-footer">
          <button type="button" class="btn btn-outline" onclick="closeModal()">Cancel</button>
          <button type="submit" class="btn btn-primary" id="btn-update-student">Update Student</button>
        </div>
      </form>
    `;

    openModal(`Edit Student — ${s.first_name}`, html, true);

    const classSelect = document.getElementById("modal-edit-student-class");
    if (classSelect) {
      classSelect.addEventListener("change", () => updateSectionDropdown("modal-edit-student-class", "modal-edit-student-section"));
      updateSectionDropdown("modal-edit-student-class", "modal-edit-student-section", s.section_id);
    }

    document.getElementById("form-edit-student")?.addEventListener("submit", async (e) => {
      e.preventDefault();
      const form = e.target;
      if (!form.reportValidity()) return;
      const formData = new FormData(form);
      const payload = Object.fromEntries(formData.entries());
      payload.class_id = payload.class_id ? parseInt(payload.class_id) : null;
      payload.section_id = payload.section_id ? parseInt(payload.section_id) : null;
      if (!payload.dob) delete payload.dob;
      if (!payload.email || !payload.email.trim()) delete payload.email;
      if (payload.monthly_fee !== undefined && payload.monthly_fee !== "") {
        payload.monthly_fee = parseFloat(payload.monthly_fee);
      } else {
        payload.monthly_fee = 0;
      }
      if (payload.monthly_discount !== undefined && payload.monthly_discount !== "") {
        payload.monthly_discount = parseFloat(payload.monthly_discount);
      } else {
        payload.monthly_discount = 0;
      }

      const updateBtn = document.getElementById("btn-update-student");
      if (updateBtn) updateBtn.disabled = true;

      try {
        await api(`/students/${studentId}`, {
          method: "PUT",
          body: JSON.stringify(payload),
        });
        closeModal();
        loadStudents();
        loadDashboard();
        toast("Student details updated successfully!", "success");
      } catch (err) {
        toast("Error updating student: " + err.message, "error");
      } finally {
        if (updateBtn) updateBtn.disabled = false;
      }
    });
  } catch (err) {
    toast("Error fetching student details: " + err.message, "error");
  }
}

async function deleteStudent(studentId) {
  if (!confirm("Are you sure you want to deactivate/delete this student?")) return;
  try {
    const res = await api(`/students/${studentId}`, { method: "DELETE" });
    toast(res.message, "success");
    loadStudents();
    loadDashboard();
  } catch (err) {
    toast("Failed to delete student: " + err.message, "error");
  }
}

const SMART_IMPORT_TYPE_LABELS = {
  students: "Students",
  staff: "Staff / Teachers",
  expenses: "Expenses",
  library_books: "Library Books",
  vehicles: "Transport Vehicles",
};

function openSmartImportModal() {
  const html = `
    <div class="import-modal-wrap">
      <div class="alert alert-info text-xs mb-3" style="background:#f0fdf4; border:1px solid #bbf7d0; padding:10px; border-radius:6px; color:#166534">
        <strong>Smart Detection:</strong> Upload any <code>.xlsx</code>, <code>.xls</code>, or <code>.csv</code> file &mdash;
        students, staff/teachers, expenses, library books, or transport vehicles. The column headers are read
        automatically to figure out what the file contains; you'll see what was detected before anything is imported.
      </div>

      <div class="upload-dropzone" id="excel-dropzone">
        <svg class="upload-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
          <path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/>
          <polyline points="17 8 12 3 7 8"/>
          <line x1="12" y1="3" x2="12" y2="15"/>
        </svg>
        <div class="upload-title">Drag &amp; Drop your Excel or CSV file here</div>
        <div class="upload-sub">or click anywhere in this box to browse (.xlsx, .xls, .csv)</div>
        <input type="file" id="excel-file-input" accept=".xlsx,.xls,.csv" style="display:none" />
      </div>

      <div id="selected-file-display" class="upload-file-info hidden">
        <div>
          <strong id="selected-file-name">filename.xlsx</strong>
          <span class="text-muted text-xs block" id="selected-file-size">0 KB</span>
        </div>
        <button type="button" class="btn btn-sm btn-link text-red" id="btn-remove-file">Remove</button>
      </div>

      <div id="detect-preview-box" class="hidden"></div>
      <div id="import-results-box" class="import-results-card hidden"></div>

      <div class="modal-footer mt-4">
        <button type="button" class="btn btn-outline" onclick="closeModal()">Close</button>
        <button type="button" class="btn btn-primary" id="btn-submit-import" disabled>Select a file first</button>
      </div>
    </div>
  `;

  openModal("Smart Import (Excel / CSV)", html, true);

  const dropzone = document.getElementById("excel-dropzone");
  const fileInput = document.getElementById("excel-file-input");
  const fileDisplay = document.getElementById("selected-file-display");
  const fileNameEl = document.getElementById("selected-file-name");
  const fileSizeEl = document.getElementById("selected-file-size");
  const removeBtn = document.getElementById("btn-remove-file");
  const submitBtn = document.getElementById("btn-submit-import");
  const resultsBox = document.getElementById("import-results-box");
  const previewBox = document.getElementById("detect-preview-box");

  let selectedFile = null;
  let detectedType = null;

  dropzone.addEventListener("click", () => fileInput.click());
  dropzone.addEventListener("dragover", (e) => {
    e.preventDefault();
    dropzone.classList.add("dragover");
  });
  dropzone.addEventListener("dragleave", () => dropzone.classList.remove("dragover"));
  dropzone.addEventListener("drop", (e) => {
    e.preventDefault();
    dropzone.classList.remove("dragover");
    if (e.dataTransfer.files && e.dataTransfer.files[0]) handleFile(e.dataTransfer.files[0]);
  });
  fileInput.addEventListener("change", (e) => {
    if (e.target.files && e.target.files[0]) handleFile(e.target.files[0]);
  });

  async function handleFile(file) {
    selectedFile = file;
    fileNameEl.textContent = file.name;
    fileSizeEl.textContent = `${(file.size / 1024).toFixed(1)} KB`;
    fileDisplay.classList.remove("hidden");
    dropzone.classList.add("hidden");
    resultsBox.classList.add("hidden");
    previewBox.classList.add("hidden");
    submitBtn.disabled = true;
    submitBtn.textContent = "Detecting file contents...";

    const formData = new FormData();
    formData.append("file", file);

    try {
      const res = await api("/importer/detect", { method: "POST", body: formData });
      renderDetectPreview(res);
    } catch (err) {
      previewBox.className = "detect-preview-card detect-ambiguous";
      previewBox.innerHTML = `<strong>Could not read this file:</strong> ${err.message}`;
      previewBox.classList.remove("hidden");
      submitBtn.disabled = true;
      submitBtn.textContent = "Select a different file";
    }
  }

  function renderDetectPreview(res) {
    detectedType = res.detected_type;
    const typeOptions = Object.entries(SMART_IMPORT_TYPE_LABELS)
      .map(([key, label]) => `<option value="${key}" ${key === detectedType ? "selected" : ""}>${label}</option>`)
      .join("");

    previewBox.className = "detect-preview-card" + (res.ambiguous ? " detect-ambiguous" : "");
    previewBox.innerHTML = `
      <div class="detect-preview-row">
        <div>
          ${res.ambiguous
            ? `<strong>Couldn't confidently tell what this file is.</strong> Pick the correct type below:`
            : `<strong>Detected: ${SMART_IMPORT_TYPE_LABELS[detectedType] || detectedType}</strong> (${res.row_count} data row${res.row_count === 1 ? "" : "s"})`
          }
        </div>
        <select class="input-select" id="import-type-override" style="max-width: 220px">
          ${typeOptions}
        </select>
      </div>
      <div class="detect-preview-columns">Columns seen: ${res.headers.filter(Boolean).join(", ") || "(none detected)"}</div>
    `;
    previewBox.classList.remove("hidden");

    document.getElementById("import-type-override").addEventListener("change", (e) => {
      detectedType = e.target.value;
    });

    submitBtn.disabled = false;
    submitBtn.textContent = `Import as ${SMART_IMPORT_TYPE_LABELS[detectedType] || detectedType}`;
  }

  removeBtn.addEventListener("click", () => {
    selectedFile = null;
    detectedType = null;
    fileInput.value = "";
    fileDisplay.classList.add("hidden");
    dropzone.classList.remove("hidden");
    previewBox.classList.add("hidden");
    resultsBox.classList.add("hidden");
    submitBtn.disabled = true;
    submitBtn.textContent = "Select a file first";
  });

  submitBtn.addEventListener("click", async () => {
    if (!selectedFile || !detectedType) return;
    submitBtn.disabled = true;
    submitBtn.textContent = "Importing...";

    const formData = new FormData();
    formData.append("file", selectedFile);

    try {
      const res = await api(`/importer/auto?data_type=${encodeURIComponent(detectedType)}`, {
        method: "POST",
        body: formData,
      });

      resultsBox.className = "import-results-card" + (res.errors && res.errors.length > 0 ? " has-errors" : "");
      const lines = [];
      if ("imported_count" in res) lines.push(`<li><strong>${res.imported_count}</strong> new record(s) created</li>`);
      if (res.updated_count) lines.push(`<li><strong>${res.updated_count}</strong> existing record(s) updated</li>`);
      if (res.merged_into_existing) lines.push(`<li><strong>${res.merged_into_existing}</strong> merged into existing catalog entries</li>`);
      if (res.logins_created) lines.push(`<li><strong>${res.logins_created}</strong> new login(s) created</li>`);
      if (res.classes_created && res.classes_created.length) lines.push(`<li>Auto-created classes: <strong>${res.classes_created.join(", ")}</strong></li>`);
      if (res.sections_created && res.sections_created.length) lines.push(`<li>Auto-created sections: <strong>${res.sections_created.join(", ")}</strong></li>`);
      if (res.categories_created && res.categories_created.length) lines.push(`<li>Auto-created categories: <strong>${res.categories_created.join(", ")}</strong></li>`);

      resultsBox.innerHTML = `
        <h4 style="margin:0 0 8px 0; color:#166534; font-size:14px">Imported as ${res.detected_type_label}</h4>
        <ul style="margin:0; padding-left:18px; line-height:1.6">${lines.join("")}</ul>
        ${res.errors && res.errors.length > 0 ? `<div style="margin-top:8px; color:#b91c1c"><strong>Warnings / Errors:</strong><br>${res.errors.join("<br>")}</div>` : ""}
      `;
      resultsBox.classList.remove("hidden");
      submitBtn.textContent = "Import Completed";
      toast(`Import completed: ${SMART_IMPORT_TYPE_LABELS[res.detected_type] || res.detected_type}`, "success");

      // Refresh whichever modules the file could plausibly have changed.
      refreshAfterImport(res.detected_type);
    } catch (err) {
      resultsBox.className = "import-results-card has-errors";
      resultsBox.innerHTML = `<strong style="color:#b91c1c">Import Failed:</strong> ${err.message}`;
      resultsBox.classList.remove("hidden");
      submitBtn.disabled = false;
      submitBtn.textContent = "Retry";
      toast(`Import failed: ${err.message}`, "error");
    }
  });
}

function refreshAfterImport(dataType) {
  loadGlobalData();
  loadDashboard();
  if (dataType === "students") {
    loadStudents();
    loadClasses();
  } else if (dataType === "staff") {
    loadTeachers();
  } else if (dataType === "expenses") {
    if (STATE.activeTab === "accounts") loadAccounts();
  } else if (dataType === "library_books") {
    if (STATE.activeTab === "library") loadLibrary();
  } else if (dataType === "vehicles") {
    if (STATE.activeTab === "transport") loadTransport();
  }
}

// ==========================================================================
// MODULE 3: TEACHERS
// ==========================================================================

async function loadTeachers() {
  const search = document.getElementById("filter-teacher-search")?.value || "";
  const status = document.getElementById("filter-teacher-status")?.value || "";

  let url = `/staff?`;
  if (search) url += `search=${encodeURIComponent(search)}&`;
  if (status) url += `status=${status}&`;

  try {
    const teachers = await api(url);
    document.getElementById("teachers-filtered-count").textContent = teachers.length;

    const tbody = document.querySelector("#teachers-main-table tbody");
    tbody.innerHTML = "";
    if (teachers.length === 0) {
      tbody.innerHTML = `<tr><td colspan="10" class="text-center text-muted py-4">No teachers found</td></tr>`;
      return;
    }

    teachers.forEach((t) => {
      tbody.insertAdjacentHTML("beforeend", `
        <tr>
          <td><strong>T-${t.id}</strong></td>
          <td><strong>${t.name}</strong></td>
          <td>${t.father_name || "—"}</td>
          <td><span class="badge badge-light">${t.subject || "General"}</span></td>
          <td>${t.designation || "Teacher"}</td>
          <td>${t.cnic || "—"}</td>
          <td>${t.phone || "—"}</td>
          <td>${formatCurrency(t.salary || 0)}</td>
          <td><span class="badge badge-${t.status}">${t.status.toUpperCase()}</span></td>
          <td style="text-align: right">
            <button class="btn btn-sm btn-outline" onclick="openEditTeacherModal(${t.id})">Edit</button>
            <button class="btn btn-sm btn-link text-red" onclick="deleteTeacher(${t.id})">Deactivate</button>
          </td>
        </tr>
      `);
    });
  } catch (err) {
    console.error("Error loading teachers:", err);
  }
}

function openAddTeacherModal() {
  const html = `
    <form id="form-add-teacher">
      <div class="row">
        <div class="field">
          <label>First Name *</label>
          <input name="first_name" required />
        </div>
        <div class="field">
          <label>Last Name</label>
          <input name="last_name" />
        </div>
      </div>
      <div class="row">
        <div class="field">
          <label>Father's Name</label>
          <input name="father_name" />
        </div>
        <div class="field">
          <label>CNIC / National ID *</label>
          <input name="cnic" placeholder="e.g. 42101-1234567-1" required />
        </div>
      </div>
      <div class="row">
        <div class="field">
          <label>Phone Number *</label>
          <input name="phone" placeholder="+92 300 1234567" required />
        </div>
        <div class="field">
          <label>Email Address</label>
          <input type="email" name="email" placeholder="teacher@alshams.edu.pk" />
        </div>
      </div>
      <div class="row">
        <div class="field">
          <label>Subject Specialization *</label>
          <input name="subject" placeholder="e.g. Mathematics, English" required />
        </div>
        <div class="field">
          <label>Designation</label>
          <input name="designation" value="Teacher" />
        </div>
      </div>
      <div class="row">
        <div class="field">
          <label>Qualification</label>
          <input name="qualification" placeholder="e.g. M.Sc. Math, B.Ed." />
        </div>
        <div class="field">
          <label>Monthly Salary (${STATE.currency})</label>
          <input type="number" step="any" min="0" name="salary" placeholder="e.g. 35000" />
        </div>
      </div>
      <div class="field">
        <label>Residential Address</label>
        <textarea name="address" rows="2"></textarea>
      </div>
      <div class="modal-footer">
        <button type="button" class="btn btn-outline" onclick="closeModal()">Cancel</button>
        <button type="submit" class="btn btn-primary">Save Teacher</button>
      </div>
    </form>
  `;

  openModal("Add New Teacher", html);

  document.getElementById("form-add-teacher").addEventListener("submit", async (e) => {
    e.preventDefault();
    const formData = new FormData(e.target);
    const payload = Object.fromEntries(formData.entries());
    payload.branch_id = 1;
    payload.hire_date = todayLocal();
    payload.salary = payload.salary ? parseFloat(payload.salary) : 0;
    for (const k of Object.keys(payload)) if (payload[k] === "" && k !== "first_name") delete payload[k];

    try {
      await api("/staff", {
        method: "POST",
        body: JSON.stringify(payload),
      });
      closeModal();
      toast(`${escapeHtml(payload.first_name || "Staff member")} added.`, "success");
      loadTeachers();
      loadDashboard();
    } catch (err) {
      toast("Error adding teacher: " + err.message, "error");
    }
  });
}

async function openEditTeacherModal(teacherId) {
  try {
    const t = await api(`/staff/${teacherId}`);
    const html = `
      <form id="form-edit-teacher">
        <div class="row">
          <div class="field">
            <label>First Name</label>
            <input name="first_name" value="${t.first_name}" required />
          </div>
          <div class="field">
            <label>Last Name</label>
            <input name="last_name" value="${t.last_name || ""}" />
          </div>
        </div>
        <div class="row">
          <div class="field">
            <label>Father's Name</label>
            <input name="father_name" value="${t.father_name || ""}" />
          </div>
          <div class="field">
            <label>CNIC</label>
            <input name="cnic" value="${t.cnic || ""}" />
          </div>
        </div>
        <div class="row">
          <div class="field">
            <label>Phone</label>
            <input name="phone" value="${t.phone || ""}" />
          </div>
          <div class="field">
            <label>Email</label>
            <input type="email" name="email" value="${t.email || ""}" />
          </div>
        </div>
        <div class="row">
          <div class="field">
            <label>Subject</label>
            <input name="subject" value="${t.subject || ""}" />
          </div>
          <div class="field">
            <label>Designation</label>
            <input name="designation" value="${t.designation || "Teacher"}" />
          </div>
        </div>
        <div class="row">
          <div class="field">
            <label>Monthly Salary (${STATE.currency})</label>
            <input type="number" step="any" min="0" name="salary" value="${t.salary || 0}" />
          </div>
          <div class="field">
            <label>Status</label>
            <select name="status">
              <option value="active" ${t.status === "active" ? "selected" : ""}>Active</option>
              <option value="inactive" ${t.status === "inactive" ? "selected" : ""}>Inactive</option>
              <option value="left" ${t.status === "left" ? "selected" : ""}>Left</option>
            </select>
          </div>
        </div>
        <div class="field">
          <label>Address</label>
          <textarea name="address" rows="2">${t.address || ""}</textarea>
        </div>
        <div class="modal-footer">
          <button type="button" class="btn btn-outline" onclick="closeModal()">Cancel</button>
          <button type="submit" class="btn btn-primary">Update Teacher</button>
        </div>
      </form>
    `;

    openModal(`Edit Teacher — ${t.name}`, html);

    document.getElementById("form-edit-teacher").addEventListener("submit", async (e) => {
      e.preventDefault();
      const formData = new FormData(e.target);
      const payload = Object.fromEntries(formData.entries());

      try {
        await api(`/staff/${teacherId}`, {
          method: "PUT",
          body: JSON.stringify(payload),
        });
        closeModal();
        loadTeachers();
        loadDashboard();
      } catch (err) {
        toast("Error updating teacher: " + err.message, "error");
      }
    });
  } catch (err) {
    toast("Error loading teacher: " + err.message, "error");
  }
}

async function deleteTeacher(teacherId) {
  if (!confirm("Are you sure you want to deactivate this teacher?")) return;
  try {
    await api(`/staff/${teacherId}`, { method: "DELETE" });
    toast("Staff member removed from the active list.", "success");
    loadTeachers();
    loadDashboard();
  } catch (err) {
    toast("Failed to deactivate: " + err.message, "error");
  }
}

// ==========================================================================
// MODULE 4: CLASSES & SECTIONS
// ==========================================================================

async function loadClasses() {
  try {
    const classes = await api("/classes");
    STATE.classes = classes;
    const container = document.getElementById("classes-grid-container");
    container.innerHTML = "";

    classes.forEach((c) => {
      const secPills = c.sections && c.sections.length > 0
        ? c.sections.map((sec) => `
            <span class="section-pill">
              Section ${sec.name}
              <span class="section-pill-del" onclick="deleteSection(${c.id}, ${sec.id}, '${sec.name}')" title="Delete Section">&times;</span>
            </span>
          `).join("")
        : `<span class="text-muted text-xs">No sections configured</span>`;

      container.insertAdjacentHTML("beforeend", `
        <div class="class-card">
          <div class="class-card-top">
            <span class="class-title">${c.name}</span>
            <div style="display:flex; gap:6px; align-items:center">
              <button class="btn btn-sm btn-outline" onclick="openAddSectionModal(${c.id}, '${c.name}')">+ Section</button>
              <button class="btn btn-sm btn-link text-red" onclick="deleteClass(${c.id}, '${c.name}')" title="Delete Class">Delete</button>
            </div>
          </div>
          <div class="sections-pill-list">
            ${secPills}
          </div>
          <div class="mt-3 pt-2 border-t border-border flex justify-between text-xs text-muted">
            <span>Branch: Main Campus</span>
            <button class="btn btn-sm btn-link" onclick="filterByClass(${c.id})">View Students &rarr;</button>
          </div>
        </div>
      `);
    });
  } catch (err) {
    console.error("Error loading classes:", err);
  }
}

async function deleteSection(classId, sectionId, sectionName) {
  if (!confirm(`Are you sure you want to delete Section ${sectionName}?`)) return;
  try {
    const res = await api(`/classes/${classId}/sections/${sectionId}`, { method: "DELETE" });
    toast(res.message, "success");
    loadClasses();
    loadGlobalData();
  } catch (err) {
    toast("Failed to delete section: " + err.message, "error");
  }
}

async function deleteClass(classId, className) {
  if (!confirm(`Are you sure you want to delete Class "${className}" and its sections?`)) return;
  try {
    const res = await api(`/classes/${classId}`, { method: "DELETE" });
    toast(res.message, "success");
    loadClasses();
    loadGlobalData();
  } catch (err) {
    toast("Failed to delete class: " + err.message, "error");
  }
}

function filterByClass(classId) {
  switchTab("students");
  const dd = document.getElementById("filter-student-class");
  if (dd) {
    dd.value = classId;
    loadStudents();
  }
}

function openAddClassModal() {
  const html = `
    <form id="form-add-class">
      <div class="field">
        <label>Class / Grade Name *</label>
        <input name="name" placeholder="e.g. Play Group, Grade 1" required />
      </div>
      <div class="modal-footer">
        <button type="button" class="btn btn-outline" onclick="closeModal()">Cancel</button>
        <button type="submit" class="btn btn-primary">Create Class</button>
      </div>
    </form>
  `;

  openModal("Add Academic Class", html);

  document.getElementById("form-add-class").addEventListener("submit", async (e) => {
    e.preventDefault();
    const name = e.target.elements["name"].value.trim();
    try {
      await api("/classes", {
        method: "POST",
        body: JSON.stringify({ branch_id: 1, name }),
      });
      closeModal();
      loadClasses();
      loadGlobalData();
    } catch (err) {
      toast("Error adding class: " + err.message, "error");
    }
  });
}

function openAddSectionModal(classId, className) {
  const html = `
    <form id="form-add-section">
      <div class="field">
        <label>Section Name *</label>
        <input name="name" placeholder="e.g. A, B, Blue, Red" required />
      </div>
      <div class="modal-footer">
        <button type="button" class="btn btn-outline" onclick="closeModal()">Cancel</button>
        <button type="submit" class="btn btn-primary">Add Section</button>
      </div>
    </form>
  `;

  openModal(`Add Section to ${className}`, html);

  document.getElementById("form-add-section").addEventListener("submit", async (e) => {
    e.preventDefault();
    const name = e.target.elements["name"].value.trim();
    try {
      await api(`/classes/${classId}/sections`, {
        method: "POST",
        body: JSON.stringify({ name }),
      });
      closeModal();
      loadClasses();
    } catch (err) {
      toast("Error adding section: " + err.message, "error");
    }
  });
}

// ==========================================================================
// MODULE 5: FEES & MONTHLY VOUCHERS
// ==========================================================================

// Big tables are drawn PAGE_SIZE rows at a time: drawing thousands of rows at once froze slow
// PCs and kept growing memory until the browser crashed. "Show more" adds the next batch.
const PAGE_SIZE = 150;
const PAGED = {};
function renderPaged(key, tbody, list, rowHtml, colspan, noun) {
  PAGED[key] = { tbody, list, rowHtml, colspan, noun, shown: 0 };
  showMorePaged(key);
}
// Printing must include every row, not just the ones drawn so far.
window.addEventListener("beforeprint", () => {
  for (const key of Object.keys(PAGED)) {
    const st = PAGED[key];
    // Only the lists on the screen being printed (offsetParent can't be used: print styles hide things).
    const tabEl = st.tbody.closest('[id^="tab-"]');
    if (tabEl && !tabEl.classList.contains("active")) continue;
    while (st.shown < st.list.length) showMorePaged(key);
    st.tbody.querySelector(".paged-more-row")?.remove();
  }
});
function showMorePaged(key) {
  const st = PAGED[key];
  if (!st) return;
  st.tbody.querySelector(".paged-more-row")?.remove();
  const next = st.list.slice(st.shown, st.shown + PAGE_SIZE);
  st.tbody.insertAdjacentHTML("beforeend", next.map(st.rowHtml).join(""));
  st.shown += next.length;
  const left = st.list.length - st.shown;
  if (left > 0) {
    st.tbody.insertAdjacentHTML("beforeend", `<tr class="paged-more-row"><td colspan="${st.colspan}" class="text-center py-3">
      Showing ${st.shown} of ${st.list.length} ${st.noun}.
      <button class="btn btn-sm btn-outline" onclick="showMorePaged('${key}')">Show ${Math.min(left, PAGE_SIZE)} more</button>
      <span class="text-muted text-xs">— or use the filters / search above to find one faster</span></td></tr>`);
  }
}

async function loadVouchers() {
  const search = document.getElementById("filter-voucher-search")?.value || "";
  const month = document.getElementById("filter-voucher-month")?.value || "";
  const year = document.getElementById("filter-voucher-year")?.value || String(new Date().getFullYear());
  const classId = document.getElementById("filter-voucher-class")?.value || "";
  const status = document.getElementById("filter-voucher-status")?.value || "";

  let url = `/fees/invoices?year=${year}&`;
  if (month) url += `month=${month}&`;
  if (classId) url += `class_id=${classId}&`;
  if (status) url += `status=${status}&`;
  if (search) url += `search=${encodeURIComponent(search)}&`;

  try {
    const vouchers = await api(url);
    STATE.voucherCache = {};
    vouchers.forEach((v) => { STATE.voucherCache[v.id] = v; });
    document.getElementById("vouchers-filtered-count").textContent = vouchers.length;

    const tbody = document.querySelector("#vouchers-main-table tbody");
    tbody.innerHTML = "";
    if (vouchers.length === 0) {
      const filtersUsed = search || classId || status;
      const periodText = month ? `${getMonthName(Number(month))} ${year}` : `${year}`;
      tbody.innerHTML = filtersUsed
        ? `<tr><td colspan="12" class="text-center text-muted empty-action">No vouchers match these filters.
             <button class="btn btn-sm btn-outline" onclick="clearVoucherFilters()">Clear filters</button></td></tr>`
        : `<tr><td colspan="12" class="text-center text-muted empty-action">No fee vouchers made for <strong>${periodText}</strong> yet.
             <button class="btn btn-sm btn-primary" onclick="openGenerateVouchersModal()">Make vouchers now</button></td></tr>`;
      return;
    }

    // Drawing thousands of rows at once (all months) froze slow PCs and kept growing memory
    // until the browser crashed. Draw 150 at a time; "Show more" adds the next 150.
    const rowHtml = (v) => {
      const netPayable = Number(v.total_amount || 0) - Number(v.concession_amount || 0) + Number(v.fine_amount || 0);
      const balance = Math.max(0, netPayable - Number(v.amount_paid || 0));
      const statusBadge = `<span class="badge badge-${v.status}">${statusLabel(v.status)}</span>`;
      const balanceClass = balance > 0 ? "text-amber font-bold" : "text-emerald";

      const mName = getMonthName(v.month);

      return `
        <tr>
          <td><strong>${v.challan_no || `V-${v.id}`}</strong></td>
          <td><strong>${v.student_name}</strong> <span class="text-muted text-xs">(${v.admission_no})</span></td>
          <td><span class="badge badge-light">${v.class_name || "—"}</span></td>
          <td>${mName} ${v.year}</td>
          <td>${formatCurrency(v.total_amount)}</td>
          <td>${v.concession_amount > 0 ? formatCurrency(v.concession_amount) : "—"}</td>
          <td><strong>${formatCurrency(netPayable)}</strong></td>
          <td class="text-emerald font-semibold">${formatCurrency(v.amount_paid)}</td>
          <td class="${balanceClass}">${formatCurrency(balance)}</td>
          <td>${v.due_date || "—"}</td>
          <td>${statusBadge}</td>
          <td style="text-align: right">
            <button class="btn btn-sm btn-outline" onclick="printVoucher(${v.id})">Print</button>
            ${
              balance > 0 && v.status !== "cancelled"
                ? `<button class="btn btn-sm btn-outline text-emerald" style="border-color:#25d366; color:#128c7e; font-weight:600;" onclick="sendWhatsAppFeeReminder(${v.id})" title="Send WhatsApp Fee Reminder">📲 WhatsApp</button>
                   <button class="btn btn-sm btn-primary" onclick="openRecordPaymentModal(${v.id}, '${v.challan_no}', ${balance})">Pay</button>`
                : ""
            }
            ${
              Number(v.amount_paid || 0) === 0 && v.status !== "cancelled"
                ? `<button class="btn btn-sm btn-link text-red" onclick="cancelVoucher(${v.id}, '${v.challan_no}')">Cancel</button>`
                : ""
            }
          </td>
        </tr>
      `;
    };
    renderPaged("vouchers", tbody, vouchers, rowHtml, 12, "vouchers");
  } catch (err) {
    console.error("Error loading vouchers:", err);
  }
}

async function cancelVoucher(invoiceId, voucherNo) {
  if (!confirm(`Are you sure you want to cancel fee voucher ${voucherNo}?`)) return;
  try {
    const res = await api(`/fees/invoices/${invoiceId}/cancel`, { method: "POST" });
    toast(res.message, "success");
    loadVouchers();
    loadDashboard();
  } catch (err) {
    toast("Failed to cancel voucher: " + err.message, "error");
  }
}

// Campus helpers: classes and fee types belong to one campus (branch).
function branchName(id) {
  const b = (STATE.branches || []).find((x) => x.id === id);
  return b ? b.name : `Campus ${id}`;
}
function branchOptionsHtml(selectedId) {
  const list = STATE.branches && STATE.branches.length ? STATE.branches : [{ id: 1, name: "Main Campus" }];
  return list.map((b) => `<option value="${b.id}" ${b.id === selectedId ? "selected" : ""}>${escapeHtml(b.name)}</option>`).join("");
}
function classOptionsForBranch(branchId, firstLabel) {
  return `<option value="">${firstLabel}</option>` +
    STATE.classes
      .filter((c) => !branchId || c.branch_id === branchId)
      .map((c) => `<option value="${c.id}">${escapeHtml(c.name)}</option>`).join("");
}
// Default due date: the 10th of the month, or a week from today if the 10th has passed.
function defaultDueDate(month, year) {
  const pad = (n) => String(n).padStart(2, "0");
  const tenth = new Date(year, month - 1, 10);
  const today = new Date(); today.setHours(0, 0, 0, 0);
  const d = tenth < today ? new Date(today.getTime() + 7 * 86400000) : tenth;
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
}
// Fee types that are not charged every month automatically (ticked per month).
function isExtraFeeName(name) {
  return !/tuition|admission|transport|\bbus\b|\bvan\b/i.test(name);
}

async function openGenerateVouchersModal() {
  let structures = [];
  try { structures = await api("/fees/structures"); } catch (_) {}
  const currentMonth = new Date().getMonth() + 1;
  const currentYear = new Date().getFullYear();
  const multiCampus = (STATE.branches || []).length > 1;

  const campusField = multiCampus
    ? `<div class="field">
        <label>Campus *</label>
        <select name="branch_id" id="gen-branch">
          <option value="all">All campuses</option>
          ${branchOptionsHtml(null)}
        </select>
      </div>`
    : "";

  const html = `
    <form id="form-generate-vouchers">
      <div class="row">
        <div class="field">
          <label>Billing Month *</label>
          <select name="month" id="gen-month" required>
            ${[1,2,3,4,5,6,7,8,9,10,11,12].map(m => `<option value="${m}" ${m === currentMonth ? "selected" : ""}>${getMonthName(m)}</option>`).join("")}
          </select>
        </div>
        <div class="field">
          <label>Billing Year *</label>
          <input type="number" name="year" id="gen-year" value="${currentYear}" required />
        </div>
      </div>
      ${campusField}
      <div class="field">
        <label>Class</label>
        <select name="class_id" id="gen-class">${classOptionsForBranch(null, "All classes")}</select>
      </div>
      <div class="field">
        <label>Payment Due Date</label>
        <input type="date" name="due_date" id="gen-due" value="${defaultDueDate(currentMonth, currentYear)}" />
      </div>
      <div class="field">
        <label>Also charge this month</label>
        <div id="gen-extras"></div>
        <p class="text-muted" style="margin:6px 0 0; font-size:12px; line-height:1.4">Tuition is always on the voucher. Transport is added only for students who have a bus route (Transport screen). Admission fee is never on monthly vouchers.</p>
      </div>
      <div class="modal-footer">
        <button type="button" class="btn btn-outline" onclick="closeModal()">Cancel</button>
        <button type="submit" class="btn btn-primary">Generate Vouchers</button>
      </div>
    </form>
  `;

  openModal("Generate Monthly Fee Vouchers", html);

  const selectedBranch = () => {
    const v = document.getElementById("gen-branch")?.value;
    return !v || v === "all" ? null : parseInt(v);
  };
  const drawExtras = () => {
    const bid = selectedBranch();
    const names = [...new Set(
      structures
        .filter((s) => s.is_active !== false && isExtraFeeName(s.name) && (!bid || s.branch_id === bid))
        .map((s) => s.name.trim())
    )];
    const box = document.getElementById("gen-extras");
    box.innerHTML = names.length
      ? names.map((n) => `<label style="display:flex; gap:8px; align-items:center; font-weight:500; margin:4px 0">
          <input type="checkbox" name="extra" value="${escapeHtml(n)}" style="width:auto" /> ${escapeHtml(n)}</label>`).join("")
      : `<span class="text-muted">No other fee types set up.</span>`;
  };
  drawExtras();
  document.getElementById("gen-branch")?.addEventListener("change", () => {
    document.getElementById("gen-class").innerHTML = classOptionsForBranch(selectedBranch(), "All classes");
    drawExtras();
  });
  const redue = () => {
    const m = parseInt(document.getElementById("gen-month").value), y = parseInt(document.getElementById("gen-year").value);
    if (m && y) document.getElementById("gen-due").value = defaultDueDate(m, y);
  };
  document.getElementById("gen-month").addEventListener("change", redue);
  document.getElementById("gen-year").addEventListener("change", redue);

  const form = document.getElementById("form-generate-vouchers");
  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    const formData = new FormData(form);
    const month = parseInt(formData.get("month"));
    const year = parseInt(formData.get("year"));
    const classId = formData.get("class_id") ? parseInt(formData.get("class_id")) : null;
    const extra = formData.getAll("extra");
    // A chosen class decides the campus; otherwise the chosen campus, or every campus.
    let branchIds;
    if (classId) {
      branchIds = [(STATE.classes.find((c) => c.id === classId) || {}).branch_id || 1];
    } else if (selectedBranch()) {
      branchIds = [selectedBranch()];
    } else {
      branchIds = STATE.branches && STATE.branches.length ? STATE.branches.map((b) => b.id) : [1];
    }

    await withBusy(form.querySelector('button[type="submit"]'), "Making vouchers…", async () => {
      try {
        let total = 0;
        const perCampus = [];
        for (const bid of branchIds) {
          const res = await api("/fees/invoices/generate", {
            method: "POST",
            body: JSON.stringify({
              branch_id: bid, month, year, class_id: classId,
              due_date: formData.get("due_date") || null,
              extra_fee_names: extra,
            }),
          });
          total += res.length;
          if (branchIds.length > 1) perCampus.push(`${branchName(bid)}: ${res.length}`);
        }
        closeModal();
        const fm = document.getElementById("filter-voucher-month");
        const fy = document.getElementById("filter-voucher-year");
        if (fm) fm.value = String(month);
        if (fy && [...fy.options].some((o) => o.value === String(year))) fy.value = String(year);
        if (total) {
          toast(`${total} fee vouchers made for ${getMonthName(month)} ${year}${perCampus.length ? " (" + perCampus.join(", ") + ")" : ""}.`, "success", 8000);
        } else {
          toast(`Nothing new to make: vouchers for ${getMonthName(month)} ${year} already exist for these students (or the class has no studying students).`, "info", 9000);
        }
        loadVouchers();
        loadDashboard();
      } catch (err) {
        toast("Error generating vouchers: " + err.message, "error");
      }
    });
  });
}

function openRecordPaymentModal(invoiceId, voucherNo, balanceDue) {
  // Show WHO is paying, so the cashier can confirm it's the right child before taking money.
  const v = (STATE.voucherCache || {})[invoiceId];
  const whoBox = v
    ? `
      <div style="background:#ecfdf5; border:1px solid #a7f3d0; border-radius:10px; padding:12px 14px; margin-bottom:14px;">
        <div style="font-size:17px; font-weight:700; color:#065f46;">${escapeHtml(v.student_name)}
          <span style="font-weight:500; color:#047857; font-size:14px;">(${escapeHtml(v.admission_no)})</span></div>
        <div style="color:#065f46; margin-top:2px;">${escapeHtml(v.class_name || "No class")} &nbsp;•&nbsp; ${getMonthName(v.month)} ${v.year}</div>
        <div style="font-size:16px; font-weight:700; margin-top:6px; color:#b45309;">Balance due: ${formatCurrency(balanceDue)}</div>
      </div>`
    : "";
  const html = `
    <form id="form-record-payment">
      ${whoBox}
      <div class="field">
        <label>Voucher Number</label>
        <input value="${voucherNo}" disabled style="background:#f1f5f9" />
      </div>
      <div class="row">
        <div class="field">
          <label>Remaining Balance Due</label>
          <input value="${formatCurrency(balanceDue)}" disabled style="background:#f1f5f9; font-weight:bold" />
        </div>
        <div class="field">
          <label>Payment Amount Received (${STATE.currency}) *</label>
          <input type="number" step="any" name="amount" value="${balanceDue}" max="${balanceDue}" required />
        </div>
      </div>
      <div class="row">
        <div class="field">
          <label>Payment Method *</label>
          <select name="method">
            <option value="cash">Cash</option>
            <option value="bank_transfer">Bank Transfer / Online</option>
            <option value="cheque">Cheque</option>
            <option value="other">Other</option>
          </select>
        </div>
        <div class="field">
          <label>Reference No / Remarks</label>
          <input name="reference_no" placeholder="e.g. Deposit slip # or notes" />
        </div>
      </div>
      <div class="modal-footer">
        <button type="button" class="btn btn-outline" onclick="closeModal()">Cancel</button>
        <button type="submit" class="btn btn-primary">Record Payment &amp; Print Receipt</button>
      </div>
    </form>
  `;

  openModal(`Receive Fee — Voucher ${voucherNo}`, html);

  const form = document.getElementById("form-record-payment");
  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    const formData = new FormData(form);
    const amount = parseFloat(formData.get("amount"));
    const method = formData.get("method");
    const reference_no = formData.get("reference_no");
    const submitBtn = form.querySelector('button[type="submit"]');

    await withBusy(submitBtn, "Saving payment…", async () => {
      try {
        const res = await api(`/fees/invoices/${invoiceId}/payments`, {
          method: "POST",
          body: JSON.stringify({ amount, method, reference_no }),
        });
        closeModal();
        toast(
          `Payment of ${formatCurrency(res.receipt.amount_paid)} received from ${escapeHtml(res.receipt.student_name)}. Opening receipt…`,
          "success",
          6000
        );
        loadVouchers();
        loadDashboard();
        // Directly open printable payment receipt
        printPaymentReceipt(res.receipt.payment_id);
      } catch (err) {
        toast("Payment NOT saved: " + escapeHtml(err.message), "error", 9000);
        // The balance may have changed (e.g. paid from another PC) — refresh the list.
        if (/already recorded|balance just changed/i.test(err.message)) {
          closeModal();
          loadVouchers();
        }
      }
    });
  });
}

// ==========================================================================
// 1D BARCODE GENERATOR (CODE 39 PURE VECTOR SVG)
// ==========================================================================
function generateBarcodeSvg(rawText, height = 34) {
  if (!rawText) return "";
  const text = String(rawText).toUpperCase().replace(/[^0-9A-Z\-\. \$\/\+\%]/g, "");
  const CODE39_MAP = {
    '0': '000110100', '1': '100100001', '2': '001100001', '3': '101100000',
    '4': '000110001', '5': '100110000', '6': '001110000', '7': '000100101',
    '8': '100100100', '9': '001100100', 'A': '100001001', 'B': '001001001',
    'C': '101001000', 'D': '000011001', 'E': '100011000', 'F': '001011000',
    'G': '000001101', 'H': '100001100', 'I': '001001100', 'J': '000011100',
    'K': '100000011', 'L': '001000011', 'M': '101000010', 'N': '000010011',
    'O': '100010010', 'P': '001010010', 'Q': '000000111', 'R': '100000110',
    'S': '001000110', 'T': '000010110', 'U': '110000001', 'V': '011000001',
    'W': '111000000', 'X': '010010001', 'Y': '110010000', 'Z': '011010000',
    '-': '010000101', '.': '110000100', ' ': '011000100', '$': '010101000',
    '/': '010100010', '+': '010001010', '%': '000101010', '*': '010010100'
  };

  const fullStr = "*" + text + "*";
  const narrow = 1.3;
  const wide = 3.2;
  let totalWidth = 10;
  for (let i = 0; i < fullStr.length; i++) {
    const pattern = CODE39_MAP[fullStr[i]] || CODE39_MAP['-'];
    for (let p = 0; p < 9; p++) {
      totalWidth += pattern[p] === '1' ? wide : narrow;
    }
    totalWidth += narrow;
  }
  totalWidth += 10;

  let curX = 10;
  let rects = "";
  for (let i = 0; i < fullStr.length; i++) {
    const pattern = CODE39_MAP[fullStr[i]] || CODE39_MAP['-'];
    for (let p = 0; p < 9; p++) {
      const isBar = p % 2 === 0;
      const w = pattern[p] === '1' ? wide : narrow;
      if (isBar) {
        rects += `<rect x="${curX.toFixed(1)}" y="0" width="${w.toFixed(1)}" height="${height}" fill="#000" />`;
      }
      curX += w;
    }
    curX += narrow;
  }

  return `<svg viewBox="0 0 ${Math.ceil(totalWidth)} ${height}" width="180" height="${height}" style="display:block; margin:0 auto;" preserveAspectRatio="xMidYMid meet">${rects}</svg>`;
}

async function handleCashierBarcodeScan(inputId = "cashier-barcode-input") {
  const input = document.getElementById(typeof inputId === "string" ? inputId : "cashier-barcode-input");
  if (!input) return;
  const raw = input.value.trim();
  if (!raw) {
    toast("Please scan or enter a voucher number or student admission number", "warning");
    input.focus();
    return;
  }

  const code = raw.replace(/\*/g, "").trim().toUpperCase();

  try {
    const res = await api(`/fees/invoices?search=${encodeURIComponent(code)}`);
    const invoices = Array.isArray(res) ? res : (res.items || []);

    let targetInvoice = invoices.find(v => (v.challan_no && v.challan_no.toUpperCase() === code) || String(v.id) === code);
    if (!targetInvoice && invoices.length > 0) {
      targetInvoice = invoices.find(v => v.status !== "paid" && v.status !== "cancelled") || invoices[0];
    }

    if (!targetInvoice) {
      toast(`No fee voucher found matching "${code}". Try entering the voucher number.`, "error");
      input.select();
      return;
    }

    const netPayable = Number(targetInvoice.total_amount || 0) - Number(targetInvoice.concession_amount || 0) + Number(targetInvoice.fine_amount || 0);
    const balance = Math.max(0, netPayable - Number(targetInvoice.amount_paid || 0));

    if (balance <= 0 || targetInvoice.status === "paid") {
      toast(`Voucher ${targetInvoice.challan_no} for ${targetInvoice.student_name} is already PAID!`, "info");
      input.value = "";
      input.focus();
      return;
    }

    toast(`Voucher found: ${targetInvoice.challan_no} (${targetInvoice.student_name}). Opening Payment modal...`, "success");
    STATE.voucherCache = STATE.voucherCache || {};
    STATE.voucherCache[targetInvoice.id] = targetInvoice;
    openRecordPaymentModal(targetInvoice.id, targetInvoice.challan_no, balance);
    input.value = "";
  } catch (err) {
    toast("Error searching voucher: " + err.message, "error");
  }
}

async function sendWhatsAppFeeReminder(voucherId) {
  try {
    toast("Generating WhatsApp Fee Reminder...", "info");
    const res = await api("/communication/send-fee-reminder", {
      method: "POST",
      body: JSON.stringify({ voucher_id: voucherId }),
    });
    if (res.whatsapp_url) {
      window.open(res.whatsapp_url, "_blank");
      toast(`WhatsApp fee reminder opened for ${res.student_name}!`, "success");
    } else {
      toast("Reminder logged, but no mobile number available for WhatsApp", "warning");
    }
  } catch (err) {
    toast("Failed to send WhatsApp reminder: " + err.message, "error");
  }
}

async function printVoucher(invoiceId) {
  try {
    const v = await api(`/fees/invoices/${invoiceId}/voucher-print`);

    let itemRows = "";
    v.items.forEach((it) => {
      itemRows += `
        <tr>
          <td>${it.description}</td>
          <td style="text-align:right">${formatCurrency(it.amount)}</td>
        </tr>
      `;
    });

    const createCopy = (copyTitle) => `
      <div class="voucher-copy">
        <div class="voucher-copy-tag">${copyTitle}</div>
        <div class="voucher-header">
          <h2 class="voucher-school-name">${v.school_name}</h2>
          <p class="voucher-school-sub">${v.school_address} | Ph: ${v.school_phone}</p>
          <div class="voucher-doc-title">MONTHLY FEE VOUCHER</div>
        </div>

        <div style="text-align:center; margin: 4px 0 8px 0; padding: 4px; background: #fff; border: 1px solid #e2e8f0; border-radius: 4px;">
          ${generateBarcodeSvg(v.voucher_no || `V-${v.id}`, 32)}
          <div style="font-size: 8.5px; font-weight: 700; letter-spacing: 2px; color: #1e293b; margin-top: 2px;">*${v.voucher_no || `V-${v.id}`}*</div>
        </div>

        <div class="voucher-meta-grid">
          <div class="meta-row"><span class="meta-label">Voucher No:</span> <span>${v.voucher_no}</span></div>
          <div class="meta-row"><span class="meta-label">Billing Month:</span> <span>${v.billing_month}</span></div>
          <div class="meta-row"><span class="meta-label">Student:</span> <span>${v.student_name}</span></div>
          <div class="meta-row"><span class="meta-label">Father:</span> <span>${v.father_name || "—"}</span></div>
          <div class="meta-row"><span class="meta-label">Class:</span> <span>${v.class_name}</span></div>
          <div class="meta-row"><span class="meta-label">Student ID:</span> <span>${v.admission_no}</span></div>
          <div class="meta-row"><span class="meta-label">Due Date:</span> <span style="color:#d97706; font-weight:bold">${v.due_date}</span></div>
          <div class="meta-row"><span class="meta-label">Status:</span> <span>${v.status}</span></div>
        </div>

        <table class="voucher-items-table">
          <thead>
            <tr>
              <th>Fee Description</th>
              <th style="text-align:right">Amount</th>
            </tr>
          </thead>
          <tbody>
            ${itemRows}
            ${v.discount > 0 ? `<tr><td>Discount / Concession</td><td style="text-align:right; color:red">- ${formatCurrency(v.discount)}</td></tr>` : ""}
            ${v.fine > 0 ? `<tr><td>Late Fee Fine</td><td style="text-align:right">+ ${formatCurrency(v.fine)}</td></tr>` : ""}
          </tbody>
        </table>

        <div class="voucher-total-block">
          <span>TOTAL PAYABLE:</span>
          <span>${formatCurrency(v.total_payable)}</span>
        </div>
        ${v.amount_paid > 0 ? `<div style="display:flex; justify-content:space-between; font-size:10px; margin-top:2px;"><span>Amount Paid:</span> <span>${formatCurrency(v.amount_paid)}</span></div>` : ""}
        ${v.remaining_balance > 0 ? `<div style="display:flex; justify-content:space-between; font-size:10px; font-weight:bold; color:#b45309"><span>Balance Due:</span> <span>${formatCurrency(v.remaining_balance)}</span></div>` : ""}

        <div class="voucher-bank-box">
          <strong>Bank Deposit Info:</strong><br>
          Bank: ${v.bank_name}<br>
          A/C Title: ${v.account_title}<br>
          A/C No: ${v.account_no} (IBAN: ${v.iban})<br>
          <em>${v.instructions}</em>
        </div>

        <div style="display:flex; justify-content:space-between; align-items:center; background:#f0fdf4; border:1px solid #86efac; border-radius:4px; padding:4px 8px; margin-top:6px; font-size:9.5px;">
          <div>
            <strong style="color:#166534;">⚡ Raast / 1-Bill Quick Pay:</strong><br>
            <span>Bill Ref: <strong>${v.voucher_no || `V-${v.id}`}</strong></span> | <span>IBAN: <strong>${v.iban || 'PK36ALSH0000001234567'}</strong></span><br>
            <span style="color:#4b5563;">Easypaisa • JazzCash • SadaPay • All 1Link Bank Apps</span>
          </div>
          <div style="background:#166534; color:#fff; font-size:8px; font-weight:800; padding:3px 6px; border-radius:3px; text-align:center; line-height:1.2;">
            1-BILL<br>RAAST
          </div>
        </div>

        <div class="voucher-signatures">
          <div class="sign-line">Cashier / Bank Stamp</div>
          <div class="sign-line">Authorized Signatory</div>
        </div>
      </div>
    `;

    // 2-Part Voucher (School Copy & Student Copy)
    const printHtml = `
      <div class="voucher-sheet">
        ${createCopy("School Office Copy")}
        ${createCopy("Student / Bank Copy")}
      </div>
    `;

    const printContainer = document.getElementById("print-view-container");
    printContainer.innerHTML = printHtml;

    // Show preview modal with print button
    const previewModalHtml = `
      <div style="max-height: 500px; overflow-y: auto; padding: 10px; border: 1px solid #ddd; background: #fff">
        ${printHtml}
      </div>
      <div class="modal-footer">
        <button class="btn btn-outline" onclick="closeModal()">Close</button>
        <button class="btn btn-primary" onclick="window.print()">Print Voucher (PDF)</button>
      </div>
    `;

    openModal(`Monthly Fee Voucher — ${v.voucher_no}`, previewModalHtml, true);
  } catch (err) {
    toast("Error fetching voucher print data: " + err.message, "error");
  }
}

async function printPaymentReceipt(paymentId) {
  try {
    const r = await api(`/fees/payments/${paymentId}/receipt`);

    const receiptHtml = `
      <div class="receipt-sheet">
        <div class="receipt-header">
          <h2 style="margin:0; font-size:18px">${r.school_name}</h2>
          <p style="margin:2px 0; font-size:11px">${r.school_address} | Ph: ${r.school_phone}</p>
          <div class="receipt-title" style="margin-top:6px; background:#f1f5f9; padding:3px 8px; border-radius:4px; display:inline-block">OFFICIAL FEE PAYMENT RECEIPT</div>
        </div>

        <div style="display:grid; grid-template-columns:1fr 1fr; gap:6px; font-size:12px; margin-bottom:12px">
          <div>Receipt No: <strong>${r.receipt_no}</strong></div>
          <div>Date: <strong>${r.payment_date}</strong></div>
          <div>Student Name: <strong>${r.student_name}</strong></div>
          <div>Adm No: <strong>${r.admission_no}</strong></div>
          <div>Father: <strong>${r.father_name}</strong></div>
          <div>Class: <strong>${r.class_name}</strong></div>
          <div>Voucher No: <strong>${r.voucher_no}</strong></div>
          <div>Billing Period: <strong>${r.billing_period}</strong></div>
        </div>

        <div style="border-top:2px solid #222; border-bottom:2px solid #222; padding:10px 0; margin:10px 0;">
          <div style="display:flex; justify-content:space-between; font-size:14px; font-weight:bold">
            <span>Amount Received:</span>
            <span style="color:#059669">${formatCurrency(r.amount_paid)}</span>
          </div>
          <div style="display:flex; justify-content:space-between; font-size:11px; margin-top:4px; color:#555">
            <span>Payment Method:</span>
            <span>${r.payment_method} ${r.remarks ? `(${r.remarks})` : ""}</span>
          </div>
          <div style="display:flex; justify-content:space-between; font-size:11px; margin-top:4px">
            <span>Remaining Balance Due:</span>
            <span style="font-weight:bold">${formatCurrency(r.remaining_balance)}</span>
          </div>
        </div>

        <div style="display:flex; justify-content:space-between; margin-top:30px; font-size:10px">
          <div style="border-top:1px solid #333; width:45%; text-align:center; padding-top:4px">Cashier Signature</div>
          <div style="border-top:1px solid #333; width:45%; text-align:center; padding-top:4px">Official Stamp</div>
        </div>
      </div>
    `;

    document.getElementById("print-view-container").innerHTML = receiptHtml;

    const modalHtml = `
      <div style="padding:10px; background:#fff">
        ${receiptHtml}
      </div>
      <div class="modal-footer">
        <button class="btn btn-outline" onclick="closeModal()">Close</button>
        <button class="btn btn-primary" onclick="window.print()">Print Receipt</button>
      </div>
    `;

    openModal(`Payment Receipt — ${r.receipt_no}`, modalHtml);
  } catch (err) {
    toast("Error fetching receipt: " + err.message, "error");
  }
}

async function loadFeeStructures() {
  STATE.feeStructures = null; // fee amounts may have changed; admission form re-reads them
  try {
    const structures = await api("/fees/structures");
    const tbody = document.querySelector("#structures-table tbody");
    tbody.innerHTML = "";

    structures.forEach((s) => {
      tbody.insertAdjacentHTML("beforeend", `
        <tr>
          <td><strong>${s.name}</strong></td>
          <td>${(() => {
            const c = s.class_id ? STATE.classes.find((x) => x.id === s.class_id) : null;
            const cls = s.class_id ? (c ? escapeHtml(c.name) : `Class ${s.class_id}`) : "All classes";
            return (STATE.branches || []).length > 1 ? `${cls} <span class="text-muted text-xs">— ${escapeHtml(branchName(s.branch_id))}</span>` : cls;
          })()}</td>
          <td><strong>${formatCurrency(s.amount)}</strong></td>
          <td><span class="badge ${s.is_active ? 'badge-active' : 'badge-inactive'}">${s.is_active ? 'ACTIVE' : 'INACTIVE'}</span></td>
          <td style="text-align: right">
            <button class="btn btn-sm btn-link text-red" onclick="deleteFeeStructure(${s.id})">Deactivate</button>
          </td>
        </tr>
      `);
    });
  } catch (err) {
    console.error("Error loading fee structures:", err);
  }
}

function openAddStructureModal() {
  const firstBranch = (STATE.branches && STATE.branches[0] && STATE.branches[0].id) || 1;
  const classOptions = classOptionsForBranch(firstBranch, "All classes of this campus");
  const campusField = (STATE.branches || []).length > 1
    ? `<div class="field">
        <label>Campus *</label>
        <select name="branch_id" id="structure-branch">${branchOptionsHtml(firstBranch)}</select>
      </div>`
    : "";

  const html = `
    <form id="form-add-structure">
      ${campusField}
      <div class="field">
        <label>Fee Head Name *</label>
        <input name="name" placeholder="e.g. Monthly Tuition Fee, Transport Fee" required />
      </div>
      <div class="row">
        <div class="field">
          <label>Default Amount (${STATE.currency}) *</label>
          <input type="number" step="any" name="amount" required />
        </div>
        <div class="field">
          <label>Target Class</label>
          <select name="class_id" id="structure-class">${classOptions}</select>
        </div>
      </div>
      <div class="modal-footer">
        <button type="button" class="btn btn-outline" onclick="closeModal()">Cancel</button>
        <button type="submit" class="btn btn-primary">Create Fee Head</button>
      </div>
    </form>
  `;

  openModal("Add Fee Structure Head", html);

  document.getElementById("structure-branch")?.addEventListener("change", (e) => {
    document.getElementById("structure-class").innerHTML = classOptionsForBranch(parseInt(e.target.value), "All classes of this campus");
  });

  document.getElementById("form-add-structure").addEventListener("submit", async (e) => {
    e.preventDefault();
    const formData = new FormData(e.target);
    const payload = {
      branch_id: parseInt(formData.get("branch_id")) || firstBranch,
      name: formData.get("name").trim(),
      amount: parseFloat(formData.get("amount")),
      class_id: formData.get("class_id") ? parseInt(formData.get("class_id")) : null,
    };

    try {
      await api("/fees/structures", {
        method: "POST",
        body: JSON.stringify(payload),
      });
      closeModal();
      STATE.feeStructures = null;
      loadFeeStructures();
    } catch (err) {
      toast("Error adding fee head: " + err.message, "error");
    }
  });
}

async function deleteFeeStructure(id) {
  if (!confirm("Deactivate this fee head?")) return;
  try {
    await api(`/fees/structures/${id}`, { method: "DELETE" });
    toast("Fee type removed. It will not be added to new vouchers.", "success");
    loadFeeStructures();
  } catch (err) {
    toast("Failed: " + err.message, "error");
  }
}

// ==========================================================================
// MODULE 6: REPORTS
// ==========================================================================

async function loadReport(reportType) {
  if (reportType === "daily") {
    try {
      const data = await api("/reports/daily-collection");
      document.getElementById("report-daily-total").textContent = formatCurrency(data.total_collected);
      const tbody = document.querySelector("#report-daily-table tbody");
      tbody.innerHTML = "";

      if (data.records.length === 0) {
        tbody.innerHTML = `<tr><td colspan="9" class="text-center text-muted py-4">No payments recorded</td></tr>`;
        return;
      }

      renderPaged("report-daily", tbody, data.records, (r) => `
          <tr>
            <td><strong>${r.receipt_no}</strong></td>
            <td>${r.paid_at}</td>
            <td>${r.student_name}</td>
            <td>${r.admission_no}</td>
            <td><span class="badge badge-light">${r.class_name}</span></td>
            <td>${r.voucher_no}</td>
            <td><strong class="text-emerald">${formatCurrency(r.amount)}</strong></td>
            <td><span class="badge badge-success">${r.method}</span></td>
            <td>${r.remarks || "—"}</td>
          </tr>
        `, 9, "payments");
    } catch (err) {
      console.error(err);
    }
  } else if (reportType === "classwise") {
    const month = document.getElementById("report-classwise-month")?.value || new Date().getMonth() + 1;
    try {
      const data = await api(`/reports/class-wise?month=${month}`);
      const tbody = document.querySelector("#report-classwise-table tbody");
      tbody.innerHTML = "";

      data.classes.forEach((c) => {
        tbody.insertAdjacentHTML("beforeend", `
          <tr>
            <td><strong>${c.class_name}</strong></td>
            <td>${c.student_count}</td>
            <td>${c.vouchers_generated}</td>
            <td>${formatCurrency(c.total_invoiced)}</td>
            <td class="text-emerald font-semibold">${formatCurrency(c.total_collected)}</td>
            <td class="${c.total_outstanding > 0 ? 'text-amber font-semibold' : 'text-emerald'}">${formatCurrency(c.total_outstanding)}</td>
            <td><strong>${c.recovery_rate}%</strong></td>
          </tr>
        `);
      });
    } catch (err) {
      console.error(err);
    }
  } else if (reportType === "defaulters") {
    try {
      const data = await api("/reports/defaulters");
      document.getElementById("report-defaulter-total").textContent = formatCurrency(data.total_defaulter_amount);
      const tbody = document.querySelector("#report-defaulters-table tbody");
      tbody.innerHTML = "";

      if (data.records.length === 0) {
        tbody.innerHTML = `<tr><td colspan="11" class="text-center text-emerald py-4">All students are cleared! Zero overdue defaulters.</td></tr>`;
        return;
      }

      renderPaged("report-defaulters", tbody, data.records, (d) => `
          <tr>
            <td><strong>${d.voucher_no}</strong></td>
            <td><strong>${d.student_name}</strong></td>
            <td>${d.father_name || "—"}</td>
            <td><span class="badge badge-light">${d.class_name}</span></td>
            <td><a href="tel:${d.parent_phone}" style="color:var(--primary)">${d.parent_phone}</a></td>
            <td>${d.billing_month}</td>
            <td>${d.due_date}</td>
            <td><span class="badge badge-danger">${d.days_overdue} days</span></td>
            <td>${formatCurrency(d.amount)}</td>
            <td>${formatCurrency(d.paid)}</td>
            <td><strong class="text-red">${formatCurrency(d.balance_due)}</strong></td>
          </tr>
        `, 11, "unpaid vouchers");
    } catch (err) {
      console.error(err);
    }
  }
}

function exportActiveReport() {
  const activeReport = document.querySelector(".subtab-btn[data-report].active")?.getAttribute("data-report") || "daily";
  if (activeReport === "daily") {
    downloadFile(`/reports/export-csv?report_type=payments`, "payments.csv");
  } else if (activeReport === "defaulters") {
    downloadFile(`/reports/export-csv?report_type=defaulters`, "defaulters.csv");
  } else {
    downloadFile(`/reports/export-csv?report_type=students`, "students.csv");
  }
}

// ==========================================================================
// MODULE 7: SETTINGS
// ==========================================================================

async function loadSettingsForm() {
  try {
    const s = await api("/settings");
    STATE.schoolProfile = s;

    document.getElementById("set-school-name").value = s.school_name || "";
    document.getElementById("set-school-tagline").value = s.tagline || "";
    document.getElementById("set-school-phone").value = s.contact_phone || "";
    document.getElementById("set-school-email").value = s.contact_email || "";
    document.getElementById("set-school-address").value = s.address || "";
    document.getElementById("set-currency").value = s.currency_symbol || "Rs.";
    document.getElementById("set-session").value = s.current_session || "2025-2026";

    document.getElementById("set-bank-name").value = s.bank_name || "";
    document.getElementById("set-account-title").value = s.bank_account_title || "";
    document.getElementById("set-account-number").value = s.bank_account_number || "";
    document.getElementById("set-iban").value = s.bank_iban || "";
    document.getElementById("set-instructions").value = s.challan_instructions || "";

    // Load available database snapshots
    loadBackupSnapshots();
  } catch (err) {
    console.error("Error loading settings:", err);
  }
}

async function saveSchoolSettings(e) {
  e.preventDefault();
  const payload = {
    school_name: document.getElementById("set-school-name").value.trim(),
    tagline: document.getElementById("set-school-tagline").value.trim(),
    contact_phone: document.getElementById("set-school-phone").value.trim(),
    contact_email: document.getElementById("set-school-email").value.trim(),
    address: document.getElementById("set-school-address").value.trim(),
    currency_symbol: document.getElementById("set-currency").value.trim(),
    current_session: document.getElementById("set-session").value.trim(),
  };

  try {
    const updated = await api("/settings", {
      method: "PUT",
      body: JSON.stringify(payload),
    });
    toast("School profile settings saved successfully!", "success");
    STATE.schoolProfile = updated;
    document.getElementById("topbar-school-name").textContent = updated.school_name;
    document.getElementById("sidebar-session").textContent = updated.current_session;
  } catch (err) {
    toast("Failed to save: " + err.message, "error");
  }
}

async function saveBankSettings(e) {
  e.preventDefault();
  const payload = {
    bank_name: document.getElementById("set-bank-name").value.trim(),
    bank_account_title: document.getElementById("set-account-title").value.trim(),
    bank_account_number: document.getElementById("set-account-number").value.trim(),
    bank_iban: document.getElementById("set-iban").value.trim(),
    challan_instructions: document.getElementById("set-instructions").value.trim(),
  };

  try {
    await api("/settings", {
      method: "PUT",
      body: JSON.stringify(payload),
    });
    toast("Bank deposit and voucher settings saved successfully!", "success");
  } catch (err) {
    toast("Failed to save: " + err.message, "error");
  }
}

async function changeAdminPassword(e) {
  e.preventDefault();
  const current_password = document.getElementById("pwd-current").value;
  const new_password = document.getElementById("pwd-new").value;
  const confirm = document.getElementById("pwd-confirm").value;

  if (new_password !== confirm) {
    toast("New passwords do not match!", "error");
    return;
  }

  const btn = e.target.querySelector('button[type="submit"]');
  if (btn?.disabled) return;
  const label = btn ? btn.innerHTML : "";
  if (btn) { btn.disabled = true; btn.textContent = "Changing…"; }
  try {
    const res = await api("/settings/change-password", {
      method: "POST",
      body: JSON.stringify({ current_password, new_password }),
    });
    toast(res.message + ". Use the new password next time you log in.", "success", 7000);
    e.target.reset();
  } catch (err) {
    toast("Error changing password: " + err.message, "error");
  } finally {
    if (btn) { btn.disabled = false; btn.innerHTML = label; }
  }
}

// ==========================================================================
// MODULE 8: ACCOUNTS & EXPENSES
// ==========================================================================

async function loadAccounts() {
  const month = document.getElementById("filter-expense-month")?.value || "";
  const year = document.getElementById("filter-expense-year")?.value || "";
  const params = [];
  if (month) params.push(`month=${month}`);
  if (year) params.push(`year=${year}`);
  const qs = params.length ? `?${params.join("&")}` : "";

  try {
    const [summary, expenses] = await Promise.all([
      api(`/accounts/summary${qs}`),
      api(`/accounts/expenses${qs}`),
    ]);
    document.getElementById("accounts-total-collection").textContent = formatCurrency(summary.total_fee_collection);
    document.getElementById("accounts-total-expenses").textContent = formatCurrency(summary.total_expenses);
    document.getElementById("accounts-net").textContent = formatCurrency(summary.net);

    const tbody = document.querySelector("#expenses-main-table tbody");
    tbody.innerHTML = "";
    if (expenses.length === 0) {
      tbody.innerHTML = `<tr><td colspan="7" class="text-center text-muted py-4">No expenses recorded for this period</td></tr>`;
      return;
    }
    expenses.forEach((exp) => {
      tbody.insertAdjacentHTML("beforeend", `
        <tr>
          <td>${exp.date}</td>
          <td><strong>${exp.title}</strong>${exp.notes ? `<br><span class="text-muted text-xs">${exp.notes}</span>` : ""}</td>
          <td><span class="badge badge-light">${exp.category_name || "Uncategorized"}</span></td>
          <td>${formatCurrency(exp.amount)}</td>
          <td>${(exp.payment_method || "cash").toUpperCase()}</td>
          <td>${exp.paid_to || "—"}</td>
          <td style="text-align: right">
            <button class="btn btn-sm btn-link text-red" onclick="deleteExpense(${exp.id})">Delete</button>
          </td>
        </tr>
      `);
    });
  } catch (err) {
    console.error("Error loading accounts:", err);
  }
}

function openAddExpenseModal() {
  const html = `
    <form id="add-expense-form">
      <div class="field">
        <label for="exp-title">Expense Title *</label>
        <input id="exp-title" required placeholder="e.g. Electricity Bill" />
      </div>
      <div class="row">
        <div class="field">
          <label for="exp-amount">Amount (Rs.) *</label>
          <input id="exp-amount" type="number" step="0.01" min="0.01" required />
        </div>
        <div class="field">
          <label for="exp-date">Date *</label>
          <input id="exp-date" type="date" required value="${new Date().toISOString().slice(0, 10)}" />
        </div>
      </div>
      <div class="row">
        <div class="field">
          <label for="exp-category">Category (type any name — created automatically if new)</label>
          <input id="exp-category" list="expense-category-list" placeholder="e.g. Utilities, Rent, Supplies" required />
          <datalist id="expense-category-list"></datalist>
        </div>
        <div class="field">
          <label for="exp-method">Payment Method</label>
          <select id="exp-method">
            <option value="cash">Cash</option>
            <option value="bank">Bank</option>
            <option value="cheque">Cheque</option>
            <option value="online">Online</option>
          </select>
        </div>
      </div>
      <div class="row">
        <div class="field">
          <label for="exp-paid-to">Paid To</label>
          <input id="exp-paid-to" placeholder="Vendor / payee name" />
        </div>
        <div class="field">
          <label for="exp-receipt">Receipt No.</label>
          <input id="exp-receipt" />
        </div>
      </div>
      <div class="field">
        <label for="exp-notes">Notes</label>
        <textarea id="exp-notes" rows="2"></textarea>
      </div>
      <div class="modal-footer">
        <button type="button" class="btn btn-outline" onclick="closeModal()">Cancel</button>
        <button type="submit" class="btn btn-primary">Record Expense</button>
      </div>
    </form>
  `;
  openModal("Record New Expense", html);

  api("/accounts/categories")
    .then((cats) => {
      const list = document.getElementById("expense-category-list");
      if (list) list.innerHTML = cats.map((c) => `<option value="${c.name}"></option>`).join("");
    })
    .catch(() => {});

  document.getElementById("add-expense-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    try {
      await api("/accounts/expenses", {
        method: "POST",
        body: JSON.stringify({
          branch_id: 1,
          category_name: document.getElementById("exp-category").value.trim(),
          title: document.getElementById("exp-title").value.trim(),
          amount: parseFloat(document.getElementById("exp-amount").value),
          date: document.getElementById("exp-date").value,
          payment_method: document.getElementById("exp-method").value,
          paid_to: document.getElementById("exp-paid-to").value.trim() || null,
          receipt_no: document.getElementById("exp-receipt").value.trim() || null,
          notes: document.getElementById("exp-notes").value.trim() || null,
        }),
      });
      closeModal();
      toast("Expense recorded successfully!", "success");
      loadAccounts();
    } catch (err) {
      toast("Error recording expense: " + err.message, "error");
    }
  });
}

async function deleteExpense(id) {
  if (!confirm("Delete this expense record?")) return;
  try {
    const res = await api(`/accounts/expenses/${id}`, { method: "DELETE" });
    toast(res.message, "success");
    loadAccounts();
  } catch (err) {
    toast("Failed to delete expense: " + err.message, "error");
  }
}

// ==========================================================================
// MODULE 9: PAYROLL
// ==========================================================================

async function loadPayroll() {
  const month = document.getElementById("filter-payroll-month")?.value || "";
  const year = document.getElementById("filter-payroll-year")?.value || "";
  const params = [];
  if (month) params.push(`month=${month}`);
  if (year) params.push(`year=${year}`);
  const qs = params.length ? `?${params.join("&")}` : "";

  try {
    const slips = await api(`/payroll/slips${qs}`);
    document.getElementById("payroll-filtered-count").textContent = slips.length;

    const tbody = document.querySelector("#payroll-main-table tbody");
    tbody.innerHTML = "";
    if (slips.length === 0) {
      tbody.innerHTML = `<tr><td colspan="8" class="text-center text-muted py-4">No payroll slips for this period. Use "Generate Monthly Payroll" to create them.</td></tr>`;
      return;
    }
    slips.forEach((s) => {
      tbody.insertAdjacentHTML("beforeend", `
        <tr>
          <td><strong>${s.staff_name || "Staff #" + s.staff_id}</strong></td>
          <td>${getMonthName(s.month)} ${s.year}</td>
          <td>${formatCurrency(s.basic_salary)}</td>
          <td>${formatCurrency(s.total_allowances)}</td>
          <td>${formatCurrency(s.total_deductions)}</td>
          <td><strong>${formatCurrency(s.net_salary)}</strong></td>
          <td><span class="badge badge-${s.status}">${s.status.toUpperCase()}</span></td>
          <td style="text-align: right">
            ${s.status === "unpaid" ? `<button class="btn btn-sm btn-outline" onclick="markSlipPaid(${s.id})">Mark Paid</button>` : "—"}
          </td>
        </tr>
      `);
    });
  } catch (err) {
    console.error("Error loading payroll:", err);
  }
}

async function openSalaryStructureModal() {
  let staffOptions = "";
  try {
    const staff = await api("/staff");
    staffOptions = staff.map((s) => `<option value="${s.id}">${s.name} (${s.designation || "Staff"})</option>`).join("");
  } catch (_) {}

  const html = `
    <form id="salary-structure-form">
      <div class="field">
        <label for="sal-staff">Staff Member *</label>
        <select id="sal-staff" required><option value="">Select staff...</option>${staffOptions}</select>
      </div>
      <div class="row">
        <div class="field">
          <label for="sal-basic">Basic Salary *</label>
          <input id="sal-basic" type="number" step="0.01" min="0" required />
        </div>
        <div class="field">
          <label for="sal-medical">Medical Allowance</label>
          <input id="sal-medical" type="number" step="0.01" min="0" value="0" />
        </div>
      </div>
      <div class="row">
        <div class="field">
          <label for="sal-transport">Transport Allowance</label>
          <input id="sal-transport" type="number" step="0.01" min="0" value="0" />
        </div>
        <div class="field">
          <label for="sal-other-allow">Other Allowances</label>
          <input id="sal-other-allow" type="number" step="0.01" min="0" value="0" />
        </div>
      </div>
      <div class="row">
        <div class="field">
          <label for="sal-tax">Tax Deduction</label>
          <input id="sal-tax" type="number" step="0.01" min="0" value="0" />
        </div>
        <div class="field">
          <label for="sal-other-ded">Other Deductions</label>
          <input id="sal-other-ded" type="number" step="0.01" min="0" value="0" />
        </div>
      </div>
      <div class="modal-footer">
        <button type="button" class="btn btn-outline" onclick="closeModal()">Cancel</button>
        <button type="submit" class="btn btn-primary">Save Salary Structure</button>
      </div>
    </form>
  `;
  openModal("Set Staff Salary Structure", html);

  document.getElementById("salary-structure-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    try {
      await api("/payroll/salary-structures", {
        method: "PUT",
        body: JSON.stringify({
          staff_id: parseInt(document.getElementById("sal-staff").value),
          basic_salary: parseFloat(document.getElementById("sal-basic").value),
          medical_allowance: parseFloat(document.getElementById("sal-medical").value) || 0,
          transport_allowance: parseFloat(document.getElementById("sal-transport").value) || 0,
          other_allowances: parseFloat(document.getElementById("sal-other-allow").value) || 0,
          tax_deduction: parseFloat(document.getElementById("sal-tax").value) || 0,
          other_deductions: parseFloat(document.getElementById("sal-other-ded").value) || 0,
        }),
      });
      closeModal();
      toast("Salary structure saved!", "success");
    } catch (err) {
      toast("Error saving salary structure: " + err.message, "error");
    }
  });
}

function openGeneratePayrollModal() {
  const now = new Date();
  const html = `
    <form id="generate-payroll-form">
      <p class="text-muted text-sm mb-3">Generates one payroll slip per active staff member who has a salary structure configured, for the selected month. Staff already paid for that month are skipped.</p>
      <div class="row">
        <div class="field">
          <label for="gen-payroll-month">Month *</label>
          <select id="gen-payroll-month" required>
            ${["January","February","March","April","May","June","July","August","September","October","November","December"]
              .map((m, i) => `<option value="${i + 1}" ${i + 1 === now.getMonth() + 1 ? "selected" : ""}>${m}</option>`)
              .join("")}
          </select>
        </div>
        <div class="field">
          <label for="gen-payroll-year">Year *</label>
          <input id="gen-payroll-year" type="number" required value="${now.getFullYear()}" />
        </div>
      </div>
      <div class="modal-footer">
        <button type="button" class="btn btn-outline" onclick="closeModal()">Cancel</button>
        <button type="submit" class="btn btn-primary">Generate Payroll</button>
      </div>
    </form>
  `;
  openModal("Generate Monthly Payroll", html);

  document.getElementById("generate-payroll-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    try {
      const res = await api("/payroll/generate", {
        method: "POST",
        body: JSON.stringify({
          branch_id: 1,
          month: parseInt(document.getElementById("gen-payroll-month").value),
          year: parseInt(document.getElementById("gen-payroll-year").value),
        }),
      });
      closeModal();
      toast(`Generated ${res.length} payroll slip(s).`, "success");
      loadPayroll();
    } catch (err) {
      toast("Error generating payroll: " + err.message, "error");
    }
  });
}

async function markSlipPaid(id) {
  if (!confirm("Mark this payroll slip as paid?")) return;
  try {
    await api(`/payroll/slips/${id}/mark-paid`, {
      method: "POST",
      body: JSON.stringify({ payment_method: "bank_transfer" }),
    });
    toast("Payroll slip marked as paid.", "success");
    loadPayroll();
  } catch (err) {
    toast("Failed to update payroll slip: " + err.message, "error");
  }
}

// ==========================================================================
// MODULE 10: TRANSPORT
// ==========================================================================

async function loadTransport() {
  try {
    const [vehicles, routes, allocations] = await Promise.all([
      api("/transport/vehicles"),
      api("/transport/routes"),
      api("/transport/allocations"),
    ]);
    STATE.vehicles = vehicles;
    STATE.routes = routes;

    const vTbody = document.querySelector("#vehicles-main-table tbody");
    vTbody.innerHTML = vehicles.length === 0
      ? `<tr><td colspan="6" class="text-center text-muted py-4">No vehicles registered</td></tr>`
      : vehicles.map((v) => `
        <tr>
          <td><strong>${v.vehicle_number}</strong></td>
          <td>${v.vehicle_model || "—"}</td>
          <td>${v.driver_name}</td>
          <td>${v.driver_phone}</td>
          <td>${v.capacity}</td>
          <td style="text-align: right"><button class="btn btn-sm btn-link text-red" onclick="deleteVehicle(${v.id})">Delete</button></td>
        </tr>
      `).join("");

    const rTbody = document.querySelector("#routes-main-table tbody");
    rTbody.innerHTML = routes.length === 0
      ? `<tr><td colspan="6" class="text-center text-muted py-4">No routes configured</td></tr>`
      : routes.map((r) => `
        <tr>
          <td><strong>${r.route_title}</strong></td>
          <td>${r.vehicle_number || "—"}</td>
          <td>${r.start_point || "—"}</td>
          <td>${r.end_point || "—"}</td>
          <td>${formatCurrency(r.fare)}</td>
          <td style="text-align: right"><button class="btn btn-sm btn-link text-red" onclick="deleteRoute(${r.id})">Delete</button></td>
        </tr>
      `).join("");

    const aTbody = document.querySelector("#allocations-main-table tbody");
    aTbody.innerHTML = allocations.length === 0
      ? `<tr><td colspan="4" class="text-center text-muted py-4">No students assigned to routes yet</td></tr>`
      : allocations.map((a) => `
        <tr>
          <td><strong>${a.student_name || "Student #" + a.student_id}</strong></td>
          <td>${a.route_title || "—"}</td>
          <td>${a.pickup_point || "—"}</td>
          <td style="text-align: right"><button class="btn btn-sm btn-link text-red" onclick="deleteAllocation(${a.id})">Remove</button></td>
        </tr>
      `).join("");
  } catch (err) {
    console.error("Error loading transport:", err);
  }
}

function openAddVehicleModal() {
  const html = `
    <form id="add-vehicle-form">
      <div class="row">
        <div class="field">
          <label for="veh-number">Vehicle Number *</label>
          <input id="veh-number" required placeholder="e.g. KHI-4455" />
        </div>
        <div class="field">
          <label for="veh-model">Model</label>
          <input id="veh-model" placeholder="e.g. Toyota Coaster" />
        </div>
      </div>
      <div class="row">
        <div class="field">
          <label for="veh-driver">Driver Name *</label>
          <input id="veh-driver" required />
        </div>
        <div class="field">
          <label for="veh-driver-phone">Driver Phone *</label>
          <input id="veh-driver-phone" required />
        </div>
      </div>
      <div class="field">
        <label for="veh-capacity">Seating Capacity</label>
        <input id="veh-capacity" type="number" min="1" value="30" />
      </div>
      <div class="modal-footer">
        <button type="button" class="btn btn-outline" onclick="closeModal()">Cancel</button>
        <button type="submit" class="btn btn-primary">Add Vehicle</button>
      </div>
    </form>
  `;
  openModal("Add Transport Vehicle", html);

  document.getElementById("add-vehicle-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    try {
      await api("/transport/vehicles", {
        method: "POST",
        body: JSON.stringify({
          branch_id: 1,
          vehicle_number: document.getElementById("veh-number").value.trim(),
          vehicle_model: document.getElementById("veh-model").value.trim() || null,
          driver_name: document.getElementById("veh-driver").value.trim(),
          driver_phone: document.getElementById("veh-driver-phone").value.trim(),
          capacity: parseInt(document.getElementById("veh-capacity").value) || 30,
        }),
      });
      closeModal();
      toast("Vehicle added!", "success");
      loadTransport();
    } catch (err) {
      toast("Error adding vehicle: " + err.message, "error");
    }
  });
}

async function deleteVehicle(id) {
  if (!confirm("Delete this vehicle?")) return;
  try {
    const res = await api(`/transport/vehicles/${id}`, { method: "DELETE" });
    toast(res.message, "success");
    loadTransport();
  } catch (err) {
    toast("Failed to delete vehicle: " + err.message, "error");
  }
}

function openAddRouteModal() {
  const vehicleOptions = (STATE.vehicles || []).map((v) => `<option value="${v.id}">${v.vehicle_number} (${v.driver_name})</option>`).join("");
  const html = `
    <form id="add-route-form">
      <div class="field">
        <label for="route-title">Route Name *</label>
        <input id="route-title" required placeholder="e.g. North Nazimabad to Campus" />
      </div>
      <div class="field">
        <label for="route-vehicle">Assign Vehicle (optional)</label>
        <select id="route-vehicle"><option value="">No vehicle yet</option>${vehicleOptions}</select>
      </div>
      <div class="row">
        <div class="field">
          <label for="route-start">Start Point</label>
          <input id="route-start" />
        </div>
        <div class="field">
          <label for="route-end">End Point</label>
          <input id="route-end" value="Campus" />
        </div>
      </div>
      <div class="field">
        <label for="route-fare">Monthly Fare (Rs.)</label>
        <input id="route-fare" type="number" step="0.01" min="0" value="0" />
      </div>
      <div class="modal-footer">
        <button type="button" class="btn btn-outline" onclick="closeModal()">Cancel</button>
        <button type="submit" class="btn btn-primary">Add Route</button>
      </div>
    </form>
  `;
  openModal("Add Transport Route", html);

  document.getElementById("add-route-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    try {
      const vehicleId = document.getElementById("route-vehicle").value;
      await api("/transport/routes", {
        method: "POST",
        body: JSON.stringify({
          branch_id: 1,
          vehicle_id: vehicleId ? parseInt(vehicleId) : null,
          route_title: document.getElementById("route-title").value.trim(),
          start_point: document.getElementById("route-start").value.trim() || null,
          end_point: document.getElementById("route-end").value.trim() || null,
          fare: parseFloat(document.getElementById("route-fare").value) || 0,
        }),
      });
      closeModal();
      toast("Route added!", "success");
      loadTransport();
    } catch (err) {
      toast("Error adding route: " + err.message, "error");
    }
  });
}

async function deleteRoute(id) {
  if (!confirm("Delete this route?")) return;
  try {
    const res = await api(`/transport/routes/${id}`, { method: "DELETE" });
    toast(res.message, "success");
    loadTransport();
  } catch (err) {
    toast("Failed to delete route: " + err.message, "error");
  }
}

async function openAddAllocationModal() {
  let studentOptions = "";
  try {
    const students = await api("/students");
    studentOptions = students.map((s) => `<option value="${s.id}">${s.admission_no} — ${s.first_name} ${s.last_name || ""}</option>`).join("");
  } catch (_) {}
  const routeOptions = (STATE.routes || []).map((r) => `<option value="${r.id}">${r.route_title}</option>`).join("");

  const html = `
    <form id="add-allocation-form">
      <div class="field">
        <label for="alloc-student">Student *</label>
        <select id="alloc-student" required><option value="">Select student...</option>${studentOptions}</select>
      </div>
      <div class="field">
        <label for="alloc-route">Route *</label>
        <select id="alloc-route" required><option value="">Select route...</option>${routeOptions}</select>
      </div>
      <div class="field">
        <label for="alloc-pickup">Pickup Point</label>
        <input id="alloc-pickup" />
      </div>
      <div class="modal-footer">
        <button type="button" class="btn btn-outline" onclick="closeModal()">Cancel</button>
        <button type="submit" class="btn btn-primary">Assign to Route</button>
      </div>
    </form>
  `;
  openModal("Assign Student to Transport Route", html);

  document.getElementById("add-allocation-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    try {
      await api("/transport/allocations", {
        method: "POST",
        body: JSON.stringify({
          student_id: parseInt(document.getElementById("alloc-student").value),
          route_id: parseInt(document.getElementById("alloc-route").value),
          pickup_point: document.getElementById("alloc-pickup").value.trim() || null,
        }),
      });
      closeModal();
      toast("Student assigned to route!", "success");
      loadTransport();
    } catch (err) {
      toast("Error assigning student: " + err.message, "error");
    }
  });
}

async function deleteAllocation(id) {
  if (!confirm("Remove this student's transport assignment?")) return;
  try {
    const res = await api(`/transport/allocations/${id}`, { method: "DELETE" });
    toast(res.message, "success");
    loadTransport();
  } catch (err) {
    toast("Failed to remove assignment: " + err.message, "error");
  }
}

// ==========================================================================
// MODULE 11: LIBRARY
// ==========================================================================

async function loadLibrary() {
  const search = document.getElementById("filter-book-search")?.value || "";
  try {
    const [books, issues] = await Promise.all([
      api(`/library/books${search ? "?search=" + encodeURIComponent(search) : ""}`),
      api("/library/issues?status=issued"),
    ]);
    STATE.books = books;

    const bTbody = document.querySelector("#books-main-table tbody");
    bTbody.innerHTML = books.length === 0
      ? `<tr><td colspan="6" class="text-center text-muted py-4">No books in catalog</td></tr>`
      : books.map((b) => `
        <tr>
          <td><strong>${b.title}</strong></td>
          <td>${b.author}</td>
          <td>${b.isbn || "—"}</td>
          <td><span class="badge badge-light">${b.category || "General"}</span></td>
          <td>${b.available_copies} / ${b.total_copies}</td>
          <td style="text-align: right"><button class="btn btn-sm btn-link text-red" onclick="deleteBook(${b.id})">Delete</button></td>
        </tr>
      `).join("");

    const iTbody = document.querySelector("#issues-main-table tbody");
    iTbody.innerHTML = issues.length === 0
      ? `<tr><td colspan="6" class="text-center text-muted py-4">No books currently on loan</td></tr>`
      : issues.map((i) => `
        <tr>
          <td><strong>${i.book_title || "Book #" + i.book_id}</strong></td>
          <td>${i.student_name || i.staff_name || "—"}</td>
          <td>${i.issue_date}</td>
          <td>${i.due_date}</td>
          <td><span class="badge badge-warning">${i.status.toUpperCase()}</span></td>
          <td style="text-align: right"><button class="btn btn-sm btn-outline" onclick="returnBook(${i.id})">Mark Returned</button></td>
        </tr>
      `).join("");
  } catch (err) {
    console.error("Error loading library:", err);
  }
}

function openAddBookModal() {
  const html = `
    <form id="add-book-form">
      <div class="row">
        <div class="field">
          <label for="book-title">Title *</label>
          <input id="book-title" required />
        </div>
        <div class="field">
          <label for="book-author">Author *</label>
          <input id="book-author" required />
        </div>
      </div>
      <div class="row">
        <div class="field">
          <label for="book-isbn">ISBN</label>
          <input id="book-isbn" />
        </div>
        <div class="field">
          <label for="book-category">Category</label>
          <input id="book-category" placeholder="e.g. Science, Islamic, Literature" />
        </div>
      </div>
      <div class="row">
        <div class="field">
          <label for="book-copies">Total Copies</label>
          <input id="book-copies" type="number" min="1" value="1" />
        </div>
        <div class="field">
          <label for="book-shelf">Shelf Location</label>
          <input id="book-shelf" />
        </div>
      </div>
      <div class="modal-footer">
        <button type="button" class="btn btn-outline" onclick="closeModal()">Cancel</button>
        <button type="submit" class="btn btn-primary">Add Book</button>
      </div>
    </form>
  `;
  openModal("Add Book to Catalog", html);

  document.getElementById("add-book-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    try {
      await api("/library/books", {
        method: "POST",
        body: JSON.stringify({
          branch_id: 1,
          title: document.getElementById("book-title").value.trim(),
          author: document.getElementById("book-author").value.trim(),
          isbn: document.getElementById("book-isbn").value.trim() || null,
          category: document.getElementById("book-category").value.trim() || null,
          total_copies: parseInt(document.getElementById("book-copies").value) || 1,
          shelf_location: document.getElementById("book-shelf").value.trim() || null,
        }),
      });
      closeModal();
      toast("Book added to catalog!", "success");
      loadLibrary();
    } catch (err) {
      toast("Error adding book: " + err.message, "error");
    }
  });
}

async function deleteBook(id) {
  if (!confirm("Remove this book from the catalog?")) return;
  try {
    const res = await api(`/library/books/${id}`, { method: "DELETE" });
    toast(res.message, "success");
    loadLibrary();
  } catch (err) {
    toast("Failed to delete book: " + err.message, "error");
  }
}

async function openIssueBookModal() {
  let studentOptions = "";
  try {
    const students = await api("/students");
    studentOptions = students.map((s) => `<option value="${s.id}">${s.admission_no} — ${s.first_name} ${s.last_name || ""}</option>`).join("");
  } catch (_) {}
  const bookOptions = (STATE.books || []).filter((b) => b.available_copies > 0)
    .map((b) => `<option value="${b.id}">${b.title} (${b.available_copies} available)</option>`).join("");

  const today = new Date().toISOString().slice(0, 10);
  const _due = new Date(Date.now() + 14 * 24 * 60 * 60 * 1000);
  const dueDate = `${_due.getFullYear()}-${String(_due.getMonth() + 1).padStart(2, "0")}-${String(_due.getDate()).padStart(2, "0")}`;

  const html = `
    <form id="issue-book-form">
      <div class="field">
        <label for="issue-book">Book *</label>
        <select id="issue-book" required><option value="">Select book...</option>${bookOptions}</select>
      </div>
      <div class="field">
        <label for="issue-student">Student *</label>
        <select id="issue-student" required><option value="">Select student...</option>${studentOptions}</select>
      </div>
      <div class="row">
        <div class="field">
          <label for="issue-date">Issue Date</label>
          <input id="issue-date" type="date" value="${today}" />
        </div>
        <div class="field">
          <label for="issue-due">Due Date</label>
          <input id="issue-due" type="date" value="${dueDate}" />
        </div>
      </div>
      <div class="modal-footer">
        <button type="button" class="btn btn-outline" onclick="closeModal()">Cancel</button>
        <button type="submit" class="btn btn-primary">Issue Book</button>
      </div>
    </form>
  `;
  openModal("Issue a Book", html);

  document.getElementById("issue-book-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    try {
      await api("/library/issues", {
        method: "POST",
        body: JSON.stringify({
          book_id: parseInt(document.getElementById("issue-book").value),
          student_id: parseInt(document.getElementById("issue-student").value),
          issue_date: document.getElementById("issue-date").value,
          due_date: document.getElementById("issue-due").value,
        }),
      });
      closeModal();
      toast("Book issued!", "success");
      loadLibrary();
    } catch (err) {
      toast("Error issuing book: " + err.message, "error");
    }
  });
}

async function returnBook(issueId) {
  if (!confirm("Mark this book as returned?")) return;
  try {
    await api(`/library/issues/${issueId}/return`, {
      method: "POST",
      body: JSON.stringify({}),
    });
    toast("Book marked as returned.", "success");
    loadLibrary();
  } catch (err) {
    toast("Failed to mark as returned: " + err.message, "error");
  }
}

// ==========================================================================
// MODULE 12: NOTICES
// ==========================================================================

async function loadNotices() {
  try {
    const notices = await api("/communication/notices?active_only=false");
    const tbody = document.querySelector("#notices-main-table tbody");
    tbody.innerHTML = notices.length === 0
      ? `<tr><td colspan="5" class="text-center text-muted py-4">No notices posted yet</td></tr>`
      : notices.map((n) => `
        <tr>
          <td><strong>${n.title}</strong><br><span class="text-muted text-xs">${n.content}</span></td>
          <td><span class="badge badge-light">${n.target_audience}</span></td>
          <td><span class="badge ${n.priority === "urgent" ? "badge-danger" : "badge-light"}">${n.priority.toUpperCase()}</span></td>
          <td>${fmtServerTime(n.created_at, false)}</td>
          <td style="text-align: right"><button class="btn btn-sm btn-link text-red" onclick="deleteNotice(${n.id})">Delete</button></td>
        </tr>
      `).join("");
  } catch (err) {
    console.error("Error loading notices:", err);
  }
}

function openAddNoticeModal() {
  const html = `
    <form id="add-notice-form">
      <div class="field">
        <label for="notice-title">Title *</label>
        <input id="notice-title" required />
      </div>
      <div class="field">
        <label for="notice-content">Content *</label>
        <textarea id="notice-content" rows="4" required></textarea>
      </div>
      <div class="row">
        <div class="field">
          <label for="notice-audience">Audience</label>
          <select id="notice-audience">
            <option value="all">Everyone</option>
            <option value="students">Students</option>
            <option value="guardians">Guardians</option>
            <option value="staff">Staff</option>
          </select>
        </div>
        <div class="field">
          <label for="notice-priority">Priority</label>
          <select id="notice-priority">
            <option value="normal">Normal</option>
            <option value="urgent">Urgent</option>
          </select>
        </div>
      </div>
      <div class="modal-footer">
        <button type="button" class="btn btn-outline" onclick="closeModal()">Cancel</button>
        <button type="submit" class="btn btn-primary">Post Notice</button>
      </div>
    </form>
  `;
  openModal("Post New Notice", html);

  document.getElementById("add-notice-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    try {
      await api("/communication/notices", {
        method: "POST",
        body: JSON.stringify({
          branch_id: 1,
          title: document.getElementById("notice-title").value.trim(),
          content: document.getElementById("notice-content").value.trim(),
          target_audience: document.getElementById("notice-audience").value,
          priority: document.getElementById("notice-priority").value,
        }),
      });
      closeModal();
      toast("Notice posted!", "success");
      loadNotices();
    } catch (err) {
      toast("Error posting notice: " + err.message, "error");
    }
  });
}

async function deleteNotice(id) {
  if (!confirm("Delete this notice?")) return;
  try {
    const res = await api(`/communication/notices/${id}`, { method: "DELETE" });
    toast(res.message, "success");
    loadNotices();
  } catch (err) {
    toast("Failed to delete notice: " + err.message, "error");
  }
}

// ==========================================================================
// MODULE 13: ADMISSIONS
// ==========================================================================

async function loadAdmissions() {
  const status = document.getElementById("filter-inquiry-status")?.value || "";
  try {
    const inquiries = await api(`/admissions/inquiries${status ? "?status=" + status : ""}`);
    document.getElementById("inquiries-filtered-count").textContent = inquiries.length;

    const tbody = document.querySelector("#inquiries-main-table tbody");
    tbody.innerHTML = inquiries.length === 0
      ? `<tr><td colspan="6" class="text-center text-muted py-4">No admission inquiries logged yet</td></tr>`
      : inquiries.map((i) => `
        <tr>
          <td><strong>${i.student_name}</strong></td>
          <td>${i.guardian_name}</td>
          <td>${i.phone}</td>
          <td>${i.target_class_name || "—"}</td>
          <td>
            <select class="input-select input-select-sm" onchange="updateInquiryStatus(${i.id}, this.value)">
              ${["inquiry","test_scheduled","interview","approved","enrolled","rejected"]
                .map((st) => `<option value="${st}" ${st === i.status ? "selected" : ""}>${st.replace("_", " ")}</option>`)
                .join("")}
            </select>
          </td>
          <td style="text-align: right"><button class="btn btn-sm btn-link text-red" onclick="deleteInquiry(${i.id})">Delete</button></td>
        </tr>
      `).join("");
  } catch (err) {
    console.error("Error loading admissions:", err);
  }
}

function openAddInquiryModal() {
  const classOptions = STATE.classes.map((c) => `<option value="${c.id}">${c.name}</option>`).join("");
  const html = `
    <form id="add-inquiry-form">
      <div class="row">
        <div class="field">
          <label for="inq-student">Prospective Student Name *</label>
          <input id="inq-student" required />
        </div>
        <div class="field">
          <label for="inq-guardian">Guardian Name *</label>
          <input id="inq-guardian" required />
        </div>
      </div>
      <div class="row">
        <div class="field">
          <label for="inq-phone">Phone *</label>
          <input id="inq-phone" required />
        </div>
        <div class="field">
          <label for="inq-email">Email</label>
          <input id="inq-email" type="email" />
        </div>
      </div>
      <div class="row">
        <div class="field">
          <label for="inq-class">Target Class</label>
          <select id="inq-class"><option value="">Not decided yet</option>${classOptions}</select>
        </div>
        <div class="field">
          <label for="inq-prev-school">Previous School</label>
          <input id="inq-prev-school" />
        </div>
      </div>
      <div class="field">
        <label for="inq-notes">Notes</label>
        <textarea id="inq-notes" rows="2"></textarea>
      </div>
      <div class="modal-footer">
        <button type="button" class="btn btn-outline" onclick="closeModal()">Cancel</button>
        <button type="submit" class="btn btn-primary">Log Inquiry</button>
      </div>
    </form>
  `;
  openModal("Log Admission Inquiry", html);

  document.getElementById("add-inquiry-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    try {
      const classId = document.getElementById("inq-class").value;
      await api("/admissions/inquiries", {
        method: "POST",
        body: JSON.stringify({
          branch_id: 1,
          student_name: document.getElementById("inq-student").value.trim(),
          guardian_name: document.getElementById("inq-guardian").value.trim(),
          phone: document.getElementById("inq-phone").value.trim(),
          email: document.getElementById("inq-email").value.trim() || null,
          target_class_id: classId ? parseInt(classId) : null,
          previous_school: document.getElementById("inq-prev-school").value.trim() || null,
          notes: document.getElementById("inq-notes").value.trim() || null,
        }),
      });
      closeModal();
      toast("Inquiry logged!", "success");
      loadAdmissions();
    } catch (err) {
      toast("Error logging inquiry: " + err.message, "error");
    }
  });
}

async function updateInquiryStatus(id, status) {
  try {
    await api(`/admissions/inquiries/${id}`, {
      method: "PUT",
      body: JSON.stringify({ status }),
    });
    toast("Inquiry status updated.", "success");
    loadAdmissions();
  } catch (err) {
    toast("Failed to update status: " + err.message, "error");
  }
}

async function deleteInquiry(id) {
  if (!confirm("Delete this inquiry?")) return;
  try {
    const res = await api(`/admissions/inquiries/${id}`, { method: "DELETE" });
    toast(res.message, "success");
    loadAdmissions();
  } catch (err) {
    toast("Failed to delete inquiry: " + err.message, "error");
  }
}

// ==========================================================================
// MODAL CONTROLLER
// ==========================================================================

function openModal(title, bodyHtml, isLarge = false) {
  const backdrop = document.getElementById("modal-backdrop");
  const container = document.getElementById("modal-container");
  document.getElementById("modal-title").textContent = title;
  document.getElementById("modal-body").innerHTML = bodyHtml;

  container.classList.toggle("modal-lg", isLarge);
  backdrop.classList.remove("hidden");
  STATE.modalDirty = false;
  // Put the cursor in the first box so staff can start typing straight away.
  setTimeout(() => {
    const first = document.querySelector(
      "#modal-body input:not([type=hidden]):not([disabled]):not([readonly]), #modal-body select:not([disabled]), #modal-body textarea"
    );
    if (first && !backdrop.classList.contains("hidden")) first.focus();
  }, 50);
}

function closeModal() {
  STATE.modalDirty = false;
  document.getElementById("modal-backdrop").classList.add("hidden");
  document.getElementById("modal-body").innerHTML = "";
}

/** Close requested by the user (X, click outside, Esc): don't silently throw away typed data. */
function requestCloseModal() {
  if (document.getElementById("modal-backdrop").classList.contains("hidden")) return;
  if (STATE.modalDirty && !confirm("You have typed information in this form that is not saved.\n\nClose it anyway?")) return;
  closeModal();
}

// ==========================================================================
// UTILITY FUNCTIONS
// ==========================================================================

function formatCurrency(num) {
  const val = parseFloat(num) || 0;
  return `${STATE.currency} ${val.toLocaleString("en-US", { minimumFractionDigits: 0, maximumFractionDigits: 2 })}`;
}

function getMonthName(monthNum) {
  const months = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
  return months[monthNum - 1] || String(monthNum);
}

// ==========================================================================
// MODULE 14: ATTENDANCE MANAGEMENT
// ==========================================================================

let CURRENT_ATT_MODE = "student";
let CURRENT_ATT_RECORDS = [];

function switchAttendanceType(type) {
  if (type !== CURRENT_ATT_MODE && !confirmDiscardAttendance()) return;
  CURRENT_ATT_MODE = type;
  document.getElementById("att-subtab-student").classList.toggle("active", type === "student");
  document.getElementById("att-subtab-staff").classList.toggle("active", type === "staff");
  document.getElementById("att-student-filters").style.display = type === "student" ? "inline-flex" : "none";
  loadAttendance();
}

async function loadAttendance() {
  const dateInput = document.getElementById("att-date-picker");
  if (!dateInput.value) {
    dateInput.value = todayLocal();
  }

  const classSelect = document.getElementById("att-class-select");
  if (classSelect.children.length === 0 && STATE.classes.length > 0) {
    classSelect.innerHTML = STATE.classes.map(c => `<option value="${c.id}">${c.name}</option>`).join("");
    // Open on the class this person marked last time.
    let last = null;
    try { last = localStorage.getItem("alshams_att_class"); } catch (_) {}
    if (last && STATE.classes.some((c) => String(c.id) === last)) classSelect.value = last;
    updateSectionDropdown("att-class-select", "att-section-select");
  }
  STATE.attCtx = {
    classId: classSelect.value,
    sectionId: document.getElementById("att-section-select")?.value ?? "",
    date: dateInput.value,
  };

  const thead = document.getElementById("attendance-thead");
  const tbody = document.getElementById("attendance-tbody");
  const pillsEl = document.getElementById("att-summary-pills");

  try {
    if (CURRENT_ATT_MODE === "student") {
      thead.innerHTML = `
        <tr>
          <th style="width: 80px;">Roll No</th>
          <th>Adm No</th>
          <th>Student Name</th>
          <th>Father's Name</th>
          <th style="width: 320px;">Attendance Status</th>
        </tr>
      `;
      const classId = classSelect.value;
      if (!classId) {
        tbody.innerHTML = `<tr><td colspan="5" class="text-center text-muted py-4">No classes yet. First add your classes &nbsp;<button class="btn btn-sm btn-primary" onclick="switchTab('classes')">Go to Classes</button></td></tr>`;
        return;
      }
      const secId = document.getElementById("att-section-select").value;
      let url = `/attendance/students?class_id=${classId}&date=${dateInput.value}`;
      if (secId) url += `&section_id=${secId}`;
      const data = await api(url);
      CURRENT_ATT_RECORDS = data.records;
      STATE.attDirty = false;

      const s = data.summary;
      pillsEl.innerHTML = `
        <span class="badge badge-info">Total: ${s.total}</span>
        <span class="badge badge-success">Present: ${s.present}</span>
        <span class="badge badge-danger">Absent: ${s.absent}</span>
        <span class="badge badge-warning">Late: ${s.late}</span>
        <span class="badge badge-info">Leave: ${s.leave}</span>
        <span class="badge badge-half-day">Half Day: ${s.half_day || 0}</span>
      `;

      tbody.innerHTML = "";
      if (data.records.length === 0) {
        tbody.innerHTML = `<tr><td colspan="5" class="text-center text-muted py-4">No active students found in this class/section.</td></tr>`;
        return;
      }

      data.records.forEach(r => {
        tbody.insertAdjacentHTML("beforeend", `
          <tr data-student-id="${r.student_id}">
            <td><strong>${r.roll_no || '—'}</strong></td>
            <td>${r.admission_no}</td>
            <td><strong>${r.student_name}</strong></td>
            <td>${r.father_name || '—'}</td>
            <td>
              <div class="att-status-group" data-id="${r.student_id}">
                <button type="button" class="att-btn ${r.status === 'present' ? 'active-present' : ''}" onclick="setRowAttendance(this, 'present')">P</button>
                <button type="button" class="att-btn ${r.status === 'absent' ? 'active-absent' : ''}" onclick="setRowAttendance(this, 'absent')">A</button>
                <button type="button" class="att-btn ${r.status === 'late' ? 'active-late' : ''}" onclick="setRowAttendance(this, 'late')">Late</button>
                <button type="button" class="att-btn ${r.status === 'leave' ? 'active-leave' : ''}" onclick="setRowAttendance(this, 'leave')">Leave</button>
                <button type="button" class="att-btn ${r.status === 'half_day' ? 'active-half_day' : ''}" onclick="setRowAttendance(this, 'half_day')">Half</button>
              </div>
            </td>
          </tr>
        `);
      });
    } else {
      thead.innerHTML = `
        <tr>
          <th style="width: 70px;">ID</th>
          <th>Staff / Teacher Name</th>
          <th>Designation</th>
          <th>Phone</th>
          <th style="width: 320px;">Attendance Status</th>
        </tr>
      `;
      const data = await api(`/attendance/staff?date=${dateInput.value}`);
      CURRENT_ATT_RECORDS = data.records;
      STATE.attDirty = false;

      const s = data.summary;
      pillsEl.innerHTML = `
        <span class="badge badge-info">Total Staff: ${s.total}</span>
        <span class="badge badge-success">Present: ${s.present}</span>
        <span class="badge badge-danger">Absent: ${s.absent}</span>
        <span class="badge badge-warning">Late: ${s.late}</span>
        <span class="badge badge-info">Leave: ${s.leave}</span>
        <span class="badge badge-half-day">Half Day: ${s.half_day || 0}</span>
      `;

      tbody.innerHTML = "";
      if (data.records.length === 0) {
        tbody.innerHTML = `<tr><td colspan="5" class="text-center text-muted py-4">No active staff members found.</td></tr>`;
        return;
      }

      data.records.forEach(r => {
        tbody.insertAdjacentHTML("beforeend", `
          <tr data-staff-id="${r.staff_id}">
            <td><strong>#${r.staff_id}</strong></td>
            <td><strong>${r.staff_name}</strong></td>
            <td>${r.designation}</td>
            <td>${r.phone || '—'}</td>
            <td>
              <div class="att-status-group" data-id="${r.staff_id}">
                <button type="button" class="att-btn ${r.status === 'present' ? 'active-present' : ''}" onclick="setRowAttendance(this, 'present')">P</button>
                <button type="button" class="att-btn ${r.status === 'absent' ? 'active-absent' : ''}" onclick="setRowAttendance(this, 'absent')">A</button>
                <button type="button" class="att-btn ${r.status === 'late' ? 'active-late' : ''}" onclick="setRowAttendance(this, 'late')">Late</button>
                <button type="button" class="att-btn ${r.status === 'leave' ? 'active-leave' : ''}" onclick="setRowAttendance(this, 'leave')">Leave</button>
                <button type="button" class="att-btn ${r.status === 'half_day' ? 'active-half_day' : ''}" onclick="setRowAttendance(this, 'half_day')">Half</button>
              </div>
            </td>
          </tr>
        `);
      });
    }
  } catch (err) {
    toast("Failed to load attendance sheet: " + err.message, "error");
  }
}

function setRowAttendance(btn, status) {
  const group = btn.closest(".att-status-group");
  group.querySelectorAll(".att-btn").forEach(b => {
    b.className = "att-btn";
  });
  btn.classList.add(`active-${status}`);
  STATE.attDirty = true;
}

function markAllAttendancePresent() {
  document.querySelectorAll(".att-status-group").forEach(group => {
    const presentBtn = group.querySelector(".att-btn:first-child");
    if (presentBtn) {
      setRowAttendance(presentBtn, "present");
    }
  });
  toast("Marked everyone Present. Change anyone absent, then click 'Save Attendance'.", "info");
}

async function saveAttendanceSheet() {
  const dateVal = document.getElementById("att-date-picker").value;
  if (CURRENT_ATT_MODE === "student") {
    const records = [];
    document.querySelectorAll("#attendance-tbody tr[data-student-id]").forEach(tr => {
      const studentId = parseInt(tr.getAttribute("data-student-id"));
      const activeBtn = tr.querySelector(".att-btn[class*='active-']");
      let status = "unmarked";
      if (activeBtn) {
        if (activeBtn.classList.contains("active-present")) status = "present";
        else if (activeBtn.classList.contains("active-absent")) status = "absent";
        else if (activeBtn.classList.contains("active-late")) status = "late";
        else if (activeBtn.classList.contains("active-leave")) status = "leave";
        else if (activeBtn.classList.contains("active-half_day")) status = "half_day";
      }
      if (status !== "unmarked") {
        records.push({ student_id: studentId, status });
      }
    });

    if (records.length === 0) {
      toast("No attendance marked to save.", "warning");
      return;
    }

    try {
      const classId = parseInt(document.getElementById("att-class-select").value);
      const secId = document.getElementById("att-section-select").value ? parseInt(document.getElementById("att-section-select").value) : null;
      await api("/attendance/students/bulk", {
        method: "POST",
        body: JSON.stringify({
          date: dateVal,
          class_id: classId,
          section_id: secId,
          records: records
        })
      });
      STATE.attDirty = false;
      toast(`Attendance saved for ${records.length} students.`, "success");
      loadAttendance();
    } catch (err) {
      toast("Failed to save student attendance: " + err.message, "error");
    }
  } else {
    const records = [];
    document.querySelectorAll("#attendance-tbody tr[data-staff-id]").forEach(tr => {
      const staffId = parseInt(tr.getAttribute("data-staff-id"));
      const activeBtn = tr.querySelector(".att-btn[class*='active-']");
      let status = "unmarked";
      if (activeBtn) {
        if (activeBtn.classList.contains("active-present")) status = "present";
        else if (activeBtn.classList.contains("active-absent")) status = "absent";
        else if (activeBtn.classList.contains("active-late")) status = "late";
        else if (activeBtn.classList.contains("active-leave")) status = "leave";
        else if (activeBtn.classList.contains("active-half_day")) status = "half_day";
      }
      if (status !== "unmarked") {
        records.push({ staff_id: staffId, status });
      }
    });

    try {
      await api("/attendance/staff/bulk", {
        method: "POST",
        body: JSON.stringify({
          date: dateVal,
          records: records
        })
      });
      STATE.attDirty = false;
      toast(`Staff attendance saved (${records.length} people).`, "success");
      loadAttendance();
    } catch (err) {
      toast("Failed to save staff attendance: " + err.message, "error");
    }
  }
}

// ==========================================================================
// MODULE 15: TIMETABLE MANAGEMENT
// ==========================================================================

const DAYS_OF_WEEK = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday"];

async function loadTimetable() {
  const modeSelect = document.getElementById("tt-view-mode");
  const secSelect = document.getElementById("tt-section-select");
  const teacherSelect = document.getElementById("tt-teacher-select");

  if (secSelect.children.length === 0) {
    let options = "";
    STATE.classes.forEach(c => {
      (c.sections || []).forEach(s => {
        options += `<option value="${s.id}">${c.name} — Section ${s.name}</option>`;
      });
    });
    secSelect.innerHTML = options || `<option value="">No sections found</option>`;
  }

  if (teacherSelect.children.length === 0) {
    try {
      const teachers = await api("/staff");
      teacherSelect.innerHTML = teachers.map(t => `<option value="${t.id}">${t.name} (${t.designation || 'Teacher'})</option>`).join("");
    } catch (_) {}
  }

  const isSection = modeSelect.value === "section";
  secSelect.classList.toggle("hidden", !isSection);
  teacherSelect.classList.toggle("hidden", isSection);

  const tbody = document.getElementById("timetable-tbody");
  tbody.innerHTML = "";

  const secId = secSelect.value;
  const teacherId = teacherSelect.value;
  if (isSection && !secId) {
    document.getElementById("tt-count-label").textContent = "No section selected";
    return;
  }
  if (!isSection && !teacherId) {
    document.getElementById("tt-count-label").textContent = "No teacher selected";
    return;
  }

  try {
    let url = `/timetable/entries?`;
    if (isSection) url += `section_id=${secId}`;
    else url += `teacher_id=${teacherId}`;
    const entries = await api(url);

    document.getElementById("tt-count-label").textContent = `${entries.length} scheduled periods`;

    const matrix = {};
    DAYS_OF_WEEK.forEach(d => {
      matrix[d] = {};
      for (let p = 1; p <= 8; p++) matrix[d][p] = [];
    });

    entries.forEach(e => {
      if (matrix[e.day_of_week] && matrix[e.day_of_week][e.period_number]) {
        matrix[e.day_of_week][e.period_number].push(e);
      }
    });

    const dayTitles = {
      monday: "Monday", tuesday: "Tuesday", wednesday: "Wednesday",
      thursday: "Thursday", friday: "Friday", saturday: "Saturday"
    };

    DAYS_OF_WEEK.forEach(d => {
      let trHtml = `<tr><td><strong>${dayTitles[d]}</strong></td>`;
      for (let p = 1; p <= 8; p++) {
        const pEntries = matrix[d][p];
        if (pEntries.length === 0) {
          trHtml += `<td class="text-center text-muted" style="color: #cbd5e1; font-size: 11px;">—</td>`;
        } else {
          let cellHtml = "";
          pEntries.forEach(ent => {
            cellHtml += `
              <div class="tt-entry-card">
                <button class="tt-entry-delete" title="Remove schedule" onclick="deleteTimetableEntry(${ent.id})">&times;</button>
                <div class="tt-entry-subject">${ent.subject}</div>
                <div class="tt-entry-meta">
                  ${ent.room ? `Room: <strong>${ent.room}</strong><br>` : ''}
                  ${ent.start_time ? `${ent.start_time.slice(0,5)} - ${ent.end_time ? ent.end_time.slice(0,5) : ''}` : ''}
                </div>
              </div>
            `;
          });
          trHtml += `<td>${cellHtml}</td>`;
        }
      }
      trHtml += `</tr>`;
      tbody.insertAdjacentHTML("beforeend", trHtml);
    });
  } catch (err) {
    toast("Failed to load timetable: " + err.message, "error");
  }
}

function openAddTimetableEntryModal() {
  let sectionOptions = "";
  STATE.classes.forEach(c => {
    (c.sections || []).forEach(s => {
      sectionOptions += `<option value="${s.id}">${c.name} — Section ${s.name}</option>`;
    });
  });

  const teacherOptions = Array.from(document.getElementById("tt-teacher-select")?.options || [])
    .map(o => `<option value="${o.value}">${o.textContent}</option>`).join("");

  const html = `
    <form id="form-add-timetable">
      <div class="row">
        <div class="field">
          <label>Class &amp; Section *</label>
          <select name="section_id" class="input-select" required>${sectionOptions}</select>
        </div>
        <div class="field">
          <label>Subject *</label>
          <input name="subject" class="input-text" placeholder="e.g. Mathematics" required />
        </div>
      </div>
      <div class="row">
        <div class="field">
          <label>Assigned Teacher</label>
          <select name="teacher_id" class="input-select">
            <option value="">No Teacher Assigned</option>
            ${teacherOptions}
          </select>
        </div>
        <div class="field">
          <label>Room / Classroom</label>
          <input name="room" class="input-text" placeholder="e.g. Room 102" />
        </div>
      </div>
      <div class="row">
        <div class="field">
          <label>Day of Week *</label>
          <select name="day_of_week" class="input-select" required>
            <option value="monday">Monday</option>
            <option value="tuesday">Tuesday</option>
            <option value="wednesday">Wednesday</option>
            <option value="thursday">Thursday</option>
            <option value="friday">Friday</option>
            <option value="saturday">Saturday</option>
          </select>
        </div>
        <div class="field">
          <label>Period Number (1 - 8) *</label>
          <select name="period_number" class="input-select" required>
            ${[1,2,3,4,5,6,7,8].map(n => `<option value="${n}">Period ${n}</option>`).join('')}
          </select>
        </div>
      </div>
      <div class="row">
        <div class="field">
          <label>Start Time</label>
          <input type="time" name="start_time" value="08:00" />
        </div>
        <div class="field">
          <label>End Time</label>
          <input type="time" name="end_time" value="08:45" />
        </div>
      </div>
      <div class="alert alert-info text-xs mt-2" style="background:#f0fdf4; color:#166534; padding:8px; border-radius:4px;">
        Automatic conflict prevention guards against double-booking teachers, sections, or classrooms at the same day &amp; period.
      </div>
      <div class="modal-footer">
        <button type="button" class="btn btn-outline" onclick="closeModal()">Cancel</button>
        <button type="submit" class="btn btn-primary">Save Schedule Entry</button>
      </div>
    </form>
  `;
  openModal("Add Timetable Entry", html);

  document.getElementById("form-add-timetable").addEventListener("submit", async (e) => {
    e.preventDefault();
    const formData = new FormData(e.target);
    const payload = Object.fromEntries(formData.entries());
    payload.branch_id = 1;
    payload.section_id = parseInt(payload.section_id);
    payload.period_number = parseInt(payload.period_number);
    payload.teacher_id = payload.teacher_id ? parseInt(payload.teacher_id) : null;
    if (!payload.start_time) delete payload.start_time;
    if (!payload.end_time) delete payload.end_time;

    try {
      await api("/timetable/entries", {
        method: "POST",
        body: JSON.stringify(payload)
      });
      closeModal();
      toast("Timetable entry added successfully!", "success");
      loadTimetable();
    } catch (err) {
      toast("Timetable Conflict / Error: " + err.message, "error", 6000);
    }
  });
}

async function deleteTimetableEntry(id) {
  if (!confirm("Are you sure you want to remove this timetable entry?")) return;
  try {
    await api(`/timetable/entries/${id}`, { method: "DELETE" });
    toast("Timetable entry deleted", "info");
    loadTimetable();
  } catch (err) {
    toast("Delete error: " + err.message, "error");
  }
}

function printTimetable() {
  const table = document.getElementById("timetable-matrix");
  if (!table) return;
  const label = document.getElementById("tt-count-label").textContent;
  const printHtml = `
    <div style="padding: 20px; font-family: sans-serif; background: #fff;">
      <h2 style="text-align: center; color: #0d685c; margin-bottom: 4px;">AlShams School System</h2>
      <h4 style="text-align: center; margin-top: 0; color: #475569;">Official Timetable Schedule — ${label}</h4>
      <div style="margin-top: 20px;">
        ${table.outerHTML}
      </div>
    </div>
  `;
  document.getElementById("print-view-container").innerHTML = printHtml;
  window.print();
}

// ==========================================================================
// MODULE 16: EXAMINATIONS & MARKS
// ==========================================================================

let CURRENT_EXAMS_LIST = [];

async function loadExams() {
  const examSelect = document.getElementById("exam-select");
  const classSelect = document.getElementById("exam-class-select");

  if (classSelect.children.length === 0 && STATE.classes.length > 0) {
    classSelect.innerHTML = STATE.classes.map(c => `<option value="${c.id}">${c.name}</option>`).join("");
    updateSectionDropdown("exam-class-select", "exam-section-select");
  }

  try {
    CURRENT_EXAMS_LIST = await api("/exams");
    const currentVal = examSelect.value;
    examSelect.innerHTML = `<option value="">Select Examination</option>` +
      CURRENT_EXAMS_LIST.map(e => `<option value="${e.id}" ${currentVal == e.id ? 'selected' : ''}>${escapeHtml(e.name)}${e.exam_type && e.exam_type !== 'other' ? ` (${escapeHtml(e.exam_type.replace(/_/g, ' ').toUpperCase())})` : ''}</option>`).join("");
  } catch (err) {
    toast("Failed to load exams: " + err.message, "error");
  }
}

async function loadExamRoster() {
  const examId = document.getElementById("exam-select").value;
  const classId = document.getElementById("exam-class-select").value;
  const secId = document.getElementById("exam-section-select").value;
  const subject = document.getElementById("exam-subject-input").value.trim();
  const maxMarksVal = parseFloat(document.getElementById("exam-max-marks").value) || 100;

  if (!examId) {
    toast("Please select an Examination first", "warning");
    return;
  }
  if (!classId) {
    toast("Please select a Class", "warning");
    return;
  }
  if (!subject) {
    toast("Please enter the Subject name", "warning");
    return;
  }

  const tbody = document.getElementById("exam-marks-tbody");
  tbody.innerHTML = `<tr><td colspan="9" class="text-center text-muted py-4">Loading student roster and existing marks...</td></tr>`;

  try {
    let stdUrl = `/students?class_id=${classId}&status=active`;
    if (secId) stdUrl += `&section_id=${secId}`;
    const students = await api(stdUrl);

    let marksUrl = `/exams/${examId}/marks?`;
    if (secId) marksUrl += `section_id=${secId}`;
    const existingMarks = await api(marksUrl);

    const markMap = {};
    existingMarks.forEach(m => {
      if (m.subject.toLowerCase() === subject.toLowerCase()) {
        markMap[m.student_id] = m;
      }
    });

    tbody.innerHTML = "";
    if (students.length === 0) {
      tbody.innerHTML = `<tr><td colspan="9" class="text-center text-muted py-4">No active students in this class.</td></tr>`;
      document.getElementById("btn-save-marks").classList.add("hidden");
      return;
    }

    students.forEach(s => {
      const existing = markMap[s.id];
      const marksObt = existing ? existing.marks_obtained : "";
      const maxM = existing ? existing.max_marks : maxMarksVal;
      const pct = existing ? existing.percentage : "";
      const gr = existing ? existing.grade : "";
      const statusText = pct !== "" ? (pct >= 40 ? `<span class="badge badge-success">PASS</span>` : `<span class="badge badge-danger">FAIL</span>`) : "—";

      tbody.insertAdjacentHTML("beforeend", `
        <tr data-student-id="${s.id}">
          <td><strong>${s.roll_no || '—'}</strong></td>
          <td><strong>${s.first_name} ${s.last_name || ''}</strong></td>
          <td>${s.father_name || '—'}</td>
          <td><input type="number" class="input-text inp-max-marks" value="${maxM}" style="width: 75px; padding: 4px;" /></td>
          <td><input type="number" step="0.5" class="input-text inp-marks-obt" value="${marksObt}" placeholder="0 - ${maxM}" style="width: 85px; padding: 4px;" oninput="updateRowResult(this)" /></td>
          <td class="cell-pct font-bold">${pct !== "" ? pct + "%" : '—'}</td>
          <td class="cell-grade font-bold text-primary">${gr || '—'}</td>
          <td class="cell-status">${statusText}</td>
          <td style="text-align: right;">
            <button class="btn btn-sm btn-outline" onclick="openStudentReportCard(${examId}, ${s.id})">Report Card</button>
          </td>
        </tr>
      `);
    });

    document.getElementById("btn-save-marks").classList.remove("hidden");
  } catch (err) {
    tbody.innerHTML = `<tr><td colspan="9" class="text-red py-4 text-center">Failed to load roster: ${err.message}</td></tr>`;
  }
}

function updateRowResult(input) {
  const tr = input.closest("tr");
  const maxInput = tr.querySelector(".inp-max-marks");
  const maxVal = parseFloat(maxInput.value) || 100;
  const obtVal = parseFloat(input.value);

  const pctCell = tr.querySelector(".cell-pct");
  const gradeCell = tr.querySelector(".cell-grade");
  const statusCell = tr.querySelector(".cell-status");

  if (isNaN(obtVal) || obtVal < 0) {
    pctCell.textContent = "—";
    gradeCell.textContent = "—";
    statusCell.textContent = "—";
    return;
  }

  const pct = Math.round((obtVal / maxVal) * 10000) / 100;
  pctCell.textContent = `${pct}%`;

  let grade = "F";
  if (pct >= 80) grade = "A+";
  else if (pct >= 70) grade = "A";
  else if (pct >= 60) grade = "B";
  else if (pct >= 50) grade = "C";
  else if (pct >= 40) grade = "D";

  gradeCell.textContent = grade;
  statusCell.innerHTML = pct >= 40 ? `<span class="badge badge-success">PASS</span>` : `<span class="badge badge-danger">FAIL</span>`;
}

async function saveExamMarks() {
  const examId = parseInt(document.getElementById("exam-select").value);
  const subject = document.getElementById("exam-subject-input").value.trim();

  if (!examId) { toast("Please choose the examination first.", "warning"); return; }
  if (!subject) { toast("Please type the subject name first (e.g. Mathematics).", "warning"); document.getElementById("exam-subject-input").focus(); return; }

  const rows = [...document.querySelectorAll("#exam-marks-tbody tr[data-student-id]")];
  const nameOf = (tr) => (tr.querySelector("td:nth-child(2)")?.innerText || "a student").trim().split("\n")[0];

  // Check everything BEFORE saving, so nothing is half-saved.
  const toSave = [];
  const wrong = [];
  for (const tr of rows) {
    const obtInput = tr.querySelector(".inp-marks-obt");
    const maxInput = tr.querySelector(".inp-max-marks");
    obtInput.style.outline = "";
    if (obtInput.value.trim() === "") continue; // not entered yet — skipped
    const obtVal = parseFloat(obtInput.value);
    const maxVal = parseFloat(maxInput?.value) || 100;
    if (isNaN(obtVal) || obtVal < 0 || obtVal > maxVal) {
      obtInput.style.outline = "2px solid var(--danger, #dc2626)";
      wrong.push(`${nameOf(tr)} (${obtInput.value} out of ${maxVal})`);
      continue;
    }
    toSave.push({ tr, body: { student_id: parseInt(tr.getAttribute("data-student-id")), subject, marks_obtained: obtVal, max_marks: maxVal } });
  }
  if (wrong.length) {
    toast(`Marks NOT saved. These marks are more than the maximum (or not a number) — fix the red boxes:<br>${wrong.slice(0, 6).map(escapeHtml).join("<br>")}${wrong.length > 6 ? `<br>…and ${wrong.length - 6} more` : ""}`, "error", 12000);
    return;
  }
  if (!toSave.length) { toast("No marks typed yet.", "warning"); return; }

  const btn = document.getElementById("btn-save-marks");
  if (btn) btn.disabled = true;
  let savedCount = 0;
  const failed = [];
  try {
    for (const item of toSave) {
      try {
        await api(`/exams/${examId}/marks`, { method: "POST", body: JSON.stringify(item.body) });
        savedCount++;
      } catch (err) {
        item.tr.querySelector(".inp-marks-obt").style.outline = "2px solid var(--danger, #dc2626)";
        failed.push(`${nameOf(item.tr)}: ${err.message}`);
      }
    }
  } finally {
    if (btn) btn.disabled = false;
  }

  if (failed.length) {
    toast(`Saved ${savedCount} of ${toSave.length}. NOT saved:<br>${failed.slice(0, 6).map(escapeHtml).join("<br>")}`, "error", 12000);
  } else {
    toast(`${subject} marks saved for ${savedCount} students.`, "success");
  }
}

function openCreateExamModal() {
  const html = `
    <form id="form-create-exam">
      <div class="field">
        <label>Examination Title *</label>
        <input name="name" placeholder="e.g. Mid-Term Examination 2026" required />
      </div>
      <div class="field">
        <label>Examination Type *</label>
        <select name="exam_type" class="input-select" required>
          <option value="monthly_test">Monthly Test</option>
          <option value="mid_term">Mid-Term Examination</option>
          <option value="final_term">Final-Term Examination</option>
          <option value="annual">Annual Examination</option>
          <option value="other">Other School Examination</option>
        </select>
      </div>
      <div class="row">
        <div class="field">
          <label>Start Date</label>
          <input type="date" name="start_date" />
        </div>
        <div class="field">
          <label>End Date</label>
          <input type="date" name="end_date" />
        </div>
      </div>
      <div class="modal-footer">
        <button type="button" class="btn btn-outline" onclick="closeModal()">Cancel</button>
        <button type="submit" class="btn btn-primary">Create Examination</button>
      </div>
    </form>
  `;
  openModal("Create New Examination", html);

  document.getElementById("form-create-exam").addEventListener("submit", async (e) => {
    e.preventDefault();
    const formData = new FormData(e.target);
    const payload = Object.fromEntries(formData.entries());
    payload.branch_id = 1;
    if (!payload.start_date) delete payload.start_date;
    if (!payload.end_date) delete payload.end_date;

    try {
      const created = await api("/exams", {
        method: "POST",
        body: JSON.stringify(payload)
      });
      closeModal();
      toast(`Exam '${created.name}' created!`, "success");
      await loadExams();
      document.getElementById("exam-select").value = created.id;
    } catch (err) {
      toast("Error creating exam: " + err.message, "error");
    }
  });
}

async function openStudentReportCard(examId, studentId) {
  try {
    const rc = await api(`/exams/${examId}/report-card/${studentId}`);
    const s = await api(`/students/${studentId}`);
    const examObj = CURRENT_EXAMS_LIST.find(e => e.id === examId) || { name: "Official Examination" };

    let rows = "";
    rc.subjects.forEach(sub => {
      rows += `
        <tr>
          <td><strong>${sub.subject}</strong></td>
          <td style="text-align: right;">${sub.max_marks}</td>
          <td style="text-align: right;"><strong>${sub.marks_obtained}</strong></td>
          <td style="text-align: right;">${sub.percentage}%</td>
          <td style="text-align: right; font-weight: bold;" class="text-primary">${sub.grade}</td>
        </tr>
      `;
    });

    const reportCardHtml = `
      <div id="printable-report-card" style="padding: 20px; font-family: sans-serif; background: #fff; border: 4px double #0d685c; border-radius: 6px;">
        <div style="text-align: center; border-bottom: 2px solid #0d685c; padding-bottom: 12px; margin-bottom: 16px;">
          <h2 style="margin: 0; color: #0d685c;">AlShams School System</h2>
          <h4 style="margin: 4px 0; color: #475569;">STUDENT PROGRESS &amp; RESULT REPORT CARD</h4>
          <span style="font-size: 13px; font-weight: bold; color: #0f172a;">${examObj.name}</span>
        </div>
        <div style="display: grid; grid-template-columns: 1fr 1fr; gap: 8px; font-size: 12.5px; margin-bottom: 16px; background: #f8fafc; padding: 10px; border-radius: 4px;">
          <div>Student Name: <strong>${s.first_name} ${s.last_name || ''}</strong></div>
          <div>Admission No: <strong>${s.admission_no}</strong></div>
          <div>Father's Name: <strong>${s.father_name || '—'}</strong></div>
          <div>Roll No: <strong>${s.roll_no || '—'}</strong></div>
          <div>Class: <strong>${s.class_name || '—'}</strong></div>
          <div>Academic Session: <strong>${s.academic_session || '2025-2026'}</strong></div>
        </div>
        <table style="width: 100%; font-size: 12px; border-collapse: collapse; margin-bottom: 16px;">
          <thead>
            <tr style="border-bottom: 2px solid #0f172a; text-align: left; background: #f1f5f9;">
              <th style="padding: 6px;">Subject</th>
              <th style="text-align: right; padding: 6px;">Total Marks</th>
              <th style="text-align: right; padding: 6px;">Obtained</th>
              <th style="text-align: right; padding: 6px;">Percentage</th>
              <th style="text-align: right; padding: 6px;">Grade</th>
            </tr>
          </thead>
          <tbody>${rows}</tbody>
          <tfoot>
            <tr style="border-top: 2px solid #0f172a; font-weight: bold; background: #f8fafc;">
              <td style="padding: 6px;">Total / Overall Summary</td>
              <td style="text-align: right; padding: 6px;">${rc.total_max}</td>
              <td style="text-align: right; padding: 6px;">${rc.total_obtained}</td>
              <td style="text-align: right; padding: 6px;">${rc.percentage}%</td>
              <td style="text-align: right; padding: 6px; color: #0d685c; font-size: 14px;">${rc.grade}</td>
            </tr>
          </tfoot>
        </table>
        <div style="display: flex; justify-content: space-between; margin-top: 50px; font-size: 12px;">
          <div style="border-top: 1px solid #475569; width: 150px; text-align: center; padding-top: 4px;">Class Teacher</div>
          <div style="border-top: 1px solid #475569; width: 150px; text-align: center; padding-top: 4px;">Principal Stamp</div>
        </div>
      </div>
      <div class="modal-footer mt-4">
        <button class="btn btn-outline" onclick="closeModal()">Close</button>
        <button class="btn btn-primary" onclick="printReportCardElement()">Print Result Card</button>
      </div>
    `;

    openModal(`Result Card — ${s.first_name}`, reportCardHtml);
  } catch (err) {
    toast("Failed to load report card: " + err.message, "error");
  }
}

function printReportCardElement() {
  const card = document.getElementById("printable-report-card");
  if (!card) return;
  document.getElementById("print-view-container").innerHTML = card.outerHTML;
  window.print();
}

// ==========================================================================
// MODULE 17: PROMOTIONS & CLASS TRANSFERS
// ==========================================================================

let PROMO_LOADED_STUDENTS = [];

async function loadPromotions() {
  const fromSelect = document.getElementById("promo-from-class");
  const toSelect = document.getElementById("promo-to-class");

  if (STATE.classes.length > 0) {
    fromSelect.innerHTML = STATE.classes.map(c => `<option value="${c.id}">${c.name}</option>`).join("");
    toSelect.innerHTML = STATE.classes.map(c => `<option value="${c.id}">${c.name}</option>`).join("");
    updateSectionDropdown("promo-from-class", "promo-from-section");
    updateSectionDropdown("promo-to-class", "promo-to-section");
  }

  loadPromotionLogs();
}

async function loadPromotionStudents() {
  const classId = document.getElementById("promo-from-class").value;
  const secId = document.getElementById("promo-from-section").value;
  const tbody = document.getElementById("promo-students-tbody");
  tbody.innerHTML = `<tr><td colspan="6" class="text-center text-muted py-4">Loading active class roster...</td></tr>`;

  try {
    let url = `/students?class_id=${classId}&status=active`;
    if (secId) url += `&section_id=${secId}`;
    PROMO_LOADED_STUDENTS = await api(url);

    tbody.innerHTML = "";
    if (PROMO_LOADED_STUDENTS.length === 0) {
      tbody.innerHTML = `<tr><td colspan="6" class="text-center text-muted py-4">No active students found in this class/section.</td></tr>`;
      document.getElementById("btn-promo-execute").disabled = true;
      return;
    }

    PROMO_LOADED_STUDENTS.forEach(s => {
      tbody.insertAdjacentHTML("beforeend", `
        <tr>
          <td><input type="checkbox" class="promo-std-chk" value="${s.id}" checked onchange="updatePromoSelectedCount()" /></td>
          <td><strong>${s.admission_no}</strong></td>
          <td>${s.roll_no || '—'}</td>
          <td><strong>${s.first_name} ${s.last_name || ''}</strong></td>
          <td>${s.father_name || '—'}</td>
          <td><span class="badge badge-success">${s.status.toUpperCase()}</span></td>
        </tr>
      `);
    });

    document.getElementById("promo-select-all").checked = true;
    updatePromoSelectedCount();
  } catch (err) {
    tbody.innerHTML = `<tr><td colspan="6" class="text-red py-4 text-center">Failed to load students: ${err.message}</td></tr>`;
  }
}

function updatePromoSelectedCount() {
  const chks = document.querySelectorAll(".promo-std-chk:checked");
  const count = chks.length;
  document.getElementById("promo-selected-count").textContent = count;
  document.getElementById("btn-promo-execute").disabled = count === 0;
}

async function executeBatchPromotion() {
  const chks = document.querySelectorAll(".promo-std-chk:checked");
  const studentIds = Array.from(chks).map(c => parseInt(c.value));
  if (studentIds.length === 0) {
    toast("Please select at least one student.", "warning");
    return;
  }

  const action = document.getElementById("promo-action").value;
  const toClassId = parseInt(document.getElementById("promo-to-class").value);
  const toSecId = document.getElementById("promo-to-section").value ? parseInt(document.getElementById("promo-to-section").value) : null;
  const newSession = document.getElementById("promo-new-session").value.trim() || "2026-2027";

  const actionMsg = action === "promote" ? "promote" : action === "repeat" ? "repeat" : "graduate";
  if (!confirm(`Are you sure you want to ${actionMsg} ${studentIds.length} student(s) for session ${newSession}?`)) {
    return;
  }

  const fromClassId = parseInt(document.getElementById("promo-from-class").value);
  const promotionItems = studentIds.map(id => ({
    student_id: id,
    action: action,
    target_section_id: toSecId
  }));

  try {
    const res = await api("/classes/promote-batch", {
      method: "POST",
      body: JSON.stringify({
        from_class_id: fromClassId,
        to_class_id: action === "promote" ? toClassId : fromClassId,
        target_academic_session: newSession,
        students: promotionItems
      })
    });
    toast(`Processed ${res.total_processed} students successfully! (Promoted: ${res.promoted_count}, Repeated: ${res.repeated_count}, Graduated: ${res.graduated_count})`, "success");
    loadPromotionStudents();
    loadPromotionLogs();
    loadStudents();
    loadDashboard();
  } catch (err) {
    toast("Promotion error: " + err.message, "error");
  }
}

async function loadPromotionLogs() {
  const tbody = document.getElementById("promo-logs-tbody");
  try {
    const logs = await api("/classes/promotions/logs");
    tbody.innerHTML = "";
    if (logs.length === 0) {
      tbody.innerHTML = `<tr><td colspan="6" class="text-center text-muted py-3">No promotion history recorded yet.</td></tr>`;
      return;
    }
    logs.forEach(l => {
      tbody.insertAdjacentHTML("beforeend", `
        <tr>
          <td>${fmtServerTime(l.promoted_at)}</td>
          <td><strong>${l.student_name}</strong> (${l.admission_no})</td>
          <td>${l.from_class_name}</td>
          <td><strong>${l.to_class_name}</strong></td>
          <td><span class="badge ${l.action === 'promote' ? 'badge-success' : 'badge-warning'}">${l.action.toUpperCase()}</span></td>
          <td>${l.new_academic_session}</td>
        </tr>
      `);
    });
  } catch (_) {}
}

// ==========================================================================
// MODULE 18: DISCIPLINE & REMARKS
// ==========================================================================

let ALL_DISCIPLINE_RECORDS = [];

async function loadDiscipline() {
  const tbody = document.getElementById("discipline-tbody");
  tbody.innerHTML = `<tr><td colspan="8" class="text-center text-muted py-4">Loading disciplinary records...</td></tr>`;

  try {
    ALL_DISCIPLINE_RECORDS = await api("/discipline");
    renderDisciplineTable();
  } catch (err) {
    tbody.innerHTML = `<tr><td colspan="8" class="text-red py-4 text-center">Failed to load discipline records: ${err.message}</td></tr>`;
  }
}

function renderDisciplineTable() {
  const filterType = document.getElementById("disc-filter-type").value;
  const search = (document.getElementById("disc-filter-search").value || "").toLowerCase();
  const tbody = document.getElementById("discipline-tbody");

  const filtered = ALL_DISCIPLINE_RECORDS.filter(r => {
    const matchType = !filterType || r.incident_type === filterType;
    const matchSearch = !search ||
      (r.student_name && r.student_name.toLowerCase().includes(search)) ||
      (r.admission_no && r.admission_no.toLowerCase().includes(search)) ||
      (r.remarks && r.remarks.toLowerCase().includes(search));
    return matchType && matchSearch;
  });

  document.getElementById("disc-total-count").textContent = filtered.length;
  tbody.innerHTML = "";
  if (filtered.length === 0) {
    tbody.innerHTML = `<tr><td colspan="8" class="text-center text-muted py-4">No disciplinary incidents found.</td></tr>`;
    return;
  }

  filtered.forEach(r => {
    tbody.insertAdjacentHTML("beforeend", `
      <tr>
        <td>${r.incident_date}</td>
        <td><strong>${r.student_name}</strong><br><span style="font-size:11px; color:#64748b;">Adm: ${r.admission_no}</span></td>
        <td>${r.class_name || '—'} / ${r.roll_no || '—'}</td>
        <td><span class="badge badge-warning">${r.incident_type.replace('_', ' ').toUpperCase()}</span></td>
        <td><strong>${r.action_taken || 'Recorded'}</strong></td>
        <td>${r.reported_by || 'Staff'}</td>
        <td style="max-width: 250px;">${r.remarks || '—'}</td>
        <td style="text-align: right;">
          <button class="btn btn-sm btn-outline text-red" onclick="deleteDisciplineRecord(${r.id})">Delete</button>
        </td>
      </tr>
    `);
  });
}

function openAddDisciplineModal(preselectedStudentId = null, preselectedStudentName = null) {
  const html = `
    <form id="form-add-discipline">
      <div class="field">
        <label>Student *</label>
        ${preselectedStudentId ? `
          <input type="hidden" name="student_id" value="${preselectedStudentId}" />
          <input value="${preselectedStudentName}" disabled class="input-text" />
        ` : `
          <select name="student_id" id="modal-disc-student-select" class="input-select" required>
            <option value="">Loading students...</option>
          </select>
        `}
      </div>
      <div class="row">
        <div class="field">
          <label>Incident Type *</label>
          <select name="incident_type" class="input-select" required>
            <option value="misbehavior">Misbehavior in Class</option>
            <option value="fighting">Fighting / Physical Altercation</option>
            <option value="late_arrival">Frequent Late Arrival</option>
            <option value="unexcused_absence">Unexcused Absence</option>
            <option value="warning">Official Warning Issued</option>
            <option value="counseling">Counseling Session Required</option>
            <option value="suspension">Suspension</option>
            <option value="other">Other School Rule Violation</option>
          </select>
        </div>
        <div class="field">
          <label>Incident Date *</label>
          <input type="date" name="incident_date" value="${todayLocal()}" required />
        </div>
      </div>
      <div class="row">
        <div class="field">
          <label>Action Taken</label>
          <input name="action_taken" placeholder="e.g. Written warning, Parent summoned, 2 days suspension" class="input-text" />
        </div>
        <div class="field">
          <label>Reported By</label>
          <input name="reported_by" placeholder="e.g. Class Teacher, Discipline Incharge" class="input-text" />
        </div>
      </div>
      <div class="field">
        <label>Detailed Remarks / Incident Description</label>
        <textarea name="remarks" rows="3" placeholder="Provide complete facts and evidence about the incident"></textarea>
      </div>
      <div class="modal-footer">
        <button type="button" class="btn btn-outline" onclick="closeModal()">Cancel</button>
        <button type="submit" class="btn btn-primary">Save Disciplinary Record</button>
      </div>
    </form>
  `;
  openModal("Log Disciplinary Incident", html);

  if (!preselectedStudentId) {
    api("/students?status=active").then(students => {
      const select = document.getElementById("modal-disc-student-select");
      if (select) {
        select.innerHTML = students.map(s => `<option value="${s.id}">${s.first_name} ${s.last_name || ''} (${s.admission_no} — ${s.class_name || ''})</option>`).join("");
      }
    });
  }

  document.getElementById("form-add-discipline").addEventListener("submit", async (e) => {
    e.preventDefault();
    const formData = new FormData(e.target);
    const payload = Object.fromEntries(formData.entries());
    payload.branch_id = 1;
    payload.student_id = parseInt(payload.student_id);

    try {
      await api("/discipline", {
        method: "POST",
        body: JSON.stringify(payload)
      });
      closeModal();
      toast("Discipline incident logged successfully!", "success");
      loadDiscipline();
    } catch (err) {
      toast("Error logging discipline incident: " + err.message, "error");
    }
  });
}

function openAddStudentDisciplineModal(studentId, studentName) {
  openAddDisciplineModal(studentId, studentName);
}

async function deleteDisciplineRecord(id) {
  if (!confirm("Are you sure you want to delete this discipline record?")) return;
  try {
    await api(`/discipline/${id}`, { method: "DELETE" });
    toast("Discipline record removed", "info");
    loadDiscipline();
  } catch (err) {
    toast("Delete error: " + err.message, "error");
  }
}

// ==========================================================================
// OFFICIAL PRINTING HELPERS (VOUCHERS & CERTIFICATES)
// ==========================================================================

async function printAdmissionVoucher(studentId) {
  try {
    const v = await api(`/fees/admission-voucher/${studentId}`);
    const printHtml = `
      <div class="voucher-triple-sheet">
        ${['Bank Copy', 'School Copy', 'Student Copy'].map(copyTitle => `
          <div class="voucher-copy-box">
            <div class="voucher-copy-title">${v.school_name}</div>
            <div class="voucher-copy-badge">${copyTitle} — Official Admission Receipt</div>
            <div style="font-size: 10px; text-align: center; margin-bottom: 6px; color: #64748b;">
              ${v.school_address} ${v.school_phone ? '| Ph: ' + v.school_phone : ''}
            </div>
            <div style="text-align:center; margin: 4px 0 6px 0;">
              ${generateBarcodeSvg(v.receipt_no || v.admission_no, 26)}
              <div style="font-size: 8px; font-weight: 700; letter-spacing: 2px; color: #334155;">*${v.receipt_no || v.admission_no}*</div>
            </div>
            <div style="border-top: 1px dashed #cbd5e1; border-bottom: 1px dashed #cbd5e1; padding: 6px 0; margin-bottom: 8px;">
              <div style="display:flex; justify-content:space-between;"><span>Receipt No:</span> <strong>${v.receipt_no}</strong></div>
              <div style="display:flex; justify-content:space-between;"><span>Adm No:</span> <strong>${v.admission_no}</strong></div>
              <div style="display:flex; justify-content:space-between;"><span>Adm Date:</span> <strong>${v.admission_date}</strong></div>
              <div style="display:flex; justify-content:space-between;"><span>Student:</span> <strong>${v.student_name}</strong></div>
              <div style="display:flex; justify-content:space-between;"><span>Father:</span> <span>${v.father_name || "—"}</span></div>
              <div style="display:flex; justify-content:space-between;"><span>Class:</span> <strong>${v.class_name}</strong></div>
              <div style="display:flex; justify-content:space-between;"><span>Session:</span> <span>${v.academic_session}</span></div>
            </div>
            <div style="font-size: 8.5px; background: #f0fdf4; border: 1px solid #86efac; padding: 3px 6px; border-radius: 4px; margin-bottom: 6px; color: #166534;">
              <strong>⚡ Raast / 1-Bill Pay:</strong> Ref: <strong>${v.receipt_no}</strong> | IBAN: <strong>PK36ALSH0000001234567</strong>
            </div>
            <table style="width: 100%; font-size: 10.5px; border-collapse: collapse; margin-bottom: 8px;">
              <thead>
                <tr style="border-bottom: 1px solid #94a3b8; text-align: left;">
                  <th>Description</th>
                  <th style="text-align: right;">Amount</th>
                </tr>
              </thead>
              <tbody>
                <tr><td>Admission / Reg. Fee</td><td style="text-align: right;">${formatCurrency(v.admission_fee)}</td></tr>
                <tr><td>First Month Tuition Fee</td><td style="text-align: right;">${formatCurrency(v.tuition_fee)}</td></tr>
                ${v.other_charges > 0 ? `<tr><td>Other Applicable Charges</td><td style="text-align: right;">${formatCurrency(v.other_charges)}</td></tr>` : ''}
                ${v.discount > 0 ? `<tr style="color: #059669;"><td>Discount / Concession</td><td style="text-align: right;">-${formatCurrency(v.discount)}</td></tr>` : ''}
                <tr style="border-top: 1px solid #475569; font-weight: 800;">
                  <td>Total Amount</td>
                  <td style="text-align: right;">${formatCurrency(v.total_amount)}</td>
                </tr>
              </tbody>
            </table>
            <div style="font-size: 9.5px; background: #f1f5f9; padding: 4px 6px; border-radius: 4px; margin-bottom: 10px;">
              <div><strong>Payment Method:</strong> ${v.payment_method}</div>
              ${v.bank_name ? `<div><strong>Bank:</strong> ${v.bank_name} ${v.bank_account_number ? '(' + v.bank_account_number + ')' : ''}</div>` : ''}
            </div>
            <div style="display: flex; justify-content: space-between; margin-top: 30px; font-size: 9.5px; border-top: 1px solid #94a3b8; padding-top: 4px;">
              <span>Cashier / Officer Stamp</span>
              <span>Parent Signature</span>
            </div>
          </div>
        `).join('')}
      </div>
    `;
    document.getElementById("print-view-container").innerHTML = printHtml;
    window.print();
  } catch (err) {
    toast("Failed to generate admission voucher: " + err.message, "error");
  }
}

async function printCertificate(studentId, certId) {
  try {
    const c = await api(`/students/${studentId}/certificates/${certId}/print`);
    const titles = {
      school_leaving: "School Leaving Certificate",
      character: "Character Certificate",
      transfer: "Transfer Certificate"
    };
    const title = titles[c.certificate_type] || "Official School Certificate";

    const printHtml = `
      <div class="certificate-container">
        <div class="certificate-header">
          <div class="certificate-school-name">${c.school_name}</div>
          <div class="certificate-school-sub">${c.school_address} ${c.school_phone ? '| Ph: ' + c.school_phone : ''}</div>
          <div style="font-size: 11px; margin-top: 6px; color: #475569;">Ref / Certificate No: <strong>${c.certificate_no}</strong> | Issue Date: <strong>${c.issue_date}</strong></div>
        </div>

        <div class="certificate-title">${title}</div>

        <div class="certificate-body">
          This is to certify that <span class="certificate-fill">${c.student_name}</span>,
          child of <span class="certificate-fill">${c.father_name}</span>,
          bearing Admission / Registration No: <span class="certificate-fill">${c.admission_no}</span>
          and B-Form / Reg No: <span class="certificate-fill">${c.b_form_no}</span>,
          Date of Birth: <span class="certificate-fill">${c.dob}</span>,
          was a bona fide student of this institution studying in Class <span class="certificate-fill">${c.class_name}</span>.
          <br><br>
          According to the school records, the student left the institution on <span class="certificate-fill">${c.leaving_date}</span>
          due to <span class="certificate-fill">${c.reason}</span>.
          <br><br>
          During their stay at this institution, the student's general conduct and behavior has been found
          <span class="certificate-fill">${c.conduct}</span>. All institutional dues have been settled up to the date of leaving.
          We wish the student every success in all future academic pursuits.
        </div>

        <div class="certificate-signatures">
          <div class="certificate-sign-line">Class Incharge / Teacher</div>
          <div class="certificate-sign-line">Principal / Headmaster</div>
        </div>
      </div>
    `;
    document.getElementById("print-view-container").innerHTML = printHtml;
    window.print();
  } catch (err) {
    toast("Failed to generate certificate: " + err.message, "error");
  }
}

// ==========================================================================
// ADVANCEMENT FEATURE A: WHATSAPP ABSENTEES NOTIFICATION GATEWAY
// ==========================================================================
async function openWhatsAppAbsenteesModal() {
  const dateInput = document.getElementById("att-date-picker");
  const selectedDate = dateInput && dateInput.value ? dateInput.value : todayLocal();

  try {
    toast(`Fetching absentees for ${selectedDate}...`, "info");
    const res = await api(`/communication/send-absentees-alert?target_date=${selectedDate}`, {
      method: "POST",
    });

    if (!res.alerts || res.alerts.length === 0) {
      toast(`No absent students found on ${selectedDate} with parent contact numbers!`, "info");
      return;
    }

    let rowsHtml = res.alerts.map((a, idx) => `
      <tr style="border-bottom: 1px solid #f1f5f9;">
        <td style="padding: 8px 10px;">${idx + 1}</td>
        <td style="padding: 8px 10px;"><strong>${a.student_name}</strong></td>
        <td style="padding: 8px 10px;"><span class="badge badge-light">${a.class_name}</span></td>
        <td style="padding: 8px 10px;">${a.phone}</td>
        <td style="padding: 8px 10px; text-align: right;">
          <a href="${a.whatsapp_url}" target="_blank" class="btn btn-sm" style="background:#25d366; color:#fff; font-weight:600; text-decoration:none; display:inline-flex; align-items:center; gap:4px; padding:4px 10px; border-radius:4px;">
            <span>📲 Send WhatsApp</span>
          </a>
        </td>
      </tr>
    `).join("");

    const modalHtml = `
      <div style="margin-bottom: 12px; display:flex; justify-content:space-between; align-items:center;">
        <div>
          <span style="font-size: 13px; color: #4b5563;">Date: <strong>${selectedDate}</strong> | Total Absent: <strong>${res.total_absentees}</strong></span>
        </div>
        <button type="button" class="btn btn-sm btn-outline" id="btn-wa-open-all">
          Open All Links (New Tabs)
        </button>
      </div>
      <div style="max-height: 400px; overflow-y: auto; border: 1px solid #e2e8f0; border-radius: 6px;">
        <table style="width: 100%; font-size: 12.5px; border-collapse: collapse;">
          <thead style="background: #f8fafc; border-bottom: 1.5px solid #cbd5e1; text-align: left;">
            <tr>
              <th style="padding: 8px 10px;">#</th>
              <th style="padding: 8px 10px;">Student Name</th>
              <th style="padding: 8px 10px;">Class</th>
              <th style="padding: 8px 10px;">Parent Phone</th>
              <th style="padding: 8px 10px; text-align: right;">Action</th>
            </tr>
          </thead>
          <tbody>
            ${rowsHtml}
          </tbody>
        </table>
      </div>
      <div class="modal-footer" style="margin-top: 14px;">
        <button type="button" class="btn btn-outline" onclick="closeModal()">Close</button>
      </div>
    `;

    openModal(`📲 WhatsApp Absence Alerts (${res.alerts_generated})`, modalHtml);

    document.getElementById("btn-wa-open-all")?.addEventListener("click", () => {
      res.alerts.forEach((a, i) => {
        setTimeout(() => window.open(a.whatsapp_url, "_blank"), i * 400);
      });
      toast(`Opening ${res.alerts.length} WhatsApp chats in tabs...`, "success");
    });
  } catch (err) {
    toast("Error loading absentees alerts: " + err.message, "error");
  }
}

// ==========================================================================
// ADVANCEMENT FEATURE C: BIOMETRIC & RFID ATTENDANCE GATEWAY
// ==========================================================================
async function openBiometricPanelModal() {
  try {
    const devices = await api("/attendance/biometric/devices");
    const deviceListHtml = devices.map(d => `
      <div style="display:flex; justify-content:space-between; align-items:center; background:#f8fafc; border:1px solid #e2e8f0; border-radius:6px; padding:8px 12px; margin-bottom:6px;">
        <div>
          <strong style="color:#0f172a; font-size:13px;">${d.device_serial}</strong>
          <span style="font-size:11px; color:#64748b; margin-left:8px;">📍 ${d.location || 'Entrance Gate'}</span>
        </div>
        <div style="font-size:11px; color:#059669; font-weight:600;">
          🟢 Active (Last sync: ${d.last_sync ? d.last_sync.split('T')[0] : 'Today'})
        </div>
      </div>
    `).join("") || '<p style="font-size:12px; color:#64748b;">No devices registered yet.</p>';

    const modalHtml = `
      <div style="display:grid; grid-template-columns: 1fr 1fr; gap: 16px;">
        <!-- Left: Punch Simulator / Live Terminal -->
        <div style="background: #fff; border: 1px solid #cbd5e1; border-radius: 8px; padding: 14px;">
          <h4 style="margin: 0 0 10px 0; font-size: 14px; color: #1e293b; display:flex; align-items:center; gap:6px;">
            <span>⚡</span> Real-time Biometric / RFID Punch Terminal
          </h4>
          <p style="font-size: 11.5px; color: #64748b; margin-bottom: 12px;">
            Simulate or receive live student/staff punches from hardware turnstiles & fingerprint terminals.
          </p>
          <form id="form-bio-punch" onsubmit="event.preventDefault();">
            <div class="field" style="margin-bottom: 10px;">
              <label style="font-size: 12px; font-weight: 600;">Student / Staff Identifier</label>
              <input type="text" id="bio-punch-identifier" placeholder="Scan RFID / Enter Admission No (e.g. ADM-2026-0007)" required style="width:100%; padding:8px 10px; font-size:13px; border:1.5px solid #0284c7; border-radius:6px; font-weight:600;" />
            </div>
            <div class="field" style="margin-bottom: 10px;">
              <label style="font-size: 12px; font-weight: 600;">Device Gateway</label>
              <select id="bio-punch-device" style="width:100%; padding:7px 10px; font-size:12.5px; border:1px solid #cbd5e1; border-radius:6px;">
                ${devices.map(d => `<option value="${d.device_serial}">${d.device_serial} (${d.location || 'Gate'})</option>`).join("") || '<option value="ZK-TECO-GATE-01">ZK-TECO-GATE-01 (Main Gate)</option>'}
              </select>
            </div>
            <div class="field" style="margin-bottom: 12px;">
              <label style="font-size: 12px; font-weight: 600;">Entity Type</label>
              <div style="display:flex; gap:16px; font-size:12.5px; margin-top:4px;">
                <label style="display:flex; align-items:center; gap:4px; cursor:pointer;"><input type="radio" name="bio-punch-type" value="student" checked /> Student</label>
                <label style="display:flex; align-items:center; gap:4px; cursor:pointer;"><input type="radio" name="bio-punch-type" value="staff" /> Staff Member</label>
              </div>
            </div>
            <button type="submit" class="btn btn-primary" id="btn-submit-bio-punch" style="width:100%; justify-content:center;">
              ⚡ Execute Live Punch
            </button>
          </form>
          <div id="bio-punch-result" style="margin-top:12px; font-size:12px; min-height:40px;"></div>
        </div>

        <!-- Right: Connected Hardware Devices -->
        <div style="background: #fff; border: 1px solid #cbd5e1; border-radius: 8px; padding: 14px;">
          <h4 style="margin: 0 0 10px 0; font-size: 14px; color: #1e293b; display:flex; align-items:center; gap:6px;">
            <span>🏢</span> Connected Gateways & Devices
          </h4>
          <div style="margin-bottom: 12px;">
            ${deviceListHtml}
          </div>
          <div style="border-top:1px dashed #cbd5e1; padding-top:10px;">
            <h5 style="margin:0 0 6px 0; font-size:12px; color:#475569;">+ Register New Hardware Terminal</h5>
            <form id="form-bio-add-device" onsubmit="event.preventDefault();" style="display:flex; flex-direction:column; gap:8px;">
              <input type="text" id="new-dev-serial" placeholder="Serial / ID (e.g. ZKTECO-IN-02)" required style="padding:6px 10px; font-size:12px; border:1px solid #cbd5e1; border-radius:4px;" />
              <input type="text" id="new-dev-loc" placeholder="Location (e.g. Girls Wing Turnstile)" style="padding:6px 10px; font-size:12px; border:1px solid #cbd5e1; border-radius:4px;" />
              <button type="submit" class="btn btn-sm btn-outline" style="align-self:flex-start;">Register Device</button>
            </form>
          </div>
        </div>
      </div>
      <div class="modal-footer" style="margin-top:14px;">
        <button type="button" class="btn btn-outline" onclick="closeModal()">Close</button>
      </div>
    `;

    openModal("Biometric & RFID Hardware Attendance Gateway", modalHtml);

    // Punch submit handler
    document.getElementById("form-bio-punch")?.addEventListener("submit", async () => {
      const ident = document.getElementById("bio-punch-identifier").value.trim();
      const dev = document.getElementById("bio-punch-device").value;
      const isStaff = document.querySelector('input[name="bio-punch-type"]:checked').value === "staff";
      const resBox = document.getElementById("bio-punch-result");

      if (!ident) return;

      try {
        resBox.innerHTML = '<span style="color:#64748b;">Processing punch...</span>';
        const res = await api("/attendance/biometric/simulate-punch", {
          method: "POST",
          body: JSON.stringify({
            identifier: ident,
            device_serial: dev,
            is_staff: isStaff,
          }),
        });

        resBox.innerHTML = `
          <div style="background:#f0fdf4; border:1px solid #86efac; border-radius:6px; padding:8px 10px; color:#166534;">
            <strong>✓ Punch Accepted!</strong><br>
            <span>${res.name} (${res.identifier}) marked <strong>PRESENT</strong></span><br>
            <span style="font-size:10.5px; color:#15803d;">Device: ${res.device} at ${res.time}</span>
          </div>
        `;
        toast(res.message, "success");
        document.getElementById("bio-punch-identifier").value = "";
        document.getElementById("bio-punch-identifier").focus();

        if (STATE.activeTab === "attendance") {
          loadAttendance();
        }
      } catch (err) {
        resBox.innerHTML = `
          <div style="background:#fef2f2; border:1px solid #fca5a5; border-radius:6px; padding:8px 10px; color:#991b1b;">
            <strong>✕ Punch Rejected:</strong> ${err.message}
          </div>
        `;
        toast("Punch failed: " + err.message, "error");
      }
    });

    // Add device handler
    document.getElementById("form-bio-add-device")?.addEventListener("submit", async () => {
      const serial = document.getElementById("new-dev-serial").value.trim();
      const loc = document.getElementById("new-dev-loc").value.trim();
      if (!serial) return;

      try {
        await api("/attendance/biometric/devices", {
          method: "POST",
          body: JSON.stringify({
            branch_id: 1,
            device_serial: serial,
            location: loc,
          }),
        });
        toast("New device registered successfully!", "success");
        openBiometricPanelModal();
      } catch (err) {
        toast("Failed to register device: " + err.message, "error");
      }
    });

  } catch (err) {
    toast("Failed to load biometric devices: " + err.message, "error");
  }
}

// ==========================================================================
// ADVANCEMENT FEATURE D: DATABASE SNAPSHOTS & BACKUP MANAGER
// ==========================================================================
async function loadBackupSnapshots() {
  const container = document.getElementById("snapshot-items");
  if (!container) return;
  try {
    const list = await api("/settings/backup/list");
    if (!list || list.length === 0) {
      container.innerHTML = '<span style="color:#94a3b8; font-size:12px;">No local snapshots created yet. Click "Create Local Snapshot" above.</span>';
      return;
    }

    container.innerHTML = `
      <table style="width: 100%; border-collapse: collapse; font-size: 12px; margin-top: 6px;">
        <thead>
          <tr style="border-bottom: 1px solid #cbd5e1; text-align: left; color: #475569;">
            <th style="padding: 6px 8px;">Snapshot File</th>
            <th style="padding: 6px 8px;">Created At</th>
            <th style="padding: 6px 8px;">Size</th>
            <th style="padding: 6px 8px; text-align: right;">Action</th>
          </tr>
        </thead>
        <tbody>
          ${list.map(s => `
            <tr style="border-bottom: 1px solid #f1f5f9;">
              <td style="padding: 6px 8px; font-weight: 600; color: #1e293b;">${s.filename}</td>
              <td style="padding: 6px 8px; color: #64748b;">${s.created_at}</td>
              <td style="padding: 6px 8px;"><span class="badge badge-light">${s.size_kb} KB</span></td>
              <td style="padding: 6px 8px; text-align: right;">
                <button type="button" class="btn btn-sm btn-outline" onclick="downloadFile('/settings/backup/download?filename=${encodeURIComponent(s.filename)}', '${escapeHtml(s.filename)}')">Download</button>
              </td>
            </tr>
          `).join('')}
        </tbody>
      </table>
    `;
  } catch (err) {
    container.innerHTML = `<span style="color:#ef4444; font-size:12px;">Failed to load snapshots: ${err.message}</span>`;
  }
}

async function handleCreateSnapshot() {
  const btn = document.getElementById("btn-create-snapshot");
  if (btn) btn.disabled = true;
  try {
    toast("Creating offline database snapshot...", "info");
    const res = await api("/settings/backup/create", { method: "POST" });
    toast(res.message || "Snapshot created successfully!", "success");
    await loadBackupSnapshots();
  } catch (err) {
    toast("Snapshot creation failed: " + err.message, "error");
  } finally {
    if (btn) btn.disabled = false;
  }
}

// ==========================================================================
// ADVANCEMENT FEATURE E: TERM RESULT & PROGRESS REPORT CARDS GENERATOR
// ==========================================================================
async function openPrintReportCardModal() {
  try {
    const exams = await api("/exams");
    if (!exams || exams.length === 0) {
      toast("No exams created yet. Please create an exam first.", "warning");
      return;
    }

    const examOptions = exams.map(e => `<option value="${e.id}">${e.name} (${e.start_date || 'Session'})</option>`).join("");
    const classOptions = '<option value="">All Classes</option>' + STATE.classes.map(c => `<option value="${c.id}">${c.name}</option>`).join("");

    const modalHtml = `
      <form id="form-print-report-card" onsubmit="event.preventDefault();">
        <p style="font-size: 13px; color: #64748b; margin-bottom: 14px;">
          Generate high-fidelity, printable Pakistan Board & Cambridge format Term Result & Progress Cards with Subject-wise Marks, Percentages, Grades, and Class Ranks.
        </p>
        <div class="field" style="margin-bottom: 12px;">
          <label style="font-weight: 600;">Select Examination Term *</label>
          <select id="modal-rc-exam" required style="width: 100%; padding: 8px 10px;">
            ${examOptions}
          </select>
        </div>
        <div class="row" style="margin-bottom: 14px;">
          <div class="field">
            <label style="font-weight: 600;">Filter by Class (Optional)</label>
            <select id="modal-rc-class" style="width: 100%; padding: 8px 10px;">
              ${classOptions}
            </select>
          </div>
          <div class="field">
            <label style="font-weight: 600;">Section (Optional)</label>
            <select id="modal-rc-section" style="width: 100%; padding: 8px 10px;">
              <option value="">All Sections</option>
            </select>
          </div>
        </div>
        <div class="modal-footer" style="margin-top: 18px;">
          <button type="button" class="btn btn-outline" onclick="closeModal()">Cancel</button>
          <button type="submit" class="btn btn-primary" id="btn-submit-print-rc">
            🖨️ Generate &amp; Print Report Cards
          </button>
        </div>
      </form>
    `;

    openModal("Print Term Progress & Result Cards", modalHtml);

    document.getElementById("modal-rc-class")?.addEventListener("change", () => {
      updateSectionDropdown("modal-rc-class", "modal-rc-section");
    });

    document.getElementById("form-print-report-card")?.addEventListener("submit", async () => {
      const examId = document.getElementById("modal-rc-exam").value;
      const classId = document.getElementById("modal-rc-class").value;
      const secId = document.getElementById("modal-rc-section").value;
      closeModal();
      await printTermReportCards(examId, classId, secId);
    });

  } catch (err) {
    toast("Failed to open report card modal: " + err.message, "error");
  }
}

async function printTermReportCards(examId, classId = "", sectionId = "") {
  try {
    toast("Generating official report cards...", "info");
    let url = `/exams/${examId}/report-cards`;
    const params = [];
    if (classId) params.push(`class_id=${classId}`);
    if (sectionId) params.push(`section_id=${sectionId}`);
    if (params.length > 0) url += `?${params.join("&")}`;

    const reportCards = await api(url);
    if (!reportCards || reportCards.length === 0) {
      toast("No student marks found for the selected examination criteria.", "warning");
      return;
    }

    const cardsHtml = reportCards.map((rc) => {
      const subjectRows = rc.subjects.map(s => `
        <tr style="border-bottom: 1px solid #e2e8f0;">
          <td style="padding: 6px 10px; font-weight: 600; text-align: left;">${s.subject}</td>
          <td style="padding: 6px 10px; text-align: center;">${s.max_marks}</td>
          <td style="padding: 6px 10px; text-align: center; color: #64748b;">${Math.round(s.max_marks * 0.4)}</td>
          <td style="padding: 6px 10px; text-align: center; font-weight: 700;">${s.marks_obtained}</td>
          <td style="padding: 6px 10px; text-align: center;">${s.percentage.toFixed(1)}%</td>
          <td style="padding: 6px 10px; text-align: center; font-weight: 700; color: ${s.grade === 'F' ? '#ef4444' : '#059669'};">${s.grade}</td>
          <td style="padding: 6px 10px; text-align: center; font-size: 10px;">${s.grade === 'F' ? 'Fail' : 'Pass'}</td>
        </tr>
      `).join("");

      return `
        <div class="report-card-sheet" style="page-break-after: always; max-width: 800px; margin: 0 auto 30px auto; padding: 24px; border: 2px solid #0f172a; border-radius: 8px; background: #fff; font-family: 'Inter', sans-serif;">
          <!-- Header -->
          <div style="text-align: center; border-bottom: 2px solid #0f172a; padding-bottom: 12px; margin-bottom: 14px;">
            <h1 style="font-size: 22px; font-weight: 800; text-transform: uppercase; margin: 0; color: #0f172a; letter-spacing: 0.5px;">${rc.school_name}</h1>
            <p style="font-size: 11px; color: #475569; margin: 4px 0 0 0;">${rc.school_address} ${rc.school_phone ? '| Ph: ' + rc.school_phone : ''}</p>
            <div style="display: inline-block; margin-top: 8px; padding: 4px 16px; background: #0f172a; color: #fff; font-weight: 700; font-size: 12px; border-radius: 20px; letter-spacing: 1px; text-transform: uppercase;">
              ${rc.exam_name} — Comprehensive Term Report Card
            </div>
            <div style="font-size: 11px; font-weight: 600; color: #64748b; margin-top: 4px;">Academic Session: ${rc.session}</div>
          </div>

          <!-- Student Profile Grid -->
          <div style="display: grid; grid-template-columns: 1fr 1fr; gap: 8px; font-size: 12px; background: #f8fafc; border: 1px solid #cbd5e1; border-radius: 6px; padding: 10px 14px; margin-bottom: 14px;">
            <div><strong>Student Name:</strong> <span style="font-size: 13px; font-weight: 700; color: #0f172a;">${rc.student_name}</span></div>
            <div><strong>Father / Guardian:</strong> <span>${rc.father_name}</span></div>
            <div><strong>Admission No:</strong> <span>${rc.admission_no}</span></div>
            <div><strong>Roll No:</strong> <span>${rc.roll_no}</span></div>
            <div><strong>Class & Section:</strong> <strong>${rc.class_name}</strong></div>
            <div><strong>Position / Rank:</strong> <span style="background: #e0e7ff; color: #3730a3; padding: 1px 8px; border-radius: 4px; font-weight: 700;">${rc.rank}</span></div>
          </div>

          <!-- Marks Table -->
          <table style="width: 100%; border-collapse: collapse; font-size: 11.5px; margin-bottom: 14px; border: 1px solid #cbd5e1;">
            <thead>
              <tr style="background: #f1f5f9; border-bottom: 2px solid #94a3b8; text-transform: uppercase; font-size: 10.5px; color: #334155;">
                <th style="padding: 8px 10px; text-align: left;">Subject</th>
                <th style="padding: 8px 10px; text-align: center;">Total</th>
                <th style="padding: 8px 10px; text-align: center;">Passing</th>
                <th style="padding: 8px 10px; text-align: center;">Obtained</th>
                <th style="padding: 8px 10px; text-align: center;">%</th>
                <th style="padding: 8px 10px; text-align: center;">Grade</th>
                <th style="padding: 8px 10px; text-align: center;">Status</th>
              </tr>
            </thead>
            <tbody>
              ${subjectRows}
              <tr style="border-top: 2px solid #0f172a; font-weight: 800; background: #fafafa;">
                <td style="padding: 8px 10px;">GRAND TOTAL</td>
                <td style="padding: 8px 10px; text-align: center;">${rc.total_max}</td>
                <td style="padding: 8px 10px; text-align: center;">${Math.round(rc.total_max * 0.4)}</td>
                <td style="padding: 8px 10px; text-align: center; color: #0f172a; font-size: 13px;">${rc.total_obtained}</td>
                <td style="padding: 8px 10px; text-align: center;">${rc.percentage.toFixed(1)}%</td>
                <td style="padding: 8px 10px; text-align: center; color: #059669; font-size: 13px;">${rc.grade}</td>
                <td style="padding: 8px 10px; text-align: center;">${rc.percentage >= 40 ? 'PROMOTED' : 'DETAINED'}</td>
              </tr>
            </tbody>
          </table>

          <!-- Performance Analysis & Remarks -->
          <div style="display: grid; grid-template-columns: 2fr 1fr; gap: 12px; margin-bottom: 24px;">
            <div style="border: 1px solid #cbd5e1; border-radius: 6px; padding: 8px 12px; font-size: 11px;">
              <strong style="color: #475569;">Teacher / Principal Remarks:</strong>
              <div style="margin-top: 4px; font-style: italic; color: #0f172a; font-weight: 500;">
                "${rc.remarks}"
              </div>
            </div>
            <div style="border: 1px solid #cbd5e1; border-radius: 6px; padding: 8px 12px; font-size: 11px; text-align: center; background: #f8fafc;">
              <div style="color: #64748b;">Overall Result</div>
              <div style="font-size: 18px; font-weight: 800; color: ${rc.grade === 'F' ? '#ef4444' : '#059669'}; margin-top: 2px;">
                GRADE ${rc.grade}
              </div>
              <div style="font-size: 10px; color: #475569;">Position: ${rc.rank} in Class</div>
            </div>
          </div>

          <!-- Grading Criteria Reference -->
          <div style="display:flex; justify-content:space-between; font-size: 9.5px; color: #64748b; border-bottom: 1px solid #e2e8f0; padding-bottom: 6px; margin-bottom: 30px;">
            <span>A+ = 80-100% (Outstanding)</span>
            <span>A = 70-79% (Excellent)</span>
            <span>B = 60-69% (Very Good)</span>
            <span>C = 50-59% (Good)</span>
            <span>D = 40-49% (Satisfactory)</span>
            <span>F = Below 40% (Fail)</span>
          </div>

          <!-- Signatures Footer -->
          <div style="display: flex; justify-content: space-between; margin-top: 40px; font-size: 11px; text-align: center;">
            <div style="width: 160px; border-top: 1.5px solid #475569; padding-top: 4px;">Class Teacher</div>
            <div style="width: 160px; border-top: 1.5px solid #475569; padding-top: 4px;">Examination Controller</div>
            <div style="width: 160px; border-top: 1.5px solid #475569; padding-top: 4px;">Principal &amp; Stamp</div>
          </div>
        </div>
      `;
    }).join("");

    const printContainer = document.getElementById("print-view-container");
    if (printContainer) printContainer.innerHTML = cardsHtml;

    // Show preview modal with print button
    const previewModalHtml = `
      <div style="max-height: 520px; overflow-y: auto; padding: 10px; border: 1px solid #ddd; background: #525659;">
        ${cardsHtml}
      </div>
      <div class="modal-footer" style="margin-top: 14px; display: flex; justify-content: space-between;">
        <span style="font-size: 12px; color: #64748b;">Ready to print <strong>${reportCards.length}</strong> Report Card(s)</span>
        <div>
          <button type="button" class="btn btn-outline" onclick="closeModal()">Close</button>
          <button type="button" class="btn btn-primary" onclick="window.print()">🖨️ Print Now</button>
        </div>
      </div>
    `;

    openModal(`Term Progress Report Cards (${reportCards.length})`, previewModalHtml, true);
  } catch (err) {
    toast("Failed to print report cards: " + err.message, "error");
  }
}



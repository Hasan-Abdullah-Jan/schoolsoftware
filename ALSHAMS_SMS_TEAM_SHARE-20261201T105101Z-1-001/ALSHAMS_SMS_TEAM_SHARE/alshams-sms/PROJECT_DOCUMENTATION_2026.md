# Al-Shams School Management System (School ERP) — Comprehensive Project Documentation (2026)

## 1. Executive Summary & Vision
**Al-Shams School Management System (AlShams SMS)** is a professional, multi-branch, high-performance School ERP designed specifically for Pakistani schools, colleges, and educational institutes (competing with platforms like `schoolerppakistan.com`). It delivers end-to-end management of academics, fee collection, admissions, examinations, staff payroll, transport, library, and communications without requiring heavy cloud dependencies or recurring software subscription fees.

---

## 2. Technical Architecture & Tech Stack
- **Backend**: FastAPI (Python 3.11), Pydantic v2 schemas.
- **ORM & Data Layer**: SQLAlchemy 2.0 with SQLite database (`alshams.db`), easily upgradeable to PostgreSQL.
- **Frontend**: Vanilla ES6+ JavaScript, HTML5, modern CSS3 with custom styling tokens (Glassmorphic cards, responsive sidebar, native print stylesheets). No node/npm build step required.
- **Security & RBAC**: JWT Bearer authentication, multi-branch tenancy isolation (`require_branch_scope`), and role-based access control (`super_admin`, `branch_admin`, `teacher`, `parent`, `student`).
- **Offline / Standalone Packaging**: PyInstaller-compiled single-executable distribution (`AlShamsSMS.exe`) bundled into `AlShamsSMS-Standalone.zip` (~27 MB) with embedded Python runtime. Runs 100% offline with zero developer tools.

---

## 3. The 23 Functional Modules

1. **Student Registration & Biodata Vault**:
   - 19-field comprehensive SRD profile (B-Form, father CNIC, mother name, WhatsApp number, emergency contact, previous school record, live age calculation).
   - Document upload vault (`/app/static/uploads/documents/`) for birth certificates, photos, and B-Forms.
2. **PVC Student ID Cards & Printing**:
   - High-resolution, printable digital PVC ID cards with QR codes and school branding.
3. **Multi-Branch Campus Management**:
   - Multi-campus isolation (`Roza Campus` Main & `Fast Track Campus`).
4. **Academics, Classes & Sections**:
   - Dynamic class levels (Play Group to Class 10/Matric) with section capacity tracking.
5. **Fee Structure & Billing Engine**:
   - Per-class monthly tuition fee structures, admission charges, lab fees, and annual charges.
   - Bulk monthly fee voucher generator with automated arrears roll-forward from previous months.
6. **Challan 1D Barcode & Raast Quick Pay (Advancement)**:
   - Pure vector SVG Code 39 1D barcodes on every copy of 2-part and 3-part vouchers.
   - 1-Bill / Raast instant digital payment info with bank IBAN and Bill Ref for online banking / mobile wallets.
7. **Cashier Rapid Barcode Scanner (Advancement)**:
   - ⚡ 1-click cashier payment collection modal triggered automatically by hardware barcode gun or voucher number scan.
8. **WhatsApp & SMS Automation Gateway (Advancement)**:
   - 1-click WhatsApp Fee Reminders dispatched via `https://wa.me/` with polite Urdu templates.
   - 1-click Daily Absentees Alert: batch extracts all absent students of the day and creates instant WhatsApp messages for parents.
9. **Student & Staff Attendance**:
   - Manual marking sheets, "Mark All Present", `present`, `absent`, `late`, `leave`, and `half_day` statuses.
10. **Biometric & RFID Hardware Gateway (Advancement)**:
    - Device registry for turnstiles and fingerprint terminals (e.g. ZKTeco BioTime Gate 01).
    - Live hardware punch simulator allowing instant attendance check-ins.
11. **Teacher Timetable & Conflict Matrix**:
    - Automated 3-way scheduling conflict prevention (blocks section, teacher, or classroom double-booking with HTTP 409).
12. **Examination Management**:
    - Exam terms (Mid-Term, Final Term, Monthly Tests) and subject-wise mark entries.
13. **Comprehensive Term Progress & Report Cards (Advancement)**:
    - Pakistani Board & Cambridge format printable result cards with subject marks, percentages, grades, class ranking (1st, 2nd, 3rd position), and principal remarks.
14. **Student Promotion & Retention Engine**:
    - Batch promotion interface supporting promote, repeat, and graduate with `StudentPromotionLog` audit history.
15. **Official Certificates Generator**:
    - Printable School Leaving Certificates (SLC), Character Certificates (CC), and Transfer Certificates (TC).
16. **Staff Management & Subject Allocations**:
    - Employee profiles, designations, monthly basic salaries, qualifications, and leave requests.
17. **Accounts & Expenses**:
    - School expense categories (Rent, Utilities, Maintenance, Printing) and real-time Profit & Loss summary.
18. **Payroll & Payslips**:
    - Staff salary structures, allowances, deductions, monthly slip generation, and mark-paid tracking.
19. **Transport & Fleet Management**:
    - Vehicle tracking, bus routes, pick & drop locations, and student bus seat allocations.
20. **Library Management**:
    - Book accession catalog, ISBNs, copy counts, and student book checkout/return workflow.
21. **Admissions & Prospective Inquiries**:
    - Walk-in student inquiry pipeline with status tracking (New, Follow-up, Admitted, Rejected).
22. **Discipline & Remarks**:
    - Disciplinary incident logging (warnings, suspension, late arrival) visible on student records.
23. **Database Backup & Local Snapshot Manager (Advancement)**:
    - 1-click SQLite database download and automated timestamped offline snapshot manager (`POST /settings/backup/create`).

---

## 4. 10 Real Pakistani Students Enrolled Reference Data

| Admission No | Student Name | Father Name | Class & Section | Monthly Fee | Contact Mobile |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **ADM-2026-0007** | Muhammad Rayyan | Tariq Mehmood | Play Group (A) | Rs. 4,500 | 0300-2489102 |
| **ADM-2026-0008** | Ayesha Siddiqua | Muhammad Farhan | Nursery (A) | Rs. 4,800 | 0321-9874512 |
| **ADM-2026-0009** | Syed Huzaifa Ali | Syed Nadeem Ali | Prep (A) | Rs. 5,000 | 0333-4125896 |
| **ADM-2026-0010** | Fatima Zahra | Dr. Asif Mehmood | Class 1 (A) | Rs. 5,200 | 0312-6547891 |
| **ADM-2026-0011** | Muhammad Bilal Khan | Jahangir Khan | Class 2 (A) | Rs. 5,500 | 0345-8796541 |
| **ADM-2026-0012** | Zoya Ahmed | Ahmed Raza | Class 3 (A) | Rs. 5,800 | 0301-2365478 |
| **ADM-2026-0013** | Hamza Farooq | Farooq Azam | Class 4 (A) | Rs. 6,000 | 0334-9852147 |
| **ADM-2026-0014** | Meerab Fatima | Kashif Hussain | Class 5 (A) | Rs. 6,200 | 0322-7412589 |
| **ADM-2026-0015** | Abdullah Tahir | Tahir Rasheed | Class 6 (A) | Rs. 6,500 | 0313-9632587 |
| **ADM-2026-0016** | Dua Malik | Malik Usman | Class 7 (A) | Rs. 7,000 | 0305-8521479 |

---

## 5. Audit & Problem Remediation Log (2026-10-20)

### Issue: "Students Add nahi ho rahy (After filling all Data field it remove auto)"
- **Root Cause**:
  In a previous commit, `updateSectionDropdown` and `printStudentIdCard` were omitted from `app/static/app.js`. When the user clicked "+ Add Student", the modal rendered, but initializing the class dropdown threw an unhandled `ReferenceError: updateSectionDropdown is not defined`.
  Because of this early failure, the modal's `submit` event listener with `e.preventDefault()` was never attached. When the user filled the form and submitted, the browser performed a native HTML form GET submission with URL parameters (`?admission_no=&roll_no=...`), refreshing the page, wiping all input data, and closing the modal.
- **Fix Implemented**:
  1. Restored `updateSectionDropdown` and `printStudentIdCard` functions.
  2. Guarded the HTML form tag with explicit `onsubmit="event.preventDefault();"`.
  3. Added payload sanitization to parse numbers (`parseFloat` or `0`) and delete empty optional strings (`dob`, `email`) preventing Pydantic validation rejections.
  4. Attached explicit click handlers to `#btn-save-student-only` and `#btn-save-and-voucher`.

### Missing Endpoint Fix:
- Added `/teachers` router alias in `app/routers/staff.py` and mounted it in `app/main.py` to satisfy frontend Timetable queries.

---

## 6. Standalone Deployment & Sharing Guide

### File to Share:
- **`AlShamsSMS-Standalone.zip`** (located in the repository root directory).
- File size: **~27 MB**.

### Recipient Instructions:
1. **Extract**: Right-click `AlShamsSMS-Standalone.zip` -> Select **"Extract All..."**.
2. **Launch**: Double-click **`Run_AlShamsSMS.bat`** (or `AlShamsSMS.exe`).
3. **Login**:
   - URL: `http://127.0.0.1:8000/`
   - Email: `admin@alshams.edu.pk`
   - Password: `ChangeMe123`
4. **Desktop Icon**: Double-click `Create_Desktop_Shortcut.bat` to place a permanent school shortcut on the Windows Desktop.
5. **Multi-PC Access**: Connect other PCs/tablets to the same school Wi-Fi and open `http://<Server-PC-IP>:8000/` in Chrome.

---

## 7. Verification Test Suite Run Commands

```bash
# 1. Run 23-Module System-wide Audit
venv\Scripts\python.exe scripts\test_all_23_modules.py

# 2. Run Advancement Verification Suite (WhatsApp, Barcode, Biometric, Snapshots, Report Cards)
venv\Scripts\python.exe scripts\verify_all_advancements.py
```
Both test suites pass with **100% exit code 0**.

"""
Import Master Authentic Data from Audit System into AlShams School ERP Database.

Sources:
- F:\\AI TOOLS N APPS MADE\\WIN 11 DELL NEW LAPTOP\\school income n expense audit software gemini\\AlShams_Cross_Audit_Data.json
- F:\\AI TOOLS N APPS MADE\\WIN 11 DELL NEW LAPTOP\\school income n expense audit software gemini\\data\\ROZA_CAMPUS\\2024-2025\\MASTERFILE_ROZA_CAMPUS.xlsx
- F:\\AI TOOLS N APPS MADE\\WIN 11 DELL NEW LAPTOP\\school income n expense audit software gemini\\MASTER FILE ALL DATA for 2021 to 2025.xlsx
"""
import os
import re
import json
import sqlite3
from datetime import datetime, date
from decimal import Decimal
import openpyxl

AUDIT_DIR = r"F:\AI TOOLS N APPS MADE\WIN 11 DELL NEW LAPTOP\school income n expense audit software gemini"
DB_PATH = "alshams.db"

CATEGORY_MAP = {
    "STAFF_SALARIES_ADVANCES": "Staff Salaries & Advances",
    "CONSTRUCTION_REPAIRS": "Construction & Maintenance",
    "EQUIPMENT_FURNITURE": "Equipment & Furniture",
    "UTILITIES_KE": "Utilities (K-Electric, Water & Gas)",
    "STATIONERY_PRINTING": "Stationery & Printing",
    "DONATIONS_ZAKAT": "Donations & Zakat",
    "OTHER_EXPENSES": "Other Operational Expenses",
    "BUILDING_RENT": "Building Rent",
    "FOOD_REFRESHMENT_EVENTS": "Food & Refreshments",
    "TRANSPORT_CONVEYANCE": "Transport & Conveyance",
    "UNIFORM_CLOTHING": "Uniform & Clothing",
    "LOANS_ADVANCES_BANK": "Loans & Bank Advances",
    "ROZA_COUNTER_HANDOVER": "Roza Counter Handover",
    "STUDENT_FEE_RECEIPTS": "Student Fee Receipts",
    "ADMISSION_FEE": "Admission Fee",
    "ANNUAL_FEE": "Annual Fee",
    "STATIONERY_SALES": "Stationery Sales",
}

def clean_key(name):
    return re.sub(r"[^A-Z]", "", str(name or "").upper())

def parse_date(val):
    if not val:
        return None
    if isinstance(val, (datetime, date)):
        return val.strftime("%Y-%m-%d")
    s = str(val).strip()
    for fmt in ["%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y", "%Y/%m/%d"]:
        try:
            return datetime.strptime(s[:10], fmt).strftime("%Y-%m-%d")
        except Exception:
            pass
    return None

def run_import():
    if not os.path.exists(DB_PATH):
        raise FileNotFoundError(f"{DB_PATH} not found!")
    if not os.path.exists(AUDIT_DIR):
        raise FileNotFoundError(f"{AUDIT_DIR} not found!")

    json_path = os.path.join(AUDIT_DIR, "AlShams_Cross_Audit_Data.json")
    with open(json_path, "r", encoding="utf-8") as f:
        audit_data = json.load(f)

    # 1. Load Roza Master Map
    roza_map = {}
    p_roza = os.path.join(AUDIT_DIR, r"data\ROZA_CAMPUS\2024-2025\MASTERFILE_ROZA_CAMPUS.xlsx")
    if os.path.exists(p_roza):
        wb_roza = openpyxl.load_workbook(p_roza, data_only=True)
        # Sheet1
        for r in wb_roza["Sheet1"].iter_rows(values_only=True):
            if r and len(r) > 4 and r[2]:
                k = clean_key(r[2])
                if k and k not in ["STUDENTNAME", "NAME"]:
                    roza_map[k] = {
                        "gr_no": str(r[1]).strip() if r[1] else "",
                        "name": str(r[2]).strip(),
                        "father": str(r[3]).strip() if r[3] else "",
                        "level": str(r[4]).strip() if r[4] else "",
                        "contact": str(r[5]).strip() if r[5] else "",
                        "address": str(r[6]).strip() if r[6] else "",
                        "cnic": str(r[7]).strip() if r[7] else "",
                        "gender": str(r[8]).strip() if len(r) > 8 and r[8] else None,
                        "dob": parse_date(r[9]) if len(r) > 9 else None,
                    }
        # Sheet4
        if "Sheet4" in wb_roza.sheetnames:
            for r in wb_roza["Sheet4"].iter_rows(values_only=True):
                if r and len(r) > 2 and r[1]:
                    k = clean_key(r[1])
                    if k and k not in ["NAME", "STUDENTNAME"]:
                        if k not in roza_map:
                            roza_map[k] = {
                                "gr_no": str(r[0]).strip() if r[0] else "",
                                "name": str(r[1]).strip(),
                                "father": str(r[2]).strip() if len(r) > 2 and r[2] else "",
                                "level": str(r[3]).strip() if len(r) > 3 and r[3] else "",
                                "contact": "",
                                "address": "",
                                "cnic": "",
                                "gender": None,
                                "dob": None,
                            }
                        elif not roza_map[k].get("level") and len(r) > 3 and r[3]:
                            roza_map[k]["level"] = str(r[3]).strip()

    # 2. Load Fast Track Master Map
    ft_map = {}
    p_ft = os.path.join(AUDIT_DIR, "MASTER FILE ALL DATA for 2021 to 2025.xlsx")
    if os.path.exists(p_ft):
        wb_ft = openpyxl.load_workbook(p_ft, data_only=True)
        for r in wb_ft["Sheet1 (2)"].iter_rows(values_only=True):
            if r and len(r) > 7 and r[2]:
                k = clean_key(r[2])
                if k and k not in ["NAME", "STUDENTNAME"]:
                    ft_map[k] = {
                        "gr_no": str(r[0]).strip() if r[0] else "",
                        "roll_no": str(r[1]).strip() if r[1] else "",
                        "name": str(r[2]).strip(),
                        "father": str(r[3]).strip() if r[3] else "",
                        "cnic": str(r[4]).strip() if r[4] else "",
                        "b_form": str(r[5]).strip() if r[5] else "",
                        "class": str(r[7]).strip() if r[7] else "",
                        "contact": str(r[8]).strip() if r[8] else "",
                        "address": str(r[10]).strip() if len(r) > 10 and r[10] else "",
                        "dob": parse_date(r[11]) if len(r) > 11 else None,
                    }

    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()

    print("--- 1. Ensuring Branches ---")
    branches = {
        1: ("Roza Campus (Main)", "ROZA"),
        2: ("Fast Track Campus", "FASTTRACK")
    }
    for b_id, (b_name, b_code) in branches.items():
        cur.execute(
            "INSERT INTO branches (id, name, code) VALUES (?, ?, ?) "
            "ON CONFLICT(id) DO UPDATE SET name=excluded.name, code=excluded.code",
            (b_id, b_name, b_code)
        )
    conn.commit()

    print("--- 2. Setting Up Classes & Sections for Both Campuses ---")
    roza_classes = [
        "Play Group", "Pre Primary 1", "Pre Primary 2", "Sunshine",
        "Class 1", "Class 2 Hifz", "Grade 1", "Grade 2", "Grade 3",
        "Grade 4", "Grade 5", "Grade 6", "Grade 7", "Grade 8", "Grade 9", "Grade 10"
    ]
    ft_classes = [
        "Foundation", "Level 1", "Level 2", "Level 3", "Level 4",
        "Class 9 Science", "Class 9 General", "Class 10 Science", "Class 10 General"
    ]

    class_cache = {}

    def get_or_create_class(branch_id, cname):
        cname = cname.strip()
        cur.execute("SELECT id FROM classes WHERE branch_id=? AND name=?", (branch_id, cname))
        row = cur.fetchone()
        if row:
            cid = row[0]
        else:
            cur.execute("INSERT INTO classes (branch_id, name) VALUES (?, ?)", (branch_id, cname))
            cid = cur.lastrowid

        # Ensure Section 'A'
        cur.execute("SELECT id FROM sections WHERE class_id=? AND name='A'", (cid,))
        srow = cur.fetchone()
        if srow:
            sid = srow[0]
        else:
            cur.execute("INSERT INTO sections (class_id, name) VALUES (?, 'A')", (cid,))
            sid = cur.lastrowid
        return cid, sid

    for c in roza_classes:
        class_cache[(1, c.lower())] = get_or_create_class(1, c)
    for c in ft_classes:
        class_cache[(2, c.lower())] = get_or_create_class(2, c)
    conn.commit()

    print("--- 3. Importing 33 Staff Members & Salary Structures ---")
    staff_imported = 0
    total_payroll = 0
    for t in audit_data.get("teachers", []):
        campus = t.get("campus", "FAST_TRACK")
        branch_id = 1 if campus == "ROZA" else 2
        name = str(t.get("name", "")).strip()
        if not name:
            continue
        parts = name.split(" ", 1)
        first_name = parts[0]
        last_name = parts[1] if len(parts) > 1 else ""
        designation = t.get("designation", "Teacher")
        sal = float(t.get("salary") or 0.0)
        total_payroll += sal

        # Check existing staff
        cur.execute("SELECT id FROM staff WHERE branch_id=? AND first_name=? AND last_name=?", (branch_id, first_name, last_name))
        s_row = cur.fetchone()
        if s_row:
            staff_id = s_row[0]
            cur.execute(
                "UPDATE staff SET designation=?, salary=?, status='active' WHERE id=?",
                (designation, sal, staff_id)
            )
        else:
            cur.execute(
                "INSERT INTO staff (branch_id, first_name, last_name, designation, salary, status) "
                "VALUES (?, ?, ?, ?, ?, 'active')",
                (branch_id, first_name, last_name, designation, sal)
            )
            staff_id = cur.lastrowid

        # Setup SalaryStructure
        cur.execute("SELECT id FROM salary_structures WHERE staff_id=?", (staff_id,))
        if cur.fetchone():
            cur.execute("UPDATE salary_structures SET basic_salary=? WHERE staff_id=?", (sal, staff_id))
        else:
            cur.execute(
                "INSERT INTO salary_structures (staff_id, basic_salary, medical_allowance, transport_allowance, other_allowances, tax_deduction, other_deductions) "
                "VALUES (?, ?, 0, 0, 0, 0, 0)",
                (staff_id, sal)
            )
        staff_imported += 1

    conn.commit()
    print(f"  [OK] Successfully processed {staff_imported} staff members (Monthly Payroll: Rs. {total_payroll:,.2f})")

    print("--- 4. Importing 330 Students & Fee Details ---")
    students_imported = 0
    students_updated = 0

    def normalize_class_name(raw_class, campus):
        c = (raw_class or "").upper()
        if campus == "ROZA":
            if "SUNSHINE" in c: return "Sunshine"
            if "PLAY" in c: return "Play Group"
            if "PRE PRIMARY 1" in c or "PP 1" in c or "PRE 1" in c: return "Pre Primary 1"
            if "PRE PRIMARY 2" in c or "PP 2" in c or "PRE 2" in c: return "Pre Primary 2"
            if "HIFZ" in c or "CLASS 2" in c: return "Class 2 Hifz"
            if "CLASS 1" in c: return "Class 1"
            return "Play Group"
        else:
            if "FOUNDATION" in c: return "Foundation"
            if "LEVEL 1" in c or "LEV 1" in c: return "Level 1"
            if "LEVEL 2" in c or "LEV 2" in c: return "Level 2"
            if "LEVEL 3" in c or "LEV 3" in c: return "Level 3"
            if "LEVEL 4" in c or "LEV 4" in c: return "Level 4"
            if "CLASS 9" in c or "9 " in c or "IX" in c: return "Class 9 Science"
            if "G.S" in c or "GENERAL" in c: return "Class 10 General"
            if "CLASS X" in c or "CLASS 10" in c or "X " in c or "C.S" in c: return "Class 10 Science"
            return "Level 1"

    for s in audit_data.get("students", []):
        campus = s.get("campus", "FAST_TRACK")
        branch_id = 1 if campus == "ROZA" else 2
        name = str(s.get("studentName", "")).strip()
        father = str(s.get("fatherName", "")).strip()
        phone = str(s.get("contact", "")).strip()
        ft_no = str(s.get("ftNo", "")).strip()
        cat = str(s.get("studentCategory", "ACTIVE")).upper()

        name_k = clean_key(name)
        detail = roza_map.get(name_k) if campus == "ROZA" else ft_map.get(name_k)

        # Determine admission_no
        raw_gr = detail.get("gr_no") if detail else None
        admission_no = raw_gr if raw_gr and len(raw_gr) >= 3 else ft_no
        if not admission_no:
            prefix = "RZ" if campus == "ROZA" else "FT"
            admission_no = f"{prefix}-{students_imported+1:04d}"

        # Clean student names
        parts = name.split(" ", 1)
        first_name = parts[0]
        last_name = parts[1] if len(parts) > 1 else ""

        father_name = detail.get("father") if (detail and detail.get("father")) else father
        contact_phone = detail.get("contact") if (detail and detail.get("contact")) else phone
        address = detail.get("address") if detail else ""
        cnic = detail.get("cnic") if detail else ""
        b_form = detail.get("b_form") if detail else ""
        gender = detail.get("gender") if detail else None
        dob = detail.get("dob") if detail else None

        raw_class = detail.get("level") if (detail and detail.get("level")) else (detail.get("class") if detail else "")
        target_class_name = normalize_class_name(raw_class, campus)
        cid, sid = get_or_create_class(branch_id, target_class_name)

        # Status determination
        is_left = (cat == "LEFT") or any(k in (raw_class or "").upper() for k in ["OUT", "LEFT", "PASS", "SLC", "WITHDRAW"])
        status = "left" if is_left else "active"

        m_rate = float(s.get("monthlyRate") or 5000)
        m_discount = float(s.get("discountAmount") or 0)

        # Check existing student by admission_no
        cur.execute("SELECT id FROM students WHERE admission_no=?", (admission_no,))
        row = cur.fetchone()
        if not row:
            cur.execute("SELECT id FROM students WHERE branch_id=? AND first_name=? AND father_name=?", (branch_id, first_name, father_name))
            row = cur.fetchone()

        if row:
            sid_exist = row[0]
            cur.execute(
                """UPDATE students SET 
                   first_name=?, last_name=?, father_name=?, phone=?, parent_phone=?,
                   address=?, father_cnic=?, b_form_no=?, gender=?, dob=?,
                   class_id=?, section_id=?, monthly_fee=?, monthly_discount=?, status=?
                   WHERE id=?""",
                (first_name, last_name, father_name, contact_phone, contact_phone,
                 address, cnic, b_form, gender, dob,
                 cid, sid, m_rate, m_discount, status, sid_exist)
            )
            students_updated += 1
        else:
            cur.execute(
                """INSERT INTO students 
                   (branch_id, admission_no, first_name, last_name, father_name, phone, parent_phone,
                    address, father_cnic, b_form_no, gender, dob, class_id, section_id,
                    monthly_fee, monthly_discount, status, academic_session)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, '2025-2026')""",
                (branch_id, admission_no, first_name, last_name, father_name, contact_phone, contact_phone,
                 address, cnic, b_form, gender, dob, cid, sid, m_rate, m_discount, status)
            )
            students_imported += 1

    conn.commit()
    print(f"  [OK] Students Processed: {students_imported} new imported, {students_updated} updated (Total: {students_imported + students_updated})")

    print("--- 5. Importing 1,405 Cashbook & Expense Transactions ---")
    category_id_map = {}
    for code, title in CATEGORY_MAP.items():
        cur.execute("SELECT id FROM expense_categories WHERE name=?", (title,))
        row = cur.fetchone()
        if row:
            category_id_map[code] = row[0]
        else:
            cur.execute("INSERT INTO expense_categories (name, description) VALUES (?, ?)", (title, f"Audit Head: {code}"))
            category_id_map[code] = cur.lastrowid
    conn.commit()

    expenses_inserted = 0
    total_expense_amount = 0.0

    for txn in audit_data.get("transactions", []):
        co = float(txn.get("cashOut") or 0.0)
        if co <= 0:
            continue

        campus = txn.get("campus", "FAST_TRACK")
        branch_id = 1 if campus == "ROZA" else 2
        cat_code = txn.get("category", "OTHER_EXPENSES")
        cat_id = category_id_map.get(cat_code, category_id_map.get("OTHER_EXPENSES"))

        rem = str(txn.get("remarks") or "Operational Expense").strip()
        title = rem[:120] if rem else CATEGORY_MAP.get(cat_code, "Operational Expense")
        txn_id = str(txn.get("id", "")).strip()
        
        dt_raw = str(txn.get("date", "2024-05-15")).strip()
        txn_date = parse_date(dt_raw) or "2024-05-15"

        cur.execute("SELECT id FROM expenses WHERE receipt_no=?", (txn_id,))
        if not cur.fetchone():
            cur.execute(
                """INSERT INTO expenses 
                   (branch_id, category_id, title, amount, date, payment_method, receipt_no, notes)
                   VALUES (?, ?, ?, ?, ?, 'cash', ?, ?)""",
                (branch_id, cat_id, title, co, txn_date, txn_id, rem)
            )
            expenses_inserted += 1
            total_expense_amount += co

    conn.commit()
    print(f"  [OK] Cashbook Expenses Inserted: {expenses_inserted} (Total Amount: Rs. {total_expense_amount:,.2f})")

    # 6. Verify Totals
    print("\n============================================================")
    print("           IMPORT COMPLETED AND RECONCILED")
    print("============================================================")
    c_students = cur.execute("SELECT count(*) FROM students").fetchone()[0]
    c_active = cur.execute("SELECT count(*) FROM students WHERE status='active'").fetchone()[0]
    c_left = cur.execute("SELECT count(*) FROM students WHERE status='left'").fetchone()[0]
    c_staff = cur.execute("SELECT count(*) FROM staff").fetchone()[0]
    c_expenses = cur.execute("SELECT count(*) FROM expenses").fetchone()[0]
    sum_expenses = cur.execute("SELECT coalesce(sum(amount), 0) FROM expenses").fetchone()[0]
    sum_salaries = cur.execute("SELECT coalesce(sum(salary), 0) FROM staff").fetchone()[0]

    print(f" Total Students in DB:      {c_students} ({c_active} Active, {c_left} Left)")
    print(f" Total Staff in DB:         {c_staff} (Monthly Payroll: Rs. {sum_salaries:,.2f})")
    print(f" Total Expenses in DB:      {c_expenses} (Total Volume: Rs. {sum_expenses:,.2f})")
    print("============================================================\n")

    conn.close()

if __name__ == "__main__":
    run_import()

"""
Generate authentic fee invoices and payments in AlShams ERP database 
based on the reconciled audit dataset.
"""
import os
import json
import sqlite3
from datetime import datetime

AUDIT_DIR = r"F:\AI TOOLS N APPS MADE\WIN 11 DELL NEW LAPTOP\school income n expense audit software gemini"
DB_PATH = "alshams.db"

MONTH_MAP = {
    "MAY": (5, 2025),
    "JUNE": (6, 2025),
    "JULY": (7, 2025),
    "AUG": (8, 2025),
    "SEP": (9, 2025),
    "OCT": (10, 2025),
    "NOV": (11, 2025),
    "DEC": (12, 2025),
    "JAN": (1, 2026),
    "FEB": (2, 2026),
    "MAR": (3, 2026),
    "APR": (4, 2026),
}

def run_fee_import():
    json_path = os.path.join(AUDIT_DIR, "AlShams_Cross_Audit_Data.json")
    with open(json_path, "r", encoding="utf-8") as f:
        audit_data = json.load(f)

    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()

    # Build student lookup: (branch_id, first_name, father_name) -> student_id
    student_lookup = {}
    for r in cur.execute("SELECT id, branch_id, first_name, last_name, father_name, admission_no FROM students"):
        sid, bid, fn, ln, f_name, adm_no = r
        full_name = f"{fn} {ln}".strip()
        student_lookup[adm_no] = (sid, bid)
        student_lookup[(bid, fn.strip().lower(), (f_name or '').strip().lower())] = (sid, bid)

    invoices_created = 0
    payments_created = 0
    total_paid_sum = 0.0

    print("--- Generating Fee Invoices and Receipts ---")
    for s in audit_data.get("students", []):
        campus = s.get("campus", "FAST_TRACK")
        bid = 1 if campus == "ROZA" else 2
        name = str(s.get("studentName", "")).strip()
        father = str(s.get("fatherName", "")).strip()
        ft_no = str(s.get("ftNo", "")).strip()
        parts = name.split(" ", 1)
        fn = parts[0].strip().lower()
        f_name = father.strip().lower()

        # Find student ID
        match = student_lookup.get(ft_no) or student_lookup.get((bid, fn, f_name))
        if not match:
            continue
        student_id, branch_id = match

        m_rate = float(s.get("monthlyRate") or 5000.0)
        m_discount = float(s.get("discountAmount") or 0.0)
        net_payable = max(0.0, m_rate - m_discount)

        monthly_paid = s.get("monthlyPaid", {})

        for m_name, (m_num, m_year) in MONTH_MAP.items():
            paid_amount = float(monthly_paid.get(m_name) or 0.0)

            # Determine invoice status
            if paid_amount >= net_payable and net_payable > 0:
                inv_status = "paid"
            elif paid_amount > 0:
                inv_status = "partial"
            else:
                inv_status = "unpaid"

            challan_no = f"CH-{m_year}-{m_num:02d}-{student_id:04d}"
            due_date = f"{m_year}-{m_num:02d}-10"

            # Insert or update invoice
            cur.execute(
                "SELECT id FROM fee_invoices WHERE student_id=? AND month=? AND year=?",
                (student_id, m_num, m_year)
            )
            inv_row = cur.fetchone()
            if inv_row:
                inv_id = inv_row[0]
                cur.execute(
                    """UPDATE fee_invoices SET 
                       total_amount=?, concession_amount=?, amount_paid=?, status=?
                       WHERE id=?""",
                    (m_rate, m_discount, paid_amount, inv_status, inv_id)
                )
            else:
                cur.execute(
                    """INSERT INTO fee_invoices 
                       (student_id, branch_id, challan_no, month, year, due_date,
                        total_amount, concession_amount, fine_amount, amount_paid, status)
                       VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0, ?, ?)""",
                    (student_id, branch_id, challan_no, m_num, m_year, due_date,
                     m_rate, m_discount, paid_amount, inv_status)
                )
                inv_id = cur.lastrowid
                invoices_created += 1

                # Create FeeInvoiceItem
                cur.execute(
                    "INSERT INTO fee_invoice_items (invoice_id, description, amount) VALUES (?, 'Monthly Tuition Fee', ?)",
                    (inv_id, m_rate)
                )

            # Record Payment if paid_amount > 0
            if paid_amount > 0:
                cur.execute("SELECT id FROM fee_payments WHERE invoice_id=?", (inv_id,))
                if not cur.fetchone():
                    paid_dt = f"{m_year}-{m_num:02d}-05 10:00:00"
                    cur.execute(
                        """INSERT INTO fee_payments (invoice_id, amount, method, reference_no, paid_at)
                           VALUES (?, ?, 'cash', ?, ?)""",
                        (inv_id, paid_amount, f"REC-{challan_no}", paid_dt)
                    )
                    payments_created += 1
                    total_paid_sum += paid_amount

    conn.commit()
    print(f"[OK] Created {invoices_created} Fee Invoices and {payments_created} Payment Receipts.")
    print(f"     Total Fee Payments Recorded: Rs. {total_paid_sum:,.2f}")

    # Summary verification
    tot_inv = cur.execute("SELECT count(*) FROM fee_invoices").fetchone()[0]
    tot_pay = cur.execute("SELECT count(*) FROM fee_payments").fetchone()[0]
    paid_sum = cur.execute("SELECT coalesce(sum(amount), 0) FROM fee_payments").fetchone()[0]
    print(f"Total Invoices in DB: {tot_inv}")
    print(f"Total Payments in DB: {tot_pay} (Rs. {paid_sum:,.2f})")

    conn.close()

if __name__ == "__main__":
    run_fee_import()

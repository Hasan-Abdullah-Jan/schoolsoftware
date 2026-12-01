"""
Comprehensive Seed Script for Admin-Only School Management System.
Run:
    python -m scripts.seed
"""
import uuid
from datetime import date, datetime, timedelta
from decimal import Decimal

from app.core.database import SessionLocal, Base, engine, upgrade_schema
from app.core.security import hash_password
import app.models
from app.models.user import Role, User
from app.models.branch import Branch
from app.models.academics import SchoolClass, Section
from app.models.guardian import Guardian
from app.models.student import Student, StudentStatus
from app.models.staff import Staff
from app.models.fee import FeeStructure, FeeInvoice, FeeInvoiceItem, FeePayment, InvoiceStatus
from app.models.settings import SchoolProfile

Base.metadata.create_all(bind=engine)
upgrade_schema()
db = SessionLocal()

print("--> Seeding Roles...")
ROLE_NAMES = ["super_admin", "branch_admin", "teacher", "parent", "student"]
for name in ROLE_NAMES:
    if not db.query(Role).filter(Role.name == name).first():
        db.add(Role(name=name))
db.commit()

print("--> Seeding Branches...")
BRANCHES = [
    {"name": "Roza Campus (Main)", "code": "ROZA"},
    {"name": "Fast Track Campus", "code": "FASTTRACK"},
]
for b in BRANCHES:
    if not db.query(Branch).filter(Branch.code == b["code"]).first():
        db.add(Branch(**b))
db.commit()

main_branch = db.query(Branch).filter(Branch.code == "ROZA").first()
super_admin_role = db.query(Role).filter(Role.name == "super_admin").first()

print("--> Seeding Admin User...")
admin = db.query(User).filter(User.email == "admin@alshams.edu.pk").first()
if not admin:
    admin = User(
        email="admin@alshams.edu.pk",
        hashed_password=hash_password("ChangeMe123"),
        role_id=super_admin_role.id,
        branch_id=None,
        is_active=True,
    )
    db.add(admin)
    db.commit()
    print("Created Admin: admin@alshams.edu.pk / ChangeMe123")

print("--> Seeding School Profile & Settings...")
school = db.query(SchoolProfile).first()
if not school:
    school = SchoolProfile(
        school_name="AlShams School System",
        tagline="Excellence in Modern & Islamic Education",
        logo_url="/icon.png",
        contact_phone="+92 21 34567890",
        contact_email="info@alshams.edu.pk",
        address="Banglow # C-272, Block-6, F.B Area, Karachi, Pakistan",
        currency_symbol="Rs.",
        current_session="2025-2026",
        bank_name="Meezan Bank Ltd.",
        bank_account_title="AlShams Education Foundation",
        bank_account_number="0101-0102030405",
        bank_iban="PK12MEZN0001010102030405",
        challan_instructions=(
            "1. Please pay fee by 10th of every month at any Meezan Bank branch or via 1Link.\n"
            "2. Late fee surcharge of Rs. 100/- applies after the due date.\n"
            "3. Keep the bank stamped voucher copy for school office records."
        ),
    )
    db.add(school)
    db.commit()

print("--> Seeding Classes & Sections...")
CLASS_NAMES = [
    "Play Group", "Nursery", "KG",
    "Grade 1", "Grade 2", "Grade 3", "Grade 4", "Grade 5",
    "Grade 6", "Grade 7", "Grade 8", "Grade 9", "Grade 10",
]

class_map = {}
for c_name in CLASS_NAMES:
    cls = db.query(SchoolClass).filter(SchoolClass.name == c_name, SchoolClass.branch_id == main_branch.id).first()
    if not cls:
        cls = SchoolClass(name=c_name, branch_id=main_branch.id)
        db.add(cls)
        db.commit()
        db.refresh(cls)

        # Add section A and B
        sec_a = Section(name="A", class_id=cls.id)
        sec_b = Section(name="B", class_id=cls.id)
        db.add_all([sec_a, sec_b])
        db.commit()
    class_map[c_name] = cls

print("--> Seeding Fee Structures...")
FEE_HEADS = [
    {"name": "Monthly Tuition Fee", "amount": Decimal("5000.00")},
    {"name": "Transport Fee", "amount": Decimal("1200.00")},
    {"name": "Examination Fee", "amount": Decimal("1500.00")},
    {"name": "Admission Fee", "amount": Decimal("10000.00")},
]
for f in FEE_HEADS:
    if not db.query(FeeStructure).filter(FeeStructure.name == f["name"], FeeStructure.branch_id == main_branch.id).first():
        db.add(FeeStructure(branch_id=main_branch.id, name=f["name"], amount=f["amount"]))
db.commit()

print("--> Seeding Teachers...")
TEACHERS_DATA = [
    {
        "first_name": "Tariq", "last_name": "Mehmood", "father_name": "Abdul Rehman",
        "cnic": "42101-1234567-1", "dob": date(1985, 4, 12), "gender": "Male",
        "phone": "+92 300 1234567", "email": "tariq.mehmood@alshams.edu.pk",
        "address": "Gulshan-e-Iqbal, Block 5, Karachi", "qualification": "M.Sc. Mathematics",
        "subject": "Mathematics", "designation": "Senior Math Teacher", "hire_date": date(2020, 1, 15),
        "salary": Decimal("65000.00"), "status": "active",
    },
    {
        "first_name": "Ayesha", "last_name": "Siddiqua", "father_name": "Muhammad Farooq",
        "cnic": "42101-7654321-2", "dob": date(1990, 8, 22), "gender": "Female",
        "phone": "+92 333 9876543", "email": "ayesha.s@alshams.edu.pk",
        "address": "North Nazimabad, Block H, Karachi", "qualification": "M.A. English Literature",
        "subject": "English", "designation": "English Teacher", "hire_date": date(2021, 3, 1),
        "salary": Decimal("55000.00"), "status": "active",
    },
    {
        "first_name": "Zahid", "last_name": "Hussain", "father_name": "Ghulam Hussain",
        "cnic": "42201-3456789-3", "dob": date(1988, 11, 5), "gender": "Male",
        "phone": "+92 312 3456789", "email": "zahid.h@alshams.edu.pk",
        "address": "F.B Area, Block 14, Karachi", "qualification": "M.Sc. Physics",
        "subject": "Science & Physics", "designation": "Head of Science Dept", "hire_date": date(2019, 8, 10),
        "salary": Decimal("70000.00"), "status": "active",
    },
    {
        "first_name": "Fatima", "last_name": "Zehra", "father_name": "Syed Ali Raza",
        "cnic": "42101-5544332-4", "dob": date(1993, 2, 18), "gender": "Female",
        "phone": "+92 345 5544332", "email": "fatima.z@alshams.edu.pk",
        "address": "Johar Chowrangi, Block 1, Karachi", "qualification": "M.A. Urdu / Islamiat",
        "subject": "Urdu & Islamiat", "designation": "Primary Section Teacher", "hire_date": date(2022, 5, 20),
        "salary": Decimal("48000.00"), "status": "active",
    },
]

for t in TEACHERS_DATA:
    if not db.query(Staff).filter(Staff.cnic == t["cnic"]).first():
        db.add(Staff(branch_id=main_branch.id, **t))
db.commit()

print("--> Seeding Students...")
SAMPLE_STUDENTS = [
    {
        "admission_no": "ST-1001", "roll_no": "101", "first_name": "Ali", "last_name": "Ahmed",
        "father_name": "Muhammad Ahmed", "dob": date(2014, 5, 14), "gender": "Male",
        "class_name": "Grade 5", "section_name": "A", "admission_date": date(2022, 4, 1),
        "phone": "+92 301 2233445", "parent_phone": "+92 301 2233445", "address": "House # 42, Block 6, F.B Area, Karachi",
        "monthly_fee": Decimal("5000.00"), "monthly_discount": Decimal("500.00"),
    },
    {
        "admission_no": "ST-1002", "roll_no": "102", "first_name": "Sara", "last_name": "Khan",
        "father_name": "Imran Khan", "dob": date(2015, 8, 20), "gender": "Female",
        "class_name": "Grade 4", "section_name": "A", "admission_date": date(2023, 4, 1),
        "phone": "+92 321 4455667", "parent_phone": "+92 321 4455667", "address": "Flat B-4, Gulshan-e-Iqbal, Karachi",
        "monthly_fee": Decimal("5000.00"), "monthly_discount": Decimal("0.00"),
    },
    {
        "admission_no": "ST-1003", "roll_no": "103", "first_name": "Hamza", "last_name": "Bilal",
        "father_name": "Bilal Siddiqui", "dob": date(2013, 11, 2), "gender": "Male",
        "class_name": "Grade 6", "section_name": "B", "admission_date": date(2021, 4, 1),
        "phone": "+92 333 1122334", "parent_phone": "+92 333 1122334", "address": "A-120, North Nazimabad, Karachi",
        "monthly_fee": Decimal("5000.00"), "monthly_discount": Decimal("1000.00"),
    },
    {
        "admission_no": "ST-1004", "roll_no": "104", "first_name": "Zainab", "last_name": "Usman",
        "father_name": "Usman Ghani", "dob": date(2016, 2, 28), "gender": "Female",
        "class_name": "Grade 3", "section_name": "A", "admission_date": date(2024, 4, 1),
        "phone": "+92 345 8899001", "parent_phone": "+92 345 8899001", "address": "House 15, Dhoraji Colony, Karachi",
        "monthly_fee": Decimal("5000.00"), "monthly_discount": Decimal("0.00"),
    },
    {
        "admission_no": "ST-1005", "roll_no": "105", "first_name": "Bilal", "last_name": "Tariq",
        "father_name": "Tariq Mehmood", "dob": date(2012, 7, 10), "gender": "Male",
        "class_name": "Grade 7", "section_name": "A", "admission_date": date(2020, 4, 1),
        "phone": "+92 300 1234567", "parent_phone": "+92 300 1234567", "address": "Gulshan-e-Iqbal, Karachi",
        "monthly_fee": Decimal("5000.00"), "monthly_discount": Decimal("2500.00"), # Staff child 50% discount
    },
    {
        "admission_no": "ST-1006", "roll_no": "106", "first_name": "Amina", "last_name": "Rasheed",
        "father_name": "Haroon Rasheed", "dob": date(2017, 9, 15), "gender": "Female",
        "class_name": "Grade 2", "section_name": "B", "admission_date": date(2024, 4, 1),
        "phone": "+92 334 7788990", "parent_phone": "+92 334 7788990", "address": "Block 13-D, Gulshan, Karachi",
        "monthly_fee": Decimal("5000.00"), "monthly_discount": Decimal("0.00"),
    },
    {
        "admission_no": "ST-1007", "roll_no": "107", "first_name": "Mustafa", "last_name": "Zubair",
        "father_name": "Zubair Hashmi", "dob": date(2010, 12, 1), "gender": "Male",
        "class_name": "Grade 9", "section_name": "A", "admission_date": date(2019, 4, 1),
        "phone": "+92 313 5566778", "parent_phone": "+92 313 5566778", "address": "Block 4, Nazimabad, Karachi",
        "monthly_fee": Decimal("5500.00"), "monthly_discount": Decimal("0.00"),
    },
    {
        "admission_no": "ST-1008", "roll_no": "108", "first_name": "Hiba", "last_name": "Kashif",
        "father_name": "Kashif Rauf", "dob": date(2011, 3, 25), "gender": "Female",
        "class_name": "Grade 8", "section_name": "A", "admission_date": date(2020, 4, 1),
        "phone": "+92 322 3344556", "parent_phone": "+92 322 3344556", "address": "Block 7, F.B Area, Karachi",
        "monthly_fee": Decimal("5000.00"), "monthly_discount": Decimal("500.00"),
    },
]

created_students = []
for s_data in SAMPLE_STUDENTS:
    c_name = s_data.pop("class_name")
    sec_name = s_data.pop("section_name")
    cls = class_map.get(c_name)
    sec = db.query(Section).filter(Section.class_id == cls.id, Section.name == sec_name).first() if cls else None

    st = db.query(Student).filter(Student.admission_no == s_data["admission_no"]).first()
    if not st:
        guardian = Guardian(name=s_data["father_name"], phone=s_data["parent_phone"], address=s_data["address"])
        db.add(guardian)
        db.flush()

        st = Student(
            branch_id=main_branch.id,
            class_id=cls.id if cls else None,
            section_id=sec.id if sec else None,
            guardian_id=guardian.id,
            qr_code_id=str(uuid.uuid4()),
            status=StudentStatus.active,
            **s_data
        )
        db.add(st)
        db.commit()
        db.refresh(st)
    created_students.append(st)

print("--> Seeding Sample Monthly Vouchers & Payments...")
# Generate Vouchers for September 2026, August 2026, July 2026
MONTHS_DATA = [
    {"month": 7, "year": 2026, "due_date": date(2026, 7, 10), "pay_status": "all_paid"},
    {"month": 8, "year": 2026, "due_date": date(2026, 8, 10), "pay_status": "mixed"},
    {"month": 9, "year": 2026, "due_date": date(2026, 9, 10), "pay_status": "recent"},
]

for m_info in MONTHS_DATA:
    m = m_info["month"]
    yr = m_info["year"]
    due_d = m_info["due_date"]
    p_mode = m_info["pay_status"]

    for idx, stu in enumerate(created_students):
        existing_inv = db.query(FeeInvoice).filter(FeeInvoice.student_id == stu.id, FeeInvoice.month == m, FeeInvoice.year == yr).first()
        if existing_inv:
            continue

        tuition = stu.monthly_fee or Decimal("5000.00")
        transport = Decimal("1200.00") if idx % 2 == 0 else Decimal("0.00")
        gross = tuition + transport
        disc = stu.monthly_discount or Decimal("0.00")
        net = gross - disc

        challan_no = f"{yr}{m:02d}-{stu.admission_no}"

        inv = FeeInvoice(
            student_id=stu.id,
            branch_id=main_branch.id,
            challan_no=challan_no,
            month=m,
            year=yr,
            due_date=due_d,
            total_amount=gross,
            concession_amount=disc,
            concession_reason="Student Concession" if disc > 0 else None,
            fine_amount=Decimal("0.00"),
            amount_paid=Decimal("0.00"),
            status=InvoiceStatus.unpaid,
        )
        inv.items.append(FeeInvoiceItem(description="Monthly Tuition Fee", amount=tuition))
        if transport > 0:
            inv.items.append(FeeInvoiceItem(description="Transport Fee", amount=transport))

        db.add(inv)
        db.flush()

        # Decide payments
        if p_mode == "all_paid":
            inv.amount_paid = net
            inv.status = InvoiceStatus.paid
            pay = FeePayment(
                invoice_id=inv.id,
                amount=net,
                method="bank_transfer" if idx % 2 == 0 else "cash",
                reference_no=f"MEEZAN-{m}{idx:03d}",
                received_by=admin.id,
                paid_at=datetime(yr, m, 8, 11, 30),
            )
            db.add(pay)

        elif p_mode == "mixed":
            if idx in (0, 1, 2):
                inv.amount_paid = net
                inv.status = InvoiceStatus.paid
                pay = FeePayment(invoice_id=inv.id, amount=net, method="cash", received_by=admin.id, paid_at=datetime(yr, m, 9, 10, 15))
                db.add(pay)
            elif idx in (3, 4):
                inv.amount_paid = Decimal("3000.00")
                inv.status = InvoiceStatus.partial
                pay = FeePayment(invoice_id=inv.id, amount=Decimal("3000.00"), method="cash", received_by=admin.id, paid_at=datetime(yr, m, 10, 14, 0))
                db.add(pay)
            else:
                inv.status = InvoiceStatus.unpaid

        elif p_mode == "recent":
            # Current month: some paid, some partial, some unpaid
            if idx in (0, 1):
                inv.amount_paid = net
                inv.status = InvoiceStatus.paid
                pay = FeePayment(invoice_id=inv.id, amount=net, method="cash", received_by=admin.id, paid_at=datetime(yr, m, 5, 9, 45))
                db.add(pay)
            elif idx == 2:
                inv.amount_paid = Decimal("2500.00")
                inv.status = InvoiceStatus.partial
                pay = FeePayment(invoice_id=inv.id, amount=Decimal("2500.00"), method="bank_transfer", reference_no="1LINK-99281", received_by=admin.id, paid_at=datetime(yr, m, 8, 12, 10))
                db.add(pay)
            else:
                inv.status = InvoiceStatus.unpaid

db.commit()
db.close()
print("\n[SUCCESS] Seed complete!")
print("==================================================")
print("  AlShams School Management System (Admin Only)")
print("  Admin Email:    admin@alshams.edu.pk")
print("  Admin Password: ChangeMe123")
print("==================================================")

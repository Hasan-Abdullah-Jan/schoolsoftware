"""
Seed script to generate a pristine, clean database WITHOUT DATA
(No students, no staff, no fee invoices, no payments, no expenses).
Includes baseline configuration: roles, branches, admin account, school profile,
standard classes/sections, fee heads, and expense categories.
"""
import sys
import os
from decimal import Decimal
from datetime import date

# Ensure app can be imported
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from app.core.database import SessionLocal, Base, engine, upgrade_schema
from app.core.security import hash_password
import app.models
from app.models.user import Role, User
from app.models.branch import Branch
from app.models.academics import SchoolClass, Section
from app.models.fee import FeeStructure
from app.models.settings import SchoolProfile
from app.models.accounts import ExpenseCategory

def seed_clean():
    print("Creating tables...")
    Base.metadata.create_all(bind=engine)
    upgrade_schema()
    
    db = SessionLocal()
    try:
        # 1. Roles
        print("Seeding baseline roles...")
        role_names = ["super_admin", "branch_admin", "teacher", "parent", "student"]
        for r_name in role_names:
            if not db.query(Role).filter(Role.name == r_name).first():
                db.add(Role(name=r_name))
        db.commit()

        # 2. Branches
        print("Seeding branches...")
        branches = [
            {"name": "Roza Campus (Main)", "code": "ROZA"},
            {"name": "Fast Track Campus", "code": "FASTTRACK"},
        ]
        for b in branches:
            if not db.query(Branch).filter(Branch.code == b["code"]).first():
                db.add(Branch(**b))
        db.commit()

        main_branch = db.query(Branch).filter(Branch.code == "ROZA").first()
        super_admin_role = db.query(Role).filter(Role.name == "super_admin").first()

        # 3. Super Admin
        print("Seeding super admin user...")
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

        # 4. School Profile
        print("Seeding school profile...")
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

        # 5. Standard Classes and Sections
        print("Seeding standard classes & sections...")
        class_names = [
            "Play Group", "Nursery", "KG",
            "Grade 1", "Grade 2", "Grade 3", "Grade 4", "Grade 5",
            "Grade 6", "Grade 7", "Grade 8", "Grade 9", "Grade 10",
        ]
        for c_name in class_names:
            cls = db.query(SchoolClass).filter(SchoolClass.name == c_name, SchoolClass.branch_id == main_branch.id).first()
            if not cls:
                cls = SchoolClass(name=c_name, branch_id=main_branch.id)
                db.add(cls)
                db.commit()
                db.refresh(cls)
                sec_a = Section(name="A", class_id=cls.id)
                sec_b = Section(name="B", class_id=cls.id)
                db.add_all([sec_a, sec_b])
                db.commit()

        # 6. Fee structures
        print("Seeding fee structures...")
        fee_heads = [
            {"name": "Monthly Tuition Fee", "amount": Decimal("5000.00")},
            {"name": "Transport Fee", "amount": Decimal("1200.00")},
            {"name": "Examination Fee", "amount": Decimal("1500.00")},
            {"name": "Admission Fee", "amount": Decimal("10000.00")},
        ]
        for f in fee_heads:
            if not db.query(FeeStructure).filter(FeeStructure.name == f["name"], FeeStructure.branch_id == main_branch.id).first():
                db.add(FeeStructure(branch_id=main_branch.id, name=f["name"], amount=f["amount"]))
        db.commit()

        # 7. Expense Categories
        print("Seeding standard expense categories...")
        categories = [
            "Utilities (Electricity, Water, Gas)",
            "Building Rent",
            "Stationery & Printing",
            "Food & Refreshments",
            "Equipment & Furniture",
            "Staff Salaries & Advances",
            "Transport & Conveyance",
            "Construction & Maintenance",
            "Uniform & Clothing",
            "Other Operational Expenses",
        ]
        for cat_name in categories:
            if not db.query(ExpenseCategory).filter(ExpenseCategory.name == cat_name).first():
                db.add(ExpenseCategory(name=cat_name))
        db.commit()

        print("Clean database setup complete! 0 students, 0 staff, 0 transactions.")
    finally:
        db.close()

if __name__ == "__main__":
    seed_clean()

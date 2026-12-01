from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker, declarative_base

from app.core.config import settings

connect_args = {"check_same_thread": False} if settings.DATABASE_URL.startswith("sqlite") else {}

engine = create_engine(settings.DATABASE_URL, connect_args=connect_args)

if settings.DATABASE_URL.startswith("sqlite"):
    from sqlalchemy import event

    @event.listens_for(engine, "connect")
    def _sqlite_pragmas(dbapi_conn, _record):
        # WAL lets readers and a writer work at the same time (multi-PC use over
        # Wi-Fi no longer freezes while someone saves); busy_timeout waits for a
        # lock instead of failing with "database is locked".
        cur = dbapi_conn.cursor()
        cur.execute("PRAGMA journal_mode=WAL")
        cur.execute("PRAGMA synchronous=NORMAL")
        cur.execute("PRAGMA busy_timeout=5000")
        cur.execute("PRAGMA cache_size=-20000")
        cur.close()

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

Base = declarative_base()


def get_db():
    """FastAPI dependency: yields a DB session per-request, closes it after."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def upgrade_schema():
    """Safely adds any missing columns to existing SQLite tables without data loss."""
    from sqlalchemy import text
    if not settings.DATABASE_URL.startswith("sqlite"):
        return
    with engine.connect() as conn:
        try:
            res = conn.execute(text("PRAGMA table_info(students)")).fetchall()
            existing_cols = {row[1] for row in res}
            columns_to_add = [
                ("mother_name", "VARCHAR(100)"),
                ("b_form_no", "VARCHAR(50)"),
                ("father_cnic", "VARCHAR(25)"),
                ("whatsapp_no", "VARCHAR(30)"),
                ("email", "VARCHAR(100)"),
                ("previous_class", "VARCHAR(50)"),
                ("previous_academic_record", "VARCHAR(255)"),
                ("academic_session", "VARCHAR(30) DEFAULT '2025-2026'"),
            ]
            for col_name, col_def in columns_to_add:
                if col_name not in existing_cols:
                    conn.execute(text(f"ALTER TABLE students ADD COLUMN {col_name} {col_def}"))
            conn.commit()
        except Exception:
            pass

        # exams.exam_type: the Create Exam form always sent it, but there was no column, so it was
        # dropped and the exam list crashed reading it ("Cannot read properties of undefined").
        try:
            exam_cols = {row[1] for row in conn.execute(text("PRAGMA table_info(exams)")).fetchall()}
            if exam_cols and "exam_type" not in exam_cols:
                conn.execute(text("ALTER TABLE exams ADD COLUMN exam_type VARCHAR(30) DEFAULT 'other'"))
                conn.execute(text("UPDATE exams SET exam_type = 'other' WHERE exam_type IS NULL"))
            conn.commit()
        except Exception:
            pass

        # Indexes on the columns every list/report filters or joins by.
        # create_all() never adds indexes to tables that already exist, so they
        # are created here (IF NOT EXISTS = safe to run on every start).
        indexes = [
            ("ix_fee_invoices_student_id", "fee_invoices", "student_id"),
            ("ix_fee_invoices_branch_period", "fee_invoices", "branch_id, year, month"),
            ("ix_fee_invoices_status", "fee_invoices", "status"),
            ("ix_fee_invoice_items_invoice_id", "fee_invoice_items", "invoice_id"),
            ("ix_fee_payments_invoice_id", "fee_payments", "invoice_id"),
            ("ix_students_branch_class", "students", "branch_id, class_id"),
            ("ix_students_status", "students", "status"),
            ("ix_attendance_students_student_date", "attendance_students", "student_id, date"),
            ("ix_attendance_students_date", "attendance_students", "date"),
            ("ix_attendance_staff_staff_date", "attendance_staff", "staff_id, date"),
            ("ix_exam_marks_exam_student", "exam_marks", "exam_id, student_id"),
        ]
        for name, table, cols in indexes:
            try:
                conn.execute(text(f"CREATE INDEX IF NOT EXISTS {name} ON {table} ({cols})"))
            except Exception:
                pass
        conn.commit()


def ensure_default_data():
    """Ensure baseline roles, default branch, school profile, and super admin exist."""
    from app.core.security import hash_password
    from app.models.user import Role, User
    from app.models.branch import Branch
    from app.models.settings import SchoolProfile

    db = SessionLocal()
    try:
        # 1. Baseline roles
        role_names = ["super_admin", "branch_admin", "teacher", "parent", "student"]
        for r_name in role_names:
            if not db.query(Role).filter(Role.name == r_name).first():
                db.add(Role(name=r_name))
        db.commit()

        # 2. Default branch
        main_branch = db.query(Branch).first()
        if not main_branch:
            main_branch = Branch(name="Roza Campus (Main)", code="ROZA")
            db.add(main_branch)
            db.commit()
            db.refresh(main_branch)

        # 3. Default School Profile
        if not db.query(SchoolProfile).first():
            school = SchoolProfile(
                school_name="AlShams School System",
                tagline="Excellence in Modern & Islamic Education",
                logo_url="/icon.png",
                contact_phone="+92 21 34567890",
                contact_email="info@alshams.edu.pk",
                address="Banglow # C-272, Block-6, F.B Area, Karachi, Pakistan",
                currency_symbol="Rs.",
                current_session="2025-2026",
            )
            db.add(school)
            db.commit()

        # 4. Super Admin user
        super_admin_role = db.query(Role).filter(Role.name == "super_admin").first()
        admin_user = db.query(User).filter(User.role_id == super_admin_role.id).first()
        if not admin_user:
            admin_user = User(
                email="admin@alshams.edu.pk",
                hashed_password=hash_password("ChangeMe123"),
                role_id=super_admin_role.id,
                branch_id=main_branch.id,
                is_active=True,
            )
            db.add(admin_user)
            db.commit()
    except Exception:
        db.rollback()
    finally:
        db.close()



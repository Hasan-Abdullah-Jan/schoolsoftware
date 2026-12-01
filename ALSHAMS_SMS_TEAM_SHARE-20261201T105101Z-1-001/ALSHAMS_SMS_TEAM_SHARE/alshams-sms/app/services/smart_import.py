"""
Smart bulk-import engine: reads an Excel/CSV file, figures out on its own whether
it's a students/staff/expenses/library-books/vehicles sheet by scoring the header
row against each data type's tell-tale column names, then runs the matching import.

Column names never need to match exactly -- e.g. "Adm No", "Admission#", and
"Student ID" all resolve to the same admission_no field. See DATA_TYPE_SIGNATURES
for the keyword lists used both to detect the type and to locate each field.
"""
import csv
import io
import uuid
from datetime import date, datetime
from decimal import Decimal

import openpyxl
from sqlalchemy.orm import Session

from app.models.academics import SchoolClass, Section
from app.models.accounts import Expense, ExpenseCategory
from app.models.guardian import Guardian
from app.models.library import Book
from app.models.staff import Staff
from app.models.student import Student, StudentStatus
from app.models.transport import Vehicle
from app.models.user import Role, User
from app.core.security import hash_password


# ---------------------------------------------------------------------------
# Header normalization + generic file reading
# ---------------------------------------------------------------------------

def normalize_header(h) -> str:
    if not h:
        return ""
    return str(h).strip().lower().replace(" ", "_").replace(".", "").replace("#", "").replace("/", "_")


def read_rows(content: bytes, filename: str) -> list[list]:
    """Returns raw rows (row 0 = header) from an .xlsx/.xlsm/.xltx or CSV file."""
    filename = (filename or "").lower()
    rows: list[list] = []

    if filename.endswith(".xlsx") or filename.endswith(".xlsm") or filename.endswith(".xltx"):
        try:
            wb = openpyxl.load_workbook(io.BytesIO(content), data_only=True)
            ws = wb.active
            for row in ws.iter_rows(values_only=True):
                if any(row):
                    rows.append(list(row))
        except Exception as e:
            raise ValueError(f"Failed to read Excel file: {e}")
    else:
        try:
            text = content.decode("utf-8-sig", errors="ignore")
            reader = csv.reader(io.StringIO(text))
            for row in reader:
                if any(row):
                    rows.append(row)
        except Exception as e:
            raise ValueError(f"Failed to read file as CSV: {e}")

    return rows


def _get_val(row: list, field_map: dict, key: str) -> str:
    idx = field_map.get(key)
    if idx is None or idx >= len(row):
        return ""
    val = row[idx]
    return str(val).strip() if val is not None else ""


def _parse_decimal(raw: str, default: str = "0.00") -> Decimal:
    try:
        return Decimal(str(raw).replace(",", "")) if raw else Decimal(default)
    except Exception:
        return Decimal(default)


def _parse_date(raw_val, raw_str: str):
    if raw_val is None or raw_str == "":
        return None
    if isinstance(raw_val, datetime):
        return raw_val.date()
    if isinstance(raw_val, date):
        return raw_val
    try:
        return datetime.strptime(raw_str[:10], "%Y-%m-%d").date()
    except Exception:
        return None


# ---------------------------------------------------------------------------
# Detection signatures
# ---------------------------------------------------------------------------
# "strong" keywords are near-unique to that data type; the detector scores each
# type by how many of its strong keywords appear (as a substring) in the header
# row, and picks whichever type scores highest above a minimum bar.

DATA_TYPE_SIGNATURES: dict[str, list[str]] = {
    "students": ["admission_no", "admission", "adm_no", "adm", "roll_no", "student_name", "student_id", "guardian_name", "father_name"],
    "staff": ["designation", "qualification", "cnic", "hire_date", "employee_id", "staff_id", "joining_date", "teacher_name"],
    "expenses": ["amount", "expense", "payment_method", "receipt_no", "paid_to", "voucher_no", "expense_category"],
    "library_books": ["isbn", "author", "shelf_location", "shelf", "total_copies", "book_title", "publisher"],
    "vehicles": ["vehicle_number", "vehicle_no", "driver_name", "driver_phone", "capacity", "bus_number", "van_number"],
}

FRIENDLY_TYPE_NAMES = {
    "students": "Students",
    "staff": "Staff / Teachers",
    "expenses": "Expenses",
    "library_books": "Library Books",
    "vehicles": "Transport Vehicles",
}


def detect_data_type(raw_headers: list) -> tuple[str | None, dict[str, int]]:
    """
    Scores the header row against each known data type's signature keywords.
    Returns (best_type_or_None, {type: score}). best_type is None if nothing
    scored above 0, or if the top two types are tied (ambiguous).
    """
    headers = [normalize_header(h) for h in raw_headers]
    scores: dict[str, int] = {}
    for data_type, keywords in DATA_TYPE_SIGNATURES.items():
        score = 0
        for h in headers:
            if not h:
                continue
            if any(kw in h for kw in keywords):
                score += 1
        scores[data_type] = score

    ranked = sorted(scores.items(), key=lambda kv: kv[1], reverse=True)
    if not ranked or ranked[0][1] == 0:
        return None, scores
    if len(ranked) > 1 and ranked[0][1] == ranked[1][1]:
        return None, scores  # ambiguous, tied top score
    return ranked[0][0], scores


# ---------------------------------------------------------------------------
# Per-type importers. Each takes the raw rows (row 0 = header) plus a target
# branch, and returns a result dict with imported/updated counts and any
# per-row errors (capped at 10 to keep the response small).
# ---------------------------------------------------------------------------

def import_students(db: Session, rows: list[list], branch_id: int) -> dict:
    headers = [normalize_header(c) for c in rows[0]]
    field_map: dict[str, int] = {}
    for idx, h in enumerate(headers):
        if any(k in h for k in ["adm_no", "admission_no", "adm", "reg_no", "registration", "student_id"]):
            field_map["admission_no"] = idx
        elif any(k in h for k in ["roll_no", "roll", "r_no", "serial_no", "sr_no"]):
            field_map["roll_no"] = idx
        elif any(k in h for k in ["first_name", "fname"]):
            field_map["first_name"] = idx
        elif any(k in h for k in ["last_name", "lname", "surname"]):
            field_map["last_name"] = idx
        elif any(k in h for k in ["student_name", "candidate_name", "full_name"]):
            field_map["name"] = idx
        elif h == "name" or ("name" in h and not any(k in h for k in ["father", "parent", "guardian", "school", "first", "last", "sur", "driver", "vehicle", "author", "shelf"])):
            if "name" not in field_map:
                field_map["name"] = idx
        elif any(k in h for k in ["father_name", "father", "guardian_name", "guardian", "parent_name"]):
            field_map["father_name"] = idx
        elif any(k in h for k in ["class", "grade", "standard"]):
            field_map["class"] = idx
        elif any(k in h for k in ["section", "sec"]):
            field_map["section"] = idx
        elif any(k in h for k in ["phone", "mobile", "contact", "parent_phone", "cell", "whatsapp"]):
            if "phone" not in field_map:
                field_map["phone"] = idx
        elif any(k in h for k in ["address", "residence", "city", "location"]):
            field_map["address"] = idx
        elif any(k in h for k in ["monthly_fee", "tuition_fee", "fee", "fees", "package", "agreed_fee"]):
            field_map["monthly_fee"] = idx
        elif any(k in h for k in ["discount", "concession", "scholarship", "waiver"]):
            field_map["discount"] = idx
        elif any(k in h for k in ["gender", "sex"]):
            field_map["gender"] = idx
        elif any(k in h for k in ["dob", "date_of_birth", "birth_date", "birthdate"]):
            field_map["dob"] = idx

    if "name" not in field_map and "first_name" not in field_map:
        raise ValueError("Could not detect a student name column. Please ensure one column is labeled 'Name', 'Student Name', or 'First Name'.")

    classes_cache = {c.name.strip().lower(): c for c in db.query(SchoolClass).filter(SchoolClass.branch_id == branch_id).all()}
    sections_cache: dict[str, Section] = {}

    success_count = 0
    updated_count = 0
    classes_created: list[str] = []
    sections_created: list[str] = []
    errors: list[str] = []

    # Admission numbers made here must not repeat, also within this same file (the session does not
    # autoflush, so a DB check alone missed students added earlier in the loop -> UNIQUE error -> the
    # whole import failed with a server error). Same format as the New Admission form.
    cur_year = date.today().year
    used_adm: set[str] = set()
    adm_counter = [db.query(Student).filter(Student.admission_no.like(f"ADM-{cur_year}-%")).count()]

    def next_admission_no() -> str:
        while True:
            adm_counter[0] += 1
            cand = f"ADM-{cur_year}-{adm_counter[0]:04d}"
            if cand not in used_adm and not db.query(Student.id).filter(Student.admission_no == cand).first():
                return cand

    def norm_gender(g: str) -> str:
        g = (g or "").strip().lower()
        if g in ("f", "female", "girl", "g", "larki"):
            return "Female"
        return "Male"

    for row_idx, row in enumerate(rows[1:], start=2):
        savepoint = db.begin_nested()  # one bad row is reported and skipped; the others still import
        adm_val = ""
        try:
            if "first_name" in field_map:
                first_name = _get_val(row, field_map, "first_name")
                last_name = _get_val(row, field_map, "last_name")
                if not first_name:
                    continue
            else:
                name_val = _get_val(row, field_map, "name")
                if not name_val:
                    continue
                parts = name_val.split(" ", 1)
                first_name = parts[0]
                last_name = parts[1] if len(parts) > 1 else ""

            adm_val = (_get_val(row, field_map, "admission_no") or "").strip()
            if not adm_val:
                adm_val = next_admission_no()
            elif adm_val in used_adm:
                raise ValueError(f"admission no. {adm_val} appears twice in the file")

            father_name = _get_val(row, field_map, "father_name")
            phone = _get_val(row, field_map, "phone")
            address = _get_val(row, field_map, "address")
            roll_no = _get_val(row, field_map, "roll_no") or None
            gender = norm_gender(_get_val(row, field_map, "gender"))
            class_name = _get_val(row, field_map, "class") or "General"
            section_name = _get_val(row, field_map, "section") or "A"

            raw_fee = _get_val(row, field_map, "monthly_fee")
            raw_disc = _get_val(row, field_map, "discount")
            # Blank fee in the sheet = 0 = "use the class's normal tuition fee" when vouchers are made.
            monthly_fee = _parse_decimal(raw_fee, "0.00")
            discount = _parse_decimal(raw_disc, "0.00")

            raw_dob = _get_val(row, field_map, "dob")
            dob_idx = field_map.get("dob")
            dob_val = _parse_date(row[dob_idx] if dob_idx is not None and dob_idx < len(row) else None, raw_dob)

            cls_key = class_name.lower().strip()
            if cls_key not in classes_cache:
                new_cls = SchoolClass(name=class_name.strip(), branch_id=branch_id)
                db.add(new_cls)
                db.flush()
                classes_cache[cls_key] = new_cls
                classes_created.append(new_cls.name)
            target_class = classes_cache[cls_key]

            sec_key = f"{target_class.id}_{section_name.lower().strip()}"
            if sec_key not in sections_cache:
                sec = db.query(Section).filter(Section.class_id == target_class.id, Section.name == section_name.strip()).first()
                if not sec:
                    sec = Section(class_id=target_class.id, name=section_name.strip())
                    db.add(sec)
                    db.flush()
                    sections_created.append(f"{target_class.name} - {sec.name}")
                sections_cache[sec_key] = sec
            target_section = sections_cache[sec_key]

            existing = db.query(Student).filter(Student.admission_no == adm_val).first()
            if not existing and not _get_val(row, field_map, "admission_no"):
                # Re-importing the same list (no admission numbers in it) must not create every child twice.
                q = db.query(Student).filter(
                    Student.branch_id == branch_id,
                    Student.first_name == first_name,
                    Student.class_id == target_class.id,
                )
                if last_name:
                    q = q.filter(Student.last_name == last_name)
                if father_name:
                    q = q.filter(Student.father_name == father_name)
                existing = q.first()
                if existing:
                    adm_counter[0] -= 1  # the number made above was not used
                    adm_val = existing.admission_no
            if existing:
                existing.first_name = first_name
                if last_name:
                    existing.last_name = last_name
                if father_name:
                    existing.father_name = father_name
                if phone:
                    existing.phone = phone
                    existing.parent_phone = phone
                if address:
                    existing.address = address
                if roll_no:
                    existing.roll_no = roll_no
                existing.class_id = target_class.id
                existing.section_id = target_section.id
                if raw_fee:
                    existing.monthly_fee = monthly_fee
                if raw_disc:
                    existing.monthly_discount = discount
                if dob_val:
                    existing.dob = dob_val
                if existing.guardian:
                    if father_name:
                        existing.guardian.name = father_name
                    if phone:
                        existing.guardian.phone = phone
                    if address:
                        existing.guardian.address = address
                db.flush()
                savepoint.commit()
                used_adm.add(adm_val)
                updated_count += 1
                continue

            guardian = None
            if father_name or phone or address:
                guardian = Guardian(name=father_name or "Parent", phone=phone, address=address)
                db.add(guardian)
                db.flush()

            student = Student(
                branch_id=branch_id,
                admission_no=adm_val,
                roll_no=roll_no,
                first_name=first_name,
                last_name=last_name,
                father_name=father_name,
                dob=dob_val,
                gender=gender,
                class_id=target_class.id,
                section_id=target_section.id,
                guardian_id=guardian.id if guardian else None,
                admission_date=date.today(),
                phone=phone,
                parent_phone=phone,
                address=address,
                monthly_fee=monthly_fee,
                monthly_discount=discount,
                status=StudentStatus.active,
                qr_code_id=str(uuid.uuid4()),
            )
            db.add(student)
            db.flush()
            savepoint.commit()
            used_adm.add(adm_val)
            success_count += 1

        except Exception as e:
            savepoint.rollback()
            # Classes/sections created in the failed row were rolled back too: forget them.
            classes_cache = {c.name.strip().lower(): c for c in db.query(SchoolClass).filter(SchoolClass.branch_id == branch_id).all()}
            sections_cache = {}
            msg = str(e).splitlines()[0] if str(e) else type(e).__name__
            if "UNIQUE" in msg and "admission_no" in msg:
                msg = f"admission no. {adm_val} already belongs to another student"
            errors.append(f"Row {row_idx}: {msg}")

    db.commit()
    return {
        "imported_count": success_count,
        "updated_count": updated_count,
        "classes_created": classes_created,
        "sections_created": sections_created,
        "errors": errors[:10],
        "detected_columns": list(field_map.keys()),
    }


def import_staff(db: Session, rows: list[list], branch_id: int) -> dict:
    headers = [normalize_header(c) for c in rows[0]]
    field_map: dict[str, int] = {}
    for idx, h in enumerate(headers):
        if any(k in h for k in ["first_name", "fname"]):
            field_map["first_name"] = idx
        elif any(k in h for k in ["last_name", "lname", "surname"]):
            field_map["last_name"] = idx
        elif any(k in h for k in ["staff_name", "teacher_name", "employee_name", "full_name"]):
            field_map["name"] = idx
        elif h == "name" or ("name" in h and not any(k in h for k in ["father", "school", "first", "last", "sur", "driver", "vehicle", "guardian", "parent", "author", "shelf"])):
            if "name" not in field_map:
                field_map["name"] = idx
        elif any(k in h for k in ["father_name", "father"]):
            field_map["father_name"] = idx
        elif any(k in h for k in ["cnic", "nic", "national_id"]):
            field_map["cnic"] = idx
        elif any(k in h for k in ["dob", "date_of_birth", "birth_date", "birthdate"]):
            field_map["dob"] = idx
        elif any(k in h for k in ["gender", "sex"]):
            field_map["gender"] = idx
        elif any(k in h for k in ["phone", "mobile", "contact", "cell"]):
            field_map["phone"] = idx
        elif any(k in h for k in ["email", "mail"]):
            field_map["email"] = idx
        elif any(k in h for k in ["address", "residence", "city"]):
            field_map["address"] = idx
        elif any(k in h for k in ["qualification", "degree", "education"]):
            field_map["qualification"] = idx
        elif any(k in h for k in ["subject"]):
            field_map["subject"] = idx
        elif any(k in h for k in ["designation", "position", "role", "post"]):
            field_map["designation"] = idx
        elif any(k in h for k in ["hire_date", "joining_date", "join_date", "doj"]):
            field_map["hire_date"] = idx
        elif any(k in h for k in ["salary", "pay", "compensation"]):
            field_map["salary"] = idx

    if "name" not in field_map and "first_name" not in field_map:
        raise ValueError("Could not detect a staff name column. Please ensure one column is labeled 'Name', 'Staff Name', or 'First Name'.")

    teacher_role = db.query(Role).filter(Role.name == "teacher").first()

    created_count = 0
    updated_count = 0
    logins_created = 0
    errors: list[str] = []

    for row_idx, row in enumerate(rows[1:], start=2):
        try:
            if "first_name" in field_map:
                first_name = _get_val(row, field_map, "first_name")
                last_name = _get_val(row, field_map, "last_name")
                if not first_name:
                    continue
            else:
                name_val = _get_val(row, field_map, "name")
                if not name_val:
                    continue
                parts = name_val.split(" ", 1)
                first_name = parts[0]
                last_name = parts[1] if len(parts) > 1 else ""

            cnic = _get_val(row, field_map, "cnic") or None
            email = _get_val(row, field_map, "email") or None
            phone = _get_val(row, field_map, "phone") or None

            raw_dob = _get_val(row, field_map, "dob")
            dob_idx = field_map.get("dob")
            dob_val = _parse_date(row[dob_idx] if dob_idx is not None and dob_idx < len(row) else None, raw_dob)

            raw_hire = _get_val(row, field_map, "hire_date")
            hire_idx = field_map.get("hire_date")
            hire_val = _parse_date(row[hire_idx] if hire_idx is not None and hire_idx < len(row) else None, raw_hire)

            salary = _parse_decimal(_get_val(row, field_map, "salary"), "0.00")

            # Dedup by CNIC, then by email -- staff has no natural admission-no-style key.
            existing = None
            if cnic:
                existing = db.query(Staff).filter(Staff.cnic == cnic, Staff.branch_id == branch_id).first()
            if not existing and email:
                existing = db.query(Staff).filter(Staff.email == email, Staff.branch_id == branch_id).first()
            if not existing and phone:
                existing = db.query(Staff).filter(Staff.first_name == first_name, Staff.phone == phone, Staff.branch_id == branch_id).first()

            if existing:
                existing.first_name = first_name
                if last_name:
                    existing.last_name = last_name
                father_name = _get_val(row, field_map, "father_name")
                if father_name:
                    existing.father_name = father_name
                if dob_val:
                    existing.dob = dob_val
                gender = _get_val(row, field_map, "gender")
                if gender:
                    existing.gender = gender
                if phone:
                    existing.phone = phone
                if email:
                    existing.email = email
                address = _get_val(row, field_map, "address")
                if address:
                    existing.address = address
                qualification = _get_val(row, field_map, "qualification")
                if qualification:
                    existing.qualification = qualification
                subject = _get_val(row, field_map, "subject")
                if subject:
                    existing.subject = subject
                designation = _get_val(row, field_map, "designation")
                if designation:
                    existing.designation = designation
                if hire_val:
                    existing.hire_date = hire_val
                if _get_val(row, field_map, "salary"):
                    existing.salary = salary
                updated_count += 1
                continue

            user_id = None
            if email:
                existing_user = db.query(User).filter(User.email == email).first()
                if existing_user:
                    user_id = existing_user.id
                else:
                    user = User(
                        email=email,
                        hashed_password=hash_password("Teacher123"),
                        role_id=teacher_role.id if teacher_role else 1,
                        branch_id=branch_id,
                        is_active=True,
                    )
                    db.add(user)
                    db.flush()
                    user_id = user.id
                    logins_created += 1

            staff = Staff(
                branch_id=branch_id,
                user_id=user_id,
                first_name=first_name,
                last_name=last_name or None,
                father_name=_get_val(row, field_map, "father_name") or None,
                cnic=cnic,
                dob=dob_val,
                gender=_get_val(row, field_map, "gender") or None,
                phone=phone,
                email=email,
                address=_get_val(row, field_map, "address") or None,
                qualification=_get_val(row, field_map, "qualification") or None,
                subject=_get_val(row, field_map, "subject") or None,
                designation=_get_val(row, field_map, "designation") or "Teacher",
                hire_date=hire_val,
                salary=salary,
                status="active",
            )
            db.add(staff)
            created_count += 1

        except Exception as e:
            errors.append(f"Row {row_idx}: {e}")

    db.commit()
    return {
        "imported_count": created_count,
        "updated_count": updated_count,
        "logins_created": logins_created,
        "errors": errors[:10],
        "detected_columns": list(field_map.keys()),
    }


def import_expenses(db: Session, rows: list[list], branch_id: int) -> dict:
    headers = [normalize_header(c) for c in rows[0]]
    field_map: dict[str, int] = {}
    for idx, h in enumerate(headers):
        if any(k in h for k in ["title", "description", "expense_head", "particulars"]):
            field_map["title"] = idx
        elif any(k in h for k in ["amount", "cost", "value"]):
            field_map["amount"] = idx
        elif any(k in h for k in ["date"]):
            field_map["date"] = idx
        elif any(k in h for k in ["category", "head", "type"]):
            field_map["category"] = idx
        elif any(k in h for k in ["payment_method", "mode", "method"]):
            field_map["payment_method"] = idx
        elif any(k in h for k in ["receipt_no", "receipt", "voucher_no", "voucher"]):
            field_map["receipt_no"] = idx
        elif any(k in h for k in ["paid_to", "vendor", "payee", "supplier"]):
            field_map["paid_to"] = idx
        elif any(k in h for k in ["notes", "remarks", "note"]):
            field_map["notes"] = idx

    if "amount" not in field_map:
        raise ValueError("Could not detect an amount column. Please ensure one column is labeled 'Amount'.")
    if "title" not in field_map:
        raise ValueError("Could not detect a title/description column for the expense.")

    categories_cache = {c.name.strip().lower(): c for c in db.query(ExpenseCategory).all()}

    created_count = 0
    categories_created: list[str] = []
    skipped_count = 0
    errors: list[str] = []

    for row_idx, row in enumerate(rows[1:], start=2):
        try:
            title = _get_val(row, field_map, "title")
            if not title:
                continue

            amount = _parse_decimal(_get_val(row, field_map, "amount"), "0.00")
            if amount <= 0:
                errors.append(f"Row {row_idx}: skipped, amount must be greater than zero")
                continue

            raw_date = _get_val(row, field_map, "date")
            date_idx = field_map.get("date")
            date_val = _parse_date(row[date_idx] if date_idx is not None and date_idx < len(row) else None, raw_date) or date.today()

            category_name = _get_val(row, field_map, "category") or "Uncategorized"
            cat_key = category_name.lower().strip()
            if cat_key not in categories_cache:
                new_cat = ExpenseCategory(name=category_name.strip())
                db.add(new_cat)
                db.flush()
                categories_cache[cat_key] = new_cat
                categories_created.append(new_cat.name)
            category = categories_cache[cat_key]

            # Re-importing the same sheet must not record the same expense twice.
            if db.query(Expense.id).filter(
                Expense.branch_id == branch_id, Expense.title == title, Expense.amount == amount, Expense.date == date_val
            ).first():
                skipped_count += 1
                continue

            expense = Expense(
                branch_id=branch_id,
                category_id=category.id,
                title=title,
                amount=amount,
                date=date_val,
                payment_method=_get_val(row, field_map, "payment_method") or "cash",
                receipt_no=_get_val(row, field_map, "receipt_no") or None,
                paid_to=_get_val(row, field_map, "paid_to") or None,
                notes=_get_val(row, field_map, "notes") or None,
            )
            db.add(expense)
            created_count += 1

        except Exception as e:
            errors.append(f"Row {row_idx}: {e}")

    db.commit()
    return {
        "imported_count": created_count,
        "skipped_count": skipped_count,
        "categories_created": categories_created,
        "errors": errors[:10],
        "detected_columns": list(field_map.keys()),
    }


def import_library_books(db: Session, rows: list[list], branch_id: int) -> dict:
    headers = [normalize_header(c) for c in rows[0]]
    field_map: dict[str, int] = {}
    for idx, h in enumerate(headers):
        if any(k in h for k in ["book_title", "title"]):
            field_map["title"] = idx
        elif any(k in h for k in ["author", "writer"]):
            field_map["author"] = idx
        elif any(k in h for k in ["isbn"]):
            field_map["isbn"] = idx
        elif any(k in h for k in ["category", "genre", "subject"]):
            field_map["category"] = idx
        elif any(k in h for k in ["total_copies", "copies", "quantity", "qty"]):
            field_map["total_copies"] = idx
        elif any(k in h for k in ["shelf_location", "shelf", "rack"]):
            field_map["shelf_location"] = idx

    if "title" not in field_map:
        raise ValueError("Could not detect a book title column.")
    if "author" not in field_map:
        raise ValueError("Could not detect an author column.")

    created_count = 0
    merged_count = 0
    errors: list[str] = []

    for row_idx, row in enumerate(rows[1:], start=2):
        try:
            title = _get_val(row, field_map, "title")
            author = _get_val(row, field_map, "author")
            if not title or not author:
                continue

            isbn = _get_val(row, field_map, "isbn") or None
            copies_raw = _get_val(row, field_map, "total_copies")
            try:
                copies = max(1, int(float(copies_raw))) if copies_raw else 1
            except Exception:
                copies = 1

            existing = None
            if isbn:
                existing = db.query(Book).filter(Book.isbn == isbn, Book.branch_id == branch_id).first()
            if not existing:
                existing = db.query(Book).filter(
                    Book.title == title, Book.author == author, Book.branch_id == branch_id
                ).first()

            if existing:
                existing.total_copies += copies
                existing.available_copies += copies
                merged_count += 1
                continue

            book = Book(
                branch_id=branch_id,
                title=title,
                author=author,
                isbn=isbn,
                category=_get_val(row, field_map, "category") or None,
                total_copies=copies,
                available_copies=copies,
                shelf_location=_get_val(row, field_map, "shelf_location") or None,
            )
            db.add(book)
            created_count += 1

        except Exception as e:
            errors.append(f"Row {row_idx}: {e}")

    db.commit()
    return {
        "imported_count": created_count,
        "merged_into_existing": merged_count,
        "errors": errors[:10],
        "detected_columns": list(field_map.keys()),
    }


def import_vehicles(db: Session, rows: list[list], branch_id: int) -> dict:
    headers = [normalize_header(c) for c in rows[0]]
    field_map: dict[str, int] = {}
    for idx, h in enumerate(headers):
        if any(k in h for k in ["vehicle_number", "vehicle_no", "bus_number", "van_number", "registration_no"]):
            field_map["vehicle_number"] = idx
        elif any(k in h for k in ["vehicle_model", "model"]):
            field_map["vehicle_model"] = idx
        elif any(k in h for k in ["driver_name", "driver"]):
            field_map["driver_name"] = idx
        elif any(k in h for k in ["driver_phone", "driver_contact", "driver_mobile"]):
            field_map["driver_phone"] = idx
        elif any(k in h for k in ["capacity", "seats"]):
            field_map["capacity"] = idx
        elif any(k in h for k in ["note", "remarks"]):
            field_map["note"] = idx

    if "vehicle_number" not in field_map:
        raise ValueError("Could not detect a vehicle number column.")
    if "driver_name" not in field_map:
        raise ValueError("Could not detect a driver name column.")

    created_count = 0
    updated_count = 0
    errors: list[str] = []

    for row_idx, row in enumerate(rows[1:], start=2):
        try:
            vehicle_number = _get_val(row, field_map, "vehicle_number")
            driver_name = _get_val(row, field_map, "driver_name")
            if not vehicle_number or not driver_name:
                continue

            capacity_raw = _get_val(row, field_map, "capacity")
            try:
                capacity = int(float(capacity_raw)) if capacity_raw else 30
            except Exception:
                capacity = 30

            existing = db.query(Vehicle).filter(Vehicle.vehicle_number == vehicle_number).first()
            if existing:
                existing.driver_name = driver_name
                driver_phone = _get_val(row, field_map, "driver_phone")
                if driver_phone:
                    existing.driver_phone = driver_phone
                vehicle_model = _get_val(row, field_map, "vehicle_model")
                if vehicle_model:
                    existing.vehicle_model = vehicle_model
                if capacity_raw:
                    existing.capacity = capacity
                updated_count += 1
                continue

            vehicle = Vehicle(
                branch_id=branch_id,
                vehicle_number=vehicle_number,
                vehicle_model=_get_val(row, field_map, "vehicle_model") or None,
                driver_name=driver_name,
                driver_phone=_get_val(row, field_map, "driver_phone") or "N/A",
                capacity=capacity,
                note=_get_val(row, field_map, "note") or None,
            )
            db.add(vehicle)
            created_count += 1

        except Exception as e:
            errors.append(f"Row {row_idx}: {e}")

    db.commit()
    return {
        "imported_count": created_count,
        "updated_count": updated_count,
        "errors": errors[:10],
        "detected_columns": list(field_map.keys()),
    }


IMPORTERS = {
    "students": import_students,
    "staff": import_staff,
    "expenses": import_expenses,
    "library_books": import_library_books,
    "vehicles": import_vehicles,
}

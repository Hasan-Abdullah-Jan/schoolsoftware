"""Realistic demo school, generated in ~2 seconds.

    python -m app.seed          # load demo data into an empty database
    python -m app.seed --reset  # wipe and reload
"""
import random
from collections import defaultdict
import sys
from datetime import date, datetime, timedelta

from sqlalchemy import func, insert, select

from app import models as m
from app.db import Base, SessionLocal, engine, init_db
from app.security import hash_password
from app.util import month_bounds, period_label, school_days

def demo_logins():
    today = date.today()
    ys = today.year if today.month >= 4 else today.year - 1
    return [{"role": "principal", "label": "Principal", "username": "principal@alshams.edu.pk", "password": "principal123"},
            {"role": "accountant", "label": "Accountant", "username": "accounts@alshams.edu.pk", "password": "accounts123"},
            {"role": "teacher", "label": "Teacher", "username": "ayesha.khan@alshams.edu.pk", "password": "teacher123"},
            {"role": "student", "label": "Student / Parent", "username": f"{ys}-0001", "password": "student123"}]

BOYS = ["Muhammad Ali", "Ahmed Raza", "Hassan Abbas", "Usman Tariq", "Bilal Ahmed", "Hamza Khan", "Zain ul Abideen",
        "Abdullah Shah", "Ibrahim Qureshi", "Fahad Iqbal", "Saad Hussain", "Umar Farooq", "Taha Siddiqui", "Ayaan Malik",
        "Rayyan Sheikh", "Danish Javed", "Arham Butt", "Huzaifa Noor", "Talha Mirza", "Shayan Ansari", "Moiz Baig",
        "Haris Chaudhry", "Owais Memon", "Areeb Hashmi", "Ammar Rizvi"]
GIRLS = ["Fatima Zahra", "Ayesha Siddiqa", "Maryam Noor", "Zainab Fatima", "Hira Khan", "Aiman Raza", "Khadija Bibi",
         "Hafsa Ahmed", "Iqra Javed", "Mahnoor Ali", "Alishba Tariq", "Eman Sheikh", "Anaya Malik", "Hania Qureshi",
         "Laiba Hussain", "Sana Iqbal", "Rida Fatima", "Noor ul Ain", "Inaya Baig", "Areesha Butt", "Minahil Shah",
         "Dua Abbas", "Zoha Memon", "Rania Ansari", "Hoorain Mirza"]
FATHERS = ["Tariq Mehmood", "Imran Hussain", "Khalid Javed", "Shahid Iqbal", "Naveed Akhtar", "Asif Ali", "Zahid Khan",
           "Faisal Rehman", "Waseem Abbas", "Kamran Siddiqui", "Junaid Qureshi", "Arshad Malik", "Sohail Ahmed",
           "Rashid Mirza", "Adnan Sheikh", "Babar Butt", "Nadeem Ansari", "Salman Baig", "Irfan Chaudhry", "Yasir Memon"]
TEACHERS = [("Ayesha Khan", "Mathematics", "F"), ("Sadia Parveen", "English", "F"), ("Muhammad Aslam", "Urdu", "M"),
            ("Rabia Basri", "Science", "F"), ("Qari Abdul Rehman", "Islamiat", "M"), ("Nida Farooq", "Social Studies", "F"),
            ("Usman Ghani", "Computer", "M"), ("Saima Noreen", "English", "F"), ("Bushra Anwar", "Mathematics", "F"),
            ("Kashif Mehmood", "Physics", "M"), ("Farah Deeba", "Chemistry", "F"), ("Shazia Akram", "Biology", "F"),
            ("Tahir Hussain", "Pak Studies", "M"), ("Mehwish Ali", "General Knowledge", "F"), ("Sana Ullah", "Urdu", "M"),
            ("Amna Riaz", "Science", "F")]
SUBJECTS = ["English", "Urdu", "Mathematics", "Science", "Islamiat", "Social Studies", "Computer", "General Knowledge",
            "Physics", "Chemistry", "Biology", "Pak Studies"]


def class_subjects(level):
    if level <= 1:
        return {"English": 6, "Urdu": 6, "Mathematics": 6, "General Knowledge": 4, "Islamiat": 3}
    if level <= 7:
        return {"English": 6, "Urdu": 5, "Mathematics": 6, "Science": 5, "Islamiat": 3, "Social Studies": 4, "Computer": 2}
    return {"English": 5, "Urdu": 4, "Mathematics": 6, "Physics": 4, "Chemistry": 4, "Biology": 4, "Islamiat": 2,
            "Pak Studies": 2, "Computer": 2}


def seed_demo(reset=False):
    if reset:
        Base.metadata.drop_all(engine)
    init_db()
    db = SessionLocal()
    try:
        if db.scalar(select(func.count()).select_from(m.User)):
            return False
        _seed(db)
        db.commit()
        return True
    finally:
        db.close()


def _seed(db):
    rng = random.Random(42)
    today = date.today()
    ys = today.year if today.month >= 4 else today.year - 1
    year = m.AcademicYear(name=f"{ys}-{str(ys + 1)[2:]}", start_date=date(ys, 4, 1), end_date=date(ys + 1, 3, 31), is_current=True)
    db.add(m.School(id=1, name="AlShams School System", tagline="Knowledge · Character · Faith",
                    address="Block 6, F.B. Area, Karachi", phone="+92 21 3456 7890", email="info@alshams.edu.pk",
                    bank_name="Meezan Bank", bank_title="AlShams Education Foundation", bank_account="0101-0102030405",
                    bank_iban="PK12MEZN0001010102030405", fee_due_day=10, late_fee=200, sibling_discount=10,
                    challan_note="Pay at any Meezan Bank branch or via Raast/1Link by the due date. "
                                 "A late fine applies after the due date.", demo=True))
    roza = m.Campus(name="Roza Campus", code="ROZA", address="Block 6, F.B. Area")
    fast = m.Campus(name="Fast Track Campus", code="FAST", address="Gulshan-e-Iqbal")
    db.add_all([year, roza, fast])
    times = [("08:00", "08:40"), ("08:40", "09:20"), ("09:20", "10:00"), ("10:00", "10:30"), ("10:30", "11:10"),
             ("11:10", "11:50"), ("11:50", "12:30"), ("12:30", "13:10")]
    for i, (s, e) in enumerate(times, 1):
        db.add(m.Period(number=i, start=s, end=e, is_break=i == 4, label="Break" if i == 4 else f"Period {i - (i > 4)}"))
    subj = {n: m.Subject(name=n, code=n[:3].upper()) for n in SUBJECTS}
    db.add_all(subj.values())
    db.flush()

    # staff
    t_hash, p_hash, a_hash = hash_password("teacher123"), hash_password("principal123"), hash_password("accounts123")
    principal_staff = m.Staff(employee_no="EMP-001", name="Dr. Nasreen Akhtar", designation="Principal", is_teaching=False,
                              gender="F", phone="0300-1112233", email="principal@alshams.edu.pk", join_date=date(2015, 8, 1),
                              salary=180000, allowances=20000, qualification="PhD Education")
    acc_staff = m.Staff(employee_no="EMP-002", name="Javed Iqbal", designation="Accountant", is_teaching=False, gender="M",
                        phone="0301-2223344", email="accounts@alshams.edu.pk", join_date=date(2018, 4, 1), salary=65000,
                        allowances=5000, qualification="M.Com", campus=roza)
    db.add_all([principal_staff, acc_staff])
    teachers = []
    for i, (name, spec, g) in enumerate(TEACHERS):
        email = name.lower().replace("qari ", "").replace(" ", ".") + "@alshams.edu.pk"
        t = m.Staff(employee_no=f"EMP-{i + 3:03d}", name=name, designation=f"{spec} Teacher", gender=g,
                    phone=f"03{rng.randint(0, 4)}{rng.randint(0, 9)}-{rng.randint(1000000, 9999999)}", email=email,
                    join_date=date(rng.randint(2012, ys), rng.randint(1, 12), 1), salary=rng.choice([45000, 52000, 60000, 68000, 75000]),
                    allowances=rng.choice([3000, 5000, 8000]), qualification=rng.choice(["M.Sc", "M.A", "B.Ed", "M.Phil"]),
                    campus=fast if spec in ("Physics", "Chemistry", "Biology") and i % 2 else roza)
        t._spec = spec
        teachers.append(t)
    db.add_all(teachers)
    db.flush()
    db.add_all([m.User(name=principal_staff.name, username="principal@alshams.edu.pk", password_hash=p_hash, role="principal", staff_id=principal_staff.id),
                m.User(name=acc_staff.name, username="accounts@alshams.edu.pk", password_hash=a_hash, role="accountant", staff_id=acc_staff.id)])
    for t in teachers:
        db.add(m.User(name=t.name, username=t.email, password_hash=t_hash, role="teacher", staff_id=t.id))

    # classes & sections
    plan = [(roza, "Nursery", 0, 4500, "A"), (roza, "KG", 1, 4500, "A")] + \
           [(roza, f"Grade {g}", g + 1, 5000 + g * 300, "AB" if 4 <= g <= 7 else "A") for g in range(1, 11)] + \
           [(fast, "Grade 9", 10, 8500, "A"), (fast, "Grade 10", 11, 9000, "A")]
    sections = []
    for campus, name, lvl, fee, secs in plan:
        c = m.SchoolClass(campus=campus, name=name, level=lvl, tuition_fee=fee)
        db.add(c)
        db.flush()
        for nm, ppw in class_subjects(lvl).items():
            db.add(m.ClassSubject(class_id=c.id, subject_id=subj[nm].id, periods_per_week=ppw))
        for s in secs:
            sec = m.Section(class_id=c.id, name=s, room=f"{'R' if campus is roza else 'F'}-{lvl + 1}{s}", capacity=30)
            db.add(sec)
            sections.append((sec, c, campus))
    db.flush()

    # who teaches what; Ayesha Khan (demo teacher) is class teacher of Grade 5 A
    by_spec = {}
    for t in teachers:
        by_spec.setdefault(t._spec, []).append(t)
    load = {t.id: 0 for t in teachers}
    homeroom_pool = [t for t in teachers]
    for idx, (sec, c, campus) in enumerate(sections):
        for nm, ppw in class_subjects(c.level).items():
            pool = [t for t in by_spec.get(nm, teachers) if t.campus_id in (campus.id, None)] or by_spec.get(nm) or teachers
            if c.name == "Grade 5" and sec.name == "A" and nm == "Mathematics":
                t = teachers[0]
            else:
                t = min(pool, key=lambda x: load[x.id] + rng.random())
            load[t.id] += ppw
            db.add(m.TeachingAssignment(section_id=sec.id, subject_id=subj[nm].id, staff_id=t.id))
    used = set()
    for sec, c, campus in sections:
        if c.name == "Grade 5" and sec.name == "A":
            sec.class_teacher_id = teachers[0].id
            used.add(teachers[0].id)
    for sec, c, campus in sections:
        if sec.class_teacher_id:
            continue
        cand = [t for t in homeroom_pool if t.id not in used and t.campus_id == campus.id] or \
               [t for t in homeroom_pool if t.id not in used]
        if cand:
            sec.class_teacher_id = cand[0].id
            used.add(cand[0].id)
    db.flush()

    # students & guardians
    families = []
    students = []
    n = 0
    adm_base = ys
    for sec, c, campus in sections:
        size = rng.randint(14, 20)
        for r in range(size):
            n += 1
            girl = rng.random() < 0.48
            first = rng.choice(GIRLS if girl else BOYS)
            if families and rng.random() < 0.12:
                g = rng.choice(families)
            else:
                g = m.Guardian(name=rng.choice(FATHERS), relation="Father",
                               phone=f"03{rng.randint(0, 4)}{rng.randint(0, 9)}-{rng.randint(1000000, 9999999)}",
                               cnic=f"42101-{rng.randint(1000000, 9999999)}-{rng.randint(1, 9)}",
                               occupation=rng.choice(["Business", "Engineer", "Doctor", "Teacher", "Banker", "Shopkeeper", "Govt. Service"]),
                               address=f"House {rng.randint(1, 400)}, Block {rng.randint(1, 20)}, Karachi")
                db.add(g)
                families.append(g)
            age = 3 + c.level
            st = m.Student(admission_no=f"TMP-{n}", name=first, father_name=g.name, gender="Female" if girl else "Male",
                           dob=date(ys - age, rng.randint(1, 12), rng.randint(1, 28)), guardian=g,
                           b_form=f"42101-{rng.randint(1000000, 9999999)}-{rng.randint(1, 9)}", address=g.address,
                           admission_date=date(ys - rng.randint(0, min(age - 2, 6)), 4, rng.randint(1, 20)),
                           blood_group=rng.choice(["A+", "B+", "O+", "AB+", "O-", ""]),
                           concession=rng.choice([0] * 14 + [500, 1000, 1500]))
            if st.concession:
                st.concession_reason = rng.choice(["Staff child", "Merit scholarship", "Hardship"])
            if rng.random() < 0.04:
                st.medical_notes = rng.choice(["Asthma — inhaler in bag", "Allergic to peanuts", "Wears glasses; sit in front row"])
            st._ability = rng.gauss(68, 13)
            st.mother_name = rng.choice(["Shazia", "Nadia", "Rubina", "Samina", "Farzana", "Asma", "Uzma", "Kiran", "Saba", "Huma"]) + " " + g.name.split()[-1]
            st.place_of_birth = rng.choice(["Karachi", "Karachi", "Karachi", "Hyderabad", "Lahore", "Quetta"])
            st.emergency_name, st.emergency_phone = "Uncle " + rng.choice(FATHERS).split()[0], f"03{rng.randint(0, 4)}{rng.randint(0, 9)}-{rng.randint(1000000, 9999999)}"
            st.admission_class = c.name if st.admission_date.year == ys else ""
            if rng.random() < 0.25:
                st.transport_route = rng.choice(["Route 1 · Gulshan", "Route 2 · North Nazimabad", "Route 3 · Gulistan-e-Jauhar"])
                st.transport_fee = rng.choice([2500, 3000, 3500])
            st._section = sec
            db.add(st)
            students.append(st)
    # the demo student (first of Grade 5 A) gets admission no …-0001, everyone else follows
    demo_sec = next(s for s, c, _ in sections if c.name == "Grade 5" and s.name == "A")
    demo_student = next(s for s in students if s._section is demo_sec)
    demo_student.name, demo_student.gender, demo_student._ability = "Ali Hassan", "Male", 78
    ordered = [demo_student] + [s for s in students if s is not demo_student]
    for i, st in enumerate(ordered, 1):
        st.admission_no = f"{adm_base}-{i:04d}"
    db.flush()
    roll = {}
    for st in students:
        roll[st._section.id] = roll.get(st._section.id, 0) + 1
        db.add(m.Enrollment(student_id=st.id, year_id=year.id, section_id=st._section.id, roll_no=roll[st._section.id]))
    db.add(m.User(name=demo_student.name, username=demo_student.admission_no, password_hash=hash_password("student123"),
                  role="student", student_id=demo_student.id))
    db.flush()

    # at-risk patterns, chosen deterministically
    risk = rng.sample([s for s in students if s is not demo_student], 14)
    low_att, streak, falling = set(x.id for x in risk[:5]), set(x.id for x in risk[5:8]), set(x.id for x in risk[8:14])

    # calendar
    winter = date(ys, 12, 22)
    events = [("Quaid-e-Azam Day", date(ys, 12, 25), date(ys, 12, 25), "holiday"),
              ("Winter break", winter, date(ys + 1, 1, 1), "holiday"),
              ("Independence Day", date(ys, 8, 14), date(ys, 8, 14), "holiday"),
              ("Summer vacation", date(ys, 6, 1), date(ys, 7, 31), "holiday"),
              ("Iqbal Day", date(ys, 11, 9), date(ys, 11, 9), "holiday"),
              ("Parent–teacher meeting", today + timedelta(days=(5 - today.weekday()) % 7 + 3), None, "meeting"),
              ("Annual sports day", today + timedelta(days=17), None, "event"),
              ("Final Term exams begin", date(ys + 1, 3, 2), None, "exam")]
    for t, s, e, k in events:
        db.add(m.Event(title=t, start=s, end=e or s, kind=k))
    db.flush()

    # attendance from 1 Sep (or year start) to today
    att_start = max(date(ys, 9, 1), year.start_date)
    days = school_days(db, att_start, today)
    rows = []
    for st in students:
        base = 0.95
        if st.id in low_att:
            base = 0.62
        for d in days:
            p = base
            if st.id in streak and len(days) >= 3 and d >= days[-3]:
                status = "A"
            else:
                r = rng.random()
                status = "P" if r < p else ("L" if r < p + 0.02 else ("A" if r < 0.985 else "H"))
            rows.append({"student_id": st.id, "section_id": st._section.id, "on": d, "status": status})
    # leave one or two sections unmarked today so the principal sees the nudge
    unmarked = {sections[-1][0].id, sections[3][0].id}
    rows = [r for r in rows if not (r["on"] == today and r["section_id"] in unmarked)]
    if rows:
        db.execute(insert(m.Attendance), rows)
    srows = []
    all_staff = [principal_staff, acc_staff] + teachers
    for s in all_staff:
        for d in days[-40:]:
            r = rng.random()
            srows.append({"staff_id": s.id, "on": d, "status": "P" if r < 0.93 else ("L" if r < 0.97 else "A"),
                          "check_in": "07:5" + str(rng.randint(0, 9)), "check_out": "14:0" + str(rng.randint(0, 9))})
    db.execute(insert(m.StaffAttendance), srows)

    # timetable via the real generator
    from app.deps import Ctx
    from app.routers.timetable import GenerateIn, generate
    puser = db.scalar(select(m.User).where(m.User.role == "principal"))
    ctx = Ctx(db, puser, None)
    db.flush()
    generate(GenerateIn(section_ids=[s.id for s, _, _ in sections], seed=7), ctx)

    # exams
    e1 = m.Exam(year_id=year.id, name="First Term", kind="term", start_date=date(ys, 9, 22), published=True,
                published_at=datetime(ys, 10, 5, 10))
    e2 = m.Exam(year_id=year.id, name="Mid Term", kind="term", start_date=date(ys, 11, 17))
    db.add_all([e1, e2])
    db.flush()
    sec_class = {s.id: c for s, c, _ in sections}
    mrows = []
    for ex, drift in ((e1, 0), (e2, 1)):
        for c in {c.id: c for _, c, _ in sections}.values():
            for k, nm in enumerate(sorted(class_subjects(c.level))):
                paper = ex.start_date + timedelta(days=k + (k // 5) * 2)   # one paper a day, skip weekends roughly
                db.add(m.ExamSubject(exam_id=ex.id, class_id=c.id, subject_id=subj[nm].id, max_marks=100, on=paper))
        for st in students:
            c = sec_class[st._section.id]
            for nm in class_subjects(c.level):
                ab = st._ability + (-16 if (drift and st.id in falling) else 0) + (rng.gauss(0, 2) if drift else 0)
                score = max(5, min(100, round(rng.gauss(ab, 9))))
                absent = rng.random() < 0.006
                mrows.append({"exam_id": ex.id, "student_id": st.id, "subject_id": subj[nm].id,
                              "obtained": None if absent else score, "absent": absent})
    db.execute(insert(m.Mark), mrows)
    for st in rng.sample(students, 25):
        db.add(m.ExamRemark(exam_id=e1.id, student_id=st.id,
                            remark=rng.choice(["Hardworking and attentive.", "Can do better with regular revision.",
                                               "Excellent participation in class.", "Needs to focus on handwriting."])))

    # fees: monthly vouchers from April to this month
    heads = [m.FeeHead(name="Computer lab", amount=500, frequency="monthly", class_id=None),
             m.FeeHead(name="Admission fee", amount=15000, frequency="once"),
             m.FeeHead(name="Annual charges", amount=6000, frequency="once"),
             m.FeeHead(name="Exam fee", amount=1500, frequency="once")]
    db.add_all(heads)
    db.flush()
    from app.routers.fees import _build_lines
    sch = db.get(m.School, 1)
    sib = {}
    fam = {}
    for st in students:
        fam.setdefault(st.guardian_id, []).append(st)
    for kids in fam.values():
        for i, k in enumerate(sorted(kids, key=lambda s: (s.admission_date, s.id))):
            sib[k.id] = i
    defaulters = set(x.id for x in rng.sample(students, 32)) | low_att
    inv_no, rct_no = 0, 0
    months = []
    y, mo = ys, 4
    while (y, mo) <= (today.year, today.month):
        months.append((y, mo))
        y, mo = (y, mo + 1) if mo < 12 else (y + 1, 1)
    monthly_heads = [heads[0]]
    acct = db.scalar(select(m.User).where(m.User.role == "accountant"))
    inv_rows, line_rows, pay_rows = [], [], []
    for st in students:
        c = sec_class[st._section.id]
        lines = _build_lines(sch, c, st, monthly_heads if c.level >= 4 else [], sib.get(st.id, 0))
        total = sum(a for _, a in lines)
        for k, (yy, mm) in enumerate(months):
            inv_no += 1
            period = f"{yy}-{mm:02d}"
            due = date(yy, mm, 10)
            is_current = (yy, mm) == (today.year, today.month)
            paid = total
            if st.id in defaulters and k >= len(months) - 3:
                paid = 0 if rng.random() < 0.8 else total // 2
            elif is_current:
                paid = total if rng.random() < 0.55 else 0
            inv_rows.append({"id": inv_no, "number": f"INV-{inv_no:06d}", "student_id": st.id, "section_id": st._section.id,
                             "period": period, "title": f"Fee for {period_label(period)}", "issue_date": date(yy, mm, 1),
                             "due_date": due, "total": total, "paid": paid, "cancelled": False})
            for l, a in lines:
                line_rows.append({"invoice_id": inv_no, "label": l, "amount": a})
            if paid:
                rct_no += 1
                on = min(today, due - timedelta(days=rng.randint(0, 9)) if rng.random() < 0.85 else due + timedelta(days=rng.randint(1, 12)))
                on = max(on, date(yy, mm, 1))
                pay_rows.append({"receipt_no": f"RCT-{rct_no:06d}", "invoice_id": inv_no, "student_id": st.id, "amount": paid,
                                 "method": rng.choice(["Cash", "Cash", "Bank", "JazzCash", "Easypaisa", "Raast"]),
                                 "received_on": on, "received_by": acct.id, "voided": False, "void_reason": "", "reference": "",
                                 "created_at": datetime.combine(on, datetime.min.time()) + timedelta(hours=rng.randint(8, 13), minutes=rng.randint(0, 59))})
    db.execute(insert(m.Invoice), inv_rows)
    db.execute(insert(m.InvoiceLine), line_rows)
    db.execute(insert(m.Payment), pay_rows)

    # expenses + payroll
    for (yy, mm) in months:
        s, e = month_bounds(yy, mm)
        cur = (yy, mm) == (today.year, today.month)
        last = min(e, today)
        db.add(m.OtherIncome(on=min(last, s + timedelta(days=rng.randint(3, 25))), head="Canteen", description="Canteen contract share",
                             amount=rng.randint(30, 60) * 1000, method="Cash", recorded_by=acct.id, received_from="Al-Madina Canteen"))
        if mm in (4, 8, 1):
            db.add(m.OtherIncome(on=min(last, s + timedelta(days=5)), head="Uniform sales", description="Uniforms & ties",
                                 amount=rng.randint(40, 90) * 1000, method="Cash", recorded_by=acct.id))
        for cat, desc, lo, hi in [("Electricity bill", "K-Electric bill", 90000, 160000), ("Gas bill", "SSGC gas bill", 8000, 20000),
                                  ("Rent", "Fast Track Campus rent", 180000, 180000), ("Maintenance", "Repairs & upkeep", 15000, 60000),
                                  ("Stationery", "Office & classroom supplies", 10000, 35000), ("Refreshments", "Staff tea & events", 5000, 15000)]:
            on = s + timedelta(days=rng.randint(0, max(0, (last - s).days)))
            if cur and on > today:
                continue
            db.add(m.Expense(on=on, category=cat, description=desc, amount=rng.randint(lo // 500, hi // 500) * 500,
                             method="Bank" if cat in ("Rent", "Electricity bill", "Gas bill") else "Cash", recorded_by=acct.id,
                             campus_id=fast.id if "Fast" in desc else roza.id))
        if cur:
            continue
        period = f"{yy}-{mm:02d}"
        for stf in all_staff:
            gross = stf.salary + stf.allowances
            absent = rng.choice([0, 0, 0, 0, 1, 2])
            ded = round(gross / 30 * absent)
            p = m.Payslip(staff_id=stf.id, period=period, basic=stf.salary, allowances=stf.allowances, absent_days=absent,
                          deductions=ded, deduction_note=f"{absent} unpaid day(s)" if absent else "", net=gross - ded,
                          paid_on=e, method="Bank")
            db.add(p)
            db.flush()
            db.add(m.Expense(on=e, category="Salaries", description=f"Salary {period_label(period)} · {stf.name}",
                             vendor=stf.name, amount=p.net, method="Bank", recorded_by=puser.id, payslip_id=p.id,
                             campus_id=stf.campus_id))

    # homework (last 2 weeks + upcoming)
    hw_days = [d for d in days[-8:]]
    for sec, c, _ in sections:
        assigns = db.scalars(select(m.TeachingAssignment).where(m.TeachingAssignment.section_id == sec.id)).all()
        for d in hw_days[::2]:
            a = rng.choice(assigns)
            due = d + timedelta(days=rng.choice([1, 2, 3]))
            h = m.Homework(section_id=sec.id, subject_id=a.subject_id, staff_id=a.staff_id, assigned_on=d, due_on=due,
                           title=rng.choice(["Exercise 4.2, questions 1–10", "Read chapter 6 and write a summary",
                                             "Learn the new vocabulary list", "Worksheet: fractions & decimals",
                                             "Prepare for a short quiz", "Draw and label the diagram on page 42"]),
                           details="Complete neatly in your notebook.")
            db.add(h)
            db.flush()
            if due < today:
                for st in [s for s in students if s._section is sec]:
                    miss = 0.35 if st.id in low_att else 0.06
                    r = rng.random()
                    db.add(m.HomeworkCheck(homework_id=h.id, student_id=st.id,
                                           status="missing" if r < miss else ("late" if r < miss + 0.05 else "done")))
    # upcoming homework for the demo section
    for nm, title in [("Mathematics", "Solve Exercise 7.1 (all parts)"), ("English", "Write a paragraph: My Hero"),
                      ("Science", "Plant a seed and record day 1 observations")]:
        a = db.scalar(select(m.TeachingAssignment).where(m.TeachingAssignment.section_id == demo_sec.id,
                                                         m.TeachingAssignment.subject_id == subj[nm].id))
        db.add(m.Homework(section_id=demo_sec.id, subject_id=subj[nm].id, staff_id=a.staff_id if a else None, title=title,
                          details="Bring it to class.", assigned_on=today, due_on=today + timedelta(days=rng.choice([1, 2]))))

    # communication
    db.add_all([
        m.Announcement(title="Winter vacation schedule", body=f"School will remain closed from {winter:%d %B} to 1 January. "
                       "Classes resume on 2 January, in sha Allah.", audience="all", pinned=True, author_id=puser.id,
                       created_at=datetime.now() - timedelta(days=2)),
        m.Announcement(title="Parent–teacher meeting this Saturday", body="Parents are requested to meet class teachers "
                       "between 9:00 and 12:00 to discuss Mid Term progress.", audience="students", author_id=puser.id,
                       created_at=datetime.now() - timedelta(days=1)),
        m.Announcement(title="Staff meeting — Mid Term review", body="All teaching staff, Thursday 1:30 pm in the library.",
                       audience="staff", author_id=puser.id, created_at=datetime.now() - timedelta(days=3)),
        m.Announcement(title="Grade 5 A: science fair projects", body="Bring materials for your science fair project by next Monday.",
                       audience="section", section_id=demo_sec.id, author_id=db.scalar(select(m.User.id).where(m.User.staff_id == teachers[0].id)),
                       created_at=datetime.now() - timedelta(hours=5)),
    ])
    # admissions pipeline
    cls_by_name = {c.name: c for _, c, _ in sections}
    for i, (nm, fa, stage, cls, src) in enumerate([
            ("Abdul Hadi", "Rizwan Ahmed", "inquiry", "Grade 3", "Facebook"), ("Hareem Fatima", "Naeem Akhtar", "inquiry", "KG", "Walk-in"),
            ("Musa Khan", "Ilyas Khan", "test", "Grade 6", "Referral"), ("Anabia Zahid", "Zahid Hussain", "test", "Grade 4", "Website"),
            ("Shahmeer Ali", "Akbar Ali", "offered", "Grade 1", "Walk-in"), ("Eshal Noor", "Noor Muhammad", "offered", "Nursery", "Referral"),
            ("Hammad Raza", "Raza Abbas", "declined", "Grade 8", "Walk-in")]):
        db.add(m.Application(name=nm, father_name=fa, phone=f"0333-{rng.randint(1000000, 9999999)}", stage=stage,
                             class_id=cls_by_name[cls].id, campus_id=roza.id, source=src,
                             follow_up=today + timedelta(days=rng.randint(-2, 6)) if stage in ("inquiry", "offered") else None,
                             test_date=today + timedelta(days=2) if stage == "test" else None,
                             created_at=datetime.now() - timedelta(days=rng.randint(1, 25))))
    # leave requests
    demo_user = db.scalar(select(m.User).where(m.User.student_id == demo_student.id))
    db.add(m.LeaveRequest(student_id=rng.choice([s for s in students if s._section is demo_sec and s is not demo_student]).id,
                          from_date=today + timedelta(days=1), to_date=today + timedelta(days=2),
                          reason="Family wedding in Hyderabad", requested_by=demo_user.id))
    db.add(m.LeaveRequest(staff_id=teachers[5].id, from_date=today + timedelta(days=3), to_date=today + timedelta(days=4),
                          reason="Medical appointment", requested_by=db.scalar(select(m.User.id).where(m.User.staff_id == teachers[5].id))))
    for st in rng.sample(students, 12):
        kind, text = rng.choice([("achievement", "Won 1st position in the inter-school spelling bee."),
                                 ("achievement", "Selected for the school cricket team."),
                                 ("concern", "Seems distracted in class lately; spoke to parents."),
                                 ("discipline", "Repeatedly late after break. Verbal warning given.")])
        db.add(m.StudentNote(student_id=st.id, kind=kind, text=text, on=today - timedelta(days=rng.randint(2, 40)), by_id=puser.id))
    sch.opening_cash, sch.opening_bank, sch.opening_date = 150000, 1200000, year.start_date
    # cash is banked every Saturday, keeping a float in the drawer
    db.flush()
    cash_in = defaultdict(int)
    for row in pay_rows:
        if row["method"] == "Cash":
            cash_in[row["received_on"]] += row["amount"]
    d, pending = year.start_date, 0
    while d <= today:
        pending += cash_in.get(d, 0)
        if d.weekday() == 5 and pending > 60000:
            dep = (pending - 40000) // 1000 * 1000
            db.add(m.CashTransfer(on=d, kind="deposit", amount=dep, note="Weekly cash deposit · Meezan Bank", recorded_by=acct.id))
            pending -= dep
        d += timedelta(days=1)
    # final term announced with a date sheet so families can see it
    e3 = m.Exam(year_id=year.id, name="Final Term", kind="final", start_date=date(ys + 1, 3, 2))
    db.add(e3)
    db.flush()
    for c in {c.id: c for _, c, _ in sections}.values():
        for k, nm in enumerate(sorted(class_subjects(c.level))):
            db.add(m.ExamSubject(exam_id=e3.id, class_id=c.id, subject_id=subj[nm].id, max_marks=100,
                                 on=e3.start_date + timedelta(days=k + (k // 5) * 2)))
    from app.routers.office import ensure_heads
    ensure_heads(db)
    db.add(m.AuditLog(user_id=puser.id, action="setup", entity="school", summary="Demo school loaded"))


if __name__ == "__main__":
    ok = seed_demo(reset="--reset" in sys.argv)
    print("Demo school loaded." if ok else "Database already has data — use --reset to reload.")
    for d in demo_logins():
        print(f"  {d['label']:<18} {d['username']:<32} {d['password']}")

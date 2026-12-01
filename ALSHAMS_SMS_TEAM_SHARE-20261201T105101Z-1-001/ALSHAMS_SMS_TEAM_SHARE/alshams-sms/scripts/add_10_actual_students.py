import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from datetime import date
from decimal import Decimal
from app.core.database import SessionLocal
from app.models.user import User
from app.models.academics import SchoolClass, Section
from app.models.student import Student
from app.schemas.student import StudentCreate
from app.routers.students import create_student

def insert_10_actual_students():
    db = SessionLocal()
    try:
        admin = db.query(User).filter(User.email == "admin@alshams.edu.pk").first()
        if not admin:
            print("ERROR: Admin user not found.")
            return

        # Fetch classes
        classes = {c.name: c for c in db.query(SchoolClass).all()}
        sections = {s.id: s for s in db.query(Section).all()}

        students_data = [
            {
                "first_name": "Muhammad",
                "last_name": "Rayyan",
                "father_name": "Muhammad Tariq",
                "mother_name": "Sadia Tariq",
                "father_cnic": "42101-3849102-1",
                "b_form_no": "42101-9284712-1",
                "dob": "2021-04-15",
                "gender": "Male",
                "parent_phone": "+92 300 2489102",
                "whatsapp_no": "+92 300 2489102",
                "email": "tariq.rayyan@example.com",
                "class_name": "Play Group",
                "roll_no": "PG-01",
                "academic_session": "2025-2026",
                "address": "House A-42, Block 4, Gulshan-e-Iqbal, Karachi",
                "previous_school": "Little Angels Montessori",
                "previous_class": "Toddler",
                "monthly_fee": Decimal("5000.00"),
                "monthly_discount": Decimal("0.00"),
            },
            {
                "first_name": "Ayesha",
                "last_name": "Siddiqua",
                "father_name": "Abdul Rehman",
                "mother_name": "Farhana Rehman",
                "father_cnic": "42201-5829104-3",
                "b_form_no": "42201-8392019-2",
                "dob": "2020-08-22",
                "gender": "Female",
                "parent_phone": "+92 321 8291034",
                "whatsapp_no": "+92 321 8291034",
                "email": "abdul.rehman.pk@yahoo.com",
                "class_name": "Nursery",
                "roll_no": "NUR-05",
                "academic_session": "2025-2026",
                "address": "Flat 302, Al-Ghafoor Tower, Block 13-D, Gulshan, Karachi",
                "previous_school": "The Educators Pre-School",
                "previous_class": "Play Group (A+)",
                "monthly_fee": Decimal("5500.00"),
                "monthly_discount": Decimal("500.00"),
            },
            {
                "first_name": "Syed Huzaifa",
                "last_name": "Ali",
                "father_name": "Syed Nasir Ali",
                "mother_name": "Syeda Uzma Nasir",
                "father_cnic": "42301-4920184-7",
                "b_form_no": "42301-7291028-1",
                "dob": "2019-11-10",
                "gender": "Male",
                "parent_phone": "+92 333 4920184",
                "whatsapp_no": "+92 333 4920184",
                "email": "nasir.ali.syed@hotmail.com",
                "class_name": "KG",
                "roll_no": "KG-12",
                "academic_session": "2025-2026",
                "address": "B-15, KDA Scheme 1, Stadium Road, Karachi",
                "previous_school": "Foundation Public School",
                "previous_class": "Nursery",
                "monthly_fee": Decimal("6000.00"),
                "monthly_discount": Decimal("0.00"),
            },
            {
                "first_name": "Fatima",
                "last_name": "Zahra",
                "father_name": "Imran ul Haq",
                "mother_name": "Shabana Imran",
                "father_cnic": "42101-7391028-5",
                "b_form_no": "42101-1928401-4",
                "dob": "2018-03-05",
                "gender": "Female",
                "parent_phone": "+92 345 2819034",
                "whatsapp_no": "+92 345 2819034",
                "email": "imran.ulhaq@outlook.com",
                "class_name": "Grade 1",
                "roll_no": "G1-03",
                "academic_session": "2025-2026",
                "address": "Plot 89, Sector 11-A, North Karachi",
                "previous_school": "Army Public School",
                "previous_class": "KG-II",
                "monthly_fee": Decimal("6500.00"),
                "monthly_discount": Decimal("500.00"),
            },
            {
                "first_name": "Muhammad Bilal",
                "last_name": "Khan",
                "father_name": "Tariq Mehmood Khan",
                "mother_name": "Noreen Tariq",
                "father_cnic": "42401-2918401-9",
                "b_form_no": "42401-8392018-3",
                "dob": "2017-06-18",
                "gender": "Male",
                "parent_phone": "+92 312 9201843",
                "whatsapp_no": "+92 312 9201843",
                "email": "tariq.khan.engr@example.com",
                "class_name": "Grade 2",
                "roll_no": "G2-14",
                "academic_session": "2025-2026",
                "address": "Villa 12, Street 7, Block 7, Clifton, Karachi",
                "previous_school": "Beaconhouse School System",
                "previous_class": "Grade 1",
                "monthly_fee": Decimal("7000.00"),
                "monthly_discount": Decimal("0.00"),
            },
            {
                "first_name": "Zoya",
                "last_name": "Ahmed",
                "father_name": "Ahmed Naveed",
                "mother_name": "Samina Ahmed",
                "father_cnic": "42201-9382014-2",
                "b_form_no": "42201-2910482-6",
                "dob": "2016-09-12",
                "gender": "Female",
                "parent_phone": "+92 301 7482910",
                "whatsapp_no": "+92 301 7482910",
                "email": "ahmed.naveed.finance@example.com",
                "class_name": "Grade 3",
                "roll_no": "G3-08",
                "academic_session": "2025-2026",
                "address": "Apartment 5B, Rufi Heights, Block 17, Gulistan-e-Jauhar, Karachi",
                "previous_school": "City School PAF Chapter",
                "previous_class": "Grade 2 (A Grade)",
                "monthly_fee": Decimal("7000.00"),
                "monthly_discount": Decimal("1000.00"),
            },
            {
                "first_name": "Hamza",
                "last_name": "Farooq",
                "father_name": "Muhammad Farooq",
                "mother_name": "Amina Farooq",
                "father_cnic": "42101-6482910-3",
                "b_form_no": "42101-3829104-5",
                "dob": "2015-12-30",
                "gender": "Male",
                "parent_phone": "+92 334 8392019",
                "whatsapp_no": "+92 334 8392019",
                "email": "mfarooq.traders@example.com",
                "class_name": "Grade 4",
                "roll_no": "G4-19",
                "academic_session": "2025-2026",
                "address": "House 144, Block C, North Nazimabad, Karachi",
                "previous_school": "Generations School",
                "previous_class": "Grade 3",
                "monthly_fee": Decimal("7500.00"),
                "monthly_discount": Decimal("0.00"),
            },
            {
                "first_name": "Meerab",
                "last_name": "Fatima",
                "father_name": "Waqas Akhtar",
                "mother_name": "Huma Waqas",
                "father_cnic": "42301-8392014-6",
                "b_form_no": "42301-4829103-8",
                "dob": "2014-05-14",
                "gender": "Female",
                "parent_phone": "+92 322 9102847",
                "whatsapp_no": "+92 322 9102847",
                "email": "waqas.akhtar.audit@example.com",
                "class_name": "Grade 5",
                "roll_no": "G5-02",
                "academic_session": "2025-2026",
                "address": "Bungalow 28/II, 9th Commercial Street, Phase 4, DHA, Karachi",
                "previous_school": "Habib Public School",
                "previous_class": "Grade 4",
                "monthly_fee": Decimal("7500.00"),
                "monthly_discount": Decimal("500.00"),
            },
            {
                "first_name": "Abdullah",
                "last_name": "Tahir",
                "father_name": "Tahir Iqbal",
                "mother_name": "Rubina Tahir",
                "father_cnic": "42501-3920194-1",
                "b_form_no": "42501-9201847-3",
                "dob": "2013-02-19",
                "gender": "Male",
                "parent_phone": "+92 302 8392018",
                "whatsapp_no": "+92 302 8392018",
                "email": "tahir.iqbal.customs@example.com",
                "class_name": "Grade 6",
                "roll_no": "G6-11",
                "academic_session": "2025-2026",
                "address": "House 54, Falcon Complex, Malir Cantt, Karachi",
                "previous_school": "Fazaia Intermediate College",
                "previous_class": "Grade 5",
                "monthly_fee": Decimal("8000.00"),
                "monthly_discount": Decimal("0.00"),
            },
            {
                "first_name": "Dua",
                "last_name": "Malik",
                "father_name": "Muhammad Arshad Malik",
                "mother_name": "Tahira Arshad",
                "father_cnic": "42101-1928304-4",
                "b_form_no": "42101-8392014-2",
                "dob": "2012-10-08",
                "gender": "Female",
                "parent_phone": "+92 331 9283019",
                "whatsapp_no": "+92 331 9283019",
                "email": "arshad.malik.advocate@example.com",
                "class_name": "Grade 7",
                "roll_no": "G7-06",
                "academic_session": "2025-2026",
                "address": "Flat 401, Al-Noor Residency, Block 2, PECHS, Karachi",
                "previous_school": "St. Joseph's Convent School",
                "previous_class": "Grade 6 (First Position)",
                "monthly_fee": Decimal("8500.00"),
                "monthly_discount": Decimal("1000.00"),
            },
        ]

        print("--- Adding 10 Realistic / Actual Student Records ---")
        added_count = 0
        for data in students_data:
            cls_name = data.pop("class_name")
            target_class = classes.get(cls_name)
            class_id = target_class.id if target_class else None
            section_id = target_class.sections[0].id if target_class and target_class.sections else None

            # Check if student with same B-Form or name already exists
            existing = db.query(Student).filter(
                (Student.b_form_no == data["b_form_no"]) |
                ((Student.first_name == data["first_name"]) & (Student.last_name == data["last_name"]) & (Student.father_name == data["father_name"]))
            ).first()

            if existing:
                print(f"  [EXISTS] {data['first_name']} {data['last_name']} (Adm: {existing.admission_no})")
                continue

            payload = StudentCreate(
                branch_id=1,
                class_id=class_id,
                section_id=section_id,
                **data
            )
            created = create_student(payload=payload, db=db, current_user=admin, branch_id=1)
            added_count += 1
            print(f"  [SUCCESS {added_count}/10] Added: {created.first_name} {created.last_name} | Adm: {created.admission_no} | Roll: {created.roll_no} | Class: {cls_name} | Monthly Fee: Rs. {created.monthly_fee}")

        print(f"\nCompleted! Total newly registered: {added_count}")
    finally:
        db.close()

if __name__ == "__main__":
    insert_10_actual_students()

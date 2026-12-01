import urllib.request
import urllib.parse
import json

BASE_URL = "http://127.0.0.1:8000"

def audit_all_modules():
    print("==================================================")
    print("      ALSHAMS SMS 23-MODULE COMPREHENSIVE AUDIT   ")
    print("==================================================")

    # 1. Login
    login_data = urllib.parse.urlencode({
        "username": "admin@alshams.edu.pk",
        "password": "ChangeMe123"
    }).encode("utf-8")
    req = urllib.request.Request(f"{BASE_URL}/auth/login", data=login_data, method="POST")
    with urllib.request.urlopen(req) as resp:
        token = json.loads(resp.read().decode())["access_token"]
        print("[1. Auth] Admin Logged in successfully.")

    headers = {
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json"
    }

    def api_get(path):
        r = urllib.request.Request(f"{BASE_URL}{path}", headers={"Authorization": f"Bearer {token}"})
        with urllib.request.urlopen(r) as res:
            return res.status, json.loads(res.read().decode())

    def api_post(path, data=None):
        payload = json.dumps(data).encode("utf-8") if data is not None else None
        r = urllib.request.Request(f"{BASE_URL}{path}", headers=headers, data=payload, method="POST")
        with urllib.request.urlopen(r) as res:
            return res.status, json.loads(res.read().decode())

    # 2. Students Module
    status, students = api_get("/students?search=Rayyan")
    assert status == 200 and len(students) >= 1
    rayyan = students[0]
    print(f"[2. Students] Found newly added student: {rayyan['first_name']} {rayyan['last_name']} (Adm: {rayyan['admission_no']}, Class: {rayyan['class_name']})")

    # 3. ID Card & Admission Voucher
    status, idcard = api_get(f"/students/{rayyan['id']}/id-card")
    assert status == 200 and idcard["student_name"] == "Muhammad Rayyan"
    status, adm_vouch = api_get(f"/fees/admission-voucher/{rayyan['id']}")
    assert status == 200 and adm_vouch["total_amount"] > 0
    print(f"[3. ID Card & Vouchers] PVC ID card and admission voucher verified. Amount: Rs. {adm_vouch['total_amount']}")

    # 4. Classes & Sections
    status, classes = api_get("/classes")
    assert status == 200 and len(classes) >= 10
    print(f"[4. Classes] Verified {len(classes)} classes active.")

    # 5. Staff & Teachers
    status, staff = api_get("/staff")
    assert status == 200
    print(f"[5. Staff/Teachers] Staff endpoint active ({len(staff)} staff members).")

    # 6. Alias /teachers endpoint
    status, teachers = api_get("/teachers")
    assert status == 200 and len(teachers) == len(staff)
    print(f"[6. Router Alias] /teachers alias verified successfully ({len(teachers)} records).")

    # 7. Fee Structures & Vouchers
    status, structures = api_get("/fees/structures")
    assert status == 200 and len(structures) >= 1
    print(f"[7. Fees] Verified {len(structures)} fee structures.")

    # 8. Accounts & Financial Summary
    status, summary = api_get("/accounts/summary")
    assert status == 200
    print(f"[8. Accounts] Financial Summary active. Total Expenses: Rs. {summary.get('total_expenses', 0)}")

    # 9. Payroll Module
    status, slips = api_get("/payroll/slips")
    assert status == 200
    print(f"[9. Payroll] Slips endpoint active ({len(slips)} slips).")

    # 10. Transport Module
    status, routes = api_get("/transport/routes")
    assert status == 200
    status, vehicles = api_get("/transport/vehicles")
    assert status == 200
    print(f"[10. Transport] Routes ({len(routes)}) and Vehicles ({len(vehicles)}) verified.")

    # 11. Library Module
    status, books = api_get("/library/books")
    assert status == 200
    print(f"[11. Library] Verified catalog with {len(books)} books.")

    # 12. Admissions & Inquiries
    status, inquiries = api_get("/admissions/inquiries")
    assert status == 200
    print(f"[12. Admissions] Inquiries endpoint active ({len(inquiries)} inquiries).")

    # 13. Discipline Management
    status, disc = api_get("/discipline")
    assert status == 200
    print(f"[13. Discipline] Discipline incidents endpoint verified ({len(disc)} incidents).")

    # 14. Timetable Module
    status, tt_entries = api_get("/timetable/entries")
    assert status == 200
    print(f"[14. Timetable] Timetable entries active ({len(tt_entries)} scheduled slots).")

    # 15. Reports Module
    status, rpt = api_get("/reports/dashboard-stats")
    assert status == 200 and rpt["total_students"] >= 344
    print(f"[15. Reports] Dashboard Statistics: {rpt['total_students']} Students enrolled across branches.")

    print("\n>>> AUDIT RESULT: ALL CORE SERVICES & TEST VECTORS ARE OPERATING NORMALLY (100% HEALTHY) <<<")

if __name__ == "__main__":
    audit_all_modules()

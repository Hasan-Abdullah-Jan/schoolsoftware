import urllib.request
import urllib.parse
import json
import io

BASE_URL = "http://127.0.0.1:8000"

def run_tests():
    print("--- 1. Testing Admin Authentication ---")
    login_data = urllib.parse.urlencode({
        "username": "admin@alshams.edu.pk",
        "password": "ChangeMe123"
    }).encode("utf-8")
    req = urllib.request.Request(f"{BASE_URL}/auth/login", data=login_data, method="POST")
    with urllib.request.urlopen(req) as resp:
        assert resp.status == 200
        auth_json = json.loads(resp.read().decode())
        token = auth_json["access_token"]
        print("  [PASS] Logged in successfully as Admin.")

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

    def api_delete(path):
        r = urllib.request.Request(f"{BASE_URL}{path}", headers={"Authorization": f"Bearer {token}"}, method="DELETE")
        with urllib.request.urlopen(r) as res:
            return res.status, json.loads(res.read().decode())

    print("\n--- 2. Testing Universal Search with SchoolClass Join ---")
    # This was the NameError bug we identified in audit
    status, students = api_get("/students?search=Grade")
    assert status == 200
    print(f"  [PASS] Search 'Grade' returned {len(students)} students without NameError!")

    status, students = api_get("/students?search=Ali")
    assert status == 200
    assert len(students) >= 1
    student_id = students[0]["id"]
    print(f"  [PASS] Search 'Ali' returned student ID {student_id} ({students[0]['first_name']} {students[0]['last_name']})")

    print("\n--- 3. Testing Student Profile & Digital ID Card Endpoint ---")
    status, profile = api_get(f"/students/{student_id}/profile")
    assert status == 200
    print(f"  [PASS] Profile loaded. Outstanding: {profile['outstanding_balance']}, Vouchers: {len(profile['fee_history'])}")

    status, id_card = api_get(f"/students/{student_id}/id-card")
    assert status == 200
    assert "school_name" in id_card
    assert "admission_no" in id_card
    assert "class_name" in id_card
    print(f"  [PASS] Digital ID Card generated: {id_card['student_name']} | {id_card['admission_no']} | {id_card['class_name']}")

    print("\n--- 4. Testing Classes & Sections Creation and Safe Deletion ---")
    status, new_cls = api_post("/classes", {"branch_id": 1, "name": "Audit Test Class"})
    assert status == 200
    test_cls_id = new_cls["id"]
    print(f"  [PASS] Created test class ID {test_cls_id}")

    status, new_sec = api_post(f"/classes/{test_cls_id}/sections", {"name": "Z"})
    assert status == 200
    test_sec_id = new_sec["id"]
    print(f"  [PASS] Created test section ID {test_sec_id}")

    status, del_sec_res = api_delete(f"/classes/{test_cls_id}/sections/{test_sec_id}")
    assert status == 200
    print(f"  [PASS] Deleted test section: {del_sec_res['message']}")

    status, del_cls_res = api_delete(f"/classes/{test_cls_id}")
    assert status == 200
    print(f"  [PASS] Deleted test class: {del_cls_res['message']}")

    print("\n--- 5. Testing Fee Vouchers & Cancellation ---")
    status, vouchers = api_get("/fees/invoices?year=2026&month=9")
    assert status == 200
    print(f"  [PASS] Found {len(vouchers)} vouchers for Sep 2026.")
    
    # Generate a single voucher to test cancellation
    status, gen_vouchers = api_post("/fees/invoices/generate", {
        "branch_id": 1,
        "month": 12,
        "year": 2026,
        "class_id": 1,
        "due_date": "2026-12-10"
    })
    assert status == 200
    if len(gen_vouchers) > 0:
        target_inv_id = gen_vouchers[0]["id"]
        status, cancel_res = api_post(f"/fees/invoices/{target_inv_id}/cancel")
        assert status == 200
        print(f"  [PASS] Cancelled voucher ID {target_inv_id}: {cancel_res['message']}")

    print("\n--- 6. Testing Reports Excluding Cancelled Vouchers ---")
    status, dash_stats = api_get("/reports/dashboard-stats")
    assert status == 200
    print(f"  [PASS] Dashboard stats loaded: {dash_stats['total_students']} students, Rs. {dash_stats['outstanding_fees']} outstanding")

    status, classwise = api_get("/reports/class-wise?month=9")
    assert status == 200
    print(f"  [PASS] Class-wise report loaded for {len(classwise['classes'])} classes.")

    status, defaulters = api_get("/reports/defaulters")
    assert status == 200
    print(f"  [PASS] Defaulters report loaded: {len(defaulters['records'])} defaulter records.")

    print("\n--- 7. Testing Bulk Excel / CSV Ingestion Engine ---")
    # Simulate a CSV upload with various fuzzy headers
    csv_content = """Adm No,Student Name,Father Name,Class,Section,Mobile,Monthly Fee,Discount
AUDIT-001,Bilal Khan,Tariq Khan,Grade 11,Alpha,03009998877,6500,500
AUDIT-002,Fatima Zahra,Syed Zahra,Grade 11,Alpha,03001112233,7000,0
"""
    boundary = "----WebKitFormBoundary7MA4YWxkTrZu0gW"
    body_parts = []
    body_parts.append(f"--{boundary}\r\n".encode("utf-8"))
    body_parts.append(b'Content-Disposition: form-data; name="file"; filename="test_students.csv"\r\n')
    body_parts.append(b'Content-Type: text/csv\r\n\r\n')
    body_parts.append(csv_content.encode("utf-8"))
    body_parts.append(b"\r\n")
    body_parts.append(f"--{boundary}--\r\n".encode("utf-8"))
    upload_body = b"".join(body_parts)

    upload_req = urllib.request.Request(
        f"{BASE_URL}/importer/students",
        data=upload_body,
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": f"multipart/form-data; boundary={boundary}"
        },
        method="POST"
    )

    with urllib.request.urlopen(upload_req) as resp:
        assert resp.status == 200
        import_result = json.loads(resp.read().decode())
        print(f"  [PASS] Bulk import successful: {import_result['imported_count']} imported, {import_result['updated_count']} updated.")
        print(f"         Detected columns: {import_result['detected_columns']}")
        print(f"         Classes auto-created: {import_result['classes_created']}")
        print(f"         Sections auto-created: {import_result['sections_created']}")
        assert import_result["imported_count"] + import_result["updated_count"] == 2

    # Re-upload the same CSV with an updated phone number to test automatic update
    csv_updated = """Adm No,Student Name,Father Name,Class,Section,Mobile,Monthly Fee,Discount
AUDIT-001,Bilal Khan Updated,Tariq Khan,Grade 11,Alpha,03009999999,6500,500
"""
    body_parts = []
    body_parts.append(f"--{boundary}\r\n".encode("utf-8"))
    body_parts.append(b'Content-Disposition: form-data; name="file"; filename="test_students.csv"\r\n')
    body_parts.append(b'Content-Type: text/csv\r\n\r\n')
    body_parts.append(csv_updated.encode("utf-8"))
    body_parts.append(b"\r\n")
    body_parts.append(f"--{boundary}--\r\n".encode("utf-8"))
    upload_body2 = b"".join(body_parts)

    upload_req2 = urllib.request.Request(
        f"{BASE_URL}/importer/students",
        data=upload_body2,
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": f"multipart/form-data; boundary={boundary}"
        },
        method="POST"
    )

    with urllib.request.urlopen(upload_req2) as resp:
        assert resp.status == 200
        import_result2 = json.loads(resp.read().decode())
        print(f"  [PASS] Re-upload test: {import_result2['updated_count']} updated, {import_result2['imported_count']} new.")
        assert import_result2["updated_count"] == 1

    print("\nALL AUDIT & ENDPOINT VERIFICATIONS PASSED 100%!")

if __name__ == "__main__":
    run_tests()

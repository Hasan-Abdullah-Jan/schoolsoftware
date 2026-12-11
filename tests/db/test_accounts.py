"""Phase 3/4: sign-up → pending → approval, enforced inside the database.
Each call runs exactly like the backend runs it: as role app_backend with the verified
JWT claims set for the transaction (that is how auth.uid() knows who is calling)."""
import json
import uuid

import pytest

SUPER = "a1111111-0000-0000-0000-000000000001"
PRINCIPAL = "a1111111-0000-0000-0000-000000000002"
TEACHER = "a1111111-0000-0000-0000-000000000003"
STUDENT = "a1111111-0000-0000-0000-000000000004"
GOOGLE = "a1111111-0000-0000-0000-000000000005"
INTRUDER = "a1111111-0000-0000-0000-000000000006"


def signup(db, uid, email, meta, confirmed=True, provider="email"):
    db.psql(f"""insert into auth.users (id, email, raw_user_meta_data, raw_app_meta_data, email_confirmed_at)
                values ('{uid}', '{email}', '{json.dumps(meta)}'::jsonb, '{json.dumps({"provider": provider})}'::jsonb,
                        {"now()" if confirmed else "null"})""")


def as_user(db, uid, sql, ok=True):
    """Run SQL as the backend role on behalf of the user `uid` (None = no signed-in user)."""
    claims = json.dumps({"sub": uid, "role": "authenticated"}) if uid else "{}"
    full = f"set role app_backend; select set_config('request.jwt.claims', '{claims}', true); {sql}"
    if ok:
        return db.q(full).split("\n")[-1]
    return db.fails(full)


def req_id(db, uid):
    return db.q(f"select id from public.registration_requests where user_id = '{uid}' order by created_at desc limit 1")


@pytest.fixture(scope="module")
def acc(db):
    db.psql("delete from public.registration_requests; delete from public.user_roles; delete from public.notifications")
    return db


def test_signup_creates_pending_profile_and_ignores_role_injection(acc):
    signup(acc, STUDENT, "student@example.com", {
        "full_name": "Ali Hassan", "username": "Ali.Hassan2", "requested_role": "student", "admission_no": "2026-0001",
        # an attacker adds these to the sign-up call — they must have no effect
        "role": "super_admin", "status": "active", "roles": ["principal"]})
    row = acc.q(f"select username, status, full_name from public.profiles where id = '{STUDENT}'")
    assert row == "ali.hassan2|pending|Ali Hassan"
    assert acc.q(f"select count(*) from public.user_roles where user_id = '{STUDENT}'") == "0"
    assert acc.q(f"select requested_role || ':' || admission_no || ':' || status from public.registration_requests where user_id = '{STUDENT}'") \
        == "student:2026-0001:pending"


def test_requested_role_cannot_be_admin(acc):
    signup(acc, INTRUDER, "intruder@example.com", {"full_name": "Eve", "requested_role": "super_admin"})
    assert acc.q(f"select status from public.profiles where id = '{INTRUDER}'") == "pending"
    assert acc.q(f"select count(*) from public.registration_requests where user_id = '{INTRUDER}'") == "0"
    assert "Choose student or teacher" in as_user(acc, INTRUDER,
        "select private.submit_registration('principal', 'Eve', '', '', '')", ok=False)


def test_google_signup_then_completes_details(acc):
    signup(acc, GOOGLE, "sara.imran@gmail.com", {"name": "Sara Imran", "email": "sara.imran@gmail.com"}, provider="google")
    assert acc.q(f"select username || ':' || status from public.profiles where id = '{GOOGLE}'") == "sara.imran:pending"
    assert acc.q(f"select count(*) from public.registration_requests where user_id = '{GOOGLE}'") == "0"
    me = json.loads(as_user(acc, GOOGLE, "select private.submit_registration('teacher', 'Sara Imran', '', 'EMP-017', 'Science')"))
    assert me["request"]["status"] == "pending" and me["request"]["employee_no"] == "EMP-017"
    assert "already have a request" in as_user(acc, GOOGLE,
        "select private.submit_registration('teacher', 'Sara Imran', '', 'EMP-017', '')", ok=False)


def test_duplicate_usernames_never_collide(acc):
    a, b = str(uuid.uuid4()), str(uuid.uuid4())
    signup(acc, a, "x1@example.com", {"username": "samename", "full_name": "One"})
    signup(acc, b, "x2@example.com", {"username": "SameName", "full_name": "Two"})
    names = acc.q(f"select string_agg(username, ',' order by created_at) from public.profiles where id in ('{a}', '{b}')").split(",")
    assert names[0] == "samename" and names[1].startswith("samename") and names[1] != "samename"
    assert as_user(acc, None, "select private.username_available('samename')") == "f"
    assert as_user(acc, None, "select private.username_available('brand.new')") == "t"
    assert as_user(acc, None, "select private.username_available('No Spaces!')") == "f"


def test_browsers_cannot_call_account_functions_or_read_tables(acc):
    for role in ("anon", "authenticated"):
        for fn in ("private.account_me()", "private.email_for_username('ali.hassan2')",
                   f"private.approve_registration('{uuid.uuid4()}', 'principal')", "private.bootstrap_super_admin('x@y.z')"):
            assert "permission denied" in acc.fails(f"set role {role}; select {fn}")
    # even the backend role has no direct table access — only the checked functions
    assert "permission denied" in acc.fails("set role app_backend; select * from public.profiles")
    assert "permission denied" in acc.fails("set role app_backend; update public.user_roles set role = 'super_admin'")
    assert "permission denied" in acc.fails("set role app_backend; select private.bootstrap_super_admin('a@b.c')")


def test_pending_user_cannot_administer(acc):
    assert "Only an active administrator" in as_user(acc, STUDENT, "select private.admin_list_registrations('pending')", ok=False)
    assert "Only an active administrator" in as_user(acc, STUDENT,
        f"select private.approve_registration('{req_id(acc, STUDENT)}', 'student', '2026-0001')", ok=False)


def test_bootstrap_first_super_admin_once(acc):
    signup(acc, SUPER, "owner@school.pk", {"full_name": "Owner"}, confirmed=False)
    assert "not confirmed" in acc.fails("select private.bootstrap_super_admin('owner@school.pk')")
    acc.psql(f"update auth.users set email_confirmed_at = now() where id = '{SUPER}'")
    assert "Super admin ready" in acc.q("select private.bootstrap_super_admin('OWNER@school.pk')")
    assert acc.q(f"select status from public.profiles where id = '{SUPER}'") == "active"
    assert acc.q(f"select role from public.user_roles where user_id = '{SUPER}'") == "super_admin"
    assert "already exists" in acc.fails("select private.bootstrap_super_admin('intruder@example.com')")


def test_super_admin_approves_and_user_is_notified(acc):
    as_user(acc, SUPER, f"select private.approve_registration('{req_id(acc, STUDENT)}', 'student', '2026-0001', null, 'Welcome')")
    me = json.loads(as_user(acc, STUDENT, "select private.account_me()"))
    assert me["status"] == "active" and me["roles"] == ["student"] and me["person_ref"] == "2026-0001"
    assert acc.q(f"select title from public.notifications where user_id = '{STUDENT}'") == "Your account is approved"
    assert "already approved" in as_user(acc, SUPER,
        f"select private.approve_registration('{req_id(acc, STUDENT)}', 'teacher')", ok=False)
    assert acc.q(f"select count(*) from public.audit_logs where action = 'approve' and entity_id = '{STUDENT}'") == "1"


def test_students_need_an_admission_number(acc):
    signup(acc, TEACHER, "teacher@example.com", {"full_name": "Ayesha Khan", "requested_role": "student"})
    assert "admission number" in as_user(acc, SUPER,
        f"select private.approve_registration('{req_id(acc, TEACHER)}', 'student', '')", ok=False)
    # the admin decides the real role: approve this request as a teacher instead
    as_user(acc, SUPER, f"select private.approve_registration('{req_id(acc, TEACHER)}', 'teacher', 'EMP-003')")
    assert acc.q(f"select role from public.user_roles where user_id = '{TEACHER}'") == "teacher"


def test_principal_limits(acc):
    signup(acc, PRINCIPAL, "principal@example.com", {"full_name": "Nasreen Akhtar", "requested_role": "teacher"})
    as_user(acc, SUPER, f"select private.approve_registration('{req_id(acc, PRINCIPAL)}', 'principal')")
    # a principal can't create principals, touch super admins, or promote anyone to principal
    other = str(uuid.uuid4())
    signup(acc, other, "next@example.com", {"full_name": "Next Person", "requested_role": "teacher"})
    assert "Only a super admin" in as_user(acc, PRINCIPAL,
        f"select private.approve_registration('{req_id(acc, other)}', 'principal')", ok=False)
    assert "Only a super admin" in as_user(acc, PRINCIPAL,
        f"select private.set_account_status('{SUPER}', 'suspended', 'x')", ok=False)
    assert "Only a super admin" in as_user(acc, PRINCIPAL,
        f"select private.set_account_roles('{TEACHER}', array['principal']::public.app_role[])", ok=False)
    # …but can run the school's normal accounts
    as_user(acc, PRINCIPAL, f"select private.approve_registration('{req_id(acc, other)}', 'accountant')")
    as_user(acc, PRINCIPAL, f"select private.set_account_status('{TEACHER}', 'suspended', 'Left the school')")
    assert acc.q(f"select status from public.profiles where id = '{TEACHER}'") == "suspended"
    as_user(acc, PRINCIPAL, f"select private.set_account_status('{TEACHER}', 'active', 'Back')")


def test_nobody_changes_their_own_account(acc):
    for uid in (SUPER, PRINCIPAL):
        assert "your own account" in as_user(acc, uid,
            f"select private.set_account_roles('{uid}', array['super_admin']::public.app_role[])", ok=False)
        assert "your own account" in as_user(acc, uid, f"select private.set_account_status('{uid}', 'suspended')", ok=False)


def test_reject_and_reapply(acc):
    as_user(acc, SUPER, f"select private.reject_registration('{req_id(acc, GOOGLE)}', 'Employee number not found')")
    me = json.loads(as_user(acc, GOOGLE, "select private.account_me()"))
    assert me["status"] == "rejected" and me["request"]["decision_note"] == "Employee number not found"
    assert "Only an active administrator" in as_user(acc, GOOGLE, "select private.admin_list_accounts('', 'all')", ok=False)
    me = json.loads(as_user(acc, GOOGLE, "select private.submit_registration('teacher', 'Sara Imran', '', 'EMP-018', 'Corrected')"))
    assert me["status"] == "pending"


def test_suspended_user_is_blocked_from_reapplying(acc):
    as_user(acc, SUPER, f"select private.set_account_status('{STUDENT}', 'suspended', 'Fee dispute')")
    assert "suspended" in as_user(acc, STUDENT, "select private.submit_registration('student', 'Ali', '', '', '')", ok=False)
    as_user(acc, SUPER, f"select private.set_account_status('{STUDENT}', 'active', '')")


def test_admin_lists_and_username_lookup(acc):
    regs = json.loads(as_user(acc, SUPER, "select private.admin_list_registrations('all')"))
    assert any(r["provider"] == "google" for r in regs) and all("email" in r for r in regs)
    accounts = json.loads(as_user(acc, PRINCIPAL, "select private.admin_list_accounts('ayesha', 'all')"))
    assert [a["username"] for a in accounts] and accounts[0]["roles"] == ["teacher"]
    assert as_user(acc, None, "select private.email_for_username('ALI.HASSAN2')") == "student@example.com"


def test_login_throttle(acc):
    keys = "array['u:ali.hassan2', 'ip:10.0.0.9']"
    assert as_user(acc, None, f"select private.login_blocked({keys}, 3, 15)") == "f"
    for _ in range(3):
        as_user(acc, None, f"select private.login_failed({keys})")
    assert as_user(acc, None, f"select private.login_blocked({keys}, 3, 15)") == "t"
    as_user(acc, None, "select private.login_succeeded('u:ali.hassan2')")
    assert as_user(acc, None, "select private.login_blocked(array['u:ali.hassan2'], 3, 15)") == "f"

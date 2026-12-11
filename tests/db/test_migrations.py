"""Phase 2: the Supabase migrations apply cleanly, lock everything down, and enforce
the data rules (history per academic year, no double-booking, no double-billing…)."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
import build_supabase_bundle  # noqa: E402

REQUIRED = ["school_settings", "profiles", "user_roles", "registration_requests", "students", "teachers", "classes",
            "sections", "subjects", "teacher_assignments", "student_enrollments", "attendance", "timetable", "exams",
            "marks", "assignments", "assignment_submissions", "announcements", "notifications", "audit_logs"]
KEPT = ["campuses", "academic_years", "class_subjects", "periods", "staff", "guardians", "student_notes", "documents",
        "applications", "staff_attendance", "leave_requests", "events", "exam_subjects", "exam_remarks", "fee_heads",
        "invoices", "invoice_lines", "payments", "account_heads", "payslips", "expenses", "other_income",
        "cash_transfers", "certificates", "announcement_reads", "document_counters", "sync_operations", "login_attempts"]

U1, U2 = "11111111-1111-1111-1111-111111111111", "22222222-2222-2222-2222-222222222222"
SEED = f"""
insert into public.campuses (id, name, code) values ('a0000000-0000-0000-0000-000000000001', 'Main', 'MAIN');
insert into public.academic_years (id, name, start_date, end_date, is_current) values
  ('b0000000-0000-0000-0000-000000000001', '2026-27', '2026-04-01', '2027-03-31', true);
insert into public.classes (id, campus_id, name, level, tuition_fee) values
  ('c0000000-0000-0000-0000-000000000001', 'a0000000-0000-0000-0000-000000000001', 'Grade 5', 6, 5000);
insert into public.sections (id, class_id, name) values
  ('d0000000-0000-0000-0000-000000000001', 'c0000000-0000-0000-0000-000000000001', 'A'),
  ('d0000000-0000-0000-0000-000000000002', 'c0000000-0000-0000-0000-000000000001', 'B');
insert into public.subjects (id, name) values ('e0000000-0000-0000-0000-000000000001', 'Mathematics');
insert into public.periods (number, label, starts_at, ends_at) values (1, 'Period 1', '08:00', '08:40');
insert into public.staff (id, employee_no, name, is_teaching) values
  ('f0000000-0000-0000-0000-000000000001', 'EMP-001', 'Ayesha Khan', true),
  ('f0000000-0000-0000-0000-000000000002', 'EMP-002', 'Javed Iqbal', false);
insert into public.students (id, admission_no, name) values
  ('10000000-0000-0000-0000-000000000001', '2026-0001', 'Ali Hassan'),
  ('10000000-0000-0000-0000-000000000002', '2026-0002', 'Sara Imran');
insert into public.student_enrollments (student_id, academic_year_id, section_id, roll_no) values
  ('10000000-0000-0000-0000-000000000001', 'b0000000-0000-0000-0000-000000000001', 'd0000000-0000-0000-0000-000000000001', 1),
  ('10000000-0000-0000-0000-000000000002', 'b0000000-0000-0000-0000-000000000001', 'd0000000-0000-0000-0000-000000000002', 1);
insert into public.timetable (academic_year_id, section_id, day_of_week, period_number, subject_id, staff_id) values
  ('b0000000-0000-0000-0000-000000000001', 'd0000000-0000-0000-0000-000000000001', 0, 1,
   'e0000000-0000-0000-0000-000000000001', 'f0000000-0000-0000-0000-000000000001');
insert into public.exams (id, academic_year_id, name) values
  ('20000000-0000-0000-0000-000000000001', 'b0000000-0000-0000-0000-000000000001', 'Mid Term');
insert into public.exam_subjects (exam_id, class_id, subject_id, max_marks) values
  ('20000000-0000-0000-0000-000000000001', 'c0000000-0000-0000-0000-000000000001', 'e0000000-0000-0000-0000-000000000001', 100);
insert into public.invoices (number, student_id, period, title, due_date, total) values
  ('INV-000001', '10000000-0000-0000-0000-000000000001', '2026-12', 'Fee for December 2026', '2026-12-10', 5000);
-- the sign-up trigger (migration 0008) creates the profiles
insert into auth.users (id, email, raw_user_meta_data) values
  ('{U1}', 'one@example.com', '{{"username": "ali.hassan", "full_name": "Ali Hassan"}}'),
  ('{U2}', 'two@example.com', '{{}}');
insert into public.audit_logs (action, entity, summary) values ('setup', 'school', 'test');
"""


def _seed(db):
    if db.q("select count(*) from public.campuses") == "0":
        db.psql(SEED)


def test_required_and_existing_tables_present(db):
    have = set(db.q("select table_name from information_schema.tables where table_schema = 'public'").split("\n"))
    missing = [t for t in REQUIRED + KEPT if t not in have]
    assert not missing, f"missing tables: {missing}"


def test_primary_keys_are_uuid(db):
    rows = db.q("""select c.relname from pg_constraint k join pg_class c on c.oid = k.conrelid
                   join pg_namespace n on n.oid = c.relnamespace
                   join pg_attribute a on a.attrelid = c.oid and a.attnum = k.conkey[1]
                   where n.nspname = 'public' and k.contype = 'p' and array_length(k.conkey, 1) = 1
                     and format_type(a.atttypid, a.atttypmod) <> 'uuid'""")
    # natural keys allowed: counter names
    assert rows.split("\n") == ["document_counters"], rows


def test_every_table_locked_down_for_browser_roles(db):
    no_rls = db.q("""select c.relname from pg_class c join pg_namespace n on n.oid = c.relnamespace
                     where n.nspname = 'public' and c.relkind = 'r' and not c.relrowsecurity""")
    assert no_rls == "", f"tables without RLS: {no_rls}"
    granted = db.q("""select table_name || ':' || grantee || ':' || privilege_type from information_schema.role_table_grants
                      where table_schema = 'public' and grantee in ('anon', 'authenticated', 'PUBLIC')""")
    assert granted == "", f"browser roles still have privileges: {granted}"


def test_anon_and_signed_in_users_cannot_read_or_write(db):
    _seed(db)
    for role in ("anon", "authenticated"):
        for sql in ("select count(*) from public.students", "select count(*) from public.profiles",
                    "select count(*) from public.teachers", "select count(*) from public.marks",
                    f"update public.profiles set status = 'active' where id = '{U1}'",
                    f"insert into public.user_roles (user_id, role) values ('{U1}', 'super_admin')"):
            err = db.fails(f"set role {role}; {sql}")
            assert "permission denied" in err, err
        assert "permission denied" in db.fails(f"set role {role}; select private.next_number('X')")


def test_tables_created_later_also_start_locked(db):
    db.psql("create table public.zz_future (id int)")
    try:
        assert "permission denied" in db.fails("set role anon; select * from public.zz_future")
    finally:
        db.psql("drop table public.zz_future")


def test_server_role_still_works(db):
    _seed(db)
    assert int(db.q("set role service_role; select count(*) from public.students")) >= 2


def test_academic_year_rules(db):
    _seed(db)
    assert "academic_years_no_overlap" in db.fails(
        "insert into public.academic_years (name, start_date, end_date) values ('2026-28', '2027-01-01', '2027-12-31')")
    assert "academic_years_one_current" in db.fails(
        "insert into public.academic_years (name, start_date, end_date, is_current) values ('2027-28', '2027-04-01', '2028-03-31', true)")


def test_enrollment_history_is_kept(db):
    _seed(db)
    y2 = "b0000000-0000-0000-0000-000000000002"
    db.psql(f"""insert into public.academic_years (id, name, start_date, end_date) values ('{y2}', '2027-28', '2027-04-01', '2028-03-31');
               insert into public.student_enrollments (student_id, academic_year_id, section_id, roll_no)
               values ('10000000-0000-0000-0000-000000000001', '{y2}', 'd0000000-0000-0000-0000-000000000002', 1)""")
    assert db.q("select count(*) from public.student_enrollments where student_id = '10000000-0000-0000-0000-000000000001'") == "2"
    assert "duplicate key" in db.fails(f"""insert into public.student_enrollments (student_id, academic_year_id, section_id)
        values ('10000000-0000-0000-0000-000000000001', '{y2}', 'd0000000-0000-0000-0000-000000000001')""")
    db.psql(f"delete from public.student_enrollments where academic_year_id = '{y2}'; delete from public.academic_years where id = '{y2}'")


def test_no_teacher_double_booking(db):
    _seed(db)
    err = db.fails("""insert into public.timetable (academic_year_id, section_id, day_of_week, period_number, subject_id, staff_id)
        values ('b0000000-0000-0000-0000-000000000001', 'd0000000-0000-0000-0000-000000000002', 0, 1,
                'e0000000-0000-0000-0000-000000000001', 'f0000000-0000-0000-0000-000000000001')""")
    assert "timetable_no_teacher_clash" in err


def test_attendance_once_per_day_and_idempotent_ops(db):
    _seed(db)
    op = "30000000-0000-0000-0000-000000000001"
    db.psql(f"""insert into public.attendance (student_id, section_id, attended_on, status, client_op_id)
                values ('10000000-0000-0000-0000-000000000001', 'd0000000-0000-0000-0000-000000000001', '2026-12-01', 'P', '{op}')""")
    assert "duplicate key" in db.fails("""insert into public.attendance (student_id, section_id, attended_on, status)
        values ('10000000-0000-0000-0000-000000000001', 'd0000000-0000-0000-0000-000000000001', '2026-12-01', 'A')""")
    assert "violates check constraint" in db.fails("""insert into public.attendance (student_id, section_id, attended_on, status)
        values ('10000000-0000-0000-0000-000000000002', 'd0000000-0000-0000-0000-000000000002', '2026-12-01', 'X')""")


def test_marks_rules(db):
    _seed(db)
    ins = """insert into public.marks (exam_id, student_id, subject_id, obtained) values
             ('20000000-0000-0000-0000-000000000001', '10000000-0000-0000-0000-000000000001', 'e0000000-0000-0000-0000-000000000001', {})"""
    assert "above the total" in db.fails(ins.format(101))
    db.psql(ins.format(88))
    db.psql("update public.exams set published = true, published_at = now() where id = '20000000-0000-0000-0000-000000000001'")
    assert "published" in db.fails("update public.marks set obtained = 90")
    db.psql("update public.exams set published = false, published_at = null where id = '20000000-0000-0000-0000-000000000001'")


def test_fee_rules(db):
    _seed(db)
    assert "invoices_one_per_month" in db.fails("""insert into public.invoices (number, student_id, period, title, due_date, total)
        values ('INV-000099', '10000000-0000-0000-0000-000000000001', '2026-12', 'Again', '2026-12-10', 5000)""")
    assert "violates check constraint" in db.fails("update public.invoices set paid = 6000 where number = 'INV-000001'")
    assert "violates check constraint" in db.fails("""insert into public.invoices (number, student_id, period, title, due_date)
        values ('INV-000098', '10000000-0000-0000-0000-000000000001', '2026-13', 'Bad month', '2026-12-10')""")
    first = db.q("select private.next_number('RCT')")
    second = db.q("select private.next_number('RCT')")
    assert (first, second) == ("RCT-000001", "RCT-000002")


def test_audit_log_is_append_only(db):
    _seed(db)
    assert "append-only" in db.fails("update public.audit_logs set summary = 'rewritten'")
    assert "append-only" in db.fails("delete from public.audit_logs")


def test_accounts_rules(db):
    _seed(db)
    assert "violates check constraint" in db.fails(f"update public.profiles set username = 'Has Space' where id = '{U2}'")
    assert "profiles_username_unique" in db.fails(f"update public.profiles set username = 'ali.hassan' where id = '{U2}'")
    assert db.q(f"select status from public.profiles where id = '{U1}'") == "pending"
    db.psql(f"insert into public.registration_requests (user_id, requested_role, full_name) values ('{U1}', 'student', 'Ali Hassan')")
    assert "registration_one_pending" in db.fails(
        f"insert into public.registration_requests (user_id, requested_role, full_name) values ('{U1}', 'teacher', 'Ali Hassan')")
    assert "invalid input value" in db.fails(f"insert into public.user_roles (user_id, role) values ('{U1}', 'god')")


def test_teachers_view_has_no_duplicates(db):
    _seed(db)
    assert db.q("select string_agg(name, ',') from public.teachers") == "Ayesha Khan"


def test_documents_need_exactly_one_owner(db):
    _seed(db)
    assert "violates check constraint" in db.fails(
        "insert into public.documents (title, file_name, storage_path) values ('x', 'x.pdf', 'docs/x.pdf')")


def test_dashboard_bundle_is_current_and_all_or_nothing(pg):
    bundle = ROOT / "supabase" / "apply_all_migrations.sql"
    for path, text in build_supabase_bundle.outputs().items():
        assert path.read_text() == text, f"{path.name} is stale — run: python scripts/build_supabase_bundle.py"
    pg.fresh_db("bundle_check")
    pg.psql(file=ROOT / "supabase" / "tests" / "supabase_stub.sql", db="bundle_check")
    pg.psql(file=bundle, db="bundle_check", single_tx=False)
    count = "select count(*) from information_schema.tables where table_schema = 'public'"
    n = pg.psql(count, db="bundle_check").stdout.strip()
    assert int(n) >= len(REQUIRED + KEPT)
    # running it a second time must fail as a whole and change nothing
    r = pg.psql(file=bundle, db="bundle_check", single_tx=False, check=False)
    assert r.returncode != 0
    after = pg.psql(count, db="bundle_check").stdout.strip()
    assert after == n

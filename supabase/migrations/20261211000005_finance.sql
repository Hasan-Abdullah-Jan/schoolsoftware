-- ============================================================================
-- 0005 · Finance
-- Fee plan, vouchers (invoices), payments, expenses, other income, payroll,
-- cash book transfers, certificates and race-safe document numbering.
-- Money is whole rupees (integer). Nothing financial is ever deleted:
-- payments are voided, vouchers are cancelled.
-- ============================================================================

-- Race-safe running numbers: INV-000123, RCT-000045, SLC-0007, admission nos.
-- private.next_number() locks the counter row, so two cashiers can never get
-- the same receipt number.
create table public.document_counters (
  name       text primary key check (name ~ '^[A-Z0-9_-]{1,20}$'),
  last_value bigint not null default 0 check (last_value >= 0),
  updated_at timestamptz not null default now()
);

create or replace function private.next_number(p_name text, p_width integer default 6)
returns text
language plpgsql
set search_path = ''
as $$
declare
  v bigint;
begin
  insert into public.document_counters (name, last_value) values (p_name, 1)
  on conflict (name) do update set last_value = public.document_counters.last_value + 1, updated_at = now()
  returning last_value into v;
  return p_name || '-' || lpad(v::text, p_width, '0');
end;
$$;
revoke all on function private.next_number(text, integer) from public;

create table public.fee_heads (
  id         uuid primary key default gen_random_uuid(),
  name       text not null check (length(name) between 2 and 80),
  amount     integer not null check (amount > 0),
  frequency  text not null default 'monthly' check (frequency in ('monthly', 'once')),
  class_id   uuid references public.classes (id) on delete cascade,     -- null = all classes
  campus_id  uuid references public.campuses (id) on delete cascade,
  is_active  boolean not null default true,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);
create index fee_heads_class on public.fee_heads (class_id);

-- One voucher per student per month (period) is enforced by a unique index;
-- one-off vouchers (period null) are unrestricted. section_id is a snapshot.
create table public.invoices (
  id         uuid primary key default gen_random_uuid(),
  number     text not null unique,
  student_id uuid not null references public.students (id) on delete restrict,
  section_id uuid references public.sections (id) on delete set null,
  period     text check (period ~ '^\d{4}-(0[1-9]|1[0-2])$'),
  title      text not null check (length(title) between 2 and 120),
  issue_date date not null default current_date,
  due_date   date not null,
  total      integer not null default 0 check (total >= 0),
  paid       integer not null default 0 check (paid >= 0),
  cancelled  boolean not null default false,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  check (paid <= total),
  check (not cancelled or paid = 0)
);
create unique index invoices_one_per_month on public.invoices (student_id, period) where period is not null;
create index invoices_student on public.invoices (student_id, due_date);
create index invoices_period on public.invoices (period);
create index invoices_section on public.invoices (section_id);
create index invoices_open on public.invoices (due_date) where not cancelled and paid < total;

create table public.invoice_lines (
  id         uuid primary key default gen_random_uuid(),
  invoice_id uuid not null references public.invoices (id) on delete cascade,
  label      text not null check (length(label) between 1 and 100),
  amount     integer not null,                                         -- negative = discount
  created_at timestamptz not null default now()
);
create index invoice_lines_invoice on public.invoice_lines (invoice_id);

-- One receipt can cover several vouchers (one row per voucher, same receipt_no).
create table public.payments (
  id           uuid primary key default gen_random_uuid(),
  receipt_no   text not null,
  invoice_id   uuid not null references public.invoices (id) on delete restrict,
  student_id   uuid not null references public.students (id) on delete restrict,
  amount       integer not null check (amount > 0),
  method       text not null default 'Cash' check (method in ('Cash', 'Bank', 'JazzCash', 'Easypaisa', 'Raast', 'Cheque', 'Card')),
  reference    text not null default '' check (length(reference) <= 80),
  received_on  date not null default current_date,
  received_by  uuid references public.profiles (id) on delete set null,
  voided       boolean not null default false,
  void_reason  text not null default '',
  voided_by    uuid references public.profiles (id) on delete set null,
  created_at   timestamptz not null default now(),
  updated_at   timestamptz not null default now(),
  unique (receipt_no, invoice_id),
  check (not voided or length(void_reason) >= 3)
);
create index payments_receipt on public.payments (receipt_no);
create index payments_student on public.payments (student_id);
create index payments_invoice on public.payments (invoice_id);
create index payments_received_on on public.payments (received_on) where not voided;

create table public.account_heads (
  id         uuid primary key default gen_random_uuid(),
  name       text not null check (length(name) between 2 and 80),
  kind       text not null check (kind in ('expense', 'income')),
  is_active  boolean not null default true,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);
create unique index account_heads_unique on public.account_heads (kind, lower(name));

create table public.payslips (
  id             uuid primary key default gen_random_uuid(),
  staff_id       uuid not null references public.staff (id) on delete restrict,
  period         text not null check (period ~ '^\d{4}-(0[1-9]|1[0-2])$'),
  basic          integer not null default 0 check (basic >= 0),
  allowances     integer not null default 0 check (allowances >= 0),
  absent_days    numeric(4, 1) not null default 0 check (absent_days >= 0),
  deductions     integer not null default 0 check (deductions >= 0),
  deduction_note text not null default '',
  net            integer not null default 0 check (net >= 0),
  paid_on        date,
  method         text not null default '',
  created_at     timestamptz not null default now(),
  updated_at     timestamptz not null default now(),
  unique (staff_id, period)
);

create table public.expenses (
  id          uuid primary key default gen_random_uuid(),
  campus_id   uuid references public.campuses (id) on delete set null,
  head_id     uuid not null references public.account_heads (id) on delete restrict,
  spent_on    date not null default current_date,
  description text not null default '' check (length(description) <= 200),
  vendor      text not null default '',
  amount      integer not null check (amount > 0),
  method      text not null default 'Cash',
  payslip_id  uuid unique references public.payslips (id) on delete restrict,   -- salary payments link back
  recorded_by uuid references public.profiles (id) on delete set null,
  created_at  timestamptz not null default now(),
  updated_at  timestamptz not null default now()
);
create index expenses_spent_on on public.expenses (spent_on);
create index expenses_head on public.expenses (head_id);

create table public.other_income (
  id            uuid primary key default gen_random_uuid(),
  campus_id     uuid references public.campuses (id) on delete set null,
  head_id       uuid not null references public.account_heads (id) on delete restrict,
  received_on   date not null default current_date,
  description   text not null default '' check (length(description) <= 200),
  received_from text not null default '',
  amount        integer not null check (amount > 0),
  method        text not null default 'Cash',
  recorded_by   uuid references public.profiles (id) on delete set null,
  created_at    timestamptz not null default now(),
  updated_at    timestamptz not null default now()
);
create index other_income_received_on on public.other_income (received_on);

-- Cash deposited into / withdrawn from the bank (moves money; not income or expense).
create table public.cash_transfers (
  id          uuid primary key default gen_random_uuid(),
  campus_id   uuid references public.campuses (id) on delete set null,
  moved_on    date not null default current_date,
  kind        text not null default 'deposit' check (kind in ('deposit', 'withdrawal')),
  amount      integer not null check (amount > 0),
  note        text not null default '',
  recorded_by uuid references public.profiles (id) on delete set null,
  created_at  timestamptz not null default now(),
  updated_at  timestamptz not null default now()
);
create index cash_transfers_moved_on on public.cash_transfers (moved_on);

create table public.certificates (
  id         uuid primary key default gen_random_uuid(),
  number     text not null unique,
  student_id uuid not null references public.students (id) on delete restrict,
  kind       text not null check (kind in ('leaving', 'character', 'bonafide')),
  issued_on  date not null default current_date,
  details    jsonb not null default '{}'::jsonb,
  issued_by  uuid references public.profiles (id) on delete set null,
  created_at timestamptz not null default now()
);
create index certificates_student on public.certificates (student_id);

select private.lock_down(t) from unnest(array[
  'public.document_counters', 'public.fee_heads', 'public.invoices', 'public.invoice_lines', 'public.payments',
  'public.account_heads', 'public.payslips', 'public.expenses', 'public.other_income', 'public.cash_transfers',
  'public.certificates']::regclass[]) t;
select private.track_updates(t) from unnest(array[
  'public.document_counters', 'public.fee_heads', 'public.invoices', 'public.payments', 'public.account_heads',
  'public.payslips', 'public.expenses', 'public.other_income', 'public.cash_transfers']::regclass[]) t;

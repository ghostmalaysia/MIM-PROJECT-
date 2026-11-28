create extension if not exists pgcrypto;

create table if not exists public.mim_people (
    id bigint generated always as identity primary key,
    name text not null check (char_length(name) between 1 and 120),
    name_key text generated always as (lower(name)) stored unique,
    role text not null default '' check (char_length(role) <= 120),
    created_at timestamptz not null default now(),
    full_name text not null default '' check (char_length(full_name) <= 120),
    ic_no text not null default '' check (ic_no = '' or ic_no ~ '^[0-9]{6}-?[0-9]{2}-?[0-9]{4}$'),
    phone_no text not null default '' check (phone_no = '' or phone_no ~ '^[0-9+\-() ]{7,20}$'),
    email text not null default '' check (email = '' or email ~ '^[^@\s]+@[^@\s]+\.[^@\s]+$'),
    bank_name text not null default '' check (char_length(bank_name) <= 120),
    bank_account text not null default '' check (char_length(bank_account) <= 120),
    certificate_name text not null default '' check (char_length(certificate_name) <= 160),
    certificate_issued_at date,
    certificate_expires_at date,
    photo_file text not null default '' check (photo_file = '' or photo_file ~ '^[0-9]{1,10}\.(jpg|png|webp)$')
);

create table if not exists public.mim_profiles (
    id uuid primary key references auth.users (id) on delete cascade,
    username text not null unique check (username ~ '^[a-z0-9._-]{3,60}$'),
    role text not null check (role in ('admin', 'worker')),
    person_id bigint references public.mim_people (id) on delete set null,
    lang text not null default 'ms' check (lang in ('ms', 'en')),
    theme text not null default 'dark' check (theme in ('light', 'dark')),
    created_at timestamptz not null default now()
);

create table if not exists public.mim_attendance (
    id bigint generated always as identity primary key,
    person_id bigint not null references public.mim_people (id) on delete cascade,
    day date not null default current_date,
    check_in timestamp without time zone,
    check_out timestamp without time zone,
    note text not null default '' check (char_length(note) <= 500),
    unique (person_id, day),
    check (check_out is null or check_in is null or check_out >= check_in)
);

create index if not exists mim_attendance_person_day_idx on public.mim_attendance (person_id, day);
create index if not exists mim_attendance_day_idx on public.mim_attendance (day);

create table if not exists public.mim_salary (
    id bigint generated always as identity primary key,
    person_id bigint not null references public.mim_people (id) on delete cascade,
    currency text not null default 'MYR' check (char_length(currency) <= 8),
    salary_type text not null default 'monthly' check (salary_type in ('monthly', 'daily', 'hourly')),
    base_salary numeric not null default 0 check (base_salary >= 0),
    ot_rate_per_hour numeric not null default 0 check (ot_rate_per_hour >= 0),
    standard_hours_per_day numeric not null default 9 check (standard_hours_per_day >= 0),
    effective_from date not null default date '1900-01-01',
    note text not null default '' check (char_length(note) <= 500),
    unique (person_id, effective_from)
);

create table if not exists public.mim_ot (
    id bigint generated always as identity primary key,
    person_id bigint not null references public.mim_people (id) on delete cascade,
    day date not null default current_date,
    ot_hours numeric not null default 0 check (ot_hours >= 0),
    approved boolean not null default false,
    approved_by text not null default '' check (char_length(approved_by) <= 120),
    note text not null default '' check (char_length(note) <= 500),
    unique (person_id, day)
);

create table if not exists public.mim_consent (
    person_id bigint primary key references public.mim_people (id) on delete cascade,
    consent_gps boolean not null default false,
    consent_at timestamptz not null default now(),
    notice_version text not null default 'mim-attendence-gps-v1'
);

create table if not exists public.mim_location_logs (
    id bigint generated always as identity primary key,
    person_id bigint not null references public.mim_people (id) on delete cascade,
    occurred_at timestamp without time zone not null default localtimestamp,
    day date generated always as (occurred_at::date) stored,
    lat double precision not null check (lat between -90 and 90),
    lng double precision not null check (lng between -180 and 180),
    accuracy_m numeric not null default 0 check (accuracy_m >= 0),
    source text not null default 'browser_gps' check (char_length(source) <= 80),
    event text not null default 'periodic' check (event in ('clock_in', 'clock_out', 'periodic', 'manual', 'worker_ping')),
    note text not null default '' check (char_length(note) <= 500)
);

create index if not exists mim_location_person_day_idx on public.mim_location_logs (person_id, day, occurred_at);
create index if not exists mim_location_day_idx on public.mim_location_logs (day);

create table if not exists public.mim_passkeys (
    username text not null references public.mim_profiles (username) on delete cascade,
    credential_id text not null,
    public_key text not null,
    sign_count integer not null default 0 check (sign_count >= 0),
    created_at timestamptz not null default now(),
    unique (username, credential_id)
);

create table if not exists public.mim_retention (
    singleton boolean primary key default true check (singleton),
    location_logs_days integer not null default 30 check (location_logs_days >= 0),
    attendance_days integer not null default 3650 check (attendance_days >= 0),
    consent_days integer not null default 3650 check (consent_days >= 0),
    notes text not null default ''
);

insert into public.mim_retention (singleton) values (true) on conflict do nothing;

create or replace function public.mim_is_admin()
returns boolean language sql stable security definer set search_path = public as $$
    select exists (select 1 from public.mim_profiles p where p.id = auth.uid() and p.role = 'admin');
$$;

create or replace function public.mim_my_person_id()
returns bigint language sql stable security definer set search_path = public as $$
    select p.person_id from public.mim_profiles p where p.id = auth.uid();
$$;

create or replace function public.mim_my_username()
returns text language sql stable security definer set search_path = public as $$
    select p.username from public.mim_profiles p where p.id = auth.uid();
$$;

create or replace function public.mim_bootstrap_admin(p_username text)
returns void language plpgsql security definer set search_path = public as $$
begin
    if exists (select 1 from public.mim_profiles) then
        raise exception 'MIM: admin sudah wujud';
    end if;
    insert into public.mim_profiles (id, username, role)
    values (auth.uid(), lower(trim(p_username)), 'admin');
end;
$$;

create or replace function public.mim_set_prefs(p_lang text, p_theme text)
returns public.mim_profiles language plpgsql security definer set search_path = public as $$
declare
    result public.mim_profiles;
begin
    update public.mim_profiles
       set lang = case when p_lang in ('ms', 'en') then p_lang else lang end,
           theme = case when p_theme in ('light', 'dark') then p_theme else theme end
     where id = auth.uid()
    returning * into result;
    return result;
end;
$$;

create or replace function public.mim_auto_checkout(p_day date default current_date)
returns integer language plpgsql security definer set search_path = public as $$
declare
    changed integer;
begin
    if not public.mim_is_admin() then
        raise exception 'MIM: admin sahaja';
    end if;
    update public.mim_attendance
       set check_out = p_day + time '17:30:00',
           note = case when note = '' then '[auto checkout 17:30 auto_17_30]'
                       else note || chr(10) || '[auto checkout 17:30 auto_17_30]' end
     where day = p_day and check_in is not null and check_out is null;
    get diagnostics changed = row_count;
    return changed;
end;
$$;

create or replace function public.mim_payroll(
    p_from date default null,
    p_to date default null,
    p_person_id bigint default null
)
returns table (
    person_id bigint,
    name text,
    role text,
    currency text,
    salary_type text,
    period_from date,
    period_to date,
    days_present numeric,
    worked_hours numeric,
    base_salary numeric,
    base_pay numeric,
    approved_ot_hours numeric,
    ot_rate_per_hour numeric,
    ot_pay numeric,
    gross_pay numeric,
    suggested_ot_hours numeric,
    unapproved_ot_hours numeric,
    admin_review_required text,
    note text
)
language sql stable set search_path = public as $$
with prm as (
    select coalesce(p_from, date '1900-01-01') as f,
           coalesce(p_to, current_date) as t,
           p_person_id as pid
),
base as (
    select p.id as person_id,
           p.name,
           p.role,
           coalesce(s.currency, 'MYR') as currency,
           coalesce(s.salary_type, 'monthly') as salary_type,
           coalesce(s.base_salary, 0) as base_salary,
           coalesce(s.ot_rate_per_hour, 0) as ot_rate_per_hour,
           coalesce(s.note, '') as note,
           s.id as salary_id
      from public.mim_people p
      left join lateral (
          select s.* from public.mim_salary s
           where s.person_id = p.id and s.effective_from <= (select t from prm)
           order by s.effective_from desc, s.id desc
           limit 1
      ) s on true
     where (select pid from prm) is null or p.id = (select pid from prm)
),
att as (
    select a.person_id,
           count(*) filter (where a.check_in is not null)::numeric as days_present,
           coalesce(sum(case when a.check_in is not null and a.check_out is not null and a.check_out >= a.check_in
                             then extract(epoch from (a.check_out - a.check_in)) / 3600 else 0 end), 0)::numeric as worked_hours,
           coalesce(sum(case when a.check_in is not null and a.check_out is not null and a.check_out >= a.check_in
                             then greatest(0, extract(epoch from (a.check_out - (a.day + time '17:30:00'))) / 3600)
                             else 0 end), 0)::numeric as suggested_ot
      from public.mim_attendance a, prm
     where a.day between prm.f and prm.t
     group by a.person_id
),
ot as (
    select o.person_id,
           coalesce(sum(o.ot_hours), 0)::numeric as approved_ot_hours,
           coalesce(sum(case when not o.approved then o.ot_hours else 0 end), 0)::numeric as unapproved_ot_hours
      from public.mim_ot o, prm
     where o.day between prm.f and prm.t
     group by o.person_id
),
calc as (
    select b.*,
           coalesce(a.days_present, 0) as days_present,
           coalesce(a.worked_hours, 0) as worked_hours,
           coalesce(a.suggested_ot, 0) as suggested_ot_hours,
           coalesce(o.approved_ot_hours, 0) as approved_ot_hours,
           coalesce(o.unapproved_ot_hours, 0) as unapproved_ot_hours,
           case b.salary_type
               when 'daily' then round(b.base_salary * coalesce(a.days_present, 0), 2)
               when 'hourly' then round(b.base_salary * coalesce(a.worked_hours, 0), 2)
               else round(b.base_salary, 2)
           end as base_pay,
           round(coalesce(o.approved_ot_hours, 0) * b.ot_rate_per_hour, 2) as ot_pay,
           case
               when b.salary_id is null then 'YA - tiada rekod salary admin'
               when coalesce(o.unapproved_ot_hours, 0) > 0 then 'YA - OT belum diluluskan'
               when abs(coalesce(a.suggested_ot, 0) - coalesce(o.approved_ot_hours, 0)) > 0.01 then 'YA - cadangan OT != OT diluluskan; admin semak'
               else ''
           end as admin_review_required
      from base b
      left join att a on a.person_id = b.person_id
      left join ot o on o.person_id = b.person_id
)
select c.person_id,
       c.name,
       c.role,
       c.currency,
       c.salary_type,
       (select f from prm) as period_from,
       (select t from prm) as period_to,
       c.days_present,
       round(c.worked_hours, 2) as worked_hours,
       c.base_salary,
       c.base_pay,
       c.approved_ot_hours,
       c.ot_rate_per_hour,
       c.ot_pay,
       round(c.base_pay + c.ot_pay, 2) as gross_pay,
       round(c.suggested_ot_hours, 2) as suggested_ot_hours,
       c.unapproved_ot_hours,
       c.admin_review_required,
       c.note
  from calc c
 order by lower(c.name);
$$;

insert into storage.buckets (id, name, public)
values ('mim-photos', 'mim-photos', false)
on conflict (id) do nothing;

insert into storage.buckets (id, name, public)
values ('web', 'web', true)
on conflict (id) do update set public = true;

alter table public.mim_people enable row level security;
alter table public.mim_profiles enable row level security;
alter table public.mim_attendance enable row level security;
alter table public.mim_salary enable row level security;
alter table public.mim_ot enable row level security;
alter table public.mim_consent enable row level security;
alter table public.mim_location_logs enable row level security;
alter table public.mim_passkeys enable row level security;
alter table public.mim_retention enable row level security;

drop policy if exists mim_people_read on public.mim_people;
create policy mim_people_read on public.mim_people for select to authenticated
using (public.mim_is_admin() or id = public.mim_my_person_id());

drop policy if exists mim_people_write on public.mim_people;
create policy mim_people_write on public.mim_people for all to authenticated
using (public.mim_is_admin()) with check (public.mim_is_admin());

drop policy if exists mim_profiles_read on public.mim_profiles;
create policy mim_profiles_read on public.mim_profiles for select to authenticated
using (public.mim_is_admin() or id = auth.uid());

drop policy if exists mim_profiles_write on public.mim_profiles;
create policy mim_profiles_write on public.mim_profiles for all to authenticated
using (public.mim_is_admin()) with check (public.mim_is_admin());

drop policy if exists mim_attendance_read on public.mim_attendance;
create policy mim_attendance_read on public.mim_attendance for select to authenticated
using (public.mim_is_admin() or person_id = public.mim_my_person_id());

drop policy if exists mim_attendance_write on public.mim_attendance;
create policy mim_attendance_write on public.mim_attendance for all to authenticated
using (public.mim_is_admin() or person_id = public.mim_my_person_id())
with check (public.mim_is_admin() or person_id = public.mim_my_person_id());

drop policy if exists mim_attendance_delete on public.mim_attendance;
create policy mim_attendance_delete on public.mim_attendance for delete to authenticated
using (public.mim_is_admin());

drop policy if exists mim_salary_read on public.mim_salary;
create policy mim_salary_read on public.mim_salary for select to authenticated
using (public.mim_is_admin() or person_id = public.mim_my_person_id());

drop policy if exists mim_salary_write on public.mim_salary;
create policy mim_salary_write on public.mim_salary for all to authenticated
using (public.mim_is_admin()) with check (public.mim_is_admin());

drop policy if exists mim_ot_read on public.mim_ot;
create policy mim_ot_read on public.mim_ot for select to authenticated
using (public.mim_is_admin() or person_id = public.mim_my_person_id());

drop policy if exists mim_ot_write on public.mim_ot;
create policy mim_ot_write on public.mim_ot for all to authenticated
using (public.mim_is_admin()) with check (public.mim_is_admin());

drop policy if exists mim_consent_read on public.mim_consent;
create policy mim_consent_read on public.mim_consent for select to authenticated
using (public.mim_is_admin() or person_id = public.mim_my_person_id());

drop policy if exists mim_consent_write on public.mim_consent;
create policy mim_consent_write on public.mim_consent for all to authenticated
using (public.mim_is_admin() or person_id = public.mim_my_person_id())
with check (public.mim_is_admin() or person_id = public.mim_my_person_id());

drop policy if exists mim_location_read on public.mim_location_logs;
create policy mim_location_read on public.mim_location_logs for select to authenticated
using (public.mim_is_admin() or person_id = public.mim_my_person_id());

drop policy if exists mim_location_insert on public.mim_location_logs;
create policy mim_location_insert on public.mim_location_logs for insert to authenticated
with check (
    (public.mim_is_admin() or person_id = public.mim_my_person_id())
    and exists (select 1 from public.mim_consent c where c.person_id = mim_location_logs.person_id and c.consent_gps)
);

drop policy if exists mim_location_admin_delete on public.mim_location_logs;
create policy mim_location_admin_delete on public.mim_location_logs for delete to authenticated
using (public.mim_is_admin());

drop policy if exists mim_passkeys_read on public.mim_passkeys;
create policy mim_passkeys_read on public.mim_passkeys for select to authenticated
using (public.mim_is_admin() or username = public.mim_my_username());

drop policy if exists mim_passkeys_write on public.mim_passkeys;
create policy mim_passkeys_write on public.mim_passkeys for all to authenticated
using (public.mim_is_admin() or username = public.mim_my_username())
with check (public.mim_is_admin() or username = public.mim_my_username());

drop policy if exists mim_retention_read on public.mim_retention;
create policy mim_retention_read on public.mim_retention for select to authenticated
using (public.mim_is_admin());

drop policy if exists mim_retention_write on public.mim_retention;
create policy mim_retention_write on public.mim_retention for all to authenticated
using (public.mim_is_admin()) with check (public.mim_is_admin());

drop policy if exists mim_photos_admin on storage.objects;
create policy mim_photos_admin on storage.objects for all to authenticated
using (bucket_id = 'mim-photos' and public.mim_is_admin())
with check (bucket_id = 'mim-photos' and public.mim_is_admin());

drop policy if exists mim_photos_own_read on storage.objects;
create policy mim_photos_own_read on storage.objects for select to authenticated
using (
    bucket_id = 'mim-photos'
    and name ~ '^[0-9]+\.'
    and split_part(name, '.', 1)::bigint = public.mim_my_person_id()
);

drop policy if exists mim_photos_own_write on storage.objects;
create policy mim_photos_own_write on storage.objects for all to authenticated
using (
    bucket_id = 'mim-photos'
    and name ~ '^[0-9]+\.'
    and split_part(name, '.', 1)::bigint = public.mim_my_person_id()
)
with check (
    bucket_id = 'mim-photos'
    and name ~ '^[0-9]+\.'
    and split_part(name, '.', 1)::bigint = public.mim_my_person_id()
);

grant usage on schema public to authenticated;
grant select, insert, update, delete on public.mim_people, public.mim_attendance,
    public.mim_salary, public.mim_ot, public.mim_consent, public.mim_location_logs to authenticated;
grant select on public.mim_profiles, public.mim_retention to authenticated;
grant select, insert, update, delete on public.mim_passkeys to authenticated;
grant execute on function public.mim_is_admin(), public.mim_my_person_id(),
    public.mim_my_username(), public.mim_bootstrap_admin(text),
    public.mim_set_prefs(text, text), public.mim_auto_checkout(date),
    public.mim_payroll(date, date, bigint) to authenticated;

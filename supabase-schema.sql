-- MIM ATTENDENCE — schema OPSIONAL untuk sync Supabase.
-- NOTA: TIDAK di-apply; tidak ada secrets; app semasa guna SQLite local sahaja.
-- Kalau anda nak sync ke Supabase: jalankan SEKALI dalam SQL Editor projek anda,
-- sediakan RLS + owner, dan hantar data dengan kebenaran eksplisit. Ini bukan memori Claude/GHOST.
-- Jadual diasingkan supaya tidak ganggu GHOST `ghost_memories`.

create extension if not exists pgcrypto;

-- owner = auth.uid() (Supabase Auth). Sesuaikan kalau tak guna Supabase Auth.
create table if not exists public.mim_people (
    id          uuid primary key default gen_random_uuid(),
    owner_id    uuid not null,                 -- = auth.uid()
    name        text not null,
    role        text not null default '',
    created_at  timestamptz not null default now(),
    unique (owner_id, name)
);

create table if not exists public.mim_attendance (
    id          uuid primary key default gen_random_uuid(),
    owner_id    uuid not null,
    person_id   uuid not null references public.mim_people (id) on delete cascade,
    day         date not null,                 -- hari kehadiran
    check_in    timestamptz,
    check_out   timestamptz,
    note        text not null default '',
    created_at  timestamptz not null default now(),
    unique (person_id, day)
);

create index if not exists mim_attendance_owner_day_idx on public.mim_attendance (owner_id, day);
create index if not exists mim_attendance_person_day_idx on public.mim_attendance (person_id, day);

-- Row Level Security: setiap user hanya akses row miliknya.
alter table public.mim_people enable row level security;
alter table public.mim_attendance enable row level security;

drop policy if exists mim_people_owner on public.mim_people;
create policy mim_people_owner on public.mim_people
    for all using (owner_id = auth.uid()) with check (owner_id = auth.uid());

drop policy if exists mim_attendance_owner on public.mim_attendance;
create policy mim_attendance_owner on public.mim_attendance
    for all using (owner_id = auth.uid()) with check (owner_id = auth.uid());

-- Jangan commit secrets. App perlu Supabase URL + publishable/anon key + login;
-- service_role key JANGAN dalam client / chat / repo. Uji pada projek ujian dahulu.

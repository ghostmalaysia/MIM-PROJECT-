# MIM ATTENDENCE

Sistem kehadiran harian — **Flask + CSV teks lokal**. **Tiada SQLite**, tiada cloud, tiada secrets.

## Jalankan

```sh
cd ~/WORKSPACE/MIM
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python app.py
```

Buka `http://127.0.0.1:5000`. `./run.sh`; `python3 app.py` kalau Flask ada sistem. Bind `127.0.0.1` secara default; **not production**.

## Test

```sh
.venv/bin/python -m unittest discover -s . -p 'test_*.py' -v   # 38 test
```

## Admin-editable

- App `app.py`, `payroll.py`, `tracking.py`, `check_data.py`; templates HTML/Jinja; scripts; requirements; `.gitignore`.
- `data/people.csv`; `data/attendance.csv`; `data/people.example.csv`; `data/attendance.example.csv`; `data/README.md`.
- `people.csv`: `id,name,role,created_at`; `name` wajib + unique; `id` integer.
- `attendance.csv`: `id,person_id,day,check_in,check_out,note`; `day` `YYYY-MM-DD`; masa `YYYY-MM-DD HH:MM:SS` atau kosong; `person_id` match `people.id`; satu rekod `person_id`+`day`.
- Web admin UI senang. CSV UTF-8 Notepad/Excel; simpan CSV comma, backup, edit app berhenti; **no concurrent locking keras**. `check_data.py`.
- `python check_data.py`; `scripts/backup-data.sh`.
- `MIM_ATTENDENCE_DATA`, `MIM_ATTENDENCE_BACKUPS`, `MIM_SECRET_KEY`, `MIM_ATTENDENCE_DB` dahulu SQLite unused.

## Payroll `MIM ATTENDENCE`

- **Salary engine beraturan + admin review**, **bukan LLM/AI meneka**, **tidak undang-undang**.
- **Cuma admin** masuk `data/salary.csv`, `data/ot.csv`, `/admin/salary`, `/admin/ot`.
- `salary.csv`: `id,person_id,currency,salary_type,base_salary,ot_rate_per_hour,standard_hours_per_day,effective_from,note`; `monthly|daily|hourly`; `salary.example.csv`.
- `ot.csv`: `id,person_id,day,ot_hours,approved,approved_by,note`; **OT hanya dibayar kalau `approved=1`**; `ot.example.csv`.
- Jam kerja dari `attendance.csv`; invalid checkout tidak dikira.
- **Check-in target 08:30; auto checkout 17:30** `Asia/Kuala_Lumpur` target; `standard_hours_per_day=9`.
- **OT selepas 17:30 suggested only**; `apply_auto_checkout` no OT; admin `ot.csv approved=1`; no auto-pay.
- `gross_pay = base_pay + ot_pay`; net=gross; tiada EPF/SOCSO/EIS/PCB/cukai/cuti; `MYR`.
- `/payroll`, `/export-payroll.csv`, `payroll.PAYROLL_FIELDS`, `admin_review_required`, `test_payroll.py`.

## GPS + OSM + worker

- `tracking.py`; **admin-only + consent + retention + production auth**; not production.
- `data/location_logs.csv`: `id,person_id,timestamp,day,lat,lng,accuracy_m,source,event,note`.
- `data/consent.csv`: `person_id,consent_gps,consent_at,notice_version`.
- `data/retention.json`; `GPS_PRIVACY.md`; retention documented; **no automatic production deletion**.
- GPS check-in/out + periodic; browser geolocation + visible start/stop; no hidden; no guarantee; `check_data.py`.
- `/worker`, `/worker/clockin`, `/worker/clockout`, `/worker/ping`, `/worker/consent`, `/record-location`.
- One map `/map`, `/api/locations`, `/timeline`; **Leaflet + OpenStreetMap**; no Google key; internet tiles; `test_tracking.py`.
- **No QR sekarang**.
- **Auto checkout 17:30** `scripts/auto-checkout.sh`; scheduler optional; not guaranteed; `scripts/auto-checkout.sh DAY 17:30`.
- `MIM_ADMIN_PIN`, `MIM_WORKER_TOKEN`, `MIM_SECRET_KEY`, `MIM_SESSION_SECURE`; **local mode**; production needs HTTPS + per-worker token + CSRF + RBAC + rate limit + secure session + strong secrets + `debug=False`; no `service_role`.
- No secrets; no salary in location logs.

## Supabase optional

`supabase-schema.sql` `mim_people` + `mim_attendance` + RLS owner; **not applied**; **no sync**; no key. GPS/payroll not synced. Berasingan GHOST/Claude memory.

## Admin tools

`ADMIN.md`, `check_data.py`, `scripts/backup-data.sh`, `run.sh`, `GPS_PRIVACY.md`.

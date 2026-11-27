# MIM ATTENDENCE — Panduan Admin

Semua data & config = fail teks senang edit. Tiada SQLite; CSV source-of-truth. No secrets.

## Jalankan
```sh
cd ~/WORKSPACE/MIM
./run.sh
# http://127.0.0.1:5000
```

## Edit data manual
CSV `data/people.csv`, `data/attendance.csv`, `data/salary.csv`, `data/ot.csv`, `data/location_logs.csv`, `data/consent.csv`; `data/retention.json`. UTF-8 CSV; backup; edit app berhenti; no concurrent locking. `data/README.md` + examples.

## Semak
```sh
.venv/bin/python check_data.py
```

## Backup
```sh
sh scripts/backup-data.sh
```

## Format
- `people.csv`: `id,name,role,created_at`.
- `attendance.csv`: `id,person_id,day,check_in,check_out,note`.
- `salary.csv`, `ot.csv`; `approved=1`; `standard_hours_per_day=9`.
- `location_logs.csv`; `consent.csv`; `retention.json`.

## Keselamatan
Jangan simpan secrets/data peribadi dalam CSV; `.gitignore`; backup. **No production**; optional `MIM_ADMIN_PIN`, `MIM_WORKER_TOKEN`, `MIM_SECRET_KEY`, `MIM_SESSION_SECURE`; local mode; production HTTPS+CSRF+RBAC. `MIM_ATTENDENCE_DATA`, `MIM_ATTENDENCE_BACKUPS`, `MIM_ATTENDENCE_DB` dahulu SQLite unused.

## Payroll
Salary engine beraturan; **bukan LLM; tiada undang-undang**. `salary_type=monthly|daily|hourly`; `ot_rate_per_hour` admin; OT `approved=1`; `/payroll`, `/export-payroll.csv`, `/admin/salary`, `/admin/ot`. check_data. No EPF/SOCSO/EIS/PCB/cukai/cuti.

## GPS + OSM + checkout
- `data/location_logs.csv`, `consent.csv`, `retention.json`, `GPS_PRIVACY.md`; admin-only + consent + no secrets.
- `/worker`, `/map`, `/timeline`, `/api/locations`, `/record-location`, `/auto-checkout`.
- OSM Leaflet no Google key. GPS no guarantee. No QR. No production.
- check-in target 08:30; **auto checkout 17:30** `scripts/auto-checkout.sh`; `MIM_ATTENDENCE_DATA`; scheduler optional; no auto checkout unless run; **OT after 17:30 suggested; admin approved**.

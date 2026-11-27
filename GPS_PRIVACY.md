# MIM ATTENDENCE — GPS + Location Privacy (local safe phase)

**Admin-only + consent + retention + production auth.** No production claim; no secrets; no Google Maps; OSM optional internet.

## Data
- `data/location_logs.csv`: `id,person_id,timestamp,day,lat,lng,accuracy_m,source,event,note`. `event=clock_in|clock_out|periodic|manual|worker_ping`.
- `data/attendance.csv`: check-in/out + note (auto checkout note).
- `data/consent.csv`: `person_id,consent_gps,consent_at,notice_version`.
- `data/retention.json`.
- **No salary in location logs**; salary separate admin. **No secrets**.
- One map `/map`, JSON `/api/locations`, timeline `/timeline`, worker `/worker`. **No QR sekarang**.

## Consent + admin
Worker must consent `consent_gps=1`; browser GPS permission; visible start/stop; no hidden tracking. Admin-only map + payroll. `MIM_ADMIN_PIN`, `MIM_WORKER_TOKEN`, `MIM_SECRET_KEY`, `MIM_SESSION_SECURE`. **Optional local mode**; production requires strong unique secrets, per-worker token, RBAC, CSRF, HTTPS, secure session, rate limit, audit. `service_role` not used.

## GPS accuracy + privacy
Browser GPS/WiFi/cell; accuracy stored; no guarantee; no indoor guarantee; not sole attendance proof; offline no upload; no silent; no secret in query/logs/repo. Worker should know + be able to stop + consent.

## Retention
`retention.json` default `location_logs_days=30`, `attendance_days=3650`, `consent_days=3650`. **Documented only; no automatic production deletion implemented.** Admin backup/purge manually. **No salary deletion claim.**

## OSM
Leaflet + OSM tiles require internet; no API key; no secrets; **tile data request includes map view to OSM**; OSM usage policy; no Google key. Map history local CSV.

## Time + OT
Target check-in **08:30**, auto checkout **17:30** `Asia/Kuala_Lumpur` target; current `datetime.now()` local Termux; no guaranteed timezone scheduler. `scripts/auto-checkout.sh`; no auto checkout unless scheduled; no auto OT paid. OT selepas **17:30 suggested**; `ot.csv approved=1` admin; `standard_hours_per_day=9`.

## Legal
Not legal advice; worker location + payroll + OT rules may require consent, notice, retention limits, employee rights, local law (including Malaysia PDPA + employment rules); no EPF/SOCSO/EIS/PCB.

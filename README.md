# MIM ATTENDENCE

Sistem kehadiran harian — **Flask + CSV teks lokal**. **Tiada SQLite**, tiada cloud, tiada secrets.

## Jalankan

```sh
cd ~/WORKSPACE/MIM
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python app.py
```

Buka `http://127.0.0.1:5000`. `./run.sh`; `python3 app.py` kalau Flask ada sistem. Bind `127.0.0.1` secara default; **not production**.

Termux (HP jadi server sementara): `bash scripts/termux-serve.sh`. Skrip ini clone repo private, pasang dependency, wake-lock, then jalankan Flask pada `0.0.0.0:5000`. Untuk pekerja guna data luar WiFi: `MIM_TUNNEL=1 bash scripts/termux-serve.sh` — Cloudflare quick tunnel bagi URL HTTPS; URL berubah bila restart. Jangan guna quick tunnel untuk sebarang data sulit sebenar tanpa named tunnel/domain.

Untuk semua pekerja guna satu pusat admin: jalankan pada mesin admin dengan `MIM_HOST=0.0.0.0 MIM_PORT=5000`, kemudian ganti `server.url` dalam `capacitor.config.json` dengan URL tunnel/HTTPS admin. Pekerja iOS/Android/browser semua buka URL yang sama; semua tulisan kembali ke `data/*.csv` mesin admin. GPS perlukan HTTPS atau `localhost`; debug auto-off bila bind bukan localhost.

## Test

```sh
.venv/bin/python -m unittest discover -s . -p 'test_*.py' -v   # 56 test
```

## Admin-editable

- App `app.py`, `payroll.py`, `tracking.py`, `check_data.py`; templates HTML/Jinja; scripts; requirements; `.gitignore`.
- `data/people.csv`; `data/attendance.csv`; `data/accounts.csv`; `data/passkeys.csv`; `data/people.example.csv`; `data/attendance.example.csv`; `data/README.md`.
- `people.csv`: `id,name,role,created_at,full_name,ic_no,phone_no,email,bank_name,bank_account,certificate_name,certificate_issued_at,certificate_expires_at,photo_file`; `name` wajib + unique; `id` integer; tarikh `YYYY-MM-DD`. Header lama masih diterima. Staff baca sahaja di `/my-profile` (termasuk gambar).
- `attendance.csv`: `id,person_id,day,check_in,check_out,note`; `day` `YYYY-MM-DD`; masa `YYYY-MM-DD HH:MM:SS` atau kosong; `person_id` match `people.id`; satu rekod `person_id`+`day`.
- Web admin UI senang. CSV UTF-8 Notepad/Excel; simpan CSV comma, backup, edit app berhenti; **no concurrent locking keras**. `check_data.py`.
- `python check_data.py`; `scripts/backup-data.sh`.
- `MIM_ATTENDENCE_DATA`, `MIM_SECRET_KEY`, `MIM_SESSION_SECURE`, `MIM_HOST`, `MIM_PORT`, `MIM_DEBUG`, `MIM_REQUIRE_PASSKEY`, `MIM_ALLOW_NO_PASSKEY_CLOCKIN`.

## Akaun & PWA/APK

- `auth.py` + `data/accounts.csv`: admin cipta **username + password** (hash), role, `person_id`. Admin pertama: `/admin/bootstrap`; selepas itu `/admin/accounts`.
- `/admin/accounts` ada satu borang untuk cipta **akaun + pekerja baru sekali** (nama, bank, sijil + luput, gambar profil JPG/PNG/WebP ≤5MB) atau pilih pekerja sedia ada. Gambar disimpan di `data/photos/<id>.<ext>`; `/admin/console` nampak semua detail + thumbnail; `/admin/files` edit CSV/JSON dengan `.bak`; `accounts.csv` tidak boleh diedit melalui UI.
- Worker log masuk dengan **username + password dari admin**, terus boleh guna `/worker`, `/my-payroll`, `/my-profile` dan `/`. **Tiada fingerprint wajib.** Butang **Check-in** di `/worker` terus simpan kehadiran ke `attendance.csv`.
- WebAuthn masih ada sebagai pilihan/legacy: `data/passkeys.csv` simpan credential jika didaftarkan. Set `MIM_REQUIRE_PASSKEY=1` untuk kembali ke aliran lama — worker wajib daftar passkey dan clock-in minta assertion. WebAuthn perlu `http://localhost:5000` atau HTTPS; `MIM_WEBAUTHN_RP_ID` + `MIM_WEBAUTHN_ORIGIN` untuk deployment.
- Fallback lama `MIM_ALLOW_NO_PASSKEY_CLOCKIN=1` hanya berguna bersama `MIM_REQUIRE_PASSKEY=1`: papar **Check-in tanpa fingerprint** dan rekod sebab dalam `attendance.csv` → `note`.
- Worker melihat `/my-payroll` (gaji semasa bulan ini + tempoh pilihan), `/my-slip`, `/my-profile` (gambar + nama penuh, IC, telefon, email, bank, sijil + status luput — **baca sahaja**). Ringkasan gaji semasa juga dipaparkan di `/worker` selepas clock-in. **Tiada EPF/SOCSO/EIS/PCB/cukai/cuti** — `net = gross`.
- Ikon: `scripts/make-icons.py` jana `static/icon-192.png`, `icon-512.png`, `icon-maskable-192/512.png` dan `icon.ico` — logo **MIM** + bar dashboard pada latar gelap. Android adaptive guna versi maskable.
- PWA: `static/manifest.webmanifest`, `static/sw.js`, `/offline.html`. HTML tidak dicache untuk elak data peribadi tersimpan pada peranti lain.
- APK: `package.json`, `capacitor.config.json`, `scripts/build-apk.sh`. Node/npm ada di sini; **Java/Android SDK tiada** → jalankan build pada mesin dengan Android Studio. `server.url` dalam `capacitor.config.json` mesti ganti URL HTTPS/tunnel admin.
- iPhone: **tiada APK**; guna PWA Safari → *Add to Home Screen*. IPA/App Store perlukan macOS + Xcode + Apple Developer dan build pada Mac; tiada build IPA di sini.
- Admin Windows: `desktop/main.js` + `desktop/config.json` — launcher Electron buka `/login` admin dari server. Pada Windows: `npm install` then `npm run desktop:win`; edit `desktop/config.json` → `url` sebelum build. Tiada CSV lokal; data tetap di server.

## UI / tetapan

- Default **tema gelap** untuk web, PWA, APK dan launcher Windows. Setiap halaman ada panel kecil **Bahasa** (Bahasa Melayu / English) dan butang **Cerah/Gelap**. Pilihan disimpan dalam session + `localStorage` (`/settings`).
- Tema guna CSS variables `static/app.css`; ikon/menu gaya dashboard; tiada HTML auth dicache oleh service worker.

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

## GPS + Google Maps + worker

- `tracking.py`; **admin-only + consent + retention + production auth**; not production.
- `data/location_logs.csv`: `id,person_id,timestamp,day,lat,lng,accuracy_m,source,event,note`.
- `data/consent.csv`: `person_id,consent_gps,consent_at,notice_version`.
- `data/retention.json`; `GPS_PRIVACY.md`; retention documented; **no automatic production deletion**.
- GPS check-in/out + periodic; browser geolocation + visible start/stop; no hidden; no guarantee; `check_data.py`.
- `/worker`, `/worker/clockin`, `/worker/clockout`, `/worker/ping`, `/worker/consent`, `/record-location`.
- One map `/map`, `/api/locations`, `/timeline`; **OpenStreetMap + Leaflet (free, tanpa API key)** sebagai fallback. Jika `MIM_GOOGLE_MAPS_API_KEY` diset, `/map` guna Google Maps JavaScript API. Key kelihatan pada browser — hadkan HTTP referrer + quota; tile/pandangan peta dihantar ke penyedia luar; internet perlu; tiada key dalam repo.
- **No QR sekarang**.
- **Auto checkout 17:30** `scripts/auto-checkout.sh`; scheduler optional; not guaranteed; `scripts/auto-checkout.sh DAY 17:30`.
- `MIM_SECRET_KEY`, `MIM_SESSION_SECURE`, `MIM_GOOGLE_MAPS_API_KEY`, `MIM_REQUIRE_PASSKEY`, `MIM_WEBAUTHN_RP_ID`, `MIM_WEBAUTHN_ORIGIN`; **local mode**; production needs HTTPS + CSRF + RBAC + rate limit + secure session + strong secrets + `debug=False`; no `service_role`. `MIM_ADMIN_PIN`/`MIM_WORKER_TOKEN`/`MIM_ATTENDENCE_DB` lama tidak digunakan.
- No secrets; no salary in location logs.

## Supabase optional

`supabase-schema.sql` `mim_people` + `mim_attendance` + RLS owner; **not applied**; **no sync**; no key. GPS/payroll not synced. Berasingan GHOST/Claude memory.

## Admin tools

`ADMIN.md`, `check_data.py`, `scripts/backup-data.sh`, `run.sh`, `GPS_PRIVACY.md`.

# MIM ATTENDENCE — Panduan Admin

Semua data & config = fail teks senang edit. Tiada SQLite; CSV source-of-truth. No secrets.

## Jalankan
```sh
cd ~/WORKSPACE/MIM
./run.sh
# http://127.0.0.1:5000
```

## Aliran admin (disyorkan)
1. Log masuk `/login`. Jika belum ada akaun, buat admin pertama di `/admin/bootstrap` (username + password).
2. Pergi `/admin/accounts` → **Tambah akaun** → pilih `— pekerja baru —`, isi username + password (min 8 aksara) + nama pekerja + bank + sijil/tarikh luput. Satu submit terus cipta `people.csv` dan `accounts.csv`. Atau pilih pekerja sedia ada jika sudah ada dalam `people.csv`.
3. Beri username/password itu kepada pekerja. Pekerja log masuk, terus tekan butang **Check-in** di `/worker` untuk daftar masuk kerja. **Fingerprint tidak diperlukan.**
4. Jika mahu kembali ke aliran lama, set `MIM_REQUIRE_PASSKEY=1`: pekerja wajib daftar passkey di `/passkey/register` dan clock-in minta fingerprint. Fallback `MIM_ALLOW_NO_PASSKEY_CLOCKIN=1` hanya berguna bersama flag ini; sebab direkod dalam `attendance.csv`→`note`.
5. Admin guna `/admin/console` untuk nampak semua gaji/detail, `/admin/files` untuk edit fail, `/map` untuk lokasi pekerja (perlu consent + `MIM_GOOGLE_MAPS_API_KEY`).

## Edit data manual
CSV `data/people.csv`, `data/attendance.csv`, `data/salary.csv`, `data/ot.csv`, `data/location_logs.csv`, `data/consent.csv`, `data/passkeys.csv`; `data/retention.json`. UTF-8 CSV; backup; edit app berhenti; no concurrent locking. `data/README.md` + examples.

## Semak
```sh
.venv/bin/python check_data.py
```

## Backup
```sh
sh scripts/backup-data.sh
```

## Format
- `people.csv`: `id,name,role,created_at,full_name,ic_no,phone_no,email,bank_name,bank_account,certificate_name,certificate_issued_at,certificate_expires_at,photo_file` (staff baca sahaja). Gambar: `data/photos/<id>.jpg|png|webp` (maks 5MB), upload di `/admin/accounts` atau borang kehadiran; akses `/photos/<id>` (worker hanya gambar sendiri).
- `accounts.csv`: `username,password_hash,role,person_id,created_at`; `passkeys.csv`: `username,credential_id,public_key,sign_count,created_at`.
- `attendance.csv`: `id,person_id,day,check_in,check_out,note`.
- `salary.csv`, `ot.csv`; `approved=1`; `standard_hours_per_day=9`.
- `location_logs.csv`; `consent.csv`; `retention.json`.

## Keselamatan
Jangan simpan secrets dalam repo; `.gitignore`; backup. Data peribadi (bank/sijil/lokasi/gaji) memang disimpan CSV lokal — kawal akses fail + backup. **No production**; guna `MIM_SECRET_KEY`, `MIM_SESSION_SECURE`, `MIM_GOOGLE_MAPS_API_KEY`, `MIM_REQUIRE_PASSKEY`, `MIM_WEBAUTHN_RP_ID`, `MIM_WEBAUTHN_ORIGIN`; local mode; production HTTPS+CSRF+RBAC+rate limit. `MIM_ADMIN_PIN`/`MIM_WORKER_TOKEN`/`MIM_ATTENDENCE_DB` lama tidak digunakan.

## Payroll
Salary engine beraturan; **bukan LLM; tiada undang-undang**. `salary_type=monthly|daily|hourly`; `ot_rate_per_hour` admin; OT `approved=1`; `/payroll`, `/export-payroll.csv`, `/admin/salary`, `/admin/ot`. check_data. No EPF/SOCSO/EIS/PCB/cukai/cuti.

## GPS + Google Maps + checkout
- `data/location_logs.csv`, `consent.csv`, `retention.json`, `GPS_PRIVACY.md`; admin-only + consent + no secrets.
- `/worker`, `/map`, `/timeline`, `/api/locations`, `/record-location`, `/auto-checkout`.
- `/map` guna OpenStreetMap + Leaflet (free, tiada key) secara lalai; jika `MIM_GOOGLE_MAPS_API_KEY` diset, guna Google Maps JS API. Key/browser + tile tertakluk kepada penyedia luar; hadkan referrer + quota. GPS no guarantee. No QR. No production.
- check-in target 08:30; **auto checkout 17:30** `scripts/auto-checkout.sh`; `MIM_ATTENDENCE_DATA`; scheduler optional; no auto checkout unless run; **OT after 17:30 suggested; admin approved**.

## Pusat admin (satu sumber data)
Jalankan Flask pada mesin admin: `MIM_HOST=0.0.0.0 MIM_PORT=5000 ./run.sh`. Termux: `bash scripts/termux-serve.sh`; untuk HTTPS luar WiFi guna `MIM_TUNNEL=1 bash scripts/termux-serve.sh`. Semua APK Android, PWA iOS dan browser pekerja ganti/masuk URL HTTPS/tunnel admin — jangan guna `127.0.0.1` pada peranti pekerja. `capacitor.config.json` → `server.url` mesti sama dengan URL itu. Semua clock-in/gaji/profil/GPS ditulis ke `data/*.csv` mesin admin; admin semak di `/admin/console`, `/map`, `/timeline`, `/payroll`. Guna HTTPS untuk GPS; debug auto-off bukan localhost.

Admin Windows boleh guna launcher: edit `desktop/config.json` → `url` dengan URL admin, then pada Windows `npm install && npm run desktop:win`. App .exe cuma buka web admin; tiada salinan CSV pada PC admin. Ikon MIM/dashboard dijana dengan `python scripts/make-icons.py`; tema lalai gelap untuk semua platform.

## Senarai semak peranti
1. Buka app dalam Chrome (Android) atau Safari (iPhone), log masuk dengan username/password pekerja.
2. Android/iPhone: terus tekan **Check-in**; sahkan `attendance.csv` ada `check_in` untuk hari tersebut. Tiada fingerprint diperlukan.
3. Legacy: jika `MIM_REQUIRE_PASSKEY=1`, pekerja wajib daftar passkey; jika `MIM_ALLOW_NO_PASSKEY_CLOCKIN=1` juga, butang "Check-in tanpa fingerprint" muncul dan sebab direkod dalam `note`.
4. Semak `/my-profile` ada gambar + detail pekerja itu sahaja; `/my-payroll` dan `/my-slip` hanya gaji sendiri; tiada EPF/SOCSO/cukai.
5. Benarkan GPS sekali; tekan Share location; admin semak `/map` (OSM free / Google bila key ada) + `/timeline`.
6. Putus internet: `/offline.html` masih dibuka; data peribadi tidak dicache SW; bila online semula, cuba reconnect.
7. iPhone: guna PWA *Add to Home Screen*; APK tidak digunakan; tiada build IPA tanpa Mac/Xcode.

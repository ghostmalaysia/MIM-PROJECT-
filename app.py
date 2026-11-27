"""MIM ATTENDENCE - sistem kehadiran harian.

Flask + CSV teks lokal. Tiada SQLite, tiada cloud; auth akaun + passkey disimpan CSV.
Semua data/config/software berkaitan adalah fail senang admin edit.
Jalankan: .venv/bin/python app.py   # buka http://127.0.0.1:5000
"""

import csv
import functools
import hashlib
import io
import json
import os
import re
import shutil
from datetime import date, datetime

from flask import Flask, Response, abort, jsonify, redirect, render_template, request, session, url_for

import auth
import passkeys
import payroll
import tracking
from webauthn import (generate_authentication_options, generate_registration_options,
                      verify_authentication_response, verify_registration_response)
from webauthn.helpers import base64url_to_bytes, options_to_json
from webauthn.helpers.structs import (AuthenticatorSelectionCriteria, PublicKeyCredentialDescriptor,
                                      UserVerificationRequirement)
from i18n import TRANSLATIONS
from payroll import OT_FIELDS, SALARY_FIELDS

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.environ.get("MIM_ATTENDENCE_DATA", os.path.join(BASE_DIR, "data"))
PEOPLE_CSV = os.path.join(DATA_DIR, "people.csv")
ATTENDANCE_CSV = os.path.join(DATA_DIR, "attendance.csv")
SALARY_CSV = os.path.join(DATA_DIR, "salary.csv")
OT_CSV = os.path.join(DATA_DIR, "ot.csv")
LOCATION_LOGS_CSV = os.path.join(DATA_DIR, "location_logs.csv")
CONSENT_CSV = os.path.join(DATA_DIR, "consent.csv")
RETENTION_JSON = os.path.join(DATA_DIR, "retention.json")
PHOTO_DIR = os.path.join(DATA_DIR, "photos")
PEOPLE_FIELDS = ["id", "name", "role", "created_at", "full_name", "ic_no", "phone_no", "email",
                 "bank_name", "bank_account", "certificate_name", "certificate_issued_at",
                 "certificate_expires_at", "photo_file"]
ATTENDANCE_FIELDS = ["id", "person_id", "day", "check_in", "check_out", "note"]
MAX_NAME = 120
MAX_ROLE = 120
MAX_NOTE = 500
MAX_BANK = 120
MAX_CERT = 160
IC_RE = re.compile(r"^[0-9]{6}-?[0-9]{2}-?[0-9]{4}$")
PHONE_RE = re.compile(r"^[0-9+\-() ]{7,20}$")
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
PHOTO_RE = re.compile(r"^[0-9]{1,10}\.(jpg|png|webp)$")
PHOTO_TYPES = {"image/jpeg": "jpg", "image/png": "png", "image/webp": "webp"}
MAX_PHOTO = 5 * 1024 * 1024

app = Flask(__name__)
# Placeholder dev; production set MIM_SECRET_KEY dalam env, bukan dalam fail repo.
app.secret_key = os.environ.get("MIM_SECRET_KEY", "mim-attendence-dev")
app.config["SESSION_COOKIE_HTTPONLY"] = True
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
app.config["SESSION_COOKIE_SECURE"] = os.environ.get("MIM_SESSION_SECURE", "").lower() in ("1", "true", "ya")


@app.context_processor
def inject_ui_preferences():
    lang = session.get("mim_lang")
    if lang not in TRANSLATIONS:
        lang = "ms"
    table = TRANSLATIONS[lang]
    fallback = TRANSLATIONS["ms"]

    def t(key, **kwargs):
        text = table.get(key, fallback.get(key, key))
        return text.format(**kwargs) if kwargs else text

    return {"t": t, "lang": lang}


PEOPLE_EXAMPLE = """id,name,role,created_at,full_name,ic_no,phone_no,email,bank_name,bank_account,certificate_name,certificate_issued_at,certificate_expires_at,photo_file
1,Ali Bin Ali,Staff,2026-11-27 09:00:00,Ali Bin Ali,900101-01-1234,0123456789,ali@example.com,Maybank,1234567890,Sijil Kesihatan,2026-01-15,2027-01-14,
2,Siti Aminah,Admin,2026-11-27 09:00:00,Siti Aminah,910202-02-5678,0198765432,siti@example.com,BOC,0987654321,Sijil Keselamatan,2026-03-01,2027-02-28,
"""

ATTENDANCE_EXAMPLE = """id,person_id,day,check_in,check_out,note
1,1,2026-11-27,2026-11-27 08:55:00,2026-11-27 17:05:00,
2,2,2026-11-27,2026-11-27 09:10:00,,Lewat sikit
"""


def ensure_data_files():
    """Cipta data dir + CSV kosong + .example kalau belum ada. Tidak overwrite edit admin."""
    os.makedirs(DATA_DIR, exist_ok=True)
    os.makedirs(PHOTO_DIR, exist_ok=True)
    if not os.path.exists(PEOPLE_CSV):
        _atomic_write(PEOPLE_CSV, ",".join(PEOPLE_FIELDS) + "\n")
    if not os.path.exists(ATTENDANCE_CSV):
        _atomic_write(ATTENDANCE_CSV, ",".join(ATTENDANCE_FIELDS) + "\n")
    if not os.path.exists(SALARY_CSV):
        _atomic_write(SALARY_CSV, ",".join(SALARY_FIELDS) + "\n")
    if not os.path.exists(OT_CSV):
        _atomic_write(OT_CSV, ",".join(OT_FIELDS) + "\n")
    if not os.path.exists(LOCATION_LOGS_CSV):
        _atomic_write(LOCATION_LOGS_CSV, ",".join(tracking.LOCATION_FIELDS) + "\n")
    if not os.path.exists(CONSENT_CSV):
        _atomic_write(CONSENT_CSV, ",".join(tracking.CONSENT_FIELDS) + "\n")
    if not os.path.exists(RETENTION_JSON):
        _atomic_write(RETENTION_JSON, json.dumps(tracking.RETENTION_DEFAULT, indent=2) + "\n")
    if not os.path.exists(auth.path_for(DATA_DIR)):
        _atomic_write(auth.path_for(DATA_DIR), ",".join(auth.ACCOUNT_FIELDS) + "\n")
    if not os.path.exists(passkeys.path_for(DATA_DIR)):
        _atomic_write(passkeys.path_for(DATA_DIR), ",".join(passkeys.FIELDS) + "\n")
    _atomic_write(os.path.join(DATA_DIR, "accounts.example.csv"),
                  ",".join(auth.ACCOUNT_FIELDS) + "\n")
    # contoh admin payroll (selalu safe overwrite .example)
    _atomic_write(os.path.join(DATA_DIR, "salary.example.csv"),
                  ",".join(SALARY_FIELDS) + "\n"
                  "1,1,MYR,monthly,2000.00,10.00,9,2026-11-01,contoh admin; bukan undang-undang\n")
    _atomic_write(os.path.join(DATA_DIR, "ot.example.csv"),
                  ",".join(OT_FIELDS) + "\n"
                  "1,1,2026-11-27,2.50,1,Admin,OT diluluskan admin; bukan automatik\n")
    # contoh + dokumentasi admin (selalu safe overwrite .example)
    _atomic_write(os.path.join(DATA_DIR, "people.example.csv"), PEOPLE_EXAMPLE)
    _atomic_write(os.path.join(DATA_DIR, "attendance.example.csv"), ATTENDANCE_EXAMPLE)
    _atomic_write(
        os.path.join(DATA_DIR, "README.md"),
        "# MIM ATTENDENCE data\n\n"
        "CSV teks, senang admin edit (Notepad/Excel). Simpan **UTF-8**.\n\n"
        "- `people.csv`: `id,name,role,created_at,full_name,ic_no,phone_no,email,bank_name,bank_account,certificate_name,certificate_issued_at,certificate_expires_at,photo_file`; `name` wajib, unique; `id` integer; staff hanya baca melalui `/my-profile`.\n"
        "- `photos/`: gambar profil JPG/PNG/WebP (max 5MB), nama fail `<id>.<ext>`; admin upload di borang Akaun/Kehadiran; akses melalui `/photos/<id>`.\n"
        "- `attendance.csv`: `id,person_id,day,check_in,check_out,note`; "
        "`day` `YYYY-MM-DD`; masa `YYYY-MM-DD HH:MM:SS`; `person_id` kena match `people.id`; "
        "satu rekod per `person_id`+`day`; kosongkan `check_out` kalau belum check-out.\n"
        "- Contoh: `people.example.csv`, `attendance.example.csv`.\n"
        "- Backup sebelum edit manual; edit bila app **berhenti**; app juga atomic-write + `.bak`.\n"
        "- App boleh edit semua medan melalui UI; kalau edit CSV manual, pastikan format betul.\n"
        "- `person_id` padam di `people.csv` -> buang rekod `attendance.csv` miliknya.\n"
        "- `accounts.csv`: `username,password_hash,role,person_id,created_at`; password hash sahaja; admin cipta/reset melalui `/admin/accounts`.\n"
        "- `passkeys.csv`: `username,credential_id,public_key,sign_count,created_at`; credential fingerprint/WebAuthn pilihan/legacy; set `MIM_REQUIRE_PASSKEY=1` untuk wajibkan semula.\n"
    )


def _atomic_write(path, text):
    """Tulis ke tmp + replace; backup `.bak` kalau ada file sedia ada."""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    if os.path.exists(path):
        try:
            shutil.copy2(path, path + ".bak")
        except OSError:
            pass
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8", newline="") as fh:
        fh.write(text)
    os.replace(tmp, path)


def _read_csv(path, fields):
    if not os.path.exists(path):
        return []
    with open(path, encoding="utf-8", newline="") as fh:
        reader = csv.DictReader(fh)
        rows = []
        for row in reader:
            rows.append({f: (row.get(f) or "").strip() for f in fields})
        return rows


def _write_csv(path, fields, rows):
    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=fields)
    writer.writeheader()
    for r in rows:
        writer.writerow({f: r.get(f, "") for f in fields})
    _atomic_write(path, buf.getvalue())


def load_people():
    return _read_csv(PEOPLE_CSV, PEOPLE_FIELDS)


def save_people(rows):
    _write_csv(PEOPLE_CSV, PEOPLE_FIELDS, rows)


def load_attendance():
    return _read_csv(ATTENDANCE_CSV, ATTENDANCE_FIELDS)


def save_attendance(rows):
    _write_csv(ATTENDANCE_CSV, ATTENDANCE_FIELDS, rows)


def load_salary():
    return _read_csv(SALARY_CSV, SALARY_FIELDS)


def save_salary(rows):
    _write_csv(SALARY_CSV, SALARY_FIELDS, rows)


def load_ot():
    return _read_csv(OT_CSV, OT_FIELDS)


def save_ot(rows):
    _write_csv(OT_CSV, OT_FIELDS, rows)


def _next_id(rows):
    mx = 0
    for r in rows:
        try:
            mx = max(mx, int(r.get("id") or 0))
        except ValueError:
            continue
    return mx + 1


def today_str():
    return date.today().isoformat()


def default_period():
    today = date.today()
    return today.replace(day=1).isoformat(), today.isoformat()


def now_str():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def google_maps_key():
    return os.environ.get("MIM_GOOGLE_MAPS_API_KEY", "").strip()


def allow_no_passkey_clockin():
    return os.environ.get("MIM_ALLOW_NO_PASSKEY_CLOCKIN", "").strip().lower() in ("1", "true", "ya")


def passkey_required():
    return os.environ.get("MIM_REQUIRE_PASSKEY", "").strip().lower() in ("1", "true", "ya")


def clean(value, limit):
    if not isinstance(value, str):
        return ""
    return value.strip()[:limit]


def valid_day(value):
    if not value:
        return today_str()
    try:
        return date.fromisoformat(value.strip()).isoformat()
    except ValueError:
        return today_str()


def iso_date_or_empty(value):
    value = (value or "").strip()
    if not value:
        return ""
    try:
        return date.fromisoformat(value).isoformat()
    except ValueError:
        return ""


def valid_photo_bytes(data, ext):
    if ext == "jpg":
        return data.startswith(b"\xff\xd8\xff")
    if ext == "png":
        return data.startswith(b"\x89PNG\r\n\x1a\n")
    if ext == "webp":
        return len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP"
    return False


def save_person_photo(person_id, upload):
    if not upload or not upload.filename:
        return ""
    ext = PHOTO_TYPES.get((upload.mimetype or "").lower())
    if not ext:
        raise ValueError("format gambar tidak disokong (JPG/PNG/WebP)")
    data = upload.stream.read(MAX_PHOTO + 1)
    if len(data) > MAX_PHOTO:
        raise ValueError("gambar terlalu besar (maksimum 5MB)")
    if not data or not valid_photo_bytes(data, ext):
        raise ValueError("fail bukan gambar yang sah")
    os.makedirs(PHOTO_DIR, exist_ok=True)
    name = f"{int(person_id)}.{ext}"
    tmp = os.path.join(PHOTO_DIR, name + ".tmp")
    final = os.path.join(PHOTO_DIR, name)
    with open(tmp, "wb") as fh:
        fh.write(data)
    os.replace(tmp, final)
    for other in ("jpg", "png", "webp"):
        path = os.path.join(PHOTO_DIR, f"{int(person_id)}.{other}")
        if path != final and os.path.exists(path):
            try:
                os.remove(path)
            except OSError:
                pass
    return name


def remove_person_photo(photo_file):
    if not PHOTO_RE.match(photo_file or ""):
        return
    path = os.path.join(PHOTO_DIR, photo_file)
    if os.path.exists(path):
        try:
            os.remove(path)
        except OSError:
            pass


def person_extra(form):
    ic_no = clean(form.get("ic_no"), 20)
    phone_no = clean(form.get("phone_no"), 20)
    email = clean(form.get("email"), MAX_NAME)
    return {
        "full_name": clean(form.get("full_name"), MAX_NAME),
        "ic_no": ic_no if IC_RE.match(ic_no) else "",
        "phone_no": phone_no if PHONE_RE.match(phone_no) else "",
        "email": email if EMAIL_RE.match(email) else "",
        "bank_name": clean(form.get("bank_name"), MAX_BANK),
        "bank_account": clean(form.get("bank_account"), MAX_BANK),
        "certificate_name": clean(form.get("certificate_name"), MAX_CERT),
        "certificate_issued_at": iso_date_or_empty(form.get("certificate_issued_at")),
        "certificate_expires_at": iso_date_or_empty(form.get("certificate_expires_at")),
    }


def _is_money(value):
    try:
        return float((value or "0").strip()) >= 0
    except (ValueError, TypeError):
        return False


def _person_names_unique_ok(people, name, ignore_id=None):
    for p in people:
        if p["name"].lower() == name.lower() and p["id"] != str(ignore_id):
            return False
    return True


def current_account():
    username = session.get("mim_user")
    if not username:
        return None
    acc = auth.find_account(DATA_DIR, username)
    if not acc:
        session.clear()
        return None
    return acc


def _safe_next(value):
    if value and value.startswith("/") and not value.startswith("//"):
        return value
    return ""


def login_required(view):
    @functools.wraps(view)
    def wrapped(*args, **kwargs):
        if not current_account():
            return redirect(url_for("login", next=_safe_next(request.path)))
        return view(*args, **kwargs)
    return wrapped


def admin_required(view):
    @functools.wraps(view)
    def wrapped(*args, **kwargs):
        acc = current_account()
        if not acc:
            return redirect(url_for("login", next=_safe_next(request.path)))
        if acc["role"] != "admin":
            abort(403)
        return view(*args, **kwargs)
    return wrapped


def worker_required(view):
    @functools.wraps(view)
    def wrapped(*args, **kwargs):
        acc = current_account()
        if not acc:
            return redirect(url_for("login", next=_safe_next(request.path)))
        if acc["role"] not in ("worker", "admin"):
            abort(403)
        return view(*args, **kwargs)
    return wrapped


@app.before_request
def worker_must_register_passkey():
    endpoint = request.endpoint or ""
    if endpoint.startswith("passkey_") or endpoint in (
        "login", "logout", "settings", "static", "offline", "admin_bootstrap"
    ):
        return None
    acc = current_account()
    if passkey_required() and acc and acc["role"] == "worker" and not passkeys.for_user(DATA_DIR, acc["username"]):
        fallback_endpoints = ("worker_page", "worker_clockin", "worker_clockout", "worker_consent",
                              "worker_ping", "person_photo")
        if allow_no_passkey_clockin() and endpoint in fallback_endpoints:
            return None
        return redirect(url_for("passkey_register_page"))
    return None


def worker_person_id(form):
    acc = current_account()
    pid = (form.get("person_id") or "").strip()
    if acc["role"] == "worker":
        if not acc["person_id"]:
            return ""
        return acc["person_id"]
    return pid


def rp_config():
    rp_id = os.environ.get("MIM_WEBAUTHN_RP_ID", "").strip()
    origin = os.environ.get("MIM_WEBAUTHN_ORIGIN", "").strip()
    if rp_id and origin:
        return rp_id, origin
    host = request.host.split(":")[0]
    origin = request.host_url.rstrip("/")
    if host == "localhost":
        return "localhost", origin
    return host, origin


def passkey_descriptors(keys):
    return [PublicKeyCredentialDescriptor(id=passkeys.credential_bytes(row)) for row in keys]


def put_webauthn_challenge(options, purpose, username):
    session["mim_webauthn_challenge"] = options.challenge.hex()
    session["mim_webauthn_purpose"] = purpose
    session["mim_webauthn_username"] = username


def verify_webauthn_assertion(credential, purpose, username):
    challenge_hex = session.get("mim_webauthn_challenge", "")
    if (session.get("mim_webauthn_purpose") != purpose
            or session.get("mim_webauthn_username") != username or not challenge_hex):
        raise ValueError("challenge WebAuthn tidak sepadan")
    keys = passkeys.for_user(DATA_DIR, username)
    key = next((k for k in keys if k["credential_id"] == (credential.get("id") or "")), None)
    if not key:
        raise ValueError("passkey tidak dikenali")
    rp_id, origin = rp_config()
    verified = verify_authentication_response(
        credential=credential,
        expected_challenge=bytes.fromhex(challenge_hex),
        expected_rp_id=rp_id,
        expected_origin=origin,
        credential_public_key=base64url_to_bytes(key["public_key"]),
        credential_current_sign_count=int(key["sign_count"] or 0),
        require_user_verification=True,
    )
    passkeys.update_sign_count(DATA_DIR, passkeys.credential_bytes(key), verified.new_sign_count)
    session.pop("mim_webauthn_challenge", None)
    session.pop("mim_webauthn_purpose", None)
    session.pop("mim_webauthn_username", None)
    return verified


@app.route("/", methods=["GET"])
@login_required
def index():
    day = valid_day(request.args.get("day"))
    people = sorted(load_people(), key=lambda p: p["name"].lower())
    attendance = load_attendance()
    status = {a["person_id"]: a for a in attendance if a["day"] == day}
    total = len(people)
    hadir = sum(1 for p in people if status.get(p["id"]) and status[p["id"]]["check_in"])
    keluar = sum(1 for p in people if status.get(p["id"]) and status[p["id"]]["check_out"])
    acc = current_account()
    return render_template(
        "index.html", day=day, people=people, status=status, total=total, hadir=hadir, keluar=keluar,
        is_admin=acc["role"] == "admin", error=request.args.get("error", "")
    )


@app.route("/add", methods=["POST"])
@admin_required
def add_person():
    name = clean(request.form.get("name"), MAX_NAME)
    role = clean(request.form.get("role"), MAX_ROLE)
    if name:
        people = load_people()
        if _person_names_unique_ok(people, name):
            row = {
                "id": str(_next_id(people)),
                "name": name,
                "role": role,
                "created_at": now_str(),
            }
            row.update(person_extra(request.form))
            try:
                photo = save_person_photo(row["id"], request.files.get("photo"))
                if photo:
                    row["photo_file"] = photo
            except ValueError as exc:
                return redirect(url_for("index", error=str(exc)))
            people.append(row)
            save_people(people)
    return redirect(url_for("index"))


@app.route("/person/<int:person_id>/edit", methods=["POST"])
@admin_required
def edit_person(person_id):
    name = clean(request.form.get("name"), MAX_NAME)
    role = clean(request.form.get("role"), MAX_ROLE)
    if name:
        people = load_people()
        if _person_names_unique_ok(people, name, ignore_id=person_id):
            for p in people:
                if p["id"] == str(person_id):
                    p["name"] = name
                    p["role"] = role
                    p.update(person_extra(request.form))
                    try:
                        photo = save_person_photo(p["id"], request.files.get("photo"))
                        if photo:
                            p["photo_file"] = photo
                    except ValueError as exc:
                        return redirect(url_for("index", error=str(exc)))
                    break
            save_people(people)
    return redirect(url_for("index"))


@app.route("/person/<int:person_id>/delete", methods=["POST"])
@admin_required
def delete_person(person_id):
    pid = str(person_id)
    for person in load_people():
        if person["id"] == pid:
            remove_person_photo(person["photo_file"])
    people = [p for p in load_people() if p["id"] != pid]
    save_people(people)
    attendance = [a for a in load_attendance() if a["person_id"] != pid]
    save_attendance(attendance)
    return redirect(url_for("index"))


def _upsert_attendance(person_id, day, field, value):
    pid = str(person_id)
    attendance = load_attendance()
    for a in attendance:
        if a["person_id"] == pid and a["day"] == day:
            a[field] = value
            save_attendance(attendance)
            return
    row = {f: "" for f in ATTENDANCE_FIELDS}
    row.update({"id": str(_next_id(attendance)), "person_id": pid, "day": day, field: value})
    attendance.append(row)
    save_attendance(attendance)


@app.route("/person/<int:person_id>/checkin", methods=["POST"])
@admin_required
def checkin(person_id):
    day = valid_day(request.form.get("day"))
    _upsert_attendance(person_id, day, "check_in", now_str())
    return redirect(url_for("index", day=day))


@app.route("/person/<int:person_id>/checkout", methods=["POST"])
@admin_required
def checkout(person_id):
    day = valid_day(request.form.get("day"))
    _upsert_attendance(person_id, day, "check_out", now_str())
    return redirect(url_for("index", day=day))


@app.route("/person/<int:person_id>/note", methods=["POST"])
@admin_required
def set_note(person_id):
    day = valid_day(request.form.get("day"))
    note = clean(request.form.get("note"), MAX_NOTE)
    _upsert_attendance(person_id, day, "note", note)
    return redirect(url_for("index", day=day))


@app.route("/report", methods=["GET"])
@login_required
def report():
    day = valid_day(request.args.get("day"))
    people = {p["id"]: p for p in load_people()}
    rows = []
    for a in load_attendance():
        if a["day"] != day:
            continue
        p = people.get(a["person_id"], {"name": "?", "role": ""})
        rows.append({
            "name": p["name"], "role": p["role"],
            "check_in": a["check_in"], "check_out": a["check_out"], "note": a["note"],
        })
    rows.sort(key=lambda r: r["name"].lower())
    return render_template("report.html", day=day, rows=rows, total_people=len(people))


@app.route("/export.csv", methods=["GET"])
@login_required
def export_csv():
    people = {p["id"]: p for p in load_people()}
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["name", "role", "day", "check_in", "check_out", "note"])
    rows = []
    for a in load_attendance():
        p = people.get(a["person_id"], {"name": "?", "role": ""})
        rows.append((p["name"], p["role"], a["day"], a["check_in"], a["check_out"], a["note"], a["person_id"], int(a["id"] or 0)))
    for name, role, day, cin, cout, note, _pid, _id in sorted(rows, key=lambda r: (r[2], r[0].lower())):
        writer.writerow([name, role, day, cin, cout, note])
    return Response(
        buf.getvalue(), mimetype="text/csv",
        headers={"Content-Disposition": "attachment; filename=mim-attendence.csv"},
    )


@app.route("/login", methods=["GET", "POST"])
def login():
    error = ""
    if request.method == "POST":
        acc = auth.verify_login(DATA_DIR, request.form.get("username", ""),
                                request.form.get("password", ""))
        if acc:
            session.clear()
            session["mim_user"] = acc["username"]
            session["mim_role"] = acc["role"]
            session["mim_person_id"] = acc["person_id"]
            if acc["role"] == "worker":
                needs = passkey_required() and not passkeys.for_user(DATA_DIR, acc["username"])
                session["mim_needs_passkey"] = needs
                if needs:
                    return redirect(url_for("passkey_register_page"))
            else:
                session.pop("mim_needs_passkey", None)
            nxt = _safe_next(request.form.get("next", ""))
            if nxt:
                return redirect(nxt)
            return redirect(url_for("index") if acc["role"] == "admin" else url_for("worker_page"))
        error = "Username atau password salah"
    return render_template("login.html", error=error, next=_safe_next(request.args.get("next", "")),
                           needs_bootstrap=not auth.has_accounts(DATA_DIR))


@app.route("/logout", methods=["GET", "POST"])
def logout():
    session.clear()
    return redirect(url_for("login"))


@app.route("/settings", methods=["POST"])
def settings():
    payload = request.get_json(silent=True) or request.form
    lang = (payload.get("lang") or "").strip().lower()
    theme = (payload.get("theme") or "").strip().lower()
    if lang in TRANSLATIONS:
        session["mim_lang"] = lang
    if theme in ("light", "dark"):
        session["mim_theme"] = theme
    return jsonify({"ok": True, "lang": session.get("mim_lang", "ms"),
                    "theme": session.get("mim_theme", "dark")})


@app.route("/passkey/register", methods=["GET"])
@worker_required
def passkey_register_page():
    return render_template("passkey_register.html", username=current_account()["username"],
                           required=passkey_required())


@app.route("/passkey/register/options", methods=["POST"])
@login_required
def passkey_register_options():
    username = current_account()["username"]
    rp_id, _origin = rp_config()
    options = generate_registration_options(
        rp_id=rp_id, rp_name="MIM ATTENDENCE", user_name=username,
        user_id=hashlib.sha256(username.encode("utf-8")).digest(),
        user_display_name=username,
        authenticator_selection=AuthenticatorSelectionCriteria(
            user_verification=UserVerificationRequirement.REQUIRED,
        ),
        exclude_credentials=passkey_descriptors(passkeys.for_user(DATA_DIR, username)),
    )
    put_webauthn_challenge(options, "register", username)
    return Response(options_to_json(options), mimetype="application/json")


@app.route("/passkey/register/verify", methods=["POST"])
@login_required
def passkey_register_verify():
    username = current_account()["username"]
    challenge_hex = session.pop("mim_webauthn_challenge", "")
    purpose = session.pop("mim_webauthn_purpose", "")
    session.pop("mim_webauthn_username", None)
    rp_id, origin = rp_config()
    try:
        if purpose != "register" or not challenge_hex:
            raise ValueError("challenge WebAuthn tidak sepadan")
        verified = verify_registration_response(
            credential=request.get_json(silent=True) or {},
            expected_challenge=bytes.fromhex(challenge_hex),
            expected_rp_id=rp_id,
            expected_origin=origin,
            require_user_verification=True,
        )
        passkeys.add(DATA_DIR, username, verified.credential_id,
                     verified.credential_public_key, verified.sign_count)
        session.pop("mim_needs_passkey", None)
    except Exception as exc:
        return jsonify({"ok": False, "error": str(exc)}), 400
    return jsonify({"ok": True, "redirect": url_for("worker_page")})


@app.route("/passkey/login/options", methods=["POST"])
def passkey_login_options():
    payload = request.get_json(silent=True) or {}
    username = (payload.get("username") or "").strip().lower()
    keys = passkeys.for_user(DATA_DIR, username)
    if not keys:
        return jsonify({"ok": False, "error": "Tiada fingerprint/passkey untuk akaun ini"}), 404
    rp_id, _origin = rp_config()
    options = generate_authentication_options(
        rp_id=rp_id,
        allow_credentials=passkey_descriptors(keys),
        user_verification=UserVerificationRequirement.REQUIRED,
    )
    put_webauthn_challenge(options, "login", username)
    return Response(options_to_json(options), mimetype="application/json")


@app.route("/passkey/login/verify", methods=["POST"])
def passkey_login_verify():
    username = session.get("mim_webauthn_username", "")
    try:
        if session.get("mim_webauthn_purpose") != "login" or not username:
            raise ValueError("challenge WebAuthn tidak sepadan")
        verify_webauthn_assertion(request.get_json(silent=True) or {}, "login", username)
    except Exception as exc:
        session.pop("mim_webauthn_challenge", None)
        session.pop("mim_webauthn_purpose", None)
        session.pop("mim_webauthn_username", None)
        return jsonify({"ok": False, "error": str(exc)}), 400
    acc = auth.find_account(DATA_DIR, username)
    if not acc:
        session.pop("mim_webauthn_challenge", None)
        session.pop("mim_webauthn_purpose", None)
        session.pop("mim_webauthn_username", None)
        return jsonify({"ok": False, "error": "Akaun tidak wujud"}), 404
    session.clear()
    session["mim_user"] = acc["username"]
    session["mim_role"] = acc["role"]
    session["mim_person_id"] = acc["person_id"]
    target = url_for("index") if acc["role"] == "admin" else url_for("worker_page")
    return jsonify({"ok": True, "redirect": target})


@app.route("/passkey/clockin/options", methods=["POST"])
@worker_required
def passkey_clockin_options():
    acc = current_account()
    username = acc["username"]
    keys = passkeys.for_user(DATA_DIR, username)
    if not keys:
        return jsonify({"ok": False, "error": "Tiada fingerprint/passkey. Hubungi admin."}), 404
    rp_id, _origin = rp_config()
    options = generate_authentication_options(
        rp_id=rp_id,
        allow_credentials=passkey_descriptors(keys),
        user_verification=UserVerificationRequirement.REQUIRED,
    )
    put_webauthn_challenge(options, "clockin", username)
    return Response(options_to_json(options), mimetype="application/json")


@app.route("/admin/bootstrap", methods=["GET", "POST"])
def admin_bootstrap():
    if auth.has_accounts(DATA_DIR):
        return redirect(url_for("login"))
    error = ""
    if request.method == "POST":
        try:
            acc = auth.add_account(DATA_DIR, request.form.get("username", ""),
                                   request.form.get("password", ""), "admin", "")
            session.clear()
            session["mim_user"] = acc["username"]
            session["mim_role"] = "admin"
            session["mim_person_id"] = ""
            return redirect(url_for("index"))
        except ValueError as exc:
            error = str(exc)
    return render_template("bootstrap.html", error=error)


@app.route("/admin/accounts", methods=["GET", "POST"])
@admin_required
def accounts_page():
    error = ""
    if request.method == "POST":
        action = request.form.get("action", "")
        username = request.form.get("username", "")
        try:
            if action == "add":
                if auth.find_account(DATA_DIR, username):
                    raise ValueError("username sudah wujud")
                role = request.form.get("role", "worker")
                pid = request.form.get("person_id", "").strip()
                people = load_people()
                if role == "worker" and not pid:
                    name = clean(request.form.get("name", ""), MAX_NAME)
                    if not name:
                        raise ValueError("Isi nama pekerja atau pilih person_id")
                    if not _person_names_unique_ok(people, name):
                        raise ValueError("Nama pekerja itu sudah wujud")
                    row = {
                        "id": str(_next_id(people)),
                        "name": name,
                        "role": clean(request.form.get("staff_role", ""), MAX_ROLE),
                        "created_at": now_str(),
                    }
                    row.update(person_extra(request.form))
                    photo = save_person_photo(row["id"], request.files.get("photo"))
                    if photo:
                        row["photo_file"] = photo
                    people.append(row)
                    save_people(people)
                    pid = row["id"]
                elif role == "worker" and pid not in {p["id"] for p in people}:
                    raise ValueError("person_id tidak wujud dalam people.csv")
                auth.add_account(DATA_DIR, username, request.form.get("password", ""), role, pid)
            elif action == "delete":
                auth.delete_account(DATA_DIR, username)
            elif action == "reset":
                auth.set_password(DATA_DIR, username, request.form.get("password", ""))
            else:
                raise ValueError("tindakan tidak sah")
        except ValueError as exc:
            error = str(exc)
    return render_template("accounts.html", accounts=auth.load_accounts(DATA_DIR),
                           people=sorted(load_people(), key=lambda p: p["name"].lower()), error=error)



EDITABLE_FILES = {
    "people.csv": (PEOPLE_CSV, PEOPLE_FIELDS),
    "attendance.csv": (ATTENDANCE_CSV, ATTENDANCE_FIELDS),
    "salary.csv": (SALARY_CSV, payroll.SALARY_FIELDS),
    "ot.csv": (OT_CSV, payroll.OT_FIELDS),
    "location_logs.csv": (LOCATION_LOGS_CSV, tracking.LOCATION_FIELDS),
    "consent.csv": (CONSENT_CSV, tracking.CONSENT_FIELDS),
}


def _validate_editable(name, text):
    if name == "retention.json":
        try:
            obj = json.loads(text)
        except ValueError as exc:
            return False, f"JSON tidak sah: {exc}"
        if not isinstance(obj, dict):
            return False, "JSON mesti berbentuk objek"
        return True, ""
    expected = list(EDITABLE_FILES[name][1])
    reader = csv.reader(io.StringIO(text))
    try:
        header = next(reader)
    except StopIteration:
        return False, "CSV kosong"
    cleaned = [h.strip() for h in header]
    if cleaned != expected and cleaned != expected[:len(cleaned)]:
        return False, "header CSV tidak sepadan"
    for index, row in enumerate(reader, start=2):
        if len(row) != len(expected):
            return False, f"baris {index}: bilangan lajur tidak sepadan"
    return True, ""


def _editable_path(name):
    if name == "retention.json":
        return RETENTION_JSON
    return EDITABLE_FILES[name][0]


@app.route("/admin/console", methods=["GET"])
@admin_required
def admin_console():
    day = request.args.get("day") or today_str()
    rows = payroll.calculate_payroll(DATA_DIR)
    people = sorted(load_people(), key=lambda p: p["name"].lower())
    accounts = auth.load_accounts(DATA_DIR)
    return render_template("admin_console.html", day=day, rows=rows, fields=payroll.PAYROLL_FIELDS,
                           people=people, accounts=accounts,
                           attendance_count=len(load_attendance()),
                           logs_count=len(tracking.map_points(DATA_DIR)["history"]))


@app.route("/admin/files", methods=["GET", "POST"])
@admin_required
def admin_files():
    name = request.args.get("file") or request.form.get("file") or "people.csv"
    error = ""
    if name != "retention.json" and name not in EDITABLE_FILES:
        name = "people.csv"
        error = "Fail tidak dibenarkan"
    path = _editable_path(name)
    if request.method == "POST":
        text = request.form.get("content", "")
        ok, message = _validate_editable(name, text)
        if ok:
            _atomic_write(path, text if text.endswith("\n") else text + "\n")
        else:
            error = message
    try:
        with open(path, encoding="utf-8") as fh:
            content = fh.read()
    except OSError:
        content = ""
    return render_template("files.html", name=name, names=sorted(list(EDITABLE_FILES) + ["retention.json"]),
                           content=content, error=error,
                           editable_note="accounts.csv dikecualikan: guna Akaun; hash password tidak dipaparkan.")


@app.route("/photos/<person_id>", methods=["GET"])
@login_required
def person_photo(person_id):
    acc = current_account()
    if acc["role"] == "worker" and acc["person_id"] != str(person_id):
        abort(403)
    person = next((p for p in load_people() if p["id"] == str(person_id)), None)
    name = person["photo_file"] if person else ""
    if not name:
        name = next((f"{person_id}.{ext}" for ext in ("jpg", "png", "webp")
                     if os.path.exists(os.path.join(PHOTO_DIR, f"{person_id}.{ext}"))), "")
    if not PHOTO_RE.match(name):
        abort(404)
    path = os.path.join(PHOTO_DIR, name)
    if not os.path.exists(path):
        abort(404)
    ext = name.rsplit(".", 1)[-1]
    mimetype = {"jpg": "image/jpeg", "png": "image/png", "webp": "image/webp"}[ext]
    with open(path, "rb") as fh:
        data = fh.read()
    return Response(data, mimetype=mimetype)


@app.route("/my-profile", methods=["GET"])
@worker_required
def my_profile():
    acc = current_account()
    pid = acc["person_id"]
    person = next((p for p in load_people() if p["id"] == pid), None) if pid else None
    expiry = iso_date_or_empty(person["certificate_expires_at"]) if person else ""
    days_left = (date.fromisoformat(expiry) - date.today()).days if expiry else None
    photo_url = ""
    if pid and person:
        name = person["photo_file"]
        if PHOTO_RE.match(name) and os.path.exists(os.path.join(PHOTO_DIR, name)):
            photo_url = url_for("person_photo", person_id=pid)
    return render_template("my_profile.html", person=person, days_left=days_left,
                           linked=bool(pid), photo_url=photo_url)


@app.route("/my-payroll", methods=["GET"])
@worker_required
def my_payroll():
    acc = current_account()
    pid = acc["person_id"]
    default_from, default_to = default_period()
    period_from = request.args.get("from") or default_from
    period_to = request.args.get("to") or default_to
    rows = payroll.calculate_payroll(DATA_DIR, period_from, period_to, pid) if pid else []
    person = next((p for p in load_people() if p["id"] == pid), None)
    return render_template("my_payroll.html", rows=rows, person=person,
                           period_from=period_from, period_to=period_to, linked=bool(pid))


@app.route("/my-slip", methods=["GET"])
@worker_required
def my_slip():
    acc = current_account()
    pid = acc["person_id"]
    default_from, default_to = default_period()
    period_from = request.args.get("from") or default_from
    period_to = request.args.get("to") or default_to
    rows = payroll.calculate_payroll(DATA_DIR, period_from, period_to, pid) if pid else []
    person = next((p for p in load_people() if p["id"] == pid), None)
    return render_template("payslip.html", row=rows[0] if rows else None, person=person,
                           period_from=period_from, period_to=period_to,
                           generated_at=now_str(), linked=bool(pid))


@app.route("/offline.html", methods=["GET"])
def offline_page():
    return render_template("offline.html")


@app.route("/map", methods=["GET"])
@admin_required
def location_map():
    day = request.args.get("day") or ""
    person_id = request.args.get("person_id") or None
    data = tracking.map_points(DATA_DIR, day or None, person_id)
    people = sorted(load_people(), key=lambda p: p["name"].lower())
    return render_template("map.html", day=day, person_id=person_id or "", people=people,
                           count=data["count"], history_count=data["history_count"],
                           retention=tracking.retention_policy(DATA_DIR),
                           google_maps_key=google_maps_key())


@app.route("/api/locations", methods=["GET"])
@admin_required
def api_locations():
    day = request.args.get("day") or None
    person_id = request.args.get("person_id") or None
    event = request.args.get("event") or None
    return jsonify(tracking.map_points(DATA_DIR, day, person_id, event))


@app.route("/timeline", methods=["GET"])
@admin_required
def timeline():
    day = request.args.get("day") or ""
    person_id = request.args.get("person_id") or None
    rows = tracking.working_time_report(DATA_DIR, day or None, person_id)
    people = sorted(load_people(), key=lambda p: p["name"].lower())
    return render_template("timeline.html", rows=rows, day=day, person_id=person_id or "", people=people,
                           standard_start=tracking.STANDARD_START, standard_end=tracking.STANDARD_END,
                           standard_tz=tracking.STANDARD_TZ)


@app.route("/worker", methods=["GET"])
@worker_required
def worker_page():
    acc = current_account()
    people = sorted(load_people(), key=lambda p: p["name"].lower())
    period_from, period_to = default_period()
    salary_rows = payroll.calculate_payroll(DATA_DIR, period_from, period_to, acc["person_id"]) if acc["person_id"] else []
    has_passkey = bool(passkeys.for_user(DATA_DIR, acc["username"]))
    require_passkey = passkey_required()
    return render_template("worker.html", people=people, is_admin=acc["role"] == "admin",
                           has_passkey=has_passkey, passkey_required=require_passkey,
                           fallback_clockin=(require_passkey and acc["role"] == "worker"
                                             and not has_passkey and allow_no_passkey_clockin()),
                           salary_rows=salary_rows, period_from=period_from, period_to=period_to,
                           person_id=acc["person_id"],
                           standard_start=tracking.STANDARD_START, standard_end=tracking.STANDARD_END,
                           notice_version=tracking.NOTICE_VERSION)


@app.route("/worker/consent", methods=["POST"])
@worker_required
def worker_consent():
    person_id = worker_person_id(request.form)
    consent = request.form.get("consent_gps", "").strip()
    if person_id:
        tracking.set_gps_consent(DATA_DIR, person_id, consent, tracking.NOTICE_VERSION)
    return jsonify({"ok": True, "consent_gps": tracking.has_gps_consent(DATA_DIR, person_id)})


def _record_worker_gps(person_id, event, form):
    lat = form.get("lat") or form.get("latitude")
    lng = form.get("lng") or form.get("longitude")
    accuracy = form.get("accuracy_m") or form.get("accuracy")
    if lat in (None, "") or lng in (None, ""):
        return None
    if not tracking.has_gps_consent(DATA_DIR, person_id):
        raise PermissionError("GPS consent diperlukan")
    return tracking.record_location(DATA_DIR, person_id, lat, lng, accuracy,
                                    source="browser_gps", event=event,
                                    note=form.get("note", ""), require_consent=True)


@app.route("/worker/clockin", methods=["POST"])
@worker_required
def worker_clockin():
    acc = current_account()
    fallback_reason = None
    if passkey_required() and acc["role"] != "admin":
        if passkeys.for_user(DATA_DIR, acc["username"]):
            raw = request.form.get("webauthn_assertion")
            if not raw:
                payload = request.get_json(silent=True) or {}
                raw = payload.get("webauthn_assertion")
            if not raw:
                return jsonify({"ok": False, "error": "Fingerprint/passkey diperlukan untuk clock-in"}), 401
            try:
                verify_webauthn_assertion(json.loads(raw), "clockin", acc["username"])
            except Exception as exc:
                return jsonify({"ok": False, "error": f"Fingerprint gagal: {exc}"}), 400
        elif not allow_no_passkey_clockin():
            return jsonify({"ok": False, "error": "Fingerprint/passkey wajib untuk clock-in"}), 403
        else:
            fallback_reason = clean(request.form.get("fallback_reason"), 200)
    person_id = worker_person_id(request.form)
    if not person_id:
        return jsonify({"ok": False, "error": "person_id diperlukan"}), 400
    day = valid_day(request.form.get("day")) or tracking.today_str()
    try:
        _upsert_attendance(person_id, day, "check_in", now_str())
        if fallback_reason is not None:
            tag = "Fallback tanpa fingerprint: " + (fallback_reason or "peranti tiada fingerprint")
            attendance = load_attendance()
            row = next((a for a in attendance if a["person_id"] == person_id and a["day"] == day), None)
            if row and tag not in row.get("note", ""):
                existing = row.get("note", "")
                row["note"] = (existing + " | " + tag) if existing else tag
                save_attendance(attendance)
        loc = _record_worker_gps(person_id, "clock_in", request.form)
    except (ValueError, PermissionError) as exc:
        return jsonify({"ok": False, "error": str(exc)}), 400
    return jsonify({"ok": True, "event": "clock_in", "day": day,
                    "attendance_saved": True, "location_saved": bool(loc),
                    "fallback": fallback_reason is not None})


@app.route("/worker/clockout", methods=["POST"])
@worker_required
def worker_clockout():
    person_id = worker_person_id(request.form)
    if not person_id:
        return jsonify({"ok": False, "error": "person_id diperlukan"}), 400
    day = valid_day(request.form.get("day")) or tracking.today_str()
    try:
        _upsert_attendance(person_id, day, "check_out", now_str())
        loc = _record_worker_gps(person_id, "clock_out", request.form)
    except (ValueError, PermissionError) as exc:
        return jsonify({"ok": False, "error": str(exc)}), 400
    return jsonify({"ok": True, "event": "clock_out", "day": day,
                    "attendance_saved": True, "location_saved": bool(loc)})


@app.route("/worker/ping", methods=["POST"])
@worker_required
def worker_ping():
    person_id = worker_person_id(request.form)
    if not person_id:
        return jsonify({"ok": False, "error": "person_id diperlukan"}), 400
    try:
        loc = _record_worker_gps(person_id, "worker_ping", request.form)
    except (ValueError, PermissionError) as exc:
        return jsonify({"ok": False, "error": str(exc)}), 400
    return jsonify({"ok": True, "location_saved": bool(loc)})


@app.route("/record-location", methods=["POST"])
@worker_required
def record_location_route():
    person_id = worker_person_id(request.form)
    try:
        row = tracking.record_location(
            DATA_DIR, person_id,
            request.form.get("lat", request.form.get("latitude", "")),
            request.form.get("lng", request.form.get("longitude", "")),
            request.form.get("accuracy_m", request.form.get("accuracy", "")),
            request.form.get("timestamp") or None,
            request.form.get("source", "browser_gps"),
            request.form.get("event", "periodic"),
            request.form.get("note", ""),
            require_consent=True,
        )
    except (ValueError, PermissionError) as exc:
        return jsonify({"ok": False, "error": str(exc)}), 400
    return jsonify({"ok": True, "id": row["id"]})


@app.route("/auto-checkout", methods=["POST"])
@admin_required
def auto_checkout_route():
    day = valid_day(request.form.get("day")) or tracking.today_str()
    at = request.form.get("at", tracking.AUTO_CHECKOUT_TIME)
    return jsonify(tracking.apply_auto_checkout(DATA_DIR, day, at))


@app.route("/payroll", methods=["GET"])
@admin_required
def payroll_report():
    period_from = request.args.get("from") or request.args.get("period_from") or ""
    period_to = request.args.get("to") or request.args.get("period_to") or ""
    person_id = request.args.get("person_id") or None
    rows = payroll.calculate_payroll(DATA_DIR, period_from or None, period_to or None, person_id)
    people = sorted(load_people(), key=lambda p: p["name"].lower())
    return render_template(
        "payroll.html",
        rows=rows,
        people=people,
        period_from=period_from,
        period_to=period_to,
        person_id=person_id or "",
        salary_rows=load_salary(),
        ot_rows=load_ot(),
    )


@app.route("/export-payroll.csv", methods=["GET"])
@admin_required
def export_payroll_csv():
    period_from = request.args.get("from") or request.args.get("period_from") or None
    period_to = request.args.get("to") or request.args.get("period_to") or None
    person_id = request.args.get("person_id") or None
    return Response(
        payroll.payroll_csv(DATA_DIR, period_from, period_to, person_id),
        mimetype="text/csv",
        headers={"Content-Disposition": "attachment; filename=mim-attendence-payroll.csv"},
    )


@app.route("/admin/salary", methods=["POST"])
@admin_required
def admin_set_salary():
    """ADMIN SAJA (auth belum): masuk gaji + OT per jam. Tiada worker route."""
    person_id = request.form.get("person_id", "").strip()
    if person_id:
        rows = load_salary()
        salary_type = request.form.get("salary_type", "monthly").strip().lower()
        if salary_type not in payroll.SALARY_TYPES:
            salary_type = "monthly"
        new = {
            "id": str(_next_id(rows)),
            "person_id": person_id,
            "currency": clean(request.form.get("currency"), 8) or "MYR",
            "salary_type": salary_type,
            "base_salary": request.form.get("base_salary", "0").strip() or "0",
            "ot_rate_per_hour": request.form.get("ot_rate_per_hour", "0").strip() or "0",
            "standard_hours_per_day": request.form.get("standard_hours_per_day", str(tracking.STANDARD_HOURS_PER_DAY)).strip(),
            "effective_from": clean(request.form.get("effective_from"), 10),
            "note": clean(request.form.get("note"), MAX_NOTE),
        }
        # validasi admin: salary + OT/jam numerik >= 0; salary_type sah
        if not (_is_money(new["base_salary"]) and _is_money(new["ot_rate_per_hour"])
                and _is_money(new["standard_hours_per_day"] or "0")):
            return redirect(url_for("payroll_report"))
        # ganti rekod salary sedia ada untuk person_id + effective_from, atau append
        rows = [r for r in rows if not (r["person_id"] == person_id and r["effective_from"] == new["effective_from"])]
        rows.append(new)
        save_salary(rows)
    return redirect(url_for("payroll_report"))


@app.route("/admin/ot", methods=["POST"])
@admin_required
def admin_set_ot():
    """ADMIN SAJA (auth belum): masuk OT jam + lulus. OT hanya dibayar kalau approved."""
    person_id = request.form.get("person_id", "").strip()
    day = valid_day(request.form.get("day"))
    if person_id:
        rows = load_ot()
        ot_hours = request.form.get("ot_hours", "0").strip() or "0"
        approved = "1" if request.form.get("approved") in ("1", "true", "ya", "yes", "on") else "0"
        new = {
            "id": str(_next_id(rows)),
            "person_id": person_id,
            "day": day,
            "ot_hours": ot_hours,
            "approved": approved,
            "approved_by": clean(request.form.get("approved_by"), MAX_NAME),
            "note": clean(request.form.get("note"), MAX_NOTE),
        }
        if not _is_money(ot_hours):
            return redirect(url_for("payroll_report", **{"from": request.args.get("from", ""), "to": request.args.get("to", "")}))
        rows = [r for r in rows if not (r["person_id"] == person_id and r["day"] == day)]
        rows.append(new)
        save_ot(rows)
    return redirect(url_for("payroll_report", **{"from": request.args.get("from", ""), "to": request.args.get("to", "")}))


ensure_data_files()

if __name__ == "__main__":
    host = os.environ.get("MIM_HOST", "127.0.0.1").strip() or "127.0.0.1"
    port = int(os.environ.get("MIM_PORT", "5000") or 5000)
    default_debug = "1" if host in ("127.0.0.1", "localhost") else "0"
    debug = os.environ.get("MIM_DEBUG", default_debug).strip().lower() in ("1", "true", "ya")
    app.run(host=host, port=port, debug=debug)

"""MIM ATTENDENCE - sistem kehadiran harian.

Flask + CSV teks lokal. Tiada SQLite, tiada auth, tiada cloud.
Semua data/config/software berkaitan adalah fail senang admin edit.
Jalankan: .venv/bin/python app.py   # buka http://127.0.0.1:5000
"""

import csv
import functools
import hmac
import io
import json
import os
import shutil
from datetime import date, datetime

from flask import Flask, Response, jsonify, redirect, render_template, render_template_string, request, session, url_for

import payroll
import tracking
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
PEOPLE_FIELDS = ["id", "name", "role", "created_at"]
ATTENDANCE_FIELDS = ["id", "person_id", "day", "check_in", "check_out", "note"]
MAX_NAME = 120
MAX_ROLE = 120
MAX_NOTE = 500

app = Flask(__name__)
# Placeholder dev; production set MIM_SECRET_KEY dalam env, bukan dalam fail repo.
app.secret_key = os.environ.get("MIM_SECRET_KEY", "mim-attendence-dev")
app.config["SESSION_COOKIE_HTTPONLY"] = True
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
app.config["SESSION_COOKIE_SECURE"] = os.environ.get("MIM_SESSION_SECURE", "").lower() in ("1", "true", "ya")

PEOPLE_EXAMPLE = """id,name,role,created_at
1,Ali Bin Ali,Staff,2026-11-27 09:00:00
2,Siti Aminah,Admin,2026-11-27 09:00:00
"""

ATTENDANCE_EXAMPLE = """id,person_id,day,check_in,check_out,note
1,1,2026-11-27,2026-11-27 08:55:00,2026-11-27 17:05:00,
2,2,2026-11-27,2026-11-27 09:10:00,,Lewat sikit
"""


def ensure_data_files():
    """Cipta data dir + CSV kosong + .example kalau belum ada. Tidak overwrite edit admin."""
    os.makedirs(DATA_DIR, exist_ok=True)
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
        "- `people.csv`: `id,name,role,created_at`; `name` wajib, unique; `id` integer.\n"
        "- `attendance.csv`: `id,person_id,day,check_in,check_out,note`; "
        "`day` `YYYY-MM-DD`; masa `YYYY-MM-DD HH:MM:SS`; `person_id` kena match `people.id`; "
        "satu rekod per `person_id`+`day`; kosongkan `check_out` kalau belum check-out.\n"
        "- Contoh: `people.example.csv`, `attendance.example.csv`.\n"
        "- Backup sebelum edit manual; edit bila app **berhenti**; app juga atomic-write + `.bak`.\n"
        "- App boleh edit semua medan melalui UI; kalau edit CSV manual, pastikan format betul.\n"
        "- `person_id` padam di `people.csv` -> buang rekod `attendance.csv` miliknya.\n",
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


def now_str():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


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


@app.route("/", methods=["GET"])
def index():
    day = valid_day(request.args.get("day"))
    people = sorted(load_people(), key=lambda p: p["name"].lower())
    attendance = load_attendance()
    status = {a["person_id"]: a for a in attendance if a["day"] == day}
    total = len(people)
    hadir = sum(1 for p in people if status.get(p["id"]) and status[p["id"]]["check_in"])
    keluar = sum(1 for p in people if status.get(p["id"]) and status[p["id"]]["check_out"])
    return render_template(
        "index.html", day=day, people=people, status=status, total=total, hadir=hadir, keluar=keluar
    )


@app.route("/add", methods=["POST"])
def add_person():
    name = clean(request.form.get("name"), MAX_NAME)
    role = clean(request.form.get("role"), MAX_ROLE)
    if name:
        people = load_people()
        if _person_names_unique_ok(people, name):
            people.append({
                "id": str(_next_id(people)),
                "name": name,
                "role": role,
                "created_at": now_str(),
            })
            save_people(people)
    return redirect(url_for("index"))


@app.route("/person/<int:person_id>/edit", methods=["POST"])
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
                    break
            save_people(people)
    return redirect(url_for("index"))


@app.route("/person/<int:person_id>/delete", methods=["POST"])
def delete_person(person_id):
    pid = str(person_id)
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
def checkin(person_id):
    day = valid_day(request.form.get("day"))
    _upsert_attendance(person_id, day, "check_in", now_str())
    return redirect(url_for("index", day=day))


@app.route("/person/<int:person_id>/checkout", methods=["POST"])
def checkout(person_id):
    day = valid_day(request.form.get("day"))
    _upsert_attendance(person_id, day, "check_out", now_str())
    return redirect(url_for("index", day=day))


@app.route("/person/<int:person_id>/note", methods=["POST"])
def set_note(person_id):
    day = valid_day(request.form.get("day"))
    note = clean(request.form.get("note"), MAX_NOTE)
    _upsert_attendance(person_id, day, "note", note)
    return redirect(url_for("index", day=day))


@app.route("/report", methods=["GET"])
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


def _admin_enabled():
    return bool(os.environ.get("MIM_ADMIN_PIN"))


def _admin_ok():
    if not _admin_enabled():
        return True  # Termux local mode; production set MIM_ADMIN_PIN + HTTPS + CSRF
    return bool(session.get("mim_admin"))


def admin_required(view):
    @functools.wraps(view)
    def wrapped(*args, **kwargs):
        if not _admin_ok():
            return redirect(url_for("admin_login", next=request.path))
        return view(*args, **kwargs)
    return wrapped


def _worker_enabled():
    return bool(os.environ.get("MIM_WORKER_TOKEN"))


def _worker_ok():
    if not _worker_enabled():
        return True  # local mode; production set MIM_WORKER_TOKEN + HTTPS + per-worker token
    provided = request.headers.get("X-MIM-WORKER-TOKEN") or request.form.get("worker_token") or ""
    return hmac.compare_digest(provided, os.environ.get("MIM_WORKER_TOKEN", ""))


def worker_required(view):
    @functools.wraps(view)
    def wrapped(*args, **kwargs):
        if not _worker_ok():
            return jsonify({"ok": False, "error": "worker token diperlukan"}), 401
        return view(*args, **kwargs)
    return wrapped


@app.route("/admin/login", methods=["GET", "POST"])
def admin_login():
    if request.method == "POST":
        pin = request.form.get("pin", "")
        if _admin_enabled() and hmac.compare_digest(pin, os.environ.get("MIM_ADMIN_PIN", "")):
            session["mim_admin"] = True
            return redirect(url_for("payroll_report"))
        return render_template_string(ADMIN_LOGIN_HTML, error="PIN salah")
    return render_template_string(ADMIN_LOGIN_HTML, error=None)


@app.route("/admin/logout", methods=["GET", "POST"])
def admin_logout():
    session.pop("mim_admin", None)
    return redirect(url_for("index"))


ADMIN_LOGIN_HTML = """<!doctype html><html lang=ms><meta charset=utf-8><title>Admin</title>
<body><h1>MIM ATTENDENCE Admin</h1><form method=post><input name=pin type=password placeholder=PIN><button>Masuk</button></form>
<p>{{ error or '' }}</p><p class=muted>MIM_ADMIN_PIN env; tiada secrets dalam repo; HTTPS production perlu.</p></body></html>"""


@app.route("/map", methods=["GET"])
@admin_required
def location_map():
    day = request.args.get("day") or ""
    person_id = request.args.get("person_id") or None
    data = tracking.map_points(DATA_DIR, day or None, person_id)
    people = sorted(load_people(), key=lambda p: p["name"].lower())
    return render_template("map.html", day=day, person_id=person_id or "", people=people,
                           count=data["count"], history_count=data["history_count"],
                           retention=tracking.retention_policy(DATA_DIR))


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
def worker_page():
    people = sorted(load_people(), key=lambda p: p["name"].lower())
    return render_template("worker.html", people=people, token_required=_worker_enabled(),
                           standard_start=tracking.STANDARD_START, standard_end=tracking.STANDARD_END,
                           notice_version=tracking.NOTICE_VERSION)


@app.route("/worker/consent", methods=["POST"])
@worker_required
def worker_consent():
    person_id = request.form.get("person_id", "").strip()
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
    person_id = request.form.get("person_id", "").strip()
    if not person_id:
        return jsonify({"ok": False, "error": "person_id diperlukan"}), 400
    day = valid_day(request.form.get("day")) or tracking.today_str()
    try:
        _upsert_attendance(person_id, day, "check_in", now_str())
        loc = _record_worker_gps(person_id, "clock_in", request.form)
    except (ValueError, PermissionError) as exc:
        return jsonify({"ok": False, "error": str(exc)}), 400
    return jsonify({"ok": True, "event": "clock_in", "day": day, "location_saved": bool(loc)})


@app.route("/worker/clockout", methods=["POST"])
@worker_required
def worker_clockout():
    person_id = request.form.get("person_id", "").strip()
    if not person_id:
        return jsonify({"ok": False, "error": "person_id diperlukan"}), 400
    day = valid_day(request.form.get("day")) or tracking.today_str()
    try:
        _upsert_attendance(person_id, day, "check_out", now_str())
        loc = _record_worker_gps(person_id, "clock_out", request.form)
    except (ValueError, PermissionError) as exc:
        return jsonify({"ok": False, "error": str(exc)}), 400
    return jsonify({"ok": True, "event": "clock_out", "day": day, "location_saved": bool(loc)})


@app.route("/worker/ping", methods=["POST"])
@worker_required
def worker_ping():
    person_id = request.form.get("person_id", "").strip()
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
    person_id = request.form.get("person_id", "").strip()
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
    app.run(host="127.0.0.1", port=5000, debug=True)

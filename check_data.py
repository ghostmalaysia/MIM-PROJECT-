"""MIM ATTENDENCE - pemeriksa CSV admin.

Stdlib sahaja. Tidak edit data. Jalankan:
    .venv/bin/python check_data.py [data_dir]
Keluar 0 kalau OK, 1 kalau ada masalah.
"""

import csv
import os
import re
import sys
from datetime import date, datetime

import payroll
import tracking

PEOPLE_BASE_FIELDS = ["id", "name", "role", "created_at"]
PEOPLE_EXTRA_FIELDS = ["full_name", "ic_no", "phone_no", "email", "bank_name", "bank_account",
                       "certificate_name", "certificate_issued_at", "certificate_expires_at", "photo_file"]
PEOPLE_FIELDS = PEOPLE_BASE_FIELDS + PEOPLE_EXTRA_FIELDS
ATTENDANCE_FIELDS = ["id", "person_id", "day", "check_in", "check_out", "note"]
MAX_NAME = 120
MAX_ROLE = 120
MAX_NOTE = 500
DAY_FMT = "%Y-%m-%d"
TIME_FMT = "%Y-%m-%d %H:%M:%S"
IC_RE = re.compile(r"^[0-9]{6}-?[0-9]{2}-?[0-9]{4}$")
PHONE_RE = re.compile(r"^[0-9+\-() ]{7,20}$")
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
PHOTO_RE = re.compile(r"^[0-9]{1,10}\.(jpg|png|webp)$")


def _read(path, fields, problems, label):
    if not os.path.exists(path):
        problems.append(f"{label}: fail tiada: {path}")
        return [], []
    with open(path, encoding="utf-8", newline="") as fh:
        reader = csv.DictReader(fh)
        header = reader.fieldnames or []
        if header != fields and header != fields[:len(header)]:
            problems.append(f"{label}: header salah {header}; perlu {fields}")
        rows = []
        for i, row in enumerate(reader, start=2):  # baris 1 = header
            rows.append((i, {f: (row.get(f) or "").strip() for f in fields}))
    return header, rows


def _int(value):
    try:
        return int(value)
    except (ValueError, TypeError):
        return None


def _valid_day(value):
    try:
        date.fromisoformat(value)
        return True
    except ValueError:
        return False


def _valid_time(value):
    try:
        datetime.strptime(value, TIME_FMT)
        return True
    except ValueError:
        return False


def check_data(data_dir):
    problems = []
    people_path = os.path.join(data_dir, "people.csv")
    att_path = os.path.join(data_dir, "attendance.csv")

    _, people = _read(people_path, PEOPLE_FIELDS, problems, "people.csv")
    _, attendance = _read(att_path, ATTENDANCE_FIELDS, problems, "attendance.csv")

    seen_pid = {}
    seen_names = {}
    for lineno, p in people:
        pid = p["id"]
        num = _int(pid)
        if num is None:
            problems.append(f"people.csv:{lineno} id bukan integer: {pid!r}")
        elif num in seen_pid:
            problems.append(f"people.csv:{lineno} id duplicate {pid} (baris {seen_pid[num]})")
        else:
            seen_pid[num] = lineno
        name = p["name"]
        if not name:
            problems.append(f"people.csv:{lineno} name kosong")
        if len(name) > MAX_NAME:
            problems.append(f"people.csv:{lineno} name > {MAX_NAME}")
        key = name.lower()
        if key in seen_names:
            problems.append(f"people.csv:{lineno} name duplicate {name!r} (baris {seen_names[key]})")
        else:
            seen_names[key] = lineno
        if len(p["role"]) > MAX_ROLE:
            problems.append(f"people.csv:{lineno} role > {MAX_ROLE}")
        if p["created_at"] and not _valid_time(p["created_at"]):
            problems.append(f"people.csv:{lineno} created_at salah: {p['created_at']!r} (perlu {TIME_FMT})")
        for field in ("certificate_issued_at", "certificate_expires_at"):
            if p.get(field) and not _valid_day(p[field]):
                problems.append(f"people.csv:{lineno} {field} salah: {p[field]!r} (perlu {DAY_FMT})")
        if p.get("ic_no") and not IC_RE.match(p["ic_no"]):
            problems.append(f"people.csv:{lineno} ic_no tidak sah: {p['ic_no']!r}")
        if p.get("phone_no") and not PHONE_RE.match(p["phone_no"]):
            problems.append(f"people.csv:{lineno} phone_no tidak sah: {p['phone_no']!r}")
        if p.get("email") and not EMAIL_RE.match(p["email"]):
            problems.append(f"people.csv:{lineno} email tidak sah: {p['email']!r}")
        photo = p.get("photo_file", "")
        if photo:
            if not PHOTO_RE.match(photo):
                problems.append(f"people.csv:{lineno} photo_file tidak sah: {photo!r}")
            elif not os.path.exists(os.path.join(data_dir, "photos", photo)):
                problems.append(f"people.csv:{lineno} photo_file tiada: photos/{photo}")

    person_ids = set(seen_pid)
    seen_att_id = {}
    seen_person_day = {}
    for lineno, a in attendance:
        aid = _int(a["id"])
        if aid is None:
            problems.append(f"attendance.csv:{lineno} id bukan integer: {a['id']!r}")
        elif aid in seen_att_id:
            problems.append(f"attendance.csv:{lineno} id duplicate {aid} (baris {seen_att_id[aid]})")
        else:
            seen_att_id[aid] = lineno
        pid = _int(a["person_id"])
        if pid is None:
            problems.append(f"attendance.csv:{lineno} person_id bukan integer: {a['person_id']!r}")
        elif pid not in person_ids:
            problems.append(f"attendance.csv:{lineno} person_id {pid} tiada dalam people.csv")
        day = a["day"]
        if not _valid_day(day):
            problems.append(f"attendance.csv:{lineno} day salah: {day!r} (perlu {DAY_FMT})")
        key = (pid, day)
        if key in seen_person_day:
            problems.append(f"attendance.csv:{lineno} duplicate person_id+day {key} (baris {seen_person_day[key]})")
        else:
            seen_person_day[key] = lineno
        cin, cout = a["check_in"], a["check_out"]
        if cin and not _valid_time(cin):
            problems.append(f"attendance.csv:{lineno} check_in salah: {cin!r} (perlu {TIME_FMT} atau kosong)")
        if cout and not _valid_time(cout):
            problems.append(f"attendance.csv:{lineno} check_out salah: {cout!r} (perlu {TIME_FMT} atau kosong)")
        if cin and cout and _valid_time(cin) and _valid_time(cout):
            if datetime.strptime(cout, TIME_FMT) < datetime.strptime(cin, TIME_FMT):
                problems.append(f"attendance.csv:{lineno} check_out sebelum check_in")
        if len(a["note"]) > MAX_NOTE:
            problems.append(f"attendance.csv:{lineno} note > {MAX_NOTE}")

    _check_payroll(data_dir, person_ids, problems)
    _check_tracking(data_dir, person_ids, problems)
    return problems


def _num(value):
    try:
        return float(value)
    except (ValueError, TypeError):
        return None


def _check_payroll(data_dir, person_ids, problems):
    salary_path = os.path.join(data_dir, "salary.csv")
    ot_path = os.path.join(data_dir, "ot.csv")

    if os.path.exists(salary_path):
        _, salary = _read(salary_path, payroll.SALARY_FIELDS, problems, "salary.csv")
        for lineno, s in salary:
            pid = _int(s["person_id"])
            if pid is None:
                problems.append(f"salary.csv:{lineno} person_id bukan integer: {s['person_id']!r}")
            elif pid not in person_ids:
                problems.append(f"salary.csv:{lineno} person_id {pid} tiada dalam people.csv")
            for field in ("base_salary", "ot_rate_per_hour", "standard_hours_per_day"):
                val = s[field]
                if field == "standard_hours_per_day" and val == "":
                    continue
                n = _num(val)
                if n is None or n < 0:
                    problems.append(f"salary.csv:{lineno} {field} bukan nombor >= 0: {val!r}")
            if s["salary_type"].lower() not in payroll.SALARY_TYPES:
                problems.append(f"salary.csv:{lineno} salary_type salah: {s['salary_type']!r}; perlu {payroll.SALARY_TYPES}")
            if s["effective_from"] and not _valid_day(s["effective_from"]):
                problems.append(f"salary.csv:{lineno} effective_from salah: {s['effective_from']!r}")

    if os.path.exists(ot_path):
        _, ots = _read(ot_path, payroll.OT_FIELDS, problems, "ot.csv")
        for lineno, o in ots:
            pid = _int(o["person_id"])
            if pid is None:
                problems.append(f"ot.csv:{lineno} person_id bukan integer: {o['person_id']!r}")
            elif pid not in person_ids:
                problems.append(f"ot.csv:{lineno} person_id {pid} tiada dalam people.csv")
            if not _valid_day(o["day"]):
                problems.append(f"ot.csv:{lineno} day salah: {o['day']!r}")
            n = _num(o["ot_hours"])
            if n is None or n < 0:
                problems.append(f"ot.csv:{lineno} ot_hours bukan nombor >= 0: {o['ot_hours']!r}")


def main(argv):
    data_dir = argv[1] if len(argv) > 1 else os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")
    problems = check_data(data_dir)
    if problems:
        print("MIM ATTENDENCE CSV check: GAGAL")
        for p in problems:
            print(" -", p)
        return 1
    print(f"MIM ATTENDENCE CSV check: OK ({data_dir})")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))


def _check_tracking(data_dir, person_ids, problems):
    loc_path = os.path.join(data_dir, "location_logs.csv")
    consent_path = os.path.join(data_dir, "consent.csv")

    if os.path.exists(loc_path):
        _, logs = _read(loc_path, tracking.LOCATION_FIELDS, problems, "location_logs.csv")
        seen = {}
        for lineno, l in logs:
            pid = _int(l["person_id"])
            if pid is None:
                problems.append(f"location_logs.csv:{lineno} person_id bukan integer: {l['person_id']!r}")
            elif pid not in person_ids:
                problems.append(f"location_logs.csv:{lineno} person_id {pid} tiada dalam people.csv")
            lat = _num(l["lat"]); lng = _num(l["lng"]); acc = _num(l["accuracy_m"] or "0")
            if lat is None or not (-90 <= lat <= 90):
                problems.append(f"location_logs.csv:{lineno} lat salah: {l['lat']!r}")
            if lng is None or not (-180 <= lng <= 180):
                problems.append(f"location_logs.csv:{lineno} lng salah: {l['lng']!r}")
            if acc is None or acc < 0:
                problems.append(f"location_logs.csv:{lineno} accuracy_m salah: {l['accuracy_m']!r}")
            if not _valid_time(l["timestamp"]):
                problems.append(f"location_logs.csv:{lineno} timestamp salah: {l['timestamp']!r} (perlu {TIME_FMT})")
            if not _valid_day(l["day"]):
                problems.append(f"location_logs.csv:{lineno} day salah: {l['day']!r}")
            if l["event"] not in tracking.LOCATION_EVENTS:
                problems.append(f"location_logs.csv:{lineno} event salah: {l['event']!r}; perlu {tracking.LOCATION_EVENTS}")
            aid = _int(l["id"])
            if aid is not None:
                if aid in seen:
                    problems.append(f"location_logs.csv:{lineno} id duplicate {aid} (baris {seen[aid]})")
                seen[aid] = lineno

    if os.path.exists(consent_path):
        _, consent = _read(consent_path, tracking.CONSENT_FIELDS, problems, "consent.csv")
        for lineno, c in consent:
            pid = _int(c["person_id"])
            if pid is None:
                problems.append(f"consent.csv:{lineno} person_id bukan integer: {c['person_id']!r}")
            elif pid not in person_ids:
                problems.append(f"consent.csv:{lineno} person_id {pid} tiada dalam people.csv")
            if c["consent_gps"] not in ("0", "1", "true", "false", "ya", "tidak", "yes", "no"):
                problems.append(f"consent.csv:{lineno} consent_gps salah: {c['consent_gps']!r}")
            if c["consent_at"] and not _valid_time(c["consent_at"]):
                problems.append(f"consent.csv:{lineno} consent_at salah: {c['consent_at']!r}")

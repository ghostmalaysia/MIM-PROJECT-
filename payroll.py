"""MIM ATTENDENCE - salary engine beraturan (bukan LLM).

Kira gaji daripada CSV kehadiran + admin salary + OT diluluskan.
Tidak kira cukai/EPF/SOCSO/EIS/PCB/cuti/undang-undang. Admin review + export.
"""

import csv
import os
from datetime import date, datetime

MONEY_FIELDS = ("base_salary", "ot_rate_per_hour")
CURRENCY_DEFAULT = "MYR"
SALARY_TYPES = ("monthly", "daily", "hourly")
STANDARD_START = "08:30"
STANDARD_END = "17:30"
STANDARD_HOURS_PER_DAY = 9
STANDARD_TZ = "Asia/Kuala_Lumpur"
AUTO_CHECKOUT_TIME = "17:30"
DAY_FMT = "%Y-%m-%d"
TIME_FMT = "%Y-%m-%d %H:%M:%S"

SALARY_FIELDS = [
    "id", "person_id", "currency", "salary_type", "base_salary",
    "ot_rate_per_hour", "standard_hours_per_day", "effective_from", "note",
]
OT_FIELDS = ["id", "person_id", "day", "ot_hours", "approved", "approved_by", "note"]

PAYROLL_FIELDS = [
    "person_id", "name", "role", "currency", "salary_type",
    "period_from", "period_to", "worked_hours", "days_present",
    "base_salary", "base_pay", "approved_ot_hours", "ot_rate_per_hour",
    "ot_pay", "gross_pay", "suggested_ot_hours", "unapproved_ot_hours",
    "admin_review_required", "note",
]


def _money(value):
    try:
        return round(float(value or 0), 2)
    except (ValueError, TypeError):
        return 0.0


def _hours(value):
    return round(float(value or 0), 2)


def _read(path, fields):
    if not os.path.exists(path):
        return []
    with open(path, encoding="utf-8", newline="") as fh:
        return [{f: (row.get(f) or "").strip() for f in fields} for row in csv.DictReader(fh)]


def _write(path, fields, rows):
    import io
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=fields)
    w.writeheader()
    for r in rows:
        w.writerow({f: r.get(f, "") for f in fields})
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8", newline="") as fh:
        fh.write(buf.getvalue())
    os.replace(tmp, path)


def _parse_day(value):
    try:
        return date.fromisoformat(value)
    except (ValueError, TypeError):
        return None


def _parse_time(value):
    try:
        return datetime.strptime(value, TIME_FMT)
    except (ValueError, TypeError):
        return None


def _in_period(day_str, date_from, date_to):
    d = _parse_day(day_str)
    if not d:
        return False
    if date_from and d < date_from:
        return False
    if date_to and d > date_to:
        return False
    return True


def _truthy(value):
    return (value or "").strip().lower() in ("1", "true", "ya", "yes", "y", "ok", "approved")


def worked_hours(check_in, check_out):
    """Jam kerja; kosong kalau check_in/out tak sah atau check_out sebelum check_in."""
    cin = _parse_time(check_in)
    cout = _parse_time(check_out)
    if not cin or not cout or cout < cin:
        return 0.0
    return (cout - cin).total_seconds() / 3600.0


def _salary_for(salary_rows, person_id, as_of):
    """Pilih rekod salary admin terbaru effective_from <= as_of (atau tiada tarikh)."""
    candidates = []
    for s in salary_rows:
        if s["person_id"] != str(person_id):
            continue
        eff = _parse_day(s["effective_from"])
        if eff and as_of and eff > as_of:
            continue
        candidates.append((eff or date.min, s))
    if not candidates:
        return None
    candidates.sort(key=lambda x: x[0])
    return candidates[-1][1]


def calculate_payroll(data_dir, period_from=None, period_to=None, person_id=None):
    """Kembalikan list payroll per pekerja. period_from/period_to = YYYY-MM-DD."""
    date_from = _parse_day(period_from) if period_from else None
    date_to = _parse_day(period_to) if period_to else None
    as_of = date_to or date.today()

    people = _read(os.path.join(data_dir, "people.csv"), ["id", "name", "role", "created_at"])
    attendance = _read(os.path.join(data_dir, "attendance.csv"),
                       ["id", "person_id", "day", "check_in", "check_out", "note"])
    salary_rows = _read(os.path.join(data_dir, "salary.csv"), SALARY_FIELDS)
    ot_rows = _read(os.path.join(data_dir, "ot.csv"), OT_FIELDS)

    results = []
    for p in people:
        pid = p["id"]
        if person_id is not None and pid != str(person_id):
            continue

        hours = 0.0
        days = set()
        for a in attendance:
            if a["person_id"] != pid:
                continue
            if not _in_period(a["day"], date_from, date_to):
                continue
            if a["check_in"]:
                days.add(a["day"])
            hours += worked_hours(a["check_in"], a["check_out"])

        # OT diluluskan admin (approved) dalam tempoh
        approved_ot = 0.0
        unapproved_ot = 0.0
        for o in ot_rows:
            if o["person_id"] != pid:
                continue
            if not _in_period(o["day"], date_from, date_to):
                continue
            amt = _hours(o["ot_hours"])
            if _truthy(o["approved"]):
                approved_ot += amt
            else:
                unapproved_ot += amt

        # cadangan OT (tidak dibayar; admin perlu lulus) selepas standard_end 17:30
        sal = _salary_for(salary_rows, pid, as_of)
        standard = _money(sal["standard_hours_per_day"]) if sal else 0.0
        suggested_ot = 0.0
        for a in attendance:
            if a["person_id"] != pid or not _in_period(a["day"], date_from, date_to):
                continue
            cout = _parse_time(a["check_out"])
            if not cout:
                continue
            try:
                end = datetime.combine(date.fromisoformat(a["day"]), datetime.strptime(STANDARD_END, "%H:%M").time())
            except ValueError:
                continue
            suggested_ot += max(0.0, (cout - end).total_seconds() / 3600.0)

        if not sal:
            results.append({
                "person_id": pid, "name": p["name"], "role": p["role"],
                "currency": CURRENCY_DEFAULT, "salary_type": "",
                "period_from": period_from or "", "period_to": period_to or "",
                "worked_hours": _hours(hours), "days_present": len(days),
                "base_salary": "", "base_pay": "", "approved_ot_hours": _hours(approved_ot),
                "ot_rate_per_hour": "", "ot_pay": "", "gross_pay": "",
                "suggested_ot_hours": _hours(suggested_ot), "unapproved_ot_hours": _hours(unapproved_ot),
                "admin_review_required": "YA - tiada rekod salary admin",
                "note": "admin perlu masuk gaji + OT/jam",
            })
            continue

        currency = sal["currency"] or CURRENCY_DEFAULT
        salary_type = (sal["salary_type"] or "monthly").lower()
        base_salary = _money(sal["base_salary"])
        ot_rate = _money(sal["ot_rate_per_hour"])

        if salary_type == "daily":
            base_pay = round(base_salary * len(days), 2)
        elif salary_type == "hourly":
            base_pay = round(base_salary * hours, 2)
        else:  # monthly flat untuk tempoh; TIADA prorating automatik
            base_pay = base_salary

        ot_pay = round(approved_ot * ot_rate, 2)
        gross = round(base_pay + ot_pay, 2)

        review = []
        if unapproved_ot:
            review.append("OT belum diluluskan")
        if _hours(suggested_ot) != _hours(approved_ot):
            review.append("cadangan OT != OT diluluskan; admin semak")
        if hours and not days:
            review.append("hours w/o check-in?")

        results.append({
            "person_id": pid, "name": p["name"], "role": p["role"],
            "currency": currency, "salary_type": salary_type,
            "period_from": period_from or "", "period_to": period_to or "",
            "worked_hours": _hours(hours), "days_present": len(days),
            "base_salary": base_salary, "base_pay": base_pay,
            "approved_ot_hours": _hours(approved_ot), "ot_rate_per_hour": ot_rate,
            "ot_pay": ot_pay, "gross_pay": gross,
            "suggested_ot_hours": _hours(suggested_ot), "unapproved_ot_hours": _hours(unapproved_ot),
            "admin_review_required": "; ".join(review) if review else "",
            "note": sal["note"],
        })

    results.sort(key=lambda r: r["name"].lower())
    return results


def payroll_csv(data_dir, period_from=None, period_to=None, person_id=None):
    import io
    rows = calculate_payroll(data_dir, period_from, period_to, person_id)
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=PAYROLL_FIELDS)
    w.writeheader()
    for r in rows:
        w.writerow({f: r.get(f, "") for f in PAYROLL_FIELDS})
    return buf.getvalue()

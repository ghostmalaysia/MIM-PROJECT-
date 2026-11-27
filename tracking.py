"""MIM ATTENDENCE - GPS/location tracking + auto checkout + OT (CSV local).

App map guna OpenStreetMap/Leaflet (free) atau Google Maps bila API key dari env diset; tiada key dalam repo.
Privacy: consent + admin-only + retention; tiada production claim.
"""

import csv
import io
import os
import shutil
from datetime import date, datetime, time

DAY_FMT = "%Y-%m-%d"
TIME_FMT = "%Y-%m-%d %H:%M:%S"
STANDARD_START = "08:30"
STANDARD_END = "17:30"
STANDARD_HOURS_PER_DAY = 9
STANDARD_TZ = "Asia/Kuala_Lumpur"
AUTO_CHECKOUT_TIME = "17:30"
LOCATION_EVENTS = ("clock_in", "clock_out", "periodic", "manual", "worker_ping")

LOCATION_FIELDS = [
    "id", "person_id", "timestamp", "day", "lat", "lng",
    "accuracy_m", "source", "event", "note",
]
CONSENT_FIELDS = ["person_id", "consent_gps", "consent_at", "notice_version"]
NOTICE_VERSION = "mim-attendence-gps-v1"
RETENTION_DEFAULT = {
    "location_logs_days": 30,
    "attendance_days": 3650,
    "consent_days": 3650,
    "notes": "admin set; no automatic production deletion implemented; no secrets; no salary in location logs",
}
ATTENDANCE_FIELDS = ["id", "person_id", "day", "check_in", "check_out", "note"]


def _read(path, fields):
    if not os.path.exists(path):
        return []
    with open(path, encoding="utf-8", newline="") as fh:
        return [{f: (row.get(f) or "").strip() for f in fields} for row in csv.DictReader(fh)]


def _atomic_write(path, text):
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


def _write_csv(path, fields, rows):
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=fields)
    w.writeheader()
    for r in rows:
        w.writerow({f: r.get(f, "") for f in fields})
    _atomic_write(path, buf.getvalue())


def _num(value):
    try:
        return float(value)
    except (ValueError, TypeError):
        return None


def _valid_day(value):
    try:
        date.fromisoformat(value)
        return True
    except (ValueError, TypeError):
        return False


def _valid_time(value):
    try:
        datetime.strptime(value, TIME_FMT)
        return True
    except (ValueError, TypeError):
        return False


def _parse_time(value):
    try:
        return datetime.strptime(value, TIME_FMT)
    except (ValueError, TypeError):
        return None


def _hm(value):
    try:
        h, m = value.split(":")
        return time(int(h), int(m))
    except (ValueError, AttributeError):
        return time(0, 0)


def now_str():
    return datetime.now().strftime(TIME_FMT)


def today_str():
    return date.today().isoformat()


def _next_id(rows):
    mx = 0
    for r in rows:
        try:
            mx = max(mx, int(r.get("id") or 0))
        except ValueError:
            continue
    return mx + 1


def _truthy(v):
    return (v or "").strip().lower() in ("1", "true", "ya", "yes", "y", "on", "approved")


def has_gps_consent(data_dir, person_id):
    for c in _read(os.path.join(data_dir, "consent.csv"), CONSENT_FIELDS):
        if c["person_id"] == str(person_id) and _truthy(c["consent_gps"]):
            return True
    return False


def set_gps_consent(data_dir, person_id, consent_gps, notice_version=NOTICE_VERSION):
    path = os.path.join(data_dir, "consent.csv")
    rows = _read(path, CONSENT_FIELDS)
    pid = str(person_id)
    rows = [r for r in rows if r["person_id"] != pid]
    rows.append({
        "person_id": pid,
        "consent_gps": "1" if _truthy(str(consent_gps)) else "0",
        "consent_at": now_str(),
        "notice_version": notice_version,
    })
    _write_csv(path, CONSENT_FIELDS, rows)


def valid_location(lat, lng, accuracy_m=None):
    lat_n = _num(lat)
    lng_n = _num(lng)
    acc_n = _num(accuracy_m) if accuracy_m not in (None, "") else 0.0
    if lat_n is None or lng_n is None or acc_n is None:
        return False
    return -90 <= lat_n <= 90 and -180 <= lng_n <= 180 and acc_n >= 0


def record_location(data_dir, person_id, lat, lng, accuracy_m=None, timestamp=None,
                    source="browser_gps", event="periodic", note="", require_consent=True):
    """Simpan satu location log. Lokasi sensitif; tiada output secrets; perlu consent."""
    if event not in LOCATION_EVENTS:
        event = "periodic"
    if not valid_location(lat, lng, accuracy_m):
        raise ValueError("lat/lng/accuracy tidak sah")
    ts = timestamp or now_str()
    if not _valid_time(ts):
        ts = now_str()
    day = ts.split(" ")[0]
    if not _valid_day(day):
        day = today_str()
    if require_consent and not has_gps_consent(data_dir, person_id):
        raise PermissionError("GPS consent diperlukan")
    path = os.path.join(data_dir, "location_logs.csv")
    rows = _read(path, LOCATION_FIELDS)
    row = {
        "id": str(_next_id(rows)),
        "person_id": str(person_id),
        "timestamp": ts,
        "day": day,
        "lat": str(float(lat)),
        "lng": str(float(lng)),
        "accuracy_m": str(float(accuracy_m or 0)),
        "source": (source or "browser_gps")[:80],
        "event": event,
        "note": (note or "")[:500],
    }
    rows.append(row)
    _write_csv(path, LOCATION_FIELDS, rows)
    return row


def worked_hours(check_in, check_out):
    cin = _parse_time(check_in)
    cout = _parse_time(check_out)
    if not cin or not cout or cout < cin:
        return 0.0
    return round((cout - cin).total_seconds() / 3600.0, 2)


def _standard_end_dt(day, standard_end=STANDARD_END):
    return datetime.combine(date.fromisoformat(day), _hm(standard_end))


def suggested_ot_hours(check_in, check_out, day, standard_end=STANDARD_END):
    """OT selepas 5:30pm; suggested sahaja; admin perlu approved ot.csv; no auto pay."""
    cout = _parse_time(check_out)
    if not cout:
        return 0.0
    try:
        end = _standard_end_dt(day, standard_end)
    except ValueError:
        return 0.0
    return round(max(0.0, (cout - end).total_seconds() / 3600.0), 2)


def apply_auto_checkout(data_dir, day=None, at=AUTO_CHECKOUT_TIME, source="auto_17_30"):
    """Auto checkout missing check_out at day 17:30. No OT auto-pay; no source column; note append."""
    day = day or today_str()
    att_path = os.path.join(data_dir, "attendance.csv")
    attendance = _read(att_path, ATTENDANCE_FIELDS)
    stamp = f"{day} {_hm(at).strftime('%H:%M')}:00"
    changed = []
    for a in attendance:
        if a["day"] != day or not a["check_in"] or a["check_out"]:
            continue
        a["check_out"] = stamp
        a["note"] = (a["note"] + " " + f"[auto checkout {at} {source}]").strip()
        changed.append(a["id"])
    if changed:
        _write_csv(att_path, ATTENDANCE_FIELDS, attendance)
    return {"day": day, "at": at, "changed_ids": changed, "count": len(changed), "note": "OT suggested; admin approve ot.csv"}


def working_time_report(data_dir, day=None, person_id=None):
    """Timeline per pekerja: check in/out + worked + suggested OT + latest location."""
    attendance = _read(os.path.join(data_dir, "attendance.csv"), ATTENDANCE_FIELDS)
    people = _read(os.path.join(data_dir, "people.csv"), ["id", "name", "role", "created_at"])
    names = {p["id"]: p for p in people}
    logs = _read(os.path.join(data_dir, "location_logs.csv"), LOCATION_FIELDS)
    out = []
    for a in attendance:
        if day and a["day"] != day:
            continue
        if person_id is not None and a["person_id"] != str(person_id):
            continue
        related = [l for l in logs if l["person_id"] == a["person_id"] and l["day"] == a["day"]]
        related.sort(key=lambda l: l["timestamp"])
        last = related[-1] if related else None
        p = names.get(a["person_id"], {"name": "?", "role": ""})
        out.append({
            "person_id": a["person_id"], "name": p["name"], "role": p["role"], "day": a["day"],
            "check_in": a["check_in"], "check_out": a["check_out"],
            "worked_hours": worked_hours(a["check_in"], a["check_out"]),
            "suggested_ot_hours": suggested_ot_hours(a["check_in"], a["check_out"], a["day"]),
            "note": a["note"],
            "last_lat": last["lat"] if last else "",
            "last_lng": last["lng"] if last else "",
            "last_accuracy_m": last["accuracy_m"] if last else "",
            "last_location_at": last["timestamp"] if last else "",
            "last_event": last["event"] if last else "",
        })
    out.sort(key=lambda r: (r["day"], r["name"].lower()))
    return out


def map_points(data_dir, day=None, person_id=None, event=None):
    """One map semua pekerja latest + timeline source; no secrets."""
    people = {p["id"]: p for p in _read(os.path.join(data_dir, "people.csv"), ["id", "name", "role", "created_at"])}
    logs = _read(os.path.join(data_dir, "location_logs.csv"), LOCATION_FIELDS)
    filtered = []
    for l in logs:
        if day and l["day"] != day:
            continue
        if person_id is not None and l["person_id"] != str(person_id):
            continue
        if event and l["event"] != event:
            continue
        filtered.append(l)
    latest = {}
    for l in sorted(filtered, key=lambda x: x["timestamp"]):
        p = people.get(l["person_id"], {"name": "?", "role": ""})
        latest[l["person_id"]] = {
            "person_id": l["person_id"], "name": p["name"], "role": p["role"],
            "lat": float(l["lat"]), "lng": float(l["lng"]), "accuracy_m": float(l["accuracy_m"] or 0),
            "timestamp": l["timestamp"], "day": l["day"], "event": l["event"], "note": l["note"],
        }
    points = sorted(latest.values(), key=lambda x: x["name"].lower())
    history = [{**l, "name": people.get(l["person_id"], {}).get("name", "?")} for l in filtered]
    history.sort(key=lambda x: x["timestamp"], reverse=True)
    return {"latest": points, "history": history, "count": len(points), "history_count": len(history)}


def retention_policy(data_dir):
    import json
    path = os.path.join(data_dir, "retention.json")
    if not os.path.exists(path):
        return RETENTION_DEFAULT
    try:
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    except (ValueError, OSError):
        return RETENTION_DEFAULT

"""MIM ATTENDENCE - akaun log masuk admin/worker (CSV lokal, password hash).

Tiada password plaintext dalam CSV; guna werkzeug.security (datang bersama Flask).
"""

import csv
import io
import os
import re
import shutil
from datetime import datetime

from werkzeug.security import check_password_hash, generate_password_hash

ACCOUNT_FIELDS = ["username", "password_hash", "role", "person_id", "created_at"]
ROLES = ("admin", "worker")
USERNAME_RE = re.compile(r"^[a-z0-9._-]{3,60}$")
MIN_PASSWORD = 8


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


def path_for(data_dir):
    return os.path.join(data_dir, "accounts.csv")


def load_accounts(data_dir):
    path = path_for(data_dir)
    if not os.path.exists(path):
        return []
    with open(path, encoding="utf-8", newline="") as fh:
        return [{f: (row.get(f) or "").strip() for f in ACCOUNT_FIELDS} for row in csv.DictReader(fh)]


def save_accounts(data_dir, rows):
    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=ACCOUNT_FIELDS)
    writer.writeheader()
    for row in rows:
        writer.writerow({f: row.get(f, "") for f in ACCOUNT_FIELDS})
    _atomic_write(path_for(data_dir), buf.getvalue())


def normalize_username(value):
    return (value or "").strip().lower()


def valid_username(value):
    return bool(USERNAME_RE.match(normalize_username(value)))


def valid_password(value):
    return isinstance(value, str) and len(value) >= MIN_PASSWORD


def find_account(data_dir, username):
    name = normalize_username(username)
    for acc in load_accounts(data_dir):
        if acc["username"] == name:
            return acc
    return None


def find_for_person(data_dir, person_id):
    pid = str(person_id or "")
    for acc in load_accounts(data_dir):
        if acc["person_id"] == pid:
            return acc
    return None


def verify_login(data_dir, username, password):
    acc = find_account(data_dir, username)
    if not acc or not isinstance(password, str):
        return None
    if not check_password_hash(acc["password_hash"], password):
        return None
    return acc


def add_account(data_dir, username, password, role, person_id=""):
    name = normalize_username(username)
    if not valid_username(name):
        raise ValueError("username tidak sah (3-60 aksara: a-z 0-9 . _ -)")
    if not valid_password(password):
        raise ValueError(f"password minimum {MIN_PASSWORD} aksara")
    if role not in ROLES:
        raise ValueError("role tidak sah")
    if find_account(data_dir, name):
        raise ValueError("username sudah wujud")
    rows = load_accounts(data_dir)
    rows.append({
        "username": name,
        "password_hash": generate_password_hash(password),
        "role": role,
        "person_id": str(person_id or ""),
        "created_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    })
    save_accounts(data_dir, rows)
    return find_account(data_dir, name)


def set_password(data_dir, username, password):
    if not valid_password(password):
        raise ValueError(f"password minimum {MIN_PASSWORD} aksara")
    rows = load_accounts(data_dir)
    updated = False
    for acc in rows:
        if acc["username"] == normalize_username(username):
            acc["password_hash"] = generate_password_hash(password)
            updated = True
    if not updated:
        raise ValueError("username tidak dijumpai")
    save_accounts(data_dir, rows)


def delete_account(data_dir, username):
    name = normalize_username(username)
    rows = load_accounts(data_dir)
    kept = [acc for acc in rows if acc["username"] != name]
    if len(kept) == len(rows):
        raise ValueError("username tidak dijumpai")
    save_accounts(data_dir, kept)


def has_accounts(data_dir):
    return bool(load_accounts(data_dir))

"""MIM ATTENDENCE - simpan credential passkey/WebAuthn (bukan password)."""

import csv
import io
import os
import shutil
from datetime import datetime

from webauthn.helpers import base64url_to_bytes, bytes_to_base64url

FIELDS = ["username", "credential_id", "public_key", "sign_count", "created_at"]


def path_for(data_dir):
    return os.path.join(data_dir, "passkeys.csv")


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


def load(data_dir):
    path = path_for(data_dir)
    if not os.path.exists(path):
        return []
    with open(path, encoding="utf-8", newline="") as fh:
        return [{f: (row.get(f) or "").strip() for f in FIELDS} for row in csv.DictReader(fh)]


def save(data_dir, rows):
    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=FIELDS)
    writer.writeheader()
    for row in rows:
        writer.writerow({f: row.get(f, "") for f in FIELDS})
    _atomic_write(path_for(data_dir), buf.getvalue())


def for_user(data_dir, username):
    name = (username or "").strip().lower()
    return [k for k in load(data_dir) if k["username"] == name]


def add(data_dir, username, credential_id, public_key, sign_count=0):
    rows = load(data_dir)
    cid = bytes_to_base64url(credential_id)
    rows = [r for r in rows if not (r["username"] == username and r["credential_id"] == cid)]
    rows.append({
        "username": username,
        "credential_id": cid,
        "public_key": bytes_to_base64url(public_key),
        "sign_count": str(int(sign_count or 0)),
        "created_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    })
    save(data_dir, rows)


def update_sign_count(data_dir, credential_id, sign_count):
    cid = bytes_to_base64url(credential_id)
    rows = load(data_dir)
    for row in rows:
        if row["credential_id"] == cid:
            row["sign_count"] = str(int(sign_count or 0))
    save(data_dir, rows)


def credential_bytes(row):
    return base64url_to_bytes(row["credential_id"])

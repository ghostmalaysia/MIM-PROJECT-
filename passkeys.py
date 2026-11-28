"""MIM ATTENDENCE - simpan credential passkey/WebAuthn (bukan password)."""

import csv
import os
from datetime import datetime

from webauthn.helpers import base64url_to_bytes, bytes_to_base64url

import storage_lock

FIELDS = ["username", "credential_id", "public_key", "sign_count", "created_at"]


def path_for(data_dir):
    return os.path.join(data_dir, "passkeys.csv")


def _atomic_write(path, text):
    storage_lock.atomic_write(path, text)


def _mutate(data_dir, mutate):
    return storage_lock.mutate_csv(path_for(data_dir), FIELDS, mutate)


def load(data_dir):
    path = path_for(data_dir)
    if not os.path.exists(path):
        return []
    with open(path, encoding="utf-8", newline="") as fh:
        return [{f: (row.get(f) or "").strip() for f in FIELDS} for row in csv.DictReader(fh)]


def save(data_dir, rows):
    with storage_lock.locked(path_for(data_dir)):
        storage_lock.write_csv_unlocked(path_for(data_dir), FIELDS, rows)


def for_user(data_dir, username):
    name = (username or "").strip().lower()
    return [k for k in load(data_dir) if k["username"] == name]


def add(data_dir, username, credential_id, public_key, sign_count=0):
    cid = bytes_to_base64url(credential_id)

    def mutate(rows):
        rows[:] = [r for r in rows if not (r["username"] == username and r["credential_id"] == cid)]
        rows.append({
            "username": username,
            "credential_id": cid,
            "public_key": bytes_to_base64url(public_key),
            "sign_count": str(int(sign_count or 0)),
            "created_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        })

    _mutate(data_dir, mutate)


def update_sign_count(data_dir, credential_id, sign_count):
    cid = bytes_to_base64url(credential_id)

    def mutate(rows):
        for row in rows:
            if row["credential_id"] == cid:
                row["sign_count"] = str(int(sign_count or 0))

    _mutate(data_dir, mutate)


def credential_bytes(row):
    return base64url_to_bytes(row["credential_id"])

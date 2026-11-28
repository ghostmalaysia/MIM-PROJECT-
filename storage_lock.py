import contextlib
import csv
import io
import os
import shutil
import threading

try:
    import fcntl
except ImportError:
    fcntl = None

_REGISTRY_LOCK = threading.Lock()
_THREAD_LOCKS = {}


@contextlib.contextmanager
def locked(path):
    key = os.path.abspath(path)
    with _REGISTRY_LOCK:
        thread_lock = _THREAD_LOCKS.setdefault(key, threading.RLock())
    os.makedirs(os.path.dirname(key) or ".", exist_ok=True)
    if fcntl is None:
        with thread_lock:
            yield
        return
    with open(key + ".lock", "a+") as fh:
        fcntl.flock(fh.fileno(), fcntl.LOCK_EX)
        try:
            with thread_lock:
                yield
        finally:
            fcntl.flock(fh.fileno(), fcntl.LOCK_UN)


def read_csv(path, fields):
    if not os.path.exists(path):
        return []
    with open(path, encoding="utf-8", newline="") as fh:
        return [{f: (row.get(f) or "").strip() for f in fields} for row in csv.DictReader(fh)]


def write_text_unlocked(path, text):
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    if os.path.exists(path):
        try:
            shutil.copy2(path, path + ".bak")
        except OSError:
            pass
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8", newline="") as fh:
        fh.write(text)
    os.replace(tmp, path)


def atomic_write(path, text):
    with locked(path):
        write_text_unlocked(path, text)


def write_csv_unlocked(path, fields, rows):
    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=fields)
    writer.writeheader()
    for row in rows:
        writer.writerow({f: row.get(f, "") for f in fields})
    write_text_unlocked(path, buf.getvalue())


def mutate_csv(path, fields, mutate):
    with locked(path):
        rows = read_csv(path, fields)
        result = mutate(rows)
        if result is not False:
            write_csv_unlocked(path, fields, rows)
        return result

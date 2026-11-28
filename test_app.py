"""Unittest untuk MIM ATTENDENCE CSV-first (stdlib sahaja; tiada pytest perlu)."""

import io
import os
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch

# Guna data dir sementara sebelum import app.
_tmp = tempfile.mkdtemp(prefix="mim-attendence-test-")
os.environ["MIM_ATTENDENCE_DATA"] = _tmp

import app  # noqa: E402


class AttendenceCsvTest(unittest.TestCase):
    def setUp(self):
        # reset CSV sementara
        with open(app.PEOPLE_CSV, "w", encoding="utf-8", newline="") as fh:
            fh.write(",".join(app.PEOPLE_FIELDS) + "\n")
        with open(app.ATTENDANCE_CSV, "w", encoding="utf-8", newline="") as fh:
            fh.write(",".join(app.ATTENDANCE_FIELDS) + "\n")
        with open(app.auth.path_for(_tmp), "w", encoding="utf-8", newline="") as fh:
            fh.write(",".join(app.auth.ACCOUNT_FIELDS) + "\n")
        with open(app.passkeys.path_for(_tmp), "w", encoding="utf-8", newline="") as fh:
            fh.write(",".join(app.passkeys.FIELDS) + "\n")
        self.client = app.app.test_client()
        self.assertEqual(self.client.post("/admin/bootstrap", data={
            "username": "admin", "password": "admin12345"
        }).status_code, 302)

    def _add(self, name, role=""):
        return self.client.post("/add", data={"name": name, "role": role}, follow_redirects=True)

    def _pid(self, name):
        for p in app.load_people():
            if p["name"] == name:
                return p["id"]
        raise AssertionError("person not found: " + name)

    def _seed_passkey(self, username):
        app.passkeys.add(_tmp, username, (username + "-credential").encode("utf-8"), b"public-key")

    def test_index_ok(self):
        page = self.client.get("/")
        self.assertEqual(page.status_code, 200)
        self.assertIn(b'class="role-badge">admin</span>', page.data)

    def test_data_files_and_admin_docs_created(self):
        for fn in ["people.csv", "attendance.csv", "people.example.csv", "attendance.example.csv", "README.md"]:
            self.assertTrue(os.path.exists(os.path.join(_tmp, fn)), fn)
        with open(app.PEOPLE_CSV, encoding="utf-8") as fh:
            self.assertTrue(fh.readline().startswith("id,name,role,created_at"))

    def test_add_person_and_empty_name_ignored(self):
        self.assertEqual(self._add("Ali", "staff").status_code, 200)
        self.assertEqual(self._add("").status_code, 200)
        self.assertEqual(self._add("   ").status_code, 200)
        names = [p["name"] for p in app.load_people()]
        self.assertEqual(names, ["Ali"])

    def test_duplicate_name_ignored_case_insensitive(self):
        self._add("Ali")
        self._add("ali")
        self.assertEqual(len(app.load_people()), 1)

    def test_name_length_capped(self):
        self._add("X" * 500)
        self.assertLessEqual(len(app.load_people()[0]["name"]), app.MAX_NAME)

    def test_checkin_checkout_and_unique_per_day(self):
        self._add("Siti")
        pid = self._pid("Siti")
        day = app.today_str()
        self.client.post(f"/person/{pid}/checkin", data={"day": day})
        self.client.post(f"/person/{pid}/checkout", data={"day": day})
        rows = [a for a in app.load_attendance() if a["person_id"] == pid and a["day"] == day]
        self.assertEqual(len(rows), 1)
        self.assertTrue(rows[0]["check_in"])
        self.assertTrue(rows[0]["check_out"])

    def test_concurrent_clockins_do_not_lose_rows(self):
        day = app.today_str()
        names = [f"Worker{i:02d}" for i in range(24)]
        for name in names:
            self._add(name)
        pids = [self._pid(name) for name in names]
        with ThreadPoolExecutor(max_workers=8) as pool:
            list(pool.map(lambda pid: app._upsert_attendance(pid, day, "check_in", app.now_str()), pids))
        rows = [a for a in app.load_attendance() if a["day"] == day and a["check_in"]]
        self.assertEqual(len(rows), len(names))
        self.assertEqual(len({a["person_id"] for a in rows}), len(names))

    def test_invalid_day_falls_back_to_today(self):
        self.assertEqual(app.valid_day("not-a-date"), app.today_str())
        self.assertEqual(app.valid_day(""), app.today_str())
        self.assertEqual(app.valid_day("2026-01-02"), "2026-01-02")

    def test_note_saved(self):
        self._add("Ahmad")
        pid = self._pid("Ahmad")
        day = app.today_str()
        self.client.post(f"/person/{pid}/note", data={"day": day, "note": "lewat 10 minit"})
        rows = [a for a in app.load_attendance() if a["person_id"] == pid and a["day"] == day]
        self.assertEqual(rows[0]["note"], "lewat 10 minit")

    def test_edit_person_and_duplicate_name_ignored(self):
        self._add("Ali")
        self._add("Bob")
        ali = self._pid("Ali")
        self.client.post(f"/person/{ali}/edit", data={"name": "Ali Bin", "role": "ketua"})
        self.assertEqual(self._pid("Ali Bin"), ali)
        self.client.post(f"/person/{ali}/edit", data={"name": "Bob", "role": "x"})
        names = [p["name"] for p in app.load_people()]
        self.assertIn("Ali Bin", names)
        self.assertIn("Bob", names)

    def test_delete_person_removes_attendance(self):
        self._add("Temp")
        pid = self._pid("Temp")
        self.client.post(f"/person/{pid}/checkin", data={"day": app.today_str()})
        self.client.post(f"/person/{pid}/delete")
        self.assertEqual(len(app.load_people()), 0)
        self.assertEqual(len(app.load_attendance()), 0)

    def test_report_and_csv(self):
        self._add("Zara")
        pid = self._pid("Zara")
        day = app.today_str()
        self.client.post(f"/person/{pid}/checkin", data={"day": day})
        rep = self.client.get("/report?day=" + day)
        self.assertEqual(rep.status_code, 200)
        self.assertIn(b"Zara", rep.data)
        csv_resp = self.client.get("/export.csv")
        self.assertEqual(csv_resp.status_code, 200)
        self.assertIn(b"name,role,day,check_in,check_out,note", csv_resp.data)
        self.assertIn(b"Zara", csv_resp.data)

    def test_html_escaping_xss(self):
        self._add("<script>alert(1)</script>")
        resp = self.client.get("/")
        self.assertNotIn(b"<script>alert(1)</script>", resp.data)

    def test_admin_can_edit_plain_csv_manually(self):
        # admin edit manual seperti notepad/Excel, tiada DB tool
        with open(app.PEOPLE_CSV, "w", encoding="utf-8", newline="") as fh:
            fh.write("id,name,role,created_at\n5,Manual Admin,Boss,2026-11-27 09:00:00\n")
        with open(app.ATTENDANCE_CSV, "w", encoding="utf-8", newline="") as fh:
            fh.write("id,person_id,day,check_in,check_out,note\n1,5,2026-11-27,2026-11-27 08:00:00,,manual\n")
        resp = self.client.get("/?day=2026-11-27")
        self.assertEqual(resp.status_code, 200)
        self.assertIn(b"Manual Admin", resp.data)
        self.assertIn(b"manual", resp.data)


    def test_map_uses_google_maps_key_from_env(self):
        with patch.dict(os.environ, {"MIM_GOOGLE_MAPS_API_KEY": "test-key"}):
            resp = self.client.get("/map")
        self.assertEqual(resp.status_code, 200)
        self.assertIn(b"maps.googleapis.com/maps/api/js", resp.data)
        self.assertIn(b"test-key", resp.data)
        self.assertNotIn(b"leaflet", resp.data.lower())

    def test_map_without_key_shows_warning(self):
        with patch.dict(os.environ, {}, clear=False):
            os.environ.pop("MIM_GOOGLE_MAPS_API_KEY", None)
            resp = self.client.get("/map")
        self.assertEqual(resp.status_code, 200)
        self.assertIn(b"MIM_GOOGLE_MAPS_API_KEY", resp.data)
        self.assertIn(b"unpkg.com/leaflet", resp.data)
        self.assertIn(b"tile.openstreetmap.org", resp.data)
        self.assertNotIn(b"maps.googleapis.com/maps/api/js", resp.data)


    def test_bootstrap_only_once_and_login_rejects_bad_password(self):
        self.assertEqual(self.client.get("/admin/bootstrap").status_code, 302)
        self.assertEqual(self.client.get("/login").status_code, 200)
        client = app.app.test_client()
        self.assertEqual(client.post("/login", data={
            "username": "admin", "password": "salah"
        }).status_code, 200)
        self.assertEqual(client.post("/login", data={
            "username": "admin", "password": "admin12345"
        }).status_code, 302)

    def test_worker_sees_only_own_payroll_and_slip(self):
        self._add("Ali")
        ali = self._pid("Ali")
        self._add("Siti")
        siti = self._pid("Siti")
        day = app.today_str()
        self.client.post(f"/person/{ali}/checkin", data={"day": day})
        self.client.post(f"/person/{siti}/checkin", data={"day": day})
        with open(app.SALARY_CSV, "w", encoding="utf-8", newline="") as fh:
            fh.write(",".join(app.payroll.SALARY_FIELDS) + "\n")
            fh.write(f"1,{ali},MYR,monthly,2000.00,10.00,9,2026-01-01,ali\n")
            fh.write(f"2,{siti},MYR,monthly,9000.00,10.00,9,2026-01-01,siti rahsia\n")
        self.assertEqual(self.client.post("/admin/accounts", data={
            "action": "add", "username": "pekerja1", "password": "pekerja123",
            "role": "worker", "person_id": ali
        }).status_code, 200)
        self._seed_passkey("pekerja1")
        worker = app.app.test_client()
        self.assertEqual(worker.post("/login", data={
            "username": "pekerja1", "password": "pekerja123"
        }).status_code, 302)
        page = worker.get("/my-payroll")
        self.assertEqual(page.status_code, 200)
        self.assertIn(b"2000.0", page.data)
        self.assertNotIn(b"9000.0", page.data)
        self.assertNotIn(b"siti rahsia", page.data)
        dashboard = worker.get("/worker")
        self.assertEqual(dashboard.status_code, 200)
        self.assertIn(b"Gaji semasa", dashboard.data)
        self.assertIn(b"2000.0", dashboard.data)
        self.assertNotIn(b"9000.0", dashboard.data)
        slip = worker.get("/my-slip")
        self.assertEqual(slip.status_code, 200)
        self.assertIn(b"2000.0", slip.data)
        self.assertEqual(worker.get("/payroll").status_code, 403)
        self.assertEqual(worker.post(f"/person/{siti}/checkout", data={"day": day}).status_code, 403)
        self.assertEqual(app.auth.verify_login(_tmp, "pekerja1", "salah"), None)

    def test_admin_can_reset_worker_password(self):
        self._add("Ali")
        ali = self._pid("Ali")
        self.client.post("/admin/accounts", data={
            "action": "add", "username": "worker2", "password": "worker12345",
            "role": "worker", "person_id": ali
        })
        self.assertEqual(self.client.post("/admin/accounts", data={
            "action": "reset", "username": "worker2", "password": "worker54321"
        }).status_code, 200)
        self.assertEqual(app.auth.verify_login(_tmp, "worker2", "worker54321")["person_id"], ali)

    def test_pwa_assets_available(self):
        for path in ("/static/manifest.webmanifest", "/static/sw.js",
                     "/static/webauthn.js", "/static/icon-192.png", "/static/icon-512.png",
                     "/static/icon-maskable-192.png", "/static/icon-maskable-512.png",
                     "/static/icon.ico", "/offline.html"):
            response = self.client.get(path)
            self.addCleanup(response.close)
            self.assertEqual(response.status_code, 200, path)
            if path.endswith("manifest.webmanifest"):
                self.assertIn(b'"display": "standalone"', response.data)
        page = self.client.get("/")
        self.assertIn(b"apple-mobile-web-app-capable", page.data)
        self.assertIn(b"apple-touch-icon", page.data)
        self.assertIn(b"|| 'dark'", page.data)


    def test_worker_profile_shows_only_own_private_details(self):
        self._add("Ali")
        ali = self._pid("Ali")
        self.client.post(f"/person/{ali}/edit", data={
            "name": "Ali", "full_name": "Ali Bin Ali", "ic_no": "900101-01-1234",
            "phone_no": "0123456789", "email": "ali@example.com", "bank_name": "Maybank",
            "bank_account": "111111", "certificate_name": "Sijil Kesihatan",
            "certificate_issued_at": "2026-01-15", "certificate_expires_at": "2030-01-01",
        })
        self._add("Siti")
        siti = self._pid("Siti")
        self.client.post(f"/person/{siti}/edit", data={
            "name": "Siti", "bank_account": "999999", "certificate_name": "Rahsia Siti",
        })
        self.client.post("/admin/accounts", data={
            "action": "add", "username": "worker3", "password": "worker12345",
            "role": "worker", "person_id": ali,
        })
        self._seed_passkey("worker3")
        worker = app.app.test_client()
        worker.post("/login", data={"username": "worker3", "password": "worker12345"})
        page = worker.get("/my-profile")
        self.assertEqual(page.status_code, 200)
        self.assertIn(b"Ali Bin Ali", page.data)
        self.assertIn(b"900101-01-1234", page.data)
        self.assertIn(b"0123456789", page.data)
        self.assertIn(b"ali@example.com", page.data)
        self.assertIn(b"111111", page.data)
        self.assertIn(b"Sijil Kesihatan", page.data)
        self.assertIn(b"Masih sah", page.data)
        self.assertIn(b"baca sahaja", page.data)
        self.assertNotIn(b"999999", page.data)
        self.assertNotIn(b"Rahsia Siti", page.data)
        self.assertEqual(worker.get("/admin/console").status_code, 403)
        self.assertEqual(worker.post(f"/person/{ali}/edit", data={"name": "HACK"}).status_code, 403)


    def test_worker_uses_app_with_username_password_only(self):
        self.client.post("/admin/accounts", data={
            "action": "add", "username": "worker4", "password": "worker12345",
            "role": "worker", "person_id": "", "name": "Pekerja Baru",
            "full_name": "Pekerja Bin Baru", "ic_no": "910202-02-5678",
            "phone_no": "0198765432", "email": "baru@example.com",
            "bank_name": "CIMB", "bank_account": "555555",
            "certificate_name": "Sijil Latihan", "certificate_expires_at": "2030-01-01",
        })
        self.assertEqual([p["name"] for p in app.load_people()], ["Pekerja Baru"])
        worker = app.app.test_client()
        res = worker.post("/login", data={"username": "worker4", "password": "worker12345"})
        self.assertEqual(res.status_code, 302)
        self.assertIn("/worker", res.headers["Location"])
        for path in ("/", "/worker", "/my-payroll", "/my-profile"):
            self.assertEqual(worker.get(path).status_code, 200)
        page = worker.get("/worker")
        self.assertIn(b'class="role-badge">staff</span>', page.data)
        self.assertIn(b"Log masuk dengan username/password", page.data)
        self.assertNotIn(b'id="registerPasskey"', page.data)
        result = worker.post("/worker/clockin", data={"day": app.today_str()})
        self.assertEqual(result.status_code, 200)
        self.assertTrue(result.json["attendance_saved"])

    def test_fingerprint_can_be_reenabled_with_flag(self):
        self._add("Ali")
        ali = self._pid("Ali")
        self.client.post("/admin/accounts", data={
            "action": "add", "username": "worker5", "password": "worker12345",
            "role": "worker", "person_id": ali,
        })
        with patch.dict(os.environ, {"MIM_REQUIRE_PASSKEY": "1"}):
            worker = app.app.test_client()
            res = worker.post("/login", data={"username": "worker5", "password": "worker12345"})
            self.assertIn("/passkey/register", res.headers["Location"])
            self.assertIn("/passkey/register", worker.get("/worker").headers["Location"])
            page = worker.get("/passkey/register")
            self.assertIn(b"WAJIB", page.data)
            self._seed_passkey("worker5")
            self.assertEqual(worker.get("/worker").status_code, 200)
            denied = worker.post("/worker/clockin", data={"person_id": ali, "day": app.today_str()})
            self.assertEqual(denied.status_code, 401)
            self.assertIn(b"Fingerprint", denied.data)
        self.assertEqual(worker.post("/worker/clockin", data={"person_id": ali, "day": app.today_str()}).status_code, 200)

    def test_no_fingerprint_clockin_fallback_is_opt_in_and_audited(self):
        self._add("Ali")
        ali = self._pid("Ali")
        self.client.post("/admin/accounts", data={
            "action": "add", "username": "worker11", "password": "worker12345",
            "role": "worker", "person_id": ali,
        })
        with patch.dict(os.environ, {"MIM_REQUIRE_PASSKEY": "1", "MIM_ALLOW_NO_PASSKEY_CLOCKIN": "1"}):
            worker = app.app.test_client()
            worker.post("/login", data={"username": "worker11", "password": "worker12345"})
            page = worker.get("/worker")
            self.assertEqual(page.status_code, 200)
            self.assertIn(b"Check-in tanpa fingerprint", page.data)
            self.assertIn(b"fallback_reason", page.data)
            result = worker.post("/worker/clockin", data={
                "person_id": ali, "day": app.today_str(),
                "fallback_reason": "Android tiada fingerprint",
            })
            self.assertEqual(result.status_code, 200)
            self.assertTrue(result.json["fallback"])
            row = next(r for r in app.load_attendance() if r["person_id"] == ali)
            self.assertIn("Fallback tanpa fingerprint: Android tiada fingerprint", row["note"])
            self.assertEqual(worker.get("/my-payroll").status_code, 302)
            self._seed_passkey("worker11")
            denied = worker.post("/worker/clockin", data={"person_id": ali, "day": app.today_str()})
            self.assertEqual(denied.status_code, 401)

    def test_admin_can_use_worker_page_without_passkey(self):
        self._add("Ali")
        page = self.client.get("/worker")
        self.assertEqual(page.status_code, 200)
        self.assertIn(b"Check-in", page.data)

    def test_duplicate_username_does_not_create_orphan_person(self):
        for _ in range(2):
            result = self.client.post("/admin/accounts", data={
                "action": "add", "username": "worker6", "password": "worker12345",
                "role": "worker", "person_id": "", "name": "Pekerja Enam",
            })
        self.assertIn(b"username sudah wujud", result.data)
        self.assertEqual([p["name"] for p in app.load_people()], ["Pekerja Enam"])

    def test_webauthn_rp_config_follows_request_host(self):
        with app.app.test_request_context("http://localhost:5000/worker"):
            self.assertEqual(app.rp_config(), ("localhost", "http://localhost:5000"))
        with app.app.test_request_context("http://127.0.0.1:5000/worker"):
            self.assertEqual(app.rp_config(), ("127.0.0.1", "http://127.0.0.1:5000"))

    def test_language_and_theme_settings(self):
        self.assertEqual(self.client.post("/settings", json={}).json["theme"], "dark")
        res = self.client.post("/settings", json={"lang": "en", "theme": "dark"})
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.json["lang"], "en")
        self.assertEqual(res.json["theme"], "dark")
        page = self.client.get("/")
        self.assertIn(b'lang="en"', page.data)
        self.assertIn(b"var serverTheme = 'dark';", page.data)
        self.assertIn(b"Total people", page.data)
        self.client.post("/settings", json={"lang": "ms", "theme": "light"})
        page = self.client.get("/")
        self.assertIn(b'lang="ms"', page.data)
        self.assertIn(b"Jumlah orang", page.data)

    def test_settings_available_before_worker_passkey_registration(self):
        self.client.post("/admin/accounts", data={
            "action": "add", "username": "worker7", "password": "worker12345",
            "role": "worker", "person_id": "", "name": "Pekerja Tujuh",
        })
        worker = app.app.test_client()
        worker.post("/login", data={"username": "worker7", "password": "worker12345"})
        self.assertEqual(worker.post("/settings", json={"lang": "en"}).status_code, 200)
        self.assertIn(b"Language", worker.get("/passkey/register").data)


    def test_admin_uploads_staff_photo_and_worker_sees_readonly(self):
        png = io.BytesIO(b"\x89PNG\r\n\x1a\n" + b"fake-image-bytes")
        result = self.client.post("/admin/accounts", data={
            "action": "add", "username": "worker8", "password": "worker12345",
            "role": "worker", "person_id": "", "name": "Pekerja Lapan",
            "full_name": "Pekerja Bin Lapan",
            "photo": (png, "random-name.png", "image/png"),
        }, content_type="multipart/form-data")
        self.assertEqual(result.status_code, 200)
        self._add("Siti Lain")
        siti = self._pid("Siti Lain")
        another = io.BytesIO(b"\x89PNG\r\n\x1a\n" + b"other")
        self.client.post(f"/person/{siti}/edit", data={
            "name": "Siti Lain",
            "photo": (another, "other.png", "image/png"),
        }, content_type="multipart/form-data")
        p = next(p for p in app.load_people() if p["name"] == "Pekerja Lapan")
        self.assertTrue(os.path.exists(os.path.join(app.PHOTO_DIR, p["photo_file"])))
        self._seed_passkey("worker8")
        worker = app.app.test_client()
        worker.post("/login", data={"username": "worker8", "password": "worker12345"})
        page = worker.get("/my-profile")
        self.assertEqual(page.status_code, 200)
        self.assertIn(("/photos/" + p["id"]).encode(), page.data)
        self.assertIn(b"Pekerja Bin Lapan", page.data)
        photo = worker.get(url_for_photo(p["id"]))
        self.assertEqual(photo.status_code, 200)
        self.assertEqual(photo.content_type, "image/png")
        self.assertEqual(worker.get(url_for_photo(siti)).status_code, 403)

    def test_invalid_staff_photo_rejected(self):
        result = self.client.post("/admin/accounts", data={
            "action": "add", "username": "worker9", "password": "worker12345",
            "role": "worker", "person_id": "", "name": "Pekerja Sembilan",
            "photo": (io.BytesIO(b"not-an-image"), "x.png", "image/png"),
        }, content_type="multipart/form-data")
        self.assertIn(b"fail bukan gambar", result.data)
        self.assertEqual([p["name"] for p in app.load_people()], [])


def url_for_photo(person_id):
    return "/photos/" + person_id


if __name__ == "__main__":
    unittest.main()
